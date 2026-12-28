"""Kinds and parts (docs/adr/0006-kinds-and-parts.md): the checks in scripts/taxo.py, the data files and the concept pages."""
import copy
import sys

import pytest
from rdflib import Graph
from rdflib.namespace import SKOS

from conftest import AECO, ROOT
from explorer import open_concept, open_map

sys.path.insert(0, str(ROOT / "scripts"))
import taxo  # noqa: E402

SUPER, FRAME, ROOF, WALL, LATERAL, STEEL, MOMENT = (
    "aeco-00457", "aeco-00590", "aeco-00592", "aeco-01010", "aeco-00593", "aeco-01119", "aeco-01123")


@pytest.fixture(scope="module")
def data():
    return taxo.load(), taxo.read_parts()


def blocks(cs, rows):
    return [(where, text) for level, where, _, text in taxo.part_findings(cs, rows) if level == "BLOCK"]


def without(rows, whole, part):
    return [r for r in rows if (r["whole"], r["part"]) != (whole, part)]


def row(whole, part, need):
    return {"whole": whole, "part": part, "need": need}


def test_the_data_passes_and_the_turtle_matches_the_list(data):
    cs, rows = data
    assert blocks(cs, rows) == []
    g = Graph().parse(ROOT / "src" / "parts.ttl", format="turtle")
    assert set(g) == {(AECO[r["whole"]], AECO[taxo.NEEDS[r["need"]][0]], AECO[r["part"]]) for r in rows}


def test_every_link_below_superstructure_is_marked(data):
    cs, _ = data
    assert [k for k in taxo.descendants(cs, SUPER) if not cs[k]["link"]] == []


@pytest.mark.parametrize("change, words", [
    (lambda rows: without(rows, SUPER, ROOF), "does not say how that whole needs it"),
    (lambda rows: rows + [row(SUPER, STEEL, "design")], "not both a kind of and a part of"),
    (lambda rows: without(rows, STEEL, ROOF), "always has"),
    (lambda rows: without(rows, STEEL, FRAME), "at least one of"),
    (lambda rows: without(rows, SUPER, WALL), "two or more parts"),
    (lambda rows: rows + [row(ROOF, SUPER, "design")], "round in a circle"),
    (lambda rows: rows + [row(SUPER, ROOF, "design")], "listed twice"),
    (lambda rows: rows + [row(SUPER, "aeco-99999", "design")], "not in the base"),
    (lambda rows: rows + [row(SUPER, MOMENT, "maybe")], "Unknown need"),
])
def test_the_check_blocks_a_wrong_list(data, change, words):
    cs, rows = data
    assert any(words in text for _, text in blocks(cs, change(copy.deepcopy(rows))))


def test_the_marks_survive_a_write_and_a_read(data):
    cs, _ = data
    turtle = taxo.PREFIXES + taxo.ISO_PREFIX + taxo.block(cs[MOMENT]) + taxo.block(cs[ROOF])
    g = Graph().parse(data=turtle, format="turtle")
    assert (AECO[MOMENT], taxo.ISO_THES.broaderGeneric, AECO[FRAME]) in g
    assert (AECO[ROOF], taxo.ISO_THES.broaderPartitive, AECO[SUPER]) in g
    assert (AECO[ROOF], SKOS.broader, AECO[SUPER]) in g


def test_a_concept_file_and_the_download_hold_the_marks_and_the_parts(site):
    for path, form in (("c/aeco-01123.ttl", "turtle"), ("c/aeco-01123.jsonld", "json-ld"), ("aeco.ttl", "turtle")):
        g = Graph().parse(site / path, format=form)
        assert (AECO[MOMENT], taxo.ISO_THES.broaderGeneric, AECO[FRAME]) in g, path
        assert (AECO[MOMENT], AECO.requiredPart, AECO["aeco-01009"]) in g, path


def test_the_page_shows_kinds_parts_and_other_wholes_apart(page):
    page.goto(f"/c/{SUPER}.html")
    assert page.locator("#kinds a").count() == 4
    assert page.locator("#parts h3").all_text_contents() == ["Always (2)", "At least one of these (2)", "Depends on the design (4)"]
    assert page.locator(f"#parts a[href='{ROOF}.html']").count() == 1
    assert page.locator(f"#kinds a[href='{ROOF}.html']").count() == 0
    page.goto(f"/c/{MOMENT}.html")
    assert page.locator("#broader h3").text_content() == "Kind of"
    assert page.locator("#broader a").get_attribute("href") == f"{FRAME}.html"
    assert page.locator(f"#wholes a[href='{LATERAL}.html']").count() == 1


def test_the_side_panel_of_the_map_shows_kinds_and_parts_apart(page, taxonomy):
    open_map(page, taxonomy, "icicle")
    open_concept(page, SUPER)
    panel = page.locator("#panel")
    for title in ("Kinds (4)", "Parts: always (2)", "Parts: at least one of these (2)", "Parts: depends on the design (4)"):
        assert panel.get_by_role("heading", name=title, exact=True).count() == 1, title
    assert panel.get_by_role("heading", name="Children").count() == 0
    open_concept(page, MOMENT)
    assert panel.get_by_role("heading", name="Kind of", exact=True).count() == 1
    assert panel.get_by_role("heading", name="Part of (1)", exact=True).count() == 1


@pytest.mark.parametrize("map_type", ["icicle", "sunburst", "territory"])
def test_the_map_puts_kinds_and_parts_in_two_sections(page, taxonomy, map_type):
    open_map(page, taxonomy, map_type, f"#{SUPER}")
    page.wait_for_function(f"(f => f.focus === '{SUPER}' && !f.moving)(explorerMap.lastFrame())")
    names = {c["section"]: c["name"] for c in page.evaluate("explorerMap.lastFrame().cells")}
    assert (names[f"{SUPER}-kind"], names[f"{SUPER}-part"]) == ("Kinds", "Parts")
    tree = page.locator("#tree [role=group] [role=treeitem]")
    assert tree.evaluate_all("els => els.map(e => e.getAttribute('aria-label'))") == ["Kinds, 4 below", "Parts, 22 below"]


def test_a_section_is_not_counted_and_opens_like_a_concept(page, taxonomy):
    open_map(page, taxonomy, "icicle", f"#{SUPER}")
    panel = page.locator("#panel")
    assert "26 concepts below" in panel.text_content()
    tree = page.locator("#tree")
    tree.focus()
    for key in ("ArrowRight", "ArrowDown", "Enter"):
        page.keyboard.press(key)
    page.wait_for_function("(f => f.focusName === 'Parts' && !f.moving)(explorerMap.lastFrame())")
    assert "not a version of it" in panel.text_content()
    assert panel.locator(".kids button").count() == 8
    page.keyboard.press("Escape")
    page.wait_for_function(f"(f => f.focus === '{SUPER}' && !f.moving)(explorerMap.lastFrame())")
