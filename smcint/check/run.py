"""check: the text, compiled by the vendor compiler with no IDE (SPEC 6.4).

Every run starts from nothing (SPEC D8). The text tree is read, everything
the compiler needs is written into a scratch folder, and each unit file
ends as one of three things:

- `ok`: the compiler took it;
- `error`: the compiler refused it, or smcint did before it for a
  VAR_EXTERNAL the global variables do not bear out, and a diagnostic
  says where;
- `unchecked`: a file the compiler needs could not be written, so nobody
  was asked. The row says why, and the run is not ok.

The order is forced by what each file is built on: the data types, then
the pins of every function block and function, then the units, several at
a time. A ladder unit is its declaration and the text of its inline boxes,
each box compiled on its own as the IDE compiles it within its rung; the
rest of its rungs is not compiled, and its row says so
(smcint/check/text.py). A step that fails leaves every unit behind it
`unchecked`: compiled against half a library, a unit fails for a reason
that is not its own.

`ok` is the compiler's word on one unit and no more than that. The IDE's
build checks more, before it calls the compiler.
"""
import os
import shutil
import tempfile
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace

from smcint.check import compiler, externals, generate, library, literals, \
    located, refused, text
from smcint.check.errors import Unwritten
from smcint.check.names import Names
from smcint.project import controller, units
from smcint.project.errors import CodecError
from smcint.reach.errors import TIMED_OUT
from smcint.sync import content
from smcint.sync.errors import SyncError
from smcint.sync.outcome import INFO, WARNING, started
from smcint.sync.snapshot import DATA_TYPES, GLOBAL_VARIABLES, PATHS, \
    Snapshot, one_controller

OK = "ok"
ERROR = "error"
UNCHECKED = "unchecked"
COMPILER = "compiler"
SMCINT = "smcint"
JOBS = 8
# The IDE versions whose compiler smcint's files were read off.
WRITTEN_AGAINST = ("1.63",)

TYPES = "Types"
UNITS = "Units"
SOURCE = ".cxif2"
UNIT = ".cxil2"
COMPILED = ".cxip"
MANIFEST = "manifest.txt"


class NoCompiler(Exception):
    """The install's compiler is not one `check` can use (SPEC 6.6)."""


@dataclass(frozen=True)
class Shared:
    """What every unit is compiled against. `callables` is `(unit, source)`
    for each function block and function, the source None for one with no
    file, in the order their pins are given to the compiler."""

    library: object
    names: Names
    types: tuple
    callables: tuple
    structures: literals.Structures


class Checking:
    """The units asked about, and what has been found of each so far."""

    def __init__(self, sources):
        self.sources = list(sources)
        self.rows = {}
        self.diagnostics = []
        self.blocked = []
        self.timed_out = False
        self.unverified = []
        self.inferred = None

    def settle(self, path, kind, name, result, reason=None):
        self.rows[path] = {"unit": name, "kind": kind, "path": path,
                           "result": result, "reason": reason}

    def found(self, source, result, reason=None):
        self.settle(source.path, source.kind, source.name, result, reason)

    def open(self):
        return [source for source in self.sources
                if source.path not in self.rows]

    def leave(self, reason):
        """Nothing more can be checked, for this reason."""
        for source in self.open():
            self.found(source, UNCHECKED, reason)

    def report(self, path, line, message=None, code=None, source=COMPILER):
        self.diagnostics.append({
            "file": path, "line": line, "column": None, "code": code,
            "message": message, "source": source})


def check(project, sync_dir, install, only=(), jobs=None, timeout=None,
          keep=False, compile_file=compiler.compile_file):
    """Check the text in `sync_dir` against `project`; the outcome.

    `install` is the Sysmac Studio whose compiler and libraries are used
    (smcint/installs.py). `only` narrows the units compiled to those
    named; everything they are compiled against is generated all the
    same. `keep` leaves the scratch folder behind and names it.
    """
    snapshot = Snapshot(project)
    one_controller(snapshot)
    said = text.read(snapshot, sync_dir)
    if not (said.units or said.broken or said.texts):
        raise SyncError("%s holds no file of the text tree, so there is "
                        "nothing to check" % sync_dir)
    state = Checking(_chosen(said, only))
    _unreadable(state, said, only)
    folder = tempfile.mkdtemp(prefix="smcint-check-")
    try:
        _checked(state, project, snapshot, said, install, folder,
                 lambda name: compile_file(install.compiler, folder, name,
                                           timeout), jobs or JOBS)
    finally:
        if not keep:
            shutil.rmtree(folder, ignore_errors=True)
    return _outcome(state, snapshot, said, sync_dir, install,
                    folder if keep else None)


