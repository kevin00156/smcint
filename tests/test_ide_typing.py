"""The keys the helper posts to the IDE's window for a list of the start
page (SPEC 6.5, 9.1 F99).

A key goes to whatever has the keyboard focus of the window, so none is
sent unless the list says it has it, asked again before every key; and a
character is sent as the key of its own code, so only what is written
with capital letters, digits and points is typed at all.
"""
import pytest

from smcint.ide import desktop
from smcint.ide.dialogs import Choice, Listed, Main

MAIN = Main(100, 4000, "Sysmac Studio (64bit)")
HOME, POINT = 0x24, 0xBE


class List:
    """A list that keeps the focus for so many askings."""

    def __init__(self, keeps=1000):
        self.keeps = keeps
        self.focuses = 0

    def focus(self):
        self.focuses += 1

    @property
    def focused(self):
        self.keeps -= 1
        return self.keeps >= 0


@pytest.fixture
def keys(monkeypatch):
    posted = []
    monkeypatch.setattr(desktop.win32, "post_key",
                        lambda hwnd, key: posted.append((hwnd, key)))
    monkeypatch.setattr(desktop, "_BETWEEN_KEYS_S", 0)
    return posted


def test_a_word_is_typed_from_the_top_of_the_list_as_its_own_keys(keys):
    desktop.Desktop().type_into(MAIN, Choice((), List()), "NX1P2")

    assert keys == [(100, HOME)] + [(100, ord(char)) for char in "NX1P2"]


def test_a_point_is_its_own_key(keys):
    desktop.Desktop().type_into(MAIN, Choice((), List()), "1.40")

    assert [key for _hwnd, key in keys] \
        == [HOME, ord("1"), POINT, ord("4"), ord("0")]


@pytest.mark.parametrize("text", [
    "nx1p2", "NX1P2 ", "NX-1", "1,40", "", "NX1P2\n", "[", "p"])
def test_anything_else_is_not_typed_at_all(keys, text):
    """`p` sent as the key of its code would be F1, and `-` Insert."""
    with pytest.raises(OSError):
        desktop.Desktop().type_into(MAIN, Choice((), List()), text)

    assert keys == []


def test_a_list_that_did_not_take_the_focus_gets_no_key(keys):
    with pytest.raises(OSError) as caught:
        desktop.Desktop().type_into(MAIN, Choice((), List(keeps=0)), "NX1P2")

    assert keys == [] and "keyboard focus" in str(caught.value)


def test_a_list_that_lost_the_focus_gets_no_more_keys(keys):
    with pytest.raises(OSError):
        desktop.Desktop().type_into(MAIN, Choice((), List(keeps=3)), "NX1P2")

    assert [key for _hwnd, key in keys] == [HOME, ord("N"), ord("X")]


def test_the_first_of_a_list_is_one_key(keys):
    desktop.Desktop().first_of(MAIN, Choice((), List()))

    assert keys == [(100, HOME)]


class Row:
    def __init__(self, takes):
        self.selected = self.focused = False
        self.takes = takes

    def select(self):
        self.selected = self.takes

    def focus(self):
        self.focused = self.takes


def test_return_is_posted_for_a_row_only_once_it_is_chosen_and_focused(
        monkeypatch):
    posted = []
    monkeypatch.setattr(desktop.win32, "post_return",
                        lambda hwnd: posted.append(hwnd) or True)

    assert desktop.Desktop().insert_listed(
        MAIN, Listed(name="NX-OC4633 Ver:1.0", handle=Row(True))) is True
    assert desktop.Desktop().insert_listed(
        MAIN, Listed(name="NX-OC4633 Ver:1.0", handle=Row(False))) is False
    assert posted == [100]
