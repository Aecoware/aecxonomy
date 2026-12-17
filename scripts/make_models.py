#!/usr/bin/env python3
"""Make the 3D models of the physical concepts, their part descriptions and their line drawings.

Every model is Aecoware's own work under CC BY 4.0; no outside model is used. A model is built here from primitives
(boxes, extruded profiles, swept bars, cylinders, cut-outs and lofts): this is the kit. A few models with curved bodies
get their shapes from Blender instead, by a script in scripts/blender/, and this script still writes their files.

For each entry in MODELS the script writes src/models/<code>.glb (glTF binary), src/models/<code>.svg (a line drawing
of the same shape, shown until someone opens the viewer) and the entry in src/models.ttl. A model made of named parts
also gets src/models/<code>.parts.json, which says what each part is. docs/adr/0004-model-parts.md has the contract.

    python3 scripts/make_models.py              # write the files; Blender-made shapes are read back from their GLB
    python3 scripts/make_models.py --blender    # the same, and build the Blender-made models again in Blender
    python3 scripts/make_models.py --check      # say which committed files differ from what the script makes

Sizes are in metres. Y is up, like glTF. The drawings use the same projection as the explorer's mocks.
"""
import hashlib
import json
import math
import os
import pathlib
import re
import shutil
import struct
import subprocess
import sys
import tempfile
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
    "lumber": ("Lumber", (0.86, 0.74, 0.54), 0.0, 0.85, 1.0),
    "panel": ("Wood panel", (0.74, 0.66, 0.52), 0.0, 0.85, 1.0),
    "siding": ("Siding, painted", (0.8, 0.78, 0.74), 0.0, 0.8, 1.0),
    "membrane": ("Membrane", (0.55, 0.57, 0.6), 0.0, 0.7, 1.0),
    "film": ("Plastic film", (0.7, 0.78, 0.86), 0.0, 0.5, 1.0),
    "insulation": ("Insulation", (0.93, 0.86, 0.55), 0.0, 1.0, 1.0),
    "ceramic": ("Vitreous china", (0.95, 0.95, 0.93), 0.0, 0.25, 1.0),
    "plastic": ("Plastic, white", (0.85, 0.85, 0.83), 0.0, 0.5, 1.0),
    "chrome": ("Chrome", (0.6, 0.62, 0.65), 0.9, 0.2, 1.0),
    "water": ("Water", (0.35, 0.62, 0.85), 0.0, 0.1, 0.6),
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


# ---- Parts ----
# A model that explains how a thing is put together is made of named parts. The part id is the node name in the GLB;
# the label, the note, the concept and the parameters go to src/models/<code>.parts.json. See docs/adr/0004-model-parts.md.
PART_ID = re.compile(r"^[a-z][a-z0-9]*(-[a-z0-9]+)*$")


class Part(Shape):
    """One named piece of a model: planar faces from the primitives, and triangle meshes from cut-outs, lofts or Blender."""

    def __init__(self, pid, label, note, concept=None, move=None, **params):
        super().__init__()
        self.id, self.label, self.note, self.concept, self.params = pid, label, note, concept, params
        self.move = tuple(float(c) for c in move) if move is not None else None
        self.meshes = []

    def mesh(self, mat, verts, tris):
        """A triangle mesh, wound counter-clockwise seen from outside. Shaded smooth where faces meet at under 35 degrees."""
        V = [tuple(round(float(c), 6) + 0.0 for c in v) for v in verts]
        T = [tuple(int(i) for i in t) for t in tris]
        T = [t for t in T if cross(sub(V[t[1]], V[t[0]]), sub(V[t[2]], V[t[0]])) != (0.0, 0.0, 0.0)]
        if T:
            self.meshes.append((mat, V, T))

    def solid(self, mat, solid):
        """A solid from solid(), cut() and the like."""
        m = solid.to_mesh64()
        self.mesh(mat, m.vert_properties[:, :3].tolist(), m.tri_verts.tolist())

    def loft(self, mat, rings):
        self.mesh(mat, *loft_mesh(rings))

    def tube(self, mat, path, r, n=12):
        """A round bar along a bent path, as one smooth skin: a ring at every point of the path, square to it."""
        last = len(path) - 1
        u, rings = None, []
        for i, p in enumerate(path):
            d = norm(sub(path[min(i + 1, last)], path[max(i - 1, 0)]))
            if u is None:
                u = (0, 0, 1) if abs(d[2]) < 0.9 else (1, 0, 0)
            u = norm(sub(u, mul(d, dot(u, d))))
            v = cross(d, u)
            rings.append([add(p, add(mul(u, r * math.cos(2 * math.pi * k / n)), mul(v, r * math.sin(2 * math.pi * k / n)))) for k in range(n)])
        self.mesh(mat, *loft_mesh(rings))

    def run(self, mat, profile, path, up=(0, 1, 0)):
        """A profile pushed along a path of straight legs, mitred at every corner, so each leg keeps the full section.
        The profile is (u, v) across the first leg, v as near `up` as that leg allows. No leg may double back."""
        legs = [norm(sub(b, a)) for a, b in zip(path, path[1:])]
        d = legs[0]
        if abs(dot(d, up)) > 0.99:
            up = (1, 0, 0) if abs(d[0]) < 0.9 else (0, 0, 1)
        v = norm(sub(up, mul(d, dot(up, d))))
        u = cross(v, d)
        ring = [add(path[0], add(mul(u, a), mul(v, b))) for a, b in profile]
        rings = [ring]
        for i in range(1, len(path)):
            d = legs[i - 1]
            n = norm(add(d, legs[i])) if i < len(legs) else d
            ring = [add(p, mul(d, dot(n, sub(path[i], p)) / dot(n, d))) for p in ring]
            rings.append(ring)
        self.mesh(mat, *loft_mesh(rings))

    def pipe(self, mat, path, r, bend=None, n=12):
        """A round pipe along a path of straight legs, with an elbow of radius `bend` at every corner."""
        bend = 2 * r if bend is None else bend
        path = [p for i, p in enumerate(path) if i == 0 or tuple(p) != tuple(path[i - 1])]
        pts = [tuple(path[0])]
        for a, b, c in zip(path, path[1:], path[2:]):
            d0, d1 = norm(sub(b, a)), norm(sub(c, b))
            cos = max(-1.0, min(1.0, dot(d0, d1)))
            if cos > 0.999:
                pts.append(tuple(b))
                continue
            turn = math.acos(cos)
            reach = min(bend * math.tan(turn / 2), 0.45 * math.sqrt(dot(sub(b, a), sub(b, a))), 0.45 * math.sqrt(dot(sub(c, b), sub(c, b))))
            if reach < 1e-9:
                pts.append(tuple(b))
                continue
            rr = reach / math.tan(turn / 2)
            start = sub(b, mul(d0, reach))
            e = norm(sub(d1, mul(d0, cos)))
            centre = add(start, mul(e, rr))
            steps = max(2, math.ceil(turn / (math.pi / 6) - 1e-9))
            for k in range(steps + 1):
                t = turn * k / steps
                pts.append(add(centre, add(mul(e, -rr * math.cos(t)), mul(d0, rr * math.sin(t)))))
        pts.append(tuple(path[-1]))
        self.run(mat, [(r * math.cos(2 * math.pi * k / n), r * math.sin(2 * math.pi * k / n)) for k in range(n)], pts)

    def duct(self, mat, path, w, h, up=(0, 1, 0)):
        """A rectangular duct or tray along a path of straight legs: w across, h along `up` on the first leg."""
        self.run(mat, [(-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2)], path, up)

    def cyl(self, mat, p0, p1, r, r1=None, n=12, up=(0, 1, 0)):
        """A round bar as a mesh, so that its side shades as one smooth surface and the drawing shows only its outline."""
        d = norm(sub(p1, p0))
        if abs(dot(d, up)) > 0.99:
            up = (1, 0, 0) if abs(d[0]) < 0.9 else (0, 0, 1)
        v = norm(sub(up, mul(d, dot(up, d))))
        u = cross(v, d)
        ring = lambda p, rr: [add(p, add(mul(u, rr * math.cos(2 * math.pi * i / n)), mul(v, rr * math.sin(2 * math.pi * i / n)))) for i in range(n)]
        self.mesh(mat, *loft_mesh([ring(p0, r), ring(p1, r if r1 is None else r1)]))

    def empty(self):
        return not self.faces and not self.meshes


class Model(Shape):
    """What a builder fills. A builder that only draws on the model itself makes a model of one unnamed piece."""

    def __init__(self):
        super().__init__()
        self.parts = []
        self.cut = None          # the plane of the cut-in-half view: (nx, ny, nz, d) keeps the side where n.p + d > 0
        self.poster_pull = 0.0   # how far the parts are pulled apart in the line drawing, 0 to 1

    def part(self, pid, label, note, concept=None, move=None, **params):
        if not PART_ID.match(pid) or any(p.id == pid for p in self.parts):
            raise ValueError(f"part id {pid!r}: lower-case words joined by hyphens, each id once")
        self.parts.append(Part(pid, label, note, concept, move, **params))
        return self.parts[-1]


def blender(script):
    """Marks a builder whose shapes come from scripts/blender/<script>.py. The builder itself only names the parts."""
    def mark(build):
        build.blender = script
        return build
    return mark


def loft_mesh(rings):
    """A closed skin over rings of points, ring by ring, with flat caps. Every ring has the same number of points, in
    the same turning direction. Unlike a hull, the skin can curve inwards between rings."""
    n = len(rings[0])
    if len(rings) < 2 or n < 3 or any(len(r) != n for r in rings):
        raise ValueError("a loft needs two or more rings of the same number of points")
    V = [tuple(p) for r in rings for p in r]
    T = []
    for k in range(len(rings) - 1):
        a, b = k * n, (k + 1) * n
        for i in range(n):
            j = (i + 1) % n
            T += [(a + i, a + j, b + j), (a + i, b + j, b + i)]
    T += [(0, i + 1, i) for i in range(1, n - 1)]
    top = (len(rings) - 1) * n
    T += [(top, top + i, top + i + 1) for i in range(1, n - 1)]
    volume = 0.0
    for t in T:
        volume += dot(V[t[0]], cross(V[t[1]], V[t[2]]))
    return V, T if volume > 0 else [(t[0], t[2], t[1]) for t in T]


def ellipse(centre, a, b, n=24, axis="y"):
    """A ring for a loft: an ellipse around `axis` through `centre`, a and b along the other two axes in x, y, z order."""
    i, j = [k for k in range(3) if k != "xyz".index(axis)]
    out = []
    for k in range(n):
        p = list(centre)
        p[i] += a * math.cos(2 * math.pi * k / n)
        p[j] += b * math.sin(2 * math.pi * k / n)
        out.append(tuple(p))
    return out


# ---- Solids, for cut-outs ----
# manifold3d does the cuts. Only the builders that cut need it; the rest of the script runs without it.
def _manifold():
    try:
        import manifold3d
        import numpy
    except ImportError:
        sys.exit("This model has cut-outs, which need manifold3d: python3 -m pip install -r tests/requirements.txt")
    return manifold3d, numpy


def _to_solid(verts, tris, what):
    m3, np = _manifold()
    index, V = {}, []
    for v in verts:
        v = tuple(round(float(c), 6) + 0.0 for c in v)
        if v not in index:
            index[v] = len(V)
            V.append(v)
    T = [[index[tuple(round(float(c), 6) + 0.0 for c in verts[i])] for i in t] for t in tris]
    out = m3.Manifold(m3.Mesh64(np.array(V, dtype=np.float64), np.array([t for t in T if len(set(t)) == 3], dtype=np.uint64)))
    if out.status() != m3.Error.NoError or out.is_empty():
        raise ValueError(f"{what} is not a closed solid: {out.status()}")
    return out


def solid(draw):
    """A solid from the primitives: solid(lambda s: s.box(None, 0, 1, 0, 1, 0, 1)). Materials are ignored here."""
    s = Shape()
    draw(s)
    V, T = [], []
    for _, pts in s.faces:
        T += [tuple(len(V) + i for i in t) for t in triangulate(pts)]
        V += pts
    return _to_solid(V, T, "The shape")


def solid_box(x0, x1, y0, y1, z0, z1):
    return solid(lambda s: s.box(None, x0, x1, y0, y1, z0, z1))


def solid_loft(rings):
    return _to_solid(*loft_mesh(rings), "The loft")


def join(solids):
    m3, _ = _manifold()
    return m3.Manifold.batch_boolean(list(solids), m3.OpType.Add)


def cut(body, *cutters):
    """The body with every cutter taken out of it."""
    out = body
    for c in cutters:
        out = out - c
    return out


# ---- The models ----
def m_beam(m):
    d, bf, tf, tw = 0.40, 0.18, 0.011, 0.0075
    m.cut = (-1, 0, 0, 0.0)
    m.poster_pull = 0.0
    m.part("top-flange", "Top flange", "The upper plate. When a load bends the beam down, this flange is squeezed along its length.",
           move=(0, 0.22, 0), role="flange", side="top").box("steel", -1.5, 1.5, d / 2 - tf, d / 2, -bf / 2, bf / 2)
    m.part("web", "Web", "The thin upright plate between the flanges. It holds them apart and carries the shear.",
           move=(0, 0, 0), role="web", side="middle").box("steel", -1.5, 1.5, -d / 2 + tf, d / 2 - tf, -tw / 2, tw / 2)
    m.part("bottom-flange", "Bottom flange", "The lower plate. When a load bends the beam down, this flange is stretched along its length.",
           move=(0, -0.22, 0), role="flange", side="bottom").box("steel", -1.5, 1.5, -d / 2, -d / 2 + tf, -bf / 2, bf / 2)


def m_column(m):
    m.cut = (0, -1, 0, 1.6)
    m.part("shaft", "Shaft", "The wide-flange section that carries the load down. Its two flanges and its web keep it from buckling.",
           move=(0, 0.9, 0), role="member").i_member("steel", (0, 0.07, 0), (0, 3.2, 0), 0.31, 0.31, 0.02, 0.013)
    m.part("base-plate", "Base plate", "A thick steel plate welded to the foot of the shaft. It spreads the load over the concrete below.",
           move=(0, 0.45, 0), role="bearing").box("steel", -0.23, 0.23, 0.04, 0.07, -0.23, 0.23)
    rods = m.part("anchor-rods", "Anchor rods", "Four threaded rods cast into the footing, each with a nut on top. They hold the base plate down and in place.",
                  concept="aeco-01070", move=(0, 0.75, 0), role="fastener")
    for x in (-0.17, 0.17):
        for z in (-0.17, 0.17):
            rods.cyl("steel", (x, 0.0, z), (x, 0.14, z), 0.012, n=8)
            rods.hex_prism("steel", (x, 0.07, z), 0.022, 0.02)
    m.part("grout-pad", "Grout pad", "A bed of grout between the plate and the footing. It fills the gap left for levelling the column.",
           concept="aeco-01064", move=(0, 0, 0), role="bearing").box("concrete", -0.3, 0.3, 0, 0.04, -0.3, 0.3)


def m_spread_footing(m):
    m.cut = (0, 0, -1, 0.0)
    m.part("pad", "Footing pad", "A square pad of concrete, 450 mm thick. It spreads the load of the column over enough soil to carry it.",
           move=(0, -0.4, 0), role="bearing").box("concrete", -0.9, 0.9, 0, 0.45, -0.9, 0.9)
    m.part("pedestal", "Pedestal", "A short concrete pier on the pad. It brings the support up to the level where the column starts.",
           move=(0, 0, 0), role="bearing").box("concrete", -0.25, 0.25, 0.45, 1.05, -0.25, 0.25)
    rods = m.part("anchor-rods", "Anchor rods", "Four threaded rods cast into the pedestal. They wait for the base plate of the column.",
                  concept="aeco-01070", move=(0, 0.4, 0), role="fastener")
    for x in (-0.14, 0.14):
        for z in (-0.14, 0.14):
            rods.cyl("steel", (x, 0.75, z), (x, 1.25, z), 0.012, n=8)


def m_strip_footing(m):
    m.cut = (-1, 0, 0, 0.0)
    m.part("footing", "Footing", "A long strip of concrete, wider than the wall. It spreads the load of the wall over the soil.",
           move=(0, -0.4, 0), role="bearing").box("concrete", -1.5, 1.5, 0, 0.3, -0.35, 0.35)
    m.part("stem-wall", "Stem wall", "The foundation wall that stands on the footing and carries the building wall above the ground.",
           move=(0, 0.2, 0), role="wall").box("concrete", -1.5, 1.5, 0.3, 1.1, -0.1, 0.1)


def m_pile(m):
    m.part("shaft", "Shaft", "A long round member of concrete. It carries load down through weak soil, by friction along its sides and by bearing at its tip.",
           move=(0, 0.6, 0), role="member").cyl("concrete", (0, -5.5, 0), (0, 0.5, 0), 0.225, n=16)
    m.part("shoe", "Driving shoe", "A steel point on the tip. It protects the concrete while the pile is driven through hard ground.",
           move=(0, -0.6, 0), role="tip").cyl("steel", (0, -5.5, 0), (0, -5.85, 0), 0.225, r1=0.03, n=16)


def m_pile_cap(m):
    m.cut = (0, 0, -1, 0.55)
    piles = m.part("piles", "Piles", "Four piles under the cap. Each takes a share of the column load down to firm ground.",
                   concept="aeco-01005", move=(0, -0.8, 0), role="support")
    for x in (-0.55, 0.55):
        for z in (-0.55, 0.55):
            piles.cyl("concrete", (x, -1.6, z), (x, 0, z), 0.2, n=16)
    m.part("cap", "Cap", "A thick block of concrete cast over the pile heads. It ties the piles together and shares the load among them.",
           move=(0, 0, 0), role="transfer").box("concrete", -0.9, 0.9, 0, 0.8, -0.9, 0.9)
    m.part("column-stub", "Column", "The foot of the column that the cap carries.",
           concept="aeco-01009", move=(0, 0.6, 0), role="load").box("concrete", -0.25, 0.25, 0.8, 1.4, -0.25, 0.25)


def m_slab_on_grade(m):
    m.part("base", "Gravel base", "A bed of compacted gravel on the ground. It gives the slab an even support and lets water drain.",
           concept="aeco-00785", move=(0, -0.3, 0), role="layer", order="bottom").box("gravel", -1.5, 1.7, 0, 0.15, -1.5, 1.5)
    m.part("vapor-retarder", "Vapor retarder", "A plastic sheet on the gravel. It keeps ground moisture out of the slab and the floor finish.",
           concept="aeco-00796", move=(0, 0, 0), role="layer", order="middle").box("dark", -1.5, 1.4, 0.15, 0.156, -1.5, 1.5)
    m.part("slab", "Concrete slab", "The floor itself, 150 mm of concrete cast on the sheet. It carries the loads of the room to the ground.",
           move=(0, 0.3, 0), role="layer", order="top").box("concrete", -1.5, 1.1, 0.156, 0.306, -1.5, 1.5)


def m_floor_slab(m):
    m.cut = (-1, 0, 0, 0.0)
    m.part("slab", "Slab", "A flat plate of concrete, 200 mm thick. It is the floor, and it spans between the beams.",
           move=(0, 0.5, 0), role="floor plate").box("concrete", -1.6, 1.6, 0.5, 0.7, -1.6, 1.6)
    beams = m.part("beams", "Beams", "Two steel beams under the slab. They carry it to the columns or the walls.",
                   concept="aeco-01008", move=(0, -0.3, 0), role="support")
    for z in (-0.9, 0.9):
        beams.i_member("steel", (-1.7, 0.3, z), (1.7, 0.3, z), 0.4, 0.18, 0.011, 0.0075)


def m_joist(m):
    m.part("top-chord", "Top chord", "The upper member. The deck sits on it, and it is squeezed when the joist carries load.",
           move=(0, 0.3, 0), role="chord", side="top").bar("galvanized", (-2, 0.4, 0), (2, 0.4, 0), 0.1, 0.05)
    m.part("bottom-chord", "Bottom chord", "The lower member. It is stretched when the joist carries load.",
           move=(0, -0.3, 0), role="chord", side="bottom").bar("galvanized", (-1.75, 0.0, 0), (1.75, 0.0, 0), 0.1, 0.05)
    web = m.part("web", "Web bars", "A zigzag of round bars between the chords. It holds them apart and carries the shear, with far less steel than a solid web.",
                 move=(0, 0, 0), role="web", side="middle")
    for i in range(8):
        xt, xb = -2 + 0.5 * i, -1.75 + 0.5 * i
        web.cyl("galvanized", (xt, 0.375, 0), (xb, 0.025, 0), 0.012, n=8)
        web.cyl("galvanized", (xb, 0.025, 0), (xt + 0.5, 0.375, 0), 0.012, n=8)
    seats = m.part("seats", "Bearing seats", "Short shoes at both ends. The joist rests on them on a beam or a wall.", role="bearing", side="ends")
    for x in (-2.1, 2.1):
        seats.bar("galvanized", (x - 0.15, 0.3, 0), (x + 0.15, 0.3, 0), 0.1, 0.15)


def m_truss(m):
    w, h = 0.04, 0.14
    m.part("bottom-chord", "Bottom chord", "The horizontal member from support to support. It ties the feet of the top chords together and is stretched.",
           move=(0, -0.5, 0), role="chord").bar("wood", (-3, 0.07, 0), (3, 0.07, 0), w, h)
    top = m.part("top-chords", "Top chords", "The two sloping members that carry the roof. They are squeezed along their length.", move=(0, 0.5, 0), role="chord")
    top.bar("wood", (-3, 0.14, 0), (0, 1.64, 0), w, h)
    top.bar("wood", (0, 1.64, 0), (3, 0.14, 0), w, h)
    m.part("king-post", "King post", "The vertical member at mid-span, from the peak to the bottom chord.",
           move=(0, 0, 0.5), role="web").bar("wood", (0, 0.14, 0.05), (0, 1.5, 0.05), w, h, up=(0, 0, 1))
    web = m.part("web-members", "Verticals and diagonals", "The members between the chords. They split the span into triangles, which keep their shape under load.",
                 move=(0, 0, -0.5), role="web")
    for sx in (-1, 1):
        web.bar("wood", (sx * 1.5, 0.14, 0.05), (sx * 1.5, 0.85, 0.05), w, h, up=(0, 0, 1))
        web.bar("wood", (sx * 1.5, 0.14, -0.05), (0, 1.5, -0.05), w, h, up=(0, 0, 1))


def m_shear_wall(m):
    m.cut = (-1, 0, 0, 0.0)
    m.part("footing", "Footing", "A strip of concrete under the wall. It passes the forces of the wall to the ground.",
           concept="aeco-01002", move=(0, -0.6, 0), role="foundation").box("concrete", -2.3, 2.3, 0, 0.4, -0.5, 0.5)
    m.part("wall", "Wall", "A stiff concrete panel, 250 mm thick. It resists the sideways push of wind and earthquakes in its own plane.",
           move=(0, 0, 0), role="lateral system").box("concrete", -2, 2, 0.4, 3.4, -0.125, 0.125)
    m.part("floor-slab", "Floor slab", "A piece of the floor above. The floor collects the sideways forces and hands them to the wall.",
           concept="aeco-01012", move=(0, 0.6, 0), role="diaphragm").box("concrete", -2.2, 2.2, 3.4, 3.6, -1.2, 0.125)


def m_brace(m):
    cols = m.part("columns", "Columns", "The two columns of the braced bay.", concept="aeco-01009", move=(0, 0, 0), role="frame")
    plates = m.part("base-plates", "Base plates", "Steel plates under the columns. They fix the frame to its foundations.", move=(0, -0.5, 0), role="bearing")
    for x in (-2, 2):
        plates.box("steel", x - 0.22, x + 0.22, 0, 0.03, -0.22, 0.22)
        cols.i_member("steel", (x, 0.03, 0), (x, 3.1, 0), 0.3, 0.3, 0.02, 0.012)
    m.part("beam", "Beam", "The beam across the top of the bay.", concept="aeco-01008",
           move=(0, 0.6, 0), role="frame").i_member("steel", (-2.15, 3.3, 0), (2.15, 3.3, 0), 0.4, 0.2, 0.015, 0.01)
    braces = m.part("braces", "Braces", "Two diagonal hollow sections in an X. One is stretched and one is squeezed when wind or an earthquake pushes the frame sideways.",
                    move=(0, 0, 0.8), role="lateral system")
    braces.bar("steel", (-1.85, 0.2, 0), (1.85, 3.05, 0), 0.15, 0.15)
    braces.bar("steel", (1.85, 0.2, 0), (-1.85, 3.05, 0), 0.15, 0.15)


def m_stair_flight(m):
    n, rise, run = 10, 0.17, 0.28
    m.cut = (0, 0, -1, 0.0)
    steps_ = m.part("steps", "Steps", "Ten risers of 170 mm and treads of 280 mm. A person walks on the treads; the risers are the height between them.",
                    move=(-0.4, 0.5, 0), role="walking surface")
    for i in range(n):
        steps_.extrude("concrete", [(run * i, rise * i), (run * i, rise * (i + 1)), (run * (i + 1), rise * (i + 1))], "z", -0.6, 0.6)
    m.part("waist-slab", "Waist slab", "The sloping slab under the steps, with a short landing at the top. It spans from floor to floor and carries the steps.",
           move=(0.4, -0.5, 0), role="structure").extrude("concrete", [(0, 0), (run * n, rise * n), (run * n + 0.3, rise * n), (run * n + 0.3, rise * n - 0.2), (0.2 / 0.55, 0)], "z", -0.6, 0.6)


def m_stair_landing(m):
    m.part("lower-flight", "Lower flight", "Five risers up from the floor to the landing.", concept="aeco-01019",
           move=(-0.6, -0.3, -0.5), role="flight").extrude("concrete", steps(5, 0.17, 0.28, top=0.0), "z", 0, 1.2)
    m.part("landing", "Landing", "A level slab between the flights. A person turns here, and can rest.",
           move=(0.6, 0, 0), role="platform").box("concrete", 1.4, 2.9, 0.65, 0.85, 0, 2.5)
    m.part("upper-flight", "Upper flight", "Five more risers, back the other way, from the landing to the floor above.", concept="aeco-01019",
           move=(-0.6, 0.3, 0.5), role="flight").extrude("concrete", steps(5, 0.17, 0.28, x0=1.4, y0=0.85, direction=-1, top=0.0), "z", 1.3, 2.5)


def m_railing(m):
    m.part("slab-edge", "Slab edge", "The edge of the floor that the railing guards.", move=(0, -0.4, 0), role="support").box("concrete", -1.7, 1.7, -0.15, 0, -0.3, 0.1)
    posts = m.part("posts", "Posts", "Uprights fixed to the slab. They carry the push of a person who leans on the rail down to the floor.", move=(0, 0, 0), role="structure")
    for x in (-1.5, -0.5, 0.5, 1.5):
        posts.cyl("steel", (x, 0, 0), (x, 1.07, 0), 0.02, n=8)
    m.part("top-rail", "Top rail", "The round rail at 1,070 mm, at the height of a hand.",
           move=(0, 0.4, 0), role="rail").cyl("steel", (-1.6, 1.07, 0), (1.6, 1.07, 0), 0.025, n=8)
    m.part("bottom-rail", "Bottom rail", "A rail just above the floor that holds the feet of the balusters.",
           move=(0, -0.15, 0.4), role="rail").cyl("steel", (-1.5, 0.1, 0), (1.5, 0.1, 0), 0.012, n=8)
    bal = m.part("balusters", "Balusters", "Thin vertical bars at 100 mm centres. The gaps are too small for a child to pass through.", move=(0, 0, 0.4), role="infill")
    x = -1.4
    while x < 1.45:
        if abs(x + 0.5) > 0.05 and abs(x - 0.5) > 0.05:
            bal.cyl("steel", (x, 0.1, 0), (x, 1.05, 0), 0.006, n=6)
        x += 0.1


def m_ramp(m):
    m.part("ramp", "Ramp slab", "The sloping surface. It rises 500 mm over 6 m, a slope of 1 in 12, which a wheelchair user can climb.",
           move=(0, 0, 0), role="walking surface").extrude("concrete", [(0, 0), (6, 0), (6, 0.5), (0, 0.02)], "z", -0.55, 0.55)
    m.part("landing", "Landing", "A level slab at the top, with room to stop and to turn.",
           move=(1.0, 0, 0), role="platform").box("concrete", 6, 7.5, 0, 0.5, -0.65, 0.65)
    curbs = m.part("curbs", "Curbs", "Raised edges on both sides. They keep wheels and canes on the ramp.", move=(0, 0.5, 0), role="edge protection")
    for z0, z1 in ((-0.65, -0.55), (0.55, 0.65)):
        curbs.extrude("concrete", [(0, 0), (6, 0), (6, 0.6), (0, 0.12)], "z", z0, z1)


def m_load_bearing_wall(m):
    even = m.part("even-courses", "Courses that start with a whole block", "Every second course. Six whole blocks, 400 by 200 mm.",
                  concept="aeco-00788", move=(0, 0, 0.3), role="course")
    odd = m.part("odd-courses", "Courses that start with a half block", "The courses between. They are shifted by half a block, so no vertical joint runs through two courses. This is running bond, and it is what lets the wall spread a load.",
                 concept="aeco-00788", move=(0, 0, -0.3), role="course")
    for course in range(9):
        y0 = course * 0.2
        if course % 2 == 0:
            for i in range(6):
                x = -1.2 + 0.4 * i
                even.box("concrete", x + 0.005, x + 0.395, y0, y0 + 0.19, -0.1, 0.1)
        else:
            odd.box("concrete", -1.195, -1.005, y0, y0 + 0.19, -0.1, 0.1)
            for i in range(5):
                x = -1.0 + 0.4 * i
                odd.box("concrete", x + 0.005, x + 0.395, y0, y0 + 0.19, -0.1, 0.1)
            odd.box("concrete", 1.005, 1.195, y0, y0 + 0.19, -0.1, 0.1)


def m_retaining_wall(m):
    m.cut = (0, 0, 1, 0.0)
    m.part("stem", "Stem", "The upright wall. The soil pushes against its back, and it bends like a beam fixed at its foot.",
           move=(-0.6, 0.3, 0), role="wall").extrude("concrete", [(-0.25, 0.45), (0.05, 0.45), (0.0, 3.0), (-0.25, 3.0)], "z", -1.5, 1.5)
    m.part("base", "Base: toe and heel", "The footing. The heel reaches back under the soil, whose weight holds the wall down; the toe reaches forward and stops the wall from tipping.",
           move=(0, -0.6, 0), role="foundation").box("concrete", -0.8, 1.6, 0, 0.45, -1.5, 1.5)
    m.part("backfill", "Backfill", "The soil that the wall holds back. Only half of it is drawn, so that the heel shows.",
           move=(0.8, 0.3, 0), role="retained soil").box("gravel", 0.05, 1.6, 0.45, 2.9, 0, 1.5)


def m_curb(m):
    m.cut = (-1, 0, 0, 0.0)
    m.part("curb-and-gutter", "Curb and gutter", "One piece of concrete. The curb is the raised edge, 150 mm high; the gutter is the pan in front of it, which slopes to the curb and carries rainwater along the road.",
           move=(0, 0.4, 0), role="edge").extrude("concrete", swap([(-0.6, 0), (0.15, 0), (0.15, 0.32), (0.02, 0.32), (0, 0.17), (-0.6, 0.14)]), "x", -1.5, 1.5)
    m.part("sidewalk", "Sidewalk", "The concrete slab behind the curb, where people walk.", concept="aeco-01027",
           move=(0, 0.2, 0.6), role="walking surface").box("concrete", -1.5, 1.5, 0.2, 0.32, 0.15, 1.65)
    m.part("pavement", "Asphalt pavement", "The surface of the road, which meets the edge of the gutter.",
           move=(0, 0.2, -0.6), role="road surface").box("asphalt", -1.5, 1.5, 0.08, 0.14, -2.0, -0.6)
    m.part("base", "Gravel base", "Compacted gravel under the asphalt. It spreads wheel loads into the ground.", concept="aeco-00785",
           move=(0, -0.3, -0.6), role="road base").box("gravel", -1.5, 1.5, 0, 0.08, -2.0, -0.6)


def m_fence(m):
    posts = m.part("posts", "Posts", "Uprights set in the ground. They hold the fence up against the wind.", move=(0, 0, -0.4), role="structure")
    for x in (-1.25, 1.25):
        posts.box("wood", x - 0.05, x + 0.05, 0, 1.35, -0.05, 0.05)
    rails = m.part("rails", "Rails", "Two horizontal members between the posts. The pickets are nailed to them.", move=(0, 0, 0), role="structure")
    for y in (0.3, 1.0):
        rails.box("wood", -1.2, 1.2, y, y + 0.1, 0.05, 0.09)
    pickets = m.part("pickets", "Pickets", "Vertical boards 90 mm wide at 140 mm centres. They are the face of the fence.", move=(0, 0, 0.4), role="infill")
    x = -1.15
    while x < 1.15:
        pickets.box("wood", x - 0.045, x + 0.045, 0.05, 1.3, 0.09, 0.11)
        x += 0.14


def m_gate(m):
    posts = m.part("posts", "Posts", "The hinge post on the left carries the weight of the gate. The latch post on the right holds it shut.", move=(0, 0, -0.4), role="support")
    for x in (-0.62, 0.62):
        posts.box("galvanized", x - 0.06, x + 0.06, 0, 1.6, -0.06, 0.06)
    frame = m.part("frame", "Frame", "Two stiles, two rails and a diagonal brace. The brace keeps the gate from sagging at the latch side.", move=(0, 0, 0), role="structure")
    for x in (-0.52, 0.52):
        frame.box("galvanized", x - 0.02, x + 0.02, 0.1, 1.35, -0.02, 0.02)
    for y in (0.15, 1.3):
        frame.box("galvanized", -0.5, 0.5, y - 0.02, y + 0.02, -0.02, 0.02)
    frame.bar("galvanized", (-0.5, 0.17, 0), (0.5, 1.28, 0), 0.03, 0.03)
    bars = m.part("bars", "Bars", "Vertical bars on the face of the frame. They close the opening.", move=(0, 0, 0.4), role="infill")
    x = -0.42
    while x < 0.45:
        bars.box("galvanized", x - 0.01, x + 0.01, 0.1, 1.4, 0.025, 0.04)
        x += 0.1
    hinges = m.part("hinges", "Hinges", "Two hinges on the left post. The gate swings on them.", move=(-0.3, 0, 0.2), role="hardware")
    for y in (0.3, 1.15):
        hinges.box("steel", -0.58, -0.5, y, y + 0.08, -0.03, 0.03)
    m.part("latch", "Latch", "It catches on the right post and holds the gate shut.", move=(0.3, 0, 0.2), role="hardware").box("steel", 0.5, 0.6, 0.7, 0.78, -0.03, 0.03)


def m_window(m):
    f = 0.05
    m.cut = (0, -1, 0, 0.75)
    frame = m.part("frame", "Frame", "The head across the top, a jamb at each side and a mullion in the middle. It is fixed to the wall and holds the glass.",
                   move=(0, 0, 0), role="frame")
    frame.box("paint", -0.6, 0.6, 1.45, 1.5, 0, 0.1)
    for x0, x1 in ((-0.6, -0.6 + f), (0.6 - f, 0.6), (-0.025, 0.025)):
        frame.box("paint", x0, x1, 0, 1.45, 0, 0.1)
    m.part("sill", "Sill", "The bottom member. It projects beyond the wall and slopes, so that rain drips clear of the wall below.",
           move=(0, -0.3, 0), role="frame").box("paint", -0.65, 0.65, -0.04, 0.0, -0.06, 0.1)
    glass = m.part("glass", "Glass", "Two panes. They let in light and keep out weather.", concept="aeco-00802", move=(0, 0, 0.5), role="glazing")
    for x0, x1 in ((-0.55, -0.025), (0.025, 0.55)):
        glass.box("glass", x0, x1, f, 1.45, 0.045, 0.055)


def m_door(m):
    frame = m.part("frame", "Frame", "Two jambs and a head of steel, fixed in the wall opening. The leaf hangs from one jamb and closes against the stops.",
                   concept="aeco-00800", move=(0, 0, -0.4), role="frame")
    frame.box("steel", -0.525, -0.475, 0, 2.15, 0, 0.1)
    frame.box("steel", 0.475, 0.525, 0, 2.15, 0, 0.1)
    frame.box("steel", -0.525, 0.525, 2.1, 2.15, 0, 0.1)
    m.part("threshold", "Threshold", "A strip of aluminium on the floor under the leaf. It closes the gap and sheds water to the outside.",
           move=(0, -0.3, 0), role="seal").box("aluminium", -0.5, 0.5, 0, 0.02, -0.02, 0.12)
    leaf = m.part("leaf", "Leaf", "The part that swings, 900 by 2,100 mm, with a glazed lite at eye height.", concept="aeco-00799", move=(0, 0, 0.3), role="leaf")
    leaf.box("paint", -0.46, 0.46, 0.02, 2.08, 0.03, 0.075)
    leaf.box("glass", -0.16, 0.16, 1.3, 1.9, 0.05, 0.055)
    handles = m.part("handles", "Lever handles", "One on each side. They draw back the latch.", concept="aeco-00803", move=(0.3, 0, 0.6), role="hardware")
    for z, out in ((0.0, -0.06), (0.105, 0.165)):
        handles.cyl("steel", (0.36, 1.0, z), (0.36, 1.0, out), 0.012, n=8, up=(1, 0, 0))
        handles.cyl("steel", (0.36, 1.0, out), (0.24, 1.0, out), 0.01, n=8)


def m_curtain_wall(m):
    mullions = m.part("mullions", "Mullions", "The vertical members. They hang from the floor edges and carry the weight of the wall and the push of the wind back to the building.",
                      concept="aeco-01022", move=(0, 0, -0.8), role="frame")
    for x in (-1.5, 0, 1.5):
        mullions.box("aluminium", x - 0.03, x + 0.03, 0, 5.2, -0.15, 0.03)
    transoms = m.part("transoms", "Transoms", "The horizontal members between the mullions. Each panel sits on one.", move=(0, 0, -0.4), role="frame")
    for y in (0, 1.8, 2.6, 4.4, 5.2):
        transoms.box("aluminium", -1.5, 1.5, y - 0.03, y + 0.03, -0.15, 0.03)
    vision = m.part("vision-glass", "Vision glass", "The clear panels at each storey, which people look through.", concept="aeco-01023", move=(0, 0, 0.4), role="infill")
    spandrel = m.part("spandrel-panels", "Spandrel panels", "Opaque panels at the floor lines. They hide the edge of the slab and the space above the ceiling.",
                      concept="aeco-01023", move=(0, 0, 0.8), role="infill")
    for x0, x1 in ((-1.47, -0.03), (0.03, 1.47)):
        for y0, y1, part, mat in ((0.03, 1.77, vision, "glass"), (1.83, 2.57, spandrel, "dark"), (2.63, 4.37, vision, "glass"), (4.43, 5.17, spandrel, "dark")):
            part.box(mat, x0, x1, y0, y1, 0.0, 0.025)


def m_skylight(m):
    m.part("roof", "Roof slab", "The roof around the opening.", move=(0, -0.4, 0), role="support").box("concrete", -1.3, 1.3, -0.15, 0, -1.3, 1.3)
    curb = m.part("curb", "Curb", "A raised frame around the opening, 350 mm high. It lifts the glass above water and snow on the roof.", move=(0, 0, 0), role="upstand")
    for x0, x1, z0, z1 in ((-0.75, 0.75, -0.75, -0.65), (-0.75, 0.75, 0.65, 0.75), (-0.75, -0.65, -0.65, 0.65), (0.65, 0.75, -0.65, 0.65)):
        curb.box("galvanized", x0, x1, 0, 0.35, z0, z1)
    ridge, eave = 0.75, 0.35
    glass = m.part("glazing", "Glazing", "Two sloping panes and two gable ends. The slope sheds rain.", move=(0, 0.8, 0), role="glazing")
    glass.poly("glass", [(-0.75, eave, 0.75), (0.75, eave, 0.75), (0.75, ridge, 0), (-0.75, ridge, 0)])
    glass.poly("glass", [(0.75, eave, -0.75), (-0.75, eave, -0.75), (-0.75, ridge, 0), (0.75, ridge, 0)])
    bars = m.part("glazing-bars", "Ridge and rafters", "Aluminium bars at the ridge and along the sloping edges. They hold the panes.", move=(0, 0.4, 0), role="frame")
    bars.bar("aluminium", (-0.78, ridge, 0), (0.78, ridge, 0), 0.06, 0.06)
    for x in (-0.75, 0.75):
        bars.bar("aluminium", (x, eave, 0.75), (x, ridge, 0), 0.05, 0.05, up=(1, 0, 0))
        bars.bar("aluminium", (x, eave, -0.75), (x, ridge, 0), 0.05, 0.05, up=(1, 0, 0))
        glass.poly("glass", [(x, eave, -0.75), (x, eave, 0.75), (x, ridge, 0)] if x > 0 else [(x, eave, 0.75), (x, eave, -0.75), (x, ridge, 0)])


def m_partition(m):
    m.cut = (0, -1, 0, 1.35)
    tracks = m.part("tracks", "Tracks", "A steel channel fixed to the floor and another to the ceiling. The studs stand between them.", move=(0, 0, 0), role="frame", side="core")
    tracks.box("galvanized", -1.5, 1.5, 0, 0.04, -0.046, 0.046)
    tracks.box("galvanized", -1.5, 1.5, 2.66, 2.7, -0.046, 0.046)
    studs = m.part("studs", "Studs", "Light steel uprights at 600 mm centres. They carry the boards, not the building.", move=(0, 0, 0), role="frame", side="core")
    for i in range(6):
        x = -1.5 + 0.6 * i + (0.02 if i == 0 else 0)
        studs.box("galvanized", x - 0.02, x + 0.02, 0.04, 2.66, -0.045, 0.045)
    studs.box("galvanized", 1.46, 1.5, 0.04, 2.66, -0.045, 0.045)
    m.part("board-far", "Gypsum board, far side", "Boards screwed to the studs. They are the wall surface of the room behind.", concept="aeco-00789",
           move=(0, 0, -0.5), role="face", side="far").box("gypsum", -1.5, 1.5, 0, 2.7, -0.0585, -0.046)
    m.part("board-near", "Gypsum board, near side", "The same on this side. It is left off at the right, so that the studs show.", concept="aeco-00789",
           move=(0, 0, 0.5), role="face", side="near").box("gypsum", -1.5, 0.3, 0, 2.7, 0.046, 0.0585)


def m_bridge_girder(m):
    d, bf, tf, tw = 1.5, 0.5, 0.04, 0.016
    m.cut = (-1, 0, 0, 1.0)
    m.part("top-flange", "Top flange", "The upper plate. The bridge deck sits on it.",
           move=(0, 0.8, 0), role="flange", side="top").box("steel", -6, 6, d / 2 - tf, d / 2, -bf / 2, bf / 2)
    m.part("web", "Web", "A deep, thin plate between the flanges. It carries the shear.",
           move=(0, 0, 0), role="web", side="middle").box("steel", -6, 6, -d / 2 + tf, d / 2 - tf, -tw / 2, tw / 2)
    m.part("bottom-flange", "Bottom flange", "The lower plate. It is stretched when traffic loads the span.",
           move=(0, -0.8, 0), role="flange", side="bottom").box("steel", -6, 6, -d / 2, -d / 2 + tf, -bf / 2, bf / 2)
    stiff = m.part("stiffeners", "Stiffeners", "Upright plates welded to both sides of the web every 2 m. They keep the thin web from buckling; the pair at each end stands over a bearing.",
                   move=(0, 0, 0.8), role="stiffener", side="middle")
    for x in [-6 + 2 * i for i in range(7)]:
        for z0, z1 in ((-0.24, -0.008), (0.008, 0.24)):
            stiff.box("steel", x - 0.008, x + 0.008, -0.71, 0.71, z0, z1)


def m_bridge_pier(m):
    m.part("footing", "Footing", "A block of concrete in the ground. It spreads the load of the pier.",
           move=(0, -2.0, 0), role="foundation").box("concrete", -2.5, 2.5, 0, 1.2, -1.5, 1.5)
    m.part("column", "Column", "A round concrete column, 1.8 m across.",
           move=(0, 0, 0), role="member").cyl("concrete", (0, 1.2, 0), (0, 7.2, 0), 0.9, n=20)
    m.part("cap", "Hammerhead cap", "A wide beam on top of the column. It reaches out to both sides to carry all the girders.",
           move=(0, 1.5, 0), role="transfer").extrude("concrete", [(-1.1, 7.0), (1.1, 7.0), (3.5, 8.0), (3.5, 9.0), (-3.5, 9.0), (-3.5, 8.0)], "z", -1.2, 1.2)
    bearings = m.part("bearings", "Bearings", "Four pads on the cap, one under each girder. They pass the load down and let the span grow and shrink with heat.",
                      concept="aeco-01031", move=(0, 3.0, 0), role="bearing")
    for x in (-2.6, -0.9, 0.9, 2.6):
        bearings.box("steel", x - 0.25, x + 0.25, 9.0, 9.12, -0.3, 0.3)


def m_abutment(m):
    m.part("footing", "Footing", "The base in the ground.", move=(0, -1.5, 0), role="foundation").box("concrete", -1.2, 3.2, 0, 0.7, -3.2, 3.2)
    m.part("stem", "Stem and bridge seat", "The main wall. It holds back the fill behind it, and its top is the seat on which the end of the span rests.",
           move=(0, 0, 0), role="wall").box("concrete", 0, 1.1, 0.7, 5.0, -3, 3)
    m.part("back-wall", "Back wall", "A thinner wall above the seat. It keeps the approach fill off the ends of the girders.",
           move=(0, 1.5, 0), role="wall").box("concrete", 0, 0.3, 5.0, 6.3, -3, 3)
    wings = m.part("wingwalls", "Wingwalls", "A wall at each side. They hold the fill of the approach road in place.", move=(2.5, 0, 0), role="wall")
    for z in (-2.9, 2.9):
        wings.box("concrete", 0.3, 3.0, 0.7, 6.3, z - 0.15, z + 0.15)
    bearings = m.part("bearings", "Bearings", "Four pads on the seat, one under each girder.", concept="aeco-01031", move=(-1.5, 1.5, 0), role="bearing")
    for z in (-2.0, -0.7, 0.7, 2.0):
        bearings.box("steel", 0.45, 0.95, 5.0, 5.12, z - 0.25, z + 0.25)


def m_culvert(m):
    for k, x0 in enumerate((0.0, 2.5)):
        x1 = x0 + 2.4
        box = m.part(f"section-{k + 1}", f"Box section {k + 1}", "A precast concrete box, 2.4 m long, with an opening of 2.4 by 1.8 m. Sections are set end to end under the road." if k == 0
                     else "The next section. A joint between two sections is sealed.", move=(1.2 * k + 0.4, 0, 0), role="barrel")
        box.box("concrete", x0, x1, -0.25, 0, -1.45, 1.45)
        box.box("concrete", x0, x1, 1.8, 2.05, -1.45, 1.45)
        box.box("concrete", x0, x1, 0, 1.8, -1.45, -1.2)
        box.box("concrete", x0, x1, 0, 1.8, 1.2, 1.45)
    head = m.part("headwall", "Headwall", "A wall around the inlet. It holds back the road embankment above and beside the opening.", move=(-0.8, 0, 0), role="end wall")
    for y0, y1, z0, z1 in ((-0.25, 0, -2.5, 2.5), (0, 1.8, -2.5, -1.2), (0, 1.8, 1.2, 2.5), (1.8, 2.8, -2.5, 2.5)):
        head.box("concrete", -0.3, 0, y0, y1, z0, z1)
    wings = m.part("wingwalls", "Wingwalls", "Short walls at each side of the inlet. They guide the water in and keep the soil out.", move=(-1.6, 0, 0), role="end wall")
    wings.box("concrete", -1.2, -0.3, -0.25, 2.5, -2.5, -2.2)
    wings.box("concrete", -1.2, -0.3, -0.25, 2.5, 2.2, 2.5)


def m_rail(m):
    parts = (("head", "Head", "The top. The wheels run on it, and it is made hard to resist wear.",
                   [(0.0085, 0.12), (0.036, 0.125), (0.036, 0.172), (-0.036, 0.172), (-0.036, 0.125), (-0.0085, 0.12)]),
                  ("web", "Web", "The thin upright between head and foot. It gives the rail its depth, and so its stiffness.",
                   [(-0.0085, 0.035), (0.0085, 0.035), (0.0085, 0.12), (-0.0085, 0.12)]),
                  ("foot", "Foot", "The flat base. It sits on the ties and is clipped to them.",
                   [(-0.075, 0), (0.075, 0), (0.075, 0.02), (0.0085, 0.035), (-0.0085, 0.035), (-0.075, 0.02)]))
    m.cut = (-1, 0, 0, 0.0)
    for (pid, label, note, prof), dy in zip(parts, (0.08, 0, -0.08)):
        m.part(pid, label, note, move=(0, dy, 0), role=pid).extrude("steel", swap(prof), "x", -1, 1)


def m_railroad_tie(m):
    m.part("ballast", "Ballast", "A bed of crushed stone. It holds the ties in place, spreads the load and drains water.", concept="aeco-00785",
           move=(0, -0.5, 0), role="bed").box("gravel", -1.5, 1.5, 0, 0.3, -1.4, 1.4)
    ties = m.part("ties", "Ties", "Concrete ties at 600 mm centres. They hold the two rails at the right distance apart and pass the load to the ballast.",
                  move=(0, 0, 0), role="support")
    for x in (-0.9, -0.3, 0.3, 0.9):
        ties.box("concrete", x - 0.125, x + 0.125, 0.25, 0.45, -1.3, 1.3)
    rails = m.part("rails", "Rails", "The two rails, 1.5 m apart, which carry and guide the wheels.", concept="aeco-01034", move=(0, 0.5, 0), role="running surface")
    for z in (-0.75, 0.75):
        rails.extrude("steel", swap([(u + z, v + 0.45) for u, v in rail_profile()]), "x", -1.5, 1.5)


def m_traffic_barrier(m):
    m.cut = (-1, 0, 0, 0.0)
    for pid, label, note, prof, dy in (
            ("upper-face", "Upper face", "The steep upper part, up to 810 mm. It turns a vehicle back towards its lane.",
             [(-0.2, 0.33), (0.2, 0.33), (0.1, 0.81), (-0.1, 0.81)], 0.3),
            ("lower-slope", "Lower slope", "A flatter slope near the road. A wheel that touches it rides up, which slows the vehicle before the body hits.",
             [(-0.3, 0.075), (0.3, 0.075), (0.2, 0.33), (-0.2, 0.33)], 0),
            ("base", "Base", "A low upright edge, 75 mm, that stands on the pavement.",
             [(-0.3, 0), (0.3, 0), (0.3, 0.075), (-0.3, 0.075)], -0.3)):
        m.part(pid, label, note, move=(0, dy, 0), role="profile").extrude("concrete", swap(prof), "x", -1.5, 1.5)


def m_steel_shapes(m):
    m.cut = (-1, 0, 0, 0.0)
    m.part("wide-flange", "Wide-flange", "An I shape: two flanges and a web. The usual shape for beams and columns.",
           move=(0, 0, -0.3), shape="open").i_member("steel", (-0.5, 0.125, -1.2), (0.5, 0.125, -1.2), 0.25, 0.2, 0.014, 0.009)
    m.part("channel", "Channel", "A C shape: a web with a flange on one side only. Used for stair stringers, frames and light beams.",
           move=(0, 0, -0.15), shape="open").sweep("steel", [(u, v + 0.1) for u, v in c_profile(0.2, 0.075, 0.01)], (-0.5, 0, -0.6), (0.5, 0, -0.6))
    m.part("angle", "Angle", "An L shape: two legs at a right angle. Used for braces, lintels and connections.",
           move=(0, 0, 0), shape="open").sweep("steel", [(u - 0.075, v) for u, v in l_profile(0.15, 0.015)], (-0.5, 0, 0), (0.5, 0, 0))
    m.part("square-hollow-section", "Square hollow section", "A closed square tube, 200 mm with a 12 mm wall. It is strong in both directions and in twisting.",
           move=(0, 0, 0.15), shape="hollow").solid("steel", cut(solid_box(-0.5, 0.5, 0, 0.2, 0.5, 0.7), solid_box(-1, 1, 0.012, 0.188, 0.512, 0.688)))
    m.part("round-hollow-section", "Round hollow section", "A closed round tube, 200 mm across with a 10 mm wall. Used for columns and braces.",
           move=(0, 0, 0.3), shape="hollow").solid("steel", cut(solid(lambda s: s.cyl(None, (-0.5, 0.1, 1.2), (0.5, 0.1, 1.2), 0.1, n=24)),
                                                             solid(lambda s: s.cyl(None, (-1, 0.1, 1.2), (1, 0.1, 1.2), 0.09, n=24))))


def m_masonry_units(m):
    m.part("concrete-block", "Concrete block", "A hollow block of 390 by 190 by 190 mm. The two cores make it lighter, and they can take reinforcing bars and grout.",
           move=(-0.1, 0, 0), material="concrete").solid("concrete", cut(solid_box(0, 0.39, 0, 0.19, 0, 0.19), solid_box(0.032, 0.179, -1, 1, 0.032, 0.158),
                                                                         solid_box(0.211, 0.358, -1, 1, 0.032, 0.158)))
    bricks = m.part("bricks", "Clay bricks", "Two modular bricks of 190 by 90 by 57 mm, with the 10 mm joint between them left open.", move=(0.1, 0, 0), material="clay")
    bricks.box("brick", 0.47, 0.66, 0, 0.057, 0.05, 0.14)
    bricks.box("brick", 0.47, 0.66, 0.067, 0.124, 0.05, 0.14)


def m_lumber(m):
    boards = m.part("boards", "Boards", "Twelve 2x6 boards, 38 by 140 mm and 2.4 m long, in three layers.", move=(0, 0, 0), role="product")
    stickers = m.part("stickers", "Stickers", "Thin strips of wood laid across the stack between the layers. They leave gaps, so that air can move through and the boards dry evenly.",
                      move=(0, 0, 0.9), role="spacer")
    for layer in range(3):
        y0 = layer * 0.06
        for z in (-0.3, -0.1, 0.1, 0.3):
            boards.box("wood", -1.2, 1.2, y0, y0 + 0.038, z - 0.07, z + 0.07)
        if layer < 2:
            for x in (-0.9, 0, 0.9):
                stickers.box("wood", x - 0.01, x + 0.01, y0 + 0.038, y0 + 0.06, -0.4, 0.4)


def m_pipe(m):
    r, rf, bend = 0.05, 0.065, 0.2
    m.part("flange", "Flange", "A flat ring at the end of the pipe. It is bolted to the flange of the next pipe or of a valve.",
           move=(-0.3, 0, 0), role="fitting").cyl("steel", (-1.2, 0, 0), (-1.17, 0, 0), 0.1, n=20)
    m.part("pipe-run", "Pipe", "A straight length of 100 mm steel pipe.", move=(-0.15, 0, 0), role="pipe").cyl("steel", (-1.17, 0, 0), (-bend, 0, 0), r, n=16)
    arc = [(-bend + bend * math.sin(a), bend - bend * math.cos(a), 0) for a in [math.pi / 2 * i / 8 for i in range(9)]]
    m.part("elbow", "Elbow", "A fitting that turns the run through 90 degrees. Its wall is thicker than the pipe's.",
           move=(0.15, -0.15, 0), role="fitting").tube("steel", arc, rf, n=16)
    m.part("riser", "Riser", "The pipe that goes up from the elbow.", move=(0, 0.1, 0), role="pipe").cyl("steel", (0, bend, 0), (0, 1.5, 0), r, n=16)
    tee = m.part("tee", "Tee", "A fitting with three openings. It splits the flow, or joins two flows into one.", move=(0, 0.1, 0.3), role="fitting")
    tee.cyl("steel", (0, 0.66, 0), (0, 0.94, 0), rf, n=16)
    tee.cyl("steel", (0, 0.8, 0), (0.2, 0.8, 0), rf, n=16)
    m.part("branch", "Branch", "The pipe that leaves the tee sideways.", move=(0.3, 0.1, 0), role="pipe").cyl("steel", (0.2, 0.8, 0), (0.8, 0.8, 0), r, n=16)


def m_ahu(m):
    m.cut = (0, 0, -1, 0.0)
    m.part("base-rail", "Base rail", "A steel frame under the unit. The sections are bolted to it.",
           move=(0, -0.5, 0), role="support").box("galvanized", -1.5, 1.5, 0, 0.1, -0.7, 0.7)
    t = 0.04
    for pid, label, note, x0, x1 in (
            ("filter-section", "Filter section", "The first box of the casing. The air comes in here.", -1.5, -0.5),
            ("coil-section", "Coil section", "The middle box of the casing.", -0.5, 0.6),
            ("fan-section", "Fan section", "The last box of the casing, with the outlet on top.", 0.6, 1.5)):
        box = m.part(pid, label, note + " Each section has an access door for service.", move=(0, 0.9, 0), role="casing")
        hole = [solid_box(x0 - 1, x1 + 1, 0.1 + t, 1.9 - t, -0.7 + t, 0.7 - t)]
        if pid == "fan-section":
            hole = [solid_box(x0 - 1, x1 - t, 0.1 + t, 1.9 - t, -0.7 + t, 0.7 - t), solid_box(0.8, 1.35, 1.5, 2.5, -0.3, 0.3)]
        if pid == "filter-section":
            hole = [solid_box(x0 + t, x1 + 1, 0.1 + t, 1.9 - t, -0.7 + t, 0.7 - t), solid_box(-2, 0, 0.55, 1.45, -0.45, 0.45)]
        box.solid("paint", cut(solid_box(x0 + 0.01, x1 - 0.01, 0.1, 1.9, -0.7, 0.7), *hole))
        box.box("paint", x0 + 0.15, x1 - 0.15, 0.3, 1.7, 0.7, 0.72)
        box.bar("steel", (x1 - 0.25, 0.9, 0.73), (x1 - 0.25, 1.1, 0.73), 0.03, 0.03, up=(0, 0, 1))
    m.part("intake", "Intake", "The opening where return air and outside air enter.",
           move=(-0.6, 0, 0), role="air path").solid("galvanized", cut(solid_box(-1.9, -1.5, 0.5, 1.5, -0.5, 0.5), solid_box(-3, 0, 0.55, 1.45, -0.45, 0.45)))
    m.part("filters", "Filters", "A bank of filter panels across the air stream. They take dust out of the air before it reaches the coil.",
           move=(0, 0, 0), role="air treatment").box("dark", -1.15, -1.05, 0.16, 1.84, -0.64, 0.64)
    coil = m.part("coil", "Coil", "Tubes with fins, with chilled or hot water inside. The air is cooled or heated as it passes between the fins.",
                  move=(0, 0, 0), role="air treatment")
    coil.box("aluminium", -0.05, 0.15, 0.16, 1.84, -0.64, 0.64)
    for y in (0.4, 1.6):
        coil.cyl("steel", (0.05, y, 0.6), (0.05, y, 0.85), 0.04, n=12)
    fan = m.part("fan", "Fan", "A wheel in a scroll housing, turned by a motor. It pulls the air through the filters and the coil and pushes it up into the supply duct.",
                 concept="aeco-01067", move=(0, 0, 0), role="air mover")
    fan.cyl("galvanized", (1.03, 0.8, -0.3), (1.03, 0.8, 0.3), 0.4, n=24)
    fan.box("galvanized", 0.85, 1.3, 0.8, 1.86, -0.3, 0.3)
    fan.cyl("steel", (1.03, 0.8, -0.5), (1.03, 0.8, -0.3), 0.15, n=12)
    m.part("supply-outlet", "Supply outlet", "The collar on top where the supply duct connects.",
           move=(0, 1.5, 0), role="air path").solid("galvanized", cut(solid_box(0.75, 1.4, 1.9, 2.3, -0.35, 0.35), solid_box(0.8, 1.35, 0, 3, -0.3, 0.3)))


def m_tower_crane(m):
    m.part("foundation", "Foundation", "A block of concrete that holds the crane down. Its weight keeps the crane from tipping.",
           role="support").box("concrete", -2.5, 2.5, 0, 0.6, -2.5, 2.5)
    mast = m.part("mast", "Mast", "The lattice tower, made of sections bolted one on another. It gives the crane its height.", role="structure")
    legs = [(-0.8, -0.8), (0.8, -0.8), (0.8, 0.8), (-0.8, 0.8)]
    for x, z in legs:
        mast.bar("yellow", (x, 0.6, z), (x, 12, z), 0.12, 0.12)
    for lvl in range(6):
        y0, y1 = 0.6 + 1.9 * lvl, 0.6 + 1.9 * (lvl + 1)
        for (x0, z0), (x1, z1) in zip(legs, legs[1:] + legs[:1]):
            mast.cyl("yellow", (x0, y1, z0), (x1, y1, z1), 0.04, n=6)
            a, b = ((x0, y0, z0), (x1, y1, z1)) if lvl % 2 == 0 else ((x1, y0, z1), (x0, y1, z0))
            mast.cyl("yellow", a, b, 0.04, n=6)
    m.part("slewing-unit", "Slewing unit", "A ring gear and motors on top of the mast. Everything above it turns; the mast stays still.",
           role="motion").box("yellow", -1.0, 1.0, 12, 12.8, -1.0, 1.0)
    cab = m.part("cab", "Operator cab", "Where the operator sits, with a view of the hook and the site below.", role="control")
    cab.box("paint", 1.0, 2.2, 12.8, 14.6, -0.7, 0.7)
    cab.box("glass", 2.2, 2.22, 13.4, 14.5, -0.6, 0.6)
    jib = m.part("jib", "Jib", "The long horizontal arm, a triangular truss. The trolley runs along its bottom chords.", role="structure")
    counter = m.part("counter-jib", "Counter-jib", "The short arm behind the mast. It carries the counterweights and the hoist machinery.", role="structure")
    for arm, x0, x1 in ((jib, 0, 20), (counter, -7, 0)):
        for z in (-0.6, 0.6):
            arm.bar("yellow", (x0, 13.0, z), (x1, 13.0, z), 0.1, 0.1)
        arm.bar("yellow", (x0, 14.2, 0), (x1, 14.2, 0), 0.1, 0.1)
    for i in range(-3, 10):
        x, arm = 2.0 * i, jib if i >= 0 else counter
        for z in (-0.6, 0.6):
            arm.cyl("yellow", (x, 13.0, z), (x + 1.0, 14.2, 0), 0.03, n=6)
            arm.cyl("yellow", (x + 1.0, 14.2, 0), (x + 2.0, 13.0, z), 0.03, n=6)
        arm.cyl("yellow", (x, 13.0, -0.6), (x, 13.0, 0.6), 0.03, n=6)
    m.part("counterweights", "Counterweights", "Concrete blocks at the end of the counter-jib. They balance the jib and the load on the hook.",
           role="balance").box("concrete", -6.8, -4.2, 12.1, 13.0, -0.8, 0.8)
    top = m.part("tower-top", "Tower top", "The peak above the slewing unit. The pendants hang from it.", role="structure")
    for x, z in legs:
        top.cyl("yellow", (x * 0.75, 12.8, z * 0.75), (0, 17.5, 0), 0.05, n=6)
    pendants = m.part("pendants", "Pendants", "Tie bars from the tower top to the jib and to the counter-jib. They hold both arms up.", role="structure")
    pendants.cyl("dark", (0, 17.5, 0), (12, 14.3, 0), 0.025, n=6)
    pendants.cyl("dark", (0, 17.5, 0), (-6.8, 14.3, 0), 0.025, n=6)
    m.part("trolley", "Trolley", "A carriage that travels along the jib. It moves the hook nearer to the mast or farther from it.",
           role="motion").box("yellow", 11.6, 12.4, 12.6, 13.0, -0.7, 0.7)
    hook = m.part("hook-block", "Hook block", "The hoist rope and the block with the hook, which hang from the trolley and lift the load.", role="lifting")
    hook.cyl("dark", (12, 12.6, 0), (12, 8.6, 0), 0.02, n=6)
    hook.box("steel", 11.8, 12.2, 8.0, 8.6, -0.2, 0.2)


def m_scaffolding(m):
    r = 0.024
    xs, zs = (-2.5, 0, 2.5), (0, 1.2)
    plates = m.part("base-plates", "Base plates", "A steel plate under each standard. It spreads the load on the ground.", move=(0, -0.6, 0), role="bearing")
    standards = m.part("standards", "Standards", "The upright tubes. They carry the whole load down to the ground.", move=(0, 0, 0), role="structure")
    for x in xs:
        for z in zs:
            plates.box("steel", x - 0.08, x + 0.08, 0, 0.02, z - 0.08, z + 0.08)
            standards.cyl("galvanized", (x, 0.02, z), (x, 5.0, z), r, n=8)
    ledgers = m.part("ledgers", "Ledgers", "Horizontal tubes along the scaffold, at each lift. They tie the standards together.", move=(0, 0, 0.6), role="structure")
    transoms = m.part("transoms", "Transoms", "Horizontal tubes across the scaffold. The boards rest on them.", move=(0, 0, -0.6), role="structure")
    for y in (2, 4):
        for z in zs:
            ledgers.cyl("galvanized", (-2.5, y, z), (2.5, y, z), r, n=8)
        for x in xs:
            transoms.cyl("galvanized", (x, y, 0), (x, y, 1.2), r, n=8)
    braces = m.part("braces", "Braces", "Diagonal tubes on the face. They stop the scaffold from leaning sideways.", move=(0, 0, -1.0), role="bracing")
    for i, x0 in enumerate(xs[:-1]):
        y0, y1 = (0.3, 2) if i == 0 else (2, 4)
        braces.cyl("galvanized", (x0, y0, -0.05), (x0 + 2.5, y1, -0.05), r, n=8)
    boards = m.part("boards", "Boards", "Five wooden boards in each bay. They are the working platform.", move=(0, 0.5, 0), role="platform")
    for x0 in xs[:-1]:
        for i in range(5):
            z = 0.12 + 0.24 * i
            boards.box("wood", x0 + 0.02, x0 + 2.48, 4.02, 4.06, z - 0.11, z + 0.11)
    guard = m.part("guardrails", "Guardrails", "Two rails on the open side, at about 500 and 1,000 mm above the platform. They stop a person from falling.",
                   concept="aeco-00861", move=(0, 1.0, 0), role="edge protection")
    for y in (4.5, 5.0):
        guard.cyl("galvanized", (-2.5, y, 0), (2.5, y, 0), r, n=8)
    m.part("toe-board", "Toe board", "A board on edge along the platform. It stops tools and materials from being kicked off.",
           concept="aeco-00861", move=(0, 0.5, -0.5), role="edge protection").box("wood", -2.5, 2.5, 4.06, 4.21, -0.02, 0.0)


def m_ladder(m):
    base = m.part("base-section", "Base section", "The lower section, which stands on the ground. Two rails with rungs at 300 mm centres.", move=(0.4, 0, 0), role="section")
    feet = m.part("feet", "Feet", "Rubber shoes under the rails. They keep the ladder from slipping.", move=(0.4, -0.5, 0), role="footing")
    for z in (-0.21, 0.21):
        base.bar("aluminium", (0, 0, z), (-1.0, 3.8, z), 0.03, 0.08, up=(1, 0, 0))
        feet.box("dark", -0.04, 0.06, -0.02, 0.06, z - 0.03, z + 0.03)
    fly = m.part("fly-section", "Fly section", "The upper section. It slides up along the base section, so that the ladder reaches 5.3 m.", move=(-0.4, 0.4, 0), role="section")
    for z in (-0.17, 0.17):
        fly.bar("aluminium", (-0.4, 1.52, z), (-1.4, 5.32, z), 0.03, 0.08, up=(1, 0, 0))
    for i in range(1, 13):
        t = i / 13
        base.cyl("aluminium", (-1.0 * t, 3.8 * t, -0.2), (-1.0 * t, 3.8 * t, 0.2), 0.016, n=8, up=(1, 0, 0))
        fly.cyl("aluminium", (-0.4 - 1.0 * t, 1.52 + 3.8 * t, -0.155), (-0.4 - 1.0 * t, 1.52 + 3.8 * t, 0.155), 0.016, n=8, up=(1, 0, 0))


def m_structural_bolt(m):
    m.cut = (0, 0, -1, 0.0)
    hole = solid(lambda s: s.cyl(None, (0, -1, 0), (0, 1, 0), 0.012, n=16))
    plates = m.part("plates", "Plates", "Two steel plates, 20 mm each, with a hole through both. The bolt clamps them together.", move=(0, 0, 0), role="connected parts")
    plates.solid("steel", cut(solid_box(-0.08, 0.08, -0.02, -0.0002, -0.06, 0.06), hole))
    plates.solid("steel", cut(solid_box(-0.08, 0.08, 0.0002, 0.02, -0.06, 0.06), hole))
    bolt = m.part("bolt", "Bolt", "A hex head and a shank of 22 mm, threaded at the end. It is tightened until it is stretched, and that tension clamps the joint.",
                  move=(0, 0.09, 0), role="fastener")
    bolt.hex_prism("steel", (0, 0.024, 0), 0.024, 0.016)
    bolt.cyl("steel", (0, -0.06, 0), (0, 0.024, 0), 0.011, n=16)
    washer = solid(lambda s: s.cyl(None, (0, 0, 0), (0, 0.004, 0), 0.025, n=20))
    m.part("washer-top", "Washer under the head", "A hardened ring. It spreads the clamping force on the plate.",
           move=(0, 0.045, 0), role="washer").solid("steel", cut(washer.translate((0, 0.02, 0)), hole))
    m.part("washer-bottom", "Washer under the nut", "A second hardened ring, under the part that is turned.",
           move=(0, -0.04, 0), role="washer").solid("steel", cut(washer.translate((0, -0.024, 0)), hole))
    m.part("nut", "Nut", "A heavy hex nut. Turning it stretches the bolt.",
           move=(0, -0.08, 0), role="fastener").solid("steel", cut(solid(lambda s: s.hex_prism(None, (0, -0.044, 0), 0.024, 0.02)), hole))


def m_anchor_rod(m):
    m.part("concrete", "Concrete", "The foundation that the rod is cast into. Half of it is left out, so that the rod shows.",
           move=(0, -0.2, -0.2), role="foundation").box("concrete", -0.25, 0.25, -0.6, 0, -0.25, -0.016)
    m.part("rod", "Rod", "A threaded steel rod of 30 mm, set 500 mm deep in the concrete before it is poured.",
           move=(0, 0, 0), role="fastener").cyl("steel", (0, -0.5, 0), (0, 0.16, 0), 0.015, n=12)
    end = m.part("embedded-end", "Nut and plate at the bottom", "A nut and a plate on the buried end. They bear on the concrete, so the rod cannot be pulled out.",
                 move=(0, -0.2, 0), role="anchorage")
    end.hex_prism("steel", (0, -0.52, 0), 0.03, 0.02)
    end.box("steel", -0.05, 0.05, -0.525, -0.52, -0.05, 0.05)
    m.part("grout-pad", "Grout pad", "A bed of grout between the concrete and the plate. Half of it is left out.", concept="aeco-01064",
           move=(0, 0.1, -0.2), role="bedding").box("concrete", -0.17, 0.17, 0, 0.04, -0.17, -0.016)
    m.part("base-plate", "Base plate", "The steel plate at the foot of a column. The rod passes through a hole in it.",
           move=(0, 0.2, 0), role="connected part").solid("steel", cut(solid_box(-0.17, 0.17, 0.04, 0.07, -0.17, 0.17),
                                                                       solid(lambda s: s.cyl(None, (0, 0, 0), (0, 0.1, 0), 0.02, n=16))))
    top = m.part("washer-and-nut", "Washer and nut", "They hold the plate down on the rod.", move=(0, 0.3, 0), role="fastener")
    top.cyl("steel", (0, 0.07, 0), (0, 0.074, 0), 0.03, n=16)
    top.hex_prism("steel", (0, 0.074, 0), 0.03, 0.02)


def m_headed_stud(m):
    m.cut = (-1, 0, 0, 0.06)
    m.part("flange", "Beam flange", "The top flange of a steel beam.", concept="aeco-01008",
           move=(0, -0.08, 0), role="base").box("steel", -0.3, 0.3, 0, 0.02, -0.15, 0.15)
    studs = m.part("studs", "Headed studs", "Eight studs of 19 mm, welded to the flange. Concrete is cast around them; the shank resists sliding and the head keeps the slab from lifting, so slab and beam work as one.",
                   move=(0, 0.06, 0), role="shear connector")
    for x in (-0.18, -0.06, 0.06, 0.18):
        for z in (-0.06, 0.06):
            studs.cyl("steel", (x, 0.02, z), (x, 0.11, z), 0.0095, n=12)
            studs.cyl("steel", (x, 0.11, z), (x, 0.12, z), 0.016, n=12)
    m.part("slab", "Concrete slab", "The floor slab, cast on the beam and around the studs. Only half of it is drawn.", concept="aeco-01012",
           move=(0, 0.12, -0.15), role="connected part").box("concrete", -0.3, 0.3, 0.02, 0.16, -0.3, -0.03)


def m_formwork(m):
    m.cut = (-1, 0, 0, 0.0)
    m.part("footing", "Footing", "The footing was poured first. The forms stand on it.", concept="aeco-01002",
           move=(0, -0.6, 0), role="support").box("concrete", -1.4, 1.4, -0.3, 0, -0.5, 0.5)
    m.part("wall", "Concrete wall", "The fresh concrete, poured between the two faces. It pushes outwards on the forms until it sets.",
           move=(0, 0, 0), role="work").box("concrete", -1.2, 1.2, 0, 2.4, -0.125, 0.125)
    ties = m.part("ties", "Form ties", "Steel rods through the wall from waler to waler. They hold the two faces at the right distance against the pressure of the concrete.",
                  move=(0, 0.9, 0), role="tie")
    for side, back in (("back", -1), ("front", 1)):
        zf = 0.125 * back
        m.part(f"face-{side}", f"Plywood face, {side}", "A sheet of plywood. Its inner side gives the wall its surface.",
               move=(0, 0, 0.4 * back), role="form face", side=side).box("wood", -1.2, 1.2, 0, 2.7, zf, zf + back * 0.02)
        studs = m.part(f"studs-{side}", f"Studs, {side}", "Upright timbers at 400 mm centres behind the plywood. They keep it flat.", move=(0, 0, 0.8 * back), role="form frame", side=side)
        for x in [-1.1 + 0.4 * i for i in range(6)]:
            studs.box("wood", x - 0.025, x + 0.025, 0, 2.7, zf + back * 0.02, zf + back * 0.12)
        walers = m.part(f"walers-{side}", f"Walers, {side}", "Horizontal steel members across the studs. They collect the pressure and pass it to the ties.",
                        move=(0, 0, 1.2 * back), role="form frame", side=side)
        for y in (0.4, 1.3, 2.2):
            walers.box("steel", -1.25, 1.25, y - 0.05, y + 0.05, zf + back * 0.12, zf + back * 0.2)
            for x in (-0.9, 0, 0.9):
                walers.box("steel", x - 0.06, x + 0.06, y - 0.06, y + 0.06, zf + back * 0.2, zf + back * 0.21)
                if back > 0:
                    ties.cyl("steel", (x, y, -0.4), (x, y, 0.4), 0.008, n=8, up=(1, 0, 0))


def m_rooftop_unit(m):
    m.part("roof", "Roof", "The roof deck that the unit stands on.", move=(0, -0.6, 0), role="support").box("concrete", -1.6, 1.6, -0.15, 0, -1.2, 1.2)
    m.part("curb", "Roof curb", "A raised frame, 350 mm high and flashed into the roofing. It carries the unit and keeps water out of the openings under it.",
           move=(0, -0.3, 0), role="support").box("galvanized", -1.1, 1.1, 0, 0.35, -0.75, 0.75)
    cab = m.part("cabinet", "Cabinet", "A weatherproof box. Inside are the compressor, the cooling coil, the heating section and the supply fan.", move=(0, 0, 0), role="casing")
    cab.box("paint", -1.15, 1.15, 0.35, 1.35, -0.8, 0.8)
    cab.box("paint", -1.0, -0.2, 0.5, 1.2, -0.82, -0.8)
    cab.bar("steel", (-0.6, 0.75, -0.84), (-0.6, 0.95, -0.84), 0.03, 0.03, up=(0, 0, 1))
    coil = m.part("condenser-coil", "Condenser coil", "Finned tubes behind louvres, on two sides. Here the unit gives the heat of the building to the outside air.",
                  move=(0.4, 0, 0.4), role="heat rejection")
    for i in range(7):
        y = 0.5 + 0.11 * i
        coil.box("dark", 0.3, 1.1, y, y + 0.03, 0.8, 0.82)
        coil.box("dark", 1.15, 1.17, y, y + 0.03, -0.75, 0.75)
    fans = m.part("condenser-fans", "Condenser fans", "Two fans on top. They draw outside air through the condenser coil and blow it upwards.", move=(0, 0.6, 0), role="heat rejection")
    for x in (0.45, 0.95):
        fans.cyl("paint", (x, 1.35, 0.3), (x, 1.5, 0.3), 0.24, n=16)
        fans.cyl("dark", (x, 1.5, 0.3), (x, 1.52, 0.3), 0.22, n=16)
    m.part("supply-duct", "Supply duct", "The duct that takes the cooled or heated air to the building. Many units connect downwards through the curb instead.",
           move=(-0.6, 0, 0), role="air path").box("galvanized", -1.6, -1.15, 0.5, 1.1, -0.3, 0.3)


def m_cooling_tower(m):
    m.cut = (0, 0, -1, 0.0)
    basin = m.part("basin", "Basin", "A tank at the bottom. The cooled water collects here and is pumped back to the chiller.", move=(0, -0.8, 0), role="water path")
    basin.solid("galvanized", cut(solid_box(-1.5, 1.5, 0, 0.6, -1.2, 1.2), solid_box(-1.44, 1.44, 0.06, 1, -1.14, 1.14)))
    basin.cyl("galvanized", (-1.5, 0.3, 0.6), (-1.9, 0.3, 0.6), 0.12, n=12)
    m.part("casing", "Casing", "The walls of the tower. They keep the water in and guide the air upwards.",
           move=(0, 0, 0), role="casing").solid("paint", cut(solid_box(-1.45, 1.45, 0.6, 3.0, -1.15, 1.15), solid_box(-1.4, 1.4, 0, 4, -1.1, 1.1),
                                                             solid_box(-1.3, 1.3, 0.7, 2.0, 1.0, 1.3)))
    louvres = m.part("louvres", "Air-intake louvres", "Sloping blades on the side. Air enters between them, and they keep splashing water in.", move=(0, 0, 0.8), role="air path")
    for i in range(5):
        y = 0.75 + 0.27 * i
        louvres.bar("dark", (-1.3, y, 1.16), (1.3, y, 1.16), 0.02, 0.2, up=(0, 0.5, 1))
    m.part("fill", "Fill", "A block of thin corrugated sheets. The warm water runs down over them in a film, and the rising air cools it by evaporation.",
           move=(0, 0, 0), role="heat exchange").box("dark", -1.38, 1.38, 1.2, 2.1, -1.08, 0.98)
    dist = m.part("distribution", "Hot-water distribution", "The warm water from the chiller comes in through this pipe and is spread over the top of the fill.", move=(0.5, 0.3, 0), role="water path")
    dist.cyl("galvanized", (-1.3, 2.6, 0), (1.9, 2.6, 0), 0.12, n=12)
    for z in (-0.7, 0.7):
        dist.cyl("galvanized", (0, 2.6, z), (0, 2.6, 0), 0.06, n=10)
    stack = m.part("fan-stack", "Fan stack", "A short flared cylinder on top, around the fan. It makes the fan work better and throws the damp air clear of the tower.",
                   move=(0, 0.8, 0), role="air path")
    stack.solid("paint", cut(solid(lambda s: s.cyl(None, (0, 3.0, 0), (0, 3.7, 0), 0.9, r1=1.0, n=24)), solid(lambda s: s.cyl(None, (0, 2.9, 0), (0, 3.8, 0), 0.86, r1=0.96, n=24))))
    fan = m.part("fan", "Fan", "A large slow fan. It draws the air up through the fill.", move=(0, 1.4, 0), role="air mover")
    fan.cyl("dark", (0, 3.4, 0), (0, 3.43, 0), 0.84, n=24)
    fan.cyl("steel", (0, 3.0, 0), (0, 3.9, 0), 0.06, n=8)


# ---- Models made of parts ----
def m_exterior_wall(m):
    """A wood-framed exterior wall with a window. x runs along the wall, y is up, the outside is +z."""
    L, H, sw, sd = 3.6, 2.7, 0.038, 0.14
    ox0, ox1, oy0, oy1 = 1.2, 2.4, 0.9, 2.1
    hole = solid_box(ox0, ox1, oy0, oy1, -1, 1)
    layer = lambda z0, z1: cut(solid_box(0, L, 0, H, z0, z1), hole)
    m.cut = (-1, 0, 0, 1.8)
    m.poster_pull = 1.0

    z = sd + 0.012 + 0.003
    boards, y = [], 0.0
    while y < H - 1e-9:
        top = min(y + 0.18, H)
        boards.append(solid(lambda s: s.extrude(None, [(y, z), (y, z + 0.018), (top, z + 0.006), (top, z)], "x", 0, L)))
        y += 0.15
    m.part("cladding", "Lap siding", "The exterior face. It sheds rain and takes sun and impact. Each board laps over the one below.",
           move=(0, 0, 1.05), side="exterior", role="face").solid("siding", cut(join(boards), hole))
    m.part("air-barrier", "Air and water barrier", "A membrane behind the cladding. It stops air and liquid water and lets vapor out.",
           concept="aeco-00797", move=(0, 0, 0.7), side="exterior", role="barrier").solid("membrane", layer(sd + 0.012, sd + 0.015))
    m.part("sheathing", "Sheathing", "Panels nailed to the frame. They brace the wall against racking and back the barrier.",
           concept="aeco-00790", move=(0, 0, 0.35), side="exterior", role="sheathing").solid("panel", layer(sd, sd + 0.012))

    y0, y1, hdr = sw, H - 2 * sw, oy1 + 0.235
    plates = m.part("plates", "Plates", "One bottom plate and a double top plate. They tie the studs together and pass their load to the floor.",
                    concept="aeco-00786", move=(0, 0, 0), side="core", role="frame")
    for a, b in ((0, sw), (H - sw, H), (H - 2 * sw, H - sw)):
        plates.box("lumber", 0, L, a, b, 0, sd)
    studs = m.part("studs", "Studs", "Vertical members at 400 mm centres. They carry the floors and the roof above and hold both faces.",
                   concept="aeco-00786", move=(0, 0, 0), side="core", role="frame")
    opening = m.part("opening-framing", "Opening framing", "King and jack studs, a header, a sill and cripple studs. They carry the load around the window.",
                     concept="aeco-00786", move=(0, 0, 0), side="core", role="frame")
    for i in range(10):
        a = min(round(i * 0.4, 3), L - sw)
        if ox0 - 2 * sw < a + sw and a < ox1 + 2 * sw:
            if ox0 < a < ox1 - sw:
                opening.box("lumber", a, a + sw, y0, oy0 - sw, 0, sd)
                opening.box("lumber", a, a + sw, hdr, y1, 0, sd)
            continue
        studs.box("lumber", a, a + sw, y0, y1, 0, sd)
    for jack, king in (((ox0 - sw, ox0), (ox0 - 2 * sw, ox0 - sw)), ((ox1, ox1 + sw), (ox1 + sw, ox1 + 2 * sw))):
        opening.box("lumber", *jack, y0, oy1, 0, sd)
        opening.box("lumber", *king, y0, y1, 0, sd)
    opening.box("lumber", ox0 - sw, ox1 + sw, oy1, hdr, 0, sd)
    opening.box("lumber", ox0, ox1, oy0 - sw, oy0, 0, sd)
    frame = solid(lambda s: [s.faces.extend(p.faces) for p in (plates, studs, opening)])
    m.part("insulation", "Cavity insulation", "Batts that fill the space between the studs and slow the flow of heat.",
           concept="aeco-00732", move=(0, 0, -0.35), side="core", role="infill").solid("insulation", cut(solid_box(0, L, 0, H, 0.004, sd - 0.004), frame, hole))
    m.part("vapor-retarder", "Vapor retarder", "A sheet on the warm side. It keeps indoor moisture out of the cavity.",
           concept="aeco-00796", move=(0, 0, -0.7), side="interior", role="barrier").solid("film", layer(-0.003, 0))
    m.part("gypsum-board", "Gypsum board", "The interior face. A finish surface that also gives fire resistance.",
           concept="aeco-00789", move=(0, 0, -1.05), side="interior", role="face").solid("gypsum", layer(-0.0155, -0.003))

    f, z0, z1, xm = 0.05, 0.05, 0.17, (ox0 + ox1) / 2
    window = m.part("window", "Window", "It sits in the framed opening. Its frame is sealed to the barrier on the outside.",
                    concept="aeco-00597", move=(0, 0, 1.5), side="core", role="opening")
    window.solid("paint", join([cut(solid_box(ox0, ox1, oy0, oy1, z0, z1), solid_box(ox0 + f, ox1 - f, oy0 + f, oy1 - f, -1, 1)),
                                solid_box(xm - f / 2, xm + f / 2, oy0 + f, oy1 - f, z0, z1)]))
    window.box("glass", ox0 + f, ox1 - f, oy0 + f, oy1 - f, 0.096, 0.12)


def m_superstructure(m):
    """A schematic steel frame of two storeys on its substructure: six columns on a 6 m grid."""
    xs, zs, top2, roof, slab = (-6, 0, 6), (-3, 3), 3.6, 7.2, 0.15
    m.cut = (0, 0, -1, 0.0)
    m.poster_pull = 0.5
    below = m.part("substructure", "Substructure", "Footings under the columns and a slab on grade. It takes the loads of the frame to the ground.",
                   concept="aeco-00456", move=(0, -2.5, 0), role="foundation", level="ground")
    columns = m.part("columns", "Columns", "Vertical members that run the full height. They carry the beams of each level down to the footings.",
                     concept="aeco-01009", move=(0, 0, 0), role="gravity frame", level="all")
    for x in xs:
        for z in zs:
            below.box("concrete", x - 0.9, x + 0.9, -1.2, -0.75, z - 0.9, z + 0.9)
            below.box("concrete", x - 0.3, x + 0.3, -0.75, -0.15, z - 0.3, z + 0.3)
            columns.i_member("steel", (x, 0, z), (x, roof - slab, z), 0.3, 0.3, 0.02, 0.012)
    below.box("concrete", -6.6, 6.6, -0.15, 0, -3.6, 3.6)
    girders = m.part("girders", "Girders", "The main beams, from column to column. They collect the load of the smaller beams.",
                     concept="aeco-01008", move=(0, 1.5, 0), role="gravity frame", level="all")
    beams = m.part("beams", "Beams", "Smaller beams that span between the girders at 3 m centres and carry the slab.",
                   concept="aeco-01008", move=(0, 1.5, 0), role="gravity frame", level="all")
    for y in (top2 - slab, roof - slab):
        for z in zs:
            for x0, x1 in ((-6, 0), (0, 6)):
                girders.i_member("steel", (x0 + 0.15, y - 0.25, z), (x1 - 0.15, y - 0.25, z), 0.5, 0.2, 0.016, 0.01)
        for x in (-6, -3, 0, 3, 6):
            near = 0.15 if x in xs else 0.1
            beams.i_member("steel", (x, y - 0.175, -3 + near), (x, y - 0.175, 3 - near), 0.35, 0.17, 0.012, 0.008)
    plate = lambda y: solid_box(-6.3, 6.3, y - slab, y, -3.3, 3.3)
    m.part("floor-slab", "Floor slab", "The concrete plate of the upper floor. The opening is for a stair.",
           concept="aeco-01012", move=(0, 3.0, 0), role="floor plate", level="level 2").solid("concrete", cut(plate(top2), solid_box(3.5, 5.5, 0, 9, -2.4, 0.6)))
    m.part("roof-slab", "Roof slab", "The concrete plate at the top. It carries the roof covering and ties the frame together.",
           concept="aeco-00592", move=(0, 3.0, 0), role="floor plate", level="roof").solid("concrete", plate(roof))
    walls = m.part("shear-walls", "Shear walls", "Two concrete walls, one in each direction. They resist wind and earthquake loads, which the frame alone does not.",
                   concept="aeco-01017", move=(-3.0, 0, -4.0), role="lateral system", level="all")
    walls.box("concrete", -6.125, -5.875, 0, roof - slab, -2.85, 2.85)
    walls.box("concrete", -5.85, -0.15, 0, roof - slab, -3.125, -2.875)


@blender("water_closet")
def m_water_closet(m):
    """A floor-mounted water closet. The shapes are in scripts/blender/water_closet.py."""
    m.cut = (-1, 0, 0, 0.0)
    m.part("body", "Bowl and pedestal", "One piece of vitreous china: the bowl, the pedestal that carries it and the deck the tank sits on.",
           move=(0, 0, 0), role="shell")
    m.part("seat", "Seat", "A ring on the rim of the bowl, hinged at the back.", move=(0, 0.25, 0), role="cover")
    m.part("tank", "Tank", "It stores the water for one flush above the bowl, so that gravity can release it fast.", move=(0, 0, -0.2), role="shell")
    m.part("tank-lid", "Tank lid", "It closes the tank and carries the flush button.", move=(0, 0.3, -0.2), role="cover")
    m.part("button", "Flush button", "It opens the flush valve at the bottom of the tank.", move=(0, 0.42, -0.2), role="control")
    m.part("trapway", "Trapway", "The bent passage from the bowl to the drain. It rises over a weir before it drops to the floor outlet.",
           move=(0, 0, 0), role="passage")
    m.part("water", "Water seal", "Water that stays in the bowl and the first bend, up to the weir. It keeps sewer gas out of the room.",
           move=(0, 0, 0), role="seal")


# ---- Batch 3, group 1: elements and products ----
def frame_ring(x0, x1, y0, y1, z0, z1, t):
    """A rectangular frame in the xy plane: a box with its middle cut out, t wide all round."""
    return cut(solid_box(x0, x1, y0, y1, z0, z1), solid_box(x0 + t, x1 - t, y0 + t, y1 - t, z0 - 1, z1 + 1))


def arc_block(mat_part, mat, r0, r1, a0, a1, x0, x1, n=10):
    """A piece of a ring around the x axis, from angle a0 to a1 in degrees, measured from the top."""
    rings = []
    for i in range(n + 1):
        a = math.radians(a0 + (a1 - a0) * i / n)
        s, c = math.sin(a), math.cos(a)
        rings.append([(x0, r0 * c, r0 * s), (x1, r0 * c, r0 * s), (x1, r1 * c, r1 * s), (x0, r1 * c, r1 * s)])
    mat_part.mesh(mat, *loft_mesh(rings))


def m_mat_foundation(m):
    m.cut = (0, 0, -1, 0.0)
    m.part("mat", "Mat", "One thick slab of reinforced concrete under the whole building, here 800 mm. It spreads every column and wall load over the soil.",
           move=(0, -0.8, 0), role="foundation").box("concrete", -4, 4, 0, 0.8, -3, 3)
    cols = m.part("columns", "Columns", "The feet of the columns. All of them stand on the same mat.", concept="aeco-01009", move=(0, 0.8, 0), role="load")
    for x in (-3, 0, 3):
        for z in (-2, 2):
            cols.box("concrete", x - 0.25, x + 0.25, 0.8, 2.0, z - 0.25, z + 0.25)
    m.part("core-wall", "Wall", "A wall that also bears on the mat.", concept="aeco-01010",
           move=(0, 0.8, 0), role="load").box("concrete", -1.5, 1.5, 0.8, 2.0, -0.125, 0.125)


def m_grade_beam(m):
    m.cut = (-1, 0, 0, 0.0)
    piles = m.part("piles", "Piles", "The piles under each cap.", concept="aeco-01005", move=(0, -1.0, 0), role="support")
    caps = m.part("pile-caps", "Pile caps", "The two caps that the beam ties together.", concept="aeco-01007", move=(0, -0.5, 0), role="support")
    for x in (-3, 3):
        caps.box("concrete", x - 0.7, x + 0.7, 0, 0.7, -0.7, 0.7)
        for dx in (-0.35, 0.35):
            for z in (-0.35, 0.35):
                piles.cyl("concrete", (x + dx, -1.2, z), (x + dx, 0, z), 0.15, n=12)
    m.part("grade-beam", "Grade beam", "A concrete beam at ground level from cap to cap. It carries the wall, and it stops the caps from moving apart.",
           move=(0, 0, 0), role="beam").box("concrete", -2.3, 2.3, 0.1, 0.7, -0.2, 0.2)
    m.part("wall", "Wall", "The wall that the beam carries.", concept="aeco-01010", move=(0, 0.6, 0), role="load").box("brick", -3.0, 3.0, 0.7, 1.7, -0.1, 0.1)


def m_drilled_shaft(m):
    m.cut = (0, 0, -1, 0.0)
    m.part("shaft", "Shaft", "Concrete cast in a hole bored 1.2 m wide. It carries a heavy column load down through weak soil.",
           move=(0, 0, 0), role="member").cyl("concrete", (0, -6, 0), (0, 0, 0), 0.6, n=24)
    m.part("rock-socket", "Rock socket", "The bottom of the shaft, bored a little narrower into rock. Here the load passes into the rock.",
           move=(0, -1.2, 0), role="tip").cyl("concrete", (0, -8, 0), (0, -6, 0), 0.5, n=24)
    cage = m.part("reinforcing-cage", "Reinforcing cage", "Vertical bars tied to hoops. The cage is lowered into the hole before the concrete is placed.",
                  concept="aeco-00784", move=(0, 2.5, 0), role="reinforcement")
    for i in range(8):
        a = math.pi / 4 * i
        cage.cyl("steel", (0.42 * math.cos(a), -7.6, 0.42 * math.sin(a)), (0.42 * math.cos(a), 0.6, 0.42 * math.sin(a)), 0.02, n=6)
    for y in (-7.2, -5.6, -4.0, -2.4, -0.8):
        cage.tube("steel", [(0.44 * math.cos(math.pi / 8 * i), y, 0.44 * math.sin(math.pi / 8 * i)) for i in range(17)], 0.012, n=6)
    m.part("column", "Column", "The column that the shaft carries. Often one shaft carries one column, with no cap.", concept="aeco-01009",
           move=(0, 3.5, 0), role="load").box("concrete", -0.35, 0.35, 0, 1.2, -0.35, 0.35)


def m_helical_pile(m):
    m.part("shaft", "Shaft", "A round steel tube, 90 mm across. A machine turns it, and it screws itself into the ground.",
           move=(0, 0, 0), role="member").cyl("galvanized", (0, -3.0, 0), (0, 0, 0), 0.045, n=12)
    helix = m.part("helices", "Helix plates", "Steel plates shaped like one turn of a screw. They pull the pile into the ground, and afterwards they bear on the soil, for loads that push down or pull up.",
                   move=(0.5, 0, 0), role="bearing")
    for y0, r in ((-2.8, 0.13), (-2.2, 0.16), (-1.5, 0.19)):
        rings = []
        for i in range(25):
            a, y = 2 * math.pi * i / 24, y0 + 0.09 * i / 24
            c, s = math.cos(a), math.sin(a)
            rings.append([(0.045 * c, y, 0.045 * s), (r * c, y, r * s), (r * c, y + 0.012, r * s), (0.045 * c, y + 0.012, 0.045 * s)])
        helix.mesh("galvanized", *loft_mesh(rings))
    m.part("tip", "Pilot point", "A point on the end. It keeps the pile on line as it starts.",
           move=(0, -0.5, 0), role="tip").cyl("galvanized", (0, -3.0, 0), (0, -3.15, 0), 0.045, r1=0.005, n=12)
    m.part("bracket", "Pile cap plate", "A plate on the head of the pile. The foundation is cast over it or bolted to it.",
           move=(0, 0.5, 0), role="connection").box("steel", -0.12, 0.12, 0, 0.02, -0.12, 0.12)


def m_basement_wall(m):
    m.cut = (0, 0, 1, 0.75)
    m.part("footing", "Footing", "The strip footing under the wall.", concept="aeco-01002", move=(0, -0.7, 0), role="foundation").box("concrete", -0.5, 0.5, 0, 0.3, -1.5, 1.5)
    m.part("wall", "Wall", "A concrete wall, 300 mm thick. Soil pushes on it from outside; the floors at its top and bottom hold it in place.",
           move=(0, 0, 0), role="wall").box("concrete", -0.15, 0.15, 0.3, 3.3, -1.5, 1.5)
    m.part("waterproofing", "Waterproofing", "A membrane on the outside face. It keeps ground water out of the wall.", concept="aeco-00795",
           move=(0.5, 0, 0), role="barrier", side="exterior").box("dark", 0.15, 0.158, 0.3, 3.1, -1.5, 1.5)
    m.part("drain", "Footing drain", "A perforated pipe beside the footing. It leads water away, so that no water pressure builds up against the wall.",
           move=(0.9, -0.3, 0), role="drainage", side="exterior").cyl("plastic", (0.65, 0.2, -1.5), (0.65, 0.2, 1.5), 0.06, n=12)
    m.part("backfill", "Backfill", "The soil placed back against the wall. Only half of it is drawn.",
           move=(1.4, 0, 0), role="retained soil", side="exterior").box("gravel", 0.158, 1.6, 0.3, 3.0, -1.5, 0)
    m.part("basement-slab", "Basement slab", "The floor of the basement. It props the foot of the wall.", concept="aeco-00587",
           move=(-0.8, -0.3, 0), role="floor", side="interior").box("concrete", -2.2, -0.15, 0.3, 0.45, -1.5, 1.5)
    m.part("floor-slab", "Floor slab", "The ground floor. It props the top of the wall.", concept="aeco-01012",
           move=(-0.6, 0.8, 0), role="floor", side="interior").box("concrete", -2.2, 0.15, 3.3, 3.5, -1.5, 1.5)


def m_structural_connection(m):
    m.part("column", "Column", "A piece of the column. The connection is made to its flange.", concept="aeco-01009",
           move=(-0.4, 0, 0), role="supporting member").i_member("steel", (0, 0, 0), (0, 1.2, 0), 0.3, 0.3, 0.02, 0.012)
    m.part("beam", "Beam", "The end of the beam. Three holes in its web take the bolts.", concept="aeco-01008",
           move=(0.4, 0, 0), role="supported member").i_member("steel", (0.165, 0.6, 0), (1.1, 0.6, 0), 0.4, 0.18, 0.013, 0.008)
    m.part("shear-plate", "Shear plate", "A plate welded to the column in the shop. On site the beam web is bolted to it. It passes the weight on the beam into the column.",
           move=(0, 0, 0.3), role="connecting part").box("steel", 0.15, 0.29, 0.45, 0.75, 0.004, 0.016)
    bolts = m.part("bolts", "Bolts", "Three bolts through the plate and the beam web.", concept="aeco-01069", move=(0, 0, 0.7), role="fastener")
    for y in (0.5, 0.6, 0.7):
        bolts.cyl("steel", (0.23, y, -0.03), (0.23, y, 0.016), 0.011, n=10)
        bolts.hex_prism("steel", (0.23, y, 0.016), 0.018, 0.014, axis="z")
        bolts.hex_prism("steel", (0.23, y, -0.022), 0.018, 0.018, axis="z")


def m_rafter(m):
    rafters = m.part("rafters", "Rafters", "Sloping timbers in pairs, at 600 mm centres. Each runs from the ridge down to the wall and carries the roof deck.",
                     move=(0, 0.5, 0), role="roof member")
    joists = m.part("ceiling-joists", "Ceiling joists", "A joist ties the feet of each pair of rafters together, so that they do not push the walls outwards.",
                    concept="aeco-01013", move=(0, -0.3, 0), role="tie")
    for z in (-0.9, -0.3, 0.3, 0.9):
        rafters.bar("wood", (-2.3, 0.05, z), (0, 1.6, z), 0.04, 0.14)
        rafters.bar("wood", (2.3, 0.05, z), (0, 1.6, z), 0.04, 0.14)
        joists.box("wood", -2.1, 2.1, 0.04, 0.18, z + 0.02, z + 0.06)
    m.part("ridge-board", "Ridge board", "A board along the top. The heads of the rafters meet against it.",
           move=(0, 1.0, 0), role="ridge").box("wood", -0.02, 0.02, 1.45, 1.7, -1.0, 1.0)
    plates = m.part("wall-plates", "Wall plates", "A timber on top of each wall. The rafters and joists sit on it.", move=(0, -0.7, 0), role="bearing")
    for x in (-2.1, 2.1):
        plates.box("wood", x - 0.07, x + 0.07, 0, 0.04, -1.0, 1.0)


def m_purlin(m):
    frames = m.part("frames", "Roof frames", "Two sloping steel rafters of the main frames, 3 m apart.", concept="aeco-01015", move=(0, -0.5, 0), role="support")
    for z in (-1.5, 1.5):
        frames.i_member("steel", (-2.5, 0, z), (2.5, 0.9, z), 0.3, 0.15, 0.011, 0.007)
    purlins = m.part("purlins", "Purlins", "Light steel members that run across the frames, at about 1.2 m centres. The roof sheeting is fixed to them.", move=(0, 0, 0), role="roof member")
    for i in range(5):
        x = -2.3 + 1.15 * i
        y = 0.45 + 0.18 * x + 0.16
        purlins.sweep("galvanized", [(u, v + 0.1) for u, v in c_profile(0.2, 0.065, 0.004)], (x, y, -1.8), (x, y, 1.8), up=(-0.18, 1, 0))
    sheet = m.part("sheeting", "Roof sheeting", "Profiled metal sheets on the purlins. Only half of the roof is covered here, so that the purlins show.", move=(0, 0.6, 0), role="covering")
    top = []
    for i in range(12):
        z = -1.8 + 0.3 * i
        top += [(z, 0.0), (z + 0.1, 0.0), (z + 0.14, 0.035), (z + 0.26, 0.035), (z + 0.3, 0.0)]
    prof = top + [(z, y - 0.006) for z, y in reversed(top)]
    at = lambda x: (x, 0.45 + 0.18 * x + 0.27, 0)
    sheet.sweep("galvanized", prof, at(-2.45), at(0.0), up=(-0.18, 1, 0))


def m_movement_joint(m):
    m.cut = (0, 0, -1, 0.0)
    m.part("slab-a", "Slab, one side", "The floor slab on one side of the joint.", concept="aeco-01012", move=(-0.3, 0, 0), role="structure").box("concrete", -1.2, -0.02, 0, 0.25, -0.8, 0.8)
    m.part("slab-b", "Slab, other side", "The slab on the other side. A gap of 40 mm lets the two move without touching.", concept="aeco-01012",
           move=(0.3, 0, 0), role="structure").box("concrete", 0.02, 1.2, 0, 0.25, -0.8, 0.8)
    m.part("filler", "Joint filler", "A soft strip in the gap. It can be squeezed, and it backs the sealant.", move=(0, -0.3, 0), role="filler").box("insulation", -0.02, 0.02, 0.0, 0.2, -0.8, 0.8)
    m.part("sealant", "Sealant", "An elastic bead across the top of the gap. It stretches and squeezes as the gap changes, and keeps water and dirt out.", concept="aeco-00798",
           move=(0, 0.2, 0), role="seal").box("dark", -0.02, 0.02, 0.2, 0.235, -0.8, 0.8)
    m.part("cover-plate", "Cover plate", "A metal plate over the joint, fixed on one side only, so that it slides on the other. People and wheels cross on it.",
           move=(0, 0.5, 0), role="cover").box("aluminium", -0.1, 0.1, 0.25, 0.258, -0.8, 0)


def m_mullion(m):
    m.cut = (0, -1, 0, 0.6)
    h = 1.2
    body = m.part("mullion", "Mullion", "A hollow aluminium box, 60 by 150 mm. It stands inside the building, behind the glass, and carries the wind load on the glass to the floors.",
                  move=(0, 0, -0.25), role="frame", side="interior")
    body.solid("aluminium", cut(solid_box(-0.03, 0.03, 0, h, -0.15, 0), solid_box(-0.026, 0.026, -1, 2, -0.146, -0.004)))
    body.box("aluminium", -0.006, 0.006, 0, h, 0, 0.036)
    gaskets = m.part("gaskets", "Gaskets", "Rubber strips on both sides of the glass. They seal it and let it move a little.", move=(0, 0, -0.1), role="seal")
    for sx in (-1, 1):
        for z0, z1 in ((0, 0.008), (0.032, 0.04)):
            gaskets.box("dark", min(sx * 0.012, sx * 0.03), max(sx * 0.012, sx * 0.03), 0, h, z0, z1)
    for sx, side in ((-1, "left"), (1, "right")):
        m.part(f"glass-{side}", f"Glass, {side}", "The edge of an insulating glass unit. It is clamped between the mullion and the pressure plate.", concept="aeco-01023",
               move=(sx * 0.15, 0, 0), role="infill", side=side).box("glass", min(sx * 0.012, sx * 0.4), max(sx * 0.012, sx * 0.4), 0, h, 0.008, 0.032)
    m.part("pressure-plate", "Pressure plate", "A flat bar screwed to the mullion from outside. It clamps the glass on both sides.",
           move=(0, 0, 0.15), role="clamp", side="exterior").box("aluminium", -0.03, 0.03, 0, h, 0.04, 0.046)
    m.part("cover-cap", "Cover cap", "A cap that snaps over the pressure plate and hides the screws. It is what one sees from outside.",
           move=(0, 0, 0.3), role="trim", side="exterior").solid("aluminium", cut(solid_box(-0.03, 0.03, 0, h, 0.046, 0.066), solid_box(-0.027, 0.027, -1, 2, 0.04, 0.063)))


def m_curtain_wall_panel(m):
    m.part("vision-glass", "Vision panel", "An insulating glass unit that people look through. It fills the frame at each storey.", concept="aeco-00802",
           move=(0, 0.3, 0), role="infill", kind="vision").box("glass", -0.7, 0.7, 0.9, 2.7, 0, 0.028)
    m.part("spandrel-glass", "Spandrel glass", "Opaque glass at the floor line. From outside it looks like the rest of the wall.",
           move=(0, -0.3, 0.3), role="infill", kind="spandrel", side="exterior").box("dark", -0.7, 0.7, 0, 0.8, 0.02, 0.028)
    m.part("insulation", "Insulation", "Mineral wool behind the spandrel glass.", concept="aeco-00791",
           move=(0, -0.3, 0), role="insulation", kind="spandrel").box("insulation", -0.68, 0.68, 0.02, 0.78, -0.1, 0.0)
    m.part("back-pan", "Back pan", "A metal tray on the room side. It holds the insulation and stops room air from reaching the cold glass.",
           move=(0, -0.3, -0.3), role="barrier", kind="spandrel", side="interior").solid("galvanized", cut(solid_box(-0.7, 0.7, 0, 0.8, -0.104, 0.0), solid_box(-0.698, 0.698, 0.002, 0.798, -0.102, 1)))


def m_roof_covering(m):
    m.part("deck", "Roof deck", "The structure that the covering lies on.", concept="aeco-00592", move=(0, -0.5, 0), role="support", order="1").box("concrete", -1.6, 1.6, 0, 0.15, -1.2, 1.2)
    m.part("vapor-retarder", "Vapor retarder", "A sheet on the deck. It keeps damp room air out of the insulation.", concept="aeco-00796",
           move=(0, -0.25, 0), role="layer", order="2").box("film", -1.6, 1.25, 0.15, 0.155, -1.2, 1.2)
    m.part("insulation", "Insulation", "Rigid boards, here 150 mm. They keep the heat in.", concept="aeco-00791",
           move=(0, 0, 0), role="layer", order="3").box("insulation", -1.6, 0.9, 0.155, 0.305, -1.2, 1.2)
    m.part("cover-board", "Cover board", "A thin hard board on the insulation. It protects the foam from feet and hail and gives the membrane a firm base.",
           move=(0, 0.25, 0), role="layer", order="4").box("gypsum", -1.6, 0.55, 0.305, 0.318, -1.2, 1.2)
    m.part("membrane", "Roofing membrane", "The top sheet. It is what keeps the water out.", concept="aeco-00794",
           move=(0, 0.5, 0), role="layer", order="5").box("membrane", -1.6, 0.2, 0.318, 0.323, -1.2, 1.2)
    m.part("parapet", "Parapet", "A low wall at the roof edge.", move=(-0.5, 0, 0), role="edge").box("concrete", -1.8, -1.6, 0, 0.75, -1.2, 1.2)
    m.part("coping", "Metal coping", "A sheet-metal cap on the parapet. It sheds water back onto the roof and covers the top of the membrane.",
           move=(-0.5, 0.5, 0), role="flashing").extrude("galvanized", [(-1.83, 0.66), (-1.83, 0.77), (-1.57, 0.79), (-1.57, 0.68), (-1.575, 0.68), (-1.575, 0.782), (-1.825, 0.765), (-1.825, 0.66)], "z", -1.2, 1.2)


def m_interior_door(m):
    m.part("wall", "Partition", "The wall around the opening.", concept="aeco-00602", move=(0, 0, -0.5), role="surround").solid(
        "gypsum", cut(solid_box(-1.1, 1.1, 0, 2.6, 0.01, 0.11), solid_box(-0.5, 0.5, -1, 2.15, -1, 1)))
    frame = m.part("frame", "Frame", "Two jambs and a head, fixed in the opening. The leaf closes against the stop.", concept="aeco-00800", move=(0, 0, 0), role="frame")
    frame.solid("paint", cut(solid_box(-0.5, 0.5, 0, 2.15, 0, 0.12), solid_box(-0.45, 0.45, -1, 2.1, -1, 1)))
    m.part("leaf", "Leaf", "A solid-core wood door, 900 by 2,100 mm. A fire-rated door looks the same and carries a label on its hinge edge.", concept="aeco-00799",
           move=(0, 0, 0.5), role="leaf").box("wood", -0.447, 0.447, 0.008, 2.097, 0.07, 0.115)
    hinges = m.part("hinges", "Hinges", "Three hinges on one jamb.", concept="aeco-00739", move=(-0.4, 0, 0.5), role="hardware")
    for y in (0.25, 1.05, 1.85):
        hinges.cyl("steel", (-0.45, y, 0.122), (-0.45, y + 0.1, 0.122), 0.008, n=8)
    lock = m.part("lockset", "Lockset", "A lever on each side and a latch in the edge of the leaf.", concept="aeco-00803", move=(0.3, 0, 0.9), role="hardware")
    for z, out in ((0.07, 0.02), (0.115, 0.165)):
        lock.cyl("steel", (0.37, 1.0, z), (0.37, 1.0, out), 0.012, n=8, up=(1, 0, 0))
        lock.cyl("steel", (0.37, 1.0, out), (0.25, 1.0, out), 0.01, n=8)
    closer = m.part("closer", "Door closer", "A spring and damper at the head. It shuts the door after each use, which a fire door must do by itself.", move=(0, 0.4, 0.9), role="hardware")
    closer.box("steel", 0.0, 0.3, 1.98, 2.05, 0.115, 0.16)
    closer.bar("steel", (0.15, 2.07, 0.14), (-0.2, 2.12, 0.125), 0.02, 0.008)


def m_ceiling(m):
    m.part("structure", "Floor above", "The slab that the ceiling hangs from.", concept="aeco-01012", move=(0, 0.6, 0), role="support").box("concrete", -1.3, 1.3, 0.9, 1.05, -1.3, 1.3)
    hang = m.part("hangers", "Hanger wires", "Wires from the slab to the main runners. They carry the whole ceiling.", move=(0, 0.3, 0), role="suspension")
    mains = m.part("main-runners", "Main runners", "T-shaped metal bars at 1,200 mm centres, hung from the wires.", move=(0, 0, 0), role="grid")
    tees = m.part("cross-tees", "Cross tees", "Shorter T bars that click into the main runners and make a grid of 600 mm squares.", move=(0, 0, 0), role="grid")
    t_prof = lambda: [(-0.012, 0), (0.012, 0), (0.012, 0.002), (0.001, 0.002), (0.001, 0.038), (-0.001, 0.038), (-0.001, 0.002), (-0.012, 0.002)]
    for z in (-0.6, 0.6):
        mains.extrude("galvanized", swap([(u + z, v) for u, v in t_prof()]), "x", -1.2, 1.2)
        for x in (-0.9, 0.3):
            hang.cyl("steel", (x, 0.038, z), (x, 0.9, z), 0.003, n=6)
    for x in (-1.2, -0.6, 0, 0.6, 1.2):
        tees.extrude("galvanized", [(u + x, v) for u, v in t_prof()], "z", -1.2, 1.2)
    for z in (-1.2, 0, 1.2):
        tees.extrude("galvanized", swap([(u + z, v) for u, v in t_prof()]), "x", -1.2, 1.2)
    tiles = m.part("tiles", "Ceiling tiles", "Light panels that lie in the grid. Each lifts out, to reach the pipes, ducts and cables above. Some are left out here.",
                   concept="aeco-00805", move=(0, -0.4, 0), role="infill")
    for i in range(4):
        for j in range(4):
            if (i, j) in ((3, 3), (2, 3), (3, 2)):
                continue
            x, z = -1.2 + 0.6 * i, -1.2 + 0.6 * j
            tiles.box("gypsum", x + 0.014, x + 0.586, 0.002, 0.018, z + 0.014, z + 0.586)


def m_interior_glazing(m):
    m.part("head-track", "Head track", "A channel fixed to the ceiling. It holds the top of the glass.", move=(0, 0.4, 0), role="frame").box("aluminium", -1.8, 1.8, 2.66, 2.7, -0.02, 0.02)
    m.part("floor-track", "Floor track", "A channel fixed to the floor. The glass stands in it.", move=(0, -0.4, 0), role="frame").box("aluminium", -1.8, 0.0, 0, 0.04, -0.02, 0.02)
    panes = m.part("glass-panels", "Glass panels", "Sheets of toughened glass from floor to ceiling, with thin joints and no posts between them.", move=(0, 0, 0), role="infill")
    for x0, x1 in ((-1.8, -0.905), (-0.895, 0.0), (0.92, 1.8)):
        panes.box("glass", x0, x1, 0.04, 2.66, -0.006, 0.006)
    m.part("door", "Glass door", "A door of the same glass, on pivots at the floor and at the head.", move=(0, 0, 0.5), role="leaf").box("glass", 0.01, 0.91, 0.01, 2.2, -0.006, 0.006)
    m.part("transom", "Transom panel", "A fixed pane over the door.", move=(0, 0.2, 0), role="infill").box("glass", 0.01, 0.91, 2.21, 2.66, -0.006, 0.006)
    hw = m.part("door-hardware", "Door hardware", "A pull handle on each face, and patch fittings at the corners that hold the pivots.", concept="aeco-00739", move=(0, 0, 1.0), role="hardware")
    for z in (-0.04, 0.04):
        hw.cyl("steel", (0.8, 0.9, z), (0.8, 1.3, z), 0.012, n=8)
    for y in (0.01, 2.14):
        hw.box("steel", 0.01, 0.17, y, y + 0.06, -0.012, 0.012)


def m_sidewalk(m):
    m.part("base", "Gravel base", "Compacted gravel under the slabs. It drains, and it gives an even support.", concept="aeco-00785",
           move=(0, -0.4, 0), role="base").box("gravel", -2.4, 2.4, 0, 0.1, -0.75, 0.9)
    slabs = m.part("slabs", "Concrete slabs", "Panels of concrete 100 mm thick. The surface is brushed, so that it is not slippery when wet.", move=(0, 0, 0), role="walking surface")
    for i in range(3):
        x = -2.4 + 1.6 * i
        slabs.box("concrete", x + 0.005, x + 1.595, 0.1, 0.2, -0.75, 0.75)
    m.part("joints", "Joints", "A joint every 1.5 m or so. The concrete cracks there, in a straight line, and not at random.",
           move=(0, 0.4, 0), role="joint").extrude("dark", [(-0.805, 0.17), (-0.795, 0.17), (-0.795, 0.2), (-0.805, 0.2)], "z", -0.75, 0.75)
    m.parts[-1].extrude("dark", [(0.795, 0.17), (0.805, 0.17), (0.805, 0.2), (0.795, 0.2)], "z", -0.75, 0.75)
    m.part("curb", "Curb", "The edge between the sidewalk and the road.", concept="aeco-01026", move=(0, 0, 0.5), role="edge").box("concrete", -2.4, 2.4, 0, 0.2, 0.75, 0.9)
    m.part("road", "Road", "The road surface, 150 mm lower.", move=(0, -0.2, 1.0), role="surround").box("asphalt", -2.4, 2.4, 0, 0.05, 0.9, 1.6)


def m_bridge_bearing(m):
    m.cut = (0, 0, -1, 0.0)
    m.part("pier-seat", "Bearing seat", "The top of the pier or abutment.", concept="aeco-01033", move=(0, -0.3, 0), role="support").box("concrete", -0.6, 0.6, -0.4, 0, -0.5, 0.5)
    m.part("masonry-plate", "Masonry plate", "A steel plate on the concrete, held by anchor bolts. The pad sits on it.", move=(0, -0.12, 0), role="plate").box("steel", -0.35, 0.35, 0, 0.025, -0.3, 0.3)
    rubber = m.part("elastomer", "Elastomer layers", "Layers of rubber. They squash very little under the weight, but shear sideways easily, so the span can grow and shrink with heat and its end can rotate.",
                    move=(0, 0, 0), role="bearing")
    shims = m.part("steel-shims", "Steel shims", "Thin steel plates bonded between the rubber layers. They stop the rubber from bulging under load.", move=(0, 0, 0.6), role="reinforcement")
    y = 0.025
    for i in range(4):
        rubber.box("dark", -0.25, 0.25, y, y + 0.02, -0.2, 0.2)
        y += 0.02
        if i < 3:
            shims.box("steel", -0.24, 0.24, y, y + 0.004, -0.19, 0.19)
            y += 0.004
    m.part("sole-plate", "Sole plate", "A steel plate fixed under the girder. It bears on the pad.", move=(0, 0.12, 0), role="plate").box("steel", -0.3, 0.3, y, y + 0.025, -0.25, 0.25)
    m.part("girder", "Girder", "The end of the bridge girder.", concept="aeco-01030",
           move=(0, 0.35, 0), role="load").i_member("steel", (-0.7, y + 0.025 + 0.35, 0), (0.7, y + 0.025 + 0.35, 0), 0.7, 0.4, 0.03, 0.016)


def m_bridge_deck(m):
    m.cut = (-1, 0, 0, 0.0)
    girders = m.part("girders", "Girders", "The beams of the span. The deck lies on them.", concept="aeco-01030", move=(0, -0.8, 0), role="support")
    for z in (-2.4, 0, 2.4):
        girders.i_member("steel", (-3, 0, z), (3, 0, z), 1.2, 0.4, 0.03, 0.015)
    m.part("deck-slab", "Deck slab", "A concrete slab, 220 mm thick, thicker over each girder. It takes the wheel loads and spreads them to the girders.",
           move=(0, 0, 0), role="deck").extrude("concrete", swap([(-4.0, 0.68), (-2.7, 0.68), (-2.6, 0.6), (-2.2, 0.6), (-2.1, 0.68), (-0.3, 0.68), (-0.2, 0.6), (0.2, 0.6), (0.3, 0.68),
                                                                  (2.1, 0.68), (2.2, 0.6), (2.6, 0.6), (2.7, 0.68), (4.0, 0.68), (4.0, 0.9), (-4.0, 0.9)]), "x", -3, 3)
    m.part("wearing-surface", "Wearing surface", "A layer of asphalt that traffic runs on. It protects the slab and can be renewed.",
           move=(0, 0.5, 0), role="surface").box("asphalt", -3, 3, 0.9, 0.96, -3.6, 3.6)
    barriers = m.part("barriers", "Barriers", "A concrete barrier at each edge.", concept="aeco-00665", move=(0, 1.0, 0), role="edge protection")
    for s in (-1, 1):
        barriers.extrude("concrete", swap([(s * 3.6, 0.9), (s * 4.0, 0.9), (s * 4.0, 1.75), (s * 3.85, 1.75), (s * 3.75, 1.2)]), "x", -3, 3)


def m_tunnel_lining(m):
    r0, r1 = 2.7, 3.0
    seg = m.part("segments", "Segments", "Five precast concrete segments of one ring. A machine sets them one by one behind the tunnel boring machine.", move=(-0.6, 0, 0), role="lining")
    for i in range(5):
        a0 = 20 + 64 * i
        arc_block(seg, "concrete", r0, r1, a0 + 0.6, a0 + 63.4, 0, 1.5)
    key = m.part("key-segment", "Key segment", "The last, smaller piece. It is pushed in at the top and locks the ring.", move=(-0.6, 1.2, 0), role="lining")
    arc_block(key, "concrete", r0, r1, -19.4, 19.4, 0, 1.5, n=6)
    nxt = m.part("next-rings", "Next rings", "Two more rings. Each is turned against the one before, so that the joints do not line up.", move=(0.6, 0, 0), role="lining")
    for k in (1, 2):
        for i in range(6):
            a0 = 32 * k + 60 * i
            arc_block(nxt, "concrete", r0, r1, a0 + 0.6, a0 + 59.4, 1.52 * k, 1.52 * k + 1.5)
    m.part("roadway", "Roadway slab", "A slab across the bottom of the tube. The road or the track is built on it.",
           move=(0, -0.8, 0), role="fit-out").extrude("concrete", swap([(-1.95, -1.9), (1.95, -1.9), (1.95, -1.7), (-1.95, -1.7)]), "x", 0, 4.54)


def m_road_pavement(m):
    layers = (("subgrade", "Subgrade", "The natural ground, shaped and compacted. Everything else rests on it.", "gravel", 0.0, 0.25, None, 3.0),
              ("subbase", "Subbase", "A layer of coarse gravel. It drains and keeps frost from lifting the road.", "gravel", 0.25, 0.5, "aeco-00785", 2.3),
              ("base-course", "Base course", "Crushed stone, well compacted. It carries most of the load.", "concrete", 0.5, 0.7, "aeco-00785", 1.6),
              ("binder-course", "Binder course", "A layer of asphalt with larger stones. It spreads the wheel loads into the base.", "asphalt", 0.7, 0.78, None, 0.9),
              ("surface-course", "Surface course", "The top layer of asphalt, smooth and skid-resistant. It is the part that wears and is replaced.", "asphalt", 0.78, 0.82, None, 0.2))
    for i, (pid, label, note, mat, y0, y1, concept, x1) in enumerate(layers):
        m.part(pid, label, note, concept=concept, move=(0, 0.25 * (i - 2), 0), role="layer", order=str(i + 1)).box(mat, -3, x1, y0, y1, -1.5, 1.5)
    m.part("marking", "Lane marking", "A painted line on the surface.", move=(0, 0.9, 0), role="marking").box("paint", -3, 0.2, 0.82, 0.823, -0.06, 0.06)


def m_rebar(m):
    bars = m.part("bars", "Longitudinal bars", "Four bars along the member. They take the tension that concrete cannot.", move=(0, 0, 0), role="main reinforcement")
    ribs = m.part("ribs", "Ribs", "Ridges rolled onto the bar. They grip the concrete, so that bar and concrete work as one.", move=(0, 0.35, 0), role="deformation")
    for y in (0.05, 0.35):
        for z in (-0.15, 0.15):
            bars.cyl("steel", (-0.8, y, z), (0.8, y, z), 0.0125, n=10)
            for i in range(20):
                x = -0.76 + 0.08 * i
                ribs.cyl("steel", (x, y, z), (x + 0.012, y, z), 0.0155, n=8)
    stirrups = m.part("stirrups", "Stirrups", "Thinner bars bent into closed loops around the main bars. They hold the cage together and resist shear.", move=(0, 0, 0.5), role="shear reinforcement")
    for x in (-0.6, -0.2, 0.2, 0.6):
        r, a, b = 0.03, 0.172, 0.172
        path = []
        for cy, cz, a0 in ((0.2 + a - r, b - r, 0), (0.2 + a - r, -b + r, 90), (0.2 - a + r, -b + r, 180), (0.2 - a + r, b - r, 270)):
            for k in range(4):
                t = math.radians(a0 + 30 * k)
                path.append((x, cy + r * math.cos(t), cz + r * math.sin(t)))
        stirrups.tube("steel", path + [path[0], path[1]], 0.005, n=6)


def m_gypsum_board(m):
    m.part("face-paper", "Face paper", "Smooth paper on the room side. It takes the paint, and it gives the board much of its strength.",
           move=(0, 0.25, 0), role="facing", side="face").box("paint", -1.2, 0.9, 0.0122, 0.0127, -0.6, 0.6)
    m.part("core", "Gypsum core", "Gypsum, a soft mineral with water bound in it. In a fire the water is driven off as steam, which slows the heat.",
           move=(0, 0, 0), role="core").extrude("gypsum", swap([(-0.6, 0.0005), (0.6, 0.0005), (0.6, 0.011), (0.55, 0.0122), (-0.55, 0.0122), (-0.6, 0.011)]), "x", -1.2, 1.2)
    m.part("back-paper", "Back paper", "Rougher paper on the side that faces the studs.", move=(0, -0.25, 0), role="facing", side="back").box("panel", -1.2, 1.2, 0, 0.0005, -0.6, 0.6)
    m.part("tapered-edge", "Tapered edges", "The long edges are a little thinner. Tape and filler go in the hollow where two boards meet, and the joint ends up flat.",
           move=(0, 0.25, 0.3), role="edge").box("dark", -1.2, 0.9, 0.0128, 0.013, 0.55, 0.6)


def m_sheathing_panel(m):
    plies = (("face-ply", "Face ply", "The top sheet of veneer. Its grain runs along the panel.", "wood", "along"),
             ("cross-ply-1", "Cross ply", "The next sheet, with its grain across the panel. Wood is strong along the grain and weak across it; crossing the sheets makes the panel strong both ways.", "panel", "across"),
             ("core-ply", "Core ply", "The middle sheet, grain along the panel again.", "wood", "along"),
             ("cross-ply-2", "Cross ply", "A second sheet with its grain across.", "panel", "across"),
             ("back-ply", "Back ply", "The bottom sheet, grain along. There is always an odd number of plies, so that the panel stays flat.", "wood", "along"))
    for i, (pid, label, note, mat, grain) in enumerate(plies):
        y1 = 0.018 - 0.0036 * i
        m.part(pid, label, note, move=(0, 0.15 * (2 - i), 0), role="ply", grain=grain).box(mat, -1.2, 1.2 - 0.35 * (4 - i) if i < 4 else 1.2, y1 - 0.0036, y1, -0.6, 0.6)


def m_insulation_board(m):
    m.cut = (-1, 0, 0, 0.0)
    for k, (dz, dy) in enumerate(((0, 0), (0.62, 0))):
        tag = "" if k == 0 else "-2"
        name = "" if k == 0 else ", next board"
        m.part(f"core{tag}", f"Foam core{name}", "Stiff foam full of tiny closed cells of gas. The trapped gas is what slows the heat." if k == 0 else "A second board. Its stepped edge laps over the first, so that no straight gap runs through the layer.",
               concept=None, move=(0, 0, 0.25 * k), role="insulation").extrude("insulation", swap([(dz - 0.3, 0.001), (dz + 0.3, 0.001), (dz + 0.3, 0.05), (dz + 0.32, 0.05), (dz + 0.32, 0.099), (dz - 0.28, 0.099), (dz - 0.28, 0.05), (dz - 0.3, 0.05)]), "x", -0.6, 0.6)
        m.part(f"top-facer{tag}", f"Top facer{name}", "A thin sheet of foil or glass mat bonded to the foam. It protects the board and keeps the gas in.",
               move=(0, 0.15, 0.25 * k), role="facing", side="top").box("galvanized", -0.6, 0.6, 0.099, 0.103, dz - 0.28, dz + 0.32)
        m.part(f"bottom-facer{tag}", f"Bottom facer{name}", "The same sheet on the other side.",
               move=(0, -0.15, 0.25 * k), role="facing", side="bottom").box("galvanized", -0.6, 0.6, -0.003, 0.001, dz - 0.3, dz + 0.3)


def m_insulated_metal_panel(m):
    m.cut = (0, -1, 0, 1.2)
    for k, x0 in enumerate((-1.0, 0.01)):
        tag, name = ("", "") if k == 0 else ("-2", ", next panel")
        mv = 0.4 * k
        m.part(f"outer-face{tag}", f"Outer face{name}", "A steel sheet with a coating, lightly ribbed. It is the weather skin and the finish." if k == 0 else "The outer sheet of the next panel.",
               move=(mv, 0, 0.3), role="face", side="exterior").box("paint", x0, x0 + 0.99, 0, 2.4, 0.1, 0.104)
        m.part(f"core{tag}", f"Foam core{name}", "Foam that fills the panel and glues the two sheets together. Thin sheets alone would buckle; bonded to the core they make a stiff panel that spans from girt to girt." if k == 0
               else "The core of the next panel. Its edge is a tongue that fits the groove of the first, so the joint is tight without a gap in the insulation.",
               move=(mv, 0, 0), role="insulation")
        m.parts[-1].extrude("insulation", [(z, x) for x, z in [(x0, 0), (x0, 0.034), (x0 + 0.028, 0.034), (x0 + 0.028, 0.066), (x0, 0.066), (x0, 0.1), (x0 + 0.99, 0.1), (x0 + 0.99, 0.065),
                                                                  (x0 + 1.018, 0.065), (x0 + 1.018, 0.035), (x0 + 0.99, 0.035), (x0 + 0.99, 0)]], "y", 0, 2.4)
        m.part(f"inner-face{tag}", f"Inner face{name}", "A second steel sheet on the room side. It is the wall surface inside." if k == 0 else "The inner sheet of the next panel.",
               move=(mv, 0, -0.3), role="face", side="interior").box("galvanized", x0, x0 + 0.99, 0, 2.4, -0.004, 0)


def m_door_leaf(m):
    m.poster_pull = 1.0
    stiles = m.part("stiles", "Stiles", "The two upright edges, of solid wood. The hinges are screwed into one and the lock is cut into the other.", move=(0, 0, 0), role="frame")
    for x0, x1 in ((-0.45, -0.39), (0.39, 0.45)):
        stiles.box("lumber", x0, x1, 0, 2.1, 0, 0.038)
    rails = m.part("rails", "Rails", "The top and bottom edges. The bottom one is deeper, so that the door can be trimmed to the floor.", move=(0, 0, 0), role="frame")
    rails.box("lumber", -0.39, 0.39, 2.03, 2.1, 0, 0.038)
    rails.box("lumber", -0.39, 0.39, 0, 0.12, 0, 0.038)
    m.part("core", "Core", "The filling. A solid core of particleboard makes the door heavy, quiet and able to resist fire; a hollow door has a paper honeycomb here.",
           move=(0, 0, 0), role="core").solid("panel", cut(solid_box(-0.39, 0.39, 0.12, 2.03, 0.001, 0.037), solid_box(0.24, 0.4, 0.9, 1.1, -1, 1)))
    m.part("lock-block", "Lock block", "A block of solid wood where the lock goes.", move=(0.25, 0, 0), role="reinforcement").box("lumber", 0.24, 0.39, 0.9, 1.1, 0, 0.038)
    m.part("face-front", "Face, front", "A thin skin of veneer or laminate glued over the frame and the core. It is what one sees.",
           move=(0, 0, 0.5), role="face", side="front").box("wood", -0.45, 0.45, 0, 2.1, 0.038, 0.041)
    m.part("face-back", "Face, back", "The same skin on the other side.", move=(0, 0, -0.5), role="face", side="back").box("wood", -0.45, 0.45, 0, 2.1, -0.003, 0)


def m_door_frame(m):
    m.cut = (0, -1, 0, 1.05)
    jamb = lambda s: [(z, s * x) for x, z in [(0.5, 0), (0.45, 0), (0.45, 0.045), (0.434, 0.045), (0.434, 0.095), (0.45, 0.095), (0.45, 0.14), (0.5, 0.14)]]
    m.part("hinge-jamb", "Hinge jamb", "The upright that the door hangs from. Steel plates inside it take the hinge screws.", move=(-0.3, 0, 0), role="jamb", side="hinge").extrude("steel", jamb(-1), "y", 0, 2.1)
    m.part("strike-jamb", "Strike jamb", "The upright that the latch closes into.", move=(0.3, 0, 0), role="jamb", side="strike").extrude("steel", jamb(1), "y", 0, 2.1)
    m.part("head", "Head", "The piece across the top, with the same section as the jambs.", move=(0, 0.4, 0), role="head").extrude(
        "steel", [(2.15, 0), (2.1, 0), (2.1, 0.045), (2.084, 0.045), (2.084, 0.095), (2.1, 0.095), (2.1, 0.14), (2.15, 0.14)], "x", -0.5, 0.5)
    hinges = m.part("hinges", "Hinges", "Three hinges, each with one leaf let into the jamb.", concept="aeco-00739", move=(-0.3, 0, 0.4), role="hardware")
    for y in (0.25, 1.05, 1.85):
        hinges.box("chrome", -0.452, -0.448, y, y + 0.115, 0.0, 0.045)
        hinges.cyl("chrome", (-0.45, y, -0.006), (-0.45, y + 0.115, -0.006), 0.007, n=8)
    m.part("strike", "Strike plate", "A plate with a hole on the strike jamb. The latch bolt of the lock shoots into it.",
           move=(0.3, 0, 0.4), role="hardware").box("chrome", 0.447, 0.451, 0.95, 1.07, 0.005, 0.04)
    anchors = m.part("wall-anchors", "Wall anchors", "Steel straps on the back of each jamb. They are built into the wall and hold the frame.", move=(0, 0, -0.4), role="anchor")
    for s in (-1, 1):
        for y in (0.4, 1.05, 1.7):
            anchors.box("galvanized", min(s * 0.5, s * 0.68), max(s * 0.5, s * 0.68), y, y + 0.04, 0.05, 0.053)


def m_window_unit(m):
    m.cut = (-1, 0, 0, 0.0)
    m.part("frame", "Frame", "The head and the two jambs. The sashes slide in them.", move=(0, 0, 0), role="frame").solid(
        "paint", cut(solid_box(-0.5, 0.5, 0.03, 1.5, 0, 0.11), solid_box(-0.46, 0.46, -1, 1.46, -1, 1)))
    m.part("sill", "Sill", "The bottom of the frame. It slopes outwards, so that water runs off.", move=(0, -0.3, 0), role="frame").extrude(
        "paint", swap([(-0.02, 0), (0.11, 0), (0.11, 0.045), (-0.02, 0.025)]), "x", -0.5, 0.5)
    nail = m.part("nailing-fin", "Nailing fin", "A thin flange all round the frame. It is nailed to the wall sheathing, and the weather barrier is taped to it.", move=(0, 0, -0.3), role="fixing")
    nail.solid("plastic", frame_ring(-0.54, 0.54, -0.01, 1.54, 0.03, 0.032, 0.045))
    for pid, label, note, y0, y1, z0, dz in (("upper-sash", "Upper sash", "The upper frame of glass. It sits in the outer track.", 0.76, 1.46, 0.02, 0.3),
                                             ("lower-sash", "Lower sash", "The lower frame of glass. It slides up in the inner track to open the window.", 0.045, 0.8, 0.06, 0.6)):
        sash = m.part(pid, label, note, move=(0, 0, dz), role="sash")
        sash.solid("paint", frame_ring(-0.46, 0.46, y0, y1, z0, z0 + 0.035, 0.045))
        sash.box("glass", -0.415, 0.415, y0 + 0.045, y1 - 0.045, z0 + 0.008, z0 + 0.027)
    m.part("lock", "Sash lock", "A catch where the two sashes meet. It pulls them together and holds the window shut.",
           move=(0, 0.2, 0.8), role="hardware").box("chrome", -0.04, 0.04, 0.8, 0.815, 0.06, 0.1)


def m_insulating_glass_unit(m):
    m.cut = (0, -1, 0, 0.5)
    m.part("outer-pane", "Outer pane", "A sheet of glass, 6 mm. A thin metal coating on its inner face lets light through and turns heat back.",
           move=(0, 0, 0.25), role="pane", side="exterior").box("glass", -0.6, 0.6, 0, 1.0, 0.016, 0.022)
    m.part("spacer", "Spacer", "A hollow bar all round the edge. It holds the panes 16 mm apart, and the drying agent inside it keeps the gap free of mist.",
           move=(0, 0, 0), role="spacer").solid("aluminium", frame_ring(-0.592, 0.592, 0.008, 0.992, 0, 0.016, 0.012))
    m.part("edge-seal", "Edge seal", "Sealant around the spacer. It glues the unit together and keeps the gas in and the water out.", concept="aeco-00798",
           move=(0, 0, 0), role="seal").solid("dark", frame_ring(-0.6, 0.6, 0, 1.0, 0, 0.016, 0.008))
    m.part("inner-pane", "Inner pane", "The second sheet of glass. The gap between the two is filled with argon, which carries heat less well than air.",
           move=(0, 0, -0.25), role="pane", side="interior").box("glass", -0.6, 0.6, 0, 1.0, -0.006, 0)


def m_ceiling_tile(m):
    t_prof = [(-0.012, 0), (0.012, 0), (0.012, 0.002), (0.001, 0.002), (0.001, 0.038), (-0.001, 0.038), (-0.001, 0.002), (-0.012, 0.002)]
    m.part("tile", "Tile", "A light panel of mineral fiber, 600 mm square. Its face is full of small holes, which take in sound. The rebated edge lets the face hang a little below the grid.",
           move=(0, 0.25, 0), role="panel").solid("gypsum", join([solid_box(-0.286, 0.286, -0.006, 0.006, -0.286, 0.286), solid_box(-0.297, 0.297, 0.002, 0.014, -0.297, 0.297)]))
    mains = m.part("main-runners", "Main runners", "The T bars that hang from the wires. The tile rests on their flanges.", concept="aeco-00604", move=(0, 0, 0), role="grid")
    for x in (-0.3, 0.3):
        mains.extrude("galvanized", [(u + x, v) for u, v in t_prof], "z", -0.45, 0.45)
    tees = m.part("cross-tees", "Cross tees", "The shorter T bars between the runners.", concept="aeco-00604", move=(0, 0, 0), role="grid")
    for z in (-0.3, 0.3):
        tees.extrude("galvanized", swap([(u + z, v) for u, v in t_prof]), "x", -0.288, 0.288)


def m_post_installed_anchor(m):
    m.part("concrete", "Concrete", "Hardened concrete with a hole drilled into it. Half of it is left out, so that the anchor shows.",
           move=(0, -0.05, -0.1), role="base material").box("concrete", -0.15, 0.15, -0.2, 0, -0.15, -0.0085)
    m.part("stud", "Stud", "A threaded steel bolt, 16 mm, pushed into the hole.", move=(0, 0, 0), role="fastener").cyl("steel", (0, -0.1, 0), (0, 0.06, 0), 0.0075, n=12)
    m.part("cone", "Cone", "The end of the stud widens into a cone.", move=(0, -0.05, 0), role="expander").cyl("steel", (0, -0.1, 0), (0, -0.125, 0), 0.006, r1=0.0085, n=12)
    m.part("expansion-sleeve", "Expansion sleeve", "A split steel ring around the stud. When the nut is tightened the stud is drawn up, the cone is pulled into the ring, and the ring is forced out against the wall of the hole. That grip holds the anchor.",
           move=(0.08, 0, 0), role="expander").solid("galvanized", cut(solid(lambda s: s.cyl(None, (0, -0.1, 0), (0, -0.075, 0), 0.0085, n=16)), solid(lambda s: s.cyl(None, (0, -0.2, 0), (0, 0, 0), 0.0065, n=16)),
                                                                   solid_box(-0.002, 0.002, -0.2, 0, 0, 0.02)))
    m.part("fixture", "Fixture", "The steel part that the anchor holds down, for example the foot of a handrail post.",
           move=(0, 0.05, 0), role="connected part").solid("steel", cut(solid_box(-0.1, 0.1, 0, 0.012, -0.08, 0.08), solid(lambda s: s.cyl(None, (0, -0.1, 0), (0, 0.1, 0), 0.009, n=16))))
    top = m.part("washer-and-nut", "Washer and nut", "Tightening the nut to a set torque sets the anchor.", move=(0, 0.1, 0), role="fastener")
    top.cyl("steel", (0, 0.012, 0), (0, 0.015, 0), 0.016, n=16)
    top.hex_prism("steel", (0, 0.015, 0), 0.013, 0.013)


def m_prefab_wall_panel(m):
    m.poster_pull = 0.6
    hole = solid_box(1.0, 2.0, 0.9, 2.0, -1, 1)
    frame = m.part("frame", "Frame", "Plates and studs nailed together on a table in the factory, with the opening for the window framed in.", concept="aeco-00786", move=(0, 0, 0), role="frame")
    frame.box("lumber", 0, 3.6, 0, 0.038, 0, 0.14)
    frame.box("lumber", 0, 3.6, 2.662, 2.7, 0, 0.14)
    for x in (0, 0.6, 1.2 - 0.238, 2.0, 2.4, 3.0, 3.562):
        frame.box("lumber", x, x + 0.038, 0.038, 2.662, 0, 0.14)
    frame.box("lumber", 1.0, 2.0, 0.862, 0.9, 0, 0.14)
    frame.box("lumber", 0.962, 2.038, 2.0, 2.2, 0, 0.14)
    m.part("insulation", "Insulation", "Fitted between the studs in the factory.", concept="aeco-00732",
           move=(0, 0, -0.5), role="infill").solid("insulation", cut(solid_box(0.04, 3.56, 0.04, 2.66, 0.005, 0.135), solid_box(0.94, 2.06, 0.84, 2.22, -1, 1),
                                                                      *[solid_box(x - 0.002, x + 0.04, -1, 3, -1, 1) for x in (0.6, 2.4, 3.0)]))
    m.part("sheathing", "Sheathing", "Panels nailed to the outside of the frame. They make the wall panel stiff enough to lift and to truck.", concept="aeco-00790",
           move=(0, 0, 0.5), role="sheathing", side="exterior").solid("panel", cut(solid_box(0, 3.6, 0, 2.7, 0.14, 0.152), hole))
    win = m.part("window", "Window", "Set and sealed in the factory, where it is dry and the work is easy to check.", concept="aeco-00801", move=(0, 0, 1.0), role="opening", side="exterior")
    win.solid("paint", frame_ring(1.0, 2.0, 0.9, 2.0, 0.06, 0.16, 0.05))
    win.box("glass", 1.05, 1.95, 0.95, 1.95, 0.1, 0.124)
    lifts = m.part("lifting-points", "Lifting points", "Two loops of strap at the top. The crane hooks on here to set the panel on site.", move=(0, 0.6, 0), role="handling")
    for x in (0.8, 2.8):
        lifts.tube("yellow", [(x - 0.1, 2.7, 0.07), (x - 0.08, 2.85, 0.07), (x, 2.95, 0.07), (x + 0.08, 2.85, 0.07), (x + 0.1, 2.7, 0.07)], 0.012, n=8)


# ---- Batch 3, group 2: building equipment and devices ----
def cabinet(x0, x1, y0, y1, z0, z1, t=0.03):
    """A box open at the front (+z): five walls as one solid."""
    return cut(solid_box(x0, x1, y0, y1, z0, z1), solid_box(x0 + t, x1 - t, y0 + t, y1 - t, z0 + t, z1 + 1))


def m_water_heater(m):
    m.cut = (0, 0, -1, 0.0)
    m.part("jacket", "Jacket and insulation", "A steel shell with foam under it. It keeps the stored water hot.",
           move=(0, 0, 0), role="casing").solid("paint", cut(solid(lambda s: s.cyl(None, (0, 0.1, 0), (0, 1.5, 0), 0.3, n=24)), solid(lambda s: s.cyl(None, (0, 0.16, 0), (0, 1.44, 0), 0.25, n=24))))
    m.part("tank", "Tank", "A steel tank lined with glass. It holds about 190 litres of water under mains pressure.",
           move=(0, 0, 0), role="vessel").solid("steel", cut(solid(lambda s: s.cyl(None, (0, 0.16, 0), (0, 1.44, 0), 0.25, n=24)), solid(lambda s: s.cyl(None, (0, 0.17, 0), (0, 1.43, 0), 0.24, n=24))))
    m.part("water", "Water", "The stored hot water.", move=(0, 0, 0), role="content").cyl("water", (0, 0.17, 0), (0, 1.43, 0), 0.238, n=24)
    el = m.part("elements", "Heating elements", "Two electric elements that reach into the water, one high and one low. A gas heater has a burner under the tank and a flue up its middle.",
                move=(0, 0, 0.6), role="heat source")
    for y in (0.45, 1.1):
        el.cyl("chrome", (0, y, 0.05), (0, y, 0.32), 0.012, n=8)
        el.box("dark", -0.06, 0.06, y - 0.06, y + 0.06, 0.3, 0.33)
    pipes = m.part("connections", "Cold inlet and hot outlet", "Cold water enters through a tube that reaches the bottom. Hot water leaves from the top.", concept="aeco-00813", move=(0, 0.5, 0), role="piping")
    pipes.cyl("chrome", (-0.12, 0.3, 0), (-0.12, 1.75, 0), 0.015, n=10)
    pipes.cyl("chrome", (0.12, 1.4, 0), (0.12, 1.75, 0), 0.015, n=10)
    relief = m.part("relief-valve", "Relief valve", "A safety valve. It opens if the water gets too hot or the pressure too high.", concept="aeco-00814", move=(0.5, 0.2, 0), role="safety")
    relief.cyl("chrome", (0.25, 1.3, 0), (0.38, 1.3, 0), 0.02, n=10)
    relief.cyl("chrome", (0.36, 1.3, 0), (0.36, 0.5, 0), 0.012, n=8)
    m.part("base", "Base", "A stand that keeps the tank off the floor.", move=(0, -0.3, 0), role="support").cyl("dark", (0, 0, 0), (0, 0.1, 0), 0.3, n=24)


def m_valve(m):
    m.cut = (0, 0, -1, 0.0)
    bore = solid(lambda s: s.cyl(None, (-1, 0, 0), (1, 0, 0), 0.05, n=20))
    m.part("body", "Body", "The casing that the fluid passes through. It is bolted between two pipe flanges.",
           move=(0, 0, 0), role="pressure boundary").solid("steel", cut(join([solid(lambda s: s.cyl(None, (-0.2, 0, 0), (0.2, 0, 0), 0.075, n=20)),
                                                                              solid(lambda s: s.cyl(None, (0, 0, 0), (0, 0.22, 0), 0.07, n=20))]),
                                                                        bore, solid(lambda s: s.cyl(None, (0, -0.02, 0), (0, 0.3, 0), 0.055, n=20))))
    fl = m.part("flanges", "Flanges", "A flat ring at each end, with bolt holes. They join the valve to the pipe.", move=(0, -0.2, 0), role="connection")
    for x0, x1 in ((-0.23, -0.2), (0.2, 0.23)):
        fl.solid("steel", cut(solid(lambda s: s.cyl(None, (x0, 0, 0), (x1, 0, 0), 0.11, n=24)), bore))
    m.part("gate", "Gate", "A flat wedge that slides down across the opening. Down, it stops the flow; up, it leaves the bore clear.",
           move=(0, 0.25, 0), role="closure").box("galvanized", -0.012, 0.012, 0.03, 0.15, -0.054, 0.054)
    m.part("stem", "Stem", "A threaded rod that lifts and lowers the gate.", move=(0, 0.45, 0), role="actuation").cyl("chrome", (0, 0.15, 0), (0, 0.5, 0), 0.01, n=10)
    m.part("bonnet", "Bonnet", "The cover on top of the body. It seals around the stem.", move=(0, 0.3, 0), role="pressure boundary").solid(
        "steel", cut(solid(lambda s: s.cyl(None, (0, 0.22, 0), (0, 0.3, 0), 0.085, r1=0.04, n=20)), solid(lambda s: s.cyl(None, (0, 0, 0), (0, 1, 0), 0.011, n=10))))
    wheel = m.part("handwheel", "Handwheel", "Turning it raises or lowers the stem.", move=(0, 0.6, 0), role="actuation")
    wheel.tube("paint", [(0.1 * math.cos(math.pi / 8 * i), 0.5, 0.1 * math.sin(math.pi / 8 * i)) for i in range(17)], 0.01, n=8)
    for a in (0, math.pi / 2):
        wheel.cyl("paint", (-0.1 * math.cos(a), 0.5, -0.1 * math.sin(a)), (0.1 * math.cos(a), 0.5, 0.1 * math.sin(a)), 0.006, n=6)


def m_pump(m):
    m.part("base", "Base frame", "A steel frame that holds the pump and the motor in line.", move=(0, -0.3, 0), role="support").box("steel", -0.6, 0.6, 0, 0.06, -0.2, 0.2)
    casing = m.part("casing", "Volute casing", "A snail-shaped shell around the impeller. It collects the water thrown outwards and turns its speed into pressure.", move=(-0.3, 0, 0), role="casing")
    casing.cyl("paint", (-0.48, 0.28, 0), (-0.34, 0.28, 0), 0.2, n=24)
    casing.cyl("paint", (-0.41, 0.28, 0.1), (-0.41, 0.62, 0.1), 0.06, n=14)
    casing.cyl("paint", (-0.41, 0.6, 0.1), (-0.41, 0.62, 0.1), 0.1, n=18)
    suction = m.part("suction", "Suction inlet", "The water enters here, at the centre of the impeller.", move=(-0.6, 0, 0), role="inlet")
    suction.cyl("paint", (-0.6, 0.28, 0), (-0.48, 0.28, 0), 0.07, n=14)
    suction.cyl("paint", (-0.62, 0.28, 0), (-0.6, 0.28, 0), 0.11, n=18)
    imp = m.part("impeller", "Impeller", "A wheel with curved vanes that the motor spins. It flings the water outwards. It is inside the casing; hide the casing to see it.", move=(-0.3, 0.6, 0), role="rotor")
    imp.cyl("chrome", (-0.43, 0.28, 0), (-0.39, 0.28, 0), 0.16, n=20)
    m.part("coupling", "Shaft and coupling", "The shaft of the pump joined to the shaft of the motor.", move=(0, 0.3, 0), role="drive").cyl("steel", (-0.34, 0.28, 0), (0.02, 0.28, 0), 0.025, n=10)
    m.parts[-1].cyl("steel", (-0.2, 0.28, 0), (-0.1, 0.28, 0), 0.05, n=14)
    motor = m.part("motor", "Motor", "An electric motor that turns the impeller.", concept="aeco-01067", move=(0.3, 0, 0), role="drive")
    motor.cyl("paint", (0.02, 0.28, 0), (0.5, 0.28, 0), 0.16, n=24)
    motor.box("paint", 0.1, 0.42, 0.06, 0.14, -0.14, 0.14)
    motor.box("dark", 0.18, 0.32, 0.42, 0.5, -0.07, 0.07)


def m_chiller(m):
    m.part("base", "Base frame", "Steel rails that carry the machine, on vibration pads.", move=(0, -0.5, 0), role="support").box("steel", -1.8, 1.8, 0, 0.12, -0.7, 0.7)
    ev = m.part("evaporator", "Evaporator", "A shell full of tubes. The building's water runs through the tubes and is chilled by cold refrigerant boiling around them.", move=(0, 0, 0.6), role="heat exchange")
    ev.cyl("paint", (-1.6, 0.5, 0.35), (1.6, 0.5, 0.35), 0.32, n=24)
    for y in (0.4, 0.6):
        ev.cyl("steel", (-1.85, y, 0.35), (-1.6, y, 0.35), 0.07, n=12)
    co = m.part("condenser", "Condenser", "A second shell of tubes. Here the refrigerant gives up the heat it took, to water that goes to the cooling tower.", move=(0, 0, -0.6), role="heat exchange")
    co.cyl("paint", (-1.6, 0.5, -0.35), (1.6, 0.5, -0.35), 0.32, n=24)
    for y in (0.4, 0.6):
        co.cyl("steel", (-1.85, y, -0.35), (-1.6, y, -0.35), 0.07, n=12)
    comp = m.part("compressor", "Compressor", "It draws refrigerant gas from the evaporator and squeezes it, which makes it hot, and sends it to the condenser. It uses most of the electricity.", move=(0, 0.7, 0), role="drive")
    comp.cyl("dark", (-0.9, 1.15, 0), (0.3, 1.15, 0), 0.3, n=24)
    comp.cyl("paint", (0.3, 1.15, 0), (1.0, 1.15, 0), 0.24, n=24)
    comp.cyl("steel", (-0.5, 0.75, 0.25), (-0.5, 1.0, 0.12), 0.08, n=12)
    comp.cyl("steel", (-0.5, 0.75, -0.25), (-0.5, 1.0, -0.12), 0.08, n=12)
    panel = m.part("control-panel", "Control panel", "The controller and the starter. It holds the leaving water at the set temperature.", move=(0.6, 0, 0.9), role="control")
    panel.box("paint", 1.1, 1.7, 0.9, 1.7, 0.2, 0.5)
    panel.box("dark", 1.2, 1.45, 1.35, 1.55, 0.5, 0.51)


def m_boiler(m):
    m.cut = (0, 0, -1, 0.0)
    m.part("casing", "Casing", "An insulated steel jacket.", move=(0, 0, 0), role="casing").solid(
        "paint", cut(solid_box(-0.5, 0.5, 0.1, 1.5, -0.4, 0.4), solid_box(-0.46, 0.46, 0.14, 1.46, -0.36, 0.36), solid(lambda s: s.cyl(None, (0.15, 1.3, 0), (0.15, 2, 0), 0.1, n=16))))
    m.part("burner", "Burner", "It mixes gas with air and burns it. The flame fires into the combustion chamber.", move=(-0.7, 0, 0), role="heat source").box("dark", -0.8, -0.46, 0.3, 0.6, -0.15, 0.15)
    m.parts[-1].cyl("steel", (-0.46, 0.45, 0), (-0.3, 0.45, 0), 0.08, n=14)
    m.part("combustion-chamber", "Combustion chamber", "The space where the flame burns.", move=(0, 0, 0), role="heat source").solid(
        "steel", cut(solid(lambda s: s.cyl(None, (-0.3, 0.45, 0), (0.35, 0.45, 0), 0.2, n=20)), solid(lambda s: s.cyl(None, (-0.4, 0.45, 0), (0.33, 0.45, 0), 0.18, n=20))))
    hx = m.part("heat-exchanger", "Heat exchanger", "Rows of tubes above the flame. The water of the heating system runs through them and takes up the heat of the hot gases.", move=(0, 0, 0), role="heat exchange")
    for y in (0.8, 0.92, 1.04, 1.16):
        for z in (-0.24, -0.12, 0, 0.12, 0.24):
            hx.cyl("chrome", (-0.4, y, z), (0.4, y, z), 0.03, n=8)
    m.part("flue", "Flue outlet", "The burnt gases leave here to the chimney.", move=(0, 0.6, 0), role="exhaust").solid(
        "galvanized", cut(solid(lambda s: s.cyl(None, (0.15, 1.46, 0), (0.15, 1.9, 0), 0.1, n=16)), solid(lambda s: s.cyl(None, (0.15, 1.4, 0), (0.15, 2, 0), 0.09, n=16))))
    pipes = m.part("water-connections", "Supply and return", "Cooler water comes back from the building through the lower pipe and leaves hot through the upper one.", concept="aeco-00813", move=(0.6, 0, 0), role="piping")
    for y in (0.8, 1.16):
        pipes.cyl("steel", (0.4, y, 0.2), (0.8, y, 0.2), 0.045, n=12)
    m.part("base", "Base", "A plinth under the boiler.", move=(0, -0.4, 0), role="support").box("concrete", -0.6, 0.6, 0, 0.1, -0.5, 0.5)


def m_fan_coil_unit(m):
    m.cut = (-1, 0, 0, 0.0)
    m.part("casing", "Casing", "A sheet-metal box, here the kind that stands under a window.", move=(0, 0, 0.5), role="casing").solid(
        "paint", cut(solid_box(-0.6, 0.6, 0, 0.6, 0, 0.22), solid_box(-0.58, 0.58, -0.1, 0.58, 0.02, 0.2), solid_box(-0.5, 0.5, 0.5, 0.7, 0.05, 0.17)))
    m.part("filter", "Filter", "The room air is drawn in at the bottom through a filter.", move=(0, -0.3, 0), role="air treatment").box("dark", -0.56, 0.56, 0.02, 0.04, 0.03, 0.19)
    fan = m.part("fan", "Fan", "A long drum fan with a small motor. It blows the room air up through the coil.", concept="aeco-01067", move=(0, 0, 0), role="air mover")
    fan.cyl("galvanized", (-0.5, 0.15, 0.11), (0.3, 0.15, 0.11), 0.07, n=16)
    fan.cyl("dark", (0.3, 0.15, 0.11), (0.5, 0.15, 0.11), 0.05, n=12)
    coil = m.part("coil", "Coil", "Finned tubes with chilled or hot water in them. The air is cooled or heated as it passes.", move=(0, 0, 0), role="heat exchange")
    coil.box("aluminium", -0.55, 0.55, 0.32, 0.42, 0.03, 0.19)
    m.part("drain-pan", "Drain pan", "A tray under the coil. Water that condenses on the cold fins drips into it and is led away.", move=(0, 0, 0), role="drainage").solid(
        "galvanized", cut(solid_box(-0.57, 0.57, 0.27, 0.31, 0.025, 0.195), solid_box(-0.56, 0.56, 0.28, 0.4, 0.035, 0.185)))
    m.part("grille", "Supply grille", "The air returns to the room through the grille on top.", move=(0, 0.3, 0), role="outlet").box("dark", -0.5, 0.5, 0.59, 0.605, 0.05, 0.17)
    pipes = m.part("water-pipes", "Water pipes", "Supply and return pipes to the coil, with a valve that the room thermostat opens and closes.", concept="aeco-00813", move=(0.4, 0, 0), role="piping")
    for y in (0.34, 0.4):
        pipes.cyl("chrome", (0.55, y, 0.1), (0.75, y, 0.1), 0.012, n=8)


def m_vav_box(m):
    m.cut = (0, 0, -1, 0.0)
    m.part("inlet", "Inlet collar", "A round collar where the supply duct connects. A sensor in it measures how much air is flowing.", move=(-0.4, 0, 0), role="inlet").solid(
        "galvanized", cut(solid(lambda s: s.cyl(None, (-0.75, 0.2, 0), (-0.4, 0.2, 0), 0.125, n=24)), solid(lambda s: s.cyl(None, (-1, 0.2, 0), (0, 0.2, 0), 0.12, n=24))))
    m.part("damper", "Damper", "A round blade that turns in the collar. More open lets more air into the zone; that is how the box controls the temperature.",
           move=(-0.4, 0.5, 0), role="control").bar("steel", (-0.57, 0.12, 0), (-0.5, 0.28, 0), 0.2, 0.006, up=(0, 0, 1))
    m.part("actuator", "Actuator and controller", "A small motor that turns the damper, and the controller that tells it how far, from the room thermostat.",
           move=(-0.4, 0, 0.5), role="control").box("dark", -0.65, -0.45, 0.12, 0.28, 0.13, 0.25)
    m.part("casing", "Casing", "An insulated sheet-metal box. The lining quiets the air.", move=(0, 0, 0), role="casing").solid(
        "galvanized", cut(solid_box(-0.4, 0.5, 0, 0.4, -0.3, 0.3), solid_box(-0.38, 0.6, 0.02, 0.38, -0.28, 0.28), solid(lambda s: s.cyl(None, (-1, 0.2, 0), (0, 0.2, 0), 0.12, n=24))))
    coil = m.part("reheat-coil", "Reheat coil", "A small hot-water coil at the outlet. It warms the air when the zone needs heat.", move=(0.4, 0, 0), role="heat exchange")
    coil.box("aluminium", 0.5, 0.6, 0.02, 0.38, -0.28, 0.28)
    for y in (0.1, 0.3):
        coil.cyl("chrome", (0.55, y, 0.28), (0.55, y, 0.4), 0.012, n=8)
    m.part("outlet", "Outlet", "The duct to the room diffusers connects here.", concept="aeco-00971", move=(0.8, 0, 0), role="outlet").solid(
        "galvanized", cut(solid_box(0.6, 0.85, 0, 0.4, -0.3, 0.3), solid_box(0.5, 0.9, 0.01, 0.39, -0.29, 0.29)))


def m_heat_pump(m):
    m.part("pad", "Pad", "A concrete pad outside the building.", move=(0, -0.4, 0), role="support").box("concrete", -0.6, 0.6, 0, 0.08, -0.35, 0.35)
    m.part("cabinet", "Cabinet", "The outdoor unit of a split heat pump.", move=(0, 0, -0.3), role="casing").solid(
        "paint", cut(solid_box(-0.5, 0.5, 0.08, 0.88, -0.2, 0.2), solid_box(-0.48, 0.48, 0.1, 0.86, -0.18, 0.3), solid_box(-0.48, 0.2, 0.1, 0.86, -0.3, 0)))
    m.part("outdoor-coil", "Outdoor coil", "Finned tubes at the back. In winter the refrigerant takes heat from the outside air here; in summer it gives heat off here.",
           move=(0, 0, -0.7), role="heat exchange").box("aluminium", -0.47, 0.2, 0.11, 0.85, -0.2, -0.16)
    fan = m.part("fan", "Fan", "It draws outside air through the coil.", move=(0, 0, 0.5), role="air mover")
    fan.cyl("dark", (-0.14, 0.48, 0.02), (-0.14, 0.48, 0.06), 0.3, n=24)
    fan.cyl("steel", (-0.14, 0.48, -0.1), (-0.14, 0.48, 0.02), 0.06, n=12)
    m.part("fan-guard", "Fan guard", "A grille over the fan.", move=(0, 0, 0.9), role="guard").solid("dark", cut(solid_box(-0.48, 0.2, 0.1, 0.86, 0.18, 0.2),
                                                                                                         *[solid_box(-0.46 + 0.065 * i, -0.46 + 0.065 * i + 0.05, 0.12, 0.84, 0, 1) for i in range(10)]))
    comp = m.part("compressor", "Compressor", "The pump of the refrigerant circuit. It raises the refrigerant to a pressure and temperature at which it gives up its heat.", move=(0.5, 0, 0.3), role="drive")
    comp.cyl("dark", (0.34, 0.12, 0), (0.34, 0.5, 0), 0.1, n=16)
    m.part("reversing-valve", "Reversing valve", "A valve that swaps the direction of the refrigerant. It is what lets one machine both heat and cool.",
           concept="aeco-00814", move=(0.5, 0.4, 0.3), role="control").cyl("chrome", (0.26, 0.62, 0), (0.42, 0.62, 0), 0.03, n=10)
    lines = m.part("refrigerant-lines", "Refrigerant lines", "Two copper pipes to the indoor unit.", concept="aeco-00813", move=(0.7, 0, 0), role="piping")
    for y in (0.2, 0.28):
        lines.cyl("chrome", (0.5, y, -0.1), (0.75, y, -0.1), 0.012, n=8)


def m_air_terminal(m):
    m.cut = (-1, 0, 0, 0.0)
    m.part("neck", "Neck", "A round collar on top. The duct from the system connects to it.", move=(0, 0.3, 0), role="inlet").solid(
        "galvanized", cut(solid(lambda s: s.cyl(None, (0, 0.1, 0), (0, 0.3, 0), 0.125, n=24)), solid(lambda s: s.cyl(None, (0, 0, 0), (0, 0.4, 0), 0.12, n=24))))
    m.part("plenum", "Back pan", "A shallow pan that spreads the air from the neck to the whole face.", move=(0, 0.1, 0), role="casing").solid(
        "galvanized", cut(solid_loft([[(-0.295, 0, -0.295), (0.295, 0, -0.295), (0.295, 0, 0.295), (-0.295, 0, 0.295)], [(-0.16, 0.1, -0.16), (0.16, 0.1, -0.16), (0.16, 0.1, 0.16), (-0.16, 0.1, 0.16)]]),
                          solid_loft([[(-0.285, -0.01, -0.285), (0.285, -0.01, -0.285), (0.285, -0.01, 0.285), (-0.285, -0.01, 0.285)], [(-0.15, 0.09, -0.15), (0.15, 0.09, -0.15), (0.15, 0.09, 0.15), (-0.15, 0.09, 0.15)]]),
                          solid(lambda s: s.cyl(None, (0, 0, 0), (0, 0.4, 0), 0.12, n=24))))
    cones = m.part("cones", "Cones", "Nested square cones in the face. They turn the air sideways, so that it runs along the ceiling and mixes with the room air before it reaches people.",
                   move=(0, -0.25, 0), role="air pattern")
    for a, b, y in ((0.28, 0.2, 0.0), (0.2, 0.12, -0.0), (0.12, 0.04, 0.0)):
        outer = solid_loft([[(-a, 0, -a), (a, 0, -a), (a, 0, a), (-a, 0, a)], [(-b, 0.06, -b), (b, 0.06, -b), (b, 0.06, b), (-b, 0.06, b)]])
        inner = solid_loft([[(-a + 0.012, -0.01, -a + 0.012), (a - 0.012, -0.01, -a + 0.012), (a - 0.012, -0.01, a - 0.012), (-a + 0.012, -0.01, a - 0.012)],
                            [(-b + 0.012, 0.07, -b + 0.012), (b - 0.012, 0.07, -b + 0.012), (b - 0.012, 0.07, b - 0.012), (-b + 0.012, 0.07, b - 0.012)]])
        cones.solid("paint", cut(outer, inner))
    m.part("frame", "Frame", "A flat border, 600 mm square, that lies in the ceiling grid like a tile.", concept="aeco-00805", move=(0, 0, 0), role="frame").solid(
        "paint", frame_ring(-0.297, 0.297, -0.297, 0.297, 0, 0.004, 0.02).rotate((90, 0, 0)))


def m_switchboard(m):
    m.part("base", "Base channel", "A steel sill bolted to the floor.", move=(0, -0.4, 0), role="support").box("steel", -1.35, 1.35, 0, 0.08, -0.4, 0.4)
    for i, (pid, label, note) in enumerate((("main-section", "Main section", "The power from the utility transformer comes in here, through the main breaker, which can cut off the whole building."),
                                            ("distribution-section-1", "Distribution section", "A column of feeder breakers. Each feeds a panelboard, a motor or another large load."),
                                            ("distribution-section-2", "Distribution section", "A second column of feeder breakers."))):
        x0 = -1.35 + 0.9 * i
        sec = m.part(pid, label, note, move=(0, 0, 0), role="enclosure")
        sec.solid("paint", cabinet(x0 + 0.005, x0 + 0.895, 0.08, 2.3, -0.4, 0.4))
    bus = m.part("bus", "Bus bars", "Thick copper bars along the top, one for each phase. They carry the current from the main section to every breaker.", move=(0, 0.5, 0), role="conductor")
    for z in (-0.2, -0.1, 0.0):
        bus.box("chrome", -1.25, 1.25, 1.95, 2.05, z - 0.008, z + 0.008)
    m.part("main-breaker", "Main breaker", "A large breaker that carries the whole load of the building.", concept="aeco-01068", move=(0, 0, 0.6), role="protection").box("dark", -1.2, -0.6, 1.0, 1.6, 0.1, 0.38)
    feeders = m.part("feeder-breakers", "Feeder breakers", "Smaller breakers, one for each outgoing feeder.", concept="aeco-01068", move=(0, 0, 0.6), role="protection")
    for x0 in (-0.35, 0.55):
        for j in range(5):
            feeders.box("dark", x0, x0 + 0.5, 0.35 + 0.3 * j, 0.6 + 0.3 * j, 0.15, 0.38)
    m.part("meter", "Metering", "Meters that show voltage, current and energy.", move=(0, 0.3, 0.6), role="measurement").box("dark", -1.1, -0.7, 1.7, 1.9, 0.3, 0.38)


def m_panelboard(m):
    m.poster_pull = 1.0
    m.part("enclosure", "Enclosure", "A steel box fixed to the wall, with knockouts for the conduits.", move=(0, 0, -0.3), role="enclosure").solid("galvanized", cabinet(-0.25, 0.25, 0, 1.0, 0, 0.14, t=0.008))
    bus = m.part("bus", "Bus bars", "Copper bars down the middle. The breakers clip onto them.", move=(0, 0, 0), role="conductor")
    for x in (-0.03, 0, 0.03):
        bus.box("chrome", x - 0.008, x + 0.008, 0.12, 0.8, 0.03, 0.045)
    m.part("main-breaker", "Main breaker", "It switches the whole panel off, and trips if the panel draws too much.", concept="aeco-01068", move=(0, 0.2, 0.3), role="protection").box("dark", -0.08, 0.08, 0.82, 0.95, 0.045, 0.11)
    br = m.part("branch-breakers", "Branch breakers", "Two columns of small breakers. Each protects one branch circuit to lights, receptacles or a machine.", concept="aeco-01068", move=(0, 0, 0.3), role="protection")
    for s in (-1, 1):
        for j in range(12):
            y = 0.14 + 0.055 * j
            br.box("dark", min(s * 0.045, s * 0.17), max(s * 0.045, s * 0.17), y, y + 0.05, 0.045, 0.11)
    bars = m.part("neutral-and-ground", "Neutral and ground bars", "Two bars with screws, where the neutral and the ground wires of every circuit end.", move=(0, 0, 0.15), role="termination")
    for x in (-0.21, 0.21):
        bars.box("chrome", x - 0.012, x + 0.012, 0.2, 0.7, 0.01, 0.03)
    m.part("dead-front", "Dead front", "A cover over everything live. Only the breaker handles come through it.", move=(0, 0, 0.6), role="cover").solid(
        "paint", cut(solid_box(-0.24, 0.24, 0.01, 0.99, 0.11, 0.115), solid_box(-0.18, 0.18, 0.13, 0.81, 0, 1), solid_box(-0.085, 0.085, 0.82, 0.95, 0, 1)))
    m.part("door", "Door", "A hinged door with the circuit directory inside.", move=(0, 0, 0.9), role="cover").box("paint", -0.27, 0.27, -0.02, 1.02, 0.14, 0.148)


def m_transformer(m):
    m.poster_pull = 1.0
    m.cut = (0, 0, -1, 0.0)
    m.part("enclosure", "Enclosure", "A ventilated steel case. Air rises through it and cools the coils.", move=(0, 0, 0.9), role="enclosure").solid(
        "paint", cut(solid_box(-0.5, 0.5, 0.06, 1.0, -0.3, 0.3), solid_box(-0.48, 0.48, 0.0, 0.98, -0.28, 0.28)))
    core = m.part("core", "Core", "A frame of thin steel sheets stacked together. It carries the magnetic field from one coil to the other.", move=(0, 0, 0), role="magnetic circuit")
    core.box("dark", -0.4, 0.4, 0.12, 0.2, -0.06, 0.06)
    core.box("dark", -0.4, 0.4, 0.78, 0.86, -0.06, 0.06)
    for x in (-0.3, 0, 0.3):
        core.box("dark", x - 0.05, x + 0.05, 0.2, 0.78, -0.06, 0.06)
    hv = m.part("primary-windings", "Primary windings", "The outer coils, of many turns of thin wire. The supply at the higher voltage is connected to them.", concept="aeco-00828", move=(0, 0, 0), role="winding", voltage="higher")
    lv = m.part("secondary-windings", "Secondary windings", "The inner coils, of fewer turns of thicker wire. The lower voltage for the building is taken from them. The ratio of the turns sets the ratio of the voltages.",
                concept="aeco-00828", move=(0, 0, 0), role="winding", voltage="lower")
    for x in (-0.3, 0, 0.3):
        hv.solid("chrome", cut(solid(lambda s: s.cyl(None, (x, 0.24, 0), (x, 0.74, 0), 0.13, n=20)), solid(lambda s: s.cyl(None, (x, 0, 0), (x, 1, 0), 0.105, n=20))))
        lv.solid("galvanized", cut(solid(lambda s: s.cyl(None, (x, 0.22, 0), (x, 0.76, 0), 0.1, n=20)), solid(lambda s: s.cyl(None, (x, 0, 0), (x, 1, 0), 0.075, n=20))))
    m.part("base", "Base", "Steel channels that carry the weight.", move=(0, -0.3, 0), role="support").box("steel", -0.5, 0.5, 0, 0.06, -0.3, 0.3)


def m_generator(m):
    m.part("base-tank", "Base and fuel tank", "A steel frame with the diesel tank built into it.", move=(0, -0.5, 0), role="support").box("dark", -1.6, 1.6, 0, 0.3, -0.55, 0.55)
    eng = m.part("engine", "Engine", "A diesel engine. It starts by itself within seconds when the utility power fails.", move=(0, 0, 0), role="prime mover")
    eng.box("paint", -0.7, 0.5, 0.3, 1.1, -0.35, 0.35)
    eng.box("dark", -0.6, 0.4, 1.1, 1.25, -0.25, 0.25)
    alt = m.part("alternator", "Alternator", "The machine that the engine turns. It makes the electric power.", concept="aeco-01067", move=(0.5, 0, 0), role="generation")
    alt.cyl("paint", (0.5, 0.75, 0), (1.3, 0.75, 0), 0.35, n=24)
    alt.box("paint", 0.6, 1.2, 0.3, 0.45, -0.3, 0.3)
    rad = m.part("radiator", "Radiator and fan", "It cools the engine.", move=(-0.6, 0, 0), role="cooling")
    rad.box("aluminium", -1.2, -1.05, 0.35, 1.35, -0.45, 0.45)
    rad.cyl("dark", (-1.05, 0.85, 0), (-0.98, 0.85, 0), 0.38, n=20)
    rad.cyl("steel", (-0.98, 0.85, 0), (-0.7, 0.85, 0), 0.05, n=10)
    ex = m.part("exhaust", "Exhaust and silencer", "The exhaust pipe with a silencer.", move=(0, 0.6, 0), role="exhaust")
    ex.cyl("galvanized", (-0.3, 1.25, 0.15), (-0.3, 1.5, 0.15), 0.05, n=12)
    ex.cyl("galvanized", (-0.6, 1.55, 0.15), (0.5, 1.55, 0.15), 0.12, n=16)
    m.part("control-panel", "Control panel", "It watches the utility supply, starts the engine and shows what the set is doing.", move=(0.6, 0.3, 0.5), role="control").box("paint", 1.3, 1.55, 0.6, 1.3, -0.3, 0.3)
    m.part("battery", "Starting battery", "A battery for the starter motor, kept charged at all times.", move=(0, 0, 0.7), role="starting").box("dark", -0.2, 0.2, 0.3, 0.5, 0.38, 0.52)


def m_luminaire(m):
    m.cut = (-1, 0, 0, 0.0)
    m.part("housing", "Housing", "A steel pan, 600 by 600 mm, that lies in the ceiling grid.", move=(0, 0.3, 0), role="housing").solid(
        "paint", cut(solid_box(-0.297, 0.297, 0, 0.08, -0.297, 0.297), solid_box(-0.29, 0.29, -0.1, 0.073, -0.29, 0.29)))
    led = m.part("led-boards", "LED boards", "Strips of light-emitting diodes on the inside of the pan. They are the light source.", move=(0, 0.05, 0), role="light source")
    for z in (-0.18, 0, 0.18):
        led.box("chrome", -0.27, 0.27, 0.066, 0.073, z - 0.02, z + 0.02)
    m.part("diffuser", "Diffuser", "A milky sheet across the opening. It spreads the light of the small bright LEDs into an even glow, so that it does not dazzle.",
           move=(0, -0.3, 0), role="optics").box("glass", -0.288, 0.288, 0.004, 0.01, -0.288, 0.288)
    m.part("driver", "Driver", "A small power supply on the back. It turns the mains supply into the steady low-voltage current that LEDs need, and it dims them.",
           move=(0, 0.6, 0), role="power").box("dark", -0.1, 0.1, 0.08, 0.115, -0.25, -0.17)
    m.part("frame", "Frame", "The rim that shows in the ceiling.", move=(0, -0.15, 0), role="trim").solid("paint", frame_ring(-0.297, 0.297, -0.297, 0.297, 0, 0.004, 0.012).rotate((90, 0, 0)))


def m_wire_and_cable(m):
    m.part("jacket", "Jacket", "The outer sheath. It holds the conductors together and protects them from damage.", move=(-0.5, 0, 0), role="protection").solid(
        "plastic", cut(solid(lambda s: s.cyl(None, (-0.6, 0, 0), (0.0, 0, 0), 0.03, n=20)), solid(lambda s: s.cyl(None, (-1, 0, 0), (1, 0, 0), 0.025, n=20))))
    ins = m.part("insulation", "Insulation", "A plastic coat on each conductor. It keeps the conductors from touching each other, and its colour tells which is which.", move=(-0.2, 0, 0), role="insulation")
    cu = m.part("conductors", "Conductors", "Strands of copper. They carry the current. A thicker conductor carries more current without overheating.", move=(0.2, 0, 0), role="conductor")
    gnd = m.part("ground-wire", "Ground wire", "A bare copper wire. It carries no current in normal use; in a fault it gives the current a safe path, so that the breaker trips.", move=(0.3, 0.1, 0), role="grounding")
    for i in range(3):
        a = 2 * math.pi * i / 3 + 0.5
        y, z = 0.0125 * math.cos(a), 0.0125 * math.sin(a)
        ins.solid("dark", cut(solid(lambda s: s.cyl(None, (-0.6, y, z), (0.25, y, z), 0.0095, n=14)), solid(lambda s: s.cyl(None, (-1, y, z), (1, y, z), 0.006, n=14))))
        cu.cyl("chrome", (-0.6, y, z), (0.45, y, z), 0.006, n=12)
    gnd.cyl("chrome", (-0.6, 0, 0), (0.4, 0, 0), 0.003, n=8)


def m_ups(m):
    m.poster_pull = 1.0
    m.part("cabinet", "Cabinet", "A steel cabinet about the size of a tall cupboard.", move=(0, 0, -0.4), role="enclosure").solid("paint", cabinet(-0.4, 0.4, 0, 1.9, -0.4, 0.4))
    m.part("rectifier", "Rectifier", "It turns the alternating current of the utility into direct current, which charges the batteries and feeds the inverter.",
           move=(0, 0, 0.3), role="conversion", order="1").box("galvanized", -0.34, 0.34, 1.45, 1.8, -0.3, 0.3)
    bat = m.part("batteries", "Batteries", "Shelves of batteries. When the utility fails they feed the inverter at once, for the minutes it takes a generator to start.", move=(0, 0, 0.6), role="energy storage", order="2")
    for y in (0.08, 0.42, 0.76):
        for x in (-0.33, -0.1, 0.13):
            bat.box("dark", x, x + 0.2, y, y + 0.26, -0.3, 0.3)
    m.part("inverter", "Inverter", "It turns the direct current back into clean alternating current for the load. The load is always fed from here, so it sees no break.",
           move=(0, 0, 0.3), role="conversion", order="3").box("galvanized", -0.34, 0.34, 1.08, 1.4, -0.3, 0.3)
    m.part("bypass", "Static bypass", "A fast switch that connects the load straight to the utility if the unit itself fails or is serviced.",
           move=(0, 0.3, 0.3), role="switching").box("steel", -0.34, 0.34, 1.82, 1.87, -0.3, 0.3)
    door = m.part("door", "Door and display", "The door, with a display that shows the load and the battery time left.", move=(0, 0, 1.0), role="cover")
    door.box("paint", -0.4, 0.4, 0, 1.9, 0.4, 0.42)
    door.box("dark", -0.15, 0.15, 1.45, 1.65, 0.42, 0.425)


def m_conduit(m):
    m.part("conduit", "Conduit", "A thin steel tube, bent to turn a corner. Wires are pulled through it after it is fixed.", move=(0, 0, 0), role="raceway").solid(
        "galvanized", cut(join([solid(lambda s: s.cyl(None, (-0.9, 0, 0), (0.3, 0, 0), 0.0135, n=16)), solid(lambda s: s.cyl(None, (0.45, 0.15, 0), (0.45, 0.8, 0), 0.0135, n=16))]),
                          solid(lambda s: s.cyl(None, (-1, 0, 0), (0.31, 0, 0), 0.0115, n=16)), solid(lambda s: s.cyl(None, (0.45, 0.14, 0), (0.45, 1, 0), 0.0115, n=16))))
    m.parts[-1].tube("galvanized", [(0.3 + 0.15 * math.sin(math.pi / 2 * i / 8), 0.15 - 0.15 * math.cos(math.pi / 2 * i / 8), 0) for i in range(9)], 0.0135, n=16)
    m.part("coupling", "Coupling", "A short sleeve that joins two lengths.", move=(0, 0.15, 0), role="fitting").solid(
        "steel", cut(solid(lambda s: s.cyl(None, (-0.5, 0, 0), (-0.44, 0, 0), 0.018, n=16)), solid(lambda s: s.cyl(None, (-1, 0, 0), (0, 0, 0), 0.0136, n=16))))
    straps = m.part("straps", "Straps", "Clips that fix the conduit to the wall or the ceiling at set distances.", move=(0, 0, 0.2), role="support")
    for x in (-0.7, -0.1):
        straps.box("steel", x - 0.012, x + 0.012, -0.016, 0.016, -0.02, 0.016)
    box = m.part("box", "Junction box", "A steel box where the conduit ends. Wires are joined here, or a device is mounted on it.", concept="aeco-01066", move=(0, 0.3, 0), role="termination")
    box.solid("galvanized", cabinet(0.4, 0.5, 0.8, 0.9, -0.025, 0.03, t=0.002))
    wires = m.part("wires", "Wires", "Three insulated wires in the tube.", concept="aeco-00828", move=(-0.4, 0, 0), role="conductor")
    for dy, dz in ((0.004, 0), (-0.003, 0.004), (-0.003, -0.004)):
        wires.cyl("dark", (-1.1, dy, dz), (-0.6, dy, dz), 0.003, n=6)


def m_receptacle(m):
    m.part("box", "Device box", "A box set in the wall. The cable or conduit of the circuit ends in it.", move=(0, 0, -0.12), role="enclosure").solid("galvanized", cabinet(-0.028, 0.028, -0.05, 0.05, -0.05, 0, t=0.002))
    body = m.part("receptacle", "Receptacle", "The device itself, with two outlets. Each has two slots for the blades of a plug and a round hole for its ground pin.", move=(0, 0, 0), role="device")
    slots = []
    for y in (-0.02, 0.02):
        slots += [solid_box(-0.0075, -0.0055, y - 0.002, y + 0.006, 0, 1), solid_box(0.0055, 0.0075, y - 0.002, y + 0.005, 0, 1), solid(lambda s: s.cyl(None, (0, y - 0.008, 0), (0, y - 0.008, 1), 0.0025, n=10))]
    body.solid("paint", cut(join([solid_box(-0.017, 0.017, -0.036, 0.036, -0.02, 0.008), solid_box(-0.017, 0.017, -0.036, 0.036, 0.008, 0.012)]), *slots))
    m.part("yoke", "Mounting strap", "A metal strap behind the face. It is screwed to the box and bonded to ground.", move=(0, 0, -0.04), role="mounting").box("chrome", -0.01, 0.01, -0.052, 0.052, 0.0, 0.002)
    term = m.part("terminals", "Terminal screws", "Screws on the sides, where the hot, the neutral and the ground wire are fixed.", concept="aeco-00828", move=(0.05, 0, 0), role="termination")
    for y in (-0.015, 0.015):
        for s in (-1, 1):
            term.cyl("chrome", (s * 0.017, y, -0.01), (s * 0.021, y, -0.01), 0.004, n=8)
    m.part("cover-plate", "Cover plate", "The plate on the wall around the outlets.", move=(0, 0, 0.1), role="cover").solid(
        "plastic", cut(solid_box(-0.035, 0.035, -0.057, 0.057, 0.008, 0.011), solid_box(-0.0175, 0.0175, -0.0365, 0.0365, 0, 1)))


def m_electric_motor(m):
    m.cut = (0, 0, -1, 0.0)
    m.part("frame", "Frame", "A cast housing with cooling fins and feet.", move=(0, 0, 0), role="housing").solid(
        "paint", cut(join([solid(lambda s: s.cyl(None, (-0.2, 0.16, 0), (0.2, 0.16, 0), 0.15, n=28)), solid_box(-0.15, 0.15, 0, 0.04, -0.14, 0.14)]),
                     solid(lambda s: s.cyl(None, (-0.18, 0.16, 0), (0.18, 0.16, 0), 0.13, n=28)), solid(lambda s: s.cyl(None, (-1, 0.16, 0), (1, 0.16, 0), 0.02, n=12))))
    m.part("stator", "Stator", "A ring of steel with coils of copper wire in it. It does not move. Current in the coils makes a magnetic field that turns round and round.",
           concept="aeco-00828", move=(0, 0, 0), role="field").solid("chrome", cut(solid(lambda s: s.cyl(None, (-0.13, 0.16, 0), (0.13, 0.16, 0), 0.13, n=28)), solid(lambda s: s.cyl(None, (-1, 0.16, 0), (1, 0.16, 0), 0.085, n=28))))
    m.part("rotor", "Rotor", "A steel drum on the shaft. The turning field of the stator drags it round.", move=(0.5, 0, 0), role="rotating part").cyl("steel", (-0.12, 0.16, 0), (0.12, 0.16, 0), 0.082, n=24)
    m.part("shaft", "Shaft", "It carries the rotor and comes out at one end, where the fan, pump or gearbox is fixed to it.", move=(0.5, 0, 0), role="output").cyl("steel", (-0.26, 0.16, 0), (0.36, 0.16, 0), 0.018, n=12)
    fan = m.part("fan-and-cover", "Fan and cover", "A small fan on the back of the shaft. It blows air over the fins.", move=(-0.3, 0, 0), role="cooling")
    fan.solid("dark", cut(solid(lambda s: s.cyl(None, (-0.3, 0.16, 0), (-0.2, 0.16, 0), 0.15, n=28)), solid(lambda s: s.cyl(None, (-0.29, 0.16, 0), (-0.1, 0.16, 0), 0.14, n=28))))
    fan.cyl("galvanized", (-0.26, 0.16, 0), (-0.23, 0.16, 0), 0.12, n=16)
    m.part("terminal-box", "Terminal box", "The box where the supply cable is connected.", move=(0, 0.3, 0), role="connection").box("paint", -0.07, 0.07, 0.3, 0.38, -0.06, 0.06)


def m_circuit_breaker(m):
    m.cut = (-1, 0, 0, 0.0)
    m.part("case", "Case", "A moulded plastic case.", move=(0, 0, 0), role="enclosure").solid(
        "dark", cut(solid_box(-0.009, 0.009, 0, 0.09, 0, 0.07), solid_box(-0.007, 0.007, 0.004, 0.086, 0.004, 0.066), solid_box(-0.004, 0.004, 0.035, 0.055, 0.06, 1)))
    m.part("handle", "Handle", "The switch. Up is on and down is off. After a trip it rests in the middle, and a person resets it by hand.", move=(0, 0, 0.05), role="operation").box("paint", -0.0035, 0.0035, 0.04, 0.05, 0.05, 0.082)
    con = m.part("contacts", "Contacts", "A fixed and a moving piece of metal. Touching, they pass the current; pulled apart, they break the circuit.", move=(0, 0, 0), role="switching")
    con.box("chrome", -0.004, 0.004, 0.062, 0.066, 0.03, 0.045)
    con.bar("chrome", (0, 0.045, 0.045), (0, 0.062, 0.04), 0.006, 0.003, up=(1, 0, 0))
    m.part("bimetal", "Bimetal strip", "A strip of two metals. A current that stays a little too high warms it until it bends and trips the latch.",
           move=(0, 0, 0), role="trip", detects="overload").box("galvanized", -0.003, 0.003, 0.012, 0.04, 0.02, 0.022)
    m.part("coil", "Magnetic coil", "A coil of thick wire. The sudden rush of a short circuit makes it a strong magnet, which trips the latch at once.",
           move=(0, 0, 0), role="trip", detects="short circuit").cyl("chrome", (0, 0.012, 0.035), (0, 0.034, 0.035), 0.006, n=12)
    m.part("arc-chute", "Arc chute", "A stack of small steel plates. When the contacts part, a spark jumps between them; the plates split it up and cool it until it goes out.",
           move=(0, 0, 0), role="arc quenching").box("steel", -0.006, 0.006, 0.07, 0.084, 0.012, 0.03)
    term = m.part("terminals", "Terminals", "A clip at one end grips the bus bar of the panel. A screw at the other end holds the wire of the circuit.", move=(0, 0.02, 0), role="connection")
    term.box("chrome", -0.005, 0.005, 0.0, 0.01, 0.006, 0.016)
    term.box("chrome", -0.005, 0.005, 0.08, 0.09, 0.006, 0.016)


def m_sprinkler_head(m):
    m.part("pipe", "Branch pipe", "A piece of the pipe that feeds the sprinkler. It is always full of water under pressure.", concept="aeco-00813", move=(0, 0.04, 0), role="supply").cyl("steel", (-0.1, 0.045, 0), (0.1, 0.045, 0), 0.017, n=16)
    m.part("body", "Body", "A threaded brass fitting with a hole of about 12 mm, the orifice.", move=(0, 0, 0), role="nozzle").solid(
        "chrome", cut(join([solid(lambda s: s.cyl(None, (0, 0.0, 0), (0, 0.03, 0), 0.011, n=16)), solid(lambda s: s.hex_prism(None, (0, -0.008, 0), 0.014, 0.008))]),
                      solid(lambda s: s.cyl(None, (0, -0.1, 0), (0, 0.1, 0), 0.006, n=12))))
    m.part("cap", "Cap", "A small plug that holds the water back.", move=(0, -0.02, 0.03), role="closure").cyl("chrome", (0, -0.012, 0), (0, -0.008, 0), 0.007, n=12)
    m.part("bulb", "Glass bulb", "A thin glass bulb full of liquid. At about 68 °C the liquid has swelled enough to burst the glass; the cap falls away and the water flows. Only the heads near the fire open.",
           move=(0, -0.025, 0.06), role="heat-sensitive element").cyl("glass", (0, -0.036, 0), (0, -0.012, 0), 0.0025, r1=0.0035, n=10)
    arms = m.part("frame-arms", "Frame arms", "Two arms that reach from the body down to the deflector and hold the bulb in place.", move=(0, 0, 0), role="frame")
    for s in (-1, 1):
        arms.tube("chrome", [(s * 0.011, -0.006, 0), (s * 0.016, -0.02, 0), (s * 0.012, -0.034, 0), (s * 0.003, -0.04, 0)], 0.0022, n=8)
    m.part("deflector", "Deflector", "A toothed disc. The jet of water strikes it and breaks into a wide umbrella of drops.", move=(0, -0.04, 0), role="spray pattern").solid(
        "chrome", cut(solid(lambda s: s.cyl(None, (0, -0.043, 0), (0, -0.04, 0), 0.02, n=24)),
                      *[solid_box(-0.0015, 0.0015, -0.1, 0.1, 0.012, 0.03).rotate((0, 30 * i, 0)) for i in range(12)]))


def m_fire_extinguisher(m):
    m.cut = (0, 0, -1, 0.0)
    m.part("cylinder", "Cylinder", "A steel bottle that holds the agent under pressure.", move=(0, 0, 0), role="vessel").solid(
        "paint", cut(solid_loft([ellipse((0, y, 0), r, r, n=24) for y, r in ((0, 0.07), (0.01, 0.08), (0.38, 0.08), (0.43, 0.06), (0.46, 0.025))]),
                     solid_loft([ellipse((0, y, 0), r, r, n=24) for y, r in ((0.006, 0.07), (0.012, 0.076), (0.38, 0.076), (0.428, 0.056), (0.47, 0.018))])))
    m.part("agent", "Agent", "Dry chemical powder, with nitrogen above it to push it out.", move=(0, 0, 0), role="content").cyl("gypsum", (0, 0.012, 0), (0, 0.3, 0), 0.075, n=24)
    m.part("siphon-tube", "Siphon tube", "A tube from the valve down to the bottom, so that the powder is driven out and not only the gas.", move=(0, 0, 0), role="discharge").cyl("plastic", (0, 0.03, 0), (0, 0.47, 0), 0.008, n=10)
    valve = m.part("valve-and-handle", "Valve and handle", "Squeezing the two levers together opens the valve. The lower lever is also the carrying handle.", concept="aeco-00814", move=(0, 0.15, 0), role="operation")
    valve.cyl("chrome", (0, 0.46, 0), (0, 0.52, 0), 0.022, n=14)
    valve.bar("dark", (-0.01, 0.5, 0), (-0.12, 0.5, 0), 0.025, 0.006)
    valve.bar("dark", (-0.01, 0.53, 0), (-0.13, 0.56, 0), 0.025, 0.006)
    m.part("safety-pin", "Safety pin", "A pin with a ring through the handle. It must be pulled out before the levers can be squeezed.", move=(0, 0.3, 0.1), role="safety").tube(
        "steel", [(-0.04 + 0.015 * math.cos(math.pi / 6 * i), 0.515 + 0.015 * math.sin(math.pi / 6 * i), 0.03) for i in range(13)], 0.0018, n=6)
    m.part("gauge", "Pressure gauge", "A small dial. The needle in the green says the extinguisher is charged.", move=(0, 0.15, 0.15), role="indicator").cyl("chrome", (0, 0.49, 0.02), (0, 0.49, 0.035), 0.016, n=14)
    hose = m.part("hose", "Hose and nozzle", "The powder leaves through the hose. One aims it at the base of the fire.", move=(0.15, 0.1, 0), role="discharge")
    hose.tube("dark", [(0.02, 0.49, 0), (0.07, 0.5, 0), (0.1, 0.45, 0), (0.1, 0.3, 0), (0.1, 0.2, 0)], 0.009, n=10)


def m_smoke_detector(m):
    m.cut = (0, 0, -1, 0.0)
    m.part("base", "Base", "A plate screwed to the ceiling. The wires of the alarm circuit end on it, and the head twists onto it.", move=(0, 0.06, 0), role="mounting").cyl("plastic", (0, 0.045, 0), (0, 0.055, 0), 0.052, n=28)
    m.part("cover", "Cover", "The shell of the head, with slots all round that let the room air drift in.", move=(0, 0, 0), role="enclosure").solid(
        "plastic", cut(solid_loft([ellipse((0, y, 0), r, r, n=28) for y, r in ((0, 0.03), (0.012, 0.048), (0.045, 0.05))]),
                       solid_loft([ellipse((0, y, 0), r, r, n=28) for y, r in ((0.003, 0.027), (0.014, 0.045), (0.05, 0.047))]),
                       *[solid_box(-0.06, 0.06, 0.016, 0.024, -0.004, 0.004).rotate((0, 30 * i, 0)) for i in range(6)]))
    m.part("chamber", "Sensing chamber", "A small dark chamber. Smoke can get in but light cannot.", move=(0, -0.04, 0), role="sensing").solid(
        "dark", cut(solid(lambda s: s.cyl(None, (0, 0.008, 0), (0, 0.03, 0), 0.025, n=20)), solid(lambda s: s.cyl(None, (0, 0.006, 0), (0, 0.028, 0), 0.023, n=20))))
    m.part("light-source", "Light source", "A small LED that shines across the chamber, past the sensor and not at it.", move=(0, -0.04, 0), role="sensing").box("chrome", -0.02, -0.014, 0.014, 0.022, -0.004, 0.004)
    m.part("photo-sensor", "Photo sensor", "It sits to one side of the beam and normally sees nothing. Smoke in the chamber scatters light onto it, and that sets off the alarm.",
           move=(0, -0.04, 0), role="sensing").box("chrome", 0.004, 0.01, 0.014, 0.022, 0.012, 0.018)
    m.part("circuit-board", "Circuit board", "The electronics that read the sensor and signal the fire alarm control panel.", concept="aeco-00832", move=(0, 0.03, 0), role="electronics").cyl("galvanized", (0, 0.032, 0), (0, 0.035, 0), 0.042, n=24)
    m.part("indicator", "Indicator light", "A light that blinks to show the detector is working and stays on when it is in alarm.", move=(0, -0.03, 0.03), role="indicator").cyl("chrome", (0.02, -0.001, 0.015), (0.02, 0.004, 0.015), 0.003, n=8)


def m_facp(m):
    m.poster_pull = 1.0
    m.part("cabinet", "Cabinet", "A locked steel cabinet on the wall, usually red.", move=(0, 0, -0.3), role="enclosure").solid("paint", cabinet(-0.25, 0.25, 0, 0.7, 0, 0.12, t=0.006))
    m.part("main-board", "Main board", "The processor. It decides what an incoming signal means and what to do about it.", move=(0, 0, 0), role="logic").box("galvanized", -0.21, 0.05, 0.3, 0.66, 0.01, 0.02)
    m.part("loop-cards", "Detector circuits", "Terminals for the circuits that run out to the detectors and manual pull stations.", concept="aeco-00831", move=(0.15, 0, 0), role="inputs").box("galvanized", 0.07, 0.21, 0.5, 0.66, 0.01, 0.025)
    m.part("notification-circuits", "Notification circuits", "Terminals for the circuits that drive the horns and strobes.", concept="aeco-00833", move=(0.15, 0, 0), role="outputs").box("galvanized", 0.07, 0.21, 0.3, 0.46, 0.01, 0.025)
    m.part("power-supply", "Power supply", "It turns mains power into the low voltage the system runs on, and charges the batteries.", move=(0, 0, 0.15), role="power").box("steel", -0.21, -0.02, 0.2, 0.28, 0.01, 0.06)
    bat = m.part("batteries", "Standby batteries", "Two batteries that keep the whole system working for a day or more if the mains fails.", move=(0, 0, 0.3), role="power")
    for x in (-0.2, 0.02):
        bat.box("dark", x, x + 0.18, 0.01, 0.17, 0.01, 0.09)
    door = m.part("door", "Door and display", "The door, with a display and keys behind a window. Here the fire service reads where the alarm is, and silences or resets it.", move=(0, 0, 0.6), role="operation")
    door.box("paint", -0.26, 0.26, -0.01, 0.71, 0.12, 0.128)
    door.box("dark", -0.18, 0.1, 0.45, 0.6, 0.128, 0.131)
    door.box("glass", -0.18, 0.18, 0.3, 0.4, 0.128, 0.13)


def m_notification_appliance(m):
    m.part("back-box", "Back box", "A box in the wall where the alarm circuit ends.", move=(0, 0, -0.12), role="mounting").solid("galvanized", cabinet(-0.05, 0.05, -0.05, 0.05, -0.05, 0, t=0.002))
    m.part("housing", "Housing", "A red or white plastic case on the wall, marked FIRE.", move=(0, 0, 0), role="enclosure").solid(
        "paint", cut(solid_box(-0.06, 0.06, -0.07, 0.07, 0, 0.035), solid_box(-0.055, 0.055, -0.065, 0.065, -0.1, 0.03), solid_box(-0.04, 0.04, 0.0, 0.05, 0, 1),
                     *[solid_box(-0.035, 0.035, -0.055 + 0.012 * i, -0.049 + 0.012 * i, 0, 1) for i in range(4)]))
    m.part("strobe", "Strobe", "A flash tube behind a clear lens. It flashes about once a second, for people who cannot hear the horn.", move=(0, 0.02, 0.12), role="visible signal").solid(
        "glass", solid_loft([[(-0.04, 0.0, 0.03), (0.04, 0.0, 0.03), (0.04, 0.05, 0.03), (-0.04, 0.05, 0.03)], [(-0.025, 0.01, 0.055), (0.025, 0.01, 0.055), (0.025, 0.04, 0.055), (-0.025, 0.04, 0.055)]]))
    m.part("reflector", "Reflector and flash tube", "The tube that makes the flash, with a mirror behind it.", move=(0, 0.02, 0.06), role="visible signal").box("chrome", -0.038, 0.038, 0.002, 0.048, 0.02, 0.029)
    m.part("horn", "Horn", "A sounder behind the slots. It makes the loud, patterned tone that means leave the building.", move=(0, -0.02, 0.06), role="audible signal").cyl("dark", (0, -0.035, 0.005), (0, -0.035, 0.028), 0.022, n=16)
    m.part("circuit-board", "Circuit board", "The electronics, with a switch that sets how bright the flash is.", move=(0, 0, -0.05), role="electronics").box("galvanized", -0.05, 0.05, -0.06, 0.06, 0.0, 0.004)


def m_network_switch(m):
    m.poster_pull = 1.0
    m.part("chassis", "Chassis", "A flat steel case, 440 mm wide and 44 mm high, one unit of a rack.", move=(0, 0, 0), role="enclosure").solid(
        "paint", cut(solid_box(-0.22, 0.22, 0, 0.044, -0.13, 0.13), solid_box(-0.217, 0.217, 0.003, 0.2, -0.127, 0.127)))
    m.part("lid", "Lid", "The top cover.", move=(0, 0.12, 0), role="enclosure").box("paint", -0.22, 0.22, 0.044, 0.046, -0.13, 0.13)
    ports = m.part("ports", "Ports", "Twenty-four sockets for data cables. Each connects one computer, phone, camera or access point, and many also feed it power over the same cable.",
                   move=(0, 0, 0.12), role="connection")
    for i in range(12):
        for y in (0.006, 0.024):
            ports.box("dark", -0.2 + 0.027 * i, -0.2 + 0.027 * i + 0.022, y, y + 0.015, 0.11, 0.132)
    up = m.part("uplinks", "Uplink ports", "Four faster ports for the fibre links to the rest of the network.", move=(0.06, 0, 0.12), role="connection")
    for i in range(4):
        up.box("chrome", 0.14 + 0.018 * i, 0.14 + 0.018 * i + 0.014, 0.012, 0.03, 0.11, 0.132)
    m.part("main-board", "Main board", "The switching chip and its memory. It reads the address on each packet of data and sends it out of the right port only.",
           move=(0, 0.06, 0), role="logic").box("galvanized", -0.2, 0.1, 0.006, 0.012, -0.11, 0.1)
    m.part("power-supply", "Power supply", "It powers the switch and the devices fed through the ports.", move=(0.1, 0.06, 0), role="power").box("steel", 0.12, 0.21, 0.004, 0.04, -0.12, 0.05)
    fans = m.part("fans", "Fans", "Small fans that pull air through the case.", move=(0, 0.06, -0.08), role="cooling")
    for x in (-0.15, -0.09):
        fans.box("dark", x, x + 0.04, 0.004, 0.04, -0.125, -0.11)
    ears = m.part("rack-ears", "Rack ears", "Brackets that bolt the switch into an equipment rack.", move=(0, 0, 0.05), role="mounting")
    for s in (-1, 1):
        ears.box("steel", min(s * 0.22, s * 0.241), max(s * 0.22, s * 0.241), 0, 0.044, 0.127, 0.13)


def m_wireless_access_point(m):
    m.cut = (0, 0, -1, 0.0)
    m.part("bracket", "Mounting bracket", "A plate fixed to the ceiling. The unit clips onto it.", move=(0, 0.06, 0), role="mounting").box("steel", -0.06, 0.06, 0.04, 0.043, -0.06, 0.06)
    m.part("cover", "Cover", "A smooth plastic shell. Radio waves pass through it.", move=(0, -0.05, 0), role="enclosure").solid(
        "plastic", cut(solid_loft([ellipse((0, y, 0), r, r, n=32) for y, r in ((0, 0.085), (0.012, 0.1), (0.03, 0.1))]),
                       solid_loft([ellipse((0, y, 0), r, r, n=32) for y, r in ((0.003, 0.082), (0.014, 0.097), (0.04, 0.097))])))
    m.part("back-plate", "Back plate", "The metal back. It also carries away the heat of the electronics.", move=(0, 0.03, 0), role="enclosure").cyl("galvanized", (0, 0.03, 0), (0, 0.04, 0), 0.1, n=32)
    m.part("circuit-board", "Circuit board", "The radios and the processor.", move=(0, 0, 0), role="electronics").cyl("galvanized", (0, 0.022, 0), (0, 0.025, 0), 0.085, n=24)
    ant = m.part("antennas", "Antennas", "Small metal antennas around the edge of the board. They send and receive the Wi-Fi signals, several at once.", move=(0, -0.02, 0), role="radio")
    for i in range(4):
        a = math.pi / 2 * i + math.pi / 4
        ant.bar("chrome", (0.07 * math.cos(a), 0.008, 0.07 * math.sin(a)), (0.07 * math.cos(a), 0.022, 0.07 * math.sin(a)), 0.02, 0.002, up=(math.cos(a), 0, math.sin(a)))
    m.part("ethernet-port", "Data port", "One socket for the cable from the network switch. The same cable brings the power.", concept="aeco-00834", move=(0, 0.04, 0), role="connection").box("dark", -0.008, 0.008, 0.025, 0.038, 0.03, 0.05)
    m.part("status-light", "Status light", "A small light that shows the unit is working.", move=(0, -0.07, 0), role="indicator").cyl("chrome", (0, -0.001, 0.06), (0, 0.004, 0.06), 0.004, n=8)


def m_ip_camera(m):
    m.cut = (0, 0, -1, 0.0)
    m.part("base", "Base", "The housing, fixed to a ceiling or a wall. The data cable comes in through its back.", move=(0, 0.05, 0), role="mounting").solid(
        "paint", cut(solid(lambda s: s.cyl(None, (0, 0, 0), (0, 0.05, 0), 0.065, n=28)), solid(lambda s: s.cyl(None, (0, -0.01, 0), (0, 0.045, 0), 0.06, n=28))))
    m.part("dome", "Dome", "A clear or smoked bubble. It protects the lens and hides which way it points.", move=(0, -0.06, 0), role="protection").solid(
        "glass", cut(solid_loft([ellipse((0, -0.05 * math.sin(math.pi / 2 * i / 6), 0), 0.055 * math.cos(math.pi / 2 * i / 6) + 0.001, 0.055 * math.cos(math.pi / 2 * i / 6) + 0.001, n=24) for i in range(7)]),
                     solid_loft([ellipse((0, 0.002 - 0.048 * math.sin(math.pi / 2 * i / 6), 0), 0.052 * math.cos(math.pi / 2 * i / 6) + 0.0005, 0.052 * math.cos(math.pi / 2 * i / 6) + 0.0005, n=24) for i in range(7)])))
    m.part("gimbal", "Gimbal", "A cradle that lets the installer aim the camera and then holds it.", move=(0, 0, 0), role="aiming").solid(
        "dark", cut(solid(lambda s: s.cyl(None, (-0.03, -0.012, 0), (0.03, -0.012, 0), 0.03, n=20)), solid(lambda s: s.cyl(None, (-0.024, -0.012, 0), (0.024, -0.012, 0), 0.035, n=20))))
    m.part("lens", "Lens", "It gathers the light of the scene onto the sensor.", move=(0, -0.02, 0.03), role="optics").cyl("dark", (0, -0.012, 0), (0, -0.034, 0.022), 0.012, n=16)
    m.part("image-sensor", "Image sensor and board", "A chip that turns the picture into data. The board compresses the video and sends it over the network.", move=(0, 0, 0), role="electronics").box("galvanized", -0.02, 0.02, -0.014, 0.01, -0.02, 0.0)
    led = m.part("infrared-leds", "Infrared lights", "Small lamps that light the scene with light people cannot see, so that the camera sees in the dark.", move=(0, -0.01, 0), role="illumination")
    for s in (-1, 1):
        led.cyl("chrome", (s * 0.04, -0.006, 0.02), (s * 0.04, -0.001, 0.02), 0.005, n=8)
    m.part("ethernet-port", "Data port", "One cable to the network switch carries the video out and the power in.", concept="aeco-00834", move=(0, 0.08, 0), role="connection").box("dark", -0.008, 0.008, 0.03, 0.045, -0.04, -0.02)


def m_card_reader(m):
    m.poster_pull = 1.0
    m.part("back-box", "Back box", "A box in the wall beside the door, where the cable from the door controller ends.", move=(0, 0, -0.1), role="mounting").solid("galvanized", cabinet(-0.025, 0.025, -0.05, 0.05, -0.04, 0, t=0.002))
    m.part("mounting-plate", "Mounting plate", "A plate screwed to the box. The reader hooks onto it.", move=(0, 0, -0.03), role="mounting").box("steel", -0.035, 0.035, -0.06, 0.06, 0, 0.002)
    m.part("circuit-board", "Circuit board", "The electronics. They read the number that the card sends and pass it to the controller, which decides whether to open the door.",
           concept="aeco-00640", move=(0, 0, 0.03), role="electronics").box("galvanized", -0.032, 0.032, -0.055, 0.055, 0.004, 0.007)
    m.part("antenna", "Antenna coil", "A flat coil of wire. Its field powers the chip in a card held near it, and picks up the card's answer.", move=(0, 0, 0.06), role="radio").solid(
        "chrome", frame_ring(-0.03, 0.03, -0.05, 0.05, 0.009, 0.011, 0.004))
    m.part("cover", "Cover", "A sealed plastic face.", move=(0, 0, 0.1), role="enclosure").solid(
        "dark", cut(solid_box(-0.04, 0.04, -0.065, 0.065, 0.002, 0.02), solid_box(-0.036, 0.036, -0.061, 0.061, -0.1, 0.016)))
    m.part("status-light", "Status light", "A light bar: red for locked, green when the card is accepted. A beeper sounds with it.", move=(0, 0.02, 0.13), role="indicator").box("chrome", -0.02, 0.02, 0.045, 0.05, 0.02, 0.0215)


def m_electrified_lock(m):
    m.part("frame", "Door frame", "A piece of the jamb, cut out for the strike.", concept="aeco-00800", move=(-0.06, 0, 0), role="surround").solid(
        "paint", cut(solid_box(-0.05, 0, -0.15, 0.15, -0.05, 0.05), solid_box(-0.03, 0.01, -0.08, 0.08, -0.016, 0.016)))
    m.part("strike-body", "Strike body", "A case let into the jamb, in place of a plain strike plate.", move=(0, 0, 0), role="housing").solid(
        "steel", cut(solid_box(-0.03, 0, -0.08, 0.08, -0.016, 0.016), solid_box(-0.025, 0.01, -0.03, 0.03, -0.012, 0.02)))
    m.part("keeper", "Keeper", "A hinged gate at the front of the strike. It holds the latch bolt of the door. When it is released it swings out of the way, and the door can be pushed open without turning the handle.",
           move=(0.04, 0, 0.04), role="release").box("chrome", -0.004, 0.0, -0.03, 0.03, 0.006, 0.016)
    m.part("solenoid", "Solenoid", "An electromagnet. A signal from the access control system makes it pull back the pin that blocks the keeper.",
           concept="aeco-00640", move=(0, -0.08, 0), role="actuation").cyl("chrome", (-0.015, -0.07, 0), (-0.015, -0.035, 0), 0.009, n=12)
    m.part("faceplate", "Faceplate", "The plate that shows on the edge of the jamb.", move=(0.07, 0, 0), role="trim").solid(
        "chrome", cut(solid_box(0, 0.003, -0.1, 0.1, -0.02, 0.02), solid_box(-0.01, 0.01, -0.03, 0.03, -0.012, 0.02)))
    wires = m.part("wires", "Wires", "Two wires from the power supply and the door controller.", concept="aeco-00828", move=(-0.02, -0.12, 0), role="power")
    for z in (-0.004, 0.004):
        wires.cyl("dark", (-0.015, -0.14, z), (-0.015, -0.07, z), 0.002, n=6)
    latch = m.part("latch-bolt", "Latch bolt", "The bolt of the lock in the door, shown where it sits when the door is shut.", concept="aeco-00803", move=(0.12, 0, 0), role="locking")
    latch.box("chrome", -0.018, 0.03, -0.012, 0.012, -0.008, 0.005)
    latch.box("wood", 0.012, 0.09, -0.12, 0.12, -0.022, 0.022)


# ---- Batch 3, group 3: construction machines and site equipment ----
def wheels(part, xs, y, zs, r, w, mat="dark"):
    """Wheels on axles along z: one at each x and each z."""
    for x in xs:
        for z in zs:
            part.cyl(mat, (x, y, z - w / 2), (x, y, z + w / 2), r, n=20)


def tracks(part, x0, x1, h, zs, w, mat="dark"):
    """Crawler tracks along x, one at each z, resting on the ground."""
    for z in zs:
        part.box(mat, x0 + h / 2, x1 - h / 2, 0, h, z - w / 2, z + w / 2)
        for x in (x0 + h / 2, x1 - h / 2):
            part.cyl(mat, (x, h / 2, z - w / 2), (x, h / 2, z + w / 2), h / 2, n=16)


def tripod(part, top, r, mat="yellow"):
    """Three legs from a point down to the ground."""
    for i in range(3):
        a = 2 * math.pi * i / 3 + 0.5
        part.cyl(mat, (top[0] + r * math.cos(a), 0, top[2] + r * math.sin(a)), (top[0] + 0.06 * math.cos(a), top[1], top[2] + 0.06 * math.sin(a)), 0.02, n=8)


def m_mobile_crane(m):
    m.part("carrier", "Carrier", "The truck that the crane is built on. It drives on the road from one job to the next.", move=(0, 0, 0), role="chassis").box("dark", -5.5, 5.0, 0.9, 1.6, -1.2, 1.2)
    m.parts[-1].box("paint", 3.6, 5.2, 1.6, 2.6, -1.2, 1.2)
    wheels(m.part("wheels", "Wheels", "Four axles. All of them steer, so that the long machine can turn on a tight site.", move=(0, -1.0, 0), role="travel"), (-4.2, -2.6, 1.4, 3.0), 0.6, (-1.1, 1.1), 0.6, 0.4)
    out = m.part("outriggers", "Outriggers", "Four beams that slide out sideways and press pads onto the ground. During a lift the crane stands on them and not on its tires; they are what keeps it from tipping.", move=(0, 0, 0), role="stability")
    for x in (-4.9, 0.2):
        out.box("yellow", x - 0.15, x + 0.15, 1.0, 1.3, -3.4, 3.4)
        for z in (-3.3, 3.3):
            out.cyl("steel", (x, 0.08, z), (x, 1.0, z), 0.09, n=10)
            out.box("steel", x - 0.35, x + 0.35, 0, 0.08, z - 0.35, z + 0.35)
    sup = m.part("superstructure", "Superstructure", "The upper part, on a slewing ring. It turns full circle with the boom.", move=(0, 0.8, 0), role="slewing")
    sup.cyl("steel", (-2.4, 1.6, 0), (-2.4, 1.8, 0), 1.0, n=24)
    sup.box("yellow", -4.6, -1.2, 1.8, 2.5, -1.0, 1.0)
    m.part("cab", "Crane cab", "The operator sits here for the lift.", move=(0, 0.8, 1.2), role="operation").box("glass", -2.2, -0.9, 1.8, 3.2, 0.3, 1.25)
    m.part("counterweight", "Counterweight", "Slabs of steel at the back. Their weight balances the load on the hook.", move=(-1.5, 0.8, 0), role="stability").box("steel", -5.6, -4.6, 1.8, 3.0, -1.25, 1.25)
    boom = m.part("boom", "Telescopic boom", "A box boom in sections that slide out of one another. A hydraulic cylinder raises it. The longer and flatter the boom, the less it can lift.", move=(0, 2.0, 0), role="reach")
    d = (0.819, 0.574)
    for a0, a1, w in ((0, 6.0, 0.8), (5.5, 10.5, 0.62), (10, 14.5, 0.46)):
        boom.bar("yellow", (-3.6 + d[0] * a0, 2.9 + d[1] * a0, 0), (-3.6 + d[0] * a1, 2.9 + d[1] * a1, 0), w, w)
    boom.cyl("chrome", (-1.6, 2.3, 0), (-0.2, 5.0, 0), 0.14, n=12)
    tip = (-3.6 + d[0] * 14.5, 2.9 + d[1] * 14.5)
    m.part("rope", "Hoist rope", "A steel rope from the winch, over the boom head, down to the hook block.", move=(0, 2.0, 0), role="hoisting").cyl("dark", (tip[0] + 0.2, tip[1], 0), (tip[0] + 0.2, 5.4, 0), 0.02, n=6)
    hook = m.part("hook-block", "Hook block", "A heavy block of pulleys with the hook. The load hangs from it.", move=(0.6, 1.0, 0), role="lifting")
    hook.box("yellow", tip[0] - 0.05, tip[0] + 0.45, 4.8, 5.4, -0.15, 0.15)
    hook.tube("steel", [(tip[0] + 0.2, 4.8, 0), (tip[0] + 0.2, 4.55, 0), (tip[0] + 0.35, 4.4, 0), (tip[0] + 0.2, 4.28, 0), (tip[0] + 0.05, 4.4, 0)], 0.05, n=8)


def lattice(part, x, z, w, y0, y1, mat="galvanized", step=1.5):
    """A square lattice mast: four legs with rungs and diagonals on each face."""
    c = [(x - w / 2, z - w / 2), (x + w / 2, z - w / 2), (x + w / 2, z + w / 2), (x - w / 2, z + w / 2)]
    for cx, cz in c:
        part.cyl(mat, (cx, y0, cz), (cx, y1, cz), 0.04, n=8)
    k = int(round((y1 - y0) / step))
    for i in range(k + 1):
        y = y0 + (y1 - y0) * i / k
        for j in range(4):
            a, b = c[j], c[(j + 1) % 4]
            part.cyl(mat, (a[0], y, a[1]), (b[0], y, b[1]), 0.02, n=6)
            if i < k:
                part.cyl(mat, (a[0], y, a[1]), (b[0], y + (y1 - y0) / k, b[1]), 0.02, n=6)


def m_construction_hoist(m):
    m.part("base", "Base enclosure", "A fenced base on a concrete pad, with a gate that stays locked while the car is away.", move=(0, -0.8, 0), role="support").box("concrete", -2.2, 1.2, 0, 0.2, -1.3, 1.3)
    lattice(m.part("mast", "Mast", "A steel lattice tower built of sections bolted one on another. It grows as the building grows. A toothed rack runs up one side.", move=(0.8, 0, 0), role="guide"), 0.6, 0, 0.65, 0.2, 9.2)
    m.parts[-1].box("steel", 0.22, 0.28, 0.2, 9.2, -0.04, 0.04)
    m.part("car", "Car", "A steel cage for workers and materials, with a gate at each end.", move=(-1.0, 0, 0), role="carrying").solid(
        "yellow", cut(solid_box(-1.9, 0.2, 3.0, 5.4, -0.75, 0.75), solid_box(-1.85, 0.15, 3.05, 5.35, -0.7, 0.7), solid_box(-3, -1, 3.05, 5.0, -0.6, 0.6), solid_box(-1.7, 0, 3.6, 5.0, -2, 2)))
    drive = m.part("drive", "Drive unit", "Electric motors on the roof of the car turn pinions that climb the rack on the mast. A safety brake grips the rack if the car goes too fast.", concept="aeco-01067", move=(-1.0, 0.8, 0), role="drive")
    drive.box("dark", -0.5, 0.15, 5.4, 6.0, -0.35, 0.35)
    drive.cyl("steel", (0.15, 5.7, 0), (0.25, 5.7, 0), 0.12, n=14)
    ties = m.part("wall-ties", "Wall ties", "Steel arms that fix the mast to the building every few floors.", move=(0.8, 0, 0.8), role="anchorage")
    for y in (3.2, 7.7):
        for x in (0.3, 0.9):
            ties.cyl("steel", (x, y, 0.3), (0.6 + (x - 0.6) * 2.5, y, 1.9), 0.03, n=8)
    fl = m.part("building", "Building floors", "The edges of two floors of the building, for scale. Each has a landing gate.", move=(0, 0, 1.5), role="context")
    for y in (3.0, 7.5):
        fl.box("concrete", -2.6, 1.6, y - 0.25, y, 1.9, 2.9)


def m_telehandler(m):
    m.part("chassis", "Chassis", "A low, heavy frame. Its weight at the back balances the load at the front.", move=(0, 0, 0), role="chassis").box("yellow", -2.3, 2.0, 0.6, 1.3, -0.6, 0.9)
    wheels(m.part("wheels", "Wheels", "Four large wheels, all driven and all steered, for rough ground.", move=(0, -0.7, 0), role="travel"), (-1.5, 1.4), 0.65, (-1.0, 1.0), 0.65, 0.45)
    m.part("cab", "Cab", "The cab sits to one side, so that the boom can lie low beside it.", move=(0, 0.5, -1.0), role="operation").box("glass", -0.9, 0.5, 1.3, 2.5, -1.1, -0.3)
    m.part("engine", "Engine", "The engine is on the other side, under a cover.", move=(0, 0, 1.0), role="power").box("dark", -1.0, 1.0, 0.8, 1.6, 0.9, 1.2)
    boom = m.part("boom", "Telescopic boom", "It pivots at the back of the machine and telescopes forwards and upwards, to place a load on an upper floor or over an obstacle.", move=(0, 1.5, 0), role="reach")
    d = (0.906, 0.423)
    boom.bar("yellow", (-2.2, 1.8, 0.3), (-2.2 + d[0] * 4.2, 1.8 + d[1] * 4.2, 0.3), 0.4, 0.4)
    boom.bar("dark", (-2.2 + d[0] * 3.8, 1.8 + d[1] * 3.8, 0.3), (-2.2 + d[0] * 7.0, 1.8 + d[1] * 7.0, 0.3), 0.3, 0.3)
    m.part("lift-cylinder", "Lift cylinder", "A hydraulic cylinder that raises the boom.", move=(0, 0.6, 0.6), role="hydraulics").cyl("chrome", (-0.6, 1.3, 0.3), (0.6, 2.9, 0.3), 0.08, n=10)
    tx, ty = -2.2 + d[0] * 7.0, 1.8 + d[1] * 7.0
    forks = m.part("carriage-and-forks", "Carriage and forks", "A frame at the boom head with two forks for pallets. It can be swapped for a bucket or a work platform.", move=(1.0, 0, 0), role="attachment")
    forks.box("dark", tx, tx + 0.1, ty - 1.0, ty + 0.1, -0.3, 0.9)
    for z in (0.0, 0.6):
        forks.box("steel", tx + 0.1, tx + 1.3, ty - 1.0, ty - 0.94, z - 0.06, z + 0.06)
    out = m.part("stabilizers", "Stabilizers", "Two legs at the front that are lowered for a high lift.", move=(0.8, -0.3, 0), role="stability")
    for z in (-0.9, 1.2):
        out.cyl("steel", (2.0, 1.0, z * 0.6), (2.4, 0.05, z), 0.06, n=8)
        out.box("steel", 2.2, 2.6, 0, 0.05, z - 0.2, z + 0.2)


def m_excavator(m):
    tracks(m.part("tracks", "Tracks", "Two crawler tracks. They spread the weight over soft ground.", move=(0, -0.6, 0), role="travel"), -2.0, 2.0, 0.8, (-1.1, 1.1), 0.6)
    m.part("undercarriage", "Undercarriage", "The frame between the tracks, with the slewing ring on top.", move=(0, -0.3, 0), role="chassis").box("dark", -1.4, 1.4, 0.3, 0.9, -0.8, 0.8)
    m.parts[-1].cyl("steel", (0, 0.9, 0), (0, 1.05, 0), 0.8, n=24)
    m.part("house", "House", "The upper body. It turns full circle on the undercarriage, and holds the engine and the hydraulic pumps.", move=(0, 0.5, 0), role="slewing").box("yellow", -2.1, 1.2, 1.05, 2.0, -1.2, 1.2)
    m.part("cab", "Cab", "The operator works the boom, the stick and the bucket with two levers.", move=(0, 1.0, -0.8), role="operation").box("glass", -0.1, 1.2, 2.0, 3.0, -1.2, -0.3)
    m.part("counterweight", "Counterweight", "A cast block at the back that balances the digging arm.", move=(-0.8, 0.5, 0), role="stability").box("steel", -2.6, -2.1, 1.05, 2.1, -1.2, 1.2)
    boom = m.part("boom", "Boom", "The first, bent arm, hinged on the house.", move=(0.5, 1.2, 0), role="reach")
    boom.bar("yellow", (1.0, 1.6, 0.3), (2.8, 4.2, 0.3), 0.5, 0.4)
    boom.bar("yellow", (2.8, 4.2, 0.3), (5.2, 4.6, 0.3), 0.5, 0.4)
    m.part("stick", "Stick", "The second arm, hinged at the end of the boom. Pulling it in is the digging stroke.", move=(1.5, 1.0, 0), role="reach").bar("yellow", (5.2, 4.8, 0.3), (5.9, 1.5, 0.3), 0.4, 0.35)
    m.part("bucket", "Bucket", "A toothed scoop, hinged at the end of the stick.", move=(2.0, 0, 0), role="digging").extrude(
        "dark", [(5.9, 1.6), (5.1, 1.5), (4.8, 0.9), (5.2, 0.4), (5.9, 0.5), (6.1, 1.0)], "z", -0.2, 0.8)
    cyl = m.part("cylinders", "Hydraulic cylinders", "Oil under pressure pushes these rods out and in. They move the boom, the stick and the bucket.", move=(0.5, 0.5, 0.8), role="hydraulics")
    for a, b in (((1.5, 1.4, 0.3), (2.4, 3.2, 0.3)), ((3.2, 4.8, 0.3), (5.3, 5.3, 0.3)), ((5.6, 4.4, 0.3), (6.2, 2.2, 0.3))):
        cyl.cyl("chrome", a, b, 0.07, n=10)


def m_loader(m):
    m.part("rear-frame", "Rear frame", "The back half, with the engine and the cab.", move=(-0.6, 0, 0), role="chassis").box("yellow", -3.0, -0.2, 0.8, 2.0, -1.0, 1.0)
    m.part("front-frame", "Front frame", "The front half, which carries the lift arms. The machine steers by bending at the joint between the two halves.", move=(0.4, 0, 0), role="chassis").box("yellow", 0.0, 1.6, 0.8, 1.6, -0.8, 0.8)
    m.part("articulation", "Articulation joint", "A vertical hinge in the middle of the machine.", move=(0, 0.6, 0), role="steering").cyl("steel", (-0.1, 0.8, 0), (-0.1, 1.7, 0), 0.15, n=12)
    wheels(m.part("wheels", "Wheels", "Four large wheels, all driven.", move=(0, -0.8, 0), role="travel"), (-1.8, 1.0), 0.8, (-1.15, 1.15), 0.8, 0.6)
    m.part("cab", "Cab", "The cab sits high, so that the operator sees the bucket.", move=(0, 1.0, 0), role="operation").box("glass", -1.6, -0.3, 2.0, 3.3, -0.7, 0.7)
    arms = m.part("lift-arms", "Lift arms", "Two arms hinged on the front frame. Cylinders raise them to lift the bucket over the side of a truck.", move=(0.6, 0.8, 0), role="lifting")
    for z in (-0.65, 0.65):
        arms.bar("yellow", (0.6, 1.9, z), (3.0, 0.7, z), 0.3, 0.12, up=(0, 0, 1))
        arms.cyl("chrome", (0.5, 1.2, z), (1.8, 1.25, z), 0.06, n=8)
    m.part("bucket", "Bucket", "A wide scoop that is pushed into a pile, tilted back, carried and tipped.", move=(1.4, 0, 0), role="loading").extrude(
        "dark", [(2.9, 1.3), (2.9, 0.3), (3.3, 0.05), (4.2, 0.05), (4.2, 0.12), (3.4, 0.2), (3.1, 0.5), (3.1, 1.3)], "z", -1.3, 1.3)
    m.part("counterweight", "Counterweight", "Weight at the very back, against the load in the bucket.", move=(-1.2, 0, 0), role="stability").box("steel", -3.4, -3.0, 0.8, 1.7, -1.0, 1.0)


def m_bulldozer(m):
    tracks(m.part("tracks", "Tracks", "Two long crawler tracks with deep cleats. They give the grip to push.", move=(0, 0, 0), role="travel"), -2.0, 1.8, 0.9, (-1.0, 1.0), 0.55)
    m.part("body", "Body", "The frame with the engine at the front.", move=(0, 0.5, 0), role="chassis").box("yellow", -1.8, 1.9, 0.5, 1.9, -0.7, 0.7)
    m.part("cab", "Cab", "The cab, with a strong frame over it in case the machine rolls over.", move=(0, 1.2, 0), role="operation").box("glass", -1.5, -0.2, 1.9, 3.0, -0.65, 0.65)
    m.part("blade", "Blade", "A wide curved steel plate. The machine pushes soil ahead of it, and spreads and levels it. The curve makes the soil roll forwards.", move=(1.2, 0, 0), role="pushing").extrude(
        "steel", [(2.7, 0.0), (2.85, 0.0), (2.75, 0.7), (2.95, 1.4), (2.8, 1.4), (2.6, 0.7)], "z", -1.7, 1.7)
    arms = m.part("push-arms", "Push arms", "Two arms from the track frames to the blade. They carry the push.", move=(0.6, 0, 0), role="pushing")
    for z in (-1.4, 1.4):
        arms.bar("yellow", (0.2, 0.5, z), (2.6, 0.4, z), 0.2, 0.12, up=(0, 0, 1))
    lift = m.part("lift-cylinders", "Lift cylinders", "Hydraulic cylinders that raise and lower the blade.", move=(0.6, 0.6, 0), role="hydraulics")
    for z in (-0.5, 0.5):
        lift.cyl("chrome", (1.7, 1.8, z), (2.65, 0.9, z), 0.06, n=8)
    m.part("ripper", "Ripper", "A steel tooth at the back. It is lowered into hard ground and dragged, to break it up.", move=(-1.0, 0, 0), role="ripping").extrude(
        "dark", [(-2.0, 1.2), (-2.6, 1.2), (-2.9, 0.0), (-2.7, 0.0), (-2.5, 0.8), (-2.0, 0.8)], "z", -0.15, 0.15)


def m_compactor(m):
    m.part("drum", "Drum", "A heavy smooth steel drum at the front. Weights inside it spin off centre and make it vibrate, which shakes the grains of the soil closer together.",
           move=(0.8, 0, 0), role="compaction").cyl("steel", (1.6, 0.75, -1.05), (1.6, 0.75, 1.05), 0.75, n=32)
    m.part("drum-frame", "Drum frame", "A yoke around the drum.", move=(0.8, 0.5, 0), role="chassis").solid("yellow", cut(solid_box(0.6, 2.6, 0.6, 0.9, -1.25, 1.25), solid_box(0.75, 2.45, 0, 2, -1.1, 1.1)))
    m.part("articulation", "Articulation joint", "The hinge between the front and the back. The roller steers by bending here.", move=(0, 0.6, 0), role="steering").cyl("steel", (0.4, 0.5, 0), (0.4, 1.2, 0), 0.14, n=12)
    m.part("rear-frame", "Rear frame and engine", "The back half with the engine.", move=(-0.6, 0, 0), role="chassis").box("yellow", -2.4, 0.2, 0.7, 1.6, -0.8, 0.8)
    wheels(m.part("rear-wheels", "Rear wheels", "Two driven tires that push the drum along.", move=(-0.6, -0.5, 0), role="travel"), (-1.4,), 0.7, (-0.95, 0.95), 0.7, 0.5)
    st = m.part("operator-station", "Operator station", "A seat under a roof that protects the driver if the machine rolls over.", move=(0, 1.0, 0), role="operation")
    for x in (-1.2, -0.1):
        for z in (-0.7, 0.7):
            st.cyl("dark", (x, 1.6, z), (x, 3.0, z), 0.04, n=8)
    st.box("dark", -1.3, 0.0, 3.0, 3.08, -0.8, 0.8)
    st.box("dark", -1.0, -0.5, 1.6, 2.1, -0.25, 0.25)
    m.part("soil", "Soil layer", "A layer of fill, for scale. It is placed about 300 mm thick and rolled in several passes.", concept="aeco-00785", move=(0, -0.5, 0), role="context").box("gravel", -3.0, 3.2, -0.3, 0, -1.6, 1.6)


def m_aerial_work_platform(m):
    m.part("chassis", "Chassis", "A heavy base with the batteries and the hydraulic pump. Its weight keeps the lift steady.", move=(0, -0.3, 0), role="chassis").box("yellow", -1.2, 1.2, 0.2, 0.7, -0.5, 0.5)
    wheels(m.part("wheels", "Wheels", "Four small solid wheels, for a hard, level floor.", move=(0, -0.5, 0), role="travel"), (-0.9, 0.9), 0.2, (-0.58, 0.58), 0.2, 0.12)
    sc = m.part("scissor-arms", "Scissor arms", "Pairs of crossed steel arms, pinned in the middle and at the ends. When the cylinder pushes them, they close up like scissors and the stack grows taller.", move=(0, 0, 0), role="lifting")
    for i in range(4):
        y0, y1 = 0.7 + 0.75 * i, 0.7 + 0.75 * (i + 1)
        for z in (-0.42, 0.42):
            sc.bar("steel", (-1.05, y0, z), (1.05, y1, z), 0.1, 0.05, up=(0, 0, 1))
            sc.bar("steel", (1.05, y0, z + 0.06 * (1 if z < 0 else -1)), (-1.05, y1, z + 0.06 * (1 if z < 0 else -1)), 0.1, 0.05, up=(0, 0, 1))
    m.part("lift-cylinder", "Lift cylinder", "A hydraulic cylinder between the arms.", move=(0, 0, 0.8), role="hydraulics").cyl("chrome", (-0.6, 0.8, 0), (0.3, 1.9, 0), 0.06, n=10)
    m.part("platform", "Platform", "The deck that the workers stand on. An extension slides out at one end.", move=(0, 0.6, 0), role="work surface").box("steel", -1.25, 1.25, 3.7, 3.8, -0.55, 0.55)
    rails = m.part("guardrails", "Guardrails", "A top rail, a mid rail and a toe board all round, with a gate.", concept="aeco-00861", move=(0, 1.2, 0), role="fall protection")
    for y in (4.35, 4.9):
        rails.solid("yellow", frame_ring(-1.25, 1.25, -0.55, 0.55, 0, 0.04, 0.04).rotate((90, 0, 0)).translate((0, y, 0)))
    for x in (-1.23, 0, 1.23):
        for z in (-0.53, 0.53):
            rails.cyl("yellow", (x, 3.8, z), (x, 4.9, z), 0.02, n=6)
    m.part("controls", "Platform controls", "A box with a joystick. The workers drive and lift from up here.", move=(0.5, 1.2, 0.3), role="operation").box("dark", 0.9, 1.2, 4.6, 4.85, 0.25, 0.5)


def m_mast_climbing_work_platform(m):
    m.part("base", "Base", "A chassis with outriggers on the ground.", move=(0, -0.8, 0), role="support").box("steel", -1.5, 1.5, 0, 0.3, -0.6, 1.0)
    lattice(m.part("mast", "Mast", "A lattice tower with a toothed rack, tied to the building as it rises.", move=(0, 0, 0.8), role="guide"), 0, 0, 0.6, 0.3, 9.0)
    m.part("drive", "Drive unit", "Motors with pinions that climb the rack and carry the deck up with them.", concept="aeco-01067", move=(0, 0.8, 0), role="drive").box("dark", -0.38, 0.38, 4.15, 5.2, -0.38, 0.38)
    m.part("deck", "Deck", "A long working deck across the face of the building. It carries the crew and their materials, such as pallets of brick, at the height of the work.", move=(0, 0, -0.8), role="work surface").solid(
        "steel", cut(solid_box(-5.0, 5.0, 4.0, 4.15, -1.2, 0.5), solid_box(-0.4, 0.4, 3, 5, -0.4, 0.4)))
    rails = m.part("guardrails", "Guardrails", "Rails on the outer side and the ends. The side towards the wall is open, to work on the wall.", concept="aeco-00861", move=(0, 0.8, 0.6), role="fall protection")
    for y in (4.7, 5.25):
        rails.box("yellow", -5.0, 5.0, y - 0.03, y + 0.03, 0.45, 0.5)
        for x in (-5.0, 4.95):
            rails.box("yellow", x, x + 0.05, y - 0.03, y + 0.03, -1.2, 0.5)
    for x in (-4.97, -2.5, 2.5, 4.97):
        rails.cyl("yellow", (x, 4.15, 0.47), (x, 5.25, 0.47), 0.025, n=6)
    ties = m.part("wall-ties", "Wall ties", "Arms that anchor the mast to the building.", move=(0, 0, -1.0), role="anchorage")
    for y in (2.5, 7.5):
        for x in (-0.3, 0.3):
            ties.cyl("steel", (x, y, -0.3), (x * 3, y, -1.7), 0.03, n=8)
    m.part("wall", "Building wall", "A piece of the wall being built, for scale.", move=(0, 0, -2.0), role="context").box("brick", -5.2, 5.2, 0, 8.0, -1.95, -1.7)


def m_shoring_system(m):
    m.part("slab", "Fresh slab", "The concrete that has just been placed. Until it is strong enough to carry itself, all its weight goes down through the shores.", concept="aeco-00783", move=(0, 1.2, 0), role="load").box("concrete", -1.6, 1.6, 3.0, 3.25, -1.3, 1.3)
    m.part("form-panel", "Form panel", "Plywood sheets that the concrete is placed on.", move=(0, 0.9, 0), role="formwork").box("wood", -1.6, 1.6, 2.982, 3.0, -1.3, 1.3)
    sec = m.part("joists", "Joists", "Small timber beams close together under the plywood.", move=(0, 0.6, 0), role="formwork")
    for i in range(7):
        x = -1.5 + 0.5 * i
        sec.box("lumber", x - 0.04, x + 0.04, 2.82, 2.98, -1.3, 1.3)
    pri = m.part("stringers", "Stringers", "Larger beams under the joists. They gather the load onto the heads of the posts.", move=(0, 0.3, 0), role="formwork")
    for z in (-0.9, 0.9):
        pri.box("lumber", -1.6, 1.6, 2.62, 2.82, z - 0.05, z + 0.05)
    posts = m.part("posts", "Adjustable posts", "Steel props of two tubes, one sliding in the other. A pin sets the rough height and a threaded collar the exact height.", move=(0, 0, 0), role="support")
    heads = m.part("heads", "Fork heads", "A U-shaped head on each post that holds the stringer.", move=(0, 0.15, 0), role="support")
    plates = m.part("base-plates", "Base plates", "Plates that spread the load of each post on the floor below.", move=(0, -0.3, 0), role="support")
    for x in (-1.2, 0, 1.2):
        for z in (-0.9, 0.9):
            posts.cyl("galvanized", (x, 0.01, z), (x, 1.6, z), 0.038, n=10)
            posts.cyl("galvanized", (x, 1.5, z), (x, 2.6, z), 0.028, n=10)
            posts.cyl("steel", (x, 1.56, z), (x, 1.66, z), 0.05, n=10)
            heads.solid("steel", cut(solid_box(x - 0.08, x + 0.08, 2.6, 2.72, z - 0.07, z + 0.07), solid_box(x - 1, x + 1, 2.62, 3, z - 0.055, z + 0.055)))
            plates.box("steel", x - 0.08, x + 0.08, 0, 0.01, z - 0.08, z + 0.08)
    m.part("floor", "Floor below", "The slab that the shores stand on.", move=(0, -0.6, 0), role="context").box("concrete", -1.8, 1.8, -0.2, 0, -1.5, 1.5)


def m_trench_box(m):
    panels = m.part("side-panels", "Side panels", "Two thick steel walls. They do not hold the soil up; they shield the workers between them if it gives way.", move=(0, 0, 0), role="shield")
    for z in (-0.6, 0.5):
        panels.box("steel", -3.0, 3.0, 0, 2.4, z, z + 0.1)
    sp = m.part("spreaders", "Spreaders", "Steel pipes that hold the two walls apart. Their length sets the width of the trench.", move=(0, 0.6, 0), role="bracing")
    for x in (-2.7, 2.7):
        for y in (0.9, 2.0):
            sp.cyl("yellow", (x, y, -0.5), (x, y, 0.5), 0.08, n=12)
    lugs = m.part("lifting-lugs", "Lifting lugs", "Eyes on top. An excavator lifts the box in, and drags it along as the trench moves on.", move=(0, 0.3, 0), role="handling")
    for x in (-2.4, 2.4):
        for z in (-0.6, 0.5):
            lugs.box("yellow", x - 0.1, x + 0.1, 2.4, 2.6, z + 0.03, z + 0.07)
    m.part("cutting-edge", "Cutting edge", "A sharpened lower edge, so that the box sinks as the soil is dug out from inside.", move=(0, -0.3, 0), role="shield").box("dark", -3.0, 3.0, -0.08, 0, -0.58, -0.54)
    m.parts[-1].box("dark", -3.0, 3.0, -0.08, 0, 0.54, 0.58)
    m.part("pipe", "Pipe being laid", "The pipe that the crew lays in the trench.", move=(0, 0, 0), role="context").cyl("concrete", (-3.4, 0.25, 0), (3.4, 0.25, 0), 0.22, n=20)
    soil = m.part("soil", "Ground", "The ground on the far side of the trench and under it. The near side is left out, so that the box shows.", move=(0, 0, -0.6), role="context")
    soil.box("gravel", -3.4, 3.4, -0.1, 2.2, -1.5, -0.65)
    soil.box("gravel", -3.4, 3.4, -0.3, -0.1, -1.5, 1.5)


def m_mobile_office_unit(m):
    m.cut = (0, -1, 0, 2.0)
    m.part("chassis", "Chassis", "A steel frame. The unit is brought on a truck and lifted off by its corners, or towed on its own wheels.", move=(0, -0.5, 0), role="structure").solid("steel", frame_ring(-3.0, 3.0, -1.2, 1.2, 0, 0.2, 0.12).rotate((90, 0, 0)).translate((0, 0.5, 0)))
    piers = m.part("supports", "Supports", "Blocks under the frame that level the unit on the ground.", move=(0, -0.9, 0), role="support")
    for x in (-2.7, 0, 2.7):
        for z in (-1.0, 1.0):
            piers.box("concrete", x - 0.2, x + 0.2, 0, 0.3, z - 0.2, z + 0.2)
    m.part("floor", "Floor", "An insulated floor.", move=(0, 0, 0), role="enclosure").box("wood", -3.0, 3.0, 0.5, 0.6, -1.2, 1.2)
    m.part("walls", "Walls", "Insulated panel walls with openings for a door and windows.", concept="aeco-00793", move=(0, 0, 0), role="enclosure").solid(
        "panel", cut(solid_box(-3.0, 3.0, 0.6, 3.0, -1.2, 1.2), solid_box(-2.92, 2.92, 0.5, 3.1, -1.12, 1.12), solid_box(-2.4, -1.5, 0.6, 2.6, 1, 2), solid_box(-0.5, 0.9, 1.5, 2.5, 1, 2), solid_box(1.5, 2.5, 1.5, 2.5, 1, 2)))
    m.part("roof", "Roof", "A roof with a slight fall.", move=(0, 0.8, 0), role="enclosure").box("galvanized", -3.1, 3.1, 3.0, 3.1, -1.3, 1.3)
    m.part("door", "Door", "The entrance.", concept="aeco-00799", move=(0, 0, 0.8), role="opening").box("paint", -2.4, -1.5, 0.6, 2.6, 1.14, 1.18)
    win = m.part("windows", "Windows", "Two windows on the long side.", concept="aeco-00801", move=(0, 0, 0.8), role="opening")
    win.box("glass", -0.5, 0.9, 1.5, 2.5, 1.15, 1.17)
    win.box("glass", 1.5, 2.5, 1.5, 2.5, 1.15, 1.17)
    steps = m.part("steps", "Steps", "Steps up to the door.", move=(0, 0, 1.4), role="access")
    for i in range(3):
        steps.box("galvanized", -2.5, -1.4, 0.0, 0.6 - 0.2 * i, 1.2 + 0.3 * i, 1.5 + 0.3 * i)
    fur = m.part("furniture", "Desks", "Desks for the site team. Take off the roof or cut the model to see them.", move=(0, 0, 0), role="fit-out")
    fur.box("wood", 1.2, 2.8, 1.3, 1.34, -1.1, -0.4)
    fur.box("wood", -1.0, 0.6, 1.3, 1.34, -1.1, -0.4)
    m.part("hvac", "Wall air conditioner", "A unit on the end wall that heats and cools.", move=(0.8, 0, 0), role="services").box("dark", 3.0, 3.3, 1.6, 2.4, -0.4, 0.4)


def m_ppe(m):
    hat = m.part("hard-hat", "Hard hat", "A rigid shell on a webbing cradle. The gap between shell and head takes up the blow of a falling object.", move=(-0.3, 0.15, 0), role="head protection", protects="head")
    hat.solid("yellow", cut(solid_loft([ellipse((-0.3, y, 0), a, b, n=28) for y, a, b in ((0.0, 0.125, 0.105), (0.05, 0.122, 0.102), (0.1, 0.1, 0.085), (0.13, 0.06, 0.05), (0.14, 0.02, 0.016))]),
                            solid_loft([ellipse((-0.3, y, 0), a, b, n=28) for y, a, b in ((-0.01, 0.121, 0.101), (0.05, 0.118, 0.098), (0.1, 0.095, 0.08), (0.132, 0.03, 0.025))])))
    hat.solid("yellow", cut(solid_loft([ellipse((-0.29, y, 0), a, b, n=28) for y, a, b in ((0.0, 0.16, 0.125), (0.006, 0.16, 0.125))]), solid_loft([ellipse((-0.3, y, 0), a, b, n=28) for y, a, b in ((-0.01, 0.12, 0.1), (0.02, 0.12, 0.1))])))
    gl = m.part("safety-glasses", "Safety glasses", "Impact-resistant lenses with side shields, against flying chips and dust.", move=(0.0, 0.1, 0.25), role="eye protection", protects="eyes")
    for x in (-0.035, 0.035):
        gl.box("glass", x - 0.03, x + 0.03, 0.0, 0.04, 0.3, 0.303)
    gl.box("dark", -0.07, 0.07, 0.04, 0.046, 0.298, 0.305)
    for x in (-0.07, 0.07):
        gl.box("dark", x - 0.002, x + 0.002, 0.03, 0.04, 0.18, 0.3)
    vest = m.part("high-visibility-vest", "High-visibility vest", "A bright vest with reflective bands, so that drivers and machine operators see the worker by day and by night.", move=(0.1, 0, 0), role="visibility", protects="whole body")
    vest.solid("yellow", cut(solid_box(-0.05, 0.45, 0, 0.012, -0.3, 0.3), solid(lambda s: s.cyl(None, (0.45, -1, 0), (0.45, 1, 0), 0.09, n=16)),
                             solid(lambda s: s.cyl(None, (0.36, -1, -0.3), (0.36, 1, -0.3), 0.1, n=16)), solid(lambda s: s.cyl(None, (0.36, -1, 0.3), (0.36, 1, 0.3), 0.1, n=16))))
    for x in (0.03, 0.13):
        vest.box("chrome", x, x + 0.05, 0.012, 0.014, -0.3, 0.3)
    gloves = m.part("gloves", "Gloves", "Gloves chosen for the task: against cuts, abrasion, chemicals or heat.", move=(0.0, 0, -0.3), role="hand protection", protects="hands")
    for z in (-0.52, -0.4):
        gloves.box("lumber", -0.3, -0.05, 0.0, 0.02, z - 0.045, z + 0.045)
        gloves.box("lumber", -0.2, -0.15, 0.0, 0.02, z + 0.045, z + 0.065)
    boots = m.part("safety-boots", "Safety boots", "Boots with a steel or composite toe cap and a sole that a nail cannot go through.", move=(0.3, 0.1, 0.4), role="foot protection", protects="feet")
    for z in (0.45, 0.58):
        boots.extrude("dark", [(0.15, 0), (0.43, 0), (0.44, 0.05), (0.4, 0.09), (0.28, 0.1), (0.25, 0.2), (0.15, 0.2)], "z", z - 0.045, z + 0.045)


def m_fall_arrest(m):
    m.part("beam", "Structure", "A steel beam overhead, strong enough to take the shock of a fall.", concept="aeco-01008", move=(0, 0.3, 0), role="context").box("steel", -0.8, 0.8, 2.6, 2.8, -0.1, 0.1)
    anchor = m.part("anchor", "Anchor", "A strap round the beam with a ring. It is the fixed point of the system, placed above the worker so that a fall is short.", move=(0, 0.15, 0), role="anchorage")
    anchor.solid("yellow", cut(solid_box(-0.03, 0.03, 2.57, 2.83, -0.13, 0.13), solid_box(-1, 1, 2.585, 2.815, -0.115, 0.115)))
    anchor.tube("chrome", [(0.03 * math.cos(math.pi / 6 * i), 2.53 + 0.04 * math.sin(math.pi / 6 * i), 0) for i in range(13)], 0.006, n=6)
    m.part("connector", "Connectors", "Self-locking hooks at both ends of the lanyard.", move=(0.2, 0, 0), role="connection").box("chrome", -0.015, 0.015, 2.38, 2.5, -0.008, 0.008)
    m.parts[-1].box("chrome", -0.015, 0.015, 1.5, 1.62, -0.008, 0.008)
    m.part("energy-absorber", "Energy absorber", "A pack of webbing stitched in folds. In a fall the stitches tear one after another; that slows the worker gently and keeps the force on the body low.",
           move=(0.3, 0, 0), role="shock absorption").box("yellow", -0.03, 0.03, 2.18, 2.38, -0.02, 0.02)
    m.part("lanyard", "Lanyard", "A strap or rope, at most about 2 m long, from the anchor to the harness.", move=(0.2, 0, 0), role="connection").box("dark", -0.012, 0.012, 1.62, 2.18, -0.003, 0.003)
    m.part("d-ring", "Back D-ring", "A ring between the shoulder blades. The lanyard hooks on here, so that after a fall the worker hangs upright.", move=(0, 0, -0.2), role="attachment").tube(
        "chrome", [(0.035 * math.cos(math.pi / 6 * i), 1.47 + 0.035 * math.sin(math.pi / 6 * i), -0.02) for i in range(13)], 0.006, n=6)
    h = m.part("harness", "Full body harness", "Straps over the shoulders, across the chest and round the thighs. They spread the force of the stop over the strong parts of the body.", move=(0, -0.2, 0), role="body support")
    for s in (-1, 1):
        h.tube("dark", [(s * 0.02, 1.45, -0.02), (s * 0.12, 1.5, 0.02), (s * 0.14, 1.42, 0.14), (s * 0.12, 1.2, 0.2), (s * 0.13, 0.95, 0.2), (s * 0.12, 0.85, 0.1)], 0.012, n=6)
        h.tube("dark", [(s * 0.02, 1.45, -0.02), (s * 0.12, 1.2, -0.03), (s * 0.14, 0.95, -0.02), (s * 0.12, 0.85, 0.1)], 0.012, n=6)
        h.tube("dark", [(s * 0.12 + 0.07 * math.cos(math.pi / 6 * i), 0.78, 0.09 + 0.09 * math.sin(math.pi / 6 * i)) for i in range(13)], 0.012, n=6)
    h.tube("dark", [(-0.13, 1.25, 0.2), (0.13, 1.25, 0.2)], 0.012, n=6)
    h.tube("dark", [(0.15 * math.cos(math.pi / 8 * i), 0.95, 0.09 + 0.12 * math.sin(math.pi / 8 * i)) for i in range(17)], 0.012, n=6)


def m_edge_protection(m):
    m.part("slab", "Slab edge", "The open edge of a floor.", concept="aeco-01012", move=(0, -0.3, 0), role="context").box("concrete", -2.5, 2.5, -0.25, 0, -1.5, 0.3)
    clamps = m.part("clamps", "Slab clamps", "Clamps that grip the edge of the slab. They hold the posts without drilling into the concrete.", move=(0, 0, 0.4), role="fixing")
    posts = m.part("posts", "Posts", "Steel posts at set distances, each in a clamp.", move=(0, 0.3, 0), role="support")
    for x in (-2.0, 0, 2.0):
        clamps.solid("yellow", cut(solid_box(x - 0.05, x + 0.05, -0.33, 0.08, -0.1, 0.38), solid_box(x - 1, x + 1, -0.25, 0, -1, 0.3)))
        posts.cyl("galvanized", (x, 0.08, 0.2), (x, 1.2, 0.2), 0.024, n=10)
    m.part("top-rail", "Top rail", "A rail about 1.1 m above the floor. It must stop a person who leans or stumbles against it.", move=(0, 0.6, 0), role="barrier").box("yellow", -2.4, 2.4, 1.05, 1.15, 0.16, 0.19)
    m.part("mid-rail", "Mid rail", "A second rail halfway up, so that nobody slides under the top one.", move=(0, 0.4, 0.2), role="barrier").box("yellow", -2.4, 2.4, 0.52, 0.62, 0.16, 0.19)
    m.part("toe-board", "Toe board", "A board on edge along the floor. It keeps tools and debris from being kicked over the edge onto people below.", move=(0, 0.1, 0.4), role="barrier").box("lumber", -2.4, 2.4, 0.0, 0.15, 0.15, 0.18)


def m_gas_monitor(m):
    m.part("case", "Case", "A tough case with a rubber skin, small enough to wear on the chest, near the face.", move=(0, 0, -0.03), role="enclosure").solid(
        "yellow", cut(solid_box(-0.035, 0.035, 0, 0.12, 0, 0.035), solid_box(-0.031, 0.031, 0.004, 0.116, 0.004, 0.1)))
    m.part("circuit-board", "Circuit board and battery", "The electronics and a rechargeable battery.", move=(0, 0, 0), role="electronics").box("galvanized", -0.03, 0.03, 0.006, 0.114, 0.006, 0.018)
    sens = m.part("sensors", "Sensors", "Four small cells: for oxygen, for flammable gas, for carbon monoxide and for hydrogen sulfide. Each gives a signal that grows with the amount of its gas in the air.", move=(0, 0, 0.03), role="sensing")
    for x, y in ((-0.016, 0.02), (0.016, 0.02), (-0.016, 0.047), (0.016, 0.047)):
        sens.cyl("chrome", (x, y, 0.018), (x, y, 0.033), 0.011, n=14)
    m.part("front", "Front cover", "The cover, with openings over the sensors behind a filter that keeps water and dust out.", move=(0, 0, 0.07), role="enclosure").solid(
        "dark", cut(solid_box(-0.035, 0.035, 0, 0.12, 0.035, 0.04), solid_box(-0.025, 0.025, 0.068, 0.1, 0, 1),
                    *[solid(lambda s: s.cyl(None, (x, y, 0), (x, y, 1), 0.008, n=12)) for x, y in ((-0.016, 0.02), (0.016, 0.02), (-0.016, 0.047), (0.016, 0.047))]))
    m.part("display", "Display", "It shows the reading of each gas.", move=(0, 0, 0.05), role="indication").box("glass", -0.025, 0.025, 0.068, 0.1, 0.03, 0.036)
    al = m.part("alarms", "Alarm lights and sounder", "When a reading passes a set level the monitor flashes, sounds and vibrates, so that the worker leaves.", move=(0, 0.03, 0), role="warning")
    for x in (-0.025, 0.025):
        al.box("chrome", x - 0.008, x + 0.008, 0.12, 0.126, 0.01, 0.03)
    m.part("clip", "Clip", "A spring clip on the back.", move=(0, 0, -0.06), role="wearing").box("steel", -0.012, 0.012, 0.03, 0.1, -0.008, 0)


def m_total_station(m):
    tripod(m.part("tripod", "Tripod", "Three legs that can each be made longer or shorter. It holds the instrument steady over a point on the ground.", move=(0, -0.4, 0), role="support"), (0, 1.3, 0), 0.55)
    m.parts[-1].cyl("yellow", (0, 1.3, 0), (0, 1.33, 0), 0.09, n=16)
    m.part("tribrach", "Levelling base", "A base with three screws, turned until the instrument is exactly level.", move=(0, -0.1, 0), role="levelling").cyl("dark", (0, 1.33, 0), (0, 1.4, 0), 0.075, n=16)
    m.part("alidade", "Body", "The body turns about a vertical axis. A fine scale inside measures the horizontal angle through which it has turned.", move=(0, 0, 0), role="horizontal angle").solid(
        "paint", cut(solid_box(-0.1, 0.1, 1.4, 1.68, -0.07, 0.07), solid_box(-0.055, 0.055, 1.5, 2, -1, 1)))
    tel = m.part("telescope", "Telescope", "The telescope tilts about a horizontal axis, where a second scale measures the vertical angle. It also sends a beam of light to the target and times its return, which gives the distance.",
                 move=(0, 0.2, 0), role="sighting and distance")
    tel.cyl("dark", (0, 1.6, -0.09), (0, 1.6, 0.09), 0.04, n=16)
    tel.cyl("steel", (-0.055, 1.6, 0), (0.055, 1.6, 0), 0.012, n=8)
    m.part("display", "Display and keys", "A small computer. It turns the two angles and the distance into coordinates.", move=(0, 0, 0.15), role="operation").box("dark", -0.08, 0.08, 1.41, 1.49, 0.07, 0.08)
    m.part("handle", "Handle", "A carrying handle across the top.", move=(0, 0.25, 0), role="handling").box("dark", -0.1, 0.1, 1.68, 1.71, -0.02, 0.02)
    prism = m.part("prism", "Prism on a pole", "The target: a glass reflector on a pole that a second person holds on the point to be measured. It sends the beam straight back.", move=(0, 0, 0.6), role="target")
    prism.cyl("steel", (0.3, 0, 2.5), (0.3, 1.5, 2.5), 0.012, n=8)
    prism.cyl("yellow", (0.3, 1.55, 2.47), (0.3, 1.55, 2.5), 0.05, n=16)


def m_laser_scanner(m):
    tripod(m.part("tripod", "Tripod", "The scanner stands still on a tripod while it works.", move=(0, -0.4, 0), role="support"), (0, 1.3, 0), 0.55, mat="dark")
    m.parts[-1].cyl("dark", (0, 1.3, 0), (0, 1.33, 0), 0.09, n=16)
    m.part("base", "Rotating base", "A motor turns the whole body slowly through a full circle.", concept="aeco-01067", move=(0, -0.1, 0), role="horizontal sweep").cyl("steel", (0, 1.33, 0), (0, 1.38, 0), 0.08, n=20)
    m.part("body", "Body", "Two side housings with the laser, the receiver, the electronics and the battery, and a gap between them.", move=(0, 0, 0), role="enclosure").solid(
        "paint", cut(solid_box(-0.12, 0.12, 1.38, 1.66, -0.08, 0.08), solid_box(-0.045, 0.045, 1.46, 2, -1, 1)))
    mir = m.part("mirror", "Spinning mirror", "A tilted mirror in the gap that spins fast. It throws the laser beam round in a vertical circle. Together with the slow turn of the base, the beam sweeps the whole room.",
                 move=(0, 0.25, 0), role="vertical sweep")
    mir.cyl("chrome", (-0.04, 1.57, 0), (0.04, 1.57, 0), 0.04, n=16)
    m.part("display", "Touch screen", "For starting a scan and choosing how dense it is.", move=(0.15, 0, 0), role="operation").box("dark", 0.12, 0.125, 1.44, 1.6, -0.06, 0.06)
    pts = m.part("points", "Measured points", "Each pulse that comes back gives the distance to one point on a surface. Millions of them together are the point cloud.", move=(0, 0, -0.3), role="result")
    for i in range(9):
        for j in range(6):
            pts.box("dark", -0.8 + 0.2 * i, -0.79 + 0.2 * i, 0.4 + 0.3 * j, 0.41 + 0.3 * j, -1.51, -1.5)
    m.part("wall", "Scanned wall", "A wall in front of the scanner.", move=(0, 0, -0.6), role="context").box("gypsum", -1.0, 1.0, 0, 2.2, -1.6, -1.52)


def m_gnss_receiver(m):
    m.part("pole", "Pole", "A pole 2 m long with a point at the bottom, set on the spot to be measured. A small bubble level shows when it is upright.", move=(0, 0, 0), role="support").cyl("paint", (0, 0.05, 0), (0, 2.0, 0), 0.016, n=10)
    m.parts[-1].cyl("steel", (0, 0, 0), (0, 0.05, 0), 0.001, r1=0.016, n=10)
    m.part("receiver", "Receiver", "The housing with the electronics, the battery and a radio.", move=(0, 0.15, 0), role="electronics").solid(
        "paint", solid_loft([ellipse((0, y, 0), r, r, n=28) for y, r in ((2.0, 0.06), (2.02, 0.085), (2.09, 0.085))]))
    m.part("antenna", "Antenna", "A flat antenna under the dome. It picks up the signals of many satellites at once; from the time each signal took, the receiver works out where it is.",
           move=(0, 0.35, 0), role="reception").solid("dark", solid_loft([ellipse((0, y, 0), r, r, n=28) for y, r in ((2.09, 0.085), (2.11, 0.075), (2.125, 0.04))]))
    br = m.part("bracket", "Bracket", "A clamp on the pole for the controller.", move=(0.1, 0, 0), role="mounting")
    br.box("dark", 0.0, 0.08, 1.24, 1.27, -0.02, 0.02)
    ctl = m.part("controller", "Controller", "A handheld computer. It shows the position, and guides the user to a point from the design that must be set out on the ground.", move=(0.3, 0, 0), role="operation")
    ctl.box("dark", 0.08, 0.2, 1.15, 1.37, -0.012, 0.012)
    ctl.box("glass", 0.09, 0.19, 1.22, 1.36, 0.012, 0.014)
    m.part("mark", "Survey mark", "The point on the ground.", move=(0, -0.1, 0), role="context").cyl("concrete", (0, -0.05, 0), (0, 0, 0), 0.12, n=16)


def m_drone(m):
    m.part("body", "Body", "The shell with the flight controller, the radio and a satellite receiver.", concept="aeco-00865", move=(0, 0, 0), role="airframe").solid(
        "paint", solid_loft([ellipse((0, y, 0), a, b, n=24) for y, a, b in ((0.12, 0.1, 0.06), (0.15, 0.13, 0.08), (0.19, 0.12, 0.07), (0.2, 0.08, 0.04))]))
    arms = m.part("arms", "Arms", "Four arms that carry the motors.", move=(0, 0, 0), role="airframe")
    motors = m.part("motors", "Motors", "Four electric motors. The drone steers by running some faster than others.", concept="aeco-01067", move=(0, 0.05, 0), role="propulsion")
    props = m.part("propellers", "Propellers", "Four propellers; neighbours turn in opposite directions.", move=(0, 0.15, 0), role="propulsion")
    legs = m.part("landing-gear", "Landing gear", "Legs that keep the camera off the ground.", move=(0, -0.08, 0), role="landing")
    for sx in (-1, 1):
        for sz in (-1, 1):
            arms.cyl("dark", (sx * 0.08, 0.16, sz * 0.04), (sx * 0.22, 0.17, sz * 0.2), 0.012, n=8)
            motors.cyl("steel", (sx * 0.22, 0.17, sz * 0.2), (sx * 0.22, 0.2, sz * 0.2), 0.02, n=12)
            props.cyl("dark", (sx * 0.22, 0.2, sz * 0.2), (sx * 0.22, 0.204, sz * 0.2), 0.11, n=24)
            legs.cyl("dark", (sx * 0.22, 0.0, sz * 0.2), (sx * 0.22, 0.17, sz * 0.2), 0.006, n=6)
    m.part("battery", "Battery", "A battery pack that slides into the back. It gives about half an hour in the air.", move=(-0.2, 0, 0), role="power").box("dark", -0.14, -0.02, 0.135, 0.185, -0.035, 0.035)
    gim = m.part("gimbal", "Gimbal", "A small motorized cradle under the nose. It keeps the camera steady and level while the drone tilts and shakes.", move=(0.1, -0.08, 0), role="stabilization")
    gim.solid("steel", cut(solid_box(0.06, 0.1, 0.05, 0.12, -0.04, 0.04), solid_box(0, 1, 0, 0.105, -0.03, 0.03)))
    m.part("camera", "Camera", "The camera, which can look ahead or straight down. Its overlapping photos are made into maps and 3D models of the site.", move=(0.2, -0.08, 0), role="capture").box("dark", 0.06, 0.11, 0.055, 0.1, -0.028, 0.028)
    m.parts[-1].cyl("glass", (0.11, 0.078, 0), (0.125, 0.078, 0), 0.016, n=14)


# ---- Batch 3, group 4: the remaining elements and products ----
def stack(m, items, x0=-0.6, x1=0.6, z0=-0.4, z1=0.4, step=0.18, y=0.0):
    """Sheets laid one on another, each cut back further than the one under it, so that all show.
    items: (id, label, note, material, thickness, concept or None, params)."""
    for i, (pid, label, note, mat, t, concept, params) in enumerate(items):
        m.part(pid, label, note, concept=concept, move=(0, 0.12 * i, 0), order=str(i + 1), thickness_mm=str(round(t * 1000, 1)), **params).box(mat, x0, x1 - step * i, y, y + t, z0, z1)
        y += t
    return y


def box_frame(part, mat, x0, x1, y0, y1, z0, z1, t):
    """The twelve edges of a box as square members."""
    for y in (y0, y1 - t):
        for z in (z0, z1 - t):
            part.box(mat, x0, x1, y, y + t, z, z + t)
        for x in (x0, x1 - t):
            part.box(mat, x, x + t, y, y + t, z0, z1)
    for x in (x0, x1 - t):
        for z in (z0, z1 - t):
            part.box(mat, x, x + t, y0, y1, z, z + t)


def m_floor_finish(m):
    y = stack(m, [("slab", "Structural slab", "The floor structure. The finish is everything above it.", "concrete", 0.15, "aeco-01012", {"role": "substrate"}),
                  ("underlayment", "Underlayment", "A thin levelling layer that makes the slab flat and smooth enough for the finish.", "gypsum", 0.02, None, {"role": "levelling"}),
                  ("adhesive", "Adhesive", "A bed of mortar or glue that fixes the tiles.", "galvanized", 0.005, None, {"role": "bond"})], x0=-0.9, x1=0.9, z0=-0.6, z1=0.6, step=0.25)
    tiles = m.part("tiles", "Tiles", "The wearing surface, here ceramic tiles 300 mm square.", concept="aeco-00806", move=(0, 0.36, 0), role="wearing surface")
    for i in range(3):
        for j in range(4):
            tiles.box("ceramic", -0.9 + 0.3 * i + 0.002, -0.6 + 0.3 * i - 0.002, y, y + 0.009, -0.6 + 0.3 * j + 0.002, -0.3 + 0.3 * j - 0.002)
    m.part("grout", "Grout", "The filling of the joints between the tiles.", move=(0, 0.3, 0), role="joint").box("dark", -0.9, 0.0, y, y + 0.007, -0.6, 0.6)
    m.part("wall", "Wall", "A piece of wall, for the base.", move=(0, 0, -0.3), role="context").box("gypsum", -0.9, 0.9, 0.15, 0.6, -0.7, -0.6)
    m.part("base", "Wall base", "A strip along the foot of the wall. It covers the edge of the floor finish and takes the knocks of cleaning.", move=(0, 0.2, -0.1), role="edge").box("wood", -0.9, 0.0, y, y + 0.1, -0.6, -0.585)


def m_wall_finish(m):
    m.part("studs", "Framing", "The studs of the wall.", move=(0, 0, -0.3), role="structure")
    for x in (-0.6, -0.2, 0.2, 0.6):
        m.parts[-1].box("galvanized", x - 0.02, x + 0.02, 0, 1.6, -0.09, 0)
    m.part("board", "Gypsum board", "The substrate. The finish is what is put on its face.", concept="aeco-00789", move=(0, 0, -0.15), role="substrate").box("gypsum", -0.8, 0.8, 0, 1.6, 0, 0.0125)
    m.part("primer", "Primer", "A first coat that seals the paper and the joint compound, so that the paint dries evenly.", move=(0, 0, 0), role="preparation").box("galvanized", -0.5, 0.8, 0.8, 1.6, 0.0125, 0.0135)
    m.part("paint", "Paint", "Two finish coats.", concept="aeco-00809", move=(0, 0, 0.15), role="finish").box("paint", -0.2, 0.8, 0.8, 1.6, 0.0135, 0.015)
    m.part("adhesive", "Tile adhesive", "A thin bed combed with a notched trowel.", move=(0, 0, 0.1), role="bond").box("galvanized", -0.5, 0.8, 0, 0.8, 0.0125, 0.0155)
    tiles = m.part("tiles", "Wall tiles", "Ceramic tiles on the lower part of the wall, where it gets wet or knocked.", concept="aeco-00806", move=(0, 0, 0.3), role="finish")
    for i in range(5):
        for j in range(4):
            tiles.box("ceramic", -0.2 + 0.2 * i + 0.002, 0.0 + 0.2 * i - 0.002, 0.2 * j + 0.002, 0.2 * j + 0.198, 0.0155, 0.0225)
    m.part("trim", "Trim", "A strip that finishes the top edge of the tiling.", move=(0, 0.1, 0.3), role="edge").box("chrome", -0.2, 0.8, 0.8, 0.812, 0.0155, 0.024)


def m_platform_lift(m):
    m.part("lower-floor", "Lower floor", "The lower level.", move=(0, -0.3, 0), role="context").box("concrete", -1.6, 1.4, -0.15, 0, -1.0, 1.0)
    m.part("upper-floor", "Upper floor", "The upper landing, 1.2 m higher.", move=(0.8, 0, 0), role="context").box("concrete", 0.75, 2.2, 0, 1.2, -1.0, 1.0)
    tower = m.part("drive-tower", "Drive tower", "A column beside the deck with a screw or a hydraulic ram that raises it, and the guide rails.", concept="aeco-01067", move=(0, 0, -0.5), role="drive")
    tower.box("paint", -0.7, 0.7, 0, 2.3, -0.9, -0.7)
    m.part("deck", "Deck", "An open platform, large enough for a wheelchair and a companion. It has no car walls or roof.", move=(0, 0.2, 0), role="carrying").box("steel", -0.7, 0.7, 0.3, 0.36, -0.7, 0.55)
    side = m.part("side-guards", "Side guards", "Panels about 1.1 m high on the open sides of the deck.", move=(0, 0.2, 0.5), role="protection")
    side.box("glass", -0.7, 0.7, 0.36, 1.46, 0.52, 0.55)
    gates = m.part("gates", "Gates", "A gate at each landing. A gate stays locked unless the deck is level with it.", move=(-0.5, 0, 0), role="protection")
    gates.box("glass", -0.73, -0.7, 0.36, 1.46, -0.7, 0.55)
    gates.box("glass", 0.75, 0.78, 1.2, 2.3, -0.7, 0.55)
    m.part("controls", "Controls", "A button that must be held down all the way. Letting go stops the deck.", move=(0, 0.4, 0), role="operation").box("dark", -0.1, 0.1, 1.2, 1.4, -0.7, -0.67)
    m.part("safety-edge", "Safety edge", "A pressure-sensitive skirt under the deck. If it touches anything, the lift stops.", move=(0, -0.1, 0), role="safety").solid("dark", frame_ring(-0.7, 0.7, -0.7, 0.55, 0, 0.04, 0.03).rotate((90, 0, 0)).translate((0, 0.3, 0)))


def m_casework(m):
    m.part("toe-kick", "Toe kick", "A recessed plinth, so that one can stand close to the counter.", move=(0, -0.2, 0), role="base").box("dark", -0.9, 0.9, 0, 0.1, -0.25, 0.25)
    m.part("carcass", "Base cabinet carcass", "The box of the cabinet, of panels joined in the shop.", move=(0, 0, 0), role="body").solid("wood", cabinet(-0.9, 0.9, 0.1, 0.86, -0.3, 0.3, t=0.018))
    m.part("divider", "Divider and shelf", "An upright that divides the cabinet, and an adjustable shelf.", move=(0, 0, 0.3), role="body").box("wood", -0.009, 0.009, 0.118, 0.842, -0.28, 0.29)
    m.parts[-1].box("wood", -0.88, -0.01, 0.45, 0.468, -0.28, 0.27)
    doors = m.part("doors", "Doors", "Two doors on concealed hinges.", move=(-0.3, 0, 0.6), role="front")
    for x in (-0.898, -0.448):
        doors.box("panel", x, x + 0.446, 0.1, 0.86, 0.3, 0.318)
        doors.box("chrome", x + 0.2, x + 0.25, 0.75, 0.76, 0.318, 0.34)
    dr = m.part("drawers", "Drawers", "Three drawers on metal slides.", move=(0.3, 0, 0.7), role="front")
    for i in range(3):
        y = 0.1 + 0.255 * i
        dr.box("panel", 0.002, 0.898, y + 0.002, y + 0.251, 0.3, 0.318)
        dr.box("chrome", 0.35, 0.55, y + 0.12, y + 0.13, 0.318, 0.34)
        dr.solid("wood", cut(solid_box(0.03, 0.87, y + 0.02, y + 0.2, -0.25, 0.3), solid_box(0.042, 0.858, y + 0.032, y + 0.3, -0.238, 0.288)))
    m.part("countertop", "Countertop", "The work surface. It overhangs the front a little.", move=(0, 0.4, 0), role="work surface").box("ceramic", -0.92, 0.92, 0.86, 0.9, -0.3, 0.34)
    m.part("backsplash", "Backsplash", "A strip up the wall at the back of the counter.", move=(0, 0.4, -0.2), role="wall protection").box("ceramic", -0.92, 0.92, 0.9, 1.0, -0.3, -0.28)
    wall = m.part("wall-cabinet", "Wall cabinet", "An upper cabinet hung on the wall.", move=(0, 0.8, 0), role="body")
    wall.solid("wood", cabinet(-0.9, 0.9, 1.4, 2.1, -0.3, 0.05, t=0.018))
    wall.box("wood", -0.88, 0.88, 1.74, 1.758, -0.28, 0.04)


def m_fixed_seating(m):
    m.part("floor", "Stepped floor", "Two steps of a raked floor. Each row sits higher than the one in front, so that everyone sees.", move=(0, -0.3, 0), role="context").box("concrete", -1.3, 1.3, -0.15, 0, -0.5, 1.0)
    m.parts[-1].box("concrete", -1.3, 1.3, -0.15, 0.3, -1.4, -0.5)
    st = m.part("standards", "Standards", "Steel legs bolted to the floor. Neighbouring seats share one.", move=(0, 0, 0), role="support")
    arms = m.part("armrests", "Armrests", "An armrest on top of each standard.", move=(0, 0.2, 0), role="comfort")
    for i in range(5):
        x = -1.1 + 0.55 * i
        st.box("dark", x - 0.02, x + 0.02, 0, 0.6, -0.05, 0.25)
        st.box("dark", x - 0.06, x + 0.06, 0, 0.01, -0.1, 0.3)
        arms.box("wood", x - 0.03, x + 0.03, 0.6, 0.63, -0.05, 0.3)
    seats = m.part("seats", "Tip-up seats", "The seat swings up by itself when nobody sits on it. That leaves a clear way along the row.", move=(0, 0, 0.4), role="seat")
    backs = m.part("backs", "Backs", "Upholstered backs, leaning a little.", move=(0, 0.3, -0.3), role="seat")
    for i in range(4):
        x = -1.08 + 0.55 * i
        if i == 1:
            seats.bar("panel", (x + 0.255, 0.42, 0.02), (x + 0.255, 0.82, 0.08), 0.47, 0.07, up=(1, 0, 0))
        else:
            seats.box("panel", x, x + 0.51, 0.4, 0.47, -0.0, 0.42)
        backs.bar("panel", (x + 0.255, 0.4, -0.05), (x + 0.255, 0.95, -0.15), 0.5, 0.07, up=(1, 0, 0))
    m.part("row-letter", "Row end panel", "A panel at the aisle with the row letter and a low light.", move=(0.4, 0, 0), role="wayfinding").box("wood", 1.12, 1.14, 0, 0.7, -0.15, 0.35)


def m_loading_dock_equipment(m):
    m.part("dock", "Dock platform", "The floor of the building, about 1.2 m above the yard, the height of a truck bed.", move=(-0.6, 0, 0), role="context").solid(
        "concrete", cut(solid_box(-3.0, 0, 0, 1.2, -2.2, 2.2), solid_box(-2.4, 0.1, 0.7, 1.3, -1.0, 1.0)))
    m.part("wall", "Wall and door opening", "The outside wall with the dock door.", move=(-0.2, 1.0, 0), role="context").solid(
        "panel", cut(solid_box(-0.2, 0, 1.2, 5.0, -2.2, 2.2), solid_box(-1, 1, 1.2, 4.0, -1.3, 1.3)))
    m.part("leveler-deck", "Dock leveler", "A hinged steel plate in a pit in the floor. It tilts up or down to bridge the difference in height between the dock and the truck bed.",
           move=(0, 0.6, 0), role="bridge").extrude("steel", [(-2.4, 1.14), (0.0, 1.29), (0.0, 1.35), (-2.4, 1.2)], "z", -0.98, 0.98)
    m.part("lip", "Lip", "A hinged flap at the front edge. It swings out and rests on the truck bed.", move=(0.4, 0.6, 0), role="bridge").extrude("steel", [(0.0, 1.31), (0.4, 1.31), (0.4, 1.35), (0.0, 1.35)], "z", -0.98, 0.98)
    m.part("lift-cylinder", "Lift cylinder", "A hydraulic cylinder in the pit that raises the plate.", move=(0, 0, 0), role="hydraulics").cyl("chrome", (-1.6, 0.72, 0), (-0.6, 1.2, 0), 0.05, n=10)
    bump = m.part("bumpers", "Bumpers", "Thick rubber blocks on the dock face. The truck backs up against them.", move=(0.4, 0, 0), role="impact protection")
    for z in (-1.4, 1.4):
        bump.box("dark", 0, 0.12, 0.7, 1.2, z - 0.15, z + 0.15)
    seal = m.part("dock-seal", "Dock seal", "Foam pads round the door. The back of the truck presses into them and closes the gap, which keeps weather out and heat in.", move=(0.6, 1.0, 0), role="weather seal")
    seal.box("membrane", 0, 0.3, 1.2, 4.3, -1.6, -1.3)
    seal.box("membrane", 0, 0.3, 1.2, 4.3, 1.3, 1.6)
    seal.box("membrane", 0, 0.3, 4.0, 4.3, -1.3, 1.3)
    m.part("restraint", "Vehicle restraint", "A hook on the dock face that holds the rear bar of the truck, so that it cannot drive off while it is being loaded.", move=(0.5, -0.3, 0), role="safety").box("yellow", 0, 0.35, 0.3, 0.65, -0.15, 0.15)
    m.part("yard", "Yard", "The pavement where the truck stands.", move=(0, -0.4, 0), role="context").box("asphalt", 0, 2.0, -0.1, 0, -2.2, 2.2)


def m_site_lighting(m):
    m.cut = (0, 0, -1, 0.0)
    m.part("ground", "Ground", "The pavement and the soil around the base.", move=(0, 0, 0), role="context").solid("gravel", cut(solid_box(-1.2, 1.2, -1.6, 0, -1.2, 1.2), solid(lambda s: s.cyl(None, (0, -1.5, 0), (0, 0.1, 0), 0.3, n=20))))
    m.part("foundation", "Foundation", "A concrete pier in the ground, deep enough that the wind cannot push the pole over.", move=(0, -0.4, 0), role="support").cyl("concrete", (0, -1.5, 0), (0, 0.15, 0), 0.3, n=20)
    bolts = m.part("anchor-bolts", "Anchor bolts", "Four bolts cast into the concrete. The base plate of the pole is set on nuts on them, which lets the pole be made exactly upright.", move=(0, 0.2, 0), role="fixing")
    for sx in (-1, 1):
        for sz in (-1, 1):
            bolts.cyl("steel", (sx * 0.13, -0.5, sz * 0.13), (sx * 0.13, 0.25, sz * 0.13), 0.012, n=8)
    m.part("conduit", "Underground conduit", "A buried tube that brings the cable into the base.", concept="aeco-01065", move=(-0.5, -0.2, 0), role="supply").tube(
        "plastic", [(-1.2, -0.6, 0), (-0.3, -0.6, 0), (-0.05, -0.5, 0), (0, -0.2, 0), (0, 0.2, 0)], 0.03, n=10)
    pole = m.part("pole", "Pole", "A tapered steel tube on a base plate, here 6 m high. A small door near the foot gives access to the wiring.", move=(0, 0.6, 0), role="support")
    pole.box("galvanized", -0.18, 0.18, 0.18, 0.2, -0.18, 0.18)
    pole.cyl("galvanized", (0, 0.2, 0), (0, 6.0, 0), 0.08, r1=0.04, n=16)
    pole.box("dark", -0.03, 0.03, 0.5, 0.75, 0.07, 0.085)
    m.part("arm", "Arm", "A short arm that holds the light out over the road.", move=(0.3, 1.2, 0), role="support").tube("galvanized", [(0, 5.9, 0), (0.1, 6.15, 0), (0.4, 6.25, 0), (0.9, 6.25, 0)], 0.03, n=10)
    head = m.part("luminaire", "Luminaire", "A flat LED head that throws its light down and forwards, and none up into the sky.", concept="aeco-00827", move=(0.8, 1.2, 0), role="light source")
    head.box("dark", 0.8, 1.5, 6.2, 6.3, -0.15, 0.15)
    head.box("glass", 0.85, 1.45, 6.19, 6.2, -0.12, 0.12)


def m_ready_mix_concrete(m):
    y = 0
    for pid, label, note, mat, h, extra in (
            ("coarse-aggregate", "Coarse aggregate", "Gravel or crushed stone: about 40 parts in 100 by volume. It is the skeleton of the concrete, and the cheapest part.", "gravel", 0.40, {"concept": "aeco-00785"}),
            ("fine-aggregate", "Fine aggregate", "Sand: about 28 parts. It fills the spaces between the stones.", "lumber", 0.28, {"concept": "aeco-00785"}),
            ("water", "Water", "About 16 parts. It reacts with the cement, and makes the mix soft enough to place. More water than needed makes weaker concrete.", "water", 0.16, {}),
            ("cement", "Cement", "About 11 parts. With the water it forms the paste that coats every grain and hardens into stone.", "galvanized", 0.11, {}),
            ("air", "Air", "About 5 parts, as tiny bubbles, put in on purpose where the concrete must stand frost.", "glass", 0.05, {})):
        m.part(pid, label, note, move=(-0.3, y * 0.6, 0), role="ingredient", share_by_volume=f"{round(h * 100)} %", **extra).box(mat, -1.3, -0.3, y, y + h, -0.5, 0.5)
        y += h
    m.part("admixtures", "Admixtures", "Small doses of chemicals that change how the mix behaves: they make it flow more easily, or set later, or set sooner.", move=(-0.3, 1.0, 0.4), role="ingredient").cyl("plastic", (-0.8, 1.0, 0.3), (-0.8, 1.12, 0.3), 0.04, n=12)
    mix = m.part("fresh-concrete", "Fresh concrete", "One cubic metre of the mix as the truck delivers it: grey, soft, and ready to be placed and compacted within about an hour and a half.", move=(0.5, 0, 0), role="product")
    mix.box("concrete", 0.3, 1.3, 0, 1.0, -0.5, 0.5)
    stones = m.part("stones-in-the-mix", "Stones in the mix", "On a cut face one sees the stones, spread evenly through the paste.", move=(0.5, 0, 0.3), role="product")
    for i in range(40):
        u, v = (math.sin(i * 12.9898) * 43758.5453) % 1, (math.sin(i * 78.233) * 12543.123) % 1
        r = 0.02 + 0.02 * ((i * 7) % 5) / 4
        stones.cyl("gravel", (0.36 + 0.88 * u, 0.06 + 0.88 * v, 0.5), (0.36 + 0.88 * u, 0.06 + 0.88 * v, 0.503), r, n=6 + i % 3)


def m_aggregate(m):
    def pile(part, mat, cx, r, h, n=20):
        part.cyl(mat, (cx, 0, 0), (cx, h, 0), r, r1=r * 0.15, n=n)
    sand = m.part("sand", "Sand", "Fine aggregate: grains smaller than about 5 mm. It goes into concrete and mortar, and under paving.", move=(-0.4, 0, 0), role="fine aggregate", size="0 to 5 mm")
    pile(sand, "lumber", -1.6, 0.6, 0.4, n=28)
    gravel = m.part("gravel", "Gravel", "Coarse aggregate from a river or a pit. Water has rounded the stones. Rounded stones make concrete that flows easily.", move=(0, 0, 0), role="coarse aggregate", size="5 to 40 mm")
    pile(gravel, "gravel", 0, 0.6, 0.45, n=28)
    crushed = m.part("crushed-stone", "Crushed stone", "Coarse aggregate made by crushing quarried rock. The pieces are sharp-cornered and lock together, which is what a road base or a railway bed needs.",
                     move=(0.4, 0, 0), role="coarse aggregate", size="5 to 60 mm")
    pile(crushed, "concrete", 1.6, 0.6, 0.5, n=7)
    gs = m.part("gravel-stones", "Rounded stones", "A few stones of the gravel, larger than life.", move=(0, 0, 0.5), role="detail")
    cs = m.part("crushed-pieces", "Angular pieces", "A few pieces of the crushed stone, larger than life.", move=(0.4, 0, 0.5), role="detail")
    for i in range(7):
        a = 0.9 * i
        gs.solid("gravel", solid_loft([ellipse((-0.4 + 0.13 * i, y, 0.85 + 0.08 * math.sin(a)), r, r * 0.8, n=10) for y, r in ((0, 0.02), (0.02, 0.05), (0.05, 0.05), (0.07, 0.02))]))
        cs.solid("concrete", solid_box(-0.04, 0.04, 0, 0.07, -0.05, 0.05).rotate((20 * (i % 3), 37 * i, 15 * (i % 2))).translate((1.2 + 0.13 * i, 0.05, 0.85 + 0.08 * math.cos(a))))
    sv = m.part("sieves", "Test sieves", "A stack of sieves with ever smaller openings. Shaking a sample through them shows how much there is of each size; a good mix of sizes packs tightly.", move=(0, 0.3, -0.6), role="grading")
    for i in range(4):
        sv.solid("galvanized", cut(solid(lambda s: s.cyl(None, (0, 0.1 * i, -1.2), (0, 0.1 * i + 0.09, -1.2), 0.15, n=24)), solid(lambda s: s.cyl(None, (0, 0.1 * i + 0.01, -1.2), (0, 0.1 * i + 0.2, -1.2), 0.142, n=24))))


def m_cement_board(m):
    m.part("studs", "Studs", "The wall framing.", move=(0, 0, -0.3), role="context")
    for x in (-0.6, -0.2, 0.2, 0.6):
        m.parts[-1].box("galvanized", x - 0.02, x + 0.02, 0, 1.2, -0.09, 0)
    m.part("core", "Core", "Portland cement with light aggregate. Unlike gypsum board it does not soften or rot when it gets wet.", move=(0, 0, 0), role="body", thickness_mm="12.5").box("concrete", -0.8, 0.8, 0, 1.2, 0.001, 0.0115)
    for pid, label, z0, mv in (("back-mesh", "Back mesh", 0.0, -0.12), ("face-mesh", "Face mesh", 0.0115, 0.12)):
        mesh_part = m.part(pid, label, "A net of glass fibre in the surface. It holds the brittle core together and lets the board be cut by scoring and snapping.", move=(0, 0, mv), role="reinforcement")
        for i in range(17):
            mesh_part.box("plastic", -0.8 + 0.1 * i - 0.004, -0.8 + 0.1 * i + 0.004, 0, 1.2, z0, z0 + 0.001)
        for j in range(13):
            mesh_part.box("plastic", -0.8, 0.8, max(0.1 * j - 0.004, 0), min(0.1 * j + 0.004, 1.2), z0, z0 + 0.001)
    sc = m.part("screws", "Screws", "Corrosion-resistant screws into the studs.", move=(0, 0, 0.25), role="fixing")
    for x in (-0.6, -0.2, 0.2, 0.6):
        for j in range(5):
            sc.cyl("chrome", (x, 0.1 + 0.25 * j, 0.0125), (x, 0.1 + 0.25 * j, 0.014), 0.006, n=8)
    m.part("joint-tape", "Joint tape", "Alkali-resistant mesh tape bedded in mortar over the joint between two boards.", move=(0, 0, 0.35), role="joint").box("plastic", -0.03, 0.03, 0, 1.2, 0.0125, 0.0135)
    tiles = m.part("tile", "Tile", "The board is a base for tile in showers and other wet places.", concept="aeco-00806", move=(0, 0, 0.5), role="finish")
    for i in range(3):
        for j in range(3):
            tiles.box("ceramic", 0.2 + 0.2 * i + 0.002, 0.4 + 0.2 * i - 0.002, 0.2 * j + 0.002, 0.2 * j + 0.198, 0.0155, 0.0225)


def m_roofing_membrane(m):
    y = stack(m, [("deck", "Roof deck", "The structure of the roof.", "concrete", 0.12, None, {"role": "substrate"}),
                  ("insulation", "Insulation", "Rigid boards under the membrane.", "insulation", 0.1, "aeco-00791", {"role": "substrate"})], x0=-1.2, x1=1.2, z0=-0.8, z1=0.8, step=0.3)
    m.part("sheet-1", "Membrane sheet", "A sheet rolled out over the roof. It is the waterproof layer, and it lies open to sun, rain and foot traffic.", move=(0, 0.3, -0.2), role="waterproofing", thickness_mm="1.5").box("membrane", -1.2, 0.5, y, y + 0.002, -0.8, 0.05)
    m.part("sheet-2", "Next sheet", "The next sheet overlaps the first by about 120 mm.", move=(0, 0.45, 0.2), role="waterproofing", thickness_mm="1.5").box("membrane", -1.2, 0.5, y + 0.002, y + 0.004, -0.07, 0.8)
    fp = m.part("fasteners", "Fasteners and plates", "Screws with wide plates along the edge of the lower sheet, through the insulation into the deck. The lap of the next sheet covers them.", move=(0, 0.38, 0), role="fixing")
    for i in range(6):
        fp.cyl("chrome", (-1.05 + 0.3 * i, y + 0.002, 0.0), (-1.05 + 0.3 * i, y + 0.0035, 0.0), 0.035, n=14)
        fp.cyl("steel", (-1.05 + 0.3 * i, y - 0.15, 0.0), (-1.05 + 0.3 * i, y + 0.002, 0.0), 0.004, n=6)
    m.part("seam", "Welded seam", "The edge of the upper sheet is fused to the lower one with hot air. The two become one piece; a good seam is as strong as the sheet.", move=(0, 0.6, 0), role="joint", width_mm="40").box("dark", -1.2, 0.5, y + 0.004, y + 0.005, -0.07, -0.03)


def m_waterproofing_membrane(m):
    m.part("footing", "Footing", "The base of the wall.", concept="aeco-01002", move=(0, -0.3, 0), role="context").box("concrete", -1.0, 1.0, -0.3, 0, -0.5, 0.4)
    m.part("wall", "Foundation wall", "A concrete wall below ground. Water in the soil presses on it.", concept="aeco-00586", move=(0, 0, -0.3), role="substrate").box("concrete", -1.0, 1.0, 0, 2.0, -0.3, 0)
    m.part("primer", "Primer", "A thin coat on the clean concrete that makes the membrane stick.", move=(0, 0, 0), role="preparation").box("dark", -0.7, 1.0, 0, 2.0, 0, 0.001)
    m.part("fillet", "Fillet", "A rounded bead of mastic in the corner at the footing, so that the sheet is not bent sharply.", move=(0, 0, 0.1), role="detail").extrude("dark", swap([(0, 0), (0.05, 0), (0, 0.05)]), "x", -0.7, 1.0)
    m.part("sheet-1", "Membrane sheet", "A self-adhesive sheet of rubberized bitumen. Pressed on, it forms a continuous skin that water cannot pass.", move=(0, 0, 0.2), role="waterproofing", thickness_mm="1.5").box("membrane", -0.4, 0.35, 0.0, 2.0, 0.001, 0.0025)
    m.part("sheet-2", "Next sheet", "It overlaps the first by about 60 mm. The laps are rolled down hard.", move=(0, 0, 0.35), role="waterproofing", thickness_mm="1.5").box("membrane", 0.29, 1.0, 0.0, 2.0, 0.0025, 0.004)
    m.part("protection-board", "Drainage and protection board", "A dimpled sheet in front of the membrane. It guards it against stones in the backfill and gives the water a way down to the drain.", move=(0, 0, 0.55), role="protection").box("plastic", 0.0, 1.0, 0.0, 1.9, 0.004, 0.014)
    m.part("drain", "Footing drain", "A perforated pipe in gravel at the foot of the wall. It leads the water away, so that it does not stand against the wall.", move=(0, 0, 0.8), role="drainage").solid(
        "plastic", cut(solid(lambda s: s.cyl(None, (-1.0, 0.08, 0.2), (1.0, 0.08, 0.2), 0.06, n=16)), solid(lambda s: s.cyl(None, (-1.1, 0.08, 0.2), (1.1, 0.08, 0.2), 0.052, n=16))))


def m_vapor_retarder(m):
    y = stack(m, [("subgrade", "Subgrade", "The compacted ground.", "gravel", 0.15, None, {"role": "context"}),
                  ("base", "Granular base", "A layer of clean crushed stone. It breaks the rise of water from the ground.", "concrete", 0.1, "aeco-00785", {"role": "context"})], x0=-1.2, x1=1.2, z0=-0.8, z1=0.8, step=0.3)
    m.part("sheet-1", "Vapor retarder sheet", "A tough plastic sheet under the slab. Liquid water does not get through it, and water vapour only very slowly. It keeps the moisture of the ground out of the slab and the flooring on it.",
           move=(0, 0.3, -0.2), role="vapor control", thickness_mm="0.4").box("film", -1.2, 0.6, y, y + 0.001, -0.8, 0.1)
    m.part("sheet-2", "Next sheet", "It overlaps the first by 150 mm.", move=(0, 0.42, 0.2), role="vapor control", thickness_mm="0.4").box("film", -1.2, 0.6, y + 0.001, y + 0.002, -0.05, 0.8)
    m.part("tape", "Seam tape", "Tape along the lap, which makes the layer continuous.", move=(0, 0.54, 0), role="joint").box("dark", -1.2, 0.6, y + 0.002, y + 0.0028, -0.1, 0.0)
    pen = m.part("pipe-boot", "Pipe and boot", "Where a pipe comes through, a collar of the same sheet is taped round it. A hole left open would undo the whole layer.", move=(0, 0.6, 0.3), role="penetration")
    pen.cyl("plastic", (-0.6, y - 0.2, 0.45), (-0.6, y + 0.4, 0.45), 0.05, n=14)
    pen.cyl("dark", (-0.6, y + 0.002, 0.45), (-0.6, y + 0.06, 0.45), 0.13, r1=0.055, n=14)
    m.part("slab", "Slab on grade", "The concrete floor placed on top.", concept="aeco-01012", move=(0, 0.9, 0), role="context").solid(
        "concrete", cut(solid_box(-1.2, 0.0, y + 0.002, y + 0.127, -0.8, 0.8), solid(lambda s: s.cyl(None, (-0.6, 0, 0.45), (-0.6, 1, 0.45), 0.052, n=14))))


def m_air_barrier_membrane(m):
    m.part("studs", "Framing", "The wall framing.", move=(0, 0, -0.3), role="context")
    for x in (-0.8, -0.4, 0.4, 0.8):
        m.parts[-1].box("lumber", x - 0.02, x + 0.02, 0, 1.8, -0.14, 0)
    for y in (0.6, 1.3):
        m.parts[-1].box("lumber", -0.4, 0.4, y - 0.04 * (y > 1), y + 0.04 * (y < 1), -0.14, 0)
    opening = solid_box(-0.38, 0.38, 0.64, 1.26, -1, 1)
    m.part("sheathing", "Sheathing", "Boards on the outside of the framing. The membrane goes on them.", concept="aeco-00790", move=(0, 0, -0.15), role="substrate").solid("lumber", cut(solid_box(-1.0, 1.0, 0, 1.8, 0, 0.012), opening))
    m.part("lower-sheet", "Lower sheet", "A sheet that lets water vapour out but not air or rain in. It goes on from the bottom up.", move=(0, 0, 0.15), role="air and water control").solid("membrane", cut(solid_box(-1.0, 1.0, 0, 0.95, 0.012, 0.013), opening))
    m.part("upper-sheet", "Upper sheet", "The sheet above laps over the one below, like shingles, so that water running down stays outside.", move=(0, 0, 0.3), role="air and water control").solid(
        "membrane", cut(solid_box(-0.4, 1.0, 0.85, 1.8, 0.013, 0.014), opening))
    m.part("seam-tape", "Seam tape", "Tape over the lap. Air leaks at joints, not through the sheet; the tape is what makes the layer airtight.", move=(0, 0, 0.45), role="joint").box("dark", 0.0, 1.0, 0.82, 0.88, 0.014, 0.0148)
    fl = m.part("opening-flashing", "Flashing tape at the opening", "Tape that turns the membrane into the window opening: first the sill, then the sides, then the top.", move=(0, 0, 0.55), role="joint")
    fl.solid("dark", cut(solid_box(-0.46, 0.46, 0.56, 1.34, 0.014, 0.015), opening))
    fl.box("dark", -0.38, 0.38, 0.64, 0.642, -0.1, 0.014)
    fs = m.part("fasteners", "Cap fasteners", "Nails with wide plastic caps hold the sheet until the cladding is on.", move=(0, 0, 0.65), role="fixing")
    for x in (-0.8, 0.8):
        for j in range(4):
            fs.cyl("plastic", (x, 0.2 + 0.45 * j, 0.014), (x, 0.2 + 0.45 * j, 0.016), 0.012, n=10)


def m_sealant(m):
    m.cut = (-1, 0, 0, 0.0)
    for pid, label, s in (("panel-left", "Panel", -1), ("panel-right", "Panel", 1)):
        m.part(pid, label, "One of the two building parts that meet at the joint. They move towards and away from each other as they warm and cool.", move=(0, 0, s * 0.03), role="substrate").box(
            "concrete", -0.2, 0.2, 0, 0.06, min(s * 0.01, s * 0.15), max(s * 0.01, s * 0.15))
    m.part("primer", "Primer", "A coat on the joint faces that helps the sealant stick, where the maker asks for it.", move=(0, 0.02, 0), role="adhesion").box("dark", -0.2, 0.2, 0.035, 0.06, -0.01, -0.0095)
    m.parts[-1].box("dark", -0.2, 0.2, 0.035, 0.06, 0.0095, 0.01)
    m.part("backer-rod", "Backer rod", "A foam cord pushed into the joint first. It sets the depth of the sealant, and the sealant does not stick to it.", move=(0, -0.03, 0), role="backing").cyl("plastic", (-0.2, 0.036, 0), (0.2, 0.036, 0), 0.012, n=14)
    m.part("sealant", "Sealant bead", "The sealant, gunned in and tooled. It sticks to the two sides only, and it is thinner in the middle than at the sides, like an hourglass. That shape lets it stretch and squeeze without tearing.",
           move=(0, 0.05, 0), role="seal", width_mm="20", depth_mm="10").extrude("membrane", swap([(-0.0095, 0.058), (0, 0.055), (0.0095, 0.058), (0.0095, 0.04), (0.005, 0.047), (0, 0.048), (-0.005, 0.047), (-0.0095, 0.04)]), "x", -0.2, 0.2)


def m_lockset(m):
    m.part("door", "Door", "A piece of the door, with a hole through the face and one in from the edge.", concept="aeco-00799", move=(0, 0, 0), role="context").solid(
        "wood", cut(solid_box(-0.3, 0, -0.2, 0.2, -0.022, 0.022), solid(lambda s: s.cyl(None, (-0.07, 0, -1), (-0.07, 0, 1), 0.027, n=20)), solid(lambda s: s.cyl(None, (-0.07, 0, 0), (0.01, 0, 0), 0.0125, n=14))))
    m.part("chassis", "Lock body", "The mechanism in the hole through the door. It turns the movement of the lever into the pulling back of the latch.", move=(0, 0.15, 0), role="mechanism").cyl("steel", (-0.07, 0, -0.022), (-0.07, 0, 0.022), 0.025, n=16)
    m.part("latch", "Latch bolt", "A spring bolt with a sloped face. It slides back by itself when the door is pushed shut, and springs out into the strike.", move=(0.1, 0, 0), role="latching").cyl("chrome", (-0.06, 0, 0), (0.012, 0, 0), 0.011, n=12)
    m.part("faceplate", "Latch faceplate", "The plate on the edge of the door.", move=(0.05, 0, 0), role="trim").box("chrome", 0, 0.002, -0.028, 0.028, -0.0125, 0.0125)
    for pid, label, s, note in (("outside-lever", "Outside lever", 1, "The handle on the outside, with the key cylinder in it."), ("inside-lever", "Inside lever", -1, "The handle on the inside. It always opens the door, locked or not, so that nobody is shut in.")):
        lev = m.part(pid, label, note, move=(0, 0, s * 0.12), role="operation")
        lev.cyl("chrome", (-0.07, 0, s * 0.022), (-0.07, 0, s * 0.03), 0.035, n=20)
        lev.cyl("chrome", (-0.07, 0, s * 0.03), (-0.07, 0, s * 0.065), 0.011, n=12)
        lev.tube("chrome", [(-0.07, 0, s * 0.06), (-0.09, 0, s * 0.065), (-0.19, 0, s * 0.065)], 0.009, n=10)
    m.part("cylinder", "Key cylinder", "A plug that only the right key can turn. Pins of different lengths block it until the cuts of the key line them up.", move=(0, 0.1, 0.2), role="security").cyl("galvanized", (-0.07, 0, 0.06), (-0.07, 0, 0.072), 0.007, n=10)
    m.part("strike", "Strike plate", "A plate on the frame with a hole that the latch springs into.", concept="aeco-00800", move=(0.15, 0, 0), role="keeper").solid(
        "chrome", cut(solid_box(0.006, 0.008, -0.03, 0.03, -0.014, 0.02), solid_box(0, 1, -0.012, 0.012, -0.009, 0.009)))


def m_exit_device(m):
    m.part("door", "Door", "A door on an exit route. It opens in the direction of escape.", concept="aeco-00799", move=(0, 0, -0.1), role="context").box("paint", -0.45, 0.45, -0.3, 0.3, -0.045, 0)
    m.part("housing", "Housing", "A rail across the door at waist height.", move=(0, 0, 0), role="body").solid("galvanized", cut(solid_box(-0.42, 0.42, -0.04, 0.04, 0, 0.05), solid_box(-0.3, 0.2, -0.03, 0.03, 0.02, 1)))
    m.part("push-pad", "Push pad", "The part that people push. The weight of a body leaning on it, without any knowledge of the lock and in the dark or in a crowd, is enough to open the door.",
           move=(0, 0, 0.1), role="operation").box("chrome", -0.3, 0.2, -0.028, 0.028, 0.03, 0.065)
    m.part("mechanism", "Linkage", "A bar inside the rail that carries the push along to the latch.", move=(0, 0.1, 0), role="mechanism").box("steel", -0.3, 0.38, -0.006, 0.006, 0.006, 0.018)
    m.part("latch", "Latch bolt", "A bolt at the lock edge of the door. It pulls back when the pad is pushed.", move=(0.12, 0, 0), role="latching").box("chrome", 0.42, 0.455, -0.015, 0.015, 0.01, 0.035)
    m.part("end-cap", "End cap", "The cover at the hinge end.", move=(-0.1, 0, 0), role="trim").box("dark", -0.44, -0.42, -0.04, 0.04, 0, 0.05)
    m.part("strike", "Strike", "A stop on the frame that the latch catches behind.", concept="aeco-00800", move=(0.25, 0, 0), role="keeper").box("chrome", 0.46, 0.49, -0.03, 0.03, 0.0, 0.03)
    m.part("dogging", "Dogging key hole", "A small key that holds the latch back, so that the door swings free during the hours the building is open.", move=(0, 0.1, 0.1), role="hold-open").cyl("dark", (0.3, 0, 0.05), (0.3, 0, 0.052), 0.008, n=10)


def m_ceramic_tile(m):
    m.cut = (0, 0, -1, 0.0)
    m.part("body", "Body", "Clay pressed into shape and fired. In porcelain the body is so dense that it takes up almost no water.", move=(0, 0, 0), role="body", thickness_mm="8").box("ceramic", -0.15, 0.15, 0.002, 0.0095, -0.15, 0.15)
    m.part("glaze", "Glaze", "A thin layer of glass fused onto the face. It gives the colour and the pattern, and keeps stains out.", move=(0, 0.06, 0), role="surface", thickness_mm="0.5").box("glass", -0.15, 0.15, 0.0095, 0.01, -0.15, 0.15)
    ribs = m.part("back-ribs", "Back pattern", "A raised pattern on the back. It gives the adhesive something to grip.", move=(0, -0.06, 0), role="bond")
    for i in range(7):
        ribs.box("ceramic", -0.14, 0.14, 0, 0.002, -0.13 + 0.04 * i, -0.11 + 0.04 * i)
    m.part("adhesive", "Adhesive bed", "Mortar combed into ridges on the floor. The tile is pressed into it until the ridges flatten.", move=(0, -0.12, 0), role="context").box("galvanized", -0.2, 0.36, -0.005, 0, -0.2, 0.2)
    m.part("neighbour", "Next tile", "A second tile, a joint's width away.", move=(0.1, 0, 0), role="context").box("ceramic", 0.155, 0.36, 0, 0.01, -0.15, 0.15)
    m.part("grout", "Grout joint", "The joint between two tiles, filled with grout. It takes up small differences in the size of the tiles.", move=(0.05, 0.08, 0), role="joint", width_mm="5").box("dark", 0.15, 0.155, 0, 0.009, -0.15, 0.15)


def m_carpet_tile(m):
    y = stack(m, [("secondary-backing", "Backing", "A heavy, stiff layer. It makes the tile lie flat by its own weight and keep its square shape.", "dark", 0.004, None, {"role": "stability"}),
                  ("glass-scrim", "Glass fleece", "A thin sheet of glass fibre in the backing. It stops the tile from shrinking or growing.", "plastic", 0.0005, None, {"role": "stability"}),
                  ("precoat", "Precoat", "A coat of latex that locks the tufts into the cloth.", "galvanized", 0.001, None, {"role": "bond"}),
                  ("primary-backing", "Primary backing", "The cloth that the yarn is tufted through.", "gypsum", 0.001, None, {"role": "carrier"})], x0=-0.25, x1=0.25, z0=-0.25, z1=0.25, step=0.08)
    pile = m.part("pile", "Pile", "Loops of yarn, usually nylon. It is the face that one sees and walks on.", move=(0, 0.48, 0), role="wearing surface", height_mm="4")
    for j in range(16):
        pile.cyl("panel", (-0.25, y + 0.004, -0.235 + 0.031 * j), (0.01, y + 0.004, -0.235 + 0.031 * j), 0.011, n=8)
    m.part("floor", "Floor", "The subfloor. Tiles are laid loose or on a tacky glue, so that one worn tile can be lifted and replaced.", move=(0, -0.12, 0), role="context").box("concrete", -0.35, 0.35, -0.03, 0, -0.35, 0.35)


def m_resilient_floor_tile(m):
    y = stack(m, [("backing", "Backing", "A balancing layer on the underside, which keeps the tile flat.", "dark", 0.001, None, {"role": "stability"}),
                  ("core", "Core", "The body of the tile: vinyl with mineral filler. It is firm, yet gives a little underfoot; that give is what resilient means.", "galvanized", 0.003, None, {"role": "body"}),
                  ("print-layer", "Print layer", "A printed film with the picture of wood or stone.", "wood", 0.0003, None, {"role": "appearance"}),
                  ("wear-layer", "Wear layer", "A clear, hard film on top. Its thickness decides how long the floor lasts.", "glass", 0.0007, None, {"role": "wearing surface"})], x0=-0.45, x1=0.45, z0=-0.09, z1=0.09, step=0.15)
    m.part("adhesive", "Adhesive", "A thin spread of glue on the subfloor.", move=(0, -0.06, 0), role="bond").box("plastic", -0.5, 0.5, -0.0005, 0, -0.2, 0.2)
    m.part("subfloor", "Subfloor", "A smooth, dry, level floor. Every bump shows through a thin tile.", move=(0, -0.12, 0), role="context").box("concrete", -0.5, 0.5, -0.03, -0.0005, -0.2, 0.2)
    m.part("neighbour", "Next plank", "The plank beside it, butted tight.", move=(0, 0, 0.1), role="context").box("wood", -0.45, 0.45, 0, y, 0.0905, 0.27)


def m_paint(m):
    can = m.part("can", "Can of paint", "Paint as it is bought: a liquid of pigment, binder and a thinner, which is water in most wall paints.", move=(-0.3, 0, 0), role="product")
    can.solid("galvanized", cut(solid(lambda s: s.cyl(None, (-0.5, 0, 0), (-0.5, 0.2, 0), 0.085, n=24)), solid(lambda s: s.cyl(None, (-0.5, 0.004, 0), (-0.5, 0.3, 0), 0.082, n=24))))
    can.tube("steel", [(-0.5 + 0.09 * math.cos(math.pi / 8 * i), 0.17 + 0.1 * math.sin(math.pi / 8 * i), 0.0) for i in range(9)], 0.003, n=6)
    m.part("liquid", "Liquid paint", "Pigment gives the colour and hides what is underneath. Binder is the glue that becomes the film. The thinner only makes it spreadable, and evaporates.",
           move=(-0.3, 0.15, 0), role="product").cyl("paint", (-0.5, 0.004, 0), (-0.5, 0.17, 0), 0.081, n=24)
    m.part("substrate", "Wall", "The surface to be painted, here gypsum board.", concept="aeco-00789", move=(0, 0, -0.1), role="substrate").box("gypsum", -0.2, 0.8, 0, 0.6, -0.0125, 0)
    m.part("primer", "Primer", "The first coat. It soaks in a little, seals the surface and gives the next coats an even ground to stick to.", move=(0, 0, 0.05), role="coat", order="1").box("galvanized", 0.0, 0.8, 0, 0.6, 0, 0.0008)
    m.part("first-coat", "First coat", "The first coat of the finish paint.", move=(0, 0, 0.1), role="coat", order="2").box("lumber", 0.2, 0.8, 0, 0.6, 0.0008, 0.0016)
    m.part("finish-coat", "Finish coat", "The second coat. Two thin coats cover better and last longer than one thick one. Dry, the whole film is about a tenth of a millimetre thick.",
           move=(0, 0, 0.15), role="coat", order="3").box("paint", 0.4, 0.8, 0, 0.6, 0.0016, 0.0024)
    roller = m.part("roller", "Roller", "A roller for the wide faces.", move=(0, 0.1, 0.25), role="tool")
    roller.cyl("panel", (0.45, 0.4, 0.03), (0.68, 0.4, 0.03), 0.025, n=16)
    roller.tube("steel", [(0.68, 0.4, 0.03), (0.72, 0.4, 0.03), (0.72, 0.3, 0.05), (0.57, 0.3, 0.05), (0.57, 0.15, 0.08)], 0.004, n=6)
    roller.cyl("dark", (0.57, 0.15, 0.08), (0.57, 0.02, 0.1), 0.012, n=8)


def m_wash_basin(m):
    m.cut = (-1, 0, 0, 0.0)
    m.part("wall", "Wall", "The wall behind the basin.", move=(0, 0, -0.2), role="context").box("ceramic", -0.45, 0.45, 0.2, 1.3, -0.05, 0)
    bowl_out = solid_loft([ellipse((0, y, 0.24), a, b, n=28) for y, a, b in ((0.7, 0.12, 0.1), (0.76, 0.24, 0.2), (0.85, 0.28, 0.23))])
    bowl_in = solid_loft([ellipse((0, y, 0.25), a, b, n=28) for y, a, b in ((0.715, 0.1, 0.08), (0.77, 0.22, 0.17), (0.9, 0.255, 0.2))])
    drain_hole = solid(lambda s: s.cyl(None, (0, 0.6, 0.25), (0, 0.8, 0.25), 0.02, n=12))
    m.part("bowl", "Bowl", "A basin of glazed vitreous china, fixed to the wall. The back ledge carries the faucet.", move=(0, 0, 0), role="vessel").solid(
        "ceramic", cut(join([bowl_out, solid_box(-0.28, 0.28, 0.79, 0.85, 0, 0.1)]), bowl_in, drain_hole, solid(lambda s: s.cyl(None, (0, 0.82, 0.02), (0, 0.82, 0.12), 0.006, n=8))))
    m.part("overflow", "Overflow", "A hole near the rim, with a channel in the china down to the drain. If the tap is left on with the plug in, the water goes down here and not onto the floor.",
           move=(0, 0.1, -0.05), role="safety").cyl("dark", (0, 0.82, 0.045), (0, 0.82, 0.052), 0.008, n=10)
    f = m.part("faucet", "Faucet", "It mixes hot and cold water and controls the flow.", concept="aeco-00814", move=(0, 0.25, 0), role="supply")
    f.cyl("chrome", (0, 0.85, 0.05), (0, 0.9, 0.05), 0.022, n=14)
    f.tube("chrome", [(0, 0.9, 0.05), (0, 0.97, 0.06), (0, 0.98, 0.12), (0, 0.95, 0.17)], 0.011, n=10)
    f.bar("chrome", (0, 0.985, 0.03), (0, 1.0, 0.1), 0.02, 0.008, up=(1, 0, 0))
    m.part("drain", "Drain", "The outlet in the bottom of the bowl, with a plug.", move=(0, -0.08, 0), role="waste").solid(
        "chrome", cut(solid(lambda s: s.cyl(None, (0, 0.6, 0.25), (0, 0.716, 0.25), 0.02, n=12)), solid(lambda s: s.cyl(None, (0, 0.5, 0.25), (0, 0.8, 0.25), 0.016, n=12))))
    m.part("trap", "Trap", "A U-shaped bend in the waste pipe that always stays full of water. The water blocks the smell of the sewer from coming up into the room.", concept="aeco-00813", move=(0, -0.2, 0), role="waste").tube(
        "chrome", [(0, 0.6, 0.25), (0, 0.5, 0.25), (0, 0.46, 0.22), (0, 0.46, 0.17), (0, 0.5, 0.14), (0, 0.55, 0.14), (0, 0.57, 0.1), (0, 0.57, 0.0)], 0.018, n=12)
    m.part("trap-water", "Water seal", "The water that stands in the trap.", move=(0, -0.2, 0.15), role="waste").tube("water", [(0, 0.5, 0.25), (0, 0.46, 0.22), (0, 0.46, 0.17), (0, 0.5, 0.14)], 0.015, n=10)
    sup = m.part("supplies", "Supply pipes and stops", "A hot and a cold pipe from the wall, each with a small valve to shut off this basin alone.", concept="aeco-00813", move=(0, -0.1, 0.2), role="supply")
    for x in (-0.08, 0.08):
        sup.tube("chrome", [(x, 0.5, 0.0), (x, 0.5, 0.05), (x, 0.55, 0.06), (x * 0.3, 0.84, 0.06)], 0.006, n=8)
        sup.cyl("chrome", (x, 0.5, 0.0), (x, 0.5, 0.03), 0.012, n=8)
    br = m.part("brackets", "Wall hanger", "A steel bracket bolted to the wall that carries the basin.", move=(0, -0.05, -0.1), role="support")
    br.box("steel", -0.2, 0.2, 0.76, 0.8, 0, 0.012)


def m_modular_unit(m):
    m.cut = (0, -1, 0, 1.3)
    frame = m.part("frame", "Steel frame", "A welded frame of hollow sections. It carries the unit when a crane lifts it, and carries the units stacked on top of it.", move=(0, 0, 0), role="structure")
    box_frame(frame, "steel", -3.0, 3.0, 0, 3.0, -1.5, 1.5, 0.12)
    m.part("floor", "Floor cassette", "Joists, insulation and a deck, finished in the factory.", move=(0, -0.5, 0), role="enclosure").box("wood", -2.88, 2.88, 0.02, 0.22, -1.38, 1.38)
    m.part("ceiling", "Ceiling cassette", "The lid of the unit. A gap is left between it and the floor of the unit above.", move=(0, 0.8, 0), role="enclosure").box("gypsum", -2.88, 2.88, 2.8, 2.98, -1.38, 1.38)
    m.part("walls", "Wall panels", "Framed, insulated and lined walls with a window and a door opening.", concept="aeco-00840", move=(0, 0, 0), role="enclosure").solid(
        "panel", cut(solid_box(-2.88, 2.88, 0.22, 2.8, -1.38, 1.38), solid_box(-2.76, 2.76, 0.2, 2.9, -1.26, 1.26), solid_box(-1.0, 1.0, 1.0, 2.4, 1, 2), solid_box(-2.2, -1.3, 0.22, 2.3, -2, -1)))
    m.part("window", "Window", "Fitted in the factory.", concept="aeco-00801", move=(0, 0, 0.6), role="opening").box("glass", -1.0, 1.0, 1.0, 2.4, 1.3, 1.33)
    m.part("partition", "Partition", "An inner wall that closes off the bathroom.", move=(0, 0, 0), role="interior").box("gypsum", 1.2, 1.3, 0.22, 2.8, -1.26, 1.26)
    fit = m.part("fit-out", "Fit-out", "Finishes, a bed, a desk and bathroom fixtures, all installed before the unit leaves the factory.", concept="aeco-00842", move=(0, 0, 0), role="interior")
    fit.box("panel", -2.7, -0.7, 0.22, 0.7, 0.2, 1.2)
    fit.box("wood", -0.4, 1.0, 0.95, 1.0, 0.7, 1.26)
    fit.box("ceramic", 1.6, 2.1, 0.22, 0.65, -1.2, -0.6)
    fit.box("ceramic", 2.2, 2.7, 0.9, 1.0, 0.5, 1.0)
    lugs = m.part("corner-fittings", "Corner fittings", "Strong blocks at the eight corners. The crane hooks onto the top ones, and the units are bolted to each other through them.", move=(0, 0.5, 0), role="connection")
    for x in (-3.0, 2.85):
        for z in (-1.5, 1.35):
            for y in (-0.03, 2.95):
                lugs.box("yellow", x, x + 0.15, y, y + 0.08, z, z + 0.15)
    m.part("service-riser", "Service connections", "Pipes and cables brought to one point at the back, to be joined on site to the risers of the building.", concept="aeco-00813", move=(0.5, 0, -0.4), role="services").box("dark", 2.3, 2.7, 0.3, 2.7, -1.6, -1.5)


def m_mep_rack(m):
    frame = m.part("frame", "Frame", "A welded steel frame, typically 6 m long, which carries everything. It is lifted into the ceiling of the corridor in one piece.", move=(0, 0, 0), role="structure")
    for x in (-2.8, 0, 2.8):
        for z in (-0.75, 0.75):
            frame.box("galvanized", x - 0.03, x + 0.03, 0, 1.0, z - 0.03, z + 0.03)
        for y in (0.0, 0.5):
            frame.box("galvanized", x - 0.03, x + 0.03, y, y + 0.06, -0.75, 0.75)
    for z in (-0.75, 0.75):
        frame.box("galvanized", -2.8, 2.8, 0.94, 1.0, z - 0.03, z + 0.03)
    hang = m.part("hangers", "Hanger rods", "Threaded rods from the frame to anchors in the slab above.", move=(0, 0.5, 0), role="support")
    for x in (-2.8, 0, 2.8):
        for z in (-0.75, 0.75):
            hang.cyl("steel", (x, 1.0, z), (x, 1.5, z), 0.01, n=6)
    m.part("duct", "Duct", "The supply air duct, on the lower tier because it is the largest.", move=(0, -0.4, 0), role="air").solid(
        "galvanized", cut(solid_box(-3.0, 3.0, 0.06, 0.46, -0.65, 0.05), solid_box(-3.1, 3.1, 0.065, 0.455, -0.645, 0.045)))
    pipes = m.part("pipes", "Pipes", "Chilled water and heating pipes with their insulation, and a sprinkler main.", concept="aeco-00813", move=(0, 0.3, -0.4), role="water")
    for z, r, mat in ((-0.55, 0.07, "insulation"), (-0.35, 0.07, "insulation"), (-0.15, 0.05, "insulation"), (0.02, 0.05, "insulation"), (0.2, 0.04, "paint")):
        pipes.cyl(mat, (-3.0, 0.56 + r, z), (3.0, 0.56 + r, z), r, n=14)
    tray = m.part("cable-tray", "Cable tray", "An open tray for power and data cables.", concept="aeco-00828", move=(0, 0.3, 0.4), role="power and data")
    tray.solid("galvanized", cut(solid_box(-3.0, 3.0, 0.56, 0.64, 0.33, 0.67), solid_box(-3.1, 3.1, 0.565, 0.7, 0.335, 0.665)))
    for i in range(5):
        tray.cyl("dark", (-3.0, 0.58, 0.38 + 0.06 * i), (3.0, 0.58, 0.38 + 0.06 * i), 0.012, n=6)
    cond = m.part("conduits", "Conduits", "Conduits for the fire alarm and emergency circuits, kept apart from the other cables.", concept="aeco-01065", move=(0, -0.3, 0.4), role="power and data")
    for z in (0.3, 0.4, 0.5):
        cond.cyl("steel", (-3.0, 0.08, z), (3.0, 0.08, z), 0.014, n=8)
    m.part("couplings", "End connections", "Flanges and couplings at the ends, where one rack is joined to the next on site.", move=(0.5, 0, 0), role="connection").solid(
        "steel", cut(solid_box(3.0, 3.03, 0.03, 0.49, -0.68, 0.08), solid_box(2.9, 3.1, 0.065, 0.455, -0.645, 0.045)))


def m_bathroom_pod(m):
    m.cut = (0, -1, 0, 1.2)
    m.part("floor-tray", "Floor tray", "A one-piece waterproof floor with the falls and the drain formed in it.", move=(0, -0.4, 0), role="enclosure").solid(
        "ceramic", cut(solid_box(-1.1, 1.1, 0, 0.12, -0.8, 0.8), solid_box(-1.04, 1.04, 0.08, 0.2, -0.74, 0.74)))
    m.part("walls", "Wall panels", "Light steel frames with boards and tiles, joined and sealed in the factory.", move=(0, 0, 0), role="enclosure").solid(
        "panel", cut(solid_box(-1.1, 1.1, 0.12, 2.4, -0.8, 0.8), solid_box(-1.04, 1.04, 0.1, 2.5, -0.74, 0.74), solid_box(-0.9, -0.1, 0.12, 2.1, 0.7, 0.9)))
    m.part("ceiling", "Ceiling", "A ceiling panel with the light and the extract fan in it.", move=(0, 0.6, 0), role="enclosure").box("gypsum", -1.1, 1.1, 2.4, 2.46, -0.8, 0.8)
    m.part("door", "Door", "The door, hung and locked shut for transport.", concept="aeco-00603", move=(0, 0, 0.5), role="opening").box("wood", -0.9, -0.1, 0.12, 2.1, 0.76, 0.8)
    wc = m.part("water-closet", "Water closet", "Fixed and connected in the factory.", concept="aeco-00810", move=(0, 0, 0), role="fixture")
    wc.solid("ceramic", solid_loft([ellipse((0.7, y, -0.35), a, b, n=20) for y, a, b in ((0.08, 0.12, 0.2), (0.3, 0.17, 0.26), (0.48, 0.19, 0.28))]))
    wc.box("ceramic", 0.5, 0.9, 0.48, 0.9, -0.74, -0.58)
    basin = m.part("wash-basin", "Wash basin", "A basin with its faucet and a mirror over it.", concept="aeco-00811", move=(0, 0, 0), role="fixture")
    basin.box("ceramic", -0.4, 0.2, 0.8, 0.9, -0.74, -0.35)
    basin.box("glass", -0.4, 0.2, 1.1, 1.8, -0.74, -0.73)
    sh = m.part("shower", "Shower", "A glass screen, a shower head and a mixer valve.", concept="aeco-00814", move=(0, 0, 0), role="fixture")
    sh.box("glass", 0.2, 0.21, 0.08, 2.0, 0.0, 0.74)
    sh.tube("chrome", [(1.03, 1.1, 0.4), (1.03, 2.0, 0.4), (0.85, 2.05, 0.4)], 0.012, n=8)
    sh.cyl("chrome", (0.85, 2.02, 0.4), (0.85, 2.05, 0.4), 0.07, n=14)
    m.part("services", "Service connections", "Water, waste, power and extract air are brought to one place on the outside. On site the pod is slid into position and these few connections are made.",
           concept="aeco-00813", move=(0.4, 0, 0), role="services").box("dark", 1.1, 1.2, 0.2, 2.2, -0.6, -0.2)
    lift = m.part("lifting-points", "Lifting points", "Eyes on the top for the crane.", move=(0, 0.9, 0), role="handling")
    for x in (-0.95, 0.95):
        for z in (-0.65, 0.65):
            lift.cyl("yellow", (x, 2.46, z), (x, 2.56, z), 0.03, n=8)


def conveyor(m, rise, steps_note, tread_label):
    """What an escalator and a moving walk share: truss, balustrades, handrails, landings and drive."""
    run = 6.0
    ang = math.atan2(rise, run)
    def at(x, dy=0.0):
        t = min(max((x + run / 2) / run, 0), 1)
        return rise * t + dy
    truss = m.part("truss", "Truss", "A steel frame that spans from one landing to the other and carries everything else. It rests only on its two ends.", move=(0, -0.6, 0), role="structure")
    truss.extrude("steel", [(-4.2, -0.9), (-3.0, -0.9), (3.0, rise - 0.9), (4.2, rise - 0.9), (4.2, rise - 0.05), (3.0, rise - 0.05), (-3.0, -0.05), (-4.2, -0.05)], "z", -0.65, -0.6)
    truss.extrude("steel", [(-4.2, -0.9), (-3.0, -0.9), (3.0, rise - 0.9), (4.2, rise - 0.9), (4.2, rise - 0.05), (3.0, rise - 0.05), (-3.0, -0.05), (-4.2, -0.05)], "z", 0.6, 0.65)
    truss.extrude("steel", [(-4.2, -0.9), (-3.0, -0.9), (3.0, rise - 0.9), (4.2, rise - 0.9), (4.2, rise - 0.85), (3.0, rise - 0.85), (-3.0, -0.85), (-4.2, -0.85)], "z", -0.6, 0.6)
    treads = m.part("steps" if rise > 1 else "pallets", tread_label, steps_note, move=(0, 0.3, 0), role="carrying")
    n = 15
    for i in range(n):
        x = -run / 2 + run * (i + 0.5) / n
        if rise > 1:
            treads.box("aluminium", x - 0.2, x + 0.2, at(x) - 0.2, at(x) + 0.0, -0.5, 0.5)
        else:
            treads.bar("aluminium", (x - 0.19 * math.cos(ang), at(x - 0.19) - 0.03, 0), (x + 0.19 * math.cos(ang), at(x + 0.19) - 0.03, 0), 1.0, 0.05, up=(0, 0, 1))
    land = m.part("landing-plates", "Landing and comb plates", "Flat plates at each end. Their teeth mesh with the grooves of the moving surface, so that nothing is drawn into the gap.", move=(0, 0.5, 0), role="transition")
    land.box("galvanized", -4.2, -3.0, -0.05, 0, -0.5, 0.5)
    land.box("galvanized", 3.0, 4.2, rise - 0.05, rise, -0.5, 0.5)
    bal = m.part("balustrades", "Balustrades", "Glass sides that stand on the truss.", move=(0, 0.4, 0.5), role="guarding")
    rail = m.part("handrails", "Handrails", "Moving rubber belts on top of the balustrades. They run at the same speed as the steps.", move=(0, 0.9, 0.5), role="support for passengers")
    for z in (-0.55, 0.55):
        bal.extrude("glass", [(-3.9, 0), (-3.0, 0), (3.0, rise), (3.9, rise), (3.9, rise + 0.9), (3.0, rise + 0.9), (-3.0, 0.9), (-3.9, 0.9)], "z", z - 0.006, z + 0.006)
        rail.tube("dark", [(-3.9, 0.3, z), (-4.1, 0.6, z), (-3.9, 0.92, z), (-3.0, 0.92, z), (3.0, rise + 0.92, z), (3.9, rise + 0.92, z), (4.1, rise + 0.6, z), (3.9, rise + 0.3, z)], 0.035, n=10)
    sk = m.part("skirt-panels", "Skirt panels", "Smooth steel panels beside the moving surface, with a brush that keeps feet away from the gap.", move=(0, 0, 0.9), role="guarding")
    for z in (-0.52, 0.5):
        sk.extrude("galvanized", [(-3.0, 0), (3.0, rise), (3.0, rise + 0.2), (-3.0, 0.2)], "z", z, z + 0.02)
    drive = m.part("drive", "Drive machine", "A motor and gearbox in the upper end of the truss. It pulls the chain that the steps are fixed to, and drives the handrails.", concept="aeco-01067", move=(0.6, -0.3, 0), role="drive")
    drive.cyl("dark", (3.3, rise - 0.45, -0.3), (3.3, rise - 0.45, 0.2), 0.25, n=20)
    drive.cyl("steel", (3.9, rise - 0.45, -0.55), (3.9, rise - 0.45, 0.55), 0.3, n=20)
    m.part("return", "Return run", "The steps come back underneath, upside down, in an endless loop.", move=(0, -0.3, 0), role="carrying").bar("aluminium", (-3.0, -0.6, 0), (3.0, rise - 0.6, 0), 1.0, 0.1, up=(0, 0, 1))
    fl = m.part("floors", "Floors", "The two landings.", concept="aeco-01012", move=(0, 0, 0), role="context")
    fl.box("concrete", -5.4, -4.2, -0.3, 0, -1.0, 1.0)
    fl.box("concrete", 4.2, 5.4, rise - 0.3, rise, -1.0, 1.0)


def m_escalator(m):
    conveyor(m, 3.46, "Steps on a chain. On the slope they form a stair; at the two ends they flatten out level with the floor, so that one can walk on and off.", "Steps")


def m_moving_walk(m):
    conveyor(m, 0.0, "Flat plates on a chain, or one belt. They carry people along without their walking, at about the pace of a slow walk.", "Pallets")


MODELS = [
    # code, builder, created, caption, description, what the drawing shows
    ("aeco-01008", m_beam, "2026-12-16", "A generic steel wide-flange beam, 3 m long.",
     "A steel I-beam with two flanges and a web, like a W16x36. Cut it in half to see the section.", "a steel I-beam"),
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
     "A 100 mm pipe run with a flange at its end. It turns up through an elbow and splits at a tee. The fittings are thicker than the pipe.", "a pipe run with an elbow and a tee"),
    ("aeco-00817", m_ahu, "2026-12-17", "An air handling unit in three sections.",
     "Filter, coil and fan sections on a base rail, each with an access door, an intake on the left and a supply outlet on top. Cut it in half to see the filters, the coil and the fan inside.", "an air handling unit with three sections"),
    ("aeco-00818", m_rooftop_unit, "2026-12-17", "A packaged rooftop unit on its curb.",
     "A cabinet on a roof curb with two condenser fans on top, a condenser coil behind louvres and a supply duct at the end.", "a rooftop unit on a curb"),
    ("aeco-00822", m_cooling_tower, "2026-12-17", "A cooling tower with its fan stack.",
     "A basin, a casing with air-intake louvres and a fan stack on top that draws air up through the fill. Cut it in half to see the fill and the water pipe inside.", "a cooling tower with a fan stack"),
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
     "Eight 19 mm studs with heads, in two rows, that tie a concrete slab to the beam below it. Half of the slab is drawn, around one row.", "headed studs on a steel flange"),
    ("aeco-00855", m_formwork, "2026-12-17", "Wall formwork, with the wall poured inside it.",
     "Two faces of plywood on vertical studs and steel walers, held apart by ties, with the fresh concrete wall between them.", "wall formwork with the wall inside"),
    ("aeco-00595", m_exterior_wall, "2026-12-17", "A wood-framed exterior wall with a window, in ten parts.",
     "From outside to inside: lap siding, an air and water barrier, sheathing, a frame of plates and studs with insulation between them, a vapor retarder and gypsum board. Pull it apart to see each layer.",
     "a wood-framed exterior wall, its layers pulled apart"),
    ("aeco-00457", m_superstructure, "2026-12-17", "A steel-framed superstructure of two storeys, on its substructure.",
     "Six columns on a 6 m grid, girders and beams at two levels, a floor slab and a roof slab, and two concrete shear walls. The footings and the slab on grade below are the substructure.",
     "a two-storey steel frame on its footings"),
    ("aeco-00810", m_water_closet, "2026-12-17", "A water closet with its tank, in seven parts.",
     "The bowl and pedestal, the seat, the tank with its lid and flush button, and inside the bowl the trapway and the water seal. Cut it in half to see how the water blocks the drain.",
     "a water closet with its tank"),
    ("aeco-01003", m_mat_foundation, "2026-12-17", "A mat foundation under six columns and a wall.",
     "One thick slab of concrete, 8 by 6 m, that carries every column and wall of the building.", "a mat foundation with columns on it"),
    ("aeco-01004", m_grade_beam, "2026-12-17", "A grade beam between two pile caps, carrying a wall.",
     "A concrete beam at ground level that spans from one pile cap to the next, with a masonry wall on it.", "a grade beam between two pile caps"),
    ("aeco-01006", m_drilled_shaft, "2026-12-17", "A drilled shaft, 1.2 m across, with its reinforcing cage.",
     "A concrete shaft cast in a bored hole, socketed into rock, with a column on top. Pull it apart to see the cage of bars.", "a drilled shaft with a column on top"),
    ("aeco-01063", m_helical_pile, "2026-12-17", "A helical pile with three helix plates.",
     "A steel tube, 3 m long, with three screw-shaped plates that grow in size towards the top, and a plate on its head.", "a helical pile"),
    ("aeco-00586", m_basement_wall, "2026-12-17", "A basement wall, cut to show what is on each side.",
     "A concrete wall on a footing, with waterproofing, a drain and backfill outside and the basement slab and ground floor inside.", "a basement wall with soil on one side"),
    ("aeco-01011", m_structural_connection, "2026-12-17", "A bolted beam-to-column connection.",
     "A shear plate welded to the column flange, with the beam web bolted to it by three bolts.", "a beam bolted to a column"),
    ("aeco-01015", m_rafter, "2026-12-17", "Four pairs of rafters with a ridge board.",
     "Timber rafters at 600 mm centres from the wall plates to the ridge board, with a ceiling joist tying each pair.", "pairs of timber rafters"),
    ("aeco-01016", m_purlin, "2026-12-17", "Purlins across two roof frames.",
     "Five light steel C purlins on two sloping steel rafters, with profiled sheeting on half of the roof.", "purlins on two roof frames"),
    ("aeco-01055", m_movement_joint, "2026-12-17", "A movement joint between two floor slabs.",
     "A 40 mm gap between two slabs with a filler, a sealant and a cover plate over half its length. Cut it in half to see the section.", "a joint between two floor slabs"),
    ("aeco-01022", m_mullion, "2026-12-17", "A curtain wall mullion with glass on both sides, 1.2 m of it.",
     "A hollow aluminium mullion with gaskets, two edges of glass, a pressure plate and a cover cap. Cut it in half to see the section.", "a curtain wall mullion holding two panes"),
    ("aeco-01023", m_curtain_wall_panel, "2026-12-17", "Two curtain wall panels: vision glass above, a spandrel below.",
     "A clear insulating glass unit, and under it a spandrel of opaque glass, insulation and a metal back pan.", "a vision panel above a spandrel panel"),
    ("aeco-00599", m_roof_covering, "2026-12-17", "The layers of a flat roof covering, stepped back.",
     "On the roof deck: a vapor retarder, insulation, a cover board and the membrane, with a parapet and its metal coping at the edge.", "the layers of a flat roof at a parapet"),
    ("aeco-00603", m_interior_door, "2026-12-17", "An interior door in a partition.",
     "A wood leaf in a frame, with three hinges, a lever lockset and a closer, in a piece of partition.", "an interior door in a wall"),
    ("aeco-00604", m_ceiling, "2026-12-17", "A suspended ceiling under a floor slab.",
     "A grid of T bars hung on wires from the slab above, with lay-in tiles. Three tiles are left out to show the grid.", "a suspended ceiling grid with tiles"),
    ("aeco-00607", m_interior_glazing, "2026-12-17", "A glass partition with a glass door.",
     "Frameless glass panels between a floor track and a head track, with a glass door, a transom over it and pull handles.", "a glass partition with a door"),
    ("aeco-01027", m_sidewalk, "2026-12-17", "A concrete sidewalk beside a road.",
     "Three concrete slabs with joints between them, on a gravel base, with the curb and the edge of the road.", "a concrete sidewalk at a curb"),
    ("aeco-01031", m_bridge_bearing, "2026-12-17", "An elastomeric bridge bearing under a girder.",
     "Layers of rubber with steel shims between them, between a masonry plate on the pier and a sole plate under the girder.", "a bridge bearing under a girder"),
    ("aeco-01062", m_bridge_deck, "2026-12-17", "A bridge deck on three girders.",
     "A concrete deck slab with a haunch over each steel girder, an asphalt wearing surface and a barrier at each edge.", "a bridge deck on three girders"),
    ("aeco-00662", m_tunnel_lining, "2026-12-17", "Three rings of a segmental tunnel lining.",
     "Precast concrete segments that make rings 6 m across, each locked by a key segment, with a roadway slab inside.", "three rings of a tunnel lining"),
    ("aeco-00661", m_road_pavement, "2026-12-17", "The layers of a road pavement, stepped back.",
     "From the bottom: subgrade, subbase, base course, binder course and surface course, with a lane marking on top.", "the layers of a road"),
    ("aeco-00784", m_rebar, "2026-12-17", "Reinforcing bars tied into a cage.",
     "Four deformed bars of 25 mm with ribs, and four stirrups of 10 mm bent around them, as in a beam before the concrete is placed.", "a cage of reinforcing bars"),
    ("aeco-00789", m_gypsum_board, "2026-12-17", "A sheet of gypsum board, 1.2 by 2.4 m.",
     "A gypsum core between a face paper and a back paper, with tapered long edges. Pull it apart to see the layers.", "a sheet of gypsum board"),
    ("aeco-00790", m_sheathing_panel, "2026-12-17", "A plywood sheathing panel, its plies stepped back.",
     "Five plies of veneer, 18 mm in all, with the grain of each at a right angle to the next.", "a plywood panel with its plies showing"),
    ("aeco-00791", m_insulation_board, "2026-12-17", "Two rigid insulation boards with lapped edges.",
     "Foam boards of 100 mm with a facer on each side and stepped edges that lap over each other. Cut it in half to see the edge.", "two rigid insulation boards"),
    ("aeco-00793", m_insulated_metal_panel, "2026-12-17", "Two insulated metal panels at their joint.",
     "Each panel is a foam core between two steel sheets. The tongue of one fits the groove of the next. Cut it in half to see the joint.", "two insulated metal panels"),
    ("aeco-00799", m_door_leaf, "2026-12-17", "A flush door leaf, taken apart.",
     "Stiles, rails and a lock block around a solid core, with a face skin on each side.", "a door leaf with its faces lifted off"),
    ("aeco-00800", m_door_frame, "2026-12-17", "A steel door frame.",
     "Two jambs and a head with a stop for the leaf, three hinges, a strike plate and anchors into the wall. Cut it in half to see the section of the jambs.", "a steel door frame"),
    ("aeco-00801", m_window_unit, "2026-12-17", "A double-hung window unit.",
     "A frame with a sloping sill and a nailing fin, and two glazed sashes that slide past each other, with a lock where they meet.", "a double-hung window"),
    ("aeco-00802", m_insulating_glass_unit, "2026-12-17", "An insulating glass unit, 1.2 by 1.0 m.",
     "Two panes held 16 mm apart by a spacer and sealed at the edge. Pull it apart, or cut it in half, to see the edge.", "an insulating glass unit"),
    ("aeco-00805", m_ceiling_tile, "2026-12-17", "A ceiling tile in its grid.",
     "A 600 mm mineral fiber tile with a rebated edge, resting on main runners and cross tees.", "a ceiling tile lying in a grid"),
    ("aeco-01071", m_post_installed_anchor, "2026-12-17", "A wedge anchor in concrete, cut in half.",
     "A stud with a cone at its end and an expansion sleeve, set in a drilled hole, holding a steel plate with a washer and nut. The concrete is cut away to show it.", "a wedge anchor in a cut-away block of concrete"),
    ("aeco-00840", m_prefab_wall_panel, "2026-12-17", "A prefabricated wall panel with its window.",
     "A wood frame with insulation, sheathing and a window fitted in the factory, and two lifting loops on top.", "a factory-built wall panel"),
    ("aeco-00812", m_water_heater, "2026-12-17", "An electric storage water heater.",
     "A glass-lined tank in an insulated jacket with two heating elements, cold inlet, hot outlet and a relief valve. Cut it in half to see inside.", "a storage water heater"),
    ("aeco-00814", m_valve, "2026-12-17", "A flanged gate valve with a handwheel.",
     "A body with two flanges, a gate that a stem raises and lowers, a bonnet and a handwheel. Cut it in half to see the gate in the bore.", "a gate valve with a handwheel"),
    ("aeco-00970", m_pump, "2026-12-17", "An end-suction centrifugal pump with its motor.",
     "A volute casing with an impeller inside, a suction inlet, a discharge on top, and a motor coupled to the shaft, on one base frame.", "a centrifugal pump and its motor"),
    ("aeco-00815", m_chiller, "2026-12-17", "A water-cooled chiller.",
     "Two shell-and-tube vessels, the evaporator and the condenser, with a compressor above them and a control panel.", "a water-cooled chiller"),
    ("aeco-00816", m_boiler, "2026-12-17", "A gas-fired hot water boiler.",
     "A burner fires into a combustion chamber; the hot gases pass a bank of water tubes and leave by the flue. Cut it in half to see inside.", "a hot water boiler"),
    ("aeco-00819", m_fan_coil_unit, "2026-12-17", "A fan coil unit that stands under a window.",
     "A casing with a filter, a fan, a coil over a drain pan and a grille on top. Cut it in half to see the path of the air.", "a fan coil unit"),
    ("aeco-00820", m_vav_box, "2026-12-17", "A variable air volume box with a reheat coil.",
     "A round inlet with a damper and its actuator, an insulated casing, a reheat coil and the outlet. Cut it in half to see the damper.", "a variable air volume box"),
    ("aeco-00821", m_heat_pump, "2026-12-17", "The outdoor unit of an air-source heat pump.",
     "A cabinet with an outdoor coil, a fan behind a guard, a compressor, a reversing valve and two refrigerant lines, on a pad.", "the outdoor unit of a heat pump"),
    ("aeco-00971", m_air_terminal, "2026-12-17", "A square ceiling diffuser, 600 mm.",
     "A round neck, a back pan, three nested cones and a frame that lies in the ceiling grid. Cut it in half to see the cones.", "a square ceiling diffuser"),
    ("aeco-00823", m_switchboard, "2026-12-17", "A switchboard in three sections, without its doors.",
     "A main section with the main breaker and meters, and two distribution sections of feeder breakers, joined by bus bars along the top.", "a switchboard in three sections"),
    ("aeco-00824", m_panelboard, "2026-12-17", "A panelboard with 24 branch breakers.",
     "An enclosure with bus bars, a main breaker, two columns of branch breakers, neutral and ground bars, a dead front and a door.", "a panelboard, taken apart"),
    ("aeco-00825", m_transformer, "2026-12-17", "A dry-type three-phase transformer.",
     "A steel core with three legs, each with a secondary winding inside a primary winding, in a ventilated enclosure. Cut it in half to see the coils.", "a dry-type transformer"),
    ("aeco-00826", m_generator, "2026-12-17", "A diesel standby generator set.",
     "An engine and an alternator on a base with a fuel tank, with a radiator, an exhaust silencer, a control panel and a starting battery.", "a diesel generator set"),
    ("aeco-00827", m_luminaire, "2026-12-17", "A recessed LED luminaire, 600 mm square.",
     "A housing with LED boards, a diffuser, a frame and a driver on the back. Cut it in half to see the layers.", "a recessed LED luminaire"),
    ("aeco-00828", m_wire_and_cable, "2026-12-17", "A power cable with its layers stripped back.",
     "Three insulated copper conductors and a bare ground wire in one jacket.", "a cable with its layers stripped back"),
    ("aeco-00972", m_ups, "2026-12-17", "An uninterruptible power supply, its door open.",
     "A cabinet with a rectifier, an inverter, a bypass switch and three shelves of batteries.", "an uninterruptible power supply"),
    ("aeco-01065", m_conduit, "2026-12-17", "A run of steel conduit with a bend, into a box.",
     "A thin-walled steel tube with a coupling, two straps and a 90 degree bend, ending in a junction box, with three wires in it.", "a run of conduit with a bend"),
    ("aeco-01066", m_receptacle, "2026-12-17", "A duplex receptacle with its box and cover plate.",
     "A receptacle with two outlets on a mounting strap, terminal screws at its sides, a device box behind and a cover plate in front.", "a duplex receptacle"),
    ("aeco-01067", m_electric_motor, "2026-12-17", "A three-phase induction motor.",
     "A finned frame with the stator in it, a rotor on a shaft, a fan under a cover and a terminal box. Cut it in half to see the rotor inside the stator.", "an electric motor"),
    ("aeco-01068", m_circuit_breaker, "2026-12-17", "A miniature circuit breaker, 18 mm wide.",
     "A case with a handle, contacts, a bimetal strip, a magnetic coil, an arc chute and two terminals. Cut it in half to see the mechanism.", "a miniature circuit breaker"),
    ("aeco-00829", m_sprinkler_head, "2026-12-17", "A pendent sprinkler head on its pipe.",
     "A body with an orifice, closed by a cap that a glass bulb holds in place, with two frame arms and a deflector below.", "a pendent sprinkler head"),
    ("aeco-00830", m_fire_extinguisher, "2026-12-17", "A dry chemical fire extinguisher.",
     "A cylinder of powder with a siphon tube, a valve with two levers, a safety pin, a pressure gauge and a hose. Cut it in half to see inside.", "a fire extinguisher"),
    ("aeco-00831", m_smoke_detector, "2026-12-17", "A photoelectric smoke detector.",
     "A base, a slotted cover, a dark sensing chamber with a light source and a photo sensor, and a circuit board. Cut it in half to see the chamber.", "a smoke detector"),
    ("aeco-00832", m_facp, "2026-12-17", "A fire alarm control panel.",
     "A wall cabinet with a main board, terminals for detector and notification circuits, a power supply, two standby batteries and a door with a display.", "a fire alarm control panel"),
    ("aeco-00833", m_notification_appliance, "2026-12-17", "A wall-mounted horn strobe.",
     "A housing with a strobe behind a clear lens and a horn behind slots, on a back box.", "a horn strobe"),
    ("aeco-00834", m_network_switch, "2026-12-17", "A 24-port network switch for a rack.",
     "A flat chassis with 24 ports and four uplink ports on the front, a main board, a power supply and fans inside, and rack ears.", "a rack-mounted network switch"),
    ("aeco-00835", m_wireless_access_point, "2026-12-17", "A ceiling-mounted wireless access point.",
     "A round unit with a plastic cover, a circuit board with four antennas, a metal back plate with one data port, on a mounting bracket.", "a wireless access point"),
    ("aeco-00836", m_ip_camera, "2026-12-17", "A dome IP camera.",
     "A base with a clear dome, and inside it a lens on a gimbal, an image sensor and two infrared lights. Cut it in half to see inside.", "a dome camera"),
    ("aeco-00837", m_card_reader, "2026-12-17", "A card reader beside a door.",
     "A cover with a status light, an antenna coil and a circuit board, on a mounting plate over a back box.", "a card reader"),
    ("aeco-00838", m_electrified_lock, "2026-12-17", "An electric strike in a door frame.",
     "A strike body in the jamb with a keeper that a solenoid releases, a faceplate, and the latch bolt of the door in it.", "an electric strike with a latch bolt"),
    ("aeco-00844", m_mobile_crane, "2026-12-17", "An all-terrain mobile crane set up for a lift.",
     "A carrier on four axles with its outriggers out, and a superstructure with a cab, a counterweight and a telescopic boom with a hook block.", "a mobile crane on its outriggers"),
    ("aeco-00845", m_construction_hoist, "2026-12-17", "A construction hoist on its mast.",
     "A car with its drive unit climbs a lattice mast that is tied to the building, from a base enclosure on the ground.", "a construction hoist on its mast"),
    ("aeco-00846", m_telehandler, "2026-12-17", "A telehandler with its boom raised.",
     "A chassis on four wheels with a side cab, a telescopic boom with a lift cylinder, a carriage with forks, and two stabilizers.", "a telehandler with its boom raised"),
    ("aeco-00847", m_excavator, "2026-12-17", "A crawler excavator.",
     "Tracks and an undercarriage carry a house with a cab and a counterweight; a boom, a stick and a bucket are moved by hydraulic cylinders.", "a crawler excavator"),
    ("aeco-00848", m_loader, "2026-12-17", "A wheel loader.",
     "A front and a rear frame joined by an articulation joint, on four wheels, with a cab, two lift arms and a bucket.", "a wheel loader"),
    ("aeco-00849", m_bulldozer, "2026-12-17", "A crawler bulldozer.",
     "A body on two tracks with a cab, a curved blade on push arms with lift cylinders, and a ripper at the back.", "a crawler bulldozer"),
    ("aeco-00850", m_compactor, "2026-12-17", "A single-drum vibratory roller on a layer of fill.",
     "A steel drum in a frame at the front, an articulation joint, and a rear frame with the engine, two wheels and the operator station.", "a single-drum roller"),
    ("aeco-00852", m_aerial_work_platform, "2026-12-17", "A scissor lift, raised.",
     "A chassis on four wheels, a stack of scissor arms with a lift cylinder, and a platform with guardrails and controls.", "a scissor lift, raised"),
    ("aeco-00853", m_mast_climbing_work_platform, "2026-12-17", "A mast climbing work platform on a wall.",
     "A long deck with guardrails and a drive unit climbs a lattice mast that is tied to the wall.", "a mast climbing work platform"),
    ("aeco-00856", m_shoring_system, "2026-12-17", "Shoring under a fresh slab.",
     "Adjustable steel posts on base plates carry stringers in fork heads; joists and a form panel on top carry the fresh concrete.", "posts and beams under a fresh slab"),
    ("aeco-00857", m_trench_box, "2026-12-17", "A trench box in a trench.",
     "Two steel side panels held apart by four spreaders, with lifting lugs and cutting edges, around a pipe being laid.", "a trench box in a trench"),
    ("aeco-00858", m_mobile_office_unit, "2026-12-17", "A mobile site office.",
     "A steel chassis on supports with a floor, panel walls, a roof, a door with steps, two windows and desks inside. Cut it to look in from above.", "a mobile site office"),
    ("aeco-00859", m_ppe, "2026-12-17", "Five common pieces of personal protective equipment.",
     "A hard hat, safety glasses, a high-visibility vest, gloves and safety boots, laid out side by side.", "a hard hat, glasses, a vest, gloves and boots"),
    ("aeco-00860", m_fall_arrest, "2026-12-17", "A personal fall arrest system.",
     "An anchor on a beam, a lanyard with an energy absorber and connectors, and a full body harness with a D-ring at the back.", "an anchor, a lanyard and a harness"),
    ("aeco-00861", m_edge_protection, "2026-12-17", "Temporary edge protection at a slab edge.",
     "Posts in clamps on the edge of a slab carry a top rail, a mid rail and a toe board.", "guardrails at a slab edge"),
    ("aeco-00862", m_gas_monitor, "2026-12-17", "A portable four-gas monitor.",
     "A case with four sensors, a circuit board and battery, a front cover with a display, alarm lights and a clip.", "a portable gas monitor"),
    ("aeco-00863", m_total_station, "2026-12-17", "A total station on a tripod, with its prism.",
     "A tripod and a levelling base carry a body that turns, with a telescope that tilts, a display and a handle; a prism on a pole is the target.", "a total station on a tripod"),
    ("aeco-00864", m_laser_scanner, "2026-12-17", "A laser scanner on a tripod, in front of a wall.",
     "A body on a rotating base with a spinning mirror in its gap and a touch screen, and some of the points it measures on a wall.", "a laser scanner on a tripod"),
    ("aeco-00865", m_gnss_receiver, "2026-12-17", "A GNSS rover: a receiver on a pole.",
     "A receiver with its antenna on top of a 2 m pole, and a controller on a bracket.", "a receiver on a pole"),
    ("aeco-00866", m_drone, "2026-12-17", "A quadcopter drone with a camera.",
     "A body with four arms, each with a motor and a propeller, landing gear, a battery, and a camera on a gimbal.", "a quadcopter drone"),
    ("aeco-00605", m_floor_finish, "2026-12-17", "A tiled floor finish, in layers.",
     "A slab, an underlayment, adhesive, ceramic tiles with grout, and a base along the wall, each layer cut back to show the one under it.", "a floor finish in layers"),
    ("aeco-00606", m_wall_finish, "2026-12-17", "Two wall finishes on one wall: paint above, tile below.",
     "Gypsum board on framing with primer and paint on the upper half, and adhesive, tiles and a trim on the lower half.", "paint and tile on a wall"),
    ("aeco-00611", m_platform_lift, "2026-12-17", "A platform lift between two levels.",
     "An open deck with side guards and a safety edge rises along a drive tower, between a gate at the lower floor and a gate at the upper one.", "a platform lift between two levels"),
    ("aeco-00647", m_casework, "2026-12-17", "A base cabinet with a countertop, and a wall cabinet.",
     "A carcass on a toe kick with a divider and shelf, two doors and three drawers, a countertop with a backsplash, and a wall cabinet above.", "a base cabinet and a wall cabinet"),
    ("aeco-00650", m_fixed_seating, "2026-12-17", "A row of four fixed seats.",
     "Standards bolted to a stepped floor carry tip-up seats, backs and armrests; one seat is shown tipped up.", "a row of four fixed seats"),
    ("aeco-00651", m_loading_dock_equipment, "2026-12-17", "The equipment of one loading dock position.",
     "A dock leveler with its lip and lift cylinder in a pit, two bumpers, a dock seal round the door and a vehicle restraint.", "one loading dock position"),
    ("aeco-00657", m_site_lighting, "2026-12-17", "A pole light with its foundation.",
     "A concrete foundation with anchor bolts and a buried conduit, a tapered pole, an arm and a luminaire. Cut it in half to see the foundation in the ground.", "a pole light and its foundation"),
    ("aeco-00783", m_ready_mix_concrete, "2026-12-17", "One cubic metre of concrete, and what it is made of.",
     "Coarse aggregate, fine aggregate, water, cement and air, stacked by their share of the volume, with admixtures, beside a cube of the fresh mix.", "what a cubic metre of concrete is made of"),
    ("aeco-00785", m_aggregate, "2026-12-17", "Sand, gravel and crushed stone.",
     "Three piles: sand, rounded gravel and angular crushed stone, with a few stones larger than life and a stack of test sieves.", "sand, gravel and crushed stone"),
    ("aeco-00792", m_cement_board, "2026-12-17", "Cement board on studs, as a base for tile.",
     "A cement core with a glass mesh in each face, screwed to studs, with joint tape and some tiles on it.", "cement board on studs"),
    ("aeco-00794", m_roofing_membrane, "2026-12-17", "Two sheets of a single-ply roofing membrane and their seam.",
     "A deck and insulation, a membrane sheet fixed with fasteners and plates along its edge, and the next sheet lapped over them and welded.", "two membrane sheets and their seam"),
    ("aeco-00795", m_waterproofing_membrane, "2026-12-17", "A sheet waterproofing membrane on a foundation wall.",
     "A foundation wall on its footing with primer, a fillet, two lapped membrane sheets, a drainage and protection board and a footing drain.", "a membrane on a foundation wall"),
    ("aeco-00796", m_vapor_retarder, "2026-12-17", "A vapor retarder under a slab on grade.",
     "Subgrade and a granular base, two lapped and taped sheets with a boot round a pipe, and the slab on top.", "a vapor retarder under a slab"),
    ("aeco-00797", m_air_barrier_membrane, "2026-12-17", "A sheet air barrier on a framed wall with a window opening.",
     "Sheathing on framing, a lower and an upper sheet lapped like shingles, seam tape, flashing tape at the opening and cap fasteners.", "an air barrier on a framed wall"),
    ("aeco-00798", m_sealant, "2026-12-17", "A sealant joint between two panels.",
     "Two panels with a 20 mm joint, primer on its faces, a backer rod and an hourglass-shaped sealant bead. Cut it to see the section.", "a sealant joint in section"),
    ("aeco-00803", m_lockset, "2026-12-17", "A lever lockset in a door.",
     "A lock body in the door with a latch bolt and faceplate, an outside lever with a key cylinder, an inside lever, and a strike plate.", "a lever lockset"),
    ("aeco-00804", m_exit_device, "2026-12-17", "A touch-pad exit device on a door.",
     "A housing across the door with a push pad, a linkage, a latch bolt and an end cap, and a strike on the frame.", "an exit device on a door"),
    ("aeco-00806", m_ceramic_tile, "2026-12-17", "A ceramic tile, 300 mm square, on its bed.",
     "A fired body with a glaze on its face and a pattern on its back, on an adhesive bed beside a second tile and a grout joint. Cut it to see the layers.", "a ceramic tile on its bed"),
    ("aeco-00807", m_carpet_tile, "2026-12-17", "A carpet tile, in layers.",
     "A backing with a glass fleece, a precoat, a primary backing and a loop pile, each layer cut back to show the one under it.", "a carpet tile in layers"),
    ("aeco-00808", m_resilient_floor_tile, "2026-12-17", "A vinyl floor plank, in layers.",
     "A backing, a core, a print layer and a wear layer, each cut back to show the one under it, on adhesive on a subfloor. The thicknesses are drawn larger than life.", "a vinyl plank in layers"),
    ("aeco-00809", m_paint, "2026-12-17", "Paint in the can and on the wall.",
     "A can of liquid paint and a roller, and a wall with primer, a first coat and a finish coat, each cut back to show the one under it.", "paint in the can and on the wall"),
    ("aeco-00811", m_wash_basin, "2026-12-17", "A wall-hung wash basin.",
     "A china bowl with an overflow, a faucet, a drain and a trap with its water seal, two supply pipes with stops, and a wall hanger. Cut it in half to see the trap.", "a wall-hung wash basin"),
    ("aeco-00839", m_modular_unit, "2026-12-17", "A modular unit: one room, built in a factory.",
     "A steel frame with corner fittings, a floor and a ceiling cassette, wall panels with a window, a partition, the fit-out and the service connections. Cut it to look in from above.", "a modular room unit"),
    ("aeco-00841", m_mep_rack, "2026-12-17", "A prefabricated MEP rack for a corridor.",
     "A steel frame on hanger rods carries a duct and conduits on its lower tier and pipes and a cable tray on its upper tier.", "a prefabricated rack of ducts and pipes"),
    ("aeco-00842", m_bathroom_pod, "2026-12-17", "A bathroom pod.",
     "A floor tray, wall panels, a ceiling and a door enclose a water closet, a wash basin and a shower; the service connections are on the outside. Cut it to look in from above.", "a bathroom pod"),
    ("aeco-01024", m_escalator, "2026-12-17", "An escalator between two floors.",
     "A truss between two landings carries steps on a chain, landing plates, glass balustrades with moving handrails, skirt panels and a drive machine at the top.", "an escalator between two floors"),
    ("aeco-01025", m_moving_walk, "2026-12-17", "A level moving walk.",
     "A truss carries pallets on a chain, landing plates, glass balustrades with moving handrails, skirt panels and a drive machine at one end.", "a level moving walk"),
]


# The schematics of systems are in their own file, scripts/model_schematics.py. It gets this module as its kit.
import model_schematics  # noqa: E402

MODELS += model_schematics.models(sys.modules[__name__])


# ---- Output ----
# ---- Output for a model made of parts ----
COS_CREASE = 0.819152  # cos 35 degrees: faces that meet at less than this angle shade as one smooth surface


def part_triangles(part):
    """The part as triangles with a normal at every corner, by material: {material: [((p, n), (p, n), (p, n)), ...]}."""
    out = {}
    for mat, pts in part.faces:
        n = tuple(round(c, 6) + 0.0 for c in newell(pts))
        if n != (0.0, 0.0, 0.0):
            out.setdefault(mat, []).extend(tuple((pts[i], n) for i in t) for t in triangulate(pts))
    for mat, V, T in part.meshes:
        area = [cross(sub(V[b], V[a]), sub(V[c], V[a])) for a, b, c in T]   # twice the area: big faces weigh more
        unit = [norm(f) for f in area]
        around = {}
        for k, t in enumerate(T):
            for i in t:
                around.setdefault(V[i], []).append(k)
        for k, t in enumerate(T):
            corners = []
            for i in t:
                s = (0.0, 0.0, 0.0)
                for f in around[V[i]]:
                    if dot(unit[k], unit[f]) > COS_CREASE:
                        s = add(s, area[f])
                corners.append((V[i], tuple(round(c, 6) + 0.0 for c in norm(s))))
            out.setdefault(mat, []).append(tuple(corners))
    return out


def glb_parts(model, copyright):
    """One node for each part, named by the part id. A node's mesh has one primitive for each material."""
    buf = bytearray()
    views, accessors, materials, meshes, nodes, mat_index = [], [], [], [], [], {}

    def view(data, target):
        while len(buf) % 4:
            buf.append(0)
        views.append({"buffer": 0, "byteOffset": len(buf), "byteLength": len(data), "target": target})
        buf.extend(data)
        return len(views) - 1

    def accessor(doc):
        accessors.append(doc)
        return len(accessors) - 1

    for part in model.parts:
        primitives = []
        for mat, tris in part_triangles(part).items():
            if mat not in mat_index:
                label, rgb, metal, rough, alpha = MATERIALS[mat]
                m = {"name": label, "pbrMetallicRoughness": {"baseColorFactor": [*rgb, alpha], "metallicFactor": metal, "roughnessFactor": rough}}
                if alpha < 1:
                    m["alphaMode"] = "BLEND"
                    m["doubleSided"] = True
                mat_index[mat] = len(materials)
                materials.append(m)
            seen, P, N, I = {}, [], [], []
            for tri in tris:
                for corner in tri:
                    if corner not in seen:
                        seen[corner] = len(P)
                        P.append(corner[0])
                        N.append(corner[1])
                    I.append(seen[corner])
            pos = accessor({"bufferView": view(struct.pack(f"<{3 * len(P)}f", *(c for p in P for c in p)), 34962), "componentType": 5126, "count": len(P), "type": "VEC3",
                            "min": [round(min(p[i] for p in P), 6) for i in range(3)], "max": [round(max(p[i] for p in P), 6) for i in range(3)]})
            nor = accessor({"bufferView": view(struct.pack(f"<{3 * len(N)}f", *(c for n in N for c in n)), 34962), "componentType": 5126, "count": len(N), "type": "VEC3"})
            wide = len(P) > 65535
            idx = accessor({"bufferView": view(struct.pack(f"<{len(I)}{'I' if wide else 'H'}", *I), 34963), "componentType": 5125 if wide else 5123, "count": len(I), "type": "SCALAR"})
            primitives.append({"attributes": {"POSITION": pos, "NORMAL": nor}, "indices": idx, "material": mat_index[mat]})
        nodes.append({"mesh": len(meshes), "name": part.id})
        meshes.append({"name": part.id, "primitives": primitives})
    doc = {"asset": {"version": "2.0", "generator": "aecxonomy make_models.py", "copyright": copyright},
           "scene": 0, "scenes": [{"nodes": list(range(len(nodes)))}], "nodes": nodes, "meshes": meshes,
           "materials": materials, "buffers": [{"byteLength": len(buf)}], "bufferViews": views, "accessors": accessors}
    js = json.dumps(doc, separators=(",", ":")).encode()
    js += b" " * (-len(js) % 4)
    while len(buf) % 4:
        buf.append(0)
    out = struct.pack("<III", 0x46546C67, 2, 12 + 8 + len(js) + 8 + len(buf))
    out += struct.pack("<II", len(js), 0x4E4F534A) + js + struct.pack("<II", len(buf), 0x004E4942) + bytes(buf)
    return out


def read_glb_parts(data):
    """The meshes in a GLB that glb_parts() wrote: {part id: [(material, verts, triangles), ...]}."""
    json_len = struct.unpack("<I", data[12:16])[0]
    doc = json.loads(data[20:20 + json_len])
    body = data[28 + json_len:]
    key = {label: k for k, (label, *_) in MATERIALS.items()}

    def read(i, fmt, width):
        acc = doc["accessors"][i]
        v = doc["bufferViews"][acc["bufferView"]]
        n = acc["count"] * width
        return struct.unpack(f"<{n}{fmt}", body[v["byteOffset"]:v["byteOffset"] + n * struct.calcsize(fmt)])

    out = {}
    for node in doc["nodes"]:
        for prim in doc["meshes"][node["mesh"]]["primitives"]:
            flat = read(prim["attributes"]["POSITION"], "f", 3)
            idx = read(prim["indices"], "I" if doc["accessors"][prim["indices"]]["componentType"] == 5125 else "H", 1)
            out.setdefault(node["name"], []).append((key[doc["materials"][prim["material"]]["name"]],
                                                     [flat[i:i + 3] for i in range(0, len(flat), 3)], [idx[i:i + 3] for i in range(0, len(idx), 3)]))
    return out


def moves(model):
    """Where each part goes when the parts are pulled apart: its own `move`, or else straight out from the middle of the model."""
    boxes = []
    for part in model.parts:
        pts = [p for _, f in part.faces for p in f] + [v for _, V, T in part.meshes for t in T for v in (V[t[0]], V[t[1]], V[t[2]])]
        boxes.append(([min(p[i] for p in pts) for i in range(3)], [max(p[i] for p in pts) for i in range(3)]))
    lo = [min(b[0][i] for b in boxes) for i in range(3)]
    hi = [max(b[1][i] for b in boxes) for i in range(3)]
    out = []
    for part, (a, b) in zip(model.parts, boxes):
        out.append(part.move if part.move is not None else tuple(round(0.8 * ((a[i] + b[i]) / 2 - (lo[i] + hi[i]) / 2), 6) + 0.0 for i in range(3)))
    return out


def parts_json(model, code, engine):
    """The description that goes with the GLB: what each node is. Parameters are words about a part, not concepts."""
    params = {}
    for part in model.parts:
        for k, v in part.params.items():
            if v not in params.setdefault(k, []):
                params[k].append(v)
    doc = {"concept": code, "engine": engine, "params": params}
    if model.cut:
        doc["cut"] = list(model.cut)
    doc["parts"] = [{"id": p.id, "label": p.label, "note": p.note, "concept": p.concept, "params": p.params, "move": list(mv)}
                    for p, mv in zip(model.parts, moves(model))]
    return (json.dumps(doc, indent=1, ensure_ascii=False) + "\n").encode()


def drawing(model, label, w=600, h=400):
    """A line drawing with the hidden lines taken out, seen from the front right and a little above.

    The opaque faces go into a depth buffer; then every edge that shows a change of direction, an outline or a border
    is walked a pixel at a time and drawn where nothing is in front of it. Glass hides nothing.
    """
    ay, ax = math.radians(-38), math.radians(24)
    cy, sy, cx, sx = round(math.cos(ay), 9), round(math.sin(ay), 9), round(math.cos(ax), 9), round(math.sin(ax), 9)

    def proj(p):
        x, y, z = p
        x, z = x * cy + z * sy, -x * sy + z * cy
        return x, y * cx - z * sx, y * sx + z * cx

    tris, edges = [], {}

    def edge(a, b):
        k = (min(a, b), max(a, b))
        edges.setdefault(k, None)

    def front(a, b, c):
        return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]) > 0

    for part, mv in zip(model.parts, moves(model)):
        d = mul(mv, model.poster_pull)
        at = lambda p: proj(add(p, d))
        for mat, pts in part.faces:
            pp = [at(p) for p in pts]
            ts = triangulate(pts)
            if not ts:
                continue
            opaque = MATERIALS[mat][4] == 1
            tris.extend((pp[i], pp[j], pp[k], opaque) for i, j, k in ts)
            if front(*(pp[i] for i in ts[0])):
                for i in range(len(pp)):
                    edge(pp[i], pp[(i + 1) % len(pp)])
        for mat, V, T in part.meshes:
            opaque = MATERIALS[mat][4] == 1
            pv = {}
            for t in T:
                for i in t:
                    if V[i] not in pv:
                        pv[V[i]] = at(V[i])
            unit = [norm(cross(sub(V[b], V[a]), sub(V[c], V[a]))) for a, b, c in T]
            faces_front = [front(pv[V[a]], pv[V[b]], pv[V[c]]) for a, b, c in T]
            beside = {}
            for k, t in enumerate(T):
                tris.append((pv[V[t[0]]], pv[V[t[1]]], pv[V[t[2]]], opaque))
                for i in range(3):
                    a, b = V[t[i]], V[t[(i + 1) % 3]]
                    beside.setdefault((min(a, b), max(a, b)), []).append(k)
            for (a, b), ks in beside.items():
                if not any(faces_front[k] for k in ks):
                    continue
                if len(ks) != 2 or faces_front[ks[0]] != faces_front[ks[1]] or dot(unit[ks[0]], unit[ks[1]]) < COS_CREASE:
                    edge(pv[a], pv[b])

    xs = [p[0] for t in tris for p in t[:3]]
    ys = [p[1] for t in tris for p in t[:3]]
    zs = [p[2] for t in tris for p in t[:3]]
    pad = 20
    s = min((w - 2 * pad) / (max(xs) - min(xs)), (h - 2 * pad) / (max(ys) - min(ys)))
    ox = (w - (max(xs) - min(xs)) * s) / 2 - min(xs) * s
    oy = (h - (max(ys) - min(ys)) * s) / 2 + max(ys) * s
    eps = 1e-4 * math.sqrt((max(xs) - min(xs)) ** 2 + (max(ys) - min(ys)) ** 2 + (max(zs) - min(zs)) ** 2)
    screen = lambda p: (ox + p[0] * s, oy - p[1] * s, p[2])

    # The depth buffer: for each pixel, the plane of the nearest opaque triangle over its centre. Larger z is nearer.
    depth = [-math.inf] * (w * h)
    owner = [None] * (w * h)
    for a, b, c, opaque in tris:
        if not opaque:
            continue
        a, b, c = screen(a), screen(b), screen(c)
        det = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
        if abs(det) < 1e-9:
            continue
        gx = ((b[2] - a[2]) * (c[1] - a[1]) - (c[2] - a[2]) * (b[1] - a[1])) / det
        gy = ((c[2] - a[2]) * (b[0] - a[0]) - (b[2] - a[2]) * (c[0] - a[0])) / det
        plane = (gx, gy, a[0], a[1], a[2], min(a[2], b[2], c[2]), max(a[2], b[2], c[2]))
        for row in range(max(0, math.ceil(min(a[1], b[1], c[1]) - 0.5)), min(h - 1, math.floor(max(a[1], b[1], c[1]) - 0.5)) + 1):
            y = row + 0.5
            hits = []
            for p, q in ((a, b), (b, c), (c, a)):
                if (p[1] <= y) != (q[1] <= y):
                    hits.append(p[0] + (y - p[1]) * (q[0] - p[0]) / (q[1] - p[1]))
            if len(hits) < 2:
                continue
            base = row * w
            for col in range(max(0, math.ceil(min(hits) - 0.5)), min(w - 1, math.floor(max(hits) - 0.5)) + 1):
                z = a[2] + gx * (col + 0.5 - a[0]) + gy * (y - a[1])
                if z > depth[base + col]:
                    depth[base + col] = z
                    owner[base + col] = plane

    def shows(x, y, z):
        if not (0 <= x < w and 0 <= y < h):
            return True
        plane = owner[int(y) * w + int(x)]
        if plane is None:
            return True
        gx, gy, x0, y0, z0, zmin, zmax = plane
        return z >= min(max(z0 + gx * (x - x0) + gy * (y - y0), zmin), zmax) - eps

    runs = []
    for a, b in sorted(edges):
        a, b = screen(a), screen(b)
        n = max(1, math.ceil(math.hypot(b[0] - a[0], b[1] - a[1])))
        start = None
        for i in range(n + 1):
            t = (i + 0.5) / n
            seen = i < n and shows(a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t)
            if seen and start is None:
                start = i
            elif not seen and start is not None:
                p, q = start / n, i / n
                runs.append(f"M{a[0] + (b[0] - a[0]) * p:.1f},{a[1] + (b[1] - a[1]) * p:.1f}L{a[0] + (b[0] - a[0]) * q:.1f},{a[1] + (b[1] - a[1]) * q:.1f}")
                start = None
    return (f'<svg viewBox="0 0 {w} {h}" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Line drawing of {label}">'
            f'<path fill="none" stroke="#121211" stroke-width="1.2" stroke-linecap="round" d="{"".join(runs)}"/></svg>\n')


# ---- Blender ----
BLENDER_VERSION = "5.3.1"
BLENDER_DIR = ROOT / "scripts" / "blender"
LOCK = OUT / "blender.lock.json"


def blender_sources(script):
    h = hashlib.sha256()
    for name in ("kit.py", "run.py", script + ".py"):
        h.update((BLENDER_DIR / name).read_bytes())
    return h.hexdigest()


def geometry_hash(model):
    """A hash of the parts' triangles. It does not change when the GLB is written again from the same shapes."""
    h = hashlib.sha256()
    for part in model.parts:
        soup = {}
        for mat, V, T in part.meshes:
            soup.setdefault(mat, []).extend((V[a], V[b], V[c]) for a, b, c in T)
        h.update(json.dumps([part.id, sorted(soup.items())]).encode())
    return h.hexdigest()


def run_blender(script):
    """Build one model in Blender and return its meshes: {part id: [(material, verts, triangles), ...]}."""
    exe = os.environ.get("BLENDER") or shutil.which("blender") or "/Applications/Blender.app/Contents/MacOS/Blender"
    with tempfile.TemporaryDirectory() as tmp:
        out = pathlib.Path(tmp) / "meshes.json"
        run = subprocess.run([exe, "--background", "--factory-startup", "--python-exit-code", "1", "--python", str(BLENDER_DIR / "run.py"),
                              "--", script, BLENDER_VERSION, str(out)], capture_output=True, text=True)
        if run.returncode != 0 or not out.exists():
            sys.exit(f"Blender did not build {script}:\n{run.stdout[-3000:]}\n{run.stderr[-3000:]}")
        return {pid: [(mat, V, T) for mat, V, T in meshes] for pid, meshes in json.loads(out.read_text()).items()}


def fill_from_meshes(model, meshes, where):
    """Give the named parts their shapes. A part with no shape, or a shape with no part, stops the build."""
    if set(meshes) != {p.id for p in model.parts}:
        raise ValueError(f"{where}: the parts are {sorted(p.id for p in model.parts)} but the shapes are {sorted(meshes)}")
    for part in model.parts:
        for mat, V, T in meshes[part.id]:
            for v in V:
                for c in v:
                    if round(struct.unpack("<f", struct.pack("<f", round(c, 6)))[0], 6) != round(c, 6):
                        raise ValueError(f"{where}: {c} m is too far out to keep to the micrometre in the file")
            part.mesh(mat, V, T)


# ---- The files ----
def ttl_text():
    head = TTL.read_text(encoding="utf-8").split("\n\n", 1)[0] if TTL.exists() else ""
    out = [head, ""]
    for code, build, created, caption, description, _ in sorted(MODELS, key=lambda m: m[0]):
        n = code.split("-")[1]
        by = getattr(build, "blender", None)
        source = (f"Made for the taxonomy in Blender {BLENDER_VERSION} by scripts/blender/{by}.py. No outside model was used." if by
                  else "Made for the taxonomy from primitives by scripts/make_models.py. No outside model was used.")
        out += [f"aeco:{code} schema:subjectOf aeco:model-{n} .", "",
                f"aeco:model-{n} a schema:3DModel ;",
                f"    schema:about aeco:{code} ;",
                f"    schema:contentUrl <{LIVE}models/{code}.glb> ;",
                '    schema:encodingFormat "model/gltf-binary" ;',
                f"    schema:thumbnailUrl <{LIVE}models/{code}.svg> ;"]
        if code in PARTS:
            out.append(f"    schema:associatedMedia <{LIVE}models/{code}.parts.json> ;")
        out += [f'    schema:caption "{caption}"@en ;',
                f'    schema:description "{description}"@en ;',
                '    dct:creator "Aecoware" ;',
                "    dct:license <https://creativecommons.org/licenses/by/4.0/> ;",
                f'    dct:source "{source}" ;',
                f'    dct:created "{created}"^^xsd:date .', ""]
    return "\n".join(out)


PARTS = set()   # the codes whose model is made of named parts; filled as the models are built


def built():
    """Every model, built: (code, model, caption, drawing label, the Blender script or None)."""
    out = []
    for code, build, _, caption, _, label in MODELS:
        model = Model()
        build(model)
        if model.parts:
            PARTS.add(code)
        out.append((code, model, caption, label, getattr(build, "blender", None)))
    return out


def files(with_blender=False):
    """Every file the script makes, by path, with its bytes, and what is wrong with the Blender-made ones.

    A model from Blender is built again only with_blender. Without it the shapes are read back from the committed GLB,
    and src/models/blender.lock.json says whether that file is what the Blender script of today made.
    """
    out, problems = {}, []
    lock = json.loads(LOCK.read_text()) if LOCK.exists() else {"blender": BLENDER_VERSION, "models": {}}
    new_lock = {"blender": BLENDER_VERSION, "models": {}}
    for code, model, caption, label, script in built():
        path = OUT / f"{code}.glb"
        copyright = f"Aecoware, CC BY 4.0. {caption}"
        if not model.parts:
            raise ValueError(f"{code}: a model is made of named parts. Use m.part(...) in its builder")
        if script:
            sources = blender_sources(script)
            if with_blender:
                fill_from_meshes(model, run_blender(script), f"scripts/blender/{script}.py")
            elif not path.exists():
                problems.append(f"{path.relative_to(ROOT)}: not built yet. Run make_models.py --blender")
                continue
            else:
                fill_from_meshes(model, read_glb_parts(path.read_bytes()), str(path.relative_to(ROOT)))
                was = lock["models"].get(code, {})
                if lock.get("blender") != BLENDER_VERSION or was.get("sources") != sources:
                    problems.append(f"{path.relative_to(ROOT)}: scripts/blender/{script}.py or its helpers changed after the model was built. Run make_models.py --blender")
                elif was.get("geometry") != geometry_hash(model):
                    problems.append(f"{path.relative_to(ROOT)}: not the shapes that Blender made. Run make_models.py --blender")
            new_lock["models"][code] = {"script": f"scripts/blender/{script}.py", "sources": sources, "geometry": geometry_hash(model)}
        empty = [p.id for p in model.parts if p.empty()]
        if empty:
            raise ValueError(f"{code}: the part {', '.join(empty)} came out with no faces")
        out[path] = glb_parts(model, copyright)
        out[OUT / f"{code}.svg"] = drawing(model, label).encode()
        out[OUT / f"{code}.parts.json"] = parts_json(model, code, f"blender {BLENDER_VERSION}" if script else "kit")
    out[TTL] = ttl_text().encode()
    if new_lock["models"]:
        out[LOCK] = (json.dumps(new_lock, indent=1) + "\n").encode()
    return out, problems


def main(argv):
    made, problems = files(with_blender="--blender" in argv)
    if "--check" in argv:
        stale = [p for p, data in made.items() if not p.exists() or p.read_bytes() != data]
        extra = [p for p in OUT.glob("*") if p not in made]
        for p in stale + extra:
            print(f"{p.relative_to(ROOT)}: {'not what make_models.py makes' if p in stale else 'not made by make_models.py'}")
        print("\n".join(problems), end="\n" if problems else "")
        return 1 if stale or extra or problems else 0
    OUT.mkdir(parents=True, exist_ok=True)
    for p, data in made.items():
        p.write_bytes(data)
    print("\n".join(problems), end="\n" if problems else "")
    sizes = sum(len(d) for p, d in made.items() if p.suffix == ".glb")
    print(f"{len(MODELS)} models, {len(PARTS)} of them in parts: {sizes // 1024} KB of GLB, {sum(len(d) for p, d in made.items() if p.suffix == '.svg') // 1024} KB of SVG, src/models.ttl")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
