"""import into a project an IDE has open: the order of what the IDE is
asked, and what the record says when a step fails (SPEC D11, D19, 6.1).

The IDE is tests/fakeide.py. It puts on disk only what it is told to save,
takes bodies from an imported file and nothing else, and creates nothing,
so an import that did not take is one edit away.
"""
import os
import re

import pytest

from smcint.project.container import ZipContainer
from smcint.project.index import Project
from smcint.reach import backup, where
from smcint.reach.errors import TIMED_OUT
from smcint.reach.helper import Helper
from smcint.reach.importing import import_through
from smcint.reach.where import Ide
from smcint.sync.compare import compare
from smcint.sync.errors import SyncError
from smcint.sync.export import export
from smcint.sync.plan import plan
from tests import stores
from tests.fakeide import FakeIde
from tests.stores import DEMO_NAME
from tests.test_export_compare import CLAMP, GLOBALS, MOTOR, TYPES, edit, \
    locate
from tests.worlds import STAMP, world

# The helper takes the file to import only at a full path on a drive
# (smcint/ide/request.py), and the fake reads a request as the helper does.
pytestmark = pytest.mark.skipif(
    os.name != "nt", reason="an import hands the helper a Windows path")

PROGRAM = "POUs/Programs/PRG_Demo.st"
CLAMP_LABEL = "FC_Clamp {Demo\\Math}"
MOTOR_LABEL = "FB_Motor {Demo\\Drive}"
NEW_BLOCK = ("FUNCTION_BLOCK FB_New\r\nVAR_INPUT\r\n    Go : BOOL;\r\n"
             "END_VAR\r\n// === IMPLEMENTATION ===\r\nGo := Go;")


class Open:
    """The demo open in an IDE as a store project, and its text."""

    def __init__(self, tmp_path):
        self.entry = stores.unpacked(tmp_path / "store")
        stores.lock(self.entry, 4000)
        self.world = world(tmp_path / "store", ides=[4000])
        self.place = where.place(None, DEMO_NAME, self.world)
        self.text = str(tmp_path / "text")
        self.kept = str(tmp_path / "kept")
        export(self.place.project(), self.text)
        self.ide = FakeIde(DEMO_NAME, self.entry)
        self.helper = Helper(self.ide, Ide(4000, DEMO_NAME))

    def run(self, keep=True):
        def keep_copy():
            return backup.keep(self.place, self.kept, 10, STAMP)
        return import_through(self.place, self.helper, self.text,
                              keep_copy if keep else None, self.world)

    def edit_body(self, path=PROGRAM):
        edit(self.text, path, lambda text: text + "\r\n// edited")

    def remove(self, path):
        os.remove(locate(self.text, path))


@pytest.fixture
def demo(tmp_path):
    return Open(tmp_path)


def units(rows):
    return [row["unit"] for row in rows]


def test_text_nobody_edited_is_saved_for_and_nothing_else(demo):
    outcome = demo.run()

    assert outcome.ok
    assert demo.ide.operations == ["save"]
    assert (outcome.data["sent"], outcome.data["deleted"],
            outcome.data["replaced"], outcome.data["left"]) == ([], [], [], [])
    assert outcome.data["backup"] is None
    assert not os.path.exists(demo.kept)


def test_an_edited_unit_is_sent_saved_and_read_back(demo):
    demo.edit_body()

    outcome = demo.run()

    assert outcome.ok, outcome.error
    assert demo.ide.operations == ["save", "import_xml", "save"]
    assert units(outcome.data["sent"]) == ["PRG_Demo"]
    assert outcome.data["sent"] == outcome.data["replaced"]
    assert (outcome.data["deleted"], outcome.data["left"]) == ([], [])
    assert compare(demo.place.project(), demo.text).data["changes"] == []


def test_the_file_the_ide_imports_is_the_plan_s_at_a_full_local_path(demo):
    demo.edit_body()
    planned = plan(demo.place.project(), demo.text).xml

    demo.run()

    path = demo.ide.asked[1][1]["path"]
    assert demo.ide.seen == {path: planned}
    assert os.path.isabs(path) and path == os.path.realpath(path)
    assert not os.path.exists(os.path.dirname(path))


