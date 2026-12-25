"""A conversation with the simulator's OPC UA server, over one TCP
connection (OPC 10000-6, 7.1; OPC 10000-4, 5).

    with Session.open("opc.tcp://127.0.0.1:4840", timeout=10) as session:
        session.read(["LS1"])
        session.write([("LS1", Variant(BOOLEAN, True))])

One secure channel with the policy None, one session with an anonymous
user (SPEC D21), one request at a time. Before the session is made the
server's own description is read, and a server that is not the
simulator's is refused there (D22): a real controller has an OPC UA
server too, and a tunnel makes it look as near as the simulator.
"""
import ipaddress
import socket
import time
from datetime import datetime, timezone
from urllib.parse import urlsplit

from smcint.sim import wire
from smcint.sim.wire import NodeId, Reader, Writer

DEFAULT_ENDPOINT = "opc.tcp://127.0.0.1:4840"

# What the simulator's server says it is, in every description it gives
# (SPEC 9.1 F96), and the namespace its variables are in.
SIMULATOR_PRODUCT = "urn:OMRON:NxSimulatorOpcUaServer"
VARIABLES_NAMESPACE = \
    "urn:OMRON:NxOpcUaSimulatorServer:FactoryAutomationSimulation"

POLICY_NONE = "http://opcfoundation.org/UA/SecurityPolicy#None"
TRANSPORT = "http://opcfoundation.org/UA-Profile/Transport/uatcp-uasc-uabinary"
ANONYMOUS = 0
MODE_NONE = 1

# Encoding ids of the services (OPC 10000-6, A.3).
GET_ENDPOINTS = (428, 431)
CREATE_SESSION = (461, 464)
ACTIVATE_SESSION = (467, 470)
CLOSE_SESSION = (473, 476)
READ = (631, 634)
WRITE = (673, 676)
OPEN_CHANNEL = (446, 449)
CLOSE_CHANNEL = 452
SERVICE_FAULT = 397
ANONYMOUS_TOKEN = 321
NAMESPACE_ARRAY = 2255
VALUE = 13

BUFFER = 65536
CHANNEL_LIFETIME_MS = 3600000
SESSION_TIMEOUT_MS = 3600000.0
# A channel's token is renewed once this much of its lifetime has gone
# (OPC 10000-4, 5.5.2: the client renews before it expires).
RENEW_AT = 0.75

STATUS_NAMES = {
    0x80010000: "BadUnexpectedError", 0x80020000: "BadInternalError",
    0x80050000: "BadCommunicationError", 0x80060000: "BadEncodingError",
    0x80070000: "BadDecodingError", 0x800A0000: "BadTimeout",
    0x800B0000: "BadServiceUnsupported", 0x800C0000: "BadShutdown",
    0x800E0000: "BadServerHalted", 0x800F0000: "BadNothingToDo",
    0x80100000: "BadTooManyOperations", 0x80110000: "BadDataTypeIdUnknown",
    0x801F0000: "BadUserAccessDenied", 0x80200000: "BadIdentityTokenInvalid",
    0x80210000: "BadIdentityTokenRejected",
    0x80220000: "BadSecureChannelIdInvalid",
    0x80250000: "BadSessionIdInvalid", 0x80260000: "BadSessionClosed",
    0x80270000: "BadSessionNotActivated", 0x80310000: "BadNoCommunication",
    0x80320000: "BadWaitingForInitialData", 0x80330000: "BadNodeIdInvalid",
    0x80340000: "BadNodeIdUnknown", 0x80350000: "BadAttributeIdInvalid",
    0x80360000: "BadIndexRangeInvalid", 0x803A0000: "BadNotReadable",
    0x803B0000: "BadNotWritable", 0x803C0000: "BadOutOfRange",
    0x803D0000: "BadNotSupported", 0x80540000: "BadSecurityModeRejected",
    0x80550000: "BadSecurityPolicyRejected",
    0x80560000: "BadTooManySessions", 0x80730000: "BadWriteNotSupported",
    0x80740000: "BadTypeMismatch", 0x807F0000: "BadTcpSecureChannelUnknown",
    0x80800000: "BadTcpMessageTooLarge", 0x80820000: "BadTcpInternalError",
    0x80830000: "BadTcpEndpointUrlInvalid", 0x80850000: "BadRequestTimeout",
    0x80860000: "BadSecureChannelClosed", 0x808A0000: "BadNotConnected",
    0x808D0000: "BadOutOfService", 0x80AB0000: "BadInvalidArgument",
    0x80B80000: "BadRequestTooLarge", 0x80B90000: "BadResponseTooLarge",
    0x40920000: "UncertainInitialValue",
}


def status_name(code):
    """A status code as the specification names it, or in hex."""
    if code == 0:
        return "Good"
    return STATUS_NAMES.get(code, "0x%08X" % code)


