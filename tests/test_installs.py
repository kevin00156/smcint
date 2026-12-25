"""The Sysmac Studio installs of a machine, and the command that lists them
(SPEC 6.6). The machine is four questions, and each test answers them."""
import json
import ntpath
import os

import pytest

from smcint import installs
from smcint.cli import installed, main
from smcint.installs import Install

FOLDER = r"C:\Program Files\OMRON\Sysmac Studio"
IDE = FOLDER + "\\SysmacStudio.exe"
COMPILER = FOLDER + "\\builder2\\nexcc.exe"


def found(folders, files, version="1.63.0.64007"):
    return installs.installs(lambda: folders, set(files).__contains__,
                             lambda _path: version, ntpath)


def test_an_install_is_its_folder_its_version_and_its_two_programs():
    assert found([FOLDER], [IDE, COMPILER]) == [
        Install(FOLDER, "1.63.0.64007", IDE, COMPILER)]


def test_the_folder_both_views_of_the_registry_name_is_one_install():
    both = [FOLDER, FOLDER.upper() + "\\"]

    assert [each.path for each in found(both, [IDE, COMPILER])] == [FOLDER]


def test_two_folders_are_two_installs_in_the_registry_s_order():
    other = r"D:\Old\Sysmac Studio"

    assert [each.path for each in found([other, FOLDER], [IDE])] \
        == [other, FOLDER]


def test_a_program_that_is_not_there_is_none_and_not_a_guess():
    assert found([FOLDER], [IDE]) == [
        Install(FOLDER, "1.63.0.64007", IDE, None)]
    assert found([FOLDER], []) == [Install(FOLDER, None, None, None)]


def test_a_machine_whose_registry_names_no_folder_has_no_install():
    assert found([], [IDE]) == []


@pytest.mark.skipif(os.name != "nt", reason="reads a Windows program file")
def test_a_windows_program_says_its_version_and_a_text_file_has_none(
        tmp_path):
    system = os.path.join(os.environ["SystemRoot"], "System32", "cmd.exe")
    note = tmp_path / "note.txt"
    note.write_text("not a program")

    parts = installs.file_version(system).split(".")

    assert len(parts) == 4 and all(part.isdigit() for part in parts)
    assert installs.file_version(str(note)) is None


def test_the_command_lists_each_install(capsys, monkeypatch):
    monkeypatch.setattr(installs, "installs", lambda: [
        Install(FOLDER, "1.63.0.64007", IDE, COMPILER)])

    code = main(["installs", "--json"])
    record = json.loads(capsys.readouterr().out)

    assert code == 0 and record["ok"]
    assert record["data"]["installs"] == [
        {"path": FOLDER, "version": "1.63.0.64007", "ide": IDE,
         "compiler": COMPILER}]
    assert record["messages"] == []


def test_the_command_says_which_program_an_install_lacks():
    outcome = installed.run(None, lambda: [
        Install(FOLDER, "1.63.0.64007", IDE, None)])

    assert outcome.ok
    assert [message["level"] for message in outcome.messages] == ["warning"]
    assert "nexcc.exe" in outcome.messages[0]["text"]


def test_the_command_on_a_machine_without_one_says_so_and_is_ok():
    outcome = installed.run(None, lambda: [])

    assert outcome.ok and outcome.data == {"installs": []}
    assert "no Sysmac Studio" in outcome.messages[0]["text"]
