"""A command asking the helper for one operation, through the task (SPEC
6.5, D10).

The task here is a function: where the real one starts an elevated
process, this one runs the helper's task run in place, on a desktop with
no Windows in it, or does whatever else a test says a task did. The clock
only moves when the command waits.
"""
import json
import os

import pytest

pytest.importorskip(
    "msvcrt", reason="the lock and the result file are Windows calls")

from smcint.ide import call, exchange, helper, scheduler, task, version
from smcint.ide.resultfile import ResultFile
from tests.fakedesk import SAVE, FakeDesk

OTHER = "0ddc0de0" * 8


class World:
    def __init__(self, tmp_path, monkeypatch):
        self.folder = tmp_path / "smcint" / "helper"
        self.desk = FakeDesk()
        self.clock = 0.0
        self.due = []
        self.requests = []
        self.task = self.helper
        self.patch = monkeypatch
        monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
        monkeypatch.setattr(helper, "_desktop", lambda: self.desk)
        monkeypatch.setattr(call, "_now", lambda: self.clock)
        monkeypatch.setattr(call, "_sleep", self.sleep)
        monkeypatch.setattr(call, "_trigger", self.trigger)

    def sleep(self, seconds):
        self.clock += seconds
        for entry in [entry for entry in self.due if entry[0] <= self.clock]:
            self.due.remove(entry)
            entry[1]()

    def at(self, when, action):
        self.due.append((when, action))

    def trigger(self):
        self.requests.append(json.loads(
            (self.folder / exchange.REQUEST).read_text("utf-8")))
        self.task()

    def helper(self):
        return task.main()

    def another_version(self):
        with self.patch.context() as patch:
            patch.setattr(version, "of", lambda package=None: OTHER)
            task.main()

    def result_path(self):
        return str(self.folder / exchange.result_name(
            self.requests[-1]["id"]))

    def left(self):
        return sorted(os.listdir(self.folder))


@pytest.fixture
def world(tmp_path, monkeypatch):
    return World(tmp_path, monkeypatch)


def test_an_operation_is_asked_done_and_answered(world):
    result = call.ask("save", {"project": "Line"})

    assert result["ok"] is True
    assert (result["operation"], result["failure"]) == ("save", None)
    assert result["ide"]["project"] == "Line"
    assert world.desk.pressed == [SAVE]


def test_the_request_and_the_result_are_taken_away_afterwards(world):
    call.ask("save", {"project": "Line"})

    assert world.left() == [call.LOCK]


def test_the_request_says_whom_to_answer_and_which_helper_is_meant(world):
    call.ask("tree", {"project": "Line", "pid": 4000})
    call.ask("find")

    first, second = world.requests
    assert exchange.is_id(first["id"]) and exchange.is_id(second["id"])
    assert first["id"] != second["id"]
    assert first["code"] == version.of()
    assert first["request"] == {"operation": "tree",
                                "arguments": {"project": "Line",
                                              "pid": 4000}}
    assert second["request"] == {"operation": "find", "arguments": {}}


def test_a_timeout_goes_to_the_operation_that_takes_one(world):
    assert call.ask("save", {"project": "Line"}, timeout=45)["ok"]
    assert call.ask("find", timeout=45)["ok"]

    assert world.requests[0]["request"]["arguments"] \
        == {"project": "Line", "timeout": 45}
    assert world.requests[1]["request"]["arguments"] == {}


def test_what_the_helper_refuses_comes_back_as_its_result(world):
    result = call.ask("run", {"command": "calc.exe"})

    assert (result["ok"], result["failure"]) == (False, "request")
    assert "unknown operation" in result["error"]
    assert world.desk.done == []


def test_without_the_task_the_command_is_told_to_run_setup(world):
    def no_such_task():
        raise scheduler.Absent("ERROR: The system cannot find the file")

    world.task = no_such_task

    with pytest.raises(call.Unavailable) as caught:
        call.ask("save", {"project": "Line"})

    assert caught.value.reason == "no_task"
    assert "smcint setup" in str(caught.value)
    assert world.left() == [call.LOCK]


def test_the_reason_alone_makes_the_exception_for_whoever_fakes_one():
    assert str(call.Unavailable("no_task")) == "no_task"
    assert call.Unavailable("no_task").reason == "no_task"


def test_a_task_the_scheduler_will_not_start_is_no_session(world):
    def refused():
        raise scheduler.Refused("the user is not logged on")

    world.task = refused

    with pytest.raises(call.Unavailable) as caught:
        call.ask("save", {"project": "Line"})

    assert caught.value.reason == "no_session"
    assert "the user is not logged on" in str(caught.value)
    assert world.left() == [call.LOCK]


