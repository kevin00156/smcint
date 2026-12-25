"""The helper's operations, on a desktop that is not Windows (SPEC 6.5).

What each does to an IDE that behaves, and above all what each does not do
to one that does not: a window nobody named is left alone and reported, a
menu that is not the one measured is not chosen from, and a deletion goes
ahead only on a question that names the unit and nothing else (SPEC D11).
"""
import pytest

from smcint.ide import build, operations
from smcint.ide.dialogs import Item, Window
from smcint.ide.errors import IdeError, NoWindow, TimedOut, UnexpectedDialog
from tests import idewindows as shown
from tests.fakedesk import CHECK_ALL, CLOSE_PROJECT, DELETE, IMPORT, \
    OPEN_LISTED, PERSON, REBUILD, SAVE, SIZING, TITLE, FakeDesk

START_PAGE = "Sysmac Studio (64bit)"
BROWSE = "FilePathArea_ShowSelectFileDialogButton"
EXECUTE = "OkButton"
OVERWRITE_ALL, CLOSE = "覆寫所有差異", "關閉(C)"

EMPTY = {"counts": (("0", "錯誤"), ("0", "警告")), "rows": ()}
ONE_ERROR = {"counts": (("1", "錯誤"), ("0", "警告")),
             "rows": (("1", "未定義的標識符'x'。", "PRG_Demo",
                       "line 16, column 1"),)}

CLAMP = "FC_Clamp {Demo\\Math}"
UNITS = [(11, ("編程", "POUs", "程式", "Motor")),
         (12, ("編程", "POUs", "程式", "Motor2")),
         (13, ("編程", "POUs", "功能", CLAMP))]


def tree_with(units):
    """A project tree as the IDE lays one out, holding these units and,
    outside the place for units, an axis, a task and the program it runs."""
    of_kind = {folder: [unit for unit in units if unit[1][2] == folder]
               for folder in ("程式", "功能", "功能區塊")}
    return [(1, ("設定和安裝",)),
            (2, ("設定和安裝", "運動控制設定")),
            (3, ("設定和安裝", "運動控制設定", "軸設定")),
            (4, ("設定和安裝", "運動控制設定", "軸設定", "X (0,MC1)")),
            (5, ("編程",)),
            (6, ("編程", "POUs")),
            (7, ("編程", "POUs", "程式")), *of_kind["程式"],
            (8, ("編程", "POUs", "功能")), *of_kind["功能"],
            (9, ("編程", "POUs", "功能區塊")), *of_kind["功能區塊"],
            (20, ("編程", "數據")),
            (21, ("編程", "數據", "數據類型")),
            (22, ("編程", "工作")),
            (23, ("編程", "工作", "PrimaryTask")),
            (24, ("編程", "工作", "PrimaryTask", "Motor2"))]


def run(desk, operation, **arguments):
    record = operations.Record()
    operations.OPERATIONS[operation](
        desk, dict({"project": "Line"}, **arguments), record)
    return record


def refused(desk, operation, kind=IdeError, **arguments):
    """Run an operation that must fail; the error and the record."""
    record = operations.Record()
    with pytest.raises(kind) as caught:
        operations.OPERATIONS[operation](
            desk, dict({"project": "Line"}, **arguments), record)
    return caught.value, record


def meanings(record):
    return [window["meaning"] for window in record.windows]


def test_find_says_what_each_ide_window_has_open_and_touches_nothing():
    desk = FakeDesk(TITLE, START_PAGE)
    record = operations.Record()

    operations.find(desk, {}, record)

    assert record.data["windows"] == [
        {"pid": 4000, "title": TITLE, "project": "Line",
         "start_page": False},
        {"pid": 4001, "title": START_PAGE, "project": None,
         "start_page": True}]
    assert desk.done == []


@pytest.mark.parametrize("titles", [
    (), (START_PAGE,), ("Line2 - new_Controller_0 - Sysmac Studio (64bit)",),
    ("Line - new - new_Controller_0 - Sysmac Studio (64bit)",),
    (TITLE, TITLE)])
def test_an_operation_wants_exactly_one_window_showing_its_project(titles):
    desk = FakeDesk(*titles) if titles else FakeDesk(TITLE)
    desk.mains = desk.mains if titles else []

    error, _record = refused(desk, "save", NoWindow)

    assert "'Line'" in str(error)
    assert desk.done == []


def test_the_process_id_tells_two_windows_of_one_project_apart():
    desk = FakeDesk(TITLE, TITLE)

    record = run(desk, "tree", pid=4001)

    assert record.ide == {"pid": 4001, "title": TITLE, "project": "Line"}


def test_a_window_of_another_process_is_not_the_one_asked_for():
    desk = FakeDesk(TITLE)

    refused(desk, "save", NoWindow, pid=5)

    assert desk.done == []


@pytest.mark.parametrize("window", [
    shown.message(9, "要儲存變更嗎？", shown.YES, shown.NO),
    shown.progress(9), shown.import_window(9)])
def test_a_window_that_is_up_already_is_left_alone(window):
    desk = FakeDesk()
    desk.show(window)

    error, _record = refused(desk, "save", UnexpectedDialog)

    assert error.shown["title"] == window.title
    assert desk.done == []


def test_an_ide_that_does_not_answer_is_not_sent_anything():
    desk = FakeDesk()
    desk.answering = False

    refused(desk, "save", TimedOut)

    assert desk.done == []


