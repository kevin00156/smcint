"""check: the text compiled by the vendor compiler, with no IDE (SPEC 6.4).

The compiler is the program an installed Sysmac Studio builds with, and it
takes files the IDE writes for it during a build. This package writes those
files itself, from the text tree and the project, every time and from
nothing (SPEC D8):

- smcint/check/text.py: what is to be checked, read off disk;
- smcint/check/library.py: which of the install's libraries the project's
  controller is compiled against;
- smcint/check/generate.py: the files, with smcint/check/names.py and
  smcint/check/literals.py for how a type and an initial value are
  written in them;
- smcint/check/externals.py: the one check the compiler cannot make;
- smcint/check/compiler.py: the compiler, asked about one file;
- smcint/check/located.py: a line the compiler names, found in the text;
- smcint/check/run.py: the command.

Every rule here was read off files the IDE wrote in builds of its own
(SPEC 9.1 F51 to F56, F110). What those builds did not show is not guessed: it
raises `Unwritten` (smcint/check/errors.py) and the unit is reported as
not checked.
"""
