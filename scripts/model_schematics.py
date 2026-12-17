"""The schematics: small 3D scenes that explain a system, not a single object.

A schematic shows the parts of a system and how they connect, inside a ghosted outline of the building or the ground it
serves. It favours clarity over realism: few parts, pipes and ducts drawn far thicker than they are, nothing to scale
beyond the storey height. Each part says what it does in the system (`role`) and links to its own concept where the
taxonomy has one.

scripts/make_models.py imports this file and adds models(kit) to its MODELS, so the schematics are built, checked and
written like every other model. The builders here use the kit's primitives through the parts they are given.

Sizes are in metres, Y is up. The usual building is 8 m wide (x), 5 m deep (z) and two storeys of 3 m, open at the
front and the right so the drawing and the viewer look into it.
"""
import math

K = None  # the kit: the module scripts/make_models.py, set by models()

GHOST = "glass"  # the material of everything that is only there to give the system a place


SCHEMATICS = []  # code, builder, created, caption, description, what the drawing shows: the tuples make_models.py wants


def schematic(code, caption, description, label, created="2026-12-17"):
    """Puts a builder on the list of schematics, with the words that go with its model."""
    def add(build):
        def built(m):
            build(m)
            settle(m)
        SCHEMATICS.append((code, built, created, caption, description, label))
        return build
    return add


def settle(m, reach=1.2):
    """Gives every part that has no `move` one of its own: along one axis only, away from the middle of the model, and
    never further than `reach`. Without it a part flies out by most of its distance from the middle, which scatters
    the small parts of a system all over the view. Parts that lie in the same direction move together."""
    boxes = []
    for part in m.parts:
        pts = [p for _, f in part.faces for p in f] + [v for _, V, T in part.meshes for t in T for v in (V[t[0]], V[t[1]], V[t[2]])]
        boxes.append(([min(p[i] for p in pts) for i in range(3)], [max(p[i] for p in pts) for i in range(3)]))
    lo = [min(b[0][i] for b in boxes) for i in range(3)]
    hi = [max(b[1][i] for b in boxes) for i in range(3)]
    for part, (a, b) in zip(m.parts, boxes):
        if part.move is not None:
            continue
        off = [(a[i] + b[i]) / 2 - (lo[i] + hi[i]) / 2 for i in range(3)]
        rel = [abs(off[i]) / max(hi[i] - lo[i], 1e-9) for i in range(3)]
        k = max(range(3), key=lambda i: rel[i])
        move = [0.0, 0.0, 0.0]
        if rel[k] > 0.12:
            move[k] = math.copysign(round(min(reach, 0.4 + 0.4 * abs(off[k])), 1), off[k])
        part.move = tuple(move)


def models(kit):
    """The list that make_models.py adds to its MODELS. The kit is that module; the builders reach its solids through K."""
    global K
    K = kit
    return list(SCHEMATICS)


# ---- Helpers that every schematic shares ----
def bx(p, mat, x, y, z, sx, sy, sz):
    """A box that stands on the point (x, y, z): sx wide, sy high, sz deep."""
    p.box(mat, x - sx / 2, x + sx / 2, y, y + sy, z - sz / 2, z + sz / 2)


def shell(m, w=8.0, d=5.0, storeys=2, h=3.0, below=0, label="Building outline", roof=True, floor=True,
          note="The building the system serves, drawn as a ghost: floors, a roof and two walls. The front and the right side are left open."):
    """The ghosted building all the schematics share. x from -w/2 to w/2, z from -d/2 to d/2, the ground floor at y = 0.
    Only the lowest floor has a thickness. The other floors, the roof and the walls are single sheets, so that little
    glass lies between the eye and the system."""
    b = m.part("building", label, note, concept="aeco-01073", move=(0, 0, 0), role="context")
    x0, x1, z0, z1, y0, y1 = -w / 2, w / 2, -d / 2, d / 2, -below * h, storeys * h
    if floor:
        b.box(GHOST, x0, x1, y0 - 0.15, y0, z0, z1)
    for i in range(1 - below, storeys + (1 if roof else 0)):
        b.poly(GHOST, [(x0, i * h, z1), (x1, i * h, z1), (x1, i * h, z0), (x0, i * h, z0)])
    b.poly(GHOST, [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0)])
    b.poly(GHOST, [(x0, y0, z1), (x0, y0, z0), (x0, y1, z0), (x0, y1, z1)])
    return b


def tank(p, mat, x, y, z, r, h, n=16):
    """An upright round tank that stands on the point (x, y, z)."""
    p.cyl(mat, (x, y, z), (x, y + h, z), r, n=n)


def cab(p, x, y, sx, sy, z=-2.5, depth=0.3, mat="paint"):
    """A cabinet on the back wall, with a dark door on its front: centred on x, its bottom at y."""
    p.box(mat, x - sx / 2, x + sx / 2, y, y + sy, z, z + depth)
    p.box("dark", x - sx / 2 + 0.07, x + sx / 2 - 0.07, y + 0.07, y + sy - 0.07, z + depth, z + depth + 0.03)


def ground(m, x0, x1, z0, z1, depth=1.5, top=0.0, label="Ground", note="The soil, drawn as a ghost so that what is buried in it shows."):
    g = m.part("ground", label, note, move=(0, 0, 0), role="context")
    g.box(GHOST, x0, x1, top - depth, top, z0, z1)
    return g


# ---- Plumbing ----
@schematic("aeco-00613", "A sanitary drainage system in a two-storey building, as a schematic.",
           "Fixtures with their traps on two floors, branch drains under each floor, a soil stack that goes on through the roof as a vent, and the building drain with a cleanout. Pipes are drawn thicker than they are.",
           "a sanitary drainage system in a ghosted building")
def s_sanitary_drainage(m):
    m.cut = (0, 0, -1, -1.2)
    z, sx = -1.9, -2.8
    fx = m.part("fixtures", "Fixtures", "A water closet and a wash basin on each floor. Waste water enters the system here.",
                concept="aeco-00615", role="source")
    traps = m.part("traps", "Traps", "A bend under each fixture that stays full of water. The water seal keeps sewer gas out of the room.", role="seal")
    branches = m.part("branch-drains", "Branch drains", "Sloping pipes under each floor. They carry the waste of the fixtures to the stack.",
                      concept="aeco-00813", role="drain")
    for y in (0, 3):
        bx(fx, "ceramic", -1.5, y, z, 0.45, 0.42, 0.7)
        bx(fx, "ceramic", -1.5, y + 0.42, z - 0.25, 0.5, 0.45, 0.2)
        bx(fx, "ceramic", 0.6, y + 0.78, z, 0.7, 0.16, 0.5)
        traps.pipe("chrome", [(0.6, y + 0.78, z), (0.6, y + 0.42, z), (0.3, y + 0.42, z), (0.3, y + 0.62, z), (0.0, y + 0.62, z)], 0.05, bend=0.1)
        branches.pipe("dark", [(0.05, y + 0.62, z), (-0.2, y + 0.62, z), (-0.2, y - 0.45, z), (sx, y - 0.6, z)], 0.08)
        branches.pipe("dark", [(-1.5, y + 0.02, z), (-1.5, y - 0.52, z)], 0.08)
    m.part("stack", "Soil stack", "The vertical pipe that collects the branch drains of every floor and drops the waste to the building drain.",
           concept="aeco-00813", role="drain").pipe("dark", [(sx, 2.4, z), (sx, -0.85, z)], 0.11)
    m.part("vent", "Stack vent", "The stack carried on up through the roof, open to the air. It lets air in behind the falling water, so the traps are not sucked dry.",
           role="vent").pipe("steel", [(sx, 2.4, z), (sx, 6.9, z)], 0.07)
    m.part("building-drain", "Building drain", "The lowest pipe, under the ground floor. It slopes out of the building to the sewer.",
           concept="aeco-00813", role="drain").pipe("dark", [(sx, -0.6, z), (sx, -0.95, z), (sx, -1.2, 3.6)], 0.13, bend=0.3)
    co = m.part("cleanout", "Cleanout", "A capped opening at grade, just outside the wall. A blocked drain is rodded through it.", role="access")
    co.pipe("dark", [(sx, -1.1, 3.0), (sx, 0.0, 3.0)], 0.09)
    co.cyl("steel", (sx, 0.0, 3.0), (sx, 0.06, 3.0), 0.14, n=12)
    shell(m)


# ---- HVAC ----
@schematic("aeco-00620", "An air distribution system in a two-storey building, as a schematic.",
           "An air handling unit on the roof, a supply main to both floors, branch ducts with variable air volume boxes and ceiling diffusers, and a return duct with grilles.",
           "an air distribution system in a ghosted building")
def s_air_distribution(m):
    m.cut = (0, 0, -1, -0.6)
    zm = -1.6
    ahu = m.part("air-handling-unit", "Air handling unit", "The machine on the roof that filters, heats or cools the air and blows it into the supply duct.",
                 concept="aeco-00817", role="source")
    ahu.box("paint", -3.6, -1.2, 6.1, 7.3, -2.2, -0.9)
    ahu.box("dark", -3.62, -3.6, 6.4, 7.0, -1.9, -1.2)
    main = m.part("supply-main", "Supply duct, main", "The large duct that drops from the unit and runs along each floor above the ceiling.", role="supply air")
    main.duct("galvanized", [(-1.6, 6.1, zm), (-1.6, 2.45, zm), (3.5, 2.45, zm)], 0.55, 0.45, up=(0, 0, 1))
    main.duct("galvanized", [(-1.35, 5.45, zm), (3.5, 5.45, zm)], 0.45, 0.55, up=(0, 1, 0))
    branch = m.part("branch-ducts", "Branch ducts", "Smaller ducts that leave the main and run out over the rooms.", role="supply air")
    vav = m.part("vav-boxes", "Variable air volume boxes", "A damper in a box on each branch. It lets through as much air as the rooms it serves need.",
                 concept="aeco-00820", role="control")
    diff = m.part("diffusers", "Diffusers", "The outlets in the ceiling. They spread the supply air into the room without a draught.",
                  concept="aeco-00971", role="terminal")
    for y in (2.45, 5.45):
        for x in (0.2, 2.7):
            branch.duct("galvanized", [(x, y, zm + 0.2), (x, y, 1.5)], 0.3, 0.25)
            bx(vav, "paint", x, y - 0.22, -0.75, 0.6, 0.44, 0.7)
            for zz in (0.3, 1.4):
                bx(diff, "aluminium", x, y - 0.33, zz, 0.6, 0.12, 0.6)
                bx(diff, "aluminium", x, y - 0.21, zz, 0.3, 0.1, 0.3)
    ret = m.part("return-duct", "Return duct", "The duct that takes the used air of each floor back up to the unit.", role="return air")
    ret.duct("galvanized", [(-3.2, 6.1, zm), (-3.2, 2.0, zm)], 0.5, 0.45, up=(0, 0, 1))
    grilles = m.part("return-grilles", "Return grilles", "Openings with fixed blades where the room air enters the return duct.", role="terminal")
    for y in (2.0, 5.0):
        grilles.box("dark", -3.5, -2.9, y, y + 0.5, zm + 0.225, zm + 0.29)
    shell(m)


# ---- Fire protection ----
@schematic("aeco-00624", "A wet-pipe sprinkler system in a two-storey building, as a schematic.",
           "A fire service main, the riser with its valves and a fire department connection, a cross main and branch lines on each floor, and the sprinkler heads.",
           "a sprinkler system in a ghosted building")
def s_sprinkler(m):
    m.cut = (0, 0, -1, -0.4)
    rx, rz = 3.3, -1.9
    m.part("water-supply", "Fire service main", "The buried pipe from the city water main. It brings the water for the sprinklers into the building.",
           concept="aeco-00813", role="source").pipe("steel", [(rx, -1.0, 4.0), (rx, -1.0, rz), (rx, 0.3, rz)], 0.12, bend=0.3)
    valve = m.part("control-valve", "Riser valves", "A control valve that shuts the system for repair, and an alarm valve that rings a bell when water starts to flow.",
                   concept="aeco-00814", role="control")
    valve.cyl("yellow", (rx, 0.5, rz), (rx, 0.95, rz), 0.2, n=16)
    valve.cyl("yellow", (rx, 0.72, rz), (rx, 0.72, rz + 0.45), 0.05, n=12)
    valve.cyl("yellow", (rx, 0.72, rz + 0.42), (rx, 0.72, rz + 0.47), 0.2, n=16)
    valve.cyl("dark", (rx, 1.25, rz), (rx, 1.6, rz), 0.17, n=16)
    m.part("riser", "System riser", "The vertical pipe that feeds every floor.", concept="aeco-00813",
           role="distribution").pipe("steel", [(rx, 0.3, rz), (rx, 5.6, rz)], 0.1)
    fdc = m.part("fire-department-connection", "Fire department connection", "Two inlets on the outside wall. The fire service pumps more water into the system through them.",
                 role="source")
    fdc.pipe("steel", [(rx, 2.0, rz), (rx + 1.1, 2.0, rz), (rx + 1.1, 0.9, rz), (rx + 1.1, 0.9, rz + 0.5)], 0.07)
    for dx in (-0.12, 0.12):
        fdc.cyl("chrome", (rx + 1.1 + dx, 0.9, rz + 0.5), (rx + 1.1 + dx, 0.9, rz + 0.7), 0.09, n=12)
    mains = m.part("cross-mains", "Cross mains", "A pipe along each floor, under the slab above. It feeds the branch lines.", concept="aeco-00813", role="distribution")
    lines = m.part("branch-lines", "Branch lines", "Small pipes across the floor that carry the sprinkler heads.", concept="aeco-00813", role="distribution")
    heads = m.part("sprinkler-heads", "Sprinkler heads", "Each head is closed by a glass bulb that bursts in the heat of a fire. Only the heads over the fire open and spray.",
                   concept="aeco-00829", role="terminal")
    for y in (2.5, 5.5):
        mains.pipe("steel", [(rx, y, rz), (-3.3, y, rz)], 0.08)
        for x in (-3.0, -1.0, 1.0):
            lines.pipe("steel", [(x, y, rz), (x, y, 1.9)], 0.05)
            for zz in (-0.9, 0.4, 1.7):
                heads.cyl("chrome", (x, y - 0.05, zz), (x, y - 0.25, zz), 0.05, n=12)
                heads.cyl("chrome", (x, y - 0.25, zz), (x, y - 0.28, zz), 0.14, n=12)
    shell(m)


# ---- Electrical ----
@schematic("aeco-00628", "Electrical service and distribution for a two-storey building, as a schematic.",
           "A utility transformer outside, buried service conductors, a meter, the main switchboard, feeders in conduit and a panelboard on each floor, with a grounding electrode.",
           "electrical service and distribution in a ghosted building")
def s_electrical_service(m):
    m.cut = (0, 0, -1, -0.8)
    z = -2.2
    tx = m.part("utility-transformer", "Utility transformer", "A transformer on a pad outside. It steps the utility's voltage down to the voltage the building uses.",
                concept="aeco-00825", role="source")
    bx(tx, "concrete", 5.6, 0, 1.2, 1.8, 0.15, 1.6)
    bx(tx, "paint", 5.6, 0.15, 1.2, 1.4, 1.3, 1.2)
    m.part("service-lateral", "Service conductors", "Cables in a buried conduit from the transformer to the building.",
           concept="aeco-01065", role="conductor").pipe("dark", [(5.6, 0.15, 0.9), (5.6, -0.7, 0.9), (5.6, -0.7, z + 0.3), (3.0, -0.7, z + 0.3), (3.0, 0.4, z + 0.3)], 0.09, bend=0.25)
    meter = m.part("meter", "Meter", "It measures the energy the building takes, for the utility's bill.", role="measurement")
    meter.box("paint", 3.25, 3.75, 1.2, 1.9, z, z + 0.25)
    meter.cyl("glass", (3.5, 1.6, z + 0.25), (3.5, 1.6, z + 0.37), 0.16, n=16)
    sb = m.part("switchboard", "Main switchboard", "The service equipment. The main breaker here can cut the whole building off, and each feeder starts at a breaker in it.",
                concept="aeco-00823", role="distribution")
    sb.box("paint", 1.0, 3.0, 0, 2.1, z, z + 0.6)
    for x in (1.5, 2.0, 2.5):
        sb.box("dark", x - 0.18, x + 0.18, 0.5, 1.7, z + 0.6, z + 0.63)
    feeders = m.part("feeders", "Feeders", "Conductors in conduit from the switchboard to the panelboard of each floor.", concept="aeco-01065", role="conductor")
    feeders.pipe("steel", [(1.3, 2.1, z + 0.3), (1.3, 2.6, z + 0.3), (-2.3, 2.6, z + 0.3), (-2.3, 4.0, z + 0.3)], 0.07)
    feeders.pipe("steel", [(1.7, 2.1, z + 0.3), (1.7, 2.35, z + 0.3), (-1.0, 2.35, z + 0.3), (-1.0, 1.9, z + 0.3)], 0.07)
    panels = m.part("panelboards", "Panelboards", "A cabinet of circuit breakers on each floor. The branch circuits of the floor start here.",
                    concept="aeco-00824", role="distribution")
    for x, y in ((-1.0, 0.9), (-2.3, 3.9)):
        panels.box("paint", x - 0.45, x + 0.45, y, y + 1.2, z, z + 0.3)
        panels.box("dark", x - 0.3, x + 0.3, y + 0.15, y + 1.05, z + 0.3, z + 0.33)
    gr = m.part("grounding-electrode", "Grounding electrode", "A rod driven into the earth and bonded to the switchboard. It ties the system to the ground.", role="protection")
    gr.pipe("chrome", [(2.8, 0.05, z + 0.75), (2.8, 0.05, z + 1.4), (2.8, -1.4, z + 1.4)], 0.035, bend=0.1)
    shell(m)


# ---- Vertical transportation ----
@schematic("aeco-00609", "A traction elevator in its hoistway, as a schematic.",
           "A car and a counterweight on guide rails, joined by hoist ropes over the sheave of a traction machine at the top, with landing doors on three floors, buffers in the pit and a controller.",
           "a traction elevator in a ghosted hoistway")
def s_elevator(m):
    m.cut = (-1, 0, 0, 0.0)
    m.poster_pull = 0.0
    top = 9.0
    car = m.part("car", "Car", "The cabin that carries people. It hangs from the hoist ropes and runs on the guide rails.", role="load")
    car.solid("paint", K.cut(K.solid_box(-0.9, 0.9, 3.05, 5.45, -0.75, 0.95), K.solid_box(-0.82, 0.82, 3.13, 5.37, -0.67, 2), K.solid_box(-2, 2, 3.13, 5.37, -0.6, 0.6)))
    car.box("steel", -0.95, 0.95, 5.45, 5.6, -0.2, 0.2)
    cw = m.part("counterweight", "Counterweight", "A stack of weights that balances the car and about half of its load, so the motor lifts only the difference.", role="balance")
    cw.box("dark", -0.6, 0.6, 5.2, 7.2, -1.2, -0.98)
    ropes = m.part("hoist-ropes", "Hoist ropes", "Steel ropes from the car, over the sheave of the machine, down to the counterweight.", role="suspension")
    for x in (-0.12, 0.0, 0.12):
        ropes.pipe("steel", [(x, 5.6, 0.0), (x, top + 0.55, 0.0)], 0.025, n=12)
        ropes.pipe("steel", [(x, top + 0.55, -1.09), (x, 7.2, -1.09)], 0.025, n=12)
    mach = m.part("machine", "Traction machine", "A motor that turns a grooved sheave. Friction between the sheave and the ropes moves the car.", role="drive")
    mach.cyl("steel", (-0.22, top + 0.55, -0.545), (0.22, top + 0.55, -0.545), 0.545, n=24, up=(0, 1, 0))
    mach.box("dark", 0.22, 1.0, top + 0.15, top + 0.95, -0.95, -0.15)
    mach.box("steel", -0.5, 1.1, top, top + 0.15, -1.2, 0.3)
    rails = m.part("guide-rails", "Guide rails", "Steel T-sections fixed to the hoistway walls. They keep the car and the counterweight on a straight path.", role="guide")
    for x in (-1.0, 1.0):
        rails.box("steel", x - 0.04, x + 0.04, -1.3, top - 0.2, 0.06, 0.14)
    for x in (-0.68, 0.68):
        rails.box("steel", x - 0.03, x + 0.03, -1.3, top - 0.2, -1.12, -1.06)
    doors = m.part("landing-doors", "Landing doors", "Sliding doors at each floor. They open only when the car stands behind them.", role="access")
    for y in (0, 3, 6):
        for x0, x1 in ((-0.65, -0.01), (0.01, 0.65)):
            doors.box("aluminium", x0, x1, y + 0.02, y + 2.1, 1.2, 1.24)
    buf = m.part("buffers", "Buffers", "Springs or oil cylinders in the pit. They stop a car or a counterweight that runs past the lowest floor.", role="safety")
    for x, zz in ((0.0, 0.1), (0.0, -1.09)):
        buf.cyl("yellow", (x, -1.5, zz), (x, -0.9, zz), 0.12, n=12)
    ctl = m.part("controller", "Controller", "The cabinet that answers the calls and tells the machine where to stop.", role="control")
    ctl.box("paint", -1.1, -0.6, top + 0.15, top + 1.5, -1.25, -0.85)
    way = m.part("hoistway", "Hoistway", "The shaft the car travels in, with a pit below the lowest floor. Three floors are drawn as a ghost.",
                 concept="aeco-00550", move=(0, 0, 0), role="context")
    way.solid(GHOST, K.cut(K.solid_box(-1.35, 1.35, -1.5, top, -1.4, 1.35), K.solid_box(-1.2, 1.2, -1.35, top + 1, -1.25, 1.2),
                           *[K.solid_box(-0.7, 0.7, y, y + 2.15, 1.0, 2.0) for y in (0, 3, 6)]))
    for y in (0, 3, 6):
        way.box(GHOST, -2.2, 2.2, y - 0.15, y, 1.35, 3.2)


# ---- Plumbing, the rest ----
def basin(p, x, fl, z=-2.2):
    p.box("ceramic", x - 0.35, x + 0.35, fl + 0.78, fl + 0.94, z - 0.25, z + 0.25)


def closet(p, x, fl, z=-1.9):
    bx(p, "ceramic", x, fl, z, 0.45, 0.42, 0.7)
    bx(p, "ceramic", x, fl + 0.42, z - 0.35, 0.5, 0.45, 0.2)


@schematic("aeco-00612", "A domestic water system in a two-storey building, as a schematic.",
           "A buried water service with a meter and a main shutoff valve, cold-water piping to every fixture, a water heater, and hot-water piping to the wash basins.",
           "a domestic water system in a ghosted building")
def s_domestic_water(m):
    m.cut = (0, 0, -1, -1.0)
    zc, zh = -2.3, -2.05
    m.part("water-service", "Water service", "The buried pipe from the city water main into the building.", concept="aeco-00813",
           move=(0.6, -0.6, 0.8), role="source").pipe("steel", [(3.3, -1.0, 4.0), (3.3, -1.0, zc), (3.3, 0.25, zc)], 0.09, bend=0.25)
    mv = m.part("meter-and-valve", "Meter and main shutoff valve", "The meter counts the water the building takes. The valve above it shuts off the whole building.",
                concept="aeco-00814", move=(1.2, 0, 0), role="control")
    mv.cyl("chrome", (3.3, 0.25, zc), (3.3, 0.5, zc), 0.17, n=16)
    mv.cyl("yellow", (3.3, 0.62, zc), (3.3, 0.82, zc), 0.13, n=16)
    mv.box("yellow", 3.26, 3.34, 0.69, 0.75, zc, zc + 0.45)
    cold = m.part("cold-water-piping", "Cold-water piping", "A riser and a branch along each floor. They bring cold water to every fixture and to the water heater.",
                  concept="aeco-00813", role="distribution")
    hot = m.part("hot-water-piping", "Hot-water piping", "Pipes from the top of the water heater to the fixtures that use hot water.", concept="aeco-00813", role="distribution")
    fx = m.part("fixtures", "Fixtures", "Wash basins and water closets. The water is used here.", concept="aeco-00615", role="terminal")
    cold.pipe("steel", [(3.3, 0.25, zc), (3.3, 4.2, zc), (-2.9, 4.2, zc)], 0.06)
    cold.pipe("steel", [(3.3, 1.2, zc), (-2.9, 1.2, zc)], 0.06)
    cold.pipe("steel", [(2.75, 1.2, zc), (2.75, 1.2, -1.4), (2.5, 1.2, -1.4)], 0.06)
    hot.pipe("dark", [(2.2, 1.5, -1.4), (2.2, 1.9, -1.4), (2.2, 1.9, zh), (2.2, 4.4, zh), (-2.9, 4.4, zh)], 0.06)
    hot.pipe("dark", [(2.2, 1.9, zh), (1.6, 1.9, zh), (1.6, 1.4, zh), (-2.9, 1.4, zh)], 0.06)
    for fl in (0, 3):
        for x in (-2.6, -1.0):
            basin(fx, x, fl)
            cold.pipe("steel", [(x - 0.14, fl + 1.2, zc), (x - 0.14, fl + 0.94, zc)], 0.04)
            hot.pipe("dark", [(x + 0.14, fl + 1.4, zh), (x + 0.14, fl + 0.94, zh)], 0.04)
        closet(fx, 0.6, fl)
        cold.pipe("steel", [(0.6, fl + 1.2, zc), (0.6, fl + 0.87, zc)], 0.04)
    wh = m.part("water-heater", "Water heater", "A tank that heats water and keeps it hot until a tap is opened.", concept="aeco-00812", move=(0, 0, 1.5), role="equipment")
    tank(wh, "paint", 2.2, 0, -1.4, 0.35, 1.5)
    shell(m)


@schematic("aeco-00614", "A storm drainage system on a flat-roofed building, as a schematic.",
           "Roof drains at the low points of the roof, leaders under the roof, a conductor down through the building, the building storm drain below the ground floor, and an overflow scupper through the parapet.",
           "a storm drainage system in a ghosted building")
def s_storm_drainage(m):
    m.cut = (0, 0, -1, -0.6)
    z = -1.6
    drains = m.part("roof-drains", "Roof drains", "A bowl with a strainer dome at each low point of the roof. Rain water leaves the roof here.", move=(0, 1.0, 0), role="inlet")
    for x in (-2.0, 2.0):
        drains.cyl("dark", (x, 5.95, 0), (x, 6.02, 0), 0.3, n=16)
        drains.cyl("steel", (x, 6.02, 0), (x, 6.2, 0), 0.2, r1=0.1, n=12)
    lead = m.part("leaders", "Horizontal leaders", "Pipes under the roof that carry the water from the roof drains to the conductor.", concept="aeco-00813", role="drain")
    lead.pipe("steel", [(-2.0, 5.95, 0), (-2.0, 5.55, 0), (-2.0, 5.5, z), (3.2, 5.4, z)], 0.09)
    lead.pipe("steel", [(2.0, 5.95, 0), (2.0, 5.55, 0), (2.0, 5.45, z)], 0.09)
    m.part("conductor", "Conductor", "The vertical pipe inside the building that takes the rain water down.", concept="aeco-00813",
           role="drain").pipe("steel", [(3.2, 5.4, z), (3.2, -0.9, z)], 0.11)
    m.part("storm-drain", "Building storm drain", "The buried pipe under the ground floor. It slopes out of the building to the storm sewer.",
           concept="aeco-00813", move=(0.6, -0.8, 0.8), role="drain").pipe("dark", [(3.2, -0.6, z), (3.2, -1.0, z), (3.2, -1.25, 3.8)], 0.13, bend=0.3)
    par = m.part("parapet", "Parapet", "The low wall around the roof. It holds the water on the roof until the drains take it.", move=(0, 1.6, 0), role="enclosure")
    par.solid("concrete", K.cut(K.solid_box(-4.15, 4.15, 6.0, 6.6, -2.65, 2.65), K.solid_box(-4.0, 4.0, 5.9, 7, -2.5, 2.5), K.solid_box(3.9, 4.3, 6.1, 6.3, 0.9, 1.5)))
    sc = m.part("overflow-scupper", "Overflow scupper", "An opening through the parapet, a little above the roof. If a drain blocks, the water spills out here before it gets deep enough to overload the roof.",
                move=(1.2, 0.4, 0), role="overflow")
    sc.solid("steel", K.cut(K.solid_box(4.0, 4.6, 6.07, 6.33, 0.87, 1.53), K.solid_box(3.9, 4.7, 6.1, 6.3, 0.9, 1.5)))
    shell(m)


@schematic("aeco-00615", "The plumbing fixtures of a restroom, as a schematic.",
           "A water closet, a urinal, two wash basins in a counter, a service sink and a floor drain, each with the supply stop and the waste outlet that join it to the piping.",
           "the plumbing fixtures of a restroom")
def s_plumbing_fixtures(m):
    wc = m.part("water-closet", "Water closet", "A bowl that is flushed with water, with a trap inside it.", concept="aeco-00810", role="fixture")
    closet(wc, -2.2, 0, -1.4)
    ur = m.part("urinal", "Urinal", "A wall-hung bowl with a flush valve above it.", role="fixture")
    ur.box("ceramic", -1.25, -0.75, 0.45, 1.15, -2.0, -1.7)
    ur.cyl("chrome", (-1.0, 1.15, -1.9), (-1.0, 1.5, -1.9), 0.05, n=12)
    wb = m.part("wash-basins", "Wash basins", "Two basins set in a counter, each with a faucet.", concept="aeco-00811", role="fixture")
    wb.solid("ceramic", K.cut(K.solid_box(0.2, 2.2, 0.75, 0.9, -2.0, -1.4), K.solid_box(0.45, 0.95, 0.8, 1, -1.9, -1.5), K.solid_box(1.45, 1.95, 0.8, 1, -1.9, -1.5)))
    for x in (0.7, 1.7):
        wb.pipe("chrome", [(x, 0.9, -1.95), (x, 1.12, -1.95), (x, 1.12, -1.75)], 0.03, bend=0.06)
    sink = m.part("service-sink", "Service sink", "A deep floor-level sink for filling and emptying mop buckets.", role="fixture")
    sink.solid("ceramic", K.cut(K.solid_box(1.9, 2.7, 0, 0.35, 0.6, 1.4), K.solid_box(1.98, 2.62, 0.08, 1, 0.68, 1.32)))
    sink.pipe("chrome", [(2.95, 0.9, 1.0), (2.6, 0.9, 1.0), (2.6, 0.75, 1.0)], 0.03, bend=0.06)
    fd = m.part("floor-drain", "Floor drain", "A grate in the floor at the low point. It takes water spilled on the floor.", role="fixture")
    fd.cyl("steel", (-0.3, 0.0, 0.2), (-0.3, 0.03, 0.2), 0.18, n=16)
    st = m.part("supply-stops", "Supply stops", "A small valve on the water pipe at each fixture. It shuts off that fixture alone for repair.", concept="aeco-00814", role="connection")
    for x, y, z in ((-2.45, 0.25, -1.95), (-1.0, 1.5, -1.95), (0.55, 0.55, -1.95), (0.85, 0.55, -1.95), (1.55, 0.55, -1.95), (1.85, 0.55, -1.95)):
        st.cyl("chrome", (x, y, z - 0.05), (x, y, z + 0.07), 0.05, n=12)
    waste = m.part("waste-outlets", "Waste outlets and traps", "The pipe that leaves each fixture, with a trap that holds a water seal against sewer gas.", concept="aeco-00813", role="connection")
    for x in (0.7, 1.7):
        waste.pipe("chrome", [(x, 0.75, -1.7), (x, 0.42, -1.7), (x, 0.42, -1.95), (x, 0.58, -1.95)], 0.045, bend=0.09)
    waste.pipe("chrome", [(-1.0, 0.45, -1.85), (-1.0, 0.3, -1.85), (-1.0, 0.3, -2.0)], 0.045, bend=0.09)
    b = m.part("room", "Restroom", "The room, drawn as a ghost: a floor and two walls.", concept="aeco-00553", move=(0, 0, 0), role="context")
    b.box(GHOST, -3, 3, -0.15, 0, -2, 2)
    b.poly(GHOST, [(-3, 0, -2), (3, 0, -2), (3, 2.7, -2), (-3, 2.7, -2)])
    b.poly(GHOST, [(3, 0, -2), (3, 0, 2), (3, 2.7, 2), (3, 2.7, -2)][::-1])


@schematic("aeco-00616", "A fuel gas system in a two-storey building, as a schematic.",
           "A buried gas service, the meter and pressure regulator on the outside wall, a main shutoff valve, gas piping to a boiler, a water heater and a range, each behind its own shutoff valve, and the flue that takes the burnt gas out above the roof.",
           "a fuel gas system in a ghosted building")
def s_fuel_gas(m):
    m.cut = (0, 0, -1, -0.9)
    z = -2.2
    m.part("gas-service", "Gas service", "The buried pipe from the gas main in the street to the meter.", concept="aeco-00813",
           move=(0.8, -0.6, 0.5), role="source").pipe("yellow", [(4.5, -0.9, 4.0), (4.5, -0.9, z), (4.5, 0.6, z)], 0.07, bend=0.2)
    mr = m.part("meter-and-regulator", "Meter and regulator", "On the outside wall. The regulator lowers the pressure of the main to the pressure the appliances need; the meter counts the gas.",
                move=(1.2, 0, 0), role="control")
    mr.cyl("steel", (4.5, 0.6, z), (4.5, 0.85, z), 0.15, r1=0.08, n=12)
    mr.box("paint", 4.2, 4.8, 1.0, 1.6, z - 0.2, z + 0.2)
    piping = m.part("gas-piping", "Gas piping", "Steel pipe from the meter to every appliance.", concept="aeco-00813", role="distribution")
    piping.pipe("yellow", [(4.5, 0.85, z), (4.5, 1.0, z)], 0.05)
    piping.pipe("yellow", [(4.5, 1.6, z), (4.5, 2.5, z), (-2.6, 2.5, z), (-2.6, 3.9, z)], 0.05)
    piping.pipe("yellow", [(2.6, 2.5, z), (2.6, 1.7, z)], 0.05)
    piping.pipe("yellow", [(0.9, 2.5, z), (0.9, 1.5, z)], 0.05)
    m.part("main-shutoff", "Main shutoff valve", "One valve just inside the wall. It cuts the gas to the whole building.", concept="aeco-00814",
           role="control").cyl("dark", (3.55, 2.5, z), (3.85, 2.5, z), 0.11, n=12)
    v = m.part("appliance-valves", "Appliance shutoff valves", "A valve on the pipe at each appliance, so that one appliance can be taken out without shutting the rest.",
               concept="aeco-00814", role="control")
    for x, y in ((2.6, 1.75), (0.9, 1.6), (-2.6, 3.75)):
        v.cyl("dark", (x, y, z), (x, y + 0.18, z), 0.09, n=12)
    ap = m.part("appliances", "Gas appliances", "A boiler, a water heater and, upstairs, a kitchen range. They burn the gas.", role="terminal")
    ap.box("paint", 2.1, 3.1, 0, 1.7, -2.4, -1.5)
    tank(ap, "paint", 0.9, 0, -1.95, 0.35, 1.5)
    ap.box("paint", -3.0, -2.2, 3.0, 3.9, -2.4, -1.7)
    flue = m.part("flue", "Flue", "A metal chimney. It carries the burnt gas of the boiler and the water heater out above the roof.", move=(0, 1.2, 0.6), role="exhaust")
    flue.pipe("galvanized", [(2.3, 1.7, -1.75), (2.3, 2.15, -1.75), (1.7, 2.15, -1.75), (1.7, 7.0, -1.75)], 0.1)
    flue.pipe("galvanized", [(0.9, 1.5, -1.9), (0.9, 2.15, -1.9), (1.6, 2.15, -1.8)], 0.07)
    flue.cyl("galvanized", (1.7, 7.0, -1.75), (1.7, 7.15, -1.75), 0.2, n=12)
    shell(m)


@schematic("aeco-00617", "A medical gas system for a patient floor, as a schematic.",
           "A manifold of oxygen cylinders, the main line and a riser, a zone valve box and an area alarm panel in the corridor, and the station outlets on the wall at each bed.",
           "a medical gas system in a ghosted building")
def s_medical_gas(m):
    m.cut = (0, 0, -1, -0.9)
    z = -2.3
    src = m.part("source", "Source manifold", "Two banks of gas cylinders. When one bank runs empty, the manifold changes over to the other.", move=(0, 0, 1.2), role="source")
    for i in range(6):
        tank(src, "steel", 1.4 + 0.33 * i + (0.3 if i > 2 else 0), 0, -2.1, 0.13, 1.4, n=12)
    src.pipe("chrome", [(1.4, 1.4, -2.1), (1.4, 1.7, -2.1), (3.35, 1.7, -2.1), (3.35, 1.4, -2.1)], 0.035, bend=0.08)
    src.box("paint", 2.1, 2.6, 1.75, 2.2, -2.4, -2.1)
    m.part("main-and-riser", "Main line and riser", "Copper pipe, cleaned for oxygen, from the source up to the patient floor.", concept="aeco-00813",
           role="distribution").pipe("chrome", [(2.35, 2.2, z), (2.35, 5.4, z), (0.3, 5.4, z)], 0.05)
    zv = m.part("zone-valve-box", "Zone valve box", "A valve behind a window in the corridor wall. Staff can shut off the gas to one group of rooms in a fire.",
                concept="aeco-00814", role="control")
    zv.box("paint", -0.3, 0.3, 4.2, 4.8, -2.5, -2.2)
    zv.box("glass", -0.22, 0.22, 4.28, 4.72, -2.2, -2.17)
    al = m.part("area-alarm", "Area alarm panel", "It watches the pressure in the pipe after the zone valve and sounds at the nurse station when the pressure is too high or too low.",
                role="monitoring")
    cab(al, 0.95, 4.3, 0.5, 0.4, depth=0.12)
    br = m.part("branch-piping", "Branch piping", "Pipe from the zone valve to the outlets of each room.", concept="aeco-00813", role="distribution")
    br.pipe("chrome", [(0.3, 5.4, z), (0.0, 5.4, z), (0.0, 4.8, z)], 0.05)
    br.pipe("chrome", [(-0.3, 4.5, z), (-3.4, 4.5, z)], 0.05)
    out = m.part("station-outlets", "Station outlets", "The sockets on the wall at the head of each bed. A hose or a flowmeter plugs in, and each gas has its own shape of plug.", role="terminal")
    beds = m.part("beds", "Beds", "Two patient beds, drawn as a ghost to show where the outlets are.", move=(0, 0, 0), role="context")
    for x in (-3.0, -1.6):
        out.box("paint", x - 0.3, x + 0.3, 4.3, 4.7, -2.5, -2.38)
        for dx in (-0.15, 0.15):
            out.cyl("dark", (x + dx, 4.5, -2.38), (x + dx, 4.5, -2.33), 0.07, n=12)
        beds.box(GHOST, x - 0.45, x + 0.45, 3.4, 3.6, -2.3, -0.3)
    shell(m)


