"""The IDE's windows other than its main one, as plain data, and which is
which.

The desktop hands up what a window holds; nothing here calls Windows. A
window is recognised by an element inside it that carries an identity,
which no display language changes. The message box is the exception: every
question the IDE asks is the same view, so what a message box means is read
from its sentence (smcint/ide/texts.py).

Measured on Sysmac Studio 1.63:

- a message box is a window with the automation id `MessageBoxView`; its
  sentence is the value of its one text box, and its buttons come in the
  order affirmative first;
- a progress window holds a progress bar: a `ProgressBar` while building,
  a `CircularProgressBar` while importing;
- the XML import window holds a text box `FilePathArea_FilePath`;
- the compare window of an overwriting import holds a grid
  `CompareResultDataGrid`, and eight buttons below it that have no identity
  but their order;
- the file dialog is the system's, class `#32770`, whose file name box is
  the dialog item 1148.
"""
from dataclasses import dataclass, field

from smcint.ide import texts

MESSAGE = "message"
PROGRESS = "progress"
IMPORT = "import_window"
COMPARE = "compare_window"
FILE = "file_dialog"
UNKNOWN = "unknown"

# Everything `meaning_of` can call a message box.
MESSAGES = frozenset({MESSAGE, texts.REBUILD_CONFIRMATION, texts.SAVE_NOTICE,
                      texts.IMPORT_DONE, texts.DELETE_QUESTION,
                      texts.SAVE_ON_EXIT, texts.SELECTION_WRONG,
                      texts.SIZING_CONFIRMATION,
                      texts.SIZING_OTHER_CONTROLLER, texts.SIZING_DONE,
                      texts.SIZING_DONE_SKIPPING, *texts.SIZING_REFUSALS})

BUTTON = 50000
EDIT = 50004

FILE_DIALOG_CLASS = "#32770"
FILE_NAME_BOX = "1148"
MESSAGE_VIEW = "MessageBoxView"
PROGRESS_CLASSES = ("ProgressBar", "CircularProgressBar")
IMPORT_FILE_BOX = "FilePathArea_FilePath"
IMPORT_BROWSE = "FilePathArea_ShowSelectFileDialogButton"
IMPORT_EXECUTE = "OkButton"
COMPARE_GRID = "CompareResultDataGrid"
CONTENT_BUTTON_CLASS = "Button"
COMPARE_BUTTONS = 8
COMPARE_OVERWRITE_ALL = 3
COMPARE_CLOSE = 5


@dataclass(frozen=True)
class Main:
    """A Sysmac Studio main window."""

    hwnd: int
    pid: int
    title: str


@dataclass(frozen=True)
class Item:
    """One element of a window. `handle` is the desktop's, to press it by."""

    kind: int = 0
    class_name: str = ""
    identity: str = ""
    name: str = ""
    value: str = ""
    enabled: bool = True
    handle: object = field(default=None, compare=False, repr=False)
    # Read of menu items only, where an IDE just started can show an item
    # that cannot be pressed yet; every other item is taken to be.
    pressable: bool = True


@dataclass(frozen=True)
class Listed:
    """One row of the start page's list of projects: the name in its first
    column, and whether it is the row chosen."""

    name: str
    selected: bool = False
    handle: object = field(default=None, compare=False, repr=False)


@dataclass(frozen=True)
class Choice:
    """A list that drops down, by what it says is chosen in it: the names
    of its chosen items, one as a rule."""

    chosen: tuple = ()
    handle: object = field(default=None, compare=False, repr=False)


@dataclass(frozen=True)
class NewProject:
    """The start page's form for a new project: the box for its name, the
    lists for the kind of project, the category of device, the device's
    model and detail and its version, and the button that makes it."""

    name: Item
    kind: Choice
    category: Choice
    model: Choice
    detail: Choice
    version: Choice
    create: Item


@dataclass(frozen=True)
class Window:
    hwnd: int
    title: str = ""
    class_name: str = ""
    identity: str = ""
    items: tuple = ()
    element_class: str = ""

    def identified(self, identity):
        return [item for item in self.items if item.identity == identity]

    def one(self, identity):
        """The one item with this identity, or None."""
        found = self.identified(identity)
        return found[0] if len(found) == 1 else None

    @property
    def buttons(self):
        return [item for item in self.items if item.kind == BUTTON]


def kind_of(window):
    """Which of the IDE's windows this is."""
    if window.class_name == FILE_DIALOG_CLASS:
        return FILE if window.identified(FILE_NAME_BOX) else UNKNOWN
    if window.identity == MESSAGE_VIEW:
        return MESSAGE
    for identity, kind in ((IMPORT_FILE_BOX, IMPORT), (COMPARE_GRID, COMPARE)):
        if window.identified(identity):
            return kind
    if any(item.class_name in PROGRESS_CLASSES for item in window.items):
        return PROGRESS
    return UNKNOWN


def meaning_of(window):
    """What the window is to an operation.

    A message box is the meaning of its sentence, or `MESSAGE` when the
    sentence is none the helper knows; every other window is its kind.
    """
    kind = kind_of(window)
    if kind != MESSAGE:
        return kind
    return texts.meaning_of(text_of(window)) or MESSAGE


def text_of(window):
    """What the window says, for a person and for the result.

    A message box says its sentence. Of any other window everything that
    has a name or a value is given, because a question is often not a text
    element (a box, a pane's name), and guessing which element matters
    would lose the one that did.
    """
    if window.identity == MESSAGE_VIEW:
        boxes = [item for item in window.items if item.kind == EDIT]
        if len(boxes) == 1:
            return boxes[0].value
    said = []
    for item in window.items:
        if item.kind == BUTTON:
            continue
        said.extend(part for part in (item.name, item.value)
                    if part and part not in said)
    return "\n".join(said)


def shown(window):
    """The window as the result carries it."""
    return {"title": window.title, "text": text_of(window),
            "buttons": [button.name for button in window.buttons]}


def answers(window):
    """A message box's buttons, the affirmative one first.

    A title bar's buttons are elements too; they are the system's and have
    no class, which is what tells them from the window's own.
    """
    return [item for item in window.buttons
            if item.class_name == CONTENT_BUTTON_CLASS]


def compare_buttons(window):
    """The compare window's own buttons in their order, or None while the
    window is still putting them up (SPEC 9.1 F26).

    The buttons of its rows carry identities, so what is left is the row
    below the grid.
    """
    own = [item for item in answers(window) if not item.identity]
    return own if len(own) == COMPARE_BUTTONS else None
