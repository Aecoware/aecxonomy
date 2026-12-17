"""Helpers for the models that Blender builds. Run inside Blender only, through run.py.

Blender is for organic shapes: a subdivision surface can curve inwards, which the kit in make_models.py does poorly.
Its cuts fail without an error, so nothing here trusts them: cut() bakes the result at once and stops the build when
the result is empty or the solid did not change. Three rules come from the pilot (docs/adr/0004-model-parts.md):
use the MANIFOLD solver, weld a mesh made from a curve before cutting with it, and never ship a part with no faces.

A model module has build(), which returns a list of (part id, material, object). The part ids and the materials are
the ones scripts/make_models.py knows. Coordinates here are the model's: metres, x across, y up, z to the front.
"""
import math

import bmesh
import bpy


def B(p):
    """Model coordinates (y up) to Blender's (z up)."""
    return (p[0], -p[2], p[1])


def _object(name, bm):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(o)
    return o


def bake(o):
    """Replace the object's mesh by what its modifiers make of it, so the result can be checked now."""
    bpy.context.view_layer.update()
    me = bpy.data.meshes.new_from_object(o.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    o.modifiers.clear()
    o.data = me
    return o


def volume(o):
    bm = bmesh.new()
    bm.from_mesh(o.data)
    v = abs(bm.calc_volume(signed=True))
    bm.free()
    return v


def open_edges(o):
    bm = bmesh.new()
    bm.from_mesh(o.data)
    n = sum(1 for e in bm.edges if not e.is_manifold)
    bm.free()
    return n


def ring(y, zc, a, b, n):
    """An ellipse in plan at height y: a across (x), b front to back (z), centred on z = zc."""
    return [(a * math.cos(2 * math.pi * i / n), y, zc + b * math.sin(2 * math.pi * i / n)) for i in range(n)]


def loft(name, rings, n=12, level=2):
    """A coarse cage of stacked ellipses (y, zc, a, b) that a subdivision surface makes smooth. An extra ring near each
    end keeps the ends flat."""
    rs = [rings[0]] + [[rings[0][0] + 0.004] + list(rings[0][1:])] + list(rings[1:-1]) + [[rings[-1][0] - 0.004] + list(rings[-1][1:])] + [rings[-1]]
    bm = bmesh.new()
    loops = [[bm.verts.new(B(p)) for p in ring(y, zc, a, b, n)] for y, zc, a, b in rs]
    bm.faces.new(loops[0])
    bm.faces.new(loops[-1])
    for lo, hi in zip(loops, loops[1:]):
        for i in range(n):
            bm.faces.new([lo[i], lo[(i + 1) % n], hi[(i + 1) % n], hi[i]])
    o = _object(name, bm)
    m = o.modifiers.new("smooth", "SUBSURF")
    m.levels = m.render_levels = level
    return bake(o)


def box(name, x0, x1, y0, y1, z0, z1, r=0.0, segments=3):
    """A box, with its edges rounded to radius r."""
    bm = bmesh.new()
    vs = [bm.verts.new(B(p)) for p in [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0), (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]]
    for f in [(0, 1, 2, 3), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]:
        bm.faces.new([vs[i] for i in f])
    o = _object(name, bm)
    if r:
        bevel(o, r, segments, by_angle=False)
    return o


def disc(name, centre, r, h, segments=32):
    """An upright cylinder: the centre of its base, its radius and its height."""
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=segments, radius1=r, radius2=r, depth=h)
    bmesh.ops.translate(bm, verts=bm.verts, vec=B((centre[0], centre[1] + h / 2, centre[2])))
    return _object(name, bm)


def bevel(o, width, segments=2, by_angle=True):
    m = o.modifiers.new("bevel", "BEVEL")
    m.width, m.segments = width, segments
    if by_angle:
        m.limit_method = "ANGLE"
    return bake(o)


def pipe(name, pts, r, resolution=4):
    """A bent tube: a NURBS curve through the control points with a round section, turned into a closed mesh."""
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions, cu.bevel_depth, cu.bevel_resolution, cu.resolution_u, cu.use_fill_caps = "3D", r, resolution, 6, True
    sp = cu.splines.new("NURBS")
    sp.points.add(len(pts) - 1)
    for q, p in zip(sp.points, pts):
        q.co = (*B(p), 1)
    sp.use_endpoint_u, sp.order_u = True, 3
    o = bpy.data.objects.new(name, cu)
    bpy.context.scene.collection.objects.link(o)
    bpy.context.view_layer.update()
    me = bpy.data.meshes.new_from_object(o.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    bpy.data.objects.remove(o)
    # A curve's mesh comes with loose end caps, and a cut with it then returns nothing, with no error. Weld it, close
    # what is still open, and check.
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    bmesh.ops.holes_fill(bm, edges=[e for e in bm.edges if not e.is_manifold])
    o = _object(name, bm)
    if open_edges(o):
        raise RuntimeError(f"{name}: the tube is not closed after welding ({open_edges(o)} open edges)")
    return o


def _boolean(o, other, operation, what):
    before = volume(o)
    m = o.modifiers.new(operation, "BOOLEAN")
    m.operation, m.object, m.solver = operation, other, "MANIFOLD"   # EXACT dropped overlapping pieces and bent tubes in the pilot
    bake(o)
    if not o.data.polygons:
        raise RuntimeError(f"{o.name}: {what} {other.name} returned nothing")
    after = volume(o)
    grew = after > before * (1 + 1e-9)
    shrank = after < before * (1 - 1e-9)
    if (operation == "UNION" and not grew) or (operation != "UNION" and not shrank):
        raise RuntimeError(f"{o.name}: {what} {other.name} changed nothing (volume {before:.6f} before, {after:.6f} after)")
    return o


def cut(o, *others):
    """Take each of the others out of o."""
    for other in others:
        _boolean(o, other, "DIFFERENCE", "the cut by")
    return o


def join(o, *others):
    for other in others:
        _boolean(o, other, "UNION", "the join with")
    return o


def keep_inside(o, other):
    """Keep only what of o is inside other."""
    return _boolean(o, other, "INTERSECT", "the overlap with")