def test_save_is_the_second_item_of_the_first_menu_and_waits_for_rest():
    desk = FakeDesk()

    def saving():
        desk.answering = False
        desk.at(4, lambda: setattr(desk, "answering", True))

    desk.on(SAVE, saving)

    run(desk, "save")

    assert desk.done == [("open", "0"), ("press", SAVE)]
    assert desk.clock == pytest.approx(
        4 + (operations.REST_LOOKS - 1) * operations.REST_EVERY_S)


def test_the_foreground_goes_back_to_the_window_that_had_it():
    desk = FakeDesk()

    record = run(desk, "save")

    assert desk.front == PERSON and desk.given == [PERSON[0]]
    assert record.handed_back == 1


def test_a_window_that_takes_the_foreground_while_waited_on_gives_it_back():
    desk = FakeDesk()
    desk.on(SAVE, lambda: desk.show(shown.progress(7, "12%")))
    desk.at(2, lambda: setattr(desk, "front", (7, 4000)))
    desk.at(3, lambda: desk.hide(7))

    record = run(desk, "save")

    assert desk.front == PERSON and desk.given == [PERSON[0]] * 2
    assert record.handed_back == 2


def test_a_menu_that_is_not_chosen_from_still_gives_the_foreground_back():
    desk = FakeDesk()
    desk.menus["0"] = "Q" + desk.menus["0"]

    refused(desk, "save")

    assert desk.front == PERSON


@pytest.mark.parametrize("front", [(100, 4000), (0, 0)],
                         ids=["the IDE", "no window"])
def test_the_foreground_is_left_to_the_ide_if_it_had_it_or_nobody(front):
    desk = FakeDesk()
    desk.front = front

    record = run(desk, "save")

    assert desk.given == [] and record.handed_back == 0


def test_a_progress_window_may_pass_and_is_reported_once():
    desk = FakeDesk()
    desk.on(SAVE, lambda: desk.show(shown.progress(7, "12%")))
    desk.at(3, lambda: desk.hide(7))

    record = run(desk, "save")

    assert record.windows == [{"title": "", "text": "12%",
                               "buttons": ["取消"], "meaning": "progress",
                               "answer": None}]
    assert desk.clock > 3


def test_a_window_with_nothing_in_it_may_pass_and_is_waited_out():
    desk = FakeDesk()
    empty = Window(7, "", "HwndWrapper[SysmacStudio.exe;;x]", "", (),
                   element_class="Window")
    desk.on(SAVE, lambda: desk.show(empty))
    desk.at(3, lambda: desk.hide(7))

    record = run(desk, "save")

    assert record.windows == [{"title": "", "text": "", "buttons": [],
                               "meaning": "unknown", "answer": None}]
    assert desk.clock > 3


def test_a_window_nobody_named_ends_the_operation_and_is_not_answered():
    desk = FakeDesk()
    desk.on(SAVE, lambda: desk.show(
        shown.message(7, "磁碟已滿。", shown.OK, title="錯誤")))

    error, _record = refused(desk, "save", UnexpectedDialog)

    assert error.shown == {"title": "錯誤", "text": "磁碟已滿。",
                           "buttons": [shown.OK]}
    assert "錯誤" in str(error) and "磁碟已滿。" in str(error)
    assert desk.pressed == [SAVE]


def test_an_ide_that_never_rests_times_out_at_the_bound_given():
    desk = FakeDesk()
    desk.on(SAVE, lambda: setattr(desk, "answering", False))

    refused(desk, "save", TimedOut, timeout=10)

    assert 10 <= desk.clock < 12


def test_a_window_that_closes_while_it_is_read_is_looked_at_again():
    desk = FakeDesk()

    def flicker():
        desk.unreadable = True
        desk.at(1, lambda: setattr(desk, "unreadable", False))

    desk.on(SAVE, flicker)

    run(desk, "save")

    assert desk.clock >= 1 + (operations.REST_LOOKS - 1) \
        * operations.REST_EVERY_S


@pytest.mark.parametrize("menu, opened", [("", []), ("0", ["0"])])
def test_an_item_without_the_measured_key_is_not_chosen(menu, opened):
    desk = FakeDesk()
    desk.menus[menu] = "Q" + desk.menus[menu]

    error, _record = refused(desk, "save")

    assert "nothing was chosen" in str(error)
    assert "item " in str(error)
    assert desk.pressed == []
    assert desk.done == [("open", key) for key in opened] \
        + [("collapse", key) for key in opened]


def test_the_next_menu_along_has_another_key_there_and_is_refused():
    desk = FakeDesk()
    desk.menus["4"] = desk.menus["5"]

    refused(desk, "rebuild")

    assert desk.pressed == []


def test_a_menu_too_short_for_the_position_is_refused():
    desk = FakeDesk()
    desk.menus["0"] = "C"

    refused(desk, "save")

    assert desk.pressed == []


@pytest.mark.parametrize("file_menu", ["CSANIEMGPX", "CSANIEMGPRX",
                                       "CSANIEMGPRXZZ"])
def test_items_a_version_adds_at_the_end_do_not_matter(file_menu):
    """1.54 holds ten items in File, 1.63 and 1.68 eleven."""
    desk = FakeDesk()
    desk.menus["0"] = file_menu

    run(desk, "save")

    assert desk.pressed == [SAVE]


def test_a_disabled_item_is_not_pressed():
    desk = FakeDesk()
    desk.disabled.add(SAVE)

    error, _record = refused(desk, "save")

    assert "disabled" in str(error)
    assert desk.pressed == []
    assert desk.done[-1] == ("collapse", "0")


