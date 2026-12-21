"""LIP MCP Server — the protocol's key differentiator (spec §6).

Exposes LIP as first-class tools for AI agents. Compatible with both MCP v1
(FastMCP) and MCP v2 (MCPServer); the decorator API is identical.

Tools (spec §6):
    lip.discover            list available devices and semantic capabilities
    lip.describe_capability full capability description of one device
    lip.apply_intent        submit an intent, return plan + explanation
    lip.explain             explain a decision
    lip.release             release an intent, fall back to higher policy

Run (stdio, for an MCP client):
    python server/mcp/server.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

_REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(_REPO_ROOT / "sdk" / "python"))

from lip import LIPEngine  # noqa: E402

# MCP v2 renamed FastMCP -> MCPServer; support both.
try:  # v1
    from mcp.server.fastmcp import FastMCP as _Server
except ImportError:  # v2
    from mcp.server.mcpserver import MCPServer as _Server

mcp = _Server(name="lip", instructions="Lighting Intent Protocol v0.1 — semantic lighting control")

_engine = LIPEngine()


def _bootstrap() -> None:
    example = _REPO_ROOT / "examples" / "capability-luminaire.json"
    if example.exists():
        _engine.register_capability(json.loads(example.read_text(encoding="utf-8")))


_bootstrap()


@mcp.tool(name="lip.discover")
def lip_discover(tenant: str | None = None) -> str:
    """List available lighting devices and their semantic capabilities.

    Returns AI-readable capability summaries. Use this first to learn what
    devices exist and what intents each supports before applying an intent.
    """
    caps = _engine.list_capabilities(tenant=tenant)
    return json.dumps(
        [
            {
                "id": c["id"],
                "tenant": c["tenant"],
                "type": c["type"],
                "location": c["location"],
                "semantics": c.get("semantics", []),
                "supported_intents": [x["intent"] for x in c.get("capabilities", [])],
            }
            for c in caps
        ],
        ensure_ascii=False,
    )


@mcp.tool(name="lip.describe_capability")
def lip_describe_capability(device_id: str) -> str:
    """Return the full capability description of a device, including hard
    safety constraints (max power, flicker, photobiological risk group)."""
    cap = _engine.get_capability(device_id)
    if cap is None:
        return json.dumps({"error": "device_not_found", "device_id": device_id}, ensure_ascii=False)
    return json.dumps(cap.to_dict(), ensure_ascii=False)


@mcp.tool(name="lip.apply_intent")
def lip_apply_intent(intent: dict[str, Any]) -> str:
    """Submit a semantic lighting intent and return the execution plan.

    The intent must include: lip ('1.0'), intent_id, tenant, tier (0-3),
    intent (one of illuminance/atmosphere/accent/circadian/energy/release),
    target ({scope, ...}). Optional: value, constraints, ttl_seconds,
    explain, source. Safety constraints and tier rules are enforced;
    conflicts are returned explicitly and never silently overwritten.
    """
    plan = _engine.apply_intent(intent)
    return json.dumps(plan.to_dict(), ensure_ascii=False)


@mcp.tool(name="lip.explain")
def lip_explain(intent_id: str) -> str:
    """Explain why an intent was executed, rejected or outranked — returns
    the decision trace including candidate intents and their tiers."""
    return json.dumps(_engine.explain(intent_id), ensure_ascii=False)


@mcp.tool(name="lip.release")
def lip_release(intent_id: str) -> str:
    """Release an intent and fall back to the next effective policy.
    Use this to end atmosphere scenes or clear agent-generated intents."""
    return json.dumps(_engine.release(intent_id), ensure_ascii=False)


if __name__ == "__main__":
    mcp.run(transport="stdio")