@schematic("aeco-00461", "The plumbing systems of a two-storey building, as a schematic.",
           "One part for each system: the domestic water piping with the water heater, the sanitary drainage with its vent, the storm drainage from the roof, the fuel gas piping, and the fixtures they serve.",
           "the plumbing systems of a ghosted building")
def s_plumbing_systems(m):
    m.cut = (0, 0, -1, -0.9)
    z = -2.2
    fx = m.part("fixtures", "Plumbing fixtures", "Wash basins and water closets. Water is used here and becomes waste.", concept="aeco-00615", role="terminal")
    water = m.part("domestic-water", "Domestic water system", "It brings drinking water in from the city main, heats part of it and takes both to the fixtures.",
                   concept="aeco-00612", role="supply")
    drain = m.part("sanitary-drainage", "Sanitary drainage system", "It takes the waste of the fixtures down a stack and out to the sewer. The top of the stack is a vent through the roof.",
                   concept="aeco-00613", role="drainage")
    water.pipe("steel", [(1.6, -1.0, 4.0), (1.6, -1.0, -2.35), (1.6, 4.25, -2.35), (-2.0, 4.25, -2.35)], 0.07, bend=0.2)
    water.pipe("steel", [(1.6, 1.25, -2.35), (-2.0, 1.25, -2.35)], 0.07)
    tank(water, "paint", 2.4, 0, -1.9, 0.33, 1.4)
    water.pipe("steel", [(1.6, 0.5, -2.35), (2.4, 0.5, -2.35), (2.4, 0.5, -2.2)], 0.05)
    drain.pipe("dark", [(-3.3, 6.9, z), (-3.3, -0.9, z), (-3.3, -1.2, 3.8)], 0.11, bend=0.3)
    for fl in (0, 3):
        basin(fx, -0.6, fl)
        closet(fx, -2.0, fl, z=-1.95)
        water.pipe("steel", [(-0.6, fl + 1.25, -2.35), (-0.6, fl + 0.94, -2.35)], 0.04)
        water.pipe("steel", [(-2.0, fl + 1.25, -2.35), (-2.0, fl + 0.87, -2.35)], 0.04)
        drain.pipe("dark", [(-0.6, fl + 0.78, -2.1), (-0.6, fl - 0.4, -2.1), (-3.3, fl - 0.55, z)], 0.07)
        drain.pipe("dark", [(-2.0, fl + 0.02, -2.1), (-2.0, fl - 0.47, -2.1)], 0.07)
    storm = m.part("storm-drainage", "Storm drainage system", "It takes rain water from the roof drain down a conductor and out to the storm sewer, apart from the sanitary waste.",
                   concept="aeco-00614", role="drainage")
    storm.cyl("steel", (3.0, 6.0, 0.5), (3.0, 6.2, 0.5), 0.22, r1=0.1, n=12)
    storm.pipe("galvanized", [(3.0, 6.0, 0.5), (3.0, 5.5, 0.5), (3.4, 5.4, z), (3.4, -0.9, z), (3.4, -1.2, 3.8)], 0.1, bend=0.25)
    gas = m.part("fuel-gas", "Fuel gas system", "It brings gas from the meter on the outside wall to the water heater.", concept="aeco-00616", role="supply")
    gas.box("paint", 4.25, 4.75, 0.9, 1.5, -2.0, -1.6)
    gas.pipe("yellow", [(4.5, -0.9, 3.0), (4.5, -0.9, -1.8), (4.5, 0.9, -1.8)], 0.05, bend=0.15)
    gas.pipe("yellow", [(4.5, 1.5, -1.8), (4.5, 1.9, -1.8), (2.4, 1.9, -1.8), (2.4, 1.4, -1.8)], 0.05)
    shell(m)


# ---- HVAC, the rest ----
def radiator(p, x, fl, z=-2.3):
    p.box("paint", x - 0.6, x + 0.6, fl + 0.2, fl + 0.8, z - 0.08, z + 0.08)


@schematic("aeco-00618", "A hot-water heating system in a two-storey building, as a schematic.",
           "A boiler with its flue, a circulating pump and an expansion tank, supply and return piping, and radiators on both floors.",
           "a hot-water heating system in a ghosted building")
def s_heating(m):
    m.cut = (0, 0, -1, -0.9)
    zs, zr = -2.3, -2.05
    boiler = m.part("boiler", "Boiler", "It burns fuel and heats the water of the system.", concept="aeco-00816", move=(0, 0, 1.5), role="source")
    boiler.box("paint", 2.2, 3.4, 0, 1.6, -2.3, -1.2)
    m.part("flue", "Flue", "It carries the burnt gas of the boiler out above the roof.", move=(0.8, 1.0, 0),
           role="exhaust").pipe("galvanized", [(3.1, 1.6, -1.6), (3.1, 7.0, -1.6)], 0.12)
    pump = m.part("pump", "Circulating pump", "It pushes the hot water round the loop: out to the radiators and back to the boiler.", concept="aeco-00970", role="mover")
    pump.cyl("dark", (1.45, 2.0, zs - 0.12), (1.45, 2.0, zs + 0.3), 0.17, n=14)
    exp = m.part("expansion-tank", "Expansion tank", "Water swells when it is heated. The tank takes up the extra volume so the pressure stays steady.", role="protection")
    exp.cyl("steel", (0.6, 1.2, -2.0), (0.6, 1.9, -2.0), 0.25, n=14)
    exp.pipe("steel", [(0.6, 1.9, -2.0), (0.6, 2.0, -2.0), (0.6, 2.0, zs)], 0.04, bend=0.06)
    sup = m.part("supply-piping", "Supply piping", "Pipes that take the hot water from the boiler to each radiator.", concept="aeco-00813", role="supply")
    ret = m.part("return-piping", "Return piping", "Pipes that bring the cooled water back to the boiler to be heated again.", concept="aeco-00813", role="return")
    rad = m.part("radiators", "Radiators", "They give the heat of the water to the rooms.", role="terminal")
    sup.pipe("steel", [(2.5, 1.6, zs), (2.5, 2.0, zs), (-3.5, 2.0, zs), (-3.5, 3.6, zs)], 0.06)
    ret.pipe("dark", [(2.9, 1.6, zr), (2.9, 2.3, zr), (-3.2, 2.3, zr), (-3.2, 3.3, zr)], 0.06)
    sup.pipe("steel", [(-3.5, 3.6, zs), (0.6, 3.6, zs)], 0.06)
    ret.pipe("dark", [(-3.2, 3.3, zr), (1.0, 3.3, zr)], 0.06)
    for x in (-2.4, -0.2):
        for fl in (0, 3):
            radiator(rad, x, fl, z=-1.8)
            top = 2.0 if fl == 0 else 3.6
            sup.pipe("steel", [(x - 0.5, top, zs), (x - 0.5, fl + 0.7, zs), (x - 0.5, fl + 0.7, -1.88)], 0.04, bend=0.08)
            bot = 2.3 if fl == 0 else 3.3
            ret.pipe("dark", [(x + 0.5, bot, zr), (x + 0.5, fl + 0.3, zr), (x + 0.5, fl + 0.3, -1.88)], 0.04, bend=0.08)
    shell(m)


@schematic("aeco-00619", "A chilled-water cooling system in a two-storey building, as a schematic.",
           "A chiller, a cooling tower on the roof joined to it by condenser-water piping, chilled-water piping with a pump, and fan coil units on both floors.",
           "a chilled-water cooling system in a ghosted building")
def s_cooling(m):
    m.cut = (0, 0, -1, -0.9)
    z = -2.2
    ch = m.part("chiller", "Chiller", "A refrigeration machine. It takes heat out of the chilled water and gives it to the condenser water.",
                concept="aeco-00815", move=(0, 0, 1.5), role="source")
    ch.box("paint", 1.6, 3.6, 0.15, 0.5, -2.2, -1.0)
    ch.cyl("steel", (1.7, 0.85, -1.9), (3.5, 0.85, -1.9), 0.33, n=16)
    ch.cyl("steel", (1.7, 0.85, -1.25), (3.5, 0.85, -1.25), 0.33, n=16)
    ch.box("dark", 2.3, 2.9, 1.15, 1.6, -1.9, -1.3)
    ct = m.part("cooling-tower", "Cooling tower", "On the roof. It cools the condenser water by evaporating a little of it into the outside air.",
                concept="aeco-00822", move=(0, 1.4, 0), role="heat rejection")
    ct.box("paint", 1.8, 3.6, 6.0, 7.5, -2.2, -0.6)
    ct.cyl("dark", (2.7, 7.5, -1.4), (2.7, 7.8, -1.4), 0.55, n=20)
    cw = m.part("condenser-water-piping", "Condenser-water piping", "A loop between the chiller and the cooling tower. It carries the heat up to the roof.",
                concept="aeco-00813", move=(1.0, 0, 0), role="heat rejection")
    cw.pipe("galvanized", [(3.6, 0.85, -1.9), (3.85, 0.85, -1.9), (3.85, 6.6, -1.9), (3.6, 6.6, -1.9)], 0.08)
    cw.pipe("galvanized", [(3.6, 0.85, -1.25), (3.85, 0.85, -1.25), (3.85, 6.3, -1.25), (3.6, 6.3, -1.25)], 0.08)
    chw = m.part("chilled-water-piping", "Chilled-water piping", "A supply pipe and a return pipe from the chiller to every fan coil unit.", concept="aeco-00813", role="distribution")
    chw.pipe("steel", [(1.7, 0.85, -1.9), (1.2, 0.85, -1.9), (1.2, 0.85, z), (1.2, 5.3, z), (-2.6, 5.3, z)], 0.06)
    chw.pipe("steel", [(1.7, 0.85, -1.25), (0.8, 0.85, -1.25), (0.8, 0.85, z), (0.8, 5.05, z), (-2.6, 5.05, z)], 0.06)
    chw.pipe("steel", [(1.2, 2.3, z), (-2.6, 2.3, z)], 0.06)
    chw.pipe("steel", [(0.8, 2.05, z), (-2.6, 2.05, z)], 0.06)
    pump = m.part("pump", "Chilled-water pump", "It moves the chilled water round its loop.", concept="aeco-00970", role="mover")
    pump.cyl("dark", (1.2, 1.5, z - 0.15), (1.2, 1.5, z + 0.35), 0.17, n=14)
    fcu = m.part("fan-coil-units", "Fan coil units", "A small fan and a coil above the ceiling of each room. The fan blows room air over the cold coil.",
                 concept="aeco-00819", role="terminal")
    for y in (1.95, 4.95):
        for x in (-2.6, -0.8):
            fcu.box("paint", x - 0.5, x + 0.5, y, y + 0.45, -2.1, -1.2)
            fcu.box("dark", x - 0.4, x + 0.4, y + 0.08, y + 0.37, -1.2, -1.17)
    shell(m)


@schematic("aeco-00621", "An exhaust system in a two-storey building, as a schematic.",
           "Exhaust grilles in the restrooms and a hood over a kitchen range, branch ducts, a riser, and a fan on the roof that draws the air out.",
           "an exhaust system in a ghosted building")
def s_exhaust(m):
    m.cut = (0, 0, -1, -0.6)
    z = -1.7
    gr = m.part("exhaust-grilles", "Exhaust grilles", "Openings in the ceiling of each restroom. Stale, damp air is drawn in here.", role="inlet")
    hood = m.part("kitchen-hood", "Kitchen hood", "A canopy over the range. It catches the heat, smoke and grease that rise from cooking.", role="inlet")
    hood.solid("galvanized", K.cut(K.solid_box(1.6, 3.2, 1.9, 2.4, -2.4, -1.4), K.solid_box(1.66, 3.14, 1.8, 2.34, -2.34, -1.46)))
    rng = m.part("range", "Range", "The cooking range, drawn as a ghost.", move=(0, 0, 0), role="context")
    rng.box(GHOST, 1.8, 3.0, 0, 0.9, -2.4, -1.6)
    br = m.part("branch-ducts", "Branch ducts", "Ducts above each ceiling, from the grilles and the hood to the riser.", role="exhaust air")
    for y in (2.5, 5.5):
        br.duct("galvanized", [(-3.2, y, z), (0.0, y, z)], 0.35, 0.3)
        for x in (-3.0, -1.6):
            bx(gr, "dark", x, y - 0.3, z, 0.45, 0.06, 0.45)
            br.duct("galvanized", [(x, y - 0.24, z), (x, y - 0.1, z)], 0.3, 0.3, up=(0, 0, 1))
    br.duct("galvanized", [(2.4, 2.4, -1.9), (2.4, 2.7, -1.9), (0.3, 2.7, -1.9)], 0.4, 0.35, up=(0, 0, 1))
    m.part("riser", "Exhaust riser", "The vertical duct that collects the branches and goes up through the roof.", move=(0, 0, 1.2),
           role="exhaust air").duct("galvanized", [(0.15, 2.2, z - 0.1), (0.15, 6.1, z - 0.1)], 0.6, 0.6, up=(0, 0, 1))
    fan = m.part("exhaust-fan", "Roof exhaust fan", "A fan under a weather hood on the roof. It pulls the air up the riser and throws it clear of the building.",
                 move=(0, 1.2, 0), role="mover")
    fan.box("galvanized", -0.35, 0.65, 6.0, 6.3, -2.3, -1.3)
    fan.cyl("paint", (0.15, 6.3, -1.8), (0.15, 6.6, -1.8), 0.4, n=20)
    fan.cyl("paint", (0.15, 6.6, -1.8), (0.15, 6.85, -1.8), 0.7, r1=0.5, n=20)
    lv = m.part("make-up-air", "Make-up air louvre", "An opening in the outside wall. Air that is taken out must be let back in, or the fan pulls against a closed box.", role="make-up air")
    for i in range(5):
        lv.bar("dark", (-4.0, 0.5 + 0.18 * i, 0.4), (-4.0, 0.5 + 0.18 * i, 1.6), 0.03, 0.2, up=(0.6, 1, 0))
    shell(m)


@schematic("aeco-00622", "A hydronic distribution loop in a two-storey building, as a schematic.",
           "Two pumps, an air separator and an expansion tank at the plant, supply and return mains, risers, and a control valve at each terminal unit.",
           "a hydronic distribution loop in a ghosted building")
def s_hydronic(m):
    m.cut = (0, 0, -1, -0.9)
    zs, zr = -2.3, -2.0
    plant = m.part("plant", "Heating or cooling plant", "The boiler or the chiller, drawn as a ghost. The loop takes its water from here and brings it back.",
                   move=(0, 0, 0), role="context")
    plant.box(GHOST, 2.4, 3.7, 0, 1.6, -2.4, -1.2)
    pumps = m.part("pumps", "Pumps", "Two pumps side by side. One runs and the other stands by.", concept="aeco-00970", move=(0, 0, 1.2), role="mover")
    for x in (1.3, 1.9):
        pumps.cyl("dark", (x, 0.5, -1.9), (x, 0.5, -1.3), 0.2, n=14)
        pumps.box("steel", x - 0.2, x + 0.2, 0, 0.3, -1.9, -1.3)
    sep = m.part("air-separator", "Air separator", "A small vessel on the supply main. Air bubbles leave the water here and are let out at the top.", role="protection")
    sep.cyl("steel", (0.6, 1.75, zs), (0.6, 2.35, zs), 0.18, n=14)
    exp = m.part("expansion-tank", "Expansion tank", "It takes up the change in volume of the water as it warms and cools.", role="protection")
    exp.cyl("steel", (0.6, 0.2, -1.6), (0.6, 1.2, -1.6), 0.3, n=14)
    exp.pipe("steel", [(0.6, 1.2, -1.6), (0.6, 1.5, -1.6), (0.6, 1.5, zs), (0.6, 1.75, zs)], 0.04, bend=0.08)
    sup = m.part("supply-main", "Supply main and risers", "The pipes that take the water from the plant to every terminal unit.", concept="aeco-00813", role="supply")
    ret = m.part("return-main", "Return main and risers", "The pipes that bring the water back from the terminal units to the plant.", concept="aeco-00813", role="return")
    sup.pipe("steel", [(2.4, 1.2, -1.6), (1.6, 1.2, -1.6), (1.6, 2.05, -1.6), (1.6, 2.05, zs), (-3.5, 2.05, zs), (-3.5, 5.05, zs), (-0.6, 5.05, zs)], 0.065)
    sup.pipe("steel", [(1.3, 0.7, -1.6), (1.3, 1.2, -1.6), (1.9, 1.2, -1.6), (1.9, 0.7, -1.6)], 0.05, bend=0.1)
    ret.pipe("dark", [(2.4, 0.4, -1.4), (2.15, 0.4, -1.4), (2.15, 2.4, -1.4), (2.15, 2.4, zr), (-3.2, 2.4, zr), (-3.2, 5.4, zr), (-0.6, 5.4, zr)], 0.065)
    units = m.part("terminal-units", "Terminal units", "Coils or radiators in the rooms. They pass the heat between the water and the air.", role="terminal")
    valves = m.part("control-valves", "Control valves", "A valve on each terminal unit. It lets through only as much water as the room needs.", concept="aeco-00814", role="control")
    for base in (2.05, 5.05):
        for x in (-2.3, -0.6):
            y = base - 1.6
            units.box("paint", x - 0.5, x + 0.5, y, y + 0.5, -1.9, -1.5)
            sup.pipe("steel", [(x - 0.3, base, zs), (x - 0.3, y + 0.5, zs + 0.5)], 0.04)
            ret.pipe("dark", [(x + 0.3, base + 0.35, zr), (x + 0.3, y + 0.5, zr + 0.3)], 0.04)
            valves.cyl("yellow", (x + 0.3, y + 0.75, zr + 0.19), (x + 0.3, y + 1.0, zr + 0.14), 0.09, n=12)
    shell(m)


@schematic("aeco-00623", "A smoke control system for a stair and an atrium, as a schematic.",
           "A fan that pressurizes the stair shaft, a smoke exhaust fan at the top of the atrium, a make-up air opening low down, and the control panel for the fire service.",
           "a smoke control system in a ghosted building")
def s_smoke_control(m):
    m.cut = (0, 0, -1, -0.6)
    stair = m.part("stair-shaft", "Stair shaft", "The enclosed exit stair, drawn as a ghost. It must stay free of smoke while people leave.", concept="aeco-00543",
                   move=(0, 0, 0), role="context")
    stair.box(GHOST, -3.9, -1.9, 0, 6.0, -2.4, -0.4)
    pf = m.part("pressurization-fan", "Stair pressurization fan", "A fan on the roof that blows outside air down a duct into the stair shaft. The higher pressure keeps smoke from coming in when a door opens.",
                move=(0, 1.2, 0), role="supply air")
    pf.box("paint", -3.4, -2.4, 6.0, 6.8, -1.9, -0.9)
    pf.duct("galvanized", [(-2.9, 6.0, -1.4), (-2.9, 0.6, -1.4)], 0.45, 0.45, up=(0, 0, 1))
    ef = m.part("smoke-exhaust-fan", "Smoke exhaust fan", "A fan at the top of the atrium. Hot smoke rises, collects under the roof and is drawn out here.", move=(0, 1.2, 0), role="exhaust")
    ef.cyl("paint", (1.5, 6.0, 0.3), (1.5, 6.5, 0.3), 0.6, n=20)
    ef.cyl("paint", (1.5, 6.5, 0.3), (1.5, 6.75, 0.3), 0.9, r1=0.7, n=20)
    mk = m.part("make-up-air", "Make-up air opening", "Doors or louvres at the bottom that open in a fire. Fresh air comes in low and pushes the smoke layer up.", move=(0, 0, 1.2), role="make-up air")
    for i in range(5):
        mk.bar("dark", (0.9, 0.35 + 0.25 * i, 2.5), (2.3, 0.35 + 0.25 * i, 2.5), 0.03, 0.26, up=(0, 1, 0.6))
    panel = m.part("control-panel", "Firefighters' smoke control panel", "A panel at the entrance. It shows what each fan is doing and lets the fire service run them by hand.", move=(1.0, 0, 0), role="control")
    cab(panel, 3.0, 1.0, 0.9, 0.7, depth=0.15)
    b = shell(m, roof=False)
    b.solid(GHOST, K.cut(K.solid_box(-4, 4, 5.99, 6.0, -2.5, 2.5), K.solid_box(0.9, 2.1, 5, 7, -0.3, 0.9)))
    atr = m.part("atrium", "Atrium", "An open space through both floors, drawn as the edge of the opening in the upper floor. Smoke from a fire on any level can fill it.",
                 concept="aeco-00546", move=(0, 0, 0), role="context")
    for p0, p1 in (((-0.2, 3.0, -1.1), (3.2, 3.0, -1.1)), ((-0.2, 3.0, 1.7), (3.2, 3.0, 1.7)), ((-0.2, 3.0, -1.1), (-0.2, 3.0, 1.7)), ((3.2, 3.0, -1.1), (3.2, 3.0, 1.7))):
        atr.bar("dark", p0, p1, 0.06, 0.06)


@schematic("aeco-00462", "The HVAC systems of a two-storey building, as a schematic.",
           "One part for each system: heating from a boiler, cooling from a chiller with a cooling tower, the hydronic piping that joins them to the air handling unit, the air distribution ducts, and an exhaust fan with its duct.",
           "the HVAC systems of a ghosted building")
def s_hvac_systems(m):
    m.cut = (0, 0, -1, -0.6)
    z = -1.9
    heat = m.part("heating", "Heating system", "A boiler makes hot water.", concept="aeco-00618", move=(0, 0, 1.2), role="source")
    heat.box("paint", 2.6, 3.6, 0, 1.5, -2.3, -1.3)
    heat.pipe("galvanized", [(3.3, 1.5, -1.6), (3.3, 6.9, -1.6)], 0.1)
    cool = m.part("cooling", "Cooling system", "A chiller makes chilled water, and a cooling tower on the roof throws away the heat it takes out.", concept="aeco-00619", role="source")
    cool.cyl("steel", (0.6, 0.7, -1.8), (2.2, 0.7, -1.8), 0.4, n=16)
    cool.box("paint", 0.6, 2.2, 0, 0.3, -2.2, -1.4)
    cool.box("paint", 1.6, 3.0, 6.0, 7.2, 0.4, 1.8)
    cool.cyl("dark", (2.3, 7.2, 1.1), (2.3, 7.45, 1.1), 0.5, n=20)
    cool.pipe("galvanized", [(2.2, 0.7, -1.8), (2.45, 0.7, -1.8), (2.45, 5.6, -1.8), (2.45, 5.6, 1.1), (2.45, 6.0, 1.1)], 0.07)
    hyd = m.part("hydronic-distribution", "Hydronic distribution", "Pumps and pipes that carry the hot and the chilled water to the coils of the air handling unit.",
                 concept="aeco-00622", role="distribution")
    hyd.pipe("steel", [(0.6, 0.7, -1.8), (-0.2, 0.7, -1.8), (-0.2, 0.7, -2.3), (-0.2, 6.6, -2.3), (-1.0, 6.6, -2.3)], 0.06)
    hyd.pipe("steel", [(2.6, 1.1, -2.2), (0.2, 1.1, -2.2), (0.2, 6.9, -2.2), (-1.0, 6.9, -2.2)], 0.06)
    hyd.cyl("dark", (-0.2, 1.8, -2.45), (-0.2, 1.8, -2.0), 0.16, n=12)
    air = m.part("air-distribution", "Air distribution system", "An air handling unit on the roof and the ducts and diffusers that take its air to the rooms.",
                 concept="aeco-00620", role="distribution")
    air.box("paint", -3.4, -1.0, 6.0, 7.2, -2.3, -1.0)
    air.duct("galvanized", [(-2.8, 6.0, z + 0.3), (-2.8, 2.5, z + 0.3), (-1.0, 2.5, z + 0.3)], 0.5, 0.4, up=(0, 0, 1))
    air.duct("galvanized", [(-2.55, 5.5, z + 0.3), (-1.0, 5.5, z + 0.3)], 0.4, 0.5)
    for y in (2.5, 5.5):
        air.duct("galvanized", [(-1.2, y, z + 0.5), (-1.2, y, 1.6)], 0.3, 0.25)
        for zz in (0.2, 1.4):
            bx(air, "aluminium", -1.2, y - 0.3, zz, 0.55, 0.1, 0.55)
    ex = m.part("exhaust", "Exhaust system", "A fan on the roof and a duct that take stale air out of the restrooms.", concept="aeco-00621", role="exhaust")
    ex.duct("galvanized", [(-3.6, 2.2, 1.6), (-3.6, 6.0, 1.6)], 0.4, 0.4, up=(0, 0, 1))
    ex.cyl("paint", (-3.6, 6.0, 1.6), (-3.6, 6.3, 1.6), 0.35, n=16)
    ex.cyl("paint", (-3.6, 6.3, 1.6), (-3.6, 6.5, 1.6), 0.6, r1=0.45, n=16)
    for y in (2.2, 5.0):
        ex.box("dark", -3.4, -3.37, y, y + 0.4, 1.42, 1.78)
    shell(m)


# ---- Fire protection, the rest ----
@schematic("aeco-00625", "A standpipe system in a stair, as a schematic.",
           "A riser in the exit stair with a hose valve at each landing, fed by the fire service main and by a fire department connection on the outside wall, with a roof outlet for testing.",
           "a standpipe system in a ghosted building")
def s_standpipe(m):
    m.cut = (0, 0, -1, -0.6)
    rx, rz = -3.4, -1.9
    m.part("water-supply", "Fire service main", "The buried pipe that brings water for firefighting from the city main.", concept="aeco-00813",
           move=(-0.5, -0.6, 0.8), role="source").pipe("steel", [(rx, -1.0, 4.0), (rx, -1.0, rz), (rx, 0.3, rz)], 0.12, bend=0.3)
    m.part("standpipe", "Standpipe riser", "A vertical pipe in the stair, always ready. Firefighters connect their hoses to it instead of dragging hose up from the street.",
           concept="aeco-00813", role="distribution").pipe("steel", [(rx, 0.3, rz), (rx, 6.6, rz)], 0.11)
    hv = m.part("hose-valves", "Hose valves", "A valve with a hose thread at each landing. Firefighters connect their hose here.", concept="aeco-00814", role="terminal")
    for y in (1.0, 4.0, 6.6):
        hv.pipe("chrome", [(rx, y, rz), (rx + 0.35, y, rz), (rx + 0.5, y - 0.15, rz + 0.15)], 0.06, bend=0.1)
        hv.cyl("yellow", (rx + 0.25, y, rz), (rx + 0.25, y + 0.3, rz), 0.03, n=12)
        hv.cyl("yellow", (rx + 0.25, y + 0.3, rz), (rx + 0.25, y + 0.33, rz), 0.13, n=12)
    fdc = m.part("fire-department-connection", "Fire department connection", "Inlets on the outside wall. A fire engine pumps water into the standpipe through them.",
                 move=(-1.2, 0, 0), role="source")
    fdc.pipe("steel", [(rx, 1.9, rz), (rx - 1.0, 1.9, rz), (rx - 1.0, 0.9, rz), (rx - 1.0, 0.9, rz + 0.5)], 0.07)
    for dx in (-0.12, 0.12):
        fdc.cyl("chrome", (rx - 1.0 + dx, 0.9, rz + 0.5), (rx - 1.0 + dx, 0.9, rz + 0.7), 0.09, n=12)
    st = m.part("stair", "Exit stair", "Two flights and a landing, drawn as a ghost. The standpipe stands in the stair so that firefighters can connect in a protected place.",
                concept="aeco-00594", move=(0, 0, 0), role="context")
    for y0 in (0, 3):
        st.extrude(GHOST, K.steps(8, 0.1875, 0.28, x0=-2.9, y0=y0), "z", -1.3, -0.3)
        st.box(GHOST, -0.66, 0.6, y0 + 1.35, y0 + 1.5, -2.4, -0.3)
        st.extrude(GHOST, K.steps(8, 0.1875, 0.28, x0=-0.66, y0=y0 + 1.5, direction=-1), "z", -2.4, -1.4)
    shell(m)


@schematic("aeco-00626", "A fire pump system in its pump room, as a schematic.",
           "A fire pump and its electric motor on one base, the suction pipe from the water supply, the discharge pipe to the sprinkler and standpipe risers, a small jockey pump, the controller and a test header on the outside wall.",
           "a fire pump system in a ghosted pump room")
def s_fire_pump(m):
    z = -0.8
    m.part("suction", "Suction pipe", "It brings water from the city main or a tank to the pump, through a valve that stays open.", concept="aeco-00813",
           move=(-1.0, 0, 0), role="source").pipe("steel", [(-3.0, 0.7, 2.2), (-3.0, 0.7, z), (-0.9, 0.7, z)], 0.13, bend=0.3)
    pump = m.part("fire-pump", "Fire pump", "It raises the pressure of the water when the supply alone is not enough for the sprinklers and standpipes.",
                  concept="aeco-00970", move=(0, 0, 1.0), role="mover")
    pump.cyl("yellow", (-0.5, 0.7, z - 0.35), (-0.5, 0.7, z + 0.35), 0.42, n=20)
    pump.box("steel", -1.0, 1.4, 0, 0.2, z - 0.45, z + 0.45)
    pump.cyl("steel", (-0.9, 0.7, z), (0.0, 0.7, z), 0.16, n=12)
    motor = m.part("driver", "Electric motor", "The driver of the pump. Some fire pumps have a diesel engine instead, so they run when the power is out.",
                   concept="aeco-01067", move=(0.8, 0, 1.0), role="driver")
    motor.cyl("dark", (0.25, 0.7, z), (1.3, 0.7, z), 0.36, n=20)
    motor.cyl("steel", (0.0, 0.7, z), (0.25, 0.7, z), 0.07, n=12)
    m.part("discharge", "Discharge pipe", "It takes the water from the pump up to the sprinkler and standpipe risers.", concept="aeco-00813",
           move=(0, 0.8, 0), role="distribution").pipe("steel", [(-0.5, 1.1, z), (-0.5, 2.3, z), (-0.5, 2.3, -1.8), (2.6, 2.3, -1.8)], 0.11, bend=0.25)
    jp = m.part("jockey-pump", "Jockey pump", "A small pump that tops up the pressure after small leaks, so the fire pump does not start for nothing.",
                concept="aeco-00970", role="pressure maintenance")
    jp.cyl("steel", (-2.0, 0.0, -1.6), (-2.0, 0.9, -1.6), 0.14, n=12)
    jp.pipe("steel", [(-3.0, 0.7, -1.3), (-2.6, 0.7, -1.6), (-2.14, 0.7, -1.6)], 0.04)
    jp.pipe("steel", [(-2.0, 0.9, -1.6), (-2.0, 2.3, -1.6), (-2.0, 2.3, -1.8), (-0.5, 2.3, -1.8)], 0.04)
    ctl = m.part("controller", "Fire pump controller", "It starts the pump by itself when the pressure in the system drops, which means a sprinkler has opened.", role="control")
    cab(ctl, 1.9, 0.5, 0.8, 1.4, z=-2.0, depth=0.35)
    th = m.part("test-header", "Test header", "A row of hose outlets on the outside wall. Once a year the pump is run at full flow through them.", move=(1.2, 0, 0), role="testing")
    th.pipe("steel", [(2.0, 2.3, -1.8), (3.0, 2.3, -1.8), (3.0, 1.0, -1.8), (3.4, 1.0, -1.8)], 0.08)
    for k in (-0.25, 0.0, 0.25):
        th.cyl("chrome", (3.4, 1.0 + k, -1.8 - 0.0), (3.65, 1.0 + k, -1.8), 0.07, n=12)
    b = m.part("room", "Pump room", "The room, drawn as a ghost: a floor and two walls.", concept="aeco-00547", move=(0, 0, 0), role="context")
    b.box(GHOST, -3.2, 3.2, -0.15, 0, -2, 2.2)
    b.poly(GHOST, [(-3.2, 0, -2), (3.2, 0, -2), (3.2, 3, -2), (-3.2, 3, -2)])
    b.poly(GHOST, [(3.2, 0, 2.2), (3.2, 0, -2), (3.2, 3, -2), (3.2, 3, 2.2)][::-1])


@schematic("aeco-00627", "A clean-agent suppression system for a server room, as a schematic.",
           "Cylinders of agent, the pipe and nozzles under the ceiling, smoke detectors, a releasing panel, and a manual release and abort station at the door.",
           "a clean-agent suppression system in a ghosted room")
def s_special_suppression(m):
    cy = m.part("agent-cylinders", "Agent cylinders", "They hold the agent, a gas that puts a fire out without water and leaves nothing behind.", move=(0, 0, 0.8), role="source")
    for x in (2.1, 2.6):
        tank(cy, "steel", x, 0, -1.6, 0.2, 1.5, n=14)
        cy.cyl("chrome", (x, 1.5, -1.6), (x, 1.7, -1.6), 0.07, n=12)
    pipe = m.part("discharge-piping", "Discharge piping", "Pipe from the cylinders to the nozzles. It is empty until the system releases.", concept="aeco-00813", role="distribution")
    pipe.pipe("steel", [(2.1, 1.7, -1.6), (2.1, 2.4, -1.6), (-2.0, 2.4, -1.6)], 0.06)
    pipe.pipe("steel", [(2.6, 1.7, -1.6), (2.6, 2.0, -1.6), (2.1, 2.0, -1.6)], 0.06)
    pipe.pipe("steel", [(-2.0, 2.4, -1.6), (-2.0, 2.4, 0.9)], 0.05)
    pipe.pipe("steel", [(0.2, 2.4, -1.6), (0.2, 2.4, 0.9)], 0.05)
    nz = m.part("nozzles", "Nozzles", "They spread the agent through the whole room in about ten seconds.", role="terminal")
    det = m.part("detectors", "Smoke detectors", "Two sets of detectors. The system releases only when both sets see smoke, so that one false alarm does not empty the cylinders.",
                 concept="aeco-00831", role="detection")
    for x in (-2.0, 0.2):
        for z in (-0.4, 0.9):
            nz.cyl("chrome", (x, 2.4, z), (x, 2.2, z), 0.05, r1=0.13, n=12)
        det.cyl("paint", (x + 1.0, 2.55, 0.3), (x + 1.0, 2.7, 0.3), 0.16, n=12)
    panel = m.part("releasing-panel", "Releasing panel", "It takes the signals of the detectors, sounds the warning, counts down and then opens the cylinders.",
                   concept="aeco-00832", role="control")
    cab(panel, 3.0, 1.0, 0.6, 0.8, z=-2.0, depth=0.15)
    st = m.part("manual-stations", "Manual release and abort", "Two buttons at the door: one releases the agent at once, the other holds the countdown while it is pressed.", role="control")
    st.box("yellow", 3.38, 3.5, 1.2, 1.4, 0.7, 0.9)
    st.box("dark", 3.38, 3.5, 1.2, 1.4, 1.0, 1.2)
    racks = m.part("server-racks", "Server racks", "The equipment the system protects, drawn as a ghost. Water would ruin it.", move=(0, 0, 0), role="context")
    for x in (-2.4, -1.6, -0.8, 0.0):
        racks.box(GHOST, x, x + 0.7, 0, 2.0, -0.6, 0.5)
    b = m.part("room", "Server room", "The closed room, drawn as a ghost. It must be tight, so the agent stays long enough to put the fire out.",
               concept="aeco-00571", move=(0, 0, 0), role="context")
    b.box(GHOST, -3.5, 3.5, -0.15, 0, -2, 2)
    b.poly(GHOST, [(-3.5, 0, -2), (3.5, 0, -2), (3.5, 2.7, -2), (-3.5, 2.7, -2)])
    b.poly(GHOST, [(3.5, 0, 2), (3.5, 0, -2), (3.5, 2.7, -2), (3.5, 2.7, 2)][::-1])
    b.poly(GHOST, [(-3.5, 2.7, 2), (3.5, 2.7, 2), (3.5, 2.7, -2), (-3.5, 2.7, -2)])


@schematic("aeco-00463", "The fire protection systems of a two-storey building, as a schematic.",
           "One part for each system: the fire pump, the sprinkler system on both floors, the standpipe with its hose valves, and a clean-agent system for one room.",
           "the fire protection systems of a ghosted building")
def s_fire_protection_systems(m):
    m.cut = (0, 0, -1, -0.4)
    z = -1.9
    pump = m.part("fire-pump", "Fire pump system", "It takes water from the city main and raises its pressure for the other systems.", concept="aeco-00626",
                  move=(0.8, 0, 0.8), role="source")
    pump.pipe("steel", [(2.2, -1.0, 4.0), (2.2, -1.0, -1.2), (2.2, 0.5, -1.2)], 0.11, bend=0.3)
    pump.cyl("yellow", (2.2, 0.5, -1.55), (2.2, 0.5, -0.85), 0.38, n=18)
    pump.cyl("dark", (2.5, 0.5, -1.2), (3.3, 0.5, -1.2), 0.3, n=16)
    pump.box("steel", 1.7, 3.4, 0, 0.12, -1.6, -0.8)
    pump.pipe("steel", [(2.2, 0.85, -1.2), (2.2, 1.6, -1.2), (2.2, 1.6, z), (-3.4, 1.6, z)], 0.09)
    spr = m.part("sprinkler", "Sprinkler system", "Pipes under each ceiling with heads that open in the heat of a fire and spray water on it.", concept="aeco-00624", role="suppression")
    spr.pipe("steel", [(3.3, 1.6, z), (3.3, 5.5, z), (-1.5, 5.5, z)], 0.08)
    spr.pipe("steel", [(3.3, 2.5, z), (-1.5, 2.5, z)], 0.08)
    for y in (2.5, 5.5):
        for x in (-1.2, 0.8, 2.8):
            spr.pipe("steel", [(x, y, z), (x, y, 1.9)], 0.045)
            for zz in (-0.6, 0.6, 1.8):
                spr.cyl("chrome", (x, y - 0.04, zz), (x, y - 0.22, zz), 0.05, r1=0.13, n=12)
    sp = m.part("standpipe", "Standpipe system", "A riser in the stair with a hose valve at each level, for the fire service.", concept="aeco-00625", role="suppression")
    sp.pipe("steel", [(-3.4, 1.6, z), (-3.4, 6.5, z)], 0.1)
    for y in (1.0, 4.0, 6.5):
        sp.pipe("chrome", [(-3.4, y, z), (-3.4, y, z + 0.4), (-3.25, y - 0.15, z + 0.55)], 0.06, bend=0.1)
    sp.pipe("steel", [(-3.4, 1.6, z), (-3.4, 1.0, z)], 0.1)
    ca = m.part("special-suppression", "Special suppression system", "Cylinders of a clean agent and nozzles in a room where water would do too much damage.",
                concept="aeco-00627", role="suppression")
    for x in (-2.6, -2.2):
        tank(ca, "steel", x, 3.0, -0.2, 0.17, 1.3, n=12)
    ca.pipe("steel", [(-2.6, 4.3, -0.2), (-2.6, 5.0, -0.2), (-2.6, 5.0, 1.6)], 0.04)
    ca.pipe("steel", [(-2.2, 4.3, -0.2), (-2.2, 4.6, -0.2), (-2.6, 4.6, -0.2)], 0.04, bend=0.08)
    for zz in (0.7, 1.6):
        ca.cyl("chrome", (-2.6, 5.0, zz), (-2.6, 4.82, zz), 0.05, r1=0.12, n=12)
    ca.box(GHOST, -3.6, -1.6, 3.0, 5.3, -0.6, 2.2)
    shell(m)


