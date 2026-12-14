"""Render docs/index.html (static, no dependencies) from a run file.

usage: python tools/build_dashboard.py data/runs/compliance_2026-12-14.json

Charts are plain HTML bars (they reflow on a phone). Every value is printed on
or beside its mark or in the table, so the hover tooltip only adds detail.
"""
import html
import json
import sys
from collections import Counter, defaultdict

run = json.load(open(sys.argv[1]))
s, rows = run["summary"], run["hospitals"]
ev, g, c = s["evaluated"], s["grades"], s["checks_passed"]
esc = html.escape

GRADES = [("discoverable", "Discoverable"), ("partial", "Partial"),
          ("not_discoverable", "Not discoverable"), ("indeterminate", "Blocked by site")]
LABEL = dict(GRADES)
CLS = {"discoverable": "g-disc", "partial": "g-part", "not_discoverable": "g-not", "indeterminate": "g-ind"}

# Gigasheet, Aug 24 2026: 1,595 valid root files of 5,419 hospitals (29.4%).
# About 1,005 had no confident domain match and about 19.5% were blocked.
GS_ALL = 1595 / 5419
GS_EVAL = 1595 / (5419 - 1005 - round(0.195 * 5419))

SYSTEM = {
    "www.uclahealth.org": "UCLA Health", "healthy.kaiserpermanente.org": "Kaiser Permanente",
    "www.providence.org": "Providence", "www.cedars-sinai.org": "Cedars-Sinai",
    "www.keckmedicine.org": "Keck Medicine of USC", "dhs.lacounty.gov": "LA County public hospitals",
    "www.pihhealth.org": "PIH Health", "www.adventisthealth.org": "Adventist Health",
    "www.memorialcare.org": "MemorialCare", "www.commonspirit.org": "Dignity Health (CommonSpirit)",
    "www.ahmchealth.com": "AHMC Healthcare", "stfrancismedicalcenter.com": "Prime Healthcare",
    "centinelamed.com": "Prime Healthcare",
}

# Reasons in plain words, for the "why" chart.
REASON = {
    "MRF filename does not follow <ein>_<name>_standardcharges.<ext>": "Price file name breaks the CMS naming rule",
    "MRF filename off-convention and format not JSON/CSV/XML": "Vendor link with no file name or format",
    "HTTP 404 at both paths": "No cms-hpt.txt file at all",
}


def reason_label(r):
    if r.startswith("not listed"):
        return "Missing from its health system's file"
    return REASON.get(r, r)


def tip(*lines):
    return esc(" | ".join(lines), quote=True)


def stack(counts, total, title):
    """One stacked bar. counts: [(grade, n)]."""
    segs = []
    for key, n in counts:
        if not n:
            continue
        lab = f'<span class="seg-n">{n}</span>' if n / total >= 0.08 else ""
        segs.append(f'<span class="seg {CLS[key]}" style="flex:{n}" tabindex="0" '
                    f'data-tip="{tip(f"{n} of {total}", LABEL[key], title)}">{lab}</span>')
    return f'<div class="stack">{"".join(segs)}</div>'


def bar_rows(items, maxv, fmt):
    """items: (label, value, css class, tooltip). One bar per row, value at the tip."""
    out = []
    for label, v, cls, t in items:
        out.append(f'<div class="row"><div class="lab">{esc(label)}</div>'
                   f'<div class="track"><span class="bar {cls}" style="width:{100 * v / maxv:.1f}%" tabindex="0" '
                   f'data-tip="{tip(fmt(v), label, t)}"></span><span class="val">{fmt(v)}</span></div></div>')
    return "".join(out)


# 1. Overall grade bar
overall = stack([(k, g[k]) for k, _ in GRADES], s["hospitals"], "all scored hospitals")

# 2. Why hospitals miss: main reason among non-passing evaluated hospitals
miss = Counter(reason_label(r["reason"]) for r in rows if r["grade"] in ("partial", "not_discoverable"))
miss_n = sum(miss.values())
reasons = bar_rows([(k, v, "g-part" if ("name" in k or "Vendor" in k) else "g-not",
                     "hospitals with this as the main reason") for k, v in miss.most_common()],
                   max(miss.values()), lambda v: f"{v:.0f}")

