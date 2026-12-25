# Fixtures

Project files the tests run against. Every one of them may be published: none
is a customer project, a student's work or a vendor sample, and none embeds a
vendor library's units (a project that references one carries a copy of it).

## `demo/`

A project made for this repo.

- `demo-source.xml` is the whole of its program, written for smcint: three data
  types (an enumeration, a structure, a union), six global variables (plain,
  with an initial value, retained, constant), a function in the namespace
  `Demo\Math`, a function block in `Demo\Drive` that imports `Demo\Math`, and a
  Structured Text program that imports `Demo\Drive` and has a variable with a
  non-ASCII name.
- `demo.smc2` is that file imported into one of the course exercises (three
  servo axes on EtherCAT, one ladder program with inline Structured Text
  boxes, network-published variables) with Sysmac Studio 1.63, Tools >
  IEC 61131-10 XML > Import, then saved and packed from the IDE's store. It
  rebuilds with no error and no warning. The exercise is the repo author's
  own.

To make it again: open the base project, import `demo-source.xml`, save, pack.

### States the IDE saved

The demo again, four times, each as Sysmac Studio 1.63 saved it. They are
what a project written by smcint is judged against: the text of a later
state, written onto the one before it, must give what the IDE gave. No build
ran between them, so they hold no compiler output; the build results they
carry are those of `demo.smc2`.

- `ide-saved.smc2` is `demo.smc2` opened and saved, with nothing changed.
- `ide-imported.smc2` is that project after the IDE's own XML import of seven
  changes to the text: a line of the program's body; in `FB_Motor` a body
  line, a new internal array variable and an edge on an input; a global
  variable's initial value and comment; a new global variable; a new
  enumerator; a new structure member; and a new function, `FC_Twice`.
- `ide-added.smc2` is that one after an import of: a function block
  `FB_Latch` in a namespace, with pins of all three kinds, an edge, a
  retained and a constant variable and an external one; a function `FC_Half`
  with `EN`, `ENO` and an internal variable; a program `PRG_Second`; a second
  imported namespace on `PRG_Demo`; a structure, an enumeration and a union;
  and five global variables (a user type, an address with a publication, a
  publication as output, a constant, a retained one).
- `ide-deleted.smc2` is that one after the IDE deleted `FC_Twice` in its
  project tree.

The first two were saved by an IDE managing the project in its file; the
last two were packed from the IDE's store, so they hold the two files a
store project has besides (a second manifest and the tree's folded state).
The last two are states to compare with and not projects to build: a
variable of `FB_Latch` is named `Limit`, which the IDE's build rejects as
the name of an instruction.

To make one again: open a state in the IDE, `smcint import` the edited text
into it, and `smcint store pull` the project, or keep the copy the next
import leaves in `.smcint-backup`.

## `teaching/`

Exercises written by the author of this repo for a PLC course, unchanged.

| File | What it is here for |
|---|---|
| `第16題 階梯圖.smc2` | a ladder program with an inline Structured Text box; it does not build (two errors), which is the point |
| `苗中_三小時.smc2` | the smallest ladder-only project |
| `2022.09.29.題目解答1~4.smc2` | ladder with four inline Structured Text boxes; the third uses a variable no table declares, which `check` refuses there (SPEC 9.1 F111) |
| `機構練習2.smc2` | four Structured Text function blocks, a structure, and ladder |

## What is not covered

A controller other than NX1P2; a project written by an IDE older than 2020, whose
ladder is stored differently; the XML form of a ladder body, which the
library projects read so far hold; a password-protected unit; a library
project (`.slr`); the XML form of a variable table. The tests for these build
the payload they need in memory.
