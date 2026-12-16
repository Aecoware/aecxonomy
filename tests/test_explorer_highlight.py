"""Hover, filters and search on the map: what the tip says, and which cells are lit, half lit or dimmed."""
import pytest
from playwright.sync_api import expect

from explorer import (CANVAS, FRAME_BUDGET_MS, MAP_TYPES, best_of_three, biggest_branch, branches, cell, click_cell,
                      code_of, concepts_under, frame, narrow, open_map, slowed_frame_times)


def ancestors(taxonomy, code):
    """The codes above a concept, from its parent to its branch."""
    parent = taxonomy[code]["parent"]
    return [parent] + ancestors(taxonomy, parent) if parent else []


def emphasis(page):
    """Each drawn concept's emphasis, by its code."""
    return {c["code"]: c["emphasis"] for c in frame(page)["cells"] if c["code"]}


def hover(page, c):
    page.locator(CANVAS).hover(position=c["mid"])


def leave(page):
    page.mouse.move(1, 1)


def tip(page):
    return page.locator("#tip")


def filter_by(page, tag):
    page.locator("#fq .chipbtn").filter(has_text=tag).click()


def group_by(page, grouping):
    page.locator("#vseg").get_by_role("button", name=grouping).click()


def expect_filtered(page, taxonomy, matches):
    """Matches are lit, the concepts above one are half lit, and the rest are dimmed."""
    above = {a for m in matches for a in ancestors(taxonomy, m)}
    shown = emphasis(page)
    assert shown
    assert shown == {k: "full" if k in matches else "half" if k in above else "dimmed" for k in shown}


@pytest.mark.parametrize("map_type", MAP_TYPES)
def test_hovering_shows_the_tip_and_lights_the_path_and_dims_the_rest(page, taxonomy, map_type):
    big = biggest_branch(taxonomy)
    open_map(page, taxonomy, map_type)
    drawn = [c for c in frame(page)["cells"] if c["code"] and taxonomy[c["code"]]["parent"] == big]
    target = max(drawn, key=lambda c: c["w"] * c["h"])
    code, concept = target["code"], taxonomy[target["code"]]
    hover(page, target)
    expect(tip(page)).to_be_visible()
    expect(tip(page)).to_contain_text(concept["label"])
    expect(tip(page)).to_contain_text(code)
    expect(tip(page)).to_contain_text(taxonomy[big]["label"])
    under = concepts_under(taxonomy, code) - 1
    expect(tip(page)).to_contain_text(f"{under} below" if under else "no children")
    expect(tip(page)).to_contain_text(concept["primary_tag"].capitalize())
    expect(tip(page)).to_contain_text(concept["definition"][:60])
    shown = emphasis(page)
    lit = {k for k in shown if k in (code, big) or code in ancestors(taxonomy, k)}
    assert shown == {k: "full" if k in lit else "dimmed" for k in shown}
    assert "dimmed" in shown.values()

    leave(page)
    expect(tip(page)).to_be_hidden()
    assert set(emphasis(page).values()) == {"full"}


@pytest.mark.parametrize("map_type", MAP_TYPES)
def test_a_dimmed_cell_is_drawn_paler(page, taxonomy, map_type):
    open_map(page, taxonomy, map_type)
    page.locator("#colormode").get_by_role("button", name="5W1H").click()  # the stronger colours
    leaf = min((c for c in frame(page)["cells"] if c["code"] and c["fill"] and c["code"] not in branches(taxonomy)
                and c["w"] > 12 and c["h"] > 12), key=lambda c: -c["w"] * c["h"])
    paleness = lambda: page.evaluate("""([x, y]) => { const cv = document.querySelector('#chart canvas'), r = devicePixelRatio;
        const d = cv.getContext('2d').getImageData(Math.round(x * r) - 5, Math.round(y * r) - 5, 10, 10).data;
        return d.reduce((s, v, i) => i % 4 === 3 ? s : s + v, 0); }""", [leaf["mid"]["x"], leaf["mid"]["y"]])
    before = paleness()
    page.get_by_role("searchbox").fill("zzzz")  # no concept matches, so every cell dims
    assert emphasis(page)[leaf["code"]] == "dimmed"
    assert paleness() > before * 1.05
    page.get_by_role("searchbox").fill("")
    assert paleness() == pytest.approx(before, rel=0.01)  # Chromium smooths text anew once a canvas is read


