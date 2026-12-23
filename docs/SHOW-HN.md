# Show HN: LIP – a semantic intent layer over DALI/Matter/DMX where tier-0 safety can't be overridden by AI

Lighting protocols are good at verbs: "set address 12 to DAPC 156", "write DMX channel 4 = 200". They are not good at answering the questions an AI agent actually has before it touches a luminaire: *which fixtures are in this room, what can they do, what is their blue-light risk group, and is there a safety policy that already wins on this device?*

I've been working on LIP (Lighting Intent Protocol), an open semantic layer that sits **above** DALI/D4i, Matter and DMX rather than replacing them. An agent expresses intent ("illuminance 500 lx, 4000 K in room R201"), and LIP checks capability, resolves conflicts, enforces photobiological and flicker limits, and only then maps it to bus commands.

## The part I care most about: safety is not a prompt hint

With an LLM in the loop, "please don't exceed the safety limit" is a suggestion enforced by whatever the model remembers. In LIP, safety is a protocol rule with a hard priority ordering:

```
(tier, source, time)     tier 0 safety > 1 policy > 2 user > 3 AI
```

For each target device, the engine collects all currently effective intents, sorts them by that key, and picks a winner. If an AI intent loses to a tier-0/tier-1 intent, it is **never applied and never merged** — the execution plan returns `status: "conflict"` with zero actions:

```json
{
  "status": "conflict",
  "actions": [],
  "conflicts": [
    "urn:lip:t:room:R201:lum-01: i-agent-focus (tier 3) outranked by i-safety-max-lux (tier 0)"
  ],
  "suggestions": ["Raise tier / use a stronger source, or release the winning intent first"]
}
```

Compliance is checked on the **winning** intent, right before adapter mapping, so a high-tier safety intent cannot be executed on a non-compliant device either. The checks cover IEC 62471 blue-light risk group, IEEE 1789 flicker percentage vs. frequency, PstLM (IEC TR 61547-1) and SVM (IEC TR 61547-2). Missing measurement data fails closed — no measurement means no permission, not a default pass. Ties that cannot be resolved deterministically also become conflicts instead of last-writer-wins.

Every execution stores a decision trace (`ExecutionPlan.trace`, retrievable via `lip.explain(intent_id)`) with candidates, ranking, compliance reports and rejection reasons, so "why did that light not turn on?" has an auditable answer.

## What's actually implemented

- JSON Schema for `Capability` and `Intent`, Python reference SDK, FastAPI REST server, and an MCP server with 5 tools (`lip.discover`, `lip.describe_capability`, `lip.apply_intent`, `lip.explain`, `lip.release`).
- Adapters for DALI/D4i (DAPC + DT8), Matter clusters, and DMX512/sACN; generic serial/UDP/HTTP gateway transports plus a complete [RS485 DALI vendor adaptation example](https://github.com/kudled001-source/lighting-intent-protocol/tree/master/examples/rs485-dali-gateway) showing framing, byte stuffing, ACK/NAK retries and TransportError handling.
- A [live compliance comparison page](https://kudled001-source.github.io/lighting-intent-protocol/) driven by the real checker, where you can switch between general / office / sensitive profiles and IEEE 1789 RP1/RP2 and see which fixtures get rejected and why.
- 127 passing tests, Apache-2.0.

LIP deliberately does **not** define a new physical transport, do device commissioning, or specify vendor-private gateway frames. Those stay with existing standards and gateway makers.

Repo: https://github.com/kudled001-source/lighting-intent-protocol

I'm especially interested in pushback from people who've built lighting gateways or agent integrations: is `tier` + `source` a sufficient priority model, what capability fields are missing for real fixtures, and would you actually want compliance enforced this strictly at the protocol layer?
