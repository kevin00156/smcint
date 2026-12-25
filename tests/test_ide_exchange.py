"""The request file a command leaves for the helper a task starts, and
which helper that is (SPEC 6.5, D17).

The file says whom to answer, which helper it expects, and what to do. It
is acted on only while it is fresh, and only by the helper it was written
for.
"""
import json
import os

import pytest

from smcint.ide import exchange, version
from smcint.ide.errors import BadRequest

ID = "0123456789abcdef0123456789abcdef"
CODE = "c0de" * 16
OTHER = "0ddc0de0" * 8


def said(**changed):
    whole = {"id": ID, "code": CODE,
             "request": {"operation": "save",
                         "arguments": {"project": "Line"}}}
    whole.update(changed)
    return {key: value for key, value in whole.items() if value is not ...}


def refusal(file, age_s=0.0, code=CODE):
    with pytest.raises(BadRequest) as caught:
        exchange.asked(file, age_s, code)
    return str(caught.value)


def test_the_folder_is_one_place_under_the_user_s_own_data():
    assert exchange.folder({"LOCALAPPDATA": "C:\\Users\\u\\AppData\\Local"}) \
        == os.path.join("C:\\Users\\u\\AppData\\Local", "smcint", "helper")


def test_what_a_command_writes_is_what_the_helper_takes():
    file = json.loads(exchange.written(
        ID, CODE, "delete_units", {"project": "Line", "labels": ["FB_A"]}))

    asked = exchange.asked(file, 0.7, CODE)

    assert file["id"] == ID
    assert (asked.operation, asked.arguments) \
        == ("delete_units", {"project": "Line", "labels": ["FB_A"]})


def test_the_result_is_named_after_the_request_s_id():
    assert exchange.result_name(ID) == ID + ".result.json"


@pytest.mark.parametrize("value", [
    ID.upper(), ID[:-1], ID + "0", "..\\" + ID[3:], ID[:-5] + ".json",
    ID[:-2] + ":x", ID[:-1] + "\n", ID[:-1] + "g", "", None, 7, [ID]])
def test_an_id_is_thirty_two_hex_digits_and_nothing_else(value):
    assert not exchange.is_id(value)
    assert exchange.is_id(ID)


def test_a_request_as_old_as_the_bound_is_still_acted_on():
    assert exchange.asked(said(), exchange.MAX_AGE_S, CODE).operation \
        == "save"


@pytest.mark.parametrize("age_s", [exchange.MAX_AGE_S + 0.5, 3600, 7 * 86400,
                                   -exchange.MAX_AGE_S - 0.5])
def test_a_request_from_another_time_is_not_acted_on(age_s):
    assert "given up waiting" in refusal(said(), age_s=age_s)


def test_an_old_request_is_refused_before_anything_it_says_is_read():
    assert "given up waiting" in refusal({"anything": "at all"}, age_s=3600)


def test_a_request_for_another_helper_is_not_acted_on():
    text = refusal(said(), code=OTHER)

    assert "smcint setup" in text
    assert CODE[:12] in text and OTHER[:12] in text


@pytest.mark.parametrize("code", [..., None, "", "c0de", CODE.upper(), 7])
def test_a_request_must_say_which_helper_it_was_written_for(code):
    assert "code" in refusal(said(code=code))


def test_a_key_nobody_listed_refuses_the_file():
    assert "command" in refusal(said(command="calc.exe"))


def test_the_request_inside_is_held_to_the_rules_of_every_request():
    assert "unknown operation" in refusal(said(request={"operation": "run"}))
    assert "project" in refusal(said(request={"operation": "save"}))
    assert "JSON object" in refusal(said(request="save"))
    assert "request" in refusal(said(request=...))


def test_the_version_is_the_same_for_the_same_files(tmp_path):
    (tmp_path / "a.py").write_bytes(b"A = 1\n")
    (tmp_path / "b.py").write_bytes(b"B = 2\n")
    first = version.of(str(tmp_path))

    assert first == version.of(str(tmp_path))
    assert len(first) == 64 and first == first.lower()


def test_one_byte_of_one_file_is_another_version(tmp_path):
    (tmp_path / "a.py").write_bytes(b"A = 1  # one\n")
    first = version.of(str(tmp_path))

    (tmp_path / "a.py").write_bytes(b"A = 1  # two\n")

    assert version.of(str(tmp_path)) != first


def test_a_line_moved_from_one_file_to_the_next_is_another_version(tmp_path):
    (tmp_path / "a.py").write_bytes(b"A = 1\nB = 2\n")
    (tmp_path / "b.py").write_bytes(b"")
    first = version.of(str(tmp_path))

    (tmp_path / "a.py").write_bytes(b"A = 1\n")
    (tmp_path / "b.py").write_bytes(b"B = 2\n")

    assert version.of(str(tmp_path)) != first


def test_a_file_added_or_renamed_is_another_version(tmp_path):
    (tmp_path / "a.py").write_bytes(b"A = 1\n")
    first = version.of(str(tmp_path))

    (tmp_path / "a.py").rename(tmp_path / "c.py")
    renamed = version.of(str(tmp_path))
    (tmp_path / "d.py").write_bytes(b"")

    assert len({first, renamed, version.of(str(tmp_path))}) == 3


def test_only_the_modules_count_and_not_what_running_them_leaves(tmp_path):
    (tmp_path / "a.py").write_bytes(b"A = 1\n")
    first = version.of(str(tmp_path))

    (tmp_path / "__pycache__").mkdir()
    (tmp_path / "__pycache__" / "a.cpython-311.pyc").write_bytes(b"x")
    (tmp_path / "notes.txt").write_bytes(b"x")

    assert version.sources(str(tmp_path)) == ["a.py"]
    assert version.of(str(tmp_path)) == first


def test_the_helper_s_own_version_covers_every_module_of_its_package():
    names = version.sources()

    assert {"helper.py", "task.py", "operations.py", "version.py",
            "__init__.py"} <= set(names)
    assert names == sorted(names)