def is_good(code):
    return code >> 30 == 0


class SimError(Exception):
    """The conversation cannot go on, and the message says why."""


class Unreachable(SimError):
    """No simulator's server answers there, or it does not offer what
    smcint needs of it (SPEC 4.2: exit 4)."""


class NotSimulator(SimError):
    """Something answers there, and it is not the simulator's server."""


class TimedOut(SimError):
    pass


def endpoint_address(endpoint):
    """The host and port of an endpoint URL, refused unless it is
    `opc.tcp` on this machine (SPEC D22)."""
    parts = urlsplit(endpoint)
    if parts.scheme != "opc.tcp" or not parts.hostname:
        raise NotSimulator("%r is not an endpoint of the form "
                           "opc.tcp://HOST:PORT" % endpoint)
    host = parts.hostname
    if host != "localhost":
        try:
            loopback = ipaddress.ip_address(host).is_loopback
        except ValueError:
            loopback = False
        if not loopback:
            raise NotSimulator(
                "%s is not this machine: smcint talks only to the simulator, "
                "and the simulator's server listens on this machine alone"
                % host)
    try:
        port = parts.port or 4840
    except ValueError as exc:
        raise NotSimulator("%r has no port that is a number" % endpoint) \
            from exc
    return host, port


class Channel:
    """One TCP connection with one secure channel of the policy None."""

    def __init__(self, endpoint, timeout):
        self.endpoint = endpoint
        self.timeout = timeout
        host, port = endpoint_address(endpoint)
        try:
            self.sock = socket.create_connection((host, port), timeout)
        except socket.timeout as exc:
            raise TimedOut("no answer from %s in %g s" % (endpoint, timeout)) \
                from exc
        except OSError as exc:
            raise Unreachable(
                "nothing answers at %s (%s). Is a simulation running, and "
                "its OPC UA server started? In the IDE: Simulation > Run, "
                "then Simulation > Use OPC UA Server of the Simulator"
                % (endpoint, exc.strerror or exc)) from exc
        self.sock.settimeout(timeout)
        self.channel_id = 0
        self.token_id = 0
        self.sequence = 0
        self.request_id = 0
        self.send_limit = BUFFER
        self.renew_after = None
        try:
            self._hello()
            self._open(renew=False)
        except BaseException:
            self.sock.close()
            raise

    def close(self):
        try:
            if self.token_id:
                body = Writer()
                body.nodeid(NodeId(0, CLOSE_CHANNEL))
                _request_header(body, wire.NULL_NODEID, 0)
                self._send(b"CLO", body.bytes())
        except (OSError, SimError):
            pass
        self.sock.close()

    def _hello(self):
        body = Writer()
        for value in (0, BUFFER, BUFFER, 0, 0):
            body.uint32(value)
        body.string(self.endpoint)
        self._raw(b"HELF", body.bytes())
        kind, _final, reader = self._receive_chunk()
        if kind != b"ACK":
            raise SimError("the server answered Hello with %r" % kind)
        reader.uint32()
        receive = reader.uint32()
        self.send_limit = min(BUFFER, receive) if receive else BUFFER

    def _open(self, renew):
        body = Writer()
        body.nodeid(NodeId(0, OPEN_CHANNEL[0]))
        _request_header(body, wire.NULL_NODEID, self._next_request())
        body.uint32(0)
        body.uint32(1 if renew else 0)
        body.uint32(MODE_NONE)
        body.bytestring(b"")
        body.uint32(CHANNEL_LIFETIME_MS)
        head = Writer()
        head.uint32(self.channel_id)
        head.string(POLICY_NONE)
        head.bytestring(None)
        head.bytestring(None)
        self._chunked(b"OPN", head.bytes(), body.bytes())
        reader = self._response(OPEN_CHANNEL[1], b"OPN")
        reader.uint32()
        self.channel_id = reader.uint32()
        self.token_id = reader.uint32()
        reader.datetime()
        lifetime = reader.uint32() or CHANNEL_LIFETIME_MS
        self.renew_after = time.monotonic() + lifetime / 1000 * RENEW_AT

    def call(self, service, auth, write_body):
        """Send one request of `service` and read its response; the reader
        is left after the response header."""
        if time.monotonic() > self.renew_after:
            self._open(renew=True)
        body = Writer()
        body.nodeid(NodeId(0, service[0]))
        _request_header(body, auth, self._next_request(),
                        int(self.timeout * 1000))
        write_body(body)
        head = Writer()
        head.uint32(self.channel_id)
        head.uint32(self.token_id)
        self._chunked(b"MSG", head.bytes(), body.bytes())
        return self._response(service[1], b"MSG")

    def _next_request(self):
        self.request_id += 1
        return self.request_id

    def _chunked(self, kind, security, body):
        """Send a message in as many chunks as the server's buffer
        needs."""
        room = self.send_limit - 8 - len(security) - 8
        pieces = [body[at:at + room] for at in range(0, len(body), room)] \
            or [b""]
        for index, piece in enumerate(pieces):
            self.sequence += 1
            final = b"F" if index == len(pieces) - 1 else b"C"
            sequence = Writer()
            sequence.uint32(self.sequence)
            sequence.uint32(self.request_id)
            self._raw(kind + final, security + sequence.bytes() + piece)

    def _send(self, kind, body):
        head = Writer()
        head.uint32(self.channel_id)
        head.uint32(self.token_id)
        self._chunked(kind, head.bytes(), body)

    def _raw(self, kind_and_chunk, body):
        frame = kind_and_chunk + (8 + len(body)).to_bytes(4, "little") + body
        try:
            self.sock.sendall(frame)
        except socket.timeout as exc:
            raise TimedOut("%s took longer than %g s to take a request"
                           % (self.endpoint, self.timeout)) from exc
        except OSError as exc:
            raise SimError("the connection to %s broke: %s"
                           % (self.endpoint, exc)) from exc

    def _receive_chunk(self):
        head = self._exactly(8)
        kind, chunk = head[:3], head[3:4]
        size = int.from_bytes(head[4:8], "little")
        if size < 8:
            raise SimError("a chunk of %d bytes from %s" % (size,
                                                             self.endpoint))
        reader = Reader(self._exactly(size - 8))
        if kind == b"ERR":
            code = reader.uint32()
            reason = reader.string()
            raise SimError("the server ended the connection: %s%s"
                           % (status_name(code),
                              " (%s)" % reason if reason else ""))
        if chunk == b"A":
            _aborted(reader)
        return kind, chunk == b"F", reader

    def _response(self, expected, kind):
        """The body of the response to the last request, its chunks put
        together, read past the response header."""
        parts = []
        while True:
            got, final, reader = self._receive_chunk()
            if got != kind:
                raise SimError("expected %r from the server, got %r"
                               % (kind, got))
            reader.uint32()
            if kind == b"OPN":
                reader.string()
                reader.bytestring()
                reader.bytestring()
            else:
                reader.uint32()
            reader.uint32()
            request = reader.uint32()
            if request != self.request_id:
                continue
            parts.append(reader.take(reader.left()))
            if final:
                break
        reader = Reader(b"".join(parts))
        encoding = reader.nodeid()
        result = _response_header(reader)
        if encoding.id == SERVICE_FAULT or not is_good(result):
            raise SimError("the server refused the request: %s"
                           % status_name(result))
        if encoding.id != expected:
            raise SimError("the server answered with message %s, not %d"
                           % (encoding, expected))
        return reader

    def _exactly(self, count):
        data = bytearray()
        while len(data) < count:
            try:
                part = self.sock.recv(count - len(data))
            except socket.timeout as exc:
                raise TimedOut("no answer from %s in %g s"
                               % (self.endpoint, self.timeout)) from exc
            except OSError as exc:
                raise SimError("the connection to %s broke: %s"
                               % (self.endpoint, exc)) from exc
            if not part:
                raise SimError("%s closed the connection" % self.endpoint)
            data += part
        return bytes(data)


