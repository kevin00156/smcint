"""What the helper does to an IDE (SPEC 6.5).

Each operation takes the desktop, the request's arguments and a record to
fill, and either finishes or raises saying what it saw. The desktop is the
only way to the IDE (smcint/ide/desktop.py); what is decided here is decided
on plain data, so that it can be tried without an IDE.

Every wait in this file looks at all the IDE's windows, not only for the
one it waits for. A progress window may pass. Any other window that the
step did not name ends the operation and is left as it is: the helper
answers no question it was not told the answer to.
"""
import ntpath
import os
from dataclasses import dataclass, field

from smcint.ide import build, deletion, dialogs, menus, rack, request, \
    texts, titles, typeeditor
from smcint.ide.errors import Disabled, IdeError, NoWindow, TimedOut, UnexpectedDialog

# How often the IDE is looked at while a window is waited for, how long a
# window may take to come up after what should raise it, and how long the
# IDE may take over work of its own when the request sets no bound.
LOOK_EVERY_S = 0.25
APPEARS_WITHIN_S = 15
# An IDE just started has Rebuild Controller disabled for a while after it
# shows the project (SMC-1, 1.54 cold: build failed at 74 s from start).
ENABLED_WITHIN_S = 120
ENABLED_LOOK_EVERY_S = 2
PATIENCE_S = {request.SAVE: 120, request.REBUILD: 600,
              request.IMPORT_XML: 300, request.IMPORT_SIZING: 300,
              request.DELETE_UNITS: 60,
              request.OPEN: 300, request.CLOSE: 60,
              request.DELETE_TYPES: 600, request.CLOSE_PROJECT: 120,
              request.OPEN_LISTED: 300, request.CLOSE_START_PAGE: 60,
              request.NEW_PROJECT: 300, request.ADD_RACK_UNITS: 120,
              request.SET_OPTION_BOARD: 60}

# How long a unit may take to show in the rack after Return on its row of
# the toolbox; it took under a second whenever it went in.
INSERTS_WITHIN_S = 5

# How many characters of a controller's detail a file of motor sizing tool
# results holds (smcint/sync/adding.py).
DETAIL_CHARS = 4

# The lists of the new project form that are typed into, in the order they
# are: each is made anew when the one before it changes.
_TYPED = ("model", "detail", "version")
# The lists before them, each set to the first it has.
_FIRST = ("kind", "category")
# How long a list that was typed into may go on showing something else
# before it is typed into again.
TYPE_AGAIN_S = 3.0

# The IDE is at rest when it answers and shows no other window this many
# times running. Once is not enough: a press returns before the IDE has
# begun what was pressed, and between two of its windows there is a moment
# with none.
REST_LOOKS = 3
REST_EVERY_S = 0.5

# How often a list is looked at while it is waited for to move or to hold
# still: a page of it is read in one call (smcint/ide/uia.py), so a look
# costs little.
PAGE_EVERY_S = 0.1

# How long a list that was told to scroll may stay where it was before it
# is told again (smcint/ide/desktop.py).
SCROLL_AGAIN_S = 1.0

BUILD_EVERY_S = 3

_YES, _NO, _CANCEL = 0, 1, 2


@dataclass
class Record:
    """What a run has to show for itself, filled as it goes.

    An operation that fails halfway has still met windows and may have
    deleted units, and its caller has to hear of both.
    """

    ide: dict | None = None
    data: dict = field(default_factory=dict)
    notes: list = field(default_factory=list)
    windows: list = field(default_factory=list)
    # The main window, when it was found minimised and shown again for the
    # operation (`_begin`).
    restored: object = None
    # How often the IDE's window was found in front and the foreground
    # handed back (`_Work.give_back`).
    handed_back: int = 0
    _passed: set = field(default_factory=set)

    def met(self, meaning, window, answer=None):
        """A window the operation dealt with, and the button it pressed."""
        self.windows.append(dict(dialogs.shown(window), meaning=meaning,
                                 answer=answer))

    def passed(self, window):
        """A window that asked nothing, once however often it was seen."""
        if window.hwnd not in self._passed:
            self._passed.add(window.hwnd)
            self.met(dialogs.kind_of(window), window)


