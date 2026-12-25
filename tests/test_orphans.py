"""export removes nothing unless asked, and then only what it wrote (SPEC 6.1).

A `.st` file with no unit behind it is one of two things. If the last export
here wrote it and nobody has touched it since, its unit is gone and it is an
orphan. Otherwise somebody put it there, and it is a new unit waiting for an
import: deleting that one would lose work that exists nowhere else.

A file that is only for reading (SPEC 4.4) is an orphan by the same rule: an
axis is deleted, a ladder unit is, and the file the last export wrote for it
has nothing behind it. One that somebody changed is theirs, and since no
import reads it, it is waiting for nothing.
"""
import json
import os

import pytest

from smcint.sync.export import export
from smcint.sync.folder import CACHE
from tests import built
from tests.built import entity, program_root, unit

KEPT = "POUs/Programs/Main.st"
GONE = "POUs/Function Blocks/Old.st"
NEW = "POUs/Function Blocks/New.st"
RUNGS = "POUs/Function Blocks/Feeder.ladder.txt"
AXIS = "Configurations/Axes/Lift.txt"


def project(*names):
    kinds = {"Main": "Program"}
    return built.project(program_root("Device", "C", [
        unit(kinds.get(name, "FunctionBlock"), name) for name in names]))


def present(sync_dir, path):
    return os.path.exists(os.path.join(sync_dir, *path.split("/")))


def machine(ladder=True, axis=True):
    """A project with a ladder function block and an axis, or without."""
    blocks = [unit("FunctionBlock", "Feeder", body_subtype="Ladder",
                   body="{}")] * ladder
    axes = [entity("AxisSettingEntity", "", "Lift",
                   payload="<data />")] * axis
    return built.project(entity("Device", "NJ501", "C", children=[
        *program_root("Device", "C", [unit("Program", "Main"), *blocks])
        ["children"], *axes]))


@pytest.fixture
def reading_dir(tmp_path):
    """A folder holding an export of the machine with both."""
    export(machine(), str(tmp_path))
    return str(tmp_path)


@pytest.fixture
def sync_dir(tmp_path):
    """A folder holding an export of Main and Old, for a project without Old."""
    export(project("Main", "Old"), str(tmp_path))
    return str(tmp_path)


def test_a_file_whose_unit_is_gone_is_reported_and_kept(sync_dir):
    outcome = export(project("Main"), sync_dir)

    assert outcome.ok
    assert outcome.data["orphans"] == [GONE]
    assert outcome.data["deleted"] == []
    assert present(sync_dir, GONE)
    assert "--delete-orphans" in outcome.messages[0]["text"]


def test_an_orphan_is_deleted_when_asked(sync_dir):
    outcome = export(project("Main"), sync_dir, delete_orphans=True)

    assert outcome.data["deleted"] == [GONE]
    assert outcome.data["orphans"] == []
    assert not present(sync_dir, GONE)
    assert present(sync_dir, KEPT)


def test_an_orphan_is_still_one_at_the_next_export(sync_dir):
    export(project("Main"), sync_dir)

    outcome = export(project("Main"), sync_dir, delete_orphans=True)

    assert outcome.data["deleted"] == [GONE]


def test_an_orphan_somebody_edited_is_waiting_for_import(sync_dir):
    with open(os.path.join(sync_dir, *GONE.split("/")), "a") as handle:
        handle.write("x := 1;")

    outcome = export(project("Main"), sync_dir, delete_orphans=True)

    assert outcome.data["deleted"] == []
    assert outcome.data["waiting_for_import"] == [GONE]
    assert present(sync_dir, GONE)
    assert outcome.messages[0]["level"] == "warning"
    assert GONE in outcome.messages[0]["text"]


def test_a_file_somebody_added_is_never_deleted(sync_dir):
    with open(os.path.join(sync_dir, *NEW.split("/")), "w") as handle:
        handle.write("FUNCTION_BLOCK New\n// === IMPLEMENTATION ===\n")

    outcome = export(project("Main", "Old"), sync_dir, delete_orphans=True)

    assert outcome.data["waiting_for_import"] == [NEW]
    assert outcome.data["deleted"] == []
    assert present(sync_dir, NEW)


