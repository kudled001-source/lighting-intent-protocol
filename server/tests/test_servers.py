"""End-to-end tests for the REST and MCP reference servers.

Run from repo root:
    python -m unittest discover -s server/tests -v
"""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

import unittest

_REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(_REPO_ROOT / "sdk" / "python"))
sys.path.insert(0, str(_REPO_ROOT / "server" / "rest"))
sys.path.insert(0, str(_REPO_ROOT / "server" / "mcp"))


def _intent(**overrides):
    doc = {
        "lip": "1.0",
        "intent_id": "int-e2e-001",
        "tenant": "acme-hq",
        "tier": 3,
        "intent": "atmosphere",
        "target": {"zone": "north-window", "scope": "room"},
        "value": "focus",
        "source": "agent",
        "explain": "e2e test",
    }
    doc.update(overrides)
    return doc


class TestRESTServer(unittest.TestCase):
    def setUp(self):
        from fastapi.testclient import TestClient

        import app as rest_app

        self.client = TestClient(rest_app.app)

    def test_health(self):
        r = self.client.get("/health")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["status"], "ok")

    def test_list_capabilities(self):
        r = self.client.get("/lip/v1/capabilities")
        self.assertEqual(r.status_code, 200)
        self.assertGreaterEqual(len(r.json()), 1)

    def test_apply_intent(self):
        r = self.client.post("/lip/v1/intents", json=_intent())
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["status"], "applied")

    def test_explanation(self):
        self.client.post("/lip/v1/intents", json=_intent())
        r = self.client.get("/lip/v1/explanations/int-e2e-001")
        self.assertEqual(r.status_code, 200)
        self.assertIn("tier", r.json())


class TestMCPServer(unittest.TestCase):
    def setUp(self):
        import server as mcp_srv

        self.srv = mcp_srv

    def _call(self, name, args):
        result = asyncio.run(self.srv.mcp.call_tool(name, args))
        # MCP v1 returns (content, ...); v2 returns CallToolResult with .content.
        content = getattr(result, "content", None)
        if content is None and isinstance(result, (tuple, list)):
            content = result[0]
        return content[0].text if isinstance(content, (list, tuple)) else str(content)

    def test_tool_names(self):
        tools = asyncio.run(self.srv.mcp.list_tools())
        names = [t.name for t in tools]
        for expected in ["lip.discover", "lip.apply_intent", "lip.explain", "lip.release"]:
            self.assertIn(expected, names)

    def test_discover(self):
        text = self._call("lip.discover", {})
        self.assertIsInstance(text, str)
        self.assertIn("lum-001", text)

    def test_apply_and_explain(self):
        applied = self._call("lip.apply_intent", {"intent": _intent()})
        self.assertIn("applied", applied)
        exp = self._call("lip.explain", {"intent_id": "int-e2e-001"})
        self.assertIn("tier", exp)


if __name__ == "__main__":
    unittest.main(verbosity=2)
