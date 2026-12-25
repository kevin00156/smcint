"""The IDE's store: its projects, who has one open, and one as a project file
(SPEC 6.3).

The store is a folder with a sub-folder for every project, named by the
project's id. smcint/store/entries.py lists them and says which an IDE has
open, smcint/store/process.py is the one question that takes Windows to
answer, and smcint/store/pack.py writes an entry out as a project file.

Every function is told which folder the store is. The IDE's own is
`entries.DEFAULT`, and nothing here reaches for it unasked.
"""
