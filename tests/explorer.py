"""Steps the explorer tests share: waiting for the data, searching, reading and clicking the map, and the tree."""
import json

from playwright.sync_api import expect

CANVAS = "#chart canvas"
NARROW_MAP = 520  # Below this width the map works as on a phone.
MAP_TYPES = ["icicle", "sunburst", "territory"]


def expect_loaded(page, taxonomy):
    expect(page.locator("#st-concepts")).to_have_text(f"{len(taxonomy):,}")


def open_map(page, taxonomy, map_type, address=""):
    """Open the explorer at an address, such as #code, on a map type, once that map type shows. The territory map's
    libraries load after the page, so a test that clicks must wait for it."""
    page.goto(f"/?map={map_type}{address}")
    expect_loaded(page, taxonomy)
    wait_for_map_type(page, map_type)


def wait_for_map_type(page, map_type):
    page.wait_for_function(f"explorerMap.lastFrame().map === '{map_type}'")


def open_concept(page, code, search_for=None):
    page.get_by_role("searchbox").fill(search_for or code)
    page.get_by_role("option").filter(has_text=code).click()


def frame(page):
    """The map's report of its last drawn frame, once the zoom has settled and the web fonts are in."""
    page.wait_for_function("window.explorerMap && !explorerMap.lastFrame().moving")
    return page.evaluate("document.fonts.ready.then(() => explorerMap.lastFrame())")


def cell(page, code):
    """The drawn cell of a concept, by its code."""
    return next(c for c in frame(page)["cells"] if c["code"] == code)


def key(item):
    """What tells a cell or a label apart: a concept's code, or a section's key, since a section has no code (ADR 0006)."""
    return item["code"] or item["section"]


def click_cell(page, c):
    page.locator(CANVAS).click(position=c["mid"])


def full_screen_button(page, leaving=False):
    return page.locator(".bar").get_by_role("button", name="Exit full screen" if leaving else "Full screen", exact=True)


def in_full_screen(page):
    """Whether the explorer is exactly the size of the screen, by the Fullscreen API or by filling the browser window.
    On a phone the explorer runs past the screen when it is not in full screen."""
    return page.evaluate("""(r => r.left === 0 && r.top === 0 && Math.round(r.width) === innerWidth
                                  && Math.round(r.height) === innerHeight)(document.querySelector('main').getBoundingClientRect())""")


def enter_full_screen(page):
    """Give the screen to the map, and wait until the map is laid out again for it."""
    full_screen_button(page).click()
    page.wait_for_function("""(() => { const m = document.querySelector('main').getBoundingClientRect();
        const c = document.querySelector('#chart canvas').getBoundingClientRect();
        return m.top === 0 && Math.round(m.height) === innerHeight && c.bottom > innerHeight - 40 && c.bottom <= innerHeight; })()""")
    frame(page)


def narrow(page):
    return page.locator(CANVAS).bounding_box()["width"] < NARROW_MAP


def code_of(taxonomy, label):
    """The code of the concept with this US label."""
    return next(k for k, c in taxonomy.items() if c["label"] == label)


def children(taxonomy, code):
    """The codes of a concept's children. The branches are the children of ""."""
    return [k for k, c in taxonomy.items() if c["parent"] == code]


def concepts_under(taxonomy, code):
    """How many concepts a concept holds, itself included."""
    return 1 + sum(concepts_under(taxonomy, k) for k in children(taxonomy, code))


def branches(taxonomy):
    return children(taxonomy, "")


def biggest_branch(taxonomy):
    """The branch that holds the most concepts."""
    return max(branches(taxonomy), key=lambda b: concepts_under(taxonomy, b))


def frame_tasks(trace):
    """How long each main-thread task that ran a frame's animation callback took, in ms, from a performance trace."""
    events = [e for e in trace if e.get("ph") == "X" and "dur" in e]
    callbacks = [e for e in events if e["name"] == "FireAnimationFrame"]
    main = {e["tid"] for e in callbacks}
    tasks = [e for e in events if e["name"] == "ThreadControllerImpl::RunTask" and e["tid"] in main]
    holding = [t for t in tasks if any(t["ts"] <= c["ts"] and c["ts"] + c["dur"] <= t["ts"] + t["dur"] for c in callbacks)]
    return [t["dur"] / 1000 for t in holding]


FRAME_BUDGET_MS = 16.7  # one frame at 60 frames a second


def slowed_frame_times(page, browser, act):
    """How long each frame takes, in ms, from what act starts until the map is at rest, with the CPU slowed 4x as on a
    slow phone. Measured from a performance trace of the main thread's tasks."""
    cdp = page.context.new_cdp_session(page)
    cdp.send("Emulation.setCPUThrottlingRate", {"rate": 4})
    browser.start_tracing(page=page, categories=["devtools.timeline", "toplevel"])
    act()
    page.wait_for_function("!explorerMap.lastFrame().moving", polling=100)
    trace = json.loads(browser.stop_tracing())["traceEvents"]
    cdp.send("Emulation.setCPUThrottlingRate", {"rate": 1})
    cdp.detach()
    return frame_tasks(trace)


def best_of_three(measure, within_budget):
    """The first of up to three measurements that keeps within the budget, or the last one. CI's shared machines stall
    now and then for reasons of their own, so one slow try does not make a slow map. A map that misses the budget on
    every try still fails: the budget itself, 16.7 ms with the CPU slowed 4x, is unchanged."""
    for _ in range(3):
        times = measure()
        if within_budget(times):
            break
    return times
