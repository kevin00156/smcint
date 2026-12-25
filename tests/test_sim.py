"""`smcint sim` against a stand-in for the simulator's server
(tests/fakeua.py): the encoding, the refusals of D21 and D22, and read,
write and trace as the record of SPEC 4.3 shows them.

The real server is asked in tests/test_sim_live.py. What it was seen to
answer, and these tests hold the client to, is SPEC 9.1 F95 to F98.
"""
import io
import json
import time

import pytest

from smcint.cli import main
from smcint.sim import client, trace, values, wire
from smcint.sim.wire import NodeId, Reader, Variant, Writer
from tests.fakeua import FakeServer


def run(capsys, *argv):
    code = main(list(argv) + ["--json"])
    return code, json.loads(capsys.readouterr().out)


def variables():
    return {
        "LS1": Variant(wire.BOOLEAN, False),
        "AI1": Variant(wire.INT16, 0),
        "g_Total": Variant(wire.INT32, 7),
        "g_Speed": Variant(wire.FLOAT, 50.0),
        "Programs.Comp.p106.mPos": Variant(wire.DOUBLE, 0.0),
        "Programs.Comp.p106.FAST": Variant(wire.DOUBLE, 200.0),
        "HMI_D": Variant(wire.INT16, [0, 0, 0], True),
        "計數": Variant(wire.INT32, 3),
        "DeviceStatus.Mode": Variant(wire.STRING, "RUN"),
        "g_Motor": Variant(wire.EXTENSIONOBJECT, None),
    }


@pytest.fixture
def server():
    with FakeServer(variables(), read_only={"Programs.Comp.p106.FAST"},
                    objects={"Programs.Comp.p106.servo"}) as fake:
        yield fake


# The encoding, against the bytes OPC 10000-6 gives.

def test_a_string_node_id_is_encoded_as_the_specification_has_it():
    out = Writer()
    out.nodeid(NodeId(2, "LS1"))
    assert out.bytes() == b"\x03\x02\x00\x03\x00\x00\x00LS1"


def test_small_numeric_node_ids_take_the_short_forms():
    for node, expected in ((NodeId(0, 631), b"\x01\x00\x77\x02"),
                           (NodeId(0, 13), b"\x00\x0d"),
                           (NodeId(3, 70000), b"\x02\x03\x00\x70\x11\x01\x00")):
        out = Writer()
        out.nodeid(node)
        assert out.bytes() == expected
        assert Reader(expected).nodeid() == node


def test_a_null_string_and_an_empty_one_differ():
    out = Writer()
    out.string(None)
    out.string("")
    assert out.bytes() == b"\xff\xff\xff\xff\x00\x00\x00\x00"
    reader = Reader(out.bytes())
    assert reader.string() is None and reader.string() == ""


def test_a_variant_array_carries_its_length_and_each_element():
    out = Writer()
    out.variant(Variant(wire.INT16, [1, -1], True))
    assert out.bytes() == b"\x84\x02\x00\x00\x00\x01\x00\xff\xff"
    back = Reader(out.bytes()).variant()
    assert back.is_array and back.value == [1, -1]


def test_a_datetime_is_ticks_of_100_ns_since_1601():
    out = Writer()
    out.datetime(wire.EPOCH.replace(year=1602))
    ticks = int.from_bytes(out.bytes(), "little")
    assert ticks == 365 * 24 * 3600 * 10_000_000
    assert Reader(out.bytes()).datetime().year == 1602


def test_a_structure_is_read_past_whole_and_not_decoded():
    out = Writer()
    out.byte(wire.EXTENSIONOBJECT)
    out.extensionobject(NodeId(2, 5001), b"\x01\x02\x03")
    out.byte(wire.BOOLEAN)
    out.boolean(True)
    reader = Reader(out.bytes())
    first = reader.variant()
    assert isinstance(first.value, wire.Opaque)
    assert reader.variant().value is True


def test_a_message_cut_short_is_a_decode_error():
    with pytest.raises(wire.DecodeError):
        Reader(b"\x05\x00\x00\x00ab").string()


# Values as text.

