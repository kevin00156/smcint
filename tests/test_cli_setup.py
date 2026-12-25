"""`smcint setup` on the command line (SPEC 4.1, 4.2).

Nothing is installed, registered or elevated here: the install and the
elevation are stand-ins, and the elevated run is this process running the
command line it would have been started with.
"""
import contextlib
import io
import json
import os

import pytest

pytest.importorskip(
    "winreg", reason="setup is for Windows and asks its registry")

from smcint.cli import main
from smcint.ide import call, helper, install

ME = "S-1-5-21-1111111111-2222222222-3333333333-1001"
DONE = {"task": "smcint-helper", "folder": "C:\\Program Files\\smcint",
        "interpreter": "C:\\Python\\pythonw.exe", "user": ME, "code": "c0de"}
GONE = {"task": "smcint-helper", "folder": "C:\\Program Files\\smcint",
        "task_removed": True, "folder_removed": True}


class Machine:
    def __init__(self, monkeypatch):
        self.is_elevated = False
        self.done = []
        self.started = []
        self.refuses = None
        self.confirm = self.confirmed
        monkeypatch.setattr(install, "elevated", lambda: self.is_elevated)
        monkeypatch.setattr(install, "current_user", lambda: ME)
        monkeypatch.setattr(install, "install", self.install)
        monkeypatch.setattr(install, "remove", self.remove)
        monkeypatch.setattr(install, "elevate", self.elevate)

    def install(self, asked_by=None):
        self.done.append(("install", asked_by, self.is_elevated))
        if self.refuses:
            raise install.Refused(self.refuses)
        return DONE

    def remove(self):
        self.done.append(("remove", None, self.is_elevated))
        return GONE

    def elevate(self, arguments, directory, within_s):
        self.started.append((arguments, directory))
        return self.confirm(arguments)

    def confirmed(self, arguments):
        """The elevated run, in this process, on a console nobody sees."""
        assert arguments[:2] == ["-m", "smcint"]
        self.is_elevated = True
        unseen = io.StringIO()
        try:
            with contextlib.redirect_stdout(unseen), \
                    contextlib.redirect_stderr(unseen):
                return main(arguments[2:])
        finally:
            self.is_elevated = False


@pytest.fixture
def machine(monkeypatch):
    return Machine(monkeypatch)


def record(capsys, *argv):
    """The exit code and the JSON record of one command line."""
    code = main(list(argv) + ["--json"])
    return code, json.loads(capsys.readouterr().out)


def test_elevated_already_it_installs_and_says_what_it_did(capsys, machine):
    machine.is_elevated = True

    code, said = record(capsys, "setup")

    assert code == 0 and said["ok"] is True and said["command"] == "setup"
    assert said["data"] == DONE
    assert machine.done == [("install", None, True)]
    assert machine.started == []


def test_not_elevated_it_starts_itself_elevated_and_reports_that_run(
        capsys, machine):
    code, said = record(capsys, "setup")

    assert code == 0
    assert (said["ok"], said["data"]) == (True, DONE)
    assert machine.done == [("install", ME, True)]


def test_the_elevated_run_is_this_smcint_told_where_to_report_and_for_whom(
        capsys, machine):
    record(capsys, "setup")

    arguments, directory = machine.started[0]
    assert arguments[:4] == ["-m", "smcint", "setup", "--report"]
    assert arguments[5:] == ["--asked-by", ME]
    assert arguments[4].endswith(".json")
    assert os.path.isdir(os.path.join(directory, "smcint", "cli"))
    assert not os.path.exists(arguments[4])


def test_each_run_reports_under_a_name_nobody_could_know(capsys, machine):
    record(capsys, "setup")
    record(capsys, "setup")

    first, second = (arguments[4] for arguments, _folder in machine.started)
    assert first != second and len(os.path.basename(first)) > 40


def test_remove_goes_the_same_way(capsys, machine):
    code, said = record(capsys, "setup", "--remove")

    assert code == 0 and said["data"] == GONE
    assert machine.done == [("remove", None, True)]
    assert machine.started[0][0][-1] == "--remove"


def test_a_refusal_of_the_elevated_run_is_this_run_s_failure(
        capsys, machine):
    machine.refuses = "C:\\Python can be changed by S-1-5-11"

    code, said = record(capsys, "setup")

    assert code == 1
    assert said["ok"] is False
    assert said["error"] == "C:\\Python can be changed by S-1-5-11"


def test_an_elevation_nobody_confirmed_exits_four(capsys, machine):
    def declined(_arguments):
        raise install.Declined("the elevation was not confirmed")

    machine.confirm = declined

    code, said = record(capsys, "setup")

    assert code == 4
    assert "not confirmed" in said["error"]
    assert machine.done == []


def test_an_elevated_run_that_leaves_no_account_is_a_failure(
        capsys, machine):
    machine.confirm = lambda _arguments: 9

    code, said = record(capsys, "setup")

    assert code == 1
    assert "exit code 9" in said["error"]


def test_a_run_told_to_report_does_not_ask_for_elevation_again(
        capsys, machine, tmp_path):
    report = tmp_path / "setup.json"

    code, said = record(capsys, "setup", "--report", str(report))

    assert code == 1
    assert "elevated and is not" in said["error"]
    assert json.loads(report.read_text("utf-8")) == {"error": said["error"]}
    assert machine.started == [] and machine.done == []


def test_a_report_that_is_there_already_stops_the_work(
        capsys, machine, tmp_path):
    machine.is_elevated = True
    report = tmp_path / "setup.json"
    report.write_text("somebody's")

    code, _said = record(capsys, "setup", "--report", str(report))

    assert code == 1
    assert machine.done == [] and report.read_text() == "somebody's"


def test_check_asks_the_helper_through_the_task_what_it_sees(
        capsys, machine, monkeypatch):
    found = dict(helper.unanswered("find", None, None), ok=True,
                 data={"windows": [{"pid": 4000, "project": "Line"}]})
    asked = []
    monkeypatch.setattr(call, "ask",
                        lambda *said: asked.append(said) or found)

    code, said = record(capsys, "setup", "--check")

    assert code == 0 and asked == [("find",)]
    assert said["data"]["windows"] == [{"pid": 4000, "project": "Line"}]
    assert said["data"]["helper"] == found["code"]
    assert machine.done == [] and machine.started == []


def test_check_without_the_task_exits_four_and_says_what_to_run(
        capsys, machine, monkeypatch):
    def no_task(*_said):
        raise call.Unavailable("no_task", "run `smcint setup` once")

    monkeypatch.setattr(call, "ask", no_task)

    code, said = record(capsys, "setup", "--check")

    assert code == 4
    assert "smcint setup" in said["error"] and "no_task" in said["error"]


def test_check_reports_a_helper_that_failed(capsys, machine, monkeypatch):
    monkeypatch.setattr(call, "ask", lambda *_said: helper.unanswered(
        "find", "not_elevated", "the helper is not elevated"))

    code, said = record(capsys, "setup", "--check")

    assert code == 1
    assert said["error"] == "the helper is not elevated"


def test_remove_and_check_are_not_asked_for_together(capsys, machine):
    with pytest.raises(SystemExit) as stopped:
        main(["setup", "--remove", "--check"])

    assert stopped.value.code == 2
    assert machine.done == []
