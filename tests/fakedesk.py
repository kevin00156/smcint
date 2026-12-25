"""A desktop with no Windows in it, for the helper's operations.

It shows the windows a test puts in `shown`, keeps a clock that only moves
when the operation sleeps, and notes everything done to it in `done`. A
test says what the IDE does next with `on` (when this is pressed) and `at`
(when the clock reaches this), which is all an IDE is to its helper.

The foreground starts in a person's window, `PERSON`. Opening a menu and
pressing a button hand it to the IDE, as an IDE that was not measured
might (SPEC 9.1 F71), so that the hand-back is tried; `given` lists the
windows the helper handed it back to.
"""
import dataclasses

from smcint.ide.dialogs import Choice, Item, Listed, Main, NewProject

TITLE = "Line - new_Controller_0 - Sysmac Studio (64bit)"
MENU_ITEM = 50011

# The access keys of the named items of each menu, as Sysmac Studio 1.68
# showed them ("." for an item without one); a menu's key is the positions
# that lead to it.
MENUS = {"": "FEVIPCSTWH", "0": "CSANIEMGPRX", "1": "URTCPDAS..J.",
         "4": "CSBRAMEL", "5": "CVOFYAMNNSFUTZDKCPWELR",
         "6": "RGPSEIOXCJWBDALTVMNU.", "7": "TVVBECPIXAMGUNLKSO",
         "7.8": "I"}

SAVE, DELETE, REBUILD, IMPORT = "0.1", "1.5", "4.3", "7.8.0"
CHECK_ALL = "4.0"
SIZING = "7.10"
CLOSE_PROJECT = "0.0"
OPEN_LISTED = "open listed"
CREATE = "create"

# What the lists of the new project form offer, as Sysmac Studio 1.63
# showed them for these two models: a model's details and versions are its
# own, and the list shows the first of them when the model changes.
MODELS = {"NJ501": (("1300", "1400", "1500"), ("1.69", "1.21", "1.13")),
          "NX1P2": (("1040DT", "1040DT1", "9024DT"),
                    ("1.69", "1.47", "1.40", "1.13"))}
NEW_NAME = "新增專案"
# What a slot's list of the option board page offers (SPEC 9.1 F104).
BOARDS = ("未安裝", "NX1W-CIF01", "NX1W-CIF11", "NX1W-CIF12", "NX1W-ADB21",
          "NX1W-DAB21V", "NX1W-MAB221")

PERSON = (7, 7)