def test_an_ide_that_leaves_the_project_is_not_touched_again():
    desk = FakeDesk()
    desk.on(REBUILD, lambda: desk.titles.update({100: START_PAGE}))
    desk.show()

    error, _record = refused(desk, "rebuild", NoWindow)

    assert START_PAGE in str(error)
    assert desk.pressed == [REBUILD]


def building(desk, result, seconds=5, checked=None):
    """An IDE that asks, rebuilds under a progress window, then shows
    this; and shows `checked`, if given, once Check All Programs is
    chosen after it."""
    box = shown.message(21, shown.REBUILD, shown.YES, shown.NO)

    def build():
        desk.hide(21)
        desk.show(shown.progress(22))
        desk.view = EMPTY
        desk.at(desk.clock + seconds, done)

    def done():
        desk.hide(22)
        desk.view = result

    desk.on(REBUILD, lambda: desk.show(box))
    desk.on(shown.YES, build)
    if checked is not None:
        desk.on(CHECK_ALL, lambda: setattr(desk, "view", checked))


def test_rebuild_answers_its_one_question_and_reads_the_view():
    desk = FakeDesk()
    building(desk, ONE_ERROR)

    record = run(desk, "rebuild")

    assert desk.pressed == [REBUILD, shown.YES, CHECK_ALL]
    assert meanings(record) == ["rebuild_confirmation", "progress"]
    assert record.windows[0]["answer"] == shown.YES
    assert record.data == {
        "errors": 1, "warnings": 0, "complete": True, "seconds": 27.0,
        "rows": [{"description": "未定義的標識符'x'。", "program": "PRG_Demo",
                  "location": "line 16, column 1", "line": 16, "column": 1,
                  "rung": None}],
        "check": build.parse(ONE_ERROR)}
    assert record.notes == []


def test_the_check_after_the_rebuild_is_read_as_a_view_of_its_own():
    """The Rebuild's view lacks the warnings only Check All Programs
    gives (SPEC 9.1 F114)."""
    desk = FakeDesk()
    warned = {"counts": (("1", "錯誤"), ("2", "警告")),
              "rows": ONE_ERROR["rows"] + tuple(
                  ("%d" % number, "shared between tasks", "全局变量",
                   "g_%d, 網路公開" % number) for number in (2, 3))}
    building(desk, ONE_ERROR, checked=warned)

    record = run(desk, "rebuild")

    assert desk.pressed == [REBUILD, shown.YES, CHECK_ALL]
    assert (record.data["errors"], record.data["warnings"]) == (1, 0)
    check = record.data["check"]
    assert (check["errors"], check["warnings"], check["complete"]) \
        == (1, 2, True)
    assert [row["program"] for row in check["rows"]] \
        == ["PRG_Demo", "全局变量", "全局变量"]


def test_a_check_view_holding_fewer_rows_than_it_counts_is_noted():
    desk = FakeDesk()
    building(desk, EMPTY, checked=dict(
        EMPTY, counts=(("0", "錯誤"), ("110", "警告"))))

    record = run(desk, "rebuild")

    assert record.data["complete"] and not record.data["check"]["complete"]
    assert record.notes == ["the check view shows fewer rows than it counts; "
                            "the rows it has not made are missing"]


def test_a_build_that_is_over_at_once_still_takes_twenty_seconds():
    desk = FakeDesk()
    building(desk, EMPTY, seconds=0.5)

    record = run(desk, "rebuild")

    assert record.data["seconds"] >= 20
    assert record.data["errors"] == 0


def test_a_long_build_is_waited_for_under_its_progress_window():
    desk = FakeDesk()
    building(desk, ONE_ERROR, seconds=200)

    record = run(desk, "rebuild")

    assert record.data["errors"] == 1
    assert 200 < record.data["seconds"] < 215


def test_a_result_that_lands_late_is_the_one_reported():
    desk = FakeDesk()
    building(desk, EMPTY, seconds=1)
    desk.at(25, lambda: setattr(desk, "view", ONE_ERROR))

    record = run(desk, "rebuild")

    assert record.data["errors"] == 1


def test_a_view_holding_fewer_rows_than_it_counts_is_noted():
    desk = FakeDesk()
    building(desk, dict(ONE_ERROR, counts=(("30", "錯誤"), ("0", "警告"))),
             checked=EMPTY)

    record = run(desk, "rebuild")

    assert not record.data["complete"]
    assert len(record.notes) == 1


def test_rebuild_waits_while_an_ide_just_started_has_it_disabled():
    desk = FakeDesk()
    building(desk, EMPTY)
    desk.disabled.add(REBUILD)
    desk.at(desk.clock + 30, lambda: desk.disabled.discard(REBUILD))

    record = run(desk, "rebuild")

    assert desk.pressed == [REBUILD, shown.YES, CHECK_ALL]
    assert record.data["errors"] == 0


def test_rebuild_waits_while_its_item_offers_no_way_to_press_it():
    desk = FakeDesk()
    building(desk, EMPTY)
    desk.unpressable.add(REBUILD)
    desk.at(desk.clock + 4, lambda: desk.unpressable.discard(REBUILD))

    record = run(desk, "rebuild")

    assert desk.pressed == [REBUILD, shown.YES, CHECK_ALL]
    assert record.data["errors"] == 0


def test_rebuild_whose_item_stays_unpressable_says_so_in_the_end():
    desk = FakeDesk()
    building(desk, EMPTY)
    desk.unpressable.add(REBUILD)

    error, _record = refused(desk, "rebuild")

    assert "no way to press it" in str(error)
    assert desk.pressed == []
    assert desk.clock >= operations.ENABLED_WITHIN_S


