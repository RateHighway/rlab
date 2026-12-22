# Changelog

## Page settings 1.1.0: dynamic lists (Draft, unadvertised) - 2026-12-21

- Added the `dynamicList` field to [page settings](profiles/browser-0.5/extensions/page-settings-1.0/CONTRACT.md#8-dynamic-lists-contract-110-unadvertised)
  1.1.0: a viewer's ordered choice from an approved server-owned catalog.
  The page names the catalog by identifier only; no URL, query, tenant,
  member or resolver field exists. Values are `{"mode": "all"}` or
  `{"mode": "selected", "ids": [...]}`, 1 to 100 unique ids of at most 40
  ASCII characters. Static `enum` and `enumList` keep 32 options; the
  32-field, 8,192-byte and 65,536-byte limits are unchanged.
- One approved catalog, `com.ratehighway.utilization4.car-classes`, in
  [`catalogs/dynamic-list-catalogs-1.0.json`](profiles/browser-0.5/catalogs/dynamic-list-catalogs-1.0.json),
  marked `unadvertised`. An item is one SIPP code as the Utilization 4 scope
  returns it; patterns such as `*CAR` are refused.
- New package codes RL027 (unapproved catalog, or a dynamic list under
  1.0.x) and RL028 (required catalog not advertised). New runtime codes
  `settings.choice-unavailable`, `settings.cursor-invalid` and
  `settings.catalog-unavailable`. New catalog lookup messages with
  host-bound cursors. Optional `dynamicLists` in the host advertisement.
- SDK: `createCatalogReader`, `selection` helpers and the saved/effective
  value forms. Synthetic fixtures with 56 invented classes and tests.
- 1.0 declarations, their digests and bindings are unchanged. No host
  advertises dynamic lists.
- After independent review: a non-text id is refused with
  `settings.invalid-value` on every path; a dynamic list under a minor
  version above 1.1.0 is refused (RL024) and no binding names an unknown
  version (`binding_version`); cursor keys are host-side, at least 32 bytes
  and rotated per deployment; publisher defaults report `withheld: 0`; the
  SDK no longer reports a false conflict for an identical concurrent
  selection; the guide tells builders to save with `keepWithheld: true`
  when classes are withheld.
- Reader follow-up: the host catalog reply now names the declared `catalog`
  as well as its approved `catalogVersion`. The browser reader ignores a
  reply with another catalog or version, a non-text or out-of-rule id, a
  non-text label, more items than requested, an extra field or another
  request id, and keeps the request waiting. The SDK carries the approved
  catalog table (kept equal to the registry by a test) and checks saved and
  effective ids against it. A refusal with an unknown code is ignored.
- Re-review: the reader refuses, without sending, a `pageSize` that is not a
  whole number from 1 to 100, search text with control characters or `< >`,
  and a malformed cursor; it never accepts more than 100 items. Shared
  fixture `catalog-requests.json` drives the Node and Python tests.
- Contract wording: section 6 now lists the 4-dynamic-list limit (RL021),
  the unknown-minor refusal (RL024) and which message carries which runtime
  code. Section 8.4 states every lookup and reply limit as the code applies
  it, and separates a cursor of the wrong shape (`settings.malformed`) from
  one that fails to decode or verify (`settings.cursor-invalid`). The SDK
  counts label length in code points, like the reference.
- Lone surrogates: the SDK refuses, without sending, search text that the
  host could not encode as UTF-8, and ignores a reply or refusal whose
  label, id or text contains a lone surrogate, as the reference already
  did. The RL021 next step now names the 4-dynamic-list limit.

## RLAB-PAGE-0.5: saved personal page settings (Draft) - 2026-12-05

- Added [`profiles/browser-0.5/`](profiles/browser-0.5/README.md), Draft
  Standard 0.5, in development. It is the published 0.4 profile plus the
  essential top-level manifest field `pageSettings` (capability
  `com.ratehighway.rlab.page-settings`, [contract 1.0](profiles/browser-0.5/extensions/page-settings-1.0/CONTRACT.md))
  and the typed host-document field `pageSettings` with `status`
  `supported` or `unavailable` (absent means unavailable).
- A new profile, not a 0.4 extension: 0.4 treats `extensions` as
  nonessential metadata, so a 0.4 host could show a page that needs saved
  settings. Every 0.4 checker refuses a 0.5 manifest; the 0.5 tests and the
  repository check prove it with the published 0.4 checker.
- `tools/page_settings.py` (RL020 to RL026, RL007 for a malformed host field),
  closed declaration and host-field schemas, 8,192-byte stored-record and
  65,536-byte effective-view limits, a canonical digest, host/page messages
  with session and sequence checks in both directions, synthetic fixtures and
  `fixtures/page-settings/make_fleet_outlook_page.py`, which generates a real
  0.5 page carrying the declaration.
- Published 0.4 and 0.2 files are unchanged. No host supports 0.5;
  RevenueLab.build accepts only 0.4. The example host document says
  `unavailable`.

## Builder guidance for personal page settings - 2026-12-05

- Added a [Fleet Outlook worksheet](docs/page-settings.md) and documented the boundary of browser 0.4. The walkthrough distinguishes visit-only controls from a future versioned persistence capability. This documentation revision introduces no new manifest fields or permissions.

## RLAB-PAGE-0.4 host status corrected - 2026-11-29

- The 0.4 profile documents no longer say that no host supports 0.4.
  RevenueLab.build, RateHighway's builder hosting, accepts and shows
  `RLAB-PAGE-0.4` pages beside `RLAB-PAGE-READONLY-0.2` pages under central
  admission. No other host is known to support 0.4. The profile stays a
  Draft Standard in development; no schema or rule changes.

## Saved page prompt - 2026-11-21

- Added [Save the prompt that built the page](docs/page-prompt.md): a page's
  source ZIP SHOULD carry the prompt that produced it as a root
  `rlab-prompt.md` (UTF-8, at most 262,144 bytes). It is source only, never
  part of the `.rlab` package, and is not refused when missing. It applies to
  every profile; no manifest field or schema changes.
- The builder guide, agent quickstart and central registration policy name
  the file.

## Central admission for RLAB-PAGE-0.4 - 2026-11-20

- `RLAB-PAGE-0.4` pages can be registered and admitted for display under
  the same rules as `RLAB-PAGE-READONLY-0.2`: bundled delivery, the pinned
  profile checks, centrally retained package and source, and a reviewer's
  approval. Registration records may name the 0.4 profile and standard
  version, and `tools/validate_registered_page.py` checks 0.4 packages with
  the 0.4 checker.
- The bounded automatic approval rule is unchanged: it covers only read-only
  0.2 pages with `context.read`, no services and no network, so a page that can
  save data always waits for a central reviewer.

## RLAB-PAGE-0.4 browser profile, in development - 2026-11-19

- Added [`profiles/browser-0.4/`](profiles/browser-0.4/README.md), Draft
  Standard 0.4 (`RLAB-PAGE-0.4`, host API 0.4.0). It is the 0.2 browser page
  with a required top-level `preview` field (mockup 1600 x 900, thumbnail
  640 x 360, PNG or WebP) and the `utilization.manage` permission for
  Utilization 4 location group and car group changes and their undo, nothing
  else. The standard states what a host and a page must do for each write.
- New closed manifest and host schemas, a 0.4 checker (codes RL012 to RL018,
  and a `nextStep` on every error), tests, and the synthetic Car Group Manager
  example with preview images captured from the page.
- `RLAB-PAGE-READONLY-0.2` is byte-for-byte unchanged and stays supported. No
  host supports 0.4 yet. Release builds still package only the 0.2 and 0.3
  examples.

## Page preview images - 2026-11-19

- Added [page preview images](docs/preview-images.md): a mockup
  (1600 x 900) and a thumbnail (640 x 360) under `app/assets/preview/`,
  declared in `extensions` under `com.ratehighway.rlab.preview` with exact
  sizes and alt text, captured from the real page with synthetic data.
- Recommended for every `RLAB-PAGE-READONLY-0.2` page and planned to be
  required in the next browser page profile. The 0.2 schema, the reference
  validator and every existing page are unchanged; no checker refuses a page
  without preview images.

## RevenueLab.build upload guide - 2026-11-17

- Explained the one-ZIP builder upload in the creation, getting-started and
  agent guides, including compiled files, source retention, limits and the
  builder's file-selection step.
- Kept this workflow specific to RevenueLab.build. Profile contracts,
  independent-host tooling, central retention and admission policy are
  unchanged. No host or service is deployed by these documentation edits.

## Central policy amendment - 2026-11-13

- `RLAB-CENTRAL-ADMISSION-1` now states that central reviewers may delegate
  routine approval to a policy workflow they control in the central archive,
  and records the first authorized rule: low-risk `development` display
  placements on a named RateHighway test host installation, for bundled
  `RLAB-PAGE-READONLY-0.2` pages that pass the checks and request only
  `context.read`, no services and no network destinations.
- A host still cannot permit or approve its own records. The policy
  identifier, record schemas, admission checker, lease limit and refresh
  limit are unchanged. No workflow or host is deployed by this text.

## Public repository maintenance - 2026-10-31

- Removed internal maintenance and infrastructure records from the public
  source tree and navigation; retained technical and contributor guidance.
- Limited release source ZIPs to the declared public root files and source
  directories. Local root notes and working directories are excluded.

## 0.2.0 - Central registration and host admission

- Required `RLAB-CENTRAL-ADMISSION-1` for official host admission, with centrally
  archived page packages/source and leased host placement records.
- Registration/deployment schemas, an authoritative-head admission checker and
  offline central-repository audit. Existing structural checks explicitly
  report that central admission was not performed.
- Per-page source archives in release builds. Existing page profile IDs,
  closed manifest grammars and 0.1.1 reference package versions are preserved.
- Public implementation rights remain Apache-2.0; host operation under the
  official central policy now requires registration. No runtime host is added.

## 0.1.0 - Initial public source snapshot

- Public technical source for the Draft 0.2 read-only browser profile and
  Draft 0.3 declarative design profile.
- Independent host, builder, extension and agent guides.
- Apache-2.0 technical material and newly licensed 0.1.1 synthetic examples.
- Offline validators, packer, unit tests, catalog and fresh-output release
  builder. No production host, SDK or runtime service is included.

This is the repository source version, not a renumbering of either Draft
Standard. Source publication does not imply a numbered GitHub release or a
deployed host.
