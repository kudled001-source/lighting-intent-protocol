"""Vendor Transport for an RS485-to-DALI gateway.

This is the only file a vendor needs to write to plug a gateway into LIP.
It subclasses :class:`lip.adapters.Transport`, keeps the LIP core untouched,
and translates ``DeviceCommand`` into the gateway's own RS485 frames.

Two things the generic ``SerialTransport`` cannot do, and this one does:

1. **All DALI sub-frames.** A DALI intent with colour temperature produces two
   commands (DAPC + DT8). ``raw['commands']`` holds both; ``raw['frame']`` only
   holds the first. A vendor must send both or colour temperature is silently
   dropped.
2. **Vendor framing.** Byte stuffing, address, sequence numbers, checksum and
   ACK/NAK retries all live here.

Hardware I/O is injected via ``port_factory`` (same pattern as the SDK's
``SerialTransport``), so the whole thing is testable with a fake port.
"""

from __future__ import annotations

from typing import Any, Callable

from lip.adapters import Transport
from lip.errors import TransportError
from lip.models import DeviceCommand

from protocol import (
    CMD_SEND_DALI,
    REPLY_LENGTH,
    STATUS_NAK,
    ProtocolError,
    decode_reply,
    encode_request,
)

PortFactory = Callable[..., Any]


class RS485DALIGatewayTransport(Transport):
    """Talk to an RS485 DALI gateway using the documented vendor frame format."""

    name = "rs485-dali"

    def __init__(
        self,
        port: str,
        *,
        baudrate: int = 19200,
        gateway_address: int = 0x00,
        max_retries: int = 2,
        timeout: float = 0.5,
        port_factory: PortFactory | None = None,
        **serial_kwargs: Any,
    ) -> None:
        if not 0 <= gateway_address <= 0xFF:
            raise TransportError("gateway_address must be 0..255")
        self.port = port
        self.baudrate = baudrate
        self.gateway_address = gateway_address
        self.max_retries = max_retries
        self.timeout = timeout
        self.port_factory = port_factory
        self.serial_kwargs = serial_kwargs
        self._serial: Any | None = None
        self._seq = 0

    # ------------------------------------------------------------------ lifecycle
    def connect(self) -> None:
        if self._serial is not None:
            return
        factory = self.port_factory
        if factory is None:
            try:
                import serial  # type: ignore[import-not-found]
            except ImportError as exc:
                raise TransportError(
                    "pyserial is required for RS485DALIGatewayTransport; "
                    "install it or inject port_factory",
                    details={"port": self.port},
                ) from exc
            factory = serial.Serial
        try:
            self._serial = factory(
                port=self.port,
                baudrate=self.baudrate,
                timeout=self.timeout,
                **self.serial_kwargs,
            )
        except Exception as exc:
            raise TransportError(
                f"Cannot open RS485 port {self.port}: {exc}",
                details={"port": self.port, "baudrate": self.baudrate},
            ) from exc
        self.connected = True

    def close(self) -> None:
        if self._serial is not None:
            try:
                self._serial.close()
            except Exception:
                pass
            self._serial = None
        self.connected = False

    # ------------------------------------------------------------------ mapping
    @staticmethod
    def _dali_frames(command: DeviceCommand) -> list[tuple[str, bytes]]:
        """Extract every DALI sub-frame, not just the primary one."""
        raw = command.raw
        subcommands = raw.get("commands")
        if subcommands:
            frames: list[tuple[str, bytes]] = []
            for item in subcommands:
                frame = item.get("raw", {}).get("frame")
                if frame is None:
                    raise TransportError(
                        "DALI sub-command has no frame",
                        details={"opcode": item.get("opcode")},
                    )
                frames.append((item.get("opcode", "UNKNOWN"), bytes(frame)))
            return frames
        primary = raw.get("frame")
        if primary is None:
            raise TransportError(
                "Command has no frame to send",
                details={"protocol": command.protocol, "opcode": command.opcode},
            )
        return [(command.opcode, bytes(primary))]

    def _next_seq(self) -> int:
        self._seq = (self._seq + 1) & 0xFF
        return self._seq

    # ------------------------------------------------------------------ execution
    def send(self, command: DeviceCommand) -> dict[str, Any]:
        if not self.connected:
            self.connect()
        assert self._serial is not None

        results: list[dict[str, Any]] = []
        for opcode, frame in self._dali_frames(command):
            results.append(self._send_frame(opcode, frame))
        return {
            "transport": self.name,
            "sent": True,
            "port": self.port,
            "gateway_address": self.gateway_address,
            "frames": results,
            "frame_count": len(results),
        }

    def _send_frame(self, opcode: str, frame: bytes) -> dict[str, Any]:
        seq = self._next_seq()
        try:
            packet = encode_request(self.gateway_address, CMD_SEND_DALI, seq, frame)
        except ProtocolError as exc:
            raise TransportError(str(exc), details={"opcode": opcode, "frame": list(frame)}) from exc

        last_reason = "no reply"
        for attempt in range(1, self.max_retries + 2):
            try:
                written = self._serial.write(packet)
                reply = self._serial.read(REPLY_LENGTH)
            except Exception as exc:
                raise TransportError(
                    f"RS485 write failed on {self.port}: {exc}",
                    details={"port": self.port, "opcode": opcode, "attempt": attempt},
                ) from exc

            if len(reply) < REPLY_LENGTH:
                last_reason = f"timeout (got {len(reply)}/{REPLY_LENGTH} reply bytes)"
                continue
            try:
                parsed = decode_reply(reply, self.gateway_address, seq)
            except ProtocolError as exc:
                last_reason = str(exc)
                continue
            if not parsed["ack"]:
                last_reason = f"NAK 0x{parsed['code']:02X}"
                continue

            return {
                "opcode": opcode,
                "dali_frame": list(frame),
                "packet_hex": packet.hex().upper(),
                "status": "ACK",
                "attempts": attempt,
                "bytes_written": written,
            }

        raise TransportError(
            f"RS485 gateway rejected {opcode} after {self.max_retries + 1} attempt(s): {last_reason}",
            details={
                "port": self.port,
                "opcode": opcode,
                "packet_hex": packet.hex().upper(),
                "reason": last_reason,
            },
        )


__all__ = ["RS485DALIGatewayTransport"]
