"""Unit tests for parsing and grading. No network."""
from hpt_la.compliance import (
    GRADE_RULE,
    evaluate,
    file_format,
    filename_conforms,
    format_machine_readable,
    match_location,
    summarize,
)
from hpt_la.discovery import (
    DiscoveryRecord,
    DiscoveryResult,
    canonical_key,
    looks_like_html,
    normalize_key,
    parse_discovery_text,
)

SINGLE = """location-name: Example General Hospital
source-page-url: https://example.org/price-transparency
mrf-url: https://example.org/files/95-1234567_example-general-hospital_standardcharges.json
contact-name: Pat Lee
contact-email: pricing@example.org
"""

MULTI_BLANK = """location-name: North Campus
source-page-url: https://sys.example/pt
mrf-url: https://sys.example/95-1111111_north-campus_standardcharges.csv
contact-name: A
contact-email: a@sys.example

location-name: South Campus
source-page-url: https://sys.example/pt
mrf-url: https://sys.example/95-2222222_south-campus_standardcharges.csv
contact-name: B
contact-email: b@sys.example
"""

MULTI_NO_BLANK = MULTI_BLANK.replace("\n\n", "\n")

MESSY_KEYS = """﻿Location Name : Example General Hospital
Source_Page_URL: https://example.org/pt
MRF URL: https://example.org/951234567_example_standardcharges.xml
Contact-Name: x
"""


def result(body, status=200, path="/cms-hpt.txt", host="example.org"):
    return DiscoveryResult(host=host, path=path, status=status, body=body, records=parse_discovery_text(body) if status == 200 else [])


# --- key normalization -----------------------------------------------------

def test_normalize_key_handles_case_spaces_hyphens():
    assert normalize_key(" Location Name ") == "location_name"
    assert normalize_key("MRF-URL") == "mrf_url"


def test_canonical_key_aliases():
    assert canonical_key("MRF URL") == "mrf_url"
    assert canonical_key("mrfurl") == "mrf_url"
    assert canonical_key("Source_Page_URL") == "source_page_url"
    assert canonical_key("favourite-colour") is None


# --- parsing ---------------------------------------------------------------

def test_parse_single_record():
    recs = parse_discovery_text(SINGLE)
    assert len(recs) == 1
    assert recs[0].location_name == "Example General Hospital"
    assert recs[0].mrf_url.endswith("_standardcharges.json")


def test_parse_multi_with_blank_lines():
    assert [r.location_name for r in parse_discovery_text(MULTI_BLANK)] == ["North Campus", "South Campus"]


def test_parse_multi_repeated_key_without_blank_lines():
    recs = parse_discovery_text(MULTI_NO_BLANK)
    assert len(recs) == 2
    assert recs[1].contact_email == "b@sys.example"


def test_parse_messy_keys_and_bom():
    recs = parse_discovery_text(MESSY_KEYS)
    assert len(recs) == 1
    assert recs[0].location_name == "Example General Hospital"
    assert recs[0].mrf_url.endswith(".xml")


def test_url_values_keep_their_colons():
    recs = parse_discovery_text("mrf-url: https://a.example:8443/x_standardcharges.json")
    assert recs[0].mrf_url == "https://a.example:8443/x_standardcharges.json"


def test_html_soft_404_parses_to_nothing():
    page = "<!DOCTYPE html><html><head><title>Not found</title></head><body>mrf-url: x</body></html>"
    assert looks_like_html(page)
    assert parse_discovery_text(page) == []


def test_empty_and_junk_parse_to_nothing():
    assert parse_discovery_text("") == []
    assert parse_discovery_text("hello world\nno colons here") == []


# --- filename and format ---------------------------------------------------

def test_filename_conforms_with_and_without_ein_hyphen():
    assert filename_conforms("https://x/95-1234567_a-b_standardcharges.json")
    assert filename_conforms("https://x/951234567_a_b_standardcharges.CSV")


def test_filename_with_url_encoding_and_query():
    assert filename_conforms("https://x/dir/95-1234567_St%20Mary_standardcharges.csv?v=2")


def test_filename_rejects_off_convention():
    assert not filename_conforms("https://x/chargemaster-2026.json")
    assert not filename_conforms("https://x/95-1234567_standardcharges.json")  # no name part
    assert not filename_conforms("https://x/95-1234567_a_standardcharges.pdf")


def test_format_detection():
    assert file_format("https://x/a_standardcharges.json?sig=1") == "json"
    assert format_machine_readable("https://x/a.xml")
    assert not format_machine_readable("https://x/a.pdf")
    assert not format_machine_readable("https://x/download")


# --- location matching -----------------------------------------------------