def test_a_task_that_starts_no_helper_is_no_session_after_the_bound(world):
    world.task = lambda: None

    with pytest.raises(call.Unavailable) as caught:
        call.ask("save", {"project": "Line"}, timeout=600)

    assert caught.value.reason == "no_session"
    assert "signed in" in str(caught.value)
    assert exchange.MAX_AGE_S <= world.clock < exchange.MAX_AGE_S + 1
    assert world.left() == [call.LOCK]


def test_a_helper_that_comes_after_the_command_gave_up_finds_nothing(world):
    world.task = lambda: None
    with pytest.raises(call.Unavailable):
        call.ask("delete_units", {"project": "Line", "labels": ["Motor"]})

    assert task.main() == task.EXIT_NO_REQUEST
    assert world.desk.done == []


def test_a_helper_of_another_version_did_nothing_and_setup_is_due(world):
    world.task = world.another_version

    with pytest.raises(call.Unavailable) as caught:
        call.ask("save", {"project": "Line"})

    assert caught.value.reason == "stale_helper"
    assert "smcint setup" in str(caught.value)
    assert OTHER[:12] in str(caught.value)
    assert world.desk.done == []
    assert world.left() == [call.LOCK]


def test_a_helper_that_was_stopped_is_a_failure_of_the_operation(world):
    world.task = lambda: open(world.result_path(), "wb").close()

    result = call.ask("rebuild", {"project": "Line"})

    assert (result["ok"], result["operation"], result["failure"]) \
        == (False, "rebuild", "failed")
    assert "stopped" in result["error"]
    assert set(result) == set(call.ask("find", timeout=1))
    assert world.left() == [call.LOCK]


def test_a_helper_still_at_work_when_the_wait_ends_is_a_timeout(world):
    held = []
    world.task = lambda: held.append(ResultFile(world.result_path()))

    result = call.ask("rebuild", {"project": "Line"}, timeout=60)

    assert (result["ok"], result["failure"]) == (False, "timeout")
    assert "still at work" in result["error"]
    assert 60 + call.MARGIN_S <= world.clock < 60 + call.MARGIN_S + 1
    assert world.left() == sorted(
        [call.LOCK, os.path.basename(world.result_path())])
    held[0].write({})


def test_without_a_timeout_the_wait_is_as_long_as_the_task_may_run(world):
    held = []
    world.task = lambda: held.append(ResultFile(world.result_path()))
    world.at(1000, lambda: held[0].write(
        dict(helper.unanswered("rebuild", None, None), ok=True)))

    result = call.ask("rebuild", {"project": "Line"})

    assert result["ok"] is True
    assert 1000 <= world.clock < 1001


def test_the_next_command_waits_for_a_helper_still_at_work(world):
    held = []
    world.task = lambda: held.append(ResultFile(world.result_path()))
    call.ask("rebuild", {"project": "Line"}, timeout=1)
    gave_up = world.clock
    world.task = world.helper
    world.at(gave_up + 20, lambda: held[0].write({}))

    result = call.ask("save", {"project": "Line"})

    assert result["ok"] is True
    assert world.clock >= gave_up + 20
    assert world.left() == [call.LOCK]


def test_a_helper_at_work_longer_than_the_next_command_waits(world):
    held = []
    world.task = lambda: held.append(ResultFile(world.result_path()))
    call.ask("rebuild", {"project": "Line"}, timeout=1)
    asked = len(world.requests)

    result = call.ask("save", {"project": "Line"}, timeout=5)

    assert (result["operation"], result["failure"]) == ("save", "timeout")
    assert "earlier request" in result["error"]
    assert len(world.requests) == asked
    held[0].write({})


def test_a_result_nobody_came_back_for_is_cleared_away(world):
    os.makedirs(world.folder)
    (world.folder / ("0" * 32 + ".result.json")).write_text("{}")

    call.ask("save", {"project": "Line"})

    assert world.left() == [call.LOCK]


def test_a_request_left_by_a_command_that_died_is_replaced(world):
    os.makedirs(world.folder)
    (world.folder / exchange.REQUEST).write_bytes(exchange.written(
        "0" * 32, version.of(), "delete_units",
        {"project": "Line", "labels": ["Motor"]}))

    call.ask("save", {"project": "Line"})

    assert world.desk.pressed == [SAVE]
    assert world.requests[-1]["request"]["operation"] == "save"


def test_two_commands_take_turns(world):
    os.makedirs(world.folder)

    with call._turn(str(world.folder), 0):
        result = call.ask("save", {"project": "Line"}, timeout=5)

    assert (result["failure"], result["operation"]) == ("timeout", "save")
    assert "another smcint command" in result["error"]
    assert world.requests == [] and world.desk.done == []
    assert call.ask("save", {"project": "Line"})["ok"] is True