# ---- Electrical, the rest ----
def wire(p, path, r=0.035, mat="dark"):
    """A cable or a conduit along a path, with tight bends."""
    p.pipe(mat, path, r, bend=2.5 * r)


def lamp(p, x, y, z, sx=1.0, sz=0.3):
    """A ceiling luminaire: a flat box that hangs just under the height y."""
    p.box("paint", x - sx / 2, x + sx / 2, y - 0.1, y, z - sz / 2, z + sz / 2)


@schematic("aeco-00629", "Branch power on one floor, as a schematic.",
           "A panelboard, three branch circuits in conduit, junction boxes, receptacles along the walls and a disconnect switch at a motor.",
           "branch power on one floor of a ghosted building")
def s_branch_power(m):
    z = -2.5
    pb = m.part("panelboard", "Panelboard", "A cabinet of circuit breakers. Each branch circuit starts at one breaker, which opens if the circuit is overloaded.",
                concept="aeco-00824", move=(0, 0, 0), role="source")
    cab(pb, -3.2, 0.9, 0.8, 1.3)
    br = m.part("circuit-breakers", "Circuit breakers", "One for each circuit, in two rows inside the panelboard.", concept="aeco-01068", move=(0, 0, 0.8), role="protection")
    for i in range(5):
        for dx in (-0.16, 0.16):
            br.box("paint", -3.2 + dx - 0.12, -3.2 + dx + 0.12, 1.15 + 0.18 * i, 1.28 + 0.18 * i, z + 0.33, z + 0.37)
    cond = m.part("branch-circuits", "Branch circuits", "Wires in conduit from the panelboard to the outlets. Each circuit feeds a few outlets or one machine.",
                  concept="aeco-01065", move=(0, 0, 0), role="conductor")
    jb = m.part("junction-boxes", "Junction boxes", "Boxes where the wires are joined and a circuit splits.", move=(0, 0, 0.8), role="connection")
    rec = m.part("receptacles", "Receptacles", "The outlets where plugs go in.", concept="aeco-01066", move=(0, 0, 0.8), role="terminal")
    wire(cond, [(-3.4, 2.2, z + 0.15), (-3.4, 2.75, z + 0.15), (3.2, 2.75, z + 0.15)], 0.045, "steel")
    for x in (-1.8, 0.0, 1.8):
        jb.box("steel", x - 0.12, x + 0.12, 2.63, 2.87, z, z + 0.3)
        wire(cond, [(x, 2.63, z + 0.15), (x, 0.55, z + 0.15)], 0.035, "steel")
        rec.box("paint", x - 0.13, x + 0.13, 0.3, 0.55, z, z + 0.12)
    wire(cond, [(-3.2, 2.2, z + 0.15), (-3.2, 2.55, z + 0.15), (-3.85, 2.55, z + 0.15), (-3.85, 2.55, 1.6)], 0.045, "steel")
    for zz in (-0.6, 1.0):
        jb.box("steel", -4.0, -3.7, 2.43, 2.67, zz - 0.12, zz + 0.12)
        wire(cond, [(-3.85, 2.43, zz), (-3.85, 0.55, zz)], 0.035, "steel")
        rec.box("paint", -4.0, -3.88, 0.3, 0.55, zz - 0.13, zz + 0.13)
    wire(cond, [(-3.0, 2.2, z + 0.15), (-3.0, 2.35, z + 0.15), (3.5, 2.35, z + 0.15), (3.5, 1.6, z + 0.15)], 0.045, "steel")
    ds = m.part("disconnect-switch", "Disconnect switch", "A switch within sight of the motor. Whoever works on the machine can cut its power and lock the switch off.", role="control")
    cab(ds, 3.5, 1.1, 0.4, 0.5, depth=0.2)
    wire(cond, [(3.5, 1.1, z + 0.1), (3.5, 0.5, z + 0.1), (3.5, 0.5, -1.7)], 0.035, "steel")
    mo = m.part("motor", "Motor", "A machine with its own circuit, such as a pump or a fan.", concept="aeco-01067", role="terminal")
    mo.cyl("dark", (3.0, 0.45, -1.4), (3.8, 0.45, -1.4), 0.3, n=16)
    mo.box("steel", 2.9, 3.9, 0, 0.15, -1.75, -1.05)
    shell(m, storeys=1, roof=False)


@schematic("aeco-00630", "A lighting system on one floor, as a schematic.",
           "A lighting panelboard, a lighting circuit above the ceiling, rows of luminaires, a wall switch at the door, and an exit sign and an emergency light that stay on when the power fails.",
           "a lighting system on one floor of a ghosted building")
def s_lighting(m):
    z = -2.5
    pb = m.part("lighting-panelboard", "Lighting panelboard", "The cabinet of circuit breakers that the lighting circuits start from.", concept="aeco-00824", role="source")
    cab(pb, -3.2, 0.9, 0.7, 1.2)
    circ = m.part("lighting-circuit", "Lighting circuit", "Wires in conduit above the ceiling, from the panelboard through the switch to the luminaires.",
                  concept="aeco-01065", role="conductor")
    wire(circ, [(-3.2, 2.1, z + 0.15), (-3.2, 2.9, z + 0.15), (-3.2, 2.9, -1.2), (2.4, 2.9, -1.2)], 0.04, "steel")
    wire(circ, [(-3.2, 2.9, -1.2), (-3.2, 2.9, 1.2), (2.4, 2.9, 1.2)], 0.04, "steel")
    wire(circ, [(3.4, 2.9, -1.2), (3.4, 2.9, z + 0.06), (3.4, 1.4, z + 0.06)], 0.03, "steel")
    wire(circ, [(2.4, 2.9, -1.2), (3.4, 2.9, -1.2)], 0.03, "steel")
    lum = m.part("luminaires", "Luminaires", "The light fittings, in two rows under the ceiling.", concept="aeco-00827", move=(0, -0.8, 0), role="terminal")
    for x in (-2.4, 0.0, 2.4):
        for zz in (-1.2, 1.2):
            lamp(lum, x, 2.85, zz, 1.3, 0.35)
    sw = m.part("wall-switch", "Wall switch", "A switch beside the door. It opens and closes the circuit of the room's luminaires.", role="control")
    sw.box("paint", 3.28, 3.52, 1.15, 1.4, z, z + 0.1)
    ex = m.part("exit-sign", "Exit sign", "A lit sign over the exit door. It has a battery and stays lit when the power fails.", role="life safety")
    ex.box("paint", 3.9, 4.0, 2.25, 2.55, 0.6, 1.3)
    em = m.part("emergency-light", "Emergency light", "A battery unit with two lamps. It comes on by itself when the normal lighting goes out, so people can find the way out.",
                role="life safety")
    em.box("paint", -0.3, 0.3, 2.2, 2.45, z, z + 0.15)
    for dx in (-0.2, 0.2):
        em.cyl("dark", (dx, 2.5, z + 0.12), (dx, 2.5, z + 0.28), 0.1, n=12)
    door = m.part("door", "Exit door", "The way out, drawn as a ghost.", move=(0, 0, 0), role="context")
    door.box(GHOST, 3.97, 4.03, 0, 2.1, 0.45, 1.45)
    shell(m, storeys=1)


@schematic("aeco-00631", "An emergency power system for a two-storey building, as a schematic.",
           "A generator outside with its fuel tank, an automatic transfer switch between the normal supply and the generator, an emergency panelboard, and the loads that must keep running: exit lights and a fire pump.",
           "an emergency power system in a ghosted building")
def s_emergency_power(m):
    m.cut = (0, 0, -1, -0.8)
    z = -2.5
    gen = m.part("generator", "Generator", "An engine that drives an alternator, in a weather housing outside. It starts by itself when the utility power fails.",
                 concept="aeco-00826", move=(1.0, 0, 0.5), role="source")
    gen.box("paint", 4.6, 7.0, 0.5, 1.9, -1.4, -0.2)
    gen.cyl("dark", (6.6, 1.9, -0.8), (6.6, 2.5, -0.8), 0.09, n=12)
    for i in range(4):
        gen.box("dark", 4.58, 4.6, 0.8 + 0.22 * i, 0.92 + 0.22 * i, -1.2, -0.4)
    ft = m.part("fuel-tank", "Fuel tank", "A tank in the base of the generator. It holds diesel fuel for a day or more of running.", move=(1.0, -0.5, 0.5), role="storage")
    ft.box("steel", 4.5, 7.1, 0.1, 0.5, -1.5, -0.1)
    ft.box("concrete", 4.3, 7.3, 0, 0.1, -1.7, 0.1)
    normal = m.part("normal-supply", "Normal supply", "The main switchboard, fed by the utility. It carries all the loads while the utility is on.", concept="aeco-00823", role="source")
    normal.box("paint", 1.6, 3.2, 0, 2.0, z, z + 0.6)
    normal.box("dark", 1.8, 3.0, 0.4, 1.7, z + 0.6, z + 0.63)
    ats = m.part("transfer-switch", "Automatic transfer switch", "It watches the normal supply. When that fails, it starts the generator and moves the emergency loads over to it, and back again later.",
                 role="control")
    cab(ats, 0.4, 0.7, 0.8, 1.2, depth=0.35)
    fd = m.part("feeders", "Feeders", "Conductors in conduit: from the switchboard and from the generator to the transfer switch, and on to the emergency panelboard.",
                concept="aeco-01065", role="conductor")
    wire(fd, [(1.6, 1.0, z + 0.2), (0.8, 1.0, z + 0.2)], 0.06, "steel")
    wire(fd, [(5.0, 0.5, -0.8), (5.0, -0.5, -0.8), (0.4, -0.5, -0.8), (0.4, -0.5, z + 0.2), (0.4, 0.7, z + 0.2)], 0.06, "steel")
    wire(fd, [(0.4, 1.9, z + 0.2), (0.4, 2.5, z + 0.2), (-1.2, 2.5, z + 0.2), (-1.2, 2.1, z + 0.2)], 0.06, "steel")
    ep = m.part("emergency-panelboard", "Emergency panelboard", "The circuits of the loads that must not go dark start here.", concept="aeco-00824", role="distribution")
    cab(ep, -1.2, 1.0, 0.7, 1.1)
    loads = m.part("emergency-loads", "Emergency loads", "Exit signs, emergency lights and the fire pump. They keep working while the rest of the building is dark.", role="terminal")
    wire(loads, [(-1.4, 2.1, z + 0.12), (-1.4, 5.7, z + 0.12), (-3.0, 5.7, z + 0.12)], 0.03)
    wire(loads, [(-1.4, 2.75, z + 0.12), (-3.0, 2.75, z + 0.12)], 0.03)
    for y in (2.4, 5.4):
        loads.box("paint", -3.5, -2.7, y, y + 0.3, z, z + 0.1)
    wire(loads, [(-1.0, 1.0, z + 0.12), (-1.0, 0.4, z + 0.12), (-2.6, 0.4, z + 0.12), (-2.6, 0.4, -1.8)], 0.03)
    loads.cyl("dark", (-3.0, 0.45, -1.5), (-2.2, 0.45, -1.5), 0.3, n=16)
    loads.cyl("yellow", (-3.4, 0.45, -1.8), (-3.4, 0.45, -1.2), 0.33, n=16)
    loads.box("steel", -3.7, -2.1, 0, 0.12, -1.9, -1.1)
    shell(m)


@schematic("aeco-00632", "The grounding and bonding of a building, as a schematic.",
           "A ring of bare conductor in the earth with ground rods, the grounding electrode conductor to a ground bar at the service, and bonding jumpers from the bar to the steel frame, the water pipe and the equipment.",
           "grounding and bonding in a ghosted building")
def s_grounding(m):
    ring = m.part("ground-ring", "Ground ring", "A bare copper conductor buried all round the building. It gives the system a wide contact with the earth.",
                  move=(0, -1.0, 0), role="electrode")
    wire(ring, [(-4.6, -0.8, -3.1), (4.6, -0.8, -3.1), (4.6, -0.8, 3.1), (-4.6, -0.8, 3.1), (-4.6, -0.8, -3.0)], 0.05, "chrome")
    rods = m.part("ground-rods", "Ground rods", "Copper-clad steel rods driven deep into the earth at the corners, joined to the ring.", move=(0, -2.2, 0), role="electrode")
    for x in (-4.6, 4.6):
        for zz in (-3.1, 3.1):
            rods.cyl("chrome", (x, -0.75, zz), (x, -3.2, zz), 0.06, r1=0.02, n=12)
    gec = m.part("grounding-electrode-conductor", "Grounding electrode conductor", "The one conductor that joins the ground bar at the service to the ring in the earth.",
                 role="conductor")
    wire(gec, [(2.6, 0.5, -2.35), (2.6, -0.8, -2.35), (2.6, -0.8, -3.1)], 0.05, "chrome")
    bar = m.part("ground-bar", "Main ground bar", "A copper bar at the service equipment. Every grounding and bonding conductor of the building meets here.", role="connection")
    bar.box("chrome", 2.0, 3.2, 0.45, 0.6, -2.5, -2.4)
    sv = m.part("service-equipment", "Service equipment", "The main switchboard, drawn as a ghost. Its neutral is tied to the ground bar by the main bonding jumper.",
                concept="aeco-00823", move=(0, 0, 0), role="context")
    sv.box(GHOST, 0.2, 1.6, 0, 2.0, -2.5, -1.9)
    bond = m.part("bonding-jumpers", "Bonding jumpers", "Conductors from the ground bar to the switchboard, the steel frame and the metal water pipe. They hold all the metal a person can touch at the same voltage.",
                  role="conductor")
    wire(bond, [(2.1, 0.52, -2.4), (1.6, 0.52, -2.3)], 0.04, "chrome")
    wire(bond, [(3.1, 0.52, -2.4), (3.6, 0.52, -2.3), (3.6, 0.3, -2.3)], 0.04, "chrome")
    wire(bond, [(2.3, 0.6, -2.42), (2.3, 1.2, -2.42), (-1.5, 1.2, -2.42), (-1.5, 0.6, -2.3)], 0.04, "chrome")
    wire(bond, [(2.9, 0.6, -2.42), (2.9, 3.6, -2.42), (-2.6, 3.6, -2.42), (-2.6, 4.0, -2.42)], 0.04, "chrome")
    steel = m.part("steel-frame", "Steel frame", "A column and beam of the building frame, bonded to the ground bar.", concept="aeco-00590", move=(0, 0, 0), role="bonded metal")
    steel.i_member("steel", (3.7, 0, -2.2), (3.7, 5.95, -2.2), 0.25, 0.25, 0.02, 0.012)
    steel.i_member("steel", (-3.9, 5.8, -2.2), (3.55, 5.8, -2.2), 0.3, 0.18, 0.015, 0.01)
    wp = m.part("water-pipe", "Metal water pipe", "The water service, bonded so that it cannot become live.", concept="aeco-00813", role="bonded metal")
    wp.pipe("steel", [(-1.5, -1.0, 3.6), (-1.5, -1.0, -2.2), (-1.5, 2.2, -2.2)], 0.08, bend=0.2)
    eq = m.part("equipment-ground", "Equipment grounding", "A panelboard upstairs with its grounding conductor. A fault to its metal case flows back to the source and trips the breaker.",
                concept="aeco-00824", role="bonded metal")
    cab(eq, -2.6, 4.0, 0.7, 1.0)
    shell(m)
    ground(m, -5.2, 5.2, -3.7, 3.7, depth=1.4, top=-0.15)


@schematic("aeco-00633", "A lightning protection system on a building, as a schematic.",
           "Air terminals along the roof edge, a roof conductor that joins them, down conductors at the corners, and ground rods joined by a buried loop.",
           "a lightning protection system on a ghosted building")
def s_lightning(m):
    at = m.part("air-terminals", "Air terminals", "Pointed rods along the edge of the roof. Lightning strikes them instead of the building.", move=(0, 1.2, 0), role="interception")
    for x in (-4.0, -1.33, 1.33, 4.0):
        for zz in (-2.5, 2.5):
            at.cyl("chrome", (x, 6.0, zz), (x, 6.7, zz), 0.05, r1=0.012, n=12)
            at.cyl("chrome", (x, 6.0, zz), (x, 6.05, zz), 0.1, n=12)
    rc = m.part("roof-conductor", "Roof conductor", "A heavy cable round the roof that joins every air terminal, so the current has more than one way down.",
                move=(0, 0.6, 0), role="conductor")
    wire(rc, [(-4.0, 6.03, -2.5), (4.0, 6.03, -2.5), (4.0, 6.03, 2.5), (-4.0, 6.03, 2.5), (-4.0, 6.03, -2.4)], 0.045, "chrome")
    dc = m.part("down-conductors", "Down conductors", "Cables down the outside of the building at the corners. They carry the current to the ground by the shortest path.", role="conductor")
    rods = m.part("ground-rods", "Ground rods", "Rods driven into the earth at the foot of each down conductor. The current spreads out into the ground here.",
                  move=(0, -1.5, 0), role="electrode")
    for x in (-4.1, 4.1):
        for zz in (-2.6, 2.6):
            wire(dc, [(x, 6.03, zz), (x, -0.6, zz)], 0.045, "chrome")
            rods.cyl("chrome", (x, -0.5, zz), (x, -2.6, zz), 0.06, r1=0.02, n=12)
    loop = m.part("ground-loop", "Ground loop", "A buried conductor that ties the ground rods together and to the electrical ground of the building.", move=(0, -0.8, 0), role="electrode")
    wire(loop, [(-4.1, -0.6, -2.6), (4.1, -0.6, -2.6), (4.1, -0.6, 2.6), (-4.1, -0.6, 2.6), (-4.1, -0.6, -2.5)], 0.045, "chrome")
    spd = m.part("surge-protector", "Surge protective device", "A device at the electrical service. It sends the voltage spike of a strike to ground before it reaches the equipment.", role="protection")
    cab(spd, 2.0, 1.0, 0.5, 0.6, depth=0.2)
    shell(m)
    ground(m, -4.8, 4.8, -3.2, 3.2, depth=1.2, top=-0.15)


@schematic("aeco-00634", "A photovoltaic system on a roof, as a schematic.",
           "Rows of photovoltaic modules on racking, the direct-current wiring to an inverter, a disconnect switch, and the connection to the building's switchboard and the utility meter.",
           "a photovoltaic system on a ghosted building")
def s_photovoltaic(m):
    m.cut = (0, 0, -1, -0.8)
    z = -2.5
    mod = m.part("modules", "Photovoltaic modules", "Panels of solar cells, tilted to the sun. Light on the cells makes direct current.", move=(0, 1.4, 0), role="source")
    rack = m.part("racking", "Racking", "Metal frames that hold the modules at their tilt and fix them to the roof.", move=(0, 0.5, 0), role="support")
    for zz in (-1.4, 0.2, 1.8):
        for i in range(5):
            x = -3.3 + 1.3 * i
            mod.sweep("dark", [(-0.6, -0.02), (0.6, -0.02), (0.6, 0.02), (-0.6, 0.02)], (x, 6.75, zz - 0.5), (x, 6.25, zz + 0.37), up=(0, 1, 0.5))
        for x in (-3.9, -1.3, 1.3, 2.5):
            rack.box("aluminium", x - 0.04, x + 0.04, 6.0, 6.7, zz - 0.5, zz - 0.42)
            rack.box("aluminium", x - 0.04, x + 0.04, 6.0, 6.2, zz + 0.3, zz + 0.38)
    dc = m.part("dc-wiring", "Direct-current wiring", "Cables that join the modules in strings and bring their current down to the inverter.", concept="aeco-00828", role="conductor")
    wire(dc, [(2.6, 6.1, 1.4), (3.4, 6.1, 1.4), (3.4, 6.1, z + 0.2), (3.4, 2.3, z + 0.2)], 0.045)
    for zz in (-1.8, -0.2):
        wire(dc, [(2.6, 6.1, zz), (3.4, 6.1, zz)], 0.045)
    inv = m.part("inverter", "Inverter", "It turns the direct current of the modules into the alternating current the building and the grid use.", role="conversion")
    cab(inv, 3.4, 1.3, 0.7, 1.0, depth=0.3)
    ac = m.part("ac-disconnect", "Disconnect switch", "A switch between the inverter and the building. It lets the fire service or an electrician cut the solar supply off.", role="control")
    cab(ac, 2.1, 1.4, 0.4, 0.5, depth=0.2)
    acw = m.part("ac-wiring", "Alternating-current wiring", "Conductors in conduit from the inverter through the disconnect switch to the switchboard.", concept="aeco-01065", role="conductor")
    wire(acw, [(3.05, 1.65, z + 0.12), (2.3, 1.65, z + 0.12)], 0.045, "steel")
    wire(acw, [(1.9, 1.65, z + 0.12), (1.0, 1.65, z + 0.12)], 0.045, "steel")
    sb = m.part("switchboard", "Switchboard", "The solar power joins the building's own supply here. What the building does not use flows out to the grid.", concept="aeco-00823", role="distribution")
    sb.box("paint", -0.4, 1.0, 0, 2.0, z, z + 0.5)
    sb.box("dark", -0.2, 0.8, 0.4, 1.7, z + 0.5, z + 0.53)
    mt = m.part("meter", "Utility meter", "It counts the energy in both directions: taken from the grid and given to it.", role="measurement")
    mt.box("paint", -1.4, -0.9, 1.1, 1.7, z, z + 0.2)
    mt.cyl("glass", (-1.15, 1.45, z + 0.2), (-1.15, 1.45, z + 0.32), 0.16, n=16)
    wire(mt, [(-0.9, 1.4, z + 0.1), (-0.4, 1.4, z + 0.1)], 0.045, "steel")
    shell(m)


@schematic("aeco-00464", "The electrical systems of a two-storey building, as a schematic.",
           "One part for each system: service and distribution, branch power, lighting, emergency power from a generator, grounding, lightning protection and a photovoltaic array.",
           "the electrical systems of a ghosted building")
def s_electrical_systems(m):
    m.cut = (0, 0, -1, -0.8)
    z = -2.5
    sd = m.part("service-and-distribution", "Electrical service and distribution", "The utility transformer, the main switchboard and the feeders to a panelboard on each floor.",
                concept="aeco-00628", role="distribution")
    bx(sd, "paint", 5.4, 0.15, 1.4, 1.2, 1.2, 1.0)
    bx(sd, "concrete", 5.4, 0, 1.4, 1.6, 0.15, 1.4)
    wire(sd, [(5.4, 0.15, 1.0), (5.4, -0.6, 1.0), (5.4, -0.6, z + 0.25), (2.4, -0.6, z + 0.25), (2.4, 0.0, z + 0.25)], 0.07)
    sd.box("paint", 1.6, 3.0, 0, 2.0, z, z + 0.5)
    sd.box("dark", 1.8, 2.8, 0.4, 1.7, z + 0.5, z + 0.53)
    wire(sd, [(1.8, 2.0, z + 0.2), (1.8, 2.6, z + 0.2), (-0.8, 2.6, z + 0.2), (-0.8, 4.0, z + 0.2)], 0.05, "steel")
    wire(sd, [(-0.8, 2.6, z + 0.2), (-0.8, 2.0, z + 0.2)], 0.05, "steel")
    for y in (1.0, 4.0):
        cab(sd, -0.8, y, 0.6, 1.0)
    bp = m.part("branch-power", "Branch power", "Circuits from the panelboards to the receptacles.", concept="aeco-00629", role="utilization")
    lt = m.part("lighting", "Lighting system", "Circuits from the panelboards to the luminaires under each ceiling.", concept="aeco-00630", role="utilization")
    for fl in (0, 3):
        wire(bp, [(-1.1, fl + 1.3, z + 0.1), (-3.4, fl + 1.3, z + 0.1), (-3.4, fl + 0.55, z + 0.1)], 0.03, "steel")
        wire(bp, [(-2.2, fl + 1.3, z + 0.1), (-2.2, fl + 0.55, z + 0.1)], 0.03, "steel")
        for x in (-3.4, -2.2):
            bp.box("paint", x - 0.13, x + 0.13, fl + 0.3, fl + 0.55, z, z + 0.12)
        wire(lt, [(-0.6, fl + 2.0, z + 0.15), (-0.6, fl + 2.9, z + 0.15), (-0.6, fl + 2.9, 0.6)], 0.03, "steel")
        wire(lt, [(-2.6, fl + 2.9, 0.6), (1.4, fl + 2.9, 0.6)], 0.03, "steel")
        for x in (-2.6, -0.6, 1.4):
            lamp(lt, x, fl + 2.85, 0.6, 1.1, 0.3)
    ep = m.part("emergency-power", "Emergency power system", "A generator outside and a transfer switch. They feed the loads that must keep running when the utility fails.",
                concept="aeco-00631", role="source")
    ep.box("paint", 4.6, 6.4, 0.3, 1.5, -2.0, -0.9)
    ep.box("steel", 4.5, 6.5, 0, 0.3, -2.1, -0.8)
    wire(ep, [(4.6, 0.6, -1.4), (3.6, 0.6, -1.4), (3.6, 0.6, z + 0.2), (3.6, 0.9, z + 0.2)], 0.05, "steel")
    cab(ep, 3.6, 0.9, 0.5, 0.8)
    gr = m.part("grounding", "Grounding and bonding", "A conductor from the switchboard to a rod in the earth.", concept="aeco-00632", role="protection")
    wire(gr, [(2.9, 0.1, z + 0.5), (2.9, 0.1, -1.4), (2.9, -0.15, -1.4)], 0.035, "chrome")
    gr.cyl("chrome", (2.9, -0.15, -1.4), (2.9, -2.0, -1.4), 0.05, r1=0.02, n=12)
    lp = m.part("lightning-protection", "Lightning protection system", "Air terminals on the roof, a down conductor and a ground rod.", concept="aeco-00633", role="protection")
    for x in (-4.0, -1.33, 1.33, 4.0):
        lp.cyl("chrome", (x, 6.0, z), (x, 6.6, z), 0.05, r1=0.012, n=12)
    wire(lp, [(4.0, 6.03, z), (-4.1, 6.03, z), (-4.1, 6.03, z - 0.1), (-4.1, -0.3, z - 0.1)], 0.04, "chrome")
    lp.cyl("chrome", (-4.1, -0.3, z - 0.1), (-4.1, -2.0, z - 0.1), 0.05, r1=0.02, n=12)
    pv = m.part("photovoltaic", "Photovoltaic system", "Modules on the roof and an inverter that feeds their power into the switchboard.", concept="aeco-00634", role="source")
    for zz in (0.0, 1.4):
        for i in range(4):
            x = -2.6 + 1.3 * i
            pv.sweep("dark", [(-0.6, -0.02), (0.6, -0.02), (0.6, 0.02), (-0.6, 0.02)], (x, 6.6, zz - 0.4), (x, 6.2, zz + 0.4), up=(0, 1, 0.5))
            pv.box("aluminium", x - 0.03, x + 0.03, 6.0, 6.56, zz - 0.36, zz - 0.3)
    wire(pv, [(1.9, 6.1, 0.4), (3.3, 6.1, 0.4), (3.3, 6.1, z + 0.15), (3.3, 5.0, z + 0.15)], 0.04)
    cab(pv, 3.3, 4.2, 0.6, 0.8)
    wire(pv, [(3.1, 4.2, z + 0.15), (3.1, 2.3, z + 0.15), (2.6, 2.3, z + 0.15), (2.6, 2.0, z + 0.15)], 0.04, "steel")
    shell(m)


# ---- Communications ----
def rack(p, x, y, z=-2.0, h=2.0):
    """An equipment rack that stands on the point (x, y, z), its front to +z, with a few units in it."""
    p.box("steel", x - 0.35, x + 0.35, y, y + h, z - 0.35, z + 0.35)
    for i in range(int(h / 0.4)):
        p.box("dark", x - 0.28, x + 0.28, y + 0.15 + 0.4 * i, y + 0.4 + 0.4 * i, z + 0.35, z + 0.38)


def ceiling_disc(p, x, y, z, r=0.16, mat="paint"):
    p.cyl(mat, (x, y - 0.1, z), (x, y, z), r, n=12)


@schematic("aeco-00635", "Structured cabling in a two-storey building, as a schematic.",
           "The entrance where the carrier's cable comes in, an equipment room with a rack, a backbone cable up to the telecommunications room of the upper floor, horizontal cables in a tray, and the outlets at the work areas.",
           "structured cabling in a ghosted building")
def s_structured_cabling(m):
    m.cut = (0, 0, -1, -0.8)
    z = -2.5
    ent = m.part("entrance-facility", "Entrance facility", "Where the cables of the service providers enter the building and end on a protected block.", move=(0.8, -0.4, 0.6), role="source")
    wire(ent, [(3.3, -0.9, 4.0), (3.3, -0.9, z + 0.2), (3.3, 0.8, z + 0.2)], 0.06)
    cab(ent, 3.3, 0.8, 0.6, 0.8, depth=0.2)
    er = m.part("equipment-room-rack", "Equipment room rack", "The main rack of the building, with the network switches and the patch panels where the backbone starts.",
                concept="aeco-00834", role="distribution")
    rack(er, 1.8, 0)
    wire(er, [(3.0, 1.2, z + 0.12), (2.15, 1.2, z + 0.12)], 0.04)
    bb = m.part("backbone", "Backbone cabling", "Cables, often optical fibre, that join the equipment room to the telecommunications room of each floor.",
                concept="aeco-00828", role="distribution")
    wire(bb, [(1.6, 2.0, -2.2), (1.6, 3.0, -2.2)], 0.07)
    tr = m.part("telecom-room-rack", "Telecommunications room rack", "A rack on each floor where the horizontal cables of that floor end on patch panels.",
                concept="aeco-00549", role="distribution")
    rack(tr, 1.8, 3.0)
    tray = m.part("cable-tray", "Cable tray", "An open tray under the ceiling. It carries the bundle of horizontal cables across the floor.", role="pathway")
    hor = m.part("horizontal-cabling", "Horizontal cabling", "One cable from the rack to each outlet, never longer than 90 m.", concept="aeco-00828", role="distribution")
    out = m.part("outlets", "Work-area outlets", "The sockets at the desks, where a computer or a phone plugs in.", role="terminal")
    for fl in (0, 3):
        y = fl + 2.6
        tray.solid("galvanized", K.cut(K.solid_box(-3.6, 1.45, y, y + 0.12, -2.1, -1.7), K.solid_box(-4, 2, y + 0.03, y + 1, -2.07, -1.73)))
        wire(hor, [(1.6, fl + 2.0, -1.9), (1.6, y + 0.07, -1.9), (-3.4, y + 0.07, -1.9)], 0.035)
        for x in (-3.4, -1.9, -0.4):
            wire(hor, [(x, y + 0.07, -1.9), (x, y + 0.07, z + 0.08), (x, fl + 0.55, z + 0.08)], 0.025)
            out.box("paint", x - 0.14, x + 0.14, fl + 0.3, fl + 0.55, z, z + 0.1)
    shell(m)


@schematic("aeco-00636", "The audiovisual system of a meeting room, as a schematic.",
           "A display on the wall, a camera, ceiling loudspeakers and microphones, an equipment rack, a touch panel on the table and the cables that join them.",
           "the audiovisual system of a ghosted meeting room")
def s_audiovisual(m):
    z = -2.5
    disp = m.part("display", "Display", "A large flat screen on the end wall. It shows the presentation and the people at the far end of a call.", role="output")
    disp.box("dark", -1.2, 1.2, 1.1, 2.4, z, z + 0.08)
    cam = m.part("camera", "Camera", "It sits above the display and sends a picture of the room to the far end.", role="input")
    cam.box("dark", -0.2, 0.2, 2.45, 2.6, z, z + 0.2)
    spk = m.part("loudspeakers", "Ceiling loudspeakers", "They spread the sound of the programme and of the far end evenly over the table.", move=(0, 0.6, 0), role="output")
    mic = m.part("microphones", "Ceiling microphones", "They pick up the voices at the table.", move=(0, 0.3, 0), role="input")
    for x in (-1.6, 1.6):
        for zz in (-0.8, 1.0):
            ceiling_disc(spk, x, 2.85, zz, 0.2)
    for zz in (-0.4, 0.8):
        mic.box("paint", -0.3, 0.3, 2.78, 2.85, zz - 0.3, zz + 0.3)
    rk = m.part("equipment-rack", "Equipment rack", "The switcher, the audio processor, the amplifier and the codec. Every signal of the room passes through here.", role="processing")
    rack(rk, 3.2, 0, z=-1.9, h=1.6)
    tp = m.part("touch-panel", "Touch panel", "The control on the table. One press starts a call or sends a laptop to the display.", role="control")
    tp.sweep("dark", [(-0.15, -0.01), (0.15, -0.01), (0.15, 0.01), (-0.15, 0.01)], (0.9, 0.78, 0.55), (0.9, 0.92, 0.45), up=(0, 1, 1))
    cb = m.part("cabling", "Cabling", "Signal cables above the ceiling, from the rack to the display, the loudspeakers and the microphones, and under the floor to the table.",
                concept="aeco-00828", role="connection")
    wire(cb, [(3.2, 1.6, -2.1), (3.2, 2.95, -2.1), (0.0, 2.95, -2.1), (0.0, 2.95, 1.0)], 0.03)
    wire(cb, [(-1.6, 2.95, -0.8), (1.6, 2.95, -0.8)], 0.025)
    wire(cb, [(-1.6, 2.95, 1.0), (1.6, 2.95, 1.0)], 0.025)
    wire(cb, [(0.6, 2.95, -2.1), (0.6, 2.95, z + 0.04), (0.6, 2.6, z + 0.04)], 0.025)
    table = m.part("table", "Table", "The meeting table, drawn as a ghost.", move=(0, 0, 0), role="context")
    table.box(GHOST, -1.4, 1.4, 0.7, 0.75, -0.6, 1.2)
    shell(m, storeys=1)


@schematic("aeco-00637", "A distributed antenna system in a two-storey building, as a schematic.",
           "A donor antenna on the roof that picks up the outdoor signal, a head-end that amplifies it, a riser cable, a splitter on each floor and small antennas under the ceilings.",
           "a distributed antenna system in a ghosted building")
def s_distributed_antenna(m):
    m.cut = (0, 0, -1, -0.8)
    z = -2.2
    donor = m.part("donor-antenna", "Donor antenna", "An antenna on the roof, aimed at the carrier's tower. It brings the outdoor signal in and sends the indoor signal out.",
                   move=(0, 1.2, 0), role="source")
    donor.cyl("steel", (3.0, 6.0, z), (3.0, 7.4, z), 0.05, n=12)
    donor.box("paint", 2.85, 3.15, 6.8, 7.5, z + 0.05, z + 0.2)
    he = m.part("head-end", "Head-end", "A cabinet with the amplifier. It makes the signal strong enough to share between many indoor antennas.", role="processing")
    cab(he, 3.0, 3.8, 0.8, 1.2)
    riser = m.part("riser-cable", "Riser cable", "A thick coaxial or fibre cable from the head-end to each floor.", concept="aeco-00828", role="distribution")
    wire(riser, [(3.0, 6.8, z), (3.0, 5.0, z)], 0.05)
    wire(riser, [(2.5, 5.0, z), (2.5, 5.7, z), (2.0, 5.7, z)], 0.05)
    wire(riser, [(2.5, 3.8, z), (2.5, 2.7, z), (2.0, 2.7, z)], 0.05)
    sp = m.part("splitters", "Splitters", "A small box on each floor that divides the signal between the antennas of that floor.", role="distribution")
    cabl = m.part("branch-cables", "Branch cables", "Cables above the ceiling from the splitter to each antenna.", concept="aeco-00828", role="distribution")
    ant = m.part("indoor-antennas", "Indoor antennas", "Small domes under the ceiling. Each one covers the rooms around it, so a phone works deep inside the building.", role="terminal")
    for y in (2.7, 5.7):
        sp.box("steel", 1.6, 2.0, y - 0.12, y + 0.12, z - 0.1, z + 0.1)
        wire(cabl, [(1.6, y, z), (-2.8, y, z)], 0.03)
        for x in (-2.8, -0.4):
            wire(cabl, [(x, y, z), (x, y, 1.4)], 0.03)
        wire(cabl, [(1.8, y, z + 0.1), (1.8, y, 1.4)], 0.03)
        for x in (-2.8, -0.4, 1.8):
            for zz in (-0.4, 1.4):
                ant.cyl("paint", (x, y - 0.04, zz), (x, y - 0.2, zz), 0.2, r1=0.1, n=12)
    shell(m)


@schematic("aeco-00638", "A public address system in a two-storey building, as a schematic.",
           "A paging microphone at the reception desk, an amplifier rack, loudspeaker lines to ceiling loudspeakers on both floors, and a horn loudspeaker outside.",
           "a public address system in a ghosted building")
def s_public_address(m):
    m.cut = (0, 0, -1, -0.8)
    z = -2.2
    mic = m.part("paging-station", "Paging microphone", "A microphone with zone buttons on the reception desk. The person at the desk chooses where the call is heard.", role="input")
    mic.box("dark", 1.6, 2.0, 0.9, 0.98, 0.3, 0.6)
    mic.pipe("dark", [(1.8, 0.98, 0.45), (1.8, 1.25, 0.45), (1.8, 1.35, 0.6)], 0.02, bend=0.05, n=12)
    desk = m.part("desk", "Reception desk", "The desk, drawn as a ghost.", move=(0, 0, 0), role="context")
    desk.box(GHOST, 0.8, 2.8, 0, 0.9, 0.1, 0.8)
    amp = m.part("amplifier-rack", "Amplifier rack", "The mixer and the amplifiers. They raise the signal to the level the loudspeaker lines need.", role="processing")
    rack(amp, 3.2, 0, z=-1.9, h=1.6)
    lines = m.part("loudspeaker-lines", "Loudspeaker lines", "One pair of wires for each zone, from the amplifier to all the loudspeakers of that zone.", concept="aeco-00828", role="distribution")
    wire(lines, [(1.8, 0.9, 0.3), (1.8, 0.05, 0.3), (1.8, 0.05, -1.9), (2.85, 0.05, -1.9)], 0.025)
    spk = m.part("ceiling-loudspeakers", "Ceiling loudspeakers", "Loudspeakers in the ceilings, close together, so a call is clear everywhere without being loud anywhere.", role="terminal")
    for y in (2.9, 5.9):
        wire(lines, [(3.2, 1.6 if y < 3 else 2.9, z), (3.2, y, z), (-2.8, y, z)], 0.03)
        for x in (-2.8, -0.6, 1.6):
            wire(lines, [(x, y, z), (x, y, 1.2)], 0.025)
            for zz in (-0.6, 1.2):
                ceiling_disc(spk, x, y - 0.03, zz, 0.2)
    horn = m.part("horn-loudspeaker", "Horn loudspeaker", "A weatherproof loudspeaker on the outside wall, for the yard or the parking lot.", move=(-1.0, 0, 0), role="terminal")
    horn.cyl("paint", (-4.05, 2.4, 0.5), (-4.6, 2.3, 0.5), 0.08, r1=0.3, n=14)
    wire(lines, [(-2.8, 2.9, 0.5), (-4.0, 2.9, 0.5), (-4.0, 2.45, 0.5)], 0.025)
    shell(m)