class _Work:
    """One operation on one IDE window."""

    def __init__(self, desk, main, project, patience, record):
        self.desk = desk
        self.main = main
        self.project = project
        self.patience = patience
        self.record = record
        # Whatever a person was working in when the helper came, before
        # anything has been done to the IDE.
        self.front = desk.foreground()

    def look(self):
        """The IDE's other windows, or None while it cannot say.

        Every step begins with a look, so this is also where the window is
        checked to be still the project's: an IDE that has gone to another
        project, or to its start page, is not touched again.
        """
        title = self.desk.title(self.main)
        if titles.project_of(title) != self.project:
            raise NoWindow("the IDE window no longer shows the project %r; "
                           "its title is %r" % (self.project, title))
        if not self.desk.answers(self.main):
            return None
        try:
            return self.desk.windows(self.main)
        except OSError:
            # A window that closes while it is being read.
            return None

    def _pass(self, window, when):
        """Watch a window go by that asks nothing: a progress window, or one
        with no button of its own and nothing to say, as the IDE puts up
        for a moment after a save (SPEC 9.1 F77). It still keeps the IDE
        from being at rest."""
        said = dialogs.text_of(window)
        if dialogs.kind_of(window) != dialogs.PROGRESS \
                and (dialogs.answers(window)
                     or (said and not texts.is_progress(said))):
            raise UnexpectedDialog(dialogs.shown(window), when)
        self.record.passed(window)

    def _waiting(self, within, when, for_what):
        """Turns of a wait: yields until the time is up, then raises.

        Each turn gives the foreground back, should the IDE have it
        (`give_back`)."""
        deadline = self.desk.now() + within
        while True:
            self.give_back()
            yield
            if self.desk.now() >= deadline:
                raise TimedOut("%s, %s within %d s"
                               % (when, for_what, within))
            self.desk.sleep(LOOK_EVERY_S)

    def meet(self, wanted, within, when, beside=()):
        """Wait for a window that means one of `wanted`.

        `beside` are the windows known to be up meanwhile.
        """
        for _turn in self._waiting(within, when,
                                   "no window came up that is one of: "
                                   + ", ".join(sorted(wanted))):
            for window in self.look() or ():
                meaning = dialogs.meaning_of(window)
                if meaning in wanted:
                    return meaning, window
                if meaning not in beside:
                    self._pass(window, when)

    def until(self, hwnd, ready, within, when, beside=()):
        """Wait until the window with this handle is `ready`, and give what
        `ready` made of it. `ready` is named after what it waits for."""
        for _turn in self._waiting(
                within, when, "its window did not come to the state '%s'"
                % ready.__name__.replace("_", " ")):
            for window in self.look() or ():
                if window.hwnd == hwnd:
                    made = ready(window)
                    if made:
                        return made
                elif dialogs.meaning_of(window) not in beside:
                    self._pass(window, when)

    def gone(self, window, when):
        """Wait until a window that was answered has closed."""
        for _turn in self._waiting(APPEARS_WITHIN_S, when,
                                   "the window titled %r did not close"
                                   % window.title):
            seen = self.look()
            if seen is not None and all(other.hwnd != window.hwnd
                                        for other in seen):
                return

    def rest(self, when):
        """Wait until the IDE has finished what it was set to do."""
        calm = 0
        for _turn in self._waiting(self.patience, when,
                                   "the IDE did not come to rest"):
            seen = self.look()
            for window in seen or ():
                self._pass(window, when)
            calm = calm + 1 if seen == [] else 0
            if calm == REST_LOOKS:
                return
            self.desk.sleep(REST_EVERY_S - LOOK_EVERY_S)

    def listed(self, when):
        """The start page's list of projects, or None while the IDE cannot
        say or a window of its own is passing.

        The page is acted on only after a look that found nothing else up:
        the button that opens the row chosen has the one that deletes it
        beside it, and a window nobody named may be asking about either.
        """
        seen = self.look()
        for window in seen or ():
            self._pass(window, when)
        return self.desk.listed_projects(self.main) if seen == [] else None

    def until_chosen(self, project, when):
        """Wait until the list of projects has the row of this name, and
        no other, as the one chosen."""
        for _turn in self._waiting(APPEARS_WITHIN_S, when,
                                   "the list did not have the row %r and "
                                   "no other chosen" % project):
            chosen = [row.name for row in self.listed(when) or ()
                      if row.selected]
            if chosen == [project]:
                return

    def press(self, item, what):
        if item is None or not item.enabled:
            raise IdeError("%s cannot be pressed: it is %s"
                           % (what, "missing" if item is None
                              else "disabled"))
        try:
            self.desk.press(item)
        finally:
            self.give_back()

    def act(self, do, *arguments):
        """Do something to the IDE that is not a press, such as choosing
        on its start page, and give the foreground back after it."""
        try:
            return do(*arguments)
        finally:
            self.give_back()

    def give_back(self):
        """Hand the foreground back to the window that had it when the
        helper came, if the IDE has taken it since (SPEC 6.5). Nothing the
        helper does to the IDE takes it on 1.68 (SPEC 9.1 F71); this is
        for an IDE or a Windows that was not measured, and it also hands
        back a person who clicked into the IDE meanwhile. Each time is
        counted, for the record to say (`foreground_note`): a net that
        catches without a word hides the day the IDE takes it again."""
        hwnd, pid = self.front
        if hwnd and pid != self.main.pid \
                and self.desk.foreground()[1] == self.main.pid:
            self.desk.give_foreground(hwnd)
            self.record.handed_back += 1

    def answer(self, meaning, box, index, of, when):
        """Press one button of a message box that has `of` of them."""
        buttons = dialogs.answers(box)
        if len(buttons) != of:
            raise UnexpectedDialog(dialogs.shown(box), when)
        self.press(buttons[index], "the answer to %r" % box.title)
        self.record.met(meaning, box, buttons[index].name)
        self.gone(box, when)

    def choose(self, route, what):
        """Press a menu item of the main window, which is looked at once
        more first: this is where the helper acts on the window itself."""
        self.look()
        try:
            menus.choose(self.desk, self.main, route, what)
        finally:
            self.give_back()

    def choose_once_enabled(self, route, what, within):
        """`choose`, waiting while the item is disabled; the menu is
        closed again between looks."""
        deadline = self.desk.now() + within
        while True:
            try:
                return self.choose(route, what)
            except Disabled:
                if self.desk.now() >= deadline:
                    raise
            self.desk.sleep(ENABLED_LOOK_EVERY_S)

    def items(self):
        """The project tree: (handle, path of labels) for every item."""
        return [(handle, tuple(map(deletion.clean, path)))
                for handle, path in self.desk.tree(self.main)]

    def view(self):
        try:
            return self.desk.build_view(self.main)
        except OSError:
            return None


def _main(desk, arguments):
    """The one IDE window the request means."""
    project, pid = arguments["project"], arguments.get("pid")
    windows = desk.main_windows()
    hits = [main for main in windows
            if titles.project_of(main.title) == project
            and pid in (None, main.pid)]
    if len(hits) != 1:
        raise NoWindow(
            "%d IDE windows show the project %r%s; the IDE windows are: %s"
            % (len(hits), project,
               "" if pid is None else " in process %d" % pid,
               _mains_said(desk)))
    return hits[0]


def _begin(desk, operation, arguments, record, may_be_up=frozenset()):
    """Find the window and make sure the IDE is not in the middle of
    something: a window that is up already is somebody else's, but for
    one that means one of `may_be_up`, which is then the work's `left`."""
    main = _main(desk, arguments)
    record.ide = {"pid": main.pid, "title": main.title,
                  "project": arguments["project"]}
    if desk.minimised(main):
        # A minimised window gives none of its controls the keyboard
        # focus, and the project tree is acted on through it (SPEC 9.1
        # F101). It is shown again behind whatever is in front, and
        # minimised again once the operation is through (`put_back`).
        desk.restore(main)
        record.restored = main
    work = _Work(desk, main, arguments["project"],
                 arguments.get("timeout", PATIENCE_S.get(operation)), record)
    when = "before anything was done"
    for _turn in work._waiting(APPEARS_WITHIN_S, when,
                               "the IDE did not answer"):
        seen = work.look()
        if seen is not None:
            break
    work.left = None
    if len(seen or ()) == 1 and dialogs.meaning_of(seen[0]) in may_be_up:
        work.left = seen[0]
    elif seen:
        raise UnexpectedDialog(dialogs.shown(seen[0]), when)
    return work


def put_back(desk, record, done):
    """Leave an IDE that was found minimised as its user had it: minimised
    again after an operation that went through. One that did not may have
    left a window up for a person to answer, so the IDE then stays as the
    operation showed it, and the record says so."""
    if record.restored is None:
        return
    if done:
        desk.minimise(record.restored)
    else:
        record.notes.append("the IDE's window was minimised; it was shown "
                            "again for the operation, and is left showing")


def foreground_note(record):
    """Say in the record that the foreground was handed back, once for
    the whole run. Which of the two brought the IDE to the front the
    helper cannot tell, so the note names both."""
    if record.handed_back:
        record.notes.append(
            "the IDE's window was found in front %d time(s) while the "
            "helper worked, the IDE having taken the foreground or a "
            "person having clicked into it, and the foreground was handed "
            "back to the window that had it before" % record.handed_back)


def find(desk, _arguments, record):
    record.data["windows"] = [
        {"pid": main.pid, "title": main.title,
         "project": titles.project_of(main.title),
         "start_page": titles.project_of(main.title) is None}
        for main in desk.main_windows()]


def tree(desk, arguments, record):
    work = _begin(desk, request.TREE, arguments, record)
    record.data["items"] = [{"path": list(path)}
                            for _handle, path in work.items()]


def save(desk, arguments, record):
    work = _begin(desk, request.SAVE, arguments, record)
    work.choose(menus.SAVE, "File > Save")
    work.rest("after File > Save")


def rebuild(desk, arguments, record):
    """Rebuild, and read the view; then Check All Programs, and read the
    view again, as `check`.

    The Rebuild compiles every program and says whether the build fails.
    What only the check lists is missing from its view: a warning for each
    network-published global variable that tasks share, 110 of them in
    one project, which is what an engineer pressing F7 sees (SPEC 9.1
    F114). Build Controller lists none of them either.
    """
    work = _begin(desk, request.REBUILD, arguments, record)
    when = "after Project > Rebuild Controller"
    work.choose_once_enabled(menus.REBUILD, "Project > Rebuild Controller",
                             ENABLED_WITHIN_S)
    meaning, box = work.meet({texts.REBUILD_CONFIRMATION},
                             APPEARS_WITHIN_S, when)
    started = desk.now()
    work.answer(meaning, box, _YES, 2, when)
    record.data.update(build.parse(_built(work, started, when)))
    record.data["seconds"] = round(desk.now() - started, 1)
    when = "after Project > Check All Programs"
    work.choose_once_enabled(menus.CHECK_ALL, "Project > Check All Programs",
                             ENABLED_WITHIN_S)
    record.data["check"] = build.parse(_built(work, desk.now(), when))
    for view, what in ((record.data, "build"),
                       (record.data["check"], "check")):
        if not view["complete"]:
            record.notes.append(
                "the %s view shows fewer rows than it counts; the rows it "
                "has not made are missing" % what)


