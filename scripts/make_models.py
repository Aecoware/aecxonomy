#!/usr/bin/env python3
"""Make the 3D models of the physical concepts, and their line drawings.

Every model is built here from primitives (boxes, extruded profiles, swept bars and cylinders), so no outside model is
used and all of it is Aecoware's own work under CC BY 4.0. For each entry in MODELS the script writes
src/models/<code>.glb (glTF binary, what <model-viewer> shows), src/models/<code>.svg (an isometric line drawing of the
same shape, shown until someone opens the viewer) and the entry in src/models.ttl. Run it after changing a model:

    python3 scripts/make_models.py            # write the files
    python3 scripts/make_models.py --check    # say which committed files differ from what the script makes

Sizes are in metres. Y is up, like glTF. The drawings use the same projection as the explorer's mocks.
"""
import json
import math
import pathlib
import struct
import sys
from fractions import Fraction

# Nothing here may depend on the platform or the Python version: the committed files must be what any machine makes.
# So coordinates are rounded to the micrometre, and nothing sums floats with sum(), which Python 3.12 made more exact
# than the loop below and so orders tied faces differently from Python 3.9.

ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT = ROOT / "src" / "models"
TTL = ROOT / "src" / "models.ttl"
LIVE = "https://aecoware.github.io/aecxonomy/"

# name: (label, base colour, metallic, roughness, alpha)
MATERIALS = {
    "steel": ("Steel, painted", (0.42, 0.44, 0.47), 0.6, 0.55, 1.0),
    "galvanized": ("Steel, galvanized", (0.62, 0.64, 0.66), 0.7, 0.4, 1.0),
    "aluminium": ("Aluminium", (0.76, 0.77, 0.79), 0.8, 0.35, 1.0),
    "paint": ("Sheet metal, painted light grey", (0.82, 0.83, 0.84), 0.3, 0.5, 1.0),
    "concrete": ("Concrete", (0.72, 0.71, 0.68), 0.0, 0.9, 1.0),
    "wood": ("Wood", (0.72, 0.55, 0.35), 0.0, 0.8, 1.0),
    "glass": ("Glass", (0.65, 0.82, 0.9), 0.0, 0.1, 0.35),
    "gypsum": ("Gypsum board", (0.86, 0.86, 0.84), 0.0, 0.9, 1.0),
    "asphalt": ("Asphalt", (0.22, 0.22, 0.22), 0.0, 0.95, 1.0),
    "gravel": ("Gravel", (0.52, 0.49, 0.44), 0.0, 1.0, 1.0),
    "yellow": ("Paint, yellow", (0.95, 0.72, 0.1), 0.1, 0.5, 1.0),
    "dark": ("Rubber or plastic, black", (0.1, 0.1, 0.1), 0.0, 0.8, 1.0),
    "brick": ("Brick", (0.6, 0.3, 0.22), 0.0, 0.9, 1.0),
}


# ---- Vectors ----
def sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def add(a, b):
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def mul(a, s):
    return (a[0] * s, a[1] * s, a[2] * s)


def dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def norm(a):
    length = math.sqrt(dot(a, a))
    return mul(a, 1 / length) if length else (0.0, 0.0, 0.0)


def newell(pts):
    """The normal of a planar polygon, by Newell's method, which works for concave ones too."""
    nx = ny = nz = 0.0
    for i, (x0, y0, z0) in enumerate(pts):
        x1, y1, z1 = pts[(i + 1) % len(pts)]
        nx += (y0 - y1) * (z0 + z1)
        ny += (z0 - z1) * (x0 + x1)
        nz += (x0 - x1) * (y0 + y1)
    return norm((nx, ny, nz))


def ccw(profile):
    """The profile with counter-clockwise winding, whichever way it was written."""
    area = 0.0
    for (u0, v0), (u1, v1) in zip(profile, profile[1:] + profile[:1]):
        area += u0 * v1 - u1 * v0
    return list(profile) if area > 0 else list(reversed(profile))


def triangulate(pts):
    """Triangles covering a planar polygon, as index triples wound like the polygon, by ear clipping."""
    n = len(pts)
    if n == 3:
        return [(0, 1, 2)]
    normal = newell(pts)
    drop = max(range(3), key=lambda i: abs(normal[i]))
    keep = [i for i in range(3) if i != drop]
    p2 = [(p[keep[0]], p[keep[1]]) for p in pts]
    area = 0.0
    for i in range(n):
        area += p2[i][0] * p2[(i + 1) % n][1] - p2[(i + 1) % n][0] * p2[i][1]
    idx = list(range(n)) if area > 0 else list(range(n))[::-1]

    def turn(a, b, c):
        return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])

    def inside(p, a, b, c):
        return turn(a, b, p) >= -1e-12 and turn(b, c, p) >= -1e-12 and turn(c, a, p) >= -1e-12

    tris = []
    while len(idx) > 3:
        for k in range(len(idx)):
            i0, i1, i2 = idx[k - 1], idx[k], idx[(k + 1) % len(idx)]
            a, b, c = p2[i0], p2[i1], p2[i2]
            if turn(a, b, c) <= 1e-12:
                continue
            if any(inside(p2[m], a, b, c) for m in idx if m not in (i0, i1, i2) and p2[m] not in (a, b, c)):
                continue
            tris.append((i0, i1, i2))
            del idx[k]
            break
        else:
            break
    for k in range(1, len(idx) - 1):
        tris.append((idx[0], idx[k], idx[k + 1]))
    out = []
    for t in tris:
        a, b, c = (pts[i] for i in t)
        out.append(t if dot(cross(sub(b, a), sub(c, a)), normal) >= 0 else (t[0], t[2], t[1]))
    return out


# ---- Shapes ----
class Shape:
    """A solid made of planar polygons, each wound counter-clockwise seen from outside, with a material name."""

    def __init__(self):
        self.faces = []

    def poly(self, mat, pts):
        # Coordinates are kept to the micrometre. Sines and cosines differ in their last digits from one libm to the
        # next, and the files must come out the same on every platform, so no such noise may reach them.
        self.faces.append((mat, [tuple(round(float(c), 6) + 0.0 for c in p) for p in pts]))

    def box(self, mat, x0, x1, y0, y1, z0, z1):
        self.extrude(mat, [(y0, z0), (y1, z0), (y1, z1), (y0, z1)], "x", x0, x1)

    def extrude(self, mat, profile, axis, a0, a1):
        """A profile pushed along an axis. The profile is (u, v) across the axis: x: (y, z), y: (z, x), z: (x, y)."""
        to3 = {"x": lambda u, v, a: (a, u, v), "y": lambda u, v, a: (v, a, u), "z": lambda u, v, a: (u, v, a)}[axis]
        self._prism(mat, ccw(profile), lambda u, v: to3(u, v, a0), lambda u, v: to3(u, v, a1))

    def sweep(self, mat, profile, p0, p1, up=(0, 1, 0), scale_end=1.0):
        """A profile pushed from p0 to p1. Its v axis points as near `up` as the direction allows."""
        d = norm(sub(p1, p0))
        if abs(dot(d, up)) > 0.99:
            up = (1, 0, 0) if abs(d[0]) < 0.9 else (0, 0, 1)
        v = norm(sub(up, mul(d, dot(up, d))))
        u = cross(v, d)
        at = lambda p, s: (lambda uu, vv: add(p, add(mul(u, uu * s), mul(v, vv * s))))
        self._prism(mat, ccw(profile), at(p0, 1.0), at(p1, scale_end))

    def _prism(self, mat, profile, start, end):
        a = [start(u, v) for u, v in profile]
        b = [end(u, v) for u, v in profile]
        self.poly(mat, list(reversed(a)))
        if len(set(b)) > 2:
            self.poly(mat, b)
        for i in range(len(profile)):
            j = (i + 1) % len(profile)
            quad = [a[i], a[j], b[j], b[i]]
            if len(set(quad)) >= 3:
                self.poly(mat, quad)

    def cyl(self, mat, p0, p1, r, r1=None, n=12, up=(0, 1, 0)):
        prof = [(r * math.cos(2 * math.pi * i / n), r * math.sin(2 * math.pi * i / n)) for i in range(n)]
        self.sweep(mat, prof, p0, p1, up, scale_end=(r1 / r) if r1 is not None else 1.0)

    def bar(self, mat, p0, p1, w, h, up=(0, 1, 0)):
        """A rectangular member from p0 to p1: w across, h along `up`."""
        self.sweep(mat, [(-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2)], p0, p1, up)

    def i_member(self, mat, p0, p1, d, bf, tf, tw, up=(0, 1, 0)):
        self.sweep(mat, i_profile(d, bf, tf, tw), p0, p1, up)

    def hex_prism(self, mat, centre, r, h, axis="y"):
        prof = [(r * math.cos(math.pi / 3 * i), r * math.sin(math.pi / 3 * i)) for i in range(6)]
        c = {"x": 0, "y": 1, "z": 2}[axis]
        prof = [(u + (centre[2] if axis == "y" else centre[(c + 1) % 3]), v + (centre[0] if axis == "y" else centre[(c + 2) % 3])) for u, v in prof]
        self.extrude(mat, prof, axis, centre[c], centre[c] + h)


