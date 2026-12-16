"""The ARIA tree beside the map: what keyboard and screen-reader users get in place of the canvas (#12)."""
import pytest
from playwright.sync_api import expect

from explorer import CANVAS, MAP_TYPES, biggest_branch, branches, cell, children, click_cell, concepts_under, expect_loaded, frame, open_map

TREE = "#tree"


def focus_tree(page):
    """Tab from the last control above the map lands on the tree."""
    page.locator("#full").focus()
    page.keyboard.press("Tab")
    assert page.evaluate("document.activeElement.id") == "tree"


def items(page):
    return page.locator(f"{TREE} [role=treeitem]")


def active_item(page):
    return page.locator("#" + page.locator(TREE).get_attribute("aria-activedescendant"))


def tree_kids(page):
    """The codes of the focus's children, in the order the tree (and the map) gives them."""
    return page.eval_on_selector_all(f"{TREE} [role=group] > [role=treeitem]", "els => els.map(e => e.id.slice(3))")


def press(page, key, times=1):
    for _ in range(times):
        page.keyboard.press(key)


def name_of(taxonomy, code):
    below = concepts_under(taxonomy, code) - 1
    return f"{taxonomy[code]['label']}, {code}, {f'{below} below' if below else 'no children'}"


def test_tab_reaches_the_tree_which_lists_the_focus_and_its_children_and_rebuilds_on_a_zoom(page, taxonomy):
    page.goto("/")
    expect_loaded(page, taxonomy)
    focus_tree(page)
    top = items(page).first
    expect(top).to_have_attribute("aria-label", f"All branches, {len(taxonomy):,} below")
    expect(top).to_have_attribute("aria-expanded", "true")
    assert set(tree_kids(page)) == set(branches(taxonomy))
    big = biggest_branch(taxonomy)
    click_cell(page, cell(page, big))
    frame(page)
    expect(items(page).first).to_have_attribute("aria-label", name_of(taxonomy, big))
    assert set(tree_kids(page)) == set(children(taxonomy, big))


def test_each_item_reports_its_level_position_set_size_and_whether_it_is_collapsed(page, taxonomy):
    big = biggest_branch(taxonomy)
    open_map(page, taxonomy, "icicle", f"#{big}")
    frame(page)
    top = items(page).first
    expect(top).to_have_attribute("aria-level", "2")
    expect(top).to_have_attribute("aria-posinset", "1")
    expect(top).to_have_attribute("aria-setsize", "1")
    kids = tree_kids(page)
    rows = top.locator("[role=group] > [role=treeitem]")
    for i, code in enumerate(kids):
        row = rows.nth(i)
        expect(row).to_have_attribute("aria-level", "3")
        expect(row).to_have_attribute("aria-posinset", str(i + 1))
        expect(row).to_have_attribute("aria-setsize", str(len(kids)))
        expect(row).to_have_attribute("aria-label", name_of(taxonomy, code))
        if children(taxonomy, code):
            expect(row).to_have_attribute("aria-expanded", "false")
        else:
            assert row.get_attribute("aria-expanded") is None


@pytest.mark.parametrize("map_type", MAP_TYPES)
def test_the_keys_move_select_zoom_in_and_go_up_and_the_map_the_path_the_panel_and_the_address_follow(page, taxonomy, map_type):
    open_map(page, taxonomy, map_type)
    focus_tree(page)
    tops = tree_kids(page)
    press(page, "ArrowDown")
    expect(active_item(page)).to_have_id(f"ti-{tops[0]}")
    assert frame(page)["selected"] == tops[0]
    expect(page.locator("#panel h2")).to_have_text(taxonomy[tops[0]]["label"])
    assert page.evaluate("location.hash") == f"#{tops[0]}"
    press(page, "End")
    expect(active_item(page)).to_have_id(f"ti-{tops[-1]}")
    assert frame(page)["selected"] == tops[-1]
    press(page, "Home")
    expect(active_item(page)).to_have_id(f"ti-{tops[0]}")
    press(page, "ArrowDown")
    expect(active_item(page)).to_have_id(f"ti-{tops[1]}")
    press(page, "ArrowUp")
    expect(active_item(page)).to_have_id(f"ti-{tops[0]}")
    press(page, "ArrowUp")
    expect(active_item(page)).to_have_id("ti-root")
    # Right zooms into a branch that has a concept without children among its children.
    pick = next(b for b in tops if any(not children(taxonomy, k) for k in children(taxonomy, b)))
    press(page, "ArrowDown", tops.index(pick) + 1)
    press(page, "ArrowRight")
    assert frame(page)["focus"] == pick
    expect(page.locator("#crumbs .here")).to_have_text(taxonomy[pick]["label"])
    expect(active_item(page)).to_have_id(f"ti-{pick}")
    expect(active_item(page)).to_have_attribute("aria-expanded", "true")
    # Enter on a concept without children selects it and zooms nowhere.
    kids = tree_kids(page)
    leaf = next(k for k in kids if not children(taxonomy, k))
    press(page, "ArrowDown", kids.index(leaf) + 1)
    expect(active_item(page)).to_have_id(f"ti-{leaf}")
    press(page, "Enter")
    assert frame(page)["focus"] == pick
    assert frame(page)["selected"] == leaf
    assert page.evaluate("location.hash") == f"#{leaf}"
    expect(page.locator("#panel h2")).to_have_text(taxonomy[leaf]["label"])
    # Left goes up and keeps the place. Escape goes up too.
    press(page, "ArrowLeft")
    assert frame(page)["focus"] is None
    expect(active_item(page)).to_have_id(f"ti-{pick}")
    press(page, "ArrowRight")
    assert frame(page)["focus"] == pick
    press(page, "Escape")
    assert frame(page)["focus"] is None
    expect(page.locator("#crumbs .here")).to_have_text("All branches")


