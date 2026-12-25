"""The XML form of a ladder body, read into the same rungs (SPEC 5.1).

No fixture holds this form (tests/fixtures/README.md), so the bodies here
are written by hand the way the serialiser writes them: every object once,
under an id, and a reference to that id wherever else it stands, a pin of a
call defined inside the edge that reaches it and a string shared by whoever
holds an equal one.
"""
import itertools

import pytest

from smcint.project import ladderxml
from smcint.project.errors import CodecError
from smcint.sync import laddertext
from smcint.sync.export import export
from tests import built
from tests.built import entity, program_root, unit

HEAD = ('<LadderDiagram z:Id="1" xmlns:i="http://www.w3.org/2001/XMLSchema-'
        'instance" xmlns:z="http://schemas.microsoft.com/2003/10/'
        'Serialization/"><Elements>%s</Elements></LadderDiagram>')
PLAIN_TEXT = ('﻿<?xml version="1.0" encoding="utf-8"?><data>'
              "<StructuredText><Text>%s</Text></StructuredText></data>")

_ids = itertools.count(100)


def ref(tag, identity):
    return '<%s z:Ref="%s" i:nil="true" />' % (tag, identity)


def edge(source, target):
    """An edge between two points, each of which is defined elsewhere or
    handed in already written out."""
    ends = [end if end.startswith("<") else ref(tag, end)
            for tag, end in (("Source", source), ("Target", target))]
    return ('<ConnectionPointEdge z:Id="%d">%s%s</ConnectionPointEdge>'
            % (next(_ids), *ends))


def point(identity, entering, edges="", tag="ConnectionPoint", **pin):
    """A connection point. With `pin` fields it is the pin of a call."""
    typed = ' i:type="FunctionConnectionPoint"' if pin else ""
    fields = "".join("<%s>%s</%s>" % (name, value, name)
                     for name, value in pin.items())
    return ('<%s z:Id="%s"%s><Edges>%s</Edges><IsInputConnection>%s'
            "</IsInputConnection>%s</%s>"
            % (tag, identity, typed, edges, str(entering).lower(), fields,
               tag))


def element(kind, points, **fields):
    inner = "".join("<%s>%s</%s>" % (name, value, name)
                    for name, value in fields.items())
    return ('<DiagramElement z:Id="%d" i:type="%s">%s<ConnectionPoints>%s'
            "</ConnectionPoints></DiagramElement>"
            % (next(_ids), kind, inner, "".join(points)))


def rung(*elements, comment=""):
    return ('<DiagramElement z:Id="%d" i:type="Rung"><Comment z:Id="%d">%s'
            "</Comment><Elements>%s</Elements><RungNumber>0</RungNumber>"
            "</DiagramElement>" % (next(_ids), next(_ids), comment,
                                   "".join(elements)))


def body(*rungs):
    return (HEAD % "".join(rungs)).encode("utf-8")


def text(data, inline=lambda name: None):
    lines, _problems = laddertext.render(ladderxml.decode(data, inline))
    return lines


def problems(data, inline=lambda name: None):
    _lines, found = laddertext.render(ladderxml.decode(data, inline))
    return found


def latch():
    """Start, or the lamp itself while Stop is not pressed, lights the lamp
    and starts a timer whose time is written at its pin."""
    return rung(
        element("LeftPowerRail", [point("L1", False, edge("L1", "a-in")),
                                  point("L2", False, edge("L2", "b-in"))]),
        element("Contact", [point("a-in", True), point("a-out", False, edge(
            "a-out", "j-in1"))], Variable="Start"),
        element("Contact", [point("b-in", True), point("b-out", False, edge(
            "b-out", "c-in"))], Variable="Lamp"),
        element("Contact", [point("c-in", True), point("c-out", False, edge(
            "c-out", "j-in2"))], Variable="Stop", NormallyClosed="true"),
        element("Connection", [
            point("j-in1", True), point("j-in2", True),
            point("j-out1", False, edge("j-out1", "q-in")),
            point("j-out2", False, edge("j-out2", "t-in"))]),
        element("Coil", [point("q-in", True), point("q-out", False, edge(
            "q-out", "R1"))], Variable="Lamp", Set="true"),
        element("VariableElement", [point("v-out", False, edge(
            "v-out", point("t-pt", True, tag="Target", Name="PT",
                           DataType="TIME", PowerPin="false")))],
            Variable="T#3S"),
        element("FunctionBlockElement", [
            point("t-in", True, Name="In", PowerPin="true"),
            ref("ConnectionPoint", "t-pt"),
            point("t-q", False, edge("t-q", "R2"), Name="Q",
                  PowerPin="true"),
            point("t-et", False, edge("t-et", "w-in"), Name="ET",
                  PowerPin="false", IsInOut="true")],
            Name="Delay", Definition="TON", IsUserDefinedType="false"),
        element("VariableElement", [point("w-in", True)], Variable=""),
        element("RightPowerRail", [point("R1", True), point("R2", True)]),
        comment="start and hold")


