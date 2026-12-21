"""Multi-device demo fixtures for the natural-language LIP demo.

A small building with four zones, each with distinct semantic roles, so natural
language like "make the meeting room focused" can resolve to a concrete device.
"""

from __future__ import annotations


def _lum(uid, room, zone, semantics, intents, max_power=65, rg="RG0"):
    caps = []
    for spec in intents:
        name = spec[0]
        if name == "illuminance":
            caps.append(
                {
                    "intent": "illuminance",
                    "range_lx": [100, 750],
                    "spectrum": {"cct_k": [2700, 6500], "cri_min": 80},
                    "dimming": "continuous",
                }
            )
        elif name == "atmosphere":
            caps.append({"intent": "atmosphere", "supported": list(spec[1])})
        else:
            caps.append({"intent": name})
    return {
        "lip": "1.0",
        "id": f"urn:lip:h1:3f:{room}:{zone}:{uid}",
        "tenant": "acme-hq",
        "type": "luminaire",
        "location": {"building": "H1", "floor": 3, "room": room, "zone": zone},
        "semantics": semantics,
        "capabilities": caps,
        "telemetry": ["power_w", "temperature_c", "operating_hours", "faults"],
        "constraints": {
            "max_power_w": max_power,
            "flicker_pst_lm_max": 1.0,
            "photobiological_risk_group": rg,
        },
        "bridge": {"protocol": "dali-2", "address": zone},
    }


def load_fixtures() -> list[dict]:
    """Return capability documents for the demo building."""
    return [
        _lum("lum-001", "meeting-room", "ceiling", ["task", "focus"],
             [("illuminance", None), ("atmosphere", ["focus", "relax", "energize"])]),
        _lum("lum-002", "meeting-room", "whiteboard", ["task", "accent"],
             [("illuminance", None), ("accent", None)]),
        _lum("lum-003", "open-office", "north-window", ["task", "ambient"],
             [("illuminance", None), ("atmosphere", ["focus", "relax", "energize"])]),
        _lum("lum-004", "open-office", "south-window", ["ambient", "wash"],
             [("illuminance", None), ("atmosphere", ["relax", "energize"])]),
        _lum("lum-005", "corridor", "main", ["circulation", "emergency"],
             [("illuminance", None)], max_power=40, rg="RG1"),
        _lum("lum-006", "lounge", "sofa", ["ambient", "focus"],
             [("illuminance", None), ("atmosphere", ["relax", "focus"])]),
    ]


ROOM_LABELS = {
    "meeting-room": "会议室",
    "open-office": "开放办公区",
    "corridor": "走廊",
    "lounge": "休息区",
}

ZONE_LABELS = {
    "ceiling": "天花板",
    "whiteboard": "白板区",
    "north-window": "北窗",
    "south-window": "南窗",
    "main": "主通道",
    "sofa": "沙发区",
}
