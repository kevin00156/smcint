"""The controller's own library: which of the install's files a project is
compiled against (SPEC 6.4, 9.1 F52).

The install holds one folder for each family of controller and, in it, one
for each unit version that changed the instructions. Which folder the IDE
takes for a project was read off its builds, and only for what those
builds were of: five models, and one function package. Any other model
is given a family by the rule those five obey, and the library says so;
only a model no family folder fits is refused, and `check` then checks
nothing: compiled against a library that is not the controller's, a unit
passes or fails for no reason of its own.

The files are read where the install put them and never copied.
"""
import os
import re
from dataclasses import dataclass

from smcint.check.errors import Unwritten

ROOT = os.path.join("builder2", "CxIF")
LIBRARY = "libNXPOU_kaizen.cxip"
SOURCE = ".cxif"
# The family folder for each model the IDE has been seen to build.
# Each is the longest folder name of the install's that begins the
# model's name, and a model not seen is given its folder by that rule
# (SPEC 9.1 F52, F78).
FAMILIES = {"NX1P2": "NX1P", "NJ501": "NJ", "NX102": "NX10",
            "NX502": "NX502", "NX701": "NX7"}
# The function packages seen, by the name the controller's settings give.
PACKAGES = {"DBCon": "DBCon.cxif"}
# An instruction the controller has in two versions, the later one named
# with a 2 at the end, is declared under the later name by the IDE where
# this was seen: these two, in a project for this library. For any other
# such pair, or another library, which name the IDE takes is not known.
RENAMED_IN = {("NX1P", (1, 40)): ("MC_GearIn", "MC_GearInPos")}

_VERSION = re.compile(r"(\d+)\.(\d+)$")
_PACKAGE = re.compile(r"(\w+) (\d+)\.(\d+)$")
_BLOCK = re.compile(r"^\s*FUNCTION_BLOCK\s+(?:\{[^}]*\}\s*)*(\w+)",
                    re.MULTILINE)


@dataclass(frozen=True)
class Library:
    """`imports` are the files a project's types are built on, the
    controller's library first. `renamed` is, by lower-case name, each
    instruction that has a second version: the name the IDE declares it
    by, or None where that has not been seen. `inferred` says how the
    folder was chosen for a model the IDE has not been seen to build, and
    is None for one it has."""

    imports: tuple
    renamed: dict
    inferred: str | None = None


def library(install, controller):
    """The library for this controller in this install, or `Unwritten`."""
    family = FAMILIES.get(controller.model)
    inferred = None
    if family is None:
        family = inferred_family(os.path.join(install, ROOT),
                                 controller.model)
        inferred = (
            "the project is for a %s, which the IDE has not been seen to "
            "build; it is compiled against the library in %s, the longest "
            "family folder whose name begins the model's, as for: %s"
            % (controller.model, family, ", ".join(sorted(FAMILIES))))
    home = os.path.join(install, ROOT, family)
    version = _at_most(home, controller.version)
    folder = os.path.join(home, "%d.%02d" % version)
    imports = [_existing(os.path.join(folder, LIBRARY))]
    imports.extend(_packages(home, controller.packages))
    return Library(tuple(imports), _renamed(folder, family, version),
                   inferred)


def inferred_family(root, model):
    """The longest folder name in `root` that begins `model`."""
    try:
        names = [name for name in os.listdir(root)
                 if os.path.isdir(os.path.join(root, name))]
    except OSError as exc:
        raise Unwritten("the install has no folder %s" % root) from exc
    fitting = [name for name in names if model.startswith(name)]
    if not fitting:
        raise Unwritten(
            "the project is for a %s, and no family folder of the install "
            "begins its name: %s" % (model, ", ".join(sorted(names))))
    return max(fitting, key=len)


def _versions(folder):
    try:
        entries = os.listdir(folder)
    except OSError as exc:
        raise Unwritten("the install has no folder %s" % folder) from exc
    return sorted((int(match.group(1)), int(match.group(2)))
                  for match in map(_VERSION.match, entries) if match)


def _at_most(folder, wanted):
    """The newest version in the folder that is not newer than wanted."""
    older = [version for version in _versions(folder) if version <= wanted]
    if not older:
        raise Unwritten("%s holds no library as old as version %d.%02d"
                        % ((folder,) + tuple(wanted)))
    return older[-1]


def _existing(path):
    if not os.path.isfile(path):
        raise Unwritten("the install has no %s" % path)
    return path


def _packages(home, said):
    if said is None:
        return []
    match = _PACKAGE.match(said)
    if match is None or match.group(1) not in PACKAGES:
        raise Unwritten(
            "the controller has the function packages %r, and what the IDE "
            "compiles for that has not been seen; it has been for one "
            "package of: %s" % (said, ", ".join(sorted(PACKAGES))))
    name = match.group(1)
    folder = os.path.join(home, name)
    version = _at_most(folder, (int(match.group(2)), int(match.group(3))))
    return [_existing(os.path.join(folder, "%d.%02d" % version,
                                  PACKAGES[name]))]


def _renamed(folder, family, version):
    blocks = set()
    for name in os.listdir(folder):
        if name.endswith(SOURCE):
            with open(os.path.join(folder, name), encoding="utf-8",
                      errors="replace") as handle:
                blocks.update(_BLOCK.findall(handle.read()))
    seen = RENAMED_IN.get((family, version), ())
    return {name.casefold(): (name + "2" if name in seen else None)
            for name in blocks if name + "2" in blocks}
