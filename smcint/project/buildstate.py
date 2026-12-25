"""The build results a project carries, and how to say they no longer hold.

A controller's entity owns an entry that lists, for the entities under it,
whether the last build left a result for each. The IDE's ordinary Build
goes by that list: opened on a project whose list gives every entity its
result, it compiles nothing and reports no error, whatever the payloads
hold by then. So whoever changes a payload behind the IDE's back has to
take the results away, or an engineer who builds and transfers gets the
program of the build before.

The IDE's own XML import does that to this entry, and how it does it is
what is done here: every entity of the program loses its result, the units
and their data and the libraries they are compiled against, whether the
import touched it or not; the entities of the configuration keep theirs.
That alone is enough: the same project with the same body changed and the
results taken away this way, and nothing else done to it, had its error
reported by the first Build.

Measured on Sysmac Studio 1.63, on a project file opened by path.
"""
import re

from smcint.project import units

SUFFIX = ".NexBuildResults"
TRACKING_ID = "trackingId"

# The children of a controller under which the program is: its units, its
# data, the libraries it references and its cam data.
_PROGRAM = ((units.GROUP, units.POUS), (units.GROUP, units.DATA),
            (units.REFERENCED, None), ("CamEditor", None))

_RESULT = re.compile(rb'<EntityBuildResult TrackingId="([^"]*)">.*?'
                     rb'</EntityBuildResult>', re.DOTALL)
_HAS = b"<HasResult>true</HasResult>"
_HAS_NOT = b"<HasResult>false</HasResult>"


def entry_of(controller):
    """The name of the entry that holds a controller's build results."""
    return controller.id + SUFFIX


def program_of(controller):
    """The tracking ids of every entity the controller's program is made
    of."""
    return {node.attributes.get(TRACKING_ID)
            for child in controller.children
            if any(child.type == type_ and subtype in (None, child.subtype)
                   for type_, subtype in _PROGRAM)
            for node in child.walk()}


def without_results(data, tracking_ids):
    """The entry with the entities of these tracking ids having no result.
    Nothing else in it is touched; an entry that says so already comes
    back as it was."""
    def marked(result):
        if result.group(1).decode("utf-8", "replace") not in tracking_ids:
            return result.group(0)
        return result.group(0).replace(_HAS, _HAS_NOT)
    return _RESULT.sub(marked, data)
