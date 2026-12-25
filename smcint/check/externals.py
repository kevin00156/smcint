"""A unit's VAR_EXTERNAL lines against the global variables (SPEC D8, 6.4).

The compiler is given one unit at a time, with the unit's own word for
what each global variable is, and never sees the table of them. A unit
that calls a global variable a DINT compiles whether or not there is such
a variable and whatever its type. So this is checked here, before the
compiler is asked, and a unit that fails it is not compiled.

Type and CONSTANT are compared, the two the IDE's build has been seen to
refuse a difference in. RETAIN is not: a unit's line does not carry it,
and the IDE builds projects where the global variable has it (SPEC 9.1
F55).

A name the controller defines for itself (`_CurrentTime`) is in no table
of the project's. It is left to the compiler, which takes the unit's word
for it (SPEC 9.1 F55).
"""
from smcint.sync import content

EXTERNAL = "VAR_EXTERNAL"
SYSTEM_PREFIX = "_"


def mismatches(unit, global_variables, names):
    """`(variable, problem)` for each external variable of the unit that
    the global variables do not bear out."""
    found = []
    for variable, declared in _paired(unit, global_variables):
        if declared is None and not _system(variable):
            found.append((variable, "VAR_EXTERNAL %s names no global "
                          "variable" % variable.name))
        elif declared and not names.same(variable.type, declared.type):
            found.append((variable, "VAR_EXTERNAL %s is declared as %s, "
                          "and the global variable is a %s"
                          % (variable.name, variable.type, declared.type)))
        elif declared and variable.constant != declared.constant:
            found.append((variable, "VAR_EXTERNAL %s is %s, and the global "
                          "variable is %s" % (
                              variable.name, _constancy(variable),
                              _constancy(declared))))
    return found


def _constancy(variable):
    return "CONSTANT" if variable.constant else "not CONSTANT"


def unverified(unit, global_variables):
    """The external variables nothing here can vouch for: the names the
    controller defines."""
    return [variable.name
            for variable, declared in _paired(unit, global_variables)
            if declared is None and _system(variable)]


def has_any(unit):
    return any(variable.section == EXTERNAL for variable in unit.variables)


def _paired(unit, global_variables):
    table = {content.key(variable.name): variable
             for variable in global_variables.variables}
    return [(variable, table.get(content.key(variable.name)))
            for variable in unit.variables if variable.section == EXTERNAL]


def _system(variable):
    return variable.name.startswith(SYSTEM_PREFIX)
