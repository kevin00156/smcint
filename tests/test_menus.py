"""The routes against the menus Sysmac Studio showed (SPEC 6.5, bet B9).

Each file in fixtures/menus is the menu bar of one version in one display
language, with the automation id of every named item, as the helper read it.
"""
import json
import pathlib

import pytest

from smcint.ide import menus
from smcint.ide.dialogs import Item
from smcint.ide.errors import IdeError

MEASURED = sorted((pathlib.Path(__file__).parent / "fixtures" / "menus")
                  .glob("*.json"))
ROUTES = {"save": menus.SAVE, "delete": menus.DELETE,
          "rebuild": menus.REBUILD, "check_all": menus.CHECK_ALL,
          "import": menus.IMPORT_XML,
          "import_sizing": menus.IMPORT_SIZING,
          "close_project": menus.CLOSE_PROJECT}
# The Korean sizing import has no access key, so the route cannot tell it
# from another item there and chooses nothing.
UNKEYED = {("import_sizing", "1.68-ko-KR")}


class MenuDesk:
    """A desktop that shows one measured menu bar."""

    def __init__(self, bar):
        self.bar = bar
        self.pressed = []

    def menu_bar(self, main):
        return [self._item(entry, (index,))
                for index, entry in enumerate(self.bar)]

    def open(self, entry):
        path = entry.handle
        if len(path) == 1:
            children = self.bar[path[0]]["items"]
        else:
            children = self.bar[path[0]]["items"][path[1]].get("sub", [])
        return [self._item(child, path + (index,))
                for index, child in enumerate(children)]

    def collapse(self, entry):
        pass

    def press(self, item):
        self.pressed.append(item.identity)

    @staticmethod
    def _item(entry, path):
        return Item(identity=entry["id"], name=entry["id"].replace("_", ""),
                    handle=path)


def measured(path):
    return json.loads(path.read_text(encoding="utf-8"))


def target(bar, route):
    menu = bar[route[0].index]["items"]
    item = menu[route[1].index]
    if len(route) == 3:
        item = item["sub"][route[2].index]
    return item["id"]


@pytest.mark.parametrize("path", MEASURED, ids=lambda path: path.stem)
@pytest.mark.parametrize("name", ROUTES)
def test_every_route_finds_its_item_in_every_version_and_language(path, name):
    bar = measured(path)
    desk = MenuDesk(bar)

    if (name, path.stem) in UNKEYED:
        with pytest.raises(IdeError):
            menus.choose(desk, None, ROUTES[name], name)
        assert desk.pressed == []
        return
    menus.choose(desk, None, ROUTES[name], name)

    assert desk.pressed == [target(bar, ROUTES[name])]


def inserted(items, at, key):
    return items[:at] + [{"id": "New(_%s)" % key, "items": []}] + items[at:]


@pytest.mark.parametrize("path", MEASURED, ids=lambda path: path.stem)
@pytest.mark.parametrize("name", ROUTES)
def test_a_menu_put_in_the_bar_before_a_route_stops_it(path, name):
    """Whatever the new menu's key, the route's own menu has moved."""
    bar = measured(path)
    for at in range(ROUTES[name][0].index + 1):
        for key in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
            desk = MenuDesk(inserted(bar, at, key))
            try:
                menus.choose(desk, None, ROUTES[name], name)
            except IdeError:
                pass
            assert desk.pressed in ([], [target(bar, ROUTES[name])]), \
                (at, key)
