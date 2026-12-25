"""The helper inserting units into the CPU rack and choosing an option
board, where an engineer does both (SPEC 6.5, 9.1 F103, F104).

Each is done in a page that is opened from the project tree by where its
item is, so what came up is looked at before anything is done in it; a
unit goes in only by the one row the toolbox has for its model, and has
to be the unit the rack then holds one more of.
"""
import pytest

from smcint.ide import operations, rack
from smcint.ide.dialogs import Listed
from smcint.ide.errors import IdeError, TimedOut, UnexpectedDialog
from tests import idewindows as shown
from tests.fakedesk import FakeDesk

# The tree of a project for an NX1P2, as far as these pages go: handles
# and paths of labels, parents first.
TREE = [(1, ("設定和安裝",)),
        (2, ("設定和安裝", "EtherCAT")),
        (3, ("設定和安裝", "CPU/擴充機架")),
        (4, ("設定和安裝", "CPU/擴充機架", "CPU機架")),
        (5, ("設定和安裝", "I/O 對應")),
        (6, ("設定和安裝", "控制器設定")),
        (7, ("設定和安裝", "控制器設定", "操作設定")),
        (8, ("設定和安裝", "控制器設定", "內置EtherNet/IP通訊埠設定")),
        (9, ("設定和安裝", "控制器設定", "內置I/O設定")),
        (10, ("設定和安裝", "控制器設定", "選項板設定")),
        (11, ("設定和安裝", "控制器設定", "記憶體設定")),
        (12, ("編程",)),
        (13, ("編程", "POUs"))]
RACK, BOARD = 4, 10


def desk_with(page, units=(), boards=("未安裝", "未安裝")):
    """A desk whose tree item `page` opens the rack's editor holding
    `units`, or the option board page showing `boards`."""
    desk = FakeDesk()
    desk.items = list(TREE)

    def opened():
        handle = desk.done[-1][1]
        if handle == page == RACK:
            desk.rack_units = list(units)
        elif handle == page == BOARD:
            desk.boards = list(boards)
    desk.on("open_item", opened)
    return desk


def run(desk, operation, **arguments):
    record = operations.Record()
    operations.OPERATIONS[operation](
        desk, dict({"project": "Line"}, **arguments), record)
    return record


def refused(desk, operation, kind=IdeError, **arguments):
    record = operations.Record()
    with pytest.raises(kind) as caught:
        operations.OPERATIONS[operation](
            desk, dict({"project": "Line"}, **arguments), record)
    return str(caught.value), record


def test_the_pages_are_found_by_where_their_items_are():
    assert rack.item(TREE, rack.RACK_PATH) == RACK
    assert rack.item(TREE, rack.BOARD_PATH) == BOARD


def test_a_tree_laid_out_otherwise_has_no_such_item():
    with pytest.raises(IdeError) as caught:
        rack.item(TREE[:9], rack.BOARD_PATH)

    assert "not laid out as the one smcint measured" in str(caught.value)
    with pytest.raises(IdeError):
        rack.item([], rack.RACK_PATH)


def test_units_go_in_after_the_ones_the_rack_has_each_by_its_model():
    desk = desk_with(RACK)

    record = run(desk, "add_rack_units", models=["NX-OC4633", "NX-OD4256"])

    assert desk.rack_units == ["NX-OC4633", "NX-OD4256"]
    assert desk.done == [
        ("open_item", RACK),
        ("choose", "rack", 0), ("search", "NX-OC4633"),
        ("insert", "NX-OC4633"),
        ("choose", "rack", 1), ("search", "NX-OD4256"),
        ("insert", "NX-OD4256")]
    assert record.data == {"added": [
        {"model": "NX-OC4633", "name": "N1", "number": "1"},
        {"model": "NX-OD4256", "name": "N2", "number": "2"}]}


def test_a_unit_goes_in_last_whatever_item_was_chosen():
    desk = desk_with(RACK, units=["NX-ID3317", "NX-ID3317"])
    desk.on("open_item", lambda: (
        setattr(desk, "rack_units", ["NX-ID3317", "NX-ID3317"]),
        setattr(desk, "rack_chosen", 1)))

    record = run(desk, "add_rack_units", models=["NX-OC4633"])

    assert desk.rack_units == ["NX-ID3317", "NX-ID3317", "NX-OC4633"]
    assert record.data["added"] == [
        {"model": "NX-OC4633", "name": "N3", "number": "3"}]


