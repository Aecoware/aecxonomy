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


def entries():
    g = Graph().parse(ROOT / "src" / "models.ttl")
    return {str(m).rsplit("/", 1)[1]: (str(g.value(m, SCHEMA.contentUrl)).rsplit("/", 1)[1], str(g.value(m, SCHEMA.thumbnailUrl)).rsplit("/", 1)[1])
            for m in g.subjects(None, SCHEMA["3DModel"])}


def test_the_committed_models_are_what_the_script_makes():
    run = subprocess.run([sys.executable, str(ROOT / "scripts" / "make_models.py"), "--check"], capture_output=True, text=True)
    assert run.returncode == 0, run.stdout + run.stderr


def test_there_are_many_models():
    assert len(entries()) >= 40


@pytest.mark.parametrize("model", sorted(entries()))
def test_each_model_file_is_a_valid_glb_with_a_mesh_and_its_drawing_is_svg(model):
    glb_name, svg_name = entries()[model]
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
    assert len(data) <= 200_000, f"{glb_name} is {len(data)} bytes; keep a model small"
    svg = ET.parse(MODELS / svg_name).getroot()
    assert svg.tag.endswith("svg") and svg.get("viewBox") == "0 0 600 400" and svg.get("aria-label", "").startswith("Line drawing of")
    assert len(list(svg.iter("{http://www.w3.org/2000/svg}polygon"))) >= 3