def i_profile(d, bf, tf, tw):
    """An I section, u across the flange and v along the depth, centred."""
    hb, hd, ht, k = bf / 2, d / 2, tw / 2, d / 2 - tf
    return [(-hb, -hd), (hb, -hd), (hb, -k), (ht, -k), (ht, k), (hb, k), (hb, hd), (-hb, hd), (-hb, k), (-ht, k), (-ht, -k), (-hb, -k)]


def c_profile(d, bf, t):
    hd = d / 2
    return [(0, -hd), (bf, -hd), (bf, -hd + t), (t, -hd + t), (t, hd - t), (bf, hd - t), (bf, hd), (0, hd)]


def l_profile(a, t):
    return [(0, 0), (a, 0), (a, t), (t, t), (t, a), (0, a)]


def rail_profile():
    """A flat-bottom rail, 172 mm high, u across and v up, the foot at v = 0."""
    return [(-0.075, 0), (0.075, 0), (0.075, 0.02), (0.0085, 0.035), (0.0085, 0.12), (0.036, 0.125), (0.036, 0.172),
            (-0.036, 0.172), (-0.036, 0.125), (-0.0085, 0.12), (-0.0085, 0.035), (-0.075, 0.02)]


def swap(profile):
    """The same profile with u and v exchanged, for an extrusion along x that was drawn as (horizontal, up)."""
    return [(v, u) for u, v in profile]


def steps(n, rise, run, x0=0.0, y0=0.0, direction=1, waist=0.2, top=0.3):
    """The side profile of a concrete stair flight of n risers, in (x, y), going up towards +x or -x."""
    pts = [(x0, y0)]
    for i in range(n):
        pts += [(x0 + direction * run * i, y0 + rise * (i + 1)), (x0 + direction * run * (i + 1), y0 + rise * (i + 1))]
    xt = x0 + direction * (run * n + top)
    pts += [(xt, y0 + rise * n), (xt, y0 + rise * n - waist), (x0 + direction * (waist / 0.55), y0)]
    return pts


# ---- The models ----
def m_beam(s):
    s.i_member("steel", (-1.5, 0, 0), (1.5, 0, 0), 0.40, 0.18, 0.011, 0.0075)


def m_column(s):
    s.box("concrete", -0.3, 0.3, 0, 0.04, -0.3, 0.3)
    s.box("steel", -0.23, 0.23, 0.04, 0.07, -0.23, 0.23)
    s.i_member("steel", (0, 0.07, 0), (0, 3.2, 0), 0.31, 0.31, 0.02, 0.013)
    for x in (-0.17, 0.17):
        for z in (-0.17, 0.17):
            s.cyl("steel", (x, 0.07, z), (x, 0.14, z), 0.012, n=8)
            s.hex_prism("steel", (x, 0.07, z), 0.022, 0.02)


def m_spread_footing(s):
    s.box("concrete", -0.9, 0.9, 0, 0.45, -0.9, 0.9)
    s.box("concrete", -0.25, 0.25, 0.45, 1.05, -0.25, 0.25)
    for x in (-0.14, 0.14):
        for z in (-0.14, 0.14):
            s.cyl("steel", (x, 1.05, z), (x, 1.25, z), 0.012, n=8)


def m_strip_footing(s):
    s.box("concrete", -1.5, 1.5, 0, 0.3, -0.35, 0.35)
    s.box("concrete", -1.5, 1.5, 0.3, 1.1, -0.1, 0.1)


def m_pile(s):
    s.cyl("concrete", (0, -5.5, 0), (0, 0.5, 0), 0.225, n=16)
    s.cyl("steel", (0, -5.5, 0), (0, -5.85, 0), 0.225, r1=0.03, n=16)


def m_pile_cap(s):
    for x in (-0.55, 0.55):
        for z in (-0.55, 0.55):
            s.cyl("concrete", (x, -1.6, z), (x, 0, z), 0.2, n=16)
    s.box("concrete", -0.9, 0.9, 0, 0.8, -0.9, 0.9)
    s.box("concrete", -0.25, 0.25, 0.8, 1.4, -0.25, 0.25)


def m_slab_on_grade(s):
    s.box("gravel", -1.5, 1.7, 0, 0.15, -1.5, 1.5)
    s.box("dark", -1.5, 1.4, 0.15, 0.156, -1.5, 1.5)
    s.box("concrete", -1.5, 1.1, 0.156, 0.306, -1.5, 1.5)


def m_floor_slab(s):
    for z in (-0.9, 0.9):
        s.i_member("steel", (-1.7, 0.3, z), (1.7, 0.3, z), 0.4, 0.18, 0.011, 0.0075)
    s.box("concrete", -1.6, 1.6, 0.5, 0.7, -1.6, 1.6)


def m_joist(s):
    s.bar("galvanized", (-2, 0.4, 0), (2, 0.4, 0), 0.1, 0.05)
    s.bar("galvanized", (-1.75, 0.0, 0), (1.75, 0.0, 0), 0.1, 0.05)
    for i in range(8):
        xt, xb = -2 + 0.5 * i, -1.75 + 0.5 * i
        s.cyl("galvanized", (xt, 0.375, 0), (xb, 0.025, 0), 0.012, n=8)
        s.cyl("galvanized", (xb, 0.025, 0), (xt + 0.5, 0.375, 0), 0.012, n=8)
    for x in (-2.1, 2.1):
        s.bar("galvanized", (x - 0.15, 0.3, 0), (x + 0.15, 0.3, 0), 0.1, 0.15)


def m_truss(s):
    w, h = 0.04, 0.14
    s.bar("wood", (-3, 0.07, 0), (3, 0.07, 0), w, h)
    s.bar("wood", (-3, 0.14, 0), (0, 1.64, 0), w, h)
    s.bar("wood", (0, 1.64, 0), (3, 0.14, 0), w, h)
    s.bar("wood", (0, 0.14, 0.05), (0, 1.5, 0.05), w, h, up=(0, 0, 1))
    for sx in (-1, 1):
        s.bar("wood", (sx * 1.5, 0.14, 0.05), (sx * 1.5, 0.85, 0.05), w, h, up=(0, 0, 1))
        s.bar("wood", (sx * 1.5, 0.14, -0.05), (0, 1.5, -0.05), w, h, up=(0, 0, 1))


def m_shear_wall(s):
    s.box("concrete", -2.3, 2.3, 0, 0.4, -0.5, 0.5)
    s.box("concrete", -2, 2, 0.4, 3.4, -0.125, 0.125)
    s.box("concrete", -2.2, 2.2, 3.4, 3.6, -1.2, 0.125)