def test_an_unpressable_item_is_not_pressed_and_its_menu_is_closed():
    desk = FakeDesk()
    desk.unpressable.add(SAVE)

    error, _record = refused(desk, "save")

    assert "no way to press it" in str(error)
    assert desk.pressed == []
    assert desk.done[-1] == ("collapse", "0")


def test_rebuild_that_stays_disabled_is_refused_in_the_end():
    desk = FakeDesk()
    building(desk, EMPTY)
    desk.disabled.add(REBUILD)

    error, _record = refused(desk, "rebuild")

    assert "disabled" in str(error)
    assert desk.pressed == []
    assert desk.clock >= operations.ENABLED_WITHIN_S


@pytest.mark.parametrize("box", [
    shown.message(21, "控制器將被重設。確定要繼續嗎？", shown.YES, shown.NO),
    shown.message(21, shown.SAVE_NOTICE, shown.YES, shown.NO),
    shown.message(21, shown.REBUILD, shown.YES, shown.NO, "取消"),
    shown.message(21, shown.REBUILD, shown.OK),
    shown.import_window(21)])
def test_any_question_but_the_rebuild_s_own_is_not_answered(box):
    desk = FakeDesk()
    desk.on(REBUILD, lambda: desk.show(box))

    error, _record = refused(desk, "rebuild", UnexpectedDialog)

    assert error.shown["title"] == box.title
    assert desk.pressed == [REBUILD]


def test_no_question_after_rebuild_is_a_timeout():
    desk = FakeDesk()

    refused(desk, "rebuild", TimedOut)

    assert desk.pressed == [REBUILD]


def test_a_dialog_during_the_build_ends_the_wait():
    desk = FakeDesk()
    building(desk, EMPTY, seconds=100)
    desk.at(30, lambda: desk.show(
        shown.message(23, "編譯已中止。", shown.OK)))

    error, record = refused(desk, "rebuild", UnexpectedDialog)

    assert error.shown["text"] == "編譯已中止。"
    assert desk.pressed == [REBUILD, shown.YES]
    assert "errors" not in record.data


def test_a_build_view_that_never_shows_is_a_timeout_and_not_a_result():
    desk = FakeDesk()
    building(desk, None)

    _error, record = refused(desk, "rebuild", TimedOut, timeout=90)

    assert "errors" not in record.data
    assert 90 <= desk.clock < 100


def importing(desk, path, notice=False, compare=None, lands=None):
    """An IDE that takes an import the way 1.63 does.

    `compare` is how long the compare window takes to put its buttons up,
    None for an import that overwrites nothing; `lands` is the path the
    file box shows after the file dialog, when not the one it was given.
    """
    window = shown.import_window(31)
    done = shown.message(35, shown.IMPORT_DONE, shown.OK)

    def saved():
        desk.hide(30)
        desk.show(shown.progress(39))
        desk.at(desk.clock + 2, lambda: (desk.hide(39), desk.show(window)))

    def chosen():
        desk.hide(32)
        desk.replace(shown.import_window(31, shows=lands or path,
                                         execute=True))

    def execute():
        desk.hide(31)
        desk.show(shown.progress(33, "100%", bar="CircularProgressBar"))
        desk.at(desk.clock + 2, converted)

    def converted():
        desk.hide(33)
        if compare is None:
            return desk.show(done)
        desk.show(shown.compare_window(34, built=False))
        desk.at(desk.clock + compare,
                lambda: desk.replace(shown.compare_window(34)))

    desk.on(IMPORT, lambda: desk.show(
        shown.message(30, shown.SAVE_NOTICE, "yes, save", "no", title="Line")
        if notice else window))
    desk.on("yes, save", saved)
    desk.on(BROWSE, lambda: desk.show(shown.file_dialog(32)))
    desk.on("file", chosen)
    desk.on(EXECUTE, execute)
    desk.on(OVERWRITE_ALL, lambda: desk.at(
        desk.clock + 1, lambda: desk.replace(
            shown.compare_window(34, overwritable=False))))
    desk.on(CLOSE, lambda: (desk.hide(34), desk.show(done)))
    desk.on(shown.OK, lambda: desk.hide(35))


@pytest.fixture
def xml(tmp_path):
    path = tmp_path / "import.xml"
    path.write_bytes(b"<Project/>")
    return str(path)


def test_an_import_that_overwrites_nothing(xml):
    desk = FakeDesk()
    importing(desk, xml)

    record = run(desk, "import_xml", path=xml)

    assert desk.done == [
        ("open", "7"), ("open", "7.8"), ("press", IMPORT), ("press", BROWSE),
        ("file", xml), ("press", EXECUTE), ("press", shown.OK)]
    assert meanings(record) == ["import_window", "file_dialog", "progress",
                                "import_done"]
    assert record.windows[1]["answer"] == xml
    assert record.windows[3]["answer"] == shown.OK
    assert record.data == {"overwrote": False}


def test_an_import_from_the_tools_menu_of_1_54(xml):
    desk = FakeDesk()
    desk.menus["7"] = "TVVBECPIXAMGUNLSO"
    importing(desk, xml)

    record = run(desk, "import_xml", path=xml)

    assert ("press", IMPORT) in desk.done
    assert record.data == {"overwrote": False}


def test_the_save_notice_is_answered_when_it_comes(xml):
    desk = FakeDesk()
    importing(desk, xml, notice=True)

    record = run(desk, "import_xml", path=xml)

    assert desk.pressed[:2] == [IMPORT, "yes, save"]
    assert meanings(record)[:3] == ["save_notice", "progress",
                                    "import_window"]


