"""The helper making a project on an IDE's start page (SPEC 6.5).

The window worked on is the one that was not there before. The form is
filled in with its lists shut, and Create is pressed only once the form,
read again, says what was asked for: a project made for another
controller than the one meant is a project somebody then has to find and
delete.
"""
import pytest

from smcint.ide import operations
from smcint.ide.dialogs import Main
from smcint.ide.errors import IdeError, TimedOut, UnexpectedDialog
from tests import idewindows as shown
from tests.fakedesk import CREATE, FakeDesk

START_PAGE = "Sysmac Studio (64bit)"
MADE = "Press - new_Controller_0 - Sysmac Studio (64bit)"
ASKED = {"name": "Press", "model": "NX1P2", "detail": "1040DT",
         "version": "1.40"}


def started(desk, loads_for=3, windows=1):
    """Have the desk's IDE come up on its start page when it is started,
    and show the project a moment after Create is pressed."""
    new = [Main(200 + index, 5000 + index, START_PAGE)
           for index in range(windows)]

    def start():
        for main in new:
            desk.mains.append(main)
            desk.titles[main.hwnd] = START_PAGE
            desk.alive.add(main.pid)

    desk.on("start", start)
    desk.on(CREATE, lambda: desk.at(desk.clock + loads_for, lambda: (
        desk.titles.update({200: MADE}))))
    return new[0]


def made(desk, **asked):
    record = operations.Record()
    operations.new_project(desk, dict(ASKED, **asked), record)
    return record


def refused(desk, kind=IdeError, **asked):
    record = operations.Record()
    with pytest.raises(kind) as caught:
        operations.new_project(desk, dict(ASKED, **asked), record)
    return str(caught.value), record


def test_the_form_is_filled_in_shut_and_create_pressed_once_it_reads_back():
    desk = FakeDesk()
    started(desk)

    record = made(desk)

    assert desk.done == [
        ("start", None), ("show_new_project", 200),
        ("first_of", "kind"), ("first_of", "category"),
        ("type_into", "model", "NX1P2"), ("type_into", "detail", "1040DT"),
        ("type_into", "version", "1.40"),
        ("write", "Press"), ("leave_for", "version"), ("press", CREATE)]
    assert record.data == {
        "pid": 5000, "created": True,
        "typed": {"model": 1, "detail": 1, "version": 1},
        "form": {"name": "Press", "model": ["NX1P2"], "detail": ["1040DT"],
                 "version": ["1.40"]}}
    assert record.ide == {"pid": 5000, "title": MADE, "project": "Press"}


def test_the_window_somebody_else_has_open_is_not_touched():
    desk = FakeDesk()
    started(desk)

    made(desk)

    assert all(what != 100 for _verb, *rest in desk.done for what in rest)


def test_a_list_that_took_nothing_is_typed_into_again():
    desk = FakeDesk()
    started(desk)
    desk.deaf = 1

    record = made(desk)

    assert record.data["typed"] == {"model": 2, "detail": 1, "version": 1}
    assert desk.pressed == [CREATE]


def test_the_kind_and_the_category_are_set_with_every_typing_of_the_model():
    """Neither says anything that can be told apart, so the keys the
    model's list did not take are sent to them again as well."""
    desk = FakeDesk()
    started(desk)
    desk.deaf = 1

    made(desk)

    assert desk.done[2:8] == [
        ("first_of", "kind"), ("first_of", "category"),
        ("type_into", "model", "NX1P2"),
        ("first_of", "kind"), ("first_of", "category"),
        ("type_into", "model", "NX1P2")]


def test_a_form_that_changed_while_it_was_named_is_not_sent():
    """Create is pressed on what the form says once all of it is set,
    not on what each list said when it was set."""
    desk = FakeDesk()
    started(desk)
    desk.on("write", lambda: desk.form.update(model="NJ501"))

    error, record = refused(desk)

    assert "did not come to say what was asked for, so Create was not " \
        "pressed" in error
    assert desk.pressed == [] and record.data["created"] is False
    assert record.data["form"]["model"] == ["NJ501"]


def test_a_model_the_list_does_not_have_makes_no_project():
    desk = FakeDesk()
    started(desk)

    error, record = refused(desk, model="NX9")

    assert "the list for the model of a new project was typed 'NX9' into " \
        "and shows 'NJ501'" in error
    assert desk.pressed == [] and record.data["created"] is False
    assert record.data["pid"] == 5000


def test_a_detail_that_another_begins_with_is_taken_only_when_it_is_first():
    """`1040DT1` begins with `1040DT`, which the list has before it; a
    detail the list has only a longer one of is not taken for it."""
    desk = FakeDesk()
    started(desk)

    assert made(desk).data["form"]["detail"] == ["1040DT"]

    desk = FakeDesk()
    started(desk)
    error, _record = refused(desk, detail="9024")

    assert "typed '9024' into and shows '9024DT'" in error
    assert desk.pressed == []


def test_a_version_the_model_does_not_have_makes_no_project():
    desk = FakeDesk()
    started(desk)

    error, _record = refused(desk, version="1.21")

    assert "the list for the version" in error and desk.pressed == []


def test_a_name_the_box_did_not_take_makes_no_project():
    desk = FakeDesk()
    started(desk)
    desk.takes_name = False

    error, _record = refused(desk)

    assert "was written 'Press' into and says '新增專案'" in error
    assert desk.pressed == []


def test_two_windows_that_came_up_are_neither_worked_on():
    desk = FakeDesk()
    started(desk, windows=2)

    error, record = refused(desk)

    assert "2 IDE windows came up that were not there before" in error
    assert desk.done == [("start", None)]
    assert record.data == {"pid": 5000, "created": False}


def test_a_question_of_the_ide_that_was_started_is_left_up():
    desk = FakeDesk()
    started(desk)
    box = shown.message(40, "授權即將到期。", shown.OK)
    start = desk._on["start"]
    desk.on("start", lambda: (start(), desk.show(box)))

    refused(desk, kind=UnexpectedDialog)

    assert desk.pressed == [] and desk.done == [("start", None)]


def test_a_start_page_without_the_new_project_view_makes_no_project():
    desk = FakeDesk()
    started(desk)
    desk.has_new_project = False

    error, _record = refused(desk)

    assert "New Project" in error and desk.pressed == []


def test_an_ide_that_never_shows_the_project_is_said_to_have_been_told():
    desk = FakeDesk()
    started(desk)
    desk.on(CREATE, lambda: None)

    error, record = refused(desk, kind=TimedOut, timeout=20)

    assert "the IDE did not show the project" in error
    assert record.data["created"] is True


def test_no_window_within_the_bound_is_a_time_out():
    desk = FakeDesk()

    error, record = refused(desk, kind=TimedOut, timeout=20)

    assert "no IDE window came to show its start page within 20 s" in error
    assert record.data == {"pid": 5000, "created": False}
