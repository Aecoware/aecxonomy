"""The concept pages: one static HTML page for each concept, written by build_site.py from site/concept-template.html.

The layout is the one docs/adr/0003-concept-page.md records: a reference entry with the article on the left, in the
order the name, what it is made of, where it belongs, and a column of facts on the right. The look is the one of
docs/adr/0007-application-look.md. A physical concept can show a 3D model and any
concept can list examples; both come from the opt-in files src/models.ttl and src/examples/.
"""
import html
import json
import re

IRI = "https://w3id.org/aeco/"
LIVE = "https://aecoware.github.io/aecxonomy/"
PAGES = "c"  # the folder under site/ that holds the pages
MAX_EXAMPLES = 5
SRC_NAME = {"ifc": "IFC 4.3", "bot": "BOT", "brick": "Brick", "rec": "RealEstateCore", "uniclass": "Uniclass 2015", "wikidata": "Wikidata",
            "aat": "Getty AAT", "iso": "ISO 12006-2", "riba": "RIBA Plan of Work"}
SRC_ORDER = list(SRC_NAME)
REL = {"exact": "Same meaning", "close": "Nearly the same", "broad": "Wider meaning", "narrow": "Narrower meaning"}
LONG = 12  # a group with more entries than this is cut short, with a Show all button
PREFIXES = {"aeco": IRI, "skos": "http://www.w3.org/2004/02/skos/core#", "dct": "http://purl.org/dc/terms/", "xsd": "http://www.w3.org/2001/XMLSchema#",
            "schema": "https://schema.org/", "iso-thes": "http://purl.org/iso25964/skos-thes#"}
PARENT_TITLE = {"kind": "Kind of", "part": "Part of", "": "Parent"}


def esc(s):
    return html.escape(str(s), quote=True)


def highlight_ttl(text):
    out = []
    for line in text.split("\n"):
        if line.lstrip().startswith("#"):
            out.append('<span class="c">' + esc(line) + "</span>")
            continue
        s = esc(line)
        s = re.sub(r'(&quot;(?:[^&]|&(?!quot;))*?&quot;(?:@[A-Za-z-]+|\^\^\w+:\w+)?)', r'<span class="s">\1</span>', s)
        s = re.sub(r'(?<![\w"])((?:iso-thes|skos|dct|aeco|schema|owl|rdfs|xsd|ifc|wd|uc|brick|rec|bot|aat):[\w-]*|@prefix|\ba\b(?= ))', r'<span class="k">\1</span>', s)
        out.append(s)
    return "\n".join(out)


def highlight_json(text):
    def rep(m):
        return ('<span class="k">' + m.group(1) + "</span>" + m.group(2)) if m.group(2) else '<span class="s">' + m.group(1) + "</span>"
    return re.sub(r'(&quot;(?:[^&]|&(?!quot;))*?&quot;)(\s*:)?', rep, esc(text))


