"""One run of the IDE helper: a request file in, a result file out, an exit
code (SPEC 6.5, 4.2).

Whatever happens after the result file was created ends up in it; and
nothing happens at all when it cannot be created.
"""
import json

import pytest

pytest.importorskip(
    "msvcrt", reason="the result file is made with a Windows call")

from smcint.ide import helper
from tests import idewindows as shown
from tests.fakedesk import SAVE, TITLE, FakeDesk


@pytest.fixture
def desk(monkeypatch):
    """The desktop every run in this test is given instead of Windows,
    with an IDE that stays behind when it is acted on."""
    fake = FakeDesk()
    fake.takes_front = False
    monkeypatch.setattr(helper, "_desktop", lambda: fake)
    return fake


def ask(tmp_path, operation, **arguments):
    """Run the helper on one request; its exit code and its result."""
    request_path = tmp_path / "request.json"
    request_path.write_text(json.dumps(
        {"operation": operation, "arguments": arguments}), encoding="utf-8")
    code = helper.main([str(request_path), str(tmp_path / "result.json")])
    return code, json.loads((tmp_path / "result.json").read_text("utf-8"))


def test_a_run_that_works_says_so_and_exits_zero(tmp_path, desk):
    code, result = ask(tmp_path, "save", project="Line")

    assert code == 0
    assert result["ok"] is True
    assert (result["operation"], result["failure"], result["error"],
            result["dialog"]) == ("save", None, None, None)
    assert result["ide"] == {"pid": 4000, "title": TITLE, "project": "Line"}
    assert (result["windows"], result["notes"], result["data"]) == ([], [], {})
    assert result["elapsed_s"] >= 0
    assert desk.pressed == [SAVE]


def test_a_minimised_ide_is_shown_for_the_operation_and_minimised_again(
        tmp_path, desk):
    """A minimised window gives none of its controls the keyboard focus
    (SPEC 9.1 F101), so it is shown again, behind whatever is in front,
    before anything is done to it."""
    desk.is_minimised = True

    code, result = ask(tmp_path, "save", project="Line")

    assert code == 0 and result["notes"] == []
    assert desk.done[0] == ("restore", 100)
    assert desk.done[-1] == ("minimise", 100) and desk.is_minimised


def test_a_minimised_ide_stays_shown_when_the_operation_failed(
        tmp_path, desk):
    """What stopped the operation may be a window a person has to answer,
    and a minimised IDE would hide it."""
    desk.is_minimised = True
    desk.on(SAVE, lambda: desk.show(
        shown.message(40, "無法儲存專案。", shown.OK)))

    code, result = ask(tmp_path, "save", project="Line")

    assert code == 1 and result["dialog"]["text"] == "無法儲存專案。"
    assert ("minimise", 100) not in desk.done and not desk.is_minimised
    assert result["notes"] == ["the IDE's window was minimised; it was "
                               "shown again for the operation, and is left "
                               "showing"]


def test_a_foreground_that_was_handed_back_is_said_once_with_how_often(
        tmp_path, desk):
    """The net catches an IDE that takes the foreground; a net that says
    nothing would hide the day one does again (SPEC 6.5)."""
    desk.takes_front = True
    desk.on(SAVE, lambda: desk.show(shown.progress(7, "12%")))
    desk.at(2, lambda: setattr(desk, "front", (100, 4000)))
    desk.at(3, lambda: desk.hide(7))

    code, result = ask(tmp_path, "save", project="Line")

    assert code == 0
    assert result["notes"] == [
        "the IDE's window was found in front 2 time(s) while the helper "
        "worked, the IDE having taken the foreground or a person having "
        "clicked into it, and the foreground was handed back to the window "
        "that had it before"]


def test_a_run_that_failed_still_says_the_foreground_was_handed_back(
        tmp_path, desk):
    desk.takes_front = True
    desk.on(SAVE, lambda: desk.show(
        shown.message(40, "無法儲存專案。", shown.OK)))

    code, result = ask(tmp_path, "save", project="Line")

    assert code == 1
    assert len(result["notes"]) == 1 and "1 time(s)" in result["notes"][0]


def test_an_ide_that_was_not_minimised_is_not_minimised(tmp_path, desk):
    ask(tmp_path, "save", project="Line")

    assert all(verb not in ("restore", "minimise")
               for verb, *_rest in desk.done)


def test_find_needs_no_project(tmp_path, desk):
    code, result = ask(tmp_path, "find")

    assert code == 0
    assert result["data"]["windows"][0]["project"] == "Line"


@pytest.mark.parametrize("argv", [[], ["request.json"],
                                  ["a.json", "b.json", "c.json"]])
def test_anything_but_two_file_names_is_a_usage_error(argv, capsys, desk):
    assert helper.main(argv) == 2
    assert "REQUEST.json RESULT.json" in capsys.readouterr().err
    assert desk.done == []