def test_match_location_picks_own_record():
    recs = parse_discovery_text(MULTI_BLANK)
    assert match_location("North Campus Medical Center", recs).location_name == "North Campus"


def test_match_location_refuses_weak_match():
    recs = parse_discovery_text(MULTI_BLANK)
    assert match_location("Harbor Valley Hospital", recs) is None


# --- grading ---------------------------------------------------------------

def test_grade_discoverable():
    r = evaluate("050001", "Example General Hospital", result(SINGLE))
    assert r.grade == "discoverable"
    assert all([r.txt_present, r.txt_parses, r.filename_conforms, r.format_machine_readable])


def test_grade_partial_when_filename_off_convention():
    body = SINGLE.replace("95-1234567_example-general-hospital_standardcharges.json", "prices.json")
    r = evaluate("050001", "Example General Hospital", result(body))
    assert r.grade == "partial"
    assert r.format_machine_readable and not r.filename_conforms


def test_grade_partial_when_pdf():
    body = SINGLE.replace("standardcharges.json", "standardcharges.pdf")
    r = evaluate("050001", "Example General Hospital", result(body))
    assert r.grade == "partial"
    assert not r.format_machine_readable


def test_grade_partial_when_no_mrf_url():
    r = evaluate("050001", "Example", result("location-name: Example\ncontact-name: x\n"))
    assert r.grade == "partial"
    assert r.txt_present and not r.txt_parses


def test_grade_not_discoverable_on_404():
    r = evaluate("050001", "Example", DiscoveryResult(host="example.org", path="/.well-known/cms-hpt.txt", status=404))
    assert r.grade == "not_discoverable"
    assert "404" in r.reason


def test_grade_not_discoverable_on_html_200():
    r = evaluate("050001", "Example", result("<html><body>Page not found</body></html>"))
    assert r.grade == "not_discoverable"
    assert "HTML" in r.reason


def test_grade_not_discoverable_on_network_error():
    r = evaluate("050001", "Example", DiscoveryResult(host="example.org", path=None, status=None, error="Timeout"))
    assert r.grade == "not_discoverable"
    assert "Timeout" in r.reason


def test_unlisted_hospital_in_multi_file_is_not_discoverable():
    r = evaluate("050002", "Harbor Valley Hospital", result(MULTI_BLANK))
    assert r.location_matched is None
    assert r.grade == "not_discoverable"
    assert "not listed" in r.reason


def test_single_record_file_judged_as_a_whole():
    r = evaluate("050002", "Some Other Name", result(SINGLE))
    assert r.location_matched is None
    assert r.grade == "discoverable"


def test_location_name_override_used_for_matching():
    r = evaluate("050001", "Kaiser Foundation Hospital - Nowhere", result(MULTI_BLANK),
                 location_name="North Campus")
    assert r.location_matched is not None and r.grade == "discoverable"


def test_blocked_is_indeterminate_and_left_out_of_share():
    blocked = evaluate("3", "Blocked", DiscoveryResult(host="b", path=None, status=403), blocked=True)
    assert blocked.grade == "indeterminate"
    s = summarize([evaluate("1", "Example General Hospital", result(SINGLE)), blocked])
    assert s["evaluated"] == 1 and s["discoverable_share"] == 1.0


def test_filename_accepts_ein_npi_but_not_document_id_prefix():
    assert filename_conforms("https://x/953527031-1477596583_long-beach_standardcharges.json")
    assert not filename_conforms("https://x/1157354_956000927_la-general_standardcharges.json")
    assert not filename_conforms("https://x/941105628-panorama-medical-center-standard-charges-scal-en.csv")


def test_format_from_query_string():
    assert format_machine_readable("https://v/Reports.aspx?dbName=x&fileType=CSV")
    assert not format_machine_readable("https://v/api/charges/mrf")
    assert not format_machine_readable("https://v/report.aspx?fileType=PDF")


def test_matched_hospital_not_penalised_for_sibling():
    body = MULTI_BLANK.replace("95-2222222_south-campus_standardcharges.csv", "south.pdf")
    r = evaluate("050001", "North Campus", result(body))
    assert r.grade == "discoverable"


def test_reachability_not_part_of_grade():
    r = evaluate("050001", "Example General Hospital", result(SINGLE))
    r.mrf_reachable = False
    assert r.grade == "discoverable"


def test_summary_counts():
    rs = [
        evaluate("1", "Example General Hospital", result(SINGLE)),
        evaluate("2", "Example", DiscoveryResult(host="e", path=None, status=404)),
    ]
    s = summarize(rs)
    assert s["hospitals"] == 2
    assert s["grades"]["discoverable"] == 1
    assert s["discoverable_share"] == 0.5
    assert set(s["grades"]) == set(GRADE_RULE)