@schematic("aeco-00465", "The communications systems of a two-storey building, as a schematic.",
           "One part for each system: the structured cabling with its racks and outlets, a distributed antenna system, a public address system and the audiovisual system of one room.",
           "the communications systems of a ghosted building")
def s_communications_systems(m):
    m.cut = (0, 0, -1, -0.8)
    z = -2.5
    sc = m.part("structured-cabling", "Structured cabling", "A rack on each floor, a backbone between them and a cable to every outlet. The other systems run over it.",
                concept="aeco-00635", role="network")
    for fl in (0, 3):
        rack(sc, 3.2, fl)
        wire(sc, [(3.0, fl + 2.0, -1.9), (3.0, fl + 2.6, -1.9), (3.0, fl + 2.6, z + 0.08), (-0.4, fl + 2.6, z + 0.08)], 0.035)
        for x in (-0.4, 1.2):
            wire(sc, [(x, fl + 2.6, z + 0.08), (x, fl + 0.55, z + 0.08)], 0.025)
            sc.box("paint", x - 0.14, x + 0.14, fl + 0.3, fl + 0.55, z, z + 0.1)
    wire(sc, [(3.4, 2.0, -2.1), (3.4, 3.0, -2.1)], 0.06)
    das = m.part("distributed-antenna-system", "Distributed antenna system", "A donor antenna on the roof and small antennas under the ceilings, so that mobile phones work indoors.",
                 concept="aeco-00637", role="wireless")
    das.cyl("steel", (-3.6, 6.0, -2.2), (-3.6, 7.2, -2.2), 0.05, n=12)
    das.box("paint", -3.75, -3.45, 6.6, 7.3, -2.15, -2.0)
    wire(das, [(-3.6, 6.0, -2.2), (-3.6, 2.75, -2.2)], 0.04)
    for y in (2.75, 5.75):
        wire(das, [(-3.6, y, -2.2), (-3.6, y, 1.6)], 0.03)
        for zz in (-0.2, 1.6):
            das.cyl("paint", (-3.6, y - 0.04, zz), (-3.6, y - 0.2, zz), 0.2, r1=0.1, n=12)
    pa = m.part("public-address", "Public address system", "An amplifier and ceiling loudspeakers for calls and announcements.", concept="aeco-00638", role="announcement")
    cab(pa, 2.0, 0.9, 0.6, 0.8)
    wire(pa, [(2.0, 1.7, z + 0.15), (2.0, 5.9, z + 0.15), (2.0, 5.9, 1.4)], 0.03)
    wire(pa, [(2.0, 2.9, z + 0.15), (2.0, 2.9, 1.4)], 0.03)
    for y in (2.9, 5.9):
        for zz in (-0.4, 1.4):
            ceiling_disc(pa, 2.0, y - 0.03, zz, 0.2)
    av = m.part("audiovisual", "Audiovisual system", "A display, a camera and ceiling microphones in the meeting room upstairs.", concept="aeco-00636", role="presentation")
    av.box("dark", -2.6, -0.9, 4.0, 5.0, z, z + 0.08)
    av.box("dark", -1.95, -1.55, 5.05, 5.2, z, z + 0.2)
    av.box("paint", -2.05, -1.45, 5.8, 5.87, -1.0, -0.4)
    wire(av, [(-1.75, 5.2, z + 0.05), (-1.75, 5.95, z + 0.05), (-1.75, 5.95, -0.7)], 0.025)
    shell(m)


# ---- Electronic safety and security ----
@schematic("aeco-00639", "A fire alarm system in a two-storey building, as a schematic.",
           "A control panel, smoke detectors under the ceilings, manual pull stations at the exits, horn strobes, a monitor on the sprinkler riser, an annunciator at the entrance and the circuits that join them.",
           "a fire alarm system in a ghosted building")
def s_fire_alarm(m):
    m.cut = (0, 0, -1, -0.8)
    z = -2.5
    facp = m.part("control-panel", "Fire alarm control panel", "The centre of the system. It watches every device, decides that there is a fire and starts the alarm.",
                  concept="aeco-00832", role="control")
    cab(facp, 2.8, 1.0, 0.8, 1.0, depth=0.2)
    det = m.part("smoke-detectors", "Smoke detectors", "Under the ceiling of each space. They sense smoke and tell the panel.", concept="aeco-00831", role="detection")
    pull = m.part("pull-stations", "Manual pull stations", "A red box at each exit. Anyone who sees a fire pulls the handle to raise the alarm.", role="detection")
    na = m.part("notification-appliances", "Horn strobes", "A horn and a flashing light. They tell everyone, hearing or deaf, to leave.", concept="aeco-00833", role="notification")
    circ = m.part("circuits", "Circuits", "One loop of cable for the detectors and pull stations, another for the horn strobes. The panel knows if a wire breaks.",
                  concept="aeco-00828", role="connection")
    wire(circ, [(2.6, 2.0, z + 0.1), (2.6, 5.9, z + 0.1), (2.6, 5.9, 0.0), (-2.8, 5.9, 0.0)], 0.03)
    wire(circ, [(2.6, 2.9, z + 0.1), (2.6, 2.9, 0.0), (-2.8, 2.9, 0.0)], 0.03)
    wire(circ, [(3.0, 2.0, z + 0.06), (3.0, 5.4, z + 0.06), (-3.7, 5.4, z + 0.06), (-3.7, 4.5, z + 0.06)], 0.03, "steel")
    wire(circ, [(3.0, 2.4, z + 0.06), (-3.7, 2.4, z + 0.06), (-3.7, 1.5, z + 0.06)], 0.03, "steel")
    for fl in (0, 3):
        for x in (-2.8, -0.4, 2.0):
            ceiling_disc(det, x, fl + 2.87, 0.0)
        pull.box("yellow", -3.85, -3.55, fl + 1.2, fl + 1.5, z, z + 0.1)
        na.box("paint", -1.0, -0.6, fl + 2.0, fl + 2.4, z, z + 0.12)
        na.cyl("glass", (-0.8, fl + 2.1, z + 0.12), (-0.8, fl + 2.1, z + 0.2), 0.08, n=12)
    mon = m.part("sprinkler-monitor", "Sprinkler flow monitor", "A switch on the sprinkler riser. When water flows, a head has opened, and the panel raises the alarm.", role="detection")
    mon.box("yellow", 3.5, 3.8, 1.3, 1.6, z + 0.2, z + 0.5)
    wire(mon, [(3.2, 1.45, z + 0.1), (3.5, 1.45, z + 0.3)], 0.03)
    sr = m.part("sprinkler-riser", "Sprinkler riser", "The riser of the sprinkler system, drawn as a ghost.", concept="aeco-00624", move=(0, 0, 0), role="context")
    sr.cyl(GHOST, (3.65, 0, z + 0.35), (3.65, 5.9, z + 0.35), 0.1, n=12)
    ann = m.part("annunciator", "Annunciator", "A small panel at the entrance. It shows the fire service where the alarm came from.", role="control")
    ann.box("paint", 3.88, 4.0, 1.2, 1.7, 1.2, 1.9)
    shell(m)


def doorway(p, x, z, fl=0.0, w=1.0, h=2.1):
    """A door in the back wall: the frame and the leaf, a little open."""
    p.solid("steel", K.cut(K.solid_box(x - w / 2 - 0.06, x + w / 2 + 0.06, fl, fl + h + 0.06, z - 0.08, z + 0.08), K.solid_box(x - w / 2, x + w / 2, fl - 1, fl + h, z - 1, z + 1)))
    p.box("wood", x - w / 2, x + w / 2, fl + 0.02, fl + h, z - 0.02, z + 0.02)


@schematic("aeco-00640", "An access control system at one door, as a schematic.",
           "A card reader beside the door, an electrified lock, a door contact, a request-to-exit sensor on the inside, the door controller with its power supply, and the server that holds who may enter.",
           "an access control system at a door in a ghosted building")
def s_access_control(m):
    z = -0.5
    door = m.part("door", "Door", "The door that is controlled, in a wall across the room.", concept="aeco-00603", move=(0, 0, 0), role="controlled opening")
    doorway(door, 0.0, z)
    wall = m.part("wall", "Wall", "The wall between the public side, at the front, and the secure side, behind.", concept="aeco-00602", move=(0, 0, 0), role="context")
    wall.solid(GHOST, K.cut(K.solid_box(-4, 4, 0, 3, z - 0.06, z + 0.06), K.solid_box(-0.56, 0.56, -1, 2.16, -2, 2)))
    rd = m.part("card-reader", "Card reader", "On the public side, beside the door. A person holds a card to it, and it sends the number of the card to the controller.",
                concept="aeco-00837", move=(0, 0, 0.8), role="input")
    rd.box("dark", 0.85, 1.05, 1.1, 1.4, z + 0.06, z + 0.12)
    lock = m.part("electrified-lock", "Electrified lock", "A lock that the controller releases for a few seconds when the card is accepted.", concept="aeco-00838", move=(0, 0, 0.5), role="output")
    lock.box("chrome", 0.38, 0.56, 0.95, 1.2, z - 0.07, z + 0.07)
    lock.cyl("chrome", (0.44, 1.05, z + 0.07), (0.44, 1.05, z + 0.2), 0.03, n=12)
    dc = m.part("door-contact", "Door contact", "A magnetic switch at the top of the frame. It tells the controller whether the door is open, held open or forced.",
                move=(0, 0.5, 0), role="input")
    dc.box("paint", 0.2, 0.45, 2.1, 2.18, z - 0.14, z - 0.06)
    rex = m.part("request-to-exit", "Request-to-exit sensor", "A motion sensor above the door on the secure side. It lets a person leave without a card and without setting off the alarm.",
                 move=(0, 0.5, -0.5), role="input")
    rex.box("paint", -0.2, 0.2, 2.3, 2.45, z - 0.2, z - 0.06)
    ctl = m.part("door-controller", "Door controller", "A cabinet above the ceiling or in a closet. It decides whether to release the lock and keeps a record of every use. Its power supply has a battery.",
                 role="control")
    cab(ctl, 2.6, 1.6, 0.8, 0.9, z=-2.5, depth=0.25)
    cb = m.part("cabling", "Cabling", "A cable from the controller to each device at the door.", concept="aeco-00828", role="connection")
    wire(cb, [(2.6, 2.5, -2.35), (2.6, 2.8, -2.35), (2.6, 2.8, z - 0.12), (0.95, 2.8, z - 0.12)], 0.03)
    wire(cb, [(0.95, 2.8, z - 0.12), (0.95, 1.25, z - 0.12)], 0.025)
    wire(cb, [(0.95, 2.8, z - 0.12), (0.3, 2.8, z - 0.12), (0.3, 2.18, z - 0.12)], 0.025)
    wire(cb, [(0.62, 2.8, z - 0.12), (0.62, 1.1, z - 0.12)], 0.025)
    sv = m.part("server", "Access control server", "The computer that holds the list of people and the doors each may use. It sends the list to every controller.", role="management")
    rack(sv, -3.0, 0, z=-2.0, h=1.6)
    wire(sv, [(-3.0, 1.6, -2.2), (-3.0, 2.9, -2.2), (2.4, 2.9, -2.2), (2.4, 2.5, -2.35)], 0.03, "steel")
    shell(m, storeys=1, roof=False)


@schematic("aeco-00641", "A video surveillance system in a building, as a schematic.",
           "Cameras indoors and outdoors, a network switch that also powers them, a recorder, a monitoring workstation and the cables between them.",
           "a video surveillance system in a ghosted building")
def s_video_surveillance(m):
    z = -2.5
    cams = m.part("cameras", "Cameras", "Dome cameras under the ceiling and a bullet camera on the outside wall. Each one sends its picture over the network.",
                  concept="aeco-00836", role="input")
    for x, zz in ((-3.0, 1.6), (0.5, 1.6), (-1.2, -1.6)):
        cams.cyl("paint", (x, 2.85, zz), (x, 2.75, zz), 0.16, n=12)
        cams.cyl("dark", (x, 2.75, zz), (x, 2.65, zz), 0.13, r1=0.05, n=12)
    cams.box("paint", 4.0, 4.15, 2.3, 2.5, 0.9, 1.1)
    cams.cyl("paint", (4.15, 2.35, 1.0), (4.6, 2.2, 1.3), 0.09, n=12)
    sw = m.part("network-switch", "Network switch", "It joins the cameras to the recorder, and it powers each camera through the same cable that carries the picture.",
                concept="aeco-00834", role="network")
    rk = m.part("rack", "Rack", "The cabinet that holds the switch and the recorder.", move=(0, 0, 0), role="support")
    rk.solid("steel", K.cut(K.solid_box(2.6, 3.4, 0, 1.8, -2.4, -1.7), K.solid_box(2.66, 3.34, 0.06, 1.74, -2.34, -1)))
    sw.box("dark", 2.68, 3.32, 1.4, 1.55, -2.3, -1.72)
    rec = m.part("recorder", "Video recorder", "It stores the pictures of every camera for some weeks, so that an event can be looked at later.", role="storage")
    rec.box("dark", 2.68, 3.32, 0.7, 1.15, -2.3, -1.72)
    cb = m.part("cabling", "Cabling", "One network cable from the switch to each camera.", concept="aeco-00828", role="connection")
    wire(cb, [(3.0, 1.8, -2.1), (3.0, 2.95, -2.1), (-3.0, 2.95, -2.1), (-3.0, 2.95, 1.6)], 0.03)
    wire(cb, [(0.5, 2.95, -2.1), (0.5, 2.95, 1.6)], 0.025)
    wire(cb, [(-1.2, 2.95, -2.1), (-1.2, 2.95, -1.6)], 0.025)
    wire(cb, [(3.2, 1.8, -2.1), (3.2, 2.95, -2.1), (3.8, 2.95, -2.1), (3.8, 2.95, 1.0), (3.8, 2.4, 1.0), (4.0, 2.4, 1.0)], 0.025)
    ws = m.part("workstation", "Monitoring workstation", "A screen where a guard watches the live pictures and plays back the recorded ones.", role="output")
    ws.box("dark", -0.6, 0.6, 1.0, 1.7, -0.55, -0.5)
    ws.box("dark", -0.08, 0.08, 0.75, 1.0, -0.56, -0.5)
    ws.box("dark", -0.3, 0.3, 0.75, 0.78, -0.7, -0.35)
    wire(ws, [(0.0, 0.75, -0.6), (0.0, 0.05, -0.6), (0.0, 0.05, -2.1), (2.6, 0.05, -2.1)], 0.025)
    desk = m.part("desk", "Desk", "The guard's desk, drawn as a ghost.", move=(0, 0, 0), role="context")
    desk.box(GHOST, -1.0, 1.0, 0, 0.75, -0.9, 0.0)
    shell(m, storeys=1)


@schematic("aeco-00642", "An intrusion detection system in a building, as a schematic.",
           "A control panel, a keypad at the entrance door, magnetic contacts on the door and the windows, motion detectors, a glass-break detector and a siren.",
           "an intrusion detection system in a ghosted building")
def s_intrusion_detection(m):
    z = -2.5
    panel = m.part("control-panel", "Control panel", "It watches every sensor while the system is armed and raises the alarm when one trips. It also calls the monitoring station.",
                   role="control")
    cab(panel, 2.9, 1.2, 0.7, 0.9, depth=0.2)
    kp = m.part("keypad", "Keypad", "Beside the entrance door. The last person out arms the system here, and the first one in disarms it with a code.", role="control")
    kp.box("dark", 3.9, 4.0, 1.2, 1.5, 0.0, 0.25)
    ct = m.part("contacts", "Door and window contacts", "A magnet on the leaf and a switch on the frame. Opening the door or a window breaks the pair apart.", role="detection")
    ct.box("paint", 3.86, 4.0, 2.1, 2.18, 0.5, 0.75)
    op = m.part("openings", "Door and windows", "The ways in, drawn as a ghost.", move=(0, 0, 0), role="context")
    op.box(GHOST, 3.97, 4.03, 0, 2.1, 0.4, 1.4)
    for x in (-2.6, 0.0):
        op.box(GHOST, x - 0.7, x + 0.7, 0.9, 2.1, z - 0.03, z + 0.03)
        ct.box("paint", x + 0.45, x + 0.7, 2.1, 2.18, z, z + 0.1)
    md = m.part("motion-detectors", "Motion detectors", "High in the corners. They sense the body heat of someone moving through the room.", role="detection")
    md.box("paint", -4.0, -3.8, 2.4, 2.65, 1.9, 2.2)
    md.box("paint", 1.5, 1.75, 2.4, 2.65, z, z + 0.18)
    gb = m.part("glass-break-detector", "Glass-break detector", "On the ceiling near the windows. It listens for the sound of breaking glass.", role="detection")
    ceiling_disc(gb, -1.3, 2.87, -1.5, 0.14)
    sr = m.part("siren", "Siren and strobe", "On the outside wall. It makes the alarm known to the neighbourhood and scares off the intruder.", move=(1.0, 0, 0), role="notification")
    sr.box("paint", 4.0, 4.2, 2.4, 2.9, -1.0, -0.5)
    sr.cyl("glass", (4.1, 2.9, -0.75), (4.1, 3.05, -0.75), 0.1, n=12)
    cb = m.part("cabling", "Cabling", "A cable from the panel to every sensor, the keypad and the siren. Cutting a cable trips the alarm too.", concept="aeco-00828", role="connection")
    wire(cb, [(2.9, 2.1, z + 0.08), (2.9, 2.95, z + 0.08), (-3.9, 2.95, z + 0.08), (-3.9, 2.95, 2.05), (-3.9, 2.65, 2.05)], 0.025)
    wire(cb, [(3.1, 2.1, z + 0.08), (3.1, 2.95, z + 0.08), (3.9, 2.95, z + 0.08), (3.9, 2.95, 0.6), (3.9, 2.18, 0.6)], 0.025)
    for x in (-2.0, 0.6):
        wire(cb, [(x, 2.95, z + 0.08), (x, 2.18, z + 0.08)], 0.02)
    wire(cb, [(3.9, 2.95, 0.12), (3.9, 1.5, 0.12)], 0.02)
    shell(m, storeys=1)


@schematic("aeco-00643", "A mass notification system for a building and its grounds, as a schematic.",
           "A control unit with a microphone for live voice messages, loudspeakers and message signs indoors, a high-power loudspeaker array on a pole outdoors, and the link that sends the same message to phones.",
           "a mass notification system in and around a ghosted building")
def s_mass_notification(m):
    m.cut = (0, 0, -1, -0.8)
    z = -2.5
    cu = m.part("control-unit", "Control unit", "The centre of the system. An operator chooses a recorded message or speaks live, and picks who should hear it.", role="control")
    cab(cu, 2.8, 0.9, 0.9, 1.2, depth=0.25)
    cu.pipe("dark", [(3.1, 1.3, z + 0.25), (3.1, 1.3, z + 0.45), (3.1, 1.45, z + 0.55)], 0.025, bend=0.05, n=12)
    spk = m.part("indoor-loudspeakers", "Indoor loudspeakers", "Loudspeakers in the ceilings, loud and clear enough for spoken words to be understood.", role="notification")
    sign = m.part("message-signs", "Message signs", "Lit signs that show the message as text, with a flashing light for those who cannot hear it.", role="notification")
    cb = m.part("cabling", "Cabling", "Loudspeaker circuits and a data line from the control unit to every device.", concept="aeco-00828", role="connection")
    for fl in (0, 3):
        y = fl + 2.9
        wire(cb, [(2.8, 2.1 if fl == 0 else 2.9, z + 0.12), (2.8, y, z + 0.12), (2.8, y, 0.2), (-2.8, y, 0.2)], 0.03)
        for x in (-2.8, -0.4, 2.0):
            ceiling_disc(spk, x, y - 0.03, 0.2, 0.2)
        sign.box("dark", -2.2, -0.8, fl + 2.1, fl + 2.45, z, z + 0.1)
        sign.cyl("glass", (-0.6, fl + 2.28, z + 0.05), (-0.6, fl + 2.28, z + 0.2), 0.1, n=12)
    out = m.part("outdoor-loudspeaker-array", "Outdoor loudspeaker array", "A stack of horns on a pole. It carries a voice message across the whole site.", move=(1.5, 0, 0), role="notification")
    out.cyl("galvanized", (6.5, 0, 1.0), (6.5, 6.4, 1.0), 0.12, r1=0.07, n=12)
    for y in (5.2, 5.8, 6.4):
        out.cyl("paint", (6.5, y, 1.0), (6.5, y + 0.4, 1.0), 0.5, r1=0.12, n=16)
    wire(cb, [(3.2, 0.9, z + 0.12), (3.2, -0.5, z + 0.12), (3.2, -0.5, 1.0), (6.5, -0.5, 1.0), (6.5, 0.0, 1.0)], 0.03)
    gw = m.part("alert-gateway", "Phone and network alerts", "A link to the network. It sends the same message as text to phones, computers and email.", role="notification")
    gw.box("steel", 1.5, 2.1, 1.3, 1.5, z, z + 0.3)
    gw.cyl("steel", (1.6, 1.5, z + 0.15), (1.6, 1.9, z + 0.15), 0.02, n=12)
    gw.cyl("steel", (2.0, 1.5, z + 0.15), (2.0, 1.9, z + 0.15), 0.02, n=12)
    wire(gw, [(2.1, 1.4, z + 0.15), (2.35, 1.4, z + 0.15)], 0.025)
    shell(m)


@schematic("aeco-00466", "The electronic safety and security systems of a two-storey building, as a schematic.",
           "One part for each system: fire alarm, access control at a door, video surveillance, intrusion detection and mass notification.",
           "the electronic safety and security systems of a ghosted building")
def s_security_systems(m):
    m.cut = (0, 0, -1, -0.8)
    z = -2.5
    fa = m.part("fire-alarm", "Fire alarm system", "A panel, smoke detectors under the ceilings and horn strobes. It finds a fire and tells people to leave.",
                concept="aeco-00639", role="life safety")
    cab(fa, 3.2, 1.0, 0.7, 1.0, depth=0.2)
    wire(fa, [(3.2, 2.0, z + 0.1), (3.2, 5.9, z + 0.1), (3.2, 5.9, 0.8), (-2.4, 5.9, 0.8)], 0.025)
    wire(fa, [(3.2, 2.9, z + 0.1), (3.2, 2.9, 0.8), (-2.4, 2.9, 0.8)], 0.025)
    for fl in (0, 3):
        for x in (-2.4, 0.4):
            ceiling_disc(fa, x, fl + 2.87, 0.8)
        fa.box("paint", 1.6, 2.0, fl + 2.0, fl + 2.4, z, z + 0.12)
    ac = m.part("access-control", "Access control system", "A card reader and an electrified lock at a door, and the controller that decides who may pass.",
                concept="aeco-00640", role="security")
    doorway(ac, -1.0, z + 0.08)
    ac.box("dark", -0.3, -0.1, 1.1, 1.4, z, z + 0.08)
    cab(ac, 0.5, 1.7, 0.5, 0.6, depth=0.15)
    wire(ac, [(0.25, 2.0, z + 0.06), (-0.2, 2.0, z + 0.06), (-0.2, 1.4, z + 0.06)], 0.025)
    vs = m.part("video-surveillance", "Video surveillance system", "Cameras indoors and out, and a recorder that keeps their pictures.", concept="aeco-00641", role="security")
    for x, y, zz in ((-3.2, 2.85, 1.8), (-3.2, 5.85, 1.8)):
        vs.cyl("paint", (x, y, zz), (x, y - 0.1, zz), 0.16, n=12)
        vs.cyl("dark", (x, y - 0.1, zz), (x, y - 0.2, zz), 0.13, r1=0.05, n=12)
    vs.box("paint", 4.0, 4.15, 2.3, 2.5, 1.4, 1.6)
    vs.cyl("paint", (4.15, 2.35, 1.5), (4.6, 2.2, 1.8), 0.09, n=12)
    vs.box("dark", 2.0, 2.7, 3.9, 4.3, z, z + 0.4)
    wire(vs, [(2.0, 4.1, z + 0.2), (-3.9, 4.1, z + 0.2), (-3.9, 4.1, 1.8), (-3.9, 5.75, 1.8), (-3.36, 5.75, 1.8)], 0.025)
    idp = m.part("intrusion-detection", "Intrusion detection system", "A keypad, a contact on the door and motion detectors. It raises an alarm when someone enters while the building is closed.",
                 concept="aeco-00642", role="security")
    idp.box("dark", -2.2, -1.95, 1.2, 1.5, z, z + 0.08)
    idp.box("paint", -1.3, -1.05, 2.16, 2.24, z + 0.1, z + 0.2)
    idp.box("paint", -4.0, -3.8, 2.4, 2.65, -2.3, -2.0)
    mn = m.part("mass-notification", "Mass notification system", "Loudspeakers and signs, indoors and out, for spoken instructions in any emergency.", concept="aeco-00643", role="life safety")
    mn.cyl("galvanized", (6.0, 0, 0.0), (6.0, 6.0, 0.0), 0.11, r1=0.07, n=12)
    for y in (5.0, 5.6):
        mn.cyl("paint", (6.0, y, 0.0), (6.0, y + 0.4, 0.0), 0.5, r1=0.12, n=16)
    mn.box("dark", 0.4, 1.4, 5.1, 5.4, z, z + 0.1)
    shell(m)


# ---- Building automation ----
@schematic("aeco-00644", "A building automation system in a two-storey building, as a schematic.",
           "An operator workstation, a network, a controller at the air handling unit and one on each floor, room sensors, and the actuators that move valves and dampers.",
           "a building automation system in a ghosted building")
def s_building_automation(m):
    m.cut = (0, 0, -1, -0.8)
    z = -2.5
    ws = m.part("workstation", "Operator workstation", "The screen where the building operator sees every system, changes set points and reads the alarms.", role="management")
    ws.box("dark", 2.5, 3.5, 1.0, 1.6, -1.55, -1.5)
    ws.box("dark", 2.92, 3.08, 0.75, 1.0, -1.56, -1.5)
    ws.box(GHOST, 2.2, 3.8, 0, 0.75, -1.9, -1.1)
    net = m.part("network", "Network", "The cable that joins the workstation and all the controllers, so they share what they measure.", concept="aeco-00828", role="network")
    wire(net, [(3.0, 0.75, -1.6), (3.0, 0.05, -1.6), (3.0, 0.05, z + 0.1), (1.2, 0.05, z + 0.1), (1.2, 6.5, z + 0.1), (-0.9, 6.5, z + 0.1)], 0.035)
    ctl = m.part("controllers", "Controllers", "Small computers near the equipment. Each one reads its sensors and drives its actuators by itself, even if the network is down.",
                 role="control")
    cab(ctl, -0.9, 6.2, 0.5, 0.6, z=-2.3, depth=0.2)
    for fl in (0, 3):
        cab(ctl, 1.2, fl + 1.3, 0.5, 0.7, depth=0.2)
    sen = m.part("sensors", "Room sensors", "They measure the temperature, and often the humidity and carbon dioxide, of each room.", role="input")
    act = m.part("actuators", "Actuators", "Motors on valves and dampers. They carry out what the controller decides.", role="output")
    sig = m.part("signal-wiring", "Signal wiring", "A pair of wires from a controller to each of its sensors and actuators.", concept="aeco-00828", role="connection")
    for fl in (0, 3):
        wire(sig, [(0.95, fl + 1.6, z + 0.08), (-3.0, fl + 1.6, z + 0.08)], 0.02)
        wire(sig, [(1.0, fl + 2.0, z + 0.08), (1.0, fl + 2.55, z + 0.08), (-2.0, fl + 2.55, z + 0.08), (-2.0, fl + 2.55, -1.8)], 0.02)
        for x in (-3.0, -1.0):
            sen.box("paint", x - 0.12, x + 0.12, fl + 1.45, fl + 1.75, z, z + 0.08)
        act.box("yellow", -2.2, -1.8, fl + 2.45, fl + 2.7, -1.8, -1.5)
    eq = m.part("equipment", "Controlled equipment", "The air handling unit and a variable air volume box on each floor, drawn as a ghost.", concept="aeco-00817", move=(0, 0, 0), role="context")
    eq.box(GHOST, -3.4, -1.2, 6.0, 7.2, -2.1, -0.9)
    for fl in (0, 3):
        eq.box(GHOST, -2.4, -1.6, fl + 2.2, fl + 2.7, -1.5, -0.7)
    act.box("yellow", -1.2, -0.9, 6.5, 6.8, -1.7, -1.3)
    wire(sig, [(-0.9, 6.2, -2.2), (-0.9, 6.1, -2.2), (-0.9, 6.1, -1.5), (-0.9, 6.5, -1.5)], 0.02)
    shell(m)


@schematic("aeco-00645", "A lighting control system on one floor, as a schematic.",
           "A relay and dimming panel, an occupancy sensor and a daylight sensor on the ceiling, a wall station at the door, and the luminaires they control in two zones.",
           "a lighting control system on one floor of a ghosted building")
def s_lighting_control(m):
    z = -2.5
    panel = m.part("control-panel", "Relay and dimming panel", "It switches and dims each lighting zone, by the clock and by what the sensors report.", role="control")
    cab(panel, -3.2, 0.9, 0.8, 1.3)
    occ = m.part("occupancy-sensor", "Occupancy sensor", "On the ceiling. It turns the lights off some minutes after the last person has left.", role="input")
    ceiling_disc(occ, 0.0, 2.87, 0.0, 0.18)
    day = m.part("daylight-sensor", "Daylight sensor", "Near the windows. It measures the daylight, and the panel dims the row of lights by the windows to match.", role="input")
    ceiling_disc(day, 2.4, 2.87, 1.9, 0.13, "dark")
    wsn = m.part("wall-station", "Wall station", "Buttons at the door. People choose a scene or raise and lower the light by hand.", role="input")
    wsn.box("paint", 3.25, 3.55, 1.15, 1.45, z, z + 0.1)
    za = m.part("window-zone", "Luminaires, window zone", "The row beside the windows. It is dimmed first when there is daylight.", concept="aeco-00827", move=(0, -0.6, 0), role="output")
    zb = m.part("inner-zone", "Luminaires, inner zone", "The row away from the windows.", concept="aeco-00827", move=(0, -0.6, 0), role="output")
    for x in (-2.4, 0.0, 2.4):
        lamp(za, x, 2.85, 1.2, 1.3, 0.35)
        lamp(zb, x, 2.85, -1.2, 1.3, 0.35)
    wr = m.part("control-wiring", "Power and control wiring", "A circuit from the panel to each zone, and a low-voltage cable to the sensors and the wall station.", concept="aeco-00828", role="connection")
    wire(wr, [(-3.4, 2.2, z + 0.15), (-3.4, 2.95, z + 0.15), (-3.4, 2.95, -1.2), (2.4, 2.95, -1.2)], 0.03, "steel")
    wire(wr, [(-3.0, 2.2, z + 0.15), (-3.0, 2.95, z + 0.15), (-3.0, 2.95, 1.2), (2.4, 2.95, 1.2)], 0.03, "steel")
    wire(wr, [(-3.2, 2.2, z + 0.1), (-3.2, 2.9, z + 0.1), (-3.2, 2.9, 0.0), (0.0, 2.9, 0.0)], 0.02)
    wire(wr, [(0.0, 2.9, 0.0), (2.4, 2.9, 0.0), (2.4, 2.9, 1.9)], 0.02)
    wire(wr, [(2.4, 2.9, 0.0), (3.4, 2.9, 0.0), (3.4, 2.9, z + 0.05), (3.4, 1.45, z + 0.05)], 0.02)
    win = m.part("windows", "Windows", "The windows in the front wall, drawn as a ghost.", move=(0, 0, 0), role="context")
    win.box(GHOST, -3.4, 3.4, 0.9, 2.4, 2.47, 2.53)
    shell(m, storeys=1)


@schematic("aeco-00646", "An energy metering system in a two-storey building, as a schematic.",
           "The main electricity meter at the service, a submeter at the panelboard of each floor, pulse meters on the water and gas pipes, a data collector and the display that shows who used what.",
           "an energy metering system in a ghosted building")
def s_energy_metering(m):
    m.cut = (0, 0, -1, -0.8)
    z = -2.5
    mm = m.part("main-meter", "Main meter", "At the electrical service. It measures everything the building takes from the utility.", role="measurement")
    mm.box("paint", 3.0, 3.6, 1.2, 1.9, z, z + 0.25)
    mm.cyl("glass", (3.3, 1.6, z + 0.25), (3.3, 1.6, z + 0.37), 0.17, n=16)
    sub = m.part("submeters", "Submeters", "A meter at each panelboard. It measures one floor or one tenant, so the use can be split and compared.", role="measurement")
    el = m.part("electrical-equipment", "Switchboard and panelboards", "The equipment that is metered, drawn as a ghost.", concept="aeco-00823", move=(0, 0, 0), role="context")
    el.box(GHOST, 1.2, 2.6, 0, 2.0, z, z + 0.5)
    for y in (1.0, 4.0):
        el.box(GHOST, -1.3, -0.5, y, y + 1.1, z, z + 0.3)
        sub.box("paint", -0.35, 0.05, y + 0.4, y + 0.9, z, z + 0.18)
        sub.box("dark", -0.28, -0.02, y + 0.65, y + 0.82, z + 0.18, z + 0.2)
    pm = m.part("pulse-meters", "Water and gas meters", "Meters on the water and gas services. Each sends a pulse for every unit that passes.", role="measurement")
    pipes = m.part("services", "Water and gas services", "The pipes that are metered, drawn as a ghost.", concept="aeco-00813", move=(0, 0, 0), role="context")
    for x in (-3.4, -2.6):
        pipes.cyl(GHOST, (x, 0, z + 0.25), (x, 2.6, z + 0.25), 0.08, n=12)
        pm.cyl("steel", (x, 0.8, z + 0.25), (x, 1.15, z + 0.25), 0.18, n=14)
    dc = m.part("data-collector", "Data collector", "A small box that reads all the meters every few minutes and passes the readings on.", role="collection")
    cab(dc, 0.8, 2.9, 0.5, 0.5, depth=0.15)
    cb = m.part("data-cabling", "Data cabling", "A cable from each meter to the data collector.", concept="aeco-00828", role="connection")
    wire(cb, [(3.3, 1.9, z + 0.1), (3.3, 3.1, z + 0.1), (1.05, 3.1, z + 0.1)], 0.025)
    wire(cb, [(-0.15, 1.9, z + 0.08), (-0.15, 3.15, z + 0.08), (0.55, 3.15, z + 0.08)], 0.025)
    wire(cb, [(-0.15, 4.4, z + 0.08), (-0.15, 3.15, z + 0.08)], 0.025)
    wire(cb, [(-3.4, 1.15, z + 0.25), (-3.4, 2.75, z + 0.1), (0.8, 2.75, z + 0.1), (0.8, 2.9, z + 0.1)], 0.025)
    wire(cb, [(-2.6, 1.15, z + 0.25), (-2.6, 2.75, z + 0.1)], 0.025)
    ds = m.part("display", "Energy display", "A screen that shows the use of each floor against its target, for the operator and for the people in the building.", role="reporting")
    ds.box("dark", 1.8, 3.2, 4.0, 4.9, z, z + 0.08)
    wire(ds, [(0.8, 3.4, z + 0.08), (0.8, 4.4, z + 0.08), (1.8, 4.4, z + 0.04)], 0.025)
    shell(m)


@schematic("aeco-00467", "The building automation of a two-storey building, as a schematic.",
           "One part for each system on a shared network: the building automation system that runs the HVAC, the lighting control system and the energy metering system.",
           "the building automation of a ghosted building")
def s_building_automation_group(m):
    m.cut = (0, 0, -1, -0.8)
    z = -2.5
    net = m.part("network", "Shared network", "One network joins the three systems, so the operator sees them on one screen.", concept="aeco-00828", role="network")
    net.box("dark", 2.6, 3.6, 1.0, 1.6, -1.55, -1.5)
    net.box("dark", 3.02, 3.18, 0.75, 1.0, -1.56, -1.5)
    net.box(GHOST, 2.3, 3.9, 0, 0.75, -1.9, -1.1)
    wire(net, [(3.1, 0.75, -1.6), (3.1, 0.05, -1.6), (3.1, 0.05, z + 0.1), (1.6, 0.05, z + 0.1), (1.6, 5.0, z + 0.1)], 0.04)
    bas = m.part("building-automation-system", "Building automation system", "Controllers, sensors and actuators that run the heating, cooling and ventilation.",
                 concept="aeco-00644", role="control")
    li = m.part("lighting-control", "Lighting control system", "A panel, sensors and wall stations that switch and dim the lights.", concept="aeco-00645", role="control")
    for fl in (0, 3):
        cab(bas, 0.9, fl + 1.2, 0.5, 0.7, depth=0.2)
        wire(bas, [(0.65, fl + 1.5, z + 0.08), (-0.6, fl + 1.5, z + 0.08)], 0.02)
        bas.box("paint", -0.84, -0.6, fl + 1.35, fl + 1.65, z, z + 0.08)
        wire(bas, [(0.9, fl + 1.9, z + 0.08), (0.9, fl + 2.5, z + 0.08), (0.9, fl + 2.5, -1.2)], 0.02)
        bas.box("yellow", 0.7, 1.1, fl + 2.4, fl + 2.65, -1.2, -0.9)
        bas.box(GHOST, 0.5, 1.3, fl + 2.2, fl + 2.7, -0.9, 0.0)
        cab(li, -2.6, fl + 1.2, 0.5, 0.7, depth=0.2)
        wire(li, [(-2.6, fl + 1.9, z + 0.1), (-2.6, fl + 2.95, z + 0.1), (-2.6, fl + 2.95, 1.0)], 0.025, "steel")
        for zz in (-0.6, 1.0):
            lamp(li, -2.6, fl + 2.85, zz, 1.2, 0.35)
        ceiling_disc(li, -1.6, fl + 2.87, 0.2, 0.15)
        wire(li, [(-2.6, fl + 2.95, 0.2), (-1.6, fl + 2.95, 0.2)], 0.02)
        wire(net, [(1.6, fl + 1.0, z + 0.1), (-2.6, fl + 1.0, z + 0.1), (-2.6, fl + 1.2, z + 0.1)], 0.03)
    em = m.part("energy-metering", "Energy metering system", "Meters on the electricity, water and gas, and the collector that reads them.", concept="aeco-00646", role="measurement")
    em.box("paint", 2.4, 3.0, 3.6, 4.3, z, z + 0.25)
    em.cyl("glass", (2.7, 4.0, z + 0.25), (2.7, 4.0, z + 0.37), 0.17, n=16)
    em.box("paint", 3.3, 3.7, 3.7, 4.2, z, z + 0.18)
    wire(em, [(2.4, 3.9, z + 0.1), (1.6, 3.9, z + 0.1)], 0.025)
    shell(m)


