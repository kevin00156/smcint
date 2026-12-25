"""When a build is over, and what its view says (SPEC 6.5).

The readings are the build view's own content as the IDE showed it: empty
while it builds, and with the one error a seeded line caused.
"""
import pytest

from smcint.ide import build
from smcint.ide.errors import IdeError

DESCRIPTION = ("未定義的標識符'FC_Clamp'。\r\n要將其用作變數，請右鍵單擊，"
               "然後從內容選單中選取[在變數表中註冊]。")
EMPTY = {"counts": (("0", "錯誤"), ("0", "警告")), "rows": ()}
ONE_ERROR = {"counts": (("1", "錯誤"), ("0", "警告")),
             "rows": (("1", DESCRIPTION, "FB_Motor {Demo\\Drive}",
                       "line 5, column 15"),)}


def fed(settled, *readings):
    """Feed (time, progress showing, reading) in turn; the answers."""
    return [settled.take(now, progress, reading)
            for now, progress, reading in readings]


def test_a_view_that_stays_the_same_ends_the_build_at_the_third_reading():
    settled = build.Settled(started=100)

    assert fed(settled, (121, False, EMPTY), (124, False, EMPTY),
               (127, False, EMPTY), (130, False, EMPTY)) \
        == [False, False, False, True]


def test_nothing_ends_a_build_before_twenty_seconds():
    settled = build.Settled(started=100)

    early = fed(settled, *[(100 + second, False, EMPTY)
                           for second in range(0, 20, 3)])
    late = fed(settled, (120, False, EMPTY), (123, False, EMPTY),
               (126, False, EMPTY))

    assert early == [False] * 7
    assert late == [False, False, True]


def test_a_reading_taken_under_a_progress_window_does_not_count():
    settled = build.Settled(started=0)

    assert fed(settled, (30, True, EMPTY), (33, True, EMPTY),
               (36, True, EMPTY), (39, True, EMPTY), (42, False, EMPTY),
               (45, False, EMPTY), (48, False, EMPTY)) \
        == [False, False, False, False, False, False, True]


def test_a_progress_window_coming_back_starts_the_count_again():
    settled = build.Settled(started=0)

    assert fed(settled, (30, False, EMPTY), (33, False, EMPTY),
               (36, False, EMPTY), (39, True, EMPTY), (42, False, EMPTY),
               (45, False, EMPTY), (48, False, EMPTY)) \
        == [False, False, False, False, False, False, True]


def test_the_new_result_landing_starts_the_count_again():
    settled = build.Settled(started=0)

    assert fed(settled, (30, False, EMPTY), (33, False, EMPTY),
               (36, False, ONE_ERROR), (39, False, ONE_ERROR),
               (42, False, ONE_ERROR), (45, False, ONE_ERROR)) \
        == [False, False, False, False, False, True]


def test_a_view_that_cannot_be_read_never_counts():
    settled = build.Settled(started=0)

    assert fed(settled, *[(30 + 3 * turn, False, None)
                          for turn in range(8)]) == [False] * 8
    assert fed(settled, (60, False, EMPTY), (63, False, None),
               (66, False, EMPTY), (69, False, EMPTY), (72, False, EMPTY),
               (75, False, EMPTY)) \
        == [False, False, False, False, False, True]


def test_an_empty_view_is_a_build_with_nothing_to_say():
    assert build.parse(EMPTY) == {"errors": 0, "warnings": 0, "rows": [],
                                  "complete": True}


def test_a_row_is_what_it_says_in_which_program_and_where():
    assert build.parse(ONE_ERROR) == {
        "errors": 1, "warnings": 0, "complete": True,
        "rows": [{"description": DESCRIPTION,
                  "program": "FB_Motor {Demo\\Drive}",
                  "location": "line 5, column 15", "line": 5,
                  "column": 15, "rung": None}]}


def test_a_row_of_a_ladder_section_of_more_rungs_names_its_rung():
    """As Sysmac Studio 1.68 showed it in Chinese (SPEC 9.1 F112)."""
    reading = dict(ONE_ERROR, rows=(
        ("1", "無法將DINT轉換為BOOL。", "Program0 Section0",
         "階梯圖:行 1, ST:line 3, column 17"),))

    assert build.parse(reading)["rows"] == [{
        "description": "無法將DINT轉換為BOOL。", "program": "Program0 Section0",
        "location": "階梯圖:行 1, ST:line 3, column 17", "line": 3,
        "column": 17, "rung": 1}]


def test_only_the_number_of_the_rung_is_read_and_not_its_words():
    reading = dict(ONE_ERROR, rows=(
        ("1", "text", "Program0 Section0", "Ladder:Rung 12, ST:line 3, "
         "column 17"),))

    row, = build.parse(reading)["rows"]

    assert (row["rung"], row["line"], row["column"]) == (12, 3, 17)


def test_the_counts_are_read_by_place_and_not_by_their_label():
    reading = {"counts": (("2", "Errors"), ("7", "Warnings")), "rows": ()}

    parsed = build.parse(reading)

    assert (parsed["errors"], parsed["warnings"]) == (2, 7)


def test_a_place_that_is_not_a_line_and_column_is_kept_as_text():
    reading = {"counts": (("0",), ("1",)),
               "rows": (("1", "unused variable", "PRG_Demo", "變數表"),)}

    assert build.parse(reading)["rows"] == [{
        "description": "unused variable", "program": "PRG_Demo",
        "location": "變數表", "line": None, "column": None, "rung": None}]


def test_fewer_rows_than_the_view_counts_is_said():
    reading = dict(ONE_ERROR, counts=(("40", "錯誤"), ("2", "警告")))

    assert not build.parse(reading)["complete"]


@pytest.mark.parametrize("counts", [
    (), (("1", "錯誤"),), (("", "錯誤"), ("0", "警告")),
    (("x", "錯誤"), ("0", "警告")), ((), ("0", "警告")),
    (("1",), ("0",), ("3",))])
def test_counts_that_are_not_two_numbers_are_refused(counts):
    with pytest.raises(IdeError):
        build.parse({"counts": counts, "rows": ()})


@pytest.mark.parametrize("cells", [
    (), ("1", "text", "program"),
    ("1", "text", "program", "line 1, column 1", "more")])
def test_a_row_of_another_shape_is_refused(cells):
    with pytest.raises(IdeError):
        build.parse(dict(EMPTY, rows=(cells,)))
