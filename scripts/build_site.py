#!/usr/bin/env python3
"""Build the explorer and the merged data files of the Aecoware Open Taxonomy.

  python3 scripts/build_site.py

Reads src/, scripts/shapes.ttl, site/template.html and site/concept-template.html. Writes to site/:

  index.html            the explorer page. It loads its data from the next two files.
  explorer-data.json    the concepts, mappings, related concepts and findings the explorer shows
  explorer-turtle.json  each concept's Turtle and the SHACL shapes, for the side panel's Data tabs
  search.json           what the search field of the explorer and of the concept pages looks through
  c/<code>.html         one page for each concept (docs/adr/0003-concept-page.md)
  c/<code>.ttl, .jsonld the same concept as Turtle and as JSON-LD, for tools and agents
  sitemap.xml           the explorer and every concept page
  models/               the 3D models and their posters, copied from src/models/
  aeco.ttl              the core taxonomy in one Turtle file: the scheme, the concepts,
                        the 5W1H tags, the standard sets, the related links and the main parts
  aeco.jsonld           the same core taxonomy in JSON-LD
  aeco-mappings.ttl     every link to an outside standard, in one Turtle file
  aeco-examples.ttl     the 3D models and the examples, from the opt-in files src/models.ttl and src/examples/

Needs Python 3.9+, rdflib and pyshacl.
"""
import csv
import datetime as dt
import hashlib
import json
import pathlib
import re
import shutil
import struct
import sys

from rdflib import Graph, Literal, Namespace, URIRef
from rdflib.namespace import DCTERMS, OWL, RDF, RDFS, SKOS, XSD

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import concept_page  # noqa: E402
import taxo  # noqa: E402

ROOT = taxo.ROOT
SRC = taxo.SRC
SITE = ROOT / "site"
CORE = ["aeco-base.ttl", "tags.ttl", "standard-sets.ttl", "related.ttl", "parts.ttl"]
LICENSE_IRI = "https://creativecommons.org/licenses/by/4.0/"
OUT_PREFIX = {"ifc": "ifc", "wikidata": "wd", "uniclass": "uc", "brick": "brick", "rec": "rec", "bot": "bot", "aat": "aat"}
BY_NAME = [("iso", "mappings-iso-12006-2.tsv", "iso_12006_2_class"), ("riba", "mappings-riba-plan-of-work.tsv", "riba_stage")]
SH = Namespace("http://www.w3.org/ns/shacl#")
SCHEMA = Namespace("https://schema.org/")
RULE = {  # rule findings from taxo.check: (path, component) for the explorer's validation report
    "en-GB": ("skos:prefLabel", "EnGbLabel"),
    "Length": ("skos:definition", "SentenceLength"),
    "Children": ("skos:narrower", "ChildCount"),
    "Part": ("aeco:hasPart", "KindsAndParts"),
    "Label": ("skos:prefLabel", "UniqueLabel"),
    "Shared label": ("skos:altLabel", "SharedLabel"),
    "Ambiguous label": ("skos:hiddenLabel", "AmbiguousLabel"),
    "Related": ("skos:related", "RelatedLink"),
    "Mapping": ("skos:mappingRelation", "MappingRule"),
    "Deprecated": ("dct:isReplacedBy", "Deprecated"),
}


def citation(key, default=""):
    for line in (ROOT / "CITATION.cff").read_text(encoding="utf-8").splitlines():
        m = re.match(rf'{key}:\s*"?([^"]*)"?\s*$', line)
        if m:
            return m.group(1).strip()
    return default


def bind(g):
    for prefix, ns in (("aeco", taxo.NS), ("skos", SKOS), ("dct", DCTERMS), ("owl", OWL), ("rdfs", RDFS), ("xsd", XSD), ("iso-thes", taxo.ISO_THES)):
        g.bind(prefix, ns, override=True, replace=True)
    for src, (_, _, ns) in taxo.MAP_SOURCES.items():
        g.bind(OUT_PREFIX.get(src, src), ns, override=True, replace=True)
    return g


def core_graph():
    g = Graph()
    for name in CORE:
        g.parse(SRC / name, format="turtle")
    for p in sorted((SRC / "branches").glob("*.ttl")):
        g.parse(p, format="turtle")
    return bind(g)


