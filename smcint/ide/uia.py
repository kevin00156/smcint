"""UI Automation, reached through COM vtables with ctypes (SPEC D13).

The slot numbers are the order of the methods in the Windows SDK's
UIAutomationClient.h. Properties are all read through the one generic
getter, so that the slots this file depends on stay few: finding, the
property getter, the pattern getter, and the two actions of the one
pattern everything is done through.

Everything done to an element goes through its LegacyIAccessible
pattern, the old accessibility interface UI Automation still offers for
every element: its default action presses a button or a menu item and
opens or closes a menu, and its select selects, lets go of and focuses.
The patterns of UI Automation's own that do the same, invoke, expand,
selection item, scroll and setting the focus, each make the IDE's window
the foreground one; the legacy ones do not (SPEC 9.1 F71).

Every property read is a call into the other process. Where many elements
are read at once, a list's rows with what is in them, `read_below` has the
other process hand all of it over in one call, and reading is then done
here.

Every thread here joins the multithreaded apartment, which is what lets an
element found on one thread be invoked on another (see `press`).
"""
import ctypes
import struct
import threading
from ctypes import HRESULT, POINTER, byref, c_int, c_void_p, wintypes

_ole32 = ctypes.OleDLL("ole32")
_oleaut32 = ctypes.WinDLL("oleaut32")
_oleaut32.SysAllocString.argtypes = [wintypes.LPCWSTR]
_oleaut32.SysAllocString.restype = c_void_p
_oleaut32.VariantClear.argtypes = [c_void_p]

_CLSID_AUTOMATION = "{ff48dba4-60ef-4201-aa87-54103eef594e}"
_IID_AUTOMATION = "{30cbe57d-d9d0-452a-ab13-7ac5ac4825ee}"
_CLSCTX_INPROC_SERVER = 1
_COINIT_MULTITHREADED = 0

_RELEASE = 2
_AUTOMATION_FROM_HANDLE = 6
_AUTOMATION_CACHE_REQUEST = 20
_AUTOMATION_TRUE_CONDITION = 21
_AUTOMATION_PROPERTY_CONDITION = 23
_ELEMENT_FIND_ALL = 6
_ELEMENT_FIND_ALL_CACHED = 8
_ELEMENT_PROPERTY = 10
_ELEMENT_CACHED_PROPERTY = 12
_REQUEST_ADD_PROPERTY = 3
_ELEMENT_PATTERN = 16
_ARRAY_LENGTH = 3
_ARRAY_ELEMENT = 4
_LEGACY_SELECT = 3
_LEGACY_DEFAULT_ACTION = 4
_LEGACY_SET_VALUE = 5
_SELECTION_CURRENT = 3

_SCOPE_CHILDREN = 2
_SCOPE_DESCENDANTS = 4

_VT_I4, _VT_R8, _VT_BSTR, _VT_BOOL = 3, 5, 8, 11

# What a legacy select does: take the focus, make the element the one
# selected, take it out of the selection.
_TAKE_FOCUS, _TAKE_SELECTION, _REMOVE_SELECTION = 0x1, 0x2, 0x10

CONTROL_TYPE = 30003
NAME = 30005
HAS_KEYBOARD_FOCUS = 30008
IS_ENABLED = 30010
AUTOMATION_ID = 30011
CLASS_NAME = 30012
WINDOW_HANDLE = 30020
IS_OFFSCREEN = 30022
VALUE = 30045
VERTICAL_SCROLL_PERCENT = 30055
EXPAND_COLLAPSE_STATE = 30070
IS_SELECTED = 30079

BUTTON = 50000
COMBO_BOX = 50003
EDIT = 50004
LIST_ITEM = 50007
MENU_ITEM = 50011
TAB_ITEM = 50019
TEXT = 50020
DATA_ITEM = 50029

_LEGACY = 10018
_SELECTION = 10001
_EXPANDED = 1

# How long a press is watched for an error of its own before it is taken
# to be waiting on the window it opened.
_PRESS_WATCH_S = 1.0


class _Guid(ctypes.Structure):
    _fields_ = [("d1", wintypes.DWORD), ("d2", wintypes.WORD),
                ("d3", wintypes.WORD), ("d4", ctypes.c_ubyte * 8)]

    def __init__(self, text):
        super().__init__()
        _ole32.CLSIDFromString(ctypes.c_wchar_p(text), byref(self))


class _Variant(ctypes.Structure):
    _fields_ = [("vt", ctypes.c_ushort), ("reserved", ctypes.c_ushort * 3),
                ("value", ctypes.c_longlong), ("more", ctypes.c_longlong)]


def _method(pointer, slot, *argtypes):
    """Slot `slot` of a COM object's vtable, as a callable."""
    vtable = ctypes.cast(pointer, POINTER(POINTER(c_void_p))).contents
    function = ctypes.WINFUNCTYPE(HRESULT, c_void_p, *argtypes)(vtable[slot])
    return lambda *args: function(pointer, *args)


