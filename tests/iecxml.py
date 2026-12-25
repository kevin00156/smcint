"""What an IEC 61131-10 XML file declares, as the content the text tree holds.

Only for the tests: tests/fixtures/demo/demo-source.xml is what the demo
project's units were imported from, so it says what an export of the demo
has to contain without anybody copying the expectation out by hand. It reads
the elements that file uses and nothing more.
"""
import xml.etree.ElementTree as ET

from smcint.sync import content

NS = "{www.iec.ch/public/TC65SC65BWG7TF10}"
XSI_TYPE = "{http://www.w3.org/2001/XMLSchema-instance}type"
KEYWORDS = {"Program": content.PROGRAM,
            "FunctionBlock": content.FUNCTION_BLOCK,
            "Function": content.FUNCTION}
# Where each list of variables lands, in the order the lists are read.
SECTIONS = (("Parameters/InputVars", "VAR_INPUT"),
            ("Parameters/OutputVars", "VAR_OUTPUT"),
            ("Parameters/InoutVars", "VAR_IN_OUT"),
            ("Vars", "VAR"), ("ExternalVars", "VAR_EXTERNAL"))


def _path(path):
    return "/".join(NS + step for step in path.split("/"))


def _text(node, path):
    found = node.find(_path(path))
    return None if found is None else found.text


def _variables(owner, path, section):
    found = []
    for group in owner.findall(_path(path)):
        for node in group.findall(_path("Variable")):
            value = node.find(_path("InitialValue/SimpleValue"))
            found.append(content.Variable(
                name=node.get("name"), type=_text(node, "Type/TypeName"),
                section=section, retain=group.get("retain") == "true",
                constant=group.get("constant") == "true",
                initial=None if value is None else value.get("value"),
                comment=_text(node, "Documentation")))
    return found


def _unit(node, namespace):
    variables = [variable for path, section in SECTIONS
                 for variable in _variables(node, path, section)]
    return content.Unit(
        keyword=KEYWORDS[node.tag[len(NS):]], name=node.get("name"),
        returns=_text(node, "ResultType/TypeName"),
        namespace="\\".join(namespace),
        using=tuple(use.text for use in node.findall(_path("UsingDirective"))),
        variables=tuple(variables),
        body=_text(node, "MainBody/BodyContent/ST"))


def _units(scope, namespace):
    found = [_unit(node, namespace) for node in scope
             if node.tag[len(NS):] in KEYWORDS]
    for inner in scope.findall(_path("NamespaceDecl")):
        found.extend(_units(inner, namespace + (inner.get("name"),)))
    return found


def _type(node):
    spec = node.find(_path("UserDefinedTypeSpec"))
    common = {"name": node.get("name"),
              "comment": _text(node, "Documentation")}
    if spec.get(XSI_TYPE) == "EnumTypeWithNamedValueSpec":
        return content.Type(
            kind=content.ENUM, base=_text(spec, "BaseType"), **common,
            members=tuple(content.Member(name=each.get("name"),
                                         value=each.get("value"))
                          for each in spec.findall(_path("Enumerator"))))
    return content.Type(
        kind=content.UNION if spec.get("overlap") == "true"
        else content.STRUCT, **common,
        members=tuple(content.Member(name=each.get("name"),
                                     type=_text(each, "Type/TypeName"),
                                     comment=_text(each, "Documentation"))
                      for each in spec.findall(_path("Member"))))


class Source:
    """The units, data types and global variables one file declares."""

    def __init__(self, path):
        root = ET.parse(path).getroot()
        scope = root.find(_path("Types/GlobalNamespace"))
        self.units = _units(scope, ())
        self.types = [_type(node)
                      for node in scope.findall(_path("DataTypeDecl"))]
        self.globals = _variables(
            root.find(_path("Instances/Configuration/Resource")),
            "GlobalVars", "VAR_GLOBAL")
