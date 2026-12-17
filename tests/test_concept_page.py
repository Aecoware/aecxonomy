"""The concept pages, site/c/<code>.html: what the build writes, and the pages used the way a person uses them."""
import json
import re

import pytest
from playwright.sync_api import expect
from rdflib import Graph, Literal, Namespace
from rdflib.namespace import SKOS

from conftest import ROOT
from explorer import expect_loaded

SCHEMA = Namespace("https://schema.org/")
AECO = Namespace("https://w3id.org/aeco/")
LIVE = "https://aecoware.github.io/aecxonomy/"
VIEWER_REQUEST = "**/@google/model-viewer@*"


def extras():
    """The codes with a 3D model and the codes with examples, read from the opt-in files in src/."""
    g = Graph()
    for p in [ROOT / "src" / "models.ttl"] + sorted((ROOT / "src" / "examples").glob("*.ttl")):
        if p.exists():
            g.parse(p, format="turtle")
    modelled = {str(g.value(m, SCHEMA.about)).rsplit("/", 1)[1] for m in g.subjects(None, SCHEMA["3DModel"])}
    exampled = {str(s).rsplit("/", 1)[1] for s in g.subjects(SKOS.example, None)}
    return modelled, exampled


def parted():
    """The codes whose model is made of named parts, with the description of each, read from src/."""
    g = Graph().parse(ROOT / "src" / "models.ttl", format="turtle")
    return {str(g.value(m, SCHEMA.about)).rsplit("/", 1)[1]: json.loads((ROOT / "src" / "models" / str(d).rsplit("/", 1)[1]).read_text(encoding="utf-8"))
            for m, d in g.subject_objects(SCHEMA.associatedMedia)}


def test_every_concept_has_a_page_that_holds_its_label_definition_and_path(site, taxonomy):
    for code, c in taxonomy.items():
        html = (site / "c" / f"{code}.html").read_text(encoding="utf-8")
        assert f"<h1>{c['label']}</h1>" in html.replace("&#x27;", "'").replace("&quot;", '"'), code
        assert c["definition"].replace("'", "&#x27;") in html, code
        assert f'<link rel="canonical" href="{LIVE}c/{code}.html">' in html, code
        if c["parent"]:
            assert f'href="{c["parent"]}.html"' in html, code


def test_every_concept_has_a_turtle_file_and_a_jsonld_file_that_the_page_points_at(site, taxonomy):
    for code, c in taxonomy.items():
        html = (site / "c" / f"{code}.html").read_text(encoding="utf-8")
        assert f'<link rel="alternate" type="text/turtle" href="{code}.ttl"' in html, code
        assert f'<link rel="alternate" type="application/ld+json" href="{code}.jsonld"' in html, code
        assert html.count('<script type="application/ld+json">') == 2, code
        ttl = Graph().parse(site / "c" / f"{code}.ttl", format="turtle")
        assert (AECO[code], SKOS.notation, Literal(code)) in ttl, code
        assert (AECO[code], SKOS.prefLabel, Literal(c["label"], lang="en-US")) in ttl, code
    code = sorted(taxonomy)[0]
    jsonld = Graph().parse(site / "c" / f"{code}.jsonld", format="json-ld")
    assert (AECO[code], SKOS.definition, Literal(taxonomy[code]["definition"], lang="en")) in jsonld


def test_the_sitemap_lists_the_explorer_and_every_page(site, taxonomy):
    xml = (site / "sitemap.xml").read_text(encoding="utf-8")
    locs = re.findall(r"<loc>(.*?)</loc>", xml)
    assert locs[0] == LIVE
    assert set(locs[1:]) == {f"{LIVE}c/{code}.html" for code in taxonomy}


def test_only_a_page_with_a_model_names_the_viewer_and_the_model_file_is_copied(site, taxonomy):
    modelled, exampled = extras()
    assert modelled, "src/models.ttl should hold at least one model"
    for code in taxonomy:
        html = (site / "c" / f"{code}.html").read_text(encoding="utf-8")
        assert ('id="model"' in html) == (code in modelled), code
        assert ("Examples (" in html) == (code in exampled), code
        assert ("No examples yet" in html) == (code not in exampled), code
    for src in re.findall(r'data-src="\.\./models/([^"]+)"', "".join((site / "c" / f"{c}.html").read_text(encoding="utf-8") for c in modelled)):
        assert (site / "models" / src).exists(), src


