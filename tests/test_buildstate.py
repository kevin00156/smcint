"""The build results are taken away as the IDE takes them away.

`ide-saved.smc2` and `ide-imported.smc2` are one project before and after
the IDE's own import (tests/fixtures/README.md): what that import did to
the build results is what is asked of smcint here.
"""
import os
import re

from smcint.project import buildstate, units
from tests.projects import ROOT, open_project

SAVED = os.path.join(ROOT, "demo", "ide-saved.smc2")
IMPORTED = os.path.join(ROOT, "demo", "ide-imported.smc2")
RESULT = re.compile(r'<EntityBuildResult TrackingId="([^"]+)">.*?'
                    r"<HasResult>(\w+)</HasResult>", re.DOTALL)
ONE = (b'<R>\r\n  <EntityBuildResult TrackingId="%s">\r\n    <Result>true'
       b"</Result>\r\n    <HasResult>true</HasResult>\r\n"
       b"  </EntityBuildResult>\r\n</R>")


def controller(project):
    (root,) = [root for root in units.program_roots(project.top)
               if not root.referenced]
    return root.entity


def results(project):
    data = project.container.read(buildstate.entry_of(controller(project)))
    return dict(RESULT.findall(data.decode("utf-8")))


def test_the_entities_that_lose_their_result_are_the_ones_the_ide_s_lose():
    before, after = results(open_project(SAVED)), results(
        open_project(IMPORTED))
    lost = {identity for identity, has in before.items()
            if has == "true" and after.get(identity) == "false"}

    assert lost == buildstate.program_of(controller(open_project(SAVED))) \
        & set(before)
    assert 0 < len(lost) < len(before)


def test_the_entry_comes_out_as_the_ide_left_it_for_those_entities():
    project = open_project(SAVED)
    data = project.container.read(buildstate.entry_of(controller(project)))

    marked = buildstate.without_results(
        data, buildstate.program_of(controller(project)))

    theirs = results(open_project(IMPORTED))
    ours = dict(RESULT.findall(marked.decode("utf-8")))
    assert ours == {identity: theirs[identity] for identity in ours}


def test_the_program_is_the_units_their_data_and_what_they_compile_against():
    project = open_project(SAVED)
    program = buildstate.program_of(controller(project))
    by_type = {}
    for entity in project.top.walk():
        by_type.setdefault(entity.type, set()).add(
            entity.attributes["trackingId"])

    assert all(by_type[type_] <= program for type_ in (
        "Program", "FunctionBlock", "Function", "PouBody", "DataType",
        "ReferredLibraries", "CamEditor"))
    assert not any(by_type[type_] & program for type_ in (
        "Device", "NexTask", "TaskConfiguration", "AxisSettingEntity",
        "EventTable", "Solution"))


def test_only_the_named_entities_are_marked_and_nothing_else_is_touched():
    data = (ONE % b"a") + (ONE % b"b")

    marked = buildstate.without_results(data, {"b"})

    assert marked == (ONE % b"a") + (ONE % b"b").replace(
        b"<HasResult>true", b"<HasResult>false")


def test_an_entry_that_says_so_already_comes_back_as_it_was():
    data = buildstate.without_results(ONE % b"a", {"a"})

    assert buildstate.without_results(data, {"a"}) == data