def test_a_broken_cache_keeps_every_file(sync_dir):
    with open(os.path.join(sync_dir, CACHE), "w") as handle:
        handle.write("{ not json")

    outcome = export(project("Main"), sync_dir, delete_orphans=True)

    assert outcome.data["deleted"] == []
    assert outcome.data["waiting_for_import"] == [GONE]


def test_the_cache_lists_what_the_export_wrote(sync_dir):
    with open(os.path.join(sync_dir, CACHE), encoding="utf-8") as handle:
        cache = json.load(handle)

    assert sorted(cache["files"]) == [GONE, KEPT]


def test_the_cache_is_not_a_unit(sync_dir):
    outcome = export(project("Main", "Old"), sync_dir)

    assert outcome.data["waiting_for_import"] == []
    assert outcome.data["orphans"] == []


def test_a_file_for_reading_with_nothing_behind_it_is_an_orphan(reading_dir):
    outcome = export(machine(ladder=False, axis=False), reading_dir)

    assert outcome.ok
    assert outcome.data["orphans"] == [AXIS, RUNGS]
    assert outcome.data["deleted"] == []
    assert present(reading_dir, AXIS) and present(reading_dir, RUNGS)
    assert "--delete-orphans" in outcome.messages[0]["text"]


def test_such_an_orphan_is_deleted_when_asked_and_the_others_stay(
        reading_dir):
    outcome = export(machine(axis=False), reading_dir, delete_orphans=True)

    assert outcome.data["deleted"] == [AXIS]
    assert outcome.data["orphans"] == []
    assert not present(reading_dir, AXIS)
    assert present(reading_dir, RUNGS) and present(reading_dir, KEPT)


def test_such_an_orphan_is_still_one_at_the_next_export(reading_dir):
    export(machine(ladder=False), reading_dir)

    outcome = export(machine(ladder=False), reading_dir, delete_orphans=True)

    assert outcome.data["deleted"] == [RUNGS]


def test_a_settings_file_somebody_changed_is_left_and_waits_for_an_import(
        reading_dir):
    """An import reads it, so it is somebody's, as a changed `.st` file
    with nothing behind it is."""
    with open(os.path.join(reading_dir, *AXIS.split("/")), "a") as handle:
        handle.write("my notes")

    outcome = export(machine(axis=False), reading_dir, delete_orphans=True)

    assert outcome.ok
    assert (outcome.data["deleted"], outcome.data["orphans"],
            outcome.data["waiting_for_import"]) == ([], [], [AXIS])
    assert present(reading_dir, AXIS)


def test_a_settings_file_somebody_added_is_never_deleted(reading_dir):
    added = "Configurations/Axes/Mine.txt"
    with open(os.path.join(reading_dir, *added.split("/")), "w") as handle:
        handle.write("AXIS Mine")

    outcome = export(machine(), reading_dir, delete_orphans=True)

    assert (outcome.data["deleted"], outcome.data["orphans"],
            outcome.data["waiting_for_import"]) == ([], [], [added])
    assert present(reading_dir, added)


def test_a_file_for_reading_somebody_added_is_never_deleted(reading_dir):
    added = "POUs/Function Blocks/Mine.ladder.txt"
    with open(os.path.join(reading_dir, *added.split("/")), "w") as handle:
        handle.write("FUNCTION_BLOCK Mine")

    outcome = export(machine(), reading_dir, delete_orphans=True)

    assert (outcome.data["deleted"], outcome.data["orphans"],
            outcome.data["waiting_for_import"]) == ([], [], [])
    assert present(reading_dir, added)


def test_an_orphan_that_is_already_gone_is_forgotten(reading_dir):
    os.remove(os.path.join(reading_dir, *AXIS.split("/")))

    outcome = export(machine(axis=False), reading_dir, delete_orphans=True)

    assert outcome.data["deleted"] == []
    assert outcome.data["orphans"] == []


def test_the_cache_lists_the_files_for_reading_too(reading_dir):
    with open(os.path.join(reading_dir, CACHE), encoding="utf-8") as handle:
        cache = json.load(handle)

    assert sorted(cache["files"]) == [AXIS, RUNGS, KEPT]
