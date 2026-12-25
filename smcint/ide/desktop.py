"""The desktop the operations work on: the real one.

Each method is one question to Windows or one thing done to it, answered in
the plain data of smcint/ide/dialogs.py. Nothing is decided here; a test
that wants to try a decision hands the operations a desktop of its own.

Where each thing is found was measured on Sysmac Studio 1.63:

- the main window is a top-level window of class `HwndWrapper...` whose
  automation id is `MainWindow`. Its message boxes are top-level windows of
  that class too, one of them titled like the product, so the class and
  the title do not tell the main window apart and the id does;
- the menu bar is `MainMenu`; a menu's items are its children once it is
  expanded, separators among them as items without a name;
- the project tree is the tree-view `SolutionTreeView` (SPEC 9.1 F24);
- the build view is `buildWindowsViewWindow`. It holds its counts and its
  grid only while its tab is the one showing, which a rebuild sees to;
- the start page's form for a new project is there once `NewProjectToggle`
  is chosen. Its box and its lists have no id of their own and are found
  by the label before them, in the order of the tree: the box after
  `ProjectNameLabel`, a list each after `ProjectTypeLabel`, `CategoryLabel`
  and `VersionLabel`, and two after `DeviceLabel`, the model and its
  detail. The button that makes the project is `CreateButton` (SPEC 9.1
  F99).
"""
import dataclasses
import re
import time

from smcint.ide import program, uia, win32
from smcint.ide.dialogs import FILE_DIALOG_CLASS, FILE_NAME_BOX, Choice, \
    Item, Listed, Main, NewProject, Window
from smcint.ide.titles import PRODUCT
from smcint.ide.treeview import TREE_CLASS, Tree
from smcint.ide.typeeditor import Row

_MAIN_CLASS = "HwndWrapper"
_MAIN_ID = "MainWindow"
_MENU_BAR = "MainMenu"
_TREE = "SolutionTreeView"
_BUILD_VIEW = "buildWindowsViewWindow"
_TYPE_TABS = "DataTypeTabControl"
_TYPE_LIST = "PART_ListView"
_TYPE_NAMESPACES = "NamespaceBreadCrumbControl"
_TYPE_NAMESPACE_BOX = "SelectedNamespaceTextBox"
_GRID = 50028
_POPUP_CLASS = "Popup"
_OPEN_PROJECT = "OpenProjectToggle"
_LISTED_CLASS = "ListViewItem"
_OPEN_LISTED_BUTTON = "OpenSolutionButton"
_NEW_PROJECT = "NewProjectToggle"
_CREATE_BUTTON = "CreateButton"
_NAME_LABEL = "ProjectNameLabel"
_KIND_LABEL = "ProjectTypeLabel"
_CATEGORY_LABEL = "CategoryLabel"
_DEVICE_LABEL = "DeviceLabel"
_VERSION_LABEL = "VersionLabel"
# The keys that write what a list of the form is typed into with: a
# controller's model, detail and version (smcint/ide/request.py). A letter
# and a digit are their own key.
_KEYS = {".": win32.VK_OEM_PERIOD}
_TYPEABLE = re.compile(r"[A-Z0-9.]+")
_RACK_EDITOR = "editor"
_RACK_EDITOR_CLASS = "NXBusEditor"
_RACK_TABLE = "list"
_TOOLBOX_SEARCH = "SearchTextBox"
_TOOLBOX_ITEMS = "ItemListBox"
_BOARD_PAGE_CLASS = "OptionBoardSettingSectionDetailsView"
_BOARD_SECTION = "subsectionExpander"
_BETWEEN_KEYS_S = 0.05
_INPUT_METHOD_CLASS = "CiceroUIWndFrame"
_FILE_NAME_EDIT_CLASS = "Edit"

_ANSWERS_WITHIN_MS = 1000
_MENU_OPENS_WITHIN_S = 4
_MENU_LOOK_EVERY_S = 0.1


