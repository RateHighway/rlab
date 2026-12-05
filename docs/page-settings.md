# Remember a viewer’s page settings

A dispatcher opens Fleet Outlook every morning and changes the forecast from 14 to 30 days. How can the page remember that choice across devices while a new colleague still sees the publisher’s 14-day view?

**Available today on RevenueLab.build:** You can build the controls and try them with sample data during one visit. Browser profile 0.4 has no host operation to save personal page settings. Tell the viewer “Changes last for this visit.” The steps below describe the planned host capability. Use persistent controls only after the target host advertises a versioned contract for them.

## Choose what the page should remember

Give each display choice a stable key, a label, allowed values and a starting value. This is a worksheet for a synthetic Fleet Outlook page. Keep it in the editable source or build notes. The table is not manifest syntax.

| Control | Key | Allowed values | Starting value |
| --- | --- | --- | --- |
| Days ahead | `daysAhead` | Whole number from 1 through 90 | 14 |
| Group by | `groupBy` | `vehicleClass` or `location` | `vehicleClass` |
| Show totals | `showTotals` | On or off | On |

Store only the choices needed to draw the view. Leave reservation records, prices, credentials and service responses out. A display preference grants no access to the data behind a chart.

## Load the view and save a change

The declaration and messages are defined in the [page settings 1.0 contract](../profiles/browser-0.4/extensions/page-settings-1.0/CONTRACT.md) (Draft Standard, `com.ratehighway.rlab.page-settings`). The package checker validates the declaration today. No host advertises the capability yet, so declare it with `"required": false`: the page then runs with visit-only controls until the host turns the capability on. Use the host's own settings once it advertises version 1.0.0 or later.

1. **Open the page.** Ask the host for the effective settings of the signed-in viewer on this page. Wait before drawing the controls or running a query that depends on them. Apply the result without triggering a save. Opening or previewing a page creates no personal choices.
2. **Edit one field.** If Alex chooses 30 days and turns totals off, save just those two choices. Leave Group by inherited. An explicit choice still counts when it equals the current default. Preserve values such as off and zero wherever the field allows them.
3. **Show when a change is saved.** Group rapid edits, keep their order and show “Saved” only after the host confirms. On a failed save, keep the edit visible as unsaved and offer Retry. On a conflict, reload the current value and let the viewer choose which to keep. After a failed load, offer Retry before accepting edits.
4. **Return to a default.** “Use publisher default” removes a personal choice for one field. “Use publisher defaults for this page” removes all of this viewer’s choices for this page. Copying a default into a personal field would prevent it from following later updates.

The host resolves the person, page instance, site and organization from authorized access and stores personal choices server-side. Each site and organization has its own settings. A copied page starts fresh. Use the host’s settings capability for cross-device saves. A browser store, URL, shared page file or business-data write permission cannot provide that guarantee.

## Set the first view as the publisher

In the planned publisher workflow, open **Your Pages → Page defaults** for Fleet Outlook on the intended site. Choose 14 days, Vehicle class and totals on. Preview the page as a first-time viewer, review the changes and select **Publish defaults**. Normal edits while viewing the page change only your own view.

Try a second publication with 7 days and grouping by location. A new viewer should see **7 days, Location, totals on**. Alex should see **30 days, Location, totals off**, including on another device. If Alex resets only Days ahead, the next view should show **7 days, Location, totals off**.

## Give the worksheet to your assistant

> Build Fleet Outlook with the three controls in this worksheet and synthetic data. Check the target host’s supported settings contract. If it supports persistence, use its exact declaration and bindings, show save status, and test reopen and reset. Otherwise build a working visit-only preview, say so on the page, and keep the worksheet in the source for the upgrade.

**With a connected assistant**, use the public RevenueLab guide to search for “page settings persistence”. Ask it to check the supported profile and host capabilities before adding a field or requesting permission. The signed-in starter tool is `revenuelab_get_page_starter`. Reading a guide or getting a starter grants no settings access.

**Without MCP**, save or copy this Markdown and give it to your assistant with the attachable `rlab-standard.md` and the starter ZIP from **Upload page**. Have it return one ZIP with editable source and previews captured from the page using sample data. Sign in, run **Check before uploading**, upload the ZIP and follow the normal review. If you test only the visit-only preview, record that cross-device saving still needs a supported host.

## Check the result before release

On the candidate host, test a first visit, a returning viewer on a second device, a later publisher revision and both reset actions. Repeat with two sites in one organization and with two organizations, including a person authorized for both. Give each site a different sample default. Within each authorized context, confirm its default and a successful personal save. Across each boundary, verify that a read reveals no other values and a write changes nothing there. Release requires separate passing evidence for both boundaries.
