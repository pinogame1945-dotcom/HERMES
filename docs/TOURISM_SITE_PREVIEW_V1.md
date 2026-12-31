# HERMES local guide site preview v1

2026-12-31. Move from editorial batches to a usable website skeleton. This is a **local, not-for-publication preview**, not a deployed site.

- 653 distinct candidate resource IDs: 613 HERMES national-park English drafts and 40 conditionally reviewed Japan Tourism Agency original English commentary excerpts; 41 prefectures represented.
- 654 HTML pages (653 individual details and one searchable index); English and Japanese name search, prefecture and source filters, pagination. Original commentary titles are the source headings, not independently verified official place names.
- All 20,751 release-directory candidates and all existing holds remain untouched. The preview is a subset, not the entire directory.
- Source links are on each detail page; Ministry of the Environment draft adaptation notices and Japan Tourism Agency program notices are kept. The 40 excerpts are reproduced unchanged from the existing stored archive only when generating the local preview. No new source text or generated site output is committed.
- General publishing policy was checked against the [Tourism Agency terms](https://www.mlit.go.jp/tagengo-db/sitepolicy.html), [specific commentary notes](https://www.mlit.go.jp/tagengo-db/attention.html), and [Environment Ministry policy](https://www.env.go.jp/mail.html). General commercial reuse is conditional; source attribution and applicable rights limitations remain. No item-specific publication approvals were added. Do not add a deployment step before release decisions.
- No unverified photos or coordinates are displayed. Source addresses are identified as such, never converted into map pins. Preview pages carry noindex and are explicitly labelled unpublished; noindex alone is not access control.

## Build and test

Python 3 and Node.js (for the JavaScript test) are sufficient.

```sh
python scripts/build_tourism_site_preview_v1.py --out /tmp/hermes-local-preview
python scripts/test_tourism_site_preview_v1.py /tmp/hermes-local-preview
# Open /tmp/hermes-local-preview/index.html locally.
```

The output directory must be new and outside the repository. The preview uses relative local asset paths and has no external runtime dependencies. It includes a generated summary with input and HTML SHA-256 hashes. Do not commit the generated directory or serve it publicly.

Verified: 654 HTML hashes and noindex attributes, 613 draft texts/source links/editing notices, 40 exact excerpts/source links/program notices, search/filter/pagination/empty-state/detail-link behavior using Node with a minimal DOM stub, and byte-identical regeneration of two preview directories. No real browser or visual verification: the local Chromium executable was missing. Responsive CSS is implemented, but layout must be checked in a working browser before release.

## Next

Build real-photo coverage for the preview subset and extend content in batches. Keep the publication checks practical: validate applicable source terms, record source/credit, withhold genuinely ambiguous cases instead of blocking the whole project.