def m_brace(s):
    for x in (-2, 2):
        s.box("steel", x - 0.22, x + 0.22, 0, 0.03, -0.22, 0.22)
        s.i_member("steel", (x, 0.03, 0), (x, 3.1, 0), 0.3, 0.3, 0.02, 0.012)
    s.i_member("steel", (-2.15, 3.3, 0), (2.15, 3.3, 0), 0.4, 0.2, 0.015, 0.01)
    s.bar("steel", (-1.85, 0.2, 0), (1.85, 3.05, 0), 0.15, 0.15)
    s.bar("steel", (1.85, 0.2, 0), (-1.85, 3.05, 0), 0.15, 0.15)


def m_stair_flight(s):
    s.extrude("concrete", steps(10, 0.17, 0.28), "z", -0.6, 0.6)


def m_stair_landing(s):
    s.extrude("concrete", steps(5, 0.17, 0.28, top=0.0), "z", 0, 1.2)
    s.box("concrete", 1.4, 2.9, 0.65, 0.85, 0, 2.5)
    s.extrude("concrete", steps(5, 0.17, 0.28, x0=1.4, y0=0.85, direction=-1, top=0.0), "z", 1.3, 2.5)


def m_railing(s):
    s.box("concrete", -1.7, 1.7, -0.15, 0, -0.3, 0.1)
    for x in (-1.5, -0.5, 0.5, 1.5):
        s.cyl("steel", (x, 0, 0), (x, 1.07, 0), 0.02, n=8)
    s.cyl("steel", (-1.6, 1.07, 0), (1.6, 1.07, 0), 0.025, n=8)
    s.cyl("steel", (-1.5, 0.1, 0), (1.5, 0.1, 0), 0.012, n=8)
    x = -1.4
    while x < 1.45:
        if abs(x + 0.5) > 0.05 and abs(x - 0.5) > 0.05:
            s.cyl("steel", (x, 0.1, 0), (x, 1.05, 0), 0.006, n=6)
        x += 0.1


def m_ramp(s):
    s.extrude("concrete", [(0, 0), (6, 0), (6, 0.5), (0, 0.02)], "z", -0.55, 0.55)
    s.box("concrete", 6, 7.5, 0, 0.5, -0.65, 0.65)
    for z0, z1 in ((-0.65, -0.55), (0.55, 0.65)):
        s.extrude("concrete", [(0, 0), (6, 0), (6, 0.6), (0, 0.12)], "z", z0, z1)


def m_load_bearing_wall(s):
    for course in range(9):
        y0 = course * 0.2
        xs = [-1.2 + 0.4 * i for i in range(6)] if course % 2 == 0 else [-1.2, -1.0] + [-1.0 + 0.4 * i + 0.4 for i in range(4)] + [1.0]
        if course % 2 == 0:
            for x in xs:
                s.box("concrete", x + 0.005, x + 0.395, y0, y0 + 0.19, -0.1, 0.1)
        else:
            s.box("concrete", -1.195, -1.005, y0, y0 + 0.19, -0.1, 0.1)
            for i in range(5):
                x = -1.0 + 0.4 * i
                s.box("concrete", x + 0.005, x + 0.395, y0, y0 + 0.19, -0.1, 0.1)
            s.box("concrete", 1.005, 1.195, y0, y0 + 0.19, -0.1, 0.1)


def m_retaining_wall(s):
    s.extrude("concrete", [(-0.8, 0), (1.6, 0), (1.6, 0.45), (0.05, 0.45), (0.0, 3.0), (-0.25, 3.0), (-0.25, 0.45), (-0.8, 0.45)], "z", -1.5, 1.5)
    s.box("gravel", 0.05, 1.6, 0.45, 2.9, 0, 1.5)


def m_curb(s):
    s.extrude("concrete", swap([(-0.6, 0), (0.15, 0), (0.15, 0.32), (0.02, 0.32), (0, 0.17), (-0.6, 0.14)]), "x", -1.5, 1.5)
    s.box("concrete", -1.5, 1.5, 0.2, 0.32, 0.15, 1.65)
    s.box("gravel", -1.5, 1.5, 0, 0.08, -2.0, -0.6)
    s.box("asphalt", -1.5, 1.5, 0.08, 0.14, -2.0, -0.6)


def m_fence(s):
    for x in (-1.25, 1.25):
        s.box("wood", x - 0.05, x + 0.05, 0, 1.35, -0.05, 0.05)
    for y in (0.3, 1.0):
        s.box("wood", -1.2, 1.2, y, y + 0.1, 0.05, 0.09)
    x = -1.15
    while x < 1.15:
        s.box("wood", x - 0.045, x + 0.045, 0.05, 1.3, 0.09, 0.11)
        x += 0.14


def m_gate(s):
    for x in (-0.62, 0.62):
        s.box("galvanized", x - 0.06, x + 0.06, 0, 1.6, -0.06, 0.06)
    for x in (-0.52, 0.52):
        s.box("galvanized", x - 0.02, x + 0.02, 0.1, 1.35, -0.02, 0.02)
    for y in (0.15, 1.3):
        s.box("galvanized", -0.5, 0.5, y - 0.02, y + 0.02, -0.02, 0.02)
    s.bar("galvanized", (-0.5, 0.17, 0), (0.5, 1.28, 0), 0.03, 0.03)
    x = -0.42
    while x < 0.45:
        s.box("galvanized", x - 0.01, x + 0.01, 0.1, 1.4, 0.025, 0.04)
        x += 0.1
    for y in (0.3, 1.15):
        s.box("steel", -0.58, -0.5, y, y + 0.08, -0.03, 0.03)
    s.box("steel", 0.5, 0.6, 0.7, 0.78, -0.03, 0.03)


def m_window(s):
    f = 0.05
    s.box("paint", -0.6, 0.6, 1.45, 1.5, 0, 0.1)
    for x0, x1 in ((-0.6, -0.6 + f), (0.6 - f, 0.6), (-0.025, 0.025)):
        s.box("paint", x0, x1, 0, 1.45, 0, 0.1)
    s.box("paint", -0.65, 0.65, -0.04, 0.0, -0.06, 0.1)
    for x0, x1 in ((-0.55, -0.025), (0.025, 0.55)):
        s.box("glass", x0, x1, f, 1.45, 0.045, 0.055)


def m_door(s):
    s.box("steel", -0.525, -0.475, 0, 2.15, 0, 0.1)
    s.box("steel", 0.475, 0.525, 0, 2.15, 0, 0.1)
    s.box("steel", -0.525, 0.525, 2.1, 2.15, 0, 0.1)
    s.box("aluminium", -0.5, 0.5, 0, 0.02, -0.02, 0.12)
    s.box("paint", -0.46, 0.46, 0.02, 2.08, 0.03, 0.075)
    s.box("glass", -0.16, 0.16, 1.3, 1.9, 0.05, 0.055)
    for z in (0.0, 0.105):
        s.cyl("steel", (0.36, 1.0, z), (0.36, 1.0, z - 0.06 if z == 0 else z + 0.06), 0.012, n=8, up=(1, 0, 0))
        s.cyl("steel", (0.36, 1.0, z - 0.06 if z == 0 else z + 0.06), (0.24, 1.0, z - 0.06 if z == 0 else z + 0.06), 0.01, n=8)


def m_curtain_wall(s):
    for x in (-1.5, 0, 1.5):
        s.box("aluminium", x - 0.03, x + 0.03, 0, 5.2, -0.15, 0.03)
    for y in (0, 1.8, 2.6, 4.4, 5.2):
        s.box("aluminium", -1.5, 1.5, y - 0.03, y + 0.03, -0.15, 0.03)
    for x0, x1 in ((-1.47, -0.03), (0.03, 1.47)):
        for y0, y1, mat in ((0.03, 1.77, "glass"), (1.83, 2.57, "dark"), (2.63, 4.37, "glass"), (4.43, 5.17, "dark")):
            s.box(mat, x0, x1, y0, y1, 0.0, 0.025)


