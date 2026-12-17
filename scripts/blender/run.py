"""Build one model in Blender and write its meshes as JSON. scripts/make_models.py --blender runs this:

    Blender --background --factory-startup --python-exit-code 1 --python scripts/blender/run.py -- <module> <Blender version> <out.json>

The GLB itself is written by make_models.py, the same way as for every other model. This script stops with an error,
and so stops the build, when Blender is not the pinned version, when a part has no faces or when a part that should be
a closed solid is open: Blender's cuts fail without an error, so the result is checked here.
"""
import importlib
import json
import pathlib
import sys

import bpy

script, version, out = sys.argv[sys.argv.index("--") + 1:]
if bpy.app.version_string != version:
    raise RuntimeError(f"This is Blender {bpy.app.version_string}; the models are pinned to Blender {version} (BLENDER_VERSION in scripts/make_models.py)")
sys.path.insert(0, str(pathlib.Path(__file__).parent))
bpy.ops.wm.read_factory_settings(use_empty=True)
import kit  # noqa: E402

meshes = {}
for part, material, o in importlib.import_module(script).build():
    kit.bake(o)
    me = o.data
    me.calc_loop_triangles()
    if not me.loop_triangles:
        raise RuntimeError(f"{script}: the part {part} ({o.name}) came out with no faces")
    if kit.open_edges(o):
        raise RuntimeError(f"{script}: the part {part} ({o.name}) is not a closed solid ({kit.open_edges(o)} open edges)")
    verts = [(v.co.x, v.co.z, -v.co.y) for v in me.vertices]   # back to the model's y-up coordinates
    meshes.setdefault(part, []).append((material, verts, [tuple(t.vertices) for t in me.loop_triangles]))
pathlib.Path(out).write_text(json.dumps(meshes))
print(f"{script}: {len(meshes)} parts, {sum(len(t) for ms in meshes.values() for _, _, t in ms)} triangles, Blender {bpy.app.version_string}")