class FakeDesk:
    def __init__(self, *titles):
        self.mains = [Main(100 + index, 4000 + index, title)
                      for index, title in enumerate(titles or (TITLE,))]
        self.titles = {main.hwnd: main.title for main in self.mains}
        self.alive = {main.pid for main in self.mains}
        self.clock = 0.0
        self.is_elevated = True
        self.answering = True
        self.shown = []
        self.done = []
        self.menus = dict(MENUS)
        self.disabled = set()
        self.said = {}
        self.items = []
        self.selects = (True, True)
        self.view = None
        self.opens = True
        self.tabs = None
        self.page = 1000
        self.tops = {}
        self.takes_selection = True
        self.takes_focus = True
        self.lets_go = True
        self.scrolls = True
        self.misses = 0
        self.unpressable = set()
        self.namespace = (1, "")
        self.unreadable = False
        self.listed = []
        self.chosen = None
        self.has_open_project = True
        self.showing_projects = False
        self.lists_at = 0.0
        self.takes_choice = True
        self.is_minimised = False
        self.rack_units = None
        self.rack_chosen = 0
        self.toolbox = ("NX-ID3317", "NX-OC4633", "NX-OD4256")
        self.searched = ""
        self.has_search = True
        self.inserts = True
        self.lost_returns = 0
        self.row_holds_focus = True
        self.says_model = True
        self.boards = None
        self.board_lists_opened = set()
        self.takes_board = True
        self.has_new_project = True
        self.form = None
        self.deaf = 0
        self.takes_name = True
        self.front = PERSON
        self.given = []
        self.takes_front = True
        self._on = {}
        self._at = []

    def on(self, pressed, action):
        """When this is pressed (or "file", when a path is set; "start",
        when an IDE is started; "close", when one is asked to close;
        "choose", when a row of the list of projects is chosen), do that."""
        self._on[pressed] = action

    def at(self, when, action):
        self._at.append((when, action))

    def show(self, *windows):
        self.shown.extend(windows)

    def hide(self, *hwnds):
        self.shown = [window for window in self.shown
                      if window.hwnd not in hwnds]

    def replace(self, window):
        self.shown = [window if each.hwnd == window.hwnd else each
                      for each in self.shown]

    @property
    def pressed(self):
        return [entry[1] for entry in self.done if entry[0] == "press"]

    def elevated(self):
        return self.is_elevated

    def now(self):
        return self.clock

    def sleep(self, seconds):
        self.clock += seconds
        due = [entry for entry in self._at if entry[0] <= self.clock]
        self._at = [entry for entry in self._at if entry[0] > self.clock]
        for _when, action in sorted(due, key=lambda entry: entry[0]):
            action()

    def main_windows(self):
        return list(self.mains)

    def title(self, main):
        return self.titles[main.hwnd]

    def start(self, project_file=None):
        self.done.append(("start", project_file))
        self._on.get("start", lambda: None)()
        return 5000

    def minimised(self, main):
        return self.is_minimised

    def restore(self, main):
        self.done.append(("restore", main.hwnd))
        self.is_minimised = False

    def minimise(self, main):
        self.done.append(("minimise", main.hwnd))
        self.is_minimised = True

    def show_new_project(self, main):
        """The form is made once the view is chosen, saying what the IDE
        says in it of its own accord."""
        self.done.append(("show_new_project", main.hwnd))
        if self.has_new_project and self.form is None:
            self.form = {"name": NEW_NAME, "kind": "standard",
                         "category": "controller", "model": "NJ501",
                         "detail": "1500", "version": "1.69"}
        return self.has_new_project

    def new_project(self, main):
        if self.form is None:
            return None
        return NewProject(
            Item(value=self.form["name"], handle="name"),
            *(Choice((self.form[part],), part) for part in (
                "kind", "category", "model", "detail", "version")),
            create=Item(kind=50000, identity="CreateButton", handle=CREATE))

    def write(self, item, text):
        self.done.append(("write", text))
        if self.takes_name:
            self.form["name"] = text
        self._on.get("write", lambda: None)()

    def leave_for(self, choice):
        self.done.append(("leave_for", choice.handle))

    def first_of(self, main, choice):
        self.done.append(("first_of", choice.handle))

    def type_into(self, main, choice, text):
        """The list goes to the first of what it offers that begins with
        the text, unless the test said it would take that many typings
        first (`deaf`); a model that changes takes its first detail and
        version with it."""
        part = choice.handle
        self.done.append(("type_into", part, text))
        if self.deaf:
            self.deaf -= 1
            return
        details, versions = MODELS[self.form["model"]]
        offered = {"model": tuple(MODELS), "detail": details,
                   "version": versions}[part]
        hits = [each for each in offered if each.startswith(text)]
        if not hits:
            return
        self.form[part] = hits[0]
        if part == "model":
            details, versions = MODELS[hits[0]]
            self.form.update(detail=details[0], version=versions[0])

    def close(self, main):
        self.done.append(("close", main.hwnd))
        self._on.get("close", lambda: None)()

    def running(self, pid):
        return pid in self.alive

    def answers(self, main):
        return self.answering

    def windows(self, main):
        if self.unreadable:
            raise OSError("the element is no longer there")
        return list(self.shown)

    def foreground(self):
        return self.front

    def give_foreground(self, hwnd):
        """The IDE's window goes to the back, and with it the keyboard
        focus a row of its editor had."""
        self.given.append(hwnd)
        self.front = (hwnd, PERSON[1] if hwnd == PERSON[0] else 0)
        if self.tabs is not None:
            self.tabs = [[dataclasses.replace(row, focused=False)
                          for row in rows] for rows in self.tabs]

    def _take_foreground(self):
        """The IDE comes to the front, as it did under UI Automation's
        own patterns (SPEC 9.1 F71); unless the test said it stays behind
        (`takes_front`), as it was measured to since."""
        if self.takes_front:
            self.front = (self.mains[0].hwnd, self.mains[0].pid)

    def press(self, item):
        if item.handle in self.unpressable:
            raise OSError("the element %r does not offer pattern 10018"
                          % item.name)
        self.done.append(("press", item.handle))
        self._take_foreground()
        self._on.get(item.handle, lambda: None)()

    def show_projects(self, main):
        """`listed` are the names of the list of projects, made once the
        view is chosen; `chosen` is the name of the row chosen."""
        self.done.append(("show_projects", main.hwnd))
        if self.has_open_project:
            self.showing_projects = True
        return self.has_open_project

    def listed_projects(self, main):
        if not self.showing_projects or self.clock < self.lists_at:
            return []
        return [Listed(name=name, selected=index == self.chosen,
                       handle=index)
                for index, name in enumerate(self.listed)]

    def cancel(self, window):
        self.done.append(("cancel", window.hwnd))
        self.hide(window.hwnd)

    def rack(self, main):
        """`rack_units` are the models of the units in the CPU rack, None
        while its editor does not show; `rack_chosen` is the place of the
        item chosen, the controller being 0."""
        if self.rack_units is None:
            return None
        names = ["NXBusMaster"] + ["NXBusUnit"] * len(self.rack_units) \
            + ["NXBusEndCover"]
        return [Listed(name=name, selected=index == self.rack_chosen,
                       handle=("rack", index))
                for index, name in enumerate(names)]

    def rack_table(self, main):
        place = self.rack_chosen
        if not 1 <= place <= len(self.rack_units):
            return ["NXBus", "NX1P2-1040DT", "NX series controller", "1.40",
                    "0"]
        return ["N%d" % place,
                self.rack_units[place - 1] if self.says_model else "NX-XX",
                "Relay Output Unit", "1.0", str(place)]

    def search_toolbox(self, main, text):
        self.done.append(("search", text))
        self.searched = text
        return self.has_search

    def toolbox_rows(self, main):
        """The toolbox shows the models that hold what was searched for."""
        return [Listed(name="%s Ver:1.0" % model, handle=("toolbox", model))
                for model in self.toolbox if self.searched in model]

    def insert_listed(self, main, listed):
        """A unit goes in after the item chosen, and is then the one
        chosen; unless the test said its row would not take the focus
        (`inserts`), or that so many Returns would go nowhere
        (`lost_returns`), the row being made anew under the key and
        holding the focus no more unless the test says it does
        (`row_holds_focus`)."""
        self.done.append(("insert", listed.handle[1]))
        if not self.inserts:
            return False
        if self.lost_returns:
            self.lost_returns -= 1
            return True
        self.rack_units.insert(self.rack_chosen, listed.handle[1])
        self.rack_chosen += 1
        return True

    def holds_focus(self, listed):
        return self.row_holds_focus

    def board_lists(self, main):
        """`boards` are what each slot's list shows, None while the option
        board page does not show. A list has rows once it was opened."""
        if self.boards is None:
            return None
        return [Choice((), ("slot", slot))
                for slot in range(1, len(self.boards) + 1)]

    def open_list(self, choice):
        slot = choice.handle[1]
        self.done.append(("open_list", slot))
        self.board_lists_opened.add(slot)
        return self.list_rows(choice)

    def shut_list(self, choice):
        self.done.append(("shut_list", choice.handle[1]))

    def list_rows(self, choice):
        slot = choice.handle[1]
        if slot not in self.board_lists_opened:
            return []
        return [Listed(name=name, selected=name == self.boards[slot - 1],
                       handle=("board", slot, name)) for name in BOARDS]

    def choose_listed(self, listed):
        if isinstance(listed.handle, tuple):
            self.done.append(("choose",) + listed.handle)
            if listed.handle[0] == "rack":
                self.rack_chosen = listed.handle[1]
            elif self.takes_board:
                self.boards[listed.handle[1] - 1] = listed.handle[2]
            return
        self.done.append(("choose", listed.name))
        if self.takes_choice:
            self.chosen = listed.handle
        self._on.get("choose", lambda: None)()

    def open_button(self, main):
        return Item(kind=50000, identity="OpenSolutionButton",
                    name="開啟(_O)", handle=OPEN_LISTED)

    def menu_bar(self, main):
        return self._entries("")

    def open(self, entry):
        self.done.append(("open", entry.handle))
        self._take_foreground()
        return self._entries(entry.handle)

    def collapse(self, entry):
        self.done.append(("collapse", entry.handle))

    def _entries(self, menu):
        entries = []
        for index, letter in enumerate(self.menus.get(menu, "")):
            key = ".".join(filter(None, [menu, str(index)]))
            access = "" if letter == "." else "(_%s)" % letter
            entries.append(Item(
                kind=MENU_ITEM, name="item " + key,
                identity="item " + key + access, handle=key,
                enabled=key not in self.disabled,
                pressable=key not in self.unpressable))
        return entries

    def tree(self, main):
        return [(handle, tuple(label + "        " for label in path))
                for handle, path in self.items]

    def select(self, main, handle):
        self.done.append(("select", handle))
        return self.selects

    def open_item(self, main, handle):
        self.done.append(("open_item", handle))
        self._on.get("open_item", lambda: None)()
        return self.opens

    def type_tabs(self, main):
        """`tabs` is None while no data type editor shows, else a list of
        lists of rows, one for each tab."""
        if self.tabs is None:
            return None
        return [Item(name="tab %d" % index, handle=index)
                for index in range(len(self.tabs))]

    def type_namespace(self, main):
        return self.namespace

    def show_tab(self, tab):
        self.showing = tab.handle

    def type_list(self, tab):
        return tab

    def type_rows(self, tab):
        """What the tab has on screen: `page` rows from where it was
        scrolled to."""
        top = self.tops.get(tab.handle, 0)
        return list(self.tabs[tab.handle][top:top + self.page])

    def deselect_row(self, row):
        self.done.append(("deselect_row", row.name))
        if not self.lets_go:
            return
        self.tabs = [[dataclasses.replace(each, selected=False)
                      if each is row else each for each in rows]
                     for rows in self.tabs]

    def types_at(self, tab):
        more = len(self.tabs[tab.handle]) - self.page
        if more <= 0:
            return None
        return 100.0 * min(self.tops.get(tab.handle, 0), more) / more

    def scroll_types(self, main, tab, up):
        """Scroll a page, unless the test said the list would stay where
        it is (`scrolls`), or would take that many tellings first
        (`misses`)."""
        if not self.scrolls:
            return
        if self.misses:
            self.misses -= 1
            return
        more = max(0, len(self.tabs[tab.handle]) - self.page)
        top = self.tops.get(tab.handle, 0) + (-self.page if up else self.page)
        self.tops[tab.handle] = max(0, min(top, more))

    def select_row(self, row):
        """Select the row as the editor would, unless the test says
        otherwise: that row with the focus on it, and no other row that
        is on screen. A row out of sight keeps the selection it had, as
        the IDE's list keeps it (smcint/ide/typeeditor.py)."""
        self.done.append(("select_row", row.name))
        self._take_foreground()
        tab = next(index for index, rows in enumerate(self.tabs)
                   if any(each is row for each in rows))
        top = self.tops.get(tab, 0)
        on_screen = range(top, top + self.page)
        self.tabs[tab] = [
            dataclasses.replace(each, selected=self.takes_selection,
                                focused=self.takes_focus)
            if each is row else dataclasses.replace(
                each, focused=False, selected=each.selected and not (
                    self.takes_selection and index in on_screen))
            for index, each in enumerate(self.tabs[tab])]

    def build_view(self, main):
        if self.unreadable:
            raise OSError("the element is no longer there")
        return self.view

    def output(self, main):
        return self.said

    def set_file(self, dialog, path):
        self.done.append(("file", path))
        self._on.get("file", lambda: None)()