def m_skylight(s):
    s.box("concrete", -1.3, 1.3, -0.15, 0, -1.3, 1.3)
    for x0, x1, z0, z1 in ((-0.75, 0.75, -0.75, -0.65), (-0.75, 0.75, 0.65, 0.75), (-0.75, -0.65, -0.65, 0.65), (0.65, 0.75, -0.65, 0.65)):
        s.box("galvanized", x0, x1, 0, 0.35, z0, z1)
    ridge, eave = 0.75, 0.35
    s.poly("glass", [(-0.75, eave, 0.75), (0.75, eave, 0.75), (0.75, ridge, 0), (-0.75, ridge, 0)])
    s.poly("glass", [(0.75, eave, -0.75), (-0.75, eave, -0.75), (-0.75, ridge, 0), (0.75, ridge, 0)])
    s.bar("aluminium", (-0.78, ridge, 0), (0.78, ridge, 0), 0.06, 0.06)
    for x in (-0.75, 0.75):
        s.bar("aluminium", (x, eave, 0.75), (x, ridge, 0), 0.05, 0.05, up=(1, 0, 0))
        s.bar("aluminium", (x, eave, -0.75), (x, ridge, 0), 0.05, 0.05, up=(1, 0, 0))
        s.poly("glass", [(x, eave, -0.75), (x, eave, 0.75), (x, ridge, 0)] if x > 0 else [(x, eave, 0.75), (x, eave, -0.75), (x, ridge, 0)])


def m_partition(s):
    s.box("galvanized", -1.5, 1.5, 0, 0.04, -0.046, 0.046)
    s.box("galvanized", -1.5, 1.5, 2.66, 2.7, -0.046, 0.046)
    for i in range(6):
        x = -1.5 + 0.6 * i + (0.02 if i == 0 else 0)
        s.box("galvanized", x - 0.02, x + 0.02, 0.04, 2.66, -0.045, 0.045)
    s.box("galvanized", 1.46, 1.5, 0.04, 2.66, -0.045, 0.045)
    s.box("gypsum", -1.5, 1.5, 0, 2.7, -0.0585, -0.046)
    s.box("gypsum", -1.5, 0.3, 0, 2.7, 0.046, 0.0585)


def m_bridge_girder(s):
    s.i_member("steel", (-6, 0, 0), (6, 0, 0), 1.5, 0.5, 0.04, 0.016)
    for x in [-6 + 2 * i for i in range(7)]:
        for z0, z1 in ((-0.24, -0.008), (0.008, 0.24)):
            s.box("steel", x - 0.008, x + 0.008, -0.71, 0.71, z0, z1)


def m_bridge_pier(s):
    s.box("concrete", -2.5, 2.5, 0, 1.2, -1.5, 1.5)
    s.cyl("concrete", (0, 1.2, 0), (0, 7.2, 0), 0.9, n=20)
    s.extrude("concrete", [(-1.1, 7.0), (1.1, 7.0), (3.5, 8.0), (3.5, 9.0), (-3.5, 9.0), (-3.5, 8.0)], "z", -1.2, 1.2)
    for x in (-2.6, -0.9, 0.9, 2.6):
        s.box("steel", x - 0.25, x + 0.25, 9.0, 9.12, -0.3, 0.3)


def m_abutment(s):
    s.box("concrete", -1.2, 3.2, 0, 0.7, -3.2, 3.2)
    s.box("concrete", 0, 1.1, 0.7, 5.0, -3, 3)
    s.box("concrete", 0, 0.3, 5.0, 6.3, -3, 3)
    for z in (-2.9, 2.9):
        s.box("concrete", 0.3, 3.0, 0.7, 6.3, z - 0.15, z + 0.15)
    for z in (-2.0, -0.7, 0.7, 2.0):
        s.box("steel", 0.45, 0.95, 5.0, 5.12, z - 0.25, z + 0.25)


def m_culvert(s):
    for x0 in (0.0, 2.5):
        x1 = x0 + 2.4
        s.box("concrete", x0, x1, -0.25, 0, -1.45, 1.45)
        s.box("concrete", x0, x1, 1.8, 2.05, -1.45, 1.45)
        s.box("concrete", x0, x1, 0, 1.8, -1.45, -1.2)
        s.box("concrete", x0, x1, 0, 1.8, 1.2, 1.45)
    s.box("concrete", -0.3, 0, -0.25, 2.8, -2.5, 2.5)
    s.box("concrete", -1.2, -0.3, -0.25, 2.5, -2.5, -2.2)
    s.box("concrete", -1.2, -0.3, -0.25, 2.5, 2.2, 2.5)


def m_rail(s):
    s.extrude("steel", swap(rail_profile()), "x", -1, 1)


def m_railroad_tie(s):
    s.box("gravel", -1.5, 1.5, 0, 0.3, -1.4, 1.4)
    for x in (-0.9, -0.3, 0.3, 0.9):
        s.box("concrete", x - 0.125, x + 0.125, 0.25, 0.45, -1.3, 1.3)
    for z in (-0.75, 0.75):
        s.extrude("steel", swap([(u + z, v + 0.45) for u, v in rail_profile()]), "x", -1.5, 1.5)


def m_traffic_barrier(s):
    s.extrude("concrete", swap([(-0.3, 0), (0.3, 0), (0.3, 0.075), (0.2, 0.33), (0.1, 0.81), (-0.1, 0.81), (-0.2, 0.33), (-0.3, 0.075)]), "x", -1.5, 1.5)


def m_steel_shapes(s):
    s.i_member("steel", (-0.5, 0.125, -1.2), (0.5, 0.125, -1.2), 0.25, 0.2, 0.014, 0.009)
    s.sweep("steel", [(u, v + 0.1) for u, v in c_profile(0.2, 0.075, 0.01)], (-0.5, 0, -0.6), (0.5, 0, -0.6))
    s.sweep("steel", [(u - 0.075, v) for u, v in l_profile(0.15, 0.015)], (-0.5, 0, 0), (0.5, 0, 0))
    for y0, y1, z0, z1 in ((0, 0.012, 0.5, 0.7), (0.188, 0.2, 0.5, 0.7), (0.012, 0.188, 0.5, 0.512), (0.012, 0.188, 0.688, 0.7)):
        s.box("steel", -0.5, 0.5, y0, y1, z0, z1)
    s.cyl("steel", (-0.5, 0.1, 1.2), (0.5, 0.1, 1.2), 0.1, n=16)


def m_masonry_units(s):
    s.box("concrete", 0, 0.39, 0, 0.19, 0, 0.032)
    s.box("concrete", 0, 0.39, 0, 0.19, 0.158, 0.19)
    for x0, x1 in ((0, 0.032), (0.179, 0.211), (0.358, 0.39)):
        s.box("concrete", x0, x1, 0, 0.19, 0.032, 0.158)
    s.box("brick", 0.47, 0.66, 0, 0.057, 0.05, 0.14)
    s.box("brick", 0.47, 0.66, 0.067, 0.124, 0.05, 0.14)


def m_lumber(s):
    for layer in range(3):
        y0 = layer * 0.06
        for z in (-0.3, -0.1, 0.1, 0.3):
            s.box("wood", -1.2, 1.2, y0, y0 + 0.038, z - 0.07, z + 0.07)
        if layer < 2:
            for x in (-0.9, 0, 0.9):
                s.box("wood", x - 0.01, x + 0.01, y0 + 0.038, y0 + 0.06, -0.4, 0.4)


