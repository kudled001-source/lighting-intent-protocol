"""Build a self-contained static version of the compliance comparison page.

The live demo (``app.py``) calls ``ComplianceChecker`` on every browser request.
GitHub Pages and other static hosts have no Python backend, so this script runs
the *same* checker at build time for every profile x IEEE 1789 practice pair and
embeds the results as ``window.LIP_STATIC_DATA`` in ``data.js``.

All charts, selectors and the detail panel keep working offline with zero API
calls; the numbers are real checker output, not hand-written sample data.

Usage:
    python examples/compliance-demo/build_static.py
    python examples/compliance-demo/build_static.py --out /path/to/site
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

_DEMO_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(_DEMO_DIR))

import app as demo_app  # noqa: E402


def build_payload() -> dict[str, Any]:
    """Precompute meta + every profile/level comparison via the real checker."""
    comparisons = {
        f"{profile}::{level}": demo_app.compare(profile, level)
        for profile in demo_app.PROFILES
        for level in demo_app.LEVELS
    }
    return {
        "generator": "examples/compliance-demo/build_static.py",
        "meta": demo_app.meta(),
        "comparisons": comparisons,
    }


def build(out_dir: Path | None = None) -> Path:
    """Write index.html, data.js and data.json into *out_dir*."""
    target = out_dir or (_DEMO_DIR / "site")
    target.mkdir(parents=True, exist_ok=True)

    payload = build_payload()
    raw_json = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    # Protect against a </script> sequence inside any string value.
    safe_json = raw_json.replace("</", "<\\/")
    (target / "data.js").write_text(
        f"window.LIP_STATIC_DATA = {safe_json};\n", encoding="utf-8"
    )
    (target / "data.json").write_text(raw_json + "\n", encoding="utf-8")

    html = (demo_app.static_dir / "index.html").read_text(encoding="utf-8")
    tag = '<script src="data.js"></script>'
    if tag not in html:
        html = html.replace("<script>", tag + "\n<script>", 1)
    (target / "index.html").write_text(html, encoding="utf-8")
    return target


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--out", type=Path, default=None, help="output directory (default: examples/compliance-demo/site)"
    )
    args = parser.parse_args()
    out = build(args.out)
    payload = json.loads((out / "data.json").read_text(encoding="utf-8"))
    print(f"built {out} ({len(payload['comparisons'])} comparisons, {len(payload['meta']['profiles'])} profiles)")


if __name__ == "__main__":
    main()
