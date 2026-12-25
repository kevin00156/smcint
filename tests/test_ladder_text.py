"""A ladder body read and written out as text for reading (SPEC 4.4, 5.1).

The rules for what a rung's cells are wired to (SPEC 9.1 F60) were read off
the fixtures' own rungs, whose comments say what each does; the first tests
here hold the reader to those rungs. The rest are rungs built in memory, one
for each thing a rung can hold, and the two things that must never happen in
silence: an element left out, and one the reader does not know.
"""
import json
from collections import Counter

import pytest

from smcint.project import ladder
from smcint.project.errors import CodecError
from smcint.sync import laddertext
from tests.projects import FIXTURES, open_project

SMALLEST = next(path for path in FIXTURES if "苗中" in path)
SIXTEEN = next(path for path in FIXTURES if "第16題" in path)


def body(*rungs):
    return "\r\n".join(json.dumps(rung, ensure_ascii=False)
                       for rung in rungs).encode("utf-8")


def rung(*cells, wires=(), **more):
    return {"CLs": list(cells), "VLs": list(wires), **more}


def cell(kind, column=0, line=0, **more):
    placed = {key: number for key, number in (("X", column), ("Y", line))
              if number}
    return {"__type": kind, **more, **placed}


def contact(name, column=0, line=0, **more):
    return cell("LD", column, line, Var=name, **more)


def coil(name, column=0, line=0, **more):
    return cell("ST", column, line, Var=name, **more)


def down(column, line=0):
    return {key: number for key, number in (("X", column), ("Y", line))
            if number}


def text(*rungs):
    lines, _problems = laddertext.render(ladder.decode(body(*rungs)))
    return lines


def problems(*rungs):
    _lines, found = laddertext.render(ladder.decode(body(*rungs)))
    return found


def shown(path, section, number):
    """One rung of a fixture's ladder section, as its rendered lines."""
    project = open_project(path)
    data = next(project.payload(entity) for entity in project.top.walk()
                if entity.type == "PouBody" and entity.name == section)
    lines, _problems = laddertext.render(ladder.decode(data))
    starts = [at for at, line in enumerate(lines) if line.startswith("RUNG ")]
    ends = [at - 1 for at in starts[1:]] + [len(lines)]
    return lines[starts[number]:ends[number]]


def test_elements_side_by_side_are_in_series():
    assert text(rung(contact("Start"), contact("Guard", 1, Not=True),
                     coil("Run", 2))) == [
        "", "RUNG 0", "    | | Start", "    |/| Guard", "    ( ) Run"]


def test_rows_joined_before_an_element_are_branches_that_meet():
    """The fixture's own latch: PB1 or PB2, or the lamp itself while PB0
    is not pressed."""
    assert shown(SMALLEST, "第一題", 2) == [
        "RUNG 2",
        "    // 按下PB1「或」PB2，PL2 ON住，直至按下PB0後 PL2熄滅",
        "    BRANCH",
        "        | | PB1",
        "    BRANCH",
        "        | | PB2",
        "    BRANCH",
        "        | | PL2",
        "        |/| PB0",
        "    END_BRANCH",
        "    ( ) PL2"]


def test_rows_joined_after_an_element_are_branches_to_the_right_rail():
    """The fixture's rung that sets three lamps from one button."""
    assert shown(SMALLEST, "第一題", 3) == [
        "RUNG 3",
        "    // 若按下PB3，PL0~PL2皆亮，反之由上三條件控制",
        "    | | PB3",
        "    BRANCH",
        "        (S) PL0",
        "    BRANCH",
        "        (S) PL1",
        "    BRANCH",
        "        (S) PL2",
        "    END_BRANCH"]


def test_a_branch_can_fork_again():
    lines = shown(SMALLEST, "第二題", 0)

    assert lines[6:13] == [
        "    | | PB5",
        "    BRANCH",
        "        ( ) PL5",
        "    BRANCH",
        "        [FB] TON T1",
        "            In := <power>",
        "            PT := T#1S"]
    assert lines[-3:] == ["            END_BRANCH", "        END_BRANCH",
                          "    END_BRANCH"]


def test_a_call_shows_every_pin_and_where_the_power_goes_through():
    assert shown(SMALLEST, "第三題", 0)[-6:] == [
        "    [FB] TOF 延遲關閉水龍頭",
        "        In := <power>",
        "        PT := T#3S",
        "        Q => <power>",
        "        ET =>",
        "    ( ) 自動感應式水龍頭"]