def test_nothing_is_done_when_the_result_file_is_there_already(
        tmp_path, capsys, desk):
    (tmp_path / "request.json").write_text(
        '{"operation": "save", "arguments": {"project": "Line"}}')
    (tmp_path / "result.json").write_text("an earlier run's")

    code = helper.main([str(tmp_path / "request.json"),
                        str(tmp_path / "result.json")])

    assert code == 2
    assert "result.json" in capsys.readouterr().err
    assert (tmp_path / "result.json").read_text() == "an earlier run's"
    assert desk.done == []


def test_a_request_the_helper_does_not_know_is_answered_and_not_run(
        tmp_path, desk):
    code, result = ask(tmp_path, "run", command="calc.exe")

    assert code == 2
    assert (result["ok"], result["failure"]) == (False, "request")
    assert "unknown operation" in result["error"]
    assert desk.done == []


def test_a_request_file_that_is_missing_is_answered_too(tmp_path, desk):
    code = helper.main([str(tmp_path / "request.json"),
                        str(tmp_path / "result.json")])
    result = json.loads((tmp_path / "result.json").read_text("utf-8"))

    assert code == 2
    assert result["failure"] == "request"


def test_only_a_json_file_is_read_as_a_request(tmp_path, desk):
    (tmp_path / "secret.txt").write_text('{"operation": "find"}')

    code = helper.main([str(tmp_path / "secret.txt"),
                        str(tmp_path / "result.json")])
    result = json.loads((tmp_path / "result.json").read_text("utf-8"))

    assert code == 2
    assert result["failure"] == "request"


def test_a_helper_that_is_not_elevated_does_nothing_and_exits_four(
        tmp_path, desk):
    desk.is_elevated = False

    code, result = ask(tmp_path, "save", project="Line")

    assert code == 4
    assert result["failure"] == "not_elevated"
    assert desk.done == []


def test_no_window_with_the_project_exits_four(tmp_path, desk):
    code, result = ask(tmp_path, "save", project="Another")

    assert code == 4
    assert result["failure"] == "no_window"
    assert result["ide"] is None


def test_a_dialog_nobody_expected_is_in_the_result_with_title_and_text(
        tmp_path, desk):
    desk.on(SAVE, lambda: desk.show(
        shown.message(7, "磁碟已滿。", shown.OK, title="錯誤")))

    code, result = ask(tmp_path, "save", project="Line")

    assert code == 1
    assert result["failure"] == "dialog"
    assert result["dialog"] == {"title": "錯誤", "text": "磁碟已滿。",
                                "buttons": [shown.OK]}
    assert "錯誤" in result["error"] and "磁碟已滿。" in result["error"]
    assert desk.pressed == [SAVE]


def test_a_wait_that_ran_out_exits_three(tmp_path, desk):
    desk.on(SAVE, lambda: setattr(desk, "answering", False))

    code, result = ask(tmp_path, "save", project="Line", timeout=5)

    assert code == 3
    assert result["failure"] == "timeout"


def test_what_was_done_before_a_failure_is_in_the_result(tmp_path, desk):
    units = [(11, ("P", "POUs", "Programs", "Motor")),
             (12, ("P", "POUs", "Programs", "Motor2"))]
    desk.items = [(1, ("C",)), (2, ("P",)), (3, ("P", "POUs")),
                  (4, ("P", "POUs", "Programs")), *units,
                  (5, ("P", "POUs", "Functions")),
                  (6, ("P", "POUs", "Function Blocks")),
                  (7, ("P", "Data")), (8, ("P", "Tasks"))]

    def ask_about(label):
        desk.show(shown.message(41, shown.DELETE % label, shown.YES,
                                shown.NO, title="刪除"))

    def deleted():
        desk.hide(41)
        desk.items.remove(units[0])
        desk.on("1.5", lambda: ask_about("new_Controller_0"))

    desk.on("1.5", lambda: ask_about("Motor"))
    desk.on(shown.YES, deleted)
    desk.on(shown.NO, lambda: desk.hide(41))

    code, result = ask(tmp_path, "delete_units", project="Line",
                       labels=["Motor", "Motor2"])

    assert code == 1
    assert result["failure"] == "failed"
    assert result["data"] == {"deleted": ["Motor"]}
    assert [window["answer"] for window in result["windows"]] \
        == [shown.YES, shown.NO]
    assert "new_Controller_0" in result["error"]


def test_a_failure_nobody_foresaw_still_reaches_the_result(tmp_path, desk):
    def broken(_main):
        raise OSError(-2147220991, "an event could not invoke a subscriber")

    desk.menu_bar = broken

    code, result = ask(tmp_path, "save", project="Line")

    assert code == 1
    assert result["failure"] == "failed"
    assert "OSError" in result["error"]
    assert "broken" in result["trace"]
