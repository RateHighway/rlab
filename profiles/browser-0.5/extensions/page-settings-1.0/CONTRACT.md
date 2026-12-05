# Page settings capability 1.0 for RLAB-PAGE-0.5

**Status: Draft Standard, in development. No host supports this capability
yet.** Every host is treated as not offering it until its 0.5 capability
document says `"status": "supported"` (section 3). Until then, an optional
declaration runs with visit-only controls and a required declaration is
refused. RevenueLab.build accepts only `RLAB-PAGE-0.4` pages today; it does
not run 0.5 pages.

| Item | Value |
| --- | --- |
| Capability ID | `com.ratehighway.rlab.page-settings` (the only identifier) |
| Contract version | `1.0.0` |
| Profile | `RLAB-PAGE-0.5`. The published `RLAB-PAGE-0.4` profile is unchanged and has no saved settings |
| Where a page declares it | The top-level `pageSettings` field in `rlab-page.json` |
| Where a host offers it | The top-level `pageSettings` field in its 0.5 host capability document |
| Declaration schema | [`page-settings-declaration-1.0.schema.json`](../../schemas/page-settings-declaration-1.0.schema.json) |
| Host field schema | [`page-settings-host-1.0.schema.json`](../../schemas/page-settings-host-1.0.schema.json) |
| Synthetic page generator | [`make_fleet_outlook_page.py`](../../fixtures/page-settings/make_fleet_outlook_page.py) |
| Reference checks | [`tools/page_settings.py`](../../tools/page_settings.py), run by `tools/rlab.py validate` |
| Fixtures | [`fixtures/page-settings/`](../../fixtures/page-settings/) |
| Tests | [`tests/test_page_settings.py`](../../tests/test_page_settings.py) |

## 1. What it is and when to use it

A page lists the display choices a host may remember for each signed-in
viewer: for example, how many days ahead a fleet forecast shows. The host
stores the viewer's choices server-side and gives them back the next time,
on any device. A site publisher can set the starting view for everyone on
the site; a viewer's own choice overrides it.

Use it for display choices only. Do not use it for business data, prices,
reservations, credentials, notes or anything a person types freely. A
setting grants no access to the data behind a chart.

`pageSettings` is a first-class manifest field: every 0.5 checker and host
reads it, so `"required": true` is enforced everywhere 0.5 is supported. It
is versioned and negotiated (section 3). It grants no permission and carries
no code.

**Why a new profile.** In 0.4, `extensions` is nonessential metadata that a
host may ignore, so a 0.4 host could display a page that needs saved settings.
A 0.5 page has `"profile": "RLAB-PAGE-0.5"`, `"standardVersion": "0.5"` and
the 0.5 `$schema`, which the closed 0.4 manifest schema refuses. A 0.4
checker or host therefore refuses every 0.5 page before display, with or
without `pageSettings`. The tests show this with the published 0.4 checker.

**Extensions stay nonessential.** A `com.ratehighway.rlab.page-settings` key
under `extensions` declares nothing. The checker ignores it and warns. Other
`extensions` keys keep the nonessential-metadata rule.

## 2. Declaration

```json
"pageSettings": {
  "version": "1.0.0",
  "required": false,
  "fields": [
    {"key": "daysAhead", "label": "Days ahead", "type": "integer", "minimum": 1, "maximum": 90, "initial": 14},
    {"key": "groupBy", "label": "Group by", "type": "enum",
     "options": [{"value": "vehicleClass", "label": "Vehicle class"}, {"value": "location", "label": "Location"}],
     "initial": "vehicleClass"},
    {"key": "showTotals", "label": "Show totals", "type": "boolean", "initial": true}
  ]
}
```

The complete synthetic example is
[`fleet-outlook.declaration.json`](../../fixtures/page-settings/fleet-outlook.declaration.json).