def m_pipe(s):
    r, rf = 0.05, 0.065
    s.cyl("steel", (-1.2, 0, 0), (0, 0, 0), r)
    s.cyl("steel", (0, 0, 0), (0, 1.5, 0), r)
    s.cyl("steel", (0, 0.8, 0), (0.8, 0.8, 0), r)
    s.cyl("steel", (-1.2, 0, 0), (-1.17, 0, 0), 0.1)
    for p0, p1 in (((-0.14, 0, 0), (0.0, 0, 0)), ((0, -0.07, 0), (0, 0.14, 0)), ((0, 0.66, 0), (0, 0.94, 0)), ((0.07, 0.8, 0), (0.2, 0.8, 0))):
        s.cyl("steel", p0, p1, rf)
    s.box("steel", -0.07, 0.07, -0.07, 0.07, -0.07, 0.07)


def m_ahu(s):
    s.box("galvanized", -1.5, 1.5, 0, 0.1, -0.7, 0.7)
    for x0, x1 in ((-1.5, -0.52), (-0.48, 0.58), (0.62, 1.5)):
        s.box("paint", x0, x1, 0.1, 1.9, -0.7, 0.7)
        s.box("paint", x0 + 0.15, x1 - 0.15, 0.3, 1.7, 0.7, 0.72)
        s.bar("steel", (x1 - 0.25, 0.9, 0.73), (x1 - 0.25, 1.1, 0.73), 0.03, 0.03, up=(0, 0, 1))
    s.box("galvanized", -1.9, -1.5, 0.5, 1.5, -0.5, 0.5)
    s.box("galvanized", 0.75, 1.4, 1.9, 2.3, -0.35, 0.35)


def m_tower_crane(s):
    s.box("concrete", -2.5, 2.5, 0, 0.6, -2.5, 2.5)
    legs = [(-0.8, -0.8), (0.8, -0.8), (0.8, 0.8), (-0.8, 0.8)]
    for x, z in legs:
        s.bar("yellow", (x, 0.6, z), (x, 12, z), 0.12, 0.12)
    for lvl in range(6):
        y0, y1 = 0.6 + 1.9 * lvl, 0.6 + 1.9 * (lvl + 1)
        for (x0, z0), (x1, z1) in zip(legs, legs[1:] + legs[:1]):
            s.cyl("yellow", (x0, y1, z0), (x1, y1, z1), 0.04, n=6)
            a, b = ((x0, y0, z0), (x1, y1, z1)) if lvl % 2 == 0 else ((x1, y0, z1), (x0, y1, z0))
            s.cyl("yellow", a, b, 0.04, n=6)
    s.box("yellow", -1.0, 1.0, 12, 12.8, -1.0, 1.0)
    s.box("paint", 1.0, 2.2, 12.8, 14.6, -0.7, 0.7)
    s.box("glass", 2.2, 2.22, 13.4, 14.5, -0.6, 0.6)
    for z in (-0.6, 0.6):
        s.bar("yellow", (0, 13.0, z), (20, 13.0, z), 0.1, 0.1)
        s.bar("yellow", (-7, 13.0, z), (0, 13.0, z), 0.1, 0.1)
    s.bar("yellow", (0, 14.2, 0), (20, 14.2, 0), 0.1, 0.1)
    s.bar("yellow", (-7, 14.2, 0), (0, 14.2, 0), 0.1, 0.1)
    for i in range(-3, 10):
        x = 2.0 * i
        for z in (-0.6, 0.6):
            s.cyl("yellow", (x, 13.0, z), (x + 1.0, 14.2, 0), 0.03, n=6)
            s.cyl("yellow", (x + 1.0, 14.2, 0), (x + 2.0, 13.0, z), 0.03, n=6)
        s.cyl("yellow", (x, 13.0, -0.6), (x, 13.0, 0.6), 0.03, n=6)
    s.box("concrete", -6.8, -4.2, 12.1, 13.0, -0.8, 0.8)
    for x, z in legs:
        s.cyl("yellow", (x * 0.75, 12.8, z * 0.75), (0, 17.5, 0), 0.05, n=6)
    s.cyl("dark", (0, 17.5, 0), (12, 14.3, 0), 0.025, n=6)
    s.cyl("dark", (0, 17.5, 0), (-6.8, 14.3, 0), 0.025, n=6)
    s.box("yellow", 11.6, 12.4, 12.6, 13.0, -0.7, 0.7)
    s.cyl("dark", (12, 12.6, 0), (12, 8.6, 0), 0.02, n=6)
    s.box("steel", 11.8, 12.2, 8.0, 8.6, -0.2, 0.2)


def m_scaffolding(s):
    r = 0.024
    xs, zs, ys = (-2.5, 0, 2.5), (0, 1.2), (0, 2, 4)
    for x in xs:
        for z in zs:
            s.box("steel", x - 0.08, x + 0.08, 0, 0.02, z - 0.08, z + 0.08)
            s.cyl("galvanized", (x, 0.02, z), (x, 5.0, z), r, n=8)
    for y in ys[1:] + (4.5, 5.0):
        for z in zs if y <= 4 else (0,):
            s.cyl("galvanized", (-2.5, y, z), (2.5, y, z), r, n=8)
        if y <= 4:
            for x in xs:
                s.cyl("galvanized", (x, y, 0), (x, y, 1.2), r, n=8)
    for i, x0 in enumerate(xs[:-1]):
        y0, y1 = (0.3, 2) if i == 0 else (2, 4)
        s.cyl("galvanized", (x0, y0, -0.05), (x0 + 2.5, y1, -0.05), r, n=8)
    for x0 in xs[:-1]:
        for i in range(5):
            z = 0.12 + 0.24 * i
            s.box("wood", x0 + 0.02, x0 + 2.48, 4.02, 4.06, z - 0.11, z + 0.11)
    s.box("wood", -2.5, 2.5, 4.06, 4.21, -0.02, 0.0)


def m_ladder(s):
    foot, top = (0.0, 0.0), (-1.0, 3.8)
    for z, (x0, y0, x1, y1) in ((-0.21, (0, 0, -1.0, 3.8)), (0.21, (0, 0, -1.0, 3.8))):
        s.bar("aluminium", (x0, y0, z), (x1, y1, z), 0.03, 0.08, up=(1, 0, 0))
        s.box("dark", x0 - 0.04, x0 + 0.06, -0.02, 0.06, z - 0.03, z + 0.03)
    for i in range(1, 13):
        t = i / 13
        s.cyl("aluminium", (-1.0 * t, 3.8 * t, -0.2), (-1.0 * t, 3.8 * t, 0.2), 0.016, n=8, up=(1, 0, 0))
    for z in (-0.17, 0.17):
        s.bar("aluminium", (-0.4, 1.52, z), (-1.4, 5.32, z), 0.03, 0.08, up=(1, 0, 0))
    for i in range(1, 13):
        t = i / 13
        s.cyl("aluminium", (-0.4 - 1.0 * t, 1.52 + 3.8 * t, -0.155), (-0.4 - 1.0 * t, 1.52 + 3.8 * t, 0.155), 0.016, n=8, up=(1, 0, 0))


def m_structural_bolt(s):
    s.box("steel", -0.08, 0.08, -0.02, 0.0, -0.06, 0.06)
    s.box("steel", -0.08, 0.08, 0.0, 0.02, -0.06, 0.06)
    s.cyl("steel", (0, 0.02, 0), (0, 0.024, 0), 0.025, n=16)
    s.hex_prism("steel", (0, 0.024, 0), 0.024, 0.016)
    s.cyl("steel", (0, -0.02, 0), (0, 0.02, 0), 0.011, n=12)
    s.cyl("steel", (0, -0.02, 0), (0, -0.024, 0), 0.025, n=16)
    s.hex_prism("steel", (0, -0.044, 0), 0.024, 0.02)
    s.cyl("steel", (0, -0.044, 0), (0, -0.06, 0), 0.011, n=12)


