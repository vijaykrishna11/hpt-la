"""Four discoverability checks and a grade. Pure functions, no network.

These checks say whether a hospital's price file can be *found and read* by a
machine. They say nothing about whether the prices inside are complete or
correct, so the output says "discoverable", never "compliant".
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from typing import Optional
from urllib.parse import parse_qsl, unquote, urlparse

from .discovery import DiscoveryRecord, DiscoveryResult, looks_like_html

CHECKS = ("txt_present", "txt_parses", "filename_conforms", "format_machine_readable")

GRADE_RULE = {
    "discoverable": "all four checks pass",
    "partial": "a discovery file is served, but at least one later check fails",
    "not_discoverable": "no usable cms-hpt.txt at the root or under /.well-known/, "
                        "or the system's file does not list this hospital",
    "indeterminate": "the site refused automated access (bot check or 403), so nothing could be judged",
}

# Grades that count toward the denominator of the headline share.
EVALUATED = ("discoverable", "partial", "not_discoverable")

MACHINE_READABLE = {"json", "csv", "xml"}

# CMS naming convention: <ein>_<hospital-name>_standardcharges.<format>
# EIN is 9 digits, often written NN-NNNNNNN. Names may contain hyphens/underscores.
# Judgment call: an NPI appended to the EIN (EIN-NPI_...) is accepted, because the
# EIN still leads the name. A document ID in front of the EIN is not.
FILENAME_RE = re.compile(r"^\d{2}-?\d{7}(-\d{10})?_.+_standardcharges\.(json|csv|xml)$", re.IGNORECASE)

# Judgment call: vendor links like Reports.aspx?fileType=CSV declare their format
# in the query string; that counts as a declared format.
_FORMAT_PARAMS = ("filetype", "format", "type")

_STOPWORDS = {"the", "of", "and", "hospital", "medical", "center", "health", "inc", "llc", "a", "at", "-"}


@dataclass
class HospitalResult:
    ccn: str
    name: str
    host: str
    txt_present: bool
    txt_parses: bool
    filename_conforms: bool
    format_machine_readable: bool
    grade: str
    reason: str
    path: Optional[str]
    locations_in_file: int
    location_matched: Optional[str]
    mrf_urls: list
    mrf_reachable: Optional[bool] = None  # recorded, deliberately not graded

    def to_dict(self) -> dict:
        return asdict(self)


def mrf_filename(url: str) -> str:
    return unquote(urlparse(url).path.rsplit("/", 1)[-1])


def filename_conforms(url: str) -> bool:
    return bool(FILENAME_RE.match(mrf_filename(url)))


def file_format(url: str) -> Optional[str]:
    """Format from the URL's extension, else from a fileType/format query value."""
    name = mrf_filename(url).lower()
    ext = name.rsplit(".", 1)[-1] if "." in name else None
    if ext in MACHINE_READABLE:
        return ext
    for key, value in parse_qsl(urlparse(url).query):
        if key.lower() in _FORMAT_PARAMS and value.lower() in MACHINE_READABLE:
            return value.lower()
    return ext


def format_machine_readable(url: str) -> bool:
    return file_format(url) in MACHINE_READABLE


def _tokens(text: str) -> set:
    words = re.findall(r"[a-z0-9]+", (text or "").lower())
    return {w for w in words if w not in _STOPWORDS and len(w) > 1}


def match_location(hospital_name: str, records: list[DiscoveryRecord], threshold: float = 0.5) -> Optional[DiscoveryRecord]:
    """Pick the record whose location-name best matches the hospital.

    Score = share of the hospital name's distinctive words found in the
    location name. Below the threshold, no match is claimed.
    """
    want = _tokens(hospital_name)
    if not want:
        return None
    best, best_score = None, 0.0
    for rec in records:
        have = _tokens(rec.location_name or "")
        score = len(want & have) / len(want)
        if score > best_score:
            best, best_score = rec, score
    return best if best_score >= threshold else None


def evaluate(ccn: str, name: str, discovery: DiscoveryResult,
             location_name: Optional[str] = None, blocked: bool = False) -> HospitalResult:
    """Grade one hospital from its domain's discovery result.

    A system file lists many hospitals. If this hospital's own record can be
    matched by name, the later checks use that record; otherwise every record
    in the file must pass, so a hospital is never credited with a sibling's file.
    A file with several records that names none of them as this hospital means
    the hospital is not listed, which is graded not_discoverable.

    location_name overrides the CMS name for matching (system files often use
    their own names). blocked marks a bot check or 403, graded indeterminate.
    """
    records = discovery.records
    body = discovery.body or ""
    present = discovery.status == 200 and bool(body.strip()) and not looks_like_html(body)

    matched = match_location(location_name or name, records) if records else None
    not_listed = present and len(records) > 1 and matched is None
    in_scope = [matched] if matched else ([] if not_listed else records)
    urls = [r.mrf_url for r in in_scope if r.mrf_url]

    parses = present and bool(urls)
    conforms = parses and all(filename_conforms(u) for u in urls)
    readable = parses and all(format_machine_readable(u) for u in urls)

    if blocked:
        grade, reason = "indeterminate", "site refused automated access (bot check or 403)"
        present = parses = conforms = readable = False
    elif not_listed:
        grade, reason = "not_discoverable", f"not listed in the system's file ({len(records)} locations)"
    elif not present:
        grade = "not_discoverable"
        if discovery.error:
            reason = f"request failed ({discovery.error})"
        elif discovery.status is None:
            reason = "no response"
        elif discovery.status != 200:
            reason = f"HTTP {discovery.status} at both paths"
        elif not body.strip():
            reason = "empty file"
        else:
            reason = "served an HTML page, not a discovery file"
    elif not parses:
        grade, reason = "partial", "file served but declares no mrf-url"
    elif not conforms and not readable:
        grade, reason = "partial", "MRF filename off-convention and format not JSON/CSV/XML"
    elif not conforms:
        grade, reason = "partial", "MRF filename does not follow <ein>_<name>_standardcharges.<ext>"
    elif not readable:
        grade, reason = "partial", "declared MRF is not JSON, CSV or XML"
    else:
        grade, reason = "discoverable", "all four checks pass"

    return HospitalResult(
        ccn=ccn,
        name=name,
        host=discovery.host,
        txt_present=present,
        txt_parses=parses,
        filename_conforms=conforms,
        format_machine_readable=readable,
        grade=grade,
        reason=reason,
        path=discovery.path,
        locations_in_file=len(records),
        location_matched=matched.location_name if matched else None,
        mrf_urls=urls,
    )


def summarize(results: list[HospitalResult]) -> dict:
    """Shares are over evaluated hospitals: indeterminate ones are left out of
    the denominator (their sites never answered the question)."""
    counts = {g: sum(1 for r in results if r.grade == g) for g in GRADE_RULE}
    evaluated = [r for r in results if r.grade in EVALUATED]
    n = len(evaluated)
    checks = {c: sum(1 for r in evaluated if getattr(r, c)) for c in CHECKS}
    return {
        "hospitals": len(results),
        "evaluated": n,
        "grades": counts,
        "checks_passed": checks,
        "discoverable_share": round(counts["discoverable"] / n, 4) if n else None,
        "file_served_share": round(checks["txt_present"] / n, 4) if n else None,
    }
