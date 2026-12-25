"""How a command reaches a project: where it is, whether an IDE has it
open, through that IDE when one has, and by writing it when none has
(SPEC D1, D9, D11, D18, D19).

smcint/sync says what an export, a compare or the plan of an import is, on
a project it is handed. This package is what hands it over, and what does
to an open IDE the things a plan asks for:

- smcint/reach/where.py: the project file or the store project a command
  line names, and the IDE that has it open;
- smcint/reach/helper.py: that IDE, asked one operation at a time;
- smcint/reach/saved.py: the project as the IDE has just saved it;
- smcint/reach/importing.py: `import` into a project an IDE has open,
  smcint/reach/direct.py: `import` into one no IDE has open, and
  smcint/reach/backup.py, the copy either keeps first;
- smcint/reach/building.py: `build` in that IDE, and its error list in the
  files and lines of the text;
- smcint/reach/started.py: an IDE started on a copy of a project nobody has
  open, for a build, and closed again.

Nothing here touches the IDE or Windows itself. The IDE is asked through a
call with the signature of `smcint.ide.call.ask`, and that call, the store's
folder and the clock are a command's surroundings
(smcint/reach/surroundings.py): handed in, so that every step can be tried
with no IDE on the machine.
"""