def write_exports(version):
    g = core_graph()
    base = URIRef(taxo.NS + "base")
    g.add((base, OWL.versionInfo, Literal(version)))
    g.add((base, DCTERMS.license, URIRef(LICENSE_IRI)))
    g.serialize(destination=str(SITE / "aeco.ttl"), format="turtle")
    context = {"aeco": taxo.NS, "skos": str(SKOS), "dct": str(DCTERMS), "owl": str(OWL), "rdfs": str(RDFS), "xsd": str(XSD), "iso-thes": str(taxo.ISO_THES)}
    g.serialize(destination=str(SITE / "aeco.jsonld"), format="json-ld", context=context, indent=1)
    m = Graph()
    for p in sorted(SRC.glob("mappings-*.ttl")):
        m.parse(p, format="turtle")
    bind(m).serialize(destination=str(SITE / "aeco-mappings.ttl"), format="turtle")
    return len(g), len(m)


def read_mappings():
    out = {}
    for src in taxo.MAP_SOURCES:
        for r in taxo.read_mappings(src):
            label = r.get("target_label", "") if src == "wikidata" else ""  # Wikidata labels are CC0; no other titles ship
            out.setdefault(r["code"], []).append([src, r["relation"], r["target"], label])
    for src, name, col in BY_NAME:
        path = SRC / name
        if not path.exists():
            continue
        with open(path, newline="", encoding="utf-8") as fh:
            for r in csv.DictReader((l for l in fh if not l.startswith("#")), delimiter="\t"):
                rel = {"broader": "broad", "narrower": "narrow"}.get(r["relation"], r["relation"])
                out.setdefault(r["code"], []).append([src, rel, r[col], ""])
    return out


def concept_ttl(c, maps, related, parts=()):
    lines = []
    for src, rel, target, _ in maps.get(c["code"], []):
        if src not in taxo.MAP_SOURCES:
            continue
        local = target if re.fullmatch(r"[A-Za-z_][\w-]*", target) else None
        obj = f"{OUT_PREFIX[src]}:{local}" if local else f"<{taxo.MAP_SOURCES[src][2]}{target}>"
        lines.append(f"aeco:{c['code']} {taxo.MAP_REL[rel]} {obj} .")
    for p in parts:
        if p["whole"] == c["code"]:
            lines.append(f"aeco:{c['code']} aeco:{taxo.NEEDS[p['need']][0]} aeco:{p['part']} .")
    for other in related.get(c["code"], []):
        lines.append(f"aeco:{c['code']} skos:related aeco:{other} .")
    return taxo.block(c) + ("\n\n" + "\n".join(lines) if lines else "")


def read_parts(path, glb, code, cs):
    """The description of a model made of parts (docs/adr/0004-model-parts.md), and what is wrong with it."""
    if not path.exists():
        return None, [f"src/models/{path.name} does not exist."]
    doc, wrong = json.loads(path.read_text(encoding="utf-8")), []
    if doc.get("concept") != code:
        wrong.append(f"{path.name} is about {doc.get('concept')}, not {code}.")
    ids = [p["id"] for p in doc["parts"]]
    for p in doc["parts"]:
        if not (p.get("label") and p.get("note") and len(p.get("move", [])) == 3):
            wrong.append(f"the part {p['id']} needs a label, a note and a move.")
        if p.get("concept") and (p["concept"] not in cs or cs[p["concept"]]["deprecated"]):
            wrong.append(f"the part {p['id']} names {p['concept']}, which is not a concept in use.")
    if glb.exists():
        data = glb.read_bytes()
        nodes = [n.get("name") for n in json.loads(data[20:20 + struct.unpack("<I", data[12:16])[0]])["nodes"]]
        if sorted(nodes) != sorted(ids):
            wrong.append(f"the nodes of {glb.name} are {sorted(nodes)} but {path.name} describes {sorted(ids)}.")
    return doc, wrong


