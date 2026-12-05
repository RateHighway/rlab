# RevenueLab Page Package Standard, Browser Profile 0.5

**Draft Standard 0.5, in development | 2026-12-05 | Profile `RLAB-PAGE-0.5`**

No host supports 0.5 yet. RevenueLab.build, RateHighway's builder hosting,
accepts only `RLAB-PAGE-0.4` pages; a change to 0.5 there needs a separate
release approval and moves every tester page to 0.5 (one current version).
`RLAB-PAGE-0.4` and `RLAB-PAGE-READONLY-0.2` are unchanged and stay valid
profiles. `RLAB-DECLARATIVE-DESIGN-0.3` is a separate design-only profile.

0.5 is 0.4 plus one essential top-level manifest field, `pageSettings`: the
display choices a host may remember for each signed-in viewer. It is a new
profile, not a 0.4 extension, because 0.4 treats `extensions` as nonessential
metadata that a host may ignore. A 0.4 checker or host refuses every 0.5 page.

MUST and MUST NOT are requirements of this draft. SHOULD allows a documented
equivalent control.

## 1. What 0.5 is for

Use 0.5 for a browser page whose viewers' **display choices are remembered
by the host** (`pageSettings`). It keeps everything 0.4 allows, including
saving Utilization 4 location group and car group changes. A page that needs
neither saved settings nor 0.5 hosts should stay on the profile its host
accepts today (0.4 on RevenueLab.build).

## 2. Everything is as in 0.2 except these items

The container, archive safety rules, size limits, delivery modes, lifecycle,
context keys, bridge messages, isolation and gateway rules are those of the
[0.2 standard](../../browser-readonly-0.2/docs/RLAB-PAGE-STANDARD.md) and the
[0.2 host guide](../../browser-readonly-0.2/docs/HOST-INTEGRATION-GUIDE.md).
The differences:

| # | Item | 0.5 rule |
| --- | --- | --- |
| 1 | Identity | `standard` `rlab.page`, `standardVersion` `"0.5"`, `profile` `RLAB-PAGE-0.5`, `$schema` and schema `$id` `https://revenuelab.ratehighway.com/schemas/rlab-page/0.5/schema.json` |
| 2 | Host API | `0.5.0`. A 0.5 page declares `hostApi` `minimum` `0.5.0`, `maximumExclusive` `0.6.0`. Bridge messages are unchanged, including the envelope's `protocolVersion` `"0.2"`. The session's `grantedPermissions` may hold `utilization.manage` |
| 3 | `preview` | Required top-level object with a mockup and a thumbnail. Replaces the 0.2 extension key `com.ratehighway.rlab.preview` |
| 4 | `utilization.manage` | New permission. Lets the page ask the host's utilization service to create, update and delete location groups and car groups, and to undo a change. Nothing else |
| 5 | Host duties for a write | Section 5, inherited from 0.4 unchanged |
| 6 | Page duties for a write | Section 6, inherited from 0.4 unchanged |
| 7 | Not in 0.5 | Section 7 |
| 8 | `pageSettings` (page) | Optional, essential top-level declaration of saved display settings. [Page settings 1.0 contract](../extensions/page-settings-1.0/CONTRACT.md) |
| 9 | `pageSettings` (host) | Optional typed field of the host capability document: `status` `supported` or `unavailable`. Absent means unavailable |
| 10 | `extensions` | Still nonessential metadata a host may ignore. A settings key there declares nothing |

The machine-readable contract is
[`schemas/rlab-page-manifest-0.5.schema.json`](../schemas/rlab-page-manifest-0.5.schema.json),
[`schemas/rlab-host-0.5.schema.json`](../schemas/rlab-host-0.5.schema.json), and for
the two `pageSettings` values
[`page-settings-declaration-1.0.schema.json`](../schemas/page-settings-declaration-1.0.schema.json) and
[`page-settings-host-1.0.schema.json`](../schemas/page-settings-host-1.0.schema.json).
All stay closed: unknown fields are refused.

## 3. Preview images

```json
"preview": {
  "mockup": {"path": "app/assets/preview/mockup.png", "width": 1600, "height": 900,
             "alt": "Car group manager for sample Location AAA listing four car groups, sample data."},
  "thumbnail": {"path": "app/assets/preview/thumbnail.png", "width": 640, "height": 360,
                "alt": "Four sample car groups for Location AAA with their car classes."}
}
```

