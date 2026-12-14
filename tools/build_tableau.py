"""Package the Tableau CSV exports into a workbook: tableau/hpt-la.twbx.

usage: python tools/build_tableau.py   (run tools/export_tableau.py first)

The workbook has four worksheets and one dashboard:
  Grades         hospitals by grade, blocked sites shown in gray
  Why they miss  the reasons the 25 checked hospitals that miss do miss
  Health systems hospitals per system, stacked by grade
  LA vs US       LA's share next to Gigasheet's two national figures
It was written by hand from Tableau's XML format, not saved by Tableau, so open
it once in Tableau Public and save it before relying on it.
"""
import csv
import hashlib
import uuid
import zipfile
from pathlib import Path
from xml.sax.saxutils import quoteattr, escape

OUT = Path("tableau")
DATA_DIR = "Data/hpt-la"
TITLE = "Can a machine find LA hospitals' prices?"
SUBTITLE = ("Los Angeles County hospitals checked for the CMS price transparency discovery file "
            "(cms-hpt.txt), December 14, 2026")
CAVEAT = ("How to read LA vs US: Gigasheet's August 2026 crawl found a valid file at 1,595 of 5,419 US "
          "hospitals (29.4%), counting hospitals it couldn't match to a website or that blocked it as "
          "failing. Leaving those out gives about 47% (derived here, not published). LA's 49% leaves out "
          "blocked sites and leans toward large health systems, so the figures are close but not like for like.")

GRADE_COLORS = [("Discoverable", "#257de0"), ("Partial", "#f2a600"),
                ("Not discoverable", "#ec4647"), ("Blocked by site", "#8a8a8a")]
GRADE_ORDER = [g for g, _ in GRADE_COLORS]

# field: (caption, datatype, role) for every CSV column Tableau should know about
TYPES = {"integer": 20, "real": 5, "string": 129}


def ds_id(name):
    return "federated." + hashlib.sha1(name.encode()).hexdigest()[:28]


def guid(name):
    return "{" + str(uuid.uuid5(uuid.NAMESPACE_URL, "hpt-la/" + name)).upper() + "}"


def q(v):
    return quoteattr(str(v))


def bucket(v):
    return f"<bucket>{escape(chr(34) + v + chr(34))}</bucket>"


def infer(path):
    """Column datatypes from the CSV: integer, real or string."""
    with open(path, newline="", encoding="utf-8") as f:
        rows = list(csv.reader(f))
    header, body = rows[0], rows[1:]
    types = []
    for i, name in enumerate(header):
        vals = [r[i] for r in body if r[i] != ""]
        def ok(cast):
            try:
                [cast(v) for v in vals]
                return bool(vals)
            except ValueError:
                return False
        if name in ("ccn", "run_date", "locations_in_file"):
            t = "string" if name != "locations_in_file" else "integer"
        elif ok(int) and not any(v.startswith("0") and len(v) > 1 for v in vals):
            t = "integer"
        elif ok(float):
            t = "real"
        else:
            t = "string"
        types.append((name, t))
    return types


