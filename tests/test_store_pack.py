"""A project of the store, packed, is the project file it would have been
(SPEC 6.3, 9.1 F1).

The demo fixture was packed from the IDE's store, so unpacked it stands in
for a store folder, and packing it again must give back what it holds.
"""
import os
import zipfile

import pytest

from smcint.project.container import ZipContainer
from smcint.store.errors import StoreError
from smcint.store.pack import pack
from tests import stores
from tests.projects import DEMO
from tests.stores import DEMO_ID


@pytest.fixture
def entry(tmp_path):
    return stores.unpacked(tmp_path / "store")


def test_a_packed_project_holds_what_the_store_folder_holds(entry, tmp_path):
    target = str(tmp_path / "Line.smc2")

    pack(entry, target)

    packed, source = ZipContainer(target), ZipContainer(DEMO)
    assert packed.solution_id == source.solution_id == DEMO_ID
    assert sorted(packed.names()) == sorted(source.names())
    assert all(packed.read(name) == source.read(name)
               for name in source.names())


def test_everything_sits_under_one_folder_named_by_the_id(entry, tmp_path):
    target = str(tmp_path / "Line.smc2")

    pack(entry, target)

    with zipfile.ZipFile(target) as archive:
        names = archive.namelist()
    assert names[0] == DEMO_ID + "/"
    assert DEMO_ID + "/StorageData/" in names
    assert all(name.startswith(DEMO_ID + "/") for name in names)


def test_a_lock_file_is_not_part_of_the_project(entry, tmp_path):
    stores.lock(entry, 4000)
    target = str(tmp_path / "Line.smc2")

    pack(entry, target)

    assert sorted(ZipContainer(target).names()) \
        == sorted(ZipContainer(DEMO).names())


def test_a_file_older_than_a_zip_can_date_is_packed_all_the_same(
        entry, tmp_path):
    os.utime(os.path.join(entry, DEMO_ID + ".log"), (86400, 86400))
    target = str(tmp_path / "Line.smc2")

    pack(entry, target)

    assert DEMO_ID + ".log" in ZipContainer(target).names()


def test_packing_replaces_the_target_whole_and_leaves_nothing_beside_it(
        entry, tmp_path):
    target = tmp_path / "Line.smc2"
    target.write_bytes(b"an older file")

    pack(entry, str(target))

    assert ZipContainer(str(target)).solution_id == DEMO_ID
    assert sorted(os.listdir(tmp_path)) == ["Line.smc2", "store"]


def test_a_target_that_cannot_be_written_is_refused_by_name(entry, tmp_path):
    target = str(tmp_path / "none" / "Line.smc2")

    with pytest.raises(StoreError, match="cannot pack") as refused:
        pack(entry, target)

    assert target in str(refused.value)
