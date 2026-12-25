"""Units of the CPU rack that the project lacks, inserted by the IDE from
their files (SPEC 6.1).

The IDE inserts a unit by its model, after the units the rack has
(smcint/ide/rack.py), numbers it as the next and names it `N` and that
number (SPEC 9.1 F103). So a new unit's file can be made true only when it
says just that: the model, the next number, and that name. Everything is
checked here before the IDE is asked, the new units together, because one
that cannot go in leaves every unit after it with another number than its
file says.

What else a new unit's file says is not looked at here. The IDE gives the
unit what the model has, and a file that says otherwise then reads back as
other, and the import is not ok.
"""
from smcint.project import nxunit
from smcint.sync import settingsfiles, settingstext

_NAMED = "N%d"


def checked(news, items, rows=()):
    """{path: why} of every new unit that is refused, and the models of
    the rest in the order they go in. `news` are the files of the units
    the project lacks, each with `path` and `said`; `items` the settings
    the project has, and `rows` what of them has no file
    (smcint/sync/settingsfiles.py): a unit of the rack that has none is
    not among `items`, so with one the rack is not known in full and
    nothing is added to it."""
    folder = settingsfiles.FOLDERS[settingsfiles.RACK_UNIT]
    if any(row["path"].startswith(folder) for row in rows):
        return {new.path: "a unit the rack has could not be given a file, "
                "so which units it holds is not known in full; add the "
                "unit in Sysmac Studio" for new in news}, []
    have = [_number(item.content.nodes) for item in items
            if item.kind == settingsfiles.RACK_UNIT]
    if set(have) != set(range(1, len(have) + 1)):
        return {new.path: "the units the rack has are not numbered from 1 "
                "on as smcint has seen them, so where a new one would go "
                "is not known; add it in Sysmac Studio"
                for new in news}, []
    refused, numbered = {}, {}
    for new in news:
        try:
            numbered.setdefault(_new(new), []).append(new)
        except ValueError as exc:
            refused[new.path] = str(exc)
    models, number = [], len(have) + 1
    while len(numbered.get(number, ())) == 1:
        models.append(_value(numbered.pop(number)[0], nxunit.MODEL))
        number += 1
    for left in numbered.values():
        for new in left:
            refused[new.path] = (
                "it would be unit %s, and Sysmac Studio inserts a unit as "
                "the next after those the rack has, which is unit %d: add "
                "the units between with it, each once"
                % (_value(new, nxunit.NUMBER), number))
    # One refusal and the import does nothing (smcint/sync/plan.py), so
    # the units that could go in are not held back here for it.
    return refused, models


def _new(new):
    """The number a new unit's file gives it, or ValueError saying what
    the file lacks to be a unit the IDE can insert."""
    model, number = _value(new, nxunit.MODEL), _value(new, nxunit.NUMBER)
    if not settingsfiles.is_model(model):
        raise ValueError("a new unit's file must say its %s, as NX-OC4633, "
                         "and this one says %r" % (nxunit.MODEL, model))
    if not (number and number.isascii() and number.isdigit()
            and str(int(number)) == number and int(number) > 0):
        raise ValueError("a new unit's file must say its %s, a number from "
                         "1 on, and this one says %r"
                         % (nxunit.NUMBER, number))
    stem = new.path.rpartition("/")[2].rpartition(".")[0]
    wanted = _NAMED % int(number)
    if new.said.name != wanted or stem != wanted:
        raise ValueError(
            "Sysmac Studio names the unit it inserts as unit %s %s, and "
            "smcint does not yet rename one: name the file and its heading "
            "so, or add the unit in Sysmac Studio" % (number, wanted))
    return int(number)


def _value(new, name):
    found = [node.value for (path, _occurrence), node
             in settingstext.places(new.said.nodes).items()
             if path == (name,) and node.problem is None]
    return found[0] if len(found) == 1 else None


def _number(nodes):
    found = [node.value for (path, _occurrence), node
             in settingstext.places(nodes).items()
             if path == (nxunit.NUMBER,) and node.problem is None]
    return int(found[0]) if len(found) == 1 and found[0].isdigit() else None
