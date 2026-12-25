"""The four things asked of the Windows scheduler, through its own tool.

Only the tool's exit code is read. What it prints is in the display
language, and is handed on to a person as it is.

The tool is named by its full path in the system's folder, which Windows is
asked for: `setup` runs this elevated, and neither %PATH% nor %SystemRoot%
is to say which program that is.
"""
import ctypes
import os
import subprocess
from ctypes import wintypes

_PATH_CHARS = 32768
_NO_WINDOW = 0x08000000

_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
_kernel32.GetSystemDirectoryW.argtypes = [wintypes.LPWSTR, wintypes.UINT]


class Refused(Exception):
    """The scheduler did not do it; the message is what its tool said."""


class Absent(Refused):
    """There is no task of that name."""


def exists(name):
    return _tool("/query", "/tn", name)[0] == 0


def run(name):
    """Start the task now. It runs by itself: this returns at once."""
    code, said = _tool("/run", "/tn", name)
    if code:
        raise (Refused if exists(name) else Absent)(said)


def register(name, document_path):
    """Create the task from an XML file, in place of one of that name."""
    _must("/create", "/tn", name, "/xml", document_path, "/f")


def delete(name):
    _must("/delete", "/tn", name, "/f")


def _must(*arguments):
    code, said = _tool(*arguments)
    if code:
        raise Refused(said)


def _tool(*arguments):
    buffer = ctypes.create_unicode_buffer(_PATH_CHARS)
    if not _kernel32.GetSystemDirectoryW(buffer, len(buffer)):
        raise ctypes.WinError(ctypes.get_last_error())
    done = subprocess.run(
        [os.path.join(buffer.value, "schtasks.exe"), *arguments],
        capture_output=True, stdin=subprocess.DEVNULL,
        creationflags=_NO_WINDOW)
    said = (done.stderr or done.stdout).decode("oem", "replace").strip()
    return done.returncode, said
