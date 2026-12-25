"""Writing a project: only what changes changes (SPEC D4, 6.1, 6.3).

Both containers take the same changes and give the same entries. A project
file is replaced whole, and only by a file that passed its check; a store
folder is changed where it lies once the changes passed theirs, payloads
before the index and removals after it.
"""
import os
import zipfile

import pytest

from smcint.project.container import DirContainer, ZipContainer
from smcint.project.errors import ContainerError
from tests import stores
from tests.projects import DEMO
from tests.stores import DEMO_ID

INDEX = DEMO_ID + ".oem"
BODY = "c446cd59-60c0-445b-af69-6955be30aecc.xml"
BOOKMARKS = "37c5ad29-20f0-4e9f-9015-18bdc5a04db1.BookmarkGroup"
NEW = "00000000-1111-2222-3333-444444444444.xml"
CHANGES = {BODY: b"<changed />", NEW: b"<new />", BOOKMARKS: None}


class Wrong(Exception):
    pass


def passes(_container):
    pass


def fails(_container):
    raise Wrong("not what was meant")


@pytest.fixture
def file(tmp_path):
    path = tmp_path / "Line.smc2"
    path.write_bytes(open(DEMO, "rb").read())
    return ZipContainer(str(path))


@pytest.fixture
def folder(tmp_path):
    return DirContainer(stores.unpacked(tmp_path / "store"))


@pytest.fixture(params=["file", "folder"])
def container(request):
    return request.getfixturevalue(request.param)


def entries(container):
    return {name: container.read(name) for name in container.names()}


def archive_names(path):
    with zipfile.ZipFile(path) as archive:
        return archive.namelist()


def test_a_write_changes_adds_and_removes_and_nothing_else(container):
    before = entries(container)

    container.write(CHANGES, passes)

    after = entries(container)
    assert (after[BODY], after[NEW]) == (b"<changed />", b"<new />")
    assert BOOKMARKS not in after
    assert {name: data for name, data in after.items()
            if name not in CHANGES} \
        == {name: data for name, data in before.items()
            if name not in CHANGES}


def test_the_container_is_read_anew_after_a_write(container):
    container.write(CHANGES, passes)

    assert NEW in container.names() and BOOKMARKS not in container.names()
    assert container.read(BODY) == b"<changed />"


def test_the_check_is_handed_the_project_as_written(container):
    seen = []

    container.write(CHANGES, lambda written: seen.append(entries(written)))

    assert seen == [entries(container)]


def test_a_project_file_keeps_its_entries_in_their_order(file):
    before = archive_names(file.path)

    file.write(CHANGES, passes)

    after = archive_names(file.path)
    assert after == [name for name in before
                     if name != DEMO_ID + "/" + BOOKMARKS] \
        + [DEMO_ID + "/" + NEW]
    assert DEMO_ID + "/StorageData/" in after


def test_an_entry_that_stays_keeps_the_date_the_archive_had_for_it(file):
    with zipfile.ZipFile(file.path) as archive:
        before = archive.getinfo(DEMO_ID + "/" + INDEX).date_time

    file.write(CHANGES, passes)

    with zipfile.ZipFile(file.path) as archive:
        assert archive.getinfo(DEMO_ID + "/" + INDEX).date_time == before


def test_a_project_file_that_fails_its_check_is_left_as_it_was(file):
    before = open(file.path, "rb").read()

    with pytest.raises(Wrong):
        file.write(CHANGES, fails)

    assert open(file.path, "rb").read() == before
    assert os.listdir(os.path.dirname(file.path)) == ["Line.smc2"]


def test_a_project_file_that_cannot_be_replaced_is_refused(file, monkeypatch):
    def held(_source, _target):
        raise PermissionError("held by another program")
    before = open(file.path, "rb").read()
    monkeypatch.setattr(os, "replace", held)

    with pytest.raises(ContainerError, match="cannot write"):
        file.write(CHANGES, passes)

    assert open(file.path, "rb").read() == before
    assert os.listdir(os.path.dirname(file.path)) == ["Line.smc2"]


def test_a_folder_gets_its_payloads_before_its_index_and_loses_them_after(
        folder, monkeypatch):
    steps = []
    replace, remove = os.replace, os.remove
    monkeypatch.setattr(os, "replace", lambda source, target: (
        steps.append(("put", os.path.basename(target))),
        replace(source, target)))
    monkeypatch.setattr(os, "remove", lambda path: (
        steps.append(("remove", os.path.basename(path))), remove(path)))

    folder.write({INDEX: b"<index />", BOOKMARKS: None, BODY: b"<changed />",
                  NEW: b"<new />"}, passes)

    assert steps == [("put", BODY), ("put", NEW), ("put", INDEX),
                     ("remove", BOOKMARKS)]


def test_a_folder_that_fails_its_check_is_never_touched(folder, monkeypatch):
    before = entries(folder)
    touched = []
    monkeypatch.setattr(os, "replace", lambda *names: touched.append(names))
    monkeypatch.setattr(os, "remove", touched.append)

    with pytest.raises(Wrong):
        folder.write(CHANGES, fails)

    assert touched == [] and entries(folder) == before


def test_a_folder_that_does_not_hold_what_was_written_is_named(
        folder, monkeypatch):
    put = DirContainer._put
    monkeypatch.setattr(DirContainer, "_put", lambda self, name, data: put(
        self, name, data[:-1] if name == BODY else data))

    with pytest.raises(ContainerError, match="does not hold .*" + BODY):
        folder.write(CHANGES, passes)


def test_a_folder_holds_no_half_written_file_afterwards(folder):
    folder.write(CHANGES, passes)

    assert not [name for name in os.listdir(folder.path)
                if name.endswith(".part")]


def test_a_lock_in_a_folder_is_left_where_it_is(folder):
    lock = stores.lock(folder.path, 4000)

    folder.write(CHANGES, passes)

    assert os.path.exists(lock)
