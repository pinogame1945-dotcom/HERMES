# TOURISM GUIDE v3 — national park direct-source draft completion

2026-12-31. Append-only editorial preparation. The 320 v2 direct Japanese source translation tasks are accounted for: 319 new English draft entries and one additional source-quality hold. Cumulative 613 drafts (34 national parks, 39 prefectures), 3 holds of 616 original text observations. This does not mean final English publication approval or 613 distinct physical destinations.

- New input: `data/editorial/tourism-guide-v3/national-park-drafts-batch03.tsv`. Draft titles and editorial English paraphrases, not verified official English names. Source observation IDs connect to original Japanese text hashes and source references in generated guide rows. Subject types distinguish places, facilities, areas, routes, themes and organizations.
- New hold: `national_park_spots:joshinetsu-kogen:PIN019` (清津峡): exact duplicate of PIN003 (大沼池) Japanese description, distinct original Japanese names; both source references and text SHA-256 are recorded in the hold layer. Do not translate the conflicting description.
- Previous two holds: Nikko PIN042 (address-only), Sanriku-fukko PIN021 (explicit third-party source). All three remain pending, not drafts.
- `alternate-source-review-candidates.tsv` is a separate research pointer list from public web search, not ingested or relied on for the drafts. Verify exact subject, current information and terms before using any alternate source.
- No changes to candidate membership, original data, identity, coordinate or rights decisions. No new photos, image binaries or website release; the ten prior photo metadata candidates remain separate. Individual publishing rights and visitor accessibility are pending.

## Rebuild

```sh
python scripts/build_tourism_guide_v1.py --version v3
```

The same script supports v1 and v2; default stays v1. Inputs are hash-checked and summarized; the v3 builder explicitly verifies the duplicate-text hold and distinct source names. Run with `--out` to a fresh directory and compare every artifact and summary byte-for-byte. Existing v2 guide rows and photo/link outputs must remain unchanged; exactly 320 work-queue rows should change. Older output directories are protected from cross-version overwrite.
