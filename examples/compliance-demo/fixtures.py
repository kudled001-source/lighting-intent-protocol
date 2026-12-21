"""Luminaire fixtures with real optical measurements for the compliance demo.

Each capability carries a declared risk group / flicker ceiling plus measured
photometry, so the demo can show the interesting cases the checker actually
catches: clean devices, understated hazard, declared-ceiling breaches,
IEEE 1789 failures, and fail-closed gaps.
"""

from __future__ import annotations

from typing import Any

# Intent profiles used by the UI to compare the same device fleet under
# different compliance requirements. Constraints use the schema v0.1 names.
PROFILES: dict[str, dict[str, Any]] = {
    "general": {
        "label": "通用照明",
        "description": "仅执行标准强制限值（IEC 62471 / IEEE 1789 / PstLM / SVM）。",
        "constraints": {},
    },
    "office": {
        "label": "办公 / 阅读",
        "description": "额外要求 RG ≤ RG1、PstLM ≤ 1.0、SVM ≤ 1.0、低频闪风险。",
        "constraints": {
            "max_risk_group": "RG1",
            "max_pst_lm": 1.0,
            "max_svm": 1.0,
            "require_low_flicker_risk": True,
        },
    },
    "sensitive": {
        "label": "敏感人群",
        "description": "严格档：RG ≤ RG0、PstLM ≤ 0.5、SVM ≤ 0.5、低频闪风险；无测量即拒绝。",
        "constraints": {
            "max_risk_group": "RG0",
            "max_pst_lm": 0.5,
            "max_svm": 0.5,
            "require_low_flicker_risk": True,
        },
    },
}

DEFAULT_PROFILE = "general"


def _capability(
    uid: str,
    name: str,
    use_case: str,
    declared_rg: str,
    photometry: dict[str, Any] | None = None,
    declared_pst_max: float | None = None,
) -> dict[str, Any]:
    constraints: dict[str, Any] = {
        "max_power_w": 72,
        "photobiological_risk_group": declared_rg,
    }
    if declared_pst_max is not None:
        constraints["flicker_pst_lm_max"] = declared_pst_max
    if photometry is not None:
        constraints["photometry"] = photometry
    return {
        "lip": "1.0",
        "id": f"urn:lip:demo:compliance:{uid}",
        "tenant": "demo",
        "type": "luminaire",
        "name": name,
        "use_case": use_case,
        "location": {"building": "DEMO", "zone": uid},
        "semantics": [use_case],
        "capabilities": [{"intent": "illuminance", "range_lx": [100, 750]}],
        "constraints": constraints,
    }


def load_fixtures() -> list[dict[str, Any]]:
    """Return capability documents spanning the compliance decision space."""
    return [
        _capability(
            "led-panel-office", "办公 LED 面板灯", "办公", "RG0",
            photometry={
                "lb_w_m2_sr": 40,
                "flicker_percent": 3.0, "flicker_frequency_hz": 200,
                "pst_lm": 0.4, "svm": 0.3,
            },
        ),
        _capability(
            "cheap-fluorescent", "廉价荧光灯管", "走廊", "RG0",
            photometry={
                "lb_w_m2_sr": 70,
                "flicker_percent": 30.0, "flicker_frequency_hz": 100,
                "pst_lm": 1.3, "svm": 0.9,
            },
        ),
        _capability(
            "corridor-emergency", "走廊应急灯", "疏散", "RG1",
            photometry={
                "exposure_time_s": 300,
                "flicker_percent": 6.0, "flicker_frequency_hz": 120,
                "pst_lm": 0.7, "svm": 0.6,
            },
        ),
        _capability(
            "stage-spot", "舞台聚光灯", "舞台", "RG2",
        ),  # declaration only -> warning, office/sensitive fail-closed
        _capability(
            "understated-driver", "驱动虚标筒灯", "办公", "RG0",
            photometry={
                "lb_w_m2_sr": 500,  # actually RG1
                "flicker_percent": 2.0, "flicker_frequency_hz": 300,
                "pst_lm": 0.3, "svm": 0.2,
            },
        ),
        _capability(
            "high-blue-led", "高蓝光投光灯", "工业", "RG2",
            photometry={
                "lb_w_m2_sr": 5_000_000,  # actually RG3
                "flicker_percent": 1.0, "flicker_frequency_hz": 500,
                "pst_lm": 0.2, "svm": 0.1,
            },
        ),
        _capability(
            "hf-flicker-strip", "高频灯带", "装饰", "RG0",
            declared_pst_max=0.5,
            photometry={
                "lb_w_m2_sr": 90,
                "flicker_percent": 90.0, "flicker_frequency_hz": 2000,  # IEEE 1789 unrestricted
                "pst_lm": 0.8, "svm": 1.4,  # but SVM fails + declared ceiling breached
            },
        ),
        _capability(
            "premium-task-lamp", "高端任务台灯", "阅读", "RG0",
            photometry={
                "lb_w_m2_sr": 20,
                "flicker_percent": 1.0, "flicker_frequency_hz": 500,
                "pst_lm": 0.2, "svm": 0.1,
            },
        ),
    ]
