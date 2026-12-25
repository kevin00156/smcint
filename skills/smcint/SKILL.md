---
name: smcint
description: Work on an OMRON Sysmac Studio project from the shell with the smcint command — export its Structured Text as .st files, edit them, compare, check them with the vendor compiler without the IDE, import them into the IDE an engineer has open or into a project file no IDE has open, rebuild in the IDE and read the error list; read, write and trace the variables of a running simulation; change the values of its EtherCAT slaves, axes and axes groups as text, add new ones through the open IDE, and say which programs each task runs; have Sysmac Studio make a new project for a controller, add units to its CPU rack and an option board, turn on its memory areas for CJ-series units and tie variables to I/O ports; the export also shows the project's ladder rungs and its task and library settings as text to read. Use when the user mentions Sysmac Studio, OMRON NJ/NX controllers, a .smc2 file, a Sysmac project's programs, functions or function blocks, importing text into Sysmac Studio, or building a Sysmac project (Sysmac Studio、歐姆龍 PLC、.smc2、匯入 Sysmac、編譯 Sysmac 專案).
---

# Working on a Sysmac Studio project from the shell

A Sysmac Studio project cannot be edited as text. `smcint` writes its
Structured Text out as `.st` files, and puts edited files back: into the IDE
the engineer has open, or into the project itself when no IDE has it open.
An engineer who has the IDE open keeps it open the whole time; nothing here
asks them to close it or to finish a step by hand.

`smcint` is a console command (`pip install -e .` from a clone of the smcint
repo). If it is not on PATH, ask where the clone is and run `python -m smcint`
from there.

## Which project

Every command on a project names it one of two ways, and finds out by itself
whether an IDE has it open:

- `--store NAME`: a project of the IDE's own list, by the name the list shows.
  This is the usual case: a project opened from the IDE's start page.
- `--project P`: a `.smc2` file, for an IDE set to manage projects in their
  files, and for a project file nobody has open.

```
smcint store list          # every project of the list, and which an IDE has open
```

A working folder can name its project once: a file `smcint.json` in the
current directory holding `{"store": "NAME"}` or `{"project": "P.smc2"}` and
nothing else. Every command run there without `--store` or `--project` then
means that project. Look for that file first; where it is there, leave the
flag out, and where the user will run several commands on one project, offer
to write it. It spares quoting a name with spaces, `#` or CJK characters on
every line.

Use the name exactly as listed. When two projects share a name the command
refuses and lists their ids; give the first eight characters or more of the id
instead. A command on `--project` that answers "an IDE has the store project
... open" means the IDE is working on a copy of that file: use the `--store`
name it gives.

A project that is not there yet is made by Sysmac Studio, which smcint
starts for it:

```
smcint store new --store NAME --device NX1P2-1040DT --unit-version 1.40
```

`--device` is the controller's model and detail as the IDE's New Project
page lists them, `--unit-version` its unit version there (ask the user
which: a project cannot go to a controller whose own version is lower).
The name must be one no project of the list has. It takes about twenty
seconds, and a Sysmac Studio window comes up on the user's desktop and
stays, open on the new project: say so. The record is ok only when the
project was saved and its controller reads back as asked. A new project
holds an empty ladder program, `Program0`; see "What smcint does not do"
for taking it out.

`discover` says which controller a project is for: `data.models` has each
controller's `model` (`NX701`), `detail` (`1600`) and unit `version`, read
from its own settings. Ask it rather than guess from anything else; the
index files every controller under the same type name.

## Before the first command: the helper

The IDE runs elevated, so smcint reaches it through a helper that a scheduled
task starts. A command that exits 4 saying the task is missing, or that the
installed helper is another version, needs

```
smcint setup               # once per machine, and again after smcint is updated
smcint setup --check       # the IDE windows the helper sees, through the task
```

`setup` registers a scheduled task and installs files under Program Files. It
changes the user's machine, so ask before running it the first time.

## The loop

