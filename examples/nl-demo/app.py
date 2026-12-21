"""LIP natural-language end-to-end demo (web UI).

Pipeline:
    natural language  ->  RuleParser/LLMParser  ->  LIP intent
    ->  MCP tool `lip.apply_intent`  ->  LIP engine  ->  simulated luminaire
    ->  execution plan + decision trace + live device state

The demo deliberately routes through the SAME engine instance that the MCP
server exposes, so the tools shown in the UI are the real ones AI agents call.

Run:
    python examples/nl-demo/app.py
    # open http://localhost:8012
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

_DEMO_DIR = Path(__file__).resolve().parent
_REPO_ROOT = _DEMO_DIR.parents[1]
sys.path.insert(0, str(_REPO_ROOT / "sdk" / "python"))
sys.path.insert(0, str(_REPO_ROOT / "server" / "mcp"))
sys.path.insert(0, str(_DEMO_DIR))

from fixtures import ROOM_LABELS, ZONE_LABELS, load_fixtures  # noqa: E402
from parser import get_parser  # noqa: E402
from lip import LIPEngine  # noqa: E402

app = FastAPI(title="LIP Natural-Language Demo", version="0.1.0")

# Independent engine for the demo, seeded with the multi-device fixtures.
_engine = LIPEngine()
for _cap in load_fixtures():
    _engine.register_capability(_cap)

_counter = 0
static_dir = _DEMO_DIR / "static"


class NLRequest(BaseModel):
    text: str
    mode: str = "rule"  # rule | llm


def _device_view() -> list[dict[str, Any]]:
    """Snapshot of every device with its simulated live state."""
    state = getattr(_engine.adapter, "state", {})
    out = []
    for cap in _engine.list_capabilities():
        live = state.get(cap["id"], {})
        out.append(
            {
                "id": cap["id"],
                "tenant": cap["tenant"],
                "room": cap["location"].get("room"),
                "room_label": ROOM_LABELS.get(cap["location"].get("room"), cap["location"].get("room")),
                "zone": cap["location"].get("zone"),
                "zone_label": ZONE_LABELS.get(cap["location"].get("zone"), cap["location"].get("zone")),
                "semantics": cap.get("semantics", []),
                "supported_intents": [c["intent"] for c in cap.get("capabilities", [])],
                "constraints": cap.get("constraints", {}),
                "live": live,
            }
        )
    return out


@app.get("/")
def index() -> FileResponse:
    return FileResponse(str(static_dir / "index.html"))


@app.get("/api/devices")
def devices() -> list[dict[str, Any]]:
    return _device_view()


@app.post("/api/nl")
def natural_language(req: NLRequest) -> dict[str, Any]:
    global _counter
    _counter += 1
    parser = get_parser(req.mode)
    parsed = parser.parse(req.text, _counter)

    # Route through the real MCP tool logic (lip.apply_intent) by calling the
    # same engine method the MCP server exposes.
    plan = _engine.apply_intent(parsed.intent)
    trace = _engine.explain(parsed.intent["intent_id"])

    return {
        "text": req.text,
        "parse": parsed.to_dict(),
        "plan": plan.to_dict(),
        "trace": trace,
        "devices": _device_view(),
    }


@app.post("/api/reset")
def reset() -> dict[str, Any]:
    """Clear simulated device state and intents for a fresh demo run."""
    global _counter
    from lip import LIPEngine

    _engine.__init__()  # reinitialize engine
    for _cap in load_fixtures():
        _engine.register_capability(_cap)
    _counter = 0
    return {"reset": True, "devices": _device_view()}


if static_dir.exists():
    app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8012)
