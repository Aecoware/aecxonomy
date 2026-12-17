# Examples

Outside works that show a concept: a contract form, a guide specification, a product sheet, photographs. One Turtle file per concept, named by its code. Opt-in, beside the core tree, like the mappings.

An example is a link. It holds the title of the work, who made it, its terms and one line on why it is there. The taxonomy never copies the work. At most five examples per concept; the build fails on a sixth. Each entry has a `dct:date`, the day it was last checked.

The concept points to the example with `skos:example`, and the example is a `schema:CreativeWork` that is `schema:about` the concept. The terms go in `dct:license` when the work is free to use (a public-domain US federal work, a Creative Commons licence) and in `dct:rights` as a sentence when the taxonomy may only link to it. Some publishers forbid even a link to their site (ConsensusDocs does); their works are not listed.

To suggest one, open an issue from the "Suggest one" link on a concept page, or send a pull request with the file.
