"""The IDE's own program, for the one thing the helper starts (SPEC 6.5).

A request names the project file to open and never the program to open it
with: the helper runs elevated on the word of a file its user can write
(SPEC D17), so what it starts is found where only an administrator can
have put it, in the entry the installer left in the machine's registry.
That is the entry smcint/installs.py reads as well. It is read again here
because the installed helper is this package alone (smcint/ide/install.py)
and can import nothing beside it.
"""
import ntpath
import os
import subprocess

from smcint.ide.errors import IdeError

KEY = r"SOFTWARE\OMRON\Sysmac Studio"
VALUE = "INSTALLPATH"
PROGRAM = "SysmacStudio.exe"


def folders():
    """The install folders the registry names, from each of its views."""
    import winreg
    found = []
    for view in (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, KEY, 0,
                                winreg.KEY_READ | view) as key:
                folder = winreg.QueryValueEx(key, VALUE)[0]
        except OSError:
            continue
        if isinstance(folder, str) and folder.strip():
            found.append(folder)
    return found


def path(registered=folders, is_file=os.path.isfile):
    """The IDE's program file."""
    for folder in registered():
        program = ntpath.join(ntpath.normpath(folder), PROGRAM)
        if is_file(program):
            return program
    raise IdeError("no Sysmac Studio is installed where the registry says "
                   "one is (HKLM\\%s, %s)" % (KEY, VALUE))


def start(project_file=None):
    """Start an IDE on this project file, or on no project, which leaves
    it on its start page; the process it is.

    The file is the program's one argument, handed over as an argument and
    never through a shell.
    """
    program = path()
    return subprocess.Popen(
        [program] + ([] if project_file is None else [project_file]),
        close_fds=True, cwd=ntpath.dirname(program)).pid
