#!/usr/bin/env python3
"""Writes the concept page mocks for the design review in this folder.

Four options (a, b, c, d), each as three static pages for the same concepts: Beam (aeco-01008), Owner-contractor
agreement (aeco-00140) and Design review (aeco-00199). Reads the built explorer data in site/, so run
`python3 scripts/build_site.py` first. This is a research mock, not the site build: scripts/build_site.py and
site/template.html are untouched. Run from the repository root:

    python3 docs/research/concept-page/make_mocks.py
"""
import base64
import json
import math
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[3]
HERE = pathlib.Path(__file__).resolve().parent
SITE = ROOT / "site"
LIVE = "https://aecoware.github.io/aecxonomy/"
IRI = "https://w3id.org/aeco/"
CONCEPTS = ["aeco-01008", "aeco-00140", "aeco-00199"]
OPTIONS = {
    "a": ("The panel, as a page", "One column, in the order of the explorer's side panel."),
    "b": ("Entry with a sidebar", "A reference entry: text on the left, the facts and a contents list on the right."),
    "c": ("Picture first", "A large viewer or document specimen at the top, like a catalogue card."),
    "d": ("Where it sits", "A small map of the path at the top, then the taxonomy on the left and the world on the right."),
}
MODEL_VIEWER = "https://cdn.jsdelivr.net/npm/@google/model-viewer@4.4.0/dist/model-viewer.min.js"
FONTS = "https://fonts.googleapis.com/css2?family=Newsreader:opsz@6..72&family=Inter:wght@400;500;600&family=Geist+Mono:wght@400;500&display=swap"
SRC_NAME = {"wikidata": "Wikidata", "ifc": "IFC 4.3", "uniclass": "Uniclass 2015", "brick": "Brick", "rec": "RealEstateCore", "bot": "BOT", "iso": "ISO 12006-2", "riba": "RIBA Plan of Work"}
SRC_URL = {
    "wikidata": lambda t: "https://www.wikidata.org/wiki/" + t,
    "ifc": lambda t: "https://identifier.buildingsmart.org/uri/buildingsmart/ifc/4.3/class/" + t,
    "uniclass": lambda t: "https://uniclass.thenbs.com/taxon/" + t,
    "brick": lambda t: "https://brickschema.org/schema/Brick#" + t,
    "rec": lambda t: "https://w3id.org/rec#" + t,
    "bot": lambda t: "https://w3id.org/bot#" + t,
}
REL = {"exact": "Exact", "close": "Close", "broad": "Broader", "narrow": "Narrower"}

# ---- Mock sidecar data: what src/models/ and src/examples/ would hold. Not in the repository's data yet. ----
MODELS = {
    "aeco-01008": {
        "file": "../shared/beam.glb",
        "caption": "A generic steel wide-flange beam, 3 m long.",
        "maker": "Aecoware, made from primitives",
        "licence": "CC BY 4.0",
        "licence_url": "https://creativecommons.org/licenses/by/4.0/",
        "size": "3 KB",
        "alt": "A steel I-beam: two flat flanges joined by a thin vertical web, seen from one end and above.",
    }
}
EXAMPLES = {
    "aeco-01008": [
        {"title": "UFGS 05 12 00, Structural Steel", "kind": "Specification", "source": "Unified Facilities Guide Specifications, US Department of Defense",
         "url": "https://www.wbdg.org/ffc/dod/unified-facilities-guide-specifications-ufgs/ufgs-05-12-00", "licence": "Public domain (US federal work)",
         "note": "How a US federal project specifies the steel that beams are made of."},
        {"title": "Steel Construction Manual, W-shapes", "kind": "Reference", "source": "American Institute of Steel Construction (AISC)",
         "url": "https://www.aisc.org/publications/steel-construction-manual-resources/", "licence": "© AISC, link only",
         "note": "The standard sizes of steel beams in the US, such as W16×36."},
        {"title": "Steel beams, photographs", "kind": "Pictures", "source": "Wikimedia Commons",
         "url": "https://commons.wikimedia.org/wiki/Category:Steel_beams", "licence": "CC BY-SA and public domain, varies by file",
         "note": "Beams on site and in buildings, for what one looks like in place."},
    ],
    "aeco-00140": [
        {"title": "AIA A101–2017, Owner and Contractor, stipulated sum", "kind": "Contract form", "source": "American Institute of Architects",
         "url": "https://www.aiacontracts.com/contract-documents/", "licence": "© AIA, link only. Sample for viewing on the AIA site",
         "note": "The most used US form of this agreement, with A201 as its general conditions."},
        {"title": "EJCDC C-520, Owner and Contractor, stipulated price", "kind": "Contract form", "source": "Engineers Joint Contract Documents Committee",
         "url": "https://www.ejcdc.org/", "licence": "© EJCDC, link only",
         "note": "The engineering and infrastructure version."},
        {"title": "Standard Form 1442, Solicitation, Offer and Award (Construction)", "kind": "Government form", "source": "US General Services Administration",
         "url": "https://www.gsa.gov/forms-library/solicitation-offer-and-award-construction-alteration-or-repair", "licence": "Public domain (US federal work)",
         "note": "How the US federal government awards a construction contract; the form becomes the agreement."},
    ],
    "aeco-00199": [],
}
# What a "kind" of example looks like as a specimen: a sheet of paper, a card or a picture frame.
SPECIMEN = {"Specification": "sheet", "Reference": "book", "Pictures": "frame", "Contract form": "sheet", "Government form": "sheet"}


def esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def load():
    data = json.loads((SITE / "explorer-data.json").read_text())
    ttl = json.loads((SITE / "explorer-turtle.json").read_text())["ttl"]
    by = {}
    for r in data["c"]:
        code, parent, us, gb, definition, alts, alts_gb, hidden, tags, scope, std, created, modified = r
        by[code] = dict(code=code, parent=parent, label=us, gb=gb, definition=definition, alts=[a for a in alts.split("|") if a],
                        alts_gb=[a for a in alts_gb.split("|") if a], hidden=[a for a in hidden.split("|") if a], tags=tags.split("|"),
                        scope=scope, std=std.split("|"), created=created, modified=modified, children=[])
    for c in by.values():
        if c["parent"]:
            by[c["parent"]]["children"].append(c["code"])
    related = {}
    for a, b in data["r"]:
        related.setdefault(a, []).append(b)
        related.setdefault(b, []).append(a)

    def below(code):
        return sum(1 + below(k) for k in by[code]["children"])
    for c in by.values():
        c["below"] = below(c["code"])
    return by, data["m"], related, data["tags"], ttl, data["version"]


def path_of(by, code):
    out = []
    while code:
        out.append(code)
        code = by[code]["parent"]
    return out[::-1]


def jsonld(c, maps):
    ctx = {"skos": "http://www.w3.org/2004/02/skos/core#", "aeco": IRI, "dct": "http://purl.org/dc/terms/"}
    doc = {"@context": ctx, "@id": "aeco:" + c["code"], "@type": "skos:Concept", "skos:inScheme": {"@id": "aeco:base"},
           "skos:notation": c["code"],
           "skos:prefLabel": [{"@value": c["label"], "@language": "en-US"}] + ([{"@value": c["gb"], "@language": "en-GB"}] if c["gb"] else []),
           "skos:definition": {"@value": c["definition"], "@language": "en"}}
    if c["parent"]:
        doc["skos:broader"] = {"@id": "aeco:" + c["parent"]}
    if c["alts"]:
        doc["skos:altLabel"] = [{"@value": a, "@language": "en-US"} for a in c["alts"]] + [{"@value": a, "@language": "en-GB"} for a in c["alts_gb"]]
    if c["scope"]:
        doc["skos:scopeNote"] = {"@value": c["scope"], "@language": "en"}
    doc["aeco:primaryTag"] = {"@id": "aeco:tag-" + c["tags"][0].lower()}
    doc["aeco:tag"] = [{"@id": "aeco:tag-" + t.lower()} for t in c["tags"]]
    ex = [m for m in maps if m[1] == "exact" and m[0] in SRC_URL]
    if ex:
        doc["skos:exactMatch"] = [{"@id": SRC_URL[s](t)} for s, _, t, _ in ex]
    return json.dumps(doc, indent=2, ensure_ascii=False)


def sidecar_ttl(c):
    """The proposed opt-in data for a model and for examples, as it would sit in src/models.ttl and src/examples/."""
    L = ["@prefix aeco: <https://w3id.org/aeco/> .", "@prefix skos: <http://www.w3.org/2004/02/skos/core#> .",
         "@prefix dct: <http://purl.org/dc/terms/> .", "@prefix schema: <https://schema.org/> .", "@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .", ""]
    m = MODELS.get(c["code"])
    if m:
        L += ["# src/models.ttl: one 3D model for a physical concept. Opt-in, beside the core tree, like the mappings.",
              f"aeco:{c['code']} schema:subjectOf aeco:model-{c['code'][5:]} .", "",
              f"aeco:model-{c['code'][5:]} a schema:3DModel ;",
              f"    schema:about aeco:{c['code']} ;",
              f"    schema:contentUrl <{LIVE}models/{c['code']}.glb> ;",
              '    schema:encodingFormat "model/gltf-binary" ;',
              f'    schema:caption "{m["caption"]}"@en ;',
              f'    dct:creator "{m["maker"]}" ;',
              f"    dct:license <{m['licence_url']}> ;",
              '    dct:source "Made for the taxonomy. No outside model was used." .', ""]
    exs = EXAMPLES.get(c["code"], [])
    if exs:
        L += [f"# src/examples/{c['code']}.ttl: outside works that show the concept. The taxonomy links; it does not copy them."]
        for i, e in enumerate(exs, 1):
            open_terms = e["licence"].startswith("Public domain")
            L += [f"aeco:{c['code']} skos:example aeco:example-{c['code'][5:]}-{i} .", "",
                  f"aeco:example-{c['code'][5:]}-{i} a schema:CreativeWork ;",
                  f"    schema:about aeco:{c['code']} ;",
                  f'    schema:name "{e["title"]}"@en ;',
                  f'    dct:type "{e["kind"]}"@en ;',
                  f'    dct:publisher "{e["source"]}" ;',
                  f"    schema:url <{e['url']}> ;",
                  ('    dct:license <https://www.usa.gov/government-copyright> ;' if open_terms else f'    dct:rights "{e["licence"]}. Linked, not reproduced."@en ;'),
                  f'    schema:description "{e["note"]}"@en ;',
                  '    dct:modified "2026-12-16"^^xsd:date .', ""]
    if not m and not exs:
        L += [f"# aeco:{c['code']} has no model and no example. Nothing is written for it: a page says so from the absence."]
    return "\n".join(L)


