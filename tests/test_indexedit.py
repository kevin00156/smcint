"""The index edited as text: an entity's lines change and no others
(SPEC D4)."""
import pytest

from smcint.project import indexedit
from smcint.project.container import ZipContainer
from smcint.project.errors import IndexFormatError
from smcint.project.index import parse_index
from smcint.project.indexedit import Node
from tests.projects import DEMO
from tests.stores import DEMO_ID

CLAMP = "4f582384-a28c-466b-98a3-ada979eb546f"
CLAMP_BODY = "c446cd59-60c0-445b-af69-6955be30aecc"
FUNCTIONS = "50ac88c4-1432-42cc-b7ce-c0b139349a21"
TASK = "5fc38120-8e50-4cfa-81b6-25925bde82eb"
TASK_PROGRAM = "6a0f23d0-2257-4a9e-a965-ecc46e9a4a6a"
NEW = Node((("type", "Function"), ("id", "new-1"), ("name", 'A"<&>')),
           (Node((("type", "Variables"), ("id", "new-2"))),))


@pytest.fixture(scope="module")
def text():
    return ZipContainer(DEMO).read(DEMO_ID + ".oem").decode("utf-8")


def find(text, identity):
    top = parse_index(text.encode("utf-8"))
    return next((entity for entity in top.walk() if entity.id == identity),
                None)


def lines_of(text, identity):
    """The lines of one entity, as the text has them."""
    lines = text.split("\r\n")
    first = next(number for number, line in enumerate(lines)
                 if ' id="%s"' % identity in line)
    indent = lines[first][:len(lines[first]) - len(lines[first].lstrip())]
    last = lines.index(indent + "</Entity>", first)
    return lines[first:last + 1]


def test_an_entity_is_removed_with_everything_under_it_and_nothing_else(
        text):
    block = "\r\n".join(lines_of(text, CLAMP_BODY)) + "\r\n"

    edited = indexedit.removed(text, CLAMP_BODY)

    assert edited == text.replace(block, "")
    assert find(edited, CLAMP_BODY) is None
    assert [child.type for child in find(edited, CLAMP).children] \
        == ["Variables"]
    assert len(block.split("\r\n")) > 10


def test_an_entity_that_loses_its_last_child_says_it_has_none_as_the_ide_does(
        text):
    edited = indexedit.removed(text, TASK_PROGRAM)

    assert [line.strip() for line in lines_of(edited, TASK)[1:]] \
        == ["<AccessInfos />", "<ChildEntities />", "</Entity>"]
    assert find(edited, TASK).children == []


def test_a_node_is_appended_as_the_last_child_one_element_a_line(text):
    edited = indexedit.appended(text, FUNCTIONS, NEW)

    assert [child.id for child in find(edited, FUNCTIONS).children] \
        == [CLAMP, "new-1"]
    assert lines_of(edited, "new-1") == [
        ' ' * 18 + '<Entity type="Function" id="new-1" '
        'name="A&quot;&lt;&amp;&gt;">',
        ' ' * 20 + "<AccessInfos />",
        ' ' * 20 + "<ChildEntities>",
        ' ' * 22 + '<Entity type="Variables" id="new-2">',
        ' ' * 24 + "<AccessInfos />",
        ' ' * 24 + "<ChildEntities />",
        ' ' * 22 + "</Entity>",
        ' ' * 20 + "</ChildEntities>",
        ' ' * 18 + "</Entity>"]
    assert find(edited, "new-1").name == 'A"<&>'


@pytest.mark.parametrize("parent", [FUNCTIONS, CLAMP_BODY, TASK_PROGRAM])
def test_what_is_appended_and_removed_again_leaves_the_bytes_there_were(
        text, parent):
    assert indexedit.removed(indexedit.appended(text, parent, NEW),
                             "new-1") == text


def test_an_attribute_that_is_there_is_changed_where_it_stands(text):
    edited = indexedit.with_attributes(text, CLAMP,
                                       {"namespace": "Demo\\Util"})

    assert lines_of(edited, CLAMP)[0] == lines_of(text, CLAMP)[0].replace(
        'namespace="Demo\\Math"', 'namespace="Demo\\Util"')
    assert edited.count("\r\n") == text.count("\r\n")


def test_a_new_attribute_goes_where_the_ide_writes_it(text):
    edited = indexedit.with_attributes(
        text, CLAMP, {"usingNamespaces": "A\\B\r\nC\r\n"})

    assert ' namespace="Demo\\Math" usingNamespaces="A\\B&#xD;&#xA;C&#xD;' \
        '&#xA;" trackingId="' in lines_of(edited, CLAMP)[0]
    assert find(edited, CLAMP).attributes["usingNamespaces"] \
        == "A\\B\r\nC\r\n"


def test_an_attribute_set_to_nothing_is_taken_away(text):
    edited = indexedit.with_attributes(text, CLAMP, {"namespace": None})

    assert "namespace" not in find(edited, CLAMP).attributes
    assert indexedit.with_attributes(
        edited, CLAMP, {"namespace": "Demo\\Math"}) == text


def test_no_change_is_no_change(text):
    assert indexedit.with_attributes(text, CLAMP, {}) == text


def test_only_the_one_entity_s_lines_differ(text):
    edited = indexedit.with_attributes(text, CLAMP, {"name": "FC_Other"})

    assert [before != after for before, after
            in zip(text.split("\r\n"), edited.split("\r\n"))].count(True) == 1


@pytest.mark.parametrize("edit", [
    lambda text: indexedit.removed(text, "no-such-id"),
    lambda text: indexedit.appended(text, "no-such-id", NEW),
    lambda text: indexedit.with_attributes(text, "no-such-id", {"a": "b"})])
def test_an_id_the_index_does_not_have_is_refused(text, edit):
    with pytest.raises(IndexFormatError, match="0 entities with the id"):
        edit(text)


def test_an_index_that_is_not_laid_out_as_the_ide_writes_is_refused(text):
    one_line = text.replace("\r\n", "")

    with pytest.raises(IndexFormatError):
        indexedit.removed(one_line, CLAMP)
