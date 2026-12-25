"""What the IDE last found invalid in a project (SPEC 9.1 F81, F86).

The IDE writes, on every save, the entities it holds to be invalid beside
the project's index: `<solution id>.ValidationResults`, a list of ids. An
axis whose values the IDE cannot work with is named there and nowhere
else; it builds, and the IDE says nothing of it unless asked. The list is
what the IDE knew when it saved: an entity it took for valid before is not
looked at again by opening and saving (F86).
"""
import re

from smcint.project.errors import CodecError

SUFFIX = ".ValidationResults"
_LIST = re.compile(r"<InvalidEntityIds\b[^>]*?(?:/>|>(.*?)</InvalidEntityIds>)",
                   re.S)
_ID = re.compile(r"<(?:\w+:)?guid>([^<]*)</(?:\w+:)?guid>")


def invalid(project):
    """The ids of the entities the IDE last found invalid; None when the
    project holds no such list."""
    name = project.container.solution_id + SUFFIX
    if name not in project.container.names():
        return None
    text = project.container.read(name).decode("utf-8-sig", "replace")
    found = _LIST.search(text)
    if found is None:
        raise CodecError("%s holds no list of invalid entities" % name)
    return _ID.findall(found.group(1) or "")
