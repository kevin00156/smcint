"""The project tree: a Win32 tree-view control in the IDE's process.

UI Automation shows nothing inside it (SPEC 9.1 F24). A tree-view answers
messages instead, and the message that reads an item takes a pointer to a
structure, which has to be an address in the control's own process: so the
structure and the label's buffer live in memory allocated there, written
and read across the process boundary.
"""
import ctypes
from ctypes import wintypes

from smcint.ide.win32 import kernel32, user32

TREE_CLASS = "SysTreeView32"

_TVM_GETNEXTITEM = 0x110A
_TVM_SELECTITEM = 0x110B
_TVM_ENSUREVISIBLE = 0x1114
_TVM_GETITEMW = 0x113E
_TVGN_ROOT, _TVGN_NEXT, _TVGN_CHILD, _TVGN_CARET = 0, 1, 4, 9
_TVIF_TEXT, _TVIF_HANDLE = 0x1, 0x10
_LABEL_CHARS = 260

_PROCESS_VM = 0x0008 | 0x0010 | 0x0020 | 0x0400
_MEM_COMMIT_RESERVE, _MEM_RELEASE, _PAGE_READWRITE = 0x3000, 0x8000, 0x04


class _Item(ctypes.Structure):
    _fields_ = [("mask", wintypes.UINT), ("hItem", ctypes.c_void_p),
                ("state", wintypes.UINT), ("stateMask", wintypes.UINT),
                ("pszText", ctypes.c_void_p), ("cchTextMax", ctypes.c_int),
                ("iImage", ctypes.c_int), ("iSelectedImage", ctypes.c_int),
                ("cChildren", ctypes.c_int), ("lParam", ctypes.c_ssize_t)]


class Tree:
    """One tree-view control, for as long as its process is held open."""

    def __init__(self, hwnd, pid):
        self.hwnd = hwnd
        self._process = kernel32.OpenProcess(_PROCESS_VM, False, pid)
        if not self._process:
            raise OSError("the IDE's process %d cannot be opened (error %d)"
                          % (pid, ctypes.get_last_error()))
        self._there = kernel32.VirtualAllocEx(
            self._process, None,
            ctypes.sizeof(_Item) + _LABEL_CHARS * 2,
            _MEM_COMMIT_RESERVE, _PAGE_READWRITE)
        if not self._there:
            kernel32.CloseHandle(self._process)
            raise OSError("no memory could be had in the IDE's process "
                          "(error %d)" % ctypes.get_last_error())

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        kernel32.VirtualFreeEx(self._process, self._there, 0, _MEM_RELEASE)
        kernel32.CloseHandle(self._process)

    def _send(self, message, wparam, lparam):
        return user32.SendMessageW(self.hwnd, message, wparam, lparam)

    def _next(self, relation, item):
        return self._send(_TVM_GETNEXTITEM, relation, item)

    def label(self, item):
        """The item's label as the control holds it, padding and all."""
        asked = _Item(mask=_TVIF_TEXT | _TVIF_HANDLE, hItem=item,
                      pszText=self._there + ctypes.sizeof(_Item),
                      cchTextMax=_LABEL_CHARS)
        self._write(asked)
        if not self._send(_TVM_GETITEMW, 0, self._there):
            raise OSError("the project tree would not give item %#x" % item)
        self._read(self._there, asked)
        text = ctypes.create_unicode_buffer(_LABEL_CHARS)
        # The control may answer with a pointer to its own storage instead
        # of filling the buffer it was given.
        self._read(asked.pszText, text)
        return text.value

    def _write(self, structure):
        done = ctypes.c_size_t()
        if not kernel32.WriteProcessMemory(
                self._process, self._there, ctypes.byref(structure),
                ctypes.sizeof(structure), ctypes.byref(done)):
            raise OSError("writing into the IDE's process failed (error %d)"
                          % ctypes.get_last_error())

    def _read(self, address, into):
        done = ctypes.c_size_t()
        if not kernel32.ReadProcessMemory(
                self._process, address, ctypes.byref(into),
                ctypes.sizeof(into), ctypes.byref(done)):
            raise OSError("reading the IDE's process failed (error %d)"
                          % ctypes.get_last_error())

    def items(self):
        """Every item as (handle, path of labels), parents first."""
        found = []

        def visit(item, above):
            while item:
                path = above + (self.label(item),)
                found.append((item, path))
                visit(self._next(_TVGN_CHILD, item), path)
                item = self._next(_TVGN_NEXT, item)

        visit(self._next(_TVGN_ROOT, 0), ())
        return found

    def select(self, item):
        """Make the item the selected one. Is it, afterwards?

        The selection is taken away first, so that the item is always a
        change of selection. The IDE keeps its own idea of what is selected
        and renews it only when the control reports a change; an XML import
        sets that idea back to the controller while the control goes on
        showing the item it showed. Selecting that same item again then
        tells the IDE nothing, and its Edit > Delete asks to delete the
        controller (measured on 1.63).
        """
        self._send(_TVM_ENSUREVISIBLE, 0, item)
        self._send(_TVM_SELECTITEM, _TVGN_CARET, 0)
        self._send(_TVM_SELECTITEM, _TVGN_CARET, item)
        return self._next(_TVGN_CARET, 0) == item
