"""Offline tests for the RS485 DALI gateway vendor example.

Run: python -m unittest discover -s examples/rs485-dali-gateway/tests -v
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

_EXAMPLE = Path(__file__).resolve().parents[1]
_REPO = _EXAMPLE.parents[1]
sys.path.insert(0, str(_EXAMPLE))
sys.path.insert(0, str(_REPO / "sdk" / "python"))

from demo import CAPABILITY, INTENT, RecordingTransport  # noqa: E402
from fake_gateway import FakeRS485Gateway  # noqa: E402
from lip import DeviceCommand, LIPEngine  # noqa: E402
from lip.errors import TransportError  # noqa: E402
from protocol import (  # noqa: E402
    CMD_SEND_DALI,
    ESC,
    EOF,
    SOF,
    STATUS_ACK,
    STATUS_NAK,
    ProtocolError,
    decode_reply,
    decode_request,
    encode_reply,
    encode_request,
    escape,
    unescape,
)
from transport import RS485DALIGatewayTransport  # noqa: E402


def command(frame: list[int] | None = None) -> DeviceCommand:
    return DeviceCommand(
        protocol="dali-2",
        address="A:12",
        opcode="DAPC",
        raw={"frame": [24, 100] if frame is None else frame},
    )


def make_transport(gateway: FakeRS485Gateway, **kwargs) -> RS485DALIGatewayTransport:
    return RS485DALIGatewayTransport(
        "COM3", port_factory=lambda **kw: gateway, **kwargs
    )


class TestProtocolCodec(unittest.TestCase):
    def test_plain_payload_is_not_escaped(self):
        self.assertEqual(escape(bytes([0x18, 0x9C])), bytes([0x18, 0x9C]))

    def test_special_bytes_are_escaped_and_restored(self):
        payload = bytes([SOF, EOF, ESC, 0x18])
        encoded = escape(payload)
        self.assertIn(ESC, encoded)
        self.assertEqual(unescape(encoded), payload)

    def test_encode_request_matches_documented_frame(self):
        packet = encode_request(0x00, CMD_SEND_DALI, 0x01, bytes([0x18, 0x9C]))
        self.assertEqual(packet, bytes([0xA5, 0x00, 0x10, 0x01, 0x02, 0x18, 0x9C, 0x97, 0x5A]))

    def test_decode_request_roundtrip(self):
        packet = encode_request(0x02, CMD_SEND_DALI, 0x7F, bytes([0x18, 0x9C]))
        decoded = decode_request(packet)
        self.assertEqual(decoded, {"addr": 2, "cmd": 0x10, "seq": 0x7F, "payload": bytes([0x18, 0x9C])})

    def test_decode_request_rejects_bad_checksum(self):
        packet = bytearray(encode_request(0, CMD_SEND_DALI, 1, bytes([0x18, 0x9C])))
        packet[7] ^= 0xFF
        with self.assertRaises(ProtocolError):
            decode_request(bytes(packet))

    def test_decode_request_rejects_truncated_frame(self):
        with self.assertRaises(ProtocolError):
            decode_request(bytes([SOF, 0, 0x10, 1, 2, 0x18]))

    def test_encode_request_rejects_invalid_length(self):
        with self.assertRaises(ProtocolError):
            encode_request(0, CMD_SEND_DALI, 1, b"")
        with self.assertRaises(ProtocolError):
            encode_request(0, CMD_SEND_DALI, 1, bytes(9))

    def test_decode_reply_ack_and_nak(self):
        ack = decode_reply(encode_reply(0, STATUS_ACK, 3), 0, 3)
        self.assertTrue(ack["ack"])
        nak = decode_reply(encode_reply(0, STATUS_NAK, 3), 0, 3)
        self.assertFalse(nak["ack"])
        self.assertEqual(nak["code"], STATUS_NAK)

    def test_decode_reply_rejects_wrong_address_or_sequence(self):
        reply = encode_reply(0, STATUS_ACK, 3)
        with self.assertRaises(ProtocolError):
            decode_reply(reply, 1, 3)
        with self.assertRaises(ProtocolError):
            decode_reply(reply, 0, 4)

    def test_decode_reply_rejects_bad_checksum(self):
        reply = bytearray(encode_reply(0, STATUS_ACK, 3))
        reply[4] ^= 0xFF
        with self.assertRaises(ProtocolError):
            decode_reply(bytes(reply), 0, 3)


class TestRS485Transport(unittest.TestCase):
    def test_sends_frame_and_returns_ack_details(self):
        gateway = FakeRS485Gateway()
        transport = make_transport(gateway)
        result = transport.send(command())
        self.assertTrue(result["sent"])
        self.assertEqual(result["frame_count"], 1)
        frame = result["frames"][0]
        self.assertEqual(frame["dali_frame"], [24, 100])
        self.assertEqual(frame["status"], "ACK")
        self.assertEqual(frame["attempts"], 1)
        self.assertEqual(frame["packet_hex"], "A50010010218646F5A")

    def test_sequence_increments_across_sends(self):
        gateway = FakeRS485Gateway()
        transport = make_transport(gateway)
        transport.send(command())
        transport.send(command())
        self.assertEqual([item["seq"] for item in gateway.decoded], [1, 2])

    def test_special_bytes_are_stuffed_and_recovered(self):
        gateway = FakeRS485Gateway()
        transport = make_transport(gateway)
        transport.send(command(frame=[SOF, EOF, ESC]))
        self.assertEqual(gateway.dali_frames(), [[SOF, EOF, ESC]])
        self.assertIn(ESC, gateway.writes[0])

    def test_retry_on_nak_then_ack(self):
        gateway = FakeRS485Gateway(nak_once=True)
        transport = make_transport(gateway)
        result = transport.send(command())
        self.assertEqual(result["frames"][0]["attempts"], 2)
        self.assertEqual(len(gateway.writes), 2)
        self.assertEqual(gateway.writes[0], gateway.writes[1])

    def test_timeout_after_retries_becomes_transport_error(self):
        gateway = FakeRS485Gateway(drop_reply=True)
        transport = make_transport(gateway, max_retries=1)
        with self.assertRaises(TransportError) as ctx:
            transport.send(command())
        self.assertEqual(ctx.exception.code, "transport_error")
        self.assertIn("timeout", ctx.exception.details["reason"])
        self.assertEqual(len(gateway.writes), 2)

    def test_corrupt_reply_is_retried_then_rejected(self):
        gateway = FakeRS485Gateway(corrupt_reply=True)
        transport = make_transport(gateway, max_retries=0)
        with self.assertRaises(TransportError):
            transport.send(command())

    def test_disconnect_becomes_transport_error(self):
        gateway = FakeRS485Gateway(disconnect=True)
        transport = make_transport(gateway)
        with self.assertRaises(TransportError) as ctx:
            transport.send(command())
        self.assertEqual(ctx.exception.details["port"], "COM3")

    def test_missing_frame_rejected(self):
        transport = make_transport(FakeRS485Gateway())
        with self.assertRaises(TransportError):
            transport.send(DeviceCommand(protocol="dali-2", address="A:1", opcode="DAPC"))

    def test_close_lifecycle(self):
        gateway = FakeRS485Gateway()
        transport = make_transport(gateway)
        transport.send(command())
        transport.close()
        self.assertTrue(gateway.closed)
        self.assertFalse(transport.connected)


class TestEngineIntegration(unittest.TestCase):
    def _plan(self, gateway: FakeRS485Gateway):
        transport = RecordingTransport(
            "COM3", port_factory=lambda **kw: gateway
        )
        engine = LIPEngine()
        engine.register_capability(dict(CAPABILITY))
        router = engine.use_router()
        router.set_transport("dali-2", transport)
        return engine.apply_intent(dict(INTENT)), transport

    def test_intent_reaches_gateway_as_two_dali_frames(self):
        gateway = FakeRS485Gateway()
        plan, transport = self._plan(gateway)
        self.assertEqual(plan.status, "applied")
        self.assertEqual(
            gateway.dali_frames(),
            [[24, 156], [24, 252, 0, 250]],
        )
        self.assertEqual(transport.results[0]["frame_count"], 2)

    def test_gateway_failure_is_conflict_not_crash(self):
        gateway = FakeRS485Gateway(disconnect=True)
        plan, _ = self._plan(gateway)
        self.assertEqual(plan.status, "conflict")
        self.assertEqual(len(plan.actions), 0)
        self.assertTrue(any("RS485 port disconnected" in c for c in plan.conflicts))


if __name__ == "__main__":
    unittest.main()
