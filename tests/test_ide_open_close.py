"""The helper starting an IDE on a project file and closing one (SPEC 6.5).

Starting: the window worked on is the one that was not there before, and
it is waited for until it shows a project. Closing: the IDE's question
whether to save is answered as the request says and never otherwise, and
the IDE is closed when its process has gone, not when its window has.
"""
import pytest

from smcint.ide import operations
from smcint.ide.dialogs import Main
from smcint.ide.errors import IdeError, TimedOut, UnexpectedDialog
from tests import idewindows as shown
from tests.fakedesk import TITLE, FakeDesk

START_PAGE = "Sysmac Studio (64bit)"
COPY = "smcint-build-0a1b2c3d - new_Controller_0 - Sysmac Studio (64bit)"
SAVE_FIRST = "確定結束前儲存專案？"
CANCEL = "取消"


def a_file(tmp_path):
    path = tmp_path / "smcint-build-0a1b2c3d.smc2"
    path.write_bytes(b"")
    return str(path)


def started(desk, title_after=COPY, loads_for=10):
    """Have the desk's IDE come up when it is started: a new window on the
    start page, which shows the project once it has loaded it."""
    new = Main(200, 5000, START_PAGE)

    def loaded():
        desk.mains = [main if main.hwnd != new.hwnd
                      else Main(new.hwnd, new.pid, title_after)
                      for main in desk.mains]
        desk.titles[new.hwnd] = title_after

    def start():
        desk.mains.append(new)
        desk.titles[new.hwnd] = START_PAGE
        desk.alive.add(new.pid)
        desk.at(desk.clock + loads_for, loaded)

    desk.on("start", start)
    return new


def opened(desk, path, **more):
    record = operations.Record()
    operations.open_project(desk, dict({"path": path}, **more), record)
    return record


def closing(desk, unsaved="discard", **more):
    record = operations.Record()
    operations.close(desk, dict({"project": "Line", "unsaved": unsaved},
                                **more), record)
    return record


def test_open_starts_an_ide_on_the_file_and_waits_for_its_project(tmp_path):
    desk = FakeDesk()
    started(desk)
    path = a_file(tmp_path)

    record = opened(desk, path)

    assert desk.done == [("start", path)]
    assert record.data == {"pid": 5000, "project": "smcint-build-0a1b2c3d"}
    assert record.ide == {"pid": 5000, "title": COPY,
                          "project": "smcint-build-0a1b2c3d"}
    assert desk.clock >= 10


def test_open_does_not_take_an_ide_that_was_already_there_for_its_own(
        tmp_path):
    desk = FakeDesk(TITLE, COPY)
    started(desk)

    record = opened(desk, a_file(tmp_path))

    assert record.data == {"pid": 5000, "project": "smcint-build-0a1b2c3d"}


def test_open_leaves_alone_a_new_window_that_shows_another_project(tmp_path):
    """Somebody opening an IDE of their own while this one loads."""
    desk = FakeDesk()
    started(desk, title_after="Other - new_Controller_0 - " + START_PAGE)

    with pytest.raises(TimedOut) as caught:
        opened(desk, a_file(tmp_path), timeout=30)

    assert "showed the project smcint-build-0a1b2c3d" in str(caught.value)
    assert desk.pressed == []


@pytest.mark.parametrize("shown_as, taken", [
    ("smcint-build-0a1b2c3d_1", True), ("smcint-build-0a1b2c3d_12", True),
    ("smcint-build-0a1b2c3d_x", False), ("smcint-build-0a1b2c3d2", False),
    ("my smcint-build-0a1b2c3d", False)])
def test_open_knows_the_name_an_ide_gives_one_more_copy_of_a_file(
        tmp_path, shown_as, taken):
    desk = FakeDesk()
    started(desk, title_after=shown_as + " - new_Controller_0 - "
            + START_PAGE)

    if taken:
        assert opened(desk, a_file(tmp_path)).data["project"] == shown_as
    else:
        with pytest.raises(TimedOut):
            opened(desk, a_file(tmp_path), timeout=30)


def test_open_lets_the_loading_pass_and_stops_at_a_question(tmp_path):
    desk = FakeDesk()
    started(desk)
    desk.at(2, lambda: desk.show(shown.progress(7)))
    desk.at(4, lambda: desk.hide(7))
    desk.at(6, lambda: desk.show(shown.message(
        9, "此專案由較新的版本建立。", shown.OK)))

    record = operations.Record()
    with pytest.raises(UnexpectedDialog) as caught:
        operations.open_project(desk, {"path": a_file(tmp_path)}, record)

    assert caught.value.shown["text"] == "此專案由較新的版本建立。"
    assert desk.pressed == []


def test_open_gives_up_when_no_window_shows_a_project_in_time(tmp_path):
    desk = FakeDesk()
    started(desk, loads_for=500)
    record = operations.Record()

    with pytest.raises(TimedOut) as caught:
        operations.open_project(
            desk, {"path": a_file(tmp_path), "timeout": 30}, record)

    assert "no IDE window showed the project smcint-build-0a1b2c3d " \
        "within 30 s" in str(caught.value)
    assert record.data == {"pid": 5000}


def test_open_starts_nothing_for_a_file_that_is_not_there(tmp_path):
    desk = FakeDesk()

    with pytest.raises(IdeError) as caught:
        opened(desk, str(tmp_path / "gone.smc2"))

    assert "there is no file" in str(caught.value) and desk.done == []


