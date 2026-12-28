# A parent link says "kind of" or "part of", and a way to build something is a concept

Status: a pilot on Superstructure, for review. The rest of the tree follows only after that review.

The tree had one parent link, `skos:broader`, for two meanings. A roof structure sat under Superstructure the same way a kind of superstructure would, so a tool could conclude that a roof structure is a superstructure. All 21 concepts under Superstructure were parts, and none was marked as one.

## The rules

1. **Codes are fixed. The tree can move.** There is no limit on levels.
2. **The structure is our own.** It does not copy the order of another classification.
3. **Each parent link says "kind of" or "part of".** A concept can be a kind of one concept and a part of another, but never both of the same one. It sits in the tree under the concept it is a kind of. If there is none, it sits under its main whole. Its other wholes are extra links.
4. **A way to build something is a concept.** It has its own code, is a kind of the general concept, and has its own list of main parts.
5. **A concept earns its code** when people specify, buy, install, inspect or maintain it separately, or when a record of work must point to it.
6. **No new names that join a thing and a document or a step.** Existing names stay, and other names become synonyms.

## The data

`skos:broader` stays on every parent link, so a tool that reads only SKOS sees the same tree as before. Beside it, a checked link has one property of the ISO 25964 vocabulary: `iso-thes:broaderGeneric` for kind of, `iso-thes:broaderPartitive` for part of. A link with neither is not checked yet.

`src/parts.tsv` lists the main parts, and `python3 scripts/taxo.py parts` writes `src/parts.ttl` from it. Each row says how the whole needs the part:

| In the list | Property | Meaning |
|---|---|---|
| `always` | `aeco:requiredPart` | The whole always has this part. |
| `choice` | `aeco:alternativePart` | The whole has at least one of all its `choice` parts. |
| `design` | `aeco:optionalPart` | Some designs have this part and others do not. |

The list holds parts, not quantities, sizes or design rules.

`taxo.py check` blocks a change when a part mark has no row in the list, when one concept is both a kind and a part of the same concept, when a choice has only one part, when parts go round in a circle, or when an option drops a part its parent always has or does not settle or keep its parent's choice.

## Considered options

- **Keep `skos:broader` alone.** Rejected: a tool cannot tell a part from a kind.
- **Two trees, one of kinds and one of parts.** Rejected: people need one place to find a concept, and a concept page can show both links.
- **Our own properties for the two links.** Rejected: ISO 25964 has them already.
- **Options as a note on the parent.** Rejected: a record of work cannot point to a note, and the parts differ by option.

## Consequences

- Load-bearing wall moved from Structural frame to Superstructure. A masonry building can have load-bearing walls and no frame.
- Moment frame became a concept. Without it, "at least one of shear wall or brace" would be false for a building that resists wind with its frame.
- Until the rest of the tree is checked, an unmarked link says only that one concept is broader than the other.
