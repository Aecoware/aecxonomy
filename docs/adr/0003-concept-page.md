# A concept page is a reference entry with a sidebar, and shows a 3D model and examples from opt-in files

> Superseded in part by [ADR 0005](0005-no-models-or-examples.md): the page stays, its 3D model and Examples blocks are gone.

ADR 0001 gave every concept its own static page. This decides what the page looks like and what it holds. The page is a reference entry, like a dictionary or encyclopaedia page: the text runs down the left in the order of the explorer's side panel (path, title, definition, then the taxonomy around the concept, the outside standards, the related concepts and the data), and a column on the right keeps the facts and a list of what is on the page, and stays in view as the reader scrolls. On a phone the column follows the text. The founder chose this from four mocks in `docs/research/concept-page/`; the research behind the two new blocks is in `docs/research/concept-page.md`.

Two blocks are new:

- **A 3D model**, for a physical thing. The page opens with a line drawing of the thing. The viewer, Google's `<model-viewer>` 4.4.0 (about 290 KB), and the model load only when someone presses Open in 3D, from jsDelivr, pinned and with an integrity hash. A page without a model loads no viewer at all. The first models are simple shapes Aecoware makes itself under CC BY 4.0, because the object libraries people know (BIMobject, NBS Source, BIM&CO, 3D Warehouse) let you download objects for your own projects, not put them on another website. Where a real object helps, Poly Haven (CC0) and buildingSMART's sample IFC files (CC BY 4.0) are clean. Each model gets a credit line under the viewer and in `NOTICE.md`.
- **Examples**: outside works that show the concept, such as a contract form, a guide specification or photographs. An example is a link with its title, who made it, its terms and one line on why it is there. The taxonomy never copies the work. At most five per concept. A concept without examples says so, with a link that opens a prefilled issue.

Models and examples are opt-in files beside the core tree, like the mappings: `src/models.ttl` with one entry per model and the model files under `src/models/`, and `src/examples/` with one Turtle file per concept. They use standard words, `schema:3DModel` with `schema:subjectOf` for a model and `skos:example` with a `schema:CreativeWork` for an example, so other tools understand them. The core tree, the codes and the SHACL shapes do not change.

## Considered options

- **A. The panel, as a page.** One column in the side panel's order. Rejected: the facts and the data sit far down, and a wide screen stays mostly empty.
- **C. Picture first.** A large viewer or a shelf of document specimens at the top, like a catalogue card. Rejected: most concepts have no picture, so most pages would open on an empty hero.
- **D. Where it sits.** A small map of the path at the top, then the taxonomy on the left and the world on the right. Rejected: the strip repeats what the explorer does better, and it does not fit a phone.
- **Hiding the examples block when it is empty**, as every vocabulary site we looked at does. Not chosen: the empty block with its Suggest one link is how examples get added.
- **Three.js, That Open, xeokit or a Sketchfab embed** for the viewer. Rejected: more code, a bundler, an AGPL licence or an outside account, for a viewer of one small model at a time.

## Consequences

- `scripts/build_site.py` writes `site/c/<code>.html` for every concept, and beside it `<code>.ttl` and `<code>.jsonld` with the same concept, so an agent or a linked-data tool that follows an IRI gets one small file and not the whole taxonomy. The page's head holds the concept as JSON-LD (schema.org DefinedTerm for search engines, SKOS for tools) and `rel="alternate"` links to the two files. It writes a sitemap that lists the pages, `site/aeco-examples.ttl` with the models and examples, and copies the model files to `site/models/`. The explorer's side panel links to the page, and the page links back into the map.
- The w3id redirect should send `https://w3id.org/aeco/aeco-01008` to `https://aecoware.github.io/aecxonomy/c/aeco-01008.html`, and, when the request asks for Turtle or JSON-LD, to the `.ttl` or `.jsonld` file beside it. `docs/w3id-redirect.md` holds the rules. This needs a pull request to the w3id repository, after the files are published.
- A model or example that names a concept that does not exist, or a sixth example for one concept, fails the build.
- The page follows the house style of the explorer, from one stylesheet, `site/concept.css`, that all the pages share.