def m_anchor_rod(s):
    s.box("concrete", -0.25, 0.25, -0.6, 0, -0.25, -0.016)
    s.cyl("steel", (0, -0.5, 0), (0, 0.16, 0), 0.015, n=10)
    s.hex_prism("steel", (0, -0.52, 0), 0.03, 0.02)
    s.box("steel", -0.05, 0.05, -0.525, -0.52, -0.05, 0.05)
    s.box("concrete", -0.17, 0.17, 0, 0.04, -0.17, -0.016)
    s.box("steel", -0.17, 0.17, 0.04, 0.07, -0.17, 0.17)
    s.cyl("steel", (0, 0.07, 0), (0, 0.074, 0), 0.03, n=12)
    s.hex_prism("steel", (0, 0.074, 0), 0.03, 0.02)


def m_headed_stud(s):
    s.box("steel", -0.3, 0.3, 0, 0.02, -0.15, 0.15)
    for x in (-0.18, -0.06, 0.06, 0.18):
        for z in (-0.06, 0.06):
            s.cyl("steel", (x, 0.02, z), (x, 0.11, z), 0.0095, n=10)
            s.cyl("steel", (x, 0.11, z), (x, 0.12, z), 0.016, n=10)


def m_formwork(s):
    for zf, back in ((-0.125, -1), (0.125, 1)):
        s.box("wood", -1.2, 1.2, 0, 2.7, zf, zf + back * 0.02)
        for x in [-1.1 + 0.4 * i for i in range(6)]:
            s.box("wood", x - 0.025, x + 0.025, 0, 2.7, zf + back * 0.02, zf + back * 0.12)
        for y in (0.4, 1.3, 2.2):
            s.box("steel", -1.25, 1.25, y - 0.05, y + 0.05, zf + back * 0.12, zf + back * 0.2)
            for x in (-0.9, 0, 0.9):
                s.cyl("steel", (x, y, -0.4), (x, y, 0.4), 0.008, n=8, up=(1, 0, 0))
                s.box("steel", x - 0.06, x + 0.06, y - 0.06, y + 0.06, zf + back * 0.2, zf + back * 0.21)
    s.box("concrete", -1.2, 1.2, 0, 2.4, -0.125, 0.125)
    s.box("concrete", -1.4, 1.4, -0.3, 0, -0.5, 0.5)


def m_rooftop_unit(s):
    s.box("concrete", -1.6, 1.6, -0.15, 0, -1.2, 1.2)
    s.box("galvanized", -1.1, 1.1, 0, 0.35, -0.75, 0.75)
    s.box("paint", -1.15, 1.15, 0.35, 1.35, -0.8, 0.8)
    for i in range(7):
        y = 0.5 + 0.11 * i
        s.box("dark", 0.3, 1.1, y, y + 0.03, 0.8, 0.82)
        s.box("dark", 1.15, 1.17, y, y + 0.03, -0.75, 0.75)
    for x in (0.45, 0.95):
        s.cyl("paint", (x, 1.35, 0.3), (x, 1.5, 0.3), 0.24, n=16)
        s.cyl("dark", (x, 1.5, 0.3), (x, 1.52, 0.3), 0.22, n=16)
    s.box("paint", -1.0, -0.2, 0.5, 1.2, -0.82, -0.8)
    s.bar("steel", (-0.6, 0.75, -0.84), (-0.6, 0.95, -0.84), 0.03, 0.03, up=(0, 0, 1))
    s.box("galvanized", -1.6, -1.15, 0.5, 1.1, -0.3, 0.3)


def m_cooling_tower(s):
    s.box("galvanized", -1.5, 1.5, 0, 0.6, -1.2, 1.2)
    s.box("paint", -1.45, 1.45, 0.6, 3.0, -1.15, 1.15)
    for i in range(8):
        y = 0.75 + 0.27 * i
        s.bar("dark", (-1.3, y, 1.16), (1.3, y, 1.16), 0.02, 0.2, up=(0, 0.5, 1))
    s.cyl("paint", (0, 3.0, 0), (0, 3.7, 0), 0.9, r1=1.0, n=20)
    s.cyl("dark", (0, 3.6, 0), (0, 3.62, 0), 0.9, n=20)
    s.cyl("steel", (0, 3.0, 0), (0, 3.9, 0), 0.06, n=8)
    s.cyl("galvanized", (-1.5, 0.3, 0.6), (-1.9, 0.3, 0.6), 0.12, n=12)
    s.cyl("galvanized", (1.5, 2.6, 0), (1.9, 2.6, 0), 0.12, n=12)


