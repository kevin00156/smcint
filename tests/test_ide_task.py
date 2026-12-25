"""The helper as a scheduled task starts it: no arguments, one folder of
the user's, one request in it (SPEC D10, D17).

It is elevated and the folder is not its own, so it reads one plain file
under one name, creates one new file, and takes nothing that is old, spent,
written for another helper or reached through a link.
"""
import json
import os
import time

import pytest

pytest.importorskip(
    "msvcrt", reason="the folder and its files are opened with Windows calls")

from smcint.ide import exchange, helper, task, version
from tests.fakedesk import SAVE, FakeDesk

ID = "0123456789abcdef0123456789abcdef"
RESULT = ID + ".result.json"


@pytest.fixture
def desk(monkeypatch):
    fake = FakeDesk()
    monkeypatch.setattr(helper, "_desktop", lambda: fake)
    return fake


def run(folder):
    """One run as the task makes it; the exit code."""
    try:
        return task.run(str(folder))
    except task._Stop as stop:
        return stop.code


def leave(folder, operation="save", ident=ID, code=None, age_s=0, **arguments):
    """Put a request into the folder as a command would."""
    path = folder / exchange.REQUEST
    path.write_bytes(exchange.written(
        ident, code or version.of(), operation, arguments))
    then = time.time() - age_s
    os.utime(path, (then, then))
    return path


def result(folder):
    return json.loads((folder / RESULT).read_text("utf-8"))


def linked(link, target, **how):
    try:
        os.symlink(target, link, **how)
    except OSError:
        pytest.skip("this account may not create symbolic links")


def junction(link, target):
    import _winapi
    _winapi.CreateJunction(str(target), str(link))


def test_the_request_is_answered_in_the_file_named_after_its_id(
        tmp_path, desk):
    request = leave(tmp_path, project="Line")
    before = request.read_bytes()

    code = run(tmp_path)

    assert code == 0
    assert result(tmp_path)["ok"] is True
    assert result(tmp_path)["operation"] == "save"
    assert result(tmp_path)["code"] == version.of()
    assert desk.pressed == [SAVE]
    assert sorted(os.listdir(tmp_path)) == sorted([RESULT, exchange.REQUEST])
    assert request.read_bytes() == before


def test_the_exit_code_is_the_one_the_result_s_failure_has(tmp_path, desk):
    leave(tmp_path, project="Another")

    assert run(tmp_path) == 4
    assert result(tmp_path)["failure"] == "no_window"


def test_a_request_left_longer_than_the_bound_is_not_carried_out(
        tmp_path, desk):
    leave(tmp_path, "delete_units", age_s=exchange.MAX_AGE_S + 5,
          project="Line", labels=["Motor"])

    code = run(tmp_path)

    assert code == 2
    assert result(tmp_path)["failure"] == "request"
    assert "given up waiting" in result(tmp_path)["error"]
    assert desk.done == []


def test_a_request_dated_ahead_of_the_clock_is_not_carried_out(
        tmp_path, desk):
    leave(tmp_path, age_s=-3600, project="Line")

    assert run(tmp_path) == 2
    assert desk.done == []


def test_a_request_whose_result_is_there_is_spent(tmp_path, desk):
    leave(tmp_path, project="Line")
    assert run(tmp_path) == 0
    first = (tmp_path / RESULT).read_bytes()

    code = run(tmp_path)

    assert code == task.EXIT_SPENT
    assert desk.pressed == [SAVE]
    assert (tmp_path / RESULT).read_bytes() == first


def test_a_request_for_another_version_of_the_helper_is_not_carried_out(
        tmp_path, desk):
    leave(tmp_path, code="0ddc0de0" * 8, project="Line")

    code = run(tmp_path)

    assert code == 2
    assert "smcint setup" in result(tmp_path)["error"]
    assert result(tmp_path)["code"] == version.of()
    assert desk.done == []


def test_with_no_request_nothing_is_done_and_nothing_made(tmp_path, desk):
    assert run(tmp_path) == task.EXIT_NO_REQUEST
    assert run(tmp_path / "missing") == task.EXIT_NO_REQUEST
    assert os.listdir(tmp_path) == []
    assert desk.done == []


@pytest.mark.parametrize("ident", [
    "", "result", ID.upper(), ID[:-1], "..\\" + ID[3:], ID + ".json"])
def test_a_request_with_no_usable_id_has_nowhere_to_be_answered(
        tmp_path, desk, ident):
    leave(tmp_path, ident=ident, project="Line")

    assert run(tmp_path) == task.EXIT_NO_ID
    assert os.listdir(tmp_path) == [exchange.REQUEST]
    assert desk.done == []


