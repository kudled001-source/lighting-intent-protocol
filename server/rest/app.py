"""LIP REST reference service.

Implements the endpoints defined in spec §6. Wraps the LIPEngine and exposes
capabilities, intents, explanations and release over HTTP.

Run:
    python server/rest/app.py
    # or: uvicorn app:app --app-dir server/rest --port 8000

Then try:
    curl http://localhost:8000/lip/v1/capabilities
    curl -X POST http://localhost:8000/lip/v1/intents \\
         -H 'content-type: application/json' \\
         -d @examples/intent-focus.json
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

_REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(_REPO_ROOT / "sdk" / "python"))

from lip import LIPEngine  # noqa: E402
from lip.errors import LIPError  # noqa: E402

app = FastAPI(
    title="LIP REST Reference Service",
    description="Lighting Intent Protocol v0.1 — semantic lighting control API",
    version="0.1.0",
)

_engine = LIPEngine()


def _bootstrap() -> None:
    """Load example capabilities so the service is useful out of the box."""
    example = _REPO_ROOT / "examples" / "capability-luminaire.json"
    if example.exists():
        _engine.register_capability(json.loads(example.read_text(encoding="utf-8")))


_bootstrap()


class StatusResponse(BaseModel):
    status: str
    service: str = "lip-rest"
    version: str = "0.1.0"


@app.get("/", tags=["meta"])
def root() -> dict[str, Any]:
    return {
        "service": "LIP REST Reference Service",
        "version": "0.1.0",
        "spec": "docs/lip-v0.1-core-design.md",
        "endpoints": ["/lip/v1/capabilities", "/lip/v1/intents", "/lip/v1/explanations/{id}"],
    }


@app.get("/health", response_model=StatusResponse, tags=["meta"])
def health() -> StatusResponse:
    return StatusResponse(status="ok")


@app.get("/lip/v1/capabilities", tags=["capability"])
def list_capabilities(tenant: str | None = None, zone: str | None = None) -> list[dict[str, Any]]:
    filters = {"zone": zone} if zone else {}
    return _engine.list_capabilities(tenant=tenant, **filters)


@app.get("/lip/v1/capabilities/{device_id}", tags=["capability"])
def get_capability(device_id: str) -> dict[str, Any]:
    cap = _engine.get_capability(device_id)
    if cap is None:
        raise HTTPException(status_code=404, detail="Capability not found")
    return cap.to_dict()


@app.post("/lip/v1/intents", tags=["intent"])
def apply_intent(intent: dict[str, Any]) -> dict[str, Any]:
    plan = _engine.apply_intent(intent)
    return plan.to_dict()


@app.get("/lip/v1/intents", tags=["intent"])
def list_intents(tenant: str | None = None, active_only: bool = True) -> list[dict[str, Any]]:
    return _engine.list_intents(tenant=tenant, active_only=active_only)


@app.get("/lip/v1/intents/{intent_id}", tags=["intent"])
def get_intent(intent_id: str) -> dict[str, Any]:
    intent = _engine.get_intent(intent_id)
    if intent is None:
        raise HTTPException(status_code=404, detail="Intent not found")
    return intent


@app.post("/lip/v1/intents/{intent_id}/release", tags=["intent"])
def release_intent(intent_id: str) -> dict[str, Any]:
    return _engine.release(intent_id)


@app.get("/lip/v1/explanations/{intent_id}", tags=["intent"])
def explain(intent_id: str) -> dict[str, Any]:
    return _engine.explain(intent_id)


@app.get("/lip/v1/devices/{device_id}/status", tags=["capability"])
def device_status(device_id: str) -> dict[str, Any]:
    return _engine.get_status(device_id)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8000)
