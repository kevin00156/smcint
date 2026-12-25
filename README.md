# smcint

A command-line tool that keeps the Structured Text of an OMRON Sysmac Studio
project as `.st` files on disk, and moves it in and out of the project whether
an engineer has the project open in the IDE or not. It is the sibling of
[cdsint](https://github.com/kevin00156/cdsint), which does the same for
CODESYS.

    python -m pip install git+https://github.com/kevin00156/smcint
    smcint setup
    smcint export  --store Line --sync-dir text
    smcint check   --store Line --sync-dir text
    smcint compare --store Line --sync-dir text
    smcint import  --store Line --sync-dir text -y
    smcint build   --store Line --sync-dir text

## How far it has been proven

- **Used on real machine projects:** `export`, `compare`, `import` and
  `build` of Structured Text, of a ladder program's variables and of the
  text of its inline Structured Text boxes.
  A small change `import` wrote has been downloaded to a real machine's
  controller and run there. A large one has only run in the simulator.
- **Experimental:** writing EtherCAT slaves, axes, axes groups, controller
  setup and which programs a task runs; `store new`; `sim`. They have been
  tried on test projects, not on a machine. A wrong axis value that is still
  a number builds without an error: check every value in Sysmac Studio
  before it goes to a controller.

It runs on Windows with Python 3.11 or later. Versions it was tried on are
Sysmac Studio 1.54, 1.63 and 1.68. Keep your own
backup of any project you let it write.

## What the commands do today

A project is named by where it lies: `--project P` for a project file
(`.smc2`), or `--store NAME` for a project of the IDE's own store, by its name
in the IDE's list or the start of its id. smcint finds out by itself whether
an IDE has it open; there is no flag for that.

A folder can name its project once, so that no command line has to: a file
`smcint.json` in it holding `{"store": "Line"}` or `{"project": "Line.smc2"}`.
With that and `sync_folder` in the project's own settings file
(`Line.smcint.json`), the loop is `smcint export`, `smcint compare`,
`smcint import -y`, `smcint build`.

| Command | With no IDE on the project | With an IDE that has it open |
|---|---|---|
| `version` | which smcint, Python and Windows | the same |
| `export`, `compare`, `discover` | read the project where it lies | have the IDE save first, then read what it saved |
| `import -y` | writes the project itself, the kinds of change the IDE has been seen to take (below), and is ok only if the project then reads back as the text | sends what differs into the IDE, deletes the units whose file is gone, has the IDE save, and is ok only if nothing is then left to do |
| `build` | starts an IDE on a copy of the project, rebuilds there, reports its error list by file and line of the text, closes that IDE without saving and deletes the copy; about a minute | rebuilds in that IDE and reports its error list by file and line of the text |
| `check` | compiles the text with the vendor compiler and reports errors by file and line of the text | the same, and asks nothing of the IDE: of the project it reads what was last saved |
| `store list` | the projects of the IDE's store, and which an IDE has open | the same |
| `store pull` | packs a store project, as last saved, into a project file | the same; it does not make the IDE save |
| `store new` | starts an IDE, has it make a project of the name for one controller (`--device NX1P2-1040DT --unit-version 1.40`), save it, and leaves that IDE open on it; about twenty seconds | not for a project that is there: a name the IDE's list has is refused |

Before `import` changes anything it copies the whole project aside as a
project file, into `.smcint-backup` beside the settings file, and its record
names the copy and every unit it replaced.

`export` also writes what a project holds besides Structured Text, as text
for reading and for git: each ladder unit rung by rung
(`POUs/.../<Name>.ladder.txt`), and under `Configurations/` the tasks with
their programs and the referenced libraries. No command reads these back,
but for which programs a task runs and the text of a ladder unit's inline
Structured Text boxes. Deleting one changes nothing in the project and
nothing in what `compare` or `import` says; the next `export` writes it
again. In a ladder file, edit the lines under an `[ST]` line, at its
indentation, and the variables its declaration declares: `compare` shows
the unit as `inline_boxes` and `declaration`, and `import` writes them
into a project Sysmac Studio does not have open, a file or one of its
store, or with `--reopen` into one it has. Any other change to a ladder file is
refused, and the whole import with it. To change a ladder rung, a task's
settings or a library, use Sysmac Studio. Also under `Configurations/` are the
files that `compare` and `import` do read back: one for each EtherCAT
slave, axis, axes group and unit of the CPU rack, and one for each of two
pages of the controller's setup, the option boards and the memory areas
for CJ-series units. What smcint cannot read in one of them (an
element it does not know, a text box that is protected) is a line starting
with `?` in that file and a row of `data.placeholders`, and the export is
still ok.

The IDE's import keeps a variable its file leaves out, so a unit that loses
one is deleted in the IDE and sent anew, in the same run.

A data type that is gone from the text is deleted in the IDE's data type
editor, by its row and Edit > Delete. That took 7 s for one
type of a small project and about 13 s a type where the list was five
pages long, which the helper scrolls through; it switches the editor's
tabs, clears what was selected there and leaves the editor open. While a
global variable that is gone from the text is still in the project, the
types stay as well: it may be declared as one of them.

What `import` cannot do yet in an open IDE: delete a global variable that is
gone from the text or a data type in a namespace, or take a variable out of
a program that a task runs, since deleting that program would take it out of
the task. It names them and the run is not ok.

With no IDE on the project, `import` writes the project's entries itself,
after looking once more, at the moment before it writes, that no IDE has
opened it meanwhile. A change is written only if Sysmac Studio 1.63 has
been seen to take that kind of change: open the written project, build it
with no error, and save it back as the text has it without rewriting what
smcint wrote. Anything else is refused by name, and then nothing at all is
written.

- Into a **project file** and into a **project of the IDE's store**: a
  unit's body, its variables, its namespace and imported namespaces; global
  variables and data types, removed ones included; a new program, function
  block or function; a deleted unit.
- Refused everywhere: deleting a program that a task runs; a unit's name
  spelled otherwise; a data type in a namespace the project has no table
  for; a structure member that is an array, or that has an initial value;
  a global variable the IDE keeps read-only, changed or removed; anything
  in a library project.

Whatever it writes, it also marks the controller's build results as gone
for the program, the way the IDE's own import does. Without that, the
IDE's ordinary Build, opened on a project whose results all stand, compiles
nothing and reports no error. A new program is run by no task: the text
does not say which should, and the record's `messages` name it.

A direct import that is ok means the project reads back as the text. It
does not mean the text compiles: `check` asks the compiler, with no IDE,
and `build`, which needs the IDE, is the verdict.

An IDE that keeps its projects in the store works on a copy of a project
file it was given by path, and leaves the file as it was. While such a copy
is open, every command refuses the file and names the `--store` project the
IDE has.

`installs` lists the Sysmac Studio installs of the machine. `verify -y` is
`import`, `export`, `compare` and `check` one after the other, ok only if all
four are; a step that is not ok is the last one taken, and `data.steps` says
how far the run came. `open` is not here.

## Checking the text without the IDE

    smcint check --store Line --sync-dir text
    smcint check --store Line --sync-dir text --unit Conveyor --jobs 4

`check` has the compiler of an installed Sysmac Studio compile the `.st`
files, and of each ladder unit's `.ladder.txt` its declaration and the text
of its inline `[ST]` boxes, with no IDE running and no desktop. Every run
writes what the compiler needs into a scratch folder, from the text and the
project, and keeps nothing: the data types, the pins of every function
block and function, and each unit's declarations and body, or each box of
a ladder unit as a body of its own. It takes a few seconds.

Each unit file comes back as one of three:

- `ok`: the compiler took it;
- `error`: the record's `data.diagnostics` has the file and the line of the
  `.st`, or of the ladder file for a box, and the compiler's code. The
  compiler gives no words and stops at the first error of a unit or of a
  box;
- `unchecked`: nobody could be asked, the row says why, and the run is not
  ok. That is a unit file that does not read, and a unit, or a project,
  with something whose form for the compiler has not been seen in the IDE's
  own files. It is never a guess at a pass.

The rungs of a ladder unit, its contacts, coils and calls, are not
compiled, only its boxes; its row's `reason` says so whatever the result.

One thing `check` finds itself, because the compiler sees one unit at a
time: a `VAR_EXTERNAL` line that names no global variable, or one of
another type or CONSTANT than the global variable has.

What it has been measured on: text exported from
fifteen projects the IDE had built, for an NX1P2, an NJ501, an NX102 and an
NX502, compiles from nothing, every unit; of the 199 files `check` writes
for the compiler from that text, 195 are the IDE's own byte for byte, one
has two sections the other way round, and three lack the offset attributes
of structures, which the text does not carry; and a seeded error is
reported on the line the IDE's build reports it on. A project for a
controller model not seen built is compiled against the library its name
points to, and the record says so.

**`ok` is the vendor compiler taking the text, not the IDE's build passing.**
The build checks more before it calls the compiler: on one text it refused
eight things and the compiler five of them. `check` is the fast answer that
is right when it says no; `build` is the verdict. It needs no `setup`, and
exits 4 on a machine with no Sysmac Studio.

## Reading and writing a running simulation

`smcint sim` talks to the OPC UA server of Sysmac Studio's simulator, so
that what a program does with its inputs can be looked at from the shell:

    smcint sim read  LS1 Programs.Comp.p106.autoStep
    smcint sim write LS1=TRUE AI1=2000
    smcint sim trace LS1 SV6 Programs.Comp.p106.servo.ActPos \
                     --period 0.05 --duration 60 --changes --out cycle.tsv

It starts nothing. In the IDE: Project > Rebuild Controller, Tools > Update
Configurations and Setup Transfer Data, Simulation > Run, then Simulation >
Use OPC UA Server of the Simulator, tick Global variables and the primary
periodic task, and start the server. Once per Windows user, in that
server's window, Security > Security Settings: allow anonymous login and
tick None, then Send to Simulator. smcint speaks the protocol with the
standard library alone, which is why it takes only that policy,
and it refuses any server that is not the simulator's, a real controller's
included.

A name is the variable's as the server has it: a global by its name, a
variable of a program as `Programs.<program>.<variable>`, into a function
block instance with more dots. A write goes in the type the variable
already has; a group of writes with one bad value writes nothing. A trace
is tab-separated text, one line a sample, which an agent can read whole
with `--changes`.

## Reaching an open IDE

The IDE runs elevated, so what drives it must too. `smcint/ide` is that
helper: it saves, rebuilds and checks all programs and reads the build view, imports one XML file,
lists the project tree, deletes named units and data types, starts an IDE on a project
file and closes one, one request per run:

    python -m smcint.ide REQUEST.json RESULT.json

It has to run elevated, because the IDE does, and a command that is not
elevated has to be able to start it without a prompt each time. `smcint
setup`, once, asks for elevation, copies the helper to
`%ProgramFiles%\smcint\helper` and registers a scheduled task that runs it
from there; `smcint setup --remove` takes both away again, and `smcint
setup --check` asks the installed helper which IDE windows it sees. The
commands reach the helper through that task (`smcint/ide/call.py`); until
`setup` has been run, a command on a project an IDE has open exits 4 and
says so.

## What is here

- `smcint/`: the code. Its comments cite design notes that are not
  published: `SPEC 6.4` is a section of them, `F45` a measurement on a real
  Sysmac Studio, `D9` a decision and `B21` a bet not yet measured.
- `skills/smcint/SKILL.md`: what an agent is told about using the commands,
  the rule to run `compare` before every `import` among it.
- `tests/`: `python -m pytest tests -q` runs them; they need pytest and
  nothing else, start no IDE and read no store but the ones they make.
  `tests/test_check_compiler.py` is the tier that asks the vendor compiler,
  and is skipped on a machine with no Sysmac Studio. `tests/fixtures/` holds the project files they run against, and says where
  each came from. `tests/test_ide_live.py` is the tier that drives a real
  Sysmac Studio, on a copy of the demo fixture; it says at its top how to run
  it. `tests/test_ide_task_live.py` drives the same one through the task of
  `smcint setup`, from a prompt that is not elevated. `tests/test_sim_live.py`
  asks the simulator's server, with the demo running in the simulator; the
  file-only tier asks a stand-in for it (`tests/fakeua.py`). The commands themselves
  have been run against a real IDE by hand, on a store project and on a
  project file; no test does it.

smcint is not made, endorsed or supported by OMRON. It contains no OMRON file;
it works on project files and with a Sysmac Studio that its user has installed.

MIT licence.