```
smcint export  --store NAME --sync-dir D     # the project as text, into D
edit the .st files under D
smcint check   --store NAME --sync-dir D     # the compiler's word on the text; no IDE
smcint compare --store NAME --sync-dir D     # what differs; changes nothing
smcint import  --store NAME --sync-dir D -y  # disk wins
smcint delete  --store NAME --unit N -y      # take out a ladder unit no text holds
smcint build   --store NAME --sync-dir D     # rebuild in the IDE, errors by file and line
smcint verify  --store NAME --sync-dir D -y  # import, export, compare, check; ok only if all four are
```

`--sync-dir` can be left out once the settings file names `sync_folder`
(`NAME.smcint.json` in the current directory for a store project,
`P.smcint.json` beside a project file). Add `--json` to any command
for the full record.

**Run `compare` before every `import`, and read it.** Import makes the project
say what the text says: every unit listed as `differs` is overwritten, and
every unit listed as `only_in_project` is deleted, including anything the
engineer changed in the IDE since the last export. It does not ask. If
`compare` shows a difference you did not make, the engineer made it: export
again or ask, do not import over it. An import you did mean is not held up by
this, which is why the check is yours to make and not the tool's.

What an import does in the IDE, visibly: the IDE saves (so the engineer's
unsaved edits are on disk first), a copy of the whole project is written to
`.smcint-backup` beside the settings file, the changed units are imported
through the IDE's own XML import, units whose file is gone are deleted in the
project tree, and the IDE saves again. The editor of an overwritten unit
closes. The record's `data.backup` is the copy and `data.replaced` is what was
overwritten or deleted; say both to the user when an import replaced something
they may not have expected.

Import is ok only when the project, read again after the save, has nothing
left that differs from the text. When it is not ok, `data.left` lists what
still differs and `error` says why. Do not finish the job in the IDE by other
means; report what is left.

`build` exits 0 only with no error. `data.diagnostics` gives each error as
`file`, `line`, `column`, `message`, in the terms of the `.st` files, so a line
number is the line to edit. After the Rebuild the IDE also checks all
programs (what F7 does in Sysmac Studio): `data.errors` and
`data.warnings` are the Rebuild's, `data.check` the check's counts, and its
rows, warnings on global variables among them, are in `diagnostics` too,
with no mark of which are warnings; only `data.errors` fails the build.

### Checking before importing

`check` compiles the `.st` files with the compiler Sysmac Studio installs,
and of each ladder file the variables and the text of every `[ST]` box.
It starts no IDE, touches nothing in the project, takes a second or two, and
needs no `setup`; run it after editing and before `import`.
`--unit NAME` (repeatable) compiles only the units named.

Read `data.units`: each unit file is `ok`, `error` or `unchecked`.

- `error`: `data.diagnostics` has `file` and `line` in the `.st` (or in the
  `.ladder.txt`, for a box), a `code`, and `source`. From `compiler` there
  are no words, only the code, and only the first error of a unit or of a
  box: fix it and run again. Codes seen: `A0F00100` a name
  or type nobody declares, `A0F00002` text that does not parse, `A0900400` a
  value of another type, `A0E00107` a variable named as an instruction is.
  From `smcint`, `message` says it: a file that does not read, or a
  `VAR_EXTERNAL` line that does not match `Data/Global Variables.st`.
- `unchecked`: nobody asked the compiler, and `reason` says why. Often it is
  another file's mistake: a function block that does not read, or data
  types that do not compile, leave every unit unchecked. Otherwise the unit
  holds something smcint does not write for the compiler. Do not report an
  unchecked unit as passing, and do not rewrite it to get it checked: say
  what the reason is, and that `build` is where it is compiled.

A ladder unit's row is `ok` or `error` for its variables and its boxes
only: `reason` says its rungs (contacts, coils, calls) are not compiled.
Do not report a ladder unit as passing on `check` alone; `build` compiles
the rungs.

A warning that the project is for a model "which the IDE has not been seen
to build" means `check` picked the install's library folder by rule. Pass that on with any `ok`: the compiler took the text
against a library that is probably, not certainly, the controller's.

**`ok` from `check` is not a passing build.** It is the compiler taking the
text; the IDE's build checks more (a variable named as an instruction, for
one). Say "the compiler accepts it" and not "it builds", and run `build`
when an IDE has the project open. An error from `check` is an error.

Exit 4 from `check` means no Sysmac Studio with its compiler is installed on
this machine, not that a helper is missing.

