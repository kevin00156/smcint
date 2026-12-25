"""Which of an install's libraries a controller is compiled against
(SPEC 6.4, 9.1 F52), on an install made of empty files in a temporary
folder: the rule is about folder names, and no vendor file is read.
"""
import os

import pytest

from smcint.check.errors import Unwritten
from smcint.check.library import FAMILIES, inferred_family, library
from smcint.project import controller
from smcint.project.controller import Controller
from smcint.project.errors import CodecError
from smcint.project import units
from tests.projects import DEMO, open_project

LIBRARY = "libNXPOU_kaizen.cxip"


@pytest.fixture
def install(tmp_path):
    """An install with three families, each version holding a library."""
    for family, versions in (("NX1P", ("1.13", "1.40", "1.46")),
                             ("NX10", ("1.30", "1.32", "1.37")),
                             ("NJ", ("1.40",))):
        for version in versions:
            _put(tmp_path, family, version, LIBRARY)
    _put(tmp_path, "NX10", "DBCon", "1.04", "DBCon.cxif")
    _put(tmp_path, "NX10", "DBCon", "2.00", "DBCon.cxif")
    return str(tmp_path)


def _put(root, *parts, text=""):
    path = os.path.join(root, "builder2", "CxIF", *parts)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)


def _in(install, *parts):
    return os.path.join(install, "builder2", "CxIF", *parts)


def a(model, version, packages=None):
    return Controller(model, "", version, packages)


def test_the_demo_says_it_is_an_nx1p2_of_version_1_40():
    root = next(root for root in units.program_roots(open_project(DEMO).top)
                if not root.referenced)

    assert controller.decode(open_project(DEMO).payload(root.entity)) == \
        Controller("NX1P2", "1040DT", (1, 40), None)


def test_settings_that_do_not_say_the_model_are_not_a_controller_s():
    with pytest.raises(CodecError, match="model and version"):
        controller.decode(b"<data><MajorVersion>1</MajorVersion></data>")
    with pytest.raises(CodecError, match="not XML"):
        controller.decode(b"[SLWD")


def test_the_library_is_the_one_in_the_folder_of_the_family_and_version(
        install):
    found = library(install, a("NX1P2", (1, 40)))

    assert found.imports == (_in(install, "NX1P", "1.40", LIBRARY),)
    assert found.renamed == {}


def test_a_version_between_two_folders_takes_the_older(install):
    assert library(install, a("NX102", (1, 33))).imports == (
        _in(install, "NX10", "1.32", LIBRARY),)
    assert library(install, a("NX1P2", (1, 47))).imports == (
        _in(install, "NX1P", "1.46", LIBRARY),)


def test_a_version_older_than_every_folder_has_no_library(install):
    with pytest.raises(Unwritten, match="no library as old as version 1.20"):
        library(install, a("NX102", (1, 20)))


# The family folders of the install of Sysmac Studio 1.63.
FOLDERS = ("NJ", "NX", "NX10", "NX1P", "NX502", "NX7", "NY")


def test_the_rule_for_a_model_not_seen_gives_the_folder_of_each_seen(
        tmp_path):
    for name in FOLDERS:
        (tmp_path / name).mkdir()

    assert {model: inferred_family(str(tmp_path), model)
            for model in FAMILIES} == FAMILIES
    assert inferred_family(str(tmp_path), "NY512") == "NY"


def test_a_model_never_seen_built_is_compiled_by_the_rule_and_says_so(
        install):
    _put(install, "NX", "1.00", LIBRARY)
    _put(install, "NY", "1.21", LIBRARY)

    found = library(install, a("NY512", (1, 36)))

    assert found.imports == (_in(install, "NY", "1.21", LIBRARY),)
    assert "NY512" in found.inferred and "NY" in found.inferred
    assert "has not been seen" in found.inferred


def test_a_model_seen_built_is_not_said_to_be_inferred(install):
    assert library(install, a("NX1P2", (1, 40))).inferred is None


def test_a_model_no_family_folder_begins_has_no_library(install):
    with pytest.raises(Unwritten, match="NY512.*no family folder"):
        library(install, a("NY512", (1, 21)))


def test_a_family_the_install_lacks_has_no_library(install):
    with pytest.raises(Unwritten, match="no folder"):
        library(install, a("NX502", (1, 63)))


def test_a_function_package_adds_its_file_of_the_version_not_newer(install):
    found = library(install, a("NX102", (1, 37), "DBCon 2.03"))

    assert found.imports == (
        _in(install, "NX10", "1.37", LIBRARY),
        _in(install, "NX10", "DBCon", "2.00", "DBCon.cxif"))


@pytest.mark.parametrize("said", ["Robot 1.00", "DBCon 2.00,SECS 1.00",
                                  "DBCon"])
def test_packages_not_seen_built_have_no_library(install, said):
    with pytest.raises(Unwritten, match="function packages"):
        library(install, a("NX102", (1, 37), said))


def test_an_instruction_in_two_versions_is_renamed_only_where_seen(tmp_path):
    source = ("\tFUNCTION_BLOCK MC_GearIn\n\tEND_FUNCTION_BLOCK\n"
              "\tFUNCTION_BLOCK MC_GearIn2\n\tEND_FUNCTION_BLOCK\n"
              "FUNCTION_BLOCK CIPSend\nFUNCTION_BLOCK {x<1>} CIPSend2\n"
              "FUNCTION_BLOCK TON\nFUNCTION CONCAT2\n")
    for family, version in (("NX1P", "1.40"), ("NJ", "1.40")):
        _put(tmp_path, family, version, LIBRARY)
        _put(tmp_path, family, version, "MCE.cxif", text=source)

    seen = library(str(tmp_path), a("NX1P2", (1, 40))).renamed
    unseen = library(str(tmp_path), a("NJ501", (1, 40))).renamed

    assert seen == {"mc_gearin": "MC_GearIn2", "cipsend": None}
    assert unseen == {"mc_gearin": None, "cipsend": None}
