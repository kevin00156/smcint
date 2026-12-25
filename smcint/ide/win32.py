"""The Win32 calls the helper makes, declared once.

Windows of another process are found, read and sent messages here; nothing
above this file names a DLL. The IDE is elevated (SPEC 9.1 F5), so every call
that reaches into it fails, or returns nothing, unless this process is too.
"""
import contextlib
import ctypes
from ctypes import wintypes

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
shell32 = ctypes.WinDLL("shell32", use_last_error=True)

WM_SETTEXT = 0x000C
WM_NULL = 0x0000
WM_CLOSE = 0x0010
WM_KEYDOWN = 0x0100
WM_KEYUP = 0x0101
VK_RETURN = 0x0D
VK_PRIOR = 0x21
VK_NEXT = 0x22
VK_HOME = 0x24
VK_OEM_PERIOD = 0xBE
WM_COMMAND = 0x0111
IDOK = 1
IDCANCEL = 2
SW_SHOWNOACTIVATE = 4
SW_SHOWMINNOACTIVE = 7
SMTO_ABORTIFHUNG = 0x0002
SYNCHRONIZE = 0x00100000
WAIT_TIMEOUT = 0x00000102

_ENUM = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

user32.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT,
                                ctypes.c_size_t, ctypes.c_ssize_t]
user32.SendMessageW.restype = ctypes.c_ssize_t
user32.SendMessageTimeoutW.argtypes = [
    wintypes.HWND, wintypes.UINT, ctypes.c_size_t, ctypes.c_ssize_t,
    wintypes.UINT, wintypes.UINT, ctypes.POINTER(ctypes.c_size_t)]
user32.SendMessageTimeoutW.restype = ctypes.c_ssize_t
user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT,
                                ctypes.c_size_t, ctypes.c_ssize_t]
user32.EnumWindows.argtypes = [_ENUM, wintypes.LPARAM]
user32.EnumChildWindows.argtypes = [wintypes.HWND, _ENUM, wintypes.LPARAM]
user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR,
                                 ctypes.c_int]
user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR,
                                  ctypes.c_int]
user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
user32.GetWindowThreadProcessId.argtypes = [
    wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
user32.GetWindowThreadProcessId.restype = wintypes.DWORD
user32.IsWindowVisible.argtypes = [wintypes.HWND]
user32.MapVirtualKeyW.argtypes = [wintypes.UINT, wintypes.UINT]
user32.MapVirtualKeyW.restype = wintypes.UINT
user32.GetDlgItem.argtypes = [wintypes.HWND, ctypes.c_int]
user32.GetDlgItem.restype = wintypes.HWND
user32.GetDlgCtrlID.argtypes = [wintypes.HWND]
user32.AttachThreadInput.argtypes = [wintypes.DWORD, wintypes.DWORD,
                                     wintypes.BOOL]
user32.SetForegroundWindow.argtypes = [wintypes.HWND]
user32.GetForegroundWindow.restype = wintypes.HWND
user32.SetFocus.argtypes = [wintypes.HWND]
user32.IsIconic.argtypes = [wintypes.HWND]
user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
user32.SetFocus.restype = wintypes.HWND
kernel32.GetCurrentThreadId.restype = wintypes.DWORD
kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL,
                                 wintypes.DWORD]
kernel32.OpenProcess.restype = wintypes.HANDLE
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
kernel32.WaitForSingleObject.restype = wintypes.DWORD
kernel32.VirtualAllocEx.argtypes = [
    wintypes.HANDLE, ctypes.c_void_p, ctypes.c_size_t, wintypes.DWORD,
    wintypes.DWORD]
kernel32.VirtualAllocEx.restype = ctypes.c_void_p
kernel32.VirtualFreeEx.argtypes = [wintypes.HANDLE, ctypes.c_void_p,
                                   ctypes.c_size_t, wintypes.DWORD]
kernel32.ReadProcessMemory.argtypes = [
    wintypes.HANDLE, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t,
    ctypes.POINTER(ctypes.c_size_t)]
kernel32.WriteProcessMemory.argtypes = [
    wintypes.HANDLE, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t,
    ctypes.POINTER(ctypes.c_size_t)]


class _GuiThreadInfo(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("flags", wintypes.DWORD),
                ("hwndActive", wintypes.HWND), ("hwndFocus", wintypes.HWND),
                ("hwndCapture", wintypes.HWND),
                ("hwndMenuOwner", wintypes.HWND),
                ("hwndMoveSize", wintypes.HWND), ("hwndCaret", wintypes.HWND),
                ("rcCaret", wintypes.RECT)]


user32.GetGUIThreadInfo.argtypes = [wintypes.DWORD,
                                    ctypes.POINTER(_GuiThreadInfo)]


def elevated():
    return bool(shell32.IsUserAnAdmin())


def class_of(hwnd):
    buffer = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(hwnd, buffer, len(buffer))
    return buffer.value


def title_of(hwnd):
    buffer = ctypes.create_unicode_buffer(
        user32.GetWindowTextLengthW(hwnd) + 1)
    user32.GetWindowTextW(hwnd, buffer, len(buffer))
    return buffer.value


def process_of(hwnd):
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return pid.value


def control_id(hwnd):
    """The number a dialog knows this control by; zero when it has none."""
    return user32.GetDlgCtrlID(hwnd)


