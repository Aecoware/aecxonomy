# The concept page: a 3D model, examples and four layouts

> **Decided 2026-12-16.** The founder chose option B, the entry with a sidebar. The decision is in `docs/adr/0003-concept-page.md`, and the pages are built by `scripts/build_site.py` from `site/concept-template.html`. The mocks here stay as the record of the four options.

ADR 0001 says the build writes one small page for each of the 1,118 concepts, and that a concept's w3id IRI sends a browser there. The pages do not exist yet. The founder asked for two things on them: a 3D object viewer for physical things, and a separate block that references real examples of a concept, where they apply. This note holds the research behind the design review in `docs/research/concept-page/`: which viewer, where the models can come from and on what terms, how examples are stored, and what each of the four layout options trades off. It chooses nothing. The founder picks on the review page, and the choice becomes an ADR.

Sources were visited on 16 December 2026 unless a line says otherwise. The longer research files, with every URL and the quoted clauses, sit in the shared session notes, named `concept-page-research-viewers.md`, `concept-page-research-model-sources.md` and `concept-page-research-examples.md`.

## The question

1. How should a static page show a 3D object, loading nothing on the 900 or so pages that have none?
2. Where can the project get representative models it may publish in a public repository under an open licence?
3. How are examples of a concept stored, shown, limited and curated, and what does a page say when there are none?
4. Which layout serves a reader who lands on one concept from a link, a search engine or an agent?

## Summary

- **Viewer: Google `<model-viewer>` 4.4.0** (Apache 2.0) from jsDelivr, pinned, loaded only on pages that have a model and only after the reader presses a button. It decodes glTF/GLB, has a poster and a manual reveal, and comes with keyboard orbit, `alt` text and a screen-reader status. 289 KB gzipped on the wire. Three.js alone would be about 165 KB lighter but needs a hand-written viewer and its accessibility. IFC-in-browser stacks, xeokit and Babylon are made for BIM apps, not a glossary page.
- **Models: make the first ones ourselves.** Every commercial object portal we read (NBS Source, BIMobject and Polantis, BIM&CO, 3D Warehouse) forbids putting a downloaded object on another website. Clean sources are our own scripted primitives (the beam in the mocks is 3 KB), Poly Haven (CC0, real ducts, pipes, an outdoor air conditioning unit, electrical boxes) and buildingSMART's `Sample-Test-Files` and the Duplex Apartment (both CC BY 4.0). Avoid anything ND, NC or SA.
- **Examples: links, never copies.** An example is an outside work with a title, who made it, its terms, a link and one line on why it is there. Most candidates are copyrighted (AIA, ConsensusDocs, EJCDC, ICC codes, manufacturer data sheets), so the page links to them. US federal forms, rules and specifications are public domain and can be linked the same way. At most five per concept; curated by pull request and maintainer approval, like the mappings.
- **Data: opt-in files beside the core tree**, like the mappings: `src/models.ttl` and `src/examples/<code>.ttl`, using `skos:example` to a described resource and `schema:subjectOf` to a `schema:3DModel`. The core tree, the codes and the shapes do not change.
- **Layouts: four options**, each shown on the same three concepts. They differ in where the picture goes and how the page ties back to the map. The review page puts them side by side.

## 1. The viewer

### What a page needs

A concept page is a few kilobytes of HTML. A model is wanted on perhaps 40 pages at first and a few hundred at most. So: no script on pages without a model, no viewer download until the reader asks, a still image that search engines, link previews and readers without JavaScript see, keyboard access and no motion for readers who ask for none.

### The libraries compared