@pytest.mark.parametrize("map_type", MAP_TYPES)
def test_while_the_tree_has_focus_the_map_draws_a_ring_around_the_active_concept_and_the_tip_stays_away(page, taxonomy, map_type):
    open_map(page, taxonomy, map_type)
    assert frame(page)["ring"] is None
    focus_tree(page)
    press(page, "ArrowDown")
    first = tree_kids(page)[0]
    assert frame(page)["ring"] == first
    # A hover while the tree has focus shows no tip over the ring.
    big = biggest_branch(taxonomy)
    page.locator(CANVAS).hover(position=cell(page, big)["mid"])
    expect(page.locator("#tip")).to_be_hidden()
    page.locator("#q").focus()
    assert frame(page)["ring"] is None
    page.locator(CANVAS).hover(position=cell(page, tree_kids(page)[-1])["mid"])
    expect(page.locator("#tip")).to_be_visible()


def test_each_zoom_is_announced_once_with_the_number_of_children(page, taxonomy):
    open_map(page, taxonomy, "icicle")
    big = biggest_branch(taxonomy)
    status = page.locator("#map-status")
    expect(status).to_have_attribute("role", "status")
    expect(status).to_have_text(f"All branches: {len(branches(taxonomy))} children")
    focus_tree(page)
    # The panel is also a live region. While the tree has focus it stays quiet, so a zoom is heard once.
    expect(page.locator("#panel")).to_have_attribute("aria-live", "off")
    click_cell(page, cell(page, big))
    frame(page)
    expect(status).to_have_text(f"{taxonomy[big]['label']}: {len(children(taxonomy, big))} children")
    page.locator("#q").focus()
    expect(page.locator("#panel")).to_have_attribute("aria-live", "polite")


def test_the_canvas_is_hidden_from_assistive_technology(page, taxonomy):
    page.goto("/")
    expect_loaded(page, taxonomy)
    expect(page.locator(CANVAS)).to_have_attribute("aria-hidden", "true")


@pytest.mark.parametrize("map_type", MAP_TYPES)
def test_clicking_a_concept_on_the_map_makes_it_the_tree_s_active_item(page, taxonomy, map_type):
    open_map(page, taxonomy, map_type)
    big = biggest_branch(taxonomy)
    click_cell(page, cell(page, big))
    f = frame(page)
    assert f["focus"] == big
    # The territory shows two levels, so the click may have landed on a child of the branch and selected it.
    expected = f["selected"] if f["selected"] and taxonomy[f["selected"]]["parent"] == big else big
    expect(active_item(page)).to_have_id(f"ti-{expected}")
    kids = tree_kids(page)
    drawn = {c["code"]: c for c in f["cells"] if c["code"] in kids and min(c["w"], c["h"]) >= 12}
    target = next((k for k in kids if k in drawn and k != expected), None)
    if target is None:
        pytest.skip("no other child of the branch is big enough to click on this map")
    click_cell(page, drawn[target])
    f = frame(page)
    # On the territory the click may land on a district inside the target, which selects the district and opens the target.
    assert f["selected"] == target or taxonomy[f["selected"]]["parent"] == target
    expect(active_item(page)).to_have_id(f"ti-{f['selected']}")
    # A switch to the keyboard picks up where the pointer was.
    if f["focus"] == big:
        focus_tree(page)
        press(page, "ArrowDown")
        expect(active_item(page)).to_have_id(f"ti-{kids[min(kids.index(target) + 1, len(kids) - 1)]}")


def test_the_map_the_tree_and_the_controls_stay_usable_at_200_percent_zoom(browser, base_url, taxonomy):
    # The browser zoomed to 200% on a 1366 by 860 screen is a 683 by 430 CSS viewport.
    context = browser.new_context(base_url=base_url, viewport={"width": 683, "height": 430}, device_scale_factor=2)
    page = context.new_page()
    try:
        page.goto("/")
        expect_loaded(page, taxonomy)
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        for name in ["Icicle", "Sunburst", "Territory", "Full screen"]:
            b = page.locator(".bar").get_by_role("button", name=name, exact=True)
            expect(b).to_be_visible()
            box = b.bounding_box()
            assert box["x"] + box["width"] <= 683
        assert frame(page)["cells"]
        focus_tree(page)
        press(page, "ArrowDown")
        press(page, "ArrowRight")
        assert frame(page)["focus"] == tree_kids(page)[0] or frame(page)["focus"] in branches(taxonomy)
    finally:
        context.close()


def test_the_hint_describes_the_keys(page, taxonomy):
    page.goto("/")
    expect_loaded(page, taxonomy)
    for word in ["Tab", "Enter", "Esc"]:
        expect(page.locator("#hint-keys")).to_contain_text(word)
