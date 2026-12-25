"""build in the IDE that has the project open: its rows as the diagnostics
of SPEC 4.3, in the sync folder's files and lines.

A row gives a program and a line of that program's body. The line in the
file is that many lines below the separator, which is how
tests/test_ide_live.py finds its seeded error on a real IDE.
"""
import os

import pytest

from smcint.reach import where
from smcint.reach.building import build_through
from smcint.reach.errors import HelperFailed
from smcint.reach.helper import Helper
from smcint.reach.where import Ide
from smcint.sync.export import export
from tests import built, stores
from tests.built import program_root, unit
from tests.fakeide import FakeIde
from tests.stores import DEMO_NAME
from tests.test_export_compare import MOTOR, edit, locate
from tests.worlds import world

PROGRAM = "POUs/Programs/PRG_Demo.st"
SEPARATOR = "// === IMPLEMENTATION ===\r\n"
SEED = "smcint_seeded_error := 1;"


def row(program, line=None, column=None, description="it is wrong",
        rung=None):
    location = "" if line is None else "line %d, column %d" % (line, column)
    if rung is not None:
        location = "階梯圖:行 %d, ST:%s" % (rung, location)
    return {"description": description, "program": program,
            "location": location, "line": line, "column": column,
            "rung": rung}


class Open:
    """The demo open in an IDE as a store project, and its text."""

    def __init__(self, tmp_path):
        self.entry = stores.unpacked(tmp_path / "store")
        self.world = world(tmp_path / "store")
        self.place = where.Place(where.STORE, self.entry, DEMO_NAME)
        self.text = str(tmp_path / "text")
        export(self.place.project(), self.text)
        self.ide = FakeIde(DEMO_NAME, self.entry)
        self.helper = Helper(self.ide, Ide(4000, DEMO_NAME))

    def build(self, *rows, errors=None, warnings=0, text=True):
        self.ide.built.update(
            rows=list(rows), warnings=warnings,
            errors=len(rows) - warnings if errors is None else errors)
        return build_through(self.place, self.helper,
                             self.text if text else None, self.world)

    def line_of(self, path, wanted):
        """The number of the file's line that is this text."""
        with open(locate(self.text, path), "rb") as handle:
            return handle.read().decode("utf-8").split("\r\n").index(
                wanted) + 1


@pytest.fixture
def demo(tmp_path):
    return Open(tmp_path)


def test_a_clean_build_is_ok_and_has_saved_first(demo):
    outcome = demo.build()

    assert outcome.ok
    assert demo.ide.operations == ["save", "rebuild"]
    assert outcome.data == {"errors": 0, "warnings": 0, "complete": True,
                            "seconds": 21.0, "diagnostics": [],
                            "check": {"errors": 0, "warnings": 0,
                                      "complete": True}}


def test_what_only_the_check_lists_is_counted_apart_and_listed_once(demo):
    """Check All Programs, after the Rebuild, lists warnings the Rebuild
    does not, and the Rebuild's error again (SPEC 9.1 F114)."""
    error = row("PRG_Demo", 2, 5, "not BOOL")
    shared = row("全局变量", description="shared between tasks")
    shared["location"] = "g_1, 網路公開"
    demo.ide.built["check"] = {"errors": 1, "warnings": 110,
                               "rows": [error, shared], "complete": False}

    outcome = demo.build(error)

    assert not outcome.ok and "1 error(s)" in outcome.error
    assert (outcome.data["errors"], outcome.data["warnings"]) == (1, 0)
    assert outcome.data["check"] == {"errors": 1, "warnings": 110,
                                     "complete": False}
    assert [found["message"] for found in outcome.data["diagnostics"]] \
        == ["not BOOL", "全局变量 g_1, 網路公開: shared between tasks"]
    assert outcome.messages == [
        {"level": "warning", "text": "the IDE's build view counts 111 "
         "messages after Check All Programs and listed 2; the others are "
         "not in diagnostics"}]