def test_a_model_the_toolbox_does_not_have_inserts_nothing():
    desk = desk_with(RACK)

    error, record = refused(desk, "add_rack_units", models=["NX-ZZ9999"])

    assert "the toolbox shows 0 units of the model NX-ZZ9999" in error
    assert desk.rack_units == [] and record.data == {"added": []}


def test_a_model_that_only_begins_another_s_is_not_that_one():
    """The search leaves every model that holds the text; a row is a
    model's when its text is the model and then its version."""
    desk = desk_with(RACK)
    desk.toolbox = ("NX-OC4633", "NX-OC46330")

    run(desk, "add_rack_units", models=["NX-OC4633"])

    assert desk.rack_units == ["NX-OC4633"]

    desk = desk_with(RACK)
    desk.toolbox = ("NX-OC46330", "NX-OC46331")
    error, _record = refused(desk, "add_rack_units", models=["NX-OC4633"])

    assert "shows 0 units of the model NX-OC4633" in error
    assert desk.rack_units == []


def test_what_went_in_before_a_failure_is_in_the_data():
    desk = desk_with(RACK)

    _error, record = refused(desk, "add_rack_units",
                             models=["NX-OC4633", "NX-ZZ9999"])

    assert record.data == {"added": [
        {"model": "NX-OC4633", "name": "N1", "number": "1"}]}


def test_a_row_that_does_not_take_the_focus_gets_no_return():
    desk = desk_with(RACK)
    desk.inserts = False

    error, _record = refused(desk, "add_rack_units", models=["NX-OC4633"])

    assert "could not be chosen and given the focus" in error
    assert desk.rack_units == []


def test_a_return_that_went_nowhere_is_sent_once_more_to_a_row_made_anew():
    """Once, on an IDE just started, Return with the row chosen and
    focused inserted nothing (SPEC 9.1 F103). A row that holds the focus
    no more did not have the key."""
    desk = desk_with(RACK)
    desk.lost_returns = 1
    desk.row_holds_focus = False

    record = run(desk, "add_rack_units", models=["NX-OC4633"])

    assert desk.rack_units == ["NX-OC4633"]
    assert [entry for entry in desk.done if entry[0] == "insert"] \
        == [("insert", "NX-OC4633")] * 2
    assert "chosen once more" in record.notes[0]


def test_a_row_that_still_holds_the_focus_is_not_sent_return_again():
    """It had the key: a second Return would be a second unit, should
    the first be on its way."""
    desk = desk_with(RACK)
    desk.lost_returns = 5

    error, record = refused(desk, "add_rack_units", models=["NX-OC4633"])

    assert "did not come to hold one unit more within 5 s of Return" in error
    assert [entry for entry in desk.done if entry[0] == "insert"] \
        == [("insert", "NX-OC4633")]
    assert record.data == {"added": []}


def test_return_is_sent_twice_at_most():
    desk = desk_with(RACK)
    desk.lost_returns = 5
    desk.row_holds_focus = False

    refused(desk, "add_rack_units", models=["NX-OC4633"])

    assert len([entry for entry in desk.done if entry[0] == "insert"]) == 2
    assert desk.rack_units == []


def test_two_units_where_one_was_inserted_fail_the_operation():
    desk = desk_with(RACK)
    insert = desk.insert_listed

    def twice(main, listed):
        insert(main, listed)
        return insert(main, listed)
    desk.insert_listed = twice

    error, _record = refused(desk, "add_rack_units", models=["NX-OC4633"])

    assert "came to hold 2 units more, where one was inserted" in error


def test_a_unit_the_table_calls_another_model_fails_the_operation():
    desk = desk_with(RACK)
    desk.says_model = False

    error, record = refused(desk, "add_rack_units", models=["NX-OC4633"])

    assert "does not say it is unit 1 of that model" in error
    assert record.data == {"added": []}


def test_a_toolbox_with_no_search_box_inserts_nothing():
    desk = desk_with(RACK)
    desk.has_search = False

    error, _record = refused(desk, "add_rack_units", models=["NX-OC4633"])

    assert "no search box" in error and desk.rack_units == []


