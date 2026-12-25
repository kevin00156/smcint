"""An IEC 61131-10 XML file as a tree that can be set against another.

Only for the tests. A node keeps what the schema gives a meaning to: the
element's name, its attributes by name, a leaf's text, and the children in
their order. It drops what means nothing: the indentation, the order the
attributes were written in, and which prefix a namespace was given.

The functions at the end rewrite a tree where two files that say the same
thing are known to say it differently; each says why.
"""
import xml.etree.ElementTree as ET
from dataclasses import dataclass, replace

PREFIXES = {"www.iec.ch/public/TC65SC65BWG7TF10": "",
            "https://www.ia.omron.com/Smc": "smcext:",
            "http://www.w3.org/2001/XMLSchema-instance": "xsi:"}
UNITS = ("Program", "FunctionBlock", "Function")
PIN_LISTS = ("InputVars", "OutputVars", "InoutVars")
ORDER = "orderWithinParamSet"


@dataclass(frozen=True)
class Node:
    tag: str
    attributes: tuple
    text: str | None
    children: tuple

    def get(self, name):
        return dict(self.attributes).get(name)

    def all(self, tag):
        return [child for child in self.children if child.tag == tag]

    def find(self, path):
        """The one node at this path of tags; fails when there is not one."""
        node = self
        for tag in path.split("/"):
            (node,) = node.all(tag)
        return node

    def walk(self):
        yield self
        for child in self.children:
            yield from child.walk()


def parse(data):
    return _node(ET.fromstring(data))


def rewrite(node, change):
    """The tree with `change` applied to every node, the deepest first.

    `change` returns the node to put in its place, or None to drop it.
    """
    children = (rewrite(child, change) for child in node.children)
    return change(replace(node, children=tuple(
        child for child in children if child is not None)))


def declared(root):
    """Every unit and data type of a file, by kind and qualified name."""
    return dict(_declared(root.find("Types/GlobalNamespace"), ()))


def global_variables(root):
    """Every global variable with the attributes of the list it is in."""
    resource = root.find("Instances/Configuration/Resource")
    return [(group.attributes, variable)
            for group in resource.all("GlobalVars")
            for variable in group.all("Variable")]


def without_unit_info(node):
    """Drop what a unit's file says of who made it and when.

    The demo's source said nothing of that. The project records when the
    import made each unit, and a file made from the project says so.
    """
    informed = [data for data in node.all("Data")
                if data.all("smcext:PouInfo")]
    if node.tag == "AddData" and len(informed) == len(node.children):
        return None
    return node


def with_pins_ranked(node):
    """Number the pins of each list from nought, in their own order.

    The number on a pin is its place among all the pins of the unit. The IDE
    lays a function's pins out its own way when it imports one, EN and ENO
    first, so the project's numbers are not the source's. What survives the
    import is the order of the inputs among themselves, and of the outputs.
    """
    if node.tag not in PIN_LISTS:
        return node
    ordered = sorted(node.children, key=lambda pin: int(pin.get(ORDER)))
    return replace(node, children=tuple(
        replace(pin, attributes=tuple(sorted(
            dict(pin.attributes, **{ORDER: str(rank)}).items())))
        for rank, pin in enumerate(ordered)))


def with_only(names):
    """Keep the global variables of these names, and the lists left full.

    The demo's source was imported into a project that had global variables
    of its own; the source can only be asked about the ones it declares.
    """
    def change(node):
        if node.tag == "GlobalVars":
            node = replace(node, children=tuple(
                child for child in node.children
                if child.get("name") in names))
            return node if node.children else None
        return node
    return change


def _node(element):
    children = tuple(_node(child) for child in element)
    return Node(tag=_name(element.tag),
                attributes=tuple(sorted((_name(name), value)
                                        for name, value in
                                        element.attrib.items())),
                text=None if children else element.text or "",
                children=children)


def _name(qualified):
    namespace, closed, local = qualified.rpartition("}")
    return PREFIXES[namespace[1:]] + local if closed else local


def _declared(scope, namespace):
    for node in scope.children:
        name = "\\".join(namespace + (node.get("name") or "",))
        if node.tag == "NamespaceDecl":
            yield from _declared(node, namespace + (node.get("name"),))
        elif node.tag in UNITS + ("DataTypeDecl",):
            yield (node.tag, name), node
