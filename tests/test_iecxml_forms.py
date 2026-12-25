"""Where each thing a unit can say goes in the file, and what has no place.

The demo covers the plain shapes. The rest is here, on projects built in
memory: what the IDE was seen to read (SPEC 9.1 F31: an address, an edge,
network publication, RETAIN and CONSTANT on the list), what the schema adds
to that, and what the project keeps beyond the text (SPEC D5).

A thing with no place in the file is refused by name, never left out.
"""
import pytest

from smcint.iecxml.document import document
from smcint.iecxml.errors import NoForm
from smcint.sync import kept
from smcint.sync.content import ENUM, FUNCTION, FUNCTION_BLOCK, PROGRAM, \
    Member, Type, Unit, Variable
from tests import built, xmltree
from tests.built import entity, program_root, unit
from tests.whole import tree, whole

SMC = "https://www.ia.omron.com/Smc IEC61131_10_Ed1_0_SmcExt1_0_Spc1_0.xsd"


def made(*units, data=()):
    return tree(built.project(program_root("Device", "C", units, data)))


def the(root, tag, name):
    """The one element of this tag and name, wherever it is."""
    (found,) = [node for node in root.walk()
                if node.tag == tag and node.get("name") == name]
    return found


def lists(root, name):
    """A unit's lists: each one's tag, attributes and variable names."""
    (found,) = [node for (_tag, qualified), node
                in xmltree.declared(root).items() if qualified == name]
    return [(node.tag, dict(node.attributes),
             [child.get("name") for child in node.children])
            for node in found.walk() if node.all("Variable")]


def global_table(*rows):
    return entity("Variables", "Global", "g", payload=built.table(*rows))


def sent(variables=(), keyword=FUNCTION_BLOCK, **said):
    """Try to write one unit declared straight in the content model."""
    returns = "INT" if keyword == FUNCTION else None
    described = dict(dict(keyword=keyword, name="U", returns=returns,
                          namespace="", using=(), body=""), **said)
    return document(units=[(Unit(variables=tuple(variables), **described),
                            kept.Unit())])


def test_an_address_is_an_element_after_the_type_and_the_initial_value():
    root = made(unit("Program", "Main", [
        "D=BOOL\tN=Lamp\tAT=%W0.01\tIV=TRUE\tG=VAR\tCom=ready"]))

    lamp = the(root, "Variable", "Lamp")

    assert [child.tag for child in lamp.children] == [
        "Documentation", "Type", "InitialValue", "Address"]
    assert lamp.find("Address").attributes == (("address", "%W0.01"),)
    assert lamp.find("InitialValue/SimpleValue").get("value") == "TRUE"


def test_an_address_with_colons_slashes_and_spaces_is_written_whole():
    address = "ECAT://node#[3,1]/Port1 Input Data01"
    root = made(data=[global_table(
        "D=BOOL\tN=In1\tAT=%s\tG=VAR_GLOBAL" % address)])

    assert the(root, "Variable", "In1").find("Address").get("address") \
        == address


@pytest.mark.parametrize("stored, word", [
    ("UpDirection", "rising"), ("DownDirection", "falling")])
def test_an_edge_is_an_attribute_of_the_input(stored, word):
    root = made(unit("FunctionBlock", "FB", [
        "D=BOOL\tN=Go\tOrd=0\tE=%s\tG=VAR_INPUT" % stored]))

    assert the(root, "Variable", "Go").attributes == (
        ("edgeDetection", word), ("name", "Go"), ("orderWithinParamSet", "0"))


@pytest.mark.parametrize("stored, word", [
    ("PublicationOnly", "PublishOnly"), ("PublicationInput", "Input"),
    ("PublicationOutput", "Output")])
def test_network_publication_is_a_vendor_element_of_the_global_variable(
        stored, word):
    root = made(data=[global_table(
        "D=INT\tN=g_Count\tNTP=%s\tG=VAR_GLOBAL\tCom=parts" % stored)])

    variable = the(root, "Variable", "g_Count")

    assert [child.tag for child in variable.children] == [
        "Documentation", "AddData", "Type"]
    data = variable.find("AddData/Data")
    assert dict(data.attributes) == {"name": SMC, "handleUnknown": "discard"}
    assert data.find("smcext:GlobalVariableAdditionalProperties").attributes \
        == (("networkPublish", word),)


