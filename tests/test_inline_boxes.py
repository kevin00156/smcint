"""The text of a ladder unit's inline Structured Text boxes, read back from
its file and written into the project (SPEC D24, 6.1, 9.1 F107).

The codec is held to the bytes it was given: every box of every fixture,
spliced back with its own text, gives the body as it was. Then the demo's
ladder program, whose three rungs are an inline box each, is edited as a
person would edit its file.
"""
import shutil

import pytest

from smcint.project import inlinetext, variables
from smcint.project.container import open_container
from smcint.project.errors import CodecError
from smcint.project.index import Project
from smcint.reach import where
from smcint.sync import compare as comparing
from smcint.sync import content, direct, folder, ladderboxes, plan, \
    settingstext
from smcint.sync.errors import TextError
from smcint.sync.export import export
from smcint.sync.snapshot import Snapshot
from tests.projects import DEMO, every_fixture, payloads
from tests.test_export_compare import edit

LADDER = "POUs/Programs/Program0.ladder.txt"
FIRST_LINE = "        MC_X_Power(Axis:=X, Enable:=1); //激磁"


@every_fixture
def test_every_box_spliced_with_its_own_text_gives_the_body_back(path):
    for data in payloads(path, "PouBody", "Ladder"):
        if data.lstrip(b"\xef\xbb\xbf \r\n").startswith(b"<"):
            continue
        boxes = {(rung, box): text
                 for rung, row in enumerate(inlinetext.texts(data))
                 for box, text in enumerate(row)}
        assert inlinetext.splice(data, boxes) == data


def test_a_text_is_escaped_as_the_ide_escapes_it():
    assert inlinetext.encode('a\tb\r\nc/d\\e"f 中') \
        == 'a\\u0009b\\u000d\\u000ac\\/d\\\\e\\"f 中'.encode("utf-8")


@pytest.mark.parametrize("character", ["\x01", "\x7f", "\U0001F600"])
def test_a_character_the_ide_was_not_seen_to_write_is_refused(character):
    with pytest.raises(CodecError, match="U\\+"):
        inlinetext.encode("x" + character)


def test_a_box_the_body_does_not_have_is_refused():
    data = b'{"CLs":[{"__type":"IST","EID":"e","TXT":"a"}]}\r\n'
    with pytest.raises(CodecError, match="no inline box"):
        inlinetext.splice(data, {(0, 1): "b"})


def test_only_the_value_is_spliced():
    data = (b'\xef\xbb\xbf{"CLs":[{"__type":"IST","EID":"e","H":1,'
            b'"TXT":"a\\u000d\\u000ab","W":2}],"CMT":"TXT"}\r\n'
            b'{"CLs":[{"__type":"IST","TXT":"c"}]}')
    assert inlinetext.splice(data, {(0, 0): "x\r\ny", (1, 0): "z"}) == (
        b'\xef\xbb\xbf{"CLs":[{"__type":"IST","EID":"e","H":1,'
        b'"TXT":"x\\u000d\\u000ay","W":2}],"CMT":"TXT"}\r\n'
        b'{"CLs":[{"__type":"IST","TXT":"z"}]}')


class Demo:
    """A copy of the demo and its text."""

    def __init__(self, tmp_path):
        self.path = str(tmp_path / "Line.smc2")
        shutil.copyfile(DEMO, self.path)
        self.text = str(tmp_path / "text")
        export(self.project(), self.text)

    def project(self):
        return Project(open_container(self.path))

    def unit(self, project):
        (unit,) = [unit for unit in Snapshot(project).ladder_units
                   if unit.name == "Program0"]
        return unit

    def changes(self):
        project = self.project()
        unit = self.unit(project)
        return project, ladderboxes.changes(
            project, unit, folder.read_text(self.text, LADDER))


@pytest.fixture
def demo(tmp_path):
    return Demo(tmp_path)


def test_a_file_as_exported_changes_nothing(demo):
    assert not demo.changes()[1]


def test_a_line_added_to_a_box_is_that_box_s_text_with_its_line_ends(demo):
    edit(demo.text, LADDER, lambda text: text.replace(
        FIRST_LINE, FIRST_LINE + "\r\n        // added", 1))

    project, changed = demo.changes()

    ((entity, data),) = changed.boxes.items()
    old, new = (inlinetext.texts(project.payload(entity)),
                inlinetext.texts(data))
    assert new[1:] == old[1:]
    assert new[0][0] == old[0][0].replace(
        FIRST_LINE.strip(), FIRST_LINE.strip() + "\r\n// added", 1)


def test_a_file_with_lf_line_ends_reads_as_one_with_crlf(demo):
    edit(demo.text, LADDER, lambda text: text.replace("\r\n", "\n"))

    assert not demo.changes()[1]


def test_a_variable_added_to_the_declaration_is_its_table(demo):
    edit(demo.text, LADDER, lambda text: text.replace(
        "VAR\r\n", "VAR\r\n    nAdded : INT := 3; // added\r\n", 1))

    project, changed = demo.changes()

    entity, data = changed.table
    assert changed.boxes == {} and changed.parts == [content.DECLARATION]
    rows = variables.decode(data).variables()
    old = variables.decode(project.payload(entity)).variables()
    added = [row for row in rows if row not in old]
    assert len(rows) == len(old) + 1 and len(added) == 1
    assert "nAdded" in str(added[0])


def test_a_declaration_written_otherwise_but_saying_the_same_changes_nothing(
        demo):
    edit(demo.text, LADDER, lambda text: text.replace(
        "VAR\r\n", "VAR\r\n\r\n", 1))

    assert not demo.changes()[1]


