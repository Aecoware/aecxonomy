# The taxonomy is published without 3D models, drawings or examples

ADR 0003 gave the concept page two blocks, a 3D model and a list of examples, and ADR 0004 built the models from named parts. The founder reviewed the result before the public release and rejected it: many of the generated models, drawings and examples were unnecessary, and their quality was too low to stand beside the concepts. So all of them come out, and the effort starts over later, from a new decision.

What goes: the models with their drawings and part descriptions, the scripts that made them, the 3D viewer, the example files, the two blocks on the concept page and the `aeco-examples.ttl` download. The empty Examples block with its "Suggest one" link goes too, since it asks the public for something the project does not take yet.

What stays: the concept pages, the per-concept Turtle and JSON-LD files, the sitemap and the explorer. The concepts, codes, related links and mappings never depended on the models or the examples, and they do not change.

## Considered options

- **Keep the machinery and remove only the content.** Rejected: about 7,000 lines of model builders and a viewer would stay with nothing to show, and a new start may not want the same design.
- **Hide the blocks and keep the files.** Rejected: the repository is public, so the files would still be published.
- **Rewrite the history.** Rejected: the old work stays readable in the git history (pull requests 32, 34 to 41), where a new start can take from it.

## Consequences

- None of this was in a release. Version 0.2.0 has no models and no examples, so no released file is withdrawn. The addresses under `models/` and `aeco-examples.ttl` were live for a short time and now return the 404 page.
- IRIs such as `https://w3id.org/aeco/model-01008` and `https://w3id.org/aeco/example-01008-1` are retired. A new start must not give them a different meaning.
