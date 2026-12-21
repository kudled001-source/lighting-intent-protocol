"""Tests for real gateway transports and router integration (spec §7).

Run: python -m unittest discover -s sdk/python/tests -v
"""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lip import DeviceCommand, LIPEngine  # noqa: E402
from lip.adapters import (  # noqa: E402
    AdapterRegistry,
    AdapterRouter,
    CallbackTransport,
    HTTPTransport,
    SerialTransport,
    UDPTransport,
    build_transport,
)
from lip.errors import TransportError  # noqa: E402


def command(protocol: str = "dali-2", frame: list[int] | None = None) -> DeviceCommand:
    return DeviceCommand(
        protocol=protocol,
        address="A:12",
        opcode="DAPC",
        raw={"frame": [24, 100] if frame is None else frame},
    )


class FakeSerialPort:
    def __init__(self, reply: bytes = b"", fail: bool = False) -> None:
        self.writes: list[bytes] = []
        self.reply = reply
        self.fail = fail
        self.closed = False

    def write(self, data: bytes) -> int:
        if self.fail:
            raise OSError("port disconnected")
        self.writes.append(data)
        return len(data)

    def read(self, length: int) -> bytes:
        return self.reply[:length]

    def close(self) -> None:
        self.closed = True


class FakeSocket:
    def __init__(self, reply: bytes | None = None) -> None:
        self.sent: list[tuple[bytes, tuple[str, int]]] = []
        self.timeout: float | None = None
        self.reply = reply
        self.closed = False

    def settimeout(self, value: float) -> None:
        self.timeout = value

    def sendto(self, data: bytes, addr: tuple[str, int]) -> None:
        self.sent.append((data, addr))

    def recvfrom(self, size: int) -> tuple[bytes, tuple[str, int]]:
        return (self.reply or b"OK")[:size], ("127.0.0.1", 9)

    def close(self) -> None:
        self.closed = True


class FakeResponse:
    def __init__(self, body: bytes, status: int = 200) -> None:
        self.body = body
        self.status = status

    def read(self) -> bytes:
        return self.body

    def getcode(self) -> int:
        return self.status

    def __enter__(self):
        return self

    def __exit__(self, *args) -> None:
        return None


class FakeOpener:
    def __init__(self, body: bytes = b'{"ok":true}', status: int = 200) -> None:
        self.body = body
        self.status = status
        self.requests: list = []

    def open(self, request, timeout=None):
        self.requests.append(request)
        return FakeResponse(self.body, self.status)


class TestSerialTransport(unittest.TestCase):
    def test_writes_raw_frame_and_connect_lifecycle(self):
        port = FakeSerialPort()
        transport = SerialTransport("COM3", port_factory=lambda **kw: port)
        self.assertFalse(transport.connected)
        result = transport.send(command())
        self.assertTrue(result["sent"])
        self.assertEqual(result["frame_hex"], "1864")
        self.assertEqual(port.writes, [bytes([24, 100])])
        self.assertTrue(transport.connected)
        transport.close()
        self.assertTrue(port.closed)
        self.assertFalse(transport.connected)

    def test_hex_encoding_and_terminator(self):
        port = FakeSerialPort()
        transport = SerialTransport(
            "COM3", port_factory=lambda **kw: port,
            encoding="hex", terminator=b"\r",
        )
        transport.send(command(frame=[0, 255]))
        self.assertEqual(port.writes, [b"00FF\r"])

    def test_reply_is_returned_as_hex(self):
        port = FakeSerialPort(reply=b"ACK")
        transport = SerialTransport(
            "COM3", port_factory=lambda **kw: port,
            expect_reply=True, reply_length=3,
        )
        result = transport.send(command())
        self.assertEqual(result["reply"], "41434B")

    def test_write_failure_becomes_transport_error(self):
        transport = SerialTransport("COM3", port_factory=lambda **kw: FakeSerialPort(fail=True))
        with self.assertRaises(TransportError) as ctx:
            transport.send(command())
        self.assertEqual(ctx.exception.code, "transport_error")
        self.assertIn("COM3", ctx.exception.message)

    def test_missing_frame_rejected(self):
        transport = SerialTransport("COM3", port_factory=lambda **kw: FakeSerialPort())
        with self.assertRaises(TransportError):
            transport.send(DeviceCommand(protocol="dali-2", address="A:1", opcode="DAPC"))

    def test_invalid_frame_bytes_rejected(self):
        transport = SerialTransport("COM3", port_factory=lambda **kw: FakeSerialPort())
        with self.assertRaises(TransportError):
            transport.send(command(frame=[24, 300]))


class TestUDPTransport(unittest.TestCase):
    def test_sends_datagram_to_endpoint(self):
        sock = FakeSocket()
        transport = UDPTransport("192.168.1.50", 5568, socket_factory=lambda *a: sock)
        result = transport.send(command(protocol="dmx", frame=[9, 200]))
        self.assertEqual(sock.sent, [(bytes([9, 200]), ("192.168.1.50", 5568))])
        self.assertEqual(sock.timeout, 1.0)
        self.assertEqual(result["transport"], "udp")
        self.assertEqual(result["frame_hex"], "09C8")

    def test_reply_and_close(self):
        sock = FakeSocket(reply=b"OK")
        transport = UDPTransport(
            "127.0.0.1", 5000, socket_factory=lambda *a: sock,
            expect_reply=True, reply_size=8,
        )
        result = transport.send(command())
        self.assertEqual(result["reply"], "4F4B")
        transport.close()
        self.assertTrue(sock.closed)

    def test_send_failure_becomes_transport_error(self):
        class BrokenSocket(FakeSocket):
            def sendto(self, data, addr):
                raise OSError("network unreachable")

        transport = UDPTransport("10.0.0.1", 9, socket_factory=lambda *a: BrokenSocket())
        with self.assertRaises(TransportError) as ctx:
            transport.send(command())
        self.assertIn("network unreachable", ctx.exception.message)