class _Owned:
    """A COM pointer this process holds a reference to."""

    def __init__(self, pointer):
        self.pointer = pointer

    def __del__(self):
        # At interpreter exit the DLLs may already be gone, and a reference
        # that the process's end releases anyway is not worth a traceback.
        try:
            _method(self.pointer, _RELEASE)()
        except Exception:
            pass


def _join_apartment():
    try:
        _ole32.CoInitializeEx(None, _COINIT_MULTITHREADED)
    except OSError:
        # The thread already lives in an apartment somebody else chose;
        # the calls below then work or say why they do not.
        pass


class _Automation(_Owned):
    def __init__(self):
        _join_apartment()
        pointer = c_void_p()
        _ole32.CoCreateInstance(
            byref(_Guid(_CLSID_AUTOMATION)), None, _CLSCTX_INPROC_SERVER,
            byref(_Guid(_IID_AUTOMATION)), byref(pointer))
        super().__init__(pointer)
        everything = c_void_p()
        _method(pointer, _AUTOMATION_TRUE_CONDITION, POINTER(c_void_p))(
            byref(everything))
        self.everything = _Owned(everything)

    def element(self, hwnd):
        found = c_void_p()
        _method(self.pointer, _AUTOMATION_FROM_HANDLE, wintypes.HWND,
                POINTER(c_void_p))(hwnd, byref(found))
        return Element(found)

    def caching(self, property_ids):
        """A request to hand these properties over with whatever is
        found."""
        request = c_void_p()
        _method(self.pointer, _AUTOMATION_CACHE_REQUEST, POINTER(c_void_p))(
            byref(request))
        held = _Owned(request)
        for property_id in property_ids:
            _method(held.pointer, _REQUEST_ADD_PROPERTY, c_int)(property_id)
        return held

    def having(self, property_id, text):
        """The condition "this text property is exactly this"."""
        wanted = _Variant(vt=_VT_BSTR,
                          value=_oleaut32.SysAllocString(text))
        condition = c_void_p()
        try:
            _method(self.pointer, _AUTOMATION_PROPERTY_CONDITION, c_int,
                    _Variant, POINTER(c_void_p))(
                        property_id, wanted, byref(condition))
        finally:
            _oleaut32.VariantClear(byref(wanted))
        return _Owned(condition)


_automation = None
_starting = threading.Lock()


def automation():
    global _automation
    with _starting:
        if _automation is None:
            _automation = _Automation()
    return _automation


def of_window(hwnd):
    return automation().element(hwnd)


