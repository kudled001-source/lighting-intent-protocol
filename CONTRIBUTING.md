# Contributing to LIP

Thanks for helping build an open semantic layer for lighting.

## Ways to contribute
- **Spec feedback** — open an issue on the design in `docs/`
- **Schemas** — propose new intent types or capability fields
- **Adapters** — implement a bridge to Matter, DALI, DMX, or another protocol
- **SDKs** — reference clients in your language of choice
- **Examples** — real-world capability/intent documents

## Ground rules
1. LIP is **vendor-neutral**. No protocol gets privileged treatment in the core spec.
2. **Safety is non-negotiable.** Changes must not weaken photobiological, flicker or power constraints.
3. Any intent-layer change must preserve **explainability** — decisions must be traceable.
4. Keep the core **transport-agnostic**. Transport concerns belong in adapters.

## Workflow
1. Open an issue describing the change.
2. For spec changes, update `docs/lip-v0.1-core-design.md` and the relevant JSON Schema together.
3. Keep examples in `examples/` in sync with schemas.
4. Open a PR. A maintainer will review.

## License
By contributing, you agree your contributions are licensed under Apache-2.0.