def test_a_unit_named_otherwise_is_refused(demo):
    edit(demo.text, LADDER, lambda text: text.replace(
        "PROGRAM Program0", "PROGRAM Program9", 1))

    with pytest.raises(TextError, match="names the unit otherwise"):
        demo.changes()


@pytest.mark.parametrize("change", [
    lambda text: text.replace("RUNG 1", "RUNG 7", 1),
    lambda text: text.replace("\r\n    [ST]\r\n", "\r\n    [ST]\r\n"
                              "    [ST]\r\n", 1),
    lambda text: text + "RUNG 3\r\n",
])
def test_a_change_outside_the_texts_of_the_boxes_is_refused(demo, change):
    edit(demo.text, LADDER, change)

    with pytest.raises(TextError, match="inline box|go"):
        demo.changes()


def test_compare_and_a_direct_import_carry_the_box(demo):
    edit(demo.text, LADDER, lambda text: text.replace(
        FIRST_LINE, FIRST_LINE + "\r\n        // added", 1))

    rows = comparing.compare(demo.project(), demo.text).data["changes"]
    written = direct.plan(demo.project(), demo.text, where.FILE)

    assert [(row["unit"], row["parts"]) for row in rows] \
        == [("Program0", [comparing.INLINE_BOXES])]
    assert written.outcome.ok
    assert [row["unit"] for row in written.outcome.data["send"]] \
        == ["Program0"]
    assert any(name.endswith(".NexBuildResults") for name in written.changes)
    assert written.remarks == ()


def test_a_store_project_is_written_and_an_open_ide_is_sent_to_reopen(
        demo):
    """Into the store as into a file, which is also what import --reopen
    writes (SPEC 9.1 F115); the IDE's own import takes no ladder."""
    edit(demo.text, LADDER, lambda text: text.replace(
        FIRST_LINE, FIRST_LINE + "\r\n        // added", 1))

    stored = direct.plan(demo.project(), demo.text, where.STORE)
    opened = plan.plan(demo.project(), demo.text)

    assert stored.outcome.ok and stored.changes \
        == direct.plan(demo.project(), demo.text, where.FILE).changes
    assert [row["reason"] for row in opened.outcome.data["refused"]] \
        == [plan.INLINE_THROUGH_IDE]
    assert "--reopen" in plan.INLINE_THROUGH_IDE


def test_a_ladder_file_that_is_gone_says_nothing(demo, tmp_path):
    (tmp_path / "text" / "POUs" / "Programs" / "Program0.ladder.txt") \
        .unlink()

    assert direct.plan(demo.project(), demo.text, where.FILE).changes == {}
    assert comparing.compare(demo.project(), demo.text).ok


def test_a_file_from_an_export_before_the_boxes_were_read_back_is_the_same(
        demo):
    edit(demo.text, LADDER, lambda text: text.replace(
        settingstext.LADDER_READ_BACK, settingstext.FOR_READING, 1))

    assert not demo.changes()[1]


@pytest.mark.parametrize("character", ["\x85", " ", " "])
def test_a_line_end_a_rung_would_break_at_is_refused(character):
    with pytest.raises(CodecError, match="U\\+"):
        inlinetext.encode("x" + character)


def test_a_box_s_lines_go_to_the_box_its_mark_names():
    marked = "RUNG 0\n    [ST]\n        \x001\n    [ST]\n        \x000\n"
    text = "RUNG 0\n    [ST]\n        b\n    [ST]\n        a\n"

    taken = ladderboxes._taken(marked, text)

    assert {number: box.lines for number, box in taken.items()} \
        == {0: ("a",), 1: ("b",)}
    assert (taken[0].line, taken[1].line) == (5, 3)


def test_a_character_a_box_cannot_hold_is_a_line_compare_cannot_read(demo):
    edit(demo.text, LADDER, lambda text: text.replace(
        FIRST_LINE, FIRST_LINE + " \U0001F600", 1))

    outcome = comparing.compare(demo.project(), demo.text)

    assert not outcome.ok
    assert [row["path"] for row in outcome.data["unreadable"]] == [LADDER]


def as_last_exported(demo):
    """Say in the cache that the last export wrote the file as it is now:
    the project has changed since, as when another project is put under
    the text."""
    cache = folder.read_cache(demo.text)
    cache[LADDER] = folder.digest(folder.read_bytes(demo.text, LADDER))
    folder.write_cache(demo.text, cache)


def test_a_file_as_the_last_export_left_it_that_no_longer_reads_is_passed(
        demo):
    edit(demo.text, LADDER, lambda text: text.replace("RUNG 1", "RUNG 7", 1))
    as_last_exported(demo)

    assert direct.plan(demo.project(), demo.text, where.FILE).outcome.ok
    assert comparing.compare(demo.project(), demo.text).ok


def test_a_file_as_the_last_export_left_it_still_gives_its_boxes(demo):
    edit(demo.text, LADDER, lambda text: text.replace(
        FIRST_LINE, FIRST_LINE + "\r\n        // ours", 1).replace(
        "VAR\r\n", "VAR\r\n    nOurs : INT;\r\n", 1))
    as_last_exported(demo)

    outcome = comparing.compare(demo.project(), demo.text)

    assert [(row["path"], row["parts"]) for row in outcome.data["changes"]] \
        == [(LADDER, [content.DECLARATION, comparing.INLINE_BOXES])]
    assert direct.plan(demo.project(), demo.text, where.FILE).changes


def test_a_header_of_any_export_is_not_read(demo):
    edit(demo.text, LADDER, lambda text: text.replace(
        settingstext.LADDER_READ_BACK, "// Written by smcint export: "
        "compare and import read back the text under each [ST] and refuse "
        "any other change.", 1))

    assert not demo.changes()[1]