def _built(work, started, when):
    """Wait for the build to be over (SPEC 6.5); the view's last reading."""
    settled = build.Settled(started)
    desk = work.desk
    while True:
        work.give_back()
        seen = work.look()
        for window in seen or ():
            work._pass(window, when)
        reading = work.view() if seen == [] else None
        if settled.take(desk.now(), seen != [], reading):
            return reading
        if desk.now() - started >= work.patience:
            raise TimedOut("%s, the build view did not settle within %d s; "
                           "it last read %r" % (when, work.patience, reading))
        desk.sleep(BUILD_EVERY_S)


def import_xml(desk, arguments, record):
    path = arguments["path"]
    if not os.path.isfile(path):
        raise IdeError("there is no file %s to import" % path)
    work = _begin(desk, request.IMPORT_XML, arguments, record)
    when = "after Tools > IEC 61131-10 XML > Import"
    work.choose(menus.IMPORT_XML, "Tools > IEC 61131-10 XML > Import")
    meaning, window = work.meet({texts.SAVE_NOTICE, dialogs.IMPORT},
                                APPEARS_WITHIN_S, when)
    if meaning == texts.SAVE_NOTICE:
        work.answer(meaning, window, _YES, 2, when)
        meaning, window = work.meet({dialogs.IMPORT}, work.patience, when)
    record.met(meaning, window)
    window = _file_chosen(work, window, path)
    when = "after Execute in the import window"
    work.press(window.one(dialogs.IMPORT_EXECUTE), "Execute")
    meaning, window = work.meet({dialogs.COMPARE, texts.IMPORT_DONE},
                                work.patience, when, beside={dialogs.IMPORT})
    record.data["overwrote"] = meaning == dialogs.COMPARE
    if meaning == dialogs.COMPARE:
        _overwrite_all(work, window)
        meaning, window = work.meet({texts.IMPORT_DONE}, work.patience,
                                    "after the compare window was closed")
    work.answer(meaning, window, 0, 1, "at the end of the import")
    work.rest("after the import")


def import_sizing(desk, arguments, record):
    """Tools > Import Motor sizing tool Results, of one file (SPEC 6.5).

    The IDE asks first, then wants the file from the system's file dialog,
    and ends on one of two sentences: done, or done with some of the file
    skipped, which only its Output tab details. Which one goes into the
    data, with what the Output tab was read to hold. A file it refuses
    whole is answered too, so that the IDE is left with nothing up, and
    the operation then fails with the IDE's sentence.

    An import's end that a run before left up (one that failed on the
    way) is answered instead, and nothing more is imported: `resumed`.
    """
    path = arguments["path"]
    if not os.path.isfile(path):
        raise IdeError("there is no file %s to import" % path)
    ends = {texts.SIZING_DONE, texts.SIZING_DONE_SKIPPING,
            *texts.SIZING_REFUSALS}
    other = texts.SIZING_OTHER_CONTROLLER
    work = _begin(desk, request.IMPORT_SIZING, arguments, record,
                  ends | {other})
    if work.left is not None and dialogs.meaning_of(work.left) == other:
        # The question of an import that a run before did not get through:
        # its file is that run's, so it is answered No, and this run's
        # import begins anew.
        work.answer(other, work.left, _NO, 2,
                    "before anything was imported")
        work.rest("after an earlier import was called off")
        work.left = None
    record.data["resumed"] = work.left is not None
    if work.left is not None:
        return _sizing_end(work, dialogs.meaning_of(work.left), work.left)
    when = "after Tools > Import Motor sizing tool Results"
    work.choose(menus.IMPORT_SIZING, "Tools > Import Motor sizing tool "
                "Results")
    # A controller with errors is refused before anything is asked.
    meaning, window = work.meet({texts.SIZING_CONFIRMATION, *ends},
                                APPEARS_WITHIN_S, when)
    if meaning != texts.SIZING_CONFIRMATION:
        return _sizing_end(work, meaning, window)
    work.answer(meaning, window, _YES, 2, when)
    _meaning, dialog = work.meet({dialogs.FILE}, APPEARS_WITHIN_S,
                                 "after the import was confirmed")
    desk.set_file(dialog, path)
    record.met(dialogs.FILE, dialog, path)
    # The file dialog takes a moment to close after its OK.
    when = "after the file dialog was given %s" % path
    meaning, window = work.meet(ends | {other}, work.patience, when,
                                beside={dialogs.FILE})
    if meaning == other:
        _same_controller_cut_short(work, window, when)
        meaning, window = work.meet(ends, work.patience, when)
    return _sizing_end(work, meaning, window)


def _same_controller_cut_short(work, box, when):
    """Answer the IDE's question whether to import a file made for another
    controller than the project's: Yes when the file's is the project's
    with its detail cut to the four characters the file's schema takes,
    in the same version, and No to anything else, which fails.

    The file is written from the project's own controller
    (smcint/sync/adding.py), and an NX1P2's detail has six characters
    (SPEC 9.1 F105). Any other difference is one nobody meant.
    """
    said = dialogs.text_of(box)
    _meaning, (ours, our_version, theirs, their_version) = texts.filled(said)
    model, _joint, detail = theirs.rpartition("-")
    if our_version == their_version and ours != theirs and model \
            and len(detail) == DETAIL_CHARS and ours.startswith(theirs):
        work.answer(texts.SIZING_OTHER_CONTROLLER, box, _YES, 2, when)
        return
    work.answer(texts.SIZING_OTHER_CONTROLLER, box, _NO, 2, when)
    raise IdeError("%s, the IDE said the file is for another controller "
                   "than the project's, and it was answered No: %s"
                   % (when, texts.plain(said)))


def close_project(desk, arguments, record):
    """File > Close: the IDE closes the project and stays, on its start
    page (SPEC 6.5). The project is saved before this is asked, so a
    question on the way, one to save above all, is one nobody here knows
    the answer to: it ends the operation and stays up."""
    work = _begin(desk, request.CLOSE_PROJECT, arguments, record)
    when = "after File > Close"
    work.choose(menus.CLOSE_PROJECT, "File > Close")
    _settled(work, None, when, "the IDE still shows the project")


def open_listed(desk, arguments, record):
    """On the start page of the IDE of this process, open the project of
    this name from the list of projects there, and wait until it is open
    (SPEC 6.5).

    Only a window of that process that shows no project is looked at.
    Its Open Project view is chosen, and the list waited for until a row
    has the name; only a name that exactly one row has is chosen, and it
    is opened by the button for it only once the list says that row and
    no other is the one chosen: the list is of the engineer's projects,
    and the project opened is the one an IDE then holds (SPEC 9.1 F90).
    A window nobody named that comes up on the way, before the button is
    pressed as after, ends the operation and stays up.
    """
    project, pid = arguments["project"], arguments["pid"]
    main = _start_page(desk, pid)
    record.ide = {"pid": main.pid, "title": main.title, "project": project}
    work = _Work(desk, main, None, arguments.get(
        "timeout", PATIENCE_S[request.OPEN_LISTED]), record)
    when = "on the start page"
    _idle(work, when)
    if not work.act(desk.show_projects, main):
        raise IdeError("%s, there is no one Open Project to choose" % when)
    row = _listed_once(work, project, when)
    work.act(desk.choose_listed, row)
    work.until_chosen(project, when)
    work.press(desk.open_button(main), "Open on the start page")
    work.project = project
    when = "after %r was opened from the start page" % project
    _settled(work, project, when, "the IDE did not show the project")
    work.rest(when)