def highlight_ttl(text):
    out = []
    for line in text.split("\n"):
        if line.lstrip().startswith("#"):
            out.append('<span class="c">' + esc(line) + "</span>")
            continue
        s = esc(line)
        s = re.sub(r'(&quot;(?:[^&]|&(?!quot;))*?&quot;(?:@[A-Za-z-]+|\^\^\w+:\w+)?)', r'<span class="s">\1</span>', s)
        s = re.sub(r'(?<![\w"])((?:skos|dct|aeco|schema|sh|ifc|wd|uc|xsd):[\w-]*|@prefix|\ba\b(?= ))', r'<span class="k">\1</span>', s)
        out.append(s)
    return "\n".join(out)


def highlight_json(text):
    def rep(m):
        return ('<span class="k">' + m.group(1) + "</span>" + m.group(2)) if m.group(2) else '<span class="s">' + m.group(1) + "</span>"
    return re.sub(r'(&quot;(?:[^&]|&(?!quot;))*?&quot;)(\s*:)?', rep, esc(text))


# ---- Drawings: the static I-beam and the small map ----
def beam_svg(w=360, h=240, cls="draw"):
    """An isometric line drawing of the same I-beam as beam.glb: paper faces with ink edges, visible faces only."""
    L, D, BF, TF, TW = 3.0, 0.40, 0.18, 0.011, 0.0075
    ay, ax = math.radians(-38), math.radians(24)

    def proj(p):
        x, y, z = p
        x, z = x * math.cos(ay) + z * math.sin(ay), -x * math.sin(ay) + z * math.cos(ay)
        y, z = y * math.cos(ax) - z * math.sin(ax), y * math.sin(ax) + z * math.cos(ax)
        return x, y, z
    boxes = [(0, L, D / 2 - TF, D / 2, -BF / 2, BF / 2), (0, L, -D / 2, -D / 2 + TF, -BF / 2, BF / 2), (0, L, -D / 2 + TF, D / 2 - TF, -TW / 2, TW / 2)]
    faces = []
    for x0, x1, y0, y1, z0, z1 in boxes:
        faces += [
            ((1, 0, 0), [(x1, y0, z0), (x1, y1, z0), (x1, y1, z1), (x1, y0, z1)]), ((-1, 0, 0), [(x0, y0, z1), (x0, y1, z1), (x0, y1, z0), (x0, y0, z0)]),
            ((0, 1, 0), [(x0, y1, z0), (x0, y1, z1), (x1, y1, z1), (x1, y1, z0)]), ((0, -1, 0), [(x0, y0, z1), (x0, y0, z0), (x1, y0, z0), (x1, y0, z1)]),
            ((0, 0, 1), [(x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]), ((0, 0, -1), [(x1, y0, z0), (x0, y0, z0), (x0, y1, z0), (x1, y1, z0)]),
        ]
    vis = []
    for n, quad in faces:
        nx, ny, nz = proj(n)
        if nz <= 0:
            continue
        pts = [proj(p) for p in quad]
        vis.append((sum(p[2] for p in pts) / 4, pts))
    vis.sort(key=lambda f: f[0])
    xs = [p[0] for _, pts in vis for p in pts]
    ys = [p[1] for _, pts in vis for p in pts]
    sx = (w - 32) / (max(xs) - min(xs))
    sy = (h - 32) / (max(ys) - min(ys))
    s = min(sx, sy)
    ox = (w - (max(xs) - min(xs)) * s) / 2 - min(xs) * s
    oy = (h - (max(ys) - min(ys)) * s) / 2 + max(ys) * s
    polys = "".join(f'<polygon points="{" ".join(f"{ox + x * s:.1f},{oy - y * s:.1f}" for x, y, _ in pts)}"/>' for _, pts in vis)
    return (f'<svg class="{cls}" viewBox="0 0 {w} {h}" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Line drawing of a steel I-beam">'
            f'<g fill="var(--paper)" stroke="var(--ink)" stroke-width="1.5" stroke-linejoin="round">{polys}</g></svg>')


def map_strip(by, c, tint, w=1120, h=168):
    """A static icicle of the path to the concept: one column per level, the siblings at each level, the path filled."""
    path = path_of(by, c["code"])
    roots = [k for k, v in by.items() if not v["parent"]]
    cols = [roots] + [by[p]["children"] for p in path[:-1]]
    if c["children"]:
        cols.append(c["children"])
    cw = w / len(cols)
    out = [f'<svg class="strip" viewBox="0 0 {w} {h}" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Where {esc(c["label"])} sits in the taxonomy">']
    for i, col in enumerate(cols):
        total = sum(by[k]["below"] + 1 for k in col)
        y = 0.0
        x = i * cw
        for k in col:
            hh = h * (by[k]["below"] + 1) / total
            on_path = k in path
            fill = tint if on_path else "var(--paper)"
            weight = "600" if on_path else "400"
            out.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{cw:.1f}" height="{hh:.1f}" fill="{fill}" stroke="var(--ink)" stroke-width="1"/>')
            if hh >= 18:
                label = by[k]["label"]
                room = int((cw - 16) / 7.2)
                if len(label) > room:
                    label = label[: max(room - 1, 1)].rstrip() + "…"
                out.append(f'<text x="{x + 8:.1f}" y="{y + hh / 2 + 4.5:.1f}" font-family="Inter, system-ui, sans-serif" font-size="13" font-weight="{weight}" fill="var(--ink)">{esc(label)}</text>')
            y += hh
        head = ["Branches", "", "", "", ""][i] if i == 0 else ("Narrower" if i == len(cols) - 1 and c["children"] and i == len(path) else "")
    out.append("</svg>")
    return "\n".join(out)


# ---- Page pieces shared by the options ----
def head(title, option, extra_css=""):
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)} · Aecoware Open Taxonomy</title>
<meta name="robots" content="noindex">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="stylesheet" href="{FONTS}">
<link rel="stylesheet" href="../shared/base.css">
<link rel="stylesheet" href="../shared/opt-{option}.css">
{extra_css}
</head>
<body>
"""


def topbar(c, option):
    name, _ = OPTIONS[option]
    return f"""<div class="topbar">
  <div class="ribbon"><div class="wrap"><span class="mock">Mock {option.upper()} · {esc(name)} · <a href="../review.html">Back to the review</a></span><a href="https://aecoware.com">Aecoware.com ↗</a></div></div>
  <header class="top">
    <div class="wrap">
      <a class="brand" href="{LIVE}" aria-label="Aecoware Open Taxonomy, back to the explorer">
        <svg width="28" height="28" viewBox="61 66 232 232" aria-hidden="true"><rect x="61" y="66" width="232" height="232"></rect><g><polygon points="81,114.5 223.2,114.5 273,134.2 273,155.8 127,155.8 81,136.8"></polygon><polygon points="81,191 236,165.5 273,165.5 273,187.5 125.6,208.4 81,199.5"></polygon><polygon points="81,219.5 224.6,219.5 273,228 273,249.2 125,249.2 81,239.5"></polygon></g></svg>
        <span>Aecoware Open Taxonomy</span>
      </a>
      <form class="search" role="search" action="{LIVE}">
        <div class="box">
          <svg width="16" height="16" viewBox="0 0 24 24" aria-hidden="true"><g fill="none" stroke-width="2" stroke-linecap="square"><circle cx="11" cy="11" r="7"></circle><path d="M20 20 L16 16"></path></g></svg>
          <label for="q" class="sr-only">Search concepts</label>
          <input id="q" name="q" type="search" autocomplete="off" placeholder="Search concepts, synonyms or codes">
        </div>
      </form>
      <a class="btn outline small mapbtn" href="{LIVE}#{c['code']}">Open in the map</a>
    </div>
  </header>
