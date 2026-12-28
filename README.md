# Aecoware Open Taxonomy

[![Check](https://github.com/Aecoware/aecxonomy/actions/workflows/check.yml/badge.svg?branch=main)](https://github.com/Aecoware/aecxonomy/actions/workflows/check.yml)

An open SKOS taxonomy for architecture, engineering, construction and operations (AECO). It gives people and AI agents one shared set of terms for the built environment.

**Status:** draft v0.2.0. Codes are permanent from v0.1.0: a code never changes its meaning, and a concept is never deleted. Before v1.0.0, a concept can still move in the tree, and its labels and definition can still improve.

[Explore the taxonomy](https://aecoware.github.io/aecxonomy/) · [Cite it](CITATION.cff) · [Propose a change](CONTRIBUTING.md) · [Licence and credits](NOTICE.md)

## What is inside

| Item | Count |
|---|---|
| Concepts | 1,123 |
| Top branches | 16 |
| Synonyms (alternative labels) | 2,293 |
| Related links between concepts | 378 |
| 5W1H routing tags | 1 or 2 on every concept |
| Links to outside standards | 854, opt-in, plus 23 links by name only |

Each concept has:

- a stable code and IRI, for example `aeco-01008` (Beam) at `https://w3id.org/aeco/aeco-01008`
- a US English label, a UK English label where the term differs, and synonyms
- a definition of one or two short sentences
- one or two 5W1H tags (Who, What, Where, When, Why, How). The first tag is the primary tag.
- the standard sets it applies under, for example Shared or OSHA 1926
- a creation date and a change date

## The 16 branches

| Code | Branch | Concepts |
|---|---|---|
| aeco-00001 | Built assets | 70 |
| aeco-00002 | Spaces | 70 |
| aeco-00003 | Elements and systems | 142 |
| aeco-00004 | Work results | 94 |
| aeco-00005 | Processes and services | 90 |
| aeco-00006 | Phases | 24 |
| aeco-00007 | Roles and organizations | 55 |
| aeco-00008 | Information | 86 |
| aeco-00009 | Properties | 78 |
| aeco-00010 | Regulations and permits | 73 |
| aeco-00011 | Contracts and commercial | 62 |
| aeco-00012 | Requirements and decisions | 40 |
| aeco-00013 | Events and risks | 39 |
| aeco-00014 | Site and environment | 40 |
| aeco-00015 | Products and equipment | 117 |
| aeco-01074 | Actions | 43 |

Counts include the branch concept itself. Actions is outside the ISO 12006-2 groups, like Regulations and permits. Its code is higher because codes are given in order and never reused.

## Design rules

- **One concept, one place in the tree.** There is no limit on levels. The tree can change; codes cannot.
- **A parent link says "kind of" or "part of".** A moment frame is a kind of structural frame. A roof structure is a part of a superstructure. A concept can be a kind of one concept and a part of another, never both of the same one. It sits under the concept it is a kind of. If there is none, it sits under its main whole. Superstructure is the first area with these marks; the other parent links say only "broader" until they are checked. [ADR 0006](docs/adr/0006-kinds-and-parts.md) has the rules.
- **A way to build something is a concept with its own parts.** Mass timber superstructure is a kind of superstructure. `src/parts.tsv` lists the main parts of each whole, and says if the whole always has the part, has at least one of a group, or has it in some designs.
- **Codes are opaque, permanent and never reused.** A label can change. The code and its meaning stay. When a meaning must change, the old concept is deprecated (`owl:deprecated`), points to its replacement (`dct:isReplacedBy`) and stays in the files. Software that stores a code can trust it.
- **Plain definitions.** Definitions follow the writing rules of ASD-STE100 Simplified Technical English: short sentences, one meaning for each word, 25 words or fewer in a sentence.
- **Elements and products are two views of one item.** An element is a part in its place and what it does. A product is the same item as something you specify and buy. Related links join the two.
- **Plain words that fit many concepts are flagged.** Words such as "wall" or "door", and short forms such as "CO" or "PM", are hidden labels on each candidate concept. A search for them asks which concept you mean.
- **Field words are tested.** `scripts/field-words.tsv` lists words that people use on site and in project records, such as "completion", "look-ahead" and "PCO", with the concepts each one must find. The check fails when a word finds the wrong concepts. Known gaps are marked and only warn.
- **Actions are verbs that combine with things.** The Actions branch names steps in work, such as Submit, Approve and Close. A record of work names one action and the thing it acts on: Approve + Change order. An activity concept such as Approve change order (`aeco-00989`) points to both, with `aeco:actionType` and `aeco:actsOn`.
- **5W1H tags route questions, they do not build the tree.** An agent sorts a task question by the six tags, then follows only the concepts with the matching tag. [Why 5W1H](docs/5w1h.md) tells why we use the six questions, how an agent can route with them, and where they come from.
- **Every concept passes SHACL checks** before it goes into the files.

## Linked standards (opt-in)

The core taxonomy stands alone. Links to outside vocabularies sit in separate files, so you load them only when you need them. Each link is a SKOS mapping: `exactMatch`, `closeMatch`, `broadMatch` or `narrowMatch`.

| Standard | Published by | Links | What the link holds | File |
|---|---|---|---|---|
| IFC 4.3 | buildingSMART International | 156 | Class identifier | `src/mappings-ifc.ttl` |
| BOT | W3C Linked Building Data Community Group | 8 (6 of 7 classes) | Class IRI | `src/mappings-bot.ttl` |
| Brick | Brick Consortium | 62 | Class IRI | `src/mappings-brick.ttl` |
| RealEstateCore | RealEstateCore Consortium | 39 | Class IRI | `src/mappings-rec.ttl` |
| Uniclass 2015 | NBS | 210 | Code only, no title | `src/mappings-uniclass.ttl` |
| Wikidata | Wikimedia community | 379 | Item ID | `src/mappings-wikidata.ttl` |
| ISO 12006-2:2015 | ISO | 14 | Class name only | `src/mappings-iso-12006-2.tsv` |
| RIBA Plan of Work 2020 | RIBA | 9 (all 8 stages) | Stage number and name only | `src/mappings-riba-plan-of-work.tsv` |

The links are our own judgement of meaning, not official mappings from the publishers. [NOTICE.md](NOTICE.md) gives the licence of each source and what we take from it.

## Repository layout

```
docs/
  5w1h.md                    why the taxonomy uses the 5W1H tags
src/
  aeco-base.ttl              the concept scheme
  branches/*.ttl             the concepts, one file for each branch
  tags.ttl                   the 5W1H tags
  standard-sets.ttl          the standard sets (Shared, AIA, OSHA 1926 and others)
  related.ttl                related links between concepts
  mappings-<source>.ttl      opt-in links to outside standards
  mappings-<source>.tsv      the same links as tables, for review
  models.ttl, models/        opt-in 3D models of physical concepts, with their files, made by scripts/make_models.py
  examples/<code>.ttl        opt-in examples: links to outside works that show a concept
scripts/
  shapes.ttl                 the SHACL shapes
  field-words.tsv            field words and the concepts each one must find
  taxo.py                    the checks, and maintainer tools
  build_site.py              builds the explorer, the concept pages and the merged data files
  concept_page.py            renders one concept page
  make_models.py             builds the 3D models, their part descriptions and their line drawings
  blender/                   the few models with curved bodies, shaped in Blender 5.3.1 (make_models.py --blender)
site/
  template.html              the explorer source
  concept-template.html      the concept page source, with concept.css
tests/                       tests of the build and the explorer
```

`scripts/build_site.py` writes `site/index.html` (the explorer) and the two files it loads, `site/explorer-data.json` and `site/explorer-turtle.json`, and three files for each concept in `site/c/`: a page such as `site/c/aeco-01008.html`, and the same concept as `aeco-01008.ttl` and `aeco-01008.jsonld` for tools and agents, with a sitemap of the pages. It also writes `site/aeco.ttl` and `site/aeco.jsonld` (the core taxonomy in one file), `site/aeco-mappings.ttl` (all mappings to outside standards) and `site/aeco-examples.ttl` (the 3D models and the examples). GitHub Actions builds and publishes them on every change to `main`.

## The explorer

[The explorer](https://aecoware.github.io/aecxonomy/) shows the taxonomy as a map (an icicle, a sunburst or a territory map) or as columns, with search, 5W1H and standard filters, and each concept's Turtle and a SPARQL example. The map is drawn on a canvas, so a tree beside it, reached with the Tab key, gives keyboard and screen-reader users the same focus and the same moves. Four views arrange the same concepts:

- **Branches**: the core tree. Every concept has exactly one place.
- **Kinds** (draft): six kinds of thing aligned to the IFC kernel: Actor, Physical object, Resource, Process, Control and Property. Work results and Phases sit under two kinds. The kinds exist only in the explorer so far. The Turtle and SPARQL it shows for a kind are a proposal, not published data.
- **Kipling 5W1H**: each concept under every 5W1H tag it carries.
- **Standards**: each concept under every outside standard it links to, plus the concepts with no link yet.

Every concept also has its own page, such as [c/aeco-01008.html](https://aecoware.github.io/aecxonomy/c/aeco-01008.html): a reference entry with the definition, the labels, the concepts around it, the links to outside standards and the data, and, for a physical thing, a 3D model that loads on request. The side panel's Page link opens it, and its Open in the map button comes back.

## Use it

Load the core files with Python and rdflib, then ask a question with SPARQL:

```python
from glob import glob
from rdflib import Graph

g = Graph()
for path in ["src/aeco-base.ttl", "src/tags.ttl", "src/standard-sets.ttl",
             "src/related.ttl", *sorted(glob("src/branches/*.ttl"))]:
    g.parse(path)

# Every concept whose primary question is "Who"
query = """
PREFIX aeco: <https://w3id.org/aeco/>
PREFIX skos: <http://www.w3.org/2004/02/skos/core#>
SELECT ?concept ?label WHERE {
  ?concept aeco:primaryTag aeco:tag-who ;
           skos:prefLabel ?label .
  FILTER (lang(?label) = "en-US")
}
ORDER BY ?label
"""
for concept, label in g.query(query):
    print(concept, label)
```

Add `src/mappings-ifc.ttl` (or another mapping file) to the list when you want the links to that standard.

You can also take the whole core taxonomy as one file. The permanent address returns Turtle or JSON-LD when you ask for it:

```
curl -L -H "Accept: text/turtle" https://w3id.org/aeco/ -o aeco.ttl
curl -L -H "Accept: application/ld+json" https://w3id.org/aeco/ -o aeco.jsonld
curl -L https://w3id.org/aeco/mappings -o aeco-mappings.ttl
```

Run the checks:

```
pip install rdflib pyshacl
python3 scripts/taxo.py check
python3 scripts/build_site.py
```

Run the tests of the build and the explorer:

```
pip install -r tests/requirements.txt
python3 -m playwright install chromium
python3 -m pytest tests
```

## Versions

We use semantic versions. A minor version adds concepts or labels. A patch fixes wording. A major version deprecates concepts or changes the structure of the tree. No version changes the meaning of a code or deletes a concept: from v0.1.0, a concept that goes out of use stays in the files as deprecated, with a link to its replacement, and `scripts/taxo.py check` enforces this. See [CHANGELOG.md](CHANGELOG.md).

## Contributing

Proposals are welcome. Open an issue with the concept proposal form. A maintainer reviews each change before it goes in. See [CONTRIBUTING.md](CONTRIBUTING.md).

## Licence

- Taxonomy content (`src/`, documentation): [Creative Commons Attribution 4.0 International](LICENSE) (CC BY 4.0)
- Code (`scripts/`, `site/`): [Apache License 2.0](LICENSES/Apache-2.0.txt)
- Outside standards keep their own licences. See [NOTICE.md](NOTICE.md).

When you reuse the taxonomy, credit it like this:

> Aecoware Open Taxonomy v0.2.0, © 2026 Roman Makarov, Tomasz Pijanowski and Kamil Grecki, licensed under CC BY 4.0, https://w3id.org/aeco/

## Trademarks

Aecoware and the Aecoware logo are trademarks of the Aecoware founders. The licences above do not give rights to use them. You can say that your work is "based on the Aecoware Open Taxonomy". Do not suggest that Aecoware endorses your product or service.

## No warranty

The taxonomy is provided as is. It is not legal, engineering or professional advice, and it does not replace building codes, contracts or standards.

## Contact

roman@aecoware.com
