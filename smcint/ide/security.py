"""Who owns a path, what its access list says, and who is asking: read from
Windows and decided nowhere here (smcint/ide/trust.py decides).

The list is read as the system keeps it and not as a tool prints it: what
`icacls` prints is abbreviations, some of them in the display language.
"""
import ctypes
from ctypes import wintypes

from smcint.ide.trust import Entry, Security

_FILE_OBJECT = 1
_OWNER, _ACCESS_LIST = 0x1, 0x4
_TOKEN_QUERY = 0x8
_TOKEN_USER = 1
# The kinds of entry in which the account comes straight after the rights.
# In the others something else comes first, and they are passed on without
# an account for the decision to refuse.
_ACCOUNT_FIRST = frozenset({0, 1, 9, 10})


class _List(ctypes.Structure):
    _fields_ = [("revision", ctypes.c_ubyte), ("unused", ctypes.c_ubyte),
                ("size", wintypes.WORD), ("count", wintypes.WORD),
                ("unused_too", wintypes.WORD)]


class _EntryHead(ctypes.Structure):
    _fields_ = [("kind", ctypes.c_ubyte), ("flags", ctypes.c_ubyte),
                ("size", wintypes.WORD), ("mask", wintypes.DWORD)]


_advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
_advapi32.GetNamedSecurityInfoW.argtypes = [
    wintypes.LPCWSTR, ctypes.c_int, wintypes.DWORD,
    ctypes.POINTER(ctypes.c_void_p), ctypes.c_void_p,
    ctypes.POINTER(ctypes.POINTER(_List)), ctypes.c_void_p,
    ctypes.POINTER(ctypes.c_void_p)]
_advapi32.GetNamedSecurityInfoW.restype = wintypes.DWORD
_advapi32.GetAce.argtypes = [ctypes.POINTER(_List), wintypes.DWORD,
                             ctypes.POINTER(ctypes.c_void_p)]
_advapi32.ConvertSidToStringSidW.argtypes = [
    ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)]
_advapi32.OpenProcessToken.argtypes = [
    wintypes.HANDLE, wintypes.DWORD, ctypes.POINTER(wintypes.HANDLE)]
_advapi32.GetTokenInformation.argtypes = [
    wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD,
    ctypes.POINTER(wintypes.DWORD)]
_kernel32.GetCurrentProcess.restype = wintypes.HANDLE
_kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
_kernel32.LocalFree.argtypes = [ctypes.c_void_p]
_kernel32.LocalFree.restype = ctypes.c_void_p


def read(path):
    """The `Security` of a file or folder."""
    owner, entries = ctypes.c_void_p(), ctypes.POINTER(_List)()
    descriptor = ctypes.c_void_p()
    error = _advapi32.GetNamedSecurityInfoW(
        path, _FILE_OBJECT, _OWNER | _ACCESS_LIST, ctypes.byref(owner), None,
        ctypes.byref(entries), None, ctypes.byref(descriptor))
    if error:
        raise ctypes.WinError(error)
    try:
        return Security(
            _text(owner),
            tuple(_entry(entries, index)
                  for index in range(entries.contents.count))
            if entries else None)
    finally:
        _kernel32.LocalFree(descriptor)


def _entry(entries, index):
    found = ctypes.c_void_p()
    if not _advapi32.GetAce(entries, index, ctypes.byref(found)):
        raise ctypes.WinError(ctypes.get_last_error())
    head = _EntryHead.from_address(found.value)
    account = _text(found.value + ctypes.sizeof(_EntryHead)) \
        if head.kind in _ACCOUNT_FIRST else None
    return Entry(head.kind, head.flags, head.mask, account)


def _text(sid):
    """An account as its S-1-... text."""
    text = ctypes.c_void_p()
    if not _advapi32.ConvertSidToStringSidW(sid, ctypes.byref(text)):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        return ctypes.wstring_at(text.value)
    finally:
        _kernel32.LocalFree(text)


def current_user():
    """The account this process runs as, as its S-1-... text."""
    token = wintypes.HANDLE()
    if not _advapi32.OpenProcessToken(_kernel32.GetCurrentProcess(),
                                      _TOKEN_QUERY, ctypes.byref(token)):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        size = wintypes.DWORD()
        _advapi32.GetTokenInformation(token, _TOKEN_USER, None, 0,
                                      ctypes.byref(size))
        buffer = ctypes.create_string_buffer(size.value)
        if not _advapi32.GetTokenInformation(token, _TOKEN_USER, buffer,
                                             size, ctypes.byref(size)):
            raise ctypes.WinError(ctypes.get_last_error())
        # The buffer opens with a pointer to the account, which lies
        # further on in the same buffer.
        return _text(ctypes.cast(
            buffer, ctypes.POINTER(ctypes.c_void_p)).contents.value)
    finally:
        _kernel32.CloseHandle(token)
