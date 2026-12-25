"""Who may change what the helper's task runs (SPEC D17).

The task runs an interpreter and a copy of the helper, elevated, whenever
the user's own programs ask. `setup` registers it only if nothing but the
system and its administrators can change either. The access lists here are
the ones Windows 11 gives the folders named, entry for entry.
"""
import pytest

from smcint.ide.trust import Entry, Security, first_objection, objection

SYSTEM = "S-1-5-18"
ADMINS = "S-1-5-32-544"
INSTALLER = ("S-1-5-80-956008885-3418522649-1831038044-1853292631"
             "-2271478464")
USERS = "S-1-5-32-545"
SIGNED_IN = "S-1-5-11"
EVERYONE = "S-1-1-0"
SOMEBODY = "S-1-5-21-1111111111-2222222222-3333333333-1001"
CREATOR = "S-1-3-0"
PACKAGES = "S-1-15-2-1"

FULL, MODIFY, READ = 0x001F01FF, 0x001301BF, 0x001200A9
GENERIC_ALL, GENERIC_READ_RUN = 0x10000000, 0xA0000000
HERE, INSIDE, INSIDE_ONLY, INHERITED = 0x00, 0x03, 0x0B, 0x10


def allow(sid, mask, flags=HERE):
    return Entry(0, flags, mask, sid)


# The root of a system drive: anybody signed in may make a folder in it,
# and owns what they make there.
DRIVE = Security(INSTALLER, (
    allow(ADMINS, FULL, INSIDE), allow(SYSTEM, FULL, INSIDE),
    allow(USERS, READ, INSIDE), allow(SIGNED_IN, 0xE0010000, INSIDE_ONLY),
    allow(SIGNED_IN, 0x00000004)))

PROGRAM_FILES = Security(INSTALLER, (
    allow(INSTALLER, FULL), allow(INSTALLER, GENERIC_ALL, 0x0A),
    allow(SYSTEM, MODIFY), allow(SYSTEM, GENERIC_ALL, INSIDE_ONLY),
    allow(ADMINS, MODIFY), allow(ADMINS, GENERIC_ALL, INSIDE_ONLY),
    allow(USERS, READ), allow(USERS, GENERIC_READ_RUN, INSIDE_ONLY),
    allow(CREATOR, GENERIC_ALL, INSIDE_ONLY),
    allow(PACKAGES, READ), allow(PACKAGES, GENERIC_READ_RUN, INSIDE_ONLY)))

# An interpreter installed for all users, and a file in it.
INTERPRETER = Security(ADMINS, (
    allow(SYSTEM, FULL, INSIDE), allow(ADMINS, FULL, INSIDE),
    allow(USERS, READ, INSIDE)))
PROGRAM = Security(SYSTEM, (
    allow(SYSTEM, FULL, INHERITED), allow(ADMINS, FULL, INHERITED),
    allow(USERS, READ, INHERITED)))

# A folder a user made in the root of the drive, and one in their profile.
MADE_IN_THE_ROOT = Security(SOMEBODY, (
    allow(ADMINS, FULL, INHERITED | INSIDE),
    allow(SYSTEM, FULL, INHERITED | INSIDE),
    allow(USERS, READ, INHERITED | INSIDE),
    allow(SIGNED_IN, MODIFY, INHERITED | INSIDE)))
PROFILE = Security(SOMEBODY, (
    allow(SYSTEM, FULL, INSIDE), allow(ADMINS, FULL, INSIDE),
    allow(SOMEBODY, FULL, INSIDE)))


def test_an_interpreter_installed_for_all_users_may_be_run():
    assert objection("C:\\Python", INTERPRETER) is None
    assert objection("C:\\Python\\pythonw.exe", PROGRAM) is None


def test_a_folder_under_program_files_may_be_run_from():
    """What it inherits is what Program Files has, creator-owner entry
    and all."""
    assert objection("C:\\Program Files", PROGRAM_FILES) is None
    assert objection("C:\\Program Files", PROGRAM_FILES, above=True) is None


def test_the_root_of_the_drive_may_be_above_but_holds_nothing_to_run():
    assert objection("C:\\", DRIVE, above=True) is None
    assert SIGNED_IN in objection("C:\\", DRIVE)


