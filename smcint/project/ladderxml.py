"""Reader for the XML form of a ladder body (SPEC 5.1). Nothing writes one.

This form is an object graph as .NET's data contract serialiser writes it
with references kept: an object is written out where it is first met, under
an id, and is a reference to that id everywhere else, strings included. It
says the wiring outright and not where anything is drawn. A rung holds its
elements; an element holds its connection points; a point holds one edge,
and an edge has the point it comes from and the point it goes to
(SPEC 9.1 F61).

So the nets of smcint/project/ladder.py are here to be read, not worked
out: the two ends of an edge are one net, the points of a rail are one
net, and so are the points of a `Connection`, which is the junction this
form draws where wires fork or meet. A variable at a pin of a call is an
element of its own in the file, joined to the pin by an edge; here it is
the pin's value.

The text of an inline Structured Text box is not in the body. The box names
an entity beside the body, and `inline` is how the caller hands that
entity's payload over, by that name.
"""
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field

from smcint.project import body, ladder
from smcint.project.errors import CodecError
from smcint.project.ladder import Element, Pin, Rung

_SERIAL = "{http://schemas.microsoft.com/2003/10/Serialization/}"
_ID, _REFERENCE = _SERIAL + "Id", _SERIAL + "Ref"
_TYPE = "{http://www.w3.org/2001/XMLSchema-instance}type"

_RAILS = ("LeftPowerRail", "RightPowerRail")
_JUNCTION = "Connection"
_VARIABLE = "VariableElement"
_LABEL = "Label"
# What every element holds that is not content: its place in the graph.
_ALWAYS = {"Id", "ConnectionPoints"}
_CONTACT_MARKS = {"NormallyClosed": ladder.NEGATED,
                  "PositiveTransitionSensing": ladder.RISING,
                  "NegativeTransitionSensing": ladder.FALLING}
_COIL_MARKS = {"Negated": ladder.NEGATED, "Set": ladder.SET,
               "Reset": ladder.RESET,
               "PositiveTransitionSensing": ladder.RISING,
               "NegativeTransitionSensing": ladder.FALLING}
# A pin's flags, kept under the names the project gives them. The other
# things a pin holds are its name, its type and how it is laid out.
_PIN_FLAGS = ("IsInOut", "Negated", "RisingEdge", "FallingEdge", "Virtual",
              "IsUserCreatedPin")
_PIN_KEYS = {"Comment", "Id", "Edges", "IsInputConnection", "Name",
             "DataType", "PowerPin", "CommentRowHeight", *_PIN_FLAGS}


def decode(data, inline):
    """The rungs of a body in the XML form. `inline(name)` is the payload
    of the entity an inline box names, or None."""
    try:
        root = ET.fromstring(data.decode("utf-8-sig"))
    except (ET.ParseError, UnicodeDecodeError) as exc:
        raise CodecError("the ladder body is not XML: %s" % exc) from exc
    graph = _Graph(root, inline)
    return [_rung(graph, graph.real(node))
            for node in _held(root, "Elements")]


def inline_text(data):
    """The text of an inline box from its entity's payload."""
    if data is None:
        raise CodecError("the project holds no text for it")
    if body.is_protected(data):
        raise CodecError(ladder.PROTECTED)
    try:
        root = ET.fromstring(data.decode("utf-8-sig"))
    except (ET.ParseError, UnicodeDecodeError) as exc:
        raise CodecError("its text is not XML: %s" % exc) from exc
    for node in root.iter():
        if _local(node.tag) == "Text":
            return node.text or ""
    raise CodecError("its text is in a form that is not read")


