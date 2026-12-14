"""Find and parse a hospital's cms-hpt.txt discovery file.

The CMS spec (45 CFR 180.50(d)(6)) asks each hospital to serve a plain-text
file named ``cms-hpt.txt`` at the root of the site that hosts its
machine-readable file (MRF). Each record looks like::

    location-name: Example Hospital
    source-page-url: https://example.org/price-transparency
    mrf-url: https://example.org/12-3456789_example-hospital_standardcharges.json
    contact-name: Jane Doe
    contact-email: pricing@example.org

Parsing here is pure (no network). ``fetch_discovery_file`` is the only
function that makes requests, and it is kept small so it can be swapped for
recorded captures (see ``run.py --captures``).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Optional

PATHS = ("/cms-hpt.txt", "/.well-known/cms-hpt.txt")

# Canonical key -> spellings seen in the wild after normalization.
KEY_ALIASES = {
    "location_name": {"location_name", "locationname", "hospital_name", "location"},
    "source_page_url": {"source_page_url", "sourcepageurl", "source_url", "source_page"},
    "mrf_url": {"mrf_url", "mrfurl", "mrf", "machine_readable_file_url", "file_url"},
    "contact_name": {"contact_name", "contactname"},
    "contact_email": {"contact_email", "contactemail", "email"},
}
_ALIAS_LOOKUP = {alias: canon for canon, aliases in KEY_ALIASES.items() for alias in aliases}

_HTML_MARKERS = ("<!doctype html", "<html", "<head", "<body")


@dataclass
class DiscoveryRecord:
    location_name: Optional[str] = None
    source_page_url: Optional[str] = None
    mrf_url: Optional[str] = None
    contact_name: Optional[str] = None
    contact_email: Optional[str] = None


@dataclass
class DiscoveryResult:
    """What one fetch of a discovery file produced."""

    host: str
    path: Optional[str]          # which path answered, or None if neither did
    status: Optional[int]        # HTTP status of the answering path
    body: str = ""
    error: Optional[str] = None
    records: list = field(default_factory=list)


def normalize_key(raw: str) -> str:
    """'Location Name ' -> 'location_name'; 'MRF-URL' -> 'mrf_url'."""
    key = raw.strip().lower()
    key = re.sub(r"[\s\-]+", "_", key)
    key = re.sub(r"[^a-z0-9_]", "", key)
    return key.strip("_")


def canonical_key(raw: str) -> Optional[str]:
    key = normalize_key(raw)
    if key in _ALIAS_LOOKUP:
        return _ALIAS_LOOKUP[key]
    return _ALIAS_LOOKUP.get(key.replace("_", ""))


def looks_like_html(body: str) -> bool:
    """A 200 that returns a web page is a soft 404, not a discovery file."""
    head = body.lstrip()[:500].lower()
    return any(marker in head for marker in _HTML_MARKERS)


def parse_discovery_text(body: str) -> list[DiscoveryRecord]:
    """Parse cms-hpt.txt into records.

    The spec gives no record separator for multi-location files. A blank line
    or a repeated key starts a new record, which is how real files are laid out.
    Unknown keys are ignored; lines without a colon are ignored.
    """
    if not body or looks_like_html(body):
        return []
    records: list[DiscoveryRecord] = []
    current: dict[str, str] = {}

    def flush():
        if current:
            records.append(DiscoveryRecord(**current))
            current.clear()

    for line in body.replace("﻿", "").splitlines():
        if not line.strip():
            flush()
            continue
        if ":" not in line:
            continue
        raw_key, value = line.split(":", 1)
        key = canonical_key(raw_key)
        if key is None:
            continue
        value = value.strip()
        if key in current:
            flush()
        current[key] = value
    flush()
    # A record with no MRF URL and no name carries no information.
    return [r for r in records if r.mrf_url or r.location_name]


def fetch_discovery_file(host: str, session=None, timeout: float = 20.0) -> DiscoveryResult:
    """Try the root path, then /.well-known/. Returns the first usable answer."""
    import requests  # imported here so parsing and tests need no network deps

    session = session or requests.Session()
    headers = {"User-Agent": "hpt-la-research/0.1 (public price transparency study)"}
    last = DiscoveryResult(host=host, path=None, status=None)
    for path in PATHS:
        url = f"https://{host}{path}"
        try:
            resp = session.get(url, headers=headers, timeout=timeout, allow_redirects=True)
        except Exception as exc:  # network errors are recorded, not raised
            last = DiscoveryResult(host=host, path=None, status=None, error=type(exc).__name__)
            continue
        body = resp.text if resp.status_code == 200 else ""
        records = parse_discovery_text(body)
        result = DiscoveryResult(host=host, path=path, status=resp.status_code, body=body, records=records)
        if records:
            return result
        last = result
    return last