class Desktop:
    def elevated(self):
        return win32.elevated()

    def now(self):
        return time.monotonic()

    def sleep(self, seconds):
        time.sleep(seconds)

    def main_windows(self):
        return [Main(hwnd, win32.process_of(hwnd), win32.title_of(hwnd))
                for hwnd in win32.top_windows()
                if win32.class_of(hwnd).startswith(_MAIN_CLASS)
                and PRODUCT in win32.title_of(hwnd)
                and uia.of_window(hwnd).identity == _MAIN_ID]

    def title(self, main):
        return win32.title_of(main.hwnd)

    def start(self, project_file=None):
        """Start an IDE on a project file, or on its start page; its
        process id."""
        return program.start(project_file)

    def close(self, main):
        """Ask the IDE to close, as the cross of its window would."""
        win32.close(main.hwnd)

    def running(self, pid):
        return win32.running(pid)

    def foreground(self):
        """The window in the foreground and its process, as (hwnd, pid)."""
        return win32.foreground()

    def give_foreground(self, hwnd):
        win32.give_foreground(hwnd)

    def answers(self, main):
        return win32.answers(main.hwnd, _ANSWERS_WITHIN_MS)

    def cancel(self, window):
        """Tell one of the system's dialogs that its Cancel was pressed."""
        win32.post_command(window.hwnd, win32.IDCANCEL)

    def minimised(self, main):
        return win32.minimised(main.hwnd)

    def restore(self, main):
        """Show a minimised IDE again as it was, behind whatever a person
        is working in."""
        win32.restore_behind(main.hwnd)

    def minimise(self, main):
        win32.minimise_behind(main.hwnd)

    def windows(self, main):
        """Every other window of the IDE's process that is showing.

        A menu that is open, a tooltip and a list that has dropped down
        are windows as well, all of the one class that the IDE's framework
        makes such things of. None of them asks anything, and a pointer
        resting on a button must not end an operation. Neither does the
        frame Windows' input method puts up in whichever process has the
        keyboard (SPEC 9.1 F77), which is not the IDE's.
        """
        windows = [_window(hwnd) for hwnd in win32.top_windows()
                   if hwnd != main.hwnd
                   and win32.process_of(hwnd) == main.pid
                   and win32.class_of(hwnd) != _INPUT_METHOD_CLASS]
        return [window for window in windows
                if window.element_class != _POPUP_CLASS]

    def press(self, item):
        item.handle.press()

    def show_projects(self, main):
        """Choose Open Project on the start page, the view that lists the
        projects; is there exactly one such choice?

        The start page shows whichever view was chosen last, and the list
        is made only while its view shows (SPEC 9.1 F90)."""
        return _shown(main, _OPEN_PROJECT)

    def show_new_project(self, main):
        """Choose New Project on the start page, the view with the form a
        project is made from; is there exactly one such choice?"""
        return _shown(main, _NEW_PROJECT)

    def new_project(self, main):
        """The start page's form for a new project, or None while not all
        of it is there.

        A list of it has no items until it has been opened, and says
        which one it shows all the same (SPEC 9.1 F99), so the form is
        read with every list shut.
        """
        root = uia.of_window(main.hwnd)
        below = root.read_below(uia.AUTOMATION_ID, uia.CONTROL_TYPE)

        def after(label, kind, nth=0):
            at = [index for index, (_element, read) in enumerate(below)
                  if read[uia.AUTOMATION_ID] == label]
            found = [element for element, read in below[at[0]:]
                     if read[uia.CONTROL_TYPE] == kind] if len(at) == 1 \
                else []
            return found[nth] if len(found) > nth else None

        box = after(_NAME_LABEL, uia.EDIT)
        lists = [after(label, uia.COMBO_BOX, nth) for label, nth in (
            (_KIND_LABEL, 0), (_CATEGORY_LABEL, 0), (_DEVICE_LABEL, 0),
            (_DEVICE_LABEL, 1), (_VERSION_LABEL, 0))]
        create = root.identified(_CREATE_BUTTON)
        if box is None or None in lists or len(create) != 1:
            return None
        return NewProject(_item(box), *(
            Choice(tuple(each.chosen() or ()), each) for each in lists),
            create=_item(create[0]))

    def write(self, item, text):
        """Put a text into a box, in place of what it holds. The box is
        given the keyboard focus of its window first, so that whatever
        takes the focus next leaves a box that was written in."""
        item.handle.focus()
        item.handle.write(text)

    def leave_for(self, choice):
        """Give a list of the form the keyboard focus of its window, and
        so take it from whatever had it."""
        choice.handle.focus()

    def first_of(self, main, choice):
        """Have a list that is shut show its first item."""
        self._typed(main, choice, [win32.VK_HOME])

    def type_into(self, main, choice, text):
        """Have a list that is shut show the first of its items that
        begins with this text, looked for from its top.

        The list is given the keyboard focus of the IDE's window and the
        window is told that the keys went down in it: a list that has the
        focus goes to the item that is typed, and neither opens for it nor
        makes its window the foreground one (SPEC 9.1 F99). The keys are
        messages to that window and no keyboard input: they reach no
        other window, whichever has the foreground.
        """
        if not _TYPEABLE.fullmatch(text):
            # A character is sent as the key of its own code, which for
            # any other is some other key: `p` is F1.
            raise OSError("%r is not written with capital letters, digits "
                          "and points alone, and is not typed" % text)
        self._typed(main, choice, [win32.VK_HOME] + [
            _KEYS.get(char, ord(char)) for char in text])

    def _typed(self, main, choice, keys):
        """Post keys to the IDE's window for a list that has the focus.
        The focus is asked for again before every key: a key goes to
        whatever has it, and a window that came up meanwhile would."""
        choice.handle.focus()
        for key in keys:
            if not choice.handle.focused:
                raise OSError("a list of the start page did not take, or "
                              "did not keep, the keyboard focus of its "
                              "window, so no more keys were sent")
            win32.post_key(main.hwnd, key)
            time.sleep(_BETWEEN_KEYS_S)

    def listed_projects(self, main):
        """The rows the list of projects has made, each by the text of its
        first column: a row's own name is the class it is made from."""
        rows = []
        for element in uia.of_window(main.hwnd).descendants():
            if element.kind != uia.DATA_ITEM \
                    or element.class_name != _LISTED_CLASS:
                continue
            texts = [each for each in element.descendants()
                     if each.kind == uia.TEXT]
            rows.append(Listed(name=texts[0].name if texts else "",
                               selected=element.selected, handle=element))
        return rows

    def choose_listed(self, listed):
        listed.handle.select()

    def open_button(self, main):
        """The start page's button that opens the project chosen in its
        list, or None. The one beside it deletes the project."""
        found = uia.of_window(main.hwnd).identified(_OPEN_LISTED_BUTTON)
        return _item(found[0]) if len(found) == 1 else None

    def rack(self, main):
        """The items of the CPU rack's editor from left to right, each by
        the last word of the class it is named by, or None while no such
        editor shows (smcint/ide/rack.py)."""
        editors = [each for each in
                   uia.of_window(main.hwnd).identified(_RACK_EDITOR)
                   if each.class_name == _RACK_EDITOR_CLASS]
        if len(editors) != 1:
            return None
        return [Listed(name=each.name.rpartition(".")[2],
                       selected=each.selected, handle=each)
                for each in editors[0].descendants()
                if each.kind == uia.LIST_ITEM]

    def rack_table(self, main):
        """What the table beside the rack says of the item chosen in it:
        the value of each row, which is the last text the row holds."""
        tables = [each for each in
                  uia.of_window(main.hwnd).identified(_RACK_TABLE)
                  if each.class_name == "ListBox"]
        if len(tables) != 1:
            return []
        values = []
        for element, read in tables[0].read_below(uia.CONTROL_TYPE,
                                                  uia.NAME):
            if read[uia.CONTROL_TYPE] == uia.LIST_ITEM:
                values.append("")
            elif read[uia.CONTROL_TYPE] == uia.TEXT and values:
                values[-1] = read[uia.NAME] or ""
        return values

    def search_toolbox(self, main, text):
        """Write a text into the box inside the toolbox's search box, which
        leaves the toolbox the rows that hold it. Was there such a box?"""
        box = _first_after(uia.of_window(main.hwnd), _TOOLBOX_SEARCH,
                           uia.EDIT)
        if box is None:
            return False
        box.focus()
        box.write(text)
        return True

    def toolbox_rows(self, main):
        """The rows the toolbox has made, each by its first text."""
        lists = uia.of_window(main.hwnd).identified(_TOOLBOX_ITEMS)
        rows = []
        for each in (lists[0].children() if len(lists) == 1 else ()):
            if each.kind == uia.LIST_ITEM:
                texts = [text.name for text in each.descendants()
                         if text.kind == uia.TEXT]
                rows.append(Listed(name=texts[0] if texts else "",
                                   selected=each.selected, handle=each))
        return rows

    def insert_listed(self, main, listed):
        """Choose a row of the toolbox, give it the keyboard focus and
        tell the IDE's window that Return went down in it, which inserts
        the row's unit into the rack. Was the row chosen and focused when
        the key was sent? The key is sent only then: it goes to whatever
        has the focus."""
        listed.handle.select()
        listed.handle.focus()
        ready = listed.handle.selected and listed.handle.focused
        return ready and win32.post_return(main.hwnd)

    def holds_focus(self, listed):
        """Is this row the one chosen, with the keyboard focus?"""
        return listed.handle.selected and listed.handle.focused

    def board_lists(self, main):
        """The lists of the option board page that say which board each
        slot holds, in the order of the slots, or None while no such page
        shows."""
        pages = [each for each in uia.of_window(main.hwnd).descendants()
                 if each.class_name == _BOARD_PAGE_CLASS]
        if len(pages) != 1:
            return None
        # The page's first section holds a list for each slot and nothing
        # else; the sections after it hold a slot's serial settings, lists
        # among them. So the lists are those between the page's first
        # section and its second.
        below = pages[0].read_below(uia.AUTOMATION_ID, uia.CONTROL_TYPE)
        sections = [index for index, (_element, read) in enumerate(below)
                    if read[uia.AUTOMATION_ID] == _BOARD_SECTION]
        if not sections:
            return None
        end = sections[1] if len(sections) > 1 else len(below)
        return [Choice((), element)
                for element, read in below[sections[0]:end]
                if read[uia.CONTROL_TYPE] == uia.COMBO_BOX]

    def open_list(self, choice):
        """Open a list that drops down and give the rows it then makes,
        each by the text it shows. An open list is a window drawn over
        whatever is in front (SPEC 9.1 F100): this is for a list that says
        nothing of its items while it is shut, and whoever opens one
        shuts it again."""
        choice.handle.expand()
        deadline = time.monotonic() + _MENU_OPENS_WITHIN_S
        while True:
            rows = self.list_rows(choice)
            if rows or time.monotonic() >= deadline:
                return rows
            time.sleep(_MENU_LOOK_EVERY_S)

    def shut_list(self, choice):
        choice.handle.collapse()

    def list_rows(self, choice):
        """The rows a list has made, which it keeps once it was opened."""
        rows = []
        for each in choice.handle.children():
            if each.kind == uia.LIST_ITEM:
                texts = [text.name for text in each.descendants()
                         if text.kind == uia.TEXT]
                rows.append(Listed(name=texts[0] if texts else "",
                                   selected=each.selected, handle=each))
        return rows

    def menu_bar(self, main):
        return _named_items(_one(uia.of_window(main.hwnd), _MENU_BAR))

    def open(self, entry):
        """Expand a menu and give its items, once it has put them up."""
        entry.handle.expand()
        deadline = time.monotonic() + _MENU_OPENS_WITHIN_S
        while True:
            items = _named_items(entry.handle)
            if items or time.monotonic() >= deadline:
                return items
            time.sleep(_MENU_LOOK_EVERY_S)

    def collapse(self, entry):
        entry.handle.collapse()

    def tree(self, main):
        with self._tree(main) as tree:
            return tree.items()

    def select(self, main, handle):
        """Select a tree item and give the tree the keyboard focus; was
        each of the two so, afterwards?"""
        with self._tree(main) as tree:
            return tree.select(handle), win32.focus(tree.hwnd)

    def open_item(self, main, handle):
        """Select a tree item and send the tree the Return key, which
        opens the item's editor. Was it selected, with the focus on the
        tree, when the key was sent?"""
        with self._tree(main) as tree:
            ready = tree.select(handle) and win32.focus(tree.hwnd)
            return ready and win32.post_return(tree.hwnd)

    def type_tabs(self, main):
        """The tabs of the data type editor, or None while no such editor
        is showing."""
        editors = uia.of_window(main.hwnd).identified(_TYPE_TABS)
        if len(editors) != 1:
            return None
        return [_item(child) for child in editors[0].children()
                if child.kind == uia.TAB_ITEM]

    def type_namespace(self, main):
        """Which namespace the data type editor shows, as it says so
        (smcint/ide/typeeditor.py): how many buttons its row of
        namespaces has, and the text of the box beside them."""
        window = uia.of_window(main.hwnd)
        crumbs = _one(window, _TYPE_NAMESPACES)
        box = _one(window, _TYPE_NAMESPACE_BOX)
        return len(crumbs.children()), box.value or ""

    def show_tab(self, tab):
        tab.handle.select()

    def type_list(self, tab):
        """The list of a tab of the data type editor that is showing, or
        None while it has none. Found once and handed back for every
        reading of it: looking for it is half of what a reading costs."""
        lists = tab.handle.identified(_TYPE_LIST)
        if len(lists) != 1:
            return None
        return Item(name=tab.name, identity=_TYPE_LIST, handle=lists[0])

    def type_rows(self, listing):
        """The rows the list has on screen. It makes rows only for what
        it shows: the rest is reached by scrolling."""
        return _rows(listing.handle.read_below(
            uia.CONTROL_TYPE, uia.NAME, uia.IS_OFFSCREEN, uia.IS_SELECTED,
            uia.HAS_KEYBOARD_FOCUS))

    def types_at(self, listing):
        """How far down the list is scrolled, 0 to 100, or None when it
        shows all it has."""
        return listing.handle.scrolled

    def scroll_types(self, main, listing, up):
        """Scroll the list a page up or down.

        With the keys a person would press, posted to the window: the
        list's scroll pattern makes the IDE the foreground window (SPEC
        9.1 F71). The keys act on the row with the keyboard focus, so the
        row at that edge of the page is given it first. Page Up and Page
        Down scroll a page from the row at the edge, and from a row
        anywhere else only take the focus to the edge; Home does not take
        this list to its top. Each moves the selection onto the row the
        focus goes to, which the next reading of the page lets go of.
        """
        rows = self.type_rows(listing)
        if rows:
            rows[0 if up else -1].handle.focus()
        win32.post_key(main.hwnd, win32.VK_PRIOR if up else win32.VK_NEXT)

    def select_row(self, row):
        """Select a row of the editor and give it the keyboard focus."""
        row.handle.select()
        row.handle.focus()

    def deselect_row(self, row):
        row.handle.deselect()

    def _tree(self, main):
        hwnd = _one(uia.of_window(main.hwnd), _TREE).hwnd
        if TREE_CLASS not in win32.class_of(hwnd):
            raise OSError("the element %s is not a tree-view but a %s"
                          % (_TREE, win32.class_of(hwnd)))
        return Tree(hwnd, main.pid)

    def build_view(self, main):
        """What the build view shows, or None while it shows nothing."""
        views = uia.of_window(main.hwnd).identified(_BUILD_VIEW)
        if len(views) != 1:
            return None
        parts = views[0].children()
        counts = tuple(_texts(part) for part in parts
                       if part.kind == uia.BUTTON)
        grids = [part for part in parts if part.kind == _GRID]
        if not counts or len(grids) != 1:
            return None
        return {"counts": counts,
                "rows": tuple(_texts(row) for row in grids[0].children()
                              if row.kind == uia.DATA_ITEM)}

    def output(self, main):
        """What the elements whose automation id names an output say, by
        id. The Output tab is `outputWindowsViewWindow` (SPEC 9.1 F81);
        every such element is read, as it was before that was seen."""
        found = {}
        for element in uia.of_window(main.hwnd).descendants():
            identity = element.identity or ""
            if "output" in identity.lower():
                said = [part for part in (element.name, element.value or "")
                        if part]
                said.extend(child.name for child in element.descendants()
                            if child.kind == uia.TEXT and child.name)
                found.setdefault(identity, []).extend(said)
        return found

    def set_file(self, dialog, path):
        """Give the system's file dialog its file and its OK (SPEC D16)."""
        box = dialog.identified(FILE_NAME_BOX)[0]
        edits = [child for child in win32.child_windows(box.handle)
                 if win32.class_of(child) == _FILE_NAME_EDIT_CLASS]
        if len(edits) != 1 or not win32.set_text(edits[0], path):
            raise OSError("the file dialog's file name box did not take "
                          "the path")
        win32.post_command(dialog.hwnd, win32.IDOK)