def test_the_compare_window_is_told_to_overwrite_all_and_then_closed(xml):
    desk = FakeDesk()
    importing(desk, xml, compare=6)

    record = run(desk, "import_xml", path=xml)

    assert desk.pressed == [IMPORT, BROWSE, EXECUTE, OVERWRITE_ALL, CLOSE,
                            shown.OK]
    assert record.data == {"overwrote": True}
    assert [window["answer"] for window in record.windows
            if window["meaning"] == "compare_window"] == [OVERWRITE_ALL]


def test_the_compare_window_is_not_closed_before_it_has_overwritten(xml):
    desk = FakeDesk()
    importing(desk, xml, compare=1)
    desk.on(OVERWRITE_ALL, lambda: None)

    refused(desk, "import_xml", TimedOut, path=xml, timeout=20)

    assert desk.pressed[-1] == OVERWRITE_ALL


def test_a_file_that_is_not_there_is_refused_before_the_ide_is_touched(
        tmp_path):
    desk = FakeDesk()

    error, _record = refused(desk, "import_xml",
                             path=str(tmp_path / "missing.xml"))

    assert "missing.xml" in str(error)
    assert desk.done == []


def test_execute_is_not_pressed_on_another_file_than_the_one_given(xml):
    desk = FakeDesk()
    importing(desk, xml, lands="C:\\somewhere\\other.xml")

    refused(desk, "import_xml", TimedOut, path=xml)

    assert EXECUTE not in desk.pressed


def test_execute_is_not_pressed_while_it_is_disabled(xml):
    desk = FakeDesk()
    importing(desk, xml)
    desk.on("file", lambda: (desk.hide(32), desk.replace(
        shown.import_window(31, shows=xml, execute=False))))

    error, _record = refused(desk, "import_xml", TimedOut, path=xml)

    assert "shows the file and can execute" in str(error)
    assert EXECUTE not in desk.pressed


def test_the_file_box_may_write_the_same_path_another_way(xml):
    desk = FakeDesk()
    importing(desk, xml, lands=xml.upper().replace("\\", "/"))

    run(desk, "import_xml", path=xml)

    assert EXECUTE in desk.pressed


def test_what_the_file_dialog_objects_to_is_reported_and_left(xml):
    desk = FakeDesk()
    importing(desk, xml)
    desk.on("file", lambda: desk.show(
        shown.system_message(36, "找不到檔案。\n請檢查檔案名稱。")))

    error, _record = refused(desk, "import_xml", UnexpectedDialog, path=xml)

    assert "找不到檔案。" in error.shown["text"]
    assert EXECUTE not in desk.pressed


def test_an_import_that_ends_in_another_sentence_is_not_acknowledged(xml):
    desk = FakeDesk()
    importing(desk, xml)
    desk.on(EXECUTE, lambda: (desk.hide(31), desk.show(
        shown.message(35, "IEC 61131-10 XML 匯入失敗。", shown.OK))))

    error, _record = refused(desk, "import_xml", UnexpectedDialog, path=xml)

    assert error.shown["text"] == "IEC 61131-10 XML 匯入失敗。"
    assert shown.OK not in desk.pressed


def deleting(desk, asks_about=None):
    """An IDE with three units that asks before it deletes the selected one.

    `asks_about` makes its question name something else, as the IDE's does
    when its own idea of the selection is not the tree's.
    """
    desk.items = tree_with(UNITS)
    labels = {handle: path[-1] for handle, path in desk.items}

    def selected():
        return [what for verb, what in desk.done if verb == "select"][-1]

    def deleted():
        desk.hide(41)
        desk.items = [item for item in desk.items if item[0] != selected()]

    desk.on(DELETE, lambda: desk.show(shown.message(
        41, shown.DELETE % (asks_about or labels[selected()]),
        shown.YES, shown.NO, title="刪除")))
    desk.on(shown.YES, deleted)
    desk.on(shown.NO, lambda: desk.hide(41))


def test_each_unit_is_selected_asked_about_and_deleted_in_turn():
    desk = FakeDesk()
    deleting(desk)

    record = run(desk, "delete_units", labels=[CLAMP, "Motor"])

    assert desk.done == [
        ("select", 13), ("open", "1"), ("press", DELETE),
        ("press", shown.YES),
        ("select", 11), ("open", "1"), ("press", DELETE),
        ("press", shown.YES)]
    assert record.data == {"deleted": [CLAMP, "Motor"]}
    assert units_of(desk) == [12]
    assert meanings(record) == ["delete_question", "delete_question"]
    assert record.windows[0]["text"] == shown.DELETE % CLAMP


def units_of(desk):
    return sorted(handle for handle, _path in desk.items
                  if handle in (11, 12, 13))


def test_the_tree_is_listed_without_its_padding():
    desk = FakeDesk()
    desk.items = list(UNITS)

    record = run(desk, "tree")

    assert record.data["items"] == [{"path": list(path)}
                                    for _handle, path in UNITS]
    assert desk.done == []


@pytest.mark.parametrize("label", [
    "Moto", "motor", "FC_Clamp", "Gone",
    "POUs", "程式", "編程", "X (0,MC1)", "PrimaryTask", "數據類型"],
    ids=["a beginning", "another case", "without its namespace", "no item",
         "the units' folder", "a kind's folder", "a root", "an axis",
         "a task", "the data types"])
def test_a_label_that_is_no_unit_deletes_nothing(label):
    desk = FakeDesk()
    deleting(desk)

    error, record = refused(desk, "delete_units", labels=[label])

    assert "0 units" in str(error)
    assert desk.done == []
    assert record.data == {"deleted": []}


