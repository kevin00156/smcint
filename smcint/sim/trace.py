"""Recording variables at a fixed period into a text file (SPEC 6.7).

    # smcint sim trace, period 0.05 s, started 2026-12-04T03:12:00+00:00
    time_s	LS1	SV6	Programs.Comp.p106.servo.ActPos
    0.000	FALSE	FALSE	0.0
    0.050	TRUE	FALSE	0.0

One read of every name per period, all in one request, so that the values
of a row are of one moment of the server. The time is this machine's, in
seconds from the first sample: the server's own timestamp is the time it
answered, the same for every value of a request (SPEC 9.1 F98), and says
nothing the row's time does not. A period that passes while a read is
still out has no row, and is counted as missed: the file never pretends a
sample was taken that was not.
"""
import time
from datetime import datetime, timezone

from smcint.sim import values
from smcint.sim.client import is_good, status_name


class Unreadable(Exception):
    """A name cannot be traced; the message says which and why."""


def refused(names, results):
    """What is wrong with each name that cannot be read, by name."""
    problems = {}
    for name, result in zip(names, results):
        if not is_good(result.status):
            problems[name] = status_name(result.status)
        elif values.readable(result.variant):
            problems[name] = values.readable(result.variant)
    return problems


def trace(session, names, period, duration, open_out, changes_only=False,
          clock=time.monotonic, sleep=time.sleep):
    """Record until `duration` seconds have gone; what was recorded.

    `open_out` opens the text file to write, and is called only once every
    name has been read: a trace that cannot start leaves no file. A
    KeyboardInterrupt ends the recording where it is, and the file is
    whole up to its last row.
    """
    problems = refused(names, session.read(names))
    if problems:
        raise Unreadable("; ".join("%s: %s" % item
                                   for item in problems.items()))
    with open_out() as out:
        return _record(session, names, period, duration, out, changes_only,
                       clock, sleep)


def _record(session, names, period, duration, out, changes_only, clock,
            sleep):
    started = datetime.now(timezone.utc).isoformat(timespec="seconds")
    out.write("# smcint sim trace, period %g s, started %s%s\n"
              % (period, started,
                 ", a row only when a value changed" if changes_only else ""))
    out.write("\t".join(["time_s"] + list(names)) + "\n")
    counts = {"samples": 0, "rows": 0, "missed": 0, "interrupted": False}
    first = clock()
    slot = 0
    last = None
    try:
        while True:
            now = clock() - first
            if now >= duration:
                break
            row = [_cell(each) for each in session.read(names)]
            counts["samples"] += 1
            if not changes_only or row != last:
                out.write("\t".join(["%.3f" % now] + row) + "\n")
                out.flush()
                counts["rows"] += 1
            last = row
            slot, missed = _next_slot(slot, clock() - first, period)
            counts["missed"] += missed
            wait = slot * period - (clock() - first)
            if wait > 0:
                sleep(wait)
    except KeyboardInterrupt:
        counts["interrupted"] = True
    counts["seconds"] = round(clock() - first, 3)
    return counts


def _cell(result):
    """A value, or the status the server gave in its place: a variable
    can stop answering while the trace runs, and the row says so."""
    if not is_good(result.status) or result.variant is None:
        return status_name(result.status)
    return values.shown(result.variant)


def _next_slot(slot, now, period):
    """The next slot to sample at, and how many slots were passed over
    because the last read ended after them."""
    due = slot + 1
    reached = int(now // period) + 1
    if reached <= due:
        return due, 0
    return reached, reached - due