### With no IDE on the project

`export`, `compare`, `check`, `import` and `build` work on a project no IDE
has open.
`build` then starts Sysmac Studio itself on a copy of the project, rebuilds,
and closes it again without saving: it takes about a minute, a window comes
and goes on the user's desktop, and the project itself is not opened. The
window stays behind what the user is working in; in some forty runs it was
seen in front once, for two seconds, and why was not found. Its
record says so in `messages`; if it also warns that the IDE it started is
still open, tell the user, who has a Sysmac Studio window to close. Any
command whose record has a note that the IDE's window was found in front,
and how often, saw that happen and handed the foreground back: tell the
user, since unless they clicked into the IDE themselves it is the IDE
taking the foreground again. `import`
writes the project itself, keeps the same copy in `.smcint-backup` first, and
answers with the same record. It writes the kinds of change Sysmac Studio has
been seen to take, into a project file and into a store project alike: bodies,
variables, a unit's namespace and imports, global variables, data types, new
units, deleted units. It also writes the values of slaves, axes and axes
groups (below), which Sysmac Studio has not yet been seen to take: the
record warns so, and you tell the user to open the project and build it
before it goes to a controller.

Anything else is refused by name in `error` and `data.refused`, and then
nothing was written: do not split the change up to get part of it in; ask
the user to open the project in Sysmac Studio and run the import again, which
goes through the IDE. An ok here means the project reads back as the text, not
that the text compiles: `check` is what asks the compiler. Say so, and that
the next Build in the IDE compiles everything: the import marks the old build
results as gone on purpose.

The first time on a project that matters, run `export`, `compare` and `build`
and look at the results before any `import`: they change nothing but what the
IDE saves.

## The text

One `.st` per program, function and function block under `POUs/`, plus
`Data/Global Variables.st` and `Data/Data Types.st`. A unit file is its
declarations, the line `// === IMPLEMENTATION ===`, then the body. A line
starting `//% smcint.` carries an attribute the IEC text cannot (an edge on an
input, for one) and belongs to the line below it; leave those as they are
unless changing the attribute.

Rules the IDE imposes, which `import` checks before it touches anything and
explains when a file breaks them:

- a function's first input is `EN : BOOL`; if it declares `ENO`, that is
  `ENO : BOOL` and its second pin;
- pin order (inputs, outputs, in-outs) is meaning and is compared; the order
  of other variables is not, and the IDE puts a new internal variable last.

To add a unit, add its file; to delete one, delete its file. smcint does not
assign a new program to a task; say so to the user, who does it in the IDE's
task settings. A structure's member takes no initial value (`:= ...`): the
IDE's data types hold none for a member, and its import drops one. A member
that is an array is not synced yet.

## Slaves, axes and axes groups

`export` writes a file for each, and `compare` and `import` read them back:

```
Configurations/EtherCAT/<Slave>.txt         one slave: model, node address, enabled, PDO mapping, SDO values
Configurations/Axes/<Axis>.txt              one axis: every parameter by group
Configurations/Axes Groups/<Group>.txt      one axes group: every parameter by group
```

Names and values are the project's own, not converted: write a value as the
file shows the others. A line you write is that value; a line you leave out
keeps the project's, so a file can hold only what you change. Write a
value as `name = value`, a space each side of the sign: a line written
another way is listed by `compare` and refused by `import`. The one
exception is how they name each other: an axis names its slave
(`NexAxisOutputDevice1`, `PDO<n>MappedDevice`) and an axes group its axes
(`…AxisX` to `…AxisU`) by name, `E001` or `MC_Axis000`, though the project
holds ids there. The ids (a slave's `Guid`, an axis's tracking id) are not
in the files and cannot be written; a line under `?` there names an id
that no slave or axis with a file has.

**Before any `import`, run `compare` and show the user `data.parameters`**:
each value that would change, with the project's value and the text's. A
wrong axis parameter builds without an error. `import` refuses a word that
is none of the parameter's options, a number that is not one, and a station
address of another slave; whether a number is the right one, that list is
the only check there is.

