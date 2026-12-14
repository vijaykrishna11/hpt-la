"""Write tidy CSV files for building the dashboard in Tableau Public.

usage: python tools/export_tableau.py data/runs/compliance_2026-12-14.json

Writes to tableau/:
  hospitals.csv  one row per scored hospital (57), with grade, each check, system
  reasons.csv    why the 25 checked hospitals that miss do miss (chart 2)
  systems.csv    hospitals per health system and grade (chart 3)
  benchmark.csv  LA's share next to Gigasheet's national figures, with caveats (chart 4)
  checks.csv     how many checked hospitals pass each check
  excluded.csv   the 18 in-scope hospitals left out, and why

tools/build_tableau.py packages these into tableau/hpt-la.twbx.
"""
import csv
import json
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from hpt_la.labels import GS_ALL, GS_EVAL, SYSTEM, reason_label  # noqa: E402

GRADE = {  # key: (label, sort order, light-mode color)
    "discoverable": ("Discoverable", 1, "#257de0"),
    "partial": ("Partial", 2, "#f2a600"),
    "not_discoverable": ("Not discoverable", 3, "#ec4647"),
    "indeterminate": ("Blocked by site", 4, "#8a8a8a"),
}
CHECKS = [  # field, label, order
    ("txt_present", "1. cms-hpt.txt file is there", 1),
    ("txt_parses", "2. File reads as CMS key: value lines", 2),
    ("filename_conforms", "3. Price file follows the CMS naming rule", 3),
    ("format_machine_readable", "4. Price file is JSON, CSV or XML", 4),
]


UPPER = {"Ucla", "Lac", "Usc", "Mlk", "Chla", "La", "Pih", "Ahmc", "Uci", "Cms", "Hpt", "Ii", "Iii"}


def nice(name):
    """Title-case an all-caps CMS name, keeping acronyms and apostrophes right."""
    out = re.sub(r"[A-Za-z]+('[A-Za-z]+)?", lambda m: m[0].capitalize(), name.lower())
    return re.sub(r"[A-Za-z]+", lambda m: m[0].upper() if m[0] in UPPER else m[0], out)


def file_format(urls):
    if not urls:
        return ""
    tail = urls[0].split("?")[0].rsplit("/", 1)[-1].lower()
    ext = tail.rsplit(".", 1)[-1] if "." in tail else ""
    return ext.upper() if ext in ("json", "csv", "xml") else "Other or none"


def write(path, header, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)
    print(f"{path} {len(rows)} rows")


def main(run_path, out_dir="tableau"):
    run = json.load(open(run_path))
    out = Path(out_dir)
    out.mkdir(exist_ok=True)
    date = run["run_date"]

    rows = []
    for h in run["hospitals"]:
        label, order, color = GRADE[h["grade"]]
        evaluated = h["grade"] != "indeterminate"
        checks = [int(h[f]) if evaluated else "" for f, _, _ in CHECKS]
        why = "All four checks pass" if h["grade"] == "discoverable" else (
            "Site blocked automated access" if not evaluated else reason_label(h["reason"]))
        rows.append([
            h["ccn"], nice(h["name"]), nice(h["city"]), SYSTEM.get(h["domain"], "Independent"),
            h["domain"], label, order, color, int(evaluated), int(h["grade"] == "discoverable"),
            *checks, why, file_format(h.get("mrf_urls")), h.get("locations_in_file") or "", 1, date,
        ])
    write(out / "hospitals.csv",
          ["ccn", "hospital", "city", "health_system", "domain", "grade", "grade_order", "grade_color",
           "evaluated", "is_discoverable", *[f for f, _, _ in CHECKS], "why", "price_file_format",
           "locations_in_file", "hospital_count", "run_date"], rows)

    hs = run["hospitals"]
    checked = [h for h in hs if h["grade"] != "indeterminate"]
    misses = Counter(reason_label(h["reason"]) for h in checked if h["grade"] != "discoverable")
    write(out / "reasons.csv", ["reason", "reason_order", "hospitals"],
          [[r, i, n] for i, (r, n) in enumerate(sorted(misses.items(), key=lambda x: (-x[1], x[0])), 1)])

    by_sys = {}
    for h in hs:
        by_sys.setdefault(SYSTEM.get(h["domain"], "Independent"), Counter())[h["grade"]] += 1
    def share(c):
        ev = sum(v for k, v in c.items() if k != "indeterminate")
        return c["discoverable"] / ev if ev else -1
    names = sorted(by_sys, key=lambda n: (n == "Independent", -share(by_sys[n]), n))
    sys_rows = []
    for i, n in enumerate(names, 1):
        for g, (label, order, color) in GRADE.items():
            if by_sys[n][g]:
                sys_rows.append([n, i, label, order, color, by_sys[n][g], sum(by_sys[n].values())])
    write(out / "systems.csv", ["health_system", "system_order", "grade", "grade_order", "grade_color",
                                "hospitals", "system_total"], sys_rows)

    write(out / "checks.csv", ["check", "check_order", "passed", "checked"],
          [[label, o, sum(int(h[f]) for h in checked), len(checked)] for f, label, o in CHECKS])

    s = run["summary"]
    la = s["grades"]["discoverable"]
    write(out / "benchmark.csv",
          ["group", "group_order", "passed", "total", "share", "comparable_to_la", "note"], [
              ["LA County, checked hospitals (this project)", 1, la, s["evaluated"],
               round(la / s["evaluated"], 4), "yes",
               f"{date}. Blocked sites left out. Leans toward large systems."],
              ["US, hospitals Gigasheet could check (derived)", 2, 1595, round(1595 / GS_EVAL),
               round(GS_EVAL, 4), "roughly",
               "Aug 2026. Unmatched and blocked hospitals removed; derived here, not published."],
              ["US, all hospitals (Gigasheet, published)", 3, 1595, 5419, round(GS_ALL, 4), "no",
               "Aug 2026. Counts unmatched and blocked hospitals as failing."],
          ])
    write(out / "excluded.csv", ["ccn", "hospital", "reason"],
          [[e["ccn"], nice(e["name"]), e["reason"]] for e in run["excluded"]])


if __name__ == "__main__":
    main(sys.argv[1])
