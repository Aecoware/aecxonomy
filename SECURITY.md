# Security

The Aecoware Open Taxonomy is open data and a static website. It runs no server and stores nothing about its visitors. The files that could carry a security problem are the explorer page (`site/`), the build and check scripts (`scripts/`) and the GitHub Actions workflows (`.github/workflows/`).

## Report a problem

Send a private report to roman@aecoware.com, or use the "Report a vulnerability" button on the Security tab of the repository if it is on. Do not open a public issue for a security problem.

Tell us what you found, where it is and how to see it. We answer within 7 days and say what we will do.

## What we support

Only the latest version on `main` and the published site get fixes. Older tags stay as they are.

## What is out of scope

- The content of the taxonomy itself: a wrong definition or link is a normal issue, not a security report.
- The outside services the site uses: GitHub Pages, w3id.org, the D3 script from cdnjs and the fonts from Google Fonts. Report problems in them to their owners.
