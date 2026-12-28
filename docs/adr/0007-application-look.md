# The site looks like an application, and hosts its own fonts and libraries

The map and the concept pages read as two different things: a warm, book-like page with a serif title, and a dense tool. Both now follow one plain look, close to a well-made application: white paper on a light grey ground, one ink, one typeface (Inter, with Geist Mono for codes), thin lines, 36 px controls and rounded frames.

- `site/tokens.css` holds the colours, type sizes, radii and spacing. `site/piece.css` holds the shared parts: buttons, switches, pills, frames, bars and tables. `site/concept.css`, `site/explorer.css` and `site/model.css` hold only what one page needs.
- Colour carries meaning only: the 5W1H tags and the state of a control. Branches do not get colours.
- The main page opens with one line on what the taxonomy is, a count, and a note that the text is drafted with AI tools and that no trade expert has read it yet.
- Every page has a search field that finds a concept as you type, from `search.json`.
- A concept page starts with the definition, then its kinds, then its parts under Always, Choice and Depends on the design, then where it belongs. This is the order of ADR 0006.
- D3, the three territory libraries and the two fonts are now files of the site. Only the 3D viewer still loads from another site, and only on a press. The licences sit beside the files.
- Addresses of the style and script files carry a hash of their content, so a browser never mixes an old style with a new page.

## What this changes in earlier decisions

ADR 0002 loads the territory libraries from jsDelivr. They now come from `site/vendor/`, still only when the territory map is chosen, and still with an integrity hash. ADR 0003 shows an empty examples block with a link to suggest one. A page without examples now has no such block, because almost every page had an empty one.

## Considered options

- **Keep the serif look.** Rejected: it suited an article, not a tool that people search, filter and copy from.
- **Restyle only the concept pages.** Rejected: people move between the map and the pages all the time.