def test_a_value_is_parsed_by_the_type_the_variable_has():
    assert values.parsed("TRUE", Variant(wire.BOOLEAN, False)).value is True
    assert values.parsed("0", Variant(wire.BOOLEAN, True)).value is False
    assert values.parsed("2000", Variant(wire.INT16, 0)).value == 2000
    assert values.parsed("1.5", Variant(wire.DOUBLE, 0.0)).value == 1.5
    whole = values.parsed("[1,2,3]", Variant(wire.INT16, [0, 0, 0], True))
    assert whole.is_array and whole.value == [1, 2, 3]


def test_a_value_out_of_its_type_is_refused():
    for text, current in (("maybe", Variant(wire.BOOLEAN, False)),
                          ("40000", Variant(wire.INT16, 0)),
                          ("-1", Variant(wire.UINT16, 0)),
                          ("1.5", Variant(wire.INT32, 0)),
                          ("x", Variant(wire.FLOAT, 0.0)),
                          ("[1,2]", Variant(wire.INT16, [0, 0, 0], True)),
                          ("5", Variant(wire.INT16, [0, 0, 0], True))):
        with pytest.raises(values.Unwritable):
            values.parsed(text, current)


def test_a_bool_is_shown_as_sysmac_writes_it_and_the_rest_as_json():
    assert values.shown(Variant(wire.BOOLEAN, True)) == "TRUE"
    assert values.shown(Variant(wire.DOUBLE, 798.85)) == "798.85"
    assert values.shown(Variant(wire.STRING, "RUN")) == '"RUN"'
    assert values.shown(Variant(wire.INT16, [1, 2], True)) == "[1,2]"


# Reaching the server.

def test_read_gives_each_value_with_its_type(capsys, server):
    code, record = run(capsys, "sim", "read", "LS1", "HMI_D", "計數",
                       "DeviceStatus.Mode", "--endpoint", server.endpoint)

    assert code == 0 and record["ok"]
    assert record["data"]["values"] == [
        {"name": "LS1", "type": "Boolean", "value": False},
        {"name": "HMI_D", "type": "Int16", "value": [0, 0, 0]},
        {"name": "計數", "type": "Int32", "value": 3},
        {"name": "DeviceStatus.Mode", "type": "String", "value": "RUN"}]
    assert record["data"]["unreadable"] == []


def test_a_name_that_cannot_be_read_is_named_with_the_server_s_reason(
        capsys, server):
    code, record = run(capsys, "sim", "read", "LS1", "NoSuch", "g_Motor",
                       "Programs.Comp.p106.servo",
                       "--endpoint", server.endpoint)

    assert code == 1 and not record["ok"]
    assert [row["name"] for row in record["data"]["values"]] == ["LS1"]
    problems = {row["name"]: row["problem"]
                for row in record["data"]["unreadable"]}
    assert problems["NoSuch"] == "BadNodeIdUnknown"
    assert problems["Programs.Comp.p106.servo"] == "BadAttributeIdInvalid"
    assert problems["g_Motor"].startswith("a structure")


def test_write_sets_each_value_and_reads_it_back(capsys, server):
    code, record = run(capsys, "sim", "write", "LS1=TRUE", "AI1=2000",
                       "HMI_D=[200,400,600]", "--endpoint", server.endpoint)

    assert code == 0 and record["ok"]
    assert record["data"]["written"] == [
        {"name": "LS1", "status": "Good", "value": True},
        {"name": "AI1", "status": "Good", "value": 2000},
        {"name": "HMI_D", "status": "Good", "value": [200, 400, 600]}]
    assert server.variables["AI1"] == Variant(wire.INT16, 2000)


def test_a_write_goes_in_the_type_the_variable_has(server, capsys):
    run(capsys, "sim", "write", "g_Speed=12", "--endpoint", server.endpoint)

    assert server.variables["g_Speed"].type_id == wire.FLOAT


def test_nothing_is_written_while_one_value_cannot_be(capsys, server):
    code, record = run(capsys, "sim", "write", "LS1=TRUE", "AI1=lots",
                       "NoSuch=1", "--endpoint", server.endpoint)

    assert code == 1 and not record["ok"]
    assert record["error"].startswith("nothing was written")
    assert {row["name"] for row in record["data"]["unwritable"]} == \
        {"AI1", "NoSuch"}
    assert server.variables["LS1"].value is False
    assert client.WRITE[0] not in server.requests


