"""Which tree item a label means, and whether a confirmation names it
(SPEC D11, 9.1 F24, F25).

The confirmations are the IDE's own words as it showed them: one unit, a
unit in a namespace, and the controller it once offered to delete instead.
"""
import pytest

from smcint.ide import deletion
from smcint.ide.errors import IdeError

QUESTION = "確定要刪除以下項嗎？ \n\n - %s"
CLAMP = "FC_Clamp {Demo\\Math}"

TREE = [
    (11, ("編程", "POUs", "程式", "Motor")),
    (12, ("編程", "POUs", "程式", "Motor2")),
    (13, ("編程", "POUs", "功能", CLAMP)),
    (14, ("編程", "POUs", "功能區塊", "FB_Motor {Demo\\Drive}")),
    (15, ("編程", "工作", "PrimaryTask", "Program0")),
    (16, ("編程", "POUs", "程式", "Program0")),
]

# A whole tree in the order the IDE gives it, parents first.
WHOLE = [
    (1, ("設定和安裝",)),
    (2, ("設定和安裝", "運動控制設定")),
    (3, ("設定和安裝", "運動控制設定", "軸設定")),
    (4, ("設定和安裝", "運動控制設定", "軸設定", "X (0,MC1)")),
    (5, ("編程",)),
    (6, ("編程", "POUs")),
    (7, ("編程", "POUs", "程式")),
    (16, ("編程", "POUs", "程式", "Program0")),
    (17, ("編程", "POUs", "程式", "Program0", "Section0")),
    (11, ("編程", "POUs", "程式", "Motor")),
    (8, ("編程", "POUs", "功能")),
    (13, ("編程", "POUs", "功能", CLAMP)),
    (9, ("編程", "POUs", "功能區塊")),
    (20, ("編程", "數據")),
    (21, ("編程", "數據", "數據類型")),
    (22, ("編程", "工作")),
    (23, ("編程", "工作", "PrimaryTask")),
    (15, ("編程", "工作", "PrimaryTask", "Program0")),
]


def test_the_units_are_the_items_in_the_folders_for_units_and_no_others():
    assert [handle for handle, _path in deletion.units(WHOLE)] \
        == [16, 11, 13]


def test_a_tree_in_another_language_has_its_units_in_the_same_places():
    english = {"設定和安裝": "Configurations and Setup",
               "編程": "Programming", "程式": "Programs",
               "功能": "Functions", "功能區塊": "Function Blocks",
               "數據": "Data", "工作": "Tasks"}
    tree = [(handle, tuple(english.get(label, label) for label in path))
            for handle, path in WHOLE]

    assert [handle for handle, _path in deletion.units(tree)] \
        == [16, 11, 13]


@pytest.mark.parametrize("tree", [
    [],
    WHOLE[4:],
    WHOLE + [(30, ("多視圖瀏覽器",))],
    [item for item in WHOLE if item[0] not in (20, 21)],
    [item for item in WHOLE if item[0] != 9],
], ids=["empty", "one root", "three roots", "two parts of programming",
        "two kinds of unit"])
def test_a_tree_laid_out_otherwise_has_no_unit_that_is_known(tree):
    with pytest.raises(IdeError, match="not laid out"):
        deletion.units(tree)


def test_the_padding_the_tree_ends_a_label_with_is_not_the_label():
    assert deletion.clean("FB_Motor {Demo\\Drive}        ") \
        == "FB_Motor {Demo\\Drive}"
    assert deletion.clean("X (0,MC1)") == "X (0,MC1)"


def test_a_label_matches_the_item_it_is_and_not_one_it_begins():
    assert deletion.matching(TREE, "Motor") \
        == [(11, ("編程", "POUs", "程式", "Motor"))]
    assert [handle for handle, _path in deletion.matching(TREE, "Motor2")] \
        == [12]


def test_a_unit_in_a_namespace_is_matched_by_its_whole_label():
    assert [handle for handle, _path in deletion.matching(TREE, CLAMP)] \
        == [13]
    assert deletion.matching(TREE, "FC_Clamp") == []
    assert deletion.matching(TREE, "{Demo\\Math}") == []


def test_matching_is_exact_in_case_too():
    assert deletion.matching(TREE, "motor") == []


def test_a_label_two_items_carry_gives_both():
    assert [handle for handle, _path in deletion.matching(TREE, "Program0")] \
        == [15, 16]


def test_a_folder_on_the_way_is_not_a_match():
    assert deletion.matching(TREE, "POUs") == []


def test_the_question_naming_the_item_confirms_it():
    assert deletion.confirms(QUESTION % "Motor", "Motor")
    assert deletion.confirms(QUESTION % CLAMP, CLAMP)


def test_line_ends_of_either_kind_are_the_same_question():
    assert deletion.confirms(
        "確定要刪除以下項嗎？ \r\n\r\n - Motor", "Motor")


@pytest.mark.parametrize("named", ["Motor2", "Motor {A}", "motor", "Moto",
                                   "new_Controller_0", "FC_Clamp", ""])
def test_the_question_naming_something_else_does_not(named):
    assert not deletion.confirms(QUESTION % named, "Motor")


def test_the_bare_name_does_not_confirm_a_unit_in_a_namespace():
    assert not deletion.confirms(QUESTION % "FC_Clamp", CLAMP)
    assert not deletion.confirms(QUESTION % CLAMP, "FC_Clamp")


def test_the_item_and_one_more_do_not_confirm_it():
    assert not deletion.confirms(QUESTION % "Motor" + "\n - Motor2", "Motor")
    assert not deletion.confirms(QUESTION % "Motor2" + "\n - Motor", "Motor")
    assert not deletion.confirms(QUESTION % "Motor" + "\n - Motor", "Motor")


def test_a_question_listing_nothing_does_not_confirm():
    assert not deletion.confirms("確定要刪除以下項嗎？", "Motor")
    assert not deletion.confirms("", "Motor")


@pytest.mark.parametrize("text", [
    "Motor 正被以下項使用，確定要刪除嗎？\n\n - Motor",
    "無法刪除以下項。\n\n - Motor",
    "確定要刪除以下項嗎？ 此操作無法復原。\n\n - Motor",
    " - Motor",
    "Motor"])
def test_another_sentence_does_not_confirm_whatever_it_lists(text):
    assert not deletion.confirms(text, "Motor")


def test_the_name_inside_a_sentence_is_not_a_listed_item():
    assert not deletion.confirms(
        "確定要刪除以下項嗎？ - Motor\n\n - Motor2", "Motor")


def test_what_a_confirmation_lists_is_read_line_by_line():
    assert deletion.listed(QUESTION % CLAMP) \
        == ("確定要刪除以下項嗎？", [CLAMP])
    assert deletion.listed("Q\n - a\n - b - c\n")[1] == ["a", "b - c"]
