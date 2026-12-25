"""The file the IDE helper answers in.

The helper is elevated and writes where the user can: the result is only
ever a file the run created under a name that was not there, never a file
that existed and never whatever a link at that name leads to.
"""
import json
import os

import pytest

pytest.importorskip(
    "msvcrt", reason="the result file is made with a Windows call")

from smcint.ide.resultfile import ResultFile, Unwritable


def linked(link, target):
    """Make a symbolic link, or skip where this account may not."""
    try:
        os.symlink(target, link)
    except OSError:
        pytest.skip("this account may not create symbolic links")


def test_the_result_is_created_and_holds_what_was_written(tmp_path):
    path = tmp_path / "result.json"

    out = ResultFile(str(path))
    out.write({"ok": True, "data": {"label": "計數"}})

    assert json.loads(path.read_text(encoding="utf-8")) \
        == {"ok": True, "data": {"label": "計數"}}


def test_nobody_reads_the_result_before_it_is_whole(tmp_path):
    path = tmp_path / "result.json"

    out = ResultFile(str(path))
    with pytest.raises(PermissionError):
        path.read_bytes()
    out.write({"ok": True})

    assert path.read_bytes().startswith(b"{")


def test_a_file_that_is_there_is_not_overwritten(tmp_path):
    path = tmp_path / "result.json"
    path.write_text("somebody's")

    with pytest.raises(Unwritable):
        ResultFile(str(path))

    assert path.read_text() == "somebody's"


def test_a_folder_of_that_name_is_refused(tmp_path):
    (tmp_path / "result.json").mkdir()

    with pytest.raises(Unwritable):
        ResultFile(str(tmp_path / "result.json"))


def test_a_link_to_a_file_is_not_followed(tmp_path):
    target = tmp_path / "precious.json"
    target.write_text("precious")
    linked(str(tmp_path / "result.json"), str(target))

    with pytest.raises(Unwritable):
        ResultFile(str(tmp_path / "result.json"))

    assert target.read_text() == "precious"


def test_a_link_to_nothing_does_not_make_its_target(tmp_path):
    target = tmp_path / "elsewhere.json"
    linked(str(tmp_path / "result.json"), str(target))

    with pytest.raises(Unwritable):
        ResultFile(str(tmp_path / "result.json"))

    assert not target.exists()


def test_a_second_name_for_a_file_is_a_file_that_is_there(tmp_path):
    target = tmp_path / "precious.json"
    target.write_text("precious")
    os.link(str(target), str(tmp_path / "result.json"))

    with pytest.raises(Unwritable):
        ResultFile(str(tmp_path / "result.json"))

    assert target.read_text() == "precious"


@pytest.mark.parametrize("name", ["result.dll", "result", "result.json.exe",
                                  "result.json:stream"])
def test_only_a_json_file_is_made(tmp_path, name):
    with pytest.raises(Unwritable):
        ResultFile(str(tmp_path / name))

    assert os.listdir(tmp_path) == []


def test_a_stream_inside_a_file_that_is_there_is_not_a_new_file(tmp_path):
    (tmp_path / "program.dll").write_text("precious")

    with pytest.raises(Unwritable):
        ResultFile(str(tmp_path / "program.dll:result.json"))


def test_a_folder_that_is_not_there_is_not_made(tmp_path):
    with pytest.raises(Unwritable):
        ResultFile(str(tmp_path / "missing" / "result.json"))

    assert os.listdir(tmp_path) == []
