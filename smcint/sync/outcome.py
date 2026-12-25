"""What a sync command hands back: enough for the record of SPEC 4.3.

The commands build this and smcint/cli prints it, so that nothing in this
package writes to a terminal and nothing in the CLI decides whether a run
was ok.
"""
from dataclasses import dataclass, field

WARNING = "warning"
INFO = "info"


@dataclass
class Outcome:
    """`failure` is the kind of thing that went wrong, for a run that is
    not ok for a reason the exit codes tell apart (SPEC 4.2); None for the
    plain kind, which is every failure of a command that asks no IDE."""

    data: dict
    messages: list = field(default_factory=list)
    error: str | None = None
    failure: str | None = None

    @property
    def ok(self):
        return self.error is None

    def say(self, level, text):
        self.messages.append({"level": level, "text": text})

    def fail(self, problem, failure=None):
        """Make the run not ok. A second problem does not hide the first."""
        self.error = "; ".join(filter(None, [self.error, problem]))
        self.failure = self.failure or failure


def started(snapshot, **data):
    """An outcome that opens with what every command says of a snapshot.

    The units left out are in `data.not_synced` (SPEC D7), and a unit that
    should have had a file and has none makes the run not ok, whatever else
    the command goes on to find.
    """
    outcome = Outcome(dict(data, not_synced=snapshot.not_synced))
    for warning in snapshot.warnings:
        outcome.say(WARNING, warning)
    if snapshot.unknown:
        outcome.fail("could not be brought to text: "
                     + ", ".join(snapshot.unknown))
    return outcome
