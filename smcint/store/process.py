"""Is this process id a running Sysmac Studio? (SPEC 6.3)

A lock file says which process made it and nothing about whether that
process is still there: a killed IDE leaves its lock behind (SPEC 9.1 F29),
and Windows hands the number to the next process that starts. So the lock
is believed only when the process it names is running and is the IDE.

A process that is there and will not say what it is counts as the IDE. It
may be one, started under another account; and of the two ways to be wrong,
taking a closed project for an open one ends in a command that says it
found no window, while the other ends in reading what the IDE has not
saved without a word.
"""
import ctypes
import ntpath
from ctypes import wintypes
from functools import cache

IMAGE = "SysmacStudio.exe"

_QUERY_LIMITED_INFORMATION = 0x1000
_ACCESS_DENIED = 5
_STILL_ACTIVE = 259
_PATH_CHARS = 32768


def is_ide(pid):
    kernel32 = _kernel32()
    handle = kernel32.OpenProcess(_QUERY_LIMITED_INFORMATION, False, pid)
    if not handle:
        return ctypes.get_last_error() == _ACCESS_DENIED
    try:
        return _running(kernel32, handle) \
            and ntpath.basename(_image(kernel32, handle)).casefold() \
            == IMAGE.casefold()
    finally:
        kernel32.CloseHandle(handle)


def _running(kernel32, handle):
    """A process that has ended keeps its number while anybody holds a
    handle to it, and can still be opened."""
    code = wintypes.DWORD()
    return bool(kernel32.GetExitCodeProcess(handle, ctypes.byref(code))) \
        and code.value == _STILL_ACTIVE


def _image(kernel32, handle):
    """The path of the program the process runs; empty when it will not
    say."""
    buffer = ctypes.create_unicode_buffer(_PATH_CHARS)
    size = wintypes.DWORD(len(buffer))
    if not kernel32.QueryFullProcessImageNameW(handle, 0, buffer,
                                               ctypes.byref(size)):
        return ""
    return buffer.value


@cache
def _kernel32():
    # Loaded at the first question and not when this file is imported:
    # everything else in the store is plain files, and is tried on machines
    # that have no such library.
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL,
                                     wintypes.DWORD]
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.GetExitCodeProcess.argtypes = [wintypes.HANDLE,
                                            ctypes.POINTER(wintypes.DWORD)]
    kernel32.QueryFullProcessImageNameW.argtypes = [
        wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR,
        ctypes.POINTER(wintypes.DWORD)]
    return kernel32