- `path` MUST be exactly `app/assets/preview/mockup.png` or `.webp`, and
  `app/assets/preview/thumbnail.png` or `.webp`.
- The file MUST be in the package, MUST be a real PNG or WebP matching its
  extension, and MUST be exactly 1600 x 900 (mockup) or 640 x 360 (thumbnail).
- The mockup MUST be at most 1,000,000 bytes; the thumbnail at most 200,000.
- `alt` MUST be 1 to 150 characters.
- Content rules are those of [page preview images](../../../docs/preview-images.md):
  captured from the real page with synthetic data, page area only, no added
  logos. A preview MUST NOT be drawn or generated.

The images are untrusted page content. They grant nothing and are not evidence
that the page works.

## 4. The `utilization.manage` permission

A page that requests `utilization.manage`:

- MUST also request `utilization.read` (checker code RL017);
- MUST declare at least one service with `"required": true` (RL018), the
  utilization service its changes go through;
- if it lists `utilization.manage` in `required`, MUST also list it in
  `requested` (RL006, the 0.2 rule).

Requesting the permission is a request, not a grant. A host MUST NOT send
`utilization.manage` in a session for a 0.2 page.

## 5. What a host MUST do for a write

For every change a page asks for, the host:

1. MUST decide, per viewer and per request, whether this viewer may change
   data here. A launch grant is not enough on its own.
2. MUST check that its own service grant for this page allows changes, not
   only reads.
3. MUST apply the change immediately or refuse it. A refusal carries a stable
   code, a plain-language message and a next step the page can show unchanged.
4. MUST record who made the change, when, the exact before and after, and how
   to reverse it.
5. MUST offer undo of a recorded change.

A host MAY add its own confirmation step before applying a change.
RevenueLab.build does not: the page saves directly, and every change is logged
and can be undone. A host MUST NOT let a page widen its access: the effective
access is the intersection of the page's request, the administrator's grant,
the viewer's rights and the host's policy, checked on every request.

## 6. What a page MUST do for a write

- MUST send one idempotency key per intended change, and reuse that key only
  to retry that same change.
- MUST show the service's message and next step unchanged.
- MUST NOT retry a refusal silently.
- MUST label sample data as sample.
- MUST NOT store the access token: memory only, never in storage, a URL, a log
  or analytics.

## 7. Not in 0.5

Any other write, rate changes, personal reservation data and server execution.
A page that needs any of these needs a later, separately versioned profile.

### Personal page settings and the write rules

Saved page settings are not a business-data write. `pageSettings` and the
settings messages never carry `utilization.manage`, and `utilization.manage`
authorizes only the group operations above. Sections 5 and 6 still govern
every group change a 0.5 page makes, exactly as in 0.4. A settings save
changes only the signed-in viewer's own display choices for this page
instance, inside the site and organization of the authorized launch; the host
takes viewer, site and organization from the launch, never from the page. See
the [page settings 1.0 contract](../extensions/page-settings-1.0/CONTRACT.md)
and the [builder walkthrough](../../../docs/page-settings.md).

## 8. The service contract is separate

The standard names the permission and the duties. The HTTP routes, request and
response shapes of a utilization service belong to that service's own versioned
contract, declared in `services` by `id` and version range. The RevenueLab.build
Utilization 4 service (`com.ratehighway.utilization4.query`) publishes its own
contract; its write routes are in development and not live.

## 9. Offline checker codes added in 0.5

| Code | Meaning |
| --- | --- |
| RL012 | The manifest has no `preview` field |
| RL013 | A declared preview file is not in the package |
| RL014 | A preview file is not a real PNG or WebP, or its content does not match its extension |
| RL015 | A preview file's pixel size is not exactly 1600 x 900 or 640 x 360 |
| RL016 | A preview file is too large on disk |
| RL017 | `utilization.manage` requested without `utilization.read` |
| RL018 | `utilization.manage` requested with no required service |

Codes RL001 to RL011 keep their 0.2 meaning. Every 0.5 error also carries a
`nextStep`. A passing report is `offline-passed`, never approval, admission or
certification.