def _aborted(reader):
    code = reader.uint32()
    reason = reader.string()
    raise SimError("the server abandoned its answer: %s%s"
                   % (status_name(code), " (%s)" % reason if reason else ""))


def _request_header(body, auth, handle, timeout_ms=0):
    body.nodeid(auth)
    body.datetime(datetime.now(timezone.utc))
    body.uint32(handle)
    body.uint32(0)
    body.string(None)
    body.uint32(timeout_ms)
    body.extensionobject()


def _response_header(reader):
    reader.datetime()
    reader.uint32()
    result = reader.uint32()
    reader.diagnosticinfo()
    reader.array(reader.string)
    reader.extensionobject()
    return result


def _application(reader):
    """An ApplicationDescription: its application and product URIs."""
    application = reader.string()
    product = reader.string()
    reader.localizedtext()
    reader.uint32()
    reader.string()
    reader.string()
    reader.array(reader.string)
    return application, product


def _endpoint(reader):
    """An EndpointDescription, as what smcint looks at in it."""
    url = reader.string()
    application, product = _application(reader)
    reader.bytestring()
    mode = reader.uint32()
    policy = reader.string()
    tokens = reader.array(lambda: _token_policy(reader)) or []
    reader.string()
    reader.byte()
    return {"url": url, "application": application, "product": product,
            "mode": mode, "policy": policy, "tokens": tokens}


def _token_policy(reader):
    policy_id = reader.string()
    kind = reader.uint32()
    reader.string()
    reader.string()
    reader.string()
    return policy_id, kind


