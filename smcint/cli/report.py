"""Turning a result into what a person, or an agent, reads (SPEC 4.3).

Everything smcint prints is printed here. `--json` prints the record
untouched; everything else is a summary of the same record, so the two can
never say different things.
"""
import json
import sys

UNSET = "-"


def record(command, elapsed_s, ok, data=None, messages=(), error=None,
           needs_input=None, ide=None, notes=()):
    """The one object every command answers with.

    A failed result must carry an error text, so "it failed and I do not
    know why" cannot be written. `ide` and `notes` are there only for a
    command that went through the helper (SPEC 4.3): which window it
    worked on, and what the helper had to answer on the way.
    """
    if not ok and not error:
        raise ValueError("a failed result must carry an error message")
    result = {"ok": bool(ok), "command": command,
              "elapsed_s": round(elapsed_s, 3), "messages": list(messages),
              "error": error, "needs_input": needs_input, "data": data}
    if ide is not None:
        result.update(ide=ide, notes=list(notes))
    return result


def show(result, want_json):
    if want_json:
        print(json.dumps(result, indent=2, sort_keys=True,
                         ensure_ascii=False))
        return
    for message in result["messages"]:
        print("%s: %s" % (message["level"], message["text"]))
    for note in result.get("notes", ()):
        print("in the IDE, %s: %s" % (note["operation"], _said(note)))
    _show_data(result["data"] or {})
    needs = result["needs_input"]
    if needs:
        print("needs input: %s (answer with --%s)"
              % (needs["question"], needs["arg"]), file=sys.stderr)
    elif result["error"]:
        print("error: " + result["error"], file=sys.stderr)


def _said(note):
    """A note on one line: the window that was answered and with what, or
    what the helper remarked."""
    if note["answer"] is None:
        return note["text"]
    return "answered %r in the window %r" % (note["answer"], note["title"])


def _show_data(data):
    """One line per value; a list gets its count and then a line per row.

    The rows are what the reader would otherwise have to go and look up: the
    units a command left out, the units compare found a difference in.
    """
    for key, value in data.items():
        if isinstance(value, dict):
            value = ["%s %s" % pair for pair in value.items()]
        if not isinstance(value, list):
            print("  %-20s %s" % (key, _cell(value)))
            continue
        print("  %-20s %d" % (key, len(value)))
        for row in value:
            print("  %-20s   %s" % ("", _one_line(row)))


def _one_line(row):
    if not isinstance(row, dict):
        return _cell(row)
    return "  ".join(_cell(value) for value in row.values())


def _cell(value):
    if value is None:
        return UNSET
    if isinstance(value, list):
        return ",".join(_cell(item) for item in value)
    return str(value)
