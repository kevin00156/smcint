"""Deleting a data type in its editor (SPEC D11, smcint/ide/typeeditor.py).

The IDE asks nothing before it deletes a type. So what is tried here is
mostly what stops the helper before it chooses Edit > Delete: a name that
is not one type's own row, a row that did not take the selection or the
focus, an editor that is not the one measured; and what it says when the
editor afterwards shows something else than the types it showed less one.
"""
import dataclasses

import pytest

from smcint.ide import operations, typeeditor
from smcint.ide.errors import IdeError, TimedOut, UnexpectedDialog
from smcint.ide.typeeditor import Row
from tests import idewindows as shown
from tests.fakedesk import DELETE, PERSON, FakeDesk

TREE = [(1, ("設定和安裝",)),
        (5, ("編程",)),
        (6, ("編程", "POUs")),
        (7, ("編程", "POUs", "程式")),
        (20, ("編程", "數據")),
        (21, ("編程", "數據", "數據類型")),
        (22, ("編程", "數據", "全局變數")),
        (30, ("編程", "工作"))]


def struct(name, *members):
    return [Row(name, True)] + [Row(member, False) for member in members]


def editor():
    """The three tabs: structures, unions, enumerations."""
    return [struct("ST_Motor", "Speed", "Running") + struct("ST_Limits",
                                                             "Low", "High"),
            struct("U_Word", "Raw", "Low"),
            struct("E_Mode", "Idle", "Run")]


def desk_with(tabs=None, tree=None):
    desk = FakeDesk()
    desk.items = list(tree or TREE)
    desk.on("open_item", lambda: setattr(desk, "tabs", tabs or editor()))
    return desk


WRONG = ("無法執行作業因為選取目標不正確。\r\n"
         "選取數據類型和所有成員或僅選取數據類型。")


def deleting(desk):
    """Have Edit > Delete do what the IDE does: with one type's row
    selected in the showing tab, on screen or not, take that type and its
    members out and leave the row above selected; with anything else
    selected, delete nothing and say so."""
    def delete():
        rows = desk.tabs[desk.showing]
        chosen = [index for index, row in enumerate(rows) if row.selected]
        if len(chosen) != 1 or not rows[chosen[0]].heads:
            desk.show(shown.message(41, WRONG, shown.OK, title="基本類型"))
            desk.on(shown.OK, lambda: desk.hide(41))
            return
        at = chosen[0]
        end = next((index for index in range(at + 1, len(rows))
                    if rows[index].heads), len(rows))
        if at:
            rows[at - 1] = dataclasses.replace(rows[at - 1], selected=True)
        desk.tabs[desk.showing] = rows[:at] + rows[end:]
    desk.on(DELETE, delete)


def run(desk, *names):
    record = operations.Record()
    operations.delete_types(desk, {"project": "Line", "names": list(names)},
                            record)
    return record


def refused(desk, *names, kind=IdeError):
    record = operations.Record()
    with pytest.raises(kind) as caught:
        operations.delete_types(
            desk, {"project": "Line", "names": list(names)}, record)
    return str(caught.value), record


def types(desk):
    return [typeeditor.heads(rows) for rows in desk.tabs]


def test_the_editor_is_opened_from_its_place_in_the_tree():
    assert typeeditor.item(TREE) == 21


@pytest.mark.parametrize("tree", [
    TREE[:1], TREE[:4] + TREE[7:], TREE[:5] + TREE[6:],
    TREE + [(40, ("另一個",))]])
def test_a_tree_laid_out_otherwise_gives_no_editor(tree):
    with pytest.raises(IdeError) as caught:
        typeeditor.item(tree)

    assert "not laid out" in str(caught.value)


def test_a_type_is_found_in_its_tab_selected_and_deleted():
    desk = desk_with()
    deleting(desk)

    record = run(desk, "ST_Limits")

    assert record.data == {"deleted": ["ST_Limits"]}
    assert desk.done[:1] == [("open_item", 21)]
    assert ("select_row", "ST_Limits") in desk.done
    assert desk.pressed == [DELETE]
    assert types(desk) == [["ST_Motor"], ["U_Word"], ["E_Mode"]]


def test_the_row_keeps_the_foreground_until_edit_delete_is_chosen():
    """Focusing a row brings the IDE to the front, and giving the
    foreground back takes the row's focus with it: so it is given back
    only once the menu has been chosen from."""
    desk = desk_with()
    deleting(desk)

    record = run(desk, "ST_Limits", "E_Mode")

    assert record.data == {"deleted": ["ST_Limits", "E_Mode"]}
    assert desk.front == PERSON