@dataclass
class _Graph:
    """The document, with a way from a reference to what it refers to."""

    root: object
    inline: object
    by_id: dict = field(init=False)

    def __post_init__(self):
        self.by_id = {node.get(_ID): node for node in self.root.iter()
                      if node.get(_ID) is not None}

    def real(self, node):
        wanted = node.get(_REFERENCE)
        if wanted is None:
            return node
        if wanted not in self.by_id:
            raise CodecError("the ladder body refers to an object %s that "
                             "it does not hold" % wanted)
        return self.by_id[wanted]

    def said(self, node, tag):
        """The text under a tag, a reference followed; "" for none."""
        found = _child(node, tag)
        return "" if found is None else self.real(found).text or ""

    def identity(self, node):
        node = self.real(node)
        if node.get(_ID) is None:
            raise CodecError("the ladder body holds a connection point "
                             "with no id")
        return node.get(_ID)

    def points(self, element):
        return [self.real(point)
                for point in _held(element, "ConnectionPoints")]


def _local(tag):
    return tag.rpartition("}")[2]


def _child(node, tag):
    return next((child for child in node if _local(child.tag) == tag), None)


def _held(node, tag):
    found = _child(node, tag)
    return list(found) if found is not None else []


def _rung(graph, rung):
    members = [graph.real(node) for node in _held(rung, "Elements")]
    drawn = [node for node in members if node.get(_TYPE) is not None]
    nets, wiring = _wired(graph, drawn)
    nets.number(ladder.LEFT)
    made = [_element(graph, node, place, nets, wiring)
            for place, node in enumerate(drawn)
            if node.get(_TYPE) not in (*_RAILS, _JUNCTION, _VARIABLE, _LABEL)]
    elements, right = ladder.closed(made, nets.taken)
    labels = [graph.said(node, "LabelText") for node in drawn
              if node.get(_TYPE) == _LABEL]
    return Rung(comment=graph.said(rung, "Comment"),
                label=" ".join(labels), elements=elements, right=right)


@dataclass
class _Wiring:
    """For each connection point of a rung, the element that holds it and
    the point at the other end of its edge."""

    owners: dict = field(default_factory=dict)
    across: dict = field(default_factory=dict)


def _wired(graph, drawn):
    """The nets of a rung, and what its points belong and lead to."""
    nets, wiring = ladder.Nets(), _Wiring()
    for node in drawn:
        points = graph.points(node)
        names = [graph.identity(point) for point in points]
        wiring.owners.update((name, node) for name in names)
        kind = node.get(_TYPE)
        for name in names[1:] if kind == _JUNCTION else ():
            nets.join(names[0], name)
        for name in names if kind == _RAILS[0] else ():
            nets.join(ladder.LEFT, name)
        for point in points:
            for edge in _held(point, "Edges"):
                source, target = _ends(graph, graph.real(edge))
                nets.join(source, target)
                wiring.across.update({source: target, target: source})
    return nets, wiring


def _ends(graph, edge):
    ends = [_child(edge, "Source"), _child(edge, "Target")]
    if None in ends:
        raise CodecError("an edge of the ladder body has not two ends")
    return [graph.identity(end) for end in ends]


def _element(graph, node, place, nets, wiring):
    kind = node.get(_TYPE)
    fields = _BUILDERS.get(kind, _unknown)(graph, node, wiring)
    known = fields.pop("known") | _ALWAYS
    points = graph.points(node)
    power = fields.pop("power", points)
    return Element(
        source=_net(graph, nets, power, True, place),
        target=_net(graph, nets, power, False, place), place=(place, 0),
        comment=graph.said(node, "Comment"),
        extra=tuple("%s=%s" % (_local(child.tag),
                               graph.real(child).text or "")
                    for child in node
                    if _local(child.tag) not in known | {"Comment"}),
        **fields)


def _net(graph, nets, points, entering, place):
    """The net at the side of an element where power enters or leaves. An
    element with no point there gets a net of its own: nothing is wired to
    that side of it."""
    for point in points:
        if _is(point, "IsInputConnection") == entering:
            return nets.number(graph.identity(point))
    return nets.number(("no point", place, entering))


def _is(node, tag):
    found = _child(node, tag)
    return found is not None and found.text == "true"