</div>
"""


def footer(version):
    return f"""<footer class="site">
  <div class="wrap">
    <div class="f-grid">
      <div class="f-brand"><p class="f-name">Aecoware Open Taxonomy</p><p>An open SKOS taxonomy for architecture, engineering, construction and operations.</p></div>
      <ul><li><a href="https://github.com/Aecoware/aecxonomy">Source on GitHub</a></li><li><a href="https://github.com/Aecoware/aecxonomy/blob/main/NOTICE.md">Credits and third-party notices</a></li><li><a href="https://aecoware.com">Aecoware.com</a></li></ul>
    </div>
    <p class="f-note"><span>© 2026 the Aecoware founders</span><span>Content <a href="https://creativecommons.org/licenses/by/4.0/" rel="license">CC BY 4.0</a>, code Apache 2.0</span><span>v{esc(version)}</span></p>
  </div>
</footer>
"""


def crumbs(by, c, tag="nav"):
    path = path_of(by, c["code"])[:-1]
    items = " <span class=\"sep\">›</span> ".join(f'<a href="{LIVE}#{k}">{esc(by[k]["label"])}</a>' for k in path)
    return f'<{tag} class="path" aria-label="Path">{items}</{tag}>'


def title_block(c, h="h1"):
    return f"""<div class="titlerow"><{h}>{esc(c["label"])}</{h}><span class="code-pill">{c["code"]}</span><button type="button" class="copy" data-copy="{IRI}{c["code"]}">Copy IRI</button></div>