def test_retain_and_constant_are_attributes_of_the_list():
    rows = ["D=INT\tN=A\tG=VAR", "D=INT\tN=B\tR=1\tG=VAR",
            "D=INT\tN=C\tIV=1\tConst=1\tG=VAR",
            "D=INT\tN=D\tIV=1\tR=1\tConst=1\tG=VAR"]
    project = built.project(program_root("Device", "C", [
        unit("Program", "Main", rows)]))

    assert lists(tree(project), "Main") == [
        ("Vars", {"accessSpecifier": "private"}, ["A"]),
        ("Vars", {"retain": "true", "accessSpecifier": "private"}, ["B"]),
        ("Vars", {"constant": "true", "accessSpecifier": "private"}, ["C"]),
        ("Vars", {"constant": "true", "retain": "true",
                  "accessSpecifier": "private"}, ["D"])]
    assert (b'<Vars constant="true" retain="true" accessSpecifier="private">'
            in whole(project))


def test_global_variables_are_listed_by_the_same_two_words():
    root = made(data=[global_table(
        "D=INT\tN=g_A\tG=VAR_GLOBAL", "D=INT\tN=g_B\tR=1\tG=VAR_GLOBAL",
        "D=INT\tN=g_C\tIV=1\tConst=1\tG=VAR_GLOBAL")])

    assert [(attributes, variable.get("name")) for attributes, variable
            in xmltree.global_variables(root)] == [
        ((), "g_A"), ((("retain", "true"),), "g_B"),
        ((("constant", "true"),), "g_C")]


def test_a_list_is_opened_again_when_the_text_goes_back_to_its_words():
    """Their place in the file is the only order these variables have."""
    root = made(unit("Program", "Main", [
        "D=INT\tN=A\tG=VAR", "D=INT\tN=B\tR=1\tG=VAR", "D=INT\tN=C\tG=VAR"]))

    assert [names for _tag, _attributes, names in lists(root, "Main")] \
        == [["A"], ["B"], ["C"]]


def test_pins_are_numbered_across_their_lists_in_the_order_of_the_text():
    root = made(unit("FunctionBlock", "FB", [
        "D=BOOL\tN=In1\tOrd=0\tG=VAR_INPUT",
        "D=BOOL\tN=Out1\tOrd=1\tG=VAR_OUTPUT",
        "D=BOOL\tN=In2\tOrd=2\tR=1\tG=VAR_INPUT",
        "D=BOOL\tN=Both\tOrd=3\tG=VAR_IN_OUT",
        "D=BOOL\tN=In3\tOrd=4\tG=VAR_INPUT",
        "D=BOOL\tN=Out2\tOrd=5\tR=1\tG=VAR_OUTPUT"]))

    assert lists(root, "FB") == [
        ("InputVars", {}, ["In1", "In3"]), ("OutputVars", {}, ["Out1"]),
        ("InputVars", {"retain": "true"}, ["In2"]),
        ("InoutVars", {}, ["Both"]),
        ("OutputVars", {"retain": "true"}, ["Out2"])]
    assert [the(root, "Variable", name).get(xmltree.ORDER) for name
            in ("In1", "Out1", "In2", "Both", "In3", "Out2")] \
        == ["0", "1", "2", "3", "4", "5"]


def test_a_constant_pin_says_so_itself_for_its_list_cannot():
    root = made(unit("FunctionBlock", "FB", [
        "D=ST\tN=Data\tOrd=0\tConst=1\tG=VAR_IN_OUT"]))

    assert lists(root, "FB") == [("InoutVars", {}, ["Data"])]
    extension = the(root, "Variable", "Data").find("AddData/Data").children
    assert [(node.tag, node.attributes) for node in extension] == [
        ("smcext:ParameterSetVariableAdditionalProperties",
         (("constant", "true"),))]


def test_the_lists_follow_the_schemas_order_whatever_the_texts():
    root = made(unit("FunctionBlock", "FB", [
        "D=INT\tN=Local\tG=VAR", "D=INT\tN=g_X\tConst=1\tG=VAR_EXTERNAL",
        "D=INT\tN=g_Y\tG=VAR_EXTERNAL\tCom=shared",
        "D=BOOL\tN=In\tOrd=0\tG=VAR_INPUT"], "In := TRUE;",
        usingNamespaces="A\\B\r\nC\r\n", comment="does it", author="kc"))

    block = xmltree.declared(root)["FunctionBlock", "FB"]

    assert [child.tag for child in block.children] == [
        "Documentation", "AddData", "UsingDirective", "UsingDirective",
        "Parameters", "ExternalVars", "ExternalVars", "Vars", "MainBody"]
    assert [node.text for node in block.all("UsingDirective")] == ["A\\B", "C"]
    assert lists(root, "FB")[1:3] == [
        ("ExternalVars", {"constant": "true"}, ["g_X"]),
        ("ExternalVars", {}, ["g_Y"])]
    assert the(root, "Variable", "g_Y").find("Documentation").text == "shared"
    assert block.find("MainBody/BodyContent").attributes \
        == (("xsi:type", "ST"),)
    assert block.find("MainBody/BodyContent/ST").text == "In := TRUE;"