def _checked(state, project, snapshot, said, install, folder, cc, jobs):
    try:
        shared = _shared(project, snapshot, said, install)
        state.inferred = shared.library.inferred
        _self_test(install, shared, folder, cc)
        _unread(state)
        _externals(state, said, shared.names)
        _refused(state)
        if _types(state, said, shared, folder, cc) \
                and _pins(state, shared, folder, cc):
            _units(state, shared, folder, cc, jobs)
    except Unwritten as exc:
        state.leave(str(exc))
    except compiler.CompilerFailed as exc:
        state.timed_out = state.timed_out or exc.timed_out
        state.leave(str(exc))


def _chosen(said, only):
    """The unit files to compile: all, or the ones named."""
    if not only:
        return said.units
    wanted = {content.key(name) for name in only}
    known = {content.key(name) for source in said.units
             for name in (source.name, source.unit.name)}
    known.update(content.key(broken.name) for broken in said.broken)
    missing = sorted(name for name in only if content.key(name) not in known)
    if missing:
        raise SyncError("no unit file is the text of %s; the units are: %s"
                        % (", ".join(missing), ", ".join(
                            sorted(source.name for source in said.units))))
    return [source for source in said.units
            if wanted & {content.key(source.name),
                         content.key(source.unit.name)}]


def _unreadable(state, said, only):
    """A file that does not read is reported where it stops reading. A
    unit file among them is a unit not checked."""
    wanted = {content.key(name) for name in only}
    for broken in said.broken:
        state.report(broken.path, broken.line, broken.problem,
                     source=SMCINT)
        if broken.kind in PATHS:
            state.blocked.append("%s does not read" % broken.path)
        elif not wanted or content.key(broken.name) in wanted:
            state.settle(broken.path, broken.kind, broken.name,
                         UNCHECKED,
                         "line %d: %s" % (broken.line, broken.problem))


def _shared(project, snapshot, said, install):
    root = next(root for root in units.program_roots(project.top)
                if not root.referenced)
    try:
        found = controller.decode(project.payload(root.entity) or b"")
    except CodecError as exc:
        raise Unwritten(str(exc)) from exc
    if DATA_TYPES not in said.listings:
        raise Unwritten("%s, and every unit is compiled against the data "
                        "types" % said.unread[DATA_TYPES])
    callables = text.callable_units(project, snapshot, said)
    types = said.listings[DATA_TYPES].types + text.library_types(project)
    names = Names(
        [content.qualified(type_.namespace, type_.name) for type_ in types]
        + [content.qualified(unit.namespace, unit.name)
           for unit, _source in callables])
    return Shared(library.library(install.path, found), names, types,
                  tuple(generate.users_last(callables, names)),
                  literals.Structures(types))


def _self_test(install, shared, folder, cc):
    """On an install smcint was not written against, see first that its
    compiler takes a unit of smcint's own (SPEC 6.6)."""
    if (install.version or "").startswith(
            tuple(version + "." for version in WRITTEN_AGAINST)):
        return
    probe = content.Unit(
        keyword=content.FUNCTION_BLOCK, name="smcint_self_test",
        returns=None, namespace="", using=(), body="Count := Count + 1;",
        variables=(content.Variable("Count", "DINT", "VAR"),))
    names = Names(())
    files = {
        "SelfTypes" + SOURCE: generate.types_file(
            (), names, _head("SelfTypes", shared.library.imports)).text,
        "LV_self" + UNIT: generate.declaration(
            probe, "LV_self", names, "SelfTypes" + COMPILED).text,
        "Self" + UNIT: generate.body(probe, "LV_self", names,
                                     "LV_self" + UNIT).text}
    try:
        for name, written in files.items():
            _write(folder, name, written)
        refused = [message for name in ("SelfTypes" + SOURCE, "Self" + UNIT)
                   for message in cc(name)]
    except compiler.NotStarted as exc:
        # Not the version's doing: nothing was asked.
        raise NoCompiler(str(exc)) from exc
    except compiler.CompilerFailed as exc:
        raise NoCompiler(_strange(install, str(exc))) from exc
    if refused:
        raise NoCompiler(_strange(install, ", ".join(
            "%s:%d: %s" % (message.file, message.line, message.code)
            for message in refused)))