def test_a_program_a_task_runs_is_deleted_as_the_unit_it_is():
    """It is in the tree a second time under its task, and that item is
    not the one selected."""
    desk = FakeDesk()
    deleting(desk)

    record = run(desk, "delete_units", labels=["Motor2"])

    assert [what for verb, what in desk.done if verb == "select"] == [12]
    assert record.data == {"deleted": ["Motor2"]}


def test_a_label_two_units_carry_deletes_neither():
    desk = FakeDesk()
    deleting(desk)
    desk.items.insert(desk.items.index(UNITS[2]),
                      (14, ("編程", "POUs", "功能", "Motor")))

    error, _record = refused(desk, "delete_units", labels=["Motor"])

    assert "編程 > POUs > 程式 > Motor" in str(error)
    assert "編程 > POUs > 功能 > Motor" in str(error)
    assert desk.done == []


@pytest.mark.parametrize("change", [
    lambda items: items.insert(0, (90, ("多視圖瀏覽器",))),
    lambda items: items.remove((20, ("編程", "數據"))),
    lambda items: items.insert(
        items.index((20, ("編程", "數據"))), (91, ("編程", "POUs", "庫")))],
    ids=["a third root", "two parts of programming", "a fourth kind"])
def test_a_tree_laid_out_otherwise_has_nothing_known_to_be_a_unit(change):
    desk = FakeDesk()
    deleting(desk)
    change(desk.items)

    error, record = refused(desk, "delete_units", labels=["Motor"])

    assert "not laid out" in str(error)
    assert desk.done == []
    assert record.data == {"deleted": []}


@pytest.mark.parametrize("selects", [(False, True), (True, False),
                                     (False, False)])
def test_delete_is_not_chosen_unless_the_item_is_selected_with_the_focus(
        selects):
    desk = FakeDesk()
    deleting(desk)
    desk.selects = selects

    refused(desk, "delete_units", labels=["Motor"])

    assert desk.done == [("select", 11)]


def test_no_question_after_delete_is_a_failure_and_not_a_deletion():
    desk = FakeDesk()
    deleting(desk)
    desk.on(DELETE, lambda: None)

    error, record = refused(desk, "delete_units", labels=["Motor"])

    assert error.failure == "failed"
    assert "no confirmation" in str(error)
    assert record.data == {"deleted": []}
    assert units_of(desk) == [11, 12, 13]


@pytest.mark.parametrize("asks_about", [
    "new_Controller_0", "Motor2", "Motor {Demo}", "Motor\n - Motor2"])
def test_a_question_about_anything_else_is_answered_no(asks_about):
    desk = FakeDesk()
    deleting(desk, asks_about)

    error, record = refused(desk, "delete_units", labels=["Motor", CLAMP])

    assert asks_about.split("\n")[0] in str(error)
    assert desk.pressed == [DELETE, shown.NO]
    assert record.data == {"deleted": []}
    assert record.windows[-1]["answer"] == shown.NO
    assert units_of(desk) == [11, 12, 13]


def test_what_was_deleted_before_a_failure_is_still_reported():
    desk = FakeDesk()
    deleting(desk)

    def ask_about_the_controller_the_second_time():
        desk.on(DELETE, lambda: desk.show(shown.message(
            41, shown.DELETE % "new_Controller_0", shown.YES, shown.NO)))
        desk.hide(41)
        desk.items = [item for item in desk.items if item[0] != 11]

    desk.on(shown.YES, ask_about_the_controller_the_second_time)

    _error, record = refused(desk, "delete_units", labels=["Motor", CLAMP])

    assert record.data == {"deleted": ["Motor"]}
    assert desk.pressed == [DELETE, shown.YES, DELETE, shown.NO]


@pytest.mark.parametrize("text", [
    shown.SAVE_NOTICE, "Motor 正在使用中。確定要刪除嗎？",
    "無法刪除以下項。\n\n - Motor"])
def test_another_question_with_two_answers_gets_the_second(text):
    desk = FakeDesk()
    deleting(desk)
    desk.on(DELETE, lambda: desk.show(
        shown.message(41, text, shown.YES, shown.NO)))

    refused(desk, "delete_units", labels=["Motor"])

    assert desk.pressed == [DELETE, shown.NO]
    assert units_of(desk) == [11, 12, 13]


@pytest.mark.parametrize("window", [
    shown.message(41, shown.DELETE % "Motor", shown.YES, shown.NO, "取消"),
    shown.message(41, shown.DELETE % "Motor", shown.OK),
    shown.import_window(41),
    shown.system_message(41, shown.DELETE % "Motor")])
def test_a_window_that_is_no_yes_or_no_question_is_left_as_it_is(window):
    desk = FakeDesk()
    deleting(desk)
    desk.on(DELETE, lambda: desk.show(window))

    error, _record = refused(desk, "delete_units", UnexpectedDialog,
                             labels=["Motor"])

    assert error.shown["title"] == window.title
    assert desk.pressed == [DELETE]


def test_an_item_still_in_the_tree_after_yes_is_not_called_deleted():
    desk = FakeDesk()
    deleting(desk)
    desk.on(shown.YES, lambda: desk.hide(41))

    error, record = refused(desk, "delete_units", labels=["Motor"])

    assert "still has" in str(error)
    assert record.data == {"deleted": []}


SIZING_ASKS = ("電機選型工具結果檔案被匯入到目前控制器。\r\n匯入處理不能復原。\r\n"
               "確定要繼續嗎？")
