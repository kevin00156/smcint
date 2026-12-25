"""Reader for a ladder body (SPEC 5.1). Nothing here writes one.

A body is its rungs. Whichever of the two forms it is stored in, a rung is
read into the same thing: its *elements* (contacts, coils, function and
function block calls, inline Structured Text boxes) and the *nets* they sit
between. A net is everything joined by wire, and is a number; an element
takes power from its `source` net and hands it to its `target` net. The left
rail is one net and the right rail another.

The form the IDE writes today is one JSON object a line, a rung each, and it
says where each element is drawn and not what it is wired to: a cell of a
grid, column `X` and row `Y`, either left out when 0. What joins the cells
was read off rungs whose comment says what they do (SPEC 9.1 F60):

- an element in cell (X, Y) reaches from the left edge of that cell to the
  left edge of cell (X + 1, Y);
- `HL` is a wire across its cell;
- an entry of `VLs` at (X, Y) is a wire down the left edge of column X, from
  row Y to row Y + 1;
- the left edge of column 0 is the left rail, in every row;
- whatever an element hands power to that nothing takes it from is the
  right rail.

The other form is XML and says the wiring outright
(smcint/project/ladderxml.py).

An inline Structured Text box holds its text in its cell. It also names an
entity beside the body, and where that entity holds ciphertext the box is
one its author protected: its text is then not handed on, whatever the cell
holds (SPEC 9.1 F60).

Nothing is dropped in silence. A key this reader has no meaning for goes
into the element's `extra` as it was written, what it can only describe
goes into the element's `notes`, and an element of a type it does not know
becomes an `UNKNOWN` element under that type's name; whoever renders the
rung shows all three and names them (SPEC D7).
"""
import json
from dataclasses import dataclass, replace

from smcint.project.errors import CodecError

CONTACT = "contact"
COIL = "coil"
FUNCTION = "function"
FUNCTION_BLOCK = "function_block"
INLINE = "inline_st"
JUMP = "jump"
UNKNOWN = "unknown"

NEGATED = "negated"
RISING = "rising"
FALLING = "falling"
SET = "set"
RESET = "reset"

LEFT = 0
PROTECTED = "its text is protected"

_WIRE = "HL"
_INLINE = "IST"
# What says where a thing is drawn or in what order it was serialised.
_PLACING = {"__type", "X", "Y", "Ix"}
_CONTACT_MARKS = {"Not": NEGATED, "Up": RISING, "Dwn": FALLING}
_COIL_MARKS = {"Not": NEGATED, "S": SET, "RS": RESET, "Up": RISING}
# Keys of a rung that number its parts in the same run as `Ix` does.
_RUNG_KEYS = {"CLs", "VLs", "CMT", "Label", "LRI", "RRI", "LI"}
# A pin's own flags are kept under the names the project gives them.
_PIN_FLAGS = {"PF": ("Up",), "PRM": ("IO", "Not", "Up")}
_PIN_KEYS = {"__type", "Arg", "Var", "Type", "Ix"}


@dataclass(frozen=True)
class Pin:
    """One pin of a call. `value` is what is written at it, and None for
    the pin the power flows through."""

    name: str
    value: str | None
    output: bool
    flags: tuple = ()


@dataclass(frozen=True)
class Element:
    """`name` is the variable of a contact or coil, the function or the
    function block type of a call, the label a jump goes to, and the type
    name of an unknown element."""

    kind: str
    source: int
    target: int
    place: tuple
    name: str = ""
    instance: str = ""
    marks: tuple = ()
    flags: tuple = ()
    pins: tuple = ()
    text: str = ""
    comment: str = ""
    extra: tuple = ()
    notes: tuple = ()


@dataclass(frozen=True)
class Rung:
    comment: str
    label: str
    elements: tuple
    right: int
    extra: tuple = ()


def is_xml(data):
    return data.lstrip(b"\xef\xbb\xbf \t\r\n").startswith(b"<")


def decode(data, protected=lambda name: False):
    """The rungs of a body in the JSON form. `protected(name)` says whether
    the entity an inline box names holds protected text."""
    try:
        rows = [json.loads(line) for line
                in data.decode("utf-8-sig").splitlines() if line.strip()]
    except (UnicodeDecodeError, ValueError) as exc:
        raise CodecError("the ladder body is not a JSON object a line: %s"
                         % exc) from exc
    return [_rung(row, protected) for row in rows]


def closed(elements, taken):
    """The elements with every loose end on one net, and that net: the
    right rail. `taken` is the first number no net has yet."""
    sources = {element.source for element in elements}
    loose = {element.target for element in elements} - sources
    return tuple(replace(element, target=taken) if element.target in loose
                 else element for element in elements), taken


def _rung(row, protected):
    if not isinstance(row, dict):
        raise CodecError("a rung of the ladder body is not a JSON object")
    cells, down = _list(row, "CLs"), _list(row, "VLs")
    across = [cell for cell in cells if cell.get("__type") == _WIRE]
    nets = Nets()
    for wire in across:
        nets.join(_at(wire), _right_of(wire))
    for wire in down:
        column, line = _at(wire)
        nets.join((column, line), (column, line + 1))
    for line in range(max([_at(cell)[1] for cell in cells + down],
                          default=0) + 2):
        nets.join((0, 0), (0, line))
    nets.number((0, 0))
    drawn = sorted((cell for cell in cells if cell not in across),
                   key=lambda cell: _at(cell)[::-1])
    elements, right = closed([_element(cell, nets, protected)
                              for cell in drawn], nets.taken)
    return Rung(comment=_text(row, "CMT"), label=_text(row, "Label"),
                elements=elements, right=right,
                extra=_extra(row, _RUNG_KEYS) + tuple(
                    item for wire in across + down
                    for item in _extra(wire, _PLACING)))


