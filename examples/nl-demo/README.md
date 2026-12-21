# LIP Natural-Language Demo

End-to-end demo: **natural language → LIP intent → MCP tool → simulated luminaires**.

Type a sentence like "把会议室调成专注模式" and watch it become a validated LIP
intent, get dispatched through `lip.apply_intent`, pass deterministic conflict
resolution, and light up simulated devices — with a full decision trace.

## Run

```bash
# From repo root
pip install -r server/rest/requirements.txt   # fastapi + uvicorn
pip install jsonschema

python examples/nl-demo/app.py
# open http://localhost:8012
```

## What it demonstrates

- **NL → Intent parsing** (`parser.py`)
  - `RuleParser` (default): offline, deterministic, Chinese + English keywords.
    Detects room/zone, intent type, mood/lux, safety tier, TTL.
  - `LLMParser` (optional): OpenAI-compatible endpoint via env vars
    `LIP_LLM_BASE_URL` / `LIP_LLM_API_KEY` / `LIP_LLM_MODEL`; falls back to rules
    when unset. Select "LLM 解析" in the UI.
- **Capability-first control**: an intent only reaches devices that declare the
  capability. E.g. "会议室专注" lights the ceiling luminaire but not the
  whiteboard spot (which only supports `illuminance`/`accent`).
- **Real MCP tool path**: the demo routes through the same `LIPEngine` the MCP
  server exposes; the tool shown in the UI (`lip.apply_intent`) is the one AI
  agents call.
- **Tier priority & safety**: "会议室紧急疏散照明" is parsed as tier 0 (system)
  and outranks ordinary tier-3 agent intents.
- **Explainability**: every action shows its decision trace (candidates, tiers,
  winner, matched location).

## Try these

- 把会议室调成专注模式
- 开放办公区北窗照度调到500勒克斯
- 休息区放松一点
- 走廊省电模式
- 白板区突出主体
- 会议室紧急疏散照明
- 关闭所有灯

## Tests

```bash
python -m unittest discover -s examples/nl-demo/tests -v   # 9 tests
```
