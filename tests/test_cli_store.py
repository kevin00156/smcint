"""`store list` and `store pull`: the IDE's store from the command line
(SPEC 4.1, 6.3). Neither asks anything of an IDE."""
import json
from datetime import datetime

import pytest

from smcint.cli import main
from smcint.project.container import ZipContainer
from tests import stores
from tests.stores import DEMO_ID, DEMO_NAME
from tests.worlds import world

LINE = "11111111-aaaa-0000-0000-000000000000"


@pytest.fixture
def store(tmp_path):
    (tmp_path / "store").mkdir()
    return tmp_path / "store"


def run(capsys, surroundings, *argv):
    code = main(list(argv) + ["--json"], surroundings)
    return code, json.loads(capsys.readouterr().out)


def test_list_names_every_project_and_says_which_an_ide_has_open(
        capsys, store):
    stores.lock(stores.bare(store, LINE, "Line"), 4000)
    entry = stores.unpacked(store)
    stores.lock(entry, 5000)

    code, record = run(capsys, world(store, ides=[5000]), "store", "list")

    assert code == 0 and record["command"] == "store list"
    assert record["data"]["store"] == str(store)
    assert [(row["name"], row["id"], row["open"], row["pids"])
            for row in record["data"]["projects"]] \
        == [("Line", LINE, False, []), (DEMO_NAME, DEMO_ID, True, [5000])]
    saved = datetime.fromisoformat(record["data"]["projects"][1]["saved"])
    assert abs((datetime.now() - saved).total_seconds()) < 3600


def test_list_of_a_machine_with_no_store_is_empty_and_ok(capsys, tmp_path):
    code, record = run(capsys, world(tmp_path / "none"), "store", "list")

    assert code == 0 and record["data"]["projects"] == []


def test_a_person_gets_one_line_a_project(capsys, store):
    stores.bare(store, LINE, "Line")

    main(["store", "list"], world(store))

    assert "Line  %s" % LINE in capsys.readouterr().out


def test_pull_packs_the_named_project_into_a_project_file(
        capsys, store, tmp_path):
    stores.unpacked(store)
    target = tmp_path / "out" / "Line.smc2"
    target.parent.mkdir()

    code, record = run(capsys, world(store), "store", "pull", "--store",
                       DEMO_NAME, "--project", str(target))

    assert code == 0 and record["command"] == "store pull"
    assert record["data"] == {"project": str(target), "name": DEMO_NAME,
                              "id": DEMO_ID, "open": False}
    assert record["messages"] == []
    assert ZipContainer(str(target)).solution_id == DEMO_ID


def test_pull_says_so_when_an_ide_may_hold_what_is_not_saved(
        capsys, store, tmp_path):
    stores.lock(stores.unpacked(store), 4000)

    code, record = run(capsys, world(store, ides=[4000]), "store", "pull",
                       "--store", DEMO_NAME, "--project",
                       str(tmp_path / "Line.smc2"))

    assert code == 0 and record["data"]["open"] is True
    assert "last saved" in record["messages"][0]["text"]


def test_pull_overwrites_a_file_only_when_told_to(capsys, store, tmp_path):
    stores.unpacked(store)
    target = tmp_path / "Line.smc2"
    target.write_bytes(b"somebody's file")
    argv = ["store", "pull", "--store", DEMO_NAME, "--project", str(target)]

    code, record = run(capsys, world(store), *argv)

    assert code == 1 and record["needs_input"]["arg"] == "yes"
    assert target.read_bytes() == b"somebody's file"

    code, record = run(capsys, world(store), *argv, "-y")

    assert code == 0
    assert ZipContainer(str(target)).solution_id == DEMO_ID


def test_pull_of_a_name_the_store_does_not_have_fails_by_name(
        capsys, store, tmp_path):
    stores.bare(store, LINE, "Line")

    code, record = run(capsys, world(store), "store", "pull", "--store",
                       "Lathe", "--project", str(tmp_path / "Lathe.smc2"))

    assert code == 1 and "'Lathe'" in record["error"]
    assert not (tmp_path / "Lathe.smc2").exists()
