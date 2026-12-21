# LIP Python SDK (v0.1 reference)

Dependency-light reference implementation of the LIP semantic layer. Core SDK
needs only `jsonschema`; no pydantic/framework required.

## Install

```bash
pip install jsonschema
```

## Usage

```python
import json
from lip import LIPEngine

engine = LIPEngine()  # uses the simulated adapter by default

# Register a capability (validated against schema/v0.1/capability.schema.json)
cap = json.load(open("../../examples/capability-luminaire.json"))
engine.register_capability(cap)

# Discover devices
print(engine.list_capabilities(tenant="acme-hq"))

# Apply an intent (validated, conflict-resolved, executed via adapter)
plan = engine.apply_intent({
    "lip": "1.0",
    "intent_id": "int-001",
    "tenant": "acme-hq",
    "tier": 3,
    "intent": "atmosphere",
    "target": {"zone": "north-window", "scope": "room"},
    "value": "focus",
    "source": "agent",
})
print(plan.status, plan.to_dict())

# Explain the decision
print(engine.explain("int-001"))
```

## What the engine enforces

- **Schema + semantic validation** — unknown intent types / semantic tags rejected.
- **Tier priority** (spec §9.2) — safety(0) > policy(1) > user(2) > agent(3);
  lower tier never overwritten by higher tier; same tier resolved by source
  authority, then newest, then lower energy budget.
- **TTL & time windows** (spec §9.3) — expired intents are ignored; atmosphere
  defaults to 4h; `release` / safety never expire.
- **Tenant scope** (spec §9.4) — cross-tenant targets are rejected outright.
- **Hard constraints** (spec §2) — device max power / photobiological risk are
  surfaced in the plan, never overridden by an intent.
- **Photobiological & flicker compliance** (spec §9.6) — IEC 62471 risk groups,
  IEEE 1789 flicker curves, PstLM (IEC TR 61547-1) and SVM (IEC TR 61547-2) are
  checked **before execution**; non-compliant devices are rejected, even for a
  tier-0 safety intent. Fail-closed when a required measurement is missing.
- **Explainability** — every plan carries a decision trace; `explain()` returns it.

## Adapters

`lip.adapters.SimulatedAdapter` is the default — it maps intents to plausible
parameters, clamps to declared ranges and keeps in-memory device state.

Real protocol adapter skeletons (DALI/D4i, Matter, DMX/sACN) generate actual
wire commands behind a `Transport`. Enable per-device routing with:

```python
from lip import LIPEngine
from lip.adapters import DALIAdapter, CallbackTransport

engine = LIPEngine()
router = engine.use_router()  # dispatch by bridge.protocol
router.registry.register(
    "dali-2", DALIAdapter(transport=CallbackTransport(my_gateway_send))
)
```

See `adapters/README.md` for the full architecture, command mappings and how to
inject a Transport bound to real hardware.

## Compliance (photobiological safety & flicker)

A capability declares optical measurements under `constraints.photometry`; an
intent declares what it requires under `constraints`. The engine checks both
sides before execution (spec §9.6):

```python
from lip import LIPEngine, classify_luminance, ieee1789_limit

engine = LIPEngine()
engine.register_capability({
    "lip": "1.0", "id": "urn:lip:demo:lum-1", "tenant": "t1", "type": "luminaire",
    "location": {"building": "H1", "zone": "z1"},
    "capabilities": [{"intent": "illuminance", "range_lx": [100, 750]}],
    "constraints": {
        "photobiological_risk_group": "RG0",
        "photometry": {"lb_w_m2_sr": 50, "flicker_percent": 5,
                       "flicker_frequency_hz": 120, "pst_lm": 0.4, "svm": 0.3},
    },
})
plan = engine.apply_intent({
    "lip": "1.0", "intent_id": "i-1", "tenant": "t1", "tier": 3,
    "intent": "illuminance", "target": {"scope": "building"},
    "value": {"target_lx": 400},
    "constraints": {"max_risk_group": "RG0", "max_pst_lm": 0.8,
                    "require_low_flicker_risk": True},
})
# plan.trace["devices"][0]["compliance"] holds every check / error / warning.
```

Standards: IEC 62471 (blue-light hazard RG0–RG3), IEEE 1789-2015 (RP1/RP2
flicker curves), IEC TR 61547-1 (PstLM ≤ 1.0), IEC TR 61547-2 (SVM ≤ 1.0).
Thresholds are constants in `lip.compliance` and can be updated in one place.
Devices/intents with no optical data pass unchanged (backwards compatible).

## Tests

```bash
python -m unittest discover -s sdk/python/tests -v   # 56 tests
```
