"""The fixture project files, and the payloads in them by kind.

Every test that says "for every fixture" gets its list here, so a fixture
added to tests/fixtures is covered without a test being edited.
"""
import os

import pytest

from smcint.project.container import open_container
from smcint.project.index import Project

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")
DEMO = os.path.join(ROOT, "demo", "demo.smc2")
DEMO_SOURCE = os.path.join(ROOT, "demo", "demo-source.xml")


def _project_files():
    found = []
    for folder, _dirs, files in os.walk(ROOT):
        found.extend(os.path.join(folder, name) for name in files
                     if name.endswith(".smc2"))
    return sorted(found)


FIXTURES = _project_files()

# One parameter per fixture, named by the file so a failure says which.
every_fixture = pytest.mark.parametrize(
    "path", FIXTURES, ids=[os.path.basename(path) for path in FIXTURES])


def open_project(path):
    return Project(open_container(path))


def payloads(path, type_, subtype=None):
    """The content of every entity of one type in a fixture."""
    project = open_project(path)
    found = []
    for entity in project.top.walk():
        if entity.type != type_ or subtype not in (None, entity.subtype):
            continue
        data = project.payload(entity)
        if data is not None:
            found.append(data)
    return found
