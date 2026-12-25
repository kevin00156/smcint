"""Where a project is and which IDE has it open: every branch of SPEC D1.

No flag says "the IDE is open". A store project is open when it holds a
live lock, a project file when it cannot be written; and a file that can
be written is still refused while an IDE works on a copy named after it
(SPEC 9.1 F30).
"""
import ctypes
import os
import shutil
from ctypes import wintypes

import pytest

from smcint.reach import where
from smcint.reach.errors import NO_IDE, HelperFailed, NoIde, Refused
from smcint.reach.surroundings import held_against_writing
from smcint.reach.where import FILE, STORE, Ide
from smcint.store.errors import StoreError
from tests.fakeide import FakeIde, title, window
from tests.projects import DEMO
from tests.stores import DEMO_NAME, bare, lock, rewrite
from tests.worlds import world

LINE = "11111111-aaaa-0000-0000-000000000000"
TWIN = "11111111-bbbb-0000-0000-000000000000"


@pytest.fixture
def store(tmp_path):
    (tmp_path / "store").mkdir()
    return tmp_path / "store"


@pytest.fixture
def line(tmp_path):
    """A project file named Line; its index calls the project smcint-demo."""
    path = tmp_path / "Line.smc2"
    shutil.copyfile(DEMO, path)
    return str(path)


def test_a_store_project_is_found_by_its_name(store):
    path = bare(store, LINE, "Line")

    found = where.place(None, "Line", world(store))

    assert (found.kind, found.path, found.name) == (STORE, path, "Line")
    assert where.ide_on(found, world(store)) is None


def test_a_store_project_with_a_live_lock_is_open_in_that_process(store):
    lock(bare(store, LINE, "Line"), 4000)
    surroundings = world(store, ides=[4000])

    found = where.place(None, "Line", surroundings)

    assert where.ide_on(found, surroundings) == Ide(4000, "Line")


def test_a_lock_a_killed_ide_left_behind_does_not_open_the_project(store):
    lock(bare(store, LINE, "Line"), 4000)
    surroundings = world(store, ides=[])

    assert where.ide_on(where.place(None, "Line", surroundings),
                        surroundings) is None


def test_two_live_locks_on_one_project_are_refused_by_number(store):
    path = bare(store, LINE, "Line")
    lock(path, 4000)
    lock(path, 5000)
    surroundings = world(store, ides=[4000, 5000])

    with pytest.raises(NoIde, match="4000, 5000") as refused:
        where.ide_on(where.place(None, "Line", surroundings), surroundings)

    assert path in str(refused.value)


def test_a_store_name_that_fits_nothing_is_the_store_s_to_refuse(store):
    with pytest.raises(StoreError, match="no project"):
        where.place(None, "Line", world(store))


def test_a_store_project_whose_index_gives_no_name_is_refused(store):
    path = bare(store, LINE, "Line")
    rewrite(os.path.join(path, LINE + ".oem"), lambda data: data[:40])

    with pytest.raises(Refused, match="cannot be read") as refused:
        where.place(None, LINE[:8], world(store))

    assert path in str(refused.value)


def test_a_project_file_is_named_after_the_file(store, line):
    found = where.place(line, None, world(store))

    assert (found.kind, found.path, found.name) == (FILE, line, "Line")
    assert found.project().top.name == DEMO_NAME


def test_a_file_that_can_be_written_and_has_no_copy_open_is_closed(
        store, line):
    lock(bare(store, LINE, "Press"), 4000)
    surroundings = world(store, ides=[4000])

    assert where.ide_on(where.place(line, None, surroundings),
                        surroundings) is None


def test_a_folder_and_a_missing_file_are_refused_before_anything_is_asked(
        store, tmp_path):
    with pytest.raises(Refused, match="project file"):
        where.place(str(tmp_path), None, world(store))
    with pytest.raises(Refused, match="does not exist"):
        where.place(str(tmp_path / "none.smc2"), None, world(store))


@pytest.mark.parametrize("copy", ["Line", "line", "Line_1", "Line_27"])
def test_an_open_store_copy_named_after_the_file_refuses_the_file(
        store, line, copy):
    lock(bare(store, LINE, copy), 4000)
    surroundings = world(store, ides=[4000])

    with pytest.raises(Refused) as refused:
        where.ide_on(where.place(line, None, surroundings), surroundings)

    assert "--store %s" % copy in str(refused.value)
    assert refused.value.failure == "failed"


