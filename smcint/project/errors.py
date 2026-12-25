"""What reading a project can refuse, by layer.

One base so that a command can stop on "this project cannot be read" without
listing the layers, and three names so that the caller who cares can tell a
file that is not a project from a payload smcint does not understand: the
first stops the command, the second only takes one unit out of the sync
(SPEC D7).
"""


class ProjectError(Exception):
    """The project, or a part of it, is not what smcint can read."""


class ContainerError(ProjectError):
    """The path does not hold a Sysmac Studio project."""


class IndexFormatError(ProjectError):
    """The index entry is not the tree of entities smcint expects."""


class CodecError(ProjectError):
    """A payload is not in the form its codec reads."""