def _listed_once(work, project, when):
    """The one row of the list of projects that has this name, waited for
    while the list is being made."""
    deadline = work.desk.now() + APPEARS_WITHIN_S
    while True:
        rows = work.listed(when) or []
        hits = [row for row in rows if row.name == project]
        if hits or work.desk.now() >= deadline:
            break
        work.desk.sleep(LOOK_EVERY_S)
    if len(hits) != 1:
        raise IdeError("%s, the list of projects has %d rows, %d of them "
                       "named %r, so none was opened"
                       % (when, len(rows), len(hits), project))
    return hits[0]


def close_start_page(desk, arguments, record):
    """Ask the IDE of this process to close while it shows its start page,
    and wait until the process has gone (SPEC 6.5).

    An IDE with no project open has nothing to lose, so it is the one IDE
    closed on a process id alone: `close` finds its window by the project
    in the title, and an IDE that `import --reopen` left on its start page
    has none. A question on the way is one nobody here knows the answer
    to: it ends the operation and stays up.
    """
    pid = arguments["pid"]
    main = _start_page(desk, pid)
    record.ide = {"pid": main.pid, "title": main.title, "project": None}
    work = _Work(desk, main, None, arguments.get(
        "timeout", PATIENCE_S[request.CLOSE_START_PAGE]), record)
    _idle(work, "before the IDE on its start page was asked to close")
    desk.close(main)
    when = "after the IDE on its start page was asked to close"
    for _turn in work._waiting(work.patience, when, "the IDE did not close"):
        if not desk.running(pid):
            return
        for window in _beside(desk, main):
            work._pass(window, when)


def _idle(work, when):
    """Wait until the IDE answers; a window of it that is up already is
    somebody's unfinished business, and ends the operation."""
    for _turn in work._waiting(APPEARS_WITHIN_S, when,
                               "the IDE did not answer"):
        seen = work.look()
        if seen is not None:
            break
    if seen:
        raise UnexpectedDialog(dialogs.shown(seen[0]), when)


def _start_page(desk, pid):
    """The one main window of this process, if it shows no project."""
    mains = [main for main in desk.main_windows()
             if main.pid == pid and titles.project_of(main.title) is None]
    if len(mains) != 1:
        raise NoWindow("%d IDE windows of process %d show their start page; "
                       "the IDE windows are: %s"
                       % (len(mains), pid, _mains_said(desk)))
    return mains[0]


def _mains_said(desk):
    return ", ".join("%r (process %d)" % (main.title, main.pid)
                     for main in desk.main_windows()) or "none"


def _settled(work, project, when, for_what):
    """Wait until the main window shows `project` (None: the start page)
    and the IDE holds no other window, passing what asks nothing."""
    calm = 0
    for _turn in work._waiting(work.patience, when, for_what):
        shown = titles.project_of(work.desk.title(work.main))
        seen = _beside(work.desk, work.main) \
            if work.desk.answers(work.main) else None
        for window in seen or ():
            work._pass(window, when)
        calm = calm + 1 if shown == project and seen == [] else 0
        if calm == REST_LOOKS:
            return


def _sizing_end(work, meaning, window):
    said = dialogs.text_of(window)
    work.answer(meaning, window, 0, 1, "at the end of the import")
    if meaning in texts.SIZING_REFUSALS:
        raise IdeError("the IDE refused the file: %s" % said)
    work.record.data["skipped"] = meaning == texts.SIZING_DONE_SKIPPING
    work.rest("after the import")
    work.record.data["output"] = work.desk.output(work.main)


def _file_chosen(work, window, path):
    """Put the path into the import window; the window as it then is.

    The file box takes no text itself. Its Browse button opens the system's
    file dialog, and that takes the path as a window message (SPEC D16).
    What the box shows afterwards is read back, because it is what Execute
    will import.
    """
    when = "after Browse in the import window"
    work.press(window.one(dialogs.IMPORT_BROWSE), "Browse")
    _meaning, dialog = work.meet({dialogs.FILE}, APPEARS_WITHIN_S, when,
                                 beside={dialogs.IMPORT})
    work.desk.set_file(dialog, path)
    work.record.met(dialogs.FILE, dialog, path)

    def shows_the_file_and_can_execute(seen):
        box = seen.one(dialogs.IMPORT_FILE_BOX)
        execute = seen.one(dialogs.IMPORT_EXECUTE)
        return seen if box and _same_file(box.value, path) \
            and execute and execute.enabled else None

    return work.until(window.hwnd, shows_the_file_and_can_execute,
                      APPEARS_WITHIN_S,
                      "after the file dialog was given %s" % path,
                      beside={dialogs.FILE})


def _same_file(shown, path):
    """Do two Windows paths name one file, however each is written?"""
    return ntpath.normcase(ntpath.normpath(shown)) \
        == ntpath.normcase(ntpath.normpath(path))


def _overwrite_all(work, window):
    """In the compare window: overwrite all differences, then Close.

    Its buttons come up some seconds after the window (SPEC 9.1 F26), and
    the overwrite is known to be done when its button has gone grey.
    """
    when = "in the compare window"

    def can_overwrite(seen):
        buttons = dialogs.compare_buttons(seen)
        return buttons if buttons \
            and buttons[dialogs.COMPARE_OVERWRITE_ALL].enabled else None

    def has_overwritten(seen):
        buttons = dialogs.compare_buttons(seen)
        return buttons if buttons \
            and not buttons[dialogs.COMPARE_OVERWRITE_ALL].enabled else None

    buttons = work.until(window.hwnd, can_overwrite, work.patience, when)
    work.press(buttons[dialogs.COMPARE_OVERWRITE_ALL],
               "overwrite all differences")
    work.record.met(dialogs.COMPARE, window,
                    buttons[dialogs.COMPARE_OVERWRITE_ALL].name)
    buttons = work.until(window.hwnd, has_overwritten, work.patience, when)
    work.press(buttons[dialogs.COMPARE_CLOSE], "Close")
    work.gone(window, when)


def delete_units(desk, arguments, record):
    work = _begin(desk, request.DELETE_UNITS, arguments, record)
    deleted = record.data.setdefault("deleted", [])
    for label in arguments["labels"]:
        _delete(work, label)
        deleted.append(label)


def _delete(work, label):
    """Delete the one tree item with this label, or raise (SPEC D11)."""
    when = "after Edit > Delete with %r selected" % label
    _select(work, label)
    work.choose(menus.DELETE, "Edit > Delete")
    try:
        _meaning, box = work.meet(dialogs.MESSAGES, APPEARS_WITHIN_S, when)
    except TimedOut as exc:
        # The item does nothing and shows nothing when the tree has not
        # the focus (SPEC 9.1 F25): silence is not a deletion.
        raise IdeError("%s, no confirmation came up; nothing is taken to "
                       "have been deleted" % when) from exc
    buttons = dialogs.answers(box)
    if len(buttons) != 2:
        raise UnexpectedDialog(dialogs.shown(box), when)
    said = dialogs.text_of(box)
    if not deletion.confirms(said, label):
        work.answer(dialogs.MESSAGE, box, _NO, 2, when)
        raise IdeError(
            "%s, the IDE's question did not name exactly that item, so it "
            "was answered %r and nothing more was done. It said: %r"
            % (when, buttons[_NO].name, said))
    work.answer(texts.DELETE_QUESTION, box, _YES, 2, when)
    work.rest(when)
    if deletion.matching(deletion.units(work.items()), label):
        raise IdeError("%s and the answer %r, the project tree still has "
                       "the item" % (when, buttons[_YES].name))