| Library | Latest, licence | On the wire, gzipped | Formats | Poster and accessibility | Effort |
|---|---|---|---|---|---|
| Google `<model-viewer>` | 4.4.0 (Oct 2026), Apache 2.0 | 289 KB in one file; Draco decoder 63 KB on demand | glTF/GLB; USDZ only for iOS AR | `poster`, `reveal="manual"`, `loading="lazy"`; `alt`, an `a11y` text set, arrow and PageUp keys, a live status | Lowest: one script tag, one element |
| Three.js with GLTFLoader, import map | 0.187.0, MIT | about 125 KB plus decoders | glTF/GLB and more | None built in | High: a viewer to write and keep |
| That Open Engine with web-ifc, in the browser | components 3.6.1 MIT; web-ifc 0.0.81 MPL 2.0 | over 1.2 MB (WASM 619 KB, API 539 KB, plus Three.js) | IFC parsed in the browser | None; a bundler is expected; multithreaded WASM needs headers GitHub Pages cannot set | Very high |
| IfcConvert or Bonsai, offline | IfcOpenShell LGPL 3.0; Bonsai GPL 3.0 | nothing, it runs in the pipeline | IFC to GLB, filtered by GlobalId | not applicable | Low, once per asset |
| xeokit SDK | 2.6.115, AGPL 3.0 or commercial | 402 KB | XKT first, also glTF | A BIM viewer, no poster or a11y story | Medium, plus a licence to reason about |
| Babylon `<babylon-viewer>` | 9.40.0, Apache 2.0 | 331 KB first chunk, about 470 KB for a glTF, 102 lazy chunks | glTF, OBJ, STL | No documented alt text; hashed chunks are awkward to pin | Low to medium |
| Sketchfab embed | hosted | an iframe and third-party script | theirs | click-to-load example exists; sends visitors to a third party | Low, outside dependency |

Sizes were measured by downloading from jsDelivr and gzipping. Sources: the npm registry entries for each package, the model-viewer attribute reference at https://github.com/google/model-viewer (`packages/modelviewer.dev/data/docs.json`), https://docs.ifcopenshell.org/ifcconvert/usage.html, https://github.com/xeokit/xeokit-sdk, https://doc.babylonjs.com/features/featuresDeepDive/babylonViewer/, https://sketchfab.com/developers/viewer.

Facts that shape the design:

- model-viewer's click-to-load is `reveal="manual"` and a call to `dismissPoster()`; with `loading="lazy"` the GLB is not fetched before that. There is no `reveal="interaction"` in 4.x.
- It decodes Draco without setup. Meshopt needs one line pointing at a decoder.
- It does not read `prefers-reduced-motion`. The page must leave out `auto-rotate` and set `interaction-prompt="none"` when the reader asks for less motion. The mocks do this.
- jsDelivr allows subresource integrity only on an exact version of a single prebuilt file. `model-viewer.min.js@4.4.0` qualifies, and is served with `access-control-allow-origin: *` and a year-long immutable cache. Google's own hosted libraries stop at 3.0.0.
- Posters can be made offline so they match the live render: Shopify's `screenshot-glb` drives model-viewer in headless Chrome. The mocks use a line drawing instead of a render, drawn by the same script from the same dimensions as the GLB, which fits the ink-line style and weighs 2 KB.

### Precedents