def test_a_value_the_server_does_not_take_is_named_with_its_status(
        capsys, server):
    code, record = run(capsys, "sim", "write", "LS1=TRUE",
                       "Programs.Comp.p106.FAST=1",
                       "--endpoint", server.endpoint)

    assert code == 1
    assert "Programs.Comp.p106.FAST (BadNotWritable)" in record["error"]
    assert record["data"]["written"][1]["value"] == 200.0


def test_a_command_line_without_name_equals_value_is_a_usage_error(
        capsys, server):
    code, record = run(capsys, "sim", "write", "LS1", "--endpoint",
                       server.endpoint)
    assert code == 2 and "NAME=VALUE" in record["error"]


def test_a_response_in_several_chunks_is_put_together(capsys):
    many = {"V%d" % i: Variant(wire.INT32, i) for i in range(300)}
    with FakeServer(many, chunk=97) as fake:
        code, record = run(capsys, "sim", "read", *sorted(many),
                           "--endpoint", fake.endpoint)

    assert code == 0
    assert {row["name"]: row["value"] for row in record["data"]["values"]} \
        == {name: int(name[1:]) for name in many}


def test_a_channel_whose_token_is_running_out_is_renewed():
    with FakeServer(variables(), lifetime_ms=1) as fake:
        with client.Session.open(fake.endpoint, 5) as session:
            for _ in range(2):
                # Longer than a tick of Windows' monotonic clock (15.6 ms).
                time.sleep(0.05)
                session.read(["LS1"])
        assert fake.renewals >= 2


# What smcint will not talk to (SPEC D21, D22).

def test_a_server_that_is_not_the_simulator_is_refused_before_a_session(
        capsys):
    with FakeServer(variables(), product="urn:OMRON:NxOpcUaServer") as fake:
        code, record = run(capsys, "sim", "read", "LS1", "--endpoint",
                           fake.endpoint)
        assert client.CREATE_SESSION[0] not in fake.requests

    assert code == 1
    assert "not the simulator" in record["error"]
    assert "urn:OMRON:NxOpcUaServer" in record["error"]


def test_an_endpoint_on_another_machine_is_refused_without_connecting(
        capsys):
    code, record = run(capsys, "sim", "read", "LS1", "--endpoint",
                       "opc.tcp://192.168.250.1:4840")

    assert code == 1 and "is not this machine" in record["error"]


def test_the_loopback_names_are_this_machine():
    for endpoint in ("opc.tcp://127.0.0.1:4840", "opc.tcp://localhost:4840",
                     "opc.tcp://[::1]:4840", "opc.tcp://127.0.0.2"):
        assert client.endpoint_address(endpoint)[0]
    for endpoint in ("http://127.0.0.1:4840", "opc.tcp://plc:4840",
                     "opc.tcp://10.0.0.1:4840"):
        with pytest.raises(client.NotSimulator):
            client.endpoint_address(endpoint)


def test_a_simulator_that_offers_no_policy_none_says_what_to_tick(capsys):
    secured = "http://opcfoundation.org/UA/SecurityPolicy#Basic256Sha256"
    with FakeServer(variables(), policies=(secured,)) as fake:
        code, record = run(capsys, "sim", "read", "LS1", "--endpoint",
                           fake.endpoint)

    assert code == 4
    assert "tick None" in record["error"]


def test_a_simulator_that_lets_no_anonymous_user_in_says_so(capsys):
    with FakeServer(variables(), anonymous=False) as fake:
        code, record = run(capsys, "sim", "read", "LS1", "--endpoint",
                           fake.endpoint)

    assert code == 4
    assert "anonymous" in record["error"]


def test_nothing_listening_is_no_simulator_and_says_how_to_start_one(
        capsys):
    with FakeServer(variables()) as fake:
        endpoint = fake.endpoint
    code, record = run(capsys, "sim", "read", "LS1", "--endpoint", endpoint)

    assert code == 4
    assert "Use OPC UA Server of the Simulator" in record["error"]


# Trace.

def test_trace_writes_a_header_and_a_row_a_sample(capsys, server, tmp_path):
    out = tmp_path / "t.tsv"
    code, record = run(capsys, "sim", "trace", "LS1", "AI1", "--period",
                       "0.01", "--duration", "0.2", "--out", str(out),
                       "--endpoint", server.endpoint)

    assert code == 0 and record["ok"]
    lines = out.read_text(encoding="utf-8").splitlines()
    assert lines[0].startswith("# smcint sim trace, period 0.01 s")
    assert lines[1] == "time_s\tLS1\tAI1"
    assert lines[2] == "0.000\tFALSE\t0"
    assert len(lines) - 2 == record["data"]["rows"] \
        == record["data"]["samples"]
    assert record["data"]["names"] == ["LS1", "AI1"]


