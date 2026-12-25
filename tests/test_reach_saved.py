"""Asking the open IDE, and reading what it has just saved (SPEC D18, 6.5).

The helper is told which window by project and process every time, what it
answers on the way is kept for the record, and a save counts only once the
disk has stopped moving.
"""
import os

import pytest

from smcint.reach import saved, where
from smcint.reach.errors import FAILED, NO_IDE, TIMED_OUT, HelperFailed, \
    TimedOut
from smcint.reach.helper import Helper
from smcint.reach.where import Ide, Place
from tests import stores
from tests.fakeide import FakeIde, title
from tests.stores import DEMO_NAME
from tests.worlds import Clock, world

EMPTY_XML = (b'<Project xmlns="www.iec.ch/public/TC65SC65BWG7TF10"><Types>'
             b'<GlobalNamespace /></Types><Instances><Configuration>'
             b'<Resource /></Configuration></Instances></Project>')

@pytest.fixture
def entry(tmp_path):
    return stores.unpacked(tmp_path / "store")


def looks(*seen):
    """A `look` that sees these, one a call, and the last for ever."""
    left = list(seen)
    return lambda: left.pop(0) if len(left) > 1 else left[0]


def test_every_operation_names_the_window_by_project_and_process():
    ide = FakeIde("Line", pid=6000)
    helper = Helper(ide, Ide(6000, "Line"))

    helper.do("save")
    helper.do("delete_units", labels=["FB_A"])

    assert ide.asked == [
        ("save", {"project": "Line", "pid": 6000}),
        ("delete_units", {"project": "Line", "pid": 6000,
                          "labels": ["FB_A"]})]


def test_a_bound_is_given_to_the_helper_and_to_the_wait_for_it():
    bounds = []
    ide = FakeIde("Line")

    def ask(operation, arguments, timeout):
        bounds.append((arguments.get("timeout"), timeout))
        return ide(operation, arguments, timeout)

    Helper(ask, Ide(4000, "Line"), timeout=7.5).do("save")
    Helper(ask, Ide(4000, "Line")).do("save")

    assert bounds == [(7.5, 7.5), (None, None)]


def test_the_record_gets_the_window_and_what_was_answered_in_it():
    ide = FakeIde("Line")
    helper = Helper(ide, Ide(4000, "Line"))
    assert helper.ide == {"project": "Line", "pid": 4000}

    helper.do("delete_units", labels=["FB_A"])

    assert helper.ide == {"pid": 4000, "title": title("Line"),
                          "project": "Line"}
    assert helper.notes == [
        {"operation": "delete_units", "meaning": "delete_question",
         "title": "Sysmac Studio", "text": "Delete the following?\nFB_A",
         "answer": "Yes"}]


@pytest.mark.skipif(os.name != "nt",
                    reason="an import hands the helper a Windows path")
def test_a_window_that_only_passed_is_not_a_note_and_a_remark_is(tmp_path):
    ide = FakeIde("Line")
    ide.built["complete"] = False
    helper = Helper(ide, Ide(4000, "Line"))
    xml = tmp_path / "import.xml"
    xml.write_bytes(EMPTY_XML)

    helper.do("import_xml", path=str(xml))
    helper.do("rebuild")

    assert [(note["operation"], note["meaning"], note["answer"])
            for note in helper.notes] \
        == [("import_xml", "import_done", "OK"),
            ("rebuild", "rebuild_confirmation", "Yes"),
            ("rebuild", None, None)]
    assert "fewer rows" in helper.notes[2]["text"]


@pytest.mark.parametrize("said, failure", [
    ("timeout", TIMED_OUT), ("no_window", NO_IDE), ("not_elevated", NO_IDE),
    ("dialog", FAILED), ("failed", FAILED), ("request", FAILED)])
def test_a_refusal_of_the_helper_keeps_its_reason_and_its_kind(
        said, failure):
    shown = {"title": "Options", "text": "Apply?", "buttons": ["OK"]}
    ide = FakeIde("Line")
    ide.fail("save", said, "the IDE shows a window", dialog=shown,
             data={"deleted": ["FB_A"]})
    helper = Helper(ide, Ide(4000, "Line"))

    with pytest.raises(HelperFailed) as refused:
        helper.do("save")

    assert str(refused.value) \
        == "save in the IDE failed: the IDE shows a window"
    assert refused.value.failure == failure
    assert refused.value.data == {"dialog": shown}
    assert refused.value.done == {"deleted": ["FB_A"]}
    assert helper.ide["title"] == title("Line")


def test_a_request_the_helper_would_refuse_fails_in_the_fake_too():
    helper = Helper(FakeIde("Line"), Ide(4000, "Line"))

    with pytest.raises(HelperFailed, match="labels"):
        helper.do("delete_units", labels=[])


def test_the_disk_has_settled_after_three_looks_alike():
    clock = Clock()

    saved.settle(looks(1, 2, 2, 3, 3, 3), world("none", clock=clock), 60)

    assert clock.slept == [saved.EVERY_S] * 5


def test_a_disk_that_never_moved_takes_three_looks_and_no_more():
    clock = Clock()

    saved.settle(looks(7), world("none", clock=clock), 60)

    assert clock.slept == [saved.EVERY_S] * 2


def test_a_project_that_cannot_be_looked_at_is_still_moving():
    clock = Clock()

    saved.settle(looks(None, None, None, None, 5),
                 world("none", clock=clock), 60)

    assert len(clock.slept) == 6


def test_a_disk_that_keeps_moving_ends_the_wait_as_a_timeout():
    moving = iter(range(10 ** 6))

    with pytest.raises(TimedOut, match="still changing 4 s") as stopped:
        saved.settle(lambda: next(moving), world("none"), 4)

    assert stopped.value.failure == TIMED_OUT


def test_the_stamp_of_a_store_project_is_its_newest_file(entry):
    place = Place(where.STORE, entry, DEMO_NAME)
    before = saved.stamp(place)
    path = os.path.join(entry, "StorageData", "SysmacStudio.stsdb4")

    os.utime(path, ns=(before + 10 ** 9, before + 10 ** 9))

    assert saved.stamp(place) == before + 10 ** 9


def test_the_stamp_of_a_project_file_is_the_file_s(tmp_path):
    path = tmp_path / "Line.smc2"
    path.write_bytes(b"PK")
    place = Place(where.FILE, str(path), "Line")

    assert saved.stamp(place) == os.stat(path).st_mtime_ns
    path.unlink()
    assert saved.stamp(place) is None


def test_fresh_saves_first_and_reads_what_the_save_wrote(entry):
    ide = FakeIde(DEMO_NAME, entry)
    ide.unsaved.append(lambda: stores.rewrite(
        os.path.join(entry, stores.DEMO_ID + ".oem"),
        lambda data: data.replace(b'name="smcint-demo"', b'name="Later"')))
    place = Place(where.STORE, entry, DEMO_NAME)
    assert place.project().top.name == DEMO_NAME

    project = saved.fresh(place, Helper(ide, Ide(4000, DEMO_NAME)),
                          world("none"))

    assert ide.operations == ["save"]
    assert project.top.name == "Later"


def test_a_save_the_ide_refuses_reads_nothing(entry):
    ide = FakeIde(DEMO_NAME, entry)
    ide.fail("save", "dialog", "an options window is up")
    clock = Clock()

    with pytest.raises(HelperFailed):
        saved.fresh(Place(where.STORE, entry, DEMO_NAME),
                    Helper(ide, Ide(4000, DEMO_NAME)),
                    world("none", clock=clock))

    assert clock.slept == []
