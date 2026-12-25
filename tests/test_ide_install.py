"""`smcint setup`: the helper copied to where only an administrator writes,
and the task registered on it (SPEC D10, D17).

No task is registered here and nothing is elevated: the scheduler, the
access lists and the folder under Program Files are stand-ins. What is
tried is the order of things, and what is left when one of them refuses.
"""
import os

import pytest

pytest.importorskip(
    "winreg", reason="setup is for Windows and asks its registry")

from smcint.ide import install, scheduler, security, taskxml, version
from smcint.ide.trust import Entry, Security

ME = "S-1-5-21-1111111111-2222222222-3333333333-1001"
ADMINS = "S-1-5-32-544"
SAFE = Security(ADMINS, (Entry(0, 3, 0x001F01FF, ADMINS),))
MINE = Security(ME, (Entry(0, 3, 0x001F01FF, ME),))


class Machine:
    """A scheduler with at most the one task, and who owns what."""

    def __init__(self, tmp_path, monkeypatch):
        self.root = str(tmp_path / "Program Files" / "smcint" / "helper")
        self.python = str(tmp_path / "Python" / "pythonw.exe")
        os.makedirs(os.path.join(os.path.dirname(self.python), "Lib"))
        open(self.python, "w").close()
        self.task = None
        self.done = []
        self.asked = []
        self.unsafe = {}
        self.refuses = False
        monkeypatch.setattr(install, "folder", lambda: self.root)
        monkeypatch.setattr(install, "interpreter", lambda: self.python)
        monkeypatch.setattr(install, "current_user", lambda: ME)
        monkeypatch.setattr(security, "read", self.read)
        monkeypatch.setattr(scheduler, "exists", lambda name: bool(self.task))
        monkeypatch.setattr(scheduler, "register", self.register)
        monkeypatch.setattr(scheduler, "delete", self.delete)

    def read(self, path):
        self.asked.append(path)
        return self.unsafe.get(path, SAFE)

    def register(self, name, document):
        self.done.append("register")
        if self.refuses:
            raise scheduler.Refused("the task XML is malformed")
        with open(document, "rb") as opened:
            self.task = (name, document, opened.read(),
                         sorted(os.listdir(os.path.dirname(document))))

    def delete(self, name):
        self.done.append("delete")
        self.task = None


@pytest.fixture
def machine(tmp_path, monkeypatch):
    return Machine(tmp_path, monkeypatch)


def test_what_is_installed_is_this_package_and_two_files_beside_it(machine):
    install.install()

    package = os.path.join(machine.root, "smcint", "ide")
    assert sorted(os.listdir(machine.root)) == ["helper.pyw", "smcint"]
    assert sorted(os.listdir(os.path.join(machine.root, "smcint"))) \
        == ["__init__.py", "ide"]
    assert sorted(os.listdir(package)) == version.sources()
    assert version.of(package) == version.of()


def test_the_launcher_and_the_stub_are_python_and_name_the_task_s_run(
        machine):
    install.install()

    for name in ("helper.pyw", os.path.join("smcint", "__init__.py")):
        with open(os.path.join(machine.root, name), encoding="utf-8") as file:
            compile(file.read(), name, "exec")
    with open(os.path.join(machine.root, "helper.pyw")) as file:
        assert "from smcint.ide.task import main" in file.read()


def test_the_task_is_registered_for_this_user_on_the_copy(machine):
    done = install.install()

    name, document, data, beside = machine.task
    assert name == taskxml.NAME
    assert data == taskxml.document(
        ME, machine.python, os.path.join(machine.root, "helper.pyw"))
    assert done == {"task": taskxml.NAME, "folder": machine.root,
                    "interpreter": machine.python, "user": ME,
                    "code": version.of()}


def test_the_scheduler_reads_its_file_from_the_folder_that_was_checked(
        machine):
    install.install()

    _name, document, _data, beside = machine.task
    assert os.path.dirname(document) == machine.root
    assert "helper.pyw" in beside
    assert not os.path.exists(document)


def test_every_path_the_task_runs_from_is_asked_about(machine):
    install.install()

    home = os.path.dirname(machine.python)
    assert {home, machine.python, os.path.join(home, "Lib"), machine.root,
            os.path.join(machine.root, "helper.pyw"),
            os.path.join(machine.root, "smcint", "ide", "task.py"),
            os.path.dirname(home), os.path.dirname(machine.root),
            os.path.splitdrive(home)[0] + os.sep} <= set(machine.asked)


@pytest.mark.parametrize("where", [
    "python", "home", "lib", "above_python", "root", "above_root", "copy"])
