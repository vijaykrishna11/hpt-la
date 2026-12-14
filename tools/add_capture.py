"""Record one discovery-file capture taken through a browser.

The browser shows a plain-text file with its line breaks collapsed. This puts
them back before each known key, starts a new record at each location-name,
and drops contact-name / contact-email lines (they often name individual
staff, and the scoreboard does not need them).

usage: add_capture.py DIR HOST PATH STATUS OBSERVED NOTE < flattened_text
"""
import json
import re
import sys

KEYS = ["location-name", "source-page-url", "mrf-url", "contact-name", "contact-email"]


def restore(text: str) -> str:
    pattern = re.compile(r"\s*(" + "|".join(map(re.escape, KEYS)) + r")\s*:\s*", re.IGNORECASE)
    parts = pattern.split(text.strip())
    lines = []
    for key, value in zip(parts[1::2], parts[2::2]):
        key = key.lower()
        if key.startswith("contact"):
            continue
        if key == "location-name" and lines:
            lines.append("")
        lines.append(f"{key}: {value.strip()}")
    return "\n".join(lines)


if __name__ == "__main__":
    out_dir, host, path, status, observed, note = sys.argv[1:7]
    raw = sys.stdin.read()
    body = restore(raw) if observed == "plain text" else raw.strip()
    cap = {
        "host": host,
        "path": None if path == "-" else path,
        "status": None if status == "-" else int(status),
        "observed": observed,
        "note": note,
        "locations_total": body.count("location-name:"),
        "body": body,
    }
    with open(f"{out_dir}/{host}.json", "w") as f:
        json.dump(cap, f, indent=1)
    print(host, cap["status"], cap["observed"], cap["locations_total"], "records")