def test_trace_takes_its_names_from_a_file(capsys, server, tmp_path):
    names = tmp_path / "names.txt"
    names.write_text("# inputs\nLS1\n\nAI1  # the resistor\n",
                     encoding="utf-8")
    code, record = run(capsys, "sim", "trace", "--names", str(names),
                       "--period", "0.05", "--duration", "0.05", "--out",
                       str(tmp_path / "t.tsv"), "--endpoint",
                       server.endpoint)

    assert code == 0 and record["data"]["names"] == ["LS1", "AI1"]


def test_a_trace_that_cannot_start_leaves_no_file(capsys, server, tmp_path):
    out = tmp_path / "t.tsv"
    code, record = run(capsys, "sim", "trace", "LS1", "NoSuch", "--period",
                       "0.1", "--duration", "1", "--out", str(out),
                       "--endpoint", server.endpoint)

    assert code == 1 and "NoSuch: BadNodeIdUnknown" in record["error"]
    assert not out.exists()


def test_an_existing_trace_file_is_overwritten_only_with_yes(
        capsys, server, tmp_path):
    out = tmp_path / "t.tsv"
    out.write_text("keep", encoding="utf-8")
    code, record = run(capsys, "sim", "trace", "LS1", "--period", "0.1",
                       "--duration", "0.1", "--out", str(out),
                       "--endpoint", server.endpoint)

    assert code == 1 and record["needs_input"]["arg"] == "yes"
    assert out.read_text(encoding="utf-8") == "keep"


class _Clock:
    """Time that moves only when the trace reads or sleeps."""

    def __init__(self, read_takes):
        self.now = 0.0
        self.read_takes = read_takes

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


class _Session:
    def __init__(self, clock, values_by_read):
        self.clock = clock
        self.values = iter(values_by_read)

    def read(self, names):
        self.clock.now += self.clock.read_takes
        value = next(self.values, None)
        if value is None:
            return [wire.DataValue(None, 0x80340000, None) for _ in names]
        return [wire.DataValue(Variant(wire.INT16, value), 0, None)
                for _name in names]


def _traced(read_takes, values_by_read, duration, changes_only=False):
    clock = _Clock(read_takes)
    out = io.StringIO()
    out.close = lambda: None
    # The first read is the one that looks at every name before the file
    # is opened.
    reads = values_by_read[:1] + values_by_read
    counts = trace.trace(_Session(clock, reads), ["X"], 0.1,
                         duration, lambda: out, changes_only, clock=clock,
                         sleep=clock.sleep)
    return counts, out.getvalue().splitlines()[2:]


def test_a_period_passed_while_a_read_was_out_is_counted_not_invented():
    counts, rows = _traced(0.25, [0, 1, 2, 3, 4, 5], duration=1.0)

    assert [row.split("\t")[0] for row in rows] == \
        ["0.000", "0.300", "0.600", "0.900"]
    assert counts["samples"] == 4 and counts["missed"] == 8


def test_with_changes_only_a_row_is_written_when_a_value_differs():
    counts, rows = _traced(0.0, [0, 0, 1, 1, 1, 2, 2, 0, 0, 0],
                           duration=1.0, changes_only=True)

    assert [row.split("\t")[1] for row in rows] == ["0", "1", "2", "0"]
    assert counts["samples"] == 10 and counts["rows"] == 4


def test_the_period_is_kept_from_the_first_sample_not_from_each_read():
    counts, rows = _traced(0.03, list(range(20)), duration=0.5)

    assert [row.split("\t")[0] for row in rows] == \
        ["0.000", "0.100", "0.200", "0.300", "0.400"]
    assert counts["missed"] == 0


def test_a_variable_that_stops_answering_is_shown_by_its_status():
    _counts, rows = _traced(0.0, [0, 1, None, 2], duration=0.4)

    assert [row.split("\t")[1] for row in rows] == \
        ["0", "1", "BadNodeIdUnknown", "2"]
