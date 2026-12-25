"""The IDE's store: its projects, the one a name means, and who has it open
(SPEC 6.3, D1).

Two projects can share a name, and a killed IDE leaves its lock behind
(SPEC 9.1 F29), so neither the name nor the lock file is believed alone.
"""
import os
import subprocess
import sys

import pytest

from smcint.store import process
from smcint.store.entries import entries, held, resolve
from smcint.store.errors import StoreError
from tests import stores
from tests.stores import DEMO_ID, DEMO_NAME, bare, lock, running

LINE = "11111111-aaaa-0000-0000-000000000000"
TWIN = "11111111-bbbb-0000-0000-000000000000"
OTHER = "22222222-0000-0000-0000-000000000000"

windows_only = pytest.mark.skipif(
    os.name != "nt", reason="asks Windows about a process")


def listed(found):
    return [(entry.name, entry.id, entry.pids) for entry in found]


def test_every_project_is_listed_by_name_with_its_id(tmp_path):
    bare(tmp_path, OTHER, "Press")
    bare(tmp_path, LINE, "Line")

    found = entries(str(tmp_path), running())

    assert listed(found) == [("Line", LINE, ()), ("Press", OTHER, ())]
    assert found[0].path == str(tmp_path / LINE)
    assert found[0].saved == os.path.getmtime(
        tmp_path / LINE / (LINE + ".oem"))


def test_the_name_is_the_one_the_index_gives_a_whole_project(tmp_path):
    stores.unpacked(tmp_path)

    assert listed(entries(str(tmp_path), running())) \
        == [(DEMO_NAME, DEMO_ID, ())]


def test_a_folder_without_its_index_is_not_a_project(tmp_path):
    bare(tmp_path, LINE, "Line")
    (tmp_path / "scratch").mkdir()
    (tmp_path / "Histories.xml").write_text("<x />")
    os.rename(tmp_path / LINE / (LINE + ".oem"),
              tmp_path / LINE / (OTHER + ".oem"))

    assert entries(str(tmp_path), running()) == []


def test_a_store_that_is_not_there_holds_no_project(tmp_path):
    assert entries(str(tmp_path / "none"), running()) == []
    assert held(str(tmp_path / "none"), running()) == []


def test_an_index_that_cannot_be_read_leaves_the_project_without_a_name(
        tmp_path):
    path = bare(tmp_path, LINE, "Line")
    stores.rewrite(os.path.join(path, LINE + ".oem"), lambda data: data[:40])

    assert listed(entries(str(tmp_path), running())) == [(None, LINE, ())]


def test_a_lock_counts_only_while_its_process_is_a_running_ide(tmp_path):
    path = bare(tmp_path, LINE, "Line")
    lock(path, 4000)
    lock(path, 5000)

    assert listed(entries(str(tmp_path), running())) == [("Line", LINE, ())]
    assert listed(entries(str(tmp_path), running(5000))) \
        == [("Line", LINE, (5000,))]


def test_a_file_that_is_not_named_by_a_process_id_is_no_lock(tmp_path):
    path = bare(tmp_path, LINE, "Line")
    for name in ("x.applicationlock", "12.applicationlock.bak",
                 "12.lock"):
        open(os.path.join(path, name), "w").close()

    assert entries(str(tmp_path), lambda pid: True)[0].pids == ()


def test_held_lists_only_the_projects_an_ide_has_open(tmp_path):
    lock(bare(tmp_path, LINE, "Line"), 4000)
    lock(bare(tmp_path, OTHER, "Press"), 5000)
    bare(tmp_path, TWIN, "Line")

    assert listed(held(str(tmp_path), running(5000))) \
        == [("Press", OTHER, (5000,))]


def test_a_name_means_the_project_of_that_name(tmp_path):
    bare(tmp_path, LINE, "Line")
    bare(tmp_path, OTHER, "Press")

    assert resolve(str(tmp_path), "Press", running()).id == OTHER


def test_a_name_is_taken_whole_and_as_it_is_written(tmp_path):
    bare(tmp_path, LINE, "Line")

    for wanted in ("Lin", "line", "Line_1"):
        with pytest.raises(StoreError, match="no project"):
            resolve(str(tmp_path), wanted, running())


def test_a_name_two_projects_share_is_refused_with_both_ids(tmp_path):
    bare(tmp_path, LINE, "Line")
    bare(tmp_path, TWIN, "Line")

    with pytest.raises(StoreError) as refused:
        resolve(str(tmp_path), "Line", running())

    assert "2 projects" in str(refused.value)
    assert LINE in str(refused.value) and TWIN in str(refused.value)
    assert "start of the id" in str(refused.value)


def test_the_start_of_an_id_tells_two_of_one_name_apart(tmp_path):
    bare(tmp_path, LINE, "Line")
    bare(tmp_path, TWIN, "Line")

    assert resolve(str(tmp_path), "11111111-B", running()).id == TWIN


def test_a_start_that_fits_two_ids_is_refused_with_both(tmp_path):
    bare(tmp_path, LINE, "Line")
    bare(tmp_path, TWIN, "Line")

    with pytest.raises(StoreError) as refused:
        resolve(str(tmp_path), "11111111", running())

    assert "start" in str(refused.value)
    assert LINE in str(refused.value) and TWIN in str(refused.value)


def test_a_few_letters_that_begin_an_id_are_a_name_nobody_has(tmp_path):
    """Or `fab` typed for `Fab` would mean whichever id begins so."""
    bare(tmp_path, OTHER, "Press")

    for wanted in ("2", "2222", "2222222"):
        with pytest.raises(StoreError, match="no project"):
            resolve(str(tmp_path), wanted, running())
    assert resolve(str(tmp_path), "22222222", running()).id == OTHER


def test_a_name_nobody_has_is_refused_with_what_the_store_holds(tmp_path):
    bare(tmp_path, LINE, "Line")
    bare(tmp_path, OTHER, "Press")

    with pytest.raises(StoreError) as refused:
        resolve(str(tmp_path), "Lathe", running())

    assert "'Lathe'" in str(refused.value)
    assert "Line (%s), Press (%s)" % (LINE, OTHER) in str(refused.value)


def test_the_resolved_project_says_who_has_it_open(tmp_path):
    lock(bare(tmp_path, LINE, "Line"), 4000)

    assert resolve(str(tmp_path), "Line", running(4000)).pids == (4000,)


@windows_only
def test_this_process_is_running_and_is_not_the_ide():
    assert process.is_ide(os.getpid()) is False


@windows_only
def test_a_number_no_process_has_is_not_the_ide():
    assert process.is_ide(0xFFFFFFFC) is False


@windows_only
def test_a_process_that_has_ended_is_not_the_ide(monkeypatch):
    ended = subprocess.Popen([sys.executable, "-c", "pass"])
    ended.wait()
    monkeypatch.setattr(process, "IMAGE", os.path.basename(sys.executable))

    assert process.is_ide(ended.pid) is False


@windows_only
def test_a_running_process_is_the_ide_when_its_program_is(monkeypatch):
    monkeypatch.setattr(process, "IMAGE",
                        os.path.basename(sys.executable).upper())

    assert process.is_ide(os.getpid()) is True