An import changes the values of one that exists, and adds one the project
lacks (below). It refuses, by name, and then writes nothing: deleting a
slave, an axis or an axes group (a file gone from its folder is refused,
not a deletion); a slave's `Profile`, motor or PDO mapping entries; a drive parameter
(`SdoSettings/…`) or a PDO mapping turned on or off, until Sysmac Studio is
seen to take one; a slave member other than `StationAddress` and `IsEnabled`;
the `StationAddress` of a slave with a drive's own entities under the
EtherCAT node (an R88D-1S has them), whose topology would keep the old
address; an axis's general settings (number, type, slave); an axes group's general
settings other than which axes it has. Tell the user to make those in
Sysmac Studio. With the project open in Sysmac Studio a changed settings
file is refused too: the user saves, closes the project, you import, they
open it again. `import --reopen` has Sysmac Studio close and reopen the
project for you, for a project of the IDE's list (`--store`) only. It has been seen to work on a copy, for an axis value and
for a task's programs; whether Sysmac Studio then shows the values written
has not been seen. It closes the user's project in their IDE for a few
seconds, the IDE as a rule staying behind what the user is working in: use
it only when the user asks for it. When it fails, its error
says where it left the IDE and what the user has to do. A settings file can also differ because the user changed the
value in Sysmac Studio after the last export: then the project's value is
the one to keep, and `export` is the answer, not `import`, which would write
the old value back. Ask when `data.parameters` shows a value you did not
change.

A sync folder with no `Configurations` folder, or one whose settings files
an older smcint wrote, leaves the settings alone; the record says to export
again.

### Adding a slave, an axis and an axes group

Sysmac Studio adds them, from a file smcint writes for its Tools > Import
Motor sizing tool Results, so the project must be **open in Sysmac Studio**
(with no IDE on it the import is refused). Put a new file in each folder,
named as its heading, and `import`. Add a slave and the axis bound to it in
the same import, and an axes group with its axes: a new axis bound to a
slave the project already has, or a group of axes it already has, is
refused. The least each file holds, for an R88D-1S drive:

```
SLAVE E001
    Profile = 00000083:000000AE:00010002:R88D-1SN01H-ECT
    StationAddress = 1
    MotorSettings
        MotorModelFamily = R88M-1M
        MotorFamilyID = 0
        MotorModelName = R88M-1M10030T
        MotorRatedRotation = 3000
        MotorRatedVoltage = 200
        MotorPower = 100
        MotorEncoderCode = T
        MotorBrake =
        MotorOilSeal =
        MotorShaft = S2
        MotorConnectorType =

AXIS MC_Axis000
    NexAxisGeneralSetting
        NexAxisAxisNumber = 0
        NexAxisUseAxis = NexAxisUsingAxis
        NexAxisAxisType = NexAxisServoType
        NexAxisOutputDevice1 = E001
        NexAxisOutputDevice1Channel = 1
    NexAxisScaling
        NexAxisUnitsConversion = EnumElement5
        NexAxisUnitsNumerator = 8388608
        NexAxisUnitsDenominator = 360
    NexAxisDynamics
        NexAxisMaxVelocity = 18000
        NexAxisMaxJogVelocity = 1800
        NexAxisMaxAcceleration = 0
        NexAxisMaxDeceleration = 0
    NexAxisCount
        NexAxisCountMode = EnumElement1
        NexAxisEncoderTypes = NexAxisAbs

GROUP MC_Group000
    NexAxisGroupGeneralSetting
        NexAxisGroupGroupNumber = 0
        NexAxisGroupGroupUse = NexAxisGroupUsingGroup
        NexAxisGroupGroupType = NexAxisGroup2Axes
        NexAxisGroupGroupTypeNexAxisGroupAxisX = MC_Axis000
        NexAxisGroupGroupTypeNexAxisGroupAxisY = MC_Axis001
```

