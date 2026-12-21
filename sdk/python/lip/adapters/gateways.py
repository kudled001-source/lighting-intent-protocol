"""Concrete gateway transports for serial, UDP and vendor-SDK/HTTP gateways.

These are the missing piece between the real protocol adapters
(:mod:`lip.adapters.dali`, `matter`, `dmx`) and the physical bus. They keep the
core SDK dependency-light:

* :class:`SerialTransport` uses an injected ``port_factory`` (pyserial is
  imported lazily, so it is only required when actually opening a real port).
* :class:`UDPTransport` uses :mod:`socket` with an injectable ``socket_factory``.
* :class:`HTTPTransport` uses :mod:`urllib.request` with an injectable
  ``opener_factory`` — this is the common shape of vendor SDK / REST gateways.

All I/O failures raise :class:`lip.errors.TransportError`, which the engine
already converts into a conflict, so a disconnected gateway never crashes an
intent execution. All transports return a consistent result dict with
``transport`` and ``sent`` keys.

Frame encoding
--------------
``DeviceCommand.raw["frame"]`` is a list of 0..255 byte values produced by an
adapter. ``frame_key`` selects the field; ``encoding`` controls the wire form:

* ``bytes`` — raw bytes (DALI frames, DMX channel values)
* ``hex`` — uppercase ASCII hex (many RS485/USB gateways expect this)
* ``json`` — UTF-8 JSON of the full command (vendor REST bridges)
"""

from __future__ import annotations

import json
import socket
import urllib.error
import urllib.request
from typing import Any, Callable

from ..errors import TransportError
from ..models import DeviceCommand
from .transport import LoggingTransport, NullTransport, Transport

PortFactory = Callable[..., Any]
SocketFactory = Callable[..., Any]
OpenerFactory = Callable[..., Any]


def _frame_bytes(command: DeviceCommand, frame_key: str) -> bytes:
    """Extract the adapter's frame as validated bytes."""
    value = command.raw.get(frame_key)
    if value is None:
        raise TransportError(
            f"Command has no {frame_key!r} field",
            details={"protocol": command.protocol, "opcode": command.opcode},
        )
    if isinstance(value, (bytes, bytearray)):
        return bytes(value)
    if isinstance(value, (list, tuple)):
        if not all(isinstance(b, int) and 0 <= b <= 255 for b in value):
            raise TransportError(
                f"Invalid frame bytes in {frame_key!r}: values must be 0..255",
                details={"frame": list(value)},
            )
        return bytes(value)
    raise TransportError(
        f"Frame field {frame_key!r} must be bytes or a list of ints",
        details={"type": type(value).__name__},
    )


def _encode(command: DeviceCommand, frame_key: str, encoding: str) -> bytes:
    """Encode a command for the wire according to ``encoding``."""
    if encoding == "json":
        return json.dumps(command.to_dict(), separators=(",", ":")).encode("utf-8")
    frame = _frame_bytes(command, frame_key)
    if encoding == "bytes":
        return frame
    if encoding == "hex":
        return frame.hex().upper().encode("ascii")
    raise TransportError(f"Unknown encoding: {encoding}", details={"encoding": encoding})


class SerialTransport(Transport):
    """Serial / USB-to-DALI gateway transport.

    ``port_factory`` receives the pyserial ``Serial(**kwargs)`` arguments; when
    omitted, pyserial is imported lazily on :meth:`connect`. This makes the
    class fully testable offline with a fake port object.
    """

    name = "serial"

    def __init__(
        self,
        port: str,
        baudrate: int = 115200,
        timeout: float = 1.0,
        *,
        frame_key: str = "frame",
        encoding: str = "bytes",
        terminator: bytes = b"",
        expect_reply: bool = False,
        reply_length: int = 0,
        port_factory: PortFactory | None = None,
        **serial_kwargs: Any,
    ) -> None:
        self.port = port
        self.baudrate = baudrate
        self.timeout = timeout
        self.frame_key = frame_key
        self.encoding = encoding
        self.terminator = terminator
        self.expect_reply = expect_reply
        self.reply_length = reply_length
        self.port_factory = port_factory
        self.serial_kwargs = serial_kwargs
        self._serial: Any | None = None

    def connect(self) -> None:
        if self._serial is not None:
            return
        factory = self.port_factory
        if factory is None:
            try:
                import serial  # type: ignore[import-not-found]
            except ImportError as exc:
                raise TransportError(
                    "pyserial is required for SerialTransport; install it or inject port_factory",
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
                f"Cannot open serial port {self.port}: {exc}",
                details={"port": self.port, "baudrate": self.baudrate},
            ) from exc
        self.connected = True

    def send(self, command: DeviceCommand) -> dict[str, Any]:
        if not self.connected:
            self.connect()
        assert self._serial is not None
        payload = _encode(command, self.frame_key, self.encoding) + self.terminator
        try:
            written = self._serial.write(payload)
            reply = self._serial.read(self.reply_length) if self.expect_reply else None
        except Exception as exc:
            raise TransportError(
                f"Serial write failed on {self.port}: {exc}",
                details={"port": self.port, "opcode": command.opcode},
            ) from exc
        return {
            "transport": self.name,
            "sent": True,
            "port": self.port,
            "bytes_written": written,
            "frame_hex": payload.hex().upper(),
            "reply": reply.hex().upper() if reply else None,
        }

    def close(self) -> None:
        if self._serial is not None:
            try:
                self._serial.close()
            except Exception:
                pass
            self._serial = None
        self.connected = False


