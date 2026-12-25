"""A stand-in for the simulator's OPC UA server, on a real socket of this
machine, for the tests of `smcint sim` that need no simulator.

    with FakeServer({"LS1": Variant(BOOLEAN, False)}) as server:
        main(["sim", "read", "LS1", "--endpoint", server.endpoint])

It speaks the binary protocol as far as client.py does: Hello, a secure
channel of the policy None, GetEndpoints, a session, Read, Write and the
closing of both. What it says of itself, which policies and users it
offers, how large a chunk it sends and which names it refuses to write
are the test's to set, so that each refusal of the client can be met.
What the real server answered is in SPEC 9.1 F95 to F98, and the IDE tier
asks the real one (tests/test_sim_live.py).
"""
import socket
import threading

from smcint.sim import client, wire
from smcint.sim.wire import NodeId, Reader, Writer

NS = 2
NAMESPACES = ["http://opcfoundation.org/UA/",
              "urn:127.0.0.1:Omron:NxSimulatorOpcUaServer",
              client.VARIABLES_NAMESPACE]
BAD_NODE = 0x80340000
NOT_WRITABLE = 0x803B0000
NO_VALUE = 0x80350000


class FakeServer:
    """One listening socket and a thread that serves each connection in
    turn. `variables` is a dict of name to Variant, changed by writes."""

    def __init__(self, variables, product=client.SIMULATOR_PRODUCT,
                 policies=(client.POLICY_NONE,), anonymous=True,
                 read_only=(), objects=(), chunk=65536, lifetime_ms=3600000):
        self.variables = dict(variables)
        self.product = product
        self.policies = policies
        self.anonymous = anonymous
        self.read_only = set(read_only)
        self.objects = set(objects)
        self.chunk = chunk
        self.lifetime_ms = lifetime_ms
        self.requests = []
        self.renewals = 0
        self.sock = socket.socket()
        self.sock.bind(("127.0.0.1", 0))
        self.sock.listen()
        self.sock.settimeout(0.05)
        self.stopping = threading.Event()
        self.endpoint = "opc.tcp://127.0.0.1:%d" % self.sock.getsockname()[1]
        self.thread = threading.Thread(target=self._serve, daemon=True)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *_exc):
        self.stopping.set()
        self.thread.join(5)
        self.sock.close()

    def _serve(self):
        # Polled, because closing a socket does not wake a thread blocked
        # in accept on every system.
        while not self.stopping.is_set():
            try:
                conn, _ = self.sock.accept()
            except socket.timeout:
                continue
            except OSError:
                return
            conn.settimeout(5)
            with conn:
                try:
                    _Connection(self, conn).run()
                except (OSError, wire.DecodeError):
                    pass