class Element(_Owned):
    """One element of some window, and what can be asked of it."""

    def get(self, property_id):
        """A property's value: text, a number, a truth, or None."""
        return self._value(_ELEMENT_PROPERTY, property_id)

    def _value(self, slot, property_id):
        held = _Variant()
        _method(self.pointer, slot, c_int, POINTER(_Variant))(
            property_id, byref(held))
        try:
            return _READ.get(held.vt, lambda _held: None)(held)
        finally:
            _oleaut32.VariantClear(byref(held))

    def read_below(self, *property_ids):
        """Everything below this element in the order of the tree, each
        with these properties as they were at the one moment of asking:
        [(element, {property id: value})]."""
        # Held in a name of its own: the request has to outlive the call
        # it is handed to, and a value nobody names is released at once.
        request = automation().caching(property_ids)
        found = c_void_p()
        _method(self.pointer, _ELEMENT_FIND_ALL_CACHED, c_int, c_void_p,
                c_void_p, POINTER(c_void_p))(
                    _SCOPE_DESCENDANTS, automation().everything.pointer,
                    request.pointer, byref(found))
        return [(element, {each: element._value(_ELEMENT_CACHED_PROPERTY,
                                                each)
                           for each in property_ids})
                for element in self._all(found)]

    @property
    def name(self):
        return self.get(NAME) or ""

    @property
    def kind(self):
        return self.get(CONTROL_TYPE)

    @property
    def identity(self):
        return self.get(AUTOMATION_ID) or ""

    @property
    def class_name(self):
        return self.get(CLASS_NAME) or ""

    @property
    def value(self):
        return self.get(VALUE)

    @property
    def enabled(self):
        return bool(self.get(IS_ENABLED))

    @property
    def hwnd(self):
        return self.get(WINDOW_HANDLE) or 0

    @property
    def offscreen(self):
        return bool(self.get(IS_OFFSCREEN))

    @property
    def selected(self):
        return bool(self.get(IS_SELECTED))

    @property
    def focused(self):
        return bool(self.get(HAS_KEYBOARD_FOCUS))

    def children(self):
        return self._find(_SCOPE_CHILDREN, automation().everything)

    def descendants(self):
        """Everything below this element, in the order of the tree."""
        return self._find(_SCOPE_DESCENDANTS, automation().everything)

    def identified(self, identity):
        """The elements below this one with this automation id."""
        return self._find(_SCOPE_DESCENDANTS,
                          automation().having(AUTOMATION_ID, identity))

    def _find(self, scope, condition):
        found = c_void_p()
        _method(self.pointer, _ELEMENT_FIND_ALL, c_int, c_void_p,
                POINTER(c_void_p))(scope, condition.pointer, byref(found))
        return self._all(found)

    def _all(self, found):
        """The elements of an array that a find gave."""
        if not found:
            return []
        array = _Owned(found)
        count = c_int()
        _method(array.pointer, _ARRAY_LENGTH, POINTER(c_int))(byref(count))
        return [self._at(array, index) for index in range(count.value)]

    @staticmethod
    def _at(array, index):
        item = c_void_p()
        _method(array.pointer, _ARRAY_ELEMENT, c_int, POINTER(c_void_p))(
            index, byref(item))
        return Element(item)

    def _act(self, pattern_id, slot, *arguments):
        """Call one method of one of the element's patterns. `arguments`
        are (ctypes type, value) pairs."""
        held = self._pattern(pattern_id)
        if held is None:
            raise OSError("the element %r (%s) does not offer pattern %d"
                          % (self.name, self.identity, pattern_id))
        _method(held.pointer, slot, *(kind for kind, _value in arguments))(
            *(value for _kind, value in arguments))

    def _pattern(self, pattern_id):
        pattern = c_void_p()
        _method(self.pointer, _ELEMENT_PATTERN, c_int, POINTER(c_void_p))(
            pattern_id, byref(pattern))
        return _Owned(pattern) if pattern else None

    @property
    def pressable(self):
        """Does the element offer the pattern every action here goes
        through? A menu item of an IDE just started has been seen without
        it for a moment (SPEC 9.1 F92)."""
        return self._pattern(_LEGACY) is not None

    @property
    def scrolled(self):
        """How far down the element is scrolled, from 0 at its top to 100
        at its end; None for one that shows all it has. Such an element
        says a percentage below zero, and refuses to be scrolled
        anywhere, to where it is included."""
        percent = self.get(VERTICAL_SCROLL_PERCENT)
        return percent if percent is not None and percent >= 0 else None

    def select(self):
        """Make this the one selected item of whatever holds it."""
        self._act(_LEGACY, _LEGACY_SELECT, (c_int, _TAKE_SELECTION))

    def deselect(self):
        """Take this item out of the selection of whatever holds it."""
        self._act(_LEGACY, _LEGACY_SELECT, (c_int, _REMOVE_SELECTION))

    def focus(self):
        """Give the element the keyboard focus of its window. The window
        is not made the foreground one by it (SPEC 9.1 F71)."""
        self._act(_LEGACY, _LEGACY_SELECT, (c_int, _TAKE_FOCUS))

    def write(self, text):
        """Put this text into a text box, in place of what it holds."""
        self._act(_LEGACY, _LEGACY_SET_VALUE, (wintypes.LPCWSTR, text))

    def chosen(self):
        """The names of the items a list says are chosen in it, or None
        for an element that is no such list. This is asked of the
        selection pattern and does nothing to the element: a list that
        drops down has no items below it until it has been opened, and
        still says which one it shows (SPEC 9.1 F99)."""
        pattern = self._pattern(_SELECTION)
        if pattern is None:
            return None
        found = c_void_p()
        _method(pattern.pointer, _SELECTION_CURRENT, POINTER(c_void_p))(
            byref(found))
        return [each.name for each in self._all(found)]

    @property
    def expanded(self):
        return self.get(EXPAND_COLLAPSE_STATE) == _EXPANDED

    def expand(self):
        """Open a menu: its default action, which opens a closed one."""
        if not self.expanded:
            self._act(_LEGACY, _LEGACY_DEFAULT_ACTION)

    def collapse(self):
        """Close a menu: its default action, which closes an open one."""
        if self.expanded:
            self._act(_LEGACY, _LEGACY_DEFAULT_ACTION)

    def press(self):
        """Do the element's default action, which for a button or a menu
        item is pressing it, without waiting for what that opens.

        An action that opens a modal window may not return until the
        window is closed, so it runs on a thread of its own. An action
        that fails does so at once, and that is raised here; one still
        running after a moment is waiting on its window, and is left to.
        """
        failure = []

        def invoke():
            _join_apartment()
            try:
                self._act(_LEGACY, _LEGACY_DEFAULT_ACTION)
            except OSError as exc:
                failure.append(exc)

        thread = threading.Thread(target=invoke, daemon=True)
        thread.start()
        thread.join(_PRESS_WATCH_S)
        if failure:
            raise failure[0]


def _text(held):
    return ctypes.wstring_at(held.value) if held.value else ""


_READ = {
    _VT_BSTR: _text,
    _VT_I4: lambda held: ctypes.c_int32(held.value & 0xFFFFFFFF).value,
    _VT_BOOL: lambda held: bool(held.value & 0xFFFF),
    _VT_R8: lambda held: struct.unpack("d", struct.pack("q", held.value))[0],
}
