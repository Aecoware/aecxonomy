"""Pinch and Ctrl + wheel: a touchpad pinch follows the fingers one level at a time and settles; a wheel click with Ctrl
zooms one level; over the map neither zooms the page."""
import json

import pytest

from explorer import MAP_TYPES, biggest_branch, cell, children, click_cell, frame, frame_tasks, open_map

# Wheel events with the Ctrl key over the map, one per frame, as Chrome sends a touchpad pinch: small negative deltaY
# as the fingers spread, positive as they come together. Returns how many the page kept from zooming, and the map's
# report straight after the frame that draws the last one, before the pinch settles. The report is read outside any
# frame, since building it would make that frame look slow.
PINCH = """async ([x, y, deltas, mode]) => {
    const cv = document.querySelector('#chart canvas'), r = cv.getBoundingClientRect();
    const frame = () => new Promise(res => requestAnimationFrame(res));
    let kept = 0;
    for (const d of deltas) {
        await frame();
        const e = new WheelEvent('wheel', { deltaY: d, deltaMode: mode, ctrlKey: true, clientX: r.left + x, clientY: r.top + y,
                                            bubbles: true, cancelable: true });
        cv.dispatchEvent(e);
        kept += e.defaultPrevented;
    }
    await frame();
    await new Promise(res => setTimeout(res));
    return [kept, explorerMap.lastFrame()];
}"""


def pinch(page, at, deltas, mode=0):
    return page.evaluate(PINCH, [at["x"], at["y"], deltas, mode])


def level(n):
    """Wheel deltas for a pinch of n levels, spreading when n > 0: 60 wheel units make a level."""
    step = -3 if n > 0 else 3
    return [step] * round(abs(n) * 60 / 3)


def area(c):
    return c["w"] * c["h"]


@pytest.mark.parametrize("map_type", MAP_TYPES)
def test_spreading_moves_the_map_part_way_toward_the_concept_and_settles_by_the_halfway_rule(page, taxonomy, map_type):
    big = biggest_branch(taxonomy)
    open_map(page, taxonomy, map_type)
    start = frame(page)
    before = next(c for c in start["cells"] if c["code"] == big)
    kept, mid = pinch(page, before["mid"], level(0.3))
    assert kept == len(level(0.3))
    assert mid["moving"] and mid["focus"] is None and mid["cells"] != start["cells"]
    if map_type != "territory":  # the territory fades into the next level instead of growing the region
        assert area(next(c for c in mid["cells"] if c["code"] == big)) > area(before) * 1.05
    after = frame(page)  # a third of a level: it springs back
    assert after["focus"] is None and after["cells"] == start["cells"]

    pinch(page, before["mid"], level(0.7))
    assert frame(page)["focus"] == big


@pytest.mark.parametrize("map_type", MAP_TYPES)
def test_pinching_together_moves_toward_the_parent_and_at_the_top_nothing_moves(page, taxonomy, map_type):
    big = biggest_branch(taxonomy)
    open_map(page, taxonomy, map_type)
    click_cell(page, cell(page, big))
    focused = frame(page)
    assert focused["focus"] == big
    at = focused["cells"][0]["mid"]
    _, mid = pinch(page, at, level(-0.3))
    assert mid["moving"]
    pinch(page, at, level(-0.7))
    top = frame(page)
    assert top["focus"] is None
    _, mid = pinch(page, at, level(-0.6))
    assert not mid["moving"] and mid["cells"] == top["cells"]


@pytest.mark.parametrize("map_type", MAP_TYPES)
def test_spreading_on_the_focus_or_a_concept_without_children_moves_nothing(page, taxonomy, map_type):
    open_map(page, taxonomy, map_type)
    big = biggest_branch(taxonomy)
    click_cell(page, cell(page, big))
    f = frame(page)
    leaf = next((c for c in f["cells"] if c["code"] in children(taxonomy, big) and not children(taxonomy, c["code"])), None)
    focus_cell = next(c for c in f["cells"] if c["code"] == big)
    for at in [focus_cell["mid"]] + ([leaf["mid"]] if leaf else []):
        _, mid = pinch(page, at, level(0.6))
        assert not mid["moving"] and mid["cells"] == f["cells"]


@pytest.mark.parametrize("map_type", MAP_TYPES)
def test_pinching_past_a_whole_level_goes_on_toward_the_same_concept(page, taxonomy, map_type):
    big = biggest_branch(taxonomy)
    open_map(page, taxonomy, map_type)
    # A concept two levels down, with children of its own, drawn big enough to point at.
    deep = max((c for c in frame(page)["cells"] if c["code"] and taxonomy[c["code"]]["parent"] == big
                and children(taxonomy, c["code"])), key=area)
    pinch(page, deep["mid"], level(1.7))
    assert frame(page)["focus"] == deep["code"]


@pytest.mark.parametrize("map_type", MAP_TYPES)
@pytest.mark.parametrize("click", [(-3, 1), (-100, 0)], ids=["one line", "100 px"])
def test_one_ctrl_wheel_click_zooms_exactly_one_level_in_or_out(page, taxonomy, map_type, click):
    delta, mode = click
    big = biggest_branch(taxonomy)
    open_map(page, taxonomy, map_type)
    f = frame(page)
    # Point at a concept deeper than the branch, so one level is the branch and not further.
    deeper = max((c for c in f["cells"] if c["code"] and taxonomy[c["code"]]["parent"] == big), key=area, default=None)
    at = (deeper or next(c for c in f["cells"] if c["code"] == big))["mid"]
    kept, _ = pinch(page, at, [delta], mode)
    assert kept == 1
    assert frame(page)["focus"] == big
    pinch(page, at, [-delta], mode)
    assert frame(page)["focus"] is None


