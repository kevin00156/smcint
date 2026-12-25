"""import --reopen: the IDE closes the project, smcint writes it, and the
IDE opens it again (SPEC 6.1, 9.2 B21).

The IDE is tests/fakeide.py: closing lets go of the store project's lock,
opening takes it again, and nothing else of the real IDE's is made up.
"""
import os
import shutil

import pytest

from smcint.reach import where
from smcint.reach.errors import Refused
from smcint.reach.reopen import import_by_reopening
from smcint.sync import taskruns
from tests import stores
from tests.projects import DEMO
from tests.stores import DEMO_NAME
from tests.test_export_compare import edit
from tests.test_import_open import Open
from tests.test_settings_add import slave, axis
from tests.worlds import STAMP

pytestmark = pytest.mark.skipif(
    os.name != "nt", reason="an import hands the helper a Windows path")

AXIS = "Configurations/Axes/X.txt"


class Reopened(Open):
    def run(self, keep=True):
        from smcint.reach import backup

        def keep_copy():
            return backup.keep(self.place, self.kept, 10, STAMP)
        return import_by_reopening(self.place, self.helper, self.text,
                                   keep_copy if keep else None, self.world)


def other_numerator(text):
    edit(text, AXIS, lambda said: said.replace(
        "NexAxisUnitsNumerator = ", "NexAxisUnitsNumerator = 1", 1))


@pytest.fixture
def demo(tmp_path):
    return Reopened(tmp_path)


def test_a_setting_is_written_with_the_project_closed_and_opened_again(demo):
    other_numerator(demo.text)

    outcome = demo.run()

    assert outcome.ok, outcome.error
    assert demo.ide.operations == ["save", "close_project", "open_listed",
                                   "save"]
    assert outcome.data["closed"] and outcome.data["written"] \
        and outcome.data["reopened"]
    assert outcome.data["backup"]
    assert [row["unit"] for row in outcome.data["sent"]] == ["X"]


def test_a_tasks_programs_go_the_same_way(demo):
    edit(demo.text, taskruns.TASKS, lambda text: text.replace(
        "    RUNS\r\n        Program0\r\n",
        "    RUNS\r\n        Program0\r\n        PRG_Demo\r\n"))

    outcome = demo.run()

    assert outcome.ok, outcome.error
    assert taskruns.held(demo.place.project())["PrimaryTask"].runs \
        == ("Program0", "PRG_Demo")


def test_text_that_needs_nothing_written_only_saves(demo):
    outcome = demo.run()

    assert outcome.ok
    assert demo.ide.operations == ["save"]


def test_what_a_write_refuses_closes_nothing(demo):
    os.makedirs(os.path.join(demo.text, "Configurations", "EtherCAT"),
                exist_ok=True)
    with open(os.path.join(demo.text, "Configurations", "EtherCAT",
                           "E010.txt"), "w", encoding="utf-8") as handle:
        handle.write(slave("E010", 10))
    with open(os.path.join(demo.text, "Configurations", "Axes",
                           "MC_A.txt"), "w", encoding="utf-8") as handle:
        handle.write(axis("MC_A", 5, "E010"))

    outcome = demo.run()

    assert not outcome.ok
    assert "open the project in Sysmac Studio" in outcome.error
    assert demo.ide.operations == ["save"]


def test_an_ide_that_keeps_holding_the_project_gets_nothing_written(demo):
    other_numerator(demo.text)
    demo.ide.keeps_lock = True

    outcome = demo.run()

    assert not outcome.ok
    assert "still held it" in outcome.error
    assert "so nothing was written" in outcome.error
    assert "closed in the IDE: open it there" in outcome.error
    assert outcome.data["written"] is False
    assert demo.ide.operations == ["save", "close_project"]


def test_an_ide_that_does_not_open_it_again_is_said_to(demo):
    other_numerator(demo.text)
    demo.ide.fail("open_listed", "no_window", "the start page lists 0")

    outcome = demo.run()

    assert not outcome.ok
    assert outcome.data["written"] and not outcome.data["reopened"]
    assert "the project is written" in outcome.error
    assert "look at what it shows" in outcome.error
    assert "closed in the IDE" not in outcome.error


