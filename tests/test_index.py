"""The index is read by type and subtype, never by a display name.

The fixtures were saved by a Traditional Chinese IDE, so every folder and
table in them is named in Chinese. Nothing below mentions one of those names,
and nothing in smcint/project may either.
"""
import pytest

from smcint.project import units
from smcint.project.errors import IndexFormatError
from smcint.project.index import parse_index
from tests.projects import DEMO, every_fixture, open_project

INDEX = """<?xml version="1.0" encoding="utf-8"?>
<sysmac schemaVersion="1">
  <Entity type="Solution" subtype="" id="s" name="Line">
    <AccessInfos />
    <ChildEntities>
      <Entity type="Device" subtype="NJ501" id="d" name="Controller">
        <ChildEntities>
          <Entity type="Group" subtype="IecPous" id="p" name="x">
            <ChildEntities>
              <Entity type="Group" subtype="IecPrograms" id="g" name="y">
                <ChildEntities>
                  <Entity type="Program" subtype="StructuredText" id="m"
                          name="Main" namespace="A\\B"
                          usingNamespaces="C\\D&#xD;&#xA;E&#xD;&#xA;">
                    <ChildEntities />
                  </Entity>
                </ChildEntities>
              </Entity>
            </ChildEntities>
          </Entity>
          <Entity type="ReferredLibraries" subtype="Nex" id="r" name="z">
            <ChildEntities>
              <Entity type="Library" subtype="Nex" id="l" name="Lib">
                <ChildEntities>
                  <Entity type="Group" subtype="IecPous" id="lp" name="x">
                    <ChildEntities>
                      <Entity type="FunctionBlock" subtype="Ladder" id="f"
                              name="Theirs"><ChildEntities /></Entity>
                    </ChildEntities>
                  </Entity>
                </ChildEntities>
              </Entity>
            </ChildEntities>
          </Entity>
        </ChildEntities>
      </Entity>
    </ChildEntities>
  </Entity>
</sysmac>""".encode("utf-8")


@every_fixture
def test_every_fixture_has_one_controller_program_of_its_own(path):
    roots = units.program_roots(open_project(path).top)

    assert [root.referenced for root in roots].count(False) == 1


def test_the_demo_index_names_the_units_its_source_declares():
    (root,) = units.program_roots(open_project(DEMO).top)
    found = {unit.name: unit for unit in root.units}

    assert found["PRG_Demo"].kind == units.PROGRAM
    assert found["PRG_Demo"].using == ("Demo\\Drive",)
    assert found["FC_Clamp"].kind == units.FUNCTION
    assert found["FC_Clamp"].namespace == "Demo\\Math"
    assert found["FB_Motor"].kind == units.FUNCTION_BLOCK
    assert found["FB_Motor"].namespace == "Demo\\Drive"
    assert found["FB_Motor"].using == ("Demo\\Math",)
    assert len(root.data_types) == 1
    assert len(root.global_tables) == 1


def test_a_units_payloads_are_found_through_the_index():
    project = open_project(DEMO)
    (root,) = units.program_roots(project.top)
    motor = next(unit for unit in root.units if unit.name == "FB_Motor")

    assert project.payload(motor.tables[0]).startswith(b"[SLWD")
    assert b"StartTimer" in project.payload(motor.bodies[0])
    assert project.payload(motor.entity) is None


def test_a_referenced_library_is_a_root_of_its_own():
    mine, theirs = units.program_roots(parse_index(INDEX))

    assert not mine.referenced
    assert [unit.name for unit in mine.units] == ["Main"]
    assert theirs.referenced
    assert [unit.name for unit in theirs.units] == ["Theirs"]


def test_namespaces_are_read_from_the_index():
    (main,) = units.program_roots(parse_index(INDEX))[0].units

    assert main.namespace == "A\\B"
    assert main.using == ("C\\D", "E")


def test_an_index_that_is_not_xml_is_refused():
    with pytest.raises(IndexFormatError):
        parse_index(b"\x00\x01 not an index")


def test_an_index_with_no_top_entity_is_refused():
    with pytest.raises(IndexFormatError, match="top entities"):
        parse_index(b"<sysmac />")