def test_a_row_is_reported_in_its_unit_s_file_on_the_file_s_line(demo):
    edit(demo.text, PROGRAM, lambda text: text + "\r\n" + SEED)
    with open(locate(demo.text, PROGRAM), "rb") as handle:
        body = handle.read().decode("utf-8").split(SEPARATOR)[1]
    in_body = body.split("\r\n").index(SEED) + 1

    outcome = demo.build(row("PRG_Demo", in_body, 1, "not declared"))

    assert not outcome.ok
    assert outcome.error == "the build reports 1 error(s)"
    assert outcome.data["diagnostics"] == [
        {"file": PROGRAM, "line": demo.line_of(PROGRAM, SEED), "column": 1,
         "code": None, "message": "not declared", "source": "ide"}]


def test_the_line_follows_the_file_on_disk_not_the_one_export_would_write(
        demo):
    first = demo.build(row("PRG_Demo", 3, 1)).data["diagnostics"][0]["line"]
    edit(demo.text, PROGRAM,
         lambda text: text.replace(SEPARATOR, "\r\n\r\n" + SEPARATOR))

    second = demo.build(row("PRG_Demo", 3, 1)).data["diagnostics"][0]["line"]

    assert second == first + 2


def test_without_the_file_the_line_is_the_one_an_export_would_write(demo):
    with_file = demo.build(row("PRG_Demo", 3, 1)).data["diagnostics"]
    os.remove(locate(demo.text, PROGRAM))

    assert demo.build(row("PRG_Demo", 3, 1)).data["diagnostics"] == with_file
    assert demo.build(row("PRG_Demo", 3, 1), text=False) \
        .data["diagnostics"] == with_file


@pytest.mark.parametrize("shown", ["FB_Motor", "fb_motor",
                                   "Demo\\Drive\\FB_Motor",
                                   "FB_Motor {Demo\\Drive}"])
def test_a_unit_in_a_namespace_is_found_however_the_view_names_it(
        demo, shown):
    found = demo.build(row(shown, 1, 5)).data["diagnostics"][0]

    assert found["file"] == MOTOR
    assert found["line"] == demo.line_of(
        MOTOR, "StartTimer(In := Enable, PT := StartDelay);")


def test_a_row_of_a_unit_the_text_does_not_hold_keeps_the_ide_s_terms(demo):
    outcome = demo.build(row("Program0", 2, 7, "a contact has no variable"),
                         row("", description="the task period is short"))

    assert outcome.data["diagnostics"] == [
        {"file": None, "line": 2, "column": 7, "code": None,
         "message": "Program0: a contact has no variable", "source": "ide"},
        {"file": None, "line": None, "column": None, "code": None,
         "message": "the task period is short", "source": "ide"}]


def test_a_row_with_no_place_names_the_file_and_no_line(demo):
    found = demo.build(row("PRG_Demo")).data["diagnostics"][0]

    assert (found["file"], found["line"], found["column"]) \
        == (PROGRAM, None, None)


def test_a_name_two_units_answer_to_is_not_guessed_at(tmp_path):
    project = built.project(program_root("Device", "C", [
        unit("FunctionBlock", "FB_Same", text="x;", namespace="A"),
        unit("FunctionBlock", "FB_Same", text="y;", namespace="B")]))
    held = tmp_path / "Line.smc2"
    held.write_bytes(b"PK")

    class Place:
        kind, path = where.FILE, str(held)

        def project(self):
            return project

    ide = FakeIde("Line")
    ide.built.update(errors=2, rows=[row("FB_Same", 1, 1),
                                     row("B\\FB_Same", 1, 1)])

    outcome = build_through(Place(), Helper(ide, Ide(4000, "Line")), None,
                            world(tmp_path))

    assert [(found["file"], found["message"])
            for found in outcome.data["diagnostics"]] \
        == [(None, "FB_Same: it is wrong"),
            ("POUs/Function Blocks/FB_Same.st", "it is wrong")]


def test_warnings_alone_leave_the_build_ok(demo):
    outcome = demo.build(row("PRG_Demo", 1, 1), warnings=1)

    assert outcome.ok
    assert (outcome.data["errors"], outcome.data["warnings"]) == (0, 1)
    assert len(outcome.data["diagnostics"]) == 1


