"""`smcint sim`: read, write and trace the variables of a running
simulation, through the simulator's OPC UA server (SPEC 4.1, 6.7).

    smcint sim read  LS1 Programs.Comp.p106.autoStep
    smcint sim write LS1=TRUE AI1=2000
    smcint sim trace --names names.txt --period 0.05 --duration 60
                     --out cycle.tsv

A name is the variable's as the server has it: a global variable by its
own name, a variable of a program as `Programs.<program>.<variable>`,
into function block instances with more dots (SPEC 9.1 F95). The work is
smcint/sim; this file is the command line and the record.
"""
import os

from smcint.cli.exits import EXIT_FAILED, EXIT_NO_IDE, EXIT_TIMEOUT, \
    EXIT_USAGE, Stop
from smcint.sim import client, trace, values, wire
from smcint.sync.outcome import INFO, Outcome

DEFAULT_TIMEOUT_S = 10.0


def add_to(commands, json_flag, seconds):
    command = commands.add_parser(
        "sim", help="read, write and trace the variables of a running "
                    "simulation, through the simulator's OPC UA server")
    actions = command.add_subparsers(dest="action", required=True,
                                     metavar="ACTION")
    read = _common(actions.add_parser(
        "read", help="the value of each variable named"), json_flag,
        seconds)
    _names(read)
    write = _common(actions.add_parser(
        "write", help="set each variable named to the value given, in the "
                      "type it already has"), json_flag, seconds)
    write.add_argument("pairs", nargs="+", metavar="NAME=VALUE",
                       help="TRUE or FALSE for a BOOL, a number, text, or "
                            "a JSON list for a whole array")
    traced = _common(actions.add_parser(
        "trace", help="record variables at a fixed period into a text "
                      "file, one row a sample"), json_flag, seconds)
    _names(traced)
    traced.add_argument("--period", metavar="SECONDS", type=seconds,
                        required=True, help="time between samples")
    traced.add_argument("--duration", metavar="SECONDS", type=seconds,
                        required=True, help="how long to record")
    traced.add_argument("--out", metavar="FILE", required=True,
                        help="the text file to write; an existing one "
                             "needs -y")
    traced.add_argument("--changes", action="store_true",
                        help="write a row only when a value differs from "
                             "the row before")
    traced.add_argument("-y", "--yes", action="store_true",
                        help="overwrite FILE when it exists")


def _common(command, json_flag, seconds):
    command.add_argument(
        "--endpoint", default=client.DEFAULT_ENDPOINT, metavar="URL",
        help="the simulator's OPC UA server, on this machine (default "
             "%(default)s)")
    command.add_argument(
        "--timeout", metavar="SECONDS", type=seconds,
        help="how long one request may take (default %g)"
             % DEFAULT_TIMEOUT_S)
    return json_flag(command)


def _names(command):
    command.add_argument("names", nargs="*", metavar="NAME",
                         help="a variable as the server names it")
    command.add_argument("--names", dest="names_file", metavar="FILE",
                         help="a file of names, one a line; # starts a "
                              "comment")


def run_read(run):
    names = _names_of(run.ns)
    with _session(run.ns) as session:
        results = session.read(names)
    problems = trace.refused(names, results)
    outcome = Outcome({"endpoint": run.ns.endpoint, "values": [
        {"name": name, "type": wire.TYPE_NAMES.get(result.variant.type_id),
         "value": values.native(result.variant)}
        for name, result in zip(names, results) if name not in problems],
        "unreadable": _rows(problems)})
    if problems:
        outcome.fail("could not be read: " + ", ".join(problems))
    return outcome