# ---- Substructure ----
def stub(p, x, z, y0=0.0, h=1.2, s=0.4):
    """The foot of a column, as a ghost."""
    p.box(GHOST, x - s / 2, x + s / 2, y0, y0 + h, z - s / 2, z + s / 2)


@schematic("aeco-00584", "The kinds of shallow foundation under one building, as a schematic.",
           "Two spread footings joined by a grade beam, a strip footing under a wall, and a mat foundation under a group of columns, all close to the surface in ghosted ground.",
           "shallow foundations in ghosted ground")
def s_shallow_foundation(m):
    m.cut = (0, 0, -1, 1.5)
    sf = m.part("spread-footings", "Spread footings", "A pad of concrete under each column. It spreads the load of the column over enough soil to carry it.",
                concept="aeco-01001", role="bearing")
    for x in (-4.0, -1.0):
        sf.box("concrete", x - 0.8, x + 0.8, -1.2, -0.75, 0.7, 2.3)
        sf.box("concrete", x - 0.25, x + 0.25, -0.75, 0.0, 1.25, 1.75)
    m.part("grade-beam", "Grade beam", "A concrete beam at ground level between two footings. It ties them together and carries the wall above across the gap.",
           concept="aeco-01004", move=(0, 0.8, 0), role="tie").box("concrete", -3.75, -1.25, -0.6, 0.0, 1.3, 1.7)
    m.part("strip-footing", "Strip footing", "A long strip of concrete under a wall. It spreads the load of the wall along its whole length.",
           concept="aeco-01002", role="bearing").box("concrete", -5.0, 0.0, -1.2, -0.85, -2.4, -1.6)
    m.part("mat-foundation", "Mat foundation", "One thick slab under several columns. It is used where the loads are heavy or the soil is weak, so the footings would touch anyway.",
           concept="aeco-01003", role="bearing").box("concrete", 1.5, 5.0, -1.2, -0.5, -2.4, 2.4)
    above = m.part("structure-above", "Columns and wall", "What the foundations carry, drawn as a ghost.", move=(0, 1.0, 0), role="context")
    for x in (-4.0, -1.0):
        stub(above, x, 1.5)
    above.box(GHOST, -5.0, 0.0, -0.85, 1.2, -2.15, -1.85)
    for x in (2.3, 4.2):
        for z in (-1.5, 1.5):
            stub(above, x, z, y0=-0.5, h=1.7)
    ground(m, -5.6, 5.6, -3.0, 3.0, depth=1.8)


@schematic("aeco-00585", "The kinds of deep foundation, as a schematic.",
           "A group of four piles under a pile cap, a drilled shaft and a helical pile. Each goes down through soft soil to a layer that can carry the load.",
           "deep foundations through ghosted soft soil to a bearing layer")
def s_deep_foundation(m):
    m.cut = (0, 0, -1, 0.0)
    piles = m.part("piles", "Piles", "Long members driven into the ground. They carry the load down to firm ground, or pass it to the soil by friction along their length.",
                   concept="aeco-01005", move=(0, -1.5, 0), role="bearing")
    for x in (-4.0, -2.8):
        for z in (-0.6, 0.6):
            piles.cyl("concrete", (x, -1.0, z), (x, -6.4, z), 0.2, n=12)
    m.part("pile-cap", "Pile cap", "A block of concrete on top of the piles. It shares the load of one column between them.",
           concept="aeco-01007", role="transfer").box("concrete", -4.6, -2.2, -1.0, -0.1, -1.2, 1.2)
    ds = m.part("drilled-shaft", "Drilled shaft", "A deep hole, drilled and filled with reinforced concrete. One shaft can carry a column by itself.",
                concept="aeco-01006", role="bearing")
    ds.cyl("concrete", (0.3, -0.1, 0), (0.3, -6.0, 0), 0.5, n=20)
    ds.cyl("concrete", (0.3, -6.0, 0), (0.3, -6.5, 0), 0.5, r1=0.85, n=20)
    hp = m.part("helical-pile", "Helical pile", "A steel shaft with screw plates, turned into the ground by a machine. It suits light loads and tight sites.",
                concept="aeco-01063", role="bearing")
    hp.cyl("steel", (3.3, -0.1, 0), (3.3, -4.6, 0), 0.07, n=12)
    for y in (-4.4, -3.5, -2.6):
        hp.cyl("steel", (3.3, y, 0), (3.3, y + 0.06, 0), 0.4, n=16)
    hp.box("steel", 3.05, 3.55, -0.1, 0.0, -0.25, 0.25)
    above = m.part("columns", "Columns", "The feet of the columns that the foundations carry, drawn as a ghost.", move=(0, 1.0, 0), role="context")
    stub(above, -3.4, 0.0, y0=-0.1, h=1.4)
    stub(above, 0.3, 0.0, y0=-0.1, h=1.4)
    stub(above, 3.3, 0.0, h=1.3, s=0.25)
    m.part("bearing-stratum", "Bearing stratum", "Dense soil or rock, deep down. It is strong enough to carry the building.",
           move=(0, -2.5, 0), role="ground").box("gravel", -5.4, 4.6, -7.6, -5.6, -1.8, 1.8)
    ground(m, -5.4, 4.6, -1.8, 1.8, depth=5.6, label="Soft soil", note="Weak soil near the surface, drawn as a ghost. A shallow footing in it would settle too much.")


@schematic("aeco-00588", "Below-grade waterproofing on a basement wall, as a schematic.",
           "A length of basement wall on its footing with the floor slab, a waterproofing membrane on the outside face, a drainage board over it, a perforated drain pipe in gravel at the footing, a waterstop in the joint and a vapor retarder under the slab. The outside is at the front.",
           "below-grade waterproofing on a basement wall, the layers pulled apart")
def s_below_grade_waterproofing(m):
    m.cut = (-1, 0, 0, 0.0)
    m.poster_pull = 0.7
    st = m.part("structure", "Basement wall, footing and slab", "The concrete that must be kept dry. Concrete alone lets water through at joints and cracks.",
                concept="aeco-00586", move=(0, 0, 0), role="substrate")
    st.box("concrete", -2.2, 2.2, -3.3, -2.9, -0.9, 0.6)
    st.box("concrete", -2.2, 2.2, -2.9, 0.3, -0.3, 0.0)
    st.box("concrete", -2.2, 2.2, -2.9, -2.75, -3.0, -0.3)
    m.part("waterstop", "Waterstop", "A strip cast into the joint between the footing and the wall. It blocks the path of water through the joint.",
           move=(-1.2, 0, 0), role="seal").box("dark", -2.4, 2.4, -3.0, -2.8, -0.18, -0.12)
    mem = m.part("membrane", "Waterproofing membrane", "A continuous sheet or coating on the outside face of the wall, carried down over the footing. This is the layer that stops the water.",
                 concept="aeco-00795", move=(0, 0, 0.7), role="barrier")
    mem.extrude("dark", K.swap([(0.0, -2.9), (0.6, -2.9), (0.6, -2.87), (0.03, -2.87), (0.03, 0.15), (0.0, 0.15)]), "x", -2.2, 2.2)
    m.part("drainage-board", "Drainage and protection board", "A dimpled sheet over the membrane. It protects the membrane from the backfill and lets water run down to the drain.",
           move=(0, 0, 1.4), role="drainage").box("plastic", -2.2, 2.2, -2.87, 0.0, 0.03, 0.1)
    fd = m.part("footing-drain", "Footing drain", "A perforated pipe in a bed of gravel beside the footing. It collects the water and leads it away, so no pressure builds up against the wall.",
                concept="aeco-00813", move=(0, 0, 2.2), role="drainage")
    fd.solid("gravel", K.cut(K.solid(lambda s: s.extrude(None, K.swap([(0.1, -2.87), (0.9, -2.87), (1.2, -3.3), (0.6, -3.3), (0.6, -2.9), (0.1, -2.9)]), "x", -2.0, 1.2)),
                             K.solid(lambda s: s.cyl(None, (-3, -3.05, 0.82), (3, -3.05, 0.82), 0.12, n=16))))
    fd.cyl("plastic", (-2.4, -3.05, 0.82), (2.4, -3.05, 0.82), 0.11, n=16)
    m.part("vapor-retarder", "Under-slab vapor retarder", "A sheet under the floor slab. It keeps ground moisture from rising through the slab.",
           concept="aeco-00796", move=(0, -0.7, 0), role="barrier").box("film", -2.2, 2.2, -2.93, -2.9, -3.0, -0.9)
    bf = m.part("backfill", "Backfill", "The soil against the wall, drawn as a ghost.", move=(0, 0, 0), role="context")
    bf.box(GHOST, -2.2, 2.2, -3.3, 0.0, 1.2, 2.6)


@schematic("aeco-00589", "A soil gas mitigation system under a slab on grade, as a schematic.",
           "A layer of gravel under the slab, a sealed membrane over it, a perforated collection pipe, and a vent pipe with a fan that draws the soil gas up through the building and lets it out above the roof.",
           "a soil gas mitigation system under a ghosted building")
def s_soil_gas(m):
    m.cut = (0, 0, -1, 0.0)
    m.part("slab", "Slab on grade", "The ground floor. Its cracks and joints are sealed so that gas cannot leak through.", concept="aeco-00587",
           move=(0, 1.0, 0), role="floor").solid("concrete", K.cut(K.solid_box(-4, 4, -0.15, 0, -2.5, 2.5), K.solid(lambda s: s.cyl(None, (2.8, -1, -1.6), (2.8, 1, -1.6), 0.12))))
    m.part("membrane", "Gas membrane", "A sheet under the slab, taped at every lap and round every pipe. It stops radon, methane or vapours from the soil.",
           concept="aeco-00796", move=(0, 0.5, 0), role="barrier").box("dark", -4, 4, -0.19, -0.16, -2.5, 2.5)
    m.part("gravel-layer", "Gas-permeable layer", "Clean gravel under the membrane. Gas moves freely through it to the collection pipe.", concept="aeco-00785",
           move=(0, 0, 0), role="collection").box("gravel", -4, 4, -0.5, -0.2, -2.5, 2.5)
    pipe = m.part("collection-pipe", "Collection pipe", "A perforated pipe laid in the gravel. The fan pulls the gas out of the gravel through it.", concept="aeco-00813",
                  move=(0, -0.8, 0), role="collection")
    pipe.pipe("plastic", [(-3.4, -0.62, -1.6), (2.8, -0.62, -1.6), (2.8, -0.62, 1.6), (-3.4, -0.62, 1.6)], 0.1, bend=0.4)
    m.part("vent-riser", "Vent riser", "A solid pipe from the collection pipe up through the building to above the roof.", concept="aeco-00813",
           move=(0, 1.0, 0), role="exhaust").pipe("plastic", [(2.8, -0.55, -1.6), (2.8, 4.1, -1.6)], 0.09)
    fan = m.part("fan", "Fan", "A small fan on the riser, near the top. It keeps the space under the slab at a lower pressure than the rooms, so gas flows to the pipe and not into the building.",
                 move=(0, 1.6, 0), role="mover")
    fan.cyl("paint", (2.8, 2.3, -1.6), (2.8, 2.7, -1.6), 0.25, n=16)
    cap = m.part("discharge", "Discharge", "The open end above the roof, away from windows. The gas thins out in the outside air.", move=(0, 2.2, 0), role="exhaust")
    cap.cyl("steel", (2.8, 4.1, -1.6), (2.8, 4.2, -1.6), 0.2, n=12)
    shell(m, storeys=1, floor=False)
    ground(m, -4.6, 4.6, -3.1, 3.1, depth=1.2, top=-0.5, note="The soil under the building, where the gas comes from, drawn as a ghost.")


@schematic("aeco-00456", "The substructure of a building, as a schematic.",
           "Half of the building has a basement, with basement walls, waterproofing and a slab on grade; the other half stands on spread footings and on piles. A gravel layer and a vent pipe deal with soil gas.",
           "the substructure of a building in ghosted ground")
def s_substructure(m):
    m.cut = (0, 0, -1, 0.0)
    wp = m.part("waterproofing", "Below-grade waterproofing", "A membrane on the outside of the basement walls. It keeps ground water out.", concept="aeco-00588",
                move=(-1.0, 0, 1.0), role="barrier")
    wp.solid("dark", K.cut(K.solid_box(-5.06, 0.0, -3.0, -0.1, -2.86, 2.86), K.solid_box(-5.0, 1, -4, 1, -2.8, 2.8)))
    bw = m.part("basement-walls", "Basement walls", "Concrete walls that hold back the soil and carry the building above.", concept="aeco-00586", role="enclosure")
    bw.solid("concrete", K.cut(K.solid_box(-5.0, 0.0, -3.0, 0.0, -2.8, 2.8), K.solid_box(-4.7, 1, -4, 1, -2.5, 2.5)))
    m.part("slab-on-grade", "Slab on grade", "The basement floor, cast on the ground.", concept="aeco-00587", move=(0, -0.6, 0),
           role="floor").box("concrete", -4.7, 0.0, -3.0, -2.85, -2.5, 2.5)
    sg = m.part("soil-gas-mitigation", "Soil gas mitigation", "Gravel under the slab and a vent pipe. They lead soil gas away before it enters the basement.",
                concept="aeco-00589", move=(0, -1.2, 0), role="protection")
    sg.box("gravel", -4.7, 0.0, -3.3, -3.0, -2.5, 2.5)
    sg.pipe("plastic", [(-4.4, -3.15, -2.2), (-4.4, 0.9, -2.2)], 0.08)
    sh = m.part("shallow-foundation", "Shallow foundation", "Strip footings under the basement walls and spread footings under the columns. They bear on soil near the surface.",
                concept="aeco-00584", move=(0, -1.8, 0), role="bearing")
    sh.solid("concrete", K.cut(K.solid_box(-5.4, 0.0, -3.4, -3.0, -3.2, 3.2), K.solid_box(-4.3, 1, -4, 1, -2.1, 2.1)))
    for z in (-2.0, 2.0):
        sh.box("concrete", 1.0, 2.6, -1.3, -0.85, z - 0.8, z + 0.8)
        sh.box("concrete", 1.55, 2.05, -0.85, 0.0, z - 0.25, z + 0.25)
    dp = m.part("deep-foundation", "Deep foundation", "Piles under a pile cap. They take a heavy column load down to firm ground.", concept="aeco-00585",
                move=(0, -2.4, 0), role="bearing")
    for z in (-2.0, 2.0):
        dp.box("concrete", 3.8, 5.4, -0.9, 0.0, z - 0.8, z + 0.8)
        for dx in (-0.45, 0.45):
            for dz in (-0.45, 0.45):
                dp.cyl("concrete", (4.6 + dx, -0.9, z + dz), (4.6 + dx, -4.6, z + dz), 0.16, n=12)
    above = m.part("superstructure", "Superstructure", "The feet of the columns and the ground floor above, drawn as a ghost.", concept="aeco-00457", move=(0, 1.2, 0), role="context")
    for x in (1.8, 4.6):
        for z in (-2.0, 2.0):
            stub(above, x, z)
    above.box(GHOST, -5.0, 5.4, 0.0, 0.15, -2.8, 2.8)
    ground(m, -5.8, 5.8, -3.5, 3.5, depth=3.4)


# ---- Superstructure ----
@schematic("aeco-00590", "A steel structural frame of two storeys, as a schematic.",
           "Six columns on base plates, girders between the columns, beams that span between the girders, and the connections where they meet.",
           "a two-storey steel structural frame")
def s_structural_frame(m):
    xs, zs = (-4.0, 0.0, 4.0), (-2.5, 2.5)
    m.poster_pull = 0.45
    col = m.part("columns", "Columns", "The vertical members. They carry the load of every level down to the foundation.", concept="aeco-01009", move=(0, 0, 0), role="vertical")
    bp = m.part("base-plates", "Base plates", "A steel plate under each column. It spreads the load onto the concrete footing and is held by anchor rods.",
                concept="aeco-01070", move=(0, -1.0, 0), role="connection")
    gd = m.part("girders", "Girders", "The main horizontal members, from column to column. They collect the load of the beams.", concept="aeco-01008", move=(0, 1.2, 0), role="horizontal")
    bm = m.part("beams", "Beams", "Smaller members that span between the girders and carry the floor.", concept="aeco-01008", move=(0, 2.4, 0), role="horizontal")
    cn = m.part("connections", "Connections", "Plates, angles and bolts where a beam meets a column or a girder. They pass the load from one member to the next.",
                concept="aeco-01011", move=(0, 1.2, 0), role="connection")
    for x in xs:
        for z in zs:
            col.i_member("steel", (x, 0.05, z), (x, 6.0, z), 0.3, 0.3, 0.025, 0.015, up=(0, 0, 1))
            bp.box("steel", x - 0.3, x + 0.3, 0, 0.05, z - 0.3, z + 0.3)
    for y in (3.0, 6.0):
        for z in zs:
            for x0, x1 in ((-4, 0), (0, 4)):
                gd.i_member("steel", (x0 + 0.17, y - 0.25, z), (x1 - 0.17, y - 0.25, z), 0.5, 0.22, 0.025, 0.015)
                for x in (x0 + 0.17, x1 - 0.17):
                    cn.box("dark", x - 0.02, x + 0.3 * (1 if x == x0 + 0.17 else -1), y - 0.42, y - 0.08, z + 0.02, z + 0.05)
        for x in (-4, -2, 0, 2, 4):
            near = 0.17 if x in xs else 0.02
            bm.i_member("steel", (x, y - 0.18, -2.5 + near), (x, y - 0.18, 2.5 - near), 0.36, 0.18, 0.02, 0.012)
            for z in (-2.5 + near, 2.5 - near):
                cn.box("dark", x + 0.02, x + 0.05, y - 0.3, y - 0.06, min(z, z - 0.25 * (1 if z > 0 else -1)), max(z, z - 0.25 * (1 if z > 0 else -1)))


@schematic("aeco-00591", "A floor structure of steel joists and a concrete slab on metal deck, as a schematic.",
           "Two girders on four columns, open joists between the girders with bridging, a metal deck across the joists and a concrete slab on the deck. The deck and the slab are cut back to show what carries them.",
           "a floor structure, the slab cut back to show the joists")
def s_floor_structure(m):
    m.poster_pull = 0.4
    cols = m.part("columns", "Columns", "The supports of the floor, drawn as a ghost.", concept="aeco-01009", move=(0, 0, 0), role="context")
    for x in (-3.5, 3.5):
        for z in (-2.5, 2.5):
            cols.box(GHOST, x - 0.15, x + 0.15, 0, 2.5, z - 0.15, z + 0.15)
    gd = m.part("girders", "Girders", "The beams from column to column. The joists rest on them.", concept="aeco-01008", move=(0, -0.4, 0), role="primary")
    for x in (-3.5, 3.5):
        gd.i_member("steel", (x, 2.75, -2.7), (x, 2.75, 2.7), 0.5, 0.25, 0.03, 0.018)
    jo = m.part("joists", "Joists", "Light members at close spacing that span between the girders. They carry the deck.", concept="aeco-01013", move=(0, 0, 0), role="secondary")
    for i in range(6):
        z = -2.25 + 0.9 * i
        jo.box("steel", -3.5, 3.5, 3.34, 3.4, z - 0.07, z + 0.07)
        jo.box("steel", -3.2, 3.2, 3.0, 3.05, z - 0.07, z + 0.07)
        for k in range(8):
            a, b = -3.2 + 0.8 * k, -3.2 + 0.8 * (k + 1)
            jo.bar("steel", (a, 3.05, z), ((a + b) / 2, 3.34, z), 0.04, 0.04)
            jo.bar("steel", ((a + b) / 2, 3.34, z), (b, 3.05, z), 0.04, 0.04)
    br = m.part("bridging", "Bridging", "Small members between the joists. They keep the joists upright and share a load between neighbours.", move=(0, -0.8, 0), role="bracing")
    for x in (-1.2, 1.2):
        br.box("dark", x - 0.03, x + 0.03, 3.05, 3.1, -2.25, 2.25)
    deck = m.part("metal-deck", "Metal deck", "Ribbed steel sheet across the joists. It is the form for the concrete and then works with it.", move=(0, 0.6, 0), role="deck")
    rib = []
    for i in range(18):
        x = -3.6 + 0.4 * i
        rib += [(x, 3.4), (x + 0.12, 3.4), (x + 0.18, 3.47), (x + 0.34, 3.47)]
    rib += [(3.6, 3.4), (3.6, 3.385), (-3.6, 3.385)]
    deck.extrude("galvanized", rib, "z", -2.7, 1.2)
    m.part("slab", "Concrete slab", "Concrete cast on the deck. It is the floor people walk on, and it ties the whole floor into one stiff plate.",
           concept="aeco-01012", move=(0, 1.3, 0), role="deck").box("concrete", -3.6, 3.6, 3.47, 3.6, -2.7, -0.3)


@schematic("aeco-00592", "A pitched roof structure of trusses and purlins, as a schematic.",
           "Four trusses that span between two walls, purlins across the trusses, diagonal bracing, and the roof deck over one corner only, so the structure under it shows.",
           "a pitched roof structure of trusses and purlins")
def s_roof_structure(m):
    m.poster_pull = 0.4
    tr = m.part("trusses", "Trusses", "Triangulated frames that span from wall to wall. Each is made of two sloping top chords, a bottom chord and webs between them.",
                concept="aeco-01014", move=(0, 0, 0), role="primary")
    for x in (-3.0, -1.0, 1.0, 3.0):
        tr.bar("lumber", (x, 3.0, -2.7), (x, 3.0, 2.7), 0.1, 0.16)
        for s in (-1, 1):
            tr.bar("lumber", (x, 3.05, s * 2.7), (x, 4.6, 0), 0.1, 0.16, up=(0, 1, s * 0.6))
            tr.bar("lumber", (x, 3.08, s * 1.35), (x, 3.8, s * 1.35), 0.08, 0.1, up=(0, 0, 1))
            tr.bar("lumber", (x, 3.08, s * 1.35), (x, 4.5, 0), 0.08, 0.1, up=(0, 1, s))
    pu = m.part("purlins", "Purlins", "Members laid across the trusses, along the roof. They carry the roof deck between one truss and the next.",
                concept="aeco-01016", move=(0, 0.7, 0), role="secondary")
    for s in (-1, 1):
        for t in (0.12, 0.5, 0.88):
            pu.bar("lumber", (-3.4, 3.2 + 1.55 * (1 - t), s * 2.7 * t), (3.4, 3.2 + 1.55 * (1 - t), s * 2.7 * t), 0.08, 0.12, up=(0, 1, s * 0.6))
    bc = m.part("bracing", "Bracing", "Diagonal members between the trusses. They stop the row of trusses from falling over sideways like dominoes.", move=(0, 0, 0), role="bracing")
    bc.bar("steel", (-3.0, 3.1, 0.0), (-1.0, 4.4, 0.0), 0.05, 0.05)
    bc.bar("steel", (-1.0, 3.1, 0.0), (-3.0, 4.4, 0.0), 0.05, 0.05)
    bc.bar("steel", (1.0, 3.1, 0.0), (3.0, 4.4, 0.0), 0.05, 0.05)
    bc.bar("steel", (3.0, 3.1, 0.0), (1.0, 4.4, 0.0), 0.05, 0.05)
    dk = m.part("roof-deck", "Roof deck", "Panels fixed to the purlins. They carry the roof covering and tie the trusses into one stiff plane.", concept="aeco-00790",
                move=(0, 1.2, 0.7), role="deck")
    dk.sweep("panel", [(-1.6, -0.02), (1.6, -0.02), (1.6, 0.02), (-1.6, 0.02)], (-1.9, 3.21, 2.95), (-1.9, 4.82, 0.15), up=(0, 1, 0.6))
    walls = m.part("walls", "Bearing walls", "The two walls the trusses rest on, drawn as a ghost.", concept="aeco-01010", move=(0, 0, 0), role="context")
    for z in (-2.7, 2.7):
        walls.box(GHOST, -3.6, 3.6, 0.6, 2.92, z - 0.12, z + 0.12)


@schematic("aeco-00593", "The lateral force-resisting system of a two-storey frame, as a schematic.",
           "A braced frame, a concrete shear wall and a moment frame, each in one line of the building, with the floor and roof diaphragms that bring the wind and earthquake loads to them.",
           "a lateral force-resisting system in a ghosted frame")
def s_lateral_system(m):
    xs, zs = (-4.0, 0.0, 4.0), (-2.5, 2.5)
    fr = m.part("gravity-frame", "Gravity frame", "The columns and beams that carry the weight of the building, drawn as a ghost. Alone they would lean over in the wind.",
                concept="aeco-00590", move=(0, 0, 0), role="context")
    for x in xs:
        for z in zs:
            fr.box(GHOST, x - 0.12, x + 0.12, 0, 6.0, z - 0.12, z + 0.12)
    for y in (3.0, 6.0):
        for z in zs:
            fr.box(GHOST, -4, 4, y - 0.3, y, z - 0.08, z + 0.08)
        for x in xs:
            fr.box(GHOST, x - 0.08, x + 0.08, y - 0.3, y, -2.5, 2.5)
    bf = m.part("braced-frame", "Braced frame", "Diagonal braces in one bay. They turn the frame into a vertical truss that cannot lean.", concept="aeco-01018", move=(0, 0, 1.5), role="vertical resistance")
    for y in (0.0, 3.0):
        bf.bar("steel", (0.15, y + 0.1, 2.5), (3.85, y + 2.65, 2.5), 0.16, 0.16)
        bf.bar("steel", (3.85, y + 0.1, 2.5), (0.15, y + 2.65, 2.5), 0.16, 0.16)
    m.part("shear-wall", "Shear wall", "A concrete wall, stiff in its own plane. It carries the sideways load down to the foundation like a deep beam on end.",
           concept="aeco-01017", move=(1.8, 0, 0), role="vertical resistance").box("concrete", 3.88, 4.12, 0, 6.0, -2.35, 2.35)
    mf = m.part("moment-frame", "Moment frame", "Columns and beams joined rigidly. The stiff joints resist the sideways load by bending, and the bay stays open.",
                move=(0, 0, -1.5), role="vertical resistance")
    for x in (-4.0, 0.0):
        mf.i_member("steel", (x, 0, -2.5), (x, 6.0, -2.5), 0.4, 0.35, 0.04, 0.025)
    for y in (3.0, 6.0):
        mf.i_member("steel", (-3.8, y - 0.3, -2.5), (-0.2, y - 0.3, -2.5), 0.6, 0.3, 0.04, 0.02)
        for x, s in ((-3.8, 1), (-0.2, -1)):
            mf.extrude("dark", [(x, y - 0.6), (x + s * 0.5, y - 0.6), (x, y - 1.0)], "z", -2.53, -2.47)
    dia = m.part("diaphragms", "Diaphragms", "The floor and the roof, each working as a flat plate. They collect the sideways load of the whole level and hand it to the three lines that resist it.",
                 concept="aeco-00591", move=(0, 1.5, 0), role="horizontal resistance")
    for y in (3.0, 6.0):
        dia.box(GHOST, -4.2, 4.2, y, y + 0.12, -2.7, 2.7)
    fd = m.part("foundation", "Foundation", "The sideways load ends here, in the ground.", concept="aeco-00456", move=(0, -1.0, 0), role="context")
    fd.box(GHOST, -4.6, 4.6, -0.5, 0.0, -3.0, 3.0)


@schematic("aeco-00594", "A stair between two floors, as a schematic.",
           "Two flights with a landing between them, a guard with a handrail on the open side, and the two floors the stair joins.",
           "a stair of two flights and a landing between two ghosted floors")
def s_stair(m):
    m.part("lower-flight", "Lower flight", "Eight risers from the floor to the landing. All the risers of a stair are the same height, so no step surprises the foot.",
           concept="aeco-01019", move=(0, 0, 0.8), role="flight").extrude("concrete", K.steps(8, 0.1875, 0.28, x0=0.14, y0=0, direction=-1, top=0.0), "z", 0.1, 1.3)
    m.part("landing", "Landing", "A level platform where the stair turns. It gives a rest and breaks a fall.", concept="aeco-01020", move=(-0.9, 0, 0),
           role="landing").box("concrete", -3.4, -2.1, 1.3, 1.5, -1.3, 1.3)
    m.part("upper-flight", "Upper flight", "Eight risers from the landing to the upper floor.", concept="aeco-01019", move=(0, 0, -0.8),
           role="flight").extrude("concrete", K.steps(8, 0.1875, 0.28, x0=-2.1, y0=1.5, direction=1, top=0.0), "z", -1.3, -0.1)
    g = m.part("guard", "Guard and handrail", "Posts and rails on the open side. The guard stops a fall over the edge, and the handrail is what the hand holds.",
               concept="aeco-01021", move=(0, 0.4, 1.4), role="protection")
    for i in range(5):
        x = 0.0 - 0.56 * i
        g.box("steel", x - 0.02, x + 0.02, 0.1875 * (2 * i + 1) - 0.1, 0.1875 * (2 * i + 1) + 0.95, 1.24, 1.28)
    g.bar("steel", (0.1, 1.05, 1.26), (-2.24, 2.55, 1.26), 0.05, 0.05)
    g.bar("steel", (0.1, 0.6, 1.26), (-2.24, 2.1, 1.26), 0.03, 0.03)
    for z in (1.26, -1.26):
        g.box("steel", -3.38, -3.34, 1.5, 2.55, z - 0.02, z + 0.02)
    g.box("steel", -3.38, -3.34, 2.5, 2.55, -1.26, 1.26)
    g.box("steel", -3.38, -2.2, 2.5, 2.55, 1.24, 1.28)
    fl = m.part("floors", "Floors", "The lower and the upper floor, drawn as a ghost.", concept="aeco-01012", move=(0, 0, 0), role="context")
    fl.box(GHOST, -3.8, 2.6, -0.2, 0.0, -1.6, 1.6)
    fl.box(GHOST, 0.14, 2.6, 2.8, 3.0, -1.6, 1.6)


# ---- Building envelope ----
@schematic("aeco-00458", "The building envelope of a small one-storey building, as a schematic.",
           "One part for each element: the exterior walls, a curtain wall, a window, an exterior door, the roof covering, a skylight, and the air and water barrier that runs behind them all.",
           "the building envelope of a small building, pulled apart")
def s_building_envelope(m):
    m.cut = (-1, 0, 0, 0.5)
    m.poster_pull = 0.5
    wall = m.part("exterior-walls", "Exterior walls", "The solid walls. They keep out weather, noise and intruders and hold the heat in.", concept="aeco-00595", move=(0, 0, 0), role="enclosure")
    wall.solid("siding", K.cut(K.solid_box(-4, 4, 0, 3.2, -2.5, 2.5), K.solid_box(-3.75, 3.75, -1, 4, -2.25, 2.25),
                              K.solid_box(-3.4, 0.4, 0.0, 3.0, 2, 3), K.solid_box(1.4, 2.4, 0.0, 2.15, 2, 3), K.solid_box(3, 5, 0.9, 2.3, -1.2, 0.8)))
    ab = m.part("air-and-water-barrier", "Air and water barrier", "A continuous layer in the walls and under the roof covering. It stops rain and air leaks, and it must join up at every opening.",
                concept="aeco-00601", move=(0, 0, 0), role="barrier")
    ab.solid("dark", K.cut(K.solid_box(-3.75, 3.75, 0, 3.2, -2.25, 2.25), K.solid_box(-3.7, 3.7, -1, 3.15, -2.2, 2.2),
                           K.solid_box(-3.4, 0.4, 0.0, 3.0, 2, 3), K.solid_box(1.4, 2.4, 0.0, 2.15, 2, 3), K.solid_box(3, 5, 0.9, 2.3, -1.2, 0.8),
                           K.solid_box(-1.5, 0.5, 3, 4, -1.0, 0.6)))
    cw = m.part("curtain-wall", "Curtain wall", "A wall of glass in a light metal frame. It hangs on the structure and carries only its own weight and the wind.",
                concept="aeco-00596", move=(0, 0, 1.8), role="enclosure")
    for x in (-3.4, -2.45, -1.5, -0.55, 0.34):
        cw.box("aluminium", x, x + 0.06, 0, 3.0, 2.3, 2.45)
    for y in (0.0, 1.0, 2.94):
        cw.box("aluminium", -3.4, 0.4, y, y + 0.06, 2.3, 2.45)
    cw.box("glass", -3.36, 0.36, 0.04, 2.96, 2.36, 2.39)
    dr = m.part("exterior-door", "Exterior door", "The way in. It must seal like a wall when shut and stand up to constant use.", concept="aeco-00598", move=(0, 0, 2.6), role="opening")
    dr.solid("steel", K.cut(K.solid_box(1.4, 2.4, 0, 2.15, 2.3, 2.45), K.solid_box(1.46, 2.34, -1, 2.09, 2, 3)))
    dr.box("wood", 1.46, 2.34, 0.02, 2.09, 2.35, 2.4)
    wn = m.part("window", "Window", "An opening for light, view and air, closed by glass in a frame.", concept="aeco-00597", move=(1.8, 0, 0), role="opening")
    wn.solid("paint", K.cut(K.solid_box(3.8, 3.95, 0.9, 2.3, -1.2, 0.8), K.solid_box(3, 5, 0.97, 2.23, -1.13, 0.73)))
    wn.box("glass", 3.86, 3.89, 0.97, 2.23, -1.13, 0.73)
    rf = m.part("roof-covering", "Roof covering", "Insulation and a membrane on the roof deck. It sheds the rain and keeps the heat in.", concept="aeco-00599", move=(0, 1.6, 0), role="enclosure")
    rf.solid("membrane", K.cut(K.solid_box(-4.1, 4.1, 3.2, 3.45, -2.6, 2.6), K.solid_box(-1.5, 0.5, 3, 4, -1.0, 0.6)))
    sk = m.part("skylight", "Skylight", "A glazed opening in the roof. It brings daylight to the middle of the plan.", concept="aeco-00600", move=(0, 2.6, 0), role="opening")
    sk.solid("aluminium", K.cut(K.solid_box(-1.6, 0.6, 3.45, 3.7, -1.1, 0.7), K.solid_box(-1.5, 0.5, 3, 4, -1.0, 0.6)))
    sk.box("glass", -1.5, 0.5, 3.62, 3.66, -1.0, 0.6)
    fd = m.part("substructure", "Substructure", "The foundation the envelope stands on, drawn as a ghost.", concept="aeco-00456", move=(0, -0.8, 0), role="context")
    fd.box(GHOST, -4.2, 4.2, -0.5, 0.0, -2.7, 2.7)


@schematic("aeco-00601", "The air and water barrier of a small building, as a schematic.",
           "The barrier as one unbroken skin: a roofing membrane on top, a barrier membrane on the walls, waterproofing below the ground, and the taped joints where these meet each other and the window. The structure inside is a ghost.",
           "the air and water barrier wrapped round a ghosted building, cut in half")
def s_air_water_barrier(m):
    m.cut = (-1, 0, 0, 0.6)
    hole = K.solid_box(3, 5, 1.0, 2.2, -1.0, 0.6)
    m.part("roof-membrane", "Roofing membrane", "The barrier on the roof. It is turned down over the top of the wall so that it laps the wall membrane.",
           concept="aeco-00794", move=(0, 1.2, 0), role="barrier").solid("membrane", K.cut(K.solid_box(-4.06, 4.06, 3.0, 3.26, -2.56, 2.56), K.solid_box(-4.0, 4.0, 2, 3.2, -2.5, 2.5)))
    m.part("wall-membrane", "Wall barrier membrane", "A sheet or a coating on the sheathing, behind the cladding. It stops air and rain and lets water vapor out.",
           concept="aeco-00797", move=(0, 0, 0), role="barrier").solid("film", K.cut(K.solid_box(-4.04, 4.04, 0.0, 3.0, -2.54, 2.54), K.solid_box(-4.0, 4.0, -1, 4, -2.5, 2.5), hole))
    m.part("waterproofing", "Below-grade waterproofing", "The barrier on the foundation wall, where there is soil and ground water against it.",
           concept="aeco-00795", move=(0, -1.2, 0), role="barrier").solid("dark", K.cut(K.solid_box(-4.06, 4.06, -1.5, 0.0, -2.56, 2.56), K.solid_box(-4.0, 4.0, -2, 1, -2.5, 2.5)))
    tr = m.part("transitions", "Transitions", "Strips of tape or membrane at the roof edge and at the foot of the wall. Most leaks are at these joints, where one trade's work meets another's.",
                concept="aeco-00798", move=(0.9, 0, 0.9), role="joint")
    for y in (-0.12, 2.88):
        tr.solid("yellow", K.cut(K.solid_box(-4.09, 4.09, y, y + 0.24, -2.59, 2.59), K.solid_box(-4.06, 4.06, y - 1, y + 1, -2.56, 2.56)))
    wf = m.part("window-flashing", "Window flashing", "Membrane wrapped into the window opening and lapped like shingles: sill first, then jambs, then head. It ties the window to the wall barrier.",
                move=(1.6, 0, 0), role="joint")
    wf.solid("yellow", K.cut(K.solid_box(3.9, 4.09, 0.85, 2.35, -1.15, 0.75), hole))
    wn = m.part("window", "Window", "A window in its opening.", concept="aeco-00597", move=(2.4, 0, 0), role="opening")
    wn.solid("paint", K.cut(K.solid_box(3.95, 4.08, 1.0, 2.2, -1.0, 0.6), K.solid_box(3, 5, 1.07, 2.13, -0.93, 0.53)))
    wn.box("glass", 4.0, 4.03, 1.07, 2.13, -0.93, 0.53)
    st = m.part("structure", "Structure", "The walls, roof and foundation that the barrier is fixed to, drawn as a ghost.", move=(0, 0, 0), role="context")
    st.solid(GHOST, K.cut(K.solid_box(-3.98, 3.98, -1.5, 2.98, -2.48, 2.48), K.solid_box(-3.7, 3.7, -1.2, 2.7, -2.2, 2.2), hole))


# ---- Interior construction ----
@schematic("aeco-00459", "The interior construction of one room, as a schematic.",
           "One part for each element: a partition, an interior door, interior glazing, a suspended ceiling, a floor finish, a wall finish and interior specialties. Each finish covers only part of its surface so that what is behind it shows.",
           "the interior construction of a room in a ghosted building")
