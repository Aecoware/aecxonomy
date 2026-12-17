"""The 3D models in src/models/ are what scripts/make_models.py makes, and every file is well formed."""
import json
import pathlib
import struct
import subprocess
import sys
import xml.etree.ElementTree as ET

import pytest
from rdflib import Graph, Namespace

ROOT = pathlib.Path(__file__).resolve().parents[1]
MODELS = ROOT / "src" / "models"
SCHEMA = Namespace("https://schema.org/")
sys.path.insert(0, str(ROOT / "scripts"))
import build_site  # noqa: E402
import make_models  # noqa: E402
import taxo  # noqa: E402


def entries():
    g = Graph().parse(ROOT / "src" / "models.ttl")
    return {str(m).rsplit("/", 1)[1]: (str(g.value(m, SCHEMA.contentUrl)).rsplit("/", 1)[1], str(g.value(m, SCHEMA.thumbnailUrl)).rsplit("/", 1)[1],
                                       str(g.value(m, SCHEMA.associatedMedia) or "").rsplit("/", 1)[-1])
            for m in g.subjects(None, SCHEMA["3DModel"])}


def glb_json(data):
    return json.loads(data[20:20 + struct.unpack("<I", data[12:16])[0]])


def test_the_committed_models_are_what_the_script_makes():
    run = subprocess.run([sys.executable, str(ROOT / "scripts" / "make_models.py"), "--check"], capture_output=True, text=True)
    assert run.returncode == 0, run.stdout + run.stderr


def test_there_are_many_models():
    assert len(entries()) >= 40


@pytest.mark.parametrize("model", sorted(entries()))
def test_each_model_file_is_a_valid_glb_with_a_mesh_and_its_drawing_is_svg(model):
    glb_name, svg_name, parts_name = entries()[model]
    data = (MODELS / glb_name).read_bytes()
    magic, version, length = struct.unpack("<III", data[:12])
    assert (magic, version, length) == (0x46546C67, 2, len(data))
    json_len, json_type = struct.unpack("<II", data[12:20])
    assert json_type == 0x4E4F534A
    doc = json.loads(data[20:20 + json_len])
    assert doc["asset"]["version"] == "2.0" and doc["meshes"][0]["primitives"]
    for acc in doc["accessors"]:
        assert acc["count"] > 0
    bin_len, bin_type = struct.unpack("<II", data[20 + json_len:28 + json_len])
    assert bin_type == 0x004E4942 and bin_len == doc["buffers"][0]["byteLength"]
    assert parts_name, f"{model} has no description of its parts"
    assert len(data) <= 300_000, f"{glb_name} is {len(data)} bytes; keep a model small"
    svg = ET.parse(MODELS / svg_name).getroot()
    assert svg.tag.endswith("svg") and svg.get("viewBox") == "0 0 600 400" and svg.get("aria-label", "").startswith("Line drawing of")
    assert len(svg.find("{http://www.w3.org/2000/svg}path").get("d")) > 150


# ---- Models made of parts: docs/adr/0004-model-parts.md ----
PARTED = sorted(m for m, e in entries().items() if e[2])


def test_every_model_is_made_of_parts():
    assert len(PARTED) == len(entries()) >= 50
    about = {m.replace("model-", "aeco-") for m in PARTED}
    assert {"aeco-00595", "aeco-00810", "aeco-00457", "aeco-01008", "aeco-01009", "aeco-00843"} <= about


def test_a_builder_that_names_no_part_stops_the_build(monkeypatch):
    def one_piece(m):
        m.box("steel", 0, 1, 0, 1, 0, 1)
    monkeypatch.setattr(make_models, "MODELS", [("aeco-01008", one_piece, "2026-12-17", "A box.", "A box.", "a box")])
    with pytest.raises(ValueError, match="named parts"):
        make_models.files()


@pytest.mark.parametrize("model", PARTED)
def test_a_model_of_parts_has_one_named_node_for_each_part_it_describes(model):
    glb_name, _, parts_name = entries()[model]
    doc = glb_json((MODELS / glb_name).read_bytes())
    desc = json.loads((MODELS / parts_name).read_text(encoding="utf-8"))
    code = model.replace("model-", "aeco-")
    assert desc["concept"] == code and desc["engine"] in ("kit", f"blender {make_models.BLENDER_VERSION}")
    ids = [p["id"] for p in desc["parts"]]
    assert len(ids) >= 2 and len(set(ids)) == len(ids)
    assert [n["name"] for n in doc["nodes"]] == ids
    for node in doc["nodes"]:
        prims = doc["meshes"][node["mesh"]]["primitives"]
        assert prims and all(doc["accessors"][p["indices"]]["count"] >= 3 for p in prims), node["name"]
    concepts = taxo.load()
    for p in desc["parts"]:
        assert make_models.PART_ID.match(p["id"]) and p["label"] and p["note"].endswith(".") and len(p["move"]) == 3, p["id"]
        assert p["concept"] is None or (p["concept"] in concepts and not concepts[p["concept"]]["deprecated"]), p["id"]
        assert set(p["params"]) <= set(desc["params"]) and all(v in desc["params"][k] for k, v in p["params"].items()), p["id"]
    assert build_site.read_parts(MODELS / parts_name, MODELS / glb_name, code, concepts)[1] == []


