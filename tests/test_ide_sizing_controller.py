"""The IDE's question whether to import motor sizing tool results made
for another controller than the project's (SPEC 6.5, 9.1 F105).

The file's schema takes a controller's detail of four characters, so the
file of a project for an NX1P2-1040DT names an NX1P2-1040, and the IDE
asks. That one difference is answered Yes; any other is one nobody meant,
and is answered No.
"""
import pytest

from smcint.ide import texts
from tests import idewindows as shown
from tests.fakedesk import SIZING, FakeDesk
from tests.test_ide_operations import SIZING_ASKS, SIZING_DONE, meanings, \
    refused, run

QUESTION = ("目前控制器與電機選型工具結果檔案中的控制器不同。\n"
            "目前控制器:%s 版本%s\n"
            "電機選型工具結果檔案中的控制器:%s 版本%s\n\n"
            "確定要繼續匯入嗎？")
CUT_SHORT = QUESTION % ("NX1P2-1040DT", "1.40", "NX1P2-1040", "1.40")


@pytest.fixture
def xml(tmp_path):
    path = tmp_path / "sizing.xml"
    path.write_bytes(b"<Data />")
    return str(path)


def asking(desk, question):
    """The IDE's sizing tool import, which asks `question` once it has
    the file: Yes goes on to the end, No ends it there."""
    yes = iter([
        lambda: (desk.hide(40), desk.show(shown.file_dialog(41))),
        lambda: (desk.hide(43), desk.show(
            shown.message(42, SIZING_DONE, shown.OK)))])
    desk.on(SIZING, lambda: desk.show(
        shown.message(40, SIZING_ASKS, shown.YES, shown.NO)))
    desk.on(shown.YES, lambda: next(yes)())
    desk.on("file", lambda: (desk.hide(41), desk.show(
        shown.message(43, question, shown.YES, shown.NO))))
    desk.on(shown.NO, lambda: desk.hide(43))
    desk.on(shown.OK, lambda: desk.hide(42))


def test_a_detail_cut_to_four_characters_is_the_same_controller(xml):
    desk = FakeDesk()
    asking(desk, CUT_SHORT)

    record = run(desk, "import_sizing", path=xml)

    assert desk.pressed == [SIZING, shown.YES, shown.YES, shown.OK]
    assert meanings(record) == ["sizing_confirmation", "file_dialog",
                                "sizing_other_controller", "sizing_done"]
    assert record.data["skipped"] is False


@pytest.mark.parametrize("ours, theirs", [
    (("NX1P2-1040DT", "1.40"), ("NJ501-1500", "1.40")),
    (("NX1P2-1040DT", "1.40"), ("NX1P2-1040", "1.21")),
    (("NX1P2-1040DT", "1.40"), ("NX1P2-104", "1.40")),
    (("NX1P2-1040DT", "1.40"), ("NX1P2-9024", "1.40")),
    (("NX701-1600", "1.36"), ("NX701-1700", "1.36")),
])
def test_any_other_controller_is_answered_no_and_fails(xml, ours, theirs):
    desk = FakeDesk()
    asking(desk, QUESTION % (ours + theirs))

    error, record = refused(desk, "import_sizing", path=xml)

    assert desk.pressed == [SIZING, shown.YES, shown.NO]
    assert "another controller than the project's" in str(error)
    assert theirs[0] in str(error)
    assert meanings(record)[-1] == "sizing_other_controller"


def test_the_question_left_up_is_answered_no_and_the_import_begun_anew(xml):
    desk = FakeDesk()
    asking(desk, CUT_SHORT)
    desk.show(shown.message(43, CUT_SHORT, shown.YES, shown.NO))

    record = run(desk, "import_sizing", path=xml)

    assert desk.pressed == [shown.NO, SIZING, shown.YES, shown.YES,
                            shown.OK]
    assert record.data["resumed"] is False
    assert meanings(record)[0] == "sizing_other_controller"


def test_the_question_is_told_in_every_language_the_ide_has_it_in():
    said = ("NX1P2-1040DT", "1.40", "NX1P2-1040", "1.40")
    templates = texts.TEMPLATES[texts.SIZING_OTHER_CONTROLLER]

    assert len(templates) == 11
    for template in templates:
        asked = template.format(*said)
        assert texts.meaning_of(asked) == texts.SIZING_OTHER_CONTROLLER
        assert texts.filled(asked) == (texts.SIZING_OTHER_CONTROLLER, said)
        assert texts.meaning_of(asked.replace("\n", "\r\n")) \
            == texts.SIZING_OTHER_CONTROLLER


def test_a_message_that_says_more_than_the_question_is_not_it():
    assert texts.filled(CUT_SHORT + "\n還有一句。") is None
    assert texts.meaning_of("確定要繼續匯入嗎？") is None


def test_a_sentence_without_places_is_still_told_as_before():
    assert texts.meaning_of(SIZING_DONE) == texts.SIZING_DONE
    assert texts.filled(SIZING_DONE) is None
