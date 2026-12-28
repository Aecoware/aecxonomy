# Aecoware Open Taxonomy

An open SKOS taxonomy for architecture, engineering, construction and operations (AECO), and the explorer that shows it to people.

## Language

### The taxonomy

**Concept**:
One entry in the taxonomy. It has a stable code, labels, a definition and one or two 5W1H tags.
_Avoid_: Term, class, entry

**Branch**:
A top-level concept. Every other concept sits under exactly one branch.
_Avoid_: Category, table

**5W1H tag**:
One of six tags (Who, What, Where, When, Why, How) that tells which question a concept answers. Every concept has one or two.
_Avoid_: Kipling tag, question, kind

**Primary tag**:
The first 5W1H tag of a concept.

**Kind of**:
The parent link that says every one of these is also one of those: a moment frame is a kind of structural frame.
_Avoid_: Type of, is a

**Part of**:
The link that says this is a piece of that whole: a roof structure is a part of a superstructure. A concept can be a part of many wholes.
_Avoid_: Belongs to, component of

**Main part**:
A concept listed as a part of another concept in `src/parts.tsv`. The whole always has it, has at least one of a group, or has it in some designs. Not to be confused with a Part, which is a piece of a 3D model.
_Avoid_: Component, sub-element

**Option**:
A concept that is one way to build its parent, with its own main parts: mass timber superstructure is an option for superstructure.
_Avoid_: Variant, alternative, configuration

**Related concept**:
A concept joined to another concept inside the taxonomy, outside the parent and child line.
_Avoid_: Related link, link

**Mapping**:
A SKOS match (exact, close, broad or narrow) from a concept to an entry in an outside standard.
_Avoid_: Link, crosswalk, alignment

**Outside standard**:
A classification or vocabulary outside the taxonomy that concepts have mappings to, for example Uniclass, IFC or Brick.
_Avoid_: Standard (on its own), linked standard

**Standard set**:
A family of contracts, codes or regulations that a concept applies under, for example AIA, OSHA 1926 or NFPA.
_Avoid_: Standard, regime

**3D model**:
An optional glTF file that shows a physical concept, listed in `src/models.ttl` with the file in `src/models/`. Shown on the concept page in a viewer that loads only on request. Every model is made of named parts, so that it shows how the thing is put together.
_Avoid_: Object, asset, BIM object

**Part**:
A named piece of a 3D model, such as the studs of a wall. It is one node in the model file and one row in the viewer's list of parts. A part is not a concept; it may point at the concept it is an instance of.
_Avoid_: Component, element, layer, sub-model

**Part description**:
The file beside a model, `src/models/<code>.parts.json`, that says what each part is: its label, a note, its parameters, the concept it points at and how far it moves when the parts are pulled apart.
_Avoid_: Manifest, metadata, schema

**Parameter**:
A word about a part in one model, such as `side: exterior` or `role: frame`. It lives in the part description and never in the taxonomy.
_Avoid_: Property, attribute, tag

**Kit**:
The shapes `scripts/make_models.py` builds models from: boxes, profiles, bars, cylinders, cut-outs and lofts. Used for assemblies and systems.
_Avoid_: Library, primitives (on its own)

**Line drawing**:
The still picture of a model, `src/models/<code>.svg`, shown on the concept page until someone opens the viewer.
_Avoid_: Poster, thumbnail, preview

**Example**:
An outside work that shows a concept, linked from its page with its title, maker and terms, never copied. Listed in `src/examples/`, at most five per concept.
_Avoid_: Sample, reference, resource

### The explorer

**Grouping**:
What concepts sit under at the top level of the explorer, for example branches, 5W1H tags or outside standards.
_Avoid_: View, lens

**Layout**:
How the explorer shows a grouping: as the map or as columns.
_Avoid_: View, mode

**Map**:
The explorer's zoomable drawing of a whole grouping.
_Avoid_: Chart, sunburst

**Map type**:
How the map is drawn: as an icicle, a sunburst or a territory map.
_Avoid_: Variant, style

**Region**:
In the territory map, a child of the focus, drawn as one cell of the circle.
_Avoid_: Area, zone

**District**:
In the territory map, a child of a region, drawn as a cell inside it. A click on a district opens its region.
_Avoid_: Subregion

**Section**:
On the map, the Kinds or the Parts of one concept, drawn as one cell when it has both. It is not a concept: it has no code, and no count includes it.
_Avoid_: Group, category

**Filter**:
A 5W1H tag or an outside standard that narrows which concepts the explorer shows. A concept counts under every tag it has.
_Avoid_: Facet

**Concept page**:
The page of one concept, `site/c/<code>.html`, at the address its IRI resolves to in a browser. A reference entry: the article on the left, the rail of facts on the right.
_Avoid_: Panel, detail view

**Viewer**:
The part of a concept page that draws the 3D model once someone presses Open in 3D. For a model of parts it can highlight a part, show or hide it, pull the parts apart and cut the model in half.
_Avoid_: Player, canvas, 3D widget

**Pull apart**:
To move every part of a model away from the others by its own distance, so that each part shows.
_Avoid_: Explode, exploded view

**Rail**:
The column on the right of a concept page: the contents list, the 5W1H tags and the facts. It stays in view as the article scrolls.
_Avoid_: Sidebar, aside