def test_a_copy_that_cannot_be_made_says_the_ide_was_only_told_to_save(demo):
    other_numerator(demo.text)
    with open(demo.kept, "wb") as in_the_way:
        in_the_way.write(b"a file where the folder should be")

    outcome = demo.run()

    assert not outcome.ok
    assert "the IDE was asked nothing but to save" in outcome.error
    assert "File > Close" not in outcome.error
    assert demo.ide.operations == ["save"]
    assert not outcome.data["closed"] and not outcome.data["written"]


def test_a_window_the_helper_stopped_at_goes_into_the_record(demo):
    shown = {"title": "Sysmac Studio", "text": "Save?",
             "buttons": ["Yes", "No"]}
    other_numerator(demo.text)
    demo.ide.fail("close_project", "dialog", "a window was not expected",
                  dialog=shown)

    outcome = demo.run()

    assert not outcome.ok and outcome.data["dialog"] == shown


def test_a_project_file_is_refused_before_the_ide_is_asked_anything(
        demo, tmp_path):
    """The store has a project of the file's name, which is the one the
    start page would open."""
    path = str(tmp_path / (DEMO_NAME + ".smc2"))
    shutil.copyfile(DEMO, path)
    with open(path, "rb") as handle:
        before = handle.read()
    other_numerator(demo.text)

    with pytest.raises(Refused) as caught:
        import_by_reopening(where.place(path, None, demo.world), demo.helper,
                            demo.text, None, demo.world)

    assert "only a project of the IDE's list" in str(caught.value)
    assert "import again without --reopen" in str(caught.value)
    assert demo.ide.operations == []
    with open(path, "rb") as handle:
        assert handle.read() == before


def test_without_the_flag_an_open_ide_is_refused_the_same_text(tmp_path):
    demo = Open(tmp_path)
    other_numerator(demo.text)

    outcome = demo.run()

    assert not outcome.ok
    assert demo.ide.operations == ["save"]


def files_of(entry):
    """Every file of the store folder, by path, as bytes; but the locks."""
    found = {}
    for folder, _dirs, names in os.walk(entry):
        for name in names:
            if not name.endswith(".applicationlock"):
                path = os.path.join(folder, name)
                with open(path, "rb") as handle:
                    found[os.path.relpath(path, entry)] = handle.read()
    return found


def test_an_ide_that_does_not_close_it_gets_nothing_written(demo):
    other_numerator(demo.text)
    before = files_of(demo.entry)
    demo.ide.fail("close_project", "dialog", "a window was not expected")

    outcome = demo.run()

    assert not outcome.ok
    assert "nothing was written, and the IDE is as File > Close left it" \
        in outcome.error
    assert not outcome.data["closed"] and not outcome.data["written"]
    assert demo.ide.operations == ["save", "close_project"]
    assert files_of(demo.entry) == before


def index_of(entry):
    return os.path.join(entry, stores.DEMO_ID + ".oem")


def a_payload_of(entry):
    return os.path.join(entry, sorted(
        name for name in os.listdir(entry) if name.endswith(".xml"))[0])


def renamed(entry):
    stores.rewrite(index_of(entry), lambda data: data.replace(
        b'name="smcint-demo"', b'name="Typed"'))
    return index_of(entry)


def written_again(entry):
    """The same bytes at a later time, as a save that changed nothing a
    reader of the sizes could see."""
    path = a_payload_of(entry)
    status = os.stat(path)
    os.utime(path, ns=(status.st_atime_ns, status.st_mtime_ns + 10 ** 9))
    return path


def one_more(entry):
    path = os.path.join(entry, "added-on-close.xml")
    with open(path, "wb") as handle:
        handle.write(b"<added />")
    return path


def one_less(entry):
    path = a_payload_of(entry)
    os.remove(path)
    return path


@pytest.mark.parametrize("change", [renamed, written_again, one_more,
                                    one_less])
def test_a_project_the_ide_changed_as_it_closed_gets_nothing_written(
        demo, change):
    other_numerator(demo.text)
    left = {}

    def write_on_close():
        left["changed"] = change(demo.entry)
        left["files"] = files_of(demo.entry)
    demo.ide.on_close = write_on_close

    outcome = demo.run()

    assert not outcome.ok
    assert os.path.basename(left["changed"]) in outcome.error
    assert "so nothing was written" in outcome.error
    assert "closed in the IDE: open it there from the start page" \
        in outcome.error
    assert "run the import again once the project is open" in outcome.error
    assert outcome.data["closed"] and not outcome.data["written"]
    assert outcome.data["backup"]
    assert demo.ide.operations == ["save", "close_project"]
    assert files_of(demo.entry) == left["files"]


