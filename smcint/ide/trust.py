"""Who may change what the task runs (SPEC D17).

The task runs an interpreter and the installed helper elevated, whenever
anything running as the user asks. If something that is not an
administrator can change either of them, the task is a way to become one
without a prompt. So before the task is registered, every file and folder
it runs from is asked two things: who owns it, and whom its access list
lets change it. Both have to be the system or its administrators.

This file decides, on plain data. smcint/ide/security.py reads that data
from Windows, and smcint/ide/install.py says which paths are asked.

Two kinds of path are told apart.

What is *kept* is run or loaded: the interpreter, its folder, its library,
the installed helper. Nobody else may have any right that changes it, and
an entry that only applies to what is created inside counts as well, since
what is created inside is loaded too.

What is *above* is every folder on the way down to those. It has to keep
the names below it in place: nobody else may rename, replace or re-secure
it, and nobody else may put a file into it, because the interpreter reads
a `pyvenv.cfg` from the folder above its own and takes the standard library
from where that file says. Making a folder there is let pass: every user
may make one in the root of a system drive, and a new folder beside the
path is not on it. Entries that only apply to what is created inside are
not read: what lies further down the path is asked for itself.
"""
from dataclasses import dataclass

SYSTEM = "S-1-5-18"
ADMINISTRATORS = "S-1-5-32-544"
TRUSTED_INSTALLER = ("S-1-5-80-956008885-3418522649-1831038044-1853292631"
                     "-2271478464")
# "Creator owner" and "owner rights" name nobody by themselves: what such
# an entry grants goes to whoever creates a thing here, or owns this one.
# Creating needs a right this check refuses to everybody else, and the owner
# is checked, so these two stand for accounts that have been looked at.
CREATOR_OWNER = "S-1-3-0"
OWNER_RIGHTS = "S-1-3-4"

OWNERS = frozenset({SYSTEM, ADMINISTRATORS, TRUSTED_INSTALLER})
TRUSTED = OWNERS | {CREATOR_OWNER, OWNER_RIGHTS}

ALLOWS = frozenset({0, 9})          # access allowed, and its callback form
DENIES = frozenset({1, 6, 10, 12})  # a denial takes rights away, at most
INHERIT_ONLY = 0x08

ADD_FILE = 0x0002
ADD_FOLDER = 0x0004
WRITE_EXTENDED = 0x0010
DELETE_CHILD = 0x0040
WRITE_ATTRIBUTES = 0x0100
DELETE = 0x0001_0000
WRITE_ACCESS_LIST = 0x0004_0000
WRITE_OWNER = 0x0008_0000
GENERIC_ALL = 0x1000_0000
GENERIC_WRITE = 0x4000_0000

CHANGES = (ADD_FILE | ADD_FOLDER | WRITE_EXTENDED | DELETE_CHILD
           | WRITE_ATTRIBUTES | DELETE | WRITE_ACCESS_LIST | WRITE_OWNER
           | GENERIC_ALL | GENERIC_WRITE)


@dataclass(frozen=True)
class Entry:
    """One entry of an access list. `sid` is None for a kind of entry whose
    account this check does not know how to find."""

    kind: int
    flags: int
    mask: int
    sid: str | None


@dataclass(frozen=True)
class Security:
    """Who owns a file or folder, and its access list. No list at all
    (`entries` None) is not an empty one: it lets everybody do everything."""

    owner: str
    entries: tuple | None


def objection(path, security, above=False):
    """Why this path cannot be trusted to stay as it is, or None."""
    if security.owner not in OWNERS:
        return ("%s is owned by %s, and an owner can give itself every "
                "right" % (path, security.owner))
    if security.entries is None:
        return "%s has no access list, so anybody may change it" % path
    for entry in security.entries:
        problem = _problem(entry, above)
        if problem:
            return "%s %s" % (path, problem)
    return None


def _problem(entry, above):
    if entry.kind in DENIES:
        return None
    if entry.kind not in ALLOWS:
        return ("has an access entry of a kind (%d) this check does not "
                "read" % entry.kind)
    if above and entry.flags & INHERIT_ONLY:
        return None
    rights = entry.mask & (CHANGES & ~ADD_FOLDER if above else CHANGES)
    if rights and entry.sid not in TRUSTED:
        return ("can be changed by %s (rights 0x%08x)"
                % (entry.sid, rights))
    return None


def first_objection(kept, above, read):
    """The first of these paths that cannot be trusted, as a sentence, or
    None. `read` gives a path's `Security`."""
    for paths, is_above in ((kept, False), (above, True)):
        for path in paths:
            problem = objection(path, read(path), is_above)
            if problem:
                return problem
    return None