def test_the_build_refuses_a_description_that_does_not_fit_its_model(tmp_path):
    concepts = taxo.load()
    desc = json.loads((MODELS / "aeco-00595.parts.json").read_text(encoding="utf-8"))
    desc["parts"][0]["concept"] = "aeco-99999"
    desc["parts"].pop()
    bad = tmp_path / "aeco-00595.parts.json"
    bad.write_text(json.dumps(desc), encoding="utf-8")
    wrong = build_site.read_parts(bad, MODELS / "aeco-00595.glb", "aeco-00595", concepts)[1]
    assert any("aeco-99999" in w for w in wrong) and any("nodes" in w for w in wrong)


def test_a_part_with_no_faces_stops_the_build(monkeypatch):
    def hollow(m):
        m.part("shell", "Shell", "It has a shape.").box("steel", 0, 1, 0, 1, 0, 1)
        m.part("ghost", "Ghost", "It has none.")
    monkeypatch.setattr(make_models, "MODELS", [("aeco-01008", hollow, "2026-12-17", "A test.", "A test.", "a test")])
    with pytest.raises(ValueError, match="ghost came out with no faces"):
        make_models.files()


def test_a_cut_out_takes_volume_away_and_a_loft_can_curve_inwards():
    box = make_models.solid_box(0, 1, 0, 1, 0, 1)
    holed = make_models.cut(box, make_models.solid_box(0.25, 0.75, 0.25, 0.75, -1, 2))
    assert abs(holed.volume() - 0.75) < 1e-6
    # A vase with a waist: the middle ring is smaller than both ends, which a hull of the rings would fill in.
    rings = [make_models.ellipse((0, y, 0), r, r, n=32) for y, r in ((0, 1.0), (1, 0.4), (2, 1.0))]
    vase = make_models.solid_loft(rings)
    hull = make_models.solid_loft([rings[0], rings[2]])
    assert 0 < vase.volume() < 0.6 * hull.volume()
    part = make_models.Part("vase", "Vase", "A test.")
    part.loft("concrete", rings)
    assert len(part.meshes[0][2]) == 2 * 32 * 2 + 2 * 30
    with pytest.raises(ValueError):
        make_models.loft_mesh([rings[0], rings[1][:5]])


def test_a_blender_made_model_is_caught_when_its_script_or_its_shapes_change(monkeypatch, tmp_path):
    """CI has no Blender. The lock file ties each Blender-made GLB to the script that made it."""
    lock = json.loads(make_models.LOCK.read_text())
    assert lock["blender"] == make_models.BLENDER_VERSION and "aeco-00810" in lock["models"]
    assert make_models.files()[1] == []
    stale = tmp_path / "blender.lock.json"
    lock["models"]["aeco-00810"]["sources"] = "0" * 64
    stale.write_text(json.dumps(lock))
    monkeypatch.setattr(make_models, "LOCK", stale)
    assert any("changed after the model was built" in p for p in make_models.files()[1])
    lock["models"]["aeco-00810"].update(sources=make_models.blender_sources("water_closet"), geometry="0" * 64)
    stale.write_text(json.dumps(lock))
    assert any("not the shapes that Blender made" in p for p in make_models.files()[1])


def test_the_blender_scripts_use_only_the_checked_helpers():
    """Blender's cuts fail without an error, so a model script must go through kit.py, which checks each one."""
    for path in sorted((ROOT / "scripts" / "blender").glob("*.py")):
        text = path.read_text(encoding="utf-8")
        if path.name not in ("kit.py", "run.py"):
            assert "import bpy" not in text and "modifiers.new" not in text, path.name
    kit = (ROOT / "scripts" / "blender" / "kit.py").read_text(encoding="utf-8")
    assert '"MANIFOLD"' in kit and "EXACT" not in kit.replace("EXACT dropped", "")
    assert "--python-exit-code" in (ROOT / "scripts" / "make_models.py").read_text(encoding="utf-8")
