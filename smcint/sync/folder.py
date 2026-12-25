"""The sync folder as it is on disk: its `.st` files, and the sync cache.

A path here is relative to the sync folder and uses `/`, as in the text tree
of SPEC 4.4 and in every record a command prints. Two paths are the same file
when they differ only by case, because on Windows they are.

`sync_cache.json` is what the last export here wrote, by path and digest. It
is local state (SPEC 4.4): it exists so that a file whose unit is gone can be
told from a file somebody added, and for nothing else (SPEC 6.1).
"""
import hashlib
import json
import os
import re

from smcint.sync.errors import TextError

EXTENSION = ".st"
CACHE = "sync_cache.json"
CACHE_VERSION = 1

_NOT_A_FILE_NAME = re.compile(r'[<>:"/\\|?*\x00-\x1f]|[. ]$|^$')


def key(path):
    return path.casefold()


def names_a_file(name):
    """Can a file of the text tree be called after this?"""
    return not _NOT_A_FILE_NAME.search(name)


def st_files(sync_dir):
    """Every `.st` file under the folder, as {key: path}."""
    found = {}
    for folder, _dirs, files in os.walk(sync_dir):
        relative = os.path.relpath(folder, sync_dir)
        parts = [] if relative == "." else relative.split(os.sep)
        for name in files:
            if name.endswith(EXTENSION):
                path = "/".join(parts + [name])
                found[key(path)] = path
    return found


def locate(sync_dir, path):
    return os.path.join(sync_dir, *path.split("/"))


def read_bytes(sync_dir, path):
    """The file's bytes, or None when there is no such file."""
    try:
        with open(locate(sync_dir, path), "rb") as handle:
            return handle.read()
    except FileNotFoundError:
        return None


def read_text(sync_dir, path):
    try:
        return read_bytes(sync_dir, path).decode("utf-8")
    except UnicodeDecodeError as exc:
        raise TextError(1, "the file is not UTF-8: %s" % exc) from exc


def write_bytes(sync_dir, path, data):
    target = locate(sync_dir, path)
    os.makedirs(os.path.dirname(target), exist_ok=True)
    with open(target, "wb") as handle:
        handle.write(data)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def read_cache(sync_dir):
    """What the last export here wrote, as {path: digest}.

    A cache that is missing or unreadable is an empty one. That errs towards
    keeping files: with nothing to say a file was ours, no file is an orphan.
    """
    try:
        with open(os.path.join(sync_dir, CACHE), encoding="utf-8") as handle:
            stored = json.load(handle)
    except (OSError, ValueError):
        return {}
    files = stored.get("files") if isinstance(stored, dict) else None
    return files if isinstance(files, dict) else {}


def write_cache(sync_dir, files):
    text = json.dumps({"version": CACHE_VERSION, "files": files},
                      ensure_ascii=False, indent=2, sort_keys=True)
    with open(os.path.join(sync_dir, CACHE), "w", encoding="utf-8",
              newline="\n") as handle:
        handle.write(text + "\n")


def stem(path):
    """The name a unit or settings file is called after."""
    return path.rpartition("/")[2].rpartition(".")[0]