@pytest.mark.parametrize("other", ["Line_", "Line_x", "Line2", "Line_1_a",
                                   "MyLine"])
def test_a_store_project_of_another_name_is_no_copy_of_the_file(
        store, line, other):
    lock(bare(store, LINE, other), 4000)
    surroundings = world(store, ides=[4000])

    assert where.ide_on(where.place(line, None, surroundings),
                        surroundings) is None


def test_a_copy_no_ide_has_open_does_not_stand_in_the_way(store, line):
    lock(bare(store, LINE, "Line"), 4000)
    bare(store, TWIN, "Line_1")
    surroundings = world(store, ides=[])

    assert where.ide_on(where.place(line, None, surroundings),
                        surroundings) is None


def test_a_file_held_against_writing_is_open_in_the_ide_that_shows_it(
        store, line):
    ide = FakeIde("Line", pid=6000)
    ide.windows.append(window("Press", 7000))
    surroundings = world(store, ask=ide, held=[line])

    found = where.ide_on(where.place(line, None, surroundings), surroundings)

    assert found == Ide(6000, "Line")
    assert ide.asked == [("find", {})]


def test_a_window_showing_the_name_the_file_s_index_has_counts_too(
        store, line):
    ide = FakeIde(DEMO_NAME, pid=6000)
    surroundings = world(store, ask=ide, held=[line])

    assert where.ide_on(where.place(line, None, surroundings),
                        surroundings) == Ide(6000, DEMO_NAME)


def test_an_ide_working_in_the_store_is_not_the_one_holding_the_file(
        store, line):
    lock(bare(store, LINE, "Line"), 6000)
    ide = FakeIde("Line", pid=6000)
    ide.windows.append(window("Line", 7000))
    surroundings = world(store, ask=ide, ides=[6000], held=[line])

    assert where.ide_on(where.place(line, None, surroundings),
                        surroundings) == Ide(7000, "Line")


def test_a_held_file_no_ide_shows_is_refused_with_the_windows_seen(
        store, line):
    ide = FakeIde("Press", pid=6000)
    surroundings = world(store, ask=ide, held=[line])

    with pytest.raises(NoIde) as refused:
        where.ide_on(where.place(line, None, surroundings), surroundings)

    assert refused.value.failure == NO_IDE
    assert "0 IDE windows" in str(refused.value)
    assert repr(title("Press")) in str(refused.value)
    assert line in str(refused.value)


def test_a_held_file_two_ides_show_is_refused_with_both(store, line):
    ide = FakeIde("Line", pid=6000)
    ide.windows.append(window("Line", 7000))
    surroundings = world(store, ask=ide, held=[line])

    with pytest.raises(NoIde) as refused:
        where.ide_on(where.place(line, None, surroundings), surroundings)

    assert "2 IDE windows" in str(refused.value)
    assert "process 6000" in str(refused.value)
    assert "process 7000" in str(refused.value)


def test_a_helper_that_cannot_look_for_windows_says_why(store, line):
    ide = FakeIde("Line")
    ide.fail("find", "not_elevated", "the helper is not elevated")
    surroundings = world(store, ask=ide, held=[line])

    with pytest.raises(HelperFailed, match="not elevated") as refused:
        where.ide_on(where.place(line, None, surroundings), surroundings)

    assert refused.value.failure == NO_IDE


def test_a_file_nobody_holds_can_be_written(line):
    before = os.stat(line).st_mtime_ns

    assert held_against_writing(line) is False
    assert os.stat(line).st_mtime_ns == before


@pytest.mark.skipif(os.name != "nt", reason="a Windows way to hold a file")
def test_a_file_opened_without_sharing_writes_is_held(line):
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateFileW.restype = wintypes.HANDLE
    kernel32.CreateFileW.argtypes = [
        wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
        wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    generic_read, share_read, open_existing = 0x80000000, 1, 3
    handle = kernel32.CreateFileW(line, generic_read, share_read, None,
                                  open_existing, 0, None)
    try:
        assert held_against_writing(line) is True
        with open(line, "rb") as readable:
            assert readable.read(2) == b"PK"
    finally:
        kernel32.CloseHandle(handle)
    assert held_against_writing(line) is False


@pytest.mark.skipif(os.name != "nt", reason="a Windows file attribute")
def test_a_read_only_file_is_nobody_s_open_project(line):
    os.chmod(line, 0o444)
    try:
        assert held_against_writing(line) is False
    finally:
        os.chmod(line, 0o666)
