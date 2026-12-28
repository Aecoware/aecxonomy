"""The concept pages: one static HTML page for each concept, written by build_site.py from site/concept-template.html.

The layout is the one docs/adr/0003-concept-page.md records: a reference entry with the article on the left, in the
order of the explorer's side panel, and a rail of facts on the right.
"""
import html
import json
import re

IRI = "https://w3id.org/aeco/"
LIVE = "https://aecoware.github.io/aecxonomy/"
PAGES = "c"  # the folder under site/ that holds the pages
REPO = "https://github.com/Aecoware/aecxonomy"
SRC_NAME = {"ifc": "IFC 4.3", "bot": "BOT", "brick": "Brick", "rec": "RealEstateCore", "uniclass": "Uniclass 2015", "wikidata": "Wikidata",
            "aat": "Getty AAT", "iso": "ISO 12006-2", "riba": "RIBA Plan of Work"}
SRC_ORDER = list(SRC_NAME)
REL = {"exact": "Exact", "close": "Close", "broad": "Broader", "narrow": "Narrower"}
PREFIXES = {"aeco": IRI, "skos": "http://www.w3.org/2004/02/skos/core#", "dct": "http://purl.org/dc/terms/", "xsd": "http://www.w3.org/2001/XMLSchema#"}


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
        s = re.sub(r'(?<![\w"])((?:skos|dct|aeco|schema|owl|rdfs|xsd|ifc|wd|uc|brick|rec|bot|aat):[\w-]*|@prefix|\ba\b(?= ))', r'<span class="k">\1</span>', s)
        out.append(s)
    return "\n".join(out)


def highlight_json(text):
    def rep(m):
        return ('<span class="k">' + m.group(1) + "</span>" + m.group(2)) if m.group(2) else '<span class="s">' + m.group(1) + "</span>"
    return re.sub(r'(&quot;(?:[^&]|&(?!quot;))*?&quot;)(\s*:)?', rep, esc(text))


def kv(rows):
    body = "".join(f"<dt>{esc(k)}</dt><dd>{v if v.startswith('<') else esc(v)}</dd>" for k, v in rows if v)
    return f'<dl class="kv">{body}</dl>'