def test_the_copy_is_the_project_as_it_was_before_the_import(demo):
    demo.edit_body()

    outcome = demo.run()

    copy = outcome.data["backup"]
    assert copy == os.path.join(demo.kept, "%s.%s.smc2" % (DEMO_NAME, STAMP))
    assert units(compare(Project(ZipContainer(copy)), demo.text)
                 .data["changes"]) == ["PRG_Demo"]


def test_the_copy_holds_what_the_first_save_wrote(demo):
    demo.edit_body()
    demo.ide.unsaved.append(lambda: stores.rewrite(
        os.path.join(demo.entry, stores.DEMO_ID + ".oem"),
        lambda data: data.replace(b'name="smcint-demo"', b'name="Typed"')))

    outcome = demo.run()

    assert Project(ZipContainer(outcome.data["backup"])).top.name == "Typed"


def test_a_unit_whose_file_is_gone_is_deleted_by_its_tree_label(demo):
    demo.remove(CLAMP)

    outcome = demo.run()

    assert outcome.ok, outcome.error
    assert demo.ide.asked[1] == ("delete_units", {
        "project": DEMO_NAME, "pid": 4000, "labels": [CLAMP_LABEL]})
    assert demo.ide.operations == ["save", "delete_units", "save"]
    assert units(outcome.data["deleted"]) == ["Demo\\Math\\FC_Clamp"]
    assert outcome.data["deleted"] == outcome.data["replaced"]
    assert outcome.data["sent"] == []
    assert os.path.exists(outcome.data["backup"])


def test_deleting_comes_before_sending_and_a_save_after_both(demo):
    demo.edit_body()
    demo.remove(CLAMP)

    outcome = demo.run()

    assert outcome.ok, outcome.error
    assert demo.ide.operations == ["save", "delete_units", "import_xml",
                                   "save"]
    assert units(outcome.data["replaced"]) == ["PRG_Demo",
                                               "Demo\\Math\\FC_Clamp"]


def test_the_windows_the_helper_answered_are_kept_for_the_record(demo):
    demo.edit_body()
    demo.remove(CLAMP)

    demo.run()

    assert [(note["operation"], note["meaning"], note["answer"])
            for note in demo.helper.notes] \
        == [("delete_units", "delete_question", "Yes"),
            ("import_xml", "import_done", "OK")]
    assert demo.helper.ide["pid"] == 4000


def test_a_refusal_in_the_plan_stops_before_the_ide_is_changed(demo):
    demo.edit_body()
    os.makedirs(os.path.join(demo.text, "Elsewhere"))
    with open(os.path.join(demo.text, "Elsewhere", "FB_New.st"), "wb") as out:
        out.write(NEW_BLOCK.encode())

    outcome = demo.run()

    assert not outcome.ok and "FB_New" in outcome.error
    assert demo.ide.operations == ["save"]
    assert units(outcome.data["refused"]) == ["FB_New"]
    assert (outcome.data["sent"], outcome.data["backup"],
            outcome.data["left"]) == ([], None, None)
    assert not os.path.exists(demo.kept)
    assert "nothing was changed" in outcome.messages[-1]["text"]


def test_a_sync_folder_with_no_text_is_refused_after_the_save(demo):
    for path in (PROGRAM, CLAMP, MOTOR, GLOBALS, "Data/Data Types.st"):
        demo.remove(path)

    with pytest.raises(SyncError, match="delete everything"):
        demo.run()

    assert demo.ide.operations == ["save"]


def test_an_import_that_did_not_take_is_not_ok_and_names_what_is_left(demo):
    edit(demo.text, MOTOR, lambda text: text.replace(
        "MaxSpeed : REAL := 100.0;", "MaxSpeed : REAL := 80.0;"))

    outcome = demo.run()

    assert not outcome.ok
    assert demo.ide.operations == ["save", "import_xml", "save"]
    assert "Demo\\Drive\\FB_Motor (differs)" in outcome.error
    assert units(outcome.data["left"]) == ["Demo\\Drive\\FB_Motor"]
    assert units(outcome.data["sent"]) == ["Demo\\Drive\\FB_Motor"]
    assert os.path.exists(outcome.data["backup"])
    assert outcome.failure is None