<div class="iri">{IRI}{c["code"]}</div>"""


def definition(c):
    s = f'<p class="def">{esc(c["definition"])}</p>'
    if c["scope"]:
        s += f'<p class="note">{esc(c["scope"])}.</p>'
    return s


def tags_block(c, tagdefs):
    rows = "".join(
        f'<div class="q"><b><i style="background:var(--q-{t.lower()})"></i>{t}</b><span>{esc(tagdefs[t])}{"<em>primary</em>" if i == 0 else ""}</span></div>'
        for i, t in enumerate(c["tags"]))
    return f'<div class="sec" id="tags"><h3>5W1H tags</h3><div class="qs">{rows}</div></div>'


def facts_rows(by, c):
    rows = [("UK English", c["gb"] or "Not set yet"), ("Also called", ", ".join(c["alts"])), ("Also in UK", ", ".join(c["alts_gb"])),
            ("Applies under", ", ".join(c["std"])), ("Level", f'{len(path_of(by, c["code"]))}' + (f' · {c["below"]} concepts below' if c["below"] else "")),
            ("Added", c["created"]), ("Changed", c["modified"])]
    return rows


def kv(rows):
    body = "".join(f"<dt>{esc(k)}</dt><dd>{v if v.startswith('<') else esc(v)}</dd>" for k, v in rows if v)
    return f'<dl class="kv">{body}</dl>'


def concept_link(by, k, meta=None):
    m = meta if meta is not None else (f'{by[k]["below"]}' if by[k]["below"] else k)
    return f'<a class="row" href="{k}.html"><span>{esc(by[k]["label"])}</span><span class="n">{esc(m)}</span></a>'


def family_block(by, c):
    """Parent, siblings and children, in the vocabulary of the panel."""
    parts = []
    if c["parent"]:
        p = by[c["parent"]]
        parts.append(f'<div class="sec" id="broader"><h3>Broader</h3><div class="kids">{concept_link(by, p["code"])}</div></div>')
        sibs = [k for k in p["children"] if k != c["code"]]
        if sibs:
            parts.append(f'<div class="sec" id="siblings"><h3>Beside it ({len(sibs)})</h3><div class="kids">{"".join(concept_link(by, k) for k in sibs)}</div></div>')
    if c["children"]:
        parts.append(f'<div class="sec" id="narrower"><h3>Narrower ({len(c["children"])})</h3><div class="kids">{"".join(concept_link(by, k) for k in c["children"])}</div></div>')
    else:
        parts.append('<div class="sec" id="narrower"><h3>Narrower</h3><p class="empty-sec">None. This is a leaf.</p></div>')
    return "\n".join(parts)


def related_block(by, related, c):
    rl = related.get(c["code"], [])
    if not rl:
        return '<div class="sec" id="related"><h3>Related</h3><p class="empty-sec">No related concepts yet.</p></div>'
    rows = "".join(concept_link(by, k, by[path_of(by, k)[0]]["label"]) for k in rl)
    return f'<div class="sec" id="related"><h3>Related ({len(rl)})</h3><div class="kids">{rows}</div></div>'


def standards_block(maps, c):
    ms = maps.get(c["code"], [])
    if not ms:
        body = '<p class="empty-sec">No links yet.</p>'
    else:
        rows = []
        for s, r, t, tl in ms:
            label = f"{t} {tl}" if s == "wikidata" and tl else t
            tgt = f'<a href="{SRC_URL[s](t)}" target="_blank" rel="noopener">{esc(label)}</a>' if s in SRC_URL else f'<span class="plain">{esc(t)} (by name)</span>'
            rows.append(f'<div class="row"><span class="src">{SRC_NAME.get(s, s)}</span>{tgt}<span class="rel{"" if r == "exact" else " other"}">{REL.get(r, r)}</span></div>')
        body = f'<div class="maps">{"".join(rows)}</div>'
    return f'<div class="sec" id="standards"><h3>Same concept in other standards</h3>{body}<p class="note">Links are our own judgement of meaning, not official mappings. Codes and identifiers only.</p></div>'


def viewer(c, variant="figure"):
    """The 3D block. The page loads only a line drawing. The viewer and the model load when someone asks for them."""
    m = MODELS.get(c["code"])
    if not m:
        return ""
    w, h = {"figure": (360, 240), "hero": (560, 400), "side": (320, 220)}[variant]
    # The model rides in the page as a data URL, so the mock also works when opened from a file. The site would load the GLB.
    data = "data:model/gltf-binary;base64," + base64.b64encode((HERE / "shared" / pathlib.Path(m["file"]).name).read_bytes()).decode()
    return f"""<figure class="model {variant}" id="model" data-src="{data}" data-alt="{esc(m['alt'])}">
  <div class="stage3d">
    {beam_svg(w, h)}
    <button type="button" class="btn small open3d">Open in 3D</button>
  </div>
  <figcaption>
    <span class="cap">{esc(m['caption'])} <span class="muted">Drawing until you open it. Then {m['size']} of model and a viewer of about 290 KB load.</span></span>
    <span class="cred">{esc(m['maker'])} · <a href="{m['licence_url']}" rel="license">{m['licence']}</a> · <a href="{m['file']}" download>Download GLB</a></span>
  </figcaption>