def test_types_of_several_tabs_are_deleted_one_after_the_other():
    desk = desk_with()
    deleting(desk)

    record = run(desk, "E_Mode", "U_Word")

    assert record.data == {"deleted": ["U_Word", "E_Mode"]}
    assert types(desk) == [["ST_Motor", "ST_Limits"], [], []]


def many(count):
    rows = []
    for number in range(count):
        rows += struct("ST_T%02d" % number, "A", "B")
    return rows


def test_a_type_below_what_the_list_shows_is_scrolled_to_and_deleted():
    """The list has rows only for what is on screen."""
    desk = desk_with([many(10), struct("U_Word", "Raw"),
                      struct("E_Mode", "Idle")])
    desk.page = 4
    deleting(desk)

    record = run(desk, "ST_T09", "ST_T04")

    assert record.data == {"deleted": ["ST_T04", "ST_T09"]}
    assert types(desk)[0] == ["ST_T%02d" % number
                              for number in (0, 1, 2, 3, 5, 6, 7, 8)]


def test_the_row_the_ide_selects_after_a_deletion_is_let_go_of():
    """Out of sight it would still be selected, and the next deletion
    would be of two things."""
    desk = desk_with([many(10), [], []])
    desk.page = 4
    deleting(desk)

    record = run(desk, "ST_T02", "ST_T08", "ST_T05")

    assert record.data == {"deleted": ["ST_T02", "ST_T05", "ST_T08"]}
    assert ("deselect_row", "B") in desk.done
    assert not any(row.selected for row in desk.tabs[0])


def test_whatever_is_selected_is_let_go_of_before_anything_is_deleted():
    rows = many(10)
    rows[1] = dataclasses.replace(rows[1], selected=True)
    desk = desk_with([rows, [], []])
    desk.page = 4
    deleting(desk)

    record = run(desk, "ST_T08")

    assert record.data == {"deleted": ["ST_T08"]}
    assert desk.done.index(("deselect_row", "A"))         < desk.done.index(("select_row", "ST_T08"))


def test_a_selection_out_of_sight_is_said_and_nothing_is_deleted():
    """A row that stays selected whatever the helper does about it."""
    rows = many(10)
    rows[1] = dataclasses.replace(rows[1], selected=True)
    desk = desk_with([rows, [], []])
    desk.page = 4
    desk.lets_go = False
    deleting(desk)

    said, record = refused(desk, "ST_T08")

    assert "what is selected is not one type" in said
    assert "not on screen" in said
    assert desk.pressed == [DELETE, shown.OK]
    assert record.data == {"deleted": []} and len(types(desk)[0]) == 10
    assert record.windows[-1]["meaning"] == "selection_wrong"


def test_every_page_is_read_before_a_name_is_called_missing():
    desk = desk_with([many(10), [], []])
    desk.page = 4

    said, _record = refused(desk, "ST_T10")

    assert "shows 0 types named 'ST_T10'" in said
    assert "ST_T00, ST_T01" in said and "ST_T09" in said


@pytest.mark.parametrize("name, count", [
    ("Speed", 0), ("ST_Gone", 0), ("st_motor", 0)])
def test_a_name_that_is_not_one_type_s_own_row_deletes_nothing(name, count):
    desk = desk_with()

    said, record = refused(desk, name)

    assert "shows %d types named %r" % (count, name) in said
    assert "ST_Motor, ST_Limits, U_Word, E_Mode" in said
    assert desk.pressed == [] and record.data == {"deleted": []}


def test_two_types_of_one_name_are_not_told_apart_by_guessing():
    tabs = editor()
    tabs[1] += struct("ST_Motor")
    desk = desk_with(tabs)

    said, _record = refused(desk, "ST_Motor")

    assert "shows 2 types named 'ST_Motor'" in said and desk.pressed == []


@pytest.mark.parametrize("page", [1000, 4, 3])
def test_two_types_of_one_name_in_one_tab_are_two_however_they_page(page):
    rows = many(6)
    rows[9] = dataclasses.replace(rows[9], name="ST_T00")
    desk = desk_with([rows, [], []])
    desk.page = page

    said, _record = refused(desk, "ST_T00")

    assert "shows 2 types named 'ST_T00'" in said and desk.pressed == []


@pytest.mark.parametrize("page", [4, 5, 7])
def test_rows_seen_again_on_the_next_page_are_not_types_twice(page):
    """The last page ends where the list ends, and so begins with rows of
    the page before."""
    desk = desk_with([many(5), [], []])
    desk.page = page
    deleting(desk)

    record = run(desk, "ST_T04")

    assert record.data == {"deleted": ["ST_T04"]}
    assert types(desk)[0] == ["ST_T00", "ST_T01", "ST_T02", "ST_T03"]