def thread_of(hwnd):
    return user32.GetWindowThreadProcessId(hwnd, None)


def top_windows():
    """Every visible top-level window."""
    return _collect(user32.EnumWindows)


def child_windows(hwnd):
    """Every visible window inside this one, at any depth."""
    return _collect(lambda each, extra: user32.EnumChildWindows(
        hwnd, each, extra))


def _collect(enumerate_into):
    found = []

    def each(hwnd, _extra):
        if user32.IsWindowVisible(hwnd):
            found.append(hwnd)
        return True

    enumerate_into(_ENUM(each), 0)
    return found


def answers(hwnd, within_ms):
    """Does the window's thread take a message in this time?

    A thread that is saving or building does not, and that is the only
    thing this is asked for.
    """
    reply = ctypes.c_size_t()
    return bool(user32.SendMessageTimeoutW(
        hwnd, WM_NULL, 0, 0, SMTO_ABORTIFHUNG, within_ms,
        ctypes.byref(reply)))


def set_text(hwnd, text):
    """Put text into a control of another process (SPEC D16).

    The system copies the string across for this one message, so no memory
    has to be allocated over there, and no input method sees it (SPEC 9.1
    F16).
    """
    buffer = ctypes.create_unicode_buffer(text)
    return bool(user32.SendMessageW(hwnd, WM_SETTEXT, 0,
                                    ctypes.addressof(buffer)))


def post_command(dialog, button):
    """Tell a dialog that the button with this id was pressed.

    Posted, not sent: the dialog that takes it may open another modal
    window, and a sent message would not return until that one closed.
    """
    return bool(user32.PostMessageW(
        dialog, WM_COMMAND, button, user32.GetDlgItem(dialog, button) or 0))


def close(hwnd):
    """Ask a window to close, as its close button would.

    Posted, not sent: a window that has something to ask first opens a
    modal one, and a sent message would not return until that was answered.
    """
    return bool(user32.PostMessageW(hwnd, WM_CLOSE, 0, 0))


def post_return(hwnd):
    """Tell a control that the Return key went down and up in it."""
    return post_key(hwnd, VK_RETURN)


def post_key(hwnd, key):
    """Tell a window that a key went down and up in it.

    Posted to the window itself, as a message: it is not keyboard input,
    so no input method reads it, it goes to no other window, whichever
    has the focus (SPEC D16), and the window is not made the foreground
    one (SPEC 9.1 F71). The second parameter is what the keyboard driver
    would have sent with the key: its scan code, and for the release the
    two bits that say it was down.
    """
    scan = user32.MapVirtualKeyW(key, 0) << 16
    down = bool(user32.PostMessageW(hwnd, WM_KEYDOWN, key, scan | 1))
    up = bool(user32.PostMessageW(hwnd, WM_KEYUP, key,
                                  scan | 1 | (0x3 << 30) - (1 << 32)))
    return down and up


def running(pid):
    """Is the process with this id still there?

    One that cannot be opened to be asked is taken to be gone: the helper
    is elevated, so what it cannot open is no longer a process.
    """
    handle = kernel32.OpenProcess(SYNCHRONIZE, False, pid)
    if not handle:
        return False
    try:
        return kernel32.WaitForSingleObject(handle, 0) == WAIT_TIMEOUT
    finally:
        kernel32.CloseHandle(handle)


def focus(hwnd):
    """Give a control the keyboard focus, as a click on it would, and
    leave the foreground where it is (SPEC 6.5).

    The focus is a thread's, so this thread joins the control's input queue
    for the length of the call. Says whether the control then held it.
    """
    with _joined(thread_of(hwnd)):
        user32.SetFocus(hwnd)
    return focused(hwnd)


def minimised(hwnd):
    return bool(user32.IsIconic(hwnd))


def restore_behind(hwnd):
    """Show a minimised window again as it was before it was minimised,
    maximised if it was that, and leave the foreground and the active
    window as they are (SPEC 9.1 F101)."""
    user32.ShowWindow(hwnd, SW_SHOWNOACTIVATE)


def minimise_behind(hwnd):
    """Minimise a window, and leave the foreground as it is. It keeps
    whether it comes back maximised (SPEC 9.1 F101)."""
    user32.ShowWindow(hwnd, SW_SHOWMINNOACTIVE)


def foreground():
    """The window in the foreground, and its process: (0, 0) for none."""
    hwnd = user32.GetForegroundWindow() or 0
    return hwnd, process_of(hwnd) if hwnd else 0


def give_foreground(hwnd):
    """Make a window the foreground one, from the window that is.

    Windows lets only the foreground's own input queue name the next
    foreground window, so this thread joins that queue for the call. Says
    whether the window then was the foreground.
    """
    with _joined(thread_of(user32.GetForegroundWindow())):
        user32.SetForegroundWindow(hwnd)
    return user32.GetForegroundWindow() == hwnd


@contextlib.contextmanager
def _joined(theirs):
    mine = kernel32.GetCurrentThreadId()
    user32.AttachThreadInput(mine, theirs, True)
    try:
        yield
    finally:
        user32.AttachThreadInput(mine, theirs, False)


def focused(hwnd):
    info = _GuiThreadInfo(cbSize=ctypes.sizeof(_GuiThreadInfo))
    user32.GetGUIThreadInfo(thread_of(hwnd), ctypes.byref(info))
    return info.hwndFocus == hwnd
