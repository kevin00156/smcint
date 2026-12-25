"""`smcint installs`: the Sysmac Studio installs on this machine (SPEC 4.1,
6.6). It asks the registry and the disk, and nothing of an IDE."""
from smcint import installs
from smcint.sync.outcome import INFO, WARNING, Outcome


def add_to(commands, json_flag):
    json_flag(commands.add_parser(
        "installs", help="the Sysmac Studio installs on this machine: path, "
                         "version, and whether the IDE and the compiler are "
                         "where smcint looks for them"))


def run(_asked, find=None):
    found = (find or installs.installs)()
    outcome = Outcome({"installs": [
        {"path": each.path, "version": each.version, "ide": each.ide,
         "compiler": each.compiler} for each in found]})
    if not found:
        outcome.say(INFO, "no Sysmac Studio is installed on this machine, "
                    "as far as its registry says")
    for each in found:
        for what, path in (("IDE (%s)" % installs.IDE, each.ide),
                           ("compiler (%s)" % installs.COMPILER,
                            each.compiler)):
            if path is None:
                outcome.say(WARNING, "the install in %s has no %s where "
                            "smcint looks for it" % (each.path, what))
    return outcome