def test_close_with_nothing_unsaved_waits_for_the_process_to_go():
    desk = FakeDesk()
    desk.on("close", lambda: desk.at(2, lambda: desk.alive.discard(4000)))

    record = closing(desk)

    assert desk.done == [("close", 100)]
    assert record.windows == [] and 2 <= desk.clock < 4


def test_close_answers_no_to_saving_first_when_told_to_discard():
    desk = FakeDesk()
    desk.on("close", lambda: desk.show(shown.message(
        31, SAVE_FIRST, shown.YES, shown.NO, CANCEL, title="Line")))
    desk.on(shown.NO, lambda: (desk.hide(31), desk.alive.discard(4000)))

    record = closing(desk, "discard")

    assert desk.pressed == [shown.NO]
    assert [(window["meaning"], window["answer"])
            for window in record.windows] == [("save_on_exit", shown.NO)]


def test_close_answers_cancel_and_fails_when_not_told_to_discard():
    desk = FakeDesk()
    desk.on("close", lambda: desk.show(shown.message(
        31, SAVE_FIRST, shown.YES, shown.NO, CANCEL, title="Line")))
    desk.on(CANCEL, lambda: desk.hide(31))

    record = operations.Record()
    with pytest.raises(IdeError) as caught:
        operations.close(desk, {"project": "Line", "unsaved": "refuse"},
                         record)

    assert desk.pressed == [CANCEL] and 4000 in desk.alive
    assert "the IDE is still open" in str(caught.value)
    assert record.windows[0]["answer"] == CANCEL


def test_close_presses_nothing_in_a_window_it_was_not_told_of():
    desk = FakeDesk()
    desk.on("close", lambda: desk.show(shown.message(
        31, "仍在傳送中。確定要結束嗎？", shown.YES, shown.NO)))

    with pytest.raises(UnexpectedDialog):
        closing(desk)

    assert desk.pressed == []


def test_close_does_not_answer_a_save_question_with_other_buttons():
    desk = FakeDesk()
    desk.on("close", lambda: desk.show(shown.message(
        31, SAVE_FIRST, shown.YES, shown.NO, title="Line")))

    with pytest.raises(UnexpectedDialog):
        closing(desk)

    assert desk.pressed == []


def test_close_is_not_done_while_the_process_is_still_there():
    desk = FakeDesk()

    with pytest.raises(TimedOut) as caught:
        closing(desk, timeout=20)

    assert "the IDE did not close within 20 s" in str(caught.value)


def test_close_answers_a_save_question_that_is_up_already_and_then_closes():
    """File > Close asks the same question, and a step that failed on it
    left it up: answered No, the project is closed and the IDE stays, so
    it is asked to close after the answer."""
    desk = FakeDesk()
    desk.show(shown.message(31, SAVE_FIRST, shown.YES, shown.NO, CANCEL,
                            title="Line"))
    desk.on(shown.NO, lambda: (desk.hide(31),
                               desk.titles.update({100: START_PAGE})))
    desk.on("close", lambda: desk.alive.discard(4000))

    record = closing(desk, "discard")

    assert desk.done == [("press", shown.NO), ("close", 100)]
    assert [(window["meaning"], window["answer"])
            for window in record.windows] == [("save_on_exit", shown.NO)]


def test_close_leaves_open_an_ide_whose_question_it_may_not_discard_on():
    desk = FakeDesk()
    desk.show(shown.message(31, SAVE_FIRST, shown.YES, shown.NO, CANCEL,
                            title="Line"))
    desk.on(CANCEL, lambda: desk.hide(31))

    record = operations.Record()
    with pytest.raises(IdeError) as caught:
        operations.close(desk, {"project": "Line", "unsaved": "refuse"},
                         record)

    assert desk.done == [("press", CANCEL)] and 4000 in desk.alive
    assert "the IDE is still open" in str(caught.value)


def test_closing_a_copy_cancels_the_system_dialogs_a_run_left_up():
    """A run that failed in a file dialog left it up, with the box the
    dialog says no in over it; nothing else could close such an IDE."""
    desk = FakeDesk()
    desk.show(shown.system_message(52, "檔案名稱無效。"),
              shown.file_dialog(51))
    desk.on("close", lambda: desk.alive.discard(4000))

    record = closing(desk, "discard")

    assert desk.done == [("cancel", 52), ("cancel", 51), ("close", 100)]
    assert [window["answer"] for window in record.windows] \
        == ["cancel", "cancel"]


def test_an_engineer_s_ide_keeps_the_system_dialog_it_has_up():
    desk = FakeDesk()
    desk.show(shown.file_dialog(51))

    with pytest.raises(UnexpectedDialog):
        operations.close(desk, {"project": "Line", "unsaved": "refuse"},
                         operations.Record())

    assert desk.done == []


def test_closing_a_copy_cancels_no_window_of_the_ide_s_own():
    desk = FakeDesk()
    desk.show(shown.message(9, "要儲存變更嗎？", shown.YES, shown.NO))

    with pytest.raises(UnexpectedDialog):
        closing(desk, "discard")

    assert desk.done == []


def test_close_does_not_begin_on_an_ide_that_shows_a_window_already():
    desk = FakeDesk()
    desk.show(shown.message(9, "要儲存變更嗎？", shown.YES, shown.NO))

    with pytest.raises(UnexpectedDialog):
        closing(desk)

    assert desk.done == []
