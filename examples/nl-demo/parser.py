"""Natural language -> LIP intent parser.

Two implementations:
  - RuleParser (default): deterministic, offline, no API key. Handles Chinese
    and English phrases. Good for demos and the conformance suite.
  - LLMParser (optional): calls an OpenAI-compatible chat endpoint and asks the
    model to emit a LIP intent JSON. Requires `openai` or a compatible client.

The parser never decides safety/tenant policy — it only produces a draft intent.
The LIP engine still validates tier, scope and constraints.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any, Callable

TENANT = "acme-hq"

# Room / zone vocabulary (Chinese + English) -> canonical location fields.
ROOM_PATTERNS = {
    "meeting-room": ["会议室", "meeting room", "meeting-room"],
    "open-office": ["开放办公区", "办公区", "办公室", "工位", "open office", "open-office"],
    "corridor": ["走廊", "过道", "通道", "corridor"],
    "lounge": ["休息区", "茶水间", "休息室", "lounge", "break room"],
}
ZONE_PATTERNS = {
    "north-window": ["北窗", "靠窗北侧", "north window", "north-window"],
    "south-window": ["南窗", "南侧窗", "south window", "south-window"],
    "whiteboard": ["白板", "whiteboard"],
    "ceiling": ["天花板", "顶灯", "ceiling"],
    "sofa": ["沙发", "sofa"],
    "main": ["主通道", "main corridor"],
}

# Intent detection, ordered by specificity.
INTENT_RULES: list[tuple[str, Callable[[str], bool]]] = [
    ("release", lambda t: any(k in t for k in ["关闭", "关掉", "熄灯", "全关", "恢复默认", "释放", "turn off", "release", "reset"])),
    ("energy", lambda t: any(k in t for k in ["省电", "节能", "能耗", "低碳", "energy sav", "eco mode", "省点电"])),
    ("accent", lambda t: any(k in t for k in ["突出", "重点照明", "强调", "聚焦主体", "accent", "highlight"])),
    ("circadian", lambda t: any(k in t for k in ["节律", " circadian", "生理钟", "日光节律", "早晨模式", "夜间模式"])),
    ("illuminance", lambda t: bool(re.search(r"\d+\s*(lx|lux|勒克斯|照度)", t)) or any(k in t for k in ["照度", "调到", "亮度", "lux", "brighter", "dimmer"])),
    ("atmosphere", lambda t: any(k in t for k in ["专注", "集中", "放松", "休闲", "活力", "提神", "专注模式", "氛围", "focus", "relax", "energize", "mood"])),
]

MOOD_RULES = {
    "focus": ["专注", "集中", "工作模式", "focus", "concentrate"],
    "relax": ["放松", "休闲", "轻松", "relax", "chill"],
    "energize": ["活力", "提神", " energetic", "energize", "激活"],
}

PHASE_RULES = {
    "morning": ["早晨", "早上", "morning"],
    "day": ["白天", "日间", "day"],
    "evening": ["傍晚", "晚上", "evening"],
    "night": ["夜间", "深夜", "night"],
}


@dataclass
class ParseResult:
    intent: dict[str, Any]
    matched: dict[str, Any]
    confidence: float
    parser: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "intent": self.intent,
            "matched": self.matched,
            "confidence": round(self.confidence, 2),
            "parser": self.parser,
        }


class RuleParser:
    """Deterministic rule-based parser — the default, offline implementation."""

    name = "rule"

    def __init__(self, tenant: str = TENANT) -> None:
        self.tenant = tenant

    def parse(self, text: str, counter: int = 1) -> ParseResult:
        t = text.strip().lower()
        matched: dict[str, Any] = {"raw": text}

        # Location
        room = next((r for r, kws in ROOM_PATTERNS.items() if any(k in t for k in kws)), None)
        zone = next((z for z, kws in ZONE_PATTERNS.items() if any(k in t for k in kws)), None)
        if room:
            matched["room"] = room
        if zone:
            matched["zone"] = zone

        target: dict[str, Any] = {}
        if zone:
            target["zone"] = zone
        if room:
            target["room"] = room
        if zone or room:
            target["scope"] = "zone" if zone and not room else "room"
        else:
            target["scope"] = "building"  # no location -> whole building

        # Intent type
        intent_type = "atmosphere"  # sensible default
        for name, test in INTENT_RULES:
            if test(t):
                intent_type = name
                break
        matched["intent_type"] = intent_type

        # Value / params
        value: Any = None
        if intent_type == "atmosphere":
            for mood, kws in MOOD_RULES.items():
                if any(k in t for k in kws):
                    value = mood
                    break
            if value is None:
                value = "focus"  # default mood
            matched["mood"] = value
        elif intent_type == "circadian":
            for phase, kws in PHASE_RULES.items():
                if any(k in t for k in kws):
                    value = phase
                    break
            if value is None:
                value = "day"
            matched["phase"] = value
        elif intent_type == "illuminance":
            m = re.search(r"(\d+)\s*(?:lx|lux|勒克斯)", t)
            if m:
                value = {"target_lx": int(m.group(1))}
                matched["target_lx"] = int(m.group(1))
            else:
                if any(k in t for k in ["暗", "dim", "调低"]):
                    value = {"target_lx": 200}
                    matched["target_lx"] = 200
                elif any(k in t for k in ["亮", "brighter", "调高"]):
                    value = {"target_lx": 650}
                    matched["target_lx"] = 650
                else:
                    value = {"target_lx": 400}
        elif intent_type == "accent":
            value = {"contrast_ratio": 3.0}
        elif intent_type == "energy":
            value = {"comfort_floor": 200}

        # Tier: safety keywords force T0; explicit "policy" language -> T1.
        tier = 3
        source = "agent"
        if any(k in t for k in ["应急", "紧急", "疏散", "安全", "emergency"]):
            tier = 0
            source = "system"
            intent_type = "illuminance" if intent_type != "release" else intent_type
            if intent_type == "illuminance":
                value = {"target_lx": 500}
        elif any(k in t for k in ["策略", "节能规定", "policy"]):
            tier = 1
            source = "policy"
        elif any(k in t for k in ["我要求", "请务必", "用户偏好"]):
            tier = 2
            source = "human"

        # TTL: scenes expire, illuminance/release do not (spec §9.3).
        ttl = {"atmosphere": 14400, "accent": 14400, "circadian": 28800, "energy": 3600}.get(intent_type)

        intent: dict[str, Any] = {
            "lip": "1.0",
            "intent_id": f"int-nl-{counter:03d}",
            "tenant": self.tenant,
            "tier": tier,
            "intent": intent_type,
            "target": target,
            "source": source,
            "explain": text.strip(),
        }
        if value is not None:
            intent["value"] = value
        if ttl is not None:
            intent["ttl_seconds"] = ttl

        confidence = 0.9 if (room or zone) and value is not None else 0.75
        return ParseResult(intent=intent, matched=matched, confidence=confidence, parser=self.name)


class LLMParser:
    """Optional LLM-backed parser using an OpenAI-compatible chat endpoint.

    Set env: LIP_LLM_BASE_URL, LIP_LLM_API_KEY, LIP_LLM_MODEL.
    Uses only the standard library (urllib) — no extra dependency required.
    Falls back to RuleParser on any error if `fallback=True`.
    """

    name = "llm"

    SYSTEM_PROMPT = """You are a LIP (Lighting Intent Protocol v0.1) parser.
