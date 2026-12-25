"""`smcint setup`: the helper where only an administrator can write, and
the task that runs it from there (SPEC D10, D17).

A task that runs elevated whenever the user's programs ask must not run
anything those programs can change. So `setup` copies the helper, this
package and nothing else of smcint, to

    %ProgramFiles%\\smcint\\helper\\
        helper.pyw              the launcher the task runs
        smcint\\__init__.py      empty but for a sentence
        smcint\\ide\\*.py         the modules of smcint/ide/version.py

and registers the task (smcint/ide/taskxml.py) on the interpreter that runs
`setup`, taken by its real place and not a virtual environment's, which is
a folder of the user's. Before the task is registered, the copy, the
interpreter and every folder above the two are checked to be nobody's to
change but an administrator's (smcint/ide/trust.py); if one is not, nothing
is registered and what was copied is taken away again.

`setup` done again replaces both. It first removes what is there, task
before files, so that at no moment a task points at files in the making.
"""
import contextlib
import ctypes
import os
import shutil
import subprocess
import sys
import winreg
from ctypes import wintypes

from smcint.ide import scheduler, security, taskxml, trust, version, win32

LAUNCHER = "helper.pyw"
_DOCUMENT = "task.xml"

_LAUNCHER = '''\
"""What the task %s runs: the IDE helper, for the one request that is
waiting (smcint/ide/task.py). Written by `smcint setup`."""
import os
import sys

# The interpreter was told to add nothing to the path by itself, not even
# this folder.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from smcint.ide.task import main

sys.exit(main())
''' % taskxml.NAME

_STUB = '''\
"""The part of smcint that drives the IDE, as `smcint setup` installed it.
The rest of smcint is not here and the helper imports none of it."""
'''

_PROGRAM_FILES = (r"SOFTWARE\Microsoft\Windows\CurrentVersion",
                  "ProgramFilesDir")

_RUN_AS = "runas"
_KEEP_PROCESS, _NO_ERROR_BOX = 0x00000040, 0x00000400
_HIDDEN = 0
_DECLINED = 1223
_STILL_RUNNING = 0x00000102


class Refused(Exception):
    """Setup did not do it; the message says why."""


class Declined(Refused):
    """Nobody confirmed the elevation."""


class _Execute(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("mask", wintypes.ULONG),
                ("window", wintypes.HWND), ("verb", wintypes.LPCWSTR),
                ("file", wintypes.LPCWSTR), ("parameters", wintypes.LPCWSTR),
                ("directory", wintypes.LPCWSTR), ("show", ctypes.c_int),
                ("instance", wintypes.HINSTANCE), ("id_list", ctypes.c_void_p),
                ("class_name", wintypes.LPCWSTR), ("class_key", wintypes.HKEY),
                ("hot_key", wintypes.DWORD), ("monitor", wintypes.HANDLE),
                ("process", wintypes.HANDLE)]


win32.shell32.ShellExecuteExW.argtypes = [ctypes.POINTER(_Execute)]
win32.kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE,
                                               wintypes.DWORD]
win32.kernel32.WaitForSingleObject.restype = wintypes.DWORD
win32.kernel32.GetExitCodeProcess.argtypes = [
    wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]


def elevated():
    return win32.elevated()


def current_user():
    return security.current_user()


def folder():
    """Where the helper is installed.

    Asked of the machine's own registry, not of %ProgramFiles%: this is a
    folder an elevated run fills and removes, and the variable is whatever
    the program that started setup made it.
    """
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                        _PROGRAM_FILES[0]) as key:
        root = winreg.QueryValueEx(key, _PROGRAM_FILES[1])[0]
    return os.path.join(root, "smcint", "helper")


def interpreter():
    """The windowless interpreter beside the one that runs this."""
    # Not `sys.executable`: in a virtual environment that is a file the
    # user owns, which starts the real one.
    path = os.path.join(os.path.dirname(sys._base_executable), "pythonw.exe")
    if not os.path.isfile(path):
        raise Refused("there is no pythonw.exe beside %s, and the task "
                      "needs an interpreter without a console"
                      % sys._base_executable)
    return path


def to_check(python, root):
    """The paths that decide what the task runs: those run or loaded, and
    the folders above them (smcint/ide/trust.py)."""
    home = os.path.dirname(python)
    # Every file beside the interpreter, since it loads the libraries
    # among them and reads its settings from others; and the two folders
    # it takes the standard library from.
    kept = [home] + [os.path.join(home, name) for name in os.listdir(home)
                     if os.path.isfile(os.path.join(home, name))
                     or name.lower() in ("lib", "dlls")]
    for where, _folders, files in os.walk(root):
        kept.append(where)
        kept.extend(os.path.join(where, name) for name in files)
    above = [path for start in (home, root) for path in _above(start)]
    return kept, list(dict.fromkeys(above))