SIZING_DONE = "匯入完成。\r\n檢查EtherCAT和運動控制設定。"
SIZING_SKIPPED = ("匯入完成。\r\n因為匯入檔案無效，一些數據無法被匯入。\r\n"
                  "參照輸出標籤頁的詳細訊息並檢查電機選型工具的設定。")
SIZING_REFUSED = ("匯入無法執行，因為電機選型工具結果檔案中的節點位址重複。\r\n"
                  "檢查電機選型工具的設定。")


def sizing(desk, ending):
    """The IDE as the manual tells its sizing tool import (W504 p.8-157)."""
    desk.on(SIZING, lambda: desk.show(
        shown.message(40, SIZING_ASKS, shown.YES, shown.NO)))
    desk.on(shown.YES, lambda: (desk.hide(40),
                                desk.show(shown.file_dialog(41))))
    desk.on("file", lambda: (desk.hide(41), desk.show(
        shown.message(42, ending, shown.OK))))
    desk.on(shown.OK, lambda: desk.hide(42))
    desk.said = {"outputView": ["[軸名稱:A] [軸號:0] 軸設定被新增。"]}


def test_a_sizing_tool_file_is_confirmed_chosen_and_acknowledged(xml):
    desk = FakeDesk()
    sizing(desk, SIZING_DONE)

    record = run(desk, "import_sizing", path=xml)

    assert desk.done == [("open", "7"), ("press", SIZING),
                         ("press", shown.YES), ("file", xml),
                         ("press", shown.OK)]
    assert meanings(record) == ["sizing_confirmation", "file_dialog",
                                "sizing_done"]
    assert record.data == {"resumed": False, "skipped": False,
                           "output": desk.said}


def test_the_file_dialog_and_the_import_s_progress_may_linger(xml):
    desk = FakeDesk()
    sizing(desk, SIZING_DONE)
    importing = Window(43, "", "HwndWrapper[SysmacStudio.exe;;x]", "",
                       (Item(kind=50020, class_name="TextBlock",
                             name="匯入..."),), element_class="Window")
    desk.on("file", lambda: (desk.at(desk.clock + 1, lambda: (
        desk.hide(41), desk.show(importing))), desk.at(
            desk.clock + 3, lambda: (desk.hide(43), desk.show(
                shown.message(42, SIZING_DONE, shown.OK))))))

    record = run(desk, "import_sizing", path=xml)

    assert meanings(record) == ["sizing_confirmation", "file_dialog",
                                "unknown", "sizing_done"]


def test_an_import_s_end_left_up_is_answered_and_nothing_more_imported(xml):
    desk = FakeDesk()
    sizing(desk, SIZING_DONE)
    desk.show(shown.message(42, SIZING_DONE, shown.OK))

    record = run(desk, "import_sizing", path=xml)

    assert desk.done == [("press", shown.OK)]
    assert record.data["resumed"] is True and desk.shown == []


def test_a_sizing_tool_file_partly_skipped_says_so(xml):
    desk = FakeDesk()
    sizing(desk, SIZING_SKIPPED)

    record = run(desk, "import_sizing", path=xml)

    assert record.data["skipped"] is True


def test_a_sizing_tool_file_refused_whole_is_acknowledged_and_fails(xml):
    desk = FakeDesk()
    sizing(desk, SIZING_REFUSED)

    error, record = refused(desk, "import_sizing", path=xml)

    assert "節點位址重複" in str(error)
    assert desk.pressed[-1] == shown.OK and desk.shown == []
    assert meanings(record)[-1] == "sizing_addresses_twice"


def test_an_item_there_without_the_sizing_import_key_is_not_chosen(xml):
    desk = FakeDesk()
    tools = desk.menus["7"]
    desk.menus["7"] = tools[:10] + "G" + tools[11:]

    error, _record = refused(desk, "import_sizing", path=xml)

    assert "item 10" in str(error) and "access keys M" in str(error)
    assert desk.pressed == []


def test_a_controller_with_errors_is_refused_before_anything_is_asked(xml):
    desk = FakeDesk()
    sizing(desk, SIZING_DONE)
    desk.on(SIZING, lambda: desk.show(shown.message(
        42, "因為目前控制器有錯誤，匯入無法執行。\r\n"
        "刪除EtherCAT從設備，軸設定，和/或軸組設定中的錯誤，然後重試。",
        shown.OK)))

    error, _record = refused(desk, "import_sizing", path=xml)

    assert "控制器有錯誤" in str(error)
    assert desk.pressed[-1] == shown.OK and desk.shown == []



def test_close_project_chooses_file_close_and_waits_for_the_start_page():
    desk = FakeDesk()
    desk.on(CLOSE_PROJECT, lambda: desk.at(desk.clock + 1, lambda: (
        desk.titles.update({100: START_PAGE}))))

    run(desk, "close_project")

    assert desk.done == [("open", "0"), ("press", CLOSE_PROJECT)]
    assert desk.titles[100] == START_PAGE


def test_close_project_leaves_a_question_up_and_fails():
    desk = FakeDesk()
    desk.on(CLOSE_PROJECT, lambda: desk.show(
        shown.message(40, "確定結束前儲存專案？", shown.YES, shown.NO)))

    refused(desk, "close_project", kind=UnexpectedDialog)

    assert shown.YES not in desk.pressed and shown.NO not in desk.pressed


def listing(*names, lists_at=0.0):
    desk = FakeDesk(START_PAGE)
    desk.listed = list(names)
    desk.lists_at = lists_at
    desk.on(OPEN_LISTED, lambda: desk.at(desk.clock + 2, lambda: (
        desk.titles.update({100: TITLE}))))
    return desk