def test_a_functions_own_variables_are_temporary_and_its_pins_always_there():
    root = made(
        unit("Function", "Scale", [
            "D=INT\tN=Step\tG=VAR", "D=INT\tN=Limit\tIV=3\tConst=1\tG=VAR",
            "D=LREAL\tN=Scale\tG=RETURN"]),
        unit("FunctionBlock", "Bare"), unit("Program", "Main"))
    units = xmltree.declared(root)

    assert [child.tag for child in units["Function", "Scale"].children] == [
        "ResultType", "Parameters", "TempVars", "TempVars", "MainBody"]
    assert units["Function", "Scale"].find("ResultType/TypeName").text \
        == "LREAL"
    assert lists(root, "Scale") == [
        ("TempVars", {}, ["Step"]),
        ("TempVars", {"constant": "true"}, ["Limit"])]
    assert [child.tag for child in units["FunctionBlock", "Bare"].children] \
        == ["Parameters", "MainBody"]
    assert [child.tag for child in units["Program", "Main"].children] \
        == ["MainBody"]


def test_a_units_comment_and_properties_are_written_back_from_the_project():
    root = made(unit("Function", "Scale", [
        "D=LREAL\tN=Scale\tG=RETURN\tCom=scaled"], comment="scales <it>",
        author="kc", label="1.2.0", dateCreated="03/09/2021 08:05:01"))

    scale = xmltree.declared(root)["Function", "Scale"]

    assert scale.find("Documentation").text == "scales <it>"
    assert scale.find("Documentation").attributes \
        == (("xsi:type", "SimpleText"),)
    info, result = scale.find("AddData").children
    assert dict(info.find("smcext:PouInfo").attributes) == {
        "version": "1.2.0", "author": "kc",
        "creationDateTime": "2021-03-09T08:05:01"}
    text = result.find("smcext:FunctionResultComment/smcext:Text")
    assert (text.attributes, text.text) == ((("id", "1"),), "scaled")


def test_member_comments_are_written_back_from_the_project():
    root = made(unit("Program", "Main", [
        'D=ARRAY[0..1] OF ST\tN=Axes\tG=VAR\tCom=both\tEC=<ECs>'
        '<EC EK="[0]" C="left" /><EC EK="[1].Speed" C="rpm" /></ECs>']))

    axes = the(root, "Variable", "Axes")

    assert [child.tag for child in axes.children] \
        == ["Documentation", "AddData", "Type"]
    comments = axes.find("AddData/Data/smcext:VariableComment").children
    assert [(node.tag, node.get("element"),
             node.find("smcext:Text").attributes,
             node.find("smcext:Text").text) for node in comments] == [
        ("smcext:ElementComment", "[0]", (("id", "1"),), "left"),
        ("smcext:ElementComment", "[1].Speed", (("id", "1"),), "rpm")]


def test_a_structures_layout_is_written_back_from_the_project():
    rows = """
    <DataType Name="ST_Word" BaseType="STRUCT" Comment="two ways" OffsetType="User">
      <DataType Name="Low" BaseType="BOOL" Comment="bit" OffsetChannel="0" OffsetBit="3" />
      <DataType Name="High" BaseType="INT" InitialValue="7" OffsetChannel="2" OffsetBit="" />
    </DataType>
    <DataType Name="ST_Plain" BaseType="STRUCT" OffsetType="NJ">
      <DataType Name="A" BaseType="INT" />
    </DataType>"""
    root = made(data=[entity("DataType", "", "t",
                             payload=built.TYPES % rows)])
    types = xmltree.declared(root)

    word = types["DataTypeDecl", "ST_Word"].find("UserDefinedTypeSpec")
    assert [child.tag for child in word.children] \
        == ["Member", "Member", "AddData"]
    assert [child.tag for child in the(root, "Member", "Low").children] \
        == ["Documentation", "Type", "Address"]
    assert the(root, "Member", "Low").find("Address").get("address") == "0.3"
    assert [child.tag for child in the(root, "Member", "High").children] \
        == ["Type", "InitialValue", "Address"]
    assert the(root, "Member", "High").find("Address").get("address") == "2"
    assert word.find(
        "AddData/Data/smcext:StructTypeSpecAdditionalProperties"
    ).attributes == (("offsetType", "User"),)
    plain = types["DataTypeDecl", "ST_Plain"].find("UserDefinedTypeSpec")
    assert [child.tag for child in plain.children] == ["Member"]


