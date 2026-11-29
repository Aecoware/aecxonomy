"""Steps the explorer tests share: waiting for the data, searching, reading and clicking the map, and the tree."""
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


def click_cell(page, c):
    page.locator(CANVAS).click(position=c["mid"])


def full_screen_button(page, exit=False):
    return page.locator(".bar").get_by_role("button", name="Exit full screen" if exit else "Full screen", exact=True)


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
