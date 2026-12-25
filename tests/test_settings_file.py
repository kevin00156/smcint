"""A settings file nobody can use stops the whole command (SPEC 4.5).

The file is written by hand. A misspelt key that quietly does nothing is the
outcome the validation exists to prevent, so every command that reads the
file refuses on it, `discover` included, which needs nothing from the file.
The refusal prints the whole table: the reader's next question is how the
name is really spelt.
"""
import json
import os
import shutil

import pytest

from smcint.cli import main, settings
from smcint.sync import folder
from tests.projects import DEMO

BAD_FILES = [
    ('{"sync_folder": "text", "debgu": true}', '"debgu" is not a setting'),
    ('{"sync_folder": 3}', "sync_folder wants a string, not 3"),
    ('{"safety_backup": "yes"}',
     'safety_backup wants true or false, not "yes"'),
    ('{"backup_folder": true}', "backup_folder wants a string, not true"),
    ('{"backup_retention_count": "10"}',
     'backup_retention_count wants a whole number, not "10"'),
    ('{"backup_retention_count": true}',
     "backup_retention_count wants a whole number, not true"),
    ('{"backup_retention_count": 2.5}',
     "backup_retention_count wants a whole number, not 2.5"),
    ('{"auto_delete_orphans": 1}',
     "auto_delete_orphans wants true or false, not 1"),
    ('{"debug": null}', "debug wants true or false, not null"),
    ('{"sync_folder": "text",}', "not valid JSON"),
    ('["sync_folder"]', "top level is not an object"),
    ("", "not valid JSON"),
]


@pytest.fixture
def project(tmp_path):
    """A copy of the demo with room beside it for a settings file."""
    path = tmp_path / "Line.smc2"
    shutil.copyfile(DEMO, path)
    return str(path)


def write_settings(project, text, name="Line.smcint.json"):
    path = os.path.join(os.path.dirname(project), name)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)
    return path


def run(capsys, *argv):
    """The exit code and the JSON record of one command line."""
    code = main(list(argv) + ["--json"])
    return code, json.loads(capsys.readouterr().out)


def test_the_settings_file_is_named_after_the_project():
    assert settings.path_for(os.path.join("p", "Line.smc2")) \
        == os.path.join("p", "Line.smcint.json")


@pytest.mark.parametrize("text, problem", BAD_FILES)
def test_a_bad_file_is_refused_with_the_table(tmp_path, text, problem):
    path = tmp_path / "Line.smcint.json"
    path.write_text(text, encoding="utf-8")

    with pytest.raises(settings.Invalid) as refused:
        settings.read(str(path))

    assert problem in str(refused.value)
    assert all(name in str(refused.value) for name in settings.KINDS)


@pytest.mark.parametrize("command", ["export", "compare", "discover"])
@pytest.mark.parametrize("text, problem", BAD_FILES[:3])
def test_a_bad_file_refuses_the_whole_command(
        capsys, project, command, text, problem):
    write_settings(project, text)

    code, record = run(capsys, command, "--project", project)

    assert code == 2
    assert record["ok"] is False
    assert record["data"] is None
    assert problem in record["error"]
    assert "backup_retention_count" in record["error"]
    assert sorted(os.listdir(os.path.dirname(project))) \
        == ["Line.smc2", "Line.smcint.json"]


def test_a_bad_file_refuses_even_with_the_folder_given(
        capsys, project, tmp_path):
    write_settings(project, '{"sync_floder": "text"}')

    code, record = run(capsys, "export", "--project", project,
                       "--sync-dir", str(tmp_path / "text"))

    assert code == 2
    assert '"sync_floder"' in record["error"]
    assert not (tmp_path / "text").exists()


def test_a_refusal_is_printed_for_a_person_too(capsys, project):
    write_settings(project, '{"debgu": true}')

    code = main(["discover", "--project", project])

    printed = capsys.readouterr()
    assert code == 2
    assert '"debgu" is not a setting' in printed.err
    assert "sync_folder" in printed.err and "no default" in printed.err


def test_no_file_means_every_default(tmp_path):
    values = settings.read(str(tmp_path / "Line.smcint.json"))

    assert values == {"safety_backup": True,
                      "backup_folder": ".smcint-backup",
                      "backup_retention_count": 10,
                      "auto_delete_orphans": False, "debug": False}


def test_a_key_that_is_absent_takes_its_default(tmp_path):
    path = tmp_path / "Line.smcint.json"
    path.write_text('﻿{"sync_folder": "text", "debug": true}',
                    encoding="utf-8")

    values = settings.read(str(path))

    assert values["sync_folder"] == "text"
    assert values["debug"] is True
    assert values["backup_retention_count"] == 10


def test_the_first_export_refuses_and_names_the_key(capsys, project):
    code, record = run(capsys, "export", "--project", project)

    assert code == 1
    assert record["ok"] is False
    assert "sync_folder" in record["error"]
    assert "Line.smcint.json" in record["error"]
    assert record["needs_input"] == {"question": record["error"],
                                     "arg": "sync-dir"}


def test_the_sync_folder_is_relative_to_the_settings_file(
        capsys, project, monkeypatch, tmp_path_factory):
    write_settings(project, '{"sync_folder": "./text"}')
    monkeypatch.chdir(tmp_path_factory.mktemp("elsewhere"))

    code, record = run(capsys, "export", "--project", project)

    expected = os.path.join(os.path.dirname(project), "text")
    assert code == 0
    assert record["data"]["sync_dir"] == expected
    assert os.path.isfile(os.path.join(expected, "POUs", "Programs",
                                       "PRG_Demo.st"))


def test_the_flag_overrides_the_file_and_is_not_written_back(
        capsys, project, tmp_path):
    written = '{"sync_folder": "text"}'
    path = write_settings(project, written)
    other = str(tmp_path / "other")

    code, record = run(capsys, "export", "--project", project,
                       "--sync-dir", other)

    assert code == 0
    assert record["data"]["sync_dir"] == other
    assert not os.path.exists(os.path.join(os.path.dirname(project), "text"))
    with open(path, encoding="utf-8") as handle:
        assert handle.read() == written


def test_the_settings_flag_names_another_file(capsys, project, tmp_path):
    write_settings(project, '{"debgu": true}')
    good = write_settings(project, json.dumps(
        {"sync_folder": str(tmp_path / "named")}), name="other.json")

    code, record = run(capsys, "export", "--project", project,
                       "--settings", good)

    assert code == 0
    assert record["data"]["sync_dir"] == str(tmp_path / "named")


def test_auto_delete_orphans_is_the_flag_without_the_flag(
        capsys, project, tmp_path):
    sync_dir = tmp_path / "text"
    write_settings(project, '{"sync_folder": "text", '
                            '"auto_delete_orphans": true}')
    run(capsys, "export", "--project", project)
    # A file the last export wrote for a unit that has since left the
    # project: on disk, and in the cache with the digest it was written with.
    stale = sync_dir / "POUs" / "Programs" / "Gone.st"
    stale.write_bytes(b"PROGRAM Gone\r\n// === IMPLEMENTATION ===\r\n")
    cache = folder.read_cache(str(sync_dir))
    cache["POUs/Programs/Gone.st"] = folder.digest(stale.read_bytes())
    folder.write_cache(str(sync_dir), cache)

    code, record = run(capsys, "export", "--project", project)

    assert code == 0
    assert record["data"]["deleted"] == ["POUs/Programs/Gone.st"]
    assert not stale.exists()