def test_edges_junctions_and_rails_are_the_wiring():
    assert text(body(latch())) == [
        "", "RUNG 0", "    // start and hold",
        "    BRANCH",
        "        | | Start",
        "    BRANCH",
        "        | | Lamp",
        "        |/| Stop",
        "    END_BRANCH",
        "    BRANCH",
        "        (S) Lamp",
        "    BRANCH",
        "        [FB] TON Delay",
        "            In := <power>",
        "            PT := T#3S",
        "            Q => <power>",
        "            ET => [IsInOut]",
        "    END_BRANCH"]
    assert problems(body(latch())) == []


def test_a_string_two_things_share_is_read_at_both():
    shared = rung(
        element("LeftPowerRail", [point("L", False, edge("L", "a"))]),
        ('<DiagramElement z:Id="50" i:type="Contact"><Variable z:Id="51">'
         "Ready</Variable><ConnectionPoints>%s%s</ConnectionPoints>"
         "</DiagramElement>" % (point("a", True), point(
             "a2", False, edge("a2", "b")))),
        ('<DiagramElement z:Id="52" i:type="Coil">%s<ConnectionPoints>%s%s'
         "</ConnectionPoints></DiagramElement>"
         % (ref("Variable", 51), point("b", True), point("b2", False))))

    assert text(body(shared))[2:] == ["    | | Ready", "    ( ) Ready"]


def test_the_text_of_an_inline_box_comes_from_the_entity_it_names():
    boxed = rung(
        element("LeftPowerRail", [point("L", False, edge("L", "s"))]),
        element("InlineStructuredTextModel", [point("s", True),
                                              point("s2", False)],
                SourceEntityId="box-1", Height="40", Width="300"))
    payloads = {"box-1": (PLAIN_TEXT % "a := 1;&#xD;\nb := 2;").encode()}

    assert text(body(boxed), payloads.get)[2:] == [
        "    [ST]", "        a := 1;", "        b := 2;"]
    assert problems(body(boxed), payloads.get) == []


@pytest.mark.parametrize("payload, said", [
    (None, "the project holds no text for it"),
    (built.PROTECTED.encode(), "its text is protected"),
    (b"<data><Other /></data>", "its text is in a form that is not read"),
])
def test_an_inline_box_whose_text_cannot_be_shown_says_why(payload, said):
    boxed = rung(element("InlineStructuredTextModel", [
        point("s", True), point("s2", False)], SourceEntityId="box-1"))

    assert text(body(boxed), {"box-1": payload}.get)[2:] == [
        "    NET n1 -> right", "        [ST]", "            ? " + said]
    assert problems(body(boxed), {"box-1": payload}.get) == [
        "rung 0: [ST]: " + said]


def test_a_jump_and_the_label_of_a_rung():
    jumping = rung(
        element("LeftPowerRail", [point("L", False, edge("L", "a"))]),
        element("Contact", [point("a", True), point("a2", False, edge(
            "a2", "j"))], Variable="Again"),
        element("Jump", [point("j", True)], Label="Retry"),
        element("Label", [], LabelText="Start"))

    assert text(body(jumping))[1:] == ["RUNG 0 Start", "    | | Again",
                                       "    [JUMP] Retry"]


def test_an_element_of_an_unknown_type_and_an_unknown_field_are_named():
    odd = rung(
        element("LeftPowerRail", [point("L", False, edge("L", "a"))]),
        element("Contact", [point("a", True), point("a2", False, edge(
            "a2", "z"))], Variable="A", Glow="3"),
        element("Timeline", [point("z", True), point("z2", False)]))

    assert text(body(odd))[2:] == ["    | | A", "        ? Glow=3",
                                   "    [?] Timeline"]
    assert problems(body(odd)) == [
        "rung 0: Glow=3 of | | A is not understood",
        "rung 0: an element of type Timeline is not understood"]


@pytest.mark.parametrize("broken", [
    b"<LadderDiagram><Elements>", b"\xff\xfe<x/>",
    body(rung(element("Contact", [ref("ConnectionPoint", "nowhere")]))),
    body(rung(element("Contact", [point("a", True, edge(
        "a", "<Source />").replace("<Target", "<Other"))])))])
def test_a_body_that_is_not_what_the_ide_writes_is_refused(broken):
    with pytest.raises(CodecError):
        ladderxml.decode(broken, lambda name: None)


def test_export_writes_such_a_unit_out_with_its_inline_text(tmp_path):
    boxed = rung(
        element("LeftPowerRail", [point("L", False, edge("L", "s"))]),
        element("InlineStructuredTextModel", [point("s", True),
                                              point("s2", False)],
                SourceEntityId="box-1"))
    project = built.project(program_root("Device", "C", [
        unit("Program", "Main"),
        entity("FunctionBlock", "Ladder", "Old", children=[
            entity("Variables", "Ladder", "v", payload=built.table()),
            entity("PouBody", "Ladder", "Section0",
                   payload=body(boxed).decode(), children=[
                       entity("Inline", "StructuredText", "box-1",
                              payload=PLAIN_TEXT % "Run := TRUE;")])])]))

    outcome = export(project, str(tmp_path))

    with open(tmp_path / "POUs" / "Function Blocks" / "Old.ladder.txt",
              "rb") as handle:
        written = handle.read().decode("utf-8")
    assert outcome.ok and outcome.data["placeholders"] == []
    assert written.endswith("SECTION Section0\r\n\r\nRUNG 0\r\n    [ST]\r\n"
                            "        Run := TRUE;\r\n")
