# Changelog

## Page settings capability 1.0 (Draft) - 2026-12-05

- Added the [page settings 1.0 contract](profiles/browser-0.4/extensions/page-settings-1.0/CONTRACT.md)
  for `RLAB-PAGE-0.4`: capability `com.ratehighway.rlab.page-settings`,
  declared under that `extensions` key. Closed declaration and host
  advertisement schemas, up to 32 boolean, integer, number, option and
  ordered option-list fields, an exact 8,192-byte cap on each stored record
  (personal choices, site defaults, starting values), a 65,536-byte ceiling
  for the merged effective view in `hydrate`/`ack`, a canonical
  SHA-256 digest, negotiation outcomes and host/page messages on the existing
  bridge envelope.
- `tools/rlab.py validate` checks a declaration with the new
  `tools/page_settings.py` (codes RL020 to RL026) and reports its digest and
  launch outcome. It accepts `--settings-host` for an advertisement; without
  one the capability is unavailable. Pages without a declaration give the
  same result as before. The 0.4 manifest and host schemas are unchanged.
- Sequence checks apply in both directions: a page refuses a host reply that
  repeats or goes back in the host's sequence (`settings.session-mismatch`).
  Malformed `personalKeys`, refusal fields and text that is not valid Unicode
  are refused with `settings.malformed` (messages) or RL020 (declarations),
  never an unhandled error. `version` and `required` are checked for every
  declaration before an unfamiliar major is treated as optional.
- Synthetic fixtures and tests in `profiles/browser-0.4/fixtures/page-settings/`
  and `tests/test_page_settings.py`. No host advertises the capability.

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