def test_zooming_ends_the_hover(page, taxonomy):
    big = biggest_branch(taxonomy)
    open_map(page, taxonomy, "icicle")
    hover(page, cell(page, big))
    expect(tip(page)).to_be_visible()
    click_cell(page, cell(page, big))
    assert frame(page)["focus"] == big
    expect(tip(page)).to_be_hidden()
    assert set(emphasis(page).values()) == {"full"}


@pytest.mark.parametrize("map_type", MAP_TYPES)
@pytest.mark.parametrize("grouping", ["Kinds", "Kipling 5W1H", "Standards"])
def test_hovering_a_concept_in_several_places_lights_every_place_and_the_tip_lists_the_others(page, taxonomy, map_type, grouping):
    open_map(page, taxonomy, map_type)
    if grouping == "Standards":
        page.locator("#plug").click()
    group_by(page, grouping)
    if map_type != "territory":
        page.locator("#rings").get_by_role("button", name="3").click()
    cells = [c for c in frame(page)["cells"] if c["code"] and min(c["w"], c["h"]) > 3]
    codes = [c["code"] for c in cells]
    twice = [c for c in cells if codes.count(c["code"]) > 1]
    assert twice
    # A territory region is covered by its districts and has no colour of its own, so point at a cell that has one.
    target = max((c for c in twice if c["fill"]), key=lambda c: c["w"] * c["h"])
    hover(page, target)
    expect(tip(page)).to_contain_text(taxonomy[target["code"]]["label"])
    expect(tip(page)).to_contain_text("also under")
    places = [c["emphasis"] for c in frame(page)["cells"] if c["code"] == target["code"]]
    assert len(places) > 1 and set(places) == {"full"}
    assert "dimmed" in emphasis(page).values()


def test_the_tip_says_when_a_concept_is_shown_only_for_the_path(page, taxonomy):
    open_map(page, taxonomy, "icicle", "#kipling")
    # Under When, a branch no one tags When is there only for the concepts below it.
    page.locator(CANVAS).click(position=next(c for c in frame(page)["cells"] if c["name"] == "When")["mid"])
    path_only = next(c for c in frame(page)["cells"] if c["code"] in branches(taxonomy) and "when" not in taxonomy[c["code"]]["tags"])
    hover(page, path_only)
    expect(tip(page)).to_contain_text("path only")


def test_the_panel_previews_the_hovered_concept_and_goes_back_to_the_selected_one(page, taxonomy):
    spaces = code_of(taxonomy, "Spaces")
    open_map(page, taxonomy, "icicle", f"#{spaces}")
    page.locator("#crumbs").get_by_role("button", name="All branches").click()
    heading = page.locator("#panel").get_by_role("heading", level=2)
    big = biggest_branch(taxonomy)
    hover(page, cell(page, big))
    expect(heading).to_have_text(taxonomy[big]["label"])
    leave(page)
    expect(heading).to_have_text("Spaces")


@pytest.mark.parametrize("map_type", MAP_TYPES)
def test_on_a_touch_screen_a_tap_zooms_like_a_click_and_no_tip_shows(page, taxonomy, map_type):
    open_map(page, taxonomy, map_type)
    if not narrow(page):
        pytest.skip("checked on the phone")
    big = biggest_branch(taxonomy)
    page.locator(CANVAS).tap(position=cell(page, big)["mid"])
    f = frame(page)
    assert f["focus"] == big
    expect(tip(page)).to_be_hidden()
    assert {c["emphasis"] for c in f["cells"]} == {"full"}


@pytest.mark.parametrize("map_type", MAP_TYPES)
def test_a_tag_filter_dims_what_does_not_match_keeps_its_ancestors_half_visible_and_counts_matches(page, taxonomy, map_type):
    when = {k for k, c in taxonomy.items() if "when" in c["tags"]}
    open_map(page, taxonomy, map_type)
    filter_by(page, "When")
    expect_filtered(page, taxonomy, when)
    big = biggest_branch(taxonomy)
    hover(page, cell(page, big))
    inside = sum(1 for k in when if big == k or big in ancestors(taxonomy, k))
    # In the territory the pointer rests on a district of the branch.
    expect(tip(page)).to_contain_text("matches below" if map_type != "icicle" else f"{inside} matches below")
    leave(page)
    expect_filtered(page, taxonomy, when)
    page.get_by_role("button", name="Clear filters").click()
    assert set(emphasis(page).values()) == {"full"}