def test_a_page_that_is_not_the_rack_s_is_not_worked_in():
    desk = desk_with(BOARD)

    error, _record = refused(desk, "add_rack_units", kind=TimedOut,
                             models=["NX-OC4633"])

    assert "the page did not come up" in error
    assert desk.done == [("open_item", RACK)]


def test_a_rack_that_is_not_a_controller_its_units_and_an_end_is_left():
    desk = desk_with(RACK)
    desk.rack = lambda main: [Listed(name="NXBusMaster", handle=0),
                              Listed(name="Something", handle=1)]

    error, _record = refused(desk, "add_rack_units", models=["NX-OC4633"])

    assert "which is not a controller, its units and an end cover" in error
    assert all(verb != "insert" for verb, *_rest in desk.done)


def test_a_tree_item_that_cannot_be_opened_is_not_waited_for():
    desk = desk_with(RACK)
    desk.opens = False

    error, _record = refused(desk, "add_rack_units", models=["NX-OC4633"])

    assert "its page was not asked for" in error and desk.clock < 5


def test_a_window_that_comes_up_ends_the_inserting():
    desk = desk_with(RACK)
    insert = desk.insert_listed

    def insert_and_ask(main, listed):
        desk.show(shown.message(40, "無法新增單元。", shown.OK))
        return insert(main, listed)
    desk.insert_listed = insert_and_ask

    refused(desk, "add_rack_units", kind=UnexpectedDialog,
            models=["NX-OC4633", "NX-OC4633"])

    assert desk.pressed == [] and len(desk.rack_units) == 1


def test_a_board_is_chosen_in_its_slot_s_list_which_is_shut_again():
    desk = desk_with(BOARD)

    record = run(desk, "set_option_board", slot=1, board="NX1W-MAB22110")

    assert desk.boards == ["NX1W-MAB221", "未安裝"]
    assert desk.done == [("open_item", BOARD), ("open_list", 1),
                         ("choose", "board", 1, "NX1W-MAB221"),
                         ("shut_list", 1)]
    assert record.data["was"] == ["未安裝"]
    assert record.data["now"] == "NX1W-MAB221"
    assert "NX1W-MAB221" in record.data["offered"]


def test_the_second_slot_is_the_second_list():
    desk = desk_with(BOARD)

    run(desk, "set_option_board", slot=2, board="NX1W-CIF0110")

    assert desk.boards == ["未安裝", "NX1W-CIF01"]


def test_a_board_that_is_there_already_is_not_chosen_again():
    desk = desk_with(BOARD, boards=("NX1W-MAB221", "未安裝"))

    run(desk, "set_option_board", slot=1, board="NX1W-MAB22110")

    assert desk.done == [("open_item", BOARD), ("open_list", 1),
                         ("shut_list", 1)]


def test_a_board_the_list_does_not_offer_is_not_chosen_and_the_list_shut():
    desk = desk_with(BOARD)

    error, record = refused(desk, "set_option_board", slot=1,
                            board="NX1W-XYZ0110")

    assert "has 0 boards whose name begins NX1W-XYZ0110" in error
    assert "'NX1W-MAB221'" in error
    assert desk.done[-1] == ("shut_list", 1)
    assert desk.boards == ["未安裝", "未安裝"]
    assert record.data["was"] == ["未安裝"]


def test_a_list_that_did_not_take_the_board_fails_and_is_shut():
    desk = desk_with(BOARD)
    desk.takes_board = False

    error, _record = refused(desk, "set_option_board", kind=TimedOut,
                             slot=1, board="NX1W-MAB22110")

    assert "did not come to show NX1W-MAB221" in error
    assert ("shut_list", 1) in desk.done


def test_a_page_with_fewer_slots_has_no_such_slot():
    desk = desk_with(BOARD, boards=("未安裝",))

    error, _record = refused(desk, "set_option_board", slot=2,
                             board="NX1W-MAB22110")

    assert "1 lists of boards and no slot 2" in error
    assert all(verb != "open_list" for verb, *_rest in desk.done)


def test_a_page_that_is_not_the_option_boards_is_not_worked_in():
    desk = desk_with(RACK)

    error, _record = refused(desk, "set_option_board", kind=TimedOut,
                             slot=1, board="NX1W-MAB22110")

    assert "the page did not come up" in error
    assert desk.done == [("open_item", BOARD)]
