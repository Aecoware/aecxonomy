# The w3id redirect for concept IRIs

Every concept has a permanent IRI, `https://w3id.org/aeco/<code>`. The w3id service redirects it with rules in the `aeco/.htaccess` file of the w3id repository (https://github.com/perma-id/w3id.org). Checked on 2026-12-16, the live rules send:

| Request | Goes to |
|---|---|
| `https://w3id.org/aeco/aeco-01008` | `https://aecoware.github.io/aecxonomy/#aeco-01008` (the explorer, with the concept selected) |
| the same, with `Accept: text/turtle` | `https://aecoware.github.io/aecxonomy/aeco.ttl` (the whole taxonomy, 744 KB) |
| the same, with `Accept: application/ld+json` | `https://aecoware.github.io/aecxonomy/aeco.jsonld` (the whole taxonomy) |
| `https://w3id.org/aeco/` | `https://aecoware.github.io/aecxonomy/` |

Since ADR 0003 the build writes three files for each concept under `site/c/`: the page, `aeco-01008.html`, and the same concept as `aeco-01008.ttl` and `aeco-01008.jsonld`. A tool that follows a concept IRI should get the one concept, not the whole taxonomy, and a browser should get the page, with the code in the path, where a tool cannot drop it.

## The rules to submit

Add these above the existing rules for the whole taxonomy, so a concept code is matched first. The rules for the bare namespace, `https://w3id.org/aeco/`, stay as they are.

```apache
# One concept: its Turtle, its JSON-LD, or its page.
RewriteCond %{HTTP_ACCEPT} text/turtle
RewriteRule ^(aeco-\d{5})$ https://aecoware.github.io/aecxonomy/c/$1.ttl [R=303,L]

RewriteCond %{HTTP_ACCEPT} application/ld\+json
RewriteRule ^(aeco-\d{5})$ https://aecoware.github.io/aecxonomy/c/$1.jsonld [R=303,L]

RewriteRule ^(aeco-\d{5})$ https://aecoware.github.io/aecxonomy/c/$1.html [R=303,L]
```

## Before and after the pull request

1. Merge and publish the build that writes `site/c/`, and check that `https://aecoware.github.io/aecxonomy/c/aeco-01008.html`, `.ttl` and `.jsonld` answer with 200. Until they do, the new rules would send every concept IRI to a 404.
2. Open the pull request on the w3id repository with the three rules. Done on 2026-12-17: https://github.com/perma-id/w3id.org/pull/7571, tested against a local Apache with w3id's own `tools/server` and clean under its checker.
3. After the merge, check the three requests from the table above again, and a code that does not exist, such as `aeco-99999`, which should end in the site's 404 page.

The models and examples of a concept (`src/models.ttl`, `src/examples/`) use IRIs under the same namespace, such as `https://w3id.org/aeco/model-01008` and `https://w3id.org/aeco/example-01008-1`. They do not match `aeco-\d{5}`, so they fall through to the rules for the whole taxonomy; they are described in `https://aecoware.github.io/aecxonomy/aeco-examples.ttl`. A rule for them can come later if anyone needs it.