def test_a_path_somebody_else_can_change_registers_nothing(machine, where):
    home = os.path.dirname(machine.python)
    path = {"python": machine.python, "home": home,
            "lib": os.path.join(home, "Lib"),
            "above_python": os.path.dirname(home), "root": machine.root,
            "above_root": os.path.dirname(os.path.dirname(machine.root)),
            "copy": os.path.join(machine.root, "smcint", "ide",
                                 "helper.py")}[where]
    machine.unsafe[path] = MINE

    with pytest.raises(install.Refused) as refused:
        install.install()

    assert path in str(refused.value) and ME in str(refused.value)
    assert machine.task is None and "register" not in machine.done
    assert not os.path.exists(machine.root)


def test_a_task_from_an_earlier_setup_does_not_outlive_a_refusal(machine):
    install.install()
    machine.unsafe[machine.python] = MINE

    with pytest.raises(install.Refused):
        install.install()

    assert machine.task is None
    assert not os.path.exists(machine.root)


def test_setup_again_replaces_the_copy_and_the_task(machine):
    install.install()
    stale = os.path.join(machine.root, "smcint", "ide", "gone.py")
    open(stale, "w").close()
    os.makedirs(os.path.join(machine.root, "smcint", "ide", "__pycache__"))

    install.install()

    assert machine.done == ["register", "delete", "register"]
    assert sorted(os.listdir(os.path.join(machine.root, "smcint", "ide"))) \
        == version.sources()


def test_a_task_the_scheduler_will_not_take_leaves_nothing_behind(machine):
    machine.refuses = True

    with pytest.raises(install.Refused) as refused:
        install.install()

    assert "malformed" in str(refused.value)
    assert not os.path.exists(machine.root)


def test_an_elevation_confirmed_as_somebody_else_registers_nothing(machine):
    with pytest.raises(install.Refused) as refused:
        install.install(asked_by="S-1-5-21-9-9-9-1002")

    assert "another account" in str(refused.value)
    assert machine.done == [] and not os.path.exists(machine.root)
    assert install.install(asked_by=ME)["user"] == ME


def test_remove_deletes_the_task_the_copy_and_the_folder_it_made(machine):
    install.install()

    done = install.remove()

    assert done == {"task": taskxml.NAME, "folder": machine.root,
                    "task_removed": True, "folder_removed": True}
    assert machine.task is None
    assert not os.path.exists(os.path.dirname(machine.root))
    assert os.path.exists(os.path.dirname(os.path.dirname(machine.root)))


def test_remove_with_nothing_there_says_so_and_fails_nothing(machine):
    done = install.remove()

    assert (done["task_removed"], done["folder_removed"]) == (False, False)
    assert machine.done == []


def test_remove_leaves_a_folder_above_that_holds_something_else(machine):
    install.install()
    other = os.path.join(os.path.dirname(machine.root), "kept.txt")
    open(other, "w").close()

    install.remove()

    assert os.listdir(os.path.dirname(machine.root)) == ["kept.txt"]


def test_the_folders_above_are_every_one_up_to_the_drive(tmp_path):
    python = tmp_path / "a" / "b" / "pythonw.exe"
    python.parent.mkdir(parents=True)
    python.write_bytes(b"")
    (python.parent / "python3.dll").write_bytes(b"")
    (python.parent / "DLLs").mkdir()
    (python.parent / "Scripts").mkdir()
    root = tmp_path / "c" / "helper"
    root.mkdir(parents=True)

    kept, above = install.to_check(str(python), str(root))

    assert set(kept) == {str(python.parent), str(python),
                         str(python.parent / "python3.dll"),
                         str(python.parent / "DLLs"), str(root)}
    assert above[:2] == [str(tmp_path / "a"), str(tmp_path)]
    assert str(tmp_path / "c") in above
    assert os.path.splitdrive(str(tmp_path))[0] + os.sep in above
    assert len(above) == len(set(above))


def test_the_interpreter_is_the_real_one_and_not_a_virtual_environment_s(
        monkeypatch, tmp_path):
    (tmp_path / "pythonw.exe").write_bytes(b"")
    monkeypatch.setattr("sys._base_executable",
                        str(tmp_path / "python.exe"), raising=False)
    monkeypatch.setattr("sys.executable", "C:\\venv\\Scripts\\python.exe")

    assert install.interpreter() == str(tmp_path / "pythonw.exe")

    (tmp_path / "pythonw.exe").unlink()
    with pytest.raises(install.Refused):
        install.interpreter()


def test_the_folder_is_under_the_machine_s_program_files():
    assert install.folder().lower().endswith("\\smcint\\helper")
    assert os.path.isdir(os.path.dirname(os.path.dirname(install.folder())))