@pytest.mark.parametrize("namespace", [(2, ""), (1, "Demo"), (0, "")])
def test_an_editor_that_shows_a_namespace_is_not_worked_in(namespace):
    """A row there is not the type its name alone says."""
    desk = desk_with()
    desk.namespace = namespace
    deleting(desk)

    said, record = refused(desk, "ST_Limits")

    assert "is showing a namespace" in said
    assert desk.pressed == [] and record.data == {"deleted": []}


def test_the_whole_of_it_is_bounded_by_the_request_s_timeout():
    desk = desk_with([many(40), [], []])
    desk.page = 2
    record = operations.Record()

    with pytest.raises(TimedOut) as caught:
        operations.delete_types(
            desk, {"project": "Line", "names": ["ST_T39"], "timeout": 1},
            record)

    assert "were not gone through within 1 s" in str(caught.value)


def test_a_row_that_did_not_take_the_selection_is_not_deleted():
    desk = desk_with()
    desk.takes_selection = False

    said, _record = refused(desk, "ST_Limits")

    assert "the selected rows are none" in said
    assert "Edit > Delete was not chosen" in said and desk.pressed == []


def test_another_row_still_selected_stops_the_deletion():
    tabs = editor()
    tabs[0][0] = dataclasses.replace(tabs[0][0], selected=True)
    desk = desk_with(tabs)
    desk.takes_selection = desk.lets_go = False

    said, _record = refused(desk, "ST_Limits")

    assert "the selected rows are 'ST_Motor'" in said and desk.pressed == []


def test_a_row_without_the_keyboard_focus_is_not_deleted():
    desk = desk_with()
    desk.takes_focus = False

    said, _record = refused(desk, "ST_Limits")

    assert "has not the keyboard focus" in said and desk.pressed == []


def test_a_window_after_the_deletion_is_left_and_reported():
    desk = desk_with()
    desk.on(DELETE, lambda: desk.show(shown.message(
        31, "此數據類型正在使用中。", shown.OK)))

    said, record = refused(desk, "ST_Limits", kind=UnexpectedDialog)

    assert "window that was not expected" in said
    assert desk.pressed == [DELETE] and record.data == {"deleted": []}


def test_an_editor_that_lost_more_than_the_type_is_reported():
    desk = desk_with()
    desk.on(DELETE, lambda: desk.tabs.__setitem__(0, []))

    said, record = refused(desk, "ST_Limits")

    assert "before ST_Motor, ST_Limits, now none" in said
    assert "not the ones it showed less those" in said
    assert record.data == {"deleted": ["ST_Limits"]}


def test_a_name_that_is_not_there_stops_the_run_before_any_deletion():
    desk = desk_with()
    deleting(desk)

    said, record = refused(desk, "ST_Limits", "ST_Gone")

    assert "shows 0 types named 'ST_Gone'" in said
    assert desk.pressed == [] and record.data == {"deleted": []}


def test_a_list_that_does_not_move_when_scrolled_is_not_read_on():
    desk = desk_with([many(10), [], []])
    desk.page = 4
    desk.scrolls = False

    said, _record = refused(desk, "ST_T09", kind=TimedOut)

    assert "did not scroll" in said and desk.pressed == []


def test_a_list_told_once_more_when_a_key_only_moved_its_focus_is_read_whole():
    """Page Down from a row above the page's last only takes the focus
    down to it (smcint/ide/desktop.py): told again, the list moves a page
    and no row is skipped."""
    desk = desk_with([many(10), struct("U_Word", "Raw"), []])
    desk.page = 4
    desk.misses = 3
    deleting(desk)

    record = run(desk, "ST_T09", "ST_T04")

    assert record.data == {"deleted": ["ST_T04", "ST_T09"]}
    assert types(desk)[0] == ["ST_T%02d" % number
                              for number in (0, 1, 2, 3, 5, 6, 7, 8)]


def test_a_type_that_stays_is_a_deletion_that_did_not_happen():
    desk = desk_with()

    said, _record = refused(desk, "ST_Limits", kind=TimedOut)

    assert "the editor still shows the type" in said


def test_an_editor_with_other_tabs_than_the_three_is_not_worked_in():
    desk = desk_with(editor()[:2])

    said, _record = refused(desk, "U_Word")

    assert "has 2 tabs where 3 were measured" in said and desk.pressed == []


def test_an_editor_that_does_not_come_up_ends_the_operation():
    desk = FakeDesk()
    desk.items = list(TREE)

    said, _record = refused(desk, "U_Word", kind=TimedOut)

    assert "the editor did not come up" in said


def test_a_tree_item_that_cannot_be_opened_is_not_waited_for():
    desk = desk_with()
    desk.opens = False

    said, _record = refused(desk, "U_Word")

    assert "its editor was not asked for" in said and desk.clock < 5
