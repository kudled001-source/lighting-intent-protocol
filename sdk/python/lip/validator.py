"""Schema + semantic validation for LIP documents (spec §4, §5, §9)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .errors import ValidationError

_REPO_ROOT = Path(__file__).resolve().parents[3]  # sdk/python/lip -> repo root
_SCHEMA_DIR = _REPO_ROOT / "schema" / "v0.1"

_CORE_SEMANTICS = {"task", "ambient", "accent", "focus", "wash", "emergency", "circulation"}
_INTENT_TYPES = {"illuminance", "atmosphere", "accent", "circadian", "energy", "release"}


def _load_schema(name: str) -> dict[str, Any]:
    path = _SCHEMA_DIR / name
    if not path.exists():
        raise ValidationError(f"Schema file not found: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


class Validator:
    """Validates capability and intent documents against v0.1 schemas plus semantic rules."""

    def __init__(self, strict: bool = True):
        """
        :param strict: if True, require jsonschema to be installed for full
                       structural validation. If False, fall back to a built-in
                       subset check when jsonschema is unavailable.
        """
        self.strict = strict
        self._jsonschema = None
        try:
            import jsonschema  # type: ignore

            self._jsonschema = jsonschema
        except ImportError:
            if strict:
                raise ValidationError("jsonschema is required; install it with `pip install jsonschema`")

    def validate_capability(self, doc: dict[str, Any]) -> dict[str, Any]:
        self._schema_check(doc, "capability.schema.json", "capability")
        self._semantic_capability(doc)
        return doc

    def validate_intent(self, doc: dict[str, Any]) -> dict[str, Any]:
        self._schema_check(doc, "intent.schema.json", "intent")
        self._semantic_intent(doc)
        return doc

    def _schema_check(self, doc: dict[str, Any], schema_file: str, kind: str) -> None:
        if self._jsonschema is None:
            self._subset_check(doc, kind)
            return
        schema = _load_schema(schema_file)
        validator_cls = self._jsonschema.validators.validator_for(schema)
        validator_cls.check_schema(schema)
        errors = sorted(validator_cls(schema).iter_errors(doc), key=lambda e: list(e.path))
        if errors:
            e = errors[0]
            path = ".".join(str(p) for p in e.path) or "(root)"
            raise ValidationError(
                f"Invalid {kind} document at {path}: {e.message}",
                details={"path": path, "error_count": len(errors)},
            )

    def _subset_check(self, doc: dict[str, Any], kind: str) -> None:
        """Minimal validation when jsonschema is not installed."""
        if kind == "capability":
            required = ["lip", "id", "tenant", "type", "location", "capabilities", "constraints"]
        else:
            required = ["lip", "intent_id", "tenant", "tier", "intent", "target"]
        missing = [k for k in required if k not in doc]
        if missing:
            raise ValidationError(f"Missing required fields: {missing}")
        if doc.get("lip") != "1.0":
            raise ValidationError("Unsupported LIP version; expected '1.0'")

    def _semantic_capability(self, doc: dict[str, Any]) -> None:
        for tag in doc.get("semantics", []):
            if tag.startswith("vendor:"):
                continue
            if tag not in _CORE_SEMANTICS:
                raise ValidationError(f"Unknown semantic tag: {tag}")
        for cap in doc.get("capabilities", []):
            if cap.get("intent") not in _INTENT_TYPES:
                raise ValidationError(f"Unknown intent type in capability: {cap.get('intent')}")

    def _semantic_intent(self, doc: dict[str, Any]) -> None:
        if doc.get("intent") not in _INTENT_TYPES:
            raise ValidationError(f"Unknown intent type: {doc.get('intent')}")
        if "ttl_seconds" in doc and "expires_at" in doc:
            raise ValidationError("Specify either ttl_seconds or expires_at, not both")
