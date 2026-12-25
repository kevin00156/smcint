"""The Sysmac Studio installs on this machine (SPEC 6.6).

An install is found where its installer wrote down that it put it: the
value `INSTALLPATH` of `SOFTWARE\\OMRON\\Sysmac Studio`, which is there in the
64-bit view of the registry, in the 32-bit one, or in both, naming one folder
or two.

Its version is read from the IDE's program file and not from the registry:
an upgrade leaves the entry of the version it upgraded from as it was, and
adds one of its own under another product's name.
"""
import ctypes
import ntpath
import os
from dataclasses import dataclass

KEY = r"SOFTWARE\OMRON\Sysmac Studio"
VALUE = "INSTALLPATH"
IDE = "SysmacStudio.exe"
# Where in an install the compiler is, and the same written as Windows does.
COMPILER_PARTS = ("builder2", "nexcc.exe")
COMPILER = ntpath.join(*COMPILER_PARTS)


@dataclass(frozen=True)
class Install:
    """One install. `ide` and `compiler` are the two programs smcint
    starts, each None when it is not where this version of smcint knows
    it to be; `version` is the IDE's own, None without the IDE."""

    path: str
    version: str | None
    ide: str | None
    compiler: str | None


def installs(folders=None, is_file=os.path.isfile, version_of=None,
             paths=os.path):
    """Every install, in the order the registry gives them.

    The arguments are the questions asked of the machine, its way of
    writing a path the last, for a caller that has another machine in
    mind.
    """
    folders = registered if folders is None else folders
    version_of = file_version if version_of is None else version_of
    found = {}
    for folder in folders():
        found.setdefault(paths.normcase(paths.normpath(folder)), folder)
    return [_install(paths.normpath(folder), is_file, version_of, paths)
            for folder in found.values()]


def _install(folder, is_file, version_of, paths):
    ide, compiler = (path if is_file(path) else None
                     for path in (paths.join(folder, IDE),
                                  paths.join(folder, *COMPILER_PARTS)))
    return Install(path=folder, version=version_of(ide) if ide else None,
                   ide=ide, compiler=compiler)


def registered():
    """The folders the registry names, from each of its two views."""
    # Imported here: the module exists on Windows only, and a machine
    # without it has no install to find.
    try:
        import winreg
    except ImportError:
        return []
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


class _FixedInfo(ctypes.Structure):
    _fields_ = [(name, ctypes.c_uint32) for name in (
        "signature", "struct_version", "file_high", "file_low",
        "product_high", "product_low", "flags_mask", "flags", "os", "type",
        "subtype", "date_high", "date_low")]


def file_version(path):
    """A program file's version as `1.63.0.64007`, or None when the file
    carries none or the machine, not being Windows, cannot read it."""
    if os.name != "nt":
        return None
    api = ctypes.WinDLL("version", use_last_error=True)
    size = api.GetFileVersionInfoSizeW(ctypes.c_wchar_p(path), None)
    if not size:
        return None
    data = ctypes.create_string_buffer(size)
    if not api.GetFileVersionInfoW(ctypes.c_wchar_p(path), 0, size, data):
        return None
    info, length = ctypes.POINTER(_FixedInfo)(), ctypes.c_uint()
    if not api.VerQueryValueW(data, ctypes.c_wchar_p("\\"),
                              ctypes.byref(info), ctypes.byref(length)) \
            or not length.value:
        return None
    high, low = info.contents.file_high, info.contents.file_low
    return "%d.%d.%d.%d" % (high >> 16, high & 0xFFFF, low >> 16,
                            low & 0xFFFF)
