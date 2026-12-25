"""A type as the files for the compiler write it (SPEC 9.1 F53).

The project's own types and callable units are written from the root of
the namespaces, `\\\\Demo\\Drive\\FB_Motor`; a type of the controller's is
written bare, and the compiler finds it through the `USING` every file
opens with. A name the text gives without its namespace is left as it is:
the compiler resolves it through the unit's imported namespaces, and what
the IDE writes there has not been seen.
"""
import re

from smcint.check.errors import Unwritten
from smcint.sync import content

ROOT = "\\\\"
EDGES = {"rising": "R_EDGE", "falling": "F_EDGE"}

_ARRAY = re.compile(r"\s*ARRAY\s*\[(.*)\]\s*OF\s+(.*)$",
                    re.IGNORECASE | re.DOTALL)


def split(type_text):
    """An array's bounds and the type of its elements; None for the
    bounds of a type that is no array."""
    match = _ARRAY.match(type_text)
    if match is None:
        return None, type_text.strip()
    return match.group(1).strip(), match.group(2).strip()


class Names:
    """The names that are the project's own: its data types, its function
    blocks and functions, and those of the libraries it refers to, each
    with its namespace in front."""

    def __init__(self, own):
        self._own = {content.key(name) for name in own}
        self._short = {key.rpartition(content.NAMESPACE_SEPARATOR)[2]
                       for key in self._own} - self._own

    def owns(self, type_text):
        return content.key(split(type_text)[1]) in self._own

    def rooted(self, type_text, edge=None):
        """`written`, for a file that imports no namespace: the types and
        the pins. There a name given without its namespace has nothing to
        be resolved through, and what the IDE writes has not been seen."""
        base = split(type_text)[1]
        if content.key(base) in self._short:
            raise Unwritten(
                "%s is named without its namespace where no namespace is "
                "imported, and how the IDE writes that for the compiler "
                "has not been seen" % base)
        return self.written(type_text, edge)

    def written(self, type_text, edge=None):
        bounds, base = split(type_text)
        if content.key(base) in self._own:
            base = ROOT + base
        if edge is not None:
            base += " " + _edge(edge)
        return base if bounds is None else "ARRAY[%s] OF %s" % (bounds, base)

    @staticmethod
    def same(one, other):
        """Do two spellings name one type? Case and spacing are not part
        of a type's name. Nor is this the place to say that a name given
        with its namespace and the same name given without are two types:
        which type a bare name is depends on what the unit imports, and
        the compiler is who resolves that."""
        (bounds, base), (other_bounds, other_base) = _plain(one), _plain(other)
        longer, shorter = sorted((base, other_base), key=len, reverse=True)
        return bounds == other_bounds and (
            longer == shorter
            or longer.endswith(content.NAMESPACE_SEPARATOR + shorter))


def _plain(type_text):
    bounds, base = split(type_text)
    return ("".join((bounds or "").split()),
            content.key("".join(base.split())).removeprefix(ROOT))


def _edge(edge):
    if edge not in EDGES:
        raise Unwritten("the edge %r is not one smcint writes for the "
                        "compiler" % edge)
    return EDGES[edge]