class Source:
    def __init__(self, stem, caption, captions, formats=None, colors=None):
        self.stem, self.caption, self.id = stem, caption, ds_id(stem)
        self.cols = infer(OUT / f"{stem}.csv")
        self.captions, self.formats, self.colors = captions, formats or {}, colors or {}

    def dtype(self, field):
        return dict(self.cols)[field]

    def xml(self):
        tid = "textscan." + hashlib.sha1(("t" + self.stem).encode()).hexdigest()[:28]
        cols = "".join(f"<column datatype={q(t)} name={q(n)} ordinal={q(i)} />"
                       for i, (n, t) in enumerate(self.cols))
        recs = []
        for i, (n, t) in enumerate(self.cols):
            agg = "Count" if t == "string" else "Sum"
            coll = "<collation flag='0' name='LEN_RUS' />" if t == "string" else ""
            recs.append(
                f"<metadata-record class='column'><remote-name>{escape(n)}</remote-name>"
                f"<remote-type>{TYPES[t]}</remote-type><local-name>[{escape(n)}]</local-name>"
                f"<parent-name>[{self.stem}.csv]</parent-name><remote-alias>{escape(n)}</remote-alias>"
                f"<ordinal>{i}</ordinal><local-type>{t}</local-type><aggregation>{agg}</aggregation>"
                f"<contains-null>true</contains-null>{coll}</metadata-record>")
        defs = []
        for n, t in self.cols:
            role = "measure" if t in ("integer", "real") and n not in ("ccn",) else "dimension"
            kind = "quantitative" if role == "measure" else "nominal"
            cap = f" caption={q(self.captions[n])}" if n in self.captions else ""
            fmt = f" default-format={q(self.formats[n])}" if n in self.formats else ""
            defs.append(f"<column{cap} datatype={q(t)}{fmt} name={q('[' + n + ']')} role={q(role)} type={q(kind)} />")
        style = ""
        for field, mapping in self.colors.items():
            maps = "".join(f"<map to={q(c)}>{bucket(v)}</map>" for v, c in mapping)
            style += (f"<style-rule element='mark'><encoding attr='color' field={q('[none:' + field + ':nk]')} "
                      f"type='palette'>{maps}</encoding></style-rule>")
        style = f"<style>{style}</style>" if style else ""
        return (
            f"<datasource caption={q(self.caption)} inline='true' name={q(self.id)} version='18.1'>"
            f"<connection class='federated'><named-connections>"
            f"<named-connection caption={q(self.stem)} name={q(tid)}>"
            f"<connection class='textscan' directory={q(DATA_DIR)} filename={q(self.stem + '.csv')} "
            f"password='' server='' /></named-connection></named-connections>"
            f"<relation connection={q(tid)} name={q(self.stem + '.csv')} table={q('[' + self.stem + '#csv]')} type='table'>"
            f"<columns character-set='UTF-8' header='yes' locale='en_US' separator=','>{cols}</columns></relation>"
            f"<metadata-records>{''.join(recs)}</metadata-records></connection>"
            f"<aliases enabled='yes' />{''.join(defs)}"
            f"<layout dim-ordering='alphabetic' measure-ordering='alphabetic' show-structure='true' />"
            f"{style}"
            f"<semantic-values><semantic-value key='[Country].[Name]' value='&quot;United States&quot;' /></semantic-values>"
            f"</datasource>")


def worksheet(name, title, src, dim, measure, color=None, order=None, mark_color=None):
    """A horizontal bar chart: dim on Rows, SUM(measure) on Columns, labelled."""
    d, m = f"[none:{dim}:nk]", f"[sum:{measure}:qk]"
    deps = [f"<column datatype='string' name={q('[' + dim + ']')} role='dimension' type='nominal' />",
            f"<column-instance column={q('[' + dim + ']')} derivation='None' name={q(d)} pivot='key' type='nominal' />",
            f"<column datatype={q(src.dtype(measure))} name={q('[' + measure + ']')} role='measure' type='quantitative' />",
            f"<column-instance column={q('[' + measure + ']')} derivation='Sum' name={q(m)} pivot='key' type='quantitative' />"]
    enc = f"<text column={q('[' + src.id + '].' + m)} />"
    if color and color != dim:
        c = f"[none:{color}:nk]"
        deps += [f"<column datatype='string' name={q('[' + color + ']')} role='dimension' type='nominal' />",
                 f"<column-instance column={q('[' + color + ']')} derivation='None' name={q(c)} pivot='key' type='nominal' />"]
    if color:
        enc = f"<color column={q('[' + src.id + '].[none:' + color + ':nk]')} />" + enc
    sorts = ""
    for field, values in (order or {}).items():
        sorts += (f"<manual-sort column={q('[' + src.id + '].[none:' + field + ':nk]')} direction='ASC'>"
                  f"<dictionary>{''.join(bucket(v) for v in values)}</dictionary></manual-sort>")
    mark_style = "<format attr='mark-labels-show' value='true' />"
    if mark_color:
        mark_style += f"<format attr='mark-color' value={q(mark_color)} />"
    return (
        f"<worksheet name={q(name)}>"
        f"<layout-options><title><formatted-text><run bold='true' fontsize='12'>{escape(title)}</run>"
        f"</formatted-text></title></layout-options>"
        f"<table><view><datasources><datasource caption={q(src.caption)} name={q(src.id)} /></datasources>"
        f"<datasource-dependencies datasource={q(src.id)}>{''.join(deps)}</datasource-dependencies>"
        f"{sorts}<aggregation value='true' /></view><style />"
        f"<panes><pane selection-relaxation-option='selection-relaxation-allow'>"
        f"<view><breakdown value='auto' /></view><mark class='Bar' /><encodings>{enc}</encodings>"
        f"<style><style-rule element='mark'>{mark_style}</style-rule></style></pane></panes>"
        f"<rows>[{src.id}].{d}</rows><cols>[{src.id}].{m}</cols></table>"
        f"<simple-id uuid={q(guid(name))} /></worksheet>")