def test_over_the_map_ctrl_and_the_wheel_do_not_zoom_the_page_and_elsewhere_they_do(page, taxonomy):
    open_map(page, taxonomy, "icicle")
    elsewhere = page.evaluate("""(() => { const e = new WheelEvent('wheel', { deltaY: -3, ctrlKey: true, bubbles: true, cancelable: true });
                                         document.querySelector('header').dispatchEvent(e); return e.defaultPrevented; })()""")
    assert not elsewhere
    plain = page.evaluate("""(() => { const e = new WheelEvent('wheel', { deltaY: -3, bubbles: true, cancelable: true });
                                    document.querySelector('#chart canvas').dispatchEvent(e); return e.defaultPrevented; })()""")
    assert not plain


@pytest.mark.parametrize("map_type", MAP_TYPES)
def test_with_reduced_motion_a_pinch_zooms_one_level_at_once(page, taxonomy, map_type):
    page.emulate_media(reduced_motion="reduce")
    big = biggest_branch(taxonomy)
    open_map(page, taxonomy, map_type)
    _, after = pinch(page, cell(page, big)["mid"], level(2.5))
    assert not after["moving"] and after["focus"] == big
    assert after["zoom"]["frames"] == 1


def test_a_pinch_does_not_change_the_selection(page, taxonomy):
    # A concept in the branch the pinch zooms into, so it is still drawn, and outlined, after the zoom.
    big = biggest_branch(taxonomy)
    chosen = children(taxonomy, big)[0]
    open_map(page, taxonomy, "icicle", f"#{chosen}")
    page.locator("#crumbs").get_by_role("button", name="All branches").click()
    assert frame(page)["selected"] == chosen
    pinch(page, cell(page, big)["mid"], level(0.8))
    f = frame(page)
    assert f["focus"] == big and f["selected"] == chosen
    assert page.evaluate("location.hash") == f"#{chosen}"


# Gesture events as Safari sends them for a pinch: a start, changes with the scale so far, and an end. Chromium has no
# GestureEvent, so these are plain events with a scale. Returns whether the page kept all of them from zooming.
GESTURE = """async ([x, y, scales, touch]) => {
    const cv = document.querySelector('#chart canvas'), r = cv.getBoundingClientRect();
    if (touch) cv.dispatchEvent(new Event('touchstart'));
    const send = (type, scale) => { const e = new Event(type, { cancelable: true });
        Object.assign(e, { scale, clientX: r.left + x, clientY: r.top + y }); cv.dispatchEvent(e); return e.defaultPrevented; };
    let kept = send('gesturestart', 1);
    for (const s of scales) { await new Promise(res => requestAnimationFrame(res)); kept = send('gesturechange', s) && kept; }
    return send('gestureend', scales[scales.length - 1]) && kept;
}"""


def gesture(page, at, scales, touch=False):
    return page.evaluate(GESTURE, [at["x"], at["y"], scales, touch])


def test_safari_gesture_events_spread_to_zoom_in_and_close_to_zoom_out(page, taxonomy):
    # Checked by hand in Safari on a Mac too.
    big = biggest_branch(taxonomy)
    open_map(page, taxonomy, "icicle")
    at = cell(page, big)["mid"]
    assert gesture(page, at, [1.1, 1.25, 1.45])
    assert frame(page)["focus"] == big
    assert gesture(page, at, [0.9, 0.8, 0.7])
    assert frame(page)["focus"] is None


def test_with_reduced_motion_each_safari_pinch_zooms_one_level(page, taxonomy):
    page.emulate_media(reduced_motion="reduce")
    big = biggest_branch(taxonomy)
    open_map(page, taxonomy, "icicle")
    gesture(page, cell(page, big)["mid"], [1.2, 1.5])
    assert frame(page)["focus"] == big
    gesture(page, cell(page, big)["mid"], [0.8, 0.6])
    assert frame(page)["focus"] is None


def test_a_pinch_with_fingers_on_a_touch_screen_stays_the_page_zoom(page, taxonomy):
    big = biggest_branch(taxonomy)
    open_map(page, taxonomy, "icicle")
    assert not gesture(page, cell(page, big)["mid"], [1.2, 1.6, 2.0], touch=True)
    assert frame(page)["focus"] is None


@pytest.mark.parametrize("map_type", MAP_TYPES)
def test_each_frame_of_a_pinch_takes_at_most_16_7_ms_with_the_cpu_slowed_4x(page, browser, taxonomy, map_type):
    big = biggest_branch(taxonomy)
    # Open the branch first, so its Turtle is in and no download lands during the pinch, then go back to the top.
    open_map(page, taxonomy, map_type, f"#{big}")
    page.locator("#crumbs").get_by_role("button", name="All branches").click()
    at = cell(page, big)["mid"]
    cdp = page.context.new_cdp_session(page)
    cdp.send("Emulation.setCPUThrottlingRate", {"rate": 4})
    browser.start_tracing(page=page, categories=["devtools.timeline", "toplevel"])
    pinch(page, at, level(1.4))  # past a whole level, so the frame where the focus moves on is counted too
    page.wait_for_function("!explorerMap.lastFrame().moving", polling=100)
    trace = json.loads(browser.stop_tracing())["traceEvents"]
    cdp.send("Emulation.setCPUThrottlingRate", {"rate": 1})
    assert frame(page)["focus"] == big
    times = frame_tasks(trace)
    assert len(times) > 10
    # The territory lays out the level it heads for when the pinch starts, so one of its first frames may take longer.
    late = [i for i, t in enumerate(times) if t > 16.7]
    allowed = 1 if map_type == "territory" else 0
    assert len(late) <= allowed and all(i <= 2 for i in late), [round(t, 1) for t in times]
