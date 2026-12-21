"""Vendor RS485 DALI gateway wire protocol (reference example).

This is the *fictional but realistic* protocol of an RS485-to-DALI gateway.
A real vendor would replace the constants, checksum and reply layout below
with whatever its own gateway documents; the LIP side does not change.

Request frame (variable length)::

    SOF  ADDR  CMD  SEQ  LEN  PAYLOAD (escaped)  CHK  EOF
    0xA5 1B    1B   1B   1B   LEN bytes          1B   0x5A

    ADDR = gateway module address (0x00 = broadcast / single-module bus)
    CMD  = 0x10 SEND_DALI_FRAME
    SEQ  = rolling 0..255, echoed in the reply
    LEN  = number of *unescaped* DALI frame bytes (1..8)
    CHK  = XOR(ADDR, CMD, SEQ, LEN, *PAYLOAD)

Reply frame (fixed 6 bytes)::

    SOF  ADDR  STATUS  SEQ  CHK  EOF
    0xA5 1B    1B      1B   1B   0x5A

    STATUS = 0x06 ACK, 0x15 NAK
    CHK    = XOR(ADDR, STATUS, SEQ)

Byte stuffing
-------------
SOF, EOF and ESC bytes inside the DALI payload are escaped as ESC + (b ^ 0x20).
This matters: DALI level 0xA5 (165) and 0x5A (90) are perfectly legal values,
so a naive ``raw.frame`` passthrough would corrupt the frame. This is exactly
why a vendor-specific Transport is needed instead of the generic serial one.
"""

from __future__ import annotations

SOF = 0xA5
EOF = 0x5A
ESC = 0x1B
ESCAPE_XOR = 0x20

CMD_SEND_DALI = 0x10
STATUS_ACK = 0x06
STATUS_NAK = 0x15

REPLY_LENGTH = 6
MAX_DALI_FRAME = 8
ESCAPED_BYTES = frozenset({SOF, EOF, ESC})


class ProtocolError(ValueError):
    """Raised when a frame is malformed or fails validation."""


def escape(payload: bytes) -> bytes:
    """Escape SOF/EOF/ESC bytes in a DALI payload."""
    out = bytearray()
    for b in payload:
        if b in ESCAPED_BYTES:
            out.extend((ESC, b ^ ESCAPE_XOR))
        else:
            out.append(b)
    return bytes(out)


def unescape(data: bytes) -> bytes:
    """Reverse :func:`escape` over exactly ``len`` recovered bytes."""
    out = bytearray()
    i = 0
    while i < len(data):
        b = data[i]
        if b == ESC:
            if i + 1 >= len(data):
                raise ProtocolError("truncated escape sequence")
            out.append(data[i + 1] ^ ESCAPE_XOR)
            i += 2
        else:
            out.append(b)
            i += 1
    return bytes(out)


def request_checksum(addr: int, cmd: int, seq: int, length: int, payload: bytes) -> int:
    """XOR checksum over request header and *unescaped* payload."""
    chk = addr ^ cmd ^ seq ^ length
    for b in payload:
        chk ^= b
    return chk & 0xFF


def reply_checksum(addr: int, status: int, seq: int) -> int:
    """XOR checksum over reply fields."""
    return (addr ^ status ^ seq) & 0xFF


def encode_request(addr: int, cmd: int, seq: int, payload: bytes) -> bytes:
    """Build a complete RS485 request frame."""
    if not 0 <= addr <= 0xFF or not 0 <= cmd <= 0xFF or not 0 <= seq <= 0xFF:
        raise ProtocolError("addr, cmd and seq must be 0..255")
    if not 1 <= len(payload) <= MAX_DALI_FRAME:
        raise ProtocolError(f"DALI frame must be 1..{MAX_DALI_FRAME} bytes")
    body = bytes((addr, cmd, seq, len(payload))) + escape(payload)
    chk = request_checksum(addr, cmd, seq, len(payload), payload)
    return bytes((SOF,)) + body + bytes((chk, EOF))


def decode_request(data: bytes) -> dict:
    """Parse and validate a request frame (used by the fake gateway)."""
    if len(data) < 8 or data[0] != SOF or data[-1] != EOF:
        raise ProtocolError("malformed request frame")
    addr, cmd, seq, length = data[1:5]
    if not 1 <= length <= MAX_DALI_FRAME:
        raise ProtocolError(f"invalid payload length {length}")
    payload = bytearray()
    i = 5
    while len(payload) < length:
        if i >= len(data) - 2:
            raise ProtocolError("truncated payload")
        b = data[i]
        if b == ESC:
            if i + 1 >= len(data) - 2:
                raise ProtocolError("truncated escape sequence")
            payload.append(data[i + 1] ^ ESCAPE_XOR)
            i += 2
        else:
            payload.append(b)
            i += 1
    chk = data[i]
    if i + 1 != len(data) - 1:
        raise ProtocolError("trailing bytes before checksum")
    if request_checksum(addr, cmd, seq, length, bytes(payload)) != chk:
        raise ProtocolError("bad request checksum")
    return {"addr": addr, "cmd": cmd, "seq": seq, "payload": bytes(payload)}


def encode_reply(addr: int, status: int, seq: int) -> bytes:
    """Build a fixed-length reply frame."""
    return bytes((SOF, addr, status, seq, reply_checksum(addr, status, seq), EOF))


def decode_reply(data: bytes, addr: int, seq: int) -> dict:
    """Validate a reply against the request it answers."""
    if len(data) != REPLY_LENGTH:
        raise ProtocolError(f"reply must be {REPLY_LENGTH} bytes, got {len(data)}")
    if data[0] != SOF or data[-1] != EOF:
        raise ProtocolError("malformed reply frame")
    r_addr, status, r_seq, chk = data[1:5]
    if r_addr != addr:
        raise ProtocolError("reply address mismatch")
    if r_seq != seq:
        raise ProtocolError("reply sequence mismatch")
    if reply_checksum(r_addr, status, r_seq) != chk:
        raise ProtocolError("bad reply checksum")
    return {
        "status": status,
        "ack": status == STATUS_ACK,
        "code": 0 if status == STATUS_ACK else status,
        "seq": r_seq,
    }


__all__ = [
    "SOF", "EOF", "ESC", "CMD_SEND_DALI", "STATUS_ACK", "STATUS_NAK",
    "REPLY_LENGTH", "ProtocolError", "escape", "unescape",
    "encode_request", "decode_request", "encode_reply", "decode_reply",
]
