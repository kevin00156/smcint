"""The helper as a task starts it: no arguments, one folder (SPEC D10, D17).

A task has one command line for all its runs, so this run is told nothing.
It reads the one request of smcint/ide/exchange.py, answers in the file
named after the request's id, and ends. That file is all it makes: the
request stays where it is, for the command that wrote it to take away.

The folder is the user's and this process is elevated, so a name in it may
be a link to something only an administrator may read or write. Three
things keep the run in the folder it was meant for:

- the folder is opened once and held until the run ends, and the path
  Windows gives for what was opened must be the path that was asked for. A
  link anywhere on the way leads elsewhere and shows in that path. A folder
  that is held open cannot be renamed or removed, nor can a folder above
  it, so no name on the way can be made a link while the run lasts;
- the request is opened as the link it may be, not as what a link leads
  to, and taken only if it is a plain file with no second name. Its age and
  its bytes come from that one opening;
- the result is created new, in the same way (smcint/ide/resultfile.py).

What that leaves open. Where the folder is comes from %LOCALAPPDATA%, which
is the user's to set: pointed elsewhere, the helper reads a request from,
and creates a result in, a folder `smcint\\helper` that holds a fresh
request, which is a folder its owner could write to in any case. And an open
folder holding its place is what NTFS does on a local disk; on a file
system that lets it be renamed, the gap is back between the look at the path
and the creation of the result.

The task runs `pythonw`, so there is no console. A run that cannot name a
result file has only its exit code to say why, and the scheduler keeps that
as the task's last result.
"""
import contextlib
import ctypes
import msvcrt
import ntpath
import os
import time
from ctypes import wintypes

from smcint.ide import exchange, helper, request, version
from smcint.ide.errors import BadRequest
from smcint.ide.resultfile import ResultFile, Unwritable

# The exits of a run that left no result, above the ones a result has
# (smcint/ide/helper.py).
EXIT_FAILED = 1
EXIT_NO_REQUEST = 10    # no folder, or no request in it
EXIT_NOT_PLAIN = 11     # the folder or the request is a link, or not a file
EXIT_NO_ID = 12         # the request names no id to answer under
EXIT_SPENT = 13         # its result is there already

_GENERIC_READ = 0x80000000
_SHARE_READ, _SHARE_WRITE, _SHARE_DELETE = 1, 2, 4
_OPEN_EXISTING = 3
_BACKUP_SEMANTICS = 0x02000000
_OPEN_REPARSE_POINT = 0x00200000
_DIRECTORY = 0x10
_REPARSE_POINT = 0x400
_NOT_FOUND = (2, 3)
_INVALID_HANDLE = wintypes.HANDLE(-1).value
_PATH_CHARS = 32768
_EPOCH_AS_FILETIME = 116444736000000000
_FILETIME_PER_S = 10_000_000


class _Info(ctypes.Structure):
    _fields_ = [("attributes", wintypes.DWORD),
                ("created", wintypes.FILETIME),
                ("accessed", wintypes.FILETIME),
                ("written", wintypes.FILETIME),
                ("volume", wintypes.DWORD),
                ("size_high", wintypes.DWORD), ("size_low", wintypes.DWORD),
                ("names", wintypes.DWORD),
                ("index_high", wintypes.DWORD), ("index_low", wintypes.DWORD)]


_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
_kernel32.CreateFileW.argtypes = [
    wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
    wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
_kernel32.CreateFileW.restype = wintypes.HANDLE
_kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
_kernel32.GetFileInformationByHandle.argtypes = [wintypes.HANDLE,
                                                 ctypes.POINTER(_Info)]
_kernel32.GetFinalPathNameByHandleW.argtypes = [
    wintypes.HANDLE, wintypes.LPWSTR, wintypes.DWORD, wintypes.DWORD]


class _Stop(Exception):
    def __init__(self, code):
        Exception.__init__(self, code)
        self.code = code


def main():
    try:
        return run(exchange.folder())
    except _Stop as stop:
        return stop.code
    except Exception:
        # Nowhere to say it: no console, and no result file was named.
        return EXIT_FAILED


def run(folder):
    """Answer the request in this folder; the exit code."""
    with _held(folder):
        data, written = _request(os.path.join(folder, exchange.REQUEST))
        age = time.time() - written
        try:
            said = request.decode(data)
        except BadRequest as exc:
            raise _Stop(EXIT_NO_ID) from exc
        if not exchange.is_id(said.get("id")):
            raise _Stop(EXIT_NO_ID)
        try:
            out = ResultFile(os.path.join(
                folder, exchange.result_name(said["id"])))
        except Unwritable as exc:
            raise _Stop(EXIT_SPENT) from exc
        return helper.respond(
            out, lambda: exchange.asked(said, age, version.of()))


@contextlib.contextmanager
def _held(folder):
    """Hold the folder open, once it is seen to be where it was asked for."""
    # Asked for with the right to list it: an opening that asks for no
    # more than the attributes takes no part in sharing, and would hold
    # nothing.
    handle = _open(folder, _SHARE_READ | _SHARE_WRITE,
                   _BACKUP_SEMANTICS | _OPEN_REPARSE_POINT)
    try:
        asked_for = ntpath.normcase("\\\\?\\" + ntpath.abspath(folder))
        # The last name is looked at by itself: it was opened as the link
        # it may be, and a link's own path is the path that was asked for.
        if _info(handle).attributes & (_DIRECTORY | _REPARSE_POINT) \
                != _DIRECTORY \
                or ntpath.normcase(_path_of(handle)) != asked_for:
            raise _Stop(EXIT_NOT_PLAIN)
        yield
    finally:
        _kernel32.CloseHandle(handle)


def _request(path):
    """The request's bytes and when it was written, in seconds since 1970."""
    # Others may read it meanwhile, and the next command may put its own
    # request in this one's place; nobody may write into it.
    handle = _open(path, _SHARE_READ | _SHARE_DELETE, _OPEN_REPARSE_POINT)
    try:
        info = _info(handle)
    except BaseException:
        _kernel32.CloseHandle(handle)
        raise
    with os.fdopen(msvcrt.open_osfhandle(handle, os.O_RDONLY | os.O_BINARY),
                   "rb") as opened:
        if info.attributes & (_DIRECTORY | _REPARSE_POINT) \
                or info.names != 1:
            raise _Stop(EXIT_NOT_PLAIN)
        written = (info.written.dwHighDateTime << 32
                   | info.written.dwLowDateTime) - _EPOCH_AS_FILETIME
        return (opened.read(request.MAX_BYTES + 1),
                written / _FILETIME_PER_S)


def _open(path, share, flags):
    handle = _kernel32.CreateFileW(path, _GENERIC_READ, share, None,
                                   _OPEN_EXISTING, flags, None)
    if handle != _INVALID_HANDLE:
        return handle
    error = ctypes.get_last_error()
    if error in _NOT_FOUND:
        raise _Stop(EXIT_NO_REQUEST)
    raise ctypes.WinError(error)


def _info(handle):
    info = _Info()
    if not _kernel32.GetFileInformationByHandle(handle, ctypes.byref(info)):
        raise ctypes.WinError(ctypes.get_last_error())
    return info


def _path_of(handle):
    """The path of what is open, with every link on the way followed."""
    buffer = ctypes.create_unicode_buffer(_PATH_CHARS)
    if not _kernel32.GetFinalPathNameByHandleW(handle, buffer, len(buffer),
                                               0):
        raise ctypes.WinError(ctypes.get_last_error())
    return buffer.value
