"""A project file and a store folder are one thing to everything above them.

SPEC 5.1: the two containers hold the same entries, so the layers above are
written once. That only stays true while the two classes answer alike, which
is what the first test holds them to.
"""
import zipfile

import pytest

from smcint.project.container import (
    DirContainer, ZipContainer, open_container)
from smcint.project.errors import ContainerError
from tests.projects import DEMO, FIXTURES, every_fixture


def unpacked(path, tmp_path):
    """The fixture laid out as one folder of the IDE's store."""
    with zipfile.ZipFile(path) as archive:
        archive.extractall(tmp_path)
    return next(tmp_path.iterdir())


def test_there_are_fixtures_to_run_against():
    assert len(FIXTURES) >= 5


@every_fixture
def test_a_folder_holds_what_the_project_file_holds(path, tmp_path):
    packed = ZipContainer(path)
    folder = DirContainer(str(unpacked(path, tmp_path)))

    assert folder.solution_id == packed.solution_id
    assert sorted(folder.names()) == sorted(packed.names())
    assert all(folder.read(name) == packed.read(name)
               for name in packed.names())


def test_entry_names_are_relative_to_the_solution_folder():
    container = ZipContainer(DEMO)

    assert container.solution_id + ".oem" in container.names()
    assert "StorageData/SysmacStudio.stsdb4" in container.names()


def test_the_path_decides_which_container_opens(tmp_path):
    assert isinstance(open_container(DEMO), ZipContainer)
    assert isinstance(open_container(str(unpacked(DEMO, tmp_path))),
                      DirContainer)


def test_a_missing_path_is_refused_by_name(tmp_path):
    missing = str(tmp_path / "Line.smc2")

    with pytest.raises(ContainerError, match="does not exist"):
        open_container(missing)


def test_a_file_that_is_not_an_archive_is_refused(tmp_path):
    path = tmp_path / "Line.smc2"
    path.write_bytes(b"not a zip")

    with pytest.raises(ContainerError, match="cannot read"):
        open_container(str(path))


def test_an_archive_with_no_index_is_refused(tmp_path):
    path = tmp_path / "Line.smc2"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("abc/readme.txt", "hello")

    with pytest.raises(ContainerError, match="index"):
        open_container(str(path))


def test_an_archive_with_loose_entries_is_refused(tmp_path):
    path = tmp_path / "Line.smc2"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("abc/abc.oem", "<sysmac />")
        archive.writestr("stray.txt", "hello")

    with pytest.raises(ContainerError, match="one folder"):
        open_container(str(path))