def _above(path):
    parent = os.path.dirname(path)
    return [] if parent == path else [parent] + _above(parent)


def install(asked_by=None):
    """Install the helper and register the task; what was done.

    `asked_by` is the account that asked, when another process confirmed
    the elevation for it.
    """
    user = current_user()
    if asked_by not in (None, user):
        # The task runs as one account on that account's desktop, with
        # that account's own highest rights. Registered for the one that
        # typed a password here, it would not start for the one that
        # asked; registered for the one that asked, it would not be
        # elevated.
        raise Refused(
            "the elevation was confirmed as another account (%s) than the "
            "one that ran setup (%s). The task has to be registered by "
            "the account that will use smcint, with its own right to "
            "elevate" % (user, asked_by))
    python = interpreter()
    remove()
    root = folder()
    try:
        _copy(root)
        kept, above = to_check(python, root)
        problem = trust.first_objection(kept, above, security.read)
        if problem:
            raise Refused(
                "the task is not registered: it would run elevated what "
                "others than an administrator can change. %s" % problem)
        _register(root, user, python)
    except BaseException:
        remove()
        raise
    return {"task": taskxml.NAME, "folder": root, "interpreter": python,
            "user": user, "code": version.of()}


def _copy(root):
    package = os.path.join(root, "smcint", "ide")
    os.makedirs(package)
    for name in version.sources():
        shutil.copyfile(os.path.join(version.PACKAGE, name),
                        os.path.join(package, name))
    for path, text in ((os.path.join(root, "smcint", "__init__.py"), _STUB),
                       (os.path.join(root, LAUNCHER), _LAUNCHER)):
        with open(path, "w", encoding="utf-8", newline="\n") as out:
            out.write(text)


def _register(root, user, python):
    # The file the scheduler reads lies in the folder just checked, and
    # not in a temporary one that somebody else could write to between
    # its writing and its reading.
    document = os.path.join(root, _DOCUMENT)
    with open(document, "wb") as out:
        out.write(taskxml.document(user, python,
                                   os.path.join(root, LAUNCHER)))
    try:
        scheduler.register(taskxml.NAME, document)
    except scheduler.Refused as exc:
        raise Refused("the scheduler did not take the task: %s" % exc) \
            from exc
    finally:
        os.remove(document)


def remove():
    """Delete the task and the installed helper; what was there."""
    root = folder()
    there = {"task": taskxml.NAME, "folder": root,
             "task_removed": scheduler.exists(taskxml.NAME),
             "folder_removed": os.path.lexists(root)}
    try:
        if there["task_removed"]:
            scheduler.delete(taskxml.NAME)
        if there["folder_removed"]:
            shutil.rmtree(root)
    except (scheduler.Refused, OSError) as exc:
        raise Refused("what setup installed could not be removed: %s"
                      % exc) from exc
    with contextlib.suppress(OSError):
        # The folder above is setup's too, unless something else is in it.
        os.rmdir(os.path.dirname(root))
    return there


def elevate(arguments, directory, within_s):
    """Run this interpreter elevated on these arguments, from this folder,
    and wait for it to end; its exit code."""
    asked = _Execute(
        size=ctypes.sizeof(_Execute), mask=_KEEP_PROCESS | _NO_ERROR_BOX,
        verb=_RUN_AS, file=sys.executable,
        parameters=subprocess.list2cmdline(arguments), directory=directory,
        show=_HIDDEN)
    if not win32.shell32.ShellExecuteExW(ctypes.byref(asked)):
        error = ctypes.get_last_error()
        if error == _DECLINED:
            raise Declined("the elevation was not confirmed, and setup "
                           "cannot register the task without it")
        raise Refused("setup could not be started elevated: %s"
                      % ctypes.FormatError(error))
    try:
        if win32.kernel32.WaitForSingleObject(
                asked.process, int(within_s * 1000)) == _STILL_RUNNING:
            raise Refused("the elevated setup did not end within %d s"
                          % within_s)
        code = wintypes.DWORD()
        win32.kernel32.GetExitCodeProcess(asked.process, ctypes.byref(code))
        return code.value
    finally:
        win32.kernel32.CloseHandle(asked.process)
