"""import into a project no IDE has open: what is written, when it is not,
and what the record says (SPEC D4, D9, D19, 6.1, 6.3).

Every test runs on the demo twice, as a project file and as a project of a
store in a temporary folder; the two must come out alike.
"""
import os
import shutil
from dataclasses import replace

import pytest

from smcint.project.container import ZipContainer, open_container
from smcint.project.index import Project
from smcint.reach import backup, where
from smcint.reach.direct import import_directly
from smcint.sync import direct
from smcint.sync.compare import compare
from smcint.sync.export import export
from tests import stores
from tests.projects import DEMO
from tests.stores import DEMO_NAME
from tests.test_export_compare import GLOBALS, edit, locate
from tests.worlds import STAMP, world

PROGRAM = "POUs/Programs/PRG_Demo.st"
PROGRAM_BODY = "3cd3f232-6516-42fc-8a6d-f71ec76dafa7.xml"
BUILD_RESULTS = "ccee6767-0819-4924-b3ba-3cea938778ab.NexBuildResults"


class Closed:
    """The demo where no IDE has it, and its text."""

    def __init__(self, tmp_path, kind):
        self.store = tmp_path / "store"
        self.store.mkdir()
        self.world = world(self.store)
        if kind == where.STORE:
            self.path = stores.unpacked(self.store)
            self.place = where.place(None, DEMO_NAME, self.world)
        else:
            self.path = str(tmp_path / "Line.smc2")
            shutil.copyfile(DEMO, self.path)
            self.place = where.place(self.path, None, self.world)
        self.text = str(tmp_path / "text")
        self.kept = str(tmp_path / "kept")
        export(self.place.project(), self.text)

    def run(self, keep=True, surroundings=None):
        def keep_copy():
            return backup.keep(self.place, self.kept, 10, STAMP)
        return import_directly(self.place, self.text,
                               keep_copy if keep else None,
                               surroundings or self.world)

    def edit_body(self):
        edit(self.text, PROGRAM, lambda text: text + "\r\n// edited")

    def entries(self):
        container = open_container(self.path)
        return {name: container.read(name) for name in container.names()}


@pytest.fixture(params=[where.FILE, where.STORE])
def demo(request, tmp_path):
    return Closed(tmp_path, request.param)


def units(rows):
    return [row["unit"] for row in rows]


def test_text_nobody_edited_writes_nothing_and_keeps_no_copy(demo):
    before = demo.entries()
    stamp = os.stat(demo.path).st_mtime_ns

    outcome = demo.run()

    assert outcome.ok
    assert (outcome.data["sent"], outcome.data["deleted"],
            outcome.data["replaced"], outcome.data["left"]) == ([], [], [], [])
    assert outcome.data["backup"] is None
    assert not os.path.exists(demo.kept)
    assert demo.entries() == before
    assert os.stat(demo.path).st_mtime_ns == stamp


def test_an_edited_body_is_written_and_the_build_results_with_it(demo):
    before = demo.entries()
    demo.edit_body()

    outcome = demo.run()

    assert outcome.ok, outcome.error
    after = demo.entries()
    assert sorted(name for name in before if after[name] != before[name]) \
        == [PROGRAM_BODY, BUILD_RESULTS]
    assert list(after) == list(before)
    assert compare(demo.place.project(), demo.text).data["changes"] == []


def test_the_program_s_build_results_are_gone_and_the_others_stay(demo):
    """The IDE's ordinary Build compiles nothing in a project whose
    results all stand, whatever its payloads hold by then."""
    def results(marked):
        return demo.entries()[BUILD_RESULTS].count(
            b"<HasResult>%s</HasResult>" % marked)
    stood = results(b"true")
    demo.edit_body()

    demo.run()

    assert (results(b"true"), results(b"false")) == (26, stood - 26)


def test_the_record_is_that_of_an_import_through_the_ide(demo):
    demo.edit_body()

    outcome = demo.run()

    data = outcome.data
    assert units(data["sent"]) == ["PRG_Demo"]
    assert data["sent"] == data["replaced"] == data["send"]
    assert (data["deleted"], data["left"], data["refused"]) == ([], [], [])
    assert set(data) >= {"sync_dir", "not_synced", "backup"}


def test_the_copy_is_the_project_as_it_was_before_the_import(demo):
    demo.edit_body()

    outcome = demo.run()

    copy = outcome.data["backup"]
    assert os.path.basename(copy) == "%s.%s.smc2" % (demo.place.name, STAMP)
    assert units(compare(Project(ZipContainer(copy)), demo.text)
                 .data["changes"]) == ["PRG_Demo"]