def window(name):
    return (f"<window class='worksheet' name={q(name)}><cards>"
            f"<edge name='left'><strip size='160'><card type='pages' /><card type='filters' />"
            f"<card type='marks' /></strip></edge>"
            f"<edge name='top'><strip size='2147483647'><card type='columns' /></strip>"
            f"<strip size='2147483647'><card type='rows' /></strip>"
            f"<strip size='31'><card type='title' /></strip></edge></cards>"
            f"<simple-id uuid={q(guid('w' + name))} /></window>")


def dashboard(name, sheets):
    """Title, two rows of two charts, and the benchmark caveat at the bottom."""
    z = lambda i, x, y, w, h, extra="": f"<zone h='{h}' id='{i}' w='{w}' x='{x}' y='{y}'{extra}"
    a, b, c, d = sheets
    zones = (
        z(1, 0, 0, 100000, 100000, " type-v2='layout-basic'") + ">"
        + z(2, 800, 1000, 98400, 98000, " param='vert' type-v2='layout-flow'") + ">"
        + z(3, 800, 1000, 98400, 6000, " type-v2='title'") + " />"
        + z(4, 800, 7000, 98400, 5000, " type-v2='text'") + ">"
        + f"<formatted-text><run fontcolor='#666666' fontsize='10'>{escape(SUBTITLE)}</run></formatted-text></zone>"
        + z(5, 800, 12000, 98400, 38000, " param='horz' type-v2='layout-flow'") + ">"
        + z(6, 800, 12000, 49200, 38000, f" name={q(a)}") + " />"
        + z(7, 50000, 12000, 49200, 38000, f" name={q(b)}") + " /></zone>"
        + z(8, 800, 50000, 98400, 39000, " param='horz' type-v2='layout-flow'") + ">"
        + z(9, 800, 50000, 49200, 39000, f" name={q(c)}") + " />"
        + z(10, 50000, 50000, 49200, 39000, f" name={q(d)}") + " /></zone>"
        + z(11, 800, 89000, 98400, 10000, " type-v2='text'") + ">"
        + f"<formatted-text><run fontcolor='#666666' fontsize='9'>{escape(CAVEAT)}</run></formatted-text></zone>"
        + "</zone></zone>")
    return (f"<dashboard name={q(name)}><layout-options><title><formatted-text>"
            f"<run bold='true' fontsize='18'>{escape(TITLE)}</run></formatted-text></title></layout-options>"
            f"<style /><size maxheight='900' maxwidth='1200' minheight='900' minwidth='1200' />"
            f"<zones>{zones}</zones><simple-id uuid={q(guid(name))} /></dashboard>")


