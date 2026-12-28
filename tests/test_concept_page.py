"""The concept pages, site/c/<code>.html: what the build writes, and the pages used the way a person uses them."""
import re

from playwright.sync_api import expect
from rdflib import Graph, Literal, Namespace
from rdflib.namespace import SKOS

from explorer import expect_loaded

AECO = Namespace("https://w3id.org/aeco/")
LIVE = "https://aecoware.github.io/aecxonomy/"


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


def test_no_page_shows_a_model_or_examples_and_the_build_writes_no_files_for_them(site, taxonomy):
    for code in taxonomy:
        html = (site / "c" / f"{code}.html").read_text(encoding="utf-8")
        for mark in ('id="model"', 'id="examples"', "aeco-examples.ttl", "Open in 3D"):
            assert mark not in html, (code, mark)
        ttl = (site / "c" / f"{code}.ttl").read_text(encoding="utf-8")
        assert "3DModel" not in ttl and "skos:example" not in ttl, code


def test_every_link_between_the_pages_leads_to_a_page_or_a_file(site, taxonomy):
    built = {p.name for p in (site / "c").iterdir()}
    for code in taxonomy:
        html = (site / "c" / f"{code}.html").read_text(encoding="utf-8")
        ids = set(re.findall(r'id="([^"]+)"', html))
        for href in re.findall(r'href="([^"]+)"', html):
            if re.match(r"[a-z]+:", href):
                continue
            target, _, fragment = href.partition("#")
            target = target.partition("?")[0]
            if not target:
                assert fragment in ids, (code, href)
            elif target.startswith("../"):
                assert target == "../" or (site / target[3:]).exists(), (code, href)
                assert not fragment or fragment in taxonomy, (code, href)
            else:
                assert target in built, (code, href)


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
    code = "aeco-01008"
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
    code = "aeco-01008"
    page.goto(f"/c/{code}.html")
    box = page.get_by_role("searchbox")
    box.fill(taxonomy[code]["label"])
    box.press("Enter")
    expect_loaded(page, taxonomy)
    expect(page.get_by_role("option").filter(has_text=code)).to_be_visible()
    assert "q=" not in page.url
