"""Water closet, aeco-00810: a floor-mounted, close-coupled water closet with its trapway and water seal.

The bowl needs a waist, so it is a subdivision surface, and the trapway is a bent tube cut out of it. The part ids
match m_water_closet in scripts/make_models.py, which holds their labels and notes.
"""
import kit

# Rings are (height y, centre z, half width, half depth). The bowl stands on the floor at y = 0; the front is +z.
OUTER = [[0.0, 0.40, 0.105, 0.15], [0.18, 0.42, 0.13, 0.17], [0.30, 0.45, 0.172, 0.222], [0.40, 0.45, 0.18, 0.24]]
INNER = [[0.22, 0.47, 0.055, 0.07], [0.30, 0.455, 0.125, 0.175], [0.41, 0.45, 0.15, 0.21]]
DECK = (-0.17, 0.17, 0.33, 0.40, 0.02, 0.32)
TANK = (-0.19, 0.19, 0.40, 0.76, 0.02, 0.20)
LID = (-0.2, 0.2, 0.76, 0.79, 0.01, 0.21)
SEAT_Y, SEAT_Z, SEAT, SEAT_HOLE = (0.40, 0.425), 0.45, (0.185, 0.245), (0.125, 0.185)
TRAP = [[0, 0.25, 0.47], [0, 0.15, 0.455], [0, 0.11, 0.39], [0, 0.17, 0.32], [0, 0.25, 0.28], [0, 0.26, 0.225], [0, 0.17, 0.19], [0, 0.0, 0.19]]
TRAP_R, TRAP_BORE = 0.045, 0.036
WATER_LEVEL, WEIR_Z = 0.245, 0.25


def build():
    floor = kit.box("floor", -1, 1, -1, 0, -1, 1)
    cavity = lambda: kit.loft("cavity", INNER)
    bore = lambda: kit.pipe("bore", TRAP, TRAP_BORE)

    body = kit.loft("body", OUTER)
    kit.join(body, kit.box("deck", *DECK, r=0.02))
    kit.cut(body, cavity(), kit.pipe("trap-outside", TRAP, TRAP_R))

    trapway = kit.pipe("trapway", TRAP, TRAP_R)
    kit.cut(trapway, bore(), cavity(), floor)

    water = cavity()
    kit.join(water, bore())
    kit.keep_inside(water, kit.box("wet", -1, 1, -1, WATER_LEVEL, WEIR_Z, 1))

    seat = kit.loft("seat", [[SEAT_Y[0], SEAT_Z, *SEAT], [SEAT_Y[1], SEAT_Z, *SEAT]], n=24, level=1)
    kit.cut(seat, kit.loft("seat-hole", [[SEAT_Y[0] - 0.01, SEAT_Z, *SEAT_HOLE], [SEAT_Y[1] + 0.01, SEAT_Z, *SEAT_HOLE]], n=24, level=1))
    kit.bevel(seat, 0.006, 2)

    t = TANK
    tank = kit.box("tank", *t, r=0.03)
    kit.cut(tank, kit.box("tank-inside", t[0] + 0.015, t[1] - 0.015, t[2] + 0.015, t[3] + 0.05, t[4] + 0.015, t[5] - 0.015, r=0.02))

    button = kit.disc("button", (0, 0.79, 0.11), 0.022, 0.012)
    kit.bevel(button, 0.002, 2)

    return [("body", "ceramic", body), ("seat", "plastic", seat), ("tank", "ceramic", tank), ("tank-lid", "ceramic", kit.box("tank-lid", *LID, r=0.012)),
            ("button", "chrome", button), ("trapway", "ceramic", trapway), ("water", "water", water)]