class Pages:
    """Everything the pages share. render(code) gives one page; sitemap() lists them."""

    def __init__(self, concepts, maps, related, tag_defs, turtle, map_sources, version, template, css_href):
        self.cs = concepts  # taxo.load(): every concept, deprecated ones too, since a code never goes away
        self.maps, self.related, self.tag_defs, self.turtle = maps, related, tag_defs, turtle
        self.map_ns = {src: ns for src, (_, _, ns) in map_sources.items()}
        self.map_prefix = {"ifc": "ifc", "wikidata": "wd", "uniclass": "uc", "brick": "brick", "rec": "rec", "bot": "bot", "aat": "aat"}
        self.version, self.template, self.css_href = version, template, css_href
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
    def crumbs(self, c):
        items = [f'<a href="../">All branches</a>'] + [f'<a href="{k}.html">{esc(self.label(k))}</a>' for k in self.path(c["code"])[:-1]]
        return '<nav class="path" aria-label="Path">' + ' <span class="sep">›</span> '.join(items) + "</nav>"

    def title_block(self, c):
        return (f'<div class="titlerow"><h1>{esc(c["label_en_us"])}</h1><span class="code-pill">{c["code"]}</span>'
                f'<button type="button" class="copy" data-copy="{IRI}{c["code"]}">Copy IRI</button></div>\n<div class="iri">{IRI}{c["code"]}</div>')

    def definition(self, c):
        s = f'<div id="definition"><p class="def">{esc(c["definition"])}</p>'
        if c["scope_note"]:
            s += f'<p class="note">{esc(c["scope_note"])}.</p>'
        return s + "</div>"

    def deprecated_note(self, c):
        if not c["deprecated"]:
            return ""
        r = c["replaced_by"]
        link = f' Replaced by <a href="{r}.html">{esc(self.label(r))}</a>.' if r in self.cs else ""
        return f'<div class="mode"><span class="chip warn">Deprecated</span><span>This concept is no longer in use. Its code stays, so old links keep working.{link}</span></div>'

    def tags_block(self, c):
        rows = "".join(f'<div class="q"><b><i style="background:var(--q-{t.lower()})"></i>{t}</b><span>{esc(self.tag_defs.get(t, ""))}{"<em>primary</em>" if i == 0 else ""}</span></div>'
                       for i, t in enumerate(c["tags"]))
        return f'<div class="sec" id="tags"><h3>5W1H tags</h3><div class="qs">{rows}</div></div>'

    def facts(self, c):
        n = self.below(c["code"])
        return [("Code", c["code"]), ("IRI", f'<span class="iri">{IRI}{c["code"]}</span>'), ("UK English", c["label_en_gb"] or "Not set yet"),
                ("Also called", ", ".join(c["alt_en_us"])), ("Also in UK", ", ".join(c["alt_en_gb"])), ("Also found by", ", ".join(c["hidden"])),
                ("Applies under", ", ".join(c["std"])), ("Level", f'{len(self.path(c["code"]))}' + (f" · {n} concepts below" if n else "")),
                ("Added", c["created"]), ("Changed", c["modified"])]

    def concept_link(self, k, meta=None):
        n = self.below(k)
        m = meta if meta is not None else (str(n) if n else k)
        return f'<a class="row" href="{k}.html"><span>{esc(self.label(k))}</span><span class="n">{esc(m)}</span></a>'

    def family_block(self, c):
        parts = []
        parent = c["parent"]
        sibs = [k for k in self.children.get(parent, []) if k != c["code"]]
        if parent:
            parts.append(f'<div class="sec" id="broader"><h3>Broader</h3><div class="kids">{self.concept_link(parent)}</div></div>')
        if sibs:
            title = f"Beside it ({len(sibs)})" if parent else f"Other branches ({len(sibs)})"
            parts.append(f'<div class="sec" id="siblings"><h3>{title}</h3><div class="kids">{"".join(self.concept_link(k) for k in sibs)}</div></div>')
        kids = self.children.get(c["code"], [])
        if kids:
            parts.append(f'<div class="sec" id="narrower"><h3>Narrower ({len(kids)})</h3><div class="kids">{"".join(self.concept_link(k) for k in kids)}</div></div>')
        else:
            parts.append('<div class="sec" id="narrower"><h3>Narrower</h3><p class="empty-sec">None. This is a leaf.</p></div>')
        return '<div class="family" id="taxonomy">' + "\n".join(parts) + "</div>"

    def related_block(self, c):
        rl = [k for k in self.related.get(c["code"], []) if k in self.cs and not self.cs[k]["deprecated"]]
        if not rl:
            return '<div class="sec" id="related"><h3>Related</h3><p class="empty-sec">No related concepts yet.</p></div>'
        rows = "".join(self.concept_link(k, self.label(self.path(k)[0])) for k in sorted(rl, key=self.label))
        return f'<div class="sec" id="related"><h3>Related ({len(rl)})</h3><div class="kids">{rows}</div></div>'

    def standards_block(self, c):
        ms = sorted(self.maps.get(c["code"], []), key=lambda m: (SRC_ORDER.index(m[0]) if m[0] in SRC_ORDER else 99, m[2]))
        if not ms:
            body = '<p class="empty-sec">No links yet.</p>'
        else:
            rows = []
            for s, r, t, tl in ms:
                label = f"{t} {tl}" if s == "wikidata" and tl else t
                tgt = (f'<a href="{esc(self.url(s, t))}" target="_blank" rel="noopener">{esc(label)}</a>' if self.url(s, t)
                       else f'<span class="plain">{esc(t)} (by name)</span>')
                rows.append(f'<div class="row"><span class="src">{esc(SRC_NAME.get(s, s))}</span>{tgt}<span class="rel{"" if r == "exact" else " other"}">{REL.get(r, r)}</span></div>')
            body = f'<div class="maps">{"".join(rows)}</div>'
        return (f'<div class="sec" id="standards"><h3>Same concept in other standards</h3>{body}'
                '<p class="note">Links are our own judgement of meaning, not official mappings. Codes and identifiers only.</p></div>')

    def skos_jsonld(self, c):
        ctx = {"aeco": IRI, "skos": PREFIXES["skos"], "dct": PREFIXES["dct"], "xsd": PREFIXES["xsd"]}
        o = {"@context": ctx, "@id": "aeco:" + c["code"], "@type": "skos:Concept", "skos:inScheme": {"@id": "aeco:base"}}
        o["skos:broader" if c["parent"] else "skos:topConceptOf"] = {"@id": "aeco:" + (c["parent"] or "base")}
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
        o["dct:created"] = {"@value": c["created"], "@type": "xsd:date"}
        o["dct:modified"] = {"@value": c["modified"], "@type": "xsd:date"}
        return json.dumps(o, indent=2, ensure_ascii=False)

    def turtle_tab(self, c):
        body = self.turtle.get(c["code"], "")
        pfx = [f"@prefix {p}: <{PREFIXES[p]}> ." for p in ("aeco", "skos", "dct", "xsd")]
        pfx += [f"@prefix {self.map_prefix[s]}: <{ns}> ." for s, ns in self.map_ns.items() if s in self.map_prefix and re.search(r"\b" + self.map_prefix[s] + r":", body)]
        return "\n".join(pfx) + "\n\n" + body

    def turtle_file(self, c):
        """The concept as a Turtle file of its own: the concept and its links."""
        return self.turtle_tab(c) + "\n"

    def data_block(self, c):
        tabs = [("ttl", "Turtle", highlight_ttl(self.turtle_tab(c)), "The concept as it sits in the repo, with its outside links and related links."),
                ("jsonld", "JSON-LD", highlight_json(self.skos_jsonld(c)), "The same triples in JSON-LD, for web tools.")]
        btns = "".join(f'<button type="button" role="tab" data-k="{k}" aria-selected="{"true" if i == 0 else "false"}">{l}</button>' for i, (k, l, _, _) in enumerate(tabs))
        pres = "".join(f'<pre class="code" data-k="{k}" tabindex="0"{"" if i == 0 else " hidden"}>{body}</pre>' for i, (k, _, body, _) in enumerate(tabs))
        notes = "".join(f'<div class="dnote" data-k="{k}"{"" if i == 0 else " hidden"}>{n}</div>' for i, (k, _, _, n) in enumerate(tabs))
        return (f'<div class="sec" id="data"><h3>Data</h3><div class="datasec"><div class="dtabs" role="tablist" aria-label="Machine-readable views">{btns}'
                f'<button type="button" class="copy" data-copy-pre>Copy</button></div>{pres}{notes}</div>\n'
                f'<p class="note">This concept as a file: <a href="{c["code"]}.ttl">Turtle</a> · <a href="{c["code"]}.jsonld">JSON-LD</a>. '
                'The whole taxonomy: <a href="../aeco.ttl">Turtle</a> · <a href="../aeco.jsonld">JSON-LD</a> · '
                '<a href="../aeco-mappings.ttl">links to outside standards</a>.</p></div>')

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
        return json.dumps(o, indent=1, ensure_ascii=False)

    # ---- the page ----
    def render(self, code):
        c = self.cs[code]
        toc = [("definition", "Definition"), ("taxonomy", "In the taxonomy"), ("standards", "Other standards"), ("related", "Related"), ("data", "Data")]
        article = "\n".join(x for x in [self.deprecated_note(c), self.crumbs(c), self.title_block(c), self.definition(c),
                                        self.family_block(c), self.standards_block(c), self.related_block(c), self.data_block(c)] if x)
        rail = "\n".join([
            '<div class="sec toc-sec"><h3>On this page</h3><ul class="toc">' + "".join(f'<li><a href="#{k}">{v}</a></li>' for k, v in toc) + "</ul></div>",
            self.tags_block(c),
            f'<div class="sec" id="facts"><h3>Facts</h3>{kv(self.facts(c))}</div>',
            f'<a class="btn mapbtn2" href="../#{code}">Open in the map</a>'])
        page = self.template
        for marker, value in (("__TITLE__", esc(c["label_en_us"])), ("__DESCRIPTION__", esc(c["definition"])), ("__CANONICAL__", f"{LIVE}{PAGES}/{code}.html"),
                              ("__LDJSON__", self.schema_jsonld(c).replace("</", "<\\/")),
                              ("__SKOS_LDJSON__", self.skos_jsonld(c).replace("</", "<\\/")), ("__CODE__", code), ("__CSS__", self.css_href),
                              ("__ARTICLE__", article), ("__RAIL__", rail), ("__VERSION__", esc(self.version))):
            page = page.replace(marker, value)
        return page

    def sitemap(self, today):
        urls = [(LIVE, today)] + [(f"{LIVE}{PAGES}/{k}.html", c["modified"]) for k, c in sorted(self.cs.items()) if not c["deprecated"]]
        body = "".join(f"  <url>\n    <loc>{u}</loc>\n    <lastmod>{d}</lastmod>\n  </url>\n" for u, d in urls)
        return '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + body + "</urlset>\n"