class _Connection:
    def __init__(self, server, conn):
        self.server = server
        self.conn = conn
        self.sequence = 0
        self.session = NodeId(1, "session-token")

    def run(self):
        while True:
            head = self._exactly(8)
            kind = head[:3]
            body = Reader(self._exactly(int.from_bytes(head[4:8], "little")
                                        - 8))
            if kind == b"HEL":
                self._ack()
            elif kind == b"OPN":
                self._open(body)
            elif kind == b"MSG":
                self._message(body)
            elif kind == b"CLO":
                return

    def _exactly(self, count):
        data = b""
        while len(data) < count:
            part = self.conn.recv(count - len(data))
            if not part:
                raise ConnectionError("closed")
            data += part
        return data

    def _ack(self):
        out = Writer()
        for value in (0, 65536, 65536, 0, 0):
            out.uint32(value)
        self._frame(b"ACKF", out.bytes())

    def _open(self, body):
        body.uint32()
        body.string()
        body.bytestring()
        body.bytestring()
        body.uint32()
        request = body.uint32()
        body.nodeid()
        _skip_request_header(body)
        body.uint32()
        renew = body.uint32()
        self.server.renewals += renew
        out = Writer()
        out.nodeid(NodeId(0, client.OPEN_CHANNEL[1]))
        _response_header(out)
        out.uint32(0)
        out.uint32(7)
        out.uint32(1 + self.server.renewals)
        out.datetime(None)
        out.uint32(self.server.lifetime_ms)
        out.bytestring(b"")
        head = Writer()
        head.uint32(7)
        head.string(client.POLICY_NONE)
        head.bytestring(None)
        head.bytestring(None)
        self._send(b"OPN", head.bytes(), request, out.bytes())

    def _message(self, body):
        body.uint32()
        body.uint32()
        body.uint32()
        request = body.uint32()
        service = body.nodeid().id
        _skip_request_header(body)
        self.server.requests.append(service)
        answer = {client.GET_ENDPOINTS[0]: self._endpoints,
                  client.CREATE_SESSION[0]: self._create,
                  client.ACTIVATE_SESSION[0]: self._activate,
                  client.CLOSE_SESSION[0]: self._closed,
                  client.READ[0]: self._read,
                  client.WRITE[0]: self._write}[service]
        response, out = answer(body)
        whole = Writer()
        whole.nodeid(NodeId(0, response))
        _response_header(whole)
        whole.raw(out.bytes())
        head = Writer()
        head.uint32(7)
        head.uint32(1)
        self._send(b"MSG", head.bytes(), request, whole.bytes())

    def _send(self, kind, security, request, body):
        room = self.server.chunk
        pieces = [body[at:at + room] for at in range(0, len(body), room)]
        for index, piece in enumerate(pieces):
            self.sequence += 1
            final = b"F" if index == len(pieces) - 1 else b"C"
            sequence = Writer()
            sequence.uint32(self.sequence)
            sequence.uint32(request)
            self._frame(kind + final, security + sequence.bytes() + piece)

    def _frame(self, kind, body):
        self.conn.sendall(kind + (8 + len(body)).to_bytes(4, "little")
                          + body)

    def _endpoints(self, _body):
        out = Writer()

        def endpoint(policy):
            out.string("opc.tcp://127.0.0.1:4840")
            out.string("urn:127.0.0.1:Omron:NxSimulatorOpcUaServer")
            out.string(self.server.product)
            out.localizedtext("NxSimulatorOpcUaServer@127.0.0.1")
            out.uint32(0)
            out.string(None)
            out.string(None)
            out.array(None, out.string)
            out.bytestring(None)
            out.uint32(client.MODE_NONE if policy == client.POLICY_NONE
                       else 3)
            out.string(policy)
            tokens = [("UserName-[0]-None-None", 1)]
            if self.server.anonymous:
                tokens.insert(0, ("Anonymous-[0]-None-None", 0))
            out.array(tokens, lambda token: _token(out, token))
            out.string(client.TRANSPORT)
            out.byte(0)

        out.array(list(self.server.policies), endpoint)
        return client.GET_ENDPOINTS[1], out

    def _create(self, _body):
        out = Writer()
        out.nodeid(NodeId(1, 99))
        out.nodeid(self.session)
        out.double(client.SESSION_TIMEOUT_MS)
        out.bytestring(None)
        out.bytestring(None)
        out.array([], None)
        out.array([], None)
        out.string(None)
        out.bytestring(None)
        out.uint32(0)
        return client.CREATE_SESSION[1], out

    def _activate(self, body):
        body.string()
        body.bytestring()
        body.array(lambda: (body.bytestring(), body.bytestring()))
        body.array(body.string)
        type_id, token = body.extensionobject()
        ok = (type_id.id == client.ANONYMOUS_TOKEN and self.server.anonymous
              and Reader(token).string() == "Anonymous-[0]-None-None")
        out = Writer()
        out.bytestring(None)
        out.array([0 if ok else 0x80210000], out.uint32)
        out.array(None, None)
        return client.ACTIVATE_SESSION[1], out

    def _closed(self, _body):
        return client.CLOSE_SESSION[1], Writer()

    def _read(self, body):
        body.double()
        body.uint32()
        nodes = body.array(lambda: _read_value_id(body))
        out = Writer()
        out.array(nodes, lambda node: self._value(out, node))
        out.array(None, None)
        return client.READ[1], out

    def _value(self, out, node):
        if node == NodeId(0, client.NAMESPACE_ARRAY):
            out.datavalue(wire.Variant(wire.STRING, NAMESPACES, True))
            return
        if node.ns == NS and node.id in self.server.objects:
            out.byte(0x02)
            out.uint32(NO_VALUE)
            return
        if node.ns != NS or node.id not in self.server.variables:
            out.byte(0x02)
            out.uint32(BAD_NODE)
            return
        variant = self.server.variables[node.id]
        if variant.type_id == wire.EXTENSIONOBJECT:
            out.byte(0x05)
            out.byte(wire.EXTENSIONOBJECT)
            out.extensionobject(NodeId(2, 5001), b"\x00\x01")
        else:
            out.byte(0x05)
            out.variant(variant)
        out.datetime(None)

    def _write(self, body):
        def one():
            node = body.nodeid()
            body.uint32()
            body.string()
            return node, body.datavalue()

        writes = body.array(one)
        codes = []
        for node, value in writes:
            if node.ns != NS or node.id not in self.server.variables:
                codes.append(BAD_NODE)
            elif node.id in self.server.read_only:
                codes.append(NOT_WRITABLE)
            else:
                self.server.variables[node.id] = value.variant
                codes.append(0)
        out = Writer()
        out.array(codes, out.uint32)
        out.array(None, None)
        return client.WRITE[1], out


def _skip_request_header(body):
    body.nodeid()
    body.datetime()
    body.uint32()
    body.uint32()
    body.string()
    body.uint32()
    body.extensionobject()


def _response_header(out):
    out.datetime(None)
    out.uint32(0)
    out.uint32(0)
    out.byte(0)
    out.array(None, out.string)
    out.extensionobject()


def _token(out, token):
    out.string(token[0])
    out.uint32(token[1])
    out.string(None)
    out.string(None)
    out.string(None)


def _read_value_id(body):
    node = body.nodeid()
    body.uint32()
    body.string()
    body.qualifiedname()
    return node
