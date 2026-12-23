# LIP Compliance Visual Comparison Demo

A web page that puts real `lip.compliance` results on the actual standards
charts. Eight example luminaires — with measured photometry — are checked by
the same `ComplianceChecker` the engine uses, then plotted against the IEC 62471
risk-group bands, the IEEE 1789 flicker curve, and the PstLM / SVM limits.

## Live page

**https://kudled001-source.github.io/lighting-intent-protocol/** — hosted on
GitHub Pages from the `gh-pages` branch (static build of this demo, no backend
required). The repository `homepage` field points here too.

## Run locally (live backend)

```bash
# From repo root
pip install -r server/rest/requirements.txt   # fastapi + uvicorn
python examples/compliance-demo/app.py
# open http://localhost:8013
```

The local server calls `ComplianceChecker` on every request, including
`POST /api/check` for arbitrary capability/intent documents.

## Static build (GitHub Pages)

```bash
python examples/compliance-demo/build_static.py
# writes examples/compliance-demo/site/{index.html,data.js,data.json}
```

`build_static.py` runs the **same** `meta()` / `compare()` functions for all
3 intent profiles x 2 IEEE 1789 practices and embeds their results in
`data.js` as `window.LIP_STATIC_DATA`. The page detects this object and skips
all `fetch` calls, so every chart, selector and detail panel works offline
with real checker output. To republish, copy `site/*` to the root of the
`gh-pages` branch.

## What you can compare

- **Intent profile** — `通用照明` / `办公 / 阅读` / `敏感人群`. The same device
  fleet is re-checked under each profile's `max_risk_group`, `max_pst_lm`,
  `max_svm`, and `require_low_flicker_risk` constraints. Stricter profiles
  filter more devices; missing measurements are **fail-closed**.
- **IEEE 1789 practice** — RP1 (low risk) vs RP2 (no observable effect). The
  curve and every device point move together, so a luminaire that passes RP1
  but fails RP2 is immediately visible.

## Charts

| Chart | Standard | What it shows |
| --- | --- | --- |
| Flicker margin | IEEE 1789-2015 | PF% vs modulation frequency (log-log), limit curve, pass/fail region, device dots |
| Risk groups | IEC 62471 | L_B on a log axis with RG0–RG3 bands; measured dots and declared markers, with a dashed line when a device understates its hazard |
| PstLM | IEC TR 61547-1 | Per-device value vs the 1.0 limit (+ profile requirement) |
| SVM | IEC TR 61547-2 | Per-device value vs the 1.0 limit (+ profile requirement) |

Click any row in the comparison table to see the full checker report — checks,
errors, warnings and standard references.

## Interesting cases in the fixture fleet

- `led-panel-office` / `premium-task-lamp`: fully clean — pass all three profiles.
- `cheap-fluorescent`: exceeds IEEE 1789 and PstLM limits.
- `understated-driver`: declares RG0 but measures RG1 → `PHOTOBIO_UNDERSTATED`.
- `high-blue-led`: declares RG2 but measures RG3 → `PHOTOBIO_UNDERSTATED`.
- `hf-flicker-strip`: 90% flicker at 2 kHz is unrestricted under IEEE 1789, but
  SVM = 1.4 fails and it breaches its declared PstLM ceiling — a good example
  of why the standards are complementary.
- `stage-spot`: declares RG2 without measurement — a warning in the general
  profile, but fail-closed under the office/sensitive profiles.

## API

| Endpoint | Description |
| --- | --- |
| `GET /api/meta` | Standards constants, profiles, IEEE 1789 practices |
| `GET /api/devices` | Chart-friendly device summaries |
| `GET /api/compare?profile=&level=` | Full checker reports for the whole fleet under one profile + practice |
| `POST /api/check` | Check arbitrary capability/intent documents |

## Tests

```bash
python -m unittest discover -s examples/compliance-demo/tests -v   # 15 tests
```