@pytest.mark.parametrize("security", [MADE_IN_THE_ROOT, PROFILE])
@pytest.mark.parametrize("above", [False, True])
def test_what_a_user_owns_is_refused_by_its_owner(security, above):
    said = objection("C:\\Tools", security, above)

    assert said.startswith("C:\\Tools is owned by " + SOMEBODY)


def test_a_right_to_change_given_to_anybody_else_is_named_with_its_holder():
    lent = Security(ADMINS, INTERPRETER.entries
                    + (allow(SIGNED_IN, MODIFY, INHERITED | INSIDE),))

    said = objection("C:\\Tools\\Python", lent)

    assert said == ("C:\\Tools\\Python can be changed by %s "
                    "(rights 0x00010116)" % SIGNED_IN)


@pytest.mark.parametrize("right", [
    0x0002, 0x0004, 0x0010, 0x0040, 0x0100, 0x00010000, 0x00040000,
    0x00080000, 0x10000000, 0x40000000])
def test_every_right_that_changes_a_thing_counts(right):
    lent = Security(ADMINS, (allow(EVERYONE, READ | right),))

    assert EVERYONE in objection("C:\\Python", lent)


@pytest.mark.parametrize("right", [0x0001, 0x0008, 0x0020, 0x0080,
                                   0x00020000, 0x00100000, 0x80000000,
                                   0x20000000])
def test_reading_and_running_do_not(right):
    assert objection("C:\\Python", Security(
        ADMINS, (allow(EVERYONE, right),))) is None


def test_no_access_list_at_all_lets_everybody_in_and_is_refused():
    assert "no access list" in objection("C:\\Python",
                                         Security(ADMINS, None))
    assert objection("C:\\Python", Security(ADMINS, ())) is None


def test_what_is_only_handed_down_counts_for_what_is_run():
    """A file made in the library tomorrow is loaded too."""
    handed_down = Security(ADMINS, (allow(USERS, MODIFY, INSIDE_ONLY),))

    assert USERS in objection("C:\\Python\\Lib", handed_down)
    assert objection("C:\\", handed_down, above=True) is None


def test_above_others_may_make_a_folder_but_not_a_file():
    """The interpreter reads `pyvenv.cfg` from the folder above its own."""
    assert objection("C:\\", Security(INSTALLER, (
        allow(SIGNED_IN, READ | 0x0004),)), above=True) is None
    assert SIGNED_IN in objection("C:\\Tools", Security(ADMINS, (
        allow(SIGNED_IN, READ | 0x0002),)), above=True)


@pytest.mark.parametrize("right", [0x0040, 0x00010000, 0x00040000,
                                   0x00080000, 0x10000000, 0x40000000])
def test_above_nobody_else_may_replace_or_re_secure(right):
    assert EVERYONE in objection("C:\\Tools", Security(ADMINS, (
        allow(EVERYONE, READ | right),)), above=True)


def test_a_denial_grants_nothing_whoever_it_names():
    assert objection("C:\\Python", Security(ADMINS, (
        Entry(1, HERE, FULL, EVERYONE), allow(ADMINS, FULL)))) is None


@pytest.mark.parametrize("kind", [5, 11, 19, 200])
def test_an_entry_of_a_kind_nobody_can_read_is_refused(kind):
    said = objection("C:\\Python", Security(
        ADMINS, (Entry(kind, HERE, READ, None),)))

    assert "kind (%d)" % kind in said


def test_an_entry_that_grants_on_a_condition_is_read_as_granting():
    assert EVERYONE in objection("C:\\Python", Security(
        ADMINS, (Entry(9, HERE, MODIFY, EVERYONE),)))


def test_the_first_path_that_fails_is_the_one_reported():
    paths = {"C:\\Python": INTERPRETER, "C:\\Python\\Lib": MADE_IN_THE_ROOT,
             "C:\\": DRIVE}

    assert first_objection(["C:\\Python"], ["C:\\"], paths.get) is None
    assert first_objection(["C:\\Python", "C:\\Python\\Lib"], ["C:\\"],
                           paths.get).startswith("C:\\Python\\Lib is owned")
    assert SIGNED_IN in first_objection(["C:\\"], ["C:\\Python"], paths.get)
