# LIP — Lighting Intent Protocol

> An open, AI-native semantic protocol for lighting control.
> Describe **what you want**, not **which channel to dim**.

LIP is an open-source protocol that gives AI agents and humans a shared language
to express *intent* for lighting systems — and a safe, explainable path from
intent to execution across DALI, Matter, DMX and more.

## Why LIP

Existing lighting protocols are excellent at moving parameters around:

| Protocol | Strength | Gap for AI |
|---|---|---|
| DALI / D4i | In-luminaire data, asset & energy | Command-oriented, no semantic intent |
| Matter | Cross-ecosystem interoperability | Device model, not intent model |
| TALQ | CMS ↔ gateway management | Outdoor lighting, command-style |
| DMX / sACN | Stage lighting transport | Raw channel values, no semantics |

None of them answer: *"How does an AI understand what a luminaire can do, and how
does it safely express what it wants?"* LIP is the missing semantic layer.

## Core ideas

- **Capability layer** — Machines describe what they can do in an AI-readable way.
- **Intent layer** — AI expresses goals (`focus`, `energize`, `illuminance`), not parameters.
- **Safety by design** — Photobiological, flicker and power limits are hard constraints in the schema.
- **Explainable** — Every intent execution carries a reason trace.
- **MCP-native** — First-class Model Context Protocol tools for AI agents.

LIP does **not** replace DALI, Matter or DMX. It sits above them and maps intent
to their parameters through adapters.

```
   AI Agent / LLM
        │  intent
        ▼
   ┌─────────────┐
   │  LIP core   │   capability · intent · (context · adaptive, planned)
   └──────┬──────┘
          ▼
   ┌─────────────┐
   │  Adapters   │   Matter · DALI/D4i · DMX/sACN · BLE Mesh
   └─────────────┘
```

## Repository layout

```
docs/        Specification and design documents
schema/      JSON Schema definitions (versioned)
examples/    Example capability & intent documents
sdk/         Reference SDKs (planned)
adapters/    Protocol adapters (planned)
```

## Quick start

```bash
# Validate an intent document against the v0.1 schema
python -m jsonschema --instance examples/intent-focus.json schema/v0.1/intent.schema.json

# Browse the core design
cat docs/lip-v0.1-core-design.md
```

## Status

**v0.1 — Draft.** Core design is defined; reference implementation is in progress.
See [ROADMAP.md](ROADMAP.md) and the [specification](docs/lip-v0.1-core-design.md).

Contributions and discussion are welcome — see [CONTRIBUTING.md](CONTRIBUTING.md).

## License

Apache-2.0. See [LICENSE](LICENSE).