def test_a_standard_filter_dims_what_is_not_linked_to_it(page, taxonomy):
    open_map(page, taxonomy, "icicle")
    page.locator("#plug").click()
    page.locator("#fs .chipbtn").filter(has_text="IFC 4.3").click()
    shown = emphasis(page)
    assert {"full", "half", "dimmed"} == set(shown.values())
    # A concept is half lit only above a lit one.
    above = {a for k, e in shown.items() if e == "full" for a in ancestors(taxonomy, k)}
    assert {k for k in shown if k in above} <= {k for k, e in shown.items() if e != "dimmed"}


def test_a_filter_stays_on_when_the_grouping_changes(page, taxonomy):
    open_map(page, taxonomy, "icicle")
    filter_by(page, "When")
    group_by(page, "Kinds")
    assert {"full", "dimmed"} <= set(emphasis(page).values())


@pytest.mark.parametrize("map_type", MAP_TYPES)
def test_search_hits_light_up_and_picking_one_zooms_to_it_and_selects_it(page, taxonomy, map_type):
    # Judging task 3.
    code = code_of(taxonomy, "Fire compartment")
    open_map(page, taxonomy, map_type)
    page.get_by_role("searchbox").fill("fire compartment")
    shown = emphasis(page)
    up = ancestors(taxonomy, code)
    assert shown[up[-1]] == "half"
    assert all(e == "dimmed" for k, e in shown.items() if k in branches(taxonomy) and k != up[-1])
    page.get_by_role("option").filter(has_text=code).click()
    f = frame(page)
    assert f["selected"] == code
    assert {c["emphasis"] for c in f["cells"]} == {"full"}
    for a in up:
        expect(page.locator("#crumbs")).to_contain_text(taxonomy[a]["label"])


def test_the_branch_with_the_most_when_concepts_can_be_read_off_the_map(page, taxonomy):
    # Judging task 5.
    branch = lambda k: (ancestors(taxonomy, k) or [k])[-1]
    count = lambda codes: max(branches(taxonomy), key=lambda b: sum(branch(k) == b for k in codes))
    open_map(page, taxonomy, "icicle")
    page.locator("#rings").get_by_role("button", name="4").click()
    filter_by(page, "When")
    lit = [k for k, e in emphasis(page).items() if e == "full"]
    assert count(lit) == count([k for k, c in taxonomy.items() if "when" in c["tags"]])


@pytest.mark.perf
@pytest.mark.parametrize("lit_by", ["filter", "search"])
@pytest.mark.parametrize("map_type", MAP_TYPES)
def test_the_budgets_hold_with_a_filter_on_and_with_search_hits_lit(page, browser, taxonomy, map_type, lit_by):
    big = biggest_branch(taxonomy)
    open_map(page, taxonomy, map_type, f"#{big}")
    expect(page.locator("#panel pre")).to_contain_text(f"aeco:{big} ")
    if lit_by == "filter":
        filter_by(page, "When")
    else:
        page.get_by_role("searchbox").fill("fire")
        page.get_by_role("searchbox").blur()  # the hits stay lit
        expect(page.locator("#results")).to_be_hidden()

    def zoom_in():
        page.locator("#crumbs").get_by_role("button", name="All branches").click()
        target = cell(page, big)
        hover(page, target)
        times = slowed_frame_times(page, browser, lambda: click_cell(page, target))
        assert len(times) >= frame(page)["zoom"]["frames"] > 1
        return times

    times = best_of_three(zoom_in, lambda times: max(times) <= FRAME_BUDGET_MS)
    assert max(times) <= FRAME_BUDGET_MS, [round(t, 1) for t in times]
    assert "dimmed" in emphasis(page).values()
    assert page.evaluate("document.getElementsByTagName('*').length") < 1400
