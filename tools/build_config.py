"""Build config/hospitals.yml: the LA County scope, each hospital's verified
domain, the evidence for it, and any name override used to find its record in
a health system's file. Hospitals whose own domain could not be confirmed are
kept with domain: null and are left out of the scoring."""
import csv
import yaml

SRC = "data/cms/la_county_hospitals.psv"

# domain -> evidence: a page on that domain, found by web search, about the
# hospital's price transparency or billing.
EVIDENCE = {
    "www.uclahealth.org": "uclahealth.org/patient-resources/billing-insurance/price-transparency",
    "healthy.kaiserpermanente.org": "healthy.kaiserpermanente.org/southern-california/doctors-locations/hospital-standard-charges",
    "www.providence.org": "providence.org price transparency pages (search result on own domain)",
    "www.cedars-sinai.org": "cedars-sinai.org price transparency page (search result on own domain)",
    "www.keckmedicine.org": "keckmedicine.org pricing page (search result on own domain)",
    "dhs.lacounty.gov": "dhs.lacounty.gov/patient-information/get-coverage/hospital-price-transparency/",
    "www.pihhealth.org": "pihhealth.org price transparency page (search result on own domain)",
    "www.adventisthealth.org": "adventisthealth.org price transparency page (search result on own domain)",
    "www.memorialcare.org": "memorialcare.org/patients-visitors/patient-financial-tools-and-resources",
    "www.commonspirit.org": "dignityhealth.org/price-transparency; dignityhealth.org/cms-hpt.txt redirects to commonspirit.org",
    "www.huntingtonhealth.org": "huntingtonhealth.org price transparency page (search result on own domain)",
    "www.chla.org": "chla.org price transparency page (search result on own domain)",
    "www.torrancememorial.org": "torrancememorial.org/patients-visitors/billing-insurance/price-transparency/",
    "stfrancismedicalcenter.com": "stfrancismedicalcenter.com/patients-visitors/price-transparency/",
    "centinelamed.com": "centinelamed.com price transparency page (search result on own domain)",
    "www.ahmchealth.com": "ahmchealth.com per-hospital Price_Transparency pages (listed in the system's own file)",
    "www.avmc.org": "avmc.org/patients/billing-insurance-pricing",
    "www.hollywoodpresbyterian.com": "hollywoodpresbyterian.com/billing-and-financial-services/",
    "www.valleypres.org": "valleypres.org/.../billing-payments-cost-of-care/hospital-charges",
    "www.pvhmc.org": "pvhmc.org/patients-visitors/financial-questions/price-transparency",
    "www.henrymayo.com": "henrymayo.com/patients-visitors/billing-insurance-and-financial-assistance/cost-of-care",
    "www.mlkch.org": "mlkch.org/node/5192 (Hospital Price Transparency)",
    "www.casacolina.org": "casacolina.org/patients-families/hospital-charges",
    "catalinaislandhealth.org": "catalinaislandhealth.org/directory/",
    "collegemedicalcenter.com": "collegemedicalcenter.com patient billing notices (search results on own domain)",
}

# ccn -> (domain, location_name override or None)
DOMAIN = {
    "050262": ("www.uclahealth.org", None),
    "050112": ("www.uclahealth.org", "UCLA Santa Monica"),
    "050481": ("www.uclahealth.org", None),
    "050137": ("healthy.kaiserpermanente.org", "Panorama Medical Center"),
    "050138": ("healthy.kaiserpermanente.org", "Los Angeles Sunset"),
    "050139": ("healthy.kaiserpermanente.org", "Downey Medical Center"),
    "050411": ("healthy.kaiserpermanente.org", "South Bay Medical Center"),
    "050561": ("healthy.kaiserpermanente.org", "West Los Angeles"),
    "050677": ("healthy.kaiserpermanente.org", "Woodland Hills"),
    "050723": ("healthy.kaiserpermanente.org", "Baldwin Park"),
    "050078": ("www.providence.org", None),
    "050235": ("www.providence.org", None),
    "050278": ("www.providence.org", None),
    "050290": ("www.providence.org", None),
    "050353": ("www.providence.org", None),
    "050761": ("www.providence.org", None),
    "050625": ("www.cedars-sinai.org", None),
    "050740": ("www.cedars-sinai.org", "Cedars-Sinai Marina"),
    "050696": ("www.keckmedicine.org", None),
    "050660": ("www.keckmedicine.org", None),
    "050124": ("www.keckmedicine.org", None),
    "050238": ("www.keckmedicine.org", None),
    "050373": ("dhs.lacounty.gov", None),
    "050376": ("dhs.lacounty.gov", None),
    "050040": ("dhs.lacounty.gov", None),
    "050717": ("dhs.lacounty.gov", None),
    "050169": ("www.pihhealth.org", None),
    "050393": ("www.pihhealth.org", None),
    "050471": ("www.pihhealth.org", None),
    "050239": ("www.adventisthealth.org", None),
    "050103": ("www.adventisthealth.org", None),
    # Judgment call: the file's only White Memorial record is the Los Angeles
    # campus, so Montebello is matched on its own distinguishing word.
    "050350": ("www.adventisthealth.org", "Montebello"),
    "050485": ("www.memorialcare.org", None),
    "053309": ("www.memorialcare.org", "Miller Children's & Women's"),
    "050149": ("www.commonspirit.org", None),
    "050058": ("www.commonspirit.org", "Glendale Memorial Hospital"),
    "050116": ("www.commonspirit.org", None),
    "050191": ("www.commonspirit.org", None),
    "050438": ("www.huntingtonhealth.org", None),
    "053302": ("www.chla.org", None),
    "050351": ("www.torrancememorial.org", None),
    "050104": ("stfrancismedicalcenter.com", None),
    "050739": ("centinelamed.com", None),
    "050132": ("www.ahmchealth.com", None),
    "050735": ("www.ahmchealth.com", None),
    "050736": ("www.ahmchealth.com", None),
    "050737": ("www.ahmchealth.com", None),
    "050738": ("www.ahmchealth.com", None),
    "050056": ("www.avmc.org", None),
    "050063": ("www.hollywoodpresbyterian.com", None),
    "050126": ("www.valleypres.org", None),
    "050231": ("www.pvhmc.org", None),
    "050624": ("www.henrymayo.com", None),
    "050779": ("www.mlkch.org", None),
    "050782": ("www.casacolina.org", None),
    "051307": ("catalinaislandhealth.org", None),
    "050776": ("collegemedicalcenter.com", None),
}

rows = list(csv.DictReader(open(SRC), delimiter="|"))
hospitals = []
for r in rows:
    t = r["hospital_type"]
    if t == "Psychiatric" or "VA" in t or "Veterans" in r["hospital_ownership"]:
        continue
    domain, loc = DOMAIN.get(r["facility_id"], (None, None))
    h = {"ccn": r["facility_id"], "name": r["facility_name"], "city": r["citytown"],
         "type": t, "ownership": r["hospital_ownership"], "domain": domain,
         "verified": domain is not None,
         "evidence": EVIDENCE.get(domain) if domain else "no search result on a domain the hospital clearly owns"}
    if loc:
        h["location_name"] = loc
    hospitals.append(h)

yaml.safe_dump({"captured": "2026-12-14", "hospitals": hospitals},
               open("config/hospitals.yml", "w"), sort_keys=False, width=200)
print(len(hospitals), "in scope;", sum(h["verified"] for h in hospitals), "verified")
missing = set(DOMAIN) - {h["ccn"] for h in hospitals}
print("DOMAIN ccns not in scope:", missing)
