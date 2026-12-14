"""Shared labels for the dashboard and the Tableau export: health systems,
plain-words reasons and the national benchmark."""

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
