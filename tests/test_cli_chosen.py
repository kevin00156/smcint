"""The project a folder's commands are about: `smcint.json` in the current
directory (SPEC 4.5, smcint/cli/chosen.py).

A command line that names no project means the one that file names; one
that names a project means that project; and a file that cannot be read as
exactly one project refuses the command and says what it may hold.
"""
import json
import os
import shutil

import pytest

from smcint.cli import chosen, main
from tests import stores, worlds
from tests.projects import DEMO
from tests.stores import DEMO_NAME


class Folder:
    """A folder to work in, with the demo beside it as a project file and
    in a store as a project no IDE has open."""

    def __init__(self, tmp_path, capsys):
        self.capsys = capsys
        self.path = tmp_path / "work"
        self.path.mkdir()
        self.file = str(self.path / "Line 1#.smc2")
        shutil.copyfile(DEMO, self.file)
        stores.unpacked(tmp_path / "store")
        self.world = worlds.world(tmp_path / "store")

    def names(self, **said):
        (self.path / chosen.FILE).write_text(json.dumps(said),
                                             encoding="utf-8")

    def run(self, *argv):
        code = main(list(argv) + ["--json"], self.world)
        return code, json.loads(self.capsys.readouterr().out)


@pytest.fixture
def folder(tmp_path, capsys, monkeypatch):
    made = Folder(tmp_path, capsys)
    monkeypatch.chdir(made.path)
    return made


def test_a_command_that_names_no_project_means_the_folder_s_store_project(
        folder):
    folder.names(store=DEMO_NAME)

    code, record = folder.run("discover")

    assert code == 0 and record["ok"] is True
    assert "PRG_Demo" in json.dumps(record["data"])


def test_a_project_file_is_named_from_the_folder_the_file_is_in(folder):
    folder.names(project="Line 1#.smc2")

    code, record = folder.run("export", "--sync-dir", "text")

    assert code == 0, record["error"]
    assert os.path.isfile(folder.path / "text" / "POUs" / "Programs"
                          / "PRG_Demo.st")


def test_the_project_s_own_settings_file_is_found_as_ever(folder):
    """So a whole loop needs no name and no folder on any line."""
    folder.names(store=DEMO_NAME)
    (folder.path / (DEMO_NAME + ".smcint.json")).write_text(
        json.dumps({"sync_folder": "./text"}), encoding="utf-8")

    exported, _record = folder.run("export")
    compared, record = folder.run("compare")
    imported, _record = folder.run("import", "-y")

    assert (exported, compared, imported) == (0, 0, 0)
    assert record["data"]["changes"] == []
    assert os.path.isdir(folder.path / "text" / "POUs")


def test_a_command_line_that_names_a_project_means_that_one(folder):
    folder.names(store="No Such Project")

    by_file, _record = folder.run("discover", "--project", folder.file)
    by_name, _record = folder.run("discover", "--store", DEMO_NAME)

    assert (by_file, by_name) == (0, 0)


def test_with_no_file_and_no_name_the_command_says_how_to_name_one(folder):
    code, record = folder.run("compare")

    assert code == 2 and record["ok"] is False
    assert "--project P or --store NAME" in record["error"]
    assert chosen.FILE in record["error"]


@pytest.mark.parametrize("text, problem", [
    ('{"store": "A", "project": "B.smc2"}',
     "a project file and a store project"),
    ("{}", "it names no project"),
    ('{"stroe": "A"}', "stroe, which is not a key of this file"),
    ('{"store": 3}', "store is not a string"),
    ('{"store": "  "}', "store is not a string with something in it"),
    ('["A"]', "it is not a JSON object"),
    ('{"store": "A"', "it is not JSON"),
])
def test_a_file_that_is_not_one_project_refuses_the_command(
        folder, text, problem):
    (folder.path / chosen.FILE).write_text(text, encoding="utf-8")

    code, record = folder.run("discover")

    assert code == 2 and problem in record["error"]
    assert '"project"' in record["error"] and '"store"' in record["error"]


def test_a_file_saved_with_a_byte_order_mark_is_read(folder):
    (folder.path / chosen.FILE).write_bytes(
        b"\xef\xbb\xbf" + json.dumps({"store": DEMO_NAME}).encode())

    code, _record = folder.run("discover")

    assert code == 0


def test_a_store_project_the_file_names_and_the_store_lacks_is_said(folder):
    folder.names(store="No Such Project")

    code, record = folder.run("discover")

    assert code != 0 and "No Such Project" in record["error"]