def _strange(install, said):
    version = ("version " + install.version if install.version
               else "of a version smcint cannot read")
    return ("the Sysmac Studio in %s is %s; smcint was written "
            "against %s, and this one's compiler does not take smcint's "
            "own test unit: %s" % (install.path, version,
                                   ", ".join(WRITTEN_AGAINST), said))


def _unread(state):
    """A unit with nothing to compile, a ladder unit whose boxes could not
    be read, is not checked, and its row says why (smcint/check/text.py).
    No line of its file is wrong: it is no diagnostic."""
    for source in state.open():
        if not source.pieces:
            state.found(source, UNCHECKED, source.untold)


def _externals(state, said, names):
    for source in state.open():
        if not externals.has_any(source.unit):
            continue
        if GLOBAL_VARIABLES not in said.listings:
            state.found(source, UNCHECKED, "%s, and the unit has external "
                        "variables" % said.unread[GLOBAL_VARIABLES])
            continue
        table = said.listings[GLOBAL_VARIABLES]
        state.unverified.extend(externals.unverified(source.unit, table))
        wrong = externals.mismatches(source.unit, table, names)
        for variable, problem in wrong:
            state.report(source.path, located.variable_line(
                source.text, variable.name), problem, source=SMCINT)
        if wrong:
            state.found(source, ERROR, "%d external variable(s) do not "
                        "match the global variables; not compiled"
                        % len(wrong))


def _head(name, imports):
    return [generate.output("CXIP", name + COMPILED)] + [
        generate.imported(path) for path in imports]


def _types(state, said, shared, folder, cc):
    """Build the library of data types. Did the compiler take it?"""
    written = generate.types_file(shared.types, shared.names,
                                  _head(TYPES, shared.library.imports))
    _write(folder, TYPES + SOURCE, written.text)
    messages = cc(TYPES + SOURCE)
    for message in messages:
        name, member = written.lines.get(message.line, (None, None))
        line = name and located.type_line(
            said.texts.get(DATA_TYPES, ""), name.rpartition(
                content.NAMESPACE_SEPARATOR)[2], member)
        state.report(
            PATHS[DATA_TYPES] if line else None, line,
            None if line else "in the data types, at %s" % (
                name or "nothing the text holds"), message.code)
    if messages:
        state.blocked.append("the data types do not compile")
        state.leave("the data types do not compile, and every unit is "
                    "compiled against them")
    return not messages


def _pins(state, shared, folder, cc):
    """Build the library of every callable unit's pins. Did the compiler
    take it?"""
    listed = [generate.imported(TYPES + COMPILED)]
    for number, (unit, _source) in enumerate(shared.callables, start=1):
        name = "Pins_%04d%s" % (number, SOURCE)
        _write(folder, name, generate.signature(unit, shared.names))
        listed.append(generate.imported(name))
    _write(folder, UNITS + SOURCE, generate.EOL.join(
        [generate.output("CXIP", UNITS + COMPILED)] + listed + [""]))
    messages = cc(UNITS + SOURCE)
    for message in messages:
        _pin_error(state, shared, message)
    if messages:
        state.leave("the pins of a function block or function do not "
                    "compile, and whatever calls it cannot be compiled")
    return not messages


def _pin_error(state, shared, message):
    stem = os.path.basename(message.file)[:-len(SOURCE)]
    number = int(stem[5:]) if stem.startswith("Pins_") else 0
    unit, source = shared.callables[number - 1] if number else (None, None)
    where = "in the pins of %s, as the units that call it see them" % (
        unit.name if unit else "a function block or function")
    state.report(source.path if source else None, None, where, message.code)
    if source is not None and source.path not in state.rows:
        state.found(source, ERROR, where)
    else:
        state.blocked.append(where)


def _refused(state):
    for source in state.open():
        found = refused.problems(source.unit)
        for variable, problem in found:
            line = (located.variable_line(source.text, variable.name)
                    if variable else located.header_line(source.text))
            state.report(source.path, line, problem, source=SMCINT)
        if found:
            state.found(source, ERROR, "%d name(s) the IDE does not take; "
                        "not compiled" % len(found))


def _units(state, shared, folder, cc, jobs):
    """Every unit left, each piece of each one a file of its own, several
    at a time (smcint/check/text.py)."""
    waiting = list(enumerate(state.open(), start=1))
    _write(folder, MANIFEST, "".join(
        "%04d %s\n" % (number, source.path) for number, source in waiting))
    with ThreadPoolExecutor(max_workers=max(1, jobs)) as pool:
        asked = [(source, _asked(pool, source, number, shared, folder, cc))
                 for number, source in waiting]
        for source, answers in asked:
            _settled(state, source, [answer.result() for answer in answers])