def s_interior_construction(m):
    z = -0.6
    pt = m.part("partition", "Partition", "A wall that is not part of the structure. It divides the floor into rooms.", concept="aeco-00602", move=(0, 0, 0), role="divider")
    pt.solid("gypsum", K.cut(K.solid_box(-4, 4, 0, 3.0, z - 0.06, z + 0.06), K.solid_box(-3.2, -2.2, -1, 2.1, -2, 2), K.solid_box(-1.2, 1.2, 0.9, 2.1, -2, 2)))
    dr = m.part("interior-door", "Interior door assembly", "A frame, a leaf and hardware in an opening of the partition.", concept="aeco-00603", move=(0, 0, 1.0), role="opening")
    dr.solid("steel", K.cut(K.solid_box(-3.2, -2.2, 0, 2.1, z - 0.08, z + 0.08), K.solid_box(-3.14, -2.26, -1, 2.04, -2, 2)))
    dr.box("wood", -3.14, -2.26, 0.02, 2.04, z - 0.02, z + 0.02)
    gl = m.part("interior-glazing", "Interior glazing", "Glass in a frame within the partition. It lets daylight and view pass between rooms.", concept="aeco-00607", move=(0, 0, 1.0), role="opening")
    gl.solid("aluminium", K.cut(K.solid_box(-1.2, 1.2, 0.9, 2.1, z - 0.05, z + 0.05), K.solid_box(-1.14, 1.14, 0.96, 2.04, -2, 2)))
    gl.box("glass", -1.14, 1.14, 0.96, 2.04, z - 0.01, z + 0.01)
    cl = m.part("ceiling", "Ceiling", "Tiles in a metal grid hung below the floor above. Ducts, pipes and cables run in the space over it.", concept="aeco-00604", move=(0, -0.7, 0), role="finish")
    for i in range(7):
        cl.box("aluminium", -4 + 0.6 * i - 0.02, -4 + 0.6 * i + 0.02, 2.6, 2.64, z + 0.06, 2.5)
    for k in range(6):
        cl.box("aluminium", -4, -0.4, 2.6, 2.64, z + 0.06 + 0.6 * k - 0.02, z + 0.06 + 0.6 * k + 0.02)
    cl.box("gypsum", -4, -1.6, 2.61, 2.63, z + 0.06, 1.86)
    ff = m.part("floor-finish", "Floor finish", "The wearing surface laid on the floor slab, here carpet tile.", concept="aeco-00605", move=(0, 0.5, 0), role="finish")
    ff.box("dark", -1.0, 4.0, 0.0, 0.03, z + 0.06, 2.5)
    wf = m.part("wall-finish", "Wall finish", "The surface put on a wall, here ceramic tile to door height.", concept="aeco-00606", move=(-0.8, 0, 0), role="finish")
    wf.box("ceramic", -3.98, -3.95, 0.0, 2.1, z + 0.06, 2.0)
    sp = m.part("interior-specialties", "Interior specialties", "Factory-made items fixed in the room, here a row of lockers and a room sign.", concept="aeco-00608", move=(0, 0, 0.6), role="specialty")
    for i in range(4):
        sp.box("paint", 1.8 + 0.5 * i, 2.28 + 0.5 * i, 0.1, 1.9, z + 0.06, z + 0.55)
    sp.box("dark", -2.05, -1.75, 1.4, 1.6, z + 0.06, z + 0.08)
    shell(m, storeys=1, roof=False)


# ---- Vertical transportation ----
@schematic("aeco-00460", "The vertical transportation of a two-storey building, as a schematic.",
           "One part for each system: an elevator in its hoistway, an escalator between the floors, and a platform lift at a small change of level.",
           "the vertical transportation of a ghosted building")
def s_vertical_transportation(m):
    el = m.part("elevator", "Elevator system", "A car in a hoistway, moved by a machine. It serves every floor and carries people who cannot use stairs.",
                concept="aeco-00609", move=(-1.0, 0, 0), role="conveyance")
    el.solid("paint", K.cut(K.solid_box(-3.6, -2.0, 3.05, 5.4, -2.2, -0.6), K.solid_box(-3.52, -2.08, 3.13, 5.32, -2.12, 0), K.solid_box(-3.3, -2.3, 3.13, 5.2, -1, 0)))
    el.box("dark", -3.3, -2.3, 3.5, 5.4, -2.42, -2.25)
    for x in (-2.9, -2.7):
        el.cyl("steel", (x, 5.4, -1.4), (x, 6.5, -1.4), 0.03, n=12)
    el.box("steel", -3.4, -2.2, 6.5, 7.0, -1.9, -0.9)
    for y in (0, 3):
        el.box("aluminium", -3.3, -2.3, y + 0.02, y + 2.1, -0.42, -0.38)
    hw = m.part("hoistway", "Hoistway", "The shaft of the elevator, drawn as a ghost.", concept="aeco-00550", move=(0, 0, 0), role="context")
    hw.solid(GHOST, K.cut(K.solid_box(-3.9, -1.7, -1.2, 6.5, -2.5, -0.4), K.solid_box(-3.8, -1.8, -1.1, 7, -2.4, -0.5), K.solid_box(-3.3, -2.3, 0, 2.1, -1, 0), K.solid_box(-3.3, -2.3, 3, 5.1, -1, 0)))
    es = m.part("escalator", "Escalator", "A moving stair on a sloping truss. It carries many people between two floors without a wait.", concept="aeco-00610", move=(0, 0, 1.0), role="conveyance")
    es.extrude("steel", [(-1.2, 0.0), (0.0, 0.0), (3.2, 3.0), (4.2, 3.0), (4.2, 2.6), (3.3, 2.6), (0.1, -0.4), (-1.2, -0.4)], "z", 0.2, 1.4)
    for zz in (0.2, 1.32):
        es.extrude("glass", [(-1.0, 0.0), (0.0, 0.0), (3.2, 3.0), (4.0, 3.0), (4.0, 3.9), (3.0, 3.9), (-0.2, 0.9), (-1.0, 0.9)], "z", zz, zz + 0.08)
        es.extrude("dark", [(-1.0, 0.9), (-0.2, 0.9), (3.0, 3.9), (4.0, 3.9), (4.0, 4.0), (2.96, 4.0), (-0.24, 1.0), (-1.0, 1.0)], "z", zz - 0.02, zz + 0.1)
    pl = m.part("platform-lift", "Platform lift", "A small open platform that rises a metre or two. It takes a wheelchair past a few steps.", concept="aeco-00611", move=(0, 0, 1.0), role="conveyance")
    pl.box("steel", 2.2, 3.4, 0.05, 0.12, -2.2, -0.9)
    pl.box("paint", 2.2, 2.3, 0, 2.2, -2.3, -2.2)
    pl.box("paint", 3.3, 3.4, 0, 2.2, -2.3, -2.2)
    for x in (2.2, 3.36):
        pl.box("glass", x, x + 0.04, 0.12, 1.1, -2.2, -0.9)
    rs = m.part("raised-floor", "Raised floor", "A part of the floor that is 900 mm higher, with its steps, drawn as a ghost.", move=(0, 0, 0), role="context")
    rs.box(GHOST, 3.4, 4.0, 0, 0.9, -2.5, 0.0)
    rs.extrude(GHOST, K.steps(5, 0.18, 0.28, x0=2.0, y0=0, top=0.0), "z", -0.8, 0.0)
    b = shell(m, roof=False)
    b.solid(GHOST, K.cut(K.solid_box(-4, 4, 5.99, 6.0, -2.5, 2.5), K.solid_box(-3.8, -1.8, 5, 7, -2.4, -0.5)))


# ---- Site elements ----
def ball(p, mat, c, rx, ry, n=16):
    """A rounded mass, rx wide and ry high about the point c: the crown of a tree, a shrub."""
    rings = []
    for deg in (172, 150, 128, 106, 84, 62, 40, 18, 8):
        a = math.radians(deg)
        rings.append([(c[0] + rx * math.sin(a) * math.cos(2 * math.pi * i / n), c[1] + ry * math.cos(a), c[2] + rx * math.sin(a) * math.sin(2 * math.pi * i / n))
                      for i in range(n)])
    p.loft(mat, rings)


def tree(p, x, z, h=4.0, r=1.2, y=0.0):
    """A tree that reads as one: a tapered trunk that forks into two limbs, and a rounded crown of three masses."""
    fork = y + h * 0.42
    p.cyl("wood", (x, y, z), (x, fork, z), 0.16, r1=0.11, n=12)
    p.cyl("wood", (x, fork, z), (x - r * 0.45, y + h * 0.62, z + r * 0.15), 0.08, r1=0.05, n=12)
    p.cyl("wood", (x, fork, z), (x + r * 0.4, y + h * 0.66, z - r * 0.2), 0.08, r1=0.05, n=12)
    ball(p, "panel", (x, y + h * 0.76, z), r * 0.85, h * 0.24)
    ball(p, "panel", (x - r * 0.55, y + h * 0.66, z + r * 0.2), r * 0.6, h * 0.16)
    ball(p, "panel", (x + r * 0.5, y + h * 0.7, z - r * 0.25), r * 0.62, h * 0.17)


def light_pole(p, x, z, h=5.0, arm=(0, 0, 1)):
    p.cyl("galvanized", (x, 0.5, z), (x, h, z), 0.09, r1=0.06, n=12)
    p.box("dark", x - 0.2 + arm[0] * 0.4, x + 0.2 + arm[0] * 0.4, h - 0.02, h + 0.1, z - 0.2 + arm[2] * 0.4, z + 0.2 + arm[2] * 0.4)


@schematic("aeco-00652", "Paving at the edge of a street, as a schematic.",
           "An asphalt surface on an aggregate base, a concrete curb and gutter, and a concrete sidewalk on its own base. The layers are cut back in steps to show what lies under each.",
           "paving at a street edge, the layers stepped back")
def s_paving(m):
    m.poster_pull = 0.3
    m.part("subgrade", "Subgrade", "The natural ground, shaped and compacted. Everything else rests on it.", move=(0, -0.6, 0), role="support").box("gravel", -3.5, 3.5, -0.9, -0.5, -3.0, 3.2)
    m.part("base-course", "Aggregate base", "A layer of crushed stone. It spreads the wheel loads and lets water drain away.", concept="aeco-00785",
           move=(0, -0.2, 0), role="base").box("gravel", -3.5, 2.4, -0.5, -0.15, -3.0, 3.2)
    m.part("asphalt-surface", "Asphalt surface", "The wearing layer that traffic runs on. It is smooth, sheds water and can be renewed.", move=(0, 0.4, 0),
           role="surface").box("asphalt", -3.5, 1.2, -0.15, 0.0, -3.0, 0.7)
    mk = m.part("markings", "Pavement markings", "Painted lines that tell drivers where to go and where to stop.", move=(0, 0.8, 0), role="guidance")
    for x0 in (-3.3, -1.5, 0.3):
        mk.box("paint", x0, x0 + 0.8, 0.0, 0.01, -1.6, -1.45)
    mk.box("paint", -3.5, 1.2, 0.0, 0.01, 0.3, 0.42)
    m.part("curb", "Curb and gutter", "A raised concrete edge with a shallow channel. It holds the pavement edge, keeps cars off the sidewalk and leads rain water to the inlets.",
           concept="aeco-01026", move=(0, 0.4, 0), role="edge").extrude("concrete", K.swap([(0.7, -0.3), (1.35, -0.3), (1.35, 0.15), (1.2, 0.15), (1.15, 0.0), (0.7, -0.03)]), "x", -3.5, 1.8)
    m.part("sidewalk", "Sidewalk", "A concrete walk for people on foot, a step above the roadway.", concept="aeco-01027", move=(0, 0.8, 0),
           role="surface").box("concrete", -3.5, 1.8, 0.03, 0.15, 1.35, 3.2)


@schematic("aeco-00653", "Landscape planting, as a schematic.",
           "A tree in its planting pit with stakes, a bed of shrubs under mulch, a lawn, and an irrigation line with spray heads, in ghosted ground.",
           "landscape planting in ghosted ground")
def s_landscape_planting(m):
    m.cut = (0, 0, -1, 0.0)
    tr = m.part("tree", "Tree", "The largest plant. It gives shade and scale, and it needs room below ground as well as above.", move=(0, 1.0, 0), role="planting")
    tree(tr, -2.2, 0.0, h=4.5, r=1.4)
    tr.cyl("wood", (-2.2, -0.7, 0.0), (-2.2, 0.0, 0.0), 0.55, r1=0.45, n=12)
    st = m.part("stakes", "Stakes and ties", "Two posts and soft ties. They hold a new tree steady until its roots take hold, and are then taken away.", move=(0, 0, 1.0), role="support")
    for dx in (-0.7, 0.7):
        st.cyl("lumber", (-2.2 + dx, -0.5, 0.0), (-2.2 + dx, 1.6, 0.0), 0.04, n=12)
    st.box("dark", -2.9, -1.5, 1.4, 1.45, -0.02, 0.02)
    m.part("planting-soil", "Planting soil", "Loose, fertile soil that fills the pit and the bed. Roots spread through it far more easily than through the compacted ground around.",
           move=(0, -1.0, 0), role="growing medium").solid("gravel", K.join([K.solid_box(-3.4, -1.0, -0.9, -0.08, -1.2, 1.2), K.solid_box(0.2, 3.6, -0.5, -0.08, -1.6, 0.4)]))
    sh = m.part("shrubs", "Shrubs", "Low woody plants, set close together so that they grow into one mass.", move=(0, 0.6, 0), role="planting")
    for i, x in enumerate((0.7, 1.5, 2.3, 3.1)):
        ball(sh, "panel", (x, 0.38, -0.9 + 0.5 * (i % 2)), 0.45, 0.4)
    m.part("mulch", "Mulch", "A layer of bark over the soil of the bed. It keeps the soil moist and holds weeds down.", move=(0, 0.2, 0),
           role="cover").solid("wood", K.cut(K.join([K.solid_box(-3.4, -1.0, -0.08, 0.0, -1.2, 1.2), K.solid_box(0.2, 3.6, -0.08, 0.0, -1.6, 0.4)]),
                                              K.solid(lambda s: s.cyl(None, (-2.2, -1, 0), (-2.2, 1, 0), 0.5, n=12))))
    m.part("lawn", "Lawn", "Mown grass on a thin layer of topsoil.", move=(0, 0, 1.2), role="planting").box("panel", -4.0, 4.0, -0.06, 0.0, 1.3, 2.8)
    ir = m.part("irrigation", "Irrigation", "A buried pipe with spray heads that rise when the water is on.", concept="aeco-00813", move=(0, -0.4, 0), role="water supply")
    ir.pipe("dark", [(-4.0, -0.35, 1.1), (3.6, -0.35, 1.1)], 0.05)
    for x in (-3.4, -0.4, 2.6):
        ir.cyl("dark", (x, -0.35, 1.1), (x, 0.12, 1.1), 0.05, n=12)
    ground(m, -4.2, 4.2, -2.0, 3.0, depth=1.2)


def street_building(m, note="The building the site serves, drawn as a ghost."):
    b = m.part("building", "Building", note, concept="aeco-01073", move=(0, 0, 0), role="context")
    b.box(GHOST, -3.0, 3.0, 0, 3.2, -4.5, -1.5)
    return b


@schematic("aeco-00654", "The site utilities of a building, as a schematic.",
           "The buried services between the mains in the street and the building: a water service with a hydrant, a sanitary sewer with a manhole, a gas service, an electrical duct bank from a transformer, and a telecommunications conduit with a handhole.",
           "site utilities between the street and a ghosted building")
def s_site_utilities(m):
    m.cut = (0, -1, 0, -0.05)
    mains = m.part("street-mains", "Mains in the street", "The public water main, sewer and gas main under the street, drawn as a ghost.", move=(0, 0, 1.0), role="context")
    for z, y, r in ((3.2, -1.2, 0.2), (3.9, -2.2, 0.28), (4.6, -0.9, 0.12)):
        mains.cyl(GHOST, (-5.0, y, z), (5.0, y, z), r, n=14)
    w = m.part("water-service", "Water service", "A pipe from the water main to the building, below the frost line, with a valve at the property line and a fire hydrant on a branch.",
               concept="aeco-00813", role="supply")
    w.pipe("steel", [(-2.2, -1.2, 3.2), (-2.2, -1.2, -1.5), (-2.2, 0.3, -1.5)], 0.1, bend=0.25)
    w.pipe("steel", [(-2.2, -1.2, 1.5), (-4.0, -1.2, 1.5), (-4.0, 0.2, 1.5)], 0.1, bend=0.25)
    w.cyl("yellow", (-4.0, 0.0, 1.5), (-4.0, 0.8, 1.5), 0.15, n=12)
    w.cyl("yellow", (-4.0, 0.55, 1.3), (-4.0, 0.55, 1.7), 0.08, n=12)
    w.cyl("steel", (-2.2, -1.2, 2.3), (-2.2, 0.02, 2.3), 0.07, n=12)
    s = m.part("sanitary-sewer", "Sanitary sewer", "A sloping pipe that takes the building's waste to the public sewer, with a manhole where it can be inspected and cleaned.",
               concept="aeco-00813", role="drainage")
    s.pipe("dark", [(-0.6, -1.0, -1.5), (-0.6, -1.9, 1.6), (-0.6, -2.2, 3.9)], 0.13)
    s.cyl("concrete", (-0.6, -2.2, 1.6), (-0.6, 0.0, 1.6), 0.5, n=16)
    s.cyl("dark", (-0.6, 0.0, 1.6), (-0.6, 0.04, 1.6), 0.35, n=16)
    g = m.part("gas-service", "Gas service", "A small pipe from the gas main to a meter on the wall of the building.", concept="aeco-00813", role="supply")
    g.pipe("yellow", [(1.0, -0.9, 4.6), (1.0, -0.9, -1.3), (1.0, 0.7, -1.3)], 0.06, bend=0.2)
    g.box("paint", 0.75, 1.25, 0.7, 1.2, -1.5, -1.2)
    e = m.part("electrical-service", "Electrical service", "A transformer on a pad and a bank of conduits cased in concrete, which carries the cables to the building.",
               concept="aeco-01065", role="supply")
    bx(e, "concrete", 3.8, 0, 1.0, 1.6, 0.15, 1.4)
    bx(e, "paint", 3.8, 0.15, 1.0, 1.2, 1.1, 1.0)
    e.duct("concrete", [(3.8, 0.0, 1.0), (3.8, -0.8, 1.0), (3.8, -0.8, -2.2), (2.4, -0.8, -2.2), (2.4, 0.3, -2.2)], 0.5, 0.35, up=(0, 0, 1))
    t = m.part("telecom-service", "Telecommunications service", "A conduit for the carriers' cables, with a handhole where the cables are pulled and spliced.", role="supply")
    wire(t, [(2.2, -0.6, 5.0), (2.2, -0.6, -1.5), (2.2, 0.3, -1.5)], 0.06)
    t.box("concrete", 1.85, 2.55, -0.7, 0.0, 2.0, 2.8)
    t.box("dark", 1.9, 2.5, 0.0, 0.03, 2.05, 2.75)
    street_building(m)
    ground(m, -5.0, 5.0, -4.5, 5.2, depth=2.8)


@schematic("aeco-00655", "A site drainage system, as a schematic.",
           "Catch basins at the low points of a paved area, a trench drain across a ramp, storm pipes and a manhole below ground, and a detention basin that holds the water back before it leaves through an outlet structure.",
           "a site drainage system under ghosted paving")
def s_site_drainage(m):
    m.cut = (0, -1, 0, -0.06)
    cb = m.part("catch-basins", "Catch basins", "A grate over a concrete box at each low point. Water runs in, and grit settles in the sump at the bottom.", role="inlet")
    for x, z in ((-3.5, -1.5), (-3.5, 1.5)):
        cb.solid("concrete", K.cut(K.solid_box(x - 0.45, x + 0.45, -1.5, 0.0, z - 0.45, z + 0.45), K.solid_box(x - 0.33, x + 0.33, -1.38, 1, z - 0.33, z + 0.33)))
        for k in range(5):
            cb.box("dark", x - 0.33, x + 0.33, -0.04, 0.0, z - 0.3 + 0.14 * k, z - 0.24 + 0.14 * k)
    td = m.part("trench-drain", "Trench drain", "A long narrow channel with a grate. It catches water across the whole width of a ramp or a doorway.", role="inlet")
    td.solid("concrete", K.cut(K.solid_box(-1.6, -1.3, -0.4, 0.0, -2.6, 2.6), K.solid_box(-1.53, -1.37, -0.33, 1, -2.53, 2.53)))
    td.box("dark", -1.53, -1.37, -0.04, 0.0, -2.53, 2.53)
    pipes = m.part("storm-pipes", "Storm pipes", "Buried pipes that carry the water from the inlets, sloping all the way.", concept="aeco-00813", move=(0, -0.8, 0), role="conveyance")
    pipes.pipe("steel", [(-3.5, -1.0, -1.05), (-3.5, -1.1, 1.05)], 0.13)
    pipes.pipe("steel", [(-3.05, -1.1, 1.5), (0.0, -1.3, 1.5)], 0.15)
    pipes.pipe("steel", [(-1.45, -0.4, 1.5), (-1.45, -1.1, 1.5)], 0.08)
    pipes.pipe("steel", [(0.5, -1.35, 1.5), (2.3, -1.45, 0.6)], 0.17)
    mh = m.part("manhole", "Manhole", "A chamber where pipes meet, with a cover at the surface. A person or a machine gets in here to clean the pipes.", role="access")
    mh.cyl("concrete", (0.0, -1.7, 1.5), (0.0, 0.0, 1.5), 0.55, n=16)
    mh.cyl("dark", (0.0, 0.0, 1.5), (0.0, 0.04, 1.5), 0.38, n=16)
    basin = m.part("detention-basin", "Detention basin", "A shallow hollow in the ground. In a storm it fills, and it lets the water go slowly, so the stream below is not flooded.",
                   move=(1.0, 0, 0), role="storage")
    basin.loft("panel", [[(2.3, -0.02, -2.6), (5.3, -0.02, -2.6), (5.3, -0.02, 2.6), (2.3, -0.02, 2.6)], [(3.0, -1.5, -1.8), (4.6, -1.5, -1.8), (4.6, -1.5, 1.8), (3.0, -1.5, 1.8)]])
    basin.box("water", 3.0, 4.6, -1.5, -1.1, -1.8, 1.8)
    out = m.part("outlet-structure", "Outlet structure", "A concrete box with a small opening low down and an overflow on top. The size of the opening sets how fast the basin empties.",
                 move=(1.6, 0, 0), role="control")
    out.solid("concrete", K.cut(K.solid_box(4.2, 4.9, -1.5, -0.4, -0.35, 0.35), K.solid_box(4.3, 4.8, -1.4, 1, -0.25, 0.25), K.solid_box(4.0, 4.4, -1.4, -1.2, -0.1, 0.1)))
    out.pipe("steel", [(4.9, -1.25, 0.0), (6.2, -1.35, 0.0)], 0.13)
    pv = m.part("paving", "Paved area", "The paved surface, drawn as a ghost. It slopes gently towards the inlets.", concept="aeco-00652", move=(0, 0, 0), role="context")
    pv.box(GHOST, -4.4, 2.3, -0.06, 0.0, -2.8, 2.8)


@schematic("aeco-00657", "Site lighting for a parking lot and a walk, as a schematic.",
           "Pole-mounted luminaires on concrete bases, low bollard lights along a walk, the buried conduit that feeds them, and a lighting controller with a photocell on the building.",
           "site lighting on a ghosted parking lot")
def s_site_lighting(m):
    poles = m.part("poles", "Poles", "Steel or aluminium poles that carry the luminaires high enough to light a wide area evenly.", move=(0, 0, 0), role="support")
    lum = m.part("luminaires", "Luminaires", "The light fittings at the top of the poles. They throw the light down and forward, and not up into the sky.",
                 concept="aeco-00827", move=(0, 1.2, 0), role="light source")
    bases = m.part("pole-bases", "Pole bases", "A concrete pier under each pole, raised above the paving so that a car hits the concrete and not the pole.", move=(0, -1.0, 0), role="foundation")
    for x in (-3.5, 0.0, 3.5):
        poles.cyl("galvanized", (x, 0.6, 1.5), (x, 5.0, 1.5), 0.09, r1=0.06, n=12)
        lum.box("dark", x - 0.2, x + 0.2, 4.98, 5.1, 1.5, 2.3)
        bases.cyl("concrete", (x, -1.2, 1.5), (x, 0.6, 1.5), 0.3, n=14)
    bol = m.part("bollard-lights", "Bollard lights", "Short posts with a light near the top. They mark the walk and light the ground without glare.",
                 concept="aeco-00827", role="light source")
    for x in (-3.0, -1.0, 1.0, 3.0):
        bol.cyl("galvanized", (x, 0.0, -0.9), (x, 0.9, -0.9), 0.09, n=12)
        bol.cyl("dark", (x, 0.9, -0.9), (x, 1.0, -0.9), 0.11, n=12)
    cd = m.part("conduit", "Buried conduit", "Conduit with the lighting circuit in it, from the controller to every pole and bollard.", concept="aeco-01065", move=(0, -0.6, 0), role="conductor")
    wire(cd, [(4.2, 1.0, -1.4), (4.2, -0.6, -1.4), (4.2, -0.6, 1.5), (-3.5, -0.6, 1.5)], 0.05, "steel")
    wire(cd, [(4.2, -0.6, -0.9), (-3.0, -0.6, -0.9)], 0.05, "steel")
    ct = m.part("controller", "Lighting controller", "A cabinet with a time switch and a photocell. It turns the lights on at dusk and off, or down, late at night.", role="control")
    ct.box("paint", 3.9, 4.5, 1.0, 1.8, -1.5, -1.3)
    ct.cyl("dark", (4.2, 1.8, -1.4), (4.2, 1.95, -1.4), 0.06, n=12)
    b = m.part("building", "Building", "The wall of the building the lot belongs to, drawn as a ghost.", concept="aeco-01073", move=(0, 0, 0), role="context")
    b.box(GHOST, -4.5, 4.8, 0, 3.0, -2.2, -1.5)
    lot = m.part("parking-lot", "Parking lot and walk", "The surfaces that are lit, drawn as a ghost.", concept="aeco-00578", move=(0, 0, 0), role="context")
    lot.box(GHOST, -4.5, 4.8, -0.05, 0.0, -1.5, 4.5)


@schematic("aeco-00658", "Fencing and gates round a site, as a schematic.",
           "A fence of posts, rails and mesh on concrete footings, a sliding vehicle gate with its operator, and a pedestrian gate.",
           "fencing and gates round a ghosted site")
def s_fencing(m):
    posts = m.part("posts", "Posts", "Steel posts at regular spacing. They carry the fence and take the wind on it.", concept="aeco-01028", move=(0, 0, 0), role="support")
    foot = m.part("footings", "Post footings", "A plug of concrete in the ground round the foot of each post.", move=(0, -1.0, 0), role="foundation")
    rails = m.part("rails", "Rails", "Horizontal members between the posts, at the top and the bottom. The mesh is tied to them.", move=(0, 0.6, 0), role="frame")
    mesh = m.part("mesh", "Mesh", "Woven wire fabric stretched between the posts. It stops people and lets wind and view through.", concept="aeco-01028", move=(0, 0, 0.8), role="infill")
    line = [(-4.5, 2.5), (-4.5, -2.5), (4.5, -2.5), (4.5, 2.5), (1.5, 2.5)]
    pts = [(-4.5, 2.5), (-4.5, 0.0), (-4.5, -2.5), (-1.5, -2.5), (1.5, -2.5), (4.5, -2.5), (4.5, 0.0), (4.5, 2.5), (3.0, 2.5), (1.5, 2.5), (-2.0, 2.5), (-3.2, 2.5)]
    for x, z in pts:
        posts.cyl("galvanized", (x, 0, z), (x, 2.1, z), 0.06, n=12)
        foot.cyl("concrete", (x, -0.8, z), (x, 0.0, z), 0.2, n=12)
    for (x0, z0), (x1, z1) in list(zip(line, line[1:])) + [((-4.5, 2.5), (-3.2, 2.5))]:
        for y in (0.15, 2.0):
            rails.bar("galvanized", (x0, y, z0), (x1, y, z1), 0.04, 0.04)
        mesh.bar(GHOST, (x0, 1.08, z0), (x1, 1.08, z1), 0.02, 1.8)
    vg = m.part("vehicle-gate", "Sliding vehicle gate", "A gate leaf that rolls sideways along the fence to open the drive.", concept="aeco-01029", move=(0, 0, 1.2), role="opening")
    vg.solid("steel", K.cut(K.solid_box(-2.2, 1.6, 0.1, 2.0, 2.62, 2.7), K.solid_box(-2.1, 1.5, 0.2, 1.9, 2, 3)))
    for i in range(9):
        vg.box("steel", -1.75 + 0.4 * i, -1.71 + 0.4 * i, 0.2, 1.9, 2.64, 2.68)
    op = m.part("gate-operator", "Gate operator", "A motor in a cabinet beside the gate. It opens the gate on a signal from a card reader or a remote.", move=(0, 0, 1.4), role="drive")
    op.box("paint", 1.7, 2.2, 0, 0.9, 2.7, 3.1)
    pg = m.part("pedestrian-gate", "Pedestrian gate", "A hinged gate for people on foot, with a latch or a lock.", concept="aeco-01029", move=(-0.6, 0, 1.0), role="opening")
    pg.solid("steel", K.cut(K.solid_box(-3.15, -2.05, 0.1, 2.0, 2.46, 2.54), K.solid_box(-3.07, -2.13, 0.18, 1.92, 2, 3)))
    for i in range(5):
        pg.box("steel", -2.95 + 0.2 * i, -2.92 + 0.2 * i, 0.18, 1.92, 2.48, 2.52)
    ground(m, -5.0, 5.0, -3.0, 3.4, depth=1.0, label="Site", note="The ground of the site, drawn as a ghost so that the footings show.")


@schematic("aeco-00469", "The site elements round a building, as a schematic.",
           "One part for each element: paving, landscape planting, buried site utilities, site drainage, a retaining wall, site lighting, and fencing with a gate.",
           "the site elements round a ghosted building")
def s_site_elements(m):
    pv = m.part("paving", "Paving", "A parking lot with a curb and a walk to the door.", concept="aeco-00652", move=(0, 0, 0), role="surface")
    pv.box("asphalt", -2.0, 5.5, -0.1, 0.0, 0.5, 4.5)
    pv.box("concrete", -2.2, -2.0, -0.1, 0.15, 0.5, 4.5)
    pv.box("concrete", -2.2, 5.5, -0.1, 0.15, 0.3, 0.5)
    pv.box("concrete", 0.0, 1.2, -0.1, 0.12, -1.5, 0.3)
    pl = m.part("planting", "Landscape planting", "Trees and a lawn.", concept="aeco-00653", move=(0, 0.8, 0), role="planting")
    for z in (1.2, 3.6):
        tree(pl, -3.6, z, h=3.6, r=1.0)
    pl.box("panel", -5.5, -2.2, -0.06, 0.0, 0.0, 4.5)
    ut = m.part("utilities", "Site utilities", "Buried water, sewer and power lines from the street to the building.", concept="aeco-00654", move=(0, -1.0, 0), role="services")
    ut.pipe("steel", [(2.2, -0.9, 6.0), (2.2, -0.9, -1.5), (2.2, 0.3, -1.5)], 0.09, bend=0.2)
    ut.pipe("dark", [(1.4, -0.8, -1.5), (1.4, -1.3, 6.0)], 0.12)
    wire(ut, [(-1.0, -0.6, 6.0), (-1.0, -0.6, -1.5), (-1.0, 0.3, -1.5)], 0.05, "yellow")
    dr = m.part("drainage", "Site drainage system", "A catch basin in the lot and a pipe that takes the storm water away.", concept="aeco-00655", move=(0, -0.5, 0), role="drainage")
    dr.solid("concrete", K.cut(K.solid_box(3.6, 4.4, -1.2, 0.0, 2.6, 3.4), K.solid_box(3.7, 4.3, -1.1, 1, 2.7, 3.3)))
    for k in range(4):
        dr.box("dark", 3.7, 4.3, -0.04, 0.01, 2.74 + 0.15 * k, 2.8 + 0.15 * k)
    dr.pipe("steel", [(4.0, -0.9, 3.4), (4.0, -1.1, 6.0)], 0.13)
    rw = m.part("retaining-wall", "Retaining wall", "A wall that holds back the higher ground behind the building.", concept="aeco-00656", move=(0, 0, -1.0), role="earth retention")
    rw.extrude("concrete", K.swap([(-6.0, -0.4), (-4.8, -0.4), (-4.8, -0.1), (-5.3, -0.1), (-5.3, 1.6), (-5.55, 1.6), (-5.55, -0.1), (-6.0, -0.1)]), "x", -5.5, 5.5)
    rw.box(GHOST, -5.5, 5.5, 0.0, 1.4, -7.0, -5.55)
    lt = m.part("lighting", "Site lighting", "Poles with luminaires over the parking lot.", concept="aeco-00657", move=(0, 0.6, 0), role="lighting")
    for x in (0.0, 4.0):
        light_pole(lt, x, 4.4, h=4.5, arm=(0, 0, -1))
        lt.cyl("concrete", (x, 0, 4.4), (x, 0.5, 4.4), 0.25, n=12)
    fn = m.part("fencing", "Fencing and gates", "A fence on the property line with a gate at the drive.", concept="aeco-00658", move=(0, 0, 1.0), role="boundary")
    for x in (-5.5, -4.0, -2.5, -1.0, 0.5, 2.0, 5.5):
        fn.cyl("galvanized", (x, 0, 5.2), (x, 1.8, 5.2), 0.05, n=12)
    for x0, x1 in ((-5.5, 2.0),):
        for y in (0.15, 1.7):
            fn.bar("galvanized", (x0, y, 5.2), (x1, y, 5.2), 0.04, 0.04)
        fn.box(GHOST, x0, x1, 0.15, 1.7, 5.19, 5.21)
    fn.solid("steel", K.cut(K.solid_box(2.1, 5.4, 0.1, 1.7, 5.3, 5.38), K.solid_box(2.2, 5.3, 0.2, 1.6, 5, 6)))
    for i in range(7):
        fn.box("steel", 2.6 + 0.4 * i, 2.64 + 0.4 * i, 0.2, 1.6, 5.32, 5.36)
    street_building(m)
    ground(m, -5.5, 5.5, -5.55, 6.0, depth=1.6, top=-0.1)


# ---- Civil infrastructure elements ----
@schematic("aeco-00659", "A bridge superstructure of girders and a deck, as a schematic.",
           "Four girders that span from support to support, diaphragms between them, the bearings they sit on, the deck slab, the barriers at its edges and an expansion joint at the end.",
           "a bridge superstructure, pulled apart")
def s_bridge_superstructure(m):
    m.cut = (-1, 0, 0, 0.0)
    m.poster_pull = 0.5
    zs = (-2.4, -0.8, 0.8, 2.4)
    gd = m.part("girders", "Girders", "The long beams that carry the bridge from one support to the next.", concept="aeco-01030", move=(0, 0, 0), role="primary")
    br = m.part("bearings", "Bearings", "Pads between the girders and the supports. They pass the load down and let the bridge grow and shrink with temperature.",
                concept="aeco-01031", move=(0, -0.8, 0), role="support")
    for z in zs:
        gd.i_member("steel", (-6.0, 0.75, z), (6.0, 0.75, z), 1.3, 0.5, 0.06, 0.03)
        for x in (-5.7, 5.7):
            br.box("dark", x - 0.25, x + 0.25, 0.0, 0.1, z - 0.25, z + 0.25)
    dp = m.part("diaphragms", "Diaphragms", "Cross members between the girders. They keep the girders upright and make them share a heavy wheel load.", move=(0, -0.3, 1.5), role="bracing")
    for x in (-5.5, 0.0, 5.5):
        for z0, z1 in zip(zs, zs[1:]):
            dp.bar("steel", (x, 0.35, z0 + 0.05), (x, 1.15, z1 - 0.05), 0.08, 0.08)
            dp.bar("steel", (x, 1.15, z0 + 0.05), (x, 0.35, z1 - 0.05), 0.08, 0.08)
    m.part("deck", "Deck", "The slab that traffic runs on. It spans across the girders and works together with them.", concept="aeco-01062", move=(0, 1.2, 0),
           role="deck").box("concrete", -6.0, 6.0, 1.4, 1.65, -3.3, 3.3)
    bar = m.part("barriers", "Barriers", "Concrete walls along both edges of the deck. They keep vehicles on the bridge.", concept="aeco-00665", move=(0, 2.0, 0), role="protection")
    for s in (-1, 1):
        bar.extrude("concrete", K.swap([(s * 3.3, 1.65), (s * 2.85, 1.65), (s * 3.05, 2.5), (s * 3.3, 2.5)]), "x", -6.0, 6.0)
    m.part("expansion-joint", "Expansion joint", "A sealed gap across the deck at the end of the span. It lets the bridge move without cracking the road surface.",
           move=(1.0, 1.2, 0), role="movement").box("dark", 6.0, 6.15, 1.45, 1.66, -3.3, 3.3)
    sup = m.part("supports", "Supports", "The tops of the abutment and the pier, drawn as a ghost.", concept="aeco-00660", move=(0, -1.6, 0), role="context")
    for x in (-5.7, 5.7):
        sup.box(GHOST, x - 0.6, x + 0.6, -1.0, 0.0, -3.3, 3.3)


@schematic("aeco-00660", "A bridge substructure, as a schematic.",
           "Two abutments with wing walls at the ends, a pier of two columns and a cap in the middle, their footings, and the piles under the pier. The deck above is a ghost.",
           "a bridge substructure under a ghosted deck")
def s_bridge_substructure(m):
    ab = m.part("abutments", "Abutments", "The supports at the two ends. Each carries the end of the span and holds back the earth of the approach.",
                concept="aeco-01032", move=(0, 0, 0), role="end support")
    ww = m.part("wing-walls", "Wing walls", "Walls that spread out from each abutment. They hold the sides of the approach embankment.", move=(0, 0, 0), role="earth retention")
    ft = m.part("footings", "Footings", "Concrete pads under the abutments and the pier. They spread the load on the ground or on the piles.", move=(0, -1.2, 0), role="foundation")
    for s in (-1, 1):
        x = s * 8.0
        ab.box("concrete", x - 0.5, x + 0.5, 0.0, 4.0, -3.0, 3.0)
        ab.box("concrete", x + s * 0.1, x + s * 0.5, 4.0, 5.2, -3.0, 3.0)
        ft.box("concrete", x - 1.3, x + 1.3, -0.7, 0.0, -3.3, 3.3)
        for z in (-3.0, 3.0):
            zz = z + (0.2 if z > 0 else -0.2)
            ww.extrude("concrete", [(x + s * 0.5, 0.0), (x + s * 3.5, 0.0), (x + s * 3.5, 2.0), (x + s * 0.5, 5.2)], "z", min(z, zz), max(z, zz))
    pier = m.part("pier", "Pier", "The support in the middle: two columns and a cap beam across their tops, where the bearings sit.",
                  concept="aeco-01033", move=(0, 0, 0), role="intermediate support")
    for z in (-1.6, 1.6):
        pier.cyl("concrete", (0, 0.0, z), (0, 3.2, z), 0.45, n=18)
    pier.box("concrete", -0.6, 0.6, 3.2, 4.0, -3.0, 3.0)
    ft.box("concrete", -1.5, 1.5, -0.9, 0.0, -3.0, 3.0)
    pl = m.part("piles", "Piles", "Driven under the pier footing, where the ground near the surface is too weak or the river could scour it away.",
                concept="aeco-01005", move=(0, -2.6, 0), role="foundation")
    for x in (-0.9, 0.9):
        for z in (-2.2, 0.0, 2.2):
            pl.cyl("steel", (x, -0.9, z), (x, -4.5, z), 0.17, n=12)
    bs = m.part("bearing-seats", "Bearing seats", "Level pads on top of the abutments and the pier cap. Each bearing of the superstructure sits on one.",
                concept="aeco-01031", move=(0, 0.8, 0), role="support")
    for x in (-7.8, 0.0, 7.8):
        for z in (-2.4, -0.8, 0.8, 2.4):
            bs.box("dark", x - 0.25, x + 0.25, 4.0, 4.12, z - 0.25, z + 0.25)
    dk = m.part("superstructure", "Superstructure", "The girders and the deck that the substructure carries, drawn as a ghost.", concept="aeco-00659", move=(0, 2.0, 0), role="context")
    dk.box(GHOST, -7.9, 7.9, 4.12, 5.2, -3.0, 3.0)