def _select(work, label):
    """Select the item and give the tree the keyboard focus.

    Edit > Delete acts on whatever has the focus. Unless that is the tree,
    with this item selected, it must not be chosen at all. And the item is
    only ever looked for among the units: a label is not asked to be a
    unit's, it is found where units are.
    """
    found = deletion.matching(deletion.units(work.items()), label)
    if len(found) != 1:
        raise IdeError(
            "the project tree has %d units labelled %r, and exactly one is "
            "needed to delete it%s"
            % (len(found), label,
               "".join("; one at " + " > ".join(path)
                       for _handle, path in found)))
    selected, focused = work.desk.select(work.main, found[0][0])
    if not (selected and focused):
        raise IdeError(
            "the tree item %r could not be made the selected one with the "
            "keyboard focus on the tree (selected: %s, focus: %s), so "
            "Edit > Delete was not chosen" % (label, selected, focused))


def open_project(desk, arguments, record):
    """Start an IDE on a project file and wait until it has it open.

    The window worked on is one that was not there before and shows the
    project under the file's name: an IDE somebody else has open, or
    opens meanwhile, is not looked at, whatever it shows. An IDE that
    keeps its projects in its store opens a copy named after the file,
    with `_1`, `_2` and so on behind the name when its store has an entry
    of that name already (SPEC 9.1 F3, F30), and what it calls the project
    goes into the data.
    """
    path = arguments["path"]
    if not os.path.isfile(path):
        raise IdeError("there is no file %s to open" % path)
    patience = arguments.get("timeout", PATIENCE_S[request.OPEN])
    known = {main.hwnd for main in desk.main_windows()}
    # Into the record before anything is waited for: an IDE that never
    # shows the project is still running, and the caller has to say so.
    record.data["pid"] = desk.start(path)
    name = ntpath.splitext(ntpath.basename(path))[0]
    main = _arrived(desk, known, name, patience,
                    "after an IDE was started on %s" % path)
    project = titles.project_of(main.title)
    record.ide = {"pid": main.pid, "title": main.title, "project": project}
    record.data.update(pid=main.pid, project=project)
    _Work(desk, main, project, patience, record).rest(
        "after the IDE opened %s" % path)


def new_project(desk, arguments, record):
    """Start an IDE and have it make a project on its start page (SPEC
    6.5).

    The window worked on is the one that was not there before, and it
    has to show no project. Its New Project view is chosen and the form
    filled in with every list shut: the name is written into its box,
    the kind of project and the category of device are each set to the
    first their list has, a standard project and a controller, and the
    model, its detail and the unit version are typed into theirs. Create
    is pressed only once the form, read again, says the name and those
    three as they were asked for; a model that reads back says the
    category too, no other having it. What the kind of project then is
    cannot be read (SPEC 9.1 F99).

    Nothing is saved by this: the project is in the IDE and nowhere else
    until its caller has it saved. A run that fails before Create leaves
    an IDE on its start page, and one that fails after it an IDE that may
    show the project: the process is in the data from the start, and
    `created` says which.
    """
    name = arguments["name"]
    patience = arguments.get("timeout", PATIENCE_S[request.NEW_PROJECT])
    known = {main.hwnd for main in desk.main_windows()}
    record.data.update(pid=desk.start(), created=False)
    main = _on_start_page(desk, known, patience,
                          "after an IDE was started on no project")
    record.ide = {"pid": main.pid, "title": main.title, "project": None}
    record.data["pid"] = main.pid
    work = _Work(desk, main, None, patience, record)
    when = "on the start page"
    _idle(work, when)
    if not work.act(desk.show_new_project, main):
        raise IdeError("%s, there is no one New Project to choose" % when)
    for part in _TYPED:
        _type(work, part, arguments[part], when)
    # The name goes in last: the form was seen to put its own name back
    # into the box while its lists were being set (SPEC 9.1 F99).
    form = _named(work, name, when)
    said = dict({part: list(getattr(form, part).chosen) for part in _TYPED},
                name=form.name.value)
    record.data["form"] = said
    if said != dict({part: [arguments[part]] for part in _TYPED}, name=name):
        raise IdeError("%s, the form for a new project did not come to say "
                       "what was asked for, so Create was not pressed; it "
                       "says %r" % (when, said))
    work.press(form.create, "Create on the start page")
    record.data["created"] = True
    work.project = name
    when = "after the project %r was created" % name
    _settled(work, name, when, "the IDE did not show the project")
    work.rest(when)
    record.ide.update(title=desk.title(main), project=name)


def _on_start_page(desk, known, within, when):
    """Wait for the one main window that was not there to show its start
    page and answer. A window it raises that asks something is one nobody
    here knows the answer to; and with two new windows there is no saying
    which is the IDE that was started, so neither is worked on."""
    deadline = desk.now() + within
    while True:
        new = [main for main in desk.main_windows()
               if main.hwnd not in known]
        if len(new) > 1:
            raise IdeError("%s, %d IDE windows came up that were not there "
                           "before, so none was worked on: %s"
                           % (when, len(new), _mains_said(desk)))
        for main in new:
            for window in _beside(desk, main):
                if _asks(window):
                    raise UnexpectedDialog(dialogs.shown(window), when)
            if titles.project_of(main.title) is None and desk.answers(main):
                return main
        if desk.now() >= deadline:
            raise TimedOut("%s, no IDE window came to show its start page "
                           "within %d s" % (when, within))
        desk.sleep(LOOK_EVERY_S)


def _form(work, when):
    """The form for a new project, waited for until all of it is there
    and no other window of the IDE is up."""
    for _turn in work._waiting(APPEARS_WITHIN_S, when,
                               "the form for a new project was not there"):
        seen = work.look()
        for window in seen or ():
            work._pass(window, when)
        form = work.desk.new_project(work.main) if seen == [] else None
        if form is not None:
            return form


def _named(work, name, when):
    """Write the project's name into its box and wait until the box says
    it; the form as it then is. The keyboard focus is then taken out of
    the box, to a list of the form, as it is when a person has typed a
    name and goes on: a box may hand on what it holds only as it is
    left."""
    desk = work.desk
    deadline = desk.now() + APPEARS_WITHIN_S
    again = desk.now()
    while True:
        form = _form(work, when)
        if form.name.value == name:
            work.act(desk.leave_for, form.version)
            return _form(work, when)
        if desk.now() >= deadline:
            raise IdeError("%s, the box for the name of a new project was "
                           "written %r into and says %r"
                           % (when, name, form.name.value))
        if desk.now() >= again:
            work.act(desk.write, form.name, name)
            again = desk.now() + TYPE_AGAIN_S
        desk.sleep(LOOK_EVERY_S)


