"""LIP compliance visual comparison demo (web UI).

Renders the real :class:`lip.compliance.ComplianceChecker` results for a small
luminaire fleet, so the charts show actual checker output — not hand-written
numbers. The same fleet is compared under several intent profiles and IEEE 1789
practices, making "which luminaire is safe enough for this use" visible.

Run:
    python examples/compliance-demo/app.py
    # open http://localhost:8013
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

_DEMO_DIR = Path(__file__).resolve().parent
_REPO_ROOT = _DEMO_DIR.parents[1]
sys.path.insert(0, str(_REPO_ROOT / "sdk" / "python"))
sys.path.insert(0, str(_DEMO_DIR))

from fixtures import DEFAULT_PROFILE, PROFILES, load_fixtures  # noqa: E402
from lip.compliance import (  # noqa: E402
    FLICKER_STANDARDS,
    PHOTOBIO_STANDARDS,
    ComplianceChecker,
    classify_luminance,
    ieee1789_limit,
    max_exposure_time,
)

app = FastAPI(title="LIP Compliance Demo", version="0.1.0")

_FIXTURES = load_fixtures()
_BY_ID = {cap["id"]: cap for cap in _FIXTURES}
static_dir = _DEMO_DIR / "static"

LEVELS = ("low_risk", "no_observable_effect")


class CheckRequest(BaseModel):
    capability: dict[str, Any]
    intent: dict[str, Any]
    ieee1789_level: str = "low_risk"


def _intent(profile: str) -> dict[str, Any]:
    if profile not in PROFILES:
        raise HTTPException(status_code=404, detail="Unknown profile")
    return {
        "lip": "1.0",
        "intent_id": f"demo-compliance-{profile}",
        "tenant": "demo",
        "tier": 3,
        "intent": "illuminance",
        "target": {"scope": "zone"},
        "value": {"target_lx": 400, "cct_k": 4000},
        "source": "agent",
        "constraints": dict(PROFILES[profile]["constraints"]),
    }


def _device_summary(cap: dict[str, Any], level: str) -> dict[str, Any]:
    """Flatten a capability + its checker report into chart-friendly values."""
    constraints = cap.get("constraints", {}) or {}
    photo = constraints.get("photometry", {}) or {}
    report = ComplianceChecker(ieee1789_level=level).check(cap, _intent(DEFAULT_PROFILE))

    declared_rg = constraints.get("photobiological_risk_group")
    lb = photo.get("lb_w_m2_sr")
    t = photo.get("exposure_time_s")
    if isinstance(lb, (int, float)) and lb >= 0:
        measured_rg = classify_luminance(float(lb))
        plot_lb = float(lb)
        t_max = max_exposure_time(float(lb))
    elif isinstance(t, (int, float)) and t >= 0:
        measured_rg = classify_luminance(max(1e-9, 1e6 / float(t))) if t > 0 else "RG0"
        plot_lb = 1e6 / float(t) if t > 0 else 0.0
        t_max = float(t)
    else:
        measured_rg = None
        plot_lb = None
        t_max = None

    pf = photo.get("flicker_percent")
    freq = photo.get("flicker_frequency_hz")
    flicker_limit = ieee1789_limit(float(freq), level) if isinstance(freq, (int, float)) and freq > 0 else None
    flicker_pass = (
        True if flicker_limit is None
        else (isinstance(pf, (int, float)) and float(pf) <= flicker_limit)
        if isinstance(pf, (int, float)) and isinstance(freq, (int, float))
        else None
    )

    return {
        "id": cap["id"],
        "name": cap.get("name", cap["id"]),
        "use_case": cap.get("use_case", ""),
        "declared_rg": declared_rg,
        "measured_rg": measured_rg,
        "lb_w_m2_sr": plot_lb,
        "t_max_s": t_max,
        "flicker_percent": pf if isinstance(pf, (int, float)) else None,
        "flicker_frequency_hz": freq if isinstance(freq, (int, float)) else None,
        "flicker_limit": flicker_limit,
        "flicker_pass": flicker_pass,
        "pst_lm": photo.get("pst_lm") if isinstance(photo.get("pst_lm"), (int, float)) else None,
        "svm": photo.get("svm") if isinstance(photo.get("svm"), (int, float)) else None,
        "declared_pst_max": constraints.get("flicker_pst_lm_max"),
        "has_photometry": bool(photo),
        "report": report.to_dict(),
    }


@app.get("/")
def index() -> FileResponse:
    return FileResponse(str(static_dir / "index.html"))


@app.get("/api/meta")
def meta() -> dict[str, Any]:
    """Standards constants and selectable profiles for the charts."""
    return {
        "profiles": [
            {"key": key, "label": p["label"], "description": p["description"],
             "constraints": p["constraints"]}
            for key, p in PROFILES.items()
        ],
        "levels": [
            {"key": "low_risk", "label": "RP1 · 低风险"},
            {"key": "no_observable_effect", "label": "RP2 · 无可见效应"},
        ],
        "photobio": PHOTOBIO_STANDARDS,
        "flicker": FLICKER_STANDARDS,
    }


@app.get("/api/devices")
def devices() -> list[dict[str, Any]]:
    return [
        {k: v for k, v in _device_summary(cap, "low_risk").items() if k != "report"}
        for cap in _FIXTURES
    ]


@app.get("/api/compare")
def compare(profile: str = DEFAULT_PROFILE, level: str = "low_risk") -> dict[str, Any]:
    """Run the real checker for every device under one profile + IEEE practice."""
    if profile not in PROFILES:
        raise HTTPException(status_code=404, detail="Unknown profile")
    if level not in LEVELS:
        raise HTTPException(status_code=400, detail="Unknown IEEE 1789 level")
    intent = _intent(profile)
    checker = ComplianceChecker(ieee1789_level=level)
    rows = []
    for cap in _FIXTURES:
        summary = _device_summary(cap, level)
        # _device_summary used the neutral profile for device-side checks; the
        # report is profile-agnostic for those, but re-run under the selected
        # profile to also include intent-side requirements.
        summary["report"] = checker.check(cap, intent).to_dict()
        rows.append(summary)
    return {
        "profile": profile,
        "profile_label": PROFILES[profile]["label"],
        "level": level,
        "devices": rows,
        "totals": {
            "devices": len(rows),
            "compliant": sum(1 for r in rows if r["report"]["compliant"]),
            "with_errors": sum(1 for r in rows if r["report"]["errors"]),
            "with_warnings": sum(1 for r in rows if r["report"]["warnings"]),
        },
    }


@app.post("/api/check")
def check(req: CheckRequest) -> dict[str, Any]:
    """Check arbitrary capability/intent documents through the real checker."""
    if req.ieee1789_level not in LEVELS:
        raise HTTPException(status_code=400, detail="Unknown IEEE 1789 level")
    return ComplianceChecker(ieee1789_level=req.ieee1789_level).check(
        req.capability, req.intent
    ).to_dict()


if static_dir.exists():
    app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8013)