def test_an_enumerators_comment_is_its_documentation():
    data = document(types=[(Type("E", ENUM, base="DINT", members=(
        Member("Off", value="0", comment="at rest"),
        Member("On", value="1"))), kept.Type())])

    spec = xmltree.parse(data).find(
        "Types/GlobalNamespace/DataTypeDecl/UserDefinedTypeSpec")

    assert [child.tag for child in spec.children] \
        == ["Enumerator", "Enumerator", "BaseType"]
    assert spec.children[0].find("Documentation").text == "at rest"
    assert spec.children[1].children == ()


def test_types_and_units_share_the_namespaces_they_are_in():
    rows = '\r\n    <DataType Name="ST_A" BaseType="STRUCT" />'
    root = made(
        unit("Function", "F", ["D=INT\tN=F\tG=RETURN"], namespace="Line\\A"),
        unit("FunctionBlock", "FB", namespace="Line"),
        data=[entity("DataType", "", "t", payload=built.TYPES % rows,
                     namespace="Line\\A")])

    scope = root.find("Types/GlobalNamespace")

    assert sorted(xmltree.declared(root)) == [
        ("DataTypeDecl", "Line\\A\\ST_A"), ("Function", "Line\\A\\F"),
        ("FunctionBlock", "Line\\FB")]
    (line,) = scope.children
    assert [(child.tag, child.get("name")) for child in line.children] \
        == [("FunctionBlock", "FB"), ("NamespaceDecl", "A")]
    assert [child.tag for child in line.find("NamespaceDecl").children] \
        == ["DataTypeDecl", "Function"]


def test_a_file_that_declares_nothing_still_has_its_whole_frame():
    root = xmltree.parse(document())

    assert [child.tag for child in root.children] \
        == ["FileHeader", "ContentHeader", "Types", "Instances"]
    assert root.find("Types/GlobalNamespace").children == ()
    assert root.find("Instances/Configuration/Resource").children == ()


@pytest.mark.parametrize("variable, problem", [
    (Variable("X", "BOOL", "VAR_OUTPUT", edge="rising"), "X has the edge"),
    (Variable("X", "BOOL", "VAR_INPUT", edge="UpAndDown"), "UpAndDown"),
    (Variable("X", "BOOL", "VAR", publish="only"), "X is published"),
    (Variable("X", "ST", "VAR_IN_OUT", retain=True), "X is RETAIN"),
    (Variable("X", "INT", "VAR_EXTERNAL", retain=True), "X is RETAIN"),
    (Variable("X", "INT", "VAR_EXTERNAL", initial="1"), "X is external"),
    (Variable("X", "INT", "VAR_EXTERNAL", address="%D0"), "X is external"),
    (Variable("X", "INT", "VAR_TEMP"), "X is in a VAR_TEMP section"),
])
def test_what_the_file_cannot_say_of_a_variable_is_refused_by_name(
        variable, problem):
    with pytest.raises(NoForm, match=problem):
        sent([variable])


def test_a_publication_the_file_has_no_word_for_is_refused():
    odd = Variable("g_X", "INT", "VAR_GLOBAL", publish="SomethingNew")

    with pytest.raises(NoForm, match="g_X is published as SomethingNew"):
        document(variables=[(odd, kept.Variable())])


def test_a_program_has_no_pins_and_no_namespace_in_the_file():
    with pytest.raises(NoForm, match="X is in a VAR_INPUT section"):
        sent([Variable("X", "BOOL", "VAR_INPUT")], keyword=PROGRAM)
    with pytest.raises(NoForm, match="PROGRAM U is in the namespace Line"):
        sent(keyword=PROGRAM, namespace="Line")


@pytest.mark.parametrize("type_, problem", [
    (Type("E", ENUM, members=(Member("A", value="0"),)), "E does not say"),
    (Type("E", ENUM, base="DINT", members=(Member("A"),)),
     "A of the enumeration E has no value")])
def test_an_enumeration_the_file_cannot_hold_is_refused_by_name(
        type_, problem):
    with pytest.raises(NoForm, match=problem):
        document(types=[(type_, kept.Type())])