</figure>"""


def examples_block(c, style="list", heading="Examples"):
    exs = EXAMPLES.get(c["code"], [])
    issue = "https://github.com/Aecoware/aecxonomy/issues/new?title=" + esc(f"Example for {c['label']} ({c['code']})")
    if not exs:
        return f'<div class="sec examples" id="examples"><h3>{heading}</h3><p class="empty-sec">No examples yet. <a href="{issue}">Suggest one</a>: a document, a product or a picture that shows what this is.</p></div>'
    if style == "list":
        rows = "".join(
            f'<div class="ex"><a href="{e["url"]}" target="_blank" rel="noopener">{esc(e["title"])}</a>'
            f'<span class="meta"><span class="kind">{esc(e["kind"])}</span> · {esc(e["source"])} · {esc(e["licence"])}</span>'
            f'<span class="why">{esc(e["note"])}</span></div>' for e in exs)
        body = f'<div class="exlist">{rows}</div>'
    elif style == "cards":
        rows = "".join(
            f'<a class="card" href="{e["url"]}" target="_blank" rel="noopener"><span class="kind">{esc(e["kind"])}</span><b>{esc(e["title"])}</b>'
            f'<span class="why">{esc(e["note"])}</span><span class="meta">{esc(e["source"])}<br>{esc(e["licence"])}</span></a>' for e in exs)
        body = f'<div class="cards">{rows}</div>'
    else:  # specimens: a shelf of stylised sheets, nothing copied from the real documents
        rows = "".join(
            f'<a class="spec" href="{e["url"]}" target="_blank" rel="noopener"><span class="sheet {SPECIMEN.get(e["kind"], "sheet")}" aria-hidden="true"><i></i><i></i><i></i></span>'
            f'<span class="kind">{esc(e["kind"])}</span><b>{esc(e["title"])}</b><span class="meta">{esc(e["source"])} · {esc(e["licence"])}</span><span class="why">{esc(e["note"])}</span></a>' for e in exs)
        body = f'<div class="shelf">{rows}</div>'
    return (f'<div class="sec examples" id="examples"><h3>{heading} ({len(exs)})</h3>{body}'
            f'<p class="note">Outside works that show the concept. The taxonomy links to them and does not copy them. Each says who made it and on what terms. <a href="{issue}">Suggest another</a>.</p></div>')


def data_block(c, maps, ttl):
    pfx = ["@prefix aeco: <https://w3id.org/aeco/> .", "@prefix skos: <http://www.w3.org/2004/02/skos/core#> .", "@prefix dct: <http://purl.org/dc/terms/> .",
           "@prefix xsd: <http://www.w3.org/2001/XMLSchema#> ."]
    used = {"ifc": "@prefix ifc: <https://identifier.buildingsmart.org/uri/buildingsmart/ifc/4.3/class/> .", "wd": "@prefix wd: <http://www.wikidata.org/entity/> .",
            "uc": "@prefix uc: <https://uniclass.thenbs.com/taxon/> .", "brick": "@prefix brick: <https://brickschema.org/schema/Brick#> .", "rec": "@prefix rec: <https://w3id.org/rec#> .", "bot": "@prefix bot: <https://w3id.org/bot#> ."}
    body = ttl[c["code"]]
    pfx += [v for k, v in used.items() if re.search(r"\b" + k + r":", body)]
    tabs = [("ttl", "Turtle", highlight_ttl("\n".join(pfx) + "\n\n" + body), "The concept as it sits in the repo, with its outside links and related links."),
            ("jsonld", "JSON-LD", highlight_json(jsonld(c, maps.get(c["code"], []))), "The same triples in JSON-LD, for web tools."),
            ("extra", "Model and examples", highlight_ttl(sidecar_ttl(c)), "Proposed: opt-in files beside the core tree, like the mappings. Not in the data yet.")]
    btns = "".join(f'<button type="button" role="tab" data-k="{k}" aria-selected="{"true" if i == 0 else "false"}">{l}</button>' for i, (k, l, _, _) in enumerate(tabs))
    pres = "".join(f'<pre class="code" data-k="{k}" tabindex="0"{"" if i == 0 else " hidden"}>{body}</pre>' for i, (k, _, body, _) in enumerate(tabs))
    notes = "".join(f'<div class="dnote" data-k="{k}"{"" if i == 0 else " hidden"}>{n}</div>' for i, (k, _, _, n) in enumerate(tabs))
    return f"""<div class="sec" id="data"><h3>Data</h3><div class="datasec"><div class="dtabs" role="tablist" aria-label="Machine-readable views">{btns}<button type="button" class="copy" data-copy-pre>Copy</button></div>{pres}{notes}</div>
