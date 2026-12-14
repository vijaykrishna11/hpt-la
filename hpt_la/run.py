"""Score every in-scope LA County hospital and write one dated run file.

  python -m hpt_la.run --captures data/captures/2026-12-14   # offline, from saved captures
  python -m hpt_la.run                                        # live, fetches each domain

Hospitals without a verified domain are listed as excluded and never graded.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
from pathlib import Path

import yaml

from .compliance import CHECKS, GRADE_RULE, evaluate, summarize
from .discovery import DiscoveryResult, fetch_discovery_file, parse_discovery_text

BLOCKED_STATUSES = {401, 403, 429, 503}


def from_capture(cap: dict) -> tuple[DiscoveryResult, bool]:
    blocked = cap.get("observed") == "blocked"
    body = cap.get("body") or ""
    result = DiscoveryResult(host=cap["host"], path=cap.get("path"), status=cap.get("status"),
                             body=body, records=parse_discovery_text(body))
    return result, blocked


def live(host: str) -> tuple[DiscoveryResult, bool]:
    result = fetch_discovery_file(host)
    return result, result.status in BLOCKED_STATUSES


def run(config: str, captures: str | None, out_dir: str) -> Path:
    cfg = yaml.safe_load(open(config))
    graded, excluded = [], []
    for h in cfg["hospitals"]:
        if not h.get("verified"):
            excluded.append({"ccn": h["ccn"], "name": h["name"], "reason": h["evidence"]})
            continue
        if captures:
            cap_path = Path(captures) / f"{h['domain']}.json"
            if not cap_path.exists():
                excluded.append({"ccn": h["ccn"], "name": h["name"], "reason": "no capture for this domain"})
                continue
            cap = json.load(open(cap_path))
            discovery, blocked = from_capture(cap)
            note = cap.get("note")
        else:
            discovery, blocked = live(h["domain"])
            note = None
        r = evaluate(h["ccn"], h["name"], discovery, location_name=h.get("location_name"), blocked=blocked)
        row = r.to_dict()
        row.update(city=h.get("city"), type=h.get("type"), ownership=h.get("ownership"),
                   domain=h["domain"], evidence=h["evidence"], capture_note=note)
        graded.append((r, row))

    stamp = cfg.get("captured") if captures else dt.date.today().isoformat()
    out = {
        "run_date": stamp,
        "mode": "captures" if captures else "live",
        "grade_rules": GRADE_RULE,
        "checks": list(CHECKS),
        "summary": summarize([r for r, _ in graded]) | {"in_scope": len(cfg["hospitals"]),
                                                        "excluded_unverified": len(excluded)},
        "hospitals": [row for _, row in graded],
        "excluded": excluded,
    }
    Path(out_dir).mkdir(parents=True, exist_ok=True)
    path = Path(out_dir) / f"compliance_{stamp}.json"
    path.write_text(json.dumps(out, indent=1))
    return path


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="config/hospitals.yml")
    ap.add_argument("--captures", help="score saved captures instead of fetching live")
    ap.add_argument("--out", default="data/runs")
    a = ap.parse_args()
    path = run(a.config, a.captures, a.out)
    s = json.loads(path.read_text())["summary"]
    print(path)
    print(json.dumps(s, indent=1))


if __name__ == "__main__":
    main()