def test_open_listed_chooses_the_row_of_that_name_and_opens_it():
    desk = listing("Other", "Line")

    run(desk, "open_listed", pid=4000)

    assert desk.done == [("show_projects", 100), ("choose", "Line"),
                         ("press", OPEN_LISTED)]
    assert desk.titles[100] == TITLE


def test_open_listed_gives_back_the_foreground_the_start_page_took():
    desk = listing("Line")
    desk.has_open_project = False
    shown_projects = desk.show_projects

    def show_and_take(main):
        desk._take_foreground()
        return shown_projects(main)
    desk.show_projects = show_and_take

    refused(desk, "open_listed", pid=4000)

    assert desk.given == [PERSON[0]] and desk.front == PERSON


def test_open_listed_waits_for_the_list_to_be_made():
    desk = listing("Other", "Line", lists_at=3.0)

    run(desk, "open_listed", pid=4000)

    assert desk.pressed == [OPEN_LISTED]


def test_open_listed_opens_nothing_when_no_row_has_the_name():
    desk = listing("Other", "Line-2", "line")

    error, _record = refused(desk, "open_listed", pid=4000)

    assert "has 3 rows, 0 of them named 'Line'" in str(error)
    assert desk.pressed == [] and ("choose", "Line") not in desk.done


def test_open_listed_opens_nothing_it_cannot_tell_apart():
    desk = listing("Line", "Line")

    error, _record = refused(desk, "open_listed", pid=4000)

    assert "2 of them named 'Line'" in str(error)
    assert desk.pressed == []


def test_open_listed_opens_nothing_while_another_row_is_the_one_chosen():
    desk = listing("Other", "Line")
    desk.chosen = 0
    desk.takes_choice = False

    refused(desk, "open_listed", kind=TimedOut, pid=4000)

    assert desk.pressed == []


def test_open_listed_needs_the_open_project_view():
    desk = listing("Line")
    desk.has_open_project = False

    error, _record = refused(desk, "open_listed", pid=4000)

    assert "Open Project" in str(error) and desk.pressed == []


def test_open_listed_leaves_a_window_that_is_up_and_opens_nothing():
    desk = listing("Line")
    desk.show(shown.message(40, "確定結束？", shown.YES, shown.NO))

    refused(desk, "open_listed", kind=UnexpectedDialog, pid=4000)

    assert desk.done == []


def test_open_listed_opens_nothing_over_a_window_that_came_once_chosen():
    desk = listing("Other", "Line")
    box = shown.message(40, "確定結束？", shown.YES, shown.NO)
    desk.on("choose", lambda: desk.show(box))

    error, _record = refused(desk, "open_listed", kind=UnexpectedDialog,
                             pid=4000)

    assert error.shown["text"] == "確定結束？"
    assert desk.pressed == [] and desk.shown == [box]


def test_open_listed_chooses_nothing_over_a_window_that_came_meanwhile():
    desk = listing("Other", "Line", lists_at=3.0)
    box = shown.message(40, "確定結束？", shown.YES, shown.NO)
    desk.at(1.0, lambda: desk.show(box))

    refused(desk, "open_listed", kind=UnexpectedDialog, pid=4000)

    assert desk.done == [("show_projects", 100)] and desk.shown == [box]


def test_open_listed_opens_only_once_a_progress_window_has_gone():
    desk = listing("Line")
    desk.on("choose", lambda: (
        desk.show(shown.progress(41)),
        desk.at(desk.clock + 2, lambda: desk.hide(41))))
    opened = desk._on[OPEN_LISTED]
    up = []
    desk.on(OPEN_LISTED, lambda: (up.append(list(desk.shown)), opened()))

    record = run(desk, "open_listed", pid=4000)

    assert up == [[]]
    assert meanings(record) == ["progress"]


def test_open_listed_looks_at_no_window_that_shows_a_project():
    desk = FakeDesk(TITLE)
    desk.listed = ["Line"]

    refused(desk, "open_listed", kind=NoWindow, pid=4000)

    assert desk.done == []


def test_close_start_page_closes_the_ide_of_that_process_on_its_start_page():
    desk = FakeDesk(TITLE, START_PAGE)
    desk.on("close", lambda: desk.alive.discard(4001))

    record = operations.Record()
    operations.close_start_page(desk, {"pid": 4001}, record)

    assert desk.done == [("close", 101)]
    assert record.ide == {"pid": 4001, "title": START_PAGE, "project": None}


def test_close_start_page_touches_no_ide_that_shows_a_project():
    desk = FakeDesk(TITLE, START_PAGE)

    with pytest.raises(NoWindow) as caught:
        operations.close_start_page(desk, {"pid": 4000}, operations.Record())

    assert "0 IDE windows of process 4000 show their start page"         in str(caught.value)
    assert desk.done == []


def test_close_start_page_leaves_a_window_that_is_up_and_closes_nothing():
    desk = FakeDesk(START_PAGE)
    desk.show(shown.message(40, "確定結束前儲存專案？", shown.YES, shown.NO))

    with pytest.raises(UnexpectedDialog):
        operations.close_start_page(desk, {"pid": 4000}, operations.Record())

    assert desk.done == []


def test_close_start_page_leaves_a_question_on_the_way_up_and_fails():
    desk = FakeDesk(START_PAGE)
    desk.on("close", lambda: desk.show(
        shown.message(40, "確定結束？", shown.YES, shown.NO)))

    with pytest.raises(UnexpectedDialog):
        operations.close_start_page(desk, {"pid": 4000}, operations.Record())

    assert desk.pressed == [] and 4000 in desk.alive
