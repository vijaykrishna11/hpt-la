# HPT-LA: can a machine find LA County hospitals' prices?

[![tests](https://github.com/vijaykrishna11/hpt-la/actions/workflows/tests.yml/badge.svg)](https://github.com/vijaykrishna11/hpt-la/actions/workflows/tests.yml)

**Interactive dashboard:** [HPT-LA on Tableau Public](https://public.tableau.com/app/profile/vijay.krishna8665/viz/HPT-LACanamachinefindLAhospitalspricefiles/Dashboard1)

US hospitals must publish their prices in a machine-readable file. CMS also requires a small `cms-hpt.txt` file at the root of each hospital's website that points to that file, so software can find the prices without a person clicking around. CMS began enforcing its newest price transparency rules on April 1, 2026. This project asks a simple question: **for hospitals in Los Angeles County, does that chain actually work?**

## Summary

- **About half of LA hospitals are fully discoverable by a machine: 24 of 49 (49%).** All four checks pass: the discovery file is served, it declares a price file, the price file is named the way CMS requires, and it is in a machine-readable format.
- **Almost every hospital serves the discovery file (48 of 49).** The problems come after that step.
- **The price file's name is the main failure.** 18 hospitals miss because the file name breaks the CMS naming rule, and 5 more point to vendor download links with no file name or format.
- **Results follow the health system, not the hospital.** UCLA, Providence, Cedars-Sinai, CommonSpirit and MemorialCare pass at every LA hospital. All seven Kaiser hospitals and all four LA County public hospitals fail on file naming.
- **The national benchmark needs care.** Gigasheet's published figure, 29.4% of US hospitals with a valid `cms-hpt.txt`, counts hospitals it never checked and sites that blocked it as failures. Taking those out gives about 47.5%. LA's share for the same step is 98%, and 49% pass all four checks, though LA's checked hospitals lean toward large health systems.

Snapshot taken on **December 14, 2026**. It shows where things stand since enforcement began, not a before-and-after change.

![HPT-LA dashboard on Tableau Public](docs/img/dashboard.png)

The **LA vs US** chart compares two different steps, and each bar says which. The LA bar is the share passing all four checks. The two US bars are the share with a valid `cms-hpt.txt`, as Gigasheet published it and adjusted to leave out hospitals it never checked. LA's share for that same step is 98%.

Every chart is also a filter. Clicking Kaiser Permanente, for example, shows that all seven of its LA hospitals are graded Partial for the same reason:

![Dashboard filtered to Kaiser Permanente](docs/img/click-filter-kaiser.png)

## What this project shows

| Skill | Where |
|---|---|
| Turning a vague policy question into something measurable | the four checks and the grade, below |
| Working with public government data | CMS Hospital General Information, filtered to LA County |
| Collecting data with evidence kept for every record | `config/hospitals.yml`, `data/captures/` |
| A tested, reproducible Python pipeline | `hpt_la/`, 31 unit tests, GitHub Actions CI |
| Honest benchmarking | reworking a published national number into a comparable one |
| Dashboard design and storytelling | Tableau Public dashboard, plus a static HTML version |

## Tech stack

- **Python 3.12:** `requests` and `PyYAML`, with the standard library for parsing and grading
- **pytest** and **GitHub Actions** for tests and CI
- **Tableau Public** for the interactive dashboard
- **HTML and SVG** for a static dashboard that needs no software (`docs/index.html`)
- **Make** to run each step

## Findings in detail

Scope: 75 LA County hospitals from CMS Hospital General Information, leaving out psychiatric and VA hospitals. 57 had a website that could be verified, and 49 of those let the check run.

| Result | Hospitals |
|---|---|
| Discoverable: all four checks pass | **24 of 49 (49%)** |
| Serve a `cms-hpt.txt` file at all | 48 of 49 (98%) |
| Partial: file served, but a later check fails | 23 |
| Not discoverable | 2 |
| Site refused automated access (not in the percentages) | 8 |
| Not scored, because the hospital's own website could not be verified | 18 |

- **Nearly every hospital serves the discovery file.** The one hospital without it returned HTTP 404 at both the root path and `/.well-known/`. One more is missing from its health system's file, which lists the system's other LA hospital but not this one.
- **The price file's name is where most hospitals fall short.** The rule asks for `<EIN>_<hospital-name>_standardcharges.<json|csv|xml>`. 23 of 47 declared files don't follow it. The causes are hyphens where underscores belong (Kaiser), a document ID placed before the EIN (LA County's own hospitals), generic names (`Machine-Readable-File.csv`) and vendor download links with no file name.
- **Vendor links make the format hard to tell.** Five hospitals point to API or download links with no file extension. A program can't tell what format it will get without downloading the file.
- **Results follow the health system.** UCLA, Providence, Cedars-Sinai, CommonSpirit and MemorialCare pass for every LA hospital. Kaiser's seven LA hospitals all fail on file naming, and so do LA County's four public hospitals.

### Against the national benchmark

Gigasheet's [August 2026 crawl](https://gigasheet.com/post/how-many-hospitals-comply-price-transparency-2026) found a valid root file at 1,595 of 5,419 US hospitals, which is **29.4%**. That number is **not comparable** to the ones above:

- Gigasheet's denominator includes about 1,005 hospitals it couldn't match to a website, and about 19.5% that blocked its crawler. Neither group was ever checked.
- Taking those groups out gives about 47% of evaluable hospitals. That figure is derived here, not published by Gigasheet.
- The closest comparison to that 47% is LA's file-served share, 98%. LA's sample leans toward large health systems, though, because their websites were the easiest to verify. The 18 unverified hospitals are mostly small and independent, and they would likely pull LA's number down.

## Method: the four checks and the grade

| Check | Passes when |
|---|---|
| `txt_present` | `/cms-hpt.txt` or `/.well-known/cms-hpt.txt` returns plain text (not an HTML page) |
| `txt_parses` | the hospital's record declares an `mrf-url` |
| `filename_conforms` | the MRF file name matches `<EIN>_<name>_standardcharges.<ext>` |
| `format_machine_readable` | the MRF is JSON, CSV or XML |

| Grade | Rule |
|---|---|
| discoverable | all four pass |
| partial | the file is served, but a later check fails |
| not_discoverable | no usable file at either path, or the system's file doesn't list this hospital |
| indeterminate | the site refused automated access; left out of the denominator |

"Discoverable" is about whether a program can find and read the file. **It is not a compliance judgment.** It says nothing about whether the prices inside are complete or correct.

### Judgment calls

- **Health system files.** One file often lists many hospitals. Each hospital is matched to its own record by name. If a file has several records and none matches, the hospital is graded as not listed. A one-record file is judged as a whole. Where a system uses its own names (for example, Kaiser's "Panorama Medical Center"), `config/hospitals.yml` sets a `location_name`.
- **Accepted:** an NPI after the EIN (`953527031-1477596583_..._standardcharges.json`), because the EIN still leads the name.
- **Not accepted:** a document ID before the EIN.
- **Format from a link.** A format named in a link's query string (`Reports.aspx?...&fileType=CSV`) counts as declared.
- **Not graded.** Whether the price file itself downloads (`mrf_reachable`) is recorded but kept out of the grade.
- **Redirects.** Site-wide redirects were followed: `dignityhealth.org` goes to `commonspirit.org`, and `dhs.lacounty.gov` goes to `lahs.lacounty.gov`.

## How the data was collected

1. **Hospital list.** The CMS Hospital General Information dataset (`xubh-q36u`), filtered to Los Angeles County: 89 rows, 75 in scope. Saved as `data/cms/la_county_hospitals.psv`.
2. **Verified websites.** A hospital is scored only when a web search returned a price transparency or billing page on a domain that hospital clearly owns. The evidence for each one is in `config/hospitals.yml`. Unverified hospitals are listed with `verified: false` and never graded.
3. **Captures.** Each `cms-hpt.txt` was read through a headless browser and saved to `data/captures/2026-12-14/`. The sandbox this was built in couldn't reach hospital domains directly. Contact names and emails were removed, and for large system files only the LA records were kept (the full count is in `locations_total`).
4. **Bot checks.** Pages that showed a bot check or an "Access Denied" page were not worked around. They were graded `indeterminate`.

## Run it

```
git clone https://github.com/vijaykrishna11/hpt-la.git
cd hpt-la
pip install -r requirements.txt
make test        # 31 unit tests, no network needed
make score       # grade the saved captures -> data/runs/compliance_2026-12-14.json
make dashboard   # rebuild the static dashboard, docs/index.html
make tableau     # rebuild tableau/*.csv and tableau/hpt-la.twbx
make live        # fetch every verified site now (expect some sites to block scripts)
```

The published Tableau dashboard reads the two files in `tableau/web/`: `la_hospitals.csv` (one row per hospital) and `la_vs_us.csv` (the benchmark). `tableau/hpt-la.twbx` is an earlier workbook generated from code by `tools/build_tableau.py`.

## Project layout

```
hpt_la/discovery.py    fetch and parse cms-hpt.txt
hpt_la/compliance.py   the four checks, grades and summary (pure functions)
hpt_la/run.py          score every hospital, from saved captures or live
tools/                 config, capture, dashboard and Tableau builders
config/hospitals.yml   scope, verified domains, evidence, name overrides
data/                  CMS extract, raw captures, run output
docs/                  static dashboard and the screenshots in this README
tableau/               CSV extracts for Tableau, and a generated workbook
tests/                 unit tests
```

## Limits

- **One date.** A single snapshot can't show change over time. Weekly live runs would.
- **18 hospitals unscored.** Their websites couldn't be verified from search results. Most are small, independent hospitals.
- **8 hospitals blocked.** Their sites put up a bot check or a 403 page (PIH Health, Prime Healthcare's St. Francis and Centinela, Torrance Memorial, Children's Hospital LA, Henry Mayo). Some of these may pass from an ordinary browser.
- **Name matching.** Matching hospitals to records by name works for these files, but it is a heuristic. Overrides are listed in the config.
- **No price comparison yet.** The planned comparison of a few common procedures across about 10 hospitals needs the price files themselves, and those couldn't be downloaded from this environment. It is the natural next step.
