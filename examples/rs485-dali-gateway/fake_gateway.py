"""Deterministic in-memory RS485 gateway for offline tests and the demo.

Drop-in replacement for a pyserial port: implements ``write``, ``read`` and
``close``. It decodes the vendor frame exactly like real gateway firmware
would, then queues an ACK/NAK reply. No hardware or pyserial required.
"""

from __future__ import annotations

from typing import Any

from protocol import (
    STATUS_ACK,
    STATUS_NAK,
    ProtocolError,
    decode_request,
    encode_reply,
)


class FakeRS485Gateway:
    """Simulates one RS485 DALI gateway with injectable failure modes."""

    def __init__(
        self,
        *,
        nak_once: bool = False,
        disconnect: bool = False,
        drop_reply: bool = False,
        corrupt_reply: bool = False,
    ) -> None:
        self.writes: list[bytes] = []
        self.decoded: list[dict[str, Any]] = []
        self._buffer = bytearray()
        self.closed = False
        self.nak_once = nak_once
        self.disconnect = disconnect
        self.drop_reply = drop_reply
        self.corrupt_reply = corrupt_reply
        self._nak_used = False

    def write(self, data: bytes) -> int:
        if self.disconnect:
            raise OSError("RS485 port disconnected")
        self.writes.append(bytes(data))
        request = decode_request(bytes(data))
        self.decoded.append(request)

        if self.nak_once and not self._nak_used:
            status = STATUS_NAK
            self._nak_used = True
        else:
            status = STATUS_ACK

        reply = encode_reply(request["addr"], status, request["seq"])
        if self.corrupt_reply:
            reply = bytearray(reply)
            reply[4] ^= 0xFF
            reply = bytes(reply)
        if not self.drop_reply:
            self._buffer.extend(reply)
        return len(data)

    def read(self, length: int) -> bytes:
        data = bytes(self._buffer[:length])
        del self._buffer[:length]
        return data

    def close(self) -> None:
        self.closed = True

    def dali_frames(self) -> list[list[int]]:
        """Recovered DALI payloads — what the gateway would put on the bus."""
        return [list(item["payload"]) for item in self.decoded]


__all__ = ["FakeRS485Gateway"]