MODELS = [
    # code, builder, created, caption, description, what the drawing shows
    ("aeco-01008", m_beam, "2026-12-16", "A generic steel wide-flange beam, 3 m long.",
     "A steel I-beam with two flanges and a web, like a W16x36, made from three boxes. Turn it to see the section.", "a steel I-beam"),
    ("aeco-01009", m_column, "2026-12-17", "A steel wide-flange column, 3.2 m tall, on its base plate.",
     "A W12 column welded to a base plate, with four anchor rods and nuts, standing on a grout pad over the footing.", "a steel column on a base plate"),
    ("aeco-01001", m_spread_footing, "2026-12-17", "A concrete spread footing, 1.8 m square, with its pedestal.",
     "A square pad 450 mm thick and a pedestal above it, with four anchor rods ready for a column base plate.", "a concrete spread footing with a pedestal"),
    ("aeco-01002", m_strip_footing, "2026-12-17", "A concrete strip footing, 3 m of it, under a stem wall.",
     "A continuous footing 700 mm wide with the foundation wall it carries. Only a 3 m length is shown.", "a strip footing under a stem wall"),
    ("aeco-01005", m_pile, "2026-12-17", "A concrete pile, 6 m long, with a steel driving shoe.",
     "A round pile 450 mm across. The upper half metre is what shows above the cut-off level; the shoe at the tip helps it through hard ground.", "a round concrete pile"),
    ("aeco-01007", m_pile_cap, "2026-12-17", "A pile cap on four piles, with a column stub.",
     "A concrete block 1.8 m square and 800 mm thick that ties four piles together and carries one column.", "a pile cap on four piles"),
    ("aeco-00587", m_slab_on_grade, "2026-12-17", "A slab on grade, cut away to show its layers.",
     "Concrete 150 mm thick on a vapor retarder over a bed of compacted gravel. Each layer is set back so all three show.", "a slab on grade with its layers stepped back"),
    ("aeco-01012", m_floor_slab, "2026-12-17", "A concrete floor slab on two steel beams.",
     "A 200 mm slab, 3.2 m square, carried by two wide-flange beams. Turn it over to see the beams.", "a floor slab on two steel beams"),
    ("aeco-01013", m_joist, "2026-12-17", "An open-web steel joist, 4 m long.",
     "Two chords and a zigzag of round web bars, with seats at the ends that rest on the supporting beams or walls.", "an open-web steel joist"),
    ("aeco-01014", m_truss, "2026-12-17", "A timber roof truss, 6 m span.",
     "A Howe truss: a bottom chord, two sloping top chords, a king post, two verticals and two diagonals, all 2x6 lumber.", "a timber roof truss"),
    ("aeco-01017", m_shear_wall, "2026-12-17", "A concrete shear wall, 4 m long and one storey high.",
     "A 250 mm wall on its footing, with a stub of the floor slab it braces at the top.", "a concrete shear wall"),
    ("aeco-01018", m_brace, "2026-12-17", "A braced steel frame with an X of hollow sections.",
     "Two columns and a beam with two diagonal square hollow-section braces that carry wind and earthquake loads to the ground.", "a steel frame with X-bracing"),
    ("aeco-01019", m_stair_flight, "2026-12-17", "A concrete stair flight of ten risers.",
     "Ten risers of 170 mm and treads of 280 mm on a sloping waist slab, 1.2 m wide, with a short top landing.", "a concrete stair flight"),
    ("aeco-01020", m_stair_landing, "2026-12-17", "A landing between two stair flights.",
     "A half-turn stair: five risers up to a landing slab, then five more back the other way.", "a stair landing between two flights"),
    ("aeco-01021", m_railing, "2026-12-17", "A steel railing on a slab edge, 3 m of it.",
     "Posts, a round top rail at 1,070 mm, a bottom rail and vertical balusters at 100 mm centres.", "a steel railing with balusters"),
    ("aeco-01000", m_ramp, "2026-12-17", "A concrete ramp, 6 m long at 1:12, with curbs.",
     "The ramp rises 500 mm over 6 m to a level landing. Curbs on both sides keep wheels on it.", "a concrete ramp with curbs"),
    ("aeco-01010", m_load_bearing_wall, "2026-12-17", "A load-bearing concrete block wall in running bond.",
     "Nine courses of 400 by 200 mm blocks, each course offset by half a block, 2.4 m long and 1.8 m high.", "a concrete block wall in running bond"),
    ("aeco-00656", m_retaining_wall, "2026-12-17", "A cantilever retaining wall, 3 m high.",
     "An inverted-T wall: the stem, the heel under the backfill and the toe in front. Half the backfill is drawn so the heel shows.", "a cantilever retaining wall with backfill on half its length"),
    ("aeco-01026", m_curb, "2026-12-17", "A curb and gutter between a road and a sidewalk.",
     "The curb face is 150 mm. The gutter pan slopes to it from the asphalt pavement; the sidewalk slab sits behind.", "a curb and gutter with sidewalk and pavement"),
    ("aeco-01028", m_fence, "2026-12-17", "A wooden picket fence, one 2.5 m bay.",
     "Two posts, two rails and pickets 90 mm wide at 140 mm centres, 1.3 m high.", "a wooden picket fence"),
    ("aeco-01029", m_gate, "2026-12-17", "A steel gate, 1 m wide, hung between two posts.",
     "A framed gate with a diagonal brace and vertical bars, two hinges on the left post and a latch on the right.", "a steel gate between two posts"),
    ("aeco-00597", m_window, "2026-12-17", "A window assembly, 1.2 by 1.5 m, with two panes.",
     "The frame, a centre mullion, two panes of glass and a sill that projects below.", "a window with two panes"),
    ("aeco-00598", m_door, "2026-12-17", "An exterior door assembly with a lite.",
     "A steel frame, a threshold and a 900 by 2,100 mm leaf with a glazed lite and lever handles on both sides.", "an exterior door with a lite"),
    ("aeco-00596", m_curtain_wall, "2026-12-17", "Two bays of curtain wall over two storeys.",
     "Aluminium mullions and transoms with vision glass at each storey and opaque spandrel panels at the floor lines.", "two bays of curtain wall"),
    ("aeco-00600", m_skylight, "2026-12-17", "A gabled skylight on a roof curb.",
     "A 1.5 m square curb on the roof slab, with two sloping panes of glass meeting at an aluminium ridge.", "a gabled skylight on a curb"),
    ("aeco-00602", m_partition, "2026-12-17", "A steel-stud partition, boarded on one side and cut away on the other.",
     "Steel studs at 600 mm centres between a floor track and a ceiling track. The near side is left open on the right so the studs show.", "a steel-stud partition, partly boarded"),
    ("aeco-01030", m_bridge_girder, "2026-12-17", "A steel plate girder, 12 m long and 1.5 m deep.",
     "A built-up I-section with transverse stiffeners every 2 m and bearing stiffeners at the ends.", "a steel plate girder with stiffeners"),
    ("aeco-01033", m_bridge_pier, "2026-12-17", "A bridge pier: footing, round column and hammerhead cap.",
     "A 1.8 m round column on a spread footing, with a cap that spreads to carry four bearings.", "a bridge pier with a hammerhead cap"),
    ("aeco-01032", m_abutment, "2026-12-17", "A bridge abutment with its wingwalls.",
     "A stem wall on a footing, a back wall above the bridge seat, four bearings on the seat and two wingwalls holding the approach fill.", "a bridge abutment with wingwalls"),
    ("aeco-00664", m_culvert, "2026-12-17", "A box culvert, two sections, with a headwall.",
     "Precast sections with a 2.4 by 1.8 m opening, and a headwall with short wingwalls at the inlet.", "a box culvert with a headwall"),
    ("aeco-01034", m_rail, "2026-12-17", "A flat-bottom rail, 2 m of it.",
     "The head the wheels run on, the web and the foot that is clipped to the ties. The profile is 172 mm high.", "a flat-bottom rail"),
    ("aeco-01035", m_railroad_tie, "2026-12-17", "Concrete railroad ties under two rails, on ballast.",
     "Four ties at 600 mm centres bedded in crushed-stone ballast, carrying two rails 1.5 m apart.", "railroad ties under two rails"),
    ("aeco-00665", m_traffic_barrier, "2026-12-17", "A concrete traffic barrier, 3 m of it.",
     "The New Jersey profile: 810 mm high, with a lower slope that lifts a wheel and a steeper upper face.", "a concrete traffic barrier"),
    ("aeco-00787", m_steel_shapes, "2026-12-17", "Five structural steel shapes, 1 m lengths.",
     "From the back: a wide-flange, a channel, an angle, a square hollow section and a round hollow section.", "five structural steel shapes side by side"),
    ("aeco-00788", m_masonry_units, "2026-12-17", "A concrete block and two bricks.",
     "A 390 by 190 by 190 mm hollow block with two cores, and two modular clay bricks beside it.", "a concrete block and two bricks"),
    ("aeco-00786", m_lumber, "2026-12-17", "A stack of 2x6 lumber, 2.4 m long.",
     "Three layers of four boards with stickers between the layers so air can move through the stack.", "a stickered stack of lumber"),
    ("aeco-00813", m_pipe, "2026-12-17", "Steel pipe with a flange, an elbow and a tee.",
     "A 100 mm pipe run that turns up through an elbow and splits at a tee. The fittings are the thicker collars.", "a pipe run with an elbow and a tee"),
    ("aeco-00817", m_ahu, "2026-12-17", "An air handling unit in three sections.",
     "Filter, coil and fan sections on a base rail, each with an access door, an intake on the left and a supply outlet on top.", "an air handling unit with three sections"),
    ("aeco-00818", m_rooftop_unit, "2026-12-17", "A packaged rooftop unit on its curb.",
     "A cabinet on a roof curb with two condenser fans on top, a condenser coil behind louvres and a supply duct at the end.", "a rooftop unit on a curb"),
    ("aeco-00822", m_cooling_tower, "2026-12-17", "A cooling tower with its fan stack.",
     "A basin, a casing with air-intake louvres and a fan stack on top that draws air up through the fill.", "a cooling tower with a fan stack"),
    ("aeco-00843", m_tower_crane, "2026-12-17", "A tower crane, 12 m of mast and a 20 m jib.",
     "A lattice mast on its base, a slewing unit and cab, the jib with its trolley and hook, the counter-jib with counterweights and the pendants that hold both.", "a tower crane"),
    ("aeco-00851", m_scaffolding, "2026-12-17", "Two bays of tube scaffolding, two lifts high.",
     "Standards, ledgers and transoms of steel tube on base plates, a diagonal brace on each bay, boards on the top lift and a guardrail above it.", "two bays of tube scaffolding"),
    ("aeco-00854", m_ladder, "2026-12-17", "An extension ladder, leaning.",
     "Two aluminium sections with rungs at 300 mm centres; the upper one slides out to reach 5.3 m.", "an extension ladder"),
    ("aeco-01069", m_structural_bolt, "2026-12-17", "A structural bolt through two plates.",
     "An M22 hex bolt with a washer under the head and a nut below, clamping two 20 mm plates.", "a structural bolt through two plates"),
    ("aeco-01070", m_anchor_rod, "2026-12-17", "An anchor rod cast into concrete, cut in half.",
     "A rod with a nut and plate at the bottom, embedded 500 mm, through a grout pad and a base plate to a nut on top. The concrete is cut away to show it.", "an anchor rod in a cut-away block of concrete"),
    ("aeco-01072", m_headed_stud, "2026-12-17", "Headed studs welded to a steel flange.",
     "Eight 19 mm studs with heads, in two rows, that tie a concrete slab to the beam below it.", "headed studs on a steel flange"),
    ("aeco-00855", m_formwork, "2026-12-17", "Wall formwork, with the wall poured inside it.",
     "Two faces of plywood on vertical studs and steel walers, held apart by ties, with the fresh concrete wall between them.", "wall formwork with the wall inside"),
]


