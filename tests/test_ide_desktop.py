"""Which of the windows of the IDE's process the operations are shown."""
from smcint.ide import desktop
from smcint.ide.dialogs import Main, Window

MAIN, DIALOG, INPUT_METHOD, MENU, ELSEWHERE = 1, 2, 3, 4, 5
CLASSES = {MAIN: "HwndWrapper[x]", DIALOG: "HwndWrapper[x]",
           INPUT_METHOD: "CiceroUIWndFrame", MENU: "HwndWrapper[x]",
           ELSEWHERE: "HwndWrapper[x]"}


def test_the_input_method_s_frame_in_the_ide_s_process_is_not_its_window(
        monkeypatch):
    monkeypatch.setattr(desktop.win32, "top_windows", lambda: list(CLASSES))
    monkeypatch.setattr(desktop.win32, "process_of",
                        lambda hwnd: 8 if hwnd == ELSEWHERE else 7)
    monkeypatch.setattr(desktop.win32, "class_of", CLASSES.get)
    monkeypatch.setattr(desktop, "_window", lambda hwnd: Window(
        hwnd, element_class="Popup" if hwnd == MENU else "Window"))

    shown = desktop.Desktop().windows(Main(MAIN, 7, "p - Sysmac Studio"))

    assert [window.hwnd for window in shown] == [DIALOG]