<p class="note">Also as a file: <a href="{IRI}{c['code']}.ttl">Turtle</a> · <a href="{IRI}{c['code']}.jsonld">JSON-LD</a> · <a href="{LIVE}aeco.ttl">the whole taxonomy</a>.</p></div>"""


SCRIPT = """<script>
/* Tabs, copy buttons and the 3D viewer. A page with no model never loads the viewer. */
(() => {
  document.querySelectorAll('.datasec').forEach(box => {
    const show = k => { box.querySelectorAll('[data-k]').forEach(n => { if (n.matches('[role=tab]')) n.setAttribute('aria-selected', n.dataset.k === k); else n.hidden = n.dataset.k !== k; }); };
    box.querySelectorAll('[role=tab]').forEach(b => b.addEventListener('click', () => show(b.dataset.k)));
    box.querySelector('[data-copy-pre]').addEventListener('click', e => { const pre = box.querySelector('pre:not([hidden])'); navigator.clipboard.writeText(pre.textContent).then(() => { e.target.textContent = 'Copied'; setTimeout(() => e.target.textContent = 'Copy', 1400); }); });
  });
  document.querySelectorAll('[data-copy]').forEach(b => b.addEventListener('click', () => navigator.clipboard.writeText(b.dataset.copy).then(() => { const t = b.textContent; b.textContent = 'Copied'; setTimeout(() => b.textContent = t, 1400); })));
  const fig = document.getElementById('model');
  if (fig) fig.querySelector('.open3d').addEventListener('click', async e => {
    e.target.disabled = true; e.target.textContent = 'Loading the viewer…';
    try {
      await import('%s');
      const mv = document.createElement('model-viewer');
      mv.setAttribute('src', fig.dataset.src); mv.setAttribute('alt', fig.dataset.alt);
      mv.setAttribute('camera-controls', ''); mv.setAttribute('touch-action', 'pan-y'); mv.setAttribute('shadow-intensity', '0.6');
      mv.setAttribute('exposure', '0.9'); mv.setAttribute('camera-orbit', '-40deg 70deg auto'); mv.setAttribute('interaction-prompt', 'none');
      if (!matchMedia('(prefers-reduced-motion: reduce)').matches) mv.setAttribute('auto-rotate', '');
      const stage = fig.querySelector('.stage3d'); stage.replaceChildren(mv);
      const close = document.createElement('button'); close.type = 'button'; close.className = 'btn outline small close3d'; close.textContent = 'Back to the drawing';
      close.addEventListener('click', () => location.reload()); stage.appendChild(close);
    } catch (err) { e.target.disabled = false; e.target.textContent = 'The viewer did not load. Try again'; }
  });
})();
</script>
""" % MODEL_VIEWER


# ---- The four options ----
def page_a(by, maps, related, tagdefs, ttl, version, c):
    """One column in the panel's order. The 3D figure sits under the definition, examples before the data."""
    body = f"""<main class="wrap one">
  <div class="mode"><span class="chip ok">SHACL: conforms</span><span class="muted">Concept page</span></div>
  {crumbs(by, c)}
  {title_block(c)}
  {definition(c)}
  {viewer(c, "figure")}
  {tags_block(c, tagdefs)}
  <div class="sec" id="facts"><h3>Facts</h3>{kv(facts_rows(by, c))}</div>
  {family_block(by, c)}
  {standards_block(maps, c)}
  {related_block(by, related, c)}
  {examples_block(c, "list")}
  {data_block(c, maps, ttl)}
</main>"""
    return head(c["label"], "a") + topbar(c, "a") + body + footer(version) + SCRIPT + "</body></html>\n"


def page_b(by, maps, related, tagdefs, ttl, version, c):
    """A reference entry with a sticky sidebar of facts and a contents list."""
    exs = EXAMPLES.get(c["code"], [])
    toc = [("definition", "Definition")] + ([("model", "3D model")] if c["code"] in MODELS else []) + [("examples", f"Examples{' (' + str(len(exs)) + ')' if exs else ''}"),
           ("broader", "In the taxonomy"), ("standards", "Other standards"), ("related", "Related"), ("data", "Data")]
    toc_html = "".join(f'<li><a href="#{k}">{v}</a></li>' for k, v in toc)
    body = f"""<main class="wrap entry">
  <article>
    {crumbs(by, c)}
    {title_block(c)}
    <div id="definition">{definition(c)}</div>
    {viewer(c, "figure")}
    {examples_block(c, "cards")}
    <div class="family">{family_block(by, c)}</div>
    {standards_block(maps, c)}
    {related_block(by, related, c)}
    {data_block(c, maps, ttl)}
  </article>
  <aside class="rail">
    <div class="sec"><h3>On this page</h3><ul class="toc">{toc_html}</ul></div>
    {tags_block(c, tagdefs)}
    <div class="sec"><h3>Facts</h3>{kv([("Code", c["code"]), ("IRI", f'<span class="iri">{IRI}{c["code"]}</span>')] + facts_rows(by, c))}</div>
    <a class="btn mapbtn2" href="{LIVE}#{c['code']}">Open in the map</a>
  </aside>
</main>"""
    return head(c["label"], "b") + topbar(c, "b") + body + footer(version) + SCRIPT + "</body></html>\n"