class Session:
    """A session on the simulator's server, and the namespace its
    variables are in."""

    def __init__(self, channel):
        self.channel = channel
        self.auth = wire.NULL_NODEID
        self.ns = None

    @classmethod
    def open(cls, endpoint, timeout):
        channel = Channel(endpoint, timeout)
        session = cls(channel)
        try:
            token = session._simulator_token()
            session._create()
            session._activate(token)
            session.ns = session._namespace()
        except BaseException:
            channel.close()
            raise
        return session

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        self.close()

    def close(self):
        try:
            if self.auth != wire.NULL_NODEID:
                self.channel.call(CLOSE_SESSION, self.auth,
                                  lambda body: body.boolean(True))
        except SimError:
            pass
        self.channel.close()

    def _simulator_token(self):
        """The policy id of the anonymous token of the server's endpoint
        of the policy None, once the server has said it is the
        simulator's."""

        def ask(body):
            body.string(self.channel.endpoint)
            body.array(None, body.string)
            body.array(None, body.string)

        reader = self.channel.call(GET_ENDPOINTS, self.auth, ask)
        endpoints = reader.array(lambda: _endpoint(reader)) or []
        products = sorted({each["product"] for each in endpoints})
        if not endpoints or products != [SIMULATOR_PRODUCT]:
            raise NotSimulator(
                "%s is not the simulator of Sysmac Studio: its server says "
                "it is %s, and smcint talks only to %s"
                % (self.channel.endpoint, ", ".join(map(str, products))
                   or "nothing", SIMULATOR_PRODUCT))
        for each in endpoints:
            if each["policy"] != POLICY_NONE:
                continue
            for policy_id, kind in each["tokens"]:
                if kind == ANONYMOUS:
                    return policy_id
        raise Unreachable(
            "the simulator's server does not let an anonymous user in "
            "without security: in its window, Security > Security "
            "Settings, allow anonymous login and tick None, then send "
            "the settings to the simulator")

    def _create(self):
        def ask(body):
            body.string("urn:smcint")
            body.string("urn:smcint")
            body.localizedtext("smcint")
            body.uint32(1)
            body.string(None)
            body.string(None)
            body.array(None, body.string)
            body.string(None)
            body.string(self.channel.endpoint)
            body.string("smcint")
            body.bytestring(None)
            body.bytestring(None)
            body.double(SESSION_TIMEOUT_MS)
            body.uint32(0)

        reader = self.channel.call(CREATE_SESSION, self.auth, ask)
        reader.nodeid()
        self.auth = reader.nodeid()

    def _activate(self, policy_id):
        token = Writer()
        token.string(policy_id)

        def ask(body):
            body.string(None)
            body.bytestring(None)
            body.array([], None)
            body.array(None, body.string)
            body.extensionobject(NodeId(0, ANONYMOUS_TOKEN), token.bytes())
            body.string(None)
            body.bytestring(None)

        reader = self.channel.call(ACTIVATE_SESSION, self.auth, ask)
        reader.bytestring()
        results = reader.array(reader.uint32) or []
        bad = [code for code in results if not is_good(code)]
        if bad:
            raise Unreachable("the simulator's server let no anonymous "
                              "user in: %s" % status_name(bad[0]))

    def _namespace(self):
        found = self._read([NodeId(0, NAMESPACE_ARRAY)])[0]
        uris = found.variant.value if found.variant else []
        if VARIABLES_NAMESPACE not in uris:
            raise NotSimulator("the server lists no namespace %s"
                               % VARIABLES_NAMESPACE)
        return uris.index(VARIABLES_NAMESPACE)

    def node(self, name):
        """The node of a variable, by the name the server gives it
        (SPEC 6.7)."""
        return NodeId(self.ns, name)

    def read(self, names):
        """A DataValue for each name, in order."""
        return self._read([self.node(name) for name in names])

    def _read(self, nodes):
        def ask(body):
            body.double(0)
            body.uint32(0)
            body.array(nodes, lambda node: _read_value_id(body, node))

        reader = self.channel.call(READ, self.auth, ask)
        results = reader.array(reader.datavalue) or []
        if len(results) != len(nodes):
            raise SimError("asked for %d values and got %d"
                           % (len(nodes), len(results)))
        return results

    def write(self, pairs):
        """Write each (name, variant); a status code for each."""

        def one(body, pair):
            body.nodeid(self.node(pair[0]))
            body.uint32(VALUE)
            body.string(None)
            body.datavalue(pair[1])

        def ask(body):
            body.array(pairs, lambda pair: one(body, pair))

        reader = self.channel.call(WRITE, self.auth, ask)
        results = reader.array(reader.uint32) or []
        if len(results) != len(pairs):
            raise SimError("wrote %d values and got %d answers"
                           % (len(pairs), len(results)))
        return results


def _read_value_id(body, node):
    body.nodeid(node)
    body.uint32(VALUE)
    body.string(None)
    body.qualifiedname(0, None)
