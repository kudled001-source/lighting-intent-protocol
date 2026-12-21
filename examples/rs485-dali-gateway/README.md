# RS485 DALI gateway — vendor adaptation example

A complete, runnable example of how a **gateway vendor** plugs real hardware
into LIP. It changes **nothing** in the LIP core: all vendor knowledge lives in
one `Transport` subclass plus a small wire-protocol codec.

## What you get

| File | Role |
|---|---|
| `protocol.py` | Vendor wire format: SOF / ADDR / CMD / SEQ / LEN / payload / checksum / EOF, byte stuffing, ACK/NAK parsing |
| `transport.py` | `RS485DALIGatewayTransport(Transport)` — the only LIP-facing integration point |
| `fake_gateway.py` | Deterministic in-memory gateway with injectable failures (no hardware, no pyserial) |
| `demo.py` | End-to-end CLI demo: intent → DALI frames → RS485 packets → ACKs |
| `tests/` | 21 offline tests covering codec, transport, retries and engine integration |

## Run it

```bash
# from the repository root
python examples/rs485-dali-gateway/demo.py
python examples/rs485-dali-gateway/demo.py --scenario nak
python examples/rs485-dali-gateway/demo.py --scenario disconnect
python examples/rs485-dali-gateway/demo.py --scenario drop

python -m unittest discover -s examples/rs485-dali-gateway/tests -v
```

Healthy output shows one LIP intent producing **two** DALI frames — DAPC for
brightness and DT8 for colour temperature — each wrapped in a vendor RS485
request and acknowledged:

```
DALI frames   : 2
  [1] DAPC             DALI=[24, 156]  ACK=ACK after 1 attempt(s)
  [2] DT8_MOVE_TO_TC   DALI=[24, 252, 0, 250]  ACK=ACK after 1 attempt(s)
gateway writes: 2 RS485 request frame(s)
  [1] A5 00 10 01 02 18 9C 97 5A
  [2] A5 00 10 02 04 18 FC 00 FA 08 5A
```

With `--scenario nak` the first frame is retried (same SEQ) and succeeds on
the second attempt. With `disconnect` / `drop` the engine reports `conflict`
and produces **zero** actions — a failed gateway never reports false success.

## Wire protocol (vendor-specific — replace this with your own spec)

Request frame:

| Field | Bytes | Meaning |
|---|---|---|
| SOF | 1 | `0xA5` |
| ADDR | 1 | Gateway module address, `0x00` = broadcast |
| CMD | 1 | `0x10` = send DALI frame |
| SEQ | 1 | Rolling 0..255, echoed in reply |
| LEN | 1 | Number of **unescaped** DALI bytes (1..8) |
| PAYLOAD | LEN | DALI frame, byte-stuffed |
| CHK | 1 | `XOR(ADDR, CMD, SEQ, LEN, payload...)` |
| EOF | 1 | `0x5A` |

Reply frame (fixed 6 bytes): `SOF | ADDR | STATUS | SEQ | CHK | EOF`,
where STATUS is `0x06` ACK or `0x15` NAK.

**Byte stuffing:** `SOF`, `EOF` and `ESC` inside the payload are sent as
`ESC + (byte ^ 0x20)`. DALI level 165 (`0xA5`) and 90 (`0x5A`) are perfectly
legal, so a raw `raw.frame` passthrough would corrupt them.

## Connecting a real gateway

```bash
python -m pip install pyserial
```

```python
from lip import LIPEngine
from transport import RS485DALIGatewayTransport

transport = RS485DALIGatewayTransport(
    "COM3",                 # /dev/ttyUSB0 on Linux/macOS
    baudrate=19200,
    gateway_address=0x00,
    max_retries=2,
    timeout=0.5,
)

engine = LIPEngine()
engine.register_capability(capability_doc)   # bridge.protocol = "dali-2"
engine.use_router().set_transport("dali-2", transport)
engine.apply_intent(intent_doc)
```

`port_factory` is injectable, so you can also pass a file-like object, a TCP
tunnel, or a vendor SDK handle instead of a pyserial port. pyserial is imported
lazily — only when a real port is opened.

## What to change for your gateway

1. **Frame layout** — constants and `encode_request` / `decode_reply` in
   `protocol.py`. Some gateways use ASCII hex framing instead of binary.
2. **Checksum** — XOR here; many vendors use additive or CRC16.
3. **Reply shape** — fixed 6 bytes here; if yours is variable-length, read
   header first, then the remaining bytes.
4. **Command set** — `CMD_SEND_DALI` is the only command used. Gateways that
   require an explicit "broadcast / unicast" bit need it in the header.
5. **Addressing** — `gateway_address` is a single bus address. For multiple
   gateways, bind one Transport per protocol/address and route by
   `command.address` inside `send()`.

## Gotchas this example handles

- **Multiple DALI sub-frames.** `DALIAdapter.map()` puts *all* commands in
  `raw["commands"]` but only the first in `raw["frame"]`. The generic
  `SerialTransport` would silently drop DT8 colour temperature. This Transport
  iterates `raw["commands"]`.
- **Retries keep the same SEQ.** The gateway echoes SEQ, so a retried frame
  must reuse it or the reply will not match.
- **All failures raise `TransportError`** (a `LIPError` subclass). The engine
  converts it to a `conflict` result; ordinary exceptions would crash the plan.
- **Fail-closed:** no ACK means no action is reported as applied.

## Out of scope (gateway/vendor responsibility)

DALI commissioning and short-address assignment, lx→DALI-level calibration
for a specific ballast, bus power supply, and gateway firmware upgrades.