def read_extras(cs):
    """The 3D models and the examples from the opt-in files, checked, and their graph for the export.

    Returns models by code, examples by code, each concept's part of the graph as Turtle for the page's Data tab, the
    problems that stop the build, and the whole graph.
    """
    g = Graph()
    for path in [SRC / "models.ttl"] + sorted((SRC / "examples").glob("*.ttl")):
        if path.exists():
            g.parse(path, format="turtle")
    bind(g).bind("schema", SCHEMA, override=True, replace=True)
    problems, models, examples, nodes = [], {}, {}, {}

    def text(node, pred):
        v = g.value(node, pred)
        return str(v) if v is not None else ""

    def code_of(node, iri):
        code = text(node, SCHEMA.about).replace(taxo.NS, "")
        if code not in cs:
            problems.append(f"{iri}: schema:about names {code or 'nothing'}, which is not a concept.")
        elif cs[code]["deprecated"]:
            problems.append(f"{iri}: {code} is deprecated. Move the entry to its replacement.")
        return code

    for m in sorted(g.subjects(RDF.type, SCHEMA["3DModel"])):
        iri = str(m).replace(taxo.NS, "aeco:")
        code = code_of(m, iri)
        url, poster = text(m, SCHEMA.contentUrl), text(m, SCHEMA.thumbnailUrl)
        name, poster_name = url.rsplit("/", 1)[-1], poster.rsplit("/", 1)[-1]
        for n in (name, poster_name):
            if n and not (SRC / "models" / n).exists():
                problems.append(f"{iri}: src/models/{n} does not exist.")
        if not text(m, SCHEMA.caption) or not text(m, DCTERMS.license) or not text(m, DCTERMS.creator):
            problems.append(f"{iri}: a model needs schema:caption, dct:creator and dct:license.")
        if (URIRef(taxo.NS + code), SCHEMA.subjectOf, m) not in g:
            problems.append(f"{iri}: the concept must point back with schema:subjectOf.")
        if code in models:
            problems.append(f"{iri}: {code} already has a model. One model per concept.")
        parts_name, parts = text(m, SCHEMA.associatedMedia).rsplit("/", 1)[-1], None
        if not parts_name:
            problems.append(f"{iri}: a model needs schema:associatedMedia, the description of its parts.")
        else:
            parts, wrong = read_parts(SRC / "models" / parts_name, SRC / "models" / name, code, cs)
            problems += [f"{iri}: {w}" for w in wrong]
        if not problems:
            models[code] = {"iri": str(m), "file": name, "poster": poster_name, "caption": text(m, SCHEMA.caption), "description": text(m, SCHEMA.description),
                            "creator": text(m, DCTERMS.creator), "licence": text(m, DCTERMS.license), "size": (SRC / "models" / name).stat().st_size,
                            "parts": parts, "parts_file": parts_name}
            nodes.setdefault(code, []).append(m)
    for s_, e in sorted(g.subject_objects(SKOS.example)):
        iri = str(e).replace(taxo.NS, "aeco:")
        code = code_of(e, iri)
        if str(s_) != taxo.NS + code:
            problems.append(f"{iri}: skos:example comes from {str(s_).replace(taxo.NS, 'aeco:')} but schema:about names {code}.")
        terms = text(e, DCTERMS.license) or text(e, DCTERMS.rights)
        if not (text(e, SCHEMA.name) and text(e, SCHEMA.url) and text(e, DCTERMS.publisher) and terms):
            problems.append(f"{iri}: an example needs schema:name, schema:url, dct:publisher and dct:license or dct:rights.")
        if not problems:
            examples.setdefault(code, []).append({"iri": str(e), "name": text(e, SCHEMA.name), "type": text(e, DCTERMS.type), "publisher": text(e, DCTERMS.publisher),
                                                  "url": text(e, SCHEMA.url), "description": text(e, SCHEMA.description),
                                                  "terms": "Public domain (US federal work)" if "usa.gov/government-copyright" in terms else text(e, DCTERMS.rights) or concept_page.licence_name(terms)})
            nodes.setdefault(code, []).append(e)
    for code, exs in examples.items():
        if len(exs) > concept_page.MAX_EXAMPLES:
            problems.append(f"{code} has {len(exs)} examples. The most is {concept_page.MAX_EXAMPLES}: keep the ones that show the concept best.")
    extras_ttl = {}
    for code, ns in nodes.items():
        sub = Graph()
        for prefix, ns_ in g.namespaces():
            sub.bind(prefix, ns_)
        for subj in [URIRef(taxo.NS + code)] + ns:
            for t in g.triples((subj, None, None)):
                sub.add(t)
        extras_ttl[code] = sub.serialize(format="turtle").strip() + "\n"
    return models, examples, extras_ttl, problems, g


