"""What a command finds around it and does not own.

The IDE, the store, the processes of the machine, who holds a file, and the
time. They are one value, handed to whatever needs any of them, for two
reasons: a test gives a command surroundings of its own and no IDE is
started for it, and nothing below the command line can reach for the real
ones by itself.
"""
import ctypes
import os
import time
from ctypes import wintypes
from dataclasses import dataclass
from functools import cache

from smcint import installs
from smcint.store import process

_GENERIC_WRITE = 0x40000000
_SHARE_EVERYTHING = 0x1 | 0x2 | 0x4
_OPEN_EXISTING = 3
_INVALID_HANDLE = wintypes.HANDLE(-1).value
_SHARING_VIOLATION = 32


def held_against_writing(path):
    """Does another program hold this file so that it cannot be written?

    That is how an IDE holds a project file it has open (SPEC 9.1 F28).
    Only that refusal counts: a file that is read-only, or that this user
    may not change, is nobody's open project, and Python's own `open`
    reports all three alike. Opening for writing and closing again changes
    nothing in the file.
    """
    if os.name != "nt":
        # The IDE runs on Windows only, and no other system refuses an
        # open for what somebody else has open.
        return False
    kernel32 = _kernel32()
    handle = kernel32.CreateFileW(path, _GENERIC_WRITE, _SHARE_EVERYTHING,
                                  None, _OPEN_EXISTING, 0, None)
    if handle == _INVALID_HANDLE:
        return ctypes.get_last_error() == _SHARING_VIOLATION
    kernel32.CloseHandle(handle)
    return False


@cache
def _kernel32():
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateFileW.argtypes = [
        wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
        wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    kernel32.CreateFileW.restype = wintypes.HANDLE
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    return kernel32


def _timestamp():
    return time.strftime("%Y%m%d-%H%M%S")


@dataclass(frozen=True)
class Surroundings:
    """`ask` is `smcint.ide.call.ask`, or what stands in for it; `store` is
    the folder of the IDE's store. `timestamp` names a copy by when it was
    made. `installs` lists the Sysmac Studio installs of the machine."""

    ask: object
    store: str
    installs: object = installs.installs
    is_ide: object = process.is_ide
    held: object = held_against_writing
    sleep: object = time.sleep
    clock: object = time.monotonic
    timestamp: object = _timestamp
