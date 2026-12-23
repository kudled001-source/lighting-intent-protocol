# LIP Roadmap

## v0.1 — Draft (current, feature-complete)
- [x] Core design: capability & intent layers
- [x] JSON Schema definitions (capability, intent)
- [x] Example documents
- [x] Python SDK: models, validator, tier-based conflict resolution, TTL, tenancy
- [x] Simulated adapter (intent → parameters, constraint clamping)
- [x] REST reference implementation (FastAPI, 6 endpoints)
- [x] MCP server reference implementation (5 tools, v1/v2 compatible)
- [x] Test suite (127 tests: 75 SDK incl. 33 adapter/gateway + 28 compliance + 7 REST/MCP e2e + 9 NL demo + 15 compliance demo + 21 RS485 vendor example)
- [x] Schema validation CI (already configured)
- [x] End-to-end demo: natural language → LIP → simulated luminaires (web UI)
- [x] Real protocol adapter skeletons (DALI/D4i, Matter, DMX/sACN) + Transport abstraction
- [x] Photobiological / flicker automated compliance checks — IEC 62471, IEEE 1789, IEC TR 61547-1/-2 (spec §9.6)
- [x] Compliance visual comparison page — standards curves, device dots, profile comparison (web UI + GitHub Pages public link)
- [x] Hardware integration: real gateway Transports (serial/UDP/vendor HTTP) + config-driven router binding
- [x] Vendor adaptation example: RS485 DALI gateway (framing, escaping, ACK/NAK retries, all DALI sub-frames)

## v0.2 — Context layer
- Standardized context semantics: presence, space, environment, energy, wellbeing
- Richer intent vocabulary: scene understanding, multi-objective optimization

## v0.3 — Adaptive loop
- Explainability traces, rollback, learning feedback
- Measurement feedback loop (telemetry → compliance re-evaluation)

## Beyond
- [x] Priority authority model (tier, spec §9.2) — done in v0.1
- [x] Intent TTL / expiry semantics (spec §9.3) — done in v0.1
- [x] Multi-tenant scope isolation (spec §9.4) — done in v0.1
- [x] Photobiological / flicker automated compliance (spec §9.6) — done in v0.1
- [ ] Capability tag taxonomy (schema.org-style)
- [ ] Certification discussion / conformance suite (spec §9.5)
- [ ] Context layer adapters (presence, environment sensors)

See [docs/lip-v0.1-core-design.md](docs/lip-v0.1-core-design.md) for the full specification and key decisions.
