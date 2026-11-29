"""Full screen: the button above the map, what full screen shows, what it keeps, and the ways out of it."""
import pytest
from playwright.sync_api import expect

from explorer import (CANVAS, MAP_TYPES, code_of, enter_full_screen, frame, full_screen_button, in_full_screen,
                      narrow, open_map, wait_for_map_type)

# A browser without the Fullscreen API, as Safari on an iPhone is.
NO_FULLSCREEN_API = """
delete Element.prototype.requestFullscreen;
delete Element.prototype.webkitRequestFullscreen;
Object.defineProperty(Document.prototype, 'fullscreenEnabled', { get: () => false });
"""


def box(page, selector):
    return page.locator(selector).bounding_box()


def map_is_in_view(page):
    top, bottom = page.evaluate("(r => [r.top, r.bottom])(document.querySelector('#chart').getBoundingClientRect())")
    return 0 <= top < page.viewport_size["height"] / 2 and bottom > 0


@pytest.mark.parametrize("map_type", MAP_TYPES)
def test_the_full_screen_button_shows_above_the_map_in_each_map_type(page, taxonomy, map_type):
    open_map(page, taxonomy, map_type)
    button = full_screen_button(page)
    expect(button).to_be_visible()
    assert box(page, "#chart")["y"] >= button.bounding_box()["y"] + button.bounding_box()["height"]
    expect(page.locator(".bar").get_by_role("button", name="Zoom out")).to_be_visible()


@pytest.mark.parametrize("map_type", MAP_TYPES)
def test_in_full_screen_the_map_fills_the_height_under_the_bar_and_keeps_what_it_showed(page, taxonomy, map_type):
    spaces = code_of(taxonomy, "Spaces")
    open_map(page, taxonomy, map_type, f"#{spaces}")
    page.locator("#colormode").get_by_role("button", name="5W1H").click()
    rings = page.locator("#rings")
    if rings.is_visible():
        rings.get_by_role("button", name="3" if narrow(page) else "2").click()
    before = frame(page)

    enter_full_screen(page)
    after = frame(page)
    viewport = page.viewport_size
    bar, canvas = box(page, ".bar"), box(page, CANVAS)
    # The map starts under the bar and runs to the foot of the screen.
    assert bar["y"] + bar["height"] <= canvas["y"] <= bar["y"] + bar["height"] + 32
    assert viewport["height"] - 32 <= canvas["y"] + canvas["height"] <= viewport["height"]
    assert {k: after[k] for k in ("map", "focus", "selected", "rings")} == {k: before[k] for k in ("map", "focus", "selected", "rings")}
    fills = {c["code"]: c["fill"] for c in before["cells"]}
    assert all(c["fill"] == fills[c["code"]] for c in after["cells"] if c["code"] in fills)
    assert after["labels"] and all(12 <= l["size"] <= 14 for l in after["labels"])
    expect(full_screen_button(page, leaving=True)).to_be_visible()


def test_in_full_screen_the_header_intro_and_footer_are_hidden_and_the_panel_shows(page, taxonomy):
    open_map(page, taxonomy, "icicle")
    enter_full_screen(page)
    # Whatever is at the top of the screen belongs to the explorer, not to the site header.
    assert page.evaluate("document.querySelector('main').contains(document.elementFromPoint(8, 8))")
    panel = box(page, "#panel")
    if narrow(page):
        assert panel["y"] >= box(page, CANVAS)["y"] + box(page, CANVAS)["height"]  # under the map, scrolled to
    else:
        assert panel["x"] >= box(page, CANVAS)["x"] + box(page, CANVAS)["width"]  # beside the map
        assert panel["y"] < page.viewport_size["height"]


@pytest.mark.parametrize("api", [True, False], ids=["fullscreen API", "no fullscreen API"])
def test_in_full_screen_what_it_hides_cannot_be_reached_with_the_keyboard(page, taxonomy, api):
    if not api:
        page.add_init_script(NO_FULLSCREEN_API)
    open_map(page, taxonomy, "icicle")
    enter_full_screen(page)
    page.keyboard.press("/")
    assert page.evaluate("document.activeElement.id") != "q"
    for _ in range(40):
        page.keyboard.press("Tab")
        assert page.evaluate("document.querySelector('main').contains(document.activeElement) || document.activeElement === document.body")
    leave(page, "the button")
    page.keyboard.press("/")
    assert page.evaluate("document.activeElement.id") == "q"


def test_changing_the_map_type_in_full_screen_keeps_full_screen_on(page, taxonomy):
    open_map(page, taxonomy, "icicle")
    enter_full_screen(page)
    page.get_by_role("group", name="Map").get_by_role("button", name="Sunburst").click()
    wait_for_map_type(page, "sunburst")
    assert in_full_screen(page)
    canvas = box(page, CANVAS)
    assert page.viewport_size["height"] - 32 <= canvas["y"] + canvas["height"] <= page.viewport_size["height"]


def leave(page, how):
    if how == "Esc":
        page.keyboard.press("Escape")
    else:
        full_screen_button(page, leaving=True).click()
    page.wait_for_function("!document.fullscreenElement && !document.querySelector('main').classList.contains('full')")


@pytest.mark.parametrize("api", [True, False], ids=["fullscreen API", "no fullscreen API"])
@pytest.mark.parametrize("how", ["Esc", "the button"])
def test_esc_and_the_button_leave_full_screen_and_the_page_comes_back_scrolled_to_the_map(page, taxonomy, api, how):
    if not api:
        page.add_init_script(NO_FULLSCREEN_API)
    open_map(page, taxonomy, "icicle")
    page.locator("#chart").scroll_into_view_if_needed()
    enter_full_screen(page)
    assert page.evaluate("!!document.fullscreenElement") == api
    leave(page, how)
    assert not in_full_screen(page)
    expect(full_screen_button(page)).to_be_visible()
    assert map_is_in_view(page)
    assert page.evaluate("getComputedStyle(document.body).overflow") != "hidden"


def test_full_screen_is_not_written_to_the_address(page, taxonomy):
    open_map(page, taxonomy, "sunburst")
    address = page.evaluate("location.href")
    enter_full_screen(page)
    assert page.evaluate("location.href") == address
    page.reload()
    wait_for_map_type(page, "sunburst")
    assert not in_full_screen(page)


def test_nothing_scrolls_sideways_at_375_px_in_or_out_of_full_screen(page, taxonomy):
    open_map(page, taxonomy, "icicle")
    if not narrow(page):
        pytest.skip("checked on the phone")
    sideways = "[document.documentElement.scrollWidth - innerWidth, (m => m.scrollWidth - m.clientWidth)(document.querySelector('main'))]"
    assert page.evaluate(sideways)[0] <= 0
    enter_full_screen(page)
    assert all(v <= 0 for v in page.evaluate(sideways))
    leave(page, "the button")
    assert page.evaluate(sideways)[0] <= 0