def test_a_model_of_parts_lists_its_parts_in_the_page_with_links_to_their_concepts(site, taxonomy):
    assert parted(), "src/models.ttl should hold at least one model made of parts"
    for code, desc in parted().items():
        html = (site / "c" / f"{code}.html").read_text(encoding="utf-8")
        assert 'class="model parts"' in html and f"<h3>Parts ({len(desc['parts'])})</h3>" in html, code
        assert (site / "models" / f"{code}.parts.json").exists(), code
        for p in desc["parts"]:
            row = re.search(rf'<li data-part="{p["id"]}">.*?</li>', html, re.S).group(0)
            assert p["label"] in row.replace("&#x27;", "'"), p["id"]
            if p["concept"]:
                assert f'<a href="{p["concept"]}.html">{taxonomy[p["concept"]]["label"]}</a>' in row, p["id"]
    viewer = (site / "model-parts.js").read_text(encoding="utf-8")
    template = (site / "concept-template.html").read_text(encoding="utf-8")
    pinned = re.search(r"https://cdn\.jsdelivr\.net/npm/three@[\d.]+/build/three\.module\.min\.js", viewer).group(0)
    assert f"const THREE_URL = '{pinned}'" in template and re.search(r"THREE_HASH = 'sha384-[A-Za-z0-9+/=]{64}'", template)


def test_the_examples_export_holds_every_model_and_example(site):
    g = Graph().parse(site / "aeco-examples.ttl", format="turtle")
    modelled, exampled = extras()
    assert {str(g.value(m, SCHEMA.about)).rsplit("/", 1)[1] for m in g.subjects(None, SCHEMA["3DModel"])} == modelled
    assert {str(s).rsplit("/", 1)[1] for s in g.subjects(SKOS.example, None)} == exampled


def test_the_parts_viewer_loads_on_request_and_shows_hides_pulls_and_cuts(page, taxonomy):
    code, desc = "aeco-00595", parted()["aeco-00595"]
    asked = []
    page.on("request", lambda r: asked.append(r.url) if "jsdelivr" in r.url or "model-parts" in r.url or r.url.endswith(".glb") else None)
    page.goto(f"/c/{code}.html")
    expect(page.locator("#model img")).to_be_visible()
    expect(page.locator(".partlist li")).to_have_count(len(desc["parts"]))
    expect(page.locator(".panel3d")).to_be_hidden()   # the parts are listed inside the viewer, not on the page
    assert asked == []
    page.get_by_role("button", name="Open in 3D").click()
    canvas = page.locator("#model canvas")
    expect(canvas).to_be_visible(timeout=30000)
    expect(page.locator(".tools3d")).to_be_visible()
    stage, panel = page.locator(".stage3d").bounding_box(), page.locator(".panel3d").bounding_box()
    frame = page.locator(".viewer3d").bounding_box()
    for box in (stage, panel):   # the model and the list of parts share one frame
        assert frame["x"] <= box["x"] and box["x"] + box["width"] <= frame["x"] + frame["width"] + 1
        assert frame["y"] <= box["y"] and box["y"] + box["height"] <= frame["y"] + frame["height"] + 1
    expect(page.locator('.partlist li[data-part="studs"] p')).to_be_hidden()
    assert len([u for u in asked if "three@" in u]) == 1, "three.js is fetched once: the viewer gets the copy the page checked"
    assert any(u.endswith(f"{code}.glb") for u in asked) and any("model-parts.js" in u for u in asked)

    def ink():
        """How much of the canvas is drawn on. The viewer draws on the next frame, so wait one."""
        return page.evaluate("""() => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(() => {
            const c = document.querySelector('#model canvas'), copy = document.createElement('canvas');
            copy.width = 160; copy.height = 100;
            const g = copy.getContext('2d'); g.drawImage(c, 0, 0, 160, 100);
            const d = g.getImageData(0, 0, 160, 100).data; let n = 0;
            for (let i = 3; i < d.length; i += 4) if (d[i] > 0) n++;
            done(n);
        })))""")

    whole = ink()
    assert whole > 500, "the model is drawn"
    # Choose a row: the row and the label on the stage name the part. Choose it again to let go.
    row = page.locator('.partlist li[data-part="studs"]')
    row.locator("b").click()
    expect(row).to_have_class(re.compile(r"\bon\b"))
    expect(page.locator(".stage3d .pointed")).to_have_text("Studs")
    expect(row.locator("p")).to_be_visible()   # the note and the link show for the part in hand
    expect(row.get_by_role("link", name=taxonomy["aeco-00786"]["label"])).to_be_visible()
    row.locator("b").click()
    page.mouse.move(1, 1)   # a mouse that rests on the row still points at it
    expect(page.locator(".stage3d .pointed")).to_be_hidden()
    # Cut in half: about half of the wall is left.
    page.get_by_label("Cut in half").check()
    cut = ink()
    assert 0.3 * whole < cut < 0.75 * whole
    page.get_by_label("Cut in half").uncheck()
    # Hide every part: nothing is drawn. Show them again.
    for box in page.locator(".partlist input").all():
        box.uncheck()
    assert ink() == 0
    for box in page.locator(".partlist input").all():
        box.check()
    # Pull apart: the camera steps back to keep the parts in view, and the drawing changes.
    page.locator(".tools3d .pull").fill("100")
    assert ink() != whole
    page.get_by_label("Dark").check()
    expect(page.locator("#model")).to_have_class(re.compile(r"\bdark\b"))
    page.get_by_role("button", name="Back to the drawing").click()
    expect(page.locator("#model img")).to_be_visible()
    expect(page.locator("#model canvas")).to_have_count(0)
    expect(page.locator(".tools3d")).to_be_hidden()
    expect(page.get_by_role("button", name="Open in 3D")).to_be_enabled()