def page_c(by, maps, related, tagdefs, ttl, version, c):
    """Picture first: a hero with the viewer, or a shelf of document specimens, or type alone."""
    exs = EXAMPLES.get(c["code"], [])
    has_model = c["code"] in MODELS
    if has_model:
        visual = viewer(c, "hero")
        kind = "with-model"
    elif exs:
        shelf = "".join(f'<a class="spec" href="{e["url"]}" target="_blank" rel="noopener"><span class="sheet {SPECIMEN.get(e["kind"], "sheet")}" aria-hidden="true"><i></i><i></i><i></i></span><b>{esc(e["title"])}</b><span class="meta">{esc(e["source"])}</span></a>' for e in exs[:4])
        visual = f'<div class="hero-shelf" aria-label="Example documents"><div class="shelf">{shelf}</div><p class="note">{len(exs)} example forms. <a href="#examples">All examples</a></p></div>'
        kind = "with-shelf"
    else:
        visual = ""
        kind = "type"
    body = f"""<section class="hero {kind}">
  <div class="wrap">
    <div class="words">
      <p class="eyebrow">{" › ".join(esc(by[k]["label"]) for k in path_of(by, c["code"])[:-1])}</p>
      {title_block(c)}
      {definition(c)}
      <div class="chips">{"".join(f'<span class="chip"><i style="background:var(--q-{t.lower()})"></i>{t}</span>' for t in c["tags"])}<span class="chip">{", ".join(esc(s) for s in c["std"])}</span>{'<span class="chip ok">3D model</span>' if has_model else ''}{f'<span class="chip">{len(exs)} examples</span>' if exs else '<span class="chip preview">No examples yet</span>'}</div>
    </div>
    {visual}
  </div>
</section>
<main class="wrap bands">
  <section class="band" id="taxonomy"><h2>In the taxonomy</h2><div class="three">{family_block(by, c)}{related_block(by, related, c)}</div></section>
  <section class="band"><h2>In other standards</h2>{standards_block(maps, c)}</section>
  <section class="band">{examples_block(c, "specimens", "Examples")}</section>
  <section class="band"><h2>About the entry</h2><div class="two">{tags_block(c, tagdefs)}<div class="sec"><h3>Facts</h3>{kv(facts_rows(by, c))}</div></div></section>
  <section class="band">{data_block(c, maps, ttl)}</section>
</main>"""
    return head(c["label"], "c") + topbar(c, "c") + body + footer(version) + SCRIPT + "</body></html>\n"


def page_d(by, maps, related, tagdefs, ttl, version, c):
    """Where it sits: a static map strip of the path, then taxonomy left and world right."""
    tint = f"var(--q-{c['tags'][0].lower()})"
    body = f"""<main class="wrap sits">
  <section class="mapsec" aria-labelledby="where">
    <div class="bar"><span class="eyebrow" id="where">Where it sits</span>{crumbs(by, c, "span")}<a class="linkish" href="{LIVE}#{c['code']}">Open the map here</a></div>
    <div class="stripwrap">{map_strip(by, c, tint)}</div>
    <p class="note">Each column is one level. The filled cells are the path to this concept; a cell's height is how many concepts it holds.</p>
  </section>
  <div class="cols">
    <div class="text">
      {title_block(c)}
      {definition(c)}
      {tags_block(c, tagdefs)}
      <div class="sec" id="facts"><h3>Facts</h3>{kv(facts_rows(by, c))}</div>
    </div>
    <div class="world">
      <div class="sec" id="world"><h3>In the world</h3>{viewer(c, "side") or '<p class="empty-sec">No 3D model: this is not a physical thing.</p>'}</div>
      {examples_block(c, "list")}
    </div>
  </div>
  <div class="three">
    {family_block(by, c)}
    {related_block(by, related, c)}
  </div>
  {standards_block(maps, c)}
  {data_block(c, maps, ttl)}
</main>"""
    return head(c["label"], "d") + topbar(c, "d") + body + footer(version) + SCRIPT + "</body></html>\n"


PAGES = {"a": page_a, "b": page_b, "c": page_c, "d": page_d}


def main():
    by, maps, related, tagdefs, ttl, version = load()
    for opt, fn in PAGES.items():
        d = HERE / opt
        d.mkdir(exist_ok=True)
        for code in CONCEPTS:
            (d / f"{code}.html").write_text(fn(by, maps, related, tagdefs, ttl, version, by[code]))
    print("wrote", len(PAGES) * len(CONCEPTS), "pages for", ", ".join(by[k]["label"] for k in CONCEPTS))


if __name__ == "__main__":
    main()
