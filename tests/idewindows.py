"""The IDE's windows as its helper is handed them, for the tests.

Each is built as Sysmac Studio 1.63 showed it: the same identities, the
same classes, the same order of buttons, the sentences word for word. A
button's `handle` is what a test's desktop is told was pressed.
"""
from smcint.ide.dialogs import BUTTON, EDIT, Item, Window

TEXT = 50020
REBUILD = ("當您執行重新編譯操作，所有程式將重新編譯。\n"
           "這可能需要一些時間來完成操作。你要繼續嗎？")
SAVE_NOTICE = "專案將被儲存。\r\n確定要繼續嗎？"
IMPORT_DONE = "IEC 61131-10 XML 匯入已完成。\r\n有關詳細訊息請參照輸出標籤頁。"
DELETE = "確定要刪除以下項嗎？ \n\n - %s"

YES, NO, OK = "是(Y)", "否(N)", "確定"
COMPARE_NAMES = ("返回(B)", "比較(O)", "再比較(R)", "覆寫所有差異",
                 "覆寫選取的數據", "關閉(C)", "列印(P)", "預覽 (V)")


def button(name, identity="", enabled=True, class_name="Button"):
    return Item(kind=BUTTON, class_name=class_name, identity=identity,
                name=name, enabled=enabled, handle=identity or name)


def message(hwnd, text, *answers, title="Sysmac Studio"):
    """A message box asking `text`, with these buttons."""
    return Window(hwnd, title, "HwndWrapper[SysmacStudio.exe;;x]",
                  "MessageBoxView",
                  (Item(kind=50033, class_name="ScrollViewer", name=text),
                   Item(kind=EDIT, class_name="TextBox", value=text))
                  + tuple(button(name) for name in answers),
                  element_class="Window")


def progress(hwnd, text="37%", bar="ProgressBar"):
    return Window(hwnd, "", "HwndWrapper[SysmacStudio.exe;;x]", "",
                  (Item(kind=50025, class_name=bar),
                   Item(kind=TEXT, class_name="TextBlock", name=text),
                   button("取消")), element_class="Window")


def import_window(hwnd, shows="C:\\Users\\somebody\\Documents",
                  execute=False):
    return Window(hwnd, "匯入IEC 61131-10 XML",
                  "HwndWrapper[SysmacStudio.exe;;x]", "",
                  (button("關閉", class_name=""),
                   Item(kind=EDIT, class_name="TextBox",
                        identity="FilePathArea_FilePath", value=shows),
                   button("", "FilePathArea_ShowSelectFileDialogButton"),
                   button("執行", "OkButton", enabled=execute),
                   button("取消", "CancelButton")), element_class="Window")


def file_dialog(hwnd):
    return Window(hwnd, "匯入IEC 61131-10 XML", "#32770", "",
                  (Item(class_name="Static", identity="1090",
                        name="檔案名稱(&N):"),
                   Item(class_name="ComboBoxEx32", identity="1148",
                        handle="file name box"),
                   Item(class_name="Button", identity="1", name="開啟(&O)"),
                   Item(class_name="Button", identity="2", name="取消")))


def system_message(hwnd, text):
    """What the file dialog says when it does not like its file."""
    return Window(hwnd, "匯入IEC 61131-10 XML", "#32770", "",
                  (Item(class_name="Static", identity="65535", name=text),
                   Item(class_name="Button", identity="2", name="確定")))


def compare_window(hwnd, built=True, overwritable=True):
    """The compare window; `built` once its buttons have come up."""
    rows = (button("", "toggleCurrent"), button("", "toggleTarget"),
            button("...", "compareButton"))
    below = tuple(button(name, enabled=overwritable or index != 3)
                  for index, name in enumerate(COMPARE_NAMES))
    return Window(hwnd, "匯入前比較", "HwndWrapper[SysmacStudio.exe;;x]", "",
                  (button("關閉", class_name=""),
                   Item(kind=50028, class_name="DataGrid",
                        identity="CompareResultDataGrid"))
                  + rows + (below if built else ()),
                  element_class="Window")