def test_the_viewer_loads_only_when_open_in_3d_is_pressed(page, taxonomy):
    code = sorted(extras()[0] - set(parted()))[0]
    asked = []
    page.on("request", lambda r: asked.append(r.url) if "model-viewer" in r.url or r.url.endswith(".glb") else None)
    page.goto(f"/c/{code}.html")
    expect(page.get_by_role("heading", level=1)).to_have_text(taxonomy[code]["label"])
    expect(page.locator("#model img")).to_be_visible()
    assert asked == []
    page.get_by_role("button", name="Open in 3D").click()
    # The viewer's own fetch of the model comes whenever the viewer is ready for it, so it is not waited for here.
    expect(page.locator("model-viewer")).to_be_visible(timeout=30000)
    assert any("model-viewer" in u for u in asked)
    assert page.locator("model-viewer").get_attribute("src").endswith(".glb")
    page.get_by_role("button", name="Back to the drawing").click()
    expect(page.locator("#model img")).to_be_visible()
    expect(page.locator("model-viewer")).to_have_count(0)


def test_a_concept_without_a_model_or_examples_says_so_and_offers_to_take_one(page, taxonomy):
    modelled, exampled = extras()
    code = sorted(set(taxonomy) - modelled - exampled)[0]
    page.goto(f"/c/{code}.html")
    expect(page.locator("#model")).to_have_count(0)
    expect(page.locator("#examples")).to_contain_text("No examples yet")
    suggest = page.locator("#examples").get_by_role("link", name="Suggest one")
    assert code in suggest.get_attribute("href")


def test_the_data_tabs_switch_and_the_copy_button_copies(page, taxonomy):
    code = sorted(taxonomy)[0]
    page.goto(f"/c/{code}.html")
    page.context.grant_permissions(["clipboard-read", "clipboard-write"])
    expect(page.locator("pre[data-k=ttl]")).to_be_visible()
    page.get_by_role("tab", name="JSON-LD").click()
    expect(page.locator("pre[data-k=ttl]")).to_be_hidden()
    expect(page.locator("pre[data-k=jsonld]")).to_contain_text('"skos:prefLabel"')
    page.get_by_role("button", name="Copy IRI").click()
    expect(page.get_by_role("button", name="Copied")).to_be_visible()
    assert page.evaluate("navigator.clipboard.readText()") == f"https://w3id.org/aeco/{code}"


def test_the_page_links_into_the_map_and_the_map_links_back_to_the_page(page, taxonomy):
    code = sorted(extras()[0])[0]
    page.goto(f"/c/{code}.html")
    page.get_by_role("link", name="Open in the map").first.click()
    expect_loaded(page, taxonomy)
    panel = page.locator("#panel")
    expect(panel.get_by_role("heading", level=2)).to_have_text(taxonomy[code]["label"])
    link = panel.get_by_role("link", name="Page")
    assert link.get_attribute("href") == f"c/{code}.html"
    link.click()
    expect(page.get_by_role("heading", level=1)).to_have_text(taxonomy[code]["label"])


def test_the_search_box_on_a_page_opens_the_explorer_with_the_results(page, taxonomy):
    code = sorted(extras()[0])[0]
    page.goto(f"/c/{code}.html")
    box = page.get_by_role("searchbox")
    box.fill(taxonomy[code]["label"])
    box.press("Enter")
    expect_loaded(page, taxonomy)
    expect(page.get_by_role("option").filter(has_text=code)).to_be_visible()
    assert "q=" not in page.url
