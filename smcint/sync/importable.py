"""What a unit file has to say, beyond parsing, for an import to take it.

A file can parse and still declare something that no import could put into
the project as the text has it. Each rule here answers with the reason, or
with None. An import refuses such a unit by name and leaves the project's as
it is; the other units go on.

The rules are about the text alone and not about how it reaches the project,
so that a file is refused the same way whichever way the import goes: through
an open IDE (smcint/sync/plan.py), or by writing the project file.
"""
from smcint.sync import content, reading
from smcint.sync.folder import stem
from smcint.sync.content import key

ENABLE = ("EN", "BOOL")
ENABLE_OUT = ("ENO", "BOOL")


def refusal(unit, kind, path):
    """Why the unit this file declares cannot be imported, or None.

    `kind` and `path` are where the file lies in the text tree.
    """
    return (_misplaced(unit, kind, path) or _without_enable(unit)
            or _enable_out_elsewhere(unit))


def _misplaced(unit, kind, path):
    """A file is named after its unit and lies in the folder of its kind
    (SPEC 4.4). One that says otherwise would be sent as one unit and
    compared as another."""
    expected = (reading.KEYWORDS[kind], stem(path))
    declared = (unit.keyword, unit.name)
    if [key(part) for part in declared] == [key(part) for part in expected]:
        return None
    return ("the file declares %s %s, and its name and folder are those of "
            "%s %s" % (declared + expected))


def _without_enable(unit):
    """A function's first input is `EN : BOOL`: the IDE has it so in every
    function and adds it to one that comes without. A file that leaves it
    out could never compare the same as what an import made of it. It is
    not added here for the author, because the text is the source of truth
    and would still not say it."""
    if unit.keyword != content.FUNCTION:
        return None
    first = [(key(variable.name), key(variable.type))
             for variable in unit.variables
             if variable.section == content.INPUT][:1]
    if first == [tuple(key(part) for part in ENABLE)]:
        return None
    return ("the first input of a function is %s : %s, which the IDE adds "
            "by itself to one without; add the line '%s : %s;' to a "
            "VAR_INPUT section, ahead of every other input" % (ENABLE * 2))


def _enable_out_elsewhere(unit):
    """`ENO` is the author's to declare or not, but not to place: where a
    function has it, the IDE keeps it as the second pin, straight after
    `EN`, and moves one that is imported anywhere else. Pin order is
    compared, so a file with it elsewhere would never compare the same."""
    if unit.keyword != content.FUNCTION:
        return None
    pins = [(key(variable.name), key(variable.type))
            for variable in unit.variables if variable.section in content.PINS]
    wanted = tuple(key(part) for part in ENABLE_OUT)
    if all(name != wanted[0] for name, _type in pins) or pins[1:2] == [wanted]:
        return None
    return ("where a function declares %s it is %s : %s and its second pin, "
            "which is where the IDE puts it; move it to a VAR_OUTPUT section "
            "straight after the VAR_INPUT section that holds EN"
            % ((ENABLE_OUT[0],) + ENABLE_OUT))