@pytest.mark.parametrize("data", [b"", b"not json", b"[]", b"\xff\xfe"])
def test_a_file_that_is_not_a_request_is_left_unanswered(
        tmp_path, desk, data):
    (tmp_path / exchange.REQUEST).write_bytes(data)

    assert run(tmp_path) == task.EXIT_NO_ID
    assert os.listdir(tmp_path) == [exchange.REQUEST]


def test_a_request_that_is_a_link_to_a_file_is_not_read(tmp_path, desk):
    folder = tmp_path / "helper"
    folder.mkdir()
    real = leave(tmp_path, project="Line")
    linked(str(folder / exchange.REQUEST), str(real))

    assert run(folder) == task.EXIT_NOT_PLAIN
    assert os.listdir(folder) == [exchange.REQUEST]
    assert desk.done == []


def test_a_second_name_for_some_other_file_is_not_read(tmp_path, desk):
    folder = tmp_path / "helper"
    folder.mkdir()
    real = leave(tmp_path, project="Line")
    os.link(str(real), str(folder / exchange.REQUEST))

    assert run(folder) == task.EXIT_NOT_PLAIN
    assert desk.done == []


def test_a_folder_under_the_request_s_name_is_not_read(tmp_path, desk):
    (tmp_path / exchange.REQUEST).mkdir()

    # Windows opens a folder only when asked for one, so there is no
    # request to refuse; the run fails and names no result.
    with pytest.raises(OSError):
        run(tmp_path)
    assert desk.done == []


def test_a_folder_that_is_a_junction_is_not_worked_in(tmp_path, desk):
    real = tmp_path / "elsewhere"
    real.mkdir()
    leave(real, project="Line")
    junction(tmp_path / "helper", real)

    assert run(tmp_path / "helper") == task.EXIT_NOT_PLAIN
    assert os.listdir(real) == [exchange.REQUEST]
    assert desk.done == []


def test_a_folder_reached_through_a_junction_is_not_worked_in(
        tmp_path, desk):
    real = tmp_path / "elsewhere" / "helper"
    real.mkdir(parents=True)
    leave(real, project="Line")
    junction(tmp_path / "smcint", tmp_path / "elsewhere")

    assert run(tmp_path / "smcint" / "helper") == task.EXIT_NOT_PLAIN
    assert os.listdir(real) == [exchange.REQUEST]
    assert desk.done == []


def test_a_folder_reached_through_a_symbolic_link_is_not_worked_in(
        tmp_path, desk):
    real = tmp_path / "elsewhere" / "helper"
    real.mkdir(parents=True)
    leave(real, project="Line")
    linked(str(tmp_path / "smcint"), str(tmp_path / "elsewhere"),
           target_is_directory=True)

    assert run(tmp_path / "smcint" / "helper") == task.EXIT_NOT_PLAIN
    assert desk.done == []


def test_the_folder_is_named_as_it_is_spelled_on_disk_or_otherwise(
        tmp_path, desk):
    folder = tmp_path / "Helper"
    folder.mkdir()
    leave(folder, project="Line")

    assert run(str(folder).upper() + os.sep) == 0


def test_while_a_run_holds_the_folder_no_name_on_the_way_can_be_changed(
        tmp_path):
    """What the look at the path rests on: nothing can put a link where
    the folder, or a folder above it, is, while the run lasts."""
    folder = tmp_path / "smcint" / "helper"
    folder.mkdir(parents=True)

    with task._held(str(folder)):
        with pytest.raises(OSError):
            folder.rename(tmp_path / "smcint" / "moved")
        with pytest.raises(OSError):
            folder.rmdir()
        with pytest.raises(OSError):
            (tmp_path / "smcint").rename(tmp_path / "moved")
        (folder / "a file may still be made.json").write_text("{}")

    (tmp_path / "smcint").rename(tmp_path / "moved")


def test_main_reads_the_folder_of_the_user_and_ends_quietly_without_one(
        tmp_path, desk, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    folder = tmp_path / "smcint" / "helper"
    folder.mkdir(parents=True)
    leave(folder, project="Line")

    assert task.main() == 0
    assert desk.pressed == [SAVE]

    monkeypatch.delenv("LOCALAPPDATA")
    assert task.main() == task.EXIT_FAILED


def test_a_usage_error_with_no_console_to_print_to_still_exits_two(
        monkeypatch, desk):
    """`pythonw` has no console, and its output streams are None."""
    monkeypatch.setattr("sys.stderr", None)
    monkeypatch.setattr("sys.stdout", None)

    assert helper.main([]) == 2