def run_write(run):
    pairs = [_pair(text) for text in run.ns.pairs]
    names = _once([name for name, _text in pairs])
    with _session(run.ns) as session:
        results = session.read(names)
        problems = trace.refused(names, results)
        wanted = []
        for (name, text), result in zip(pairs, results):
            if name in problems:
                continue
            try:
                wanted.append((name, values.parsed(text, result.variant)))
            except values.Unwritable as exc:
                problems[name] = str(exc)
        if problems:
            # Nothing is written while one of them cannot be: a half-set
            # group of inputs is a state of the machine nobody asked for.
            raise _Refused("nothing was written: " + "; ".join(
                "%s: %s" % item for item in problems.items()),
                {"endpoint": run.ns.endpoint, "unwritable": _rows(problems)})
        codes = session.write(wanted)
        after = session.read(names)
    rows = [{"name": name, "status": client.status_name(code),
             "value": values.native(back.variant) if back.variant else None}
            for (name, _variant), code, back in zip(wanted, codes, after)]
    outcome = Outcome({"endpoint": run.ns.endpoint, "written": rows})
    bad = [row["name"] for row in rows if row["status"] != "Good"]
    if bad:
        outcome.fail("the server did not take: " + ", ".join(
            "%(name)s (%(status)s)" % row for row in rows
            if row["status"] != "Good"))
    return outcome


def run_trace(run):
    ns = run.ns
    names = _names_of(ns)
    out = os.path.abspath(ns.out)
    if os.path.exists(out) and not ns.yes:
        question = "%s exists; overwrite it?" % out
        raise Stop(question, needs_input={"question": question,
                                          "arg": "yes"})
    with _session(ns) as session:
        try:
            counts = trace.trace(
                session, names, ns.period, ns.duration,
                lambda: open(out, "w", encoding="utf-8", newline="\n"),
                ns.changes)
        except trace.Unreadable as exc:
            raise Stop("nothing was recorded: %s" % exc) from exc
    outcome = Outcome(dict(counts, endpoint=ns.endpoint, out=out,
                           names=names, period=ns.period))
    if counts["missed"]:
        outcome.say(INFO, "%d periods had no sample, because a read was "
                    "still out when they came" % counts["missed"])
    if counts["interrupted"]:
        outcome.fail("interrupted after %g s; the file holds what was "
                     "recorded until then" % counts["seconds"])
    return outcome


class _Refused(Exception):
    def __init__(self, message, data):
        Exception.__init__(self, message)
        self.data = data


def answer(run, work):
    """Run one sim command, its failures turned into what the command line
    reports (SPEC 4.2)."""
    try:
        return work(run)
    except _Refused as exc:
        outcome = Outcome(exc.data)
        outcome.fail(str(exc))
        return outcome
    except client.Unreachable as exc:
        raise Stop(str(exc), code=EXIT_NO_IDE) from exc
    except client.TimedOut as exc:
        raise Stop(str(exc), code=EXIT_TIMEOUT) from exc
    except (client.SimError, wire.DecodeError) as exc:
        raise Stop(str(exc), code=EXIT_FAILED) from exc


def _session(ns):
    return client.Session.open(ns.endpoint, ns.timeout or DEFAULT_TIMEOUT_S)


def _names_of(ns):
    names = list(ns.names)
    if ns.names_file:
        try:
            with open(ns.names_file, encoding="utf-8-sig") as file:
                lines = file.read().splitlines()
        except OSError as exc:
            raise Stop("cannot read %s: %s" % (ns.names_file, exc.strerror),
                       code=EXIT_USAGE) from exc
        names += [line.split("#", 1)[0].strip() for line in lines]
    names = [name for name in names if name]
    if not names:
        raise Stop("name at least one variable, on the command line or "
                   "with --names FILE", code=EXIT_USAGE)
    return _once(names)


def _once(names):
    twice = sorted({name for name in names if names.count(name) > 1})
    if twice:
        raise Stop("named more than once: " + ", ".join(twice),
                   code=EXIT_USAGE)
    return names


def _pair(text):
    name, sign, value = text.partition("=")
    if not sign or not name.strip():
        raise Stop("%r is not NAME=VALUE" % text, code=EXIT_USAGE)
    return name.strip(), value


def _rows(problems):
    return [{"name": name, "problem": problem}
            for name, problem in problems.items()]
