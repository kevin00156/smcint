"""An export of the demo project says what the demo's source said.

tests/fixtures/demo/demo-source.xml went into the project through the IDE's
own import (tests/fixtures/README.md), so the IDE is the only thing between
that file and what `export` reads. Every expectation below is read out of
the source file, not copied from it.

Variables are compared as sets: the IDE lays the pins out in its own order,
EN and ENO first, and that order is the project's to say.
"""
import os

import pytest

from smcint.sync import sttext, typetext
from smcint.sync.export import export
from smcint.sync.lines import unix
from tests.iecxml import Source
from tests.projects import DEMO, DEMO_SOURCE, open_project

SOURCE = Source(DEMO_SOURCE)
FILES = {"PRG_Demo": "POUs/Programs/PRG_Demo.st",
         "FC_Clamp": "POUs/Functions/FC_Clamp.st",
         "FB_Motor": "POUs/Function Blocks/FB_Motor.st"}


@pytest.fixture(scope="module")
def exported(tmp_path_factory):
    """The demo's text tree, and what the export said of it."""
    sync_dir = str(tmp_path_factory.mktemp("demo"))
    outcome = export(open_project(DEMO), sync_dir)

    def read(path):
        with open(os.path.join(sync_dir, *path.split("/")), "rb") as handle:
            return handle.read().decode("utf-8")
    return outcome, read


def test_the_source_declares_what_the_readme_says_it_does():
    assert sorted(unit.name for unit in SOURCE.units) == sorted(FILES)
    assert len(SOURCE.types) == 3
    assert len(SOURCE.globals) == 6


def test_the_export_is_ok_and_writes_the_five_files(exported):
    outcome, _read = exported

    assert outcome.ok
    assert outcome.data["files"] == len(FILES) + 2
    assert outcome.data["written"] == len(FILES) + 2


@pytest.mark.parametrize("declared", SOURCE.units, ids=lambda unit: unit.name)
def test_each_unit_is_exported_as_its_source_declares_it(exported, declared):
    _outcome, read = exported

    unit = sttext.parse_unit(read(FILES[declared.name]))

    assert (unit.keyword, unit.name) == (declared.keyword, declared.name)
    assert unit.returns == declared.returns
    assert unit.namespace == declared.namespace
    assert unit.using == declared.using
    assert set(unit.variables) == set(declared.variables)
    assert unix(unit.body) == declared.body


def test_namespaces_and_imports_are_pragma_lines(exported):
    _outcome, read = exported

    assert read(FILES["FC_Clamp"]).startswith(
        "//% smcint.namespace=Demo\\Math\r\nFUNCTION FC_Clamp : REAL\r\n")
    assert read(FILES["FB_Motor"]).startswith(
        "//% smcint.namespace=Demo\\Drive\r\n//% smcint.using=Demo\\Math\r\n"
        "FUNCTION_BLOCK FB_Motor\r\n")
    assert read(FILES["PRG_Demo"]).startswith(
        "//% smcint.using=Demo\\Drive\r\nPROGRAM PRG_Demo\r\n")


def test_retain_and_constant_are_sections_of_their_own(exported):
    _outcome, read = exported
    motor = read(FILES["FB_Motor"])

    assert ("VAR RETAIN\r\n    Starts : DINT; // how many times it was "
            "started\r\nEND_VAR\r\n") in motor
    assert ("VAR CONSTANT\r\n    StartDelay : TIME := T#500ms;\r\n"
            "    MaxSpeed : REAL := 100.0;\r\nEND_VAR\r\n") in motor


def test_a_name_outside_ascii_is_exported_as_it_is(exported):
    _outcome, read = exported
    program = read(FILES["PRG_Demo"])

    assert "    計數 : DINT; // 運轉中的掃描次數\r\n" in program
    assert "    計數 := 計數 + 1;\r\n" in program


def test_the_data_types_of_the_source_are_exported(exported):
    _outcome, read = exported

    types = typetext.parse_types(read("Data/Data Types.st")).types

    assert all(declared in types for declared in SOURCE.types)


def test_the_global_variables_of_the_source_are_exported(exported):
    _outcome, read = exported

    exported_globals = sttext.parse_globals(
        read("Data/Global Variables.st")).variables

    assert all(declared in exported_globals for declared in SOURCE.globals)
    by_name = {variable.name: variable for variable in exported_globals}
    assert by_name["g_Speed"].initial == "50.0"
    assert by_name["g_Total"].retain
    assert by_name["c_Version"].constant
    assert by_name["c_Version"].initial == "1"


def test_the_ladder_programs_are_named_as_not_synced(exported):
    outcome, _read = exported

    assert outcome.data["not_synced"] == [
        {"unit": name, "kind": "program", "reason": "ladder"}
        for name in ("Program0",)]
