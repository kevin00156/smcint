"""What the XML form refuses."""


class NoForm(Exception):
    """The file format has no way to say this, and the message says what.

    Raised instead of leaving the thing out: a unit sent without it would
    arrive in the project as something the text did not say.
    """
