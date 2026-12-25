"""Which helper this is: a hash of the files it is made of.

The helper a task starts is a copy that `smcint setup` put where only an
administrator can write (SPEC D17), and a copy can be older than the smcint
that calls it. A release number would not tell the two apart between
releases, and would have to be remembered at every change; the files
themselves cannot be forgotten.

It is worked out by the code that runs, each time, from the files it was
loaded from. A hash stored beside the copy at install time would say what
was installed, and the question is what is running.

The files are the modules directly in this package, and that list is also
exactly what `setup` copies (smcint/ide/install.py): what is hashed and
what is installed cannot come apart.
"""
import hashlib
import os

PACKAGE = os.path.dirname(os.path.abspath(__file__))


def sources(package=PACKAGE):
    """The names of the files that are the helper, in a fixed order."""
    return sorted(name for name in os.listdir(package)
                  if name.endswith(".py"))


def of(package=PACKAGE):
    """The hash of the helper in this folder."""
    digest = hashlib.sha256()
    for name in sources(package):
        with open(os.path.join(package, name), "rb") as handle:
            data = handle.read()
        # Name and length go in with the bytes, so that moving a line from
        # the end of one file to the start of the next is a change.
        digest.update(b"%s\0%d\0" % (name.encode("utf-8"), len(data)))
        digest.update(data)
    return digest.hexdigest()
