"""The scheduled task the helper is started through, as it is registered
(SPEC D10).

It runs on demand only, as the signed-in user with that user's highest
rights, one run at a time, on battery as on mains, and what it runs is an
interpreter told to trust nothing of the user's.
"""
import xml.etree.ElementTree as ET

from smcint.ide import operations, taskxml

NS = "{http://schemas.microsoft.com/windows/2004/02/mit/task}"
USER = "S-1-5-21-1111111111-2222222222-3333333333-1001"
PYTHON = "C:\\Program Files\\Python311\\pythonw.exe"
LAUNCHER = "C:\\Program Files\\smcint\\helper\\helper.pyw"


def task(user=USER, python=PYTHON, launcher=LAUNCHER):
    return ET.fromstring(taskxml.document(user, python, launcher))


def said(root, path):
    return root.findtext("/".join(NS + part for part in path.split("/")))


def test_the_file_is_utf_16_with_its_byte_order_mark():
    data = taskxml.document(USER, PYTHON, LAUNCHER)

    assert data[:2] == b"\xff\xfe"
    assert data.decode("utf-16").startswith(
        '<?xml version="1.0" encoding="UTF-16"?>')


def test_the_task_has_one_fixed_name():
    assert taskxml.NAME == "smcint-helper"


def test_it_has_no_trigger_and_may_be_started_on_demand():
    root = task()

    assert list(root.find(NS + "Triggers")) == []
    assert said(root, "Settings/AllowStartOnDemand") == "true"
    assert said(root, "Settings/Enabled") == "true"


def test_it_runs_as_the_signed_in_user_with_that_user_s_highest_rights():
    root = task()

    assert said(root, "Principals/Principal/UserId") == USER
    assert said(root, "Principals/Principal/LogonType") == "InteractiveToken"
    assert said(root, "Principals/Principal/RunLevel") == "HighestAvailable"


def test_a_laptop_on_battery_starts_it_and_keeps_it_running():
    root = task()

    assert said(root, "Settings/DisallowStartIfOnBatteries") == "false"
    assert said(root, "Settings/StopIfGoingOnBatteries") == "false"


def test_one_run_at_a_time_and_a_second_start_is_dropped():
    assert said(task(), "Settings/MultipleInstancesPolicy") == "IgnoreNew"


def test_a_run_is_ended_after_longer_than_any_operation_waits():
    limit = said(task(), "Settings/ExecutionTimeLimit")

    assert limit == "PT%dS" % taskxml.RUNS_AT_MOST_S
    assert taskxml.RUNS_AT_MOST_S >= 3 * max(operations.PATIENCE_S.values())


def test_it_is_not_run_below_the_programs_a_person_starts():
    assert int(said(task(), "Settings/Priority")) <= 6


def test_it_runs_the_launcher_with_an_interpreter_told_to_trust_nothing():
    root = task()

    assert said(root, "Actions/Exec/Command") == '"%s"' % PYTHON
    assert said(root, "Actions/Exec/Arguments") == '-I -S "%s"' % LAUNCHER


def test_a_path_with_a_character_xml_minds_arrives_whole():
    root = task(python="C:\\R&D <tools>\\pythonw.exe",
                launcher="C:\\R&D <tools>\\helper.pyw")

    assert said(root, "Actions/Exec/Command") \
        == '"C:\\R&D <tools>\\pythonw.exe"'
    assert said(root, "Actions/Exec/Arguments") \
        == '-I -S "C:\\R&D <tools>\\helper.pyw"'