| Rule | Limit |
| --- | --- |
| Fields | 1 to 32 (33 is refused, RL021) |
| Key | `^[a-z][A-Za-z0-9]{0,39}$`, unique in the page. Never renamed |
| Label | 1 to 60 characters of plain text, no `<`, `>` or control characters |
| `boolean` | `true` or `false`. `false` is a stored choice |
| `integer` | Whole number from `minimum` to `maximum`, inclusive, within ±9,007,199,254,740,991. Zero is a stored choice |
| `number` | Finite number from `minimum` to `maximum`. Every number is 0 or has a magnitude from 0.0001 through 1e15 |
| `enum` | One of 1 to 32 options. Option values match `^[a-z][A-Za-z0-9-]{0,39}$`. Values and labels are unique in the field |
| `enumList` | Ordered list of unique options with `minItems` (default 0) to `maxItems` entries. The order is the viewer's. An empty list is a stored choice when `minItems` is 0 |
| `initial` | Required. Must be allowed by its field (RL023) |
| `retiredKeys` | Keys removed from earlier versions of the page. A retired key is never used again (RL022). Hosts discard stored choices for retired keys |
| Stored record | One viewer's saved choices on one page instance, or one site's defaults, or the starting values: at most 8,192 bytes of canonical JSON (section 4), counted exactly. 8,192 passes, 8,193 is refused (`settings.too-large` at runtime, RL026 for starting values) |
| Effective view | The merged values a host sends in `hydrate` and `ack` (section 5): personal choice, else site default, else `initial`. It may be larger than one stored record. Each value must still be allowed by its field, and the view must fit in 65,536 bytes of canonical JSON. Every view a valid declaration allows is below about 46 KB |

There is no free text, no object value and no executable value. Unknown
properties are refused. Every text and object key must be valid Unicode
(UTF-8 with no unpaired surrogate, such as `"\ud800"` after JSON decoding). A
declaration that breaks this is refused with RL020, and a message that breaks
it is refused with `settings.malformed`. The declaration names no
organization, site, page instance, viewer or permission.

## 3. Negotiation and compatibility

A 0.5 host states its support in the `pageSettings` field of its host
capability document:

```json
"pageSettings": {"capability": "com.ratehighway.rlab.page-settings", "version": "1.0.0",
                 "status": "unavailable",
                 "limits": {"fields": 32, "valueBytes": 8192, "effectiveBytes": 65536}}
```

`status` is `supported` or `unavailable`. A host document without
`pageSettings` means `unavailable`. A value that does not match
`page-settings-host-1.0.schema.json` is refused (RL007), even for a page with
no declaration. A host sets `supported` only after its checker, host runtime,
storage isolation and registry all support this pinned contract and its
release is approved. Rollback is to set `unavailable`. The example host
document in this profile says `unavailable` because it is not a live service.

| Page | Host | Outcome |
| --- | --- | --- |
| No declaration | Any | `undeclared`: ordinary launch path, no settings messages, existing checks unchanged |
| Declares 1.x | `pageSettings.status` `supported`, version 1.y with y ≥ x | `enabled` |
| Declares 1.x, `required: false` | No `pageSettings`, `unavailable`, or older | `visit-only`: page launches; controls last for the visit; the page says so |
| Declares 1.x, `required: true` | No `pageSettings`, `unavailable`, or older | Refused, RL025. The host shows the page as unavailable instead of launching it |
| Any 0.5 page | A 0.4 (or older) checker or host | Refused before display: profile, standard version and `$schema` are not 0.4 |
| Declares 2.0.0 or later, `required: true` | Any 1.x host or checker | Refused, RL024 (fails closed) |
| Declares 2.0.0 or later, `required: false` | Any 1.x host or checker | `visit-only`. The checker reports no declaration digest |

Two fields are universal and checked in every version before anything else:
`version` must be a semantic version string (`MAJOR.MINOR.PATCH`) and
`required` must be `true` or `false`. A declaration missing either, or with
the wrong type, is refused with RL020 whatever its major version. An unfamiliar
major is treated as optional only after both pass. A 1.x checker does not read
the other fields of a 2.x declaration.

## 4. Canonical digest

`declarationSha256` is `sha256:` followed by the lowercase hex SHA-256 of
the declaration's canonical JSON: UTF-8, object keys sorted by code point,
no insignificant whitespace, no escaping of non-ASCII characters, and
integral numbers written without a fraction (`1.0` is written `1`). The
number limits in section 2 keep every allowed number in the same spelling
in every language. The same function measures the 8 KiB stored record and the
64 KiB effective view. Two declarations are the same declaration exactly when
their canonical bytes are the same, so `1` and `1.0` compare equal.

Central review binds the declaration to the retained artifacts:

```text
binding = {capability, contractVersion, declarationSha256, pageId, pageVersion,
           packageSha256, sourceSha256, placement}
bindingSha256 = sha256 of canonical(binding)
```

The source ZIP's manifest must carry the same declaration as the package.
A changed declaration needs a new page version. Copying a page package
copies no site defaults and no personal history: the copy starts fresh.