def _type(work, part, text, when):
    """Type a word into one list of the form, and wait until the list
    says that this, and nothing else, is what it shows. The list goes to
    the first of its items that begins with the word, so one that has no
    such item, or has a longer one first, ends the operation here."""
    desk = work.desk
    deadline = desk.now() + APPEARS_WITHIN_S
    again = desk.now()
    tries = work.record.data.setdefault("typed", {})
    while True:
        if desk.now() >= again:
            # A list that is still being made when it is typed into takes
            # nothing, and says so by showing what it showed. The kind of
            # project and the category say nothing that can be told
            # apart, so they are set again with every typing of the
            # model: the keys that the model's list did not take they did
            # not take either. The form is read anew for each list, one
            # that changes making the ones after it again.
            for first in _FIRST if part == _TYPED[0] else ():
                work.act(desk.first_of, work.main,
                         getattr(_form(work, when), first))
            work.act(desk.type_into, work.main,
                     getattr(_form(work, when), part), text)
            tries[part] = tries.get(part, 0) + 1
            again = desk.now() + TYPE_AGAIN_S
        shown = getattr(_form(work, when), part).chosen
        if shown == (text,):
            return
        if desk.now() >= deadline:
            raise IdeError("%s, the list for the %s of a new project was "
                           "typed %r into and shows %s: it has no such item, "
                           "or one that begins the same before it"
                           % (when, part, text,
                              ", ".join(map(repr, shown)) or "nothing"))
        desk.sleep(LOOK_EVERY_S)


def _arrived(desk, known, name, within, when):
    """Wait for a main window that was not there to show the project.

    A new window on its start page is taken for the one loading the file,
    and a window it raises that is no progress window is one nobody knows
    the answer to. A new window showing another project is somebody
    else's and is left alone.
    """
    deadline = desk.now() + within
    while True:
        for main in desk.main_windows():
            if main.hwnd in known:
                continue
            project = titles.project_of(main.title)
            if project is not None:
                if _is_copy_of(project, name):
                    return main
                continue
            for window in _beside(desk, main):
                if _asks(window):
                    raise UnexpectedDialog(dialogs.shown(window), when)
        if desk.now() >= deadline:
            raise TimedOut("%s, no IDE window showed the project %s within "
                           "%d s" % (when, name, within))
        desk.sleep(LOOK_EVERY_S)


def _asks(window):
    """Is this a window somebody has to answer?

    An IDE loading a project puts up windows of its own for a moment, a
    progress bar among them and one with nothing in it at all (seen once
    in seven starts). A window without a button of its own asks nothing
    and cannot be answered; one with a button and no progress bar is a
    question nobody here knows the answer to.
    """
    return dialogs.kind_of(window) != dialogs.PROGRESS \
        and bool(dialogs.answers(window))


def _is_copy_of(project, name):
    """Is this what an IDE calls the project of a file of this name?"""
    more = project[len(name):]
    return project.startswith(name) and (
        more == "" or (more[0] == "_" and more[1:].isdigit()))


def _beside(desk, main):
    """The IDE's other windows, none while they cannot be read."""
    try:
        return desk.windows(main) if desk.answers(main) else []
    except OSError:
        return []


def close(desk, arguments, record):
    """Ask the IDE to close and wait until its process has gone.

    An IDE with something unsaved asks whether to save first. What it is
    answered is the request's to say: No for `discard`, and for `refuse`
    Cancel, after which the IDE is still open and the operation has failed.

    The question may be up already: File > Close asks the same one, and a
    step that failed on it left it there. It is answered the same way,
    and the IDE asked to close after it.
    """
    if arguments["unsaved"] == request.DISCARD:
        _cancel_system_dialogs(desk, arguments, record)
    work = _begin(desk, request.CLOSE, arguments, record,
                  {texts.SAVE_ON_EXIT})
    answered = set()
    if work.left is not None:
        when = "before the IDE was asked to close"
        answered.add(work.left.hwnd)
        _answer_save_on_exit(work, work.left, arguments["unsaved"], when)
        _answered(work, work.left, when)
    when = "after the IDE was asked to close"
    desk.close(work.main)
    for _turn in work._waiting(work.patience, when, "the IDE did not close"):
        if not desk.running(work.main.pid):
            return
        for window in _beside(desk, work.main):
            if window.hwnd in answered:
                continue
            if dialogs.meaning_of(window) != texts.SAVE_ON_EXIT:
                work._pass(window, when)
                continue
            answered.add(window.hwnd)
            _answer_save_on_exit(work, window, arguments["unsaved"], when)


def _cancel_system_dialogs(desk, arguments, record):
    """Tell the system's dialogs that an IDE on a copy still has up to
    cancel, the one in front first, until none is there.

    A copy that is closed on what is unsaved in it is nobody's work, and a
    run that failed in a file dialog left that up, with the box the dialog
    says no in over it when it took no path. Nothing else could close
    such an IDE, and it holds its copy in the store for as long as it
    runs. No window of the IDE's own is touched here.
    """
    main = _main(desk, arguments)
    deadline = desk.now() + APPEARS_WITHIN_S
    while desk.now() < deadline:
        up = [window for window in _beside(desk, main)
              if window.class_name == dialogs.FILE_DIALOG_CLASS]
        if not up:
            return
        desk.cancel(up[0])
        record.met(dialogs.kind_of(up[0]), up[0], "cancel")
        desk.sleep(REST_EVERY_S)


def _answered(work, box, when):
    """Wait until a question that was answered has closed. The main
    window may show another title by then, or be gone: the answer to a
    question File > Close asked closes the project."""
    for _turn in work._waiting(APPEARS_WITHIN_S, when,
                               "the window titled %r did not close"
                               % box.title):
        if not work.desk.running(work.main.pid):
            return
        if work.desk.answers(work.main) and all(
                other.hwnd != box.hwnd
                for other in _beside(work.desk, work.main)):
            return


def _answer_save_on_exit(work, box, unsaved, when):
    buttons = dialogs.answers(box)
    if len(buttons) != 3:
        raise UnexpectedDialog(dialogs.shown(box), when)
    index = _NO if unsaved == request.DISCARD else _CANCEL
    work.press(buttons[index], "the answer to %r" % box.title)
    work.record.met(texts.SAVE_ON_EXIT, box, buttons[index].name)
    if index == _CANCEL:
        raise IdeError(
            "%s, it asked whether to save the project first. The request "
            "did not say to discard what is unsaved, so the question was "
            "answered %r and the IDE is still open"
            % (when, buttons[index].name))


def delete_types(desk, arguments, record):
    """Delete data types in their editor, each by its name (SPEC D11).

    Every name is looked for before anything is deleted: one that is not
    one type of the editor's ends the operation with nothing done.
    """
    work = _begin(desk, request.DELETE_TYPES, arguments, record)
    deleted = record.data.setdefault("deleted", [])
    # The request's bound is for the whole of it here: a project with many
    # types is many pages, each a short wait of its own, and whoever asked
    # stops listening when the bound is over.
    work.over = desk.now() + work.patience
    _show_type_editor(work)
    tabs = _tabs(work)
    held = [_read_through(work, tab,
                          "while the data types were looked through").names
            for tab in tabs]
    where = {name: typeeditor.tab_of(held, name)
             for name in arguments["names"]}
    for index, tab in enumerate(tabs):
        wanted = [name for name in held[index] if where.get(name) == index]
        if wanted:
            _delete_in(work, tab, held[index], wanted, deleted)


def _show_type_editor(work):
    """Have the data type editor up, opened from its item of the tree."""
    when = "after the data type editor was asked for"
    if not work.desk.open_item(work.main, typeeditor.item(work.items())):
        raise IdeError("the tree item of the data types could not be made "
                       "the selected one with the keyboard focus on the "
                       "tree, so its editor was not asked for")
    for _turn in work._waiting(APPEARS_WITHIN_S, when,
                               "the editor did not come up"):
        for window in work.look() or ():
            work._pass(window, when)
        if work.desk.type_tabs(work.main):
            return


