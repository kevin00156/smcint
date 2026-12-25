"""Names the compiler takes and the IDE's build refuses (SMC-5).

The compiler `check` asks is the IDE's own, but it is given generated
files, and the IDE refuses some names before compiling anything. Its build
then says only that a variable is wrong, with no unit and no line, so a
name is better refused here, where the file and the line are known.

Measured on Sysmac Studio 1.54 and 1.68, a variable of FB_Motor renamed and
the project built:

- KEYWORDS are the words of the IDE's own ST reader, as NexProgramming.dll
  of 1.68 lists them; a variable named with one, in any case, is refused
  ("預定義關鍵字不能作為變數名使用": STEP and ON were). RST is no keyword
  and was taken.
- A name may not begin with P_ nor end with an underscore, nor hold two
  underscores together: the IDE's sentence for names (IdentifierNameBasic
  Error), which it gave for P_Flag and for Flag_, and for a program named
  P_Comp. The sentence also forbids a first underscore; a VAR_EXTERNAL of
  the controller's own (`_CurrentTime`) has one, so externals are left out.
"""
import re

from smcint.sync import content

KEYWORDS = frozenset("""
TRUE FALSE AND NOT OR XOR MOD IF THEN ELSE ELSIF END_IF FOR TO BY END_FOR
REPEAT UNTIL END_REPEAT WHILE DO END_WHILE CASE OF END_CASE EXIT RETURN
FUNCTION FUNCTION_BLOCK OMRON_INSTRUCTION ACTION END_ACTION ARRAY AT
CONFIGURATION END_CONFIGURATION CONSTANT F_EDGE END_FUNCTION
END_FUNCTION_BLOCK INITIAL_STEP END_STEP PROGRAM WITH END_PROGRAM R_EDGE
READ_ONLY READ_WRITE RESOURCE ON END_RESOURCE RETAIN NON_RETAIN STEP STRUCT
END_STRUCT TASK TRANSITION FROM END_TRANSITION TYPE END_TYPE VAR END_VAR
VAR_INPUT VAR_IN_OUT VAR_OUTPUT VAR_EXTERNAL VAR_ACCESS VAR_GLOBAL VAR_TEMP
VAR_CONFIG BOOL INT DINT LINT UINT UDINT ULINT WORD DWORD LWORD REAL LREAL
BYTE SINT USINT STRING WSTRING DATE DATE_AND_TIME TIME TIME_OF_DAY
""".split())

EXTERNAL = "VAR_EXTERNAL"
_RULES = ((re.compile(r"P_", re.IGNORECASE), "begins with P_"),
          (re.compile(r".*_$"), "ends with an underscore"),
          (re.compile(r".*__"), "holds two underscores together"))


def problems(unit):
    """`(variable or None, problem)` for each name of the unit the IDE's
    build refuses; None stands for the unit's own name."""
    found = []
    name = unit.name.rpartition(content.NAMESPACE_SEPARATOR)[2]
    for why in _broken(name):
        found.append((None, "the IDE does not take a unit named %s: it %s"
                      % (name, why)))
    for variable in unit.variables:
        if variable.section == EXTERNAL:
            continue
        whys = _broken(variable.name)
        if variable.name.upper() in KEYWORDS:
            whys.append("is a keyword of its ST")
        for why in whys:
            found.append((variable, "the IDE does not take a variable "
                          "named %s: it %s" % (variable.name, why)))
    return found


def _broken(name):
    return [why for rule, why in _RULES if rule.match(name)]