def _marks(node, table):
    return tuple(mark for tag, mark in table.items() if _is(node, tag))


def _flags(node, tags):
    return tuple(tag for tag in tags if _is(node, tag))


def _contact(graph, node, _wiring):
    return {"kind": ladder.CONTACT, "name": graph.said(node, "Variable"),
            "marks": _marks(node, _CONTACT_MARKS),
            "known": {"Variable", *_CONTACT_MARKS}}


def _coil(graph, node, _wiring):
    return {"kind": ladder.COIL, "name": graph.said(node, "Variable"),
            "marks": _marks(node, _COIL_MARKS),
            "known": {"Variable", *_COIL_MARKS}}


def _function(graph, node, wiring):
    pins, power, notes = _pins(graph, node, wiring)
    flags = ("IsPolynomial", "IsUserDefinedType")
    return {"kind": ladder.FUNCTION, "name": graph.said(node, "Name"),
            "pins": pins, "power": power, "notes": notes,
            "flags": _flags(node, flags), "known": {"Name", *flags}}


def _function_block(graph, node, wiring):
    """`Name` is the instance and `Definition` the type: in every one read,
    the first was a variable of the unit (SPEC 9.1 F61)."""
    pins, power, notes = _pins(graph, node, wiring)
    flags = ("IsUserDefinedType",)
    return {"kind": ladder.FUNCTION_BLOCK,
            "name": graph.said(node, "Definition"),
            "instance": graph.said(node, "Name"), "pins": pins,
            "power": power, "notes": notes, "flags": _flags(node, flags),
            "known": {"Name", "Definition", *flags}}


def _inline(graph, node, _wiring):
    fields = {"kind": ladder.INLINE,
              "known": {"SourceEntityId", "Height", "Width"}}
    try:
        fields["text"] = inline_text(
            graph.inline(graph.said(node, "SourceEntityId")))
    except CodecError as exc:
        fields["notes"] = (str(exc),)
    return fields


def _jump(graph, node, _wiring):
    return {"kind": ladder.JUMP, "name": graph.said(node, "Label"),
            "known": {"Label"}}


def _unknown(_graph, node, _wiring):
    return {"kind": ladder.UNKNOWN, "name": node.get(_TYPE), "known": set()}


def _pins(graph, node, wiring):
    """A call's pins in the order it holds them, the two that carry the
    power, and what could not be said of the rest."""
    pins, power, notes = [], [], []
    for point in graph.points(node):
        name = graph.said(point, "Name")
        notes.extend("pin %s holds %s=%s, which is not understood"
                     % (name, _local(child.tag), graph.real(child).text or "")
                     for child in point
                     if _local(child.tag) not in _PIN_KEYS)
        value = None
        if _is(point, "PowerPin"):
            power.append(point)
        else:
            value = _wired_to(graph, point, wiring, name, notes)
        pins.append(Pin(name=name, value=value,
                        output=not _is(point, "IsInputConnection"),
                        flags=_flags(point, _PIN_FLAGS)))
    for entering, side in ((True, "in"), (False, "out")):
        count = sum(_is(point, "IsInputConnection") == entering
                    for point in power)
        if count != 1:
            notes.append("it has %d power pins going %s" % (count, side))
    return tuple(pins), power, tuple(notes)


def _wired_to(graph, point, wiring, name, notes):
    """What is written at a pin: the variable at the other end of its
    edge, and nothing for a pin with no edge."""
    across = wiring.across.get(graph.identity(point))
    if across is None:
        return ""
    other = wiring.owners.get(across)
    if other is not None and other.get(_TYPE) == _VARIABLE:
        return graph.said(other, "Variable")
    notes.append("pin %s is wired to something that is not a variable, "
                 "which is not shown" % name)
    return ""


_BUILDERS = {"Contact": _contact, "Coil": _coil, "FunctionElement": _function,
             "FunctionBlockElement": _function_block,
             "InlineStructuredTextModel": _inline, "Jump": _jump}
