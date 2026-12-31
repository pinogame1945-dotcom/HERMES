# HERMES actual photographs — batch 1 (2026-12-31)

67 actual JPEG thumbnails for 67 guide resource IDs across 26 prefectures (51 national-park drafts and 16 Tourism Agency commentary candidates). All files were downloaded from Wikimedia Commons, JPEG-decoded, checked against the subject metadata and visually reviewed in contact sheets. Two better-matched photos were selected for Lake Akan and Cape Irozaki. No AI-generated substitutes.

- 96 initial target resources considered, including ten previous photo metadata candidates. 29 are held separately (missing usable photograph, maps, unclear place or license/author metadata, duplicated lead photo). This is not the entire 653-guide set.
- Candidate method: exact selected Japanese Wikipedia subject page and its free lead image, or a prior known Commons file; follow redirects, then retrieve Commons imageinfo, explicit CC BY/CC BY-SA license, author/attribution, source page, revision, original SHA-1 and thumbnail URL. Reject explicit restrictions and suspicious rights-review flags. Targeted alternate search for the two replacements. Original Commons file SHA-1 is not the thumbnail checksum.
- Store the downloaded thumbnail bytes unchanged, with SHA-256, byte count and dimensions. No local photo crop or generated content. The asset directory contains the [per-image credit table](../data/media/tourism-photo-v1/README.md), [metadata](../data/media/tourism-photo-v1/manifest.json) and [unselected targets](../data/media/tourism-photo-v1/holds.json). Every image has its individual license and credit, separate from software license.
- The selected licenses permit commercial use subject to their terms; preserve attribution, source link and license. ShareAlike applies to adaptations where applicable. See [Commons reuse guidance](https://commons.wikimedia.org/wiki/Commons:Reusing_content_outside_Wikimedia). Commons data and visual review are not a guarantee of all rights; check any specific third-party restriction discovered before visitor-site release.
- Photos represent the photographed scene/date, not current access, opening status, or season. All original data, draft text and hold queues remain intact.
- Website: optional local preview flag attaches the 67 photos to the corresponding guide pages, with author, requested attribution, source page and license shown beneath the image. No site deployment; all preview pages remain noindex. No map pins added.

```sh
python scripts/build_tourism_site_preview_v1.py --photos --out /tmp/hermes-photo-preview
python scripts/test_tourism_site_preview_v1.py /tmp/hermes-photo-preview
```

Verified JPEG decoding and SHA-256 per image, 67 unique photo and resource IDs, 653 guide detail pages and 67 photo references/credit blocks in generated HTML. Actual browser render remains untested in the local environment. The preview flag is optional, and generated HTML is excluded from the repository.
