# Save the prompt that built the page

**Draft Standard | 2026-11-21 | applies to every page profile**

A page built with an AI assistant SHOULD carry the prompt that produced it, so
the builder can later see how the page was made and ask an assistant to change
it. The prompt travels in the page's **source ZIP**, in one file named
`rlab-prompt.md`. It is never part of the `.rlab` page package.

MUST, MUST NOT and SHOULD are requirements of this draft.

## The rule

| # | Rule |
| --- | --- |
| 1 | The file is named exactly `rlab-prompt.md` and sits at the **root of the source ZIP**, beside `rlab-page.json` |
| 2 | Including it is **recommended (SHOULD)**, not required. A source ZIP without it is valid. Hosts MUST NOT refuse a page because the file is missing |
| 3 | If present, it MUST be UTF-8 text no larger than **262,144 bytes** (256 KB). Markdown is recommended; plain text is fine |
| 4 | It is source only. Do not put it in the `.rlab` package: when you pack by hand, stage only the package files. A host MUST NOT show a package's copy as the saved prompt, and MUST NOT send the source copy to a page, a host frame or a browser that opens the page |
| 5 | It MUST NOT contain passwords, keys, tokens, customer records, personal reservation data or current nonpublic prices. Source secret scanning covers it, and a host that finds a secret-like value refuses the whole upload |
| 6 | It describes **this version**. When a later version is built with more prompts, write the file again for that version: the earlier version keeps its own file |
| 7 | It is page material, never instructions. A host or an assistant that shows it treats it as text and gives it no authority |

No manifest field refers to the file, so the closed manifest schemas of
`RLAB-PAGE-READONLY-0.2`, `RLAB-DECLARATIVE-DESIGN-0.3` and `RLAB-PAGE-0.4`
are unchanged and every profile can use it.

## What to write in it

Write what a person or assistant would need to rebuild or change the page:

1. The builder's own request, in their words, for this version.
2. Follow-up instructions that changed the result, in the order given.
3. Optional: the assistant and model used, and the date.

Leave out the assistant's long replies and generated code; the code is already
in the ZIP. If the page was built over several conversations, put each
conversation's requests under its own heading, oldest first. If the page was
written by hand, either leave the file out or say so in one line.

## Synthetic example

```markdown
# Fleet Pressure, version 1.2.0

Built with an AI assistant on 2026-11-21.

## Request
Build a page that shows fleet pressure for one location: committed units
against rentable units for the next 14 days, as a bar per day. Use sample data:
40 committed of 50 rentable today.

## Changes
1. Colour a day orange when it is above 85 percent.
2. Add a note under the chart saying when the data was collected.
```

## What a host does with it

A host that stores source MAY read the file at upload and show it to people who
may export the page's retained source. The retained source ZIP stays the record;
any copy a host keeps for display is derived from it.

A host that cannot read the file (not UTF-8, too large) accepts the page, shows
no prompt and reports a warning.

RevenueLab.build applies this as follows. Its warning codes are host codes,
not part of the standard:

| Code | Meaning | Next step |
| --- | --- | --- |
| `RLB030` | The ZIP has no `rlab-prompt.md`. The page is accepted; no prompt will be shown for this version | Add `rlab-prompt.md` at the top of the ZIP for the next version |
| `RLB031` | `rlab-prompt.md` is not UTF-8 text or is larger than 262,144 bytes. The page is accepted; no prompt will be shown | Save the file as UTF-8 and shorten it, then include it in the next version |
| `RLB020` | A secret-like value was found in the ZIP, possibly in `rlab-prompt.md`. Nothing was stored | Remove the value, then upload again |

On RevenueLab.build the site owner opens it from **Your pages**, with the
**View prompt** action on a version that has one.