def _first_after(root, identity, kind):
    """The first element of a kind after the one with this id, in the
    order of the tree, or None."""
    below = root.read_below(uia.AUTOMATION_ID, uia.CONTROL_TYPE)
    at = [index for index, (_element, read) in enumerate(below)
          if read[uia.AUTOMATION_ID] == identity]
    if len(at) != 1:
        return None
    return next((element for element, read in below[at[0] + 1:]
                 if read[uia.CONTROL_TYPE] == kind), None)


def _shown(main, toggle):
    """Choose one of the start page's views by its toggle; is there
    exactly one such toggle?"""
    toggles = uia.of_window(main.hwnd).identified(toggle)
    if len(toggles) != 1:
        return False
    if not toggles[0].selected:
        toggles[0].select()
    return True


def _one(root, identity):
    found = root.identified(identity)
    if len(found) != 1:
        raise OSError("the IDE's window has %d elements with the id %s "
                      "where one was expected" % (len(found), identity))
    return found[0]


def _named_items(menu):
    return [dataclasses.replace(_item(child), pressable=child.pressable)
            for child in menu.children()
            if child.kind == uia.MENU_ITEM and child.name]


def _rows(below):
    """The rows of the data type editor's list (smcint/ide/typeeditor.py)
    from everything below it, as `read_below` gives that: each row is a
    data item and what follows it up to the next. Its first text is the
    name, and its first button folds a type's members away, on screen
    only in the type's own row."""
    rows = []
    for element, read in below:
        kind = read[uia.CONTROL_TYPE]
        if kind == uia.DATA_ITEM:
            rows.append({"item": element, "read": read})
        elif not rows:
            continue
        elif kind == uia.TEXT:
            rows[-1].setdefault("name", read[uia.NAME] or "")
        elif kind == uia.BUTTON:
            rows[-1].setdefault("folds", not read[uia.IS_OFFSCREEN])
    return [Row(name=row.get("name", ""), heads=row.get("folds", False),
                selected=bool(row["read"][uia.IS_SELECTED]),
                focused=bool(row["read"][uia.HAS_KEYBOARD_FOCUS]),
                handle=row["item"]) for row in rows]


def _texts(element):
    return tuple(child.name for child in element.children()
                 if child.kind == uia.TEXT)


def _item(element):
    return Item(kind=element.kind, class_name=element.class_name,
                identity=element.identity, name=element.name,
                value=element.value or "", enabled=element.enabled,
                handle=element)


def _window(hwnd):
    """One window as plain data.

    The system's dialogs are read as the child windows they are made of,
    each with its control id for an identity: their automation tree is the
    whole of a folder view, and nothing in it is wanted.
    """
    class_name = win32.class_of(hwnd)
    if class_name == FILE_DIALOG_CLASS:
        return Window(hwnd, win32.title_of(hwnd), class_name,
                      items=tuple(_child(child)
                                  for child in win32.child_windows(hwnd)))
    element = uia.of_window(hwnd)
    return Window(hwnd, win32.title_of(hwnd), class_name, element.identity,
                  tuple(_item(each) for each in element.descendants()),
                  element_class=element.class_name)


def _child(hwnd):
    return Item(class_name=win32.class_of(hwnd),
                identity=str(win32.control_id(hwnd)),
                name=win32.title_of(hwnd), handle=hwnd)