def main():
    grade_map = {"grade": GRADE_COLORS}
    hosp = Source("hospitals", "LA hospitals", {
        "hospital": "Hospital", "health_system": "Health system", "grade": "Grade",
        "hospital_count": "Hospitals", "why": "Why", "city": "City"}, colors=grade_map)
    reasons = Source("reasons", "Reasons", {"reason": "Reason", "hospitals": "Hospitals"})
    systems = Source("systems", "Health systems", {"health_system": "Health system", "grade": "Grade",
                                                    "hospitals": "Hospitals"}, colors=grade_map)
    bench = Source("benchmark", "Benchmark", {"group": "Group", "share": "Share passing"},
                   formats={"share": "p0.0%"},
                   colors={"group": [("LA County, checked hospitals (this project)", "#257de0"),
                                     ("US, hospitals Gigasheet could check (derived)", "#8a8a8a"),
                                     ("US, all hospitals (Gigasheet, published)", "#c4c4c4")]})

    def col(path, field, key):
        with open(path, newline="", encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
        seen = []
        for r in sorted(rows, key=lambda r: int(r[key])):
            if r[field] not in seen:
                seen.append(r[field])
        return seen

    sheets = [
        ("Grades", "How 57 LA hospitals grade (49 checked, 8 blocked)", hosp, "grade", "hospital_count",
         dict(color="grade", order={"grade": GRADE_ORDER})),
        ("Why they miss", "Why 25 checked hospitals miss", reasons, "reason", "hospitals",
         dict(order={"reason": col(OUT / "reasons.csv", "reason", "reason_order")}, mark_color="#5b6770")),
        ("Health systems", "Hospitals by health system and grade", systems, "health_system", "hospitals",
         dict(color="grade", order={"health_system": col(OUT / "systems.csv", "health_system", "system_order"),
                                    "grade": GRADE_ORDER})),
        ("LA vs US", "Share of hospitals passing: LA vs US", bench, "group", "share",
         dict(color="group", order={"group": col(OUT / "benchmark.csv", "group", "group_order")})),
    ]
    names = [s[0] for s in sheets]
    dash = "HPT-LA dashboard"
    twb = (
        "<?xml version='1.0' encoding='utf-8' ?>\n"
        "<workbook original-version='18.1' source-build='2023.3.0 (20233.23.1017.0948)' "
        "source-platform='win' version='18.1' xmlns:user='http://www.tableausoftware.com/xml/user'>"
        "<preferences><preference name='ui.encoding.shelf.height' value='24' />"
        "<preference name='ui.shelf.height' value='26' /></preferences>"
        f"<datasources>{''.join(s.xml() for s in (hosp, reasons, systems, bench))}</datasources>"
        f"<worksheets>{''.join(worksheet(n, t, s, d, m, **kw) for n, t, s, d, m, kw in sheets)}</worksheets>"
        f"<dashboards>{dashboard(dash, names)}</dashboards>"
        f"<windows saved-dpi-scale-factor='1.25' source-height='37'>{''.join(window(n) for n in names)}"
        f"<window class='dashboard' maximized='true' name={q(dash)}><viewpoints>"
        f"{''.join(f'<viewpoint name={q(n)} />' for n in names)}</viewpoints><active id='-1' />"
        f"<simple-id uuid={q(guid('w' + dash))} /></window></windows></workbook>\n")
    with zipfile.ZipFile(OUT / "hpt-la.twbx", "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("hpt-la.twb", twb)
        for stem in ("hospitals", "reasons", "systems", "benchmark"):
            zf.write(OUT / f"{stem}.csv", f"{DATA_DIR}/{stem}.csv")
    print(f"{OUT / 'hpt-la.twbx'} written, {len(twb)} bytes of XML")


if __name__ == "__main__":
    main()
