"""The lines every file of the text tree is made of (SPEC 4.4, 9.3).

A pragma line, and the line that declares one variable or one member. Both
are written here and read back here, so that the two directions cannot drift
apart: `export` checks each file it writes by reading it back, and a line
that would not survive is a unit left out by name (SPEC D7) instead of a
field lost in silence.
"""
import re

from smcint.sync.errors import TextError

EOL = "\r\n"
INDENT = "    "
PRAGMA = "//% smcint."
COMMENT = "//"

_PRAGMA = re.compile(r"\s*//%\s*smcint\.([A-Za-z_]+)=(.*)$")
_NAME = re.compile(r"\s*([^\s:;]+)\s*")
_AT = re.compile(r"AT\s+")
# An address is closed by a colon with a space on each side, because the
# addresses the IDE assigns have colons of their own (`MC://_MC_AX[0]`).
_ADDRESS_END = " : "
_QUOTES = "'\""
_QUOTE_ESCAPE = "$"


class Reader:
    """The lines of a file, numbered from one, blank ones skipped."""

    def __init__(self, text):
        self._lines = unix(text).split("\n")
        self._at = 0

    @property
    def number(self):
        """The number of the line `next` last returned."""
        return self._at

    def next(self):
        """The next line that is not blank, or None at the end."""
        while self._at < len(self._lines):
            self._at += 1
            if self._lines[self._at - 1].strip():
                return self._lines[self._at - 1]
        return None

    def back(self):
        self._at -= 1

    def fail(self, problem):
        return TextError(self._at, problem)


def unix(text):
    """The text with one kind of line end, and no byte order mark.

    A file of the text tree has been through git and through an editor, and
    either may have rewritten its line ends or put a mark in front.
    """
    return (text.removeprefix("﻿").replace("\r\n", "\n")
            .replace("\r", "\n"))


def pragma(key, value):
    return "%s%s=%s" % (PRAGMA, key, value)


def read_pragmas(reader, allowed):
    """The pragma lines the reader stands on, as a dict; the rest is left."""
    found = {}
    while (line := reader.next()) is not None:
        match = _PRAGMA.match(line)
        if match is None:
            reader.back()
            break
        key, value = match.group(1), match.group(2).strip()
        if key not in allowed:
            raise reader.fail("%s%s is not a pragma that belongs here; "
                              "expected one of: %s"
                              % (PRAGMA, key, ", ".join(sorted(allowed))))
        if key in found:
            raise reader.fail("%s%s is given twice" % (PRAGMA, key))
        found[key] = value
    return found


def declaration(name, type_, address=None, initial=None, comment=None):
    """`Name [AT address] : Type [:= initial]; [// comment]`"""
    line = name
    if address is not None:
        line += " AT " + address
    line += " : " + type_
    if initial is not None:
        line += " := " + initial
    line += ";"
    if comment is not None:
        line += " " + COMMENT + " " + comment
    return line


def read_declaration(line, reader):
    """The five parts of a declaration line, None for each one absent."""
    if line.lstrip().startswith((COMMENT, "(*")):
        raise reader.fail("a comment on a line of its own has no place in "
                          "a variable table: put it after a variable's "
                          "';', as '%s ...'" % COMMENT)
    match = _NAME.match(line)
    if match is None:
        raise reader.fail("expected a name")
    address, rest = _address(line[match.end():], reader)
    end = _terminator(rest)
    if end < 0:
        raise reader.fail("a declaration ends with ';'")
    type_, _assign, initial = rest[:end].partition(":=")
    if not type_.strip():
        raise reader.fail("%s has no type" % match.group(1))
    return {"name": match.group(1), "type": type_.strip(),
            "address": address, "initial": initial.strip() or None,
            "comment": read_comment(rest[end + 1:], reader)}


def read_comment(tail, reader):
    """The comment that ends a line, less the one space written before it."""
    tail = tail.lstrip()
    if not tail:
        return None
    if not tail.startswith(COMMENT):
        raise reader.fail("unexpected text at the end of the line: %s"
                          % tail)
    text = tail[len(COMMENT):]
    return text.removeprefix(" ") or None


def _address(rest, reader):
    """Split `[AT address] : type...` into the address and what follows."""
    at = _AT.match(rest)
    if at is None:
        if not rest.startswith(":"):
            raise reader.fail("expected ':' after the name")
        return None, rest[1:]
    address, colon, rest = rest[at.end():].partition(_ADDRESS_END)
    if not colon or not address.strip():
        raise reader.fail("an AT address is followed by ' : ' and the type")
    return address.strip(), rest


def _terminator(text):
    """Where the ';' that ends the declaration is, or -1.

    An initial value can be a string, and a string can hold a semicolon.
    """
    quote = None
    skip = False
    for position, char in enumerate(text):
        if skip:
            skip = False
        elif quote is not None:
            skip = char == _QUOTE_ESCAPE
            quote = None if char == quote else quote
        elif char in _QUOTES:
            quote = char
        elif char == ";":
            return position
    return -1