class Pages:
    """Everything the pages share. render(code) gives one page; sitemap() lists them."""

    def __init__(self, concepts, maps, related, tag_defs, turtle, map_sources, version, template, search_href, models=None, examples=None, extras_ttl=None, viewer_href="", parts=None, needs=None, links=None):
        self.cs = concepts  # taxo.load(): every concept, deprecated ones too, since a code never goes away
        self.maps, self.related, self.tag_defs, self.turtle = maps, related, tag_defs, turtle
        self.map_ns = {src: ns for src, (_, _, ns) in map_sources.items()}
        self.map_prefix = {"ifc": "ifc", "wikidata": "wd", "uniclass": "uc", "brick": "brick", "rec": "rec", "bot": "bot", "aat": "aat"}
        self.version, self.template, self.search_href, self.viewer_href = version, template, search_href, viewer_href
        self.models, self.examples, self.extras_ttl = models or {}, examples or {}, extras_ttl or {}
        self.needs, self.links = needs or {}, links or {}  # taxo.NEEDS and taxo.LINKS
        self.parts, self.wholes = {}, {}
        for p in parts or []:
            if not (concepts[p["whole"]]["deprecated"] or concepts[p["part"]]["deprecated"]):
                self.parts.setdefault(p["whole"], []).append((p["need"], p["part"]))
                self.wholes.setdefault(p["part"], []).append(p["whole"])
        self.children = {}
        for code, c in sorted(concepts.items()):
            if not c["deprecated"]:
                self.children.setdefault(c["parent"], []).append(code)
        self._below = {}

    # ---- the tree around a concept ----
    def below(self, code):
        if code not in self._below:
            self._below[code] = sum(1 + self.below(k) for k in self.children.get(code, []))
        return self._below[code]

    def path(self, code):
        out = []
        while code:
            out.append(code)
            code = self.cs[code]["parent"]
        return out[::-1]

    def label(self, code):
        return self.cs[code]["label_en_us"]

    def url(self, src, target):
        return self.map_ns[src] + target if src in self.map_ns else ""

    # ---- pieces ----
    def head(self, c):
        crumbs = ['<a href="../">All branches</a>'] + [f'<a href="{k}.html">{esc(self.label(k))}</a>' for k in self.path(c["code"])[:-1]]
        s = ('<div class="head" id="definition"><nav class="path" aria-label="Path">' + ' <span class="sep" aria-hidden="true">›</span> '.join(crumbs) + "</nav>\n"
             f'<h1>{esc(c["label_en_us"])}</h1>\n{self.deprecated_note(c)}'
             f'<div class="idline"><span class="iri">{IRI}{c["code"]}</span><button type="button" class="btn outline small copy" data-copy="{IRI}{c["code"]}">Copy link</button></div>\n'
             f'<p class="def">{esc(c["definition"])}</p>')
        if c["scope_note"]:
            s += f'<p class="use">{esc(c["scope_note"])}.</p>'
        for title, names in (("Also called", c["alt_en_us"]), ("Also in the UK", c["alt_en_gb"])):
            if names:
                s += f'<p class="names"><b>{title}:</b> {esc(", ".join(names))}</p>'
        return s + "</div>"

    def deprecated_note(self, c):
        if not c["deprecated"]:
            return ""
        r = c["replaced_by"]
        link = f' Replaced by <a href="{r}.html">{esc(self.label(r))}</a>.' if r in self.cs else ""
        return f'<p class="names"><span class="pill status">Deprecated</span> This concept is no longer in use. Its code stays, so old links keep working.{link}</p>\n'

    def tags_block(self, c):
        rows = "".join(f'<div class="q"><b><i style="background:var(--q-{t.lower()})"></i>{t}</b><span>{esc(self.tag_defs.get(t, ""))}{"<em>primary</em>" if i == 0 else ""}</span></div>'
                       for i, t in enumerate(c["tags"]))
        return f'<div class="tags" id="tags"><h2>5W1H tags</h2><div class="qs">{rows}</div></div>'

    def facts(self, c):
        n = self.below(c["code"])
        rows = [("Code", c["code"]), ("UK English", c["label_en_gb"] or "Not set yet"), ("Also found by", ", ".join(c["hidden"])),
                ("Applies under", ", ".join(c["std"])), ("Level", f'{len(self.path(c["code"]))}' + (f" · {n} concepts below" if n else "")),
                ("Added", c["created"]), ("Changed", c["modified"])]
        return '<dl id="facts">' + "".join(f"<dt>{esc(k)}</dt><dd>{esc(v)}</dd>" for k, v in rows if v) + "</dl>"

    def group(self, id_, title, codes):
        """A named list of concepts in a column."""
        long = len(codes) > LONG
        rows = "".join(f'<li><a href="{k}.html">{esc(self.label(k))}</a></li>' for k in codes)
        more = '<button type="button" class="btn outline small showall">Show all</button>' if long else ""
        return f'<div id="{id_}"><h3>{title}</h3><ul class="kids{" long" if long else ""}">{rows}</ul>{more}</div>'

    def section(self, id_, title, body):
        return f'<section class="sec" id="{id_}"><h2>{title}</h2>{body}</section>'

    def kinds_section(self, c):
        """The kinds of this concept, each with what it is, so that a reader can pick one."""
        kinds = [k for k in self.children.get(c["code"], []) if self.cs[k]["link"] == "kind"]
        if not kinds:
            return ""
        cards = "".join(f'<a class="card" href="{k}.html"><b>{esc(self.label(k))}</b><span class="why">{esc(self.cs[k]["definition"])}</span></a>' for k in kinds)
        return self.section("kinds", f"Kinds ({len(kinds)})", f'<div class="cards">{cards}</div>')

    def parts_section(self, c):
        """The main parts, in one column for each way a part can be needed."""
        ps = self.parts.get(c["code"], [])
        if not ps:
            return ""
        cols = ""
        for need, (_, words) in self.needs.items():
            codes = sorted((p for n, p in ps if n == need), key=self.label)
            if codes:
                cols += self.group(f"parts-{need}", f"{words} ({len(codes)})", codes)
        return self.section("parts", f"Parts ({len(ps)})", f'<div class="cols">{cols}</div>')

    def family_section(self, c):
        """Where the concept belongs. A marked link says kind of or part of; an unmarked one only says parent and children."""
        code, parent, out = c["code"], c["parent"], []
        others = sorted((w for w in self.wholes.get(code, []) if w != parent), key=self.label)
        up = self.group("broader", PARENT_TITLE[c["link"]], [parent]) if parent else ""
        if others:
            up += self.group("wholes", f"Also part of ({len(others)})" if c["link"] == "part" else f"Part of ({len(others)})", others)
        if up:
            out.append(f'<div class="stack">{up}</div>')
        plain = [k for k in self.children.get(code, []) if not self.cs[k]["link"]]
        if plain:
            out.append(self.group("narrower", f"Children ({len(plain)})", plain))
        sibs = [k for k in self.children.get(parent, []) if k != code and self.cs[k]["link"] == c["link"]]
        if sibs:
            title = {"kind": "Other kinds", "part": "Other parts beside it", "": "Beside it"}[c["link"]] if parent else "Other branches"
            out.append(self.group("siblings", f"{title} ({len(sibs)})", sibs))
        rl = sorted((k for k in self.related.get(code, []) if k in self.cs and not self.cs[k]["deprecated"]), key=self.label)
        rows = "".join(f'<li><a href="{k}.html"><span>{esc(self.label(k))}</span><small>{esc(self.label(self.path(k)[0]))}</small></a></li>' for k in rl)
        related = f'<div id="related"><h3>Related ({len(rl)})</h3><ul class="links">{rows}</ul></div>' if rl else ""
        return self.section("taxonomy", "Where it belongs", f'<div class="cols">{"".join(out)}</div>{related}')

    def standards_block(self, c):
        ms = sorted(self.maps.get(c["code"], []), key=lambda m: (SRC_ORDER.index(m[0]) if m[0] in SRC_ORDER else 99, m[2]))
        if not ms:
            return ""
        rows = []
        for s, r, t, tl in ms:
            label = f"{t} {tl}" if s == "wikidata" and tl else t
            tgt = (f'<a href="{esc(self.url(s, t))}" target="_blank" rel="noopener">{esc(label)}</a>' if self.url(s, t)
                   else f'<span>{esc(t)} (by name)</span>')
            rows.append(f'<div class="row"><span class="src">{esc(SRC_NAME.get(s, s))}</span>{tgt}<span class="muted small">{REL.get(r, r)}</span></div>')
        return self.section("standards", "In other standards", f'<div class="maps">{"".join(rows)}</div>'
                            '<p class="muted small">Links are our own judgement of meaning, not official mappings. Codes and identifiers only.</p>')

    def viewer(self, c):
        m = self.models.get(c["code"])
        if not m:
            return ""
        size = f"{max(1, round(m['size'] / 1024))} KB"
        still = f'<img src="../models/{esc(m["poster"])}" alt="{esc(m["caption"])}" width="600" height="400">' if m["poster"] else f"<p>{esc(m['caption'])}</p>"
        return self.parts_viewer(m, still, size)

    def parts_viewer(self, m, still, size):
        """A model made of named parts: the drawing, and the panel the viewer shows beside the model once it is open, with
        the tools and the list of parts. The list is in the page's HTML, so tools that read the page find the parts."""
        d = m["parts"]
        rows = []
        for p in d["parts"]:
            words = " · ".join(esc(v) for v in p["params"].values())
            link = (f'<a href="{p["concept"]}.html">{esc(self.label(p["concept"]))}</a>' if p["concept"] else "")
            rows.append(f'<li data-part="{esc(p["id"])}"><input type="checkbox" checked aria-label="Show {esc(p["label"])}">'
                        f'<div><b>{esc(p["label"])}</b>{f"""<span class="words">{words}</span>""" if words else ""}<p>{esc(p["note"])}</p>{link}</div></li>')
        data = json.dumps({"cut": d.get("cut"), "parts": [{"id": p["id"], "label": p["label"], "move": p["move"]} for p in d["parts"]]}, ensure_ascii=False).replace("</", "<\\/")
        return f"""<section class="sec" id="model-section"><h2>3D model</h2>
<figure class="model parts piece piece-model" id="model" data-src="../models/{esc(m["file"])}" data-viewer="../{esc(self.viewer_href)}" data-alt="{esc(m["description"] or m["caption"])}">
  <div class="frame viewer3d">
    <div class="stage3d">
      {still}
      <button type="button" class="btn small open3d">Open in 3D</button>
    </div>
    <div class="panel3d" hidden>
      <div class="tools3d">
        <label class="range">Pull apart <input type="range" class="pull" min="0" max="100" value="0"></label>
        <label class="check"><input type="checkbox" class="cut"> Cut in half</label>
        <label class="check"><input type="checkbox" class="dark"> Dark</label>
      </div>
      <h3>Parts ({len(rows)})</h3>
      <ul class="partlist">{"".join(rows)}</ul>
      <button type="button" class="btn outline small close3d">Back to the drawing</button>
    </div>
    <div class="bar foot small"><span>{esc(m["caption"])} <span class="muted">The viewer is about 180 KB, the model {size}.</span></span>
      <span class="push muted">{esc(m["creator"])} · <a href="{esc(m["licence"])}" rel="license">{esc(licence_name(m["licence"]))}</a> · <a href="../models/{esc(m["file"])}" download>Download GLB</a></span></div>
  </div>
  <script type="application/json" class="partdata">{data}</script>
</figure></section>"""

    def examples_block(self, c):
        exs = self.examples.get(c["code"], [])
        if not exs:
            return ""
        cards = "".join(
            f'<a class="card" href="{esc(e["url"])}" target="_blank" rel="noopener"><span class="muted small">{esc(e["type"])}</span><b>{esc(e["name"])}</b>'
            f'<span class="why">{esc(e["description"])}</span><span class="meta">{esc(e["publisher"])}<br>{esc(e["terms"])}</span></a>' for e in exs)
        return self.section("examples", f"Examples ({len(exs)})", f'<div class="cards">{cards}</div>'
                            '<p class="muted small">Outside works that show the concept. The taxonomy links to them and does not copy them.</p>')

    def skos_jsonld(self, c):
        ctx = {"aeco": IRI, "skos": PREFIXES["skos"], "dct": PREFIXES["dct"], "xsd": PREFIXES["xsd"]}
        if c["code"] in self.models or c["code"] in self.examples:
            ctx["schema"] = PREFIXES["schema"]
        o = {"@context": ctx, "@id": "aeco:" + c["code"], "@type": "skos:Concept", "skos:inScheme": {"@id": "aeco:base"}}
        o["skos:broader" if c["parent"] else "skos:topConceptOf"] = {"@id": "aeco:" + (c["parent"] or "base")}
        if c["parent"] and c["link"]:
            ctx["iso-thes"] = PREFIXES["iso-thes"]
            o["iso-thes:" + self.links[c["link"]]] = {"@id": "aeco:" + c["parent"]}
        for need, part in self.parts.get(c["code"], []):
            o.setdefault("aeco:" + self.needs[need][0], []).append({"@id": "aeco:" + part})
        o["skos:notation"] = c["code"]
        o["skos:prefLabel"] = [{"@value": c["label_en_us"], "@language": "en-US"}] + ([{"@value": c["label_en_gb"], "@language": "en-GB"}] if c["label_en_gb"] else [])
        alts = [{"@value": a, "@language": "en-US"} for a in c["alt_en_us"]] + [{"@value": a, "@language": "en-GB"} for a in c["alt_en_gb"]]
        if alts:
            o["skos:altLabel"] = alts
        if c["hidden"]:
            o["skos:hiddenLabel"] = [{"@value": h, "@language": "en-US"} for h in c["hidden"]]
        o["skos:definition"] = {"@value": c["definition"], "@language": "en"}
        if c["scope_note"]:
            o["skos:scopeNote"] = {"@value": c["scope_note"], "@language": "en"}
        if c["tags"]:
            o["aeco:primaryTag"] = {"@id": "aeco:tag-" + c["tags"][0].lower()}
            o["aeco:tag"] = [{"@id": "aeco:tag-" + t.lower()} for t in c["tags"]]
        for s, r, t, _ in self.maps.get(c["code"], []):
            if self.url(s, t):
                o.setdefault(f"skos:{r}Match", []).append({"@id": self.url(s, t)})
        rl = self.related.get(c["code"], [])
        if rl:
            o["skos:related"] = [{"@id": "aeco:" + k} for k in sorted(rl)]
        if c["code"] in self.models:
            o["schema:subjectOf"] = {"@id": self.models[c["code"]]["iri"]}
        if c["code"] in self.examples:
            o["skos:example"] = [{"@id": e["iri"]} for e in self.examples[c["code"]]]
        o["dct:created"] = {"@value": c["created"], "@type": "xsd:date"}
        o["dct:modified"] = {"@value": c["modified"], "@type": "xsd:date"}
        return json.dumps(o, indent=2, ensure_ascii=False)

    def turtle_tab(self, c):
        body = self.turtle.get(c["code"], "")
        pfx = [f"@prefix {p}: <{PREFIXES[p]}> ." for p in ("aeco", "skos", "dct", "xsd") + (("iso-thes",) if "iso-thes:" in body else ())]
        pfx += [f"@prefix {self.map_prefix[s]}: <{ns}> ." for s, ns in self.map_ns.items() if s in self.map_prefix and re.search(r"\b" + self.map_prefix[s] + r":", body)]
        return "\n".join(pfx) + "\n\n" + body

    def turtle_file(self, c):
        """The concept as a Turtle file of its own: the concept, its links, and its model and examples if it has any."""
        text = self.turtle_tab(c)
        extra = self.extras_ttl.get(c["code"])
        if extra:
            body = "\n".join(l for l in extra.split("\n") if not l.startswith("@prefix")).strip()
            text = text.replace("\n\n", f"\n@prefix schema: <{PREFIXES['schema']}> .\n\n", 1) + "\n\n" + body
        return text + "\n"

    def data_block(self, c):
        code = c["code"]
        tabs = [("ttl", "Turtle", highlight_ttl(self.turtle_tab(c))), ("jsonld", "JSON-LD", highlight_json(self.skos_jsonld(c)))]
        if code in self.extras_ttl:
            tabs.append(("extra", "Model and examples", highlight_ttl(self.extras_ttl[code])))
        btns = "".join(f'<button type="button" role="tab" id="tab-{k}" aria-controls="view-{k}" data-k="{k}" aria-selected="{"false" if i else "true"}" tabindex="{-1 if i else 0}">{l}</button>'
                       for i, (k, l, _) in enumerate(tabs))
        views = "".join(f'<div class="view{"" if i else " on"}" role="tabpanel" id="view-{k}" data-k="{k}" aria-labelledby="tab-{k}"><p class="viewname">{l}</p>'
                        f'<pre class="code" data-k="{k}" tabindex="0" aria-label="{l}">{body}</pre></div>' for i, (k, l, body) in enumerate(tabs))
        files = "".join(f'<tr><td>{name}</td><td>{fmt}</td><td><a href="{href}" download aria-label="Download {name}, {fmt}">Download</a></td></tr>' for name, fmt, href in (
            ("This concept", "Turtle", f"{code}.ttl"), ("This concept", "JSON-LD", f"{code}.jsonld"), ("The whole taxonomy", "Turtle", "../aeco.ttl"),
            ("The whole taxonomy", "JSON-LD", "../aeco.jsonld"), ("Links to outside standards", "Turtle", "../aeco-mappings.ttl")))
        return self.section("data", "Files", f'<div class="frame datasec"><div class="dtabs"><div class="tabs" role="tablist" aria-label="Files of this page">{btns}</div>'
                            f'<button type="button" class="btn ghost small copy" data-copy-pre>Copy</button></div>{views}</div>\n'
                            '<table class="files"><thead class="sr-only"><tr><th scope="col">Name</th><th scope="col">Format</th><th scope="col">Download</th></tr></thead>'
                            f"<tbody>{files}</tbody></table>")

    def schema_jsonld(self, c):
        """What search engines read: the concept as a schema.org DefinedTerm."""
        o = {"@context": "https://schema.org", "@type": "DefinedTerm", "@id": IRI + c["code"], "name": c["label_en_us"], "description": c["definition"],
             "termCode": c["code"], "url": f"{LIVE}{PAGES}/{c['code']}.html",
             "inDefinedTermSet": {"@type": "DefinedTermSet", "name": "Aecoware Open Taxonomy", "url": LIVE},
             "license": "https://creativecommons.org/licenses/by/4.0/"}
        alts = ([c["label_en_gb"]] if c["label_en_gb"] else []) + c["alt_en_us"] + c["alt_en_gb"]
        if alts:
            o["alternateName"] = alts
        same = [self.url(s, t) for s, r, t, _ in self.maps.get(c["code"], []) if r == "exact" and self.url(s, t)]
        if same:
            o["sameAs"] = same
        m = self.models.get(c["code"])
        if m:
            o["subjectOf"] = {"@type": "3DModel", "@id": m["iri"], "name": m["caption"], "contentUrl": f"{LIVE}models/{m['file']}", "encodingFormat": "model/gltf-binary",
                              "license": m["licence"], "creator": {"@type": "Organization", "name": m["creator"]}}
            if m["poster"]:
                o["subjectOf"]["thumbnailUrl"] = f"{LIVE}models/{m['poster']}"
        return json.dumps(o, indent=1, ensure_ascii=False)

    # ---- the page ----
    def render(self, code):
        c = self.cs[code]
        blocks = [("definition", "Definition", self.head(c)), ("kinds", "Kinds", self.kinds_section(c)),
                  ("parts", "Parts", self.parts_section(c)), ("taxonomy", "Where it belongs", self.family_section(c)), ("model-section", "3D model", self.viewer(c)), ("examples", "Examples", self.examples_block(c)),
                  ("standards", "In other standards", self.standards_block(c)), ("data", "Files", self.data_block(c))]
        article = "\n".join(body for _, _, body in blocks if body)
        rail = "\n".join([
            '<nav class="toc-sec" aria-labelledby="toc-h"><h2 id="toc-h">On this page</h2><ul class="toc">'
            + "".join(f'<li><a href="#{k}">{title}</a></li>' for k, title, body in blocks if body) + "</ul></nav>",
            self.tags_block(c), self.facts(c)])
        page = self.template
        for marker, value in (("__TITLE__", esc(c["label_en_us"])), ("__DESCRIPTION__", esc(c["definition"])), ("__CANONICAL__", f"{LIVE}{PAGES}/{code}.html"),
                              ("__LDJSON__", self.schema_jsonld(c).replace("</", "<\\/")),
                              ("__SKOS_LDJSON__", self.skos_jsonld(c).replace("</", "<\\/")), ("__CODE__", code), ("__SEARCH__", self.search_href),
                              ("__MODEL_CSS__", '\n<link rel="stylesheet" href="../model.css">' if code in self.models else ""),
                              ("__ARTICLE__", article), ("__RAIL__", rail), ("__VERSION__", esc(self.version))):
            page = page.replace(marker, value)
        return page

    def sitemap(self, today):
        urls = [(LIVE, today)] + [(f"{LIVE}{PAGES}/{k}.html", c["modified"]) for k, c in sorted(self.cs.items()) if not c["deprecated"]]
        body = "".join(f"  <url>\n    <loc>{u}</loc>\n    <lastmod>{d}</lastmod>\n  </url>\n" for u, d in urls)
        return '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + body + "</urlset>\n"


def licence_name(url):
    m = re.search(r"creativecommons\.org/(licenses|publicdomain)/([a-z-]+)/(\d\.\d)", url)
    if m:
        return ("CC0 " if m.group(2) == "zero" else "CC " + m.group(2).upper() + " ") + m.group(3)
    return "Licence"