def test_a_rung_comment_of_several_lines_is_a_comment_line_each():
    assert shown(SMALLEST, "第三題", 0)[1:4] == [
        "    // 當碰到「水龍頭前光電開關(PB10)」時，「自動感應式水龍頭(PL10)」"
        "立即ON，開始出水",
        "    // 且當「水龍頭前光電開關(PB10)」關閉超過2秒後，「自動感應式"
        "水龍頭(PL10)」OFF(斷水)，反之持續ON",
        "    // (學習TOF方塊)"]


def test_an_inline_structured_text_box_is_shown_as_its_text():
    lines = shown(SIXTEEN, "Section0", 0)

    assert lines[:2] == ["RUNG 0", "    [ST]"]
    assert lines[2].startswith("        機械原點:=NOT M1P AND A0")


def test_a_function_and_an_edge_contact_from_the_fixture():
    assert shown(SIXTEEN, "Section0", 2) == [
        "RUNG 2", "    |P| 機械原點", "    [F] MOVE", "        EN := <power>",
        "        In := 0", "        ENO => <power>", "        Out => iStep"]


def test_a_call_nobody_filled_in_is_still_there():
    """The fixture that does not build holds a function and a function
    block with no name, each a box on the rung."""
    lines = shown(SIXTEEN, "Section0", 3)
    at = lines.index("    [F]")

    assert lines[at:at + 6] == ["    [F]", "        := <power>",
                                "        => <power>", "    [FB]",
                                "        := <power>", "        => <power>"]


def ladder_bodies():
    for path in FIXTURES:
        project = open_project(path)
        for entity in project.top.walk():
            if entity.type == "PouBody" and entity.subtype == "Ladder":
                yield project.payload(entity)


def test_every_element_of_every_fixture_is_read_and_shown():
    """Nothing drawn on a rung is lost on the way to the text: each cell
    that is not a wire is an element, and each element's line is there."""
    rungs = 0
    for data in ladder_bodies():
        drawn = [json.loads(line) for line
                 in data.decode("utf-8-sig").splitlines()]
        for row, read in zip(drawn, ladder.decode(data), strict=True):
            lines, found = laddertext.render([read])
            shown = Counter(line.strip() for line in lines)
            wanted = Counter(laddertext._title(element)
                             for element in read.elements)
            assert len(read.elements) == sum(
                cell["__type"] != "HL" for cell in row["CLs"])
            assert all(shown[title] >= count
                       for title, count in wanted.items())
            assert found == []
            assert not any(line.lstrip().startswith("NET ") for line in lines)
            rungs += 1
    assert rungs == 39


@pytest.mark.parametrize("flags, shown", [
    ({}, "| | A"), ({"Not": True}, "|/| A"), ({"Up": True}, "|P| A"),
    ({"Dwn": True}, "|N| A"), ({"Not": True, "Up": True}, "|/P| A")])
def test_a_contact_is_drawn_with_its_marks(flags, shown):
    assert text(rung(contact("A", **flags)))[2] == "    " + shown


@pytest.mark.parametrize("flags, shown", [
    ({}, "( ) Q"), ({"Not": True}, "(/) Q"), ({"S": True}, "(S) Q"),
    ({"RS": True}, "(R) Q"), ({"Up": True}, "(P) Q")])
def test_a_coil_is_drawn_with_its_marks(flags, shown):
    assert text(rung(contact("A"), coil("Q", 1, **flags)))[3] \
        == "    " + shown


def test_a_wire_carries_a_row_across_its_cell():
    """A contact bypassed on the row below: either way reaches the coil."""
    assert text(rung(contact("A"), contact("B", 1), contact("C", line=1),
                     cell("HL", 1, 1), coil("Q", 2),
                     wires=[down(2)])) == [
        "", "RUNG 0", "    BRANCH", "        | | A", "        | | B",
        "    BRANCH", "        | | C", "    END_BRANCH", "    ( ) Q"]


def test_flags_of_a_call_and_of_its_pins_keep_the_names_the_project_has():
    call = cell("FB", Name="Axis", Var="Lift", UD=True, EC="see drawing 4",
                In=[{"__type": "PF", "Arg": "EN", "Up": True},
                    {"__type": "PRM", "Arg": "Ref", "Var": "X", "IO": True},
                    {"__type": "PRM", "Arg": "Hold", "Var": "h", "Not": True}],
                Out=[{"__type": "PF", "Arg": "ENO"},
                     {"__type": "PRM", "Arg": "Ref", "Var": "", "IO": True}])

    assert text(rung(call))[2:] == [
        "    [FB] Axis Lift [UD]",
        "        // see drawing 4",
        "        EN := <power> [Up]",
        "        Ref := X [IO]",
        "        Hold := h [Not]",
        "        ENO => <power>",
        "        Ref => [IO]"]


