# A 3D model is made of named parts, built by the kit or by Blender, and shown in one viewer

> Superseded by [ADR 0005](0005-no-models-or-examples.md): the models, the viewer and the build engines are gone from the repository.

ADR 0003 gave a physical concept a 3D model: one shape in one piece, shown with `<model-viewer>`. That shows what a thing looks like. It does not show how the thing is put together, and that is what a reader of a taxonomy of building elements needs: a wall has an exterior face, a frame and an interior face. So a model is now made of named parts, and the page lets a reader point at a part, hide it, pull the parts apart and cut the model in half. Only agents author models; no outside model is used, so every model stays Aecoware's own work under CC BY 4.0.

## The part contract

A model is two files in `src/models/`, and `src/models.ttl` points at both:

- `<code>.glb`: a glTF file with one node for each part. The node's name is the part id (lower-case words joined by hyphens).
- `<code>.parts.json`: the description. For each part: its `id`, a `label`, a `note` of one or two sentences on what the part does, an optional `concept` (the code of the concept the part is an instance of), its `params`, and `move`, the vector in metres the part travels when the parts are pulled fully apart. For the model: `concept`, `engine` (`kit` or `blender 5.3.1`), the list of values each parameter takes, and `cut`, the plane of the cut-in-half view.

The model's entry in `src/models.ttl` names the description with `schema:associatedMedia`, beside `schema:contentUrl` for the GLB.

**Parameters are words about a part, not concepts.** `side: exterior` and `role: face` say where a part sits in this model and what it does there. They live in the description of the model and nowhere in `src/branches/`. A part links to the taxonomy only through `concept`, and only when a concept for that kind of thing exists: the sheathing of the wall is a wood sheathing panel, `aeco-00790`. The build fails when a part names a concept that does not exist, and when the nodes of the GLB and the parts of the description differ.

Both files are generated. The source of a model is its builder in `scripts/make_models.py`, which names the parts and, for a kit model, also draws them.

## Two build engines

A pilot built one wall and one water closet both ways (branch `prototype/wall-pilot`, not merged). For the wall, the two results looked the same and the kit's file was 17 times smaller. For the water closet Blender was clearly better, and it failed without an error in three ways. So the tool is chosen by shape:

- **The kit**, `scripts/make_models.py`, for assemblies and systems, which are straight-edged: boxes, extruded profiles, swept bars and cylinders, as before, plus cut-outs (`solid()`, `cut()`, `join()`, done by the `manifold3d` library) and a ring-by-ring loft (`loft_mesh()`), which, unlike a hull, can curve inwards.
- **Blender**, pinned to 5.3.1 and run headless, only for organic products, where a subdivision surface is needed. A model has a script in `scripts/blender/`; `scripts/make_models.py --blender` runs it. Blender only makes the shapes. It hands back triangles, and `make_models.py` writes the GLB, the drawing and the description the same way as for a kit model, so there is one file format and one writer.

Blender's cuts can return nothing, or the uncut solid, with no error. Three rules follow, and `scripts/blender/kit.py` holds them so that a model script cannot skip them: every cut uses the MANIFOLD solver; a mesh made from a curve is welded and closed before it cuts anything; and every cut is checked at once, so that the build stops when the result is empty or the volume did not change. `run.py` stops the build when a part has no faces, when a part is not a closed solid or when Blender is not the pinned version.

**CI has no Blender.** A Blender-made GLB is committed like the others, and `src/models/blender.lock.json` records the Blender version, a hash of the scripts that made the model and a hash of its triangles. `make_models.py --check` without Blender reads the shapes back from the committed GLB and checks four things: the scripts are the ones the lock names, the triangles are the ones the lock names, the GLB is byte for byte what the writer makes of those shapes today, and the drawing and the description are what the script makes. So an edited Blender script without a rebuild fails CI, and so does a hand-edited file. With `--blender` the check also builds the model again and compares. A kit model is built again in every check, as before; `manifold3d` is pinned in `tests/requirements.txt`.

## One viewer

`site/model-parts.js` draws a model of parts with three.js 0.170.0. It loads only when someone presses Open in 3D: the page loads three.js from jsDelivr through a script tag with an integrity hash, then imports the viewer, which imports the same address and so gets the checked copy. The file is about 170 KB compressed; a page without a model loads nothing.

The parts are listed inside the viewer, in a panel beside the model, and not as a block of the page: a reader works with the model and its parts in one frame. The panel holds a slider that pulls the parts apart, a checkbox that cuts the model in half with a clipping plane (which costs nothing in the model file), and one row for each part with a tick that shows or hides it. Pointing at a part or at its row highlights it; clicking it opens its note and the link to its concept page. The build writes the panel into the page's HTML, hidden until the viewer opens, so a tool that reads the page still finds the parts and their concepts. The look is the house style: paper faces, ink lines, one accent for the part in hand. Its colours are six CSS variables on the figure, so the dark look is a second set of them, behind a checkbox; the page itself stays light.

The still picture is a line drawing with the hidden lines removed, made by `make_models.py` from the same parts, pulled apart where that explains more.

## Considered options

- **Kit only.** Rejected: its curved bodies are hulls or coarse lofts, and the pilot's water closet read as a bucket.
- **Blender only.** Rejected: files 17 times larger for straight-edged things, a build CI cannot run, and silent failures to guard on every model.
- **Parts as concepts**, so that "exterior face" gets a code. Rejected by the founder: where a part sits in one assembly is a fact about the model, not a kind of thing.
- **Parts as RDF**, one node per part in `src/models.ttl`. Rejected: the description is read by the viewer, as JSON, and the part of it that is linked data is one link, from a part to a concept.
- **Let Blender write the GLB.** Rejected: two writers, larger files, and the parameters in two places.
- **The list of parts as a section of the page**, under the viewer. Built first and rejected by the founder: for an assembly with many parts, turning parts on and off belongs in the viewer, beside the model.
- **Keep `<model-viewer>` and add hotspots.** Rejected: it cannot hide a node, move one or clip.

## Consequences

- ADR 0003 rejected three.js as more code for a viewer of one small model. Showing parts needs what `<model-viewer>` cannot do, so that choice is reversed. The first 47 models were then put in parts too, `<model-viewer>` was removed, and the site has one viewer. A model in one piece is no longer built: every builder names its parts.
- A GLB holds positions and normals only, in the writer's own layout. The viewer reads that layout directly; it is not a general glTF loader.
- Authoring an organic model needs Blender 5.3.1 on the author's machine. Everything else, and every check in CI, runs without it.
- A model may be up to 300 KB. Most are far smaller: the 50 models together are about 1.2 MB.