@schematic("aeco-00663", "A ballasted rail track, as a schematic.",
           "Two rails held to the ties by fastenings, the ties bedded in ballast, a layer of subballast and the formation below. The ballast is cut back to show the ties.",
           "a ballasted rail track, the ballast cut back")
def s_rail_track(m):
    m.cut = (-1, 0, 0, 0.0)
    m.poster_pull = 0.3
    rails = m.part("rails", "Rails", "Two steel rails, 1,435 mm apart on standard gauge. They carry and guide the wheels.", concept="aeco-01034", move=(0, 1.0, 0), role="running surface")
    fast = m.part("fastenings", "Fastenings", "A clip and a pad at every tie. They hold the rail down and to gauge, and still let it flex.", move=(0, 0.6, 0), role="connection")
    ties = m.part("ties", "Ties", "Concrete or timber cross members. They hold the two rails at the right distance and spread the load into the ballast.",
                  concept="aeco-01035", move=(0, 0.2, 0), role="support")
    for z in (-0.75, 0.75):
        rails.sweep("steel", K.rail_profile(), (-3.2, 0.22, z), (3.2, 0.22, z))
    for i in range(10):
        x = -2.9 + 0.65 * i
        ties.box("concrete", x - 0.13, x + 0.13, 0.0, 0.22, -1.3, 1.3)
        for z in (-0.75, 0.75):
            for s in (-1, 1):
                fast.box("dark", x - 0.06, x + 0.06, 0.22, 0.27, z + s * 0.09, z + s * 0.2)
    m.part("ballast", "Ballast", "Crushed stone packed round the ties. It holds the track in place, drains water and can be re-packed to restore the level.",
           concept="aeco-00785", move=(0, -0.3, 0), role="bed").extrude("gravel", K.swap([(-2.6, -0.35), (2.6, -0.35), (1.8, 0.15), (-1.8, 0.15)]), "x", -3.2, 0.3)
    m.part("subballast", "Subballast", "A layer of finer, graded material. It keeps the ballast and the soil below from mixing and sheds water to the sides.",
           move=(0, -0.7, 0), role="bed").extrude("concrete", K.swap([(-3.3, -0.6), (3.3, -0.6), (2.9, -0.35), (-2.9, -0.35)]), "x", -3.2, 1.7)
    m.part("formation", "Formation", "The prepared ground the track is built on, shaped with a fall to each side.", move=(0, -1.1, 0),
           role="support").extrude("gravel", K.swap([(-4.2, -1.1), (4.2, -1.1), (3.6, -0.6), (-3.6, -0.6)]), "x", -3.2, 3.2)


@schematic("aeco-00470", "Civil infrastructure elements along one route, as a schematic.",
           "One part for each element: a road pavement on an embankment, a bridge superstructure on its substructure, a culvert under the embankment, a traffic barrier, a rail track beside the road and the lining of a tunnel at the far end.",
           "civil infrastructure elements along a route")
def s_civil_elements(m):
    rp = m.part("road-pavement", "Road pavement structure", "The layers of the road, on the embankments at both ends of the bridge.", concept="aeco-00661", move=(0, 0.8, 0), role="carriageway")
    for x0, x1 in ((-12.0, -4.0), (4.0, 12.0)):
        rp.box("asphalt", x0, x1, 2.8, 3.0, -2.0, 2.0)
    sup = m.part("bridge-superstructure", "Bridge superstructure", "Girders and a deck that carry the road over the gap.", concept="aeco-00659", move=(0, 1.6, 0), role="span")
    sup.box("concrete", -4.0, 4.0, 2.75, 3.0, -2.2, 2.2)
    for z in (-1.5, 0.0, 1.5):
        sup.i_member("steel", (-3.9, 2.25, z), (3.9, 2.25, z), 1.0, 0.4, 0.06, 0.04)
    sub = m.part("bridge-substructure", "Bridge substructure", "Two abutments and a pier that carry the span down to the ground.", concept="aeco-00660", move=(0, 0, 0), role="support")
    for x in (-4.3, 4.3):
        sub.box("concrete", x - 0.3, x + 0.3, -0.4, 2.75 if abs(x) < 1 else 3.0, -2.3, 2.3)
    sub.box("concrete", -0.35, 0.35, 1.3, 1.75, -2.0, 2.0)
    for z in (-1.2, 1.2):
        sub.cyl("concrete", (0, -0.4, z), (0, 1.3, z), 0.35, n=14)
    cv = m.part("culvert", "Culvert", "A pipe through the embankment. It lets a stream pass under the road.", concept="aeco-00664", move=(0, 0, 2.0), role="drainage")
    cv.solid("concrete", K.cut(K.solid(lambda s: s.cyl(None, (-8.0, 0.6, -4.6), (-8.0, 0.6, 4.6), 0.75, n=20)), K.solid(lambda s: s.cyl(None, (-8.0, 0.6, -5), (-8.0, 0.6, 5), 0.6, n=20))))
    tb = m.part("traffic-barrier", "Traffic barrier", "A steel rail on posts along the edge of the road and the bridge.", concept="aeco-00665", move=(0, 1.4, 1.2), role="protection")
    tb.box("galvanized", -12.0, 12.0, 3.45, 3.75, 2.0, 2.06)
    for i in range(13):
        tb.box("galvanized", -11.9 + 1.98 * i, -11.8 + 1.98 * i, 3.0, 3.7, 2.06, 2.16)
    rt = m.part("rail-track", "Rail track", "Rails on ties in ballast, on the low ground beside the road.", concept="aeco-00663", move=(0, 0, 2.5), role="track")
    rt.extrude("gravel", K.swap([(5.2, -0.4), (8.2, -0.4), (7.6, 0.0), (5.8, 0.0)]), "x", -12.0, 12.0)
    for z in (6.2, 7.2):
        rt.box("steel", -12.0, 12.0, 0.1, 0.25, z - 0.05, z + 0.05)
    for i in range(25):
        rt.box("concrete", -11.8 + 0.98 * i, -11.5 + 0.98 * i, 0.0, 0.1, 5.9, 7.5)
    tl = m.part("tunnel-lining", "Tunnel lining", "The concrete tube of a tunnel, where the road enters the hill.", concept="aeco-00662", move=(2.5, 0, 0), role="tunnel")
    tl.solid("concrete", K.cut(K.solid(lambda s: s.cyl(None, (12.0, 4.2, 0), (15.0, 4.2, 0), 3.2, n=28)), K.solid(lambda s: s.cyl(None, (11, 4.2, 0), (16, 4.2, 0), 2.8, n=28)),
                              K.solid_box(11, 16, 0, 2.8, -4, 4)))
    tl.box("asphalt", 12.0, 15.0, 2.8, 3.0, -2.6, 2.6)
    eb = m.part("embankments", "Embankments and hill", "The earthworks the road runs on and the hill the tunnel enters, drawn as a ghost.", move=(0, 0, 0), role="context")
    for x0, x1 in ((-12.0, -4.6), (4.6, 12.0)):
        eb.extrude(GHOST, K.swap([(-5.0, -0.4), (5.0, -0.4), (2.4, 2.8), (-2.4, 2.8)]), "x", x0, x1)
    eb.box(GHOST, 12.0, 15.0, -0.4, 8.2, -5.0, 5.0)


# ---- Built assets ----
@schematic("aeco-01073", "A building taken apart into its main systems, as a schematic.",
           "From the bottom up: the substructure, the superstructure, the building envelope, the interior construction, the building services and the vertical transportation. Pull it apart to see each one.",
           "a building taken apart into its main systems")
def s_building(m):
    m.cut = (0, 0, -1, 0.0)
    m.poster_pull = 0.6
    sub = m.part("substructure", "Substructure", "Footings and a slab on grade. They carry the building on the ground.", concept="aeco-00456", move=(0, -2.5, 0), role="foundation")
    sub.box("concrete", -4.2, 4.2, -0.2, 0.0, -2.7, 2.7)
    for x in (-3.8, 0.0, 3.8):
        for z in (-2.3, 2.3):
            sub.box("concrete", x - 0.6, x + 0.6, -0.7, -0.2, z - 0.6, z + 0.6)
    sup = m.part("superstructure", "Superstructure", "Columns, beams and floor slabs. They carry every load down to the substructure.", concept="aeco-00457", move=(0, 0, 0), role="structure")
    for x in (-3.8, 0.0, 3.8):
        for z in (-2.3, 2.3):
            sup.box("steel", x - 0.12, x + 0.12, 0, 6.0, z - 0.12, z + 0.12)
    for y in (3.0, 6.0):
        sup.solid("concrete", K.cut(K.solid_box(-3.95, 3.95, y - 0.2, y, -2.45, 2.45), K.solid_box(1.6, 3.4, y - 1, y + 1, -2.0, -0.4)))
    env = m.part("envelope", "Building envelope", "Walls, windows and the roof covering. They separate inside from outside.", concept="aeco-00458", move=(0, 0, 4.5), role="enclosure")
    holes = [K.solid_box(x - 0.7, x + 0.7, y + 0.9, y + 2.2, 2, 3) for x in (-2.4, 0.0, 2.4) for y in (0, 3)]
    env.solid("siding", K.cut(K.solid_box(-4.1, 4.1, 0, 6.3, 2.5, 2.65), *holes))
    for x in (-2.4, 0.0, 2.4):
        for y in (0, 3):
            env.box("glass", x - 0.7, x + 0.7, y + 0.9, y + 2.2, 2.56, 2.59)
    env.box("membrane", -4.1, 4.1, 6.0, 6.3, -2.65, 2.5)
    env.box("siding", 3.95, 4.1, 0, 6.0, -2.65, 2.5)
    inter = m.part("interior-construction", "Interior construction", "Partitions, doors, ceilings and finishes. They make the rooms.", concept="aeco-00459", move=(-6.0, 0, 0), role="fit-out")
    for y in (0, 3):
        inter.solid("gypsum", K.cut(K.solid_box(-1.5, -1.4, y, y + 2.75, -2.3, 2.3), K.solid_box(-2, -1, y - 1, y + 2.1, 0.6, 1.5)))
        inter.box("gypsum", -3.7, -1.5, y, y + 2.75, -0.3, -0.2)
    svc = m.part("services", "Building services", "A rooftop unit, a duct riser and pipes: the plumbing, HVAC, fire protection, electrical and communications systems.",
                 concept="aeco-00462", move=(0, 3.5, 0), role="services")
    svc.box("paint", -1.0, 1.0, 6.3, 7.3, -1.8, -0.6)
    svc.duct("galvanized", [(0.0, 6.3, -1.2), (0.0, 0.5, -1.2)], 0.5, 0.4, up=(0, 0, 1))
    for y in (2.55, 5.55):
        svc.duct("galvanized", [(0.25, y, -1.2), (1.4, y, -1.2)], 0.3, 0.4)
    svc.pipe("steel", [(0.6, 0.0, -1.9), (0.6, 5.6, -1.9)], 0.07)
    vt = m.part("vertical-transportation", "Vertical transportation", "A stair and an elevator in the opening through the floors.", concept="aeco-00460", move=(6.0, 0, 0), role="circulation")
    vt.solid("paint", K.cut(K.solid_box(2.5, 3.4, 0, 6.0, -2.0, -1.2), K.solid_box(2.56, 3.34, 0.06, 5.94, -1.94, 0)))
    vt.extrude("concrete", K.steps(16, 0.1875, 0.11, x0=1.62, y0=0, top=0.0, waist=0.12), "z", -1.1, -0.4)


@schematic("aeco-00506", "A road bridge over a river, as a schematic.",
           "The superstructure of girders and a deck, the substructure of two abutments and a pier, the approach embankments, the barriers and the river it crosses.",
           "a road bridge over a river")
def s_bridge(m):
    sup = m.part("superstructure", "Superstructure", "The girders and the deck. This is the part that spans.", concept="aeco-00659", move=(0, 1.5, 0), role="span")
    sup.box("concrete", -8.0, 8.0, 4.9, 5.2, -3.0, 3.0)
    for z in (-2.2, -0.7, 0.7, 2.2):
        sup.i_member("steel", (-7.9, 4.3, z), (7.9, 4.3, z), 1.2, 0.45, 0.07, 0.04)
    sub = m.part("substructure", "Substructure", "Two abutments, a pier and their footings. They carry the span down to the ground.", concept="aeco-00660", move=(0, 0, 0), role="support")
    for s in (-1, 1):
        sub.box("concrete", s * 8.0 - 0.5, s * 8.0 + 0.5, -0.5, 3.7, -3.0, 3.0)
        sub.box("concrete", s * 8.3 - 0.2, s * 8.3 + 0.2, 3.7, 5.2, -3.0, 3.0)
    sub.box("concrete", -0.6, 0.6, 3.0, 3.7, -3.0, 3.0)
    for z in (-1.6, 1.6):
        sub.cyl("concrete", (0, -1.2, z), (0, 3.0, z), 0.45, n=16)
    sub.box("concrete", -1.4, 1.4, -1.8, -1.2, -3.0, 3.0)
    ap = m.part("approaches", "Approach embankments", "Earth fill that brings the road up to the level of the deck at each end.", move=(0, 0, 0), role="approach")
    for s in (-1, 1):
        ap.extrude("gravel", [(s * 8.5, -0.5), (s * 13.0, -0.5), (s * 13.0, 5.0), (s * 8.5, 5.0)], "z", -3.0, 3.0)
    rd = m.part("roadway", "Roadway", "The road surface, carried across the deck and the approaches without a break.", concept="aeco-00661", move=(0, 2.6, 0), role="carriageway")
    rd.box("asphalt", -13.0, 13.0, 5.2, 5.3, -2.5, 2.5)
    bar = m.part("barriers", "Barriers", "Walls along both edges that keep vehicles on the bridge.", concept="aeco-00665", move=(0, 3.4, 0), role="protection")
    for s in (-1, 1):
        bar.box("concrete", -8.5, 8.5, 5.2, 6.1, s * 2.75 - 0.15, s * 2.75 + 0.15)
    rv = m.part("river", "River", "The obstacle the bridge crosses.", concept="aeco-00413", move=(0, -1.0, 0), role="context")
    rv.box("water", -7.4, 7.4, -1.0, 0.3, -5.0, 5.0)


@schematic("aeco-00507", "A road tunnel through a hill, as a schematic.",
           "The portal where the road enters, the lining of the tube, the roadway, jet fans under the crown for ventilation, a row of lights, an emergency walkway and a cross passage to a second tube.",
           "a road tunnel through a ghosted hill")
def s_tunnel(m):
    m.cut = (0, 0, -1, 0.0)
    tube = lambda r, x0, x1: K.solid(lambda s: s.cyl(None, (x0, 2.0, 0), (x1, 2.0, 0), r, n=28))
    m.part("lining", "Tunnel lining", "The concrete tube. It holds the ground up and keeps water out.", concept="aeco-00662", move=(0, 0, 0),
           role="structure").solid("concrete", K.cut(tube(4.0, -8.0, 6.0), tube(3.6, -9, 7), K.solid_box(-9, 7, -3, 0.0, -5, 5)))
    pt = m.part("portal", "Portal", "The wall at the mouth of the tunnel. It holds back the slope above the opening.", move=(3.0, 0, 0), role="entrance")
    pt.solid("concrete", K.cut(K.solid_box(6.0, 6.6, 0.0, 7.5, -6.0, 6.0), tube(3.6, 5, 8)))
    m.part("roadway", "Roadway", "Two lanes on a slab in the bottom of the tube.", concept="aeco-00661", move=(0, -0.8, 0), role="carriageway").box("asphalt", -8.0, 9.0, 0.0, 0.25, -3.0, 3.0)
    wk = m.part("walkway", "Emergency walkway", "A raised walk along one side. People leave on foot along it if there is a fire.", move=(0, 0, 0), role="escape")
    wk.box("concrete", -8.0, 6.0, 0.25, 0.6, -3.2, -2.3)
    fans = m.part("jet-fans", "Jet fans", "Fans hung under the crown. They push air along the tunnel, to clear exhaust fumes and, in a fire, to drive the smoke one way.", move=(0, 0, 0), role="ventilation")
    for x in (-4.0, 2.0):
        for z in (-0.8, 0.8):
            fans.cyl("galvanized", (x - 1.0, 4.9, z), (x + 1.0, 4.9, z), 0.4, n=16)
    lt = m.part("lighting", "Tunnel lighting", "Rows of luminaires. They are brightest near the portal, so that eyes can adapt from daylight.", concept="aeco-00827", move=(0, 0, 0), role="lighting")
    for i in range(8):
        lt.box("paint", -7.5 + 1.8 * i, -6.7 + 1.8 * i, 4.2, 4.3, 2.3, 2.6)
    cp = m.part("cross-passage", "Cross passage", "A short passage with a fire door to the second tube. It is the way out when one tube fills with smoke.", move=(0, 0, -2.0), role="escape")
    cp.solid("concrete", K.cut(K.solid_box(-3.2, -0.8, 0.25, 3.0, -7.5, -3.4), K.solid_box(-2.9, -1.1, 0.5, 2.7, -8, -3)))
    cp.box("steel", -2.9, -1.1, 0.5, 2.7, -3.75, -3.68)
    hill = m.part("hill", "Hill", "The ground the tunnel passes through, drawn as a ghost.", move=(0, 0, 0), role="context")
    hill.solid(GHOST, K.cut(K.solid_box(-8.0, 6.0, 0.0, 9.0, -7.5, 6.0), tube(4.01, -9, 7), K.solid_box(-9, 7, -1, 2.0, -4.01, 4.01)))


@schematic("aeco-00505", "A two-lane road on a low embankment, as a schematic.",
           "The carriageway with its lane markings, the shoulders, a ditch on one side and a barrier on the other, a sign, a culvert under the road and the embankment that carries it all.",
           "a two-lane road on an embankment")
def s_road(m):
    m.cut = (-1, 0, 0, 0.0)
    m.part("embankment", "Embankment", "Compacted earth that lifts the road above the wet ground and gives it an even grade.", move=(0, -1.0, 0),
           role="earthwork").solid("gravel", K.cut(K.solid(lambda s: s.extrude(None, K.swap([(-7.5, -1.2), (7.0, -1.2), (7.0, -0.2), (5.6, 0.0), (-5.6, 0.0), (-6.4, -0.8), (-7.0, -0.8), (-7.5, -0.4)]), "x", -6.0, 6.0)),
                                                    K.solid(lambda s: s.cyl(None, (2.5, -0.65, -8), (2.5, -0.65, 8), 0.4, n=16))))
    m.part("carriageway", "Carriageway", "The paved part that traffic uses: two lanes, one in each direction.", concept="aeco-00661", move=(0, 0.6, 0),
           role="carriageway").box("asphalt", -6.0, 6.0, 0.0, 0.15, -3.5, 3.5)
    mk = m.part("markings", "Lane markings", "A centre line and two edge lines.", move=(0, 1.0, 0), role="guidance")
    for i in range(6):
        mk.box("paint", -5.6 + 2.0 * i, -4.4 + 2.0 * i, 0.15, 0.16, -0.06, 0.06)
    for z in (-3.3, 3.3):
        mk.box("paint", -6.0, 6.0, 0.15, 0.16, z - 0.05, z + 0.05)
    sh = m.part("shoulders", "Shoulders", "Strips beside the lanes. They support the edge of the pavement and give room to stop.", move=(0, 0.3, 0), role="edge")
    for z0, z1 in ((-5.4, -3.5), (3.5, 5.4)):
        sh.box("gravel", -6.0, 6.0, 0.0, 0.12, z0, z1)
    m.part("ditch", "Ditch", "A channel along the low side. Water from the road and the land runs to it and along it.", move=(0, 0, -1.5),
           role="drainage").extrude("water", K.swap([(-7.0, -0.8), (-6.4, -0.8), (-6.2, -0.6), (-7.2, -0.6)]), "x", -6.0, 6.0)
    cv = m.part("culvert", "Culvert", "A pipe under the road. It lets the water of the ditch cross to the other side.", concept="aeco-00664", move=(0, -1.6, 0), role="drainage")
    cv.solid("concrete", K.cut(K.solid(lambda s: s.cyl(None, (2.5, -0.65, -7.3), (2.5, -0.65, 7.2), 0.39, n=16)), K.solid(lambda s: s.cyl(None, (2.5, -0.65, -8), (2.5, -0.65, 8), 0.3, n=16))))
    tb = m.part("barrier", "Traffic barrier", "A steel rail on posts where the drop beside the road is steep.", concept="aeco-00665", move=(0, 0.8, 1.2), role="protection")
    tb.box("galvanized", -6.0, 6.0, 0.55, 0.85, 5.1, 5.16)
    for i in range(7):
        tb.box("galvanized", -5.9 + 1.95 * i, -5.8 + 1.95 * i, 0.1, 0.8, 5.16, 5.26)
    sg = m.part("sign", "Traffic sign", "It tells drivers the rule or the hazard ahead.", move=(0, 1.2, -1.0), role="guidance")
    sg.cyl("galvanized", (-3.0, 0.1, -5.0), (-3.0, 2.6, -5.0), 0.05, n=12)
    sg.cyl("paint", (-2.95, 2.4, -5.0), (-2.9, 2.4, -5.0), 0.45, n=16)


@schematic("aeco-00508", "An electrified railway line, as a schematic.",
           "A track on its ballast and formation, masts that carry the overhead contact line, a signal, and a platform beside the track.",
           "an electrified railway line with a platform")
def s_railway(m):
    m.cut = (-1, 0, 0, 0.0)
    m.part("formation", "Formation", "The earthwork the line is built on.", move=(0, -1.2, 0), role="earthwork").extrude(
        "gravel", K.swap([(-5.0, -1.0), (6.5, -1.0), (6.5, -0.4), (-4.4, -0.4)]), "x", -8.0, 8.0)
    tk = m.part("track", "Track", "Rails on ties in ballast. It carries and guides the trains.", concept="aeco-00663", move=(0, 0, 0), role="track")
    tk.extrude("gravel", K.swap([(-2.4, -0.4), (2.4, -0.4), (1.7, 0.05), (-1.7, 0.05)]), "x", -8.0, 8.0)
    for i in range(25):
        tk.box("concrete", -7.9 + 0.65 * i, -7.64 + 0.65 * i, 0.05, 0.2, -1.3, 1.3)
    for z in (-0.75, 0.75):
        tk.sweep("steel", K.rail_profile(), (-8.0, 0.2, z), (8.0, 0.2, z))
    ms = m.part("masts", "Masts", "Steel posts beside the track, each with an arm that holds the wires over the middle of the track.", move=(0, 0, -1.5), role="support")
    for x in (-6.0, 0.0, 6.0):
        ms.i_member("galvanized", (x, -0.4, -3.2), (x, 6.6, -3.2), 0.25, 0.25, 0.03, 0.02)
        ms.bar("galvanized", (x, 6.3, -3.2), (x, 6.3, 0.2), 0.08, 0.08)
        ms.bar("galvanized", (x, 4.9, -3.1), (x, 6.2, -0.2), 0.05, 0.05)
    ol = m.part("overhead-line", "Overhead contact line", "A wire held level over the track, hung from a second wire above it. The train takes its power from it through a pantograph.",
                move=(0, 1.2, 0), role="power supply")
    span = lambda x: 0.5 * (1 - math.cos(2 * math.pi * (x + 6.0) / 6.0)) / 2
    strand(ol, "dark", [(-8.0 + 16.0 * k / 32, 6.2 - span(-8.0 + 16.0 * k / 32), 0.0) for k in range(33)], 0.08)
    strand(ol, "dark", [(-8.0, 5.4, 0.0), (8.0, 5.4, 0.0)], 0.08)
    for x in (-4.5, -3.0, -1.5, 1.5, 3.0, 4.5):
        ol.bar("dark", (x, 5.4, 0.0), (x, 6.2 - span(x), 0.0), 0.05, 0.05, up=(0, 0, 1))
    sg = m.part("signal", "Signal", "Lights on a post that tell the driver whether the line ahead is clear.", move=(0, 0, 1.5), role="control")
    sg.cyl("galvanized", (4.5, -0.4, 2.6), (4.5, 3.4, 2.6), 0.07, n=12)
    sg.box("dark", 4.3, 4.42, 3.0, 4.1, 2.4, 2.8)
    pf = m.part("platform", "Platform", "A raised surface beside the track, level with the floor of the train.", move=(0, 0, 2.0), role="access")
    pf.box("concrete", -8.0, 1.0, -0.4, 0.95, 1.75, 5.5)
    pf.box("yellow", -8.0, 1.0, 0.95, 0.96, 2.1, 2.3)


def house(p, x, z, w=2.4, d=2.4):
    p.box(GHOST, x - w / 2, x + w / 2, 0, 2.4, z - d / 2, z + d / 2)
    p.extrude(GHOST, K.swap([(z - d / 2, 2.4), (z + d / 2, 2.4), (z, 3.5)]), "x", x - w / 2, x + w / 2)


@schematic("aeco-00514", "A water and sewer network under a street, as a schematic.",
           "A water main with a valve and a hydrant, service pipes to each house, a sewer main with manholes, the laterals that bring the waste of each house to it, and a storm sewer with a street inlet.",
           "a water and sewer network under a ghosted street")
def s_water_sewer_network(m):
    m.cut = (0, -1, 0, -0.05)
    wm = m.part("water-main", "Water main", "A pipe under pressure along the street. It brings treated water to every property.", concept="aeco-00813", move=(0, -0.4, 0), role="supply")
    wm.pipe("steel", [(-7.0, -1.2, 1.0), (7.0, -1.2, 1.0)], 0.16)
    vh = m.part("valves-and-hydrant", "Valve and hydrant", "A valve that closes one length of main for repair, and a hydrant where the fire service takes water.", concept="aeco-00814", role="control")
    vh.cyl("yellow", (-5.0, -1.4, 1.0), (-5.0, -0.95, 1.0), 0.26, n=14)
    vh.cyl("steel", (-5.0, -0.95, 1.0), (-5.0, 0.02, 1.0), 0.06, n=12)
    vh.pipe("steel", [(4.5, -1.2, 1.0), (4.5, -1.2, -0.3), (4.5, 0.1, -0.3)], 0.1, bend=0.2)
    vh.cyl("yellow", (4.5, 0.0, -0.3), (4.5, 0.85, -0.3), 0.16, n=12)
    vh.cyl("yellow", (4.5, 0.6, -0.5), (4.5, 0.6, -0.1), 0.08, n=12)
    ws = m.part("water-services", "Water services", "A small pipe from the main to each house, with a meter.", concept="aeco-00813", role="supply")
    sm = m.part("sewer-main", "Sewer main", "A larger pipe, deeper, that falls steadily. The waste flows along it by gravity to the treatment plant.", concept="aeco-00813",
                move=(0, -1.0, 0), role="collection")
    sm.pipe("dark", [(-7.0, -2.3, 2.6), (7.0, -2.7, 2.6)], 0.24)
    mh = m.part("manholes", "Manholes", "Chambers on the sewer at every junction and bend. Crews reach the pipe through them.", role="access")
    lat = m.part("sewer-laterals", "Sewer laterals", "The pipe from each house down to the sewer main.", concept="aeco-00813", role="collection")
    hs = m.part("houses", "Houses", "The properties the network serves, drawn as a ghost.", move=(0, 0, 0), role="context")
    for x in (-5.5, -1.8, 1.9, 5.6):
        house(hs, x, -3.2)
        ws.pipe("steel", [(x - 0.6, -1.2, 1.0), (x - 0.6, -1.2, -2.0), (x - 0.6, 0.3, -2.0)], 0.05, bend=0.15)
        lat.pipe("dark", [(x + 0.6, -0.9, -2.0), (x + 0.6, -2.2, 2.6)], 0.09)
    for x in (-3.6, 3.7):
        mh.cyl("concrete", (x, -2.9, 2.6), (x, 0.0, 2.6), 0.5, n=16)
        mh.cyl("dark", (x, 0.0, 2.6), (x, 0.04, 2.6), 0.36, n=16)
    st = m.part("storm-sewer", "Storm sewer", "A separate pipe for rain water, with an inlet at the curb. It runs to a stream, not to the treatment plant.",
                concept="aeco-00813", move=(0, -0.6, 0.8), role="drainage")
    st.pipe("steel", [(-7.0, -1.6, 4.2), (7.0, -1.8, 4.2)], 0.2)
    st.solid("concrete", K.cut(K.solid_box(-0.4, 0.4, -1.8, 0.0, 3.8, 4.6), K.solid_box(-0.3, 0.3, -1.7, 1, 3.9, 4.5)))
    st.box("dark", -0.3, 0.3, -0.04, 0.01, 3.9, 4.5)
    ground(m, -7.0, 7.0, -4.6, 5.2, depth=3.2, label="Street", note="The street and the ground under it, drawn as a ghost.")


@schematic("aeco-00516", "A concrete gravity dam, as a schematic.",
           "The dam across a valley, the reservoir behind it, a spillway over the crest for floods, an intake tower with an outlet pipe through the dam, and a powerhouse at the foot.",
           "a concrete gravity dam with its reservoir")
def s_dam(m):
    m.cut = (0, 0, -1, -1.0)
    dam = K.solid(lambda s: s.extrude(None, [(-1.0, 0.0), (5.5, 0.0), (0.6, 8.0), (-1.0, 8.0)], "z", -8.0, 8.0))
    m.part("dam-body", "Dam body", "A mass of concrete, thick at the base. Its own weight holds back the water.", move=(0, 0, 0),
           role="barrier").solid("concrete", K.cut(dam, K.solid_box(-2, 7, 6.8, 9, -2.0, 2.0)))
    sp = m.part("spillway", "Spillway", "A lowered length of the crest with a smooth chute. Flood water passes over it, so the dam is never overtopped.", move=(1.5, 1.0, 0), role="flood relief")
    sp.extrude("concrete", [(-1.0, 6.5), (0.6, 6.8), (1.52, 6.5), (5.5, 0.0), (5.9, 0.0), (5.9, 0.25), (1.75, 6.85), (0.6, 7.1), (-1.0, 6.8)], "z", -2.0, 2.0)
    for z in (-2.1, 2.0):
        sp.extrude("concrete", [(-1.0, 6.8), (0.6, 6.8), (5.5, 0.0), (6.0, 0.0), (1.2, 8.0), (-1.0, 8.0)], "z", z, z + 0.1)
    it = m.part("intake-and-outlet", "Intake tower and outlet", "A tower in the reservoir with gates, and a pipe through the dam. Water is drawn off here for supply or for power.", move=(-1.5, 0, 0), role="outlet works")
    it.box("concrete", -2.6, -1.4, 0.0, 8.6, 4.2, 5.4)
    it.pipe("steel", [(-1.4, 1.0, 4.8), (6.5, 1.0, 4.8)], 0.45, n=16)
    ph = m.part("powerhouse", "Powerhouse", "A building at the foot of the dam. The water turns turbines in it and makes electricity.", move=(2.5, 0, 0), role="power")
    ph.box("paint", 6.5, 9.0, 0.0, 2.6, 3.4, 6.4)
    m.part("crest-road", "Crest road", "A road along the top of the dam, over the spillway on a bridge.", move=(0, 2.0, 0), role="access").box("asphalt", -0.9, 0.5, 8.0, 8.15, -8.0, 8.0)
    m.part("reservoir", "Reservoir", "The lake the dam holds back.", move=(-3.0, 0, 0), role="storage").box("water", -9.0, -1.0, 0.0, 6.6, -8.0, 8.0)
    v = m.part("valley", "Valley floor", "The rock the dam stands on, drawn as a ghost.", move=(0, -1.0, 0), role="context")
    v.box(GHOST, -9.0, 9.5, -1.0, 0.0, -8.0, 8.0)


@schematic("aeco-00517", "A levee beside a river, as a schematic.",
           "An earth embankment with a clay core, stone protection on the river side, a cutoff wall under it against seepage, a drain at the landward toe, a road on the crest, the river in flood and the land the levee protects.",
           "a levee between a river and the land it protects")
def s_levee(m):
    m.cut = (-1, 0, 0, 0.0)
    m.poster_pull = 0.25
    sec = lambda pts: K.swap(pts)
    m.part("embankment", "Embankment", "A long bank of compacted earth, with gentle slopes so that it stays stable when soaked.", move=(0, 0, 0),
           role="barrier").solid("gravel", K.cut(K.solid(lambda s: s.extrude(None, sec([(-6.0, 0.0), (6.5, 0.0), (1.5, 3.5), (-1.5, 3.5)]), "x", -5.0, 5.0)),
                                                 K.solid(lambda s: s.extrude(None, sec([(-1.6, -0.1), (1.6, -0.1), (0.6, 3.2), (-0.6, 3.2)]), "x", -6, 6))))
    m.part("clay-core", "Clay core", "A band of clay in the middle. Water passes through it very slowly, so the levee does not leak.", move=(0, 1.2, 0),
           role="seal").extrude("brick", sec([(-1.6, -0.1), (1.6, -0.1), (0.6, 3.2), (-0.6, 3.2)]), "x", -5.0, 5.0)
    m.part("cutoff-wall", "Cutoff wall", "A thin wall of sheet piles or clay under the levee. It blocks water that would seep through the ground below.", move=(0, -1.2, 0),
           role="seal").box("steel", -5.0, 5.0, -3.0, -0.1, -0.15, 0.15)
    m.part("riprap", "Slope protection", "Heavy stone on the river side. It keeps the current and the waves from washing the bank away.", move=(0, 0.6, -1.2),
           role="protection").extrude("concrete", sec([(-6.4, 0.0), (-6.0, 0.0), (-1.5, 3.5), (-1.9, 3.5)]), "x", -5.0, 5.0)
    td = m.part("toe-drain", "Toe drain", "Gravel and a pipe at the landward foot. Water that does seep through comes out here safely, without carrying soil away.",
                concept="aeco-00813", move=(0, 0, 1.2), role="drainage")
    td.extrude("gravel", sec([(5.6, -0.6), (7.0, -0.6), (7.0, 0.0), (6.5, 0.0), (5.6, 0.6)]), "x", -5.0, 5.0)
    td.cyl("plastic", (-5.3, -0.3, 6.5), (5.3, -0.3, 6.5), 0.14, n=12)
    m.part("crest-road", "Crest road", "A track along the top for inspection and for bringing material in a flood.", move=(0, 1.8, 0), role="access").box("asphalt", -5.0, 5.0, 3.5, 3.6, -1.3, 1.3)
    m.part("river", "River in flood", "The water the levee holds back, shown at a high level.", concept="aeco-00413", move=(0, 0, -2.5), role="context").extrude(
        "water", sec([(-11.0, 0.0), (-6.4, 0.0), (-3.2, 2.5), (-11.0, 2.5)]), "x", -5.0, 5.0)
    ld = m.part("protected-land", "Protected land", "The land behind the levee, lower than the flood, drawn as a ghost with a house.", concept="aeco-00423", move=(0, 0, 0), role="context")
    ld.box(GHOST, -5.0, 5.0, -3.0, 0.0, -11.0, 12.0)
    house(ld, 0.0, 10.0)


@schematic("aeco-00519", "A solar farm, as a schematic.",
           "Rows of photovoltaic modules on posts, buried cables that collect their current, an inverter station, a transformer that raises the voltage for the grid, an access road and a fence.",
           "a solar farm")
def s_solar_farm(m):
    mod = m.part("module-rows", "Module rows", "Long tables of photovoltaic modules, tilted to the sun and spaced so that one row does not shade the next.", move=(0, 1.2, 0), role="generation")
    posts = m.part("posts", "Posts", "Steel posts driven into the ground. They carry the tables.", move=(0, 0, 0), role="support")
    for i in range(5):
        z = -4.0 + 2.0 * i
        mod.sweep("dark", [(-4.5, -0.03), (4.5, -0.03), (4.5, 0.03), (-4.5, 0.03)], (-1.5, 1.9, z - 0.55), (-1.5, 1.1, z + 0.55), up=(0, 1, 0.7))
        for x in (-5.5, -3.5, -1.5, 0.5, 2.5):
            posts.cyl("galvanized", (x, 0, z), (x, 1.5, z), 0.06, n=12)
    cb = m.part("collector-cables", "Collector cables", "Buried cables from the end of each row to the inverter station.", concept="aeco-00828", move=(0, -0.8, 0), role="collection")
    wire(cb, [(3.6, -0.4, -4.0), (3.6, -0.4, 4.0)], 0.06)
    for i in range(5):
        wire(cb, [(3.0, 1.2, -4.0 + 2.0 * i), (3.6, 1.2, -4.0 + 2.0 * i), (3.6, -0.4, -4.0 + 2.0 * i)], 0.04)
    wire(cb, [(3.6, -0.4, 0.0), (5.5, -0.4, 0.0), (5.5, 0.2, 0.0)], 0.06)
    inv = m.part("inverter-station", "Inverter station", "A cabinet where the direct current of the modules is turned into alternating current.", move=(0, 0, 0), role="conversion")
    inv.box("paint", 4.9, 6.1, 0.2, 2.2, -1.0, 1.0)
    inv.box("concrete", 4.7, 6.3, 0.0, 0.2, -1.2, 1.2)
    tx = m.part("transformer", "Transformer", "It raises the voltage so the power can travel along the grid with little loss.", concept="aeco-00825", move=(0, 0, 1.2), role="conversion")
    tx.box("paint", 5.0, 6.0, 0.2, 1.6, 2.0, 3.2)
    tx.box("concrete", 4.8, 6.2, 0.0, 0.2, 1.8, 3.4)
    for dx in (-0.3, 0.0, 0.3):
        tx.cyl("ceramic", (5.5 + dx, 1.6, 2.6), (5.5 + dx, 2.1, 2.6), 0.07, n=12)
    wire(tx, [(5.5, 1.0, 1.0), (5.5, 1.0, 2.0)], 0.06)
    m.part("access-road", "Access road", "A gravel track for building the farm and for maintenance.", move=(0, 0, 0), role="access").box("gravel", 6.6, 8.2, 0.0, 0.05, -5.5, 5.5)
    fn = m.part("fence", "Fence", "It keeps people and animals away from live equipment.", concept="aeco-00658", move=(0, 0, 0), role="boundary")
    line = [(-6.5, 5.5), (-6.5, -5.5), (8.6, -5.5), (8.6, 5.5), (-6.5, 5.5)]
    for (x0, z0), (x1, z1) in zip(line, line[1:]):
        fn.bar("galvanized", (x0, 1.6, z0), (x1, 1.6, z1), 0.05, 0.05)
        fn.bar(GHOST, (x0, 0.8, z0), (x1, 0.8, z1), 0.02, 1.6)
        fn.cyl("galvanized", (x0, 0, z0), (x0, 1.6, z0), 0.06, n=12)