## 5. Messages

Settings messages use the existing 0.5 bridge envelope (`protocolVersion`
`"0.2"`, `type`, `id`, `timestamp`, `sessionId`, `sequence`, `payload`) and
the existing checks: exact `event.source`, exact origin, matching session
and a sequence that only goes up. The envelope for undeclared pages does not
change. Payloads are closed: a page that names an organization, site, page
instance, viewer or permission is refused (`settings.malformed`). The host
takes all of those from the authorized launch.

| Type | From | Payload |
| --- | --- | --- |
| `rlab.page.settings.read` | page | `declarationSha256` |
| `rlab.host.settings.hydrate` | host | `declarationSha256`, `revision`, `values` (every declared key), `personalKeys` |
| `rlab.page.settings.set` | page | `declarationSha256`, `baseRevision`, `values` (one or more keys) |
| `rlab.page.settings.unset` | page | `declarationSha256`, `baseRevision`, `keys` (back to the publisher default) |
| `rlab.page.settings.reset` | page | `declarationSha256`, `baseRevision` (remove all of this viewer's choices on this page) |
| `rlab.host.settings.ack` | host | `requestId`, `declarationSha256`, `revision`, `values`, `personalKeys` |
| `rlab.host.settings.refused` | host | `code`, `message`, `nextStep`, optional `requestId`, `revision` |
| `rlab.host.settings.unavailable` | host | `code` = `settings.unavailable`, `message`, `nextStep` |

The effective value of a key is the viewer's choice, else the site default,
else `initial`. An explicit choice is kept even when it equals the current
default. `values` in `hydrate` and `ack` is that effective view, limited as
in section 2. A `set` is a personal save and is limited to 8,192 bytes, both
for the message and for the resulting stored record.

Sequence checks apply in both directions. Each side numbers its own messages
upward, and each receiver keeps the sequence of the last message it accepted
from the other side (−1 before the first). The host checks page messages
against the page's last accepted sequence. The page checks host replies against
the host's last accepted sequence. A message is refused with
`settings.session-mismatch` if its `sessionId` is not the current launch's,
if its sequence is not greater than the receiver's last accepted sequence
(a replay or a reply out of order), or if its `declarationSha256` differs. An
old session cannot deliver state to a new launch. A save whose `baseRevision`
is not current is refused with `settings.stale-revision`.

Every field has a fixed type. In `personalKeys` and `keys`, every entry is a
unique text key. In a refusal, `code`, `message` and `nextStep` are non-empty
text, `requestId` is a UUID and `revision` is a whole number of 0 or more. Any
other shape is refused with `settings.malformed`, never with an unhandled
error.

Sample messages and expected results:
[`messages.json`](../../fixtures/page-settings/messages.json) (first read,
patch, unset, reset, stale revision, unavailable host, old session, replay,
a page naming a site, an undeclared key and an out-of-range value).

## 6. Codes

Package checker, upload preflight and central review:

| Code | Meaning | Next step |
| --- | --- | --- |
| RL020 | The declaration does not match the 1.0 schema, lacks a semantic `version` or boolean `required`, or contains text that is not valid Unicode | Correct the field named in path |
| RL021 | More than 32 settings | Declare 32 or fewer |
| RL022 | Duplicate key, option value or option label, or a retired key reused | Make each one unique; never reuse a retired key |
| RL023 | A starting value the field does not allow | Use a value inside the field's rules |
| RL024 | A required declaration of an unknown major version | Declare 1.x, or make it optional |
| RL025 | A required declaration on a host without the capability | Choose a host that advertises it, or make it optional |
| RL026 | The starting values exceed 8,192 bytes | Store fewer or shorter choices |

Host runtime (`rlab.host.settings.refused` and `.unavailable`):
`settings.unavailable`, `settings.stale-revision`, `settings.invalid-value`,
`settings.unknown-key`, `settings.too-large`, `settings.not-permitted`,
`settings.session-mismatch`, `settings.malformed`. Each carries a
plain-language message and next step; the reference text is in
`tools/page_settings.py` (`RUNTIME`).

## 7. What this contract does not decide

The host owns identity, permission, storage and isolation. Each site and
each organization has its own defaults and personal choices; a read across a
site or organization boundary reveals nothing and a write changes nothing.
Passing these offline checks is not runtime conformance, central admission
or permission to store anything. A host claims the capability only with its
own evidence for both boundaries.
