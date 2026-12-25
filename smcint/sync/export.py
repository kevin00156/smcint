"""export: write the project out as text (SPEC 6.1).

One file per synced unit, and the files that are for reading only
(smcint/sync/exportonly.py). Nothing is removed unless asked. A file with
nothing behind it in the project is an *orphan* when the last export here
wrote it and nobody has touched it since; only that kind is ever deleted, and
only on request. A `.st` file that is not an orphan is somebody's new unit
waiting for an import, and so is a settings file that is not one
(smcint/sync/settingsfiles.py). A file for reading that somebody changed is
theirs, and since no command reads it, there is nothing to say about it.
"""
import os

from smcint.sync import exportonly, folder, settingsfiles
from smcint.sync.outcome import INFO, WARNING, started
from smcint.sync.snapshot import Snapshot, one_controller


def export(project, sync_dir, delete_orphans=False):
    snapshot = Snapshot(project)
    one_controller(snapshot)
    os.makedirs(sync_dir, exist_ok=True)
    synced = _encoded({item.path: item.text for item in snapshot.items})
    readable, placeholders = exportonly.gather(project, snapshot)
    readable = _encoded(readable)
    changed = _write_all(sync_dir, synced)
    also_changed = _write_all(sync_dir, readable)
    written = {**synced, **readable}
    orphans, waiting = _strays(sync_dir, written)
    deleted = orphans if delete_orphans else []
    for path in deleted:
        os.remove(folder.locate(sync_dir, path))
    kept = [path for path in orphans if path not in deleted]
    _remember(sync_dir, written, kept)
    outcome = started(snapshot, sync_dir=sync_dir, files=len(synced),
                      written=len(changed), export_only=len(readable),
                      settings=len(snapshot.settings.items),
                      export_only_written=len(also_changed),
                      placeholders=placeholders, orphans=kept,
                      deleted=deleted, waiting_for_import=waiting)
    _explain(outcome, kept, waiting, placeholders)
    return outcome


def _encoded(texts):
    return {path: text.encode("utf-8") for path, text in texts.items()}


def _write_all(sync_dir, files):
    """Write each file unless it already says this. Which were written?"""
    return [path for path, data in files.items()
            if _write(sync_dir, path, data)]


def _write(sync_dir, path, data):
    if folder.read_bytes(sync_dir, path) == data:
        return False
    folder.write_bytes(sync_dir, path, data)
    return True


def _strays(sync_dir, written):
    """The files with nothing behind them: orphans, and the files an
    import reads that are not.

    A file an import reads is looked for on disk, because one that was
    never exported matters: it is waiting for an import. A file for
    reading matters only if an export wrote it, so those are looked for in
    what the last export remembered.
    """
    cache = folder.read_cache(sync_dir)
    ours = {folder.key(path) for path in written}
    read = dict(folder.st_files(sync_dir))
    read.update((key, path) for key, (_kind, path)
                in settingsfiles.on_disk(sync_dir).files.items())
    orphans, waiting = [], []
    for key, path in sorted(read.items()):
        if key not in ours:
            (orphans if _untouched(sync_dir, cache, path)
             else waiting).append(path)
    orphans.extend(path for path in sorted(cache)
                   if folder.key(path) not in ours
                   and folder.key(path) not in read
                   and _untouched(sync_dir, cache, path))
    return orphans, waiting


def _untouched(sync_dir, cache, path):
    """Is the file there, and as the last export left it?"""
    data = folder.read_bytes(sync_dir, path)
    return data is not None and cache.get(path) == folder.digest(data)


def _remember(sync_dir, written, orphans):
    """Record what this export wrote, and the orphans it left in place.

    An orphan stays in the cache as it was, or the next export would take it
    for a file somebody added and never offer to delete it again.
    """
    cache = folder.read_cache(sync_dir)
    files = {path: folder.digest(data) for path, data in written.items()}
    files.update((path, cache[path]) for path in orphans)
    folder.write_cache(sync_dir, files)


def _explain(outcome, orphans, waiting, placeholders):
    if orphans:
        outcome.say(INFO, "%d file(s) have nothing behind them in the "
                    "project any more; --delete-orphans removes them"
                    % len(orphans))
    for path in waiting:
        outcome.say(WARNING, "%s has no unit behind it and was not written "
                    "by an export; it is waiting for an import" % path)
    for row in placeholders:
        outcome.say(WARNING, "%(path)s: %(problem)s" % row)
