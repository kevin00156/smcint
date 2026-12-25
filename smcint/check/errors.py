"""Why something was not checked.

A file `check` cannot write for the compiler is neither an error in the
text nor a pass: the compiler was never asked (SPEC D8). Everything that
finds itself outside what has been seen of the IDE's own files raises
`Unwritten`, and whoever catches it reports the units that needed the file
as `unchecked`, with the message as the reason.
"""


class Unwritten(Exception):
    """A file for the compiler could not be written, and the message says
    what about the project or the text is the reason."""