class TestHTTPTransport(unittest.TestCase):
    def test_posts_command_json_and_parses_response(self):
        opener = FakeOpener()
        transport = HTTPTransport("http://gateway/api/cmd", opener_factory=lambda: opener)
        result = transport.send(command())
        self.assertTrue(result["sent"])
        self.assertEqual(result["status"], 200)
        self.assertEqual(result["response"], {"ok": True})
        request = opener.requests[0]
        self.assertEqual(request.method, "POST")
        body = json.loads(request.data.decode("utf-8"))
        self.assertEqual(body["opcode"], "DAPC")
        self.assertEqual(body["raw"]["frame"], [24, 100])

    def test_custom_headers_and_timeout(self):
        opener = FakeOpener()
        transport = HTTPTransport(
            "http://gateway/cmd", headers={"Authorization": "Bearer t"},
            timeout=0.5, opener_factory=lambda: opener,
        )
        transport.send(command())
        request = opener.requests[0]
        self.assertEqual(request.headers["Authorization"], "Bearer t")

    def test_non_json_response_is_text(self):
        transport = HTTPTransport(
            "http://gateway/cmd", opener_factory=lambda: FakeOpener(body=b"accepted")
        )
        result = transport.send(command())
        self.assertEqual(result["response"], "accepted")


class TestBuildTransport(unittest.TestCase):
    def test_build_known_kinds(self):
        self.assertIsInstance(build_transport({"kind": "serial", "port": "COM1"}), SerialTransport)
        self.assertIsInstance(
            build_transport({"kind": "udp", "host": "127.0.0.1", "port": 1}), UDPTransport
        )
        self.assertIsInstance(build_transport({"kind": "http", "url": "http://x"}), HTTPTransport)
        self.assertEqual(build_transport({"kind": "logging"}).name, "logging")

    def test_transport_instance_passthrough(self):
        transport = CallbackTransport(lambda c: {})
        self.assertIs(build_transport(transport), transport)

    def test_unknown_kind_and_missing_fields(self):
        with self.assertRaises(TransportError):
            build_transport({"kind": "mqtt"})
        with self.assertRaises(TransportError):
            build_transport({"kind": "serial"})  # missing port
        with self.assertRaises(TransportError):
            build_transport("not-a-spec")


class TestRouterIntegration(unittest.TestCase):
    CAP = {
        "lip": "1.0",
        "id": "urn:lip:test:gateway:dali",
        "tenant": "t1",
        "type": "luminaire",
        "location": {"building": "H", "floor": 1, "room": "r", "zone": "z"},
        "capabilities": [
            {"intent": "illuminance", "range_lx": [100, 750], "spectrum": {"cct_k": [2700, 6500]}}
        ],
        "constraints": {"photobiological_risk_group": "RG0", "max_power_w": 65},
        "bridge": {"protocol": "dali-2", "address": "A:12"},
    }
    INTENT = {
        "lip": "1.0",
        "intent_id": "i-gw",
        "tenant": "t1",
        "tier": 3,
        "intent": "illuminance",
        "target": {"scope": "zone"},
        "value": {"target_lx": 400},
        "source": "agent",
    }

    def _engine(self):
        engine = LIPEngine()
        engine.register_capability(dict(self.CAP))
        return engine

    def test_transport_specs_reach_real_gateway(self):
        sent = []
        transport = CallbackTransport(lambda c: (sent.append(c), {"ok": True})[1])
        engine = self._engine()
        router = engine.use_router({"dali-2": transport})
        plan = engine.apply_intent(dict(self.INTENT))
        self.assertEqual(plan.status, "applied")
        self.assertEqual(len(sent), 1)
        self.assertEqual(sent[0]["protocol"], "dali-2")
        self.assertEqual(sent[0]["raw"]["frame"][0], 24)
        self.assertIn("dali-2", router._gateway_adapters)

    def test_set_transport_replaces_adapter(self):
        transport = CallbackTransport(lambda c: {})
        engine = self._engine()
        router = engine.use_router()
        self.assertNotIn("dali-2", router._gateway_adapters)
        router.set_transport("dali-2", transport)
        engine.apply_intent(dict(self.INTENT))
        self.assertIn("dali-2", router._gateway_adapters)
        self.assertIs(router._gateway_adapters["dali-2"].transport, transport)

    def test_transport_failure_is_conflict_not_crash(self):
        def failing(_command):
            raise TransportError("gateway offline", details={"port": "COM9"})

        engine = self._engine()
        engine.use_router({"dali-2": CallbackTransport(failing)})
        plan = engine.apply_intent(dict(self.INTENT))
        self.assertEqual(plan.status, "conflict")
        self.assertEqual(len(plan.actions), 0)
        self.assertTrue(any("gateway offline" in c for c in plan.conflicts))

    def test_unknown_protocol_still_falls_back(self):
        engine = self._engine()
        router = engine.use_router()
        capability = dict(self.CAP)
        capability["bridge"] = {"protocol": "unknown-bus", "address": "x"}
        engine.register_capability(capability)
        engine.apply_intent(dict(self.INTENT))
        self.assertIn("unknown-bus", router.unknown_protocols)


if __name__ == "__main__":
    unittest.main()
