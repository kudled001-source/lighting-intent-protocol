# LIP Protocol Adapters (spec §7)

Adapters translate a LIP intent into device parameters and then into
protocol-specific wire commands. The LIP core stays transport-agnostic.

> **v0.1 status: skeletons.** Command mapping and frame structure are real and
> tested, but the physical bus is abstracted behind a `Transport`. No real
> hardware is required — the default `LoggingTransport` records commands
> instead of sending them.

## Architecture

```
Intent (semantic)
   │  intent_to_params()   shared semantic -> physical mapping
   ▼
physical params {target_lx, cct_k}   (clamped to capability ranges)
   │  adapter.map()        protocol-specific command generation
   ▼
DeviceCommand {protocol, address, opcode, raw:{frame, ...}}
   │  Transport.send()     hardware I/O seam
   ▼
DALI bus / Matter fabric / DMX universe
```

Files (in `sdk/python/lip/adapters/`):

| Module | Role |
|---|---|
| `param_mapping.py` | Shared intent -> physical parameter mapping (moods, phases, clamp) |
| `base.py` | `Adapter` abstract interface |
| `transport.py` | `Transport` abstraction + `LoggingTransport` / `CallbackTransport` / `NullTransport` |
| `dali.py` | DALI/D4i: short address, DAPC, DT8 colour temperature, RECALL_MAX |
| `matter.py` | Matter: OnOff / LevelControl / ColorControl cluster commands |
| `dmx.py` | DMX512/sACN: universe/channel 8-bit values |
| `registry.py` | `AdapterRegistry` + `AdapterRouter` (dispatch by `bridge.protocol`) |

## Why a Transport abstraction

A real deployment needs to talk to a DALI gateway, a Matter controller or a
DMX transmitter. Those are vendor-specific. LIP keeps them behind `Transport`:

- `LoggingTransport` (default): records commands for tests/demos/dry-runs.
- `CallbackTransport(fn)`: delegates `send(command_dict)` to any function —
  use this to bridge an existing driver.
- Custom `Transport`: subclass and implement `send()` for serial, UDP, MQTT,
  a vendor SDK, etc.

## Connecting real hardware

```python
from lip import LIPEngine
from lip.adapters import DALIAdapter, CallbackTransport

engine = LIPEngine()
router = engine.use_router()            # enables per-protocol routing

def send_to_gateway(command: dict) -> dict:
    # command["raw"]["frame"] = [short_address << 1, level]
    my_gateway.write(bytes(command["raw"]["frame"]))
    return {"ok": True}

router.registry.register(
    "dali-2",
    DALIAdapter(transport=CallbackTransport(send_to_gateway)),
)

# Now any capability with bridge.protocol == "dali-2" reaches the real gateway.
```

For Matter/DMX, inject a Transport bound to your controller/transmitter the
same way. Unknown protocols fall back to the simulated adapter (recorded in
`router.unknown_protocols`) so the engine never crashes.

## Command mappings (v0.1)

| Intent | DALI | Matter | DMX |
|---|---|---|---|
| `illuminance` | DAPC + DT8 Tc | MoveToLevelWithOnOff + MoveToColorTemperature | SET_CHANNEL (intensity) |
| `atmosphere` | same as illuminance (mood -> lx/cct) | same | same |
| `circadian` | same (phase -> lx/cct) | same | same |
| `release` | RECALL_MAX_LEVEL | Off | channel = 0 |

DALI dimming uses a perceptual curve over the declared `range_lx`; colour
temperature is converted to mireds (1,000,000/K). All mappings live in
`param_mapping.py` and are shared with the simulated adapter.

## Tests

```bash
python -m unittest discover -s sdk/python/tests -v   # 28 SDK tests incl. 14 adapter tests
```

## What is intentionally NOT in the skeleton

- Actual DALI/Matter/DMX frame **transmission** (that is the Transport's job).
- DALI commissioning / addressing, Matter commissioning / fabric join, sACN
  discovery — these are gateway concerns, out of LIP's scope.
- Calibration of the lux -> DALI-level curve against a specific ballast.