def test_no_copy_is_kept_when_the_settings_say_so(demo):
    demo.edit_body()

    outcome = demo.run(keep=False)

    assert outcome.ok and outcome.data["backup"] is None
    assert not os.path.exists(demo.kept)


def test_a_kind_that_is_not_enabled_is_refused_by_name_and_nothing_is_written(
        demo, monkeypatch):
    monkeypatch.setitem(direct.KINDS, direct.GLOBALS, replace(
        direct.KINDS[direct.GLOBALS], passed=frozenset()))
    before = demo.entries()
    demo.edit_body()
    edit(demo.text, GLOBALS, lambda text: text.replace("50.0", "60.0"))

    outcome = demo.run()

    assert not outcome.ok
    assert units(outcome.data["refused"]) == ["g_Speed"]
    assert "does not yet write global variables" in outcome.error
    assert "g_Speed" in outcome.error and "PRG_Demo" not in outcome.error
    assert (outcome.data["sent"], outcome.data["backup"]) == ([], None)
    assert demo.entries() == before
    assert not os.path.exists(demo.kept)


def test_an_ide_that_opened_the_project_meanwhile_stops_the_write(demo):
    before = demo.entries()
    demo.edit_body()
    if demo.place.kind == where.STORE:
        stores.lock(demo.path, 4000)
        before = demo.entries()
    meanwhile = world(demo.store, ides=[4000], held=[demo.path])

    outcome = demo.run(surroundings=meanwhile)

    assert not outcome.ok
    assert "since this command began" in outcome.error
    assert "nothing was written" in outcome.error
    assert (outcome.data["sent"], outcome.data["backup"]) == ([], None)
    assert demo.entries() == before
    assert not os.path.exists(demo.kept)


def test_an_ide_working_on_a_copy_of_the_file_stops_the_write(tmp_path):
    demo = Closed(tmp_path, where.FILE)
    demo.edit_body()
    stores.lock(stores.unpacked(demo.store, name="Line_1"), 4000)

    outcome = demo.run(surroundings=world(demo.store, ides=[4000]))

    assert not outcome.ok and "--store Line_1" in outcome.error
    assert outcome.data["backup"] is None


def test_a_copy_that_cannot_be_made_stops_the_write(demo, tmp_path):
    before = demo.entries()
    demo.edit_body()
    (tmp_path / "kept").write_bytes(b"a file where the folder should be")

    outcome = demo.run()

    assert not outcome.ok and "nothing was changed" in outcome.error
    assert demo.entries() == before


def test_a_project_file_that_reads_back_wrong_is_left_as_it_was(
        tmp_path, monkeypatch):
    demo = Closed(tmp_path, where.FILE)
    before = open(demo.path, "rb").read()
    demo.edit_body()
    monkeypatch.setattr(direct.body, "splice",
                        lambda text, original: original)

    outcome = demo.run()

    assert not outcome.ok
    assert "does not read back as the text says: PRG_Demo" in outcome.error
    assert "left as it was" in outcome.error
    assert open(demo.path, "rb").read() == before
    assert sorted(os.listdir(tmp_path)) \
        == ["Line.smc2", "kept", "store", "text"]


def test_a_store_project_that_would_read_back_wrong_is_not_written(
        tmp_path, monkeypatch):
    demo = Closed(tmp_path, where.STORE)
    demo.edit_body()
    before = demo.entries()
    monkeypatch.setattr(direct.body, "splice",
                        lambda text, original: original + b" ")

    outcome = demo.run()

    assert not outcome.ok
    assert "the store project was left as it was" in outcome.error
    assert demo.entries() == before
    assert os.path.exists(outcome.data["backup"])


def test_a_file_that_does_not_parse_stops_the_import_by_name(demo):
    edit(demo.text, PROGRAM, lambda text: text.replace(
        "// === IMPLEMENTATION ===", "// no separator"))

    with pytest.raises(Exception, match="PRG_Demo.st line"):
        demo.run()


def test_an_empty_sync_folder_is_not_the_answer_delete_everything(demo):
    shutil.rmtree(demo.text)
    os.makedirs(demo.text)
    before = demo.entries()

    with pytest.raises(Exception, match="holds no .st file"):
        demo.run()

    assert demo.entries() == before
    assert not os.path.exists(locate(demo.text, PROGRAM))