def turbine(tower, nacelle, rotor, x, z, h=9.0, turn=0.0):
    tower.cyl("paint", (x, 0.3, z), (x, h, z), 0.35, r1=0.2, n=16)
    nacelle.box("paint", x - 0.35, x + 0.35, h, h + 0.6, z - 0.6, z + 0.9)
    rotor.cyl("paint", (x, h + 0.3, z + 0.9), (x, h + 0.3, z + 1.3), 0.25, r1=0.1, n=12)
    for k in range(3):
        a = turn + k * 2 * math.pi / 3
        rotor.sweep("paint", [(-0.22, -0.04), (0.22, -0.04), (0.08, 0.04), (-0.1, 0.04)], (x, h + 0.3, z + 1.1),
                    (x + 4.2 * math.sin(a), h + 0.3 + 4.2 * math.cos(a), z + 1.1), up=(0, 0, 1), scale_end=0.3)


@schematic("aeco-00520", "A wind farm, as a schematic.",
           "Three wind turbines, each a tower with a nacelle and a rotor on a concrete foundation, the buried cables that collect their power, a substation and the access road.",
           "a wind farm of three turbines")
def s_wind_farm(m):
    tw = m.part("towers", "Towers", "Steel tubes that lift the rotor into the stronger, steadier wind high above the ground.", move=(0, 0, 0), role="support")
    nc = m.part("nacelles", "Nacelles", "The housing on top of each tower. Inside are the gearbox and the generator, and a drive that turns the whole head into the wind.",
                move=(0, 1.5, 0), role="generation")
    rt = m.part("rotors", "Rotors", "Three blades on a hub. The wind turns them, and they turn the generator.", move=(0, 1.5, 2.0), role="generation")
    fd = m.part("foundations", "Foundations", "A wide, heavy pad of concrete under each tower. It keeps the turbine from being blown over.", move=(0, -1.5, 0), role="foundation")
    for i, x in enumerate((-8.0, 0.0, 8.0)):
        turbine(tw, nc, rt, x, 0.0, turn=0.5 * i)
        fd.cyl("concrete", (x, -0.8, 0.0), (x, 0.0, 0.0), 2.2, n=20)
        fd.cyl("concrete", (x, 0.0, 0.0), (x, 0.3, 0.0), 0.7, n=16)
    cb = m.part("collector-cables", "Collector cables", "Buried cables from turbine to turbine and on to the substation.", concept="aeco-00828", move=(0, -0.8, 1.0), role="collection")
    wire(cb, [(-8.0, -0.5, 0.6), (-8.0, -0.5, 4.0), (10.5, -0.5, 4.0), (10.5, 0.2, 4.0)], 0.08)
    for x in (0.0, 8.0):
        wire(cb, [(x, -0.5, 0.6), (x, -0.5, 4.0)], 0.08)
    ss = m.part("substation", "Substation", "A transformer and switchgear. They raise the voltage and connect the farm to the grid.", concept="aeco-00521", move=(1.5, 0, 0), role="conversion")
    ss.box("paint", 10.0, 11.6, 0.2, 1.8, 3.2, 4.8)
    ss.box("concrete", 9.6, 12.0, 0.0, 0.2, 2.8, 6.8)
    ss.box("paint", 10.2, 11.4, 0.2, 2.4, 5.2, 6.4)
    m.part("access-road", "Access road", "A track wide enough for the cranes and the long blades to reach every turbine.", move=(0, 0, -1.0),
           role="access").box("gravel", -10.0, 12.0, 0.0, 0.05, -3.2, -1.8)
    ground(m, -11.0, 12.5, -3.5, 7.2, depth=1.0)


@schematic("aeco-00521", "An electrical substation, as a schematic.",
           "An incoming line on a gantry, a disconnect switch, a circuit breaker, a busbar on insulators, a power transformer, the outgoing feeders, a control building and the fence, over a buried ground grid.",
           "an electrical substation")
def s_substation(m):
    def insulator(p, x, z, y0, y1):
        p.cyl("ceramic", (x, y0, z), (x, y1, z), 0.1, n=12)
        for k in range(3):
            yy = y0 + (y1 - y0) * (k + 1) / 4
            p.cyl("ceramic", (x, yy, z), (x, yy + 0.06, z), 0.2, n=12)
    gt = m.part("gantry", "Line gantry", "A steel frame where the incoming line ends. The conductors drop from it to the equipment.", move=(-1.5, 0, 0), role="termination")
    for z in (-2.6, 2.6):
        gt.box("galvanized", -6.6, -6.3, 0, 7.0, z - 0.15, z + 0.15)
    gt.box("galvanized", -6.6, -6.3, 6.7, 7.0, -2.6, 2.6)
    cond = m.part("conductors", "Conductors", "Three bare conductors, one for each phase, from the line through each piece of equipment in turn.", move=(0, 1.0, 0), role="conductor")
    ds = m.part("disconnect-switch", "Disconnect switch", "Blades in the open air. They are opened, with no current flowing, to show plainly that a section is dead before work starts.", role="switching")
    cbk = m.part("circuit-breaker", "Circuit breaker", "It interrupts the current, even the huge current of a fault, in a few hundredths of a second.", concept="aeco-01068", role="switching")
    bus = m.part("busbar", "Busbar", "Rigid conductors on insulators. The incoming line, the transformer and the feeders all join here.", move=(0, 0.6, 0), role="conductor")
    for z in (-1.5, 0.0, 1.5):
        strand(cond, "dark", [(-6.45, 6.7, z), (-4.6, 3.75, z), (-3.4, 3.75, z)], 0.07)
        strand(cond, "dark", [(-3.4, 3.75, z), (-2.0, 3.55, z)], 0.07)
        for x in (-4.6, -3.4):
            ds.box("galvanized", x - 0.1, x + 0.1, 0, 2.6, z - 0.1, z + 0.1)
            insulator(ds, x, z, 2.6, 3.7)
        ds.box("chrome", -4.6, -3.4, 3.7, 3.8, z - 0.04, z + 0.04)
        cbk.box("galvanized", -2.1, -1.9, 0, 1.4, z - 0.1, z + 0.1)
        cbk.cyl("paint", (-2.0, 1.4, z), (-2.0, 2.4, z), 0.25, n=14)
        insulator(cbk, -2.0, z, 2.4, 3.5)
        strand(cond, "dark", [(-2.0, 3.55, z), (-0.2, 4.3, z)], 0.07)
        bus.box("galvanized", -0.3, -0.1, 0, 3.2, z - 0.1, z + 0.1)
        insulator(bus, -0.2, z, 3.2, 4.2)
        strand(cond, "dark", [(-0.2, 4.3, z), (1.6, 3.5, z * 0.5)], 0.07)
    tx = m.part("power-transformer", "Power transformer", "The heart of the substation. It changes the voltage between the level of the line and the level of the feeders.",
                concept="aeco-00825", move=(0, 0, 0), role="conversion")
    tx.box("paint", 1.2, 3.6, 0.3, 2.6, -1.3, 1.3)
    tx.box("concrete", 0.8, 4.0, 0.0, 0.3, -1.7, 1.7)
    for zz in (-0.75, 0.0, 0.75):
        insulator(tx, 1.6, zz, 2.6, 3.45)
        tx.cyl("ceramic", (3.2, 2.6, zz), (3.2, 3.0, zz), 0.08, n=12)
    for k in range(6):
        tx.box("steel", 1.4 + 0.36 * k, 1.5 + 0.36 * k, 0.6, 2.4, 1.3, 1.7)
    fd = m.part("feeders", "Outgoing feeders", "Cables at the lower voltage. They leave below ground for the town or the plant the substation serves.", concept="aeco-00828", move=(1.5, 0, 0), role="conductor")
    for zz in (-0.75, 0.0, 0.75):
        fd.pipe("dark", [(3.2, 3.0, zz), (3.2, 3.3, zz), (4.6, 3.3, zz), (4.6, -0.6, zz), (7.5, -0.6, zz)], 0.05, bend=0.2)
    cbd = m.part("control-building", "Control building", "It houses the relays that watch for faults, the batteries and the link to the control centre.", move=(0, 0, 1.5), role="control")
    cbd.box("paint", 3.5, 6.5, 0, 2.6, 3.0, 5.0)
    gg = m.part("ground-grid", "Ground grid", "A mesh of bare copper buried under the whole yard. In a fault it keeps the ground under a person's feet at one voltage.",
                concept="aeco-00632", move=(0, -1.2, 0), role="protection")
    for x in (-7.0, -3.5, 0.0, 3.5, 7.0):
        gg.box("chrome", x - 0.04, x + 0.04, -0.54, -0.46, -5.5, 5.5)
    for zz in (-5.5, -2.75, 0.0, 2.75, 5.5):
        gg.box("chrome", -7.0, 7.0, -0.54, -0.46, zz - 0.04, zz + 0.04)
    fn = m.part("fence", "Fence", "It keeps everyone but trained staff away from the live parts.", concept="aeco-00658", move=(0, 0, 0), role="boundary")
    line = [(-7.5, 5.8), (-7.5, -5.8), (7.5, -5.8), (7.5, 5.8), (-7.5, 5.8)]
    for (x0, z0), (x1, z1) in zip(line, line[1:]):
        fn.bar("galvanized", (x0, 2.2, z0), (x1, 2.2, z1), 0.05, 0.05)
        fn.bar(GHOST, (x0, 1.1, z0), (x1, 1.1, z1), 0.02, 2.2)
        fn.cyl("galvanized", (x0, 0, z0), (x0, 2.2, z0), 0.06, n=12)


def pylon(tower, arms, ins, x, h=12.0):
    for sx in (-1, 1):
        for sz in (-1, 1):
            tower.bar("galvanized", (x + sx * 1.4, 0.3, sz * 1.4), (x + sx * 0.3, h, sz * 0.3), 0.14, 0.14)
    for y in (3.0, 6.0, 9.0):
        k = 1.4 - 1.1 * (y - 0.3) / (h - 0.3)
        tower.solid("galvanized", K.cut(K.solid_box(x - k - 0.06, x + k + 0.06, y - 0.06, y + 0.06, -k - 0.06, k + 0.06), K.solid_box(x - k + 0.06, x + k - 0.06, y - 1, y + 1, -k + 0.06, k - 0.06)))
    tower.bar("galvanized", (x, h, 0), (x, h + 1.6, 0), 0.14, 0.14, up=(0, 0, 1))
    for y, reach in ((8.6, 3.4), (10.6, 2.6)):
        arms.bar("galvanized", (x, y, -reach), (x, y, reach), 0.14, 0.14)
        for s in (-1, 1):
            arms.bar("galvanized", (x, y + 1.1, s * 0.3), (x, y + 0.05, s * reach), 0.08, 0.08)
            ins.cyl("ceramic", (x, y - 0.05, s * reach), (x, y - 1.0, s * reach), 0.1, n=12)
            for q in range(3):
                ins.cyl("ceramic", (x, y - 0.3 - 0.25 * q, s * reach), (x, y - 0.36 - 0.25 * q, s * reach), 0.2, n=12)


def strand(p, mat, path, t):
    """An overhead wire as square bars from point to point. A round wire this thin is narrower than the hidden-line
    drawing can follow, and comes out in dashes; the flat faces of a bar draw as one unbroken line."""
    for a, b in zip(path, path[1:]):
        p.bar(mat, a, b, t, t)


def catenary(x0, x1, y, z, sag, n=10):
    return [(x0 + (x1 - x0) * k / n, y - sag * (1 - (2 * k / n - 1) ** 2), z) for k in range(n + 1)]


@schematic("aeco-00522", "An overhead transmission line, as a schematic.",
           "Two lattice towers on their foundations, the cross arms, the insulator strings, the conductors that hang between the towers and a shield wire on top.",
           "an overhead transmission line of two towers")
def s_transmission_line(m):
    tw = m.part("towers", "Towers", "Steel lattice towers. They hold the conductors high enough that nothing on the ground comes near them.", move=(0, 0, 0), role="support")
    arms = m.part("cross-arms", "Cross arms", "Arms that hold the conductors out from the tower and apart from each other.", move=(0, 0, 0), role="support")
    ins = m.part("insulators", "Insulator strings", "Chains of porcelain or glass discs. The conductor hangs from them, so that no current reaches the steel of the tower.", move=(0, -0.8, 0), role="insulation")
    fd = m.part("foundations", "Foundations", "A concrete pier under each leg. It must resist being pulled out as much as being pushed in.", move=(0, -1.5, 0), role="foundation")
    for x in (-9.0, 9.0):
        pylon(tw, arms, ins, x)
        for sx in (-1, 1):
            for sz in (-1, 1):
                fd.cyl("concrete", (x + sx * 1.4, -1.2, sz * 1.4), (x + sx * 1.4, 0.3, sz * 1.4), 0.4, n=12)
    cd = m.part("conductors", "Conductors", "Bare aluminium cables with a steel core. They sag between the towers, more on a hot day.", concept="aeco-00828", move=(0, -1.6, 0), role="conductor")
    for y, reach in ((7.6, 3.4), (9.6, 2.6)):
        for s in (-1, 1):
            for x0, x1 in ((-13.0, -9.0), (-9.0, 9.0), (9.0, 13.0)):
                span = x1 - x0
                pts = catenary(x0, x1, y, s * reach, 1.8) if span > 10 else ([(x0, y - 0.5, s * reach), (x1, y, s * reach)] if x0 < -9 else [(x0, y, s * reach), (x1, y - 0.5, s * reach)])
                strand(cd, "aluminium", pts, 0.09)
    sw = m.part("shield-wire", "Shield wire", "A wire along the very top, tied to the ground through the towers. Lightning strikes it and not the conductors.", move=(0, 1.2, 0), role="protection")
    strand(sw, "steel", catenary(-9.0, 9.0, 13.6, 0.0, 1.0), 0.07)
    ground(m, -13.0, 13.0, -4.5, 4.5, depth=1.4)


# ---- Spaces ----
@schematic("aeco-00527", "One level of a three-storey building, as a schematic.",
           "The middle level drawn solid: its floor, the walls that enclose it and the core that passes through it. The levels below and above are ghosts.",
           "one level of a ghosted three-storey building")
def s_level(m):
    m.cut = (0, 0, -1, 0.0)
    m.part("floor", "Floor of the level", "The floor people stand on. A level is named and measured from the top of this floor.", concept="aeco-01012", move=(0, -0.6, 0),
           role="base").solid("concrete", K.cut(K.solid_box(-4, 4, 2.8, 3.0, -2.5, 2.5), K.solid_box(1.8, 3.4, 2, 4, -2.1, -0.5)))
    en = m.part("enclosure", "Walls of the level", "The exterior walls of this level, from its floor to the floor above.", concept="aeco-00595", move=(0, 0, 0), role="enclosure")
    en.solid("siding", K.cut(K.solid_box(-4, 4, 3.0, 5.8, -2.5, 2.5), K.solid_box(-3.85, 5, 2, 7, -2.35, 5)))
    sp = m.part("rooms", "Rooms on the level", "The spaces on this level: rooms, a corridor and the openings of the core. A level is a horizontal slice of the building and everything in it.",
                concept="aeco-00531", move=(0, 0.8, 0), role="contents")
    sp.box("gypsum", -1.0, -0.9, 3.0, 5.6, -2.35, 0.2)
    sp.box("gypsum", -3.85, 1.6, 3.0, 5.6, 0.2, 0.3)
    co = m.part("core", "Core", "The stair and elevator shaft. It passes through every level and joins them.", concept="aeco-00550", move=(0, 0, 0), role="connection")
    co.solid(GHOST, K.cut(K.solid_box(1.8, 3.4, 0, 9.0, -2.1, -0.5), K.solid_box(1.9, 3.3, -1, 10, -2.0, -0.6)))
    lb = m.part("level-below", "Level below", "The level under this one, drawn as a ghost.", move=(0, -1.5, 0), role="context")
    lb.box(GHOST, -4, 4, -0.2, 0.0, -2.5, 2.5)
    lb.poly(GHOST, [(-4, 0, -2.5), (4, 0, -2.5), (4, 2.8, -2.5), (-4, 2.8, -2.5)])
    lb.poly(GHOST, [(-4, 0, 2.5), (-4, 0, -2.5), (-4, 2.8, -2.5), (-4, 2.8, 2.5)])
    la = m.part("level-above", "Level above", "The level over this one, drawn as a ghost.", move=(0, 1.5, 0), role="context")
    la.box(GHOST, -4, 4, 5.8, 6.0, -2.5, 2.5)
    la.poly(GHOST, [(-4, 6, -2.5), (4, 6, -2.5), (4, 9, -2.5), (-4, 9, -2.5)])
    la.poly(GHOST, [(-4, 6, 2.5), (-4, 6, -2.5), (-4, 9, -2.5), (-4, 9, 2.5)])
    la.poly(GHOST, [(-4, 9, 2.5), (4, 9, 2.5), (4, 9, -2.5), (-4, 9, -2.5)])


@schematic("aeco-00528", "A basement under a building, as a schematic.",
           "The storey below the ground: its walls against the soil, its floor slab, the ground floor above it, a stair down, and a window well that lets in daylight.",
           "a basement in ghosted ground")
def s_basement(m):
    m.cut = (0, 0, -1, -0.1)
    m.poster_pull = 0.5
    m.part("basement-walls", "Basement walls", "Concrete walls that hold back the soil and carry the building above.", concept="aeco-00586", move=(0, 0, 0),
           role="enclosure").solid("concrete", K.cut(K.solid_box(-4, 4, -3.0, 0.0, -2.5, 2.5), K.solid_box(-3.7, 3.7, -4, 1, -2.2, 2.2), K.solid_box(3, 5, -1.4, -0.5, 0.2, 1.4)))
    m.part("floor-slab", "Basement floor", "A slab on the ground, the lowest floor of the building.", concept="aeco-00587", move=(0, -0.8, 0),
           role="floor").box("concrete", -3.7, 3.7, -3.0, -2.85, -2.2, 2.2)
    m.part("ground-floor", "Ground floor", "The floor at ground level. It is the ceiling of the basement.", concept="aeco-01012", move=(0, 3.5, 0),
           role="floor").solid("concrete", K.cut(K.solid_box(-4, 4, 0.0, 0.2, -2.5, 2.5), K.solid_box(-3.6, -0.5, -1, 1, -2.1, -1.0)))
    m.part("stair", "Stair", "The way down from the ground floor.", concept="aeco-00594", move=(0, 0, 1.0),
           role="access").extrude("concrete", K.steps(15, 0.19, 0.2, x0=-3.5, y0=-2.85, top=0.0, waist=0.15), "z", -2.1, -1.1)
    ww = m.part("window-well", "Window well", "A small pit outside a basement window. It holds the soil back so that daylight reaches the window.", move=(1.2, 0, 0), role="daylight")
    ww.solid("galvanized", K.cut(K.solid_box(4.0, 5.0, -1.7, 0.1, 0.0, 1.6), K.solid_box(3.9, 4.9, -1.6, 1, 0.1, 1.5)))
    ww.box("glass", 3.84, 3.88, -1.4, -0.5, 0.2, 1.4)
    eq = m.part("equipment", "Equipment", "Basements often hold the plant of the building, here a boiler and a water heater, drawn as a ghost.", concept="aeco-00547", move=(0, 0, 0), role="context")
    eq.box(GHOST, 1.6, 2.8, -2.85, -1.3, -2.0, -1.0)
    eq.cyl(GHOST, (0.6, -2.85, -1.5), (0.6, -1.4, -1.5), 0.35, n=14)
    ground(m, -5.5, 6.0, -3.5, 3.5, depth=3.3)


@schematic("aeco-00529", "A mezzanine in a tall storey, as a schematic.",
           "A partial floor between the main floor and the roof, on its own columns and beams, with a stair up to it and a guard along its open edge.",
           "a mezzanine in a ghosted tall storey")
def s_mezzanine(m):
    m.part("deck", "Mezzanine floor", "A floor over part of the room only. The space under and over it stays part of the same storey.", concept="aeco-01012", move=(0, 1.0, 0),
           role="floor").box("concrete", -4.0, 0.5, 2.8, 3.0, -2.5, 0.6)
    fr = m.part("frame", "Columns and beams", "The structure that carries the mezzanine. It often stands free of the building frame.", concept="aeco-00590", move=(0, 0, 0), role="structure")
    for x in (-3.8, -1.75, 0.3):
        for z in (-2.3, 0.4):
            fr.box("steel", x - 0.08, x + 0.08, 0, 2.5, z - 0.08, z + 0.08)
    for z in (-2.3, 0.4):
        fr.i_member("steel", (-4.0, 2.65, z), (0.5, 2.65, z), 0.3, 0.16, 0.02, 0.012)
    for x in (-3.8, -1.75, 0.3):
        fr.i_member("steel", (x, 2.65, -2.2), (x, 2.65, 0.3), 0.3, 0.16, 0.02, 0.012)
    m.part("stair", "Stair", "The way up from the main floor.", concept="aeco-00594", move=(1.0, 0, 0),
           role="access").extrude("concrete", K.steps(16, 0.1875, 0.2, x0=3.7, y0=0, direction=-1, top=0.0, waist=0.15), "z", -2.3, -1.3)
    g = m.part("guard", "Guard", "A rail along the open edge. It stops people and goods from falling to the floor below.", concept="aeco-01021", move=(0, 1.6, 0), role="protection")
    for z in (0.56,):
        g.box("steel", -4.0, 0.5, 4.0, 4.06, z - 0.03, z + 0.03)
        g.box("steel", -4.0, 0.5, 3.5, 3.54, z - 0.02, z + 0.02)
        for i in range(6):
            g.box("steel", -3.97 + 0.88 * i, -3.91 + 0.88 * i, 3.0, 4.0, z - 0.03, z + 0.03)
    g.box("steel", 0.44, 0.5, 4.0, 4.06, -1.2, 0.6)
    g.box("steel", 0.44, 0.5, 3.0, 4.0, -1.23, -1.17)
    st = m.part("storage", "Use under and over", "Racks below and an office above, drawn as a ghost: a mezzanine doubles the use of part of the floor.", move=(0, 0, 0), role="context")
    st.box(GHOST, -3.4, -0.4, 0, 2.2, -1.9, -0.9)
    st.box(GHOST, -3.6, -1.6, 3.0, 5.2, -2.3, -0.3)
    shell(m, storeys=1, h=6.0)


@schematic("aeco-00550", "A service shaft through three floors, as a schematic.",
           "The fire-rated walls of the shaft, the duct, pipes and cables that rise in it, an access door, and at each floor a fire damper where the duct leaves and a seal round the pipes.",
           "a service shaft through three ghosted floors")
def s_shaft(m):
    m.cut = (0, 0, -1, -1.7)
    wall = m.part("shaft-walls", "Shaft walls", "Fire-rated walls round the shaft. A fire on one floor must not travel up it to the next.", concept="aeco-00602", move=(0, 0, 0), role="enclosure")
    wall.solid("gypsum", K.cut(K.solid_box(-1.2, 1.2, 0, 9.0, -2.5, -0.9), K.solid_box(-1.1, 1.1, -1, 10, -2.4, -1.0), K.solid_box(-0.9, 0.0, -1, 10, -1.2, 0),
                              *[K.solid_box(0.2, 1.0, y + 0.3, y + 1.6, -1.2, 0) for y in (0, 3, 6)],
                              *[K.solid_box(1, 2, y + 2.2, y + 2.7, -2.0, -1.4) for y in (0, 3, 6)]))
    d = m.part("duct-riser", "Duct riser", "A duct that rises through the building, with a branch to each floor.", move=(0, 0, 1.5), role="service")
    d.duct("galvanized", [(-0.45, 0.2, -1.7), (-0.45, 9.4, -1.7)], 0.7, 0.9, up=(0, 0, 1))
    fd = m.part("fire-dampers", "Fire dampers", "A shutter in the branch duct where it passes through the shaft wall. It closes in a fire.", move=(1.2, 0, 0), role="protection")
    for y in (0, 3, 6):
        d.duct("galvanized", [(-0.1, y + 2.45, -1.7), (2.4, y + 2.45, -1.7)], 0.5, 0.4)
        fd.box("dark", 1.05, 1.35, y + 2.15, y + 2.75, -2.05, -1.35)
    p = m.part("pipe-risers", "Pipe risers", "Water, drain and heating pipes that rise beside the duct.", concept="aeco-00813", move=(0, 0, 1.5), role="service")
    for x, r in ((0.35, 0.09), (0.6, 0.06), (0.8, 0.06)):
        p.pipe("steel", [(x, 0.2, -2.1), (x, 9.4, -2.1)], r)
    cb = m.part("cable-riser", "Cable riser", "A ladder tray with the power and data cables.", concept="aeco-00828", move=(0, 0, 1.5), role="service")
    cb.box("dark", 0.3, 0.9, 0.2, 9.4, -1.45, -1.38)
    ad = m.part("access-doors", "Access doors", "A fire-rated door at each floor. Valves and dampers inside the shaft are reached through it.", move=(0, 0, 1.0), role="access")
    fs = m.part("firestopping", "Firestopping", "The seal where the shaft passes through each floor slab, and round every pipe. It closes the gaps a fire would use.",
                concept="aeco-00798", move=(0, 0, 0), role="protection")
    for y in (0, 3, 6):
        ad.box("steel", 0.2, 1.0, y + 0.3, y + 1.6, -0.98, -0.92)
        fs.solid("yellow", K.cut(K.solid_box(-1.1, 1.1, y - 0.2, y, -2.4, -1.0), K.solid_box(-0.8, -0.1, y - 1, y + 1, -2.15, -1.25)))
    fl = m.part("floors", "Floors", "The three floors the shaft passes through, drawn as a ghost.", move=(0, 0, 0), role="context")
    for y in (0, 3, 6):
        fl.solid(GHOST, K.cut(K.solid_box(-3.5, 3.5, y - 0.2, y, -2.5, 1.5), K.solid_box(-1.2, 1.2, y - 1, y + 1, -2.5, -0.9)))


@schematic("aeco-00543", "A stairwell of an exit stair, as a schematic.",
           "The fire-rated enclosure, the flights and landings inside it, a self-closing fire door at each floor, the handrails, and the exit door at the bottom that leads outside.",
           "a stairwell through two storeys, its front wall left out")
def s_stairwell(m):
    m.cut = (0, 0, -1, 0.0)
    en = m.part("enclosure", "Enclosure", "Fire-rated walls round the stair. They keep fire and smoke out for long enough that everyone can walk down.", concept="aeco-01017", move=(0, 0, 0), role="enclosure")
    en.solid("concrete", K.cut(K.solid_box(-2.6, 2.6, 0, 6.6, -1.7, 1.7), K.solid_box(-2.4, 2.4, -1, 7, -1.5, 3), K.solid_box(2, 3, 0, 2.1, -1.3, -0.3), K.solid_box(2, 3, 3.0, 5.1, -1.3, -0.3),
                             K.solid_box(-3, -2, 0, 2.1, 0.3, 1.3)))
    fl = m.part("flights", "Flights", "The runs of steps, two to each storey.", concept="aeco-01019", move=(0, 0, 1.5), role="stair")
    ld = m.part("landings", "Landings", "Level platforms at each floor and halfway between, where the stair turns.", concept="aeco-01020", move=(0, 0, 1.5), role="stair")
    hr = m.part("handrails", "Handrails", "A rail on each flight, continuous round the turns, so that a hand never has to let go.", concept="aeco-01021", move=(0, 0.5, 1.5), role="protection")
    for y0 in (0, 3):
        fl.extrude("concrete", K.steps(8, 0.1875, 0.28, x0=1.12, y0=y0, direction=-1, top=0.0), "z", 0.1, 1.4)
        fl.extrude("concrete", K.steps(8, 0.1875, 0.28, x0=-1.12, y0=y0 + 1.5, direction=1, top=0.0), "z", -1.4, -0.1)
        ld.box("concrete", -2.4, -1.12, y0 + 1.3, y0 + 1.5, -1.5, 1.5)
        ld.box("concrete", 1.12, 2.4, y0 + 2.8, y0 + 3.0, -1.5, 1.5)
        hr.bar("steel", (1.1, y0 + 0.95, 0.1), (-1.14, y0 + 2.45, 0.1), 0.05, 0.05)
        hr.bar("steel", (-1.1, y0 + 2.45, -0.1), (1.14, y0 + 3.95, -0.1), 0.05, 0.05)
    fdoor = m.part("fire-doors", "Fire doors", "A door at each floor that closes by itself and latches. A stair is only safe while its doors are shut.", concept="aeco-00603", move=(1.2, 0, 0), role="opening")
    for y in (0, 3):
        fdoor.box("steel", 2.47, 2.53, y + 0.02, y + 2.1, -1.3, -0.3)
    m.part("exit-door", "Exit discharge door", "The door at the bottom that opens to the outside, in the direction people are moving.", concept="aeco-00598", move=(-1.2, 0, 0),
           role="opening").box("steel", -2.53, -2.47, 0.02, 2.1, 0.3, 1.3)
    f = m.part("floors", "Floors", "The floors the stair serves, drawn as a ghost.", move=(0, 0, 0), role="context")
    for y in (0, 3, 6):
        f.box(GHOST, 2.6, 5.0, y - 0.2, y, -1.7, 1.7)


@schematic("aeco-00546", "An atrium through three floors, as a schematic.",
           "A tall open space in the middle of a building: the floors with their opening, the guards at the edge of each gallery, the skylight over the top, and a stair across the void.",
           "an atrium through three floors under a skylight")
def s_atrium(m):
    m.cut = (0, 0, -1, 0.0)
    gal = m.part("gallery-floors", "Gallery floors", "The upper floors, each with a large opening. People on every level look into the same space.", concept="aeco-01012", move=(0, 0, 0), role="floor")
    gd = m.part("guards", "Guards", "Glass guards round the opening at each level.", concept="aeco-01021", move=(0, 0.4, 0), role="protection")
    for y in (3.0, 6.0):
        gal.solid("concrete", K.cut(K.solid_box(-5, 5, y - 0.25, y, -3.5, 3.5), K.solid_box(-2.5, 2.5, y - 1, y + 1, -1.5, 1.5)))
        gd.solid("glass", K.cut(K.solid_box(-2.5, 2.5, y, y + 1.1, -1.5, 1.5), K.solid_box(-2.46, 2.46, y - 1, y + 2, -1.46, 1.46)))
    m.part("atrium-floor", "Atrium floor", "The floor at the bottom of the void, often a lobby or a meeting place.", concept="aeco-00542", move=(0, -0.8, 0),
           role="floor").box("concrete", -5, 5, -0.25, 0.0, -3.5, 3.5)
    rf = m.part("roof", "Roof", "The roof round the skylight.", concept="aeco-00592", move=(0, 1.0, 0), role="enclosure")
    rf.solid("concrete", K.cut(K.solid_box(-5, 5, 8.75, 9.0, -3.5, 3.5), K.solid_box(-2.5, 2.5, 8, 10, -1.5, 1.5)))
    sk = m.part("skylight", "Skylight", "A glass roof over the void. It brings daylight down to every level.", concept="aeco-00600", move=(0, 2.0, 0), role="daylight")
    sk.extrude("glass", K.swap([(-1.5, 9.0), (1.5, 9.0), (0.0, 10.0)]), "x", -2.5, 2.5)
    for x in (-2.5, -1.25, 0.0, 1.25, 2.44):
        sk.bar("aluminium", (x + 0.03, 9.0, -1.5), (x + 0.03, 10.0, 0.0), 0.06, 0.06)
        sk.bar("aluminium", (x + 0.03, 9.0, 1.5), (x + 0.03, 10.0, 0.0), 0.06, 0.06)
    st = m.part("stair", "Open stair", "A stair across the void. It joins the levels in full view and invites people to walk.", concept="aeco-00594", move=(0, 0, 1.0), role="circulation")
    st.extrude("concrete", K.steps(16, 0.1875, 0.28, x0=-2.3, y0=0, top=0.0, waist=0.15), "z", 0.4, 1.5)
    cols = m.part("columns", "Columns", "The columns round the void, drawn as a ghost.", concept="aeco-01009", move=(0, 0, 0), role="context")
    for x in (-2.7, 2.7):
        for z in (-1.7, 1.7):
            cols.box(GHOST, x - 0.15, x + 0.15, 0, 8.75, z - 0.15, z + 0.15)


@schematic("aeco-00532", "A fire compartment on one floor, as a schematic.",
           "One part of a floor closed off by fire-rated walls and the floors above and below, with a fire door, a fire damper where a duct crosses the wall and a sealed pipe penetration. The rest of the floor is a ghost.",
           "a fire compartment on one floor of a ghosted building")
def s_fire_compartment(m):
    wall = m.part("fire-walls", "Fire-rated walls", "Walls built and tested to hold back fire for a set time, such as one or two hours. They run from the floor to the underside of the floor above, with no gap.",
                  concept="aeco-00602", move=(0, 0, 0), role="boundary")
    wall.solid("brick", K.cut(K.solid_box(-1.0, 4.0, 0, 3.0, -2.5, 2.5), K.solid_box(-0.85, 5, -1, 4, -2.35, 5),
                             K.solid_box(-2, 0, 0, 2.1, 0.6, 1.6), K.solid_box(-2, 0, 2.3, 2.8, -1.6, -0.9), K.solid_box(-2, 0, 0.9, 1.1, -0.3, -0.1)))
    m.part("floor", "Fire-rated floor", "The floor of the compartment. With the floor above, it stops fire from spreading up or down.", concept="aeco-01012", move=(0, -0.8, 0),
           role="boundary").box("concrete", -1.0, 4.0, -0.2, 0.0, -2.5, 2.5)
    m.part("fire-door", "Fire door", "A door with the same kind of rating as the wall. It closes by itself, because an open door is a hole in the compartment.",
           concept="aeco-00603", move=(-1.2, 0, 0), role="protected opening").box("steel", -0.96, -0.9, 0.02, 2.1, 0.6, 1.6)
    dk = m.part("duct", "Duct", "A duct that must cross the wall.", move=(0, 0.6, 0), role="penetration")
    dk.duct("galvanized", [(-3.5, 2.55, -1.25), (3.0, 2.55, -1.25)], 0.6, 0.4)
    m.part("fire-damper", "Fire damper", "A shutter in the duct at the wall. Heat melts a link and it drops shut, so fire cannot pass along the duct.", move=(-1.0, 0.6, 0),
           role="protected opening").box("dark", -1.15, -0.7, 2.25, 2.85, -1.65, -0.85)
    pp = m.part("pipe", "Pipe", "A pipe that must cross the wall.", concept="aeco-00813", move=(0, 0, 0), role="penetration")
    pp.pipe("steel", [(-3.5, 1.0, -0.2), (3.0, 1.0, -0.2)], 0.07)
    fs = m.part("firestopping", "Firestopping", "A tested seal that fills the gap round the pipe where it passes through the wall.", concept="aeco-00798", move=(-0.8, 0, 0), role="protected opening")
    fs.solid("yellow", K.cut(K.solid(lambda s: s.cyl(None, (-1.1, 1.0, -0.2), (-0.75, 1.0, -0.2), 0.16, n=16)), K.solid(lambda s: s.cyl(None, (-2, 1.0, -0.2), (0, 1.0, -0.2), 0.072, n=16))))
    rest = m.part("rest-of-floor", "Rest of the floor", "The neighbouring compartment and the floor above, drawn as a ghost.", move=(0, 0, 0), role="context")
    rest.box(GHOST, -4.0, -1.0, -0.2, 0.0, -2.5, 2.5)
    rest.poly(GHOST, [(-4, 0, -2.5), (-1, 0, -2.5), (-1, 3, -2.5), (-4, 3, -2.5)])
    rest.poly(GHOST, [(-4, 0, 2.5), (-4, 0, -2.5), (-4, 3, -2.5), (-4, 3, 2.5)])
    rest.poly(GHOST, [(-4, 3, 2.5), (4, 3, 2.5), (4, 3, -2.5), (-4, 3, -2.5)])


@schematic("aeco-00533", "Three HVAC zones on one floor, as a schematic.",
           "A floor divided into three zones. Each zone has its own thermostat and its own variable air volume box and diffusers, so it can be kept at its own temperature. One supply duct feeds all three.",
           "three HVAC zones on one floor of a ghosted building")
def s_hvac_zone(m):
    zones = (("zone-south", "Zone by the windows", "The rooms along the glass. The sun heats them, so they often need cooling while the rest does not.", -4.0, 4.0, 0.6, 2.5, "paint", 0.0, 1.5),
             ("zone-interior", "Interior zone", "The middle of the floor, away from the outside walls. People and equipment heat it all year.", -4.0, 1.0, -2.5, 0.6, "gypsum", -1.5, -1.0),
             ("zone-meeting", "Meeting room zone", "A room that is empty for hours and then full. It needs its own control so that it is neither stuffy nor wasteful.", 1.0, 4.0, -2.5, 0.6, "concrete", 2.5, -1.0))
    main = m.part("supply-main", "Supply duct", "One duct from the air handling unit. It brings the same cool air to every zone.", move=(0, 1.2, 0), role="supply air")
    main.duct("galvanized", [(-4.5, 2.6, -0.2), (3.2, 2.6, -0.2)], 0.5, 0.4)
    for pid, label, note, x0, x1, z0, z1, mat, cx, cz in zones:
        z = m.part(pid, label, note + " One thermostat, one box, a few diffusers.", concept="aeco-00533", move=(0, 0, 0), role="zone")
        z.box(mat, x0 + 0.04, x1 - 0.04, 0.0, 0.06, z0 + 0.04, z1 - 0.04)
        z.box("paint", cx - 0.35, cx + 0.35, 2.35, 2.8, cz - 0.4, cz + 0.4)
        z.duct("galvanized", [(cx, 2.6, -0.2), (cx, 2.6, cz - 0.4 if cz > 0 else cz + 0.4)], 0.3, 0.25)
        for dx in (-1.2, 1.2):
            z.duct("galvanized", [(cx, 2.55, cz), (cx + dx, 2.55, cz)], 0.22, 0.2)
            bx(z, "aluminium", cx + dx, 2.3, cz, 0.5, 0.1, 0.5)
            bx(z, "aluminium", cx + dx, 2.4, cz, 0.25, 0.08, 0.25)
        z.box("dark", cx - 0.1, cx + 0.1, 1.4, 1.65, (-2.5 if cz < 0 else z1 - 0.1), (-2.4 if cz < 0 else z1))
    pt = m.part("partitions", "Partitions", "The walls between the rooms, drawn as a ghost. A zone can be one room or several.", concept="aeco-00602", move=(0, 0, 0), role="context")
    pt.box(GHOST, -4.0, 4.0, 0, 2.9, 0.57, 0.63)
    pt.box(GHOST, 0.97, 1.03, 0, 2.9, -2.5, 0.57)
    shell(m, storeys=1)