class Nets:
    """Points joined by wire into nets, and a number for each net: the
    first one asked for is 0, and so on."""

    def __init__(self):
        self._parent = {}
        self._numbers = {}

    @property
    def taken(self):
        return len(self._numbers)

    def join(self, one, other):
        self._parent[self._find(one)] = self._find(other)

    def number(self, point):
        return self._numbers.setdefault(self._find(point),
                                        len(self._numbers))

    def _find(self, point):
        while self._parent.setdefault(point, point) != point:
            point = self._parent[point]
        return point


def _list(row, key):
    held = row.get(key, [])
    if not isinstance(held, list) or not all(isinstance(item, dict)
                                             for item in held):
        raise CodecError("%s of a rung is not a list of objects" % key)
    return held


def _at(cell):
    place = cell.get("X", 0), cell.get("Y", 0)
    if not all(isinstance(number, int) and number >= 0 for number in place):
        raise CodecError("a cell of a rung is not at a column and a row")
    return place


def _right_of(cell):
    column, line = _at(cell)
    return column + 1, line


def _text(row, key):
    value = row.get(key, "")
    return value if isinstance(value, str) else json.dumps(value)


def _extra(raw, known):
    """What the reader has no meaning for, as `key=value`."""
    return tuple("%s=%s" % (key, json.dumps(value, ensure_ascii=False))
                 for key, value in raw.items() if key not in known)


def _marks(cell, table):
    """The marks a cell is flagged with, and its keys that are spoken for."""
    return (tuple(table[key] for key in _flags(cell, table)),
            _switches(cell, table))


def _flags(raw, names):
    """The flags that are set, by the name the project has for each."""
    return tuple(name for name in names if raw.get(name) is True)


def _switches(raw, names):
    """The flags' keys that hold a flag. A flag is a key with true or
    false; any other value under it is not one this reader knows, and is
    left for `extra`."""
    return {name for name in names if isinstance(raw.get(name), bool)}


def _element(cell, nets, protected):
    kind = cell.get("__type")
    build = _BUILDERS.get(kind, _unknown)
    place = _at(cell)
    fields = build(cell)
    if kind == _INLINE and protected(cell.get("EID")):
        fields.update(text="", notes=(PROTECTED,))
    known = fields.pop("known") | _PLACING
    return Element(source=nets.number(place),
                   target=nets.number(_right_of(cell)), place=place[::-1],
                   extra=fields.pop("extra", ()) + _extra(cell, known),
                   **fields)


def _contact(cell):
    marks, known = _marks(cell, _CONTACT_MARKS)
    return {"kind": CONTACT, "name": _text(cell, "Var"), "marks": marks,
            "known": known | {"Var", "Id"}}


def _coil(cell):
    marks, known = _marks(cell, _COIL_MARKS)
    return {"kind": COIL, "name": _text(cell, "Var"), "marks": marks,
            "known": known | {"Var", "Id"}}


def _function(cell):
    pins, extra, notes = _pins(cell)
    return {"kind": FUNCTION, "name": _text(cell, "Name"), "pins": pins,
            "flags": _flags(cell, ("PL",)), "extra": extra, "notes": notes,
            "known": {"Name", "In", "Out", "Id"} | _switches(cell, ("PL",))}


def _function_block(cell):
    pins, extra, notes = _pins(cell)
    return {"kind": FUNCTION_BLOCK, "name": _text(cell, "Name"),
            "instance": _text(cell, "Var"), "pins": pins,
            "flags": _flags(cell, ("UD",)), "comment": _text(cell, "EC"),
            "extra": extra, "notes": notes,
            "known": {"Name", "Var", "In", "Out", "EC"}
            | _switches(cell, ("UD",))}


def _inline(cell):
    return {"kind": INLINE, "text": _text(cell, "TXT"),
            "known": {"TXT", "EID", "H", "W"}}


def _unknown(cell):
    return {"kind": UNKNOWN, "name": str(cell.get("__type")), "known": set()}


def _pins(cell):
    """A call's pins, inputs first, what of them was not understood, and
    what is to be said of them."""
    pins, extra, notes = [], [], []
    for output, side in ((False, "In"), (True, "Out")):
        held = cell.get(side, [])
        if not isinstance(held, list):
            extra.append("%s=%s" % (side, json.dumps(held)))
            continue
        made = [_pin(raw, output, side, extra) for raw in held]
        pins.extend(pin for pin in made if pin is not None)
        power = sum(pin.value is None for pin in made if pin is not None)
        if power != 1:
            notes.append("it has %d power pins on its %s side"
                         % (power, side))
    return tuple(pins), tuple(extra), tuple(notes)


def _pin(raw, output, side, extra):
    kind = raw.get("__type") if isinstance(raw, dict) else None
    if kind not in _PIN_FLAGS:
        extra.append("%s pin=%s" % (side, json.dumps(raw,
                                                     ensure_ascii=False)))
        return None
    name = _text(raw, "Arg")
    extra.extend("%s pin %s: %s" % (side, name, item) for item
                 in _extra(raw, _PIN_KEYS | _switches(raw, _PIN_FLAGS[kind])))
    return Pin(name=name, value=None if kind == "PF" else _text(raw, "Var"),
               output=output, flags=_flags(raw, _PIN_FLAGS[kind]))


_BUILDERS = {"LD": _contact, "ST": _coil, "F": _function,
             "FB": _function_block, _INLINE: _inline}