class UDPTransport(Transport):
    """UDP datagram transport (sACN/Art-Net bridges, UDP-to-DALI gateways)."""

    name = "udp"

    def __init__(
        self,
        host: str,
        port: int,
        *,
        frame_key: str = "frame",
        encoding: str = "bytes",
        expect_reply: bool = False,
        reply_size: int = 1024,
        timeout: float = 1.0,
        socket_factory: SocketFactory | None = None,
    ) -> None:
        self.host = host
        self.port = port
        self.frame_key = frame_key
        self.encoding = encoding
        self.expect_reply = expect_reply
        self.reply_size = reply_size
        self.timeout = timeout
        self.socket_factory = socket_factory or socket.socket
        self._sock: Any | None = None

    def connect(self) -> None:
        if self._sock is not None:
            return
        try:
            self._sock = self.socket_factory(socket.AF_INET, socket.SOCK_DGRAM)
            self._sock.settimeout(self.timeout)
        except Exception as exc:
            raise TransportError(
                f"Cannot create UDP socket for {self.host}:{self.port}: {exc}",
                details={"host": self.host, "port": self.port},
            ) from exc
        self.connected = True

    def send(self, command: DeviceCommand) -> dict[str, Any]:
        if not self.connected:
            self.connect()
        assert self._sock is not None
        payload = _encode(command, self.frame_key, self.encoding)
        try:
            self._sock.sendto(payload, (self.host, self.port))
            reply = self._sock.recvfrom(self.reply_size) if self.expect_reply else None
        except Exception as exc:
            raise TransportError(
                f"UDP send to {self.host}:{self.port} failed: {exc}",
                details={"host": self.host, "port": self.port, "opcode": command.opcode},
            ) from exc
        return {
            "transport": self.name,
            "sent": True,
            "host": self.host,
            "port": self.port,
            "bytes_written": len(payload),
            "frame_hex": payload.hex().upper(),
            "reply": reply[0].hex().upper() if reply else None,
        }

    def close(self) -> None:
        if self._sock is not None:
            try:
                self._sock.close()
            except Exception:
                pass
            self._sock = None
        self.connected = False


class HTTPTransport(Transport):
    """Vendor SDK / REST gateway transport using stdlib urllib.

    The full :class:`DeviceCommand` dict is POSTed as JSON; a vendor gateway can
    map ``protocol`` / ``opcode`` / ``raw`` to its own API. ``opener_factory``
    is injectable for offline tests and for custom TLS/auth openers.
    """

    name = "http"

    def __init__(
        self,
        url: str,
        *,
        headers: dict[str, str] | None = None,
        timeout: float = 5.0,
        method: str = "POST",
        opener_factory: OpenerFactory | None = None,
    ) -> None:
        self.url = url
        self.headers = {"Content-Type": "application/json", **(headers or {})}
        self.timeout = timeout
        self.method = method
        self.opener_factory = opener_factory or urllib.request.build_opener
        self._opener: Any | None = None

    def connect(self) -> None:
        if self._opener is None:
            self._opener = self.opener_factory()
        self.connected = True

    def send(self, command: DeviceCommand) -> dict[str, Any]:
        if not self.connected:
            self.connect()
        assert self._opener is not None
        body = json.dumps(command.to_dict()).encode("utf-8")
        request = urllib.request.Request(self.url, data=body, headers=self.headers, method=self.method)
        try:
            with self._opener.open(request, timeout=self.timeout) as response:
                status = getattr(response, "status", None) or response.getcode()
                raw = response.read()
        except urllib.error.HTTPError as exc:
            raise TransportError(
                f"Gateway HTTP {exc.code} for {self.url}",
                details={"url": self.url, "status": exc.code, "opcode": command.opcode},
            ) from exc
        except Exception as exc:
            raise TransportError(
                f"Gateway request to {self.url} failed: {exc}",
                details={"url": self.url, "opcode": command.opcode},
            ) from exc
        try:
            parsed = json.loads(raw.decode("utf-8")) if raw else None
        except (ValueError, UnicodeDecodeError):
            parsed = raw.decode("utf-8", errors="replace")
        return {
            "transport": self.name,
            "sent": True,
            "url": self.url,
            "status": status,
            "response": parsed,
        }

    def close(self) -> None:
        self._opener = None
        self.connected = False


def build_transport(spec: dict[str, Any] | Transport) -> Transport:
    """Build a Transport from a config dict (``bridge.transport`` style).

    ``spec`` may also be a Transport instance, which is returned unchanged.
    Supported ``kind`` values: ``serial``, ``udp``, ``http``, ``logging``,
    ``null``. Unknown kinds and missing required fields raise
    :class:`TransportError`.
    """
    if isinstance(spec, Transport):
        return spec
    if not isinstance(spec, dict):
        raise TransportError("Transport spec must be a dict or Transport instance")
    kind = spec.get("kind")
    options = {k: v for k, v in spec.items() if k != "kind"}

    def require(*names: str) -> None:
        missing = [n for n in names if n not in options]
        if missing:
            raise TransportError(
                f"Transport kind {kind!r} requires {', '.join(missing)}",
                details={"kind": kind, "missing": missing},
            )

    if kind == "serial":
        require("port")
        return SerialTransport(**options)
    if kind == "udp":
        require("host", "port")
        return UDPTransport(**options)
    if kind == "http":
        require("url")
        return HTTPTransport(**options)
    if kind == "logging":
        return LoggingTransport()
    if kind == "null":
        return NullTransport()
    raise TransportError(f"Unknown transport kind: {kind!r}", details={"kind": kind})
