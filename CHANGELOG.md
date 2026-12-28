# Changelog

All notable changes to the Aecoware Open Taxonomy are listed here. The format follows Keep a Changelog (https://keepachangelog.com), and versions follow Semantic Versioning (https://semver.org).

## [Unreleased]

### Added

- A page for each concept, `c/<code>.html`, built by `scripts/build_site.py`: a reference entry with the article on the left and a rail of facts on the right, as ADR 0003 records. It holds the US and UK labels, the definition, the synonyms, the code and IRI, the broader, beside and narrower concepts, the 5W1H tags, the standard sets, the related concepts, the links to outside standards, and the Turtle and JSON-LD. The explorer's side panel links to the page, the page links back into the map, and a search on the page opens the explorer with the results. A sitemap lists every page. Beside each page sit the same concept as a Turtle file and a JSON-LD file, `c/<code>.ttl` and `c/<code>.jsonld`, and the page's head carries the concept as JSON-LD with `rel="alternate"` links to both files, so a tool or an agent that follows an IRI gets the concept without the explorer.
- 3D models of physical concepts, from the opt-in file `src/models.ttl`: a page opens with a drawing and loads the viewer and the model only on Open in 3D. 47 concepts have one, from the beam, the column and the pile cap to the curtain wall, the bridge pier, the tower crane and the structural bolt. `scripts/make_models.py` builds every model and its drawing from primitives, so no outside model is used.
- Examples, from the opt-in folder `src/examples/`: links to outside works that show a concept, with their titles, makers and terms, at most five per concept. Beam and Owner-contractor agreement have three each.
- Parent links can say "kind of" (`iso-thes:broaderGeneric`) or "part of" (`iso-thes:broaderPartitive`), from the ISO 25964 vocabulary, beside `skos:broader`. The main parts of a concept are in `src/parts.tsv` and `src/parts.ttl`, with three properties: `aeco:requiredPart`, `aeco:alternativePart` and `aeco:optionalPart`. Checks keep the marks and the lists in agreement, and the concept page and the side panel of the map show kinds, parts and other wholes apart. On the map, a concept that has both shows them in two sections, Kinds and Parts, which are not concepts and are not counted. ADR 0006 records the rules. Superstructure is the pilot; the rest of the tree is not marked yet.
- Five concepts: Steel-framed superstructure (`aeco-01119`), Cast-in-place concrete-framed superstructure (`aeco-01120`), Mass timber superstructure (`aeco-01121`), Load-bearing masonry superstructure (`aeco-01122`) and Moment frame (`aeco-01123`).
- An ARIA tree beside the map, for keyboard and screen-reader users. It mirrors the map's focus and its children, takes keyboard focus from the Tab key, and drives the map: Up and Down move and select, Home and End jump, Right or Enter zooms in, Left and Escape go up. While it has focus the map draws a focus ring around the active concept. Each zoom is announced once, and the canvas is hidden from assistive technology. This finishes #12, and with it #13 and #14.

### Changed

- The main page and the concept pages share one application-like look, with a search field on every page. D3, the territory libraries and the fonts are now files of the site. A page without examples no longer shows an empty block. ADR 0007 records this.
- Load-bearing wall (`aeco-01010`) moved from Structural frame to Superstructure, because a building with load-bearing walls can have no frame. The definition of Structural frame now names columns and beams only.
- "moment frame" is now its own concept, and no longer a synonym of Lateral force-resisting system.
- The three scope notes that named MasterFormat or UniFormat no longer do.

### Removed

- The limit on levels: `aeco:depthLimit` and its check.

## [0.2.0] - 2026-12-16

1,118 concepts in 16 branches, with 2,288 synonyms, 378 related links, 854 links to outside standards and 23 links by name.

### Added

- The explorer draws its map on a canvas and opens on an icicle. A Map switch gives a sunburst and a territory map. Every map type has full screen, and zooms with a touchpad pinch or Ctrl and the wheel. The explorer loads its data from separate files, so the page itself stays small.
- The Kinds view in the explorer, marked draft: six kinds of thing aligned to the IFC kernel, such as Actor, Physical object and Process. The kinds are not part of the published data yet.
- Sharing metadata on the explorer page: Open Graph and Twitter cards with a preview image, a canonical address, schema.org Dataset data, `robots.txt`, a sitemap and a 404 page.
- `SECURITY.md`, Dependabot for the Actions and Python dependencies, and a Subresource Integrity hash on the D3 script.
- The Actions branch (`aeco-01074`): 37 actions in 5 groups, such as Submit, Review, Approve, Return, Close and Share. A record of work names one action and the thing it acts on.
- `aeco:actionType` and `aeco:actsOn`: the 25 activity concepts, such as Approve change order, point to their action and the thing it acts on.
- Mechanical completion (`aeco-01117`) and Punch item (`aeco-01118`, "Snag" in UK English).
- `scripts/field-words.tsv` and its check: 49 field words, each with the concepts it must find. Three known gaps (clash, MEP, IFC) warn until they are fixed.
- Checks for deprecated concepts: the replacement must exist and must not be deprecated itself.

### Changed

- Codes are permanent from v0.1.0, not from v1.0.0. A code never changes its meaning, and a concept is never deleted.
- "completion" is now a hidden label on Substantial, Final and Mechanical completion. Substantial completion has the UK label "Practical completion".
- "look-ahead" and "3-week look-ahead" find Look-ahead schedule. "3-week look-ahead" moved there from Look-ahead planning.
- "CE" and "change event" find Potential change order.
- "CO" and "PM" are hidden labels on each of their two candidates, so neither candidate ranks first.
- "submittal" finds Submittals.
- The frame-time tests of the explorer run in their own CI job, which does not block a merge. The budget, 16.7 ms a frame with the CPU slowed 4x, is unchanged and still enforced locally.

### Known gaps

- 93 concepts have no UK English label yet: 59 shared concepts and 34 that apply only under US standard sets.
- 606 concepts have no link to an outside standard yet.
- Three field words, "clash", "MEP" and "IFC", still find the wrong concepts. The check warns on them.

## [0.1.0] - 2026-11-01

First public draft.

### Added

- 1,073 concepts in 15 branches, with definitions, US English labels, UK English labels where the term differs, and 2,238 synonyms
- 5W1H routing tags on every concept, with one primary tag, and [docs/5w1h.md](docs/5w1h.md): why the taxonomy uses them, how an agent can route a question with them, and where the six questions come from
- Standard sets: Shared, AIA, ConsensusDocs, DBIA, EJCDC, ICC International Codes, NFPA, OSHA 1926 and ADA
- 378 related links, including the links between elements and products
- Hidden labels for plain words that fit several concepts, such as "wall" and "door"
- Opt-in links to IFC 4.3, BOT, Brick, RealEstateCore, Uniclass 2015 and Wikidata (854 links), and to ISO 12006-2 and the RIBA Plan of Work by name only (23 links)
- SHACL shapes and a check script
- The explorer, with map and column layouts and Branches and 5W1H views

### Known gaps

- 59 shared concepts have no UK English label yet.
- 549 concepts have no link to an outside standard yet.