def _tabs(work):
    crumbs, text = work.desk.type_namespace(work.main)
    if not typeeditor.at_root(crumbs, text):
        raise IdeError(
            "the data type editor is showing a namespace (%d levels, %r) "
            "and not the root; its rows there are other types than their "
            "names say, so nothing was deleted" % (crumbs, text))
    tabs = work.desk.type_tabs(work.main)
    if tabs is None or len(tabs) != typeeditor.TABS:
        raise IdeError("the data type editor has %s tabs where %d were "
                       "measured" % ("no" if tabs is None else len(tabs),
                                     typeeditor.TABS))
    return tabs


@dataclass(frozen=True)
class _Read:
    """What reading a tab came to: the names of its types as far as it
    was read, its list, and the row that was looked for, when it is
    there."""

    names: list
    listing: object
    row: object = None


def _listing(work, tab, when):
    """Show a tab and give its list, once it has put one up."""
    work.desk.show_tab(tab)
    for _turn in work._waiting(APPEARS_WITHIN_S, when,
                               "the tab %r showed no list" % tab.name):
        for window in work.look() or ():
            raise UnexpectedDialog(dialogs.shown(window), when)
        listing = work.desk.type_list(tab)
        if listing is not None:
            return listing


def _page(work, tab, when):
    """The rows a list has on screen, once they hold still.

    A list that has just been shown or scrolled puts its rows up a moment
    later, so a page is what two looks running agree on. A window that
    has come up is nobody's to answer here.
    """
    for window in work.look() or ():
        raise UnexpectedDialog(dialogs.shown(window), when)
    desk = work.desk
    deadline = desk.now() + APPEARS_WITHIN_S
    last = None
    while True:
        rows = desk.type_rows(tab)
        if rows == last:
            return rows
        if desk.now() >= deadline:
            raise TimedOut("%s, the tab %r did not hold still within %d s"
                           % (when, tab.name, APPEARS_WITHIN_S))
        last = rows
        desk.sleep(PAGE_EVERY_S)


def _scroll(work, tab, up, when):
    """Scroll a tab's list a page up or down. Did it have anywhere to go?

    The list moves a moment after it is told to, and until then it shows,
    and says it is at, where it was. So this returns when the list says
    it is somewhere else, and whoever reads the next page reads that one
    and neither the last again nor the one after. The keys that scroll
    it first take the focus to the row at the edge of the page when it is
    not there (smcint/ide/desktop.py), so a list that has not moved after
    a moment is told once more.
    """
    desk = work.desk
    was = desk.types_at(tab)
    if was is None or (was <= 0 if up else was >= 100):
        return False
    desk.scroll_types(work.main, tab, up)
    deadline = desk.now() + APPEARS_WITHIN_S
    again = desk.now() + SCROLL_AGAIN_S
    while desk.types_at(tab) == was:
        if desk.now() >= deadline:
            raise TimedOut("%s, the tab %r did not scroll within %d s"
                           % (when, tab.name, APPEARS_WITHIN_S))
        if desk.now() >= again:
            desk.scroll_types(work.main, tab, up)
            again = desk.now() + SCROLL_AGAIN_S
        desk.sleep(PAGE_EVERY_S)
    return True


def _nothing_selected(work, tab, when):
    """The page a tab shows, with whatever was selected on it let go of:
    out of sight, a selected row would be part of the next deletion
    (smcint/ide/typeeditor.py)."""
    rows = _page(work, tab, when)
    if not any(row.selected for row in rows):
        return rows
    for row in rows:
        if row.selected:
            work.desk.deselect_row(row)
    return _page(work, tab, when)


def _read_through(work, tab, when, until=None):
    """Read a tab from its top, a page at a time: the names of its types
    in their order, and the row of the type `until`, with the list left
    where that row is on screen. Without `until`, or when no such type is
    there, the whole tab is read and there is no row.
    """
    listing = _listing(work, tab, when)
    _page(work, listing, when)
    while _scroll(work, listing, True, when):
        pass
    names, previous = [], []
    while True:
        if work.desk.now() >= work.over:
            raise TimedOut("%s, the data types were not gone through "
                           "within %d s" % (when, work.patience))
        rows = _nothing_selected(work, listing, when)
        names = typeeditor.taken(names, previous, rows)
        for row in rows:
            if row.heads and row.name == until:
                return _Read(names, listing, row)
        if not _scroll(work, listing, False, when):
            return _Read(names, listing)
        previous = rows


def _delete_in(work, tab, before, wanted, deleted):
    """Delete these types of one tab, or raise (SPEC D11).

    The IDE asks nothing first, so what a confirmation would have said is
    checked here: see smcint/ide/typeeditor.py. The types go from the top
    of the tab down, and the tab is read from its top for each: the IDE
    leaves the row above a deleted type selected, and reading down to the
    next type comes by that row and lets go of it. When all have gone the
    tab is read through once more, and its types have to be the ones it
    had less these.
    """
    for name in wanted:
        when = "after Edit > Delete with the data type %r selected" % name
        read = _read_through(
            work, tab, "while the data type %r was looked for" % name,
            until=name)
        if read.row is None:
            raise IdeError("the data type %r was in its tab and is not "
                           "there any more; it was not deleted" % name)
        work.desk.select_row(read.row)
        problem = typeeditor.ready(_page(work, read.listing, when), name)
        if problem:
            raise IdeError("%s, so Edit > Delete was not chosen" % problem)
        work.choose(menus.DELETE, "Edit > Delete")
        _taken_off_the_page(work, read.listing, name, when)
        deleted.append(name)
    when = "after the data types %s were deleted" % ", ".join(wanted)
    after = _read_through(work, tab, when).names
    if after != typeeditor.less(before, wanted):
        raise IdeError(
            "%s, the types the editor shows are not the ones it showed "
            "less those: before %s, now %s"
            % (when, ", ".join(before), ", ".join(after) or "none"))
    work.rest(when)


def _taken_off_the_page(work, tab, name, when):
    """Wait until the type's row has gone from the page it was on, or the
    IDE has said why it deleted nothing."""
    for _turn in work._waiting(APPEARS_WITHIN_S, when,
                               "the editor still shows the type"):
        for window in work.look() or ():
            if dialogs.meaning_of(window) != texts.SELECTION_WRONG:
                raise UnexpectedDialog(dialogs.shown(window), when)
            work.answer(texts.SELECTION_WRONG, window, 0, 1, when)
            raise IdeError(
                "%s, the IDE said that what is selected is not one type, "
                "and deleted nothing: a row of the editor that is not on "
                "screen is selected as well" % when)
        if name not in typeeditor.heads(work.desk.type_rows(tab)):
            return


def add_rack_units(desk, arguments, record):
    """Insert units into the CPU rack, after the ones it has, each by its
    model, from the toolbox of the rack's editor (SPEC 6.5).

    The editor is opened from the project tree and has to be the rack's.
    For each model the last item of the rack before its end cover is
    chosen, since a unit goes in after the item chosen; the model is
    written into the toolbox's search box; the one row the toolbox then
    has for it is inserted; and the rack has to hold one unit more, chosen,
    which the table beside it says is that model. What the IDE named each
    unit and numbered it goes into the data, as far as the run came.
    Nothing is saved by this.
    """
    work = _begin(desk, request.ADD_RACK_UNITS, arguments, record)
    added = record.data.setdefault("added", [])
    when = "after the CPU rack's editor was asked for"
    _open_page(work, rack.RACK_PATH, desk.rack, when)
    for model in arguments["models"]:
        added.append(_add_unit(work, model))
    work.rest("after the units were inserted")