# 3. Check funnel
checks = bar_rows([
    ("Serves a cms-hpt.txt file", c["txt_present"], "g-disc", "plain text at the root or /.well-known/"),
    ("File lists a price file link", c["txt_parses"], "g-disc", "the hospital's record declares an mrf-url"),
    ("Price file is JSON, CSV or XML", c["format_machine_readable"], "g-disc", "from the extension or a fileType value"),
    ("Price file name follows CMS rule", c["filename_conforms"], "g-disc", "EIN_hospital-name_standardcharges.ext"),
], ev, lambda v: f"{v:.0f} of {ev}")

# 4. Benchmark
bench = bar_rows([
    ("Gigasheet, share of all US hospitals", GS_ALL, "g-ind", "1,595 of 5,419, including hospitals never checked"),
    ("Gigasheet, share of hospitals it could check", GS_EVAL, "g-ind", "derived here, about 3,357 hospitals"),
    ("LA, serves a discovery file", s["file_served_share"], "g-disc", f"{c['txt_present']} of {ev} checked LA hospitals"),
    ("LA, passes all four checks", s["discoverable_share"], "g-disc", f"{g['discoverable']} of {ev} checked LA hospitals"),
], 1.0, lambda v: f"{100 * v:.0f}%")

# 5. Health systems
by_sys = defaultdict(Counter)
for r in rows:
    by_sys[SYSTEM.get(r["domain"], "Independent hospitals")][r["grade"]] += 1


def sys_key(item):
    name, cnt = item
    n = sum(cnt.values())
    return (name == "Independent hospitals", -cnt["discoverable"] / n, -n)


systems = []
for name, cnt in sorted(by_sys.items(), key=sys_key):
    n = sum(cnt.values())
    systems.append(f'<div class="row"><div class="lab">{esc(name)} <span class="muted">({n})</span></div>'
                   f'<div class="track">{stack([(k, cnt[k]) for k, _ in GRADES], n, name)}</div></div>')

# Table
order = {k: i for i, (k, _) in enumerate(GRADES)}
trs = []
for r in sorted(rows, key=lambda r: (order[r["grade"]], r["name"])):
    why = "All four checks pass" if r["grade"] == "discoverable" else (
        "Site refused automated access" if r["grade"] == "indeterminate" else reason_label(r["reason"]))
    trs.append(f'<tr data-grade="{r["grade"]}"><td>{esc(r["name"].title())}</td>'
               f'<td>{esc(SYSTEM.get(r["domain"], "Independent"))}</td>'
               f'<td><span class="key {CLS[r["grade"]]}"></span>{LABEL[r["grade"]]}</td>'
               f'<td>{esc(why)}</td></tr>')
for x in run["excluded"]:
    trs.append(f'<tr data-grade="excluded"><td>{esc(x["name"].title())}</td><td></td>'
               f'<td><span class="key g-none"></span>Not scored</td><td>Website not verified</td></tr>')

legend = "".join(f'<span><span class="key {CLS[k]}"></span>{l}</span>' for k, l in GRADES)
buttons = "".join(f'<button data-f="{k}">{l}</button>' for k, l in GRADES)
pct = lambda n, d: f"{100 * n / d:.0f}%"

page = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Can a machine find LA hospitals' prices?</title>
<meta name="claude:search" content="A one-page data dashboard on whether Los Angeles County hospitals publish the price transparency discovery file that CMS requires. Stacked and horizontal bar charts show grades, the checks hospitals fail, results by health system and a national benchmark, followed by a filterable table of every hospital. Also known as a hospital price transparency scorecard or compliance audit.">
<style>
:root{{--bg:#fff;--surface:#f4f4f2;--text:#191919;--text2:#666;--line:#e4e4e0;
--disc:#257de0;--part:#f2a600;--not:#ec4647;--ind:#8a8a8a}}
@media (prefers-color-scheme:dark){{:root:not([data-theme=light]){{--bg:#191919;--surface:#242424;--text:#efefef;--text2:#9c9c9c;--line:#333;
--disc:#338ced;--part:#d28e05;--not:#e24d8b;--ind:#7a7a7a}}}}
:root[data-theme=dark]{{--bg:#191919;--surface:#242424;--text:#efefef;--text2:#9c9c9c;--line:#333;
--disc:#338ced;--part:#d28e05;--not:#e24d8b;--ind:#7a7a7a}}
*{{box-sizing:border-box;min-width:0}}
body{{margin:0;background:var(--bg);color:var(--text);font:15px/1.5 system-ui,-apple-system,"Segoe UI",sans-serif}}
main{{max-width:860px;margin:0 auto;padding:28px 18px 64px}}
h1{{font-size:26px;line-height:1.2;margin:0 0 8px}}
h2{{font-size:17px;margin:0 0 4px}}
.sub,.note,.muted{{color:var(--text2)}} .note{{font-size:13px;margin:10px 0 0}}
.card{{background:var(--surface);border-radius:10px;padding:18px;margin:16px 0}}
.lede{{font-size:14px;color:var(--text2);margin:0 0 14px}}
.tiles{{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px;margin:20px 0}}
.tile{{background:var(--surface);border-radius:10px;padding:14px 16px}}
.tile b{{display:block;font-size:30px;font-weight:600;line-height:1.1}} .tile span{{color:var(--text2);font-size:13px}}
.g-disc{{background:var(--disc)}} .g-part{{background:var(--part)}} .g-not{{background:var(--not)}} .g-ind{{background:var(--ind)}}
.g-none{{background:transparent;box-shadow:inset 0 0 0 1.5px var(--text2)}}
.stack{{display:flex;gap:2px;height:28px;width:100%}}
.seg{{display:flex;align-items:center;min-width:3px;cursor:default}}
.seg:first-child{{border-radius:4px 0 0 4px}} .seg:last-child{{border-radius:0 4px 4px 0}} .seg:only-child{{border-radius:4px}}
.seg-n{{padding-left:8px;font-size:13px;font-weight:600;color:#fff}}
.g-part .seg-n,.g-ind .seg-n{{color:#191919}}
.seg:hover,.seg:focus,.bar:hover,.bar:focus{{filter:brightness(1.12);outline:none}}
.big .stack{{height:40px}} .big .seg-n{{font-size:15px}}
.row{{display:grid;grid-template-columns:minmax(150px,38%) 1fr;gap:4px 14px;align-items:center;margin:8px 0}}
.lab{{font-size:14px}}
.track{{display:flex;align-items:center;gap:8px;min-width:0}}
.bar{{display:block;height:16px;border-radius:0 4px 4px 0;min-width:3px}}
.val{{font-size:13px;color:var(--text2);white-space:nowrap}}
@media (max-width:560px){{.row{{grid-template-columns:1fr}} .lab{{font-size:13px}}}}
.legend{{display:flex;gap:14px;flex-wrap:wrap;margin:0 0 12px;font-size:13px;color:var(--text2)}}
.key{{display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:6px;vertical-align:-1px}}
.filters button{{font:inherit;font-size:13px;border:1px solid var(--line);background:var(--bg);color:var(--text);border-radius:6px;padding:4px 10px;margin:0 6px 6px 0;cursor:pointer}}
.filters button.on{{border-color:var(--text)}}
table{{width:100%;border-collapse:collapse;font-size:13px}} th,td{{text-align:left;padding:6px 8px;border-bottom:1px solid var(--line);vertical-align:top}}
th{{color:var(--text2);font-weight:500}} .wrap{{overflow-x:auto}}
#tip{{position:fixed;pointer-events:none;background:var(--bg);color:var(--text);border:1px solid var(--line);border-radius:6px;
padding:6px 9px;font-size:12px;box-shadow:0 2px 8px rgba(0,0,0,.15);display:none;max-width:260px;z-index:10}}
#tip b{{display:block;font-size:14px}}
</style></head><body><main>
<h1>Can a machine find LA County hospitals' prices?</h1>
<p class="sub">CMS requires every hospital to put a small <code>cms-hpt.txt</code> file on its website that points to its price file. This page shows that check for every LA County hospital with a verified website, run on {run['run_date']}, after enforcement began on April 1, 2026. "Discoverable" means a program can find and read the price file. It does not say the prices inside are complete or correct.</p>

<div class="tiles">
<div class="tile"><b>{pct(g['discoverable'], ev)}</b><span>pass all four checks ({g['discoverable']} of {ev})</span></div>
<div class="tile"><b>{pct(c['txt_present'], ev)}</b><span>serve the pointer file ({c['txt_present']} of {ev})</span></div>
<div class="tile"><b>{g['indeterminate']}</b><span>sites blocked the check</span></div>
<div class="tile"><b>{s['excluded_unverified']}</b><span>hospitals not scored (website not verified)</span></div>
</div>

<section class="card big">
<h2>About half of LA hospitals pass every check</h2>
<p class="lede">Grade for each of the {s['hospitals']} hospitals with a verified website. Blocked sites are shown but left out of the percentages.</p>
<div class="legend">{legend}</div>
{overall}
</section>

<section class="card">
<h2>Almost all publish the file. The price file's name is where they fall short.</h2>
<p class="lede">How many of the {ev} checked hospitals pass each check.</p>
{checks}
</section>

<section class="card">
<h2>Why {miss_n} hospitals miss</h2>
<p class="lede">The main reason for each hospital that isn't fully discoverable.</p>
{reasons}
<p class="note">The naming rule asks for <code>EIN_hospital-name_standardcharges.json</code> (or .csv, .xml). Common misses are hyphens in place of underscores, a document number in front of the EIN, and generic names like Machine-Readable-File.csv.</p>
</section>

<section class="card">
<h2>Results follow the health system</h2>
<p class="lede">Grades by health system, with the number of LA hospitals in brackets. Systems are sorted by their share of discoverable hospitals.</p>
<div class="legend">{legend}</div>
{''.join(systems)}
</section>

<section class="card">
<h2>Against the national benchmark</h2>
<p class="lede">These bars use different denominators, so they aren't a like-for-like ranking.</p>
{bench}
<p class="note">Gigasheet's August 2026 crawl found a valid file at 1,595 of 5,419 US hospitals (29.4%). That count includes about 1,005 hospitals it couldn't match to a website and about 19.5% that blocked it. Removing them gives about 47% (derived here, not published). LA's checked hospitals lean toward large systems, whose websites were easiest to verify, so LA's share is likely higher than a full count would show.</p>
</section>

<h2 style="margin-top:32px">Every hospital</h2>
<div class="filters"><button data-f="all" class="on">All</button>{buttons}<button data-f="excluded">Not scored</button></div>
<div class="wrap"><table><thead><tr><th>Hospital</th><th>System</th><th>Grade</th><th>Why</th></tr></thead>
<tbody>{''.join(trs)}</tbody></table></div>
<p class="note">Hospital list: CMS Hospital General Information for Los Angeles County, leaving out psychiatric and VA hospitals ({s['in_scope']} hospitals). Each file was read through a browser and saved in the repository. Code and method are in the HPT-LA README.</p>
</main>
<div id="tip" role="status"></div>
<script>
const tipEl=document.getElementById('tip');
function show(el,x,y){{const p=el.dataset.tip.split(' | ');tipEl.replaceChildren();
 const b=document.createElement('b');b.textContent=p[0];tipEl.append(b);
 p.slice(1).forEach(t=>{{const d=document.createElement('div');d.textContent=t;tipEl.append(d)}});
 tipEl.style.display='block';const w=tipEl.offsetWidth,h=tipEl.offsetHeight;
 tipEl.style.left=Math.min(x+12,innerWidth-w-8)+'px';tipEl.style.top=Math.max(8,y-h-10)+'px';}}
document.querySelectorAll('[data-tip]').forEach(el=>{{
 el.addEventListener('pointermove',e=>show(el,e.clientX,e.clientY));
 el.addEventListener('pointerleave',()=>tipEl.style.display='none');
 el.addEventListener('focus',()=>{{const r=el.getBoundingClientRect();show(el,r.left,r.top)}});
 el.addEventListener('blur',()=>tipEl.style.display='none');}});
document.querySelectorAll('.filters button').forEach(b=>b.onclick=()=>{{
 document.querySelectorAll('.filters button').forEach(x=>x.classList.toggle('on',x===b));
 document.querySelectorAll('tbody tr').forEach(tr=>tr.hidden=!(b.dataset.f==='all'||tr.dataset.grade===b.dataset.f));}});
</script></body></html>"""
open("docs/index.html", "w").write(page)
print("docs/index.html", len(page), "bytes")