def test_a_view_that_listed_fewer_rows_than_it_counts_is_said_so(demo):
    demo.ide.built["complete"] = False

    outcome = demo.build(row("PRG_Demo", 1, 1), errors=3)

    assert not outcome.ok and "3 error(s)" in outcome.error
    assert outcome.data["complete"] is False
    assert outcome.messages == [
        {"level": "warning", "text": "the IDE's build view counts 3 "
         "messages and listed 1; the others are not in diagnostics"}]


def test_a_rebuild_the_ide_refuses_is_the_helper_s_failure(demo):
    demo.ide.fail("rebuild", "timeout", "the build view did not settle")

    with pytest.raises(HelperFailed, match="did not settle") as refused:
        demo.build()

    assert refused.value.failure == "timeout"
    assert demo.ide.operations == ["save", "rebuild"]


LADDER = "POUs/Programs/Program0.ladder.txt"


def one_box(text):
    """The file with its section's second and later boxes cut off: a
    section of one box, as every section of a ladder unit seen in the
    field has (SPEC 9.1 F108)."""
    lines = text.split("\r\n")
    boxes = [number for number, line in enumerate(lines)
             if line.strip() == "[ST]"]
    return "\r\n".join(lines[:boxes[1]])


def test_a_row_of_a_ladder_section_of_one_box_points_into_the_box(demo):
    edit(demo.text, LADDER, one_box)
    with open(locate(demo.text, LADDER), "rb") as handle:
        lines = handle.read().decode("utf-8").split("\r\n")
    box = next(number for number, line in enumerate(lines, 1)
               if line.strip() == "[ST]")

    outcome = demo.build(row("Program0 Section0", 2, 5, "not BOOL"))

    assert outcome.data["diagnostics"] == [
        {"file": LADDER, "line": box + 2, "column": 5 + 8, "code": None,
         "message": "not BOOL", "source": "ide"}]


def test_a_row_of_a_ladder_section_without_its_rung_is_not_guessed_at(demo):
    outcome = demo.build(row("Program0 Section0", 2, 5, "not BOOL"))

    assert outcome.data["diagnostics"] == [
        {"file": None, "line": 2, "column": 5, "code": None,
         "message": "Program0 Section0: not BOOL", "source": "ide"}]


def boxes_of(demo):
    """The numbers of the lines `[ST]` of the demo's ladder file."""
    with open(locate(demo.text, LADDER), "rb") as handle:
        lines = handle.read().decode("utf-8").split("\r\n")
    return [number for number, line in enumerate(lines, 1)
            if line.strip() == "[ST]"]


def test_a_row_that_names_its_rung_points_into_that_rung_s_box(demo):
    """The demo's section has three rungs, a box each; the IDE numbers
    each box's lines from 1 and names the rung (SPEC 9.1 F112)."""
    boxes = boxes_of(demo)

    outcome = demo.build(
        row("Program0 Section0", 1, 15, "first", rung=0),
        row("Program0 Section0", 3, 17, "second", rung=1),
        row("Program0 Section0", 2, 18, "third", rung=2))

    assert [(found["file"], found["line"], found["column"], found["message"])
            for found in outcome.data["diagnostics"]] == [
        (LADDER, boxes[0] + 1, 15 + 8, "first"),
        (LADDER, boxes[1] + 3, 17 + 8, "second"),
        (LADDER, boxes[2] + 2, 18 + 8, "third")]


def test_a_row_of_a_rung_the_file_does_not_have_is_not_guessed_at(demo):
    outcome = demo.build(row("Program0 Section0", 2, 5, "not BOOL", rung=7))

    assert outcome.data["diagnostics"] == [
        {"file": None, "line": 2, "column": 5, "code": None,
         "message": "Program0 Section0: not BOOL", "source": "ide"}]


def test_a_row_of_a_rung_without_a_box_is_not_guessed_at(demo):
    edit(demo.text, LADDER, one_box)

    outcome = demo.build(row("Program0 Section0", 2, 5, "not BOOL", rung=1))

    assert outcome.data["diagnostics"][0]["file"] is None