(each in its own file, the first line of each the export's header line).
Every line shown is required; smcint guesses none, because an axis with
wrong units or velocities is added and builds without an error. Ask the user
for the drive's model and the motor, and the units: `EnumElement1` to `6`
are pulse, mm, um, nm, degree, inch, and the count mode `EnumElement1` linear,
`2` rotary. The `Profile` is vendor, product and revision code and the model:
copy it from a slave of the same model in another project's export, or read
it from the drive's device description in the install's `SystemEsiFiles`
(`VendorId`, `ProductCode`, `RevisionNo`). Only the motor's model is read
back afterwards; the other motor lines are read only when the slave is
added. Only servo axes are added.

The record's `data.added` lists what was added. The import is ok only when
Sysmac Studio skipped nothing (the error then carries its Output lines),
names nothing invalid once saved (`data.invalid`), and the project then
reads back as the files. Then look at the new files an `export` writes: the
axis's `NexAxisOutputDevice1` is its slave, the group's `…AxisX` its axes,
and `Data/Global Variables.st` holds a `_sAXIS_REF` variable for each axis
and a `_sGROUP_REF` for the group. A program uses them as `VAR_EXTERNAL
CONSTANT` (`MC_Axis000 : _sAXIS_REF;`), and must run in a task (next).

`Global Variables.st` may leave those variables out: they are the axes'.
Do not write them by hand; one that differs from the project is refused.

## The CPU rack, option boards, memory areas and I/O

`export` writes these too, and `compare` and `import` read them back:

```
Configurations/CPU Rack/<Unit>.txt                         one unit of the CPU rack: model, unit number
Configurations/Controller Setup/Option Board Settings.txt  which option board each slot holds
Configurations/Controller Setup/Memory Settings.txt        which memory areas for CJ-series units there are
```

Each is changed its own way, and `import` refuses by name what it cannot
do the way it was asked:

- **A unit of the CPU rack** is added by Sysmac Studio, so the project
  must be open in it. Put a new file in `CPU Rack`, named `N` and the
  unit's number, holding the model and that number and nothing else:

  ```
  UNIT N1
      Model = NX-OC4633
      UnitNumber = 1
  ```

  A unit goes in after those the rack has, so the number is the next one;
  several go in by their numbers in one import. Sysmac Studio names a new
  unit `N1`, `N2`, …, and smcint does not rename one. A unit that is there
  is not changed and not deleted from here.
- **An option board** is chosen by Sysmac Studio too, with the project
  open: set `Slot1OptionBoard` (or `Slot2OptionBoard`) in the option
  board file to the board as a project names it, its model and two digits
  more (`NX1W-MAB22110` for an NX1W-MAB221; copy it from another project's
  export when unsure). Change nothing else of that file in the same
  import. For about two seconds a small list is drawn over whatever the
  user is working in: say so before you run it.
- **A memory area** is a value: `NexCpuCjMemorySettingTableDMGeneration =
  True` (and `WR`, `HR`, `CIO`) turns the area on. A variable `AT %D100`
  needs its area on, or the build says the area does not exist. It is
  written like an axis parameter: not through an open Sysmac Studio, so
  close the project first or use `import --reopen`.
- **A variable at an I/O port** is a global variable with the port as its
  address, and that is the whole of the I/O map:
  `LS1 AT BuiltInIO://cpu/#0/Input_Bit_00 : BOOL;`,
  `AI1 AT BuiltInIO://opt/#0/Ch2_Analog_Input_Value : INT;`,
  `SV1 AT IOBus://unit#1/Output Bit 8 bits/Output Bit 00 : BOOL;`. The
  port has to exist: add the unit or the board in the same import or
  before. Copy a port's name from a project that has such a unit; a wrong
  one is an address the build calls invalid.

## A project from nothing

In this order, because each step needs the one before it:

```
smcint store new --store NAME --device NX1P2-1040DT --unit-version 1.40
smcint export                      # the new project's text, to edit
#   add: CPU Rack units, the option board, a slave with its axis,
#        the variables at I/O ports
smcint import -y                   # Sysmac Studio adds them (it is open)
smcint export                      # what it made of them, in full
#   add: memory areas, the other variables, axis values, programs,
#        the program in Tasks.txt under RUNS in place of Program0
smcint check
smcint import -y --reopen          # closes and reopens the project in the IDE
smcint delete --unit Program0 -y
smcint build
```

The first import must not change a memory area or an axis value, and the
second must not add a unit, a board or a slave: one refusal and an import
does nothing. Run `compare` before each and read it.

## Files that are only for reading

`export` writes more than the `.st` files, so that you can see the rest of
the project:

```
POUs/Programs/<Name>.ladder.txt        a ladder unit: its variables, then its rungs
Configurations/Tasks.txt               each task, its settings, the programs it runs in order
Configurations/Libraries.txt           the libraries the project references, with version
```

`Tasks.txt` is one exception: under each task, `RUNS` lists the programs it
runs, one a line in the order they run, and that part is read back. Put a
new program's name there to have the task run it, in the same import that
adds the program or later; take a name out with the program's file to
delete a program a task runs. A task the file does not name keeps its
programs. Leave the file's first line as it is: a file that opens with
anything else is not read, and the record says so. Sysmac Studio has not
yet been shown to take a task's programs written this way: the record
warns so, and you tell the user to open the project and build it before it
goes to a controller. With the project open in Sysmac Studio a change of
`RUNS` is refused like a changed setting, but for a name taken out
together with its program's file, which Sysmac Studio does itself when it
deletes the program. The rest of the file is for reading.

Read them to answer questions: what a ladder rung does, which task runs a
program. **Do not edit them to change the project** (but for `RUNS`, and
the text of an `[ST]` box, below). No command reads the rest: an edit is
overwritten by the next `export`, and deleting one deletes nothing. A
change to a ladder rung, a task or a library is made in Sysmac Studio; tell the user what to change and where, with the
names as the file has them.

In a ladder file each rung is `RUNG <n>`, with its comment as `//` lines.
One element a line, top to bottom in series: `| |` a contact, `|/|` negated,
`|P|` and `|N|` edge contacts, `( )` a coil, `(S)` set, `(R)` reset,
`[F] NAME` a function call, `[FB] TYPE INSTANCE` a function block call with a
pin a line below it (`:=` an input, `=>` an output, `<power>` where the rung
goes through), `[ST]` an inline Structured Text box with its text. Where the
rung forks, each way is a `BRANCH` block and `END_BRANCH` is where the ways
meet, so branches of contacts before a coil are an OR, and branches after a
contact are outputs that the same condition drives.

The Structured Text in an `[ST]` box can be edited in the ladder file: change,
add or remove lines under the `[ST]` line, each indented one step (four
spaces) further than `[ST]`, and nothing else of the file. `compare` lists
the unit with `inline_boxes`, and `import -y` writes it into a project
Sysmac Studio does not have open, a project file (`--project`) or a store
project (`--store`). With Sysmac Studio open on the project it is refused:
`import -y --reopen` (store projects only) has the IDE close the project
and open it again around the writing, or the user closes it, saving it,
first. The variables above `// === RUNGS ===` can be edited as
in a `.st` file (add one to use it in a box, change a comment or an initial
value): `compare` lists `declaration`, and `import` writes the unit's
variable table. Do not rename the unit or change its namespace. Any other
change to the file (a rung, a section, a contact) is refused at its line,
and nothing is written.
Build afterwards (`smcint build --project`): an error in a box is reported
at its line and column of the ladder file; only where the IDE leaves out
the rung and the section has several boxes, or one rung has several, is it
reported by section, with the line and column inside the box. `check` compiles the box's text, with no IDE, and reports an
error at its line of the ladder file (no column). A ladder file wins over the project, as a `.st` file
does, even one nobody edited since the export; only one nobody edited
that no longer reads back is passed over. One that was edited and is refused at a line nobody edited is older
than the project (an engineer changed that rung in Sysmac Studio): import
the `.st` changes first, then `export` again and redo the box's edit.

A line starting with `?` is something smcint could not read, shown in its
place; `data.placeholders` in the export's record lists each, and the export
is still ok. Say so when an answer depends on such a line.

## Looking at a running simulation

When the user has the project running in Sysmac Studio's simulator, with
its OPC UA server started, `smcint sim` reads and writes its variables and
records them. It starts nothing: if it exits 4, tell the user what its
error says to do in the IDE (run the simulation, start the server, or allow
anonymous login and the policy None in the server's security settings), and
do not try to work around it.

```
smcint sim read LS1 Programs.Comp.p106.autoStep      # names as the server has them
smcint sim write LS1=TRUE AI1=2000                    # in the type each already has
smcint sim trace --names names.txt --period 0.05 --duration 60 --changes --out t.tsv
```

- A global is named by its name; a program's variable as
  `Programs.<program>.<variable>`, and a member of a function block instance
  with one more dot (`Programs.Comp.p106.servo.ActPos`). A name the server
  does not know is in `data.unreadable` as `BadNodeIdUnknown`.
- A structure is not shown: read its members. An array is read whole, and
  written whole as a JSON list of its full length.
- A write with one bad value writes nothing; read `data.unwritable`.
  `data.written` shows each value as read back afterwards.
- To check a sequence, trace every input, output and step variable that
  matters with `--changes`, drive the inputs with `sim write` while it runs,
  and read the file: check the order things happen in, not only the state
  at the end. An output that comes on before its condition holds is a bug
  that a look at the final state does not show.
- `--period 0.05` holds on Windows; a shorter one misses some periods, which
  `data.missed` counts and the file has no line for.
- It talks only to the simulator on this machine and refuses anything else,
  a real controller included. Never point `--endpoint` elsewhere.

## What smcint does not do

`export` and `discover` name every unit that is not written as `.st`, with the
reason: ladder units, protected units, units of a library. Those stay in the
project untouched, and deleting nothing is how they stay: their absence from
the folder is never a deletion. A ladder unit has a `.ladder.txt` to read
(above), and is still not synced but for the text of its `[ST]` boxes. A new project's ladder program (`Program0`) with an
empty rung fails the rebuild ("迴路中沒有指令") whether a task runs it or not.
When the user's programs are in ST, delete it: put your own program in the
task's `RUNS` in `Configurations/Tasks.txt` in its place, `import`, then
`smcint delete --unit Program0 -y`, and `build`. `delete` takes only a
unit `discover` lists as not synced for being ladder, never one a task
runs (it says to change `RUNS` first), and refuses a unit with a `.st`
file: that one goes by deleting the file and importing. It works with or
without the project open in Sysmac Studio, and keeps a copy first as
`import` does. A ladder program somebody wrote rungs in is theirs: ask
before deleting it.

Not built yet, and each says so when asked:

- with no IDE on the project: renaming a unit, and adding a slave, an axis
  or an axes group. Each is refused by name; with the project open in
  Sysmac Studio the import goes through the IDE instead.
- with the IDE open: taking a variable out of a program that a task runs.
  The IDE's import keeps a variable the file no longer declares. Any other
  unit that loses one is deleted in the IDE and sent anew by the same import,
  and is then in both `sent` and `deleted`; such a program cannot be, because
  deleting it would take it out of its task. The import warns, names the
  variable, and is not ok: tell the user which variable to remove in the
  program's variable table.
- with the IDE open: deleting a global variable that is gone from the text,
  or a data type that is in a namespace. The import warns, names it, and is
  not ok: tell the user which ones to delete in the IDE. A data type of the
  root namespace is deleted for you, in the IDE's data type editor, which
  takes from seven seconds a type to a minute in a project with hundreds of
  rows of types; the editor's tab is left open. Types are not deleted while
  a global variable of the same import cannot be: once the user has deleted
  that variable, import again.
- changing a task's settings, libraries or ladder rungs: they are exported
  for reading and never imported. Deleting a slave, an axis, an axes
  group or a unit of the CPU rack, or adding a slave or an axis bound to
  one the project has. The EtherCAT master's own settings, cam data and
  the other pages of the controller's setup are not exported.

## When a command fails

| Exit | Meaning | What to do |
|---|---|---|
| 1 | failed, or needs `-y` / a sync folder | read `error`; for `needs_input`, give the flag it names |
| 2 | the command line or the settings file is wrong | fix it |
| 3 | a step in the IDE took too long, or the compiler on one file | look at the IDE with the user before retrying; `--timeout SECONDS` raises the bound |
| 4 | no usable helper or IDE window; for `check`, no installed compiler; for `sim`, no simulator's server, or one that lets no anonymous user in | `smcint setup --check`, see above; `smcint installs` for the compiler; for `sim`, what the error says to do in the IDE |

An error that carries a `dialog` (its title and text) means the IDE is showing
a window smcint was not told how to answer. It is left as it is. Tell the user
what it says and let them answer it; do not retry until it is gone, and do not
try to close it.