def findings():
    from pyshacl import validate
    g = bind(taxo.graph())
    shapes = Graph().parse(ROOT / "scripts" / "shapes.ttl", format="turtle")
    _, rg, _ = validate(g, shacl_graph=shapes, inference="none", advanced=True, allow_warnings=True)
    out = {}
    for r in rg.subjects(RDF.type, SH.ValidationResult):
        node = str(rg.value(r, SH.focusNode)).replace(taxo.NS, "")
        sev = str(rg.value(r, SH.resultSeverity)).rsplit("#", 1)[-1]
        path = rg.value(r, SH.resultPath)
        comp = str(rg.value(r, SH.sourceConstraintComponent) or "").rsplit("#", 1)[-1]
        out.setdefault(node, []).append(["shacl", sev, str(rg.value(r, SH.resultMessage) or ""),
                                         g.namespace_manager.normalizeUri(path) if isinstance(path, URIRef) else "", comp])
    for sev, node, kind, msg in taxo.check(verbose=False, all_findings=True):
        if kind == "Shape":
            continue
        path, comp = RULE.get(kind, ("", kind.replace(" ", "")))
        for code in sorted(set(re.findall(r"aeco-\d{5}", node))):
            out.setdefault(code, []).append(["rule", "Violation" if sev == "BLOCK" else "Warning", msg, path, comp])
    return out


def explorer_file_contents(version, repo):
    """What goes in the explorer's two data files: what the page shows, and the Turtle its Data tabs show.

    The Turtle is about two thirds of the bytes, so the page loads it only when a Data tab needs it.
    """
    cs = {k: c for k, c in taxo.load().items() if not c["deprecated"]}
    maps = read_mappings()
    pairs = [[r["code_a"], r["code_b"]] for r in taxo.read_related()]
    related, parts = {}, taxo.read_parts()
    for a, b in pairs:
        related.setdefault(a, []).append(b)
        related.setdefault(b, []).append(a)
    tags = Graph().parse(SRC / "tags.ttl", format="turtle")
    tag_defs = {t: str(tags.value(URIRef(taxo.NS + taxo.tag_iri(t)), SKOS.definition) or "") for t in taxo.TAGS}
    rows = []
    for code in sorted(cs):
        c = cs[code]
        rows.append([code, c["parent"], c["label_en_us"], c["label_en_gb"], c["definition"], "|".join(c["alt_en_us"]),
                     "|".join(c["alt_en_gb"]), "|".join(c["hidden"]), "|".join(c["tags"]), c["scope_note"], "|".join(c["std"]),
                     c["created"], c["modified"]])
    data = {
        "version": version,
        "built": dt.date.today().isoformat(),
        "repo": repo,
        "c": rows,
        "m": {k: v for k, v in maps.items() if k in cs},
        "r": pairs,
        "k": {k: c["link"] for k, c in cs.items() if c["link"]},
        "p": [[p["whole"], p["need"], p["part"]] for p in parts if p["whole"] in cs and p["part"] in cs],
        "needs": {need: words for need, (_, words) in taxo.NEEDS.items()},
        "v": findings(),
        "tags": tag_defs,
    }
    turtle = {
        "ttl": {code: concept_ttl(cs[code], maps, related, parts) for code in cs},
        "shapes": (ROOT / "scripts" / "shapes.ttl").read_text(encoding="utf-8"),
    }
    return data, turtle, {"cs": cs, "maps": maps, "related": related, "tag_defs": tag_defs}


def stamped(name):
    """The address of a style or script in site/ with a hash of its content, so browsers never reuse a stale copy."""
    return f"{name}?v={hashlib.sha256((SITE / name).read_bytes()).hexdigest()[:12]}"


def stamp(page):
    """The page with that hash in the address of each of its own styles and scripts."""
    return re.sub(r'(href|src|data-search)="(\.\./)?([\w-]+\.(?:css|js))"', lambda m: f'{m[1]}="{m[2] or ""}{stamped(m[3])}"', page)


def search_rows(rows):
    """What site/search.js reads: for each concept its code, name, parent, other names, plain words, site words and definition."""
    return [[code, us, parent, "|".join(x for x in (gb if gb != us else "", alts, alts_gb) if x), hidden, "", text]
            for code, parent, us, gb, text, alts, alts_gb, hidden, *_ in rows]


