# HPT-LA: can a machine find LA County hospitals' prices?

Since 2021, US hospitals must publish their prices in a machine-readable file (MRF). CMS also requires a small text file, `cms-hpt.txt`, at the root of each hospital's website that points to that price file, so tools can find it. This project checks, hospital by hospital, whether that chain works across Los Angeles County.

Checked on **2026-12-14**, after the CMS enforcement date of April 1, 2026. This is a snapshot of where things stand now, not a before-and-after study.

**Dashboard:** `docs/index.html` (static, opens in any browser).

**Tableau:** `tableau/hpt-la.twbx`, a packaged workbook with the same four charts on one dashboard, plus the tidy CSV files behind it in `tableau/`. The workbook is generated from code (`tools/build_tableau.py`), not saved from Tableau, so open it in Tableau Public and save it once before relying on it.

## Findings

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

## The four checks and the grade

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
pip install -r requirements.txt
make test        # 31 unit tests, no network
make score       # grade the saved captures -> data/runs/compliance_2026-12-14.json
make dashboard   # rebuild docs/index.html
make tableau     # rebuild tableau/*.csv and tableau/hpt-la.twbx
make live        # fetch every verified site now (expect some sites to block scripts)
```

## Layout

```
hpt_la/discovery.py    fetch and parse cms-hpt.txt
hpt_la/compliance.py   the four checks, grades and summary (pure functions)
hpt_la/run.py          score every hospital, from captures or live
tools/                 config, capture and dashboard builders
config/hospitals.yml   scope, verified domains, evidence, name overrides
data/                  CMS extract, raw captures, run output
docs/index.html        dashboard
tableau/               CSV extracts and the Tableau workbook
```

## Limits

- **One date.** A single snapshot can't show change over time. Weekly live runs would.
- **18 hospitals unscored.** Their websites couldn't be verified from search results. Most are small, independent hospitals.
- **8 hospitals blocked.** Their sites put up a bot check or a 403 page (PIH Health, Prime Healthcare's St. Francis and Centinela, Torrance Memorial, Children's Hospital LA, Henry Mayo). Some of these may pass from an ordinary browser.
- **Name matching.** Matching hospitals to records by name works for these files, but it is a heuristic. Overrides are listed in the config.
- **No price comparison yet.** The planned comparison of a few common procedures across about 10 hospitals needs the price files themselves, and those couldn't be downloaded from this environment. It is the natural next step.
