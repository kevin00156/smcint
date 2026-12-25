"""Which of the IDE's windows is which, and what a title says (SPEC 6.5).

A window is known by an identity inside it; a message box by its sentence,
whole. What is not known is not guessed at.
"""
import pytest

from smcint.ide import dialogs, texts, titles
from smcint.ide.dialogs import Item, Window
from tests import idewindows as shown


@pytest.mark.parametrize("title, project", [
    ("demofix - new_Controller_0 - Sysmac Studio (64bit)", "demofix"),
    ("smcint-helper-test - new_Controller_0 - Sysmac Studio (64bit)",
     "smcint-helper-test"),
    ("第16題 階梯圖 - new_Controller_0 - Sysmac Studio (64bit)",
     "第16題 階梯圖"),
    ("Line - A - Controller - Sysmac Studio", "Line - A"),
])
def test_a_title_names_the_project_in_front_of_the_device(title, project):
    assert titles.project_of(title) == project


@pytest.mark.parametrize("title", [
    "Sysmac Studio (64bit)", "Sysmac Studio", "", "Notepad",
    " - Sysmac Studio (64bit)", "new_Controller_0 - Sysmac Studio (64bit)",
    "匯入IEC 61131-10 XML"])
def test_a_title_without_a_project_is_the_start_page_or_no_ide(title):
    assert titles.project_of(title) is None


def test_a_project_is_not_the_one_whose_name_it_begins():
    assert titles.project_of("Line2 - C - Sysmac Studio (64bit)") != "Line"
    assert titles.project_of("Line - new - C - Sysmac Studio (64bit)") \
        != "Line"


@pytest.mark.parametrize("window, kind", [
    (shown.message(1, shown.REBUILD, shown.YES, shown.NO), dialogs.MESSAGE),
    (shown.progress(1), dialogs.PROGRESS),
    (shown.progress(1, bar="CircularProgressBar"), dialogs.PROGRESS),
    (shown.import_window(1), dialogs.IMPORT),
    (shown.compare_window(1), dialogs.COMPARE),
    (shown.compare_window(1, built=False), dialogs.COMPARE),
    (shown.file_dialog(1), dialogs.FILE),
    (shown.system_message(1, "找不到檔案。"), dialogs.UNKNOWN),
    (Window(1, "選項", "HwndWrapper[x]", "", (shown.button("確定"),)),
     dialogs.UNKNOWN),
    (Window(1), dialogs.UNKNOWN),
])
def test_a_window_is_known_by_what_it_holds(window, kind):
    assert dialogs.kind_of(window) == kind


@pytest.mark.parametrize("text, meaning", [
    (shown.REBUILD, texts.REBUILD_CONFIRMATION),
    (shown.SAVE_NOTICE, texts.SAVE_NOTICE),
    (shown.SAVE_NOTICE.replace("\r\n", "\n"), texts.SAVE_NOTICE),
    (shown.IMPORT_DONE, texts.IMPORT_DONE),
    (shown.REBUILD.replace("\n", "\r\n") + " \r\n",
     texts.REBUILD_CONFIRMATION),
])
def test_a_message_box_means_what_its_sentence_says(text, meaning):
    assert dialogs.meaning_of(shown.message(1, text, shown.YES)) == meaning


@pytest.mark.parametrize("text", [
    "", "專案將被儲存。", shown.SAVE_NOTICE + "\r\n所有變更將無法復原。",
    "X" + shown.REBUILD, shown.DELETE % "PRG_Demo",
    "控制器將被刪除。\r\n確定要繼續嗎？"])
def test_a_sentence_that_is_not_one_of_them_whole_is_only_a_message(text):
    assert dialogs.meaning_of(shown.message(1, text, shown.YES, shown.NO)) \
        == dialogs.MESSAGE


def test_a_sentence_outside_a_message_box_means_nothing():
    window = Window(1, "匯入", "HwndWrapper[x]", "", (
        Item(kind=dialogs.EDIT, value=shown.SAVE_NOTICE),))

    assert dialogs.meaning_of(window) == dialogs.UNKNOWN


def test_every_meaning_of_a_message_box_is_listed_as_one():
    meanings = {meaning for sentences in texts.SENTENCES.values()
                for meaning in sentences} | set(texts.TEMPLATES)

    assert dialogs.MESSAGES == meanings | {dialogs.MESSAGE}


def test_every_language_says_every_meaning_and_no_sentence_says_two():
    said = {}
    for language, sentences in texts.SENTENCES.items():
        assert set(sentences) == set(texts.SENTENCES["zh-TW"]), language
        for meaning, sentence in sentences.items():
            assert said.setdefault(texts.plain(sentence), meaning) == meaning


@pytest.mark.parametrize("text, meaning", [
    ("When you execute the Rebuild operation, all programs will be "
     "rebuilt.\r\nIt may take time to complete the operation. Do you wish "
     "to continue?", texts.REBUILD_CONFIRMATION),
])
def test_another_language_is_read_as_the_ide_writes_it(text, meaning):
    assert texts.meaning_of(text) == meaning


def test_a_message_box_says_its_sentence_and_offers_its_buttons_in_order():
    box = shown.message(1, shown.REBUILD, shown.YES, shown.NO, title="刪除")

    assert dialogs.shown(box) == {"title": "刪除", "text": shown.REBUILD,
                                  "buttons": [shown.YES, shown.NO]}
    assert [answer.name for answer in dialogs.answers(box)] \
        == [shown.YES, shown.NO]


def test_a_title_bar_s_button_is_not_one_of_a_window_s_answers():
    window = shown.import_window(1)

    assert "關閉" in dialogs.shown(window)["buttons"]
    assert "關閉" not in [answer.name for answer in dialogs.answers(window)]


def test_any_other_window_says_everything_that_has_a_name_or_a_value():
    window = Window(1, "選項", "HwndWrapper[x]", "", (
        Item(kind=50033, name="要套用變更嗎？"),
        Item(kind=dialogs.EDIT, value="要套用變更嗎？"),
        Item(kind=dialogs.EDIT, name="路徑", value="C:\\x"),
        shown.button("套用")))

    assert dialogs.shown(window) == {
        "title": "選項", "text": "要套用變更嗎？\n路徑\nC:\\x",
        "buttons": ["套用"]}


def test_the_compare_window_s_buttons_are_the_row_below_its_grid():
    buttons = dialogs.compare_buttons(shown.compare_window(1))

    assert [each.name for each in buttons] == list(shown.COMPARE_NAMES)
    assert buttons[dialogs.COMPARE_OVERWRITE_ALL].name == "覆寫所有差異"
    assert buttons[dialogs.COMPARE_CLOSE].name == "關閉(C)"


def test_a_compare_window_still_coming_up_has_no_buttons_yet():
    assert dialogs.compare_buttons(
        shown.compare_window(1, built=False)) is None


def test_a_compare_window_with_another_row_of_buttons_is_not_pressed():
    window = shown.compare_window(1)
    longer = Window(1, window.title, window.class_name, "",
                    window.items + (shown.button("說明"),))

    assert dialogs.compare_buttons(longer) is None


def test_plain_text_drops_only_what_means_nothing():
    assert texts.plain("a \r\nb\r\n") == "a\nb"
    assert texts.plain("a\n\n - b") == "a\n\n - b"