Convert the user's natural-language lighting request into a single LIP intent JSON object.
Output ONLY valid JSON, no markdown. Fields:
- lip: "1.0"
- intent_id: string
- tenant: "acme-hq"
- tier: 0(safety) 1(policy) 2(user) 3(agent AI)
- intent: one of illuminance|atmosphere|accent|circadian|energy|release
- target: {scope: device|zone|room|building, room?, zone?, device?}
- value: intent-specific (mood string for atmosphere; {target_lx, cct_k} for illuminance; phase for circadian)
- ttl_seconds: integer or omit
- explain: short Chinese reason
Rooms: meeting-room(会议室), open-office(开放办公区), corridor(走廊), lounge(休息区).
Zones: ceiling, whiteboard, north-window, south-window, main, sofa.
Never set tier below 3 unless the user explicitly asks for safety/policy."""  # noqa: E501

    def __init__(self, tenant: str = TENANT, fallback: bool = True) -> None:
        import os

        self.tenant = tenant
        self.fallback = fallback
        self.base_url = os.environ.get("LIP_LLM_BASE_URL", "https://api.openai.com/v1")
        self.api_key = os.environ.get("LIP_LLM_API_KEY", "")
        self.model = os.environ.get("LIP_LLM_MODEL", "gpt-4o-mini")
        self._rule = RuleParser(tenant)

    def parse(self, text: str, counter: int = 1) -> ParseResult:
        if not self.api_key:
            if self.fallback:
                r = self._rule.parse(text, counter)
                r.parser = "rule (llm unavailable)"
                return r
            raise RuntimeError("LIP_LLM_API_KEY not set")
        try:
            payload = {
                "model": self.model,
                "messages": [
                    {"role": "system", "content": self.SYSTEM_PROMPT},
                    {"role": "user", "content": text},
                ],
                "response_format": {"type": "json_object"},
                "temperature": 0,
            }
            import urllib.request

            req = urllib.request.Request(
                f"{self.base_url.rstrip('/')}/chat/completions",
                data=json.dumps(payload).encode("utf-8"),
                headers={
                    "content-type": "application/json",
                    "authorization": f"Bearer {self.api_key}",
                },
            )
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            content = data["choices"][0]["message"]["content"]
            intent = json.loads(content)
            intent["intent_id"] = f"int-nl-{counter:03d}"
            intent["tenant"] = self.tenant
            return ParseResult(
                intent=intent,
                matched={"raw": text, "llm_model": self.model},
                confidence=0.95,
                parser=self.name,
            )
        except Exception:
            if self.fallback:
                r = self._rule.parse(text, counter)
                r.parser = "rule (llm error fallback)"
                return r
            raise


def get_parser(mode: str = "rule", **kwargs) -> RuleParser | LLMParser:
    return LLMParser(**kwargs) if mode == "llm" else RuleParser(**kwargs)