def test_a_new_unit_replaces_nothing(demo):
    demo.edit_body()
    with open(locate(demo.text, "POUs/Function Blocks/FB_New.st"),
              "wb") as out:
        out.write(NEW_BLOCK.encode())

    outcome = demo.run()

    assert units(outcome.data["sent"]) == ["PRG_Demo", "FB_New"]
    assert units(outcome.data["replaced"]) == ["PRG_Demo"]
    assert units(outcome.data["left"]) == ["FB_New"]


def test_an_import_the_ide_stops_at_reports_the_copy_and_goes_no_further(
        demo):
    shown = {"title": "Options", "text": "Apply?", "buttons": ["OK"]}
    demo.edit_body()
    demo.remove(CLAMP)
    demo.ide.fail("import_xml", "dialog", "a window was not expected",
                  dialog=shown)

    outcome = demo.run()

    assert not outcome.ok
    assert outcome.error \
        == "import_xml in the IDE failed: a window was not expected"
    assert demo.ide.operations == ["save", "delete_units", "import_xml"]
    assert os.path.exists(outcome.data["backup"])
    assert (outcome.data["sent"], outcome.data["left"]) == ([], None)
    assert units(outcome.data["deleted"]) == ["Demo\\Math\\FC_Clamp"]
    assert outcome.data["dialog"] == shown
    assert outcome.failure == "failed"


def test_a_deletion_that_fails_halfway_reports_what_was_deleted(demo):
    demo.edit_body()
    demo.remove(CLAMP)
    demo.remove(MOTOR)
    demo.ide.fail("delete_units", "failed", "the tree still has the item",
                  data={"deleted": [MOTOR_LABEL]})

    outcome = demo.run()

    assert not outcome.ok and "delete_units" in outcome.error
    assert demo.ide.operations == ["save", "delete_units"]
    assert sorted(demo.ide.asked[1][1]["labels"]) \
        == sorted([CLAMP_LABEL, MOTOR_LABEL])
    assert outcome.data["sent"] == []
    assert units(outcome.data["deleted"]) == ["Demo\\Drive\\FB_Motor"]
    assert os.path.exists(outcome.data["backup"])
    assert outcome.data["left"] is None


def test_a_unit_that_loses_a_variable_is_deleted_before_it_is_sent(demo):
    """The fake makes no unit, so what is left shows the unit went first."""
    edit(demo.text, MOTOR, lambda text: text.replace(
        "    LastEnable : BOOL;\r\n", ""))

    outcome = demo.run()

    assert demo.ide.operations == ["save", "delete_units", "import_xml",
                                   "save"]
    assert demo.ide.asked[1][1]["labels"] == [MOTOR_LABEL]
    assert units(outcome.data["sent"]) == units(outcome.data["deleted"]) \
        == ["Demo\\Drive\\FB_Motor"]
    assert [(row["unit"], row["state"]) for row in outcome.data["left"]] \
        == [("Demo\\Drive\\FB_Motor", "only_on_disk")]


def test_after_an_import_that_stopped_a_unit_to_make_anew_is_sent_as_new(
        demo):
    """The next run has the IDE save first, and the deletion with it."""
    edit(demo.text, MOTOR, lambda text: text.replace(
        "    LastEnable : BOOL;\r\n", ""))
    demo.ide.fail("import_xml", "dialog", "a window was not expected")
    first = demo.run()
    demo.ide.failing.clear()
    asked = len(demo.ide.asked)

    second = demo.run()

    assert units(first.data["deleted"]) == ["Demo\\Drive\\FB_Motor"]
    assert first.data["sent"] == []
    assert demo.ide.operations[asked:] == ["save", "import_xml", "save"]
    assert [(row["unit"], row["state"]) for row in second.data["sent"]] \
        == [("Demo\\Drive\\FB_Motor", "only_on_disk")]
    assert second.data["replaced"] == []


