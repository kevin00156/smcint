"""The file a helper run answers in.

The helper is elevated and the folder is the user's, so the name it is told
to write may be anything by the time it writes: a link to a file that only
an administrator may change, or a file somebody wants gone. So the result
is only ever a file this run created, under a name that was not there, and
the name is taken before the IDE is touched: an operation whose result has
nowhere to go is not run.

"Create, and fail if the name exists" is one step for the system, so there
is no moment between looking and writing. On its own it is not enough: for
a link that leads nowhere, Windows creates the file the link points at.
The name is therefore opened as the link itself, not as what it leads to,
and then a link of any kind is a name that exists.
"""
import ctypes
import json
import msvcrt
import os
from ctypes import wintypes

SUFFIX = ".json"

_GENERIC_WRITE = 0x40000000
_CREATE_NEW = 1
_FILE_ATTRIBUTE_NORMAL = 0x80
_FILE_FLAG_OPEN_REPARSE_POINT = 0x00200000
_INVALID_HANDLE = wintypes.HANDLE(-1).value

_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
_kernel32.CreateFileW.argtypes = [
    wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
    wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
_kernel32.CreateFileW.restype = wintypes.HANDLE


class Unwritable(Exception):
    """The result cannot be put where the caller asked."""


class ResultFile:
    """A result file this run created, still empty."""

    def __init__(self, path):
        name = os.path.basename(path)
        if not name.lower().endswith(SUFFIX) or ":" in name:
            # Whoever can ask for a result can then only make files that
            # nothing loads or runs by their name. A colon in the name
            # would name a stream inside a file that is there already.
            raise Unwritable("the result file must be named *%s: %s"
                             % (SUFFIX, path))
        handle = _kernel32.CreateFileW(
            path, _GENERIC_WRITE, 0, None, _CREATE_NEW,
            _FILE_ATTRIBUTE_NORMAL | _FILE_FLAG_OPEN_REPARSE_POINT, None)
        if handle == _INVALID_HANDLE:
            raise Unwritable(
                "the result file cannot be created new at %s: %s"
                % (path, ctypes.FormatError(ctypes.get_last_error())))
        self._descriptor = msvcrt.open_osfhandle(handle, os.O_BINARY)

    def write(self, result):
        """Put the result in and close the file. Once."""
        with os.fdopen(self._descriptor, "wb") as out:
            out.write(json.dumps(result, ensure_ascii=False, indent=1)
                      .encode("utf-8"))
