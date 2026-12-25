"""The task that starts the helper, as the scheduler takes it (SPEC D10).

It has no trigger: it runs when a command asks for it and at no other time.
It runs as the user who is signed in at the desktop, with the highest
rights that user has, which is where the IDE's windows are and what they
answer to (SPEC 9.1 F5, F19).
"""
from xml.sax.saxutils import escape

# One name, the same on every machine and for every user. The command that
# triggers the task and the `setup --remove` that deletes it have nothing to
# go by but this, and a name worked out from who asks or from where smcint
# lies would be one more thing an elevated registration takes on somebody's
# word. The price is that the task is one account's: a second account that
# runs `setup` on the machine takes it over.
NAME = "smcint-helper"

# The scheduler ends a run that lasts longer. Every wait the helper makes
# has an end of its own, the longest a rebuild's ten minutes for a step, so
# what this stops is a run that hangs inside a call to Windows; left alone,
# that one would be the instance every later start is refused for.
RUNS_AT_MOST_S = 3600

# A task's own default is below every program a person starts, in
# processor and in disk. The helper's waits are timed against the IDE, and
# it should not be the first thing a busy machine starves.
PRIORITY = 4

_DOCUMENT = """<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" \
xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo>
    <Description>Starts the smcint IDE helper for one request, elevated, \
on the desktop of the user who registered it. Registered by `smcint setup`; \
`smcint setup --remove` deletes it.</Description>
  </RegistrationInfo>
  <Triggers />
  <Principals>
    <Principal id="Author">
      <UserId>%(user)s</UserId>
      <LogonType>InteractiveToken</LogonType>
      <RunLevel>HighestAvailable</RunLevel>
    </Principal>
  </Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <AllowStartOnDemand>true</AllowStartOnDemand>
    <Enabled>true</Enabled>
    <ExecutionTimeLimit>PT%(limit)dS</ExecutionTimeLimit>
    <Priority>%(priority)d</Priority>
  </Settings>
  <Actions Context="Author">
    <Exec>
      <Command>"%(interpreter)s"</Command>
      <Arguments>-I -S "%(launcher)s"</Arguments>
    </Exec>
  </Actions>
</Task>
"""


def document(user, interpreter, launcher):
    """The task for this user, as the bytes of the file to register.

    What is set and why:

    - a second start while one run lasts is dropped, not queued. The
      command that would have written its request is still waiting its
      turn (smcint/ide/call.py), so a queued run would find, later, a
      request that was never meant for it;
    - it starts and keeps running on battery. The scheduler's defaults
      refuse both, and a laptop off its charger would have a helper that
      silently never comes;
    - the interpreter is given `-I -S`: it is elevated, and must not take
      a path from a PYTHON* variable or from the registry of the user, a
      module from the user's site-packages or the current folder, or a
      line from a `.pth` file. The launcher puts its own folder on the
      path and nothing else is added.
    """
    text = _DOCUMENT % {"user": escape(user),
                        "interpreter": escape(interpreter),
                        "launcher": escape(launcher),
                        "limit": RUNS_AT_MOST_S, "priority": PRIORITY}
    # With the mark at the front that says which byte order this is: the
    # scheduler's tool calls a file without it malformed.
    return text.encode("utf-16")