def test_a_last_save_that_runs_out_of_time_is_a_timeout(demo):
    demo.edit_body()
    demo.ide.fail("save", "timeout", "the IDE did not come to rest", after=1)

    outcome = demo.run()

    assert not outcome.ok and outcome.failure == TIMED_OUT
    assert demo.ide.operations == ["save", "import_xml", "save"]
    assert units(outcome.data["sent"]) == ["PRG_Demo"]
    assert outcome.data["left"] is None


def test_a_global_variable_that_must_go_is_named_and_the_run_is_not_ok(
        demo):
    edit(demo.text, GLOBALS,
         lambda text: text.replace("    g_Enable : BOOL;\r\n", ""))

    outcome = demo.run()

    assert not outcome.ok
    assert demo.ide.operations == ["save"]
    assert "g_Enable (only_in_project)" in outcome.error
    assert units(outcome.data["left"]) == ["g_Enable"]
    assert units(outcome.data["replaced"]) == ["g_Enable"]
    assert [message["text"] for message in outcome.messages] == [
        "g_Enable is gone from the text and stays in the project: smcint "
        "cannot delete a global variable in an open IDE"]
    assert outcome.data["backup"] is None


def without_the_union(text):
    return re.sub(r"TYPE U_Word.*?END_TYPE\r\n(\r\n)?", "", text,
                  flags=re.DOTALL)


def test_a_data_type_that_must_go_is_deleted_in_its_editor_after_the_send(
        demo):
    demo.edit_body()
    edit(demo.text, TYPES, without_the_union)

    outcome = demo.run()

    assert outcome.ok, outcome.error
    assert demo.ide.operations == ["save", "import_xml", "delete_types",
                                   "save"]
    assert demo.ide.asked[2][1]["names"] == ["U_Word"]
    assert units(outcome.data["sent"]) == ["PRG_Demo"]
    assert units(outcome.data["deleted"]) == ["U_Word"]
    assert outcome.data["left"] == [] and outcome.messages == []


def test_a_data_type_to_delete_is_reason_enough_to_ask_the_ide(demo):
    edit(demo.text, TYPES, without_the_union)

    outcome = demo.run()

    assert outcome.ok, outcome.error
    assert demo.ide.operations == ["save", "delete_types", "save"]
    assert units(outcome.data["replaced"]) == ["U_Word"]
    assert os.path.exists(outcome.data["backup"])


def test_types_stay_while_a_global_variable_that_must_go_cannot(demo):
    """The variable may be declared as the type, and with the type gone
    and the variable still there the project would not build."""
    edit(demo.text, TYPES, without_the_union)
    edit(demo.text, GLOBALS,
         lambda text: text.replace("    g_Enable : BOOL;\r\n", ""))

    outcome = demo.run()

    assert not outcome.ok and demo.ide.operations == ["save"]
    assert sorted(units(outcome.data["left"])) == ["U_Word", "g_Enable"]
    said = [message["text"] for message in outcome.messages]
    assert len(said) == 2
    assert any("U_Word is gone from the text and stays in the project for "
               "now" in text for text in said)
    assert any("cannot delete a global variable" in text for text in said)


def test_a_type_the_editor_would_not_delete_is_left_and_the_run_not_ok(demo):
    edit(demo.text, TYPES, without_the_union)
    demo.ide.fail("delete_types", "failed", "the editor shows 0 types named "
                  "'U_Word'", data={"deleted": []})

    outcome = demo.run()

    assert not outcome.ok and "delete_types in the IDE failed" in outcome.error
    assert demo.ide.operations == ["save", "delete_types"]
    assert outcome.data["deleted"] == [] and outcome.data["left"] is None


def test_with_the_copy_turned_off_the_import_goes_on_without_one(demo):
    demo.edit_body()

    outcome = demo.run(keep=False)

    assert outcome.ok
    assert outcome.data["backup"] is None
    assert not os.path.exists(demo.kept)


def test_a_copy_that_cannot_be_made_stops_the_import_before_the_ide(demo):
    demo.edit_body()
    with open(demo.kept, "wb") as in_the_way:
        in_the_way.write(b"a file where the folder should be")

    outcome = demo.run()

    assert not outcome.ok and "nothing was changed" in outcome.error
    assert demo.ide.operations == ["save"]
    assert outcome.data["backup"] is None
