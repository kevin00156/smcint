"""The simulator tier: `smcint sim` against the real simulator of Sysmac
Studio and its OPC UA server (SPEC D14, 6.7).

It is skipped unless asked for:

    set SMCINT_SIM_TESTS=1
    python -m pytest tests/test_sim_live.py -v

and it starts nothing. Before it runs, the demo fixture
(tests/fixtures/demo/demo.smc2) has to be running in the simulator with
the server started, as SPEC 9.1 F95 says: open it in the IDE, Project >
Rebuild Controller, Tools > Update Configurations and Setup Transfer
Data, Simulation > Run, then Simulation > Use OPC UA Server of the
Simulator, tick Global variables and the primary periodic task, and start
the server. Its security settings must allow an anonymous user and the
policy None (F97). `SMCINT_SIM_ENDPOINT` names another endpoint than the
IDE's default.

It writes only variables of the demo, and puts back each value it
changed. What it pins is what F95 to F98 say the server does.
"""
import json
import os
import subprocess
import sys
import time

import pytest

from smcint.sim import client, values, wire

ENDPOINT = os.environ.get("SMCINT_SIM_ENDPOINT", client.DEFAULT_ENDPOINT)
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JOG = "Programs.Program0.MC_X_Jog"

pytestmark = pytest.mark.skipif(
    os.environ.get("SMCINT_SIM_TESTS") != "1",
    reason="the simulator tier wants SMCINT_SIM_TESTS=1 and the demo "
           "running in the simulator")


def smcint(*argv):
    """One command line as a user runs it: its exit code and record."""
    done = subprocess.run(
        [sys.executable, "-m", "smcint", *argv, "--endpoint", ENDPOINT,
         "--json"], cwd=REPO, capture_output=True, text=True,
        encoding="utf-8", timeout=120)
    return done.returncode, json.loads(done.stdout)


@pytest.fixture
def session():
    with client.Session.open(ENDPOINT, 10) as opened:
        yield opened


def _value(session, name):
    result = session.read([name])[0]
    assert client.is_good(result.status), client.status_name(result.status)
    return result.variant


def test_the_server_is_the_simulator_s_and_its_variables_are_in_ns_2(
        session):
    assert session.ns == 2
    assert _value(session, "DeviceStatus.Mode").value == "RUN"


def test_globals_are_read_in_the_type_the_project_declares(session):
    assert _value(session, "c_Version") == wire.Variant(wire.UINT16, 1)
    assert _value(session, "g_Speed").type_id == wire.FLOAT
    assert _value(session, "g_Total").type_id == wire.INT32
    assert _value(session, "PB0").type_id == wire.BOOLEAN
    positions = _value(session, "HD_XY_Pos")
    assert positions.is_array and len(positions.value) == 4
    assert positions.type_id == wire.DOUBLE


def test_an_input_at_a_physical_address_is_written_and_stays(session):
    before = _value(session, "PB0")
    try:
        assert session.write([("PB0", wire.Variant(wire.BOOLEAN, True))]) \
            == [0]
        time.sleep(0.5)
        assert _value(session, "PB0").value is True
    finally:
        session.write([("PB0", before)])


def test_what_is_written_reaches_the_program_that_reads_it(session):
    # Program0 copies HD_X_Vel into its jog block on every scan.
    before = _value(session, "HD_X_Vel")
    try:
        session.write([("HD_X_Vel", wire.Variant(wire.DOUBLE, 12.5))])
        assert _within(1.0, lambda: _value(session, JOG + ".Velocity").value
                       == 12.5)
    finally:
        session.write([("HD_X_Vel", before)])


def test_a_constant_an_unknown_name_and_an_instance_are_refused_by_name(
        session):
    assert session.write([("c_Version", wire.Variant(wire.UINT16, 2))]) \
        == [0x803B0000]
    unknown, instance = session.read(["smcint_no_such_variable", JOG])
    assert client.status_name(unknown.status) == "BadNodeIdUnknown"
    assert client.status_name(instance.status) == "BadAttributeIdInvalid"


def test_a_structure_is_not_shown_and_says_so(session):
    result = session.read(["g_Motor"])[0]
    assert client.is_good(result.status)
    assert values.readable(result.variant).startswith("a structure")


def test_the_server_takes_a_value_of_the_wrong_type_and_answers_good(
        session):
    # Why `sim write` reads the type first (SPEC 9.1 F98).
    before = _value(session, "PB1")
    try:
        assert session.write([("PB1", wire.Variant(wire.INT32, 1))]) == [0]
        assert _value(session, "PB1").value is True
    finally:
        session.write([("PB1", before)])


def test_the_command_line_reads_writes_and_puts_back():
    code, record = smcint("sim", "read", "g_Speed", "c_Version")
    assert code == 0, record
    speed = record["data"]["values"][0]["value"]

    code, record = smcint("sim", "write", "g_Speed=12.5")
    assert code == 0, record
    assert record["data"]["written"] == [
        {"name": "g_Speed", "status": "Good", "value": 12.5}]

    code, record = smcint("sim", "write", "g_Speed=%r" % speed)
    assert code == 0, record


def test_a_trace_at_50_ms_misses_no_period(tmp_path):
    out = tmp_path / "trace.tsv"
    code, record = smcint("sim", "trace", "PB0", "HD_X_Vel", JOG + ".Velocity",
                          "--period", "0.05", "--duration", "2", "--out",
                          str(out))

    assert code == 0, record
    assert record["data"]["missed"] == 0
    rows = out.read_text(encoding="utf-8").splitlines()[2:]
    assert len(rows) == record["data"]["samples"] >= 39


def test_reads_take_milliseconds(session):
    names = ["PB0", "PB1", "g_Speed", JOG + ".Velocity"]
    started = time.perf_counter()
    for _ in range(100):
        session.read(names)
    each = (time.perf_counter() - started) / 100
    print("one read of %d names: %.2f ms" % (len(names), each * 1000))
    assert each < 0.05


def _within(seconds, condition):
    until = time.monotonic() + seconds
    while time.monotonic() < until:
        if condition():
            return True
        time.sleep(0.01)
    return condition()