# ---- Output ----
def glb(shape, name, copyright):
    prims = {}
    for mat, pts in shape.faces:
        normal = tuple(round(c, 6) + 0.0 for c in newell(pts))
        if normal == (0.0, 0.0, 0.0):
            continue
        P, N, I = prims.setdefault(mat, ([], [], []))
        base = len(P)
        P.extend(pts)
        N.extend([normal] * len(pts))
        for t in triangulate(pts):
            I.extend(base + i for i in t)
    buf = bytearray()
    views, accessors, materials, primitives = [], [], [], []

    def view(data, target):
        while len(buf) % 4:
            buf.append(0)
        views.append({"buffer": 0, "byteOffset": len(buf), "byteLength": len(data), "target": target})
        buf.extend(data)
        return len(views) - 1

    for k, (mat, (P, N, I)) in enumerate(prims.items()):
        label, rgb, metal, rough, alpha = MATERIALS[mat]
        m = {"name": label, "pbrMetallicRoughness": {"baseColorFactor": [*rgb, alpha], "metallicFactor": metal, "roughnessFactor": rough}}
        if alpha < 1:
            m["alphaMode"] = "BLEND"
            m["doubleSided"] = True
        materials.append(m)
        v = view(struct.pack(f"<{3 * len(P)}f", *(c for p in P for c in p)), 34962)
        accessors.append({"bufferView": v, "componentType": 5126, "count": len(P), "type": "VEC3",
                          "min": [round(min(p[i] for p in P), 6) for i in range(3)], "max": [round(max(p[i] for p in P), 6) for i in range(3)]})
        v = view(struct.pack(f"<{3 * len(N)}f", *(c for n in N for c in n)), 34962)
        accessors.append({"bufferView": v, "componentType": 5126, "count": len(N), "type": "VEC3"})
        wide = len(P) > 65535
        v = view(struct.pack(f"<{len(I)}{'I' if wide else 'H'}", *I), 34963)
        accessors.append({"bufferView": v, "componentType": 5125 if wide else 5123, "count": len(I), "type": "SCALAR"})
        primitives.append({"attributes": {"POSITION": 3 * k, "NORMAL": 3 * k + 1}, "indices": 3 * k + 2, "material": k})
    doc = {"asset": {"version": "2.0", "generator": "aecxonomy make_models.py", "copyright": copyright},
           "scene": 0, "scenes": [{"nodes": [0]}], "nodes": [{"mesh": 0, "name": name}], "meshes": [{"name": name, "primitives": primitives}],
           "materials": materials, "buffers": [{"byteLength": len(buf)}], "bufferViews": views, "accessors": accessors}
    js = json.dumps(doc, separators=(",", ":")).encode()
    js += b" " * (-len(js) % 4)
    while len(buf) % 4:
        buf.append(0)
    out = struct.pack("<III", 0x46546C67, 2, 12 + 8 + len(js) + 8 + len(buf))
    out += struct.pack("<II", len(js), 0x4E4F534A) + js + struct.pack("<II", len(buf), 0x004E4942) + bytes(buf)
    return out


def svg(shape, label, w=600, h=400):
    """An isometric line drawing: paper faces with ink edges, visible faces only, far faces first. Glass is see-through."""
    ay, ax = math.radians(-38), math.radians(24)

    def proj(p):
        x, y, z = p
        x, z = x * math.cos(ay) + z * math.sin(ay), -x * math.sin(ay) + z * math.cos(ay)
        y, z = y * math.cos(ax) - z * math.sin(ax), y * math.sin(ax) + z * math.cos(ax)
        return round(x, 6), round(y, 6), round(z, 6)

    vis = []
    for mat, pts in shape.faces:
        n = newell(pts)
        if proj(n)[2] <= 0:
            continue
        pp = [proj(p) for p in pts]
        depth = Fraction(0)
        for p in pp:
            depth += Fraction(round(p[2] * 1e6))
        vis.append((depth / len(pp), len(vis), mat, pp))
    # Far faces first. The depth is an exact mean of micrometres and ties go by the order the faces were made, so the
    # drawing comes out the same on every platform and Python version.
    vis.sort(key=lambda f: (f[0], f[1]))
    xs = [p[0] for _, _, _, pts in vis for p in pts]
    ys = [p[1] for _, _, _, pts in vis for p in pts]
    pad = 20
    s = min((w - 2 * pad) / (max(xs) - min(xs)), (h - 2 * pad) / (max(ys) - min(ys)))
    ox = (w - (max(xs) - min(xs)) * s) / 2 - min(xs) * s
    oy = (h - (max(ys) - min(ys)) * s) / 2 + max(ys) * s
    polys = []
    for _, _, mat, pts in vis:
        attr = ' fill-opacity="0.55"' if MATERIALS[mat][4] < 1 else ""
        polys.append(f'<polygon points="{" ".join(f"{ox + x * s:.1f},{oy - y * s:.1f}" for x, y, _ in pts)}"{attr}/>')
    return (f'<svg viewBox="0 0 {w} {h}" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Line drawing of {label}">'
            f'<g fill="#ffffff" stroke="#121211" stroke-width="1.2" stroke-linejoin="round">{"".join(polys)}</g></svg>\n')


def ttl_text():
    head = TTL.read_text(encoding="utf-8").split("\n\n", 1)[0] if TTL.exists() else ""
    out = [head, ""]
    for code, _, created, caption, description, _ in sorted(MODELS):
        n = code.split("-")[1]
        out += [f"aeco:{code} schema:subjectOf aeco:model-{n} .", "",
                f"aeco:model-{n} a schema:3DModel ;",
                f"    schema:about aeco:{code} ;",
                f"    schema:contentUrl <{LIVE}models/{code}.glb> ;",
                '    schema:encodingFormat "model/gltf-binary" ;',
                f"    schema:thumbnailUrl <{LIVE}models/{code}.svg> ;",
                f'    schema:caption "{caption}"@en ;',
                f'    schema:description "{description}"@en ;',
                '    dct:creator "Aecoware" ;',
                "    dct:license <https://creativecommons.org/licenses/by/4.0/> ;",
                '    dct:source "Made for the taxonomy from primitives by scripts/make_models.py. No outside model was used." ;',
                f'    dct:created "{created}"^^xsd:date .', ""]
    return "\n".join(out)


def files():
    """Every file the script makes, by path, with its bytes."""
    out = {TTL: ttl_text().encode()}
    for code, build, _, caption, _, label in MODELS:
        shape = Shape()
        build(shape)
        out[OUT / f"{code}.glb"] = glb(shape, caption.rstrip("."), f"Aecoware, CC BY 4.0. {caption}")
        out[OUT / f"{code}.svg"] = svg(shape, label).encode()
    return out


def main(argv):
    made = files()
    if "--check" in argv:
        stale = [p for p, data in made.items() if not p.exists() or p.read_bytes() != data]
        extra = [p for p in OUT.glob("*") if p not in made and p.suffix in (".glb", ".svg")]
        for p in stale + extra:
            print(f"{p.relative_to(ROOT)}: {'not what make_models.py makes' if p in stale else 'not made by make_models.py'}")
        return 1 if stale or extra else 0
    OUT.mkdir(parents=True, exist_ok=True)
    for p, data in made.items():
        p.write_bytes(data)
    sizes = sum(len(d) for p, d in made.items() if p.suffix == ".glb")
    print(f"{len(MODELS)} models: {sizes // 1024} KB of GLB, {sum(len(d) for p, d in made.items() if p.suffix == '.svg') // 1024} KB of SVG, src/models.ttl")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