def test_the_user_s_state_the_ide_writes_as_it_closes_stops_nothing(demo):
    """Sysmac Studio 1.63 writes these three anew on every File > Close
    (SPEC 9.1 F94)."""
    other_numerator(demo.text)
    state = [os.path.join(demo.entry, stores.DEMO_ID + "." + kind)
             for kind in ("CxOneUserData", "PersistenceUserData",
                          "SolutionUserData")]

    def write_state(data):
        for path in state:
            with open(path, "wb") as handle:
                handle.write(data)
    write_state(b"as it was opened")
    demo.ide.on_close = lambda: write_state(b"as it was closed, and longer")

    outcome = demo.run()

    assert outcome.ok, outcome.error
    assert outcome.data["written"] and outcome.data["reopened"]


def test_a_project_written_anew_as_it_closed_is_named_by_a_few_files(demo):
    from smcint.reach import reopen
    other_numerator(demo.text)
    files = len([name for name in files_of(demo.entry)
                 if not name.endswith("UserData")])

    def write_all():
        for folder, _dirs, names in os.walk(demo.entry):
            for name in names:
                path = os.path.join(folder, name)
                status = os.stat(path)
                os.utime(path, ns=(status.st_atime_ns,
                                   status.st_mtime_ns + 10 ** 9))
    demo.ide.on_close = write_all

    outcome = demo.run()

    assert not outcome.ok and not outcome.data["written"]
    assert " and %d more changed" % (files - reopen.NAMED) in outcome.error


def test_a_write_that_stops_halfway_leaves_it_closed_and_says_so(
        demo, monkeypatch):
    from smcint.project import container
    other_numerator(demo.text)
    put = container.DirContainer._put
    calls = []

    def stops_at_the_second(self, name, data):
        calls.append(name)
        if len(calls) == 2:
            raise OSError("the disk is full")
        put(self, name, data)
    monkeypatch.setattr(container.DirContainer, "_put", stops_at_the_second)

    outcome = demo.run()

    assert not outcome.ok
    assert "the disk is full" in outcome.error
    assert "may hold some of the new files" in outcome.error
    assert "closed in the IDE: open it there" in outcome.error
    assert outcome.data["closed"] and not outcome.data["written"]
    assert outcome.data["backup"]
    assert demo.ide.operations == ["save", "close_project"]


def test_a_write_that_would_read_back_wrong_leaves_the_project_as_it_was(
        demo, monkeypatch):
    from smcint.reach import direct, reopen
    other_numerator(demo.text)

    def wrong(written, sync_dir, kind, tasks):
        raise direct._NotAsMeant("what smcint wrote does not read back")
    monkeypatch.setattr(reopen, "as_meant", wrong)

    outcome = demo.run()

    assert not outcome.ok
    assert "the store project was left as it was" in outcome.error
    assert outcome.data["closed"] and not outcome.data["reopened"]
    assert demo.ide.operations == ["save", "close_project"]


def test_an_ide_that_opens_another_of_the_name_is_said_to(demo):
    other_numerator(demo.text)
    demo.ide.takes_lock = False

    outcome = demo.run()

    assert not outcome.ok
    assert outcome.data["written"] and not outcome.data["reopened"]
    assert "taken to be another project of that name" in outcome.error
    assert demo.ide.operations == ["save", "close_project", "open_listed"]


def test_a_write_that_stops_halfway_with_no_copy_says_there_is_none(
        demo, monkeypatch):
    from smcint.project import container

    def stops(self, name, data):
        raise OSError("the disk is full")
    monkeypatch.setattr(container.DirContainer, "_put", stops)
    other_numerator(demo.text)

    outcome = demo.run(keep=False)

    assert not outcome.ok
    assert "no copy was made before the import" in outcome.error
    assert "The copy made" not in outcome.error


def test_what_fails_after_the_writing_says_nothing_of_the_files_left():
    from smcint.reach import where
    from smcint.reach.direct import undone
    from smcint.reach.errors import ReachError
    place = where.Place(where.FILE, "Line.smc2", "Line")

    said = undone(place, ReachError("the IDE did not open it"), None)

    assert said == "the IDE did not open it"
