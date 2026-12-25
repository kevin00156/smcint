"""The copy an import keeps (SPEC D19, 4.5): the whole project as it was
last saved, as a project file, and only the newest few of them."""
import os
import shutil

import pytest

from smcint.project.container import ZipContainer
from smcint.reach import backup, where
from smcint.reach.errors import Refused
from smcint.reach.where import Place
from tests import stores
from tests.projects import DEMO
from tests.stores import DEMO_ID

MOMENT = "20260102-030405"


@pytest.fixture
def in_store(tmp_path):
    return Place(where.STORE, stores.unpacked(tmp_path / "store"), "Line")


@pytest.fixture
def in_file(tmp_path):
    shutil.copyfile(DEMO, tmp_path / "Line.smc2")
    return Place(where.FILE, str(tmp_path / "Line.smc2"), "Line")


def names(folder):
    return sorted(os.listdir(folder))


def test_a_store_project_is_packed_into_a_project_file(in_store, tmp_path):
    stores.lock(in_store.path, 4000)

    copy = backup.keep(in_store, str(tmp_path / "kept"), 10, MOMENT)

    assert copy == str(tmp_path / "kept" / "Line.20260102-030405.smc2")
    packed, source = ZipContainer(copy), ZipContainer(DEMO)
    assert packed.solution_id == DEMO_ID
    assert sorted(packed.names()) == sorted(source.names())


def test_a_project_file_is_copied_as_it_is(in_file, tmp_path):
    copy = backup.keep(in_file, str(tmp_path / "kept"), 10, MOMENT)

    assert os.path.basename(copy) == "Line.20260102-030405.smc2"
    with open(copy, "rb") as kept, open(DEMO, "rb") as source:
        assert kept.read() == source.read()


def test_a_library_project_keeps_its_own_extension(tmp_path):
    shutil.copyfile(DEMO, tmp_path / "Blocks.slr")
    place = Place(where.FILE, str(tmp_path / "Blocks.slr"), "Blocks")

    copy = backup.keep(place, str(tmp_path / "kept"), 10, MOMENT)

    assert os.path.basename(copy) == "Blocks.20260102-030405.slr"


def test_two_copies_in_one_second_are_two_files(in_file, tmp_path):
    kept = str(tmp_path / "kept")

    backup.keep(in_file, kept, 10, MOMENT)
    backup.keep(in_file, kept, 10, MOMENT)
    backup.keep(in_file, kept, 10, MOMENT)

    assert names(kept) == ["Line.20260102-030405-2.smc2",
                           "Line.20260102-030405-3.smc2",
                           "Line.20260102-030405.smc2"]


def test_only_the_newest_copies_of_this_project_are_kept(in_file, tmp_path):
    kept = tmp_path / "kept"
    kept.mkdir()
    for age, name in enumerate(["Line.20250101-000000.smc2",
                                "Line.20250102-000000.smc2",
                                "Line.20250103-000000.smc2",
                                "Line_1.20250101-000000.smc2",
                                "Line.notes.txt"]):
        (kept / name).write_bytes(b"old")
        os.utime(kept / name, (1000 + age, 1000 + age))

    backup.keep(in_file, str(kept), 2, MOMENT)

    assert names(kept) == ["Line.20250103-000000.smc2",
                           "Line.20260102-030405.smc2", "Line.notes.txt",
                           "Line_1.20250101-000000.smc2"]


def test_the_copy_just_made_is_kept_whatever_the_count_says(
        in_file, tmp_path):
    kept = str(tmp_path / "kept")
    backup.keep(in_file, kept, 10, "20250101-000000")

    backup.keep(in_file, kept, 0, MOMENT)

    assert names(kept) == ["Line.20260102-030405.smc2"]


def test_a_copy_that_cannot_be_made_is_a_refusal_that_says_so(
        in_file, tmp_path):
    (tmp_path / "kept").write_bytes(b"a file where the folder should be")

    with pytest.raises(Refused, match="nothing was changed"):
        backup.keep(in_file, str(tmp_path / "kept"), 10, MOMENT)