def _open_page(work, path, shown, when):
    """Open the tree item at a path of places and wait until `shown`, a
    reading of the desktop, gives what the item's page holds; that."""
    if not work.desk.open_item(work.main, rack.item(work.items(), path)):
        raise IdeError("the tree item could not be made the selected one "
                       "with the keyboard focus on the tree, so its page "
                       "was not asked for")
    for _turn in work._waiting(APPEARS_WITHIN_S, when,
                               "the page did not come up"):
        for window in work.look() or ():
            work._pass(window, when)
        found = shown(work.main)
        if found:
            return found


def _add_unit(work, model):
    desk, main = work.desk, work.main
    when = "while a unit %s was inserted into the CPU rack" % model
    rows = _rack(work, when)
    before = rack.units(rows)
    last = rows[-2]
    work.act(desk.choose_listed, last)
    _until_rack(work, when, "the rack's last item was not the one chosen",
                lambda rows: rows[-2].selected)
    if not work.act(desk.search_toolbox, main, model):
        raise IdeError("%s, the toolbox had no search box" % when)
    for again in (True, False):
        row = _offered(work, model, when)
        if not work.act(desk.insert_listed, main, row):
            raise IdeError("%s, its row of the toolbox could not be chosen "
                           "and given the focus, so nothing was inserted"
                           % when)
        if _went_in(work, before, when):
            break
        # Return went to whatever had the focus. Once, on an IDE just
        # started, nothing went in (SPEC 9.1 F103): the toolbox is taken
        # to have made its rows anew under the key. Only a row that no
        # longer holds the focus is tried once more; one that still
        # does had the key, and a second would be a second unit.
        if not again or desk.holds_focus(_offered(work, model, when)):
            raise IdeError("%s, the rack did not come to hold one unit "
                           "more within %d s of Return on its row of the "
                           "toolbox" % (when, INSERTS_WITHIN_S))
        work.record.notes.append("the toolbox's row for %s had lost the "
                                 "focus and nothing had gone in; it was "
                                 "chosen once more" % model)
    # The table follows the item chosen a moment after it is chosen: it
    # is read until it says the unit's own number, not the one before's.
    deadline = desk.now() + APPEARS_WITHIN_S
    while True:
        said = desk.rack_table(main)
        if len(said) > rack.NUMBER_ROW \
                and said[rack.MODEL_ROW] == model \
                and said[rack.NUMBER_ROW] == str(before + 1):
            return {"model": model, "name": said[rack.NAME_ROW],
                    "number": said[rack.NUMBER_ROW]}
        if desk.now() >= deadline:
            raise IdeError(
                "%s, a unit went in, and the table beside the rack does "
                "not say it is unit %d of that model: it says %r"
                % (when, before + 1, said[:rack.NUMBER_ROW + 1]))
        desk.sleep(LOOK_EVERY_S)


def _rack(work, when):
    rows = work.desk.rack(work.main)
    if rows is None:
        raise IdeError("%s, the CPU rack's editor was no longer showing"
                       % when)
    rack.units(rows)
    return rows


def _until_rack(work, when, for_what, ready):
    for _turn in work._waiting(APPEARS_WITHIN_S, when, for_what):
        for window in work.look() or ():
            work._pass(window, when)
        if ready(_rack(work, when)):
            return


def _went_in(work, before, when):
    """Wait for the rack to hold one unit more than `before`, chosen. Did
    it? More than one more is an error: nothing here inserts two."""
    deadline = work.desk.now() + INSERTS_WITHIN_S
    while True:
        for window in work.look() or ():
            work._pass(window, when)
        rows = _rack(work, when)
        if rack.units(rows) > before + 1:
            raise IdeError("%s, the rack came to hold %d units more, where "
                           "one was inserted"
                           % (when, rack.units(rows) - before))
        if rack.units(rows) == before + 1 and rows[-2].selected:
            return True
        if work.desk.now() >= deadline:
            return False
        work.desk.sleep(LOOK_EVERY_S)


def _offered(work, model, when):
    """The toolbox's one row for a model, waited for while the toolbox
    takes the search in: the row of two looks running that show the same
    rows, since a list that is still making its rows makes them again."""
    deadline = work.desk.now() + APPEARS_WITHIN_S
    last = None
    while True:
        for window in work.look() or ():
            work._pass(window, when)
        rows = work.desk.toolbox_rows(work.main)
        try:
            row = rack.offered(rows, model)
        except IdeError as exc:
            last = None
            if work.desk.now() >= deadline:
                raise IdeError("%s, %s" % (when, exc)) from exc
        else:
            names = [each.name for each in rows]
            if names == last:
                return row
            last = names
        work.desk.sleep(LOOK_EVERY_S)


def set_option_board(desk, arguments, record):
    """Choose the option board of one slot, on the option board page (SPEC
    6.5). The page is opened from the project tree and has to be that
    page.

    The slot's list names its items by the class they are made from, and
    says no more of the one it shows while it is shut (SPEC 9.1 F104), so
    this list is opened: its rows are read, the one whose text begins the
    board's name as the project has it is chosen (the project names a
    board by its model and two digits more), and the list is shut again,
    whatever came of it. An open list is drawn over whatever a person is
    working in (F100); it is open for as long as that takes and no longer.
    The rows it made stay, and say afterwards which one is chosen. What
    the list offered and showed before goes into the data. Nothing is
    saved by this.
    """
    work = _begin(desk, request.SET_OPTION_BOARD, arguments, record)
    slot, board = arguments["slot"], arguments["board"]
    when = "after the option board page was asked for"
    lists = _open_page(work, rack.BOARD_PATH, desk.board_lists, when)
    if len(lists) < slot:
        raise IdeError("%s, the page has %d lists of boards and no slot %d"
                       % (when, len(lists), slot))
    choice = lists[slot - 1]
    when = "on the option board page"
    try:
        rows = work.act(desk.open_list, choice)
        record.data["offered"] = [row.name for row in rows]
        record.data["was"] = [row.name for row in rows if row.selected]
        wanted = rack.board(rows, board)
        if not wanted.selected:
            work.act(desk.choose_listed, wanted)
    finally:
        work.act(desk.shut_list, choice)
    for _turn in work._waiting(APPEARS_WITHIN_S, when,
                               "the list of slot %d did not come to show "
                               "%s" % (slot, wanted.name)):
        for window in work.look() or ():
            work._pass(window, when)
        if [row.name for row in desk.list_rows(choice)
                if row.selected] == [wanted.name]:
            break
    record.data["now"] = wanted.name
    work.rest("after the option board was chosen")


OPERATIONS = {request.FIND: find, request.TREE: tree, request.SAVE: save,
              request.REBUILD: rebuild, request.IMPORT_XML: import_xml,
              request.IMPORT_SIZING: import_sizing,
              request.DELETE_UNITS: delete_units,
              request.OPEN: open_project, request.CLOSE: close,
              request.DELETE_TYPES: delete_types,
              request.CLOSE_PROJECT: close_project,
              request.OPEN_LISTED: open_listed,
              request.CLOSE_START_PAGE: close_start_page,
              request.NEW_PROJECT: new_project,
              request.ADD_RACK_UNITS: add_rack_units,
              request.SET_OPTION_BOARD: set_option_board}