def _asked(pool, source, number, shared, folder, cc):
    """The unit's declaration file written, and the compiler asked about
    each piece: what will come of each, as `(failed, diagnostics)`."""
    stem = "LV_%04d" % number
    try:
        declared = generate.declaration(
            source.unit, stem, shared.names, UNITS + COMPILED,
            shared.library.renamed, shared.structures)
        wrapped = [generate.body(
            replace(source.unit, body=piece.text), stem, shared.names,
            stem + UNIT, pad=declared.text.count(generate.EOL))
            for piece in source.pieces]
    except Unwritten as exc:
        return [pool.submit(lambda failure=exc: (failure, []))]
    _write(folder, stem + UNIT, declared.text)
    return [pool.submit(_piece, source, piece, declared, body,
                        "POU_%04d_%03d%s" % (number, part, UNIT), folder, cc)
            for part, (piece, body) in enumerate(
                zip(source.pieces, wrapped), start=1)]


def _piece(source, piece, declared, wrapped, name, folder, cc):
    _write(folder, name, wrapped.text)
    try:
        messages = cc(name)
    except compiler.CompilerFailed as exc:
        return exc, []
    return None, [_placed(source, piece, message, declared, wrapped)
                  for message in messages]


def _settled(state, source, answers):
    """What the answers about a unit's pieces make of it. A piece nobody
    could ask about leaves the unit unchecked; an error in the declaration
    file, which every piece includes, is one error, however many say it."""
    failed = [failure for failure, _found in answers if failure is not None]
    found = list(dict.fromkeys(row for _failure, rows in answers
                               for row in rows))
    state.timed_out = state.timed_out or any(
        getattr(failure, "timed_out", False) for failure in failed)
    if failed:
        state.found(source, UNCHECKED, str(failed[0]))
        return
    state.found(source, ERROR if found else OK, source.untold)
    for line, message, code in found:
        state.report(source.path, line, message, code)


def _placed(source, piece, message, declared, wrapped):
    """A compiler message as `(line, message, code)` of the unit's file.

    The piece was put below every line of the declaration file, so the
    number alone says which of the two the compiler means (SPEC 9.1 F56).
    """
    if message.line >= wrapped.first:
        return (located.piece_line(piece, message.line - wrapped.first + 1),
                None, message.code)
    variable = declared.lines.get(message.line)
    if variable is None:
        return (None, "in the unit's declarations, at no variable of the "
                "text", message.code)
    return (located.variable_line(source.text, variable),
            "in the declaration of %s" % variable, message.code)


def _write(folder, name, written):
    with open(os.path.join(folder, name), "w", encoding="utf-8",
              newline="") as handle:
        handle.write(written)


def _outcome(state, snapshot, said, sync_dir, install, kept):
    rows = list(state.rows.values())
    count = {result: sum(row["result"] == result for row in rows)
             for result in (OK, ERROR, UNCHECKED)}
    outcome = started(
        snapshot, sync_dir=sync_dir, compiler=install.compiler,
        checked=count[OK], errors=count[ERROR], unchecked=count[UNCHECKED],
        units=rows, diagnostics=state.diagnostics)
    if kept:
        outcome.data["scratch"] = kept
    for path in said.strays:
        outcome.say(WARNING, "%s is in no place of the text tree and was "
                    "not checked" % path)
    if state.inferred:
        outcome.say(WARNING, state.inferred)
    if state.unverified:
        outcome.say(INFO, "external variables the controller defines are "
                    "taken at the unit's word: %s"
                    % ", ".join(sorted(set(state.unverified))))
    if count[ERROR]:
        outcome.say(INFO, "the compiler stops at the first error of a "
                    "unit, or of a ladder unit's inline box; one with an "
                    "error may hold more")
    outcome.say(INFO, "ok is the vendor compiler taking a unit's text; the "
                "IDE's build checks more, and `build` is its verdict")
    for result, said_so in ((ERROR, "%d unit(s) have an error: %s"),
                            (UNCHECKED, "%d unit(s) were not checked: %s")):
        named = [row["unit"] for row in rows if row["result"] == result]
        if named:
            outcome.fail(said_so % (len(named), ", ".join(named)),
                         TIMED_OUT if state.timed_out else None)
    for problem in state.blocked:
        outcome.fail(problem)
    return outcome
