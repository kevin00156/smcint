"""discover: name every unit and the kind it counted as (SPEC 4.1, D7).

The diagnostic for "a unit never reached the disk". It lists the units with
the file each would be written to or the reason it gets none, what each
controller is, and then every other entity of the index that owns an entry:
those are the opaque payloads of SPEC 5.1, carried through an import and
otherwise not looked at.

It reads the project and writes nothing, and it does not need a sync folder.
"""
from collections import Counter

from smcint.project import controller
from smcint.project.errors import CodecError
from smcint.project.units import program_roots
from smcint.sync.outcome import WARNING, started
from smcint.sync.snapshot import Snapshot


def discover(project):
    snapshot = Snapshot(project)
    roots = [root.entity for root in program_roots(project.top)
             if not root.referenced]
    units = [{"unit": item.unit, "kind": item.kind, "synced": True,
              "path": item.path} for item in snapshot.items]
    units.extend({"unit": row["unit"], "kind": row["kind"], "synced": False,
                  "reason": row["reason"]} for row in snapshot.not_synced)
    outcome = started(
        snapshot, controllers=snapshot.controllers,
        models=[_model(project, entity) for entity in roots], units=units,
        total=sum(1 for _entity in project.top.walk()),
        by_kind=dict(Counter(row["kind"] for row in units)),
        opaque=_opaque(project, snapshot, roots))
    if len(snapshot.controllers) != 1:
        outcome.say(WARNING, "the project holds %d controller programs; "
                    "export and compare take a project with one"
                    % len(snapshot.controllers))
    for row in outcome.data["models"]:
        if row["model"] is None:
            outcome.say(WARNING, "%s does not say what controller it is"
                        % row["controller"])
    return outcome


def _model(project, entity):
    """What a controller is, from its payload.

    The index gives every controller the same subtype whatever it is
    (smcint/project/controller.py), so the subtype is never shown for one.
    """
    try:
        found = controller.decode(project.payload(entity) or b"")
    except CodecError:
        found = None
    return {"controller": entity.name,
            "model": found.model if found else None,
            "detail": found.detail if found else None,
            "version": "%d.%02d" % found.version if found else None,
            "entries": project.entries_of(entity)}


def _opaque(project, snapshot, roots):
    """Every entity with an entry that no synced unit was read from, but
    the controllers, which `models` lists."""
    read = {source for item in snapshot.items for source in item.sources}
    read.update(entity.id for entity in roots)
    return [{"type": entity.type, "subtype": entity.subtype,
             "name": entity.name, "entries": project.entries_of(entity)}
            for entity in project.top.walk()
            if project.entries_of(entity) and entity.id not in read]
