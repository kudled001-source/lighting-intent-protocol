# LIP — Lighting Intent Protocol

> An open, AI-native semantic protocol for lighting control.
> Describe **what you want**, not **which channel to dim**.

LIP is an open-source protocol that gives AI agents and humans a shared language
to express *intent* for lighting systems — and a safe, explainable path from
intent to execution across DALI, Matter, DMX and more.

**Live demo:** [Compliance visual comparison](https://kudled001-source.github.io/lighting-intent-protocol/) — IEC 62471 / IEEE 1789 / PstLM / SVM charts driven by the real checker (GitHub Pages).

**Introduction (中文):** [AI 会调光，但不懂「我要专注」——LIP 补上照明协议的语义层](docs/LIP-INTRO.md) · [PDF 版](docs/LIP-INTRO.pdf)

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
docs/              Specification and design documents
schema/v0.1/       JSON Schema definitions (capability, intent)
examples/          Example capability & intent documents
examples/nl-demo/  Natural-language end-to-end demo (web UI)
examples/compliance-demo/  Photobiological / flicker compliance visual comparison (web UI)
examples/rs485-dali-gateway/  Vendor example: RS485 DALI gateway Transport adaptation
sdk/python/lip/    Python reference SDK (engine, validator, adapters)
server/rest/       FastAPI REST reference service
server/mcp/        MCP server (AI-agent native tools)
adapters/          Protocol adapters + gateway transports (serial/UDP/HTTP) + docs
```

## Quick start

```bash
# 1. Install the only core dependency
pip install jsonschema

# 2. Run the SDK tests (75 tests)
python -m unittest discover -s sdk/python/tests -v

# 3. Start the REST service
pip install -r server/rest/requirements.txt
python server/rest/app.py
#   curl http://localhost:8000/lip/v1/capabilities
#   curl -X POST http://localhost:8000/lip/v1/intents \
#        -H 'content-type: application/json' -d @examples/intent-focus.json

# 4. Run the MCP server (stdio, for an AI agent client)
pip install -r server/mcp/requirements.txt
python server/mcp/server.py

# 5. Natural-language end-to-end demo (web UI)
python examples/nl-demo/app.py     # open http://localhost:8012

# 6. Compliance visual comparison (web UI)
python examples/compliance-demo/app.py   # open http://localhost:8013
#    live: https://kudled001-source.github.io/lighting-intent-protocol/
#    static build for Pages: python examples/compliance-demo/build_static.py

# 7. Bind real gateways (serial / UDP / vendor HTTP)
from lip import LIPEngine
engine = LIPEngine()
engine.use_router({"dali-2": {"kind": "serial", "port": "COM3"}})

# 8. Vendor-specific RS485 DALI gateway adaptation example (offline)
python examples/rs485-dali-gateway/demo.py

# Run all tests (127 total)
python -m unittest discover -s sdk/python/tests
python -m unittest discover -s server/tests
python -m unittest discover -s examples/nl-demo/tests
python -m unittest discover -s examples/compliance-demo/tests
python -m unittest discover -s examples/rs485-dali-gateway/tests

# Browse the core design
cat docs/lip-v0.1-core-design.md
```

## MCP tools (AI-agent native)

| Tool | Purpose |
|---|---|
| `lip.discover` | List available devices and semantic capabilities |
| `lip.describe_capability` | Full capability description incl. safety constraints |
| `lip.apply_intent` | Submit an intent; return plan + explanation |
| `lip.explain` | Explain a decision (candidates, tiers, winner) |
| `lip.release` | Release an intent and fall back to higher policy |

## Status

**v0.1 — Draft.** Core design, JSON Schemas, Python SDK, REST service, MCP
server, natural-language demo, real-protocol adapter skeletons (DALI/D4i,
Matter, DMX/sACN), concrete gateway `Transport` implementations (serial/UDP/
vendor HTTP), automated photobiological/flicker compliance checks
(IEC 62471, IEEE 1789, IEC TR 61547) and a visual compliance comparison page
(published on GitHub Pages) are implemented and tested (127 tests passing).
Gateway binding is config-driven; a complete vendor-specific RS485 DALI
adaptation example is included under `examples/rs485-dali-gateway/`.
See [ROADMAP.md](ROADMAP.md) and the [specification](docs/lip-v0.1-core-design.md).

Contributions and discussion are welcome — see [CONTRIBUTING.md](CONTRIBUTING.md).

## License

Apache-2.0. See [LICENSE](LICENSE).