def branch_list(cs):
    """The branches as links, for a browser without scripts and for when the map does not load."""
    def top(code):
        while cs[code]["parent"]:
            code = cs[code]["parent"]
        return code
    below = {}
    for code in cs:
        below[top(code)] = below.get(top(code), 0) + 1
    rows = "".join(f'<li><a href="c/{t}.html"><span>{concept_page.esc(cs[t]["label_en_us"])}</span><small>{n - 1:,} concepts</small></a></li>' for t, n in sorted(below.items()))
    return f'<ul class="links">{rows}</ul>'


def write_concept_pages(ctx, turtle, version, extras, search):
    """One page for each concept, the sitemap and the model files. Returns the number of pages."""
    models, examples, extras_ttl, _, _ = extras
    pages = concept_page.Pages(taxo.load(), ctx["maps"], ctx["related"], ctx["tag_defs"], turtle["ttl"], taxo.MAP_SOURCES, version,
                               (SITE / "concept-template.html").read_text(encoding="utf-8"), search, models, examples, extras_ttl,
                               stamped("model-parts.js"),
                               taxo.read_parts(), taxo.NEEDS, taxo.LINKS)
    folder = SITE / concept_page.PAGES
    folder.mkdir(exist_ok=True)
    for old in list(folder.glob("*.html")) + list(folder.glob("*.ttl")) + list(folder.glob("*.jsonld")):
        if old.stem not in pages.cs:
            old.unlink()
    for code in pages.cs:
        (folder / f"{code}.html").write_text(stamp(pages.render(code)), encoding="utf-8")
        (folder / f"{code}.ttl").write_text(pages.turtle_file(pages.cs[code]), encoding="utf-8")
        (folder / f"{code}.jsonld").write_text(pages.skos_jsonld(pages.cs[code]) + "\n", encoding="utf-8")
    (SITE / "sitemap.xml").write_text(pages.sitemap(dt.date.today().isoformat()), encoding="utf-8")
    (SITE / "models").mkdir(exist_ok=True)
    for m in models.values():
        for name in (m["file"], m["poster"], m["parts_file"]):
            if name:
                shutil.copyfile(SRC / "models" / name, SITE / "models" / name)
    return len(pages.cs)


def write_hashed_json(name, obj):
    """Write obj to site/name, and return its address with a hash of the content, so browsers never reuse a stale copy."""
    body = json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    (SITE / name).write_bytes(body)
    return f"{name}?v={hashlib.sha256(body).hexdigest()[:12]}"


def main():
    blocking = taxo.check(verbose=False)
    if blocking:
        print(f"{len(blocking)} blocking findings. Run scripts/taxo.py check and fix them first.")
        return 1
    SITE.mkdir(exist_ok=True)
    version = citation("version", "0.0.0")
    repo = citation("repository-code", "")
    core, links = write_exports(version)
    data, turtle, ctx = explorer_file_contents(version, repo)
    extras = read_extras(taxo.load())
    if extras[3]:
        print("\n".join(["The models or examples in src/ have problems:"] + extras[3]))
        return 1
    template = (SITE / "template.html").read_text(encoding="utf-8")
    for marker in ("__VERSION__", "__COUNT__", "__BRANCHES__", "/*FILES*/null"):
        if marker not in template:
            print(f"site/template.html must hold the marker {marker}.")
            return 1
    files = {"data": write_hashed_json("explorer-data.json", data), "turtle": write_hashed_json("explorer-turtle.json", turtle),
             "search": write_hashed_json("search.json", {"concepts": search_rows(data["c"]), "kinds": [], "figures": []})}
    page = template
    for marker, value in (("/*FILES*/null", json.dumps(files)), ("__VERSION__", version), ("__COUNT__", f"{len(data['c']):,}"), ("__BRANCHES__", branch_list(ctx["cs"]))):
        page = page.replace(marker, value)
    (SITE / "index.html").write_text(stamp(page), encoding="utf-8")
    extras[4].serialize(destination=str(SITE / "aeco-examples.ttl"), format="turtle")
    pages = write_concept_pages(ctx, turtle, version, extras, files["search"])
    print(f"site/index.html: {len(data['c'])} concepts, version {version}. site/c/: {pages} concept pages, "
          f"{len(extras[0])} with a 3D model and {len(extras[1])} with examples.")
    print(f"site/aeco.ttl and site/aeco.jsonld: {core} triples. site/aeco-mappings.ttl: {links} triples.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