def test_a_rung_label_stands_on_the_rung_line():
    assert text(rung(contact("A"), Label="Retry", LI=2))[1] == "RUNG 0 Retry"


def test_an_empty_rung_and_an_empty_body_are_not_errors():
    assert text(rung()) == ["", "RUNG 0"]
    assert laddertext.render(ladder.decode(b"")) == ([], [])


def test_inline_text_keeps_its_lines_and_its_tabs():
    box = cell("IST", TXT="IF a THEN\r\n\tb := 1;\r\n\r\nEND_IF;\r\n",
               EID="0", H=1.5, W=2)

    assert text(rung(box))[2:] == ["    [ST]", "        IF a THEN",
                                   "        \tb := 1;", "",
                                   "        END_IF;"]


def test_a_protected_inline_box_keeps_its_text_to_itself():
    """The cell may hold text all the same; its author locked the box."""
    box = cell("IST", TXT="Secret := 42;", EID="box-1")
    rungs = ladder.decode(body(rung(contact("A"), dict(box, X=1))),
                          protected=lambda name: name == "box-1")

    lines, found = laddertext.render(rungs)

    assert lines[2:] == ["    | | A", "    [ST]",
                         "        ? its text is protected"]
    assert found == ["rung 0: [ST]: its text is protected"]


def test_wiring_that_is_not_series_and_parallel_is_written_net_by_net():
    """A feeds both coils, B feeds only the second: the wire from A down
    to the second row is a bridge, and no nesting of branches says it."""
    bridged = rung(contact("A"), coil("X", 2), cell("HL", 1),
                   contact("D", 1, 1), contact("B", line=2), cell("HL", 1, 2),
                   coil("Y", 2, 1), wires=[down(1), down(2, 1)])

    lines = text(bridged)

    assert lines[2] == "    NET left -> n1"
    assert sorted(line.strip() for line in lines if "NET" in line) == [
        "NET left -> n1", "NET left -> n3", "NET n1 -> n3",
        "NET n1 -> right", "NET n3 -> right"]
    assert sorted(line.strip() for line in lines
                  if line.startswith("        ")) == [
        "( ) X", "( ) Y", "| | A", "| | B", "| | D"]
    assert problems(bridged) == []


def test_an_element_of_an_unknown_type_is_shown_and_named():
    odd = rung(contact("A"), cell("ZZ", 1, Var="what"), coil("Q", 2))

    assert text(odd)[2:] == ["    | | A", "    [?] ZZ",
                             '        ? Var="what"', "    ( ) Q"]
    assert problems(odd) == [
        "rung 0: an element of type ZZ is not understood",
        'rung 0: Var="what" of [?] ZZ is not understood']


def test_a_key_the_reader_has_no_meaning_for_is_shown_and_named():
    odd = rung(contact("A", Glow=3), coil("Q", 1, Dwn=True), Mood="calm")

    assert text(odd)[2:] == ['    ? Mood="calm"', "    | | A",
                             "        ? Glow=3", "    ( ) Q",
                             "        ? Dwn=true"]
    assert problems(odd) == ['rung 0: Mood="calm" is not understood',
                             "rung 0: Glow=3 of | | A is not understood",
                             "rung 0: Dwn=true of ( ) Q is not understood"]


def test_a_key_on_a_wire_is_named_as_well():
    odd = rung(contact("A"), cell("HL", 1, Bold=True), coil("Q", 2),
               wires=[{"X": 1, "Dash": 2}])

    assert text(odd)[2:] == ["    ? Bold=true", "    ? Dash=2", "    | | A",
                             "    ( ) Q"]
    assert problems(odd) == ["rung 0: Bold=true is not understood",
                             "rung 0: Dash=2 is not understood"]


def test_a_call_with_two_power_pins_on_a_side_says_so():
    call = cell("F", Name="Odd", In=[{"__type": "PF", "Arg": "EN"},
                                     {"__type": "PF", "Arg": "EN2"}],
                Out=[{"__type": "PF", "Arg": "ENO"}])

    assert text(rung(call))[-1] \
        == "        ? it has 2 power pins on its In side"
    assert problems(rung(call)) == [
        "rung 0: [F] Odd: it has 2 power pins on its In side"]


@pytest.mark.parametrize("broken", [
    b"{ not json", b"[1, 2]", b'{"CLs": 3}', b'{"CLs": [3]}',
    b'{"CLs": [{"__type": "LD", "X": "left"}]}', b"\xff\xfe"])
def test_a_body_that_is_not_what_the_ide_writes_is_refused(broken):
    with pytest.raises(CodecError):
        ladder.decode(broken)