Wikimedia Commons shows a server-rendered PNG on a 3D file page and opens the interactive view only in its media viewer (https://www.mediawiki.org/wiki/Extension:3D, https://github.com/wikimedia/3d2png). BIMobject opens its 3D inspector on demand from a product page. NBS Source uses Autodesk's hosted viewer. The buildingSMART Data Dictionary shows no geometry at all. No classification or vocabulary site shows a 3D model on a term page, so the taxonomy would be first; the Wikimedia pattern, a still image first and 3D on request, is the one to copy.

### The pipeline, if the founder picks this

1. Make or take a model (section 2), convert IFC to GLB with `IfcConvert --include+=attribute GlobalId <guid> in.ifc out.glb` or export from Bonsai with "Limit to Selected Objects".
2. Compress with `gltf-transform optimize in.glb out.glb --compress draco --texture-compress webp`. A single untextured element should land well under 100 KB.
3. Make the poster with `screenshot-glb`, or draw it.
4. Commit the GLB and the poster under `site/models/` (or `src/models/` if they count as data), and the entry in `src/models.ttl`.
5. The build writes, on that concept's page only, a figure with the poster, a real button and a few inline lines that inject the pinned module script and a `<model-viewer>` element, then call `dismissPoster()`.

## 2. Where models can come from

Read in full at the sources named; the quoted clauses and the dates are in the shared note.

| Source | Formats | Terms as read | A derived GLB may be published under CC BY? | Fit |
|---|---|---|---|---|
| NBS Source (was NBS National BIM Library) | RVT, IFC | NBS ID Licence Agreement, Feb 2025: may not copy, create derivative works, distribute or display to third parties | No | Unusable |
| BIMobject, with Polantis | RVT, IFC | User terms, June 2025: "solely for your own personal use"; may not distribute, sublicense or provide access | No | Unusable |
| BIM&CO | RVT, IFC | "cannot be used for publication on another content site" | No | Unusable |
| Trimble 3D Warehouse | SKP, glTF | FAQ: not to be "transferred or sold as stand-alone items"; a website of models is "impermissible aggregation" | No | Unusable |
| ARCAT | RVT, DWG | Licence page refused the automated fetch | Not until a person reads it | Avoid |
| Autodesk Revit sample families | RFA | No licence on the help page; terms pages refused the fetch; forum claims non-commercial | No | Avoid |
| buildingSMART `Sample-Test-Files` | IFC 2x3, 4, 4.3 | LICENSE: CC BY 4.0 | Yes | Simple-Scene set: a small building with architecture, structure, HVAC and plumbing; extract one element |
| buildingSMART `IFC4.3.x-development` examples | IFC 4.3 | CC BY-ND 4.0 | No | Avoid |
| Community sample files: Duplex Apartment | IFC | Its README: CC BY 4.0, credit "BSI (2020) Duplex Apartment Test Files" | Yes | Door, wall, room, MEP items |
| Community sample files: Schependomlaan | IFC | "scientific and academic purposes" only | No | Avoid |
| Open IFC Model Repository (Auckland) | IFC | Site unreadable; re3data says CC BY 3.0; OSArch lists "?" | Unverified | Low |
| IfcOpenShell test files, That Open `school_str.ifc`, Viktor samples | IFC | No licence stated | No | Avoid |
| Wikimedia Commons | STL only | Per file | Per file | 477 STL files, no building category |
| Sketchfab | original and conversions | Uploader picks CC0 to BY-SA; a licence filter exists; credit required except CC0 | Yes for CC0 and CC BY models | Many pumps and air handlers; check each author and avoid branded look-alikes |
| Khronos glTF Sample Assets | GLB | Per model, mostly CC0 and CC BY | Per model | No building elements; a good pattern for per-model licence files |
| Smithsonian Open Access | glTF, OBJ | CC0 | Yes | Museum objects, poor fit |
| Poly Haven | glTF, FBX, Blend, USD | "Our assets are all licensed as CC0"; "You can redistribute them" | Yes | Rectangular and circular ducts, industrial pipes, an exterior air conditioning unit, power and utility boxes, a roller shutter door |
| FreeCAD library | FCStd, STEP | CC BY 3.0 | Yes, with credit | An Architectural Parts folder |
| Bonsai or FreeCAD, our own modelling | IFC to GLB | The software is GPL or LGPL; what we model is ours | Yes | Best for beam, column, wall, door, room. Do not export Bonsai's bundled demo and steel libraries unchanged |
| Scripted primitives | GLB | Our own work | Yes | Best fit: reproducible, tiny, one style |
| Kenney City Kit Industrial | game assets | CC0 | Yes | Stylised, icons at most |
| Quaternius | glTF | "can't resell or redistribute the assets themselves as assets" | No | Avoid |
| GSA, US DOT, USACE object library, ITeC | | Nothing public found, or the host was unreachable | Unverified | |

Sources: https://www.thenbs.com/legal/nbs-id-licence-agreement, https://business.bimobject.com/terms-of-service-eula, https://bimandco.com/en/general-terms-of-use, https://help.sketchup.com/en/3d-warehouse/3d-warehouse-terms-use-faq, https://github.com/buildingSMART/Sample-Test-Files, https://github.com/buildingsmart-community/Community-Sample-Test-Files, https://sketchfab.com/terms and https://help.sketchfab.com/en/articles/16152217, https://github.com/KhronosGroup/glTF-Sample-Assets, https://polyhaven.com/license and https://api.polyhaven.com/assets?t=models&c=industrial, https://github.com/FreeCAD/FreeCAD-library, https://docs.bonsaibim.org/, https://kenney.nl/assets/city-kit-industrial, https://quaternius.com/license.html.

**Share-alike.** The Creative Commons FAQ says ShareAlike applies only when a work is modified and shared, and that a change of format is not an adaptation. So one BY-SA model would not change the taxonomy's own CC BY 4.0 licence, but the GLB itself would stay BY-SA and any simplification would make it adapted material. One such file means a mixed-licence NOTICE. Take CC0 and CC BY only.

**Attribution.** The usual form is title, author, source and licence, each linked, as in Sketchfab's "This work is based on X by Y licensed under CC BY 4.0." Put the line under the viewer, in `NOTICE.md` with the URL, the download date and the changes made, and in the GLB's `asset.extras` so it travels with the file. The mocks show the line under the viewer.

**Recommendation.** Generate beam, column, wall, slab, door and room as scripted primitives, published as our own work under CC BY 4.0 beside the data. Take ducts, pipes, an outdoor unit and electrical boxes from Poly Haven. For a pump or an air handling unit either draw a schematic primitive or take a CC0 or CC BY model from a credible Sketchfab author, logged in NOTICE. Use the buildingSMART or Duplex files where it matters that the object came from an IFC. Exclude every commercial portal and anything ND, NC or SA.

## 3. Examples

### What the block is

A separate section on the page that references outside works which show what the concept is: a product data sheet or a manufacturer page for a product or equipment concept; a standard form or a sample document for a contract or document concept; a job description for a role; the clause for a regulation; photographs for a thing. Each example has a title, a kind, who made it, its terms, a link and one line on why it is there. The taxonomy links and does not copy. The mocks show three examples on Beam, three on Owner-contractor agreement and none on Design review.

### Data model

What the specifications say (the shared note `concept-page-research-examples.md` has the quotes):

- **SKOS.** The SKOS Reference states no range for the documentation properties, and its section 7.1 names "documentation as a related resource description" as one of three allowed patterns. So `skos:example` may point to a described resource, not only hold a string. It is a sub-property of `skos:note`, and every SKOS tool shows it; Skosmos labels it "Example". Source: https://www.w3.org/TR/skos-reference/, sections 7.1 and 7.5.2.
- **schema.org.** `schema:DefinedTerm` is an Intangible, so `workExample` and `exampleOfWork`, which belong to CreativeWork, do not apply to a concept. `schema:subjectOf`, "A CreativeWork or Event about this Thing", and `schema:image` do. `schema:3DModel` is a MediaObject with `contentUrl`, `encodingFormat` and `license`. Sources: https://schema.org/DefinedTerm, https://schema.org/3DModel.
- **IANA.** `model/gltf-binary` for `.glb` and `model/gltf+json` for `.gltf`, both registered by Khronos. Source: https://www.iana.org/assignments/media-types/model/gltf-binary.
- **Dublin Core.** `dct:source` means "a related resource from which the described resource is derived", so it is for derivation, not for "where it lives". `dct:license` wants a URI; `dct:rights` holds a statement; `dct:bibliographicCitation` is a literal. Source: https://www.dublincore.org/specifications/dublin-core/dcmi-terms/.
- **FOAF and Wikidata.** `foaf:depiction` is "a depiction of some thing", range Image, still of status "testing". Wikidata's image property P18 says placeholder images are discouraged and an empty value is right when no suitable image exists; its 3D model property P4896 accepts STL only, so no GLB. Sources: http://xmlns.com/foaf/spec/, the Wikidata property pages.
- **Practice.** Getty's new AAT data attaches a source to each note; Skosmos shows `skos:example` as "Example" and `dc:source` as "Source"; the buildingSMART Data Dictionary has `Example`, `DocumentReference`, `VisualRepresentationUri` and a per-dictionary licence; Uniclass taxon pages show code, status and children only, and the NBS site terms forbid commercial use and deep links. Every one of them says "no example yet" by leaving the field out. None shows a placeholder.
- **A sidecar as a dataset.** DCAT 3 (`dcat:Dataset`, `dcat:Distribution`) and VoID (`void:subset`) describe an opt-in file that sits beside the core, as `aeco-mappings.ttl` does today. Source: https://www.w3.org/TR/vocab-dcat-3/.

The Turtle the mocks show in their "Model and examples" tab:

```turtle
# src/models.ttl: one 3D model for a physical concept. Opt-in, beside the core tree, like the mappings.
aeco:aeco-01008 schema:subjectOf aeco:model-01008 .

aeco:model-01008 a schema:3DModel ;
    schema:about aeco:aeco-01008 ;
    schema:contentUrl <https://aecoware.github.io/aecxonomy/models/aeco-01008.glb> ;
    schema:encodingFormat "model/gltf-binary" ;
    schema:caption "A generic steel wide-flange beam, 3 m long."@en ;
    dct:creator "Aecoware, made from primitives" ;
    dct:license <https://creativecommons.org/licenses/by/4.0/> ;
    dct:source "Made for the taxonomy. No outside model was used." .

# src/examples/aeco-01008.ttl: outside works that show the concept. The taxonomy links; it does not copy them.
aeco:aeco-01008 skos:example aeco:example-01008-1 .

aeco:example-01008-1 a schema:CreativeWork ;
    schema:about aeco:aeco-01008 ;
    schema:name "UFGS 05 12 00, Structural Steel"@en ;
    dct:type "Specification"@en ;
    dct:publisher "Unified Facilities Guide Specifications, US Department of Defense" ;
    schema:url <https://www.wbdg.org/ffc/dod/unified-facilities-guide-specifications-ufgs/ufgs-05-12-00> ;
    dct:license <https://www.usa.gov/government-copyright> ;          # or dct:rights "© AISC. Linked, not reproduced." when it is not open
    schema:description "How a US federal project specifies the steel that beams are made of."@en ;
    dct:modified "2026-12-16"^^xsd:date .
```

A picture would use `schema:image` and `foaf:depiction` to a `schema:ImageObject` with the file's own licence, hotlinked from Commons when it is CC BY-SA and copied only when it is public domain, CC0 or CC BY.

Rules proposed for the review:

- One Turtle file per concept under `src/examples/`, and one `src/models.ttl`, both opt-in and merged by the build into `site/aeco-examples.ttl`, described as a DCAT dataset and a VoID subset of the core, as the mappings are merged into `aeco-mappings.ttl`. The core files in `src/branches/` do not change.
- At most five examples per concept. All are shown; there is no "more" link.
- Kinds, from a short list the shapes can check: Specification, Reference, Pictures, Contract form, Government form, Data sheet, Job description, Clause, Sample document.
- Anyone proposes an example by issue or pull request; a maintainer approves, as for mappings. Each example records when it was added or checked (`dct:modified`).
- A concept with no examples has no file and no triple. The page says "No examples yet" with a "Suggest one" link to a prefilled GitHub issue. The precedent in every vocabulary site is to hide the block instead; that is a question on the review page.
- A model entry records creator, licence and source, and NOTICE.md gets a section listing every model that is not our own work.

### Sources of examples and their terms

Terms pages were read on 16 December 2026; the quoted clauses and the fetch log are in the shared note. "Link" is a plain link from the page; "Quote" a line or a title; "Copy" means mirroring the document or data in the repository.

| Source | What it offers | Link | Quote | Copy | Terms as read |
|---|---|---|---|---|---|
| AIA Contract Documents (A101, A201) | the standard US forms | yes | the title | no | Copying "the text of any AIA Contract Document, in whole or in part" is forbidden; the free samples are locked. https://www.aiacontracts.com/terms-of-use |
| ConsensusDocs | the contractor-led forms | **no** | no | no | "You may not link to or frame the ConsensusDocs website"; reproduction and distribution prohibited. https://www.consensusdocs.org/terms-of-use/. Left out of the mocks |
| EJCDC | the engineering forms | yes | the title | no | "Unauthorized use, reproduction, or distribution ... is strictly prohibited." https://ejcdc.org/terms-and-conditions/ |
| US federal forms and texts: GSA forms (SF 1442), USACE ENG Form 4025-R in UFGS 01 33 00, UFGS, OSHA 29 CFR 1926, eCFR | solicitation, submittal and change forms; guide specifications; the rules | yes | yes | yes | Public domain under 17 USC 105; GSA: "Most material on our site is free of copyright." https://www.gsa.gov/website-information/website-policies. The eCFR and the USACE forms index refuse automated fetches |
| State DOT forms | state RFI and change forms | yes | varies | varies | Caltrans says its material is "considered in the public domain"; WSDOT claims copyright; TxDOT shows no notice. Check each state |
| ICC International Building Code | code clauses | yes, to the free viewer | a short clause, with fair-use risk | no | Licences exclude "downloading, copying, distribution, or display of E-Content". https://iccsafe.org/about/terms-of-use/. Case law: ASTM v. Public.Resource.Org (D.C. Cir. 2023) found non-commercial posting of standards incorporated by reference to be fair use; ASTM v. UpCodes (3d Cir., 7 April 2026) affirmed the denial of an injunction; ICC v. UpCodes awaits trial; the Pro Codes Act is pending. Source: CRS report R47656, 19 October 2026 |
| O*NET | occupation descriptions for roles | yes | yes | yes | CC BY 4.0 with a mandatory credit line and the trademark notice. https://www.onetcenter.org/license_db.html |
| BLS Occupational Outlook Handbook | job descriptions | yes | yes | yes | "everything that we publish ... is in the public domain". https://www.bls.gov/bls/linksite.htm |
| Manufacturer data sheets (USG read as the example) | product data for equipment and products | yes | the title | no | "You may not use, copy, reproduce, sell, republish ..." |
| ENERGY STAR product data | certified product lists per category | yes | yes | yes | EPA data, public domain by default; an open data API. https://data.energystar.gov/ |
| EU EPREL | product labels and data sheets | yes | facts | uncertain | The Commission's content is CC BY 4.0; the product data belongs to the suppliers |
| ASHRAE, AHRI directory | standards; certified equipment ratings | yes | the title | no | AHRI: download from the public site "not permitted". https://ahrinet.org/certification/license-ahri-directory-data. ASHRAE refused the fetch |
| UL Product iQ | certifications | **no** | no | no | "You agree not to "link," "frame" or "mirror" the Sites"; harvesting prohibited. https://ul.com/resources/prospectorproduct-iq-service-terms |
| Wikipedia | an article | yes | yes, with the link | text CC BY-SA only; keep it outside | "Images on Wikipedia are not always covered by the same license as article text." |
| Wikimedia Commons, Wikidata | pictures; an item with a description | yes | yes | per file; Wikidata yes | Commons per file; Wikidata "available under the Creative Commons CC0 License". https://commons.wikimedia.org/wiki/Commons:Reusing_content_outside_Wikimedia |

What this means for the block: contract and code concepts get links with titles and nothing more; roles can carry a quoted line from O*NET or the BLS; products and equipment link to a manufacturer page and can carry open data from ENERGY STAR; pictures come from Commons with the file's own licence. Two sources forbid even a link and stay out: ConsensusDocs and UL Product iQ.

## 4. The four layouts

All four are built from the same content and the same CSS (`docs/research/concept-page/shared/base.css`, copied from the explorer's style rules), by one script, `docs/research/concept-page/make_mocks.py`, from the built explorer data. Each is shown on Beam (aeco-01008), Owner-contractor agreement (aeco-00140) and Design review (aeco-00199). `compare.html` shows the four side by side at half size or at phone width.

| Option | Shape | The 3D block | The examples block | Tie to the map | Cost |
|---|---|---|---|---|---|
| A, the panel as a page | One 44 rem column in the side panel's order | A figure under the definition | A ruled list near the end | A button in the header and links on the path | Lowest; it is the panel |
| B, entry with a sidebar | Article on the left, a sticky rail of facts and a contents list on the right | A figure under the definition | Cards, two or three across | Button in the header and in the rail | Low |
| C, picture first | A split hero: words left, picture right; then wide bands | The hero itself, 7:5 | A shelf of specimens: stylised sheets, nothing copied | Button in the header; the path as an eyebrow | Highest; most pages have no picture |
| D, where it sits | A still icicle of the path across the top, then text left and "In the world" right, then the family in columns | A small figure in the world box | A ruled list in the world box | The strip itself: one click opens the map there | Medium; a second drawing of the map to keep in step |

What they share, so the choice is about layout only:

- The words of the explorer's panel: Broader, Narrower, Related, Same concept in other standards, Data, 5W1H tags, Applies under. One new label, "Beside it", for the siblings, which the panel does not show.
- The Data block with Turtle, JSON-LD and the proposed sidecar Turtle, plus links to the concept's own `.ttl` and `.jsonld` files.
- The static drawing first and the viewer on a button; no viewer markup on pages without a model.
- The phone layout at 900 px and below, with 44 px targets.
- No search index: the search box posts to the explorer. A page-local search would need the whole index on every page.

Things measured on the mocks: a page is 50 to 60 KB of HTML, of which the embedded placeholder GLB is 4 KB (the mock embeds it so the file works from disk; the site would link it). The Beam page loads no script until "Open in 3D" is pressed, then one 289 KB module from jsDelivr.

## Open questions for the founder

These are on the review page with Accept, Decline and Clarify:

1. Which of the four layouts.
2. The viewer loads only on request, with a drawing first.
3. The first models are our own primitives, with Poly Haven and buildingSMART files as the open sources; no commercial portals.
4. Which concepts get a model first: about 40, the common elements, products, equipment and spaces.
5. Examples are links, never copies.
6. At most five examples per concept, curated by pull request and maintainer approval.
7. An empty page says "No examples yet" with a link to suggest one, rather than hiding the block.
8. The data lives in `src/models.ttl` and `src/examples/`, opt-in, with `skos:example` and `schema:3DModel`.
9. Keep "Beside it", the siblings.

Not on the review page, for later:

- The w3id redirect must change from `#code` to the page, as ADR 0001 says. Built: the pages sit at `c/<code>.html` with `.ttl` and `.jsonld` beside them; the rules to submit are in `docs/w3id-redirect.md`.
- Whether a page carries `DefinedTerm` JSON-LD for search engines, and Open Graph tags with the poster image.
- Whether the explorer's side panel should link to the concept page ("Open this page") and share the same drawing.
- Whether a GLB counts as data (CC BY 4.0, under `src/`) or as site output (under `site/`), and how `NOTICE.md` lists third-party models.

## What is in the folder

- `docs/research/concept-page/review.html`: the review page. Answers are kept in the browser; "Copy answers" produces a text to paste into the chat.
- `docs/research/concept-page/compare.html`: the four options side by side as pictures of the top of each page, with a concept switch; a "Live pages" switch puts the real pages in frames where the viewer allows it.
- `docs/research/concept-page/shots/`: twelve screenshots, one per option and concept, taken at 1280 px wide. The review page shows them under each option.
- `docs/research/concept-page/{a,b,c,d}/aeco-01008.html`, `aeco-00140.html`, `aeco-00199.html`: the twelve mocks.
- `docs/research/concept-page/shared/`: `base.css` (the explorer's rules), one small CSS file per option, and `beam.glb`, the placeholder model.
- `docs/research/concept-page/make_mocks.py`: writes the twelve pages from `site/explorer-data.json` and `site/explorer-turtle.json`. Run the site build first. The script also writes the placeholder model's line drawing and the still map strip, so the build script could reuse both.
