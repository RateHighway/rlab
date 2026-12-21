# Remember a viewer’s page settings

A dispatcher opens Fleet Outlook every morning and changes the forecast from 14 to 30 days. How can the page remember that choice across devices while a new colleague still sees the publisher’s 14-day view?

**Available today on RevenueLab.build:** You can build the controls and try them with sample data during one visit. Browser profile 0.4 has no host operation to save personal page settings. Tell the viewer “Changes last for this visit.” RevenueLab.build accepts only `RLAB-PAGE-0.4`.

**Candidate, not live:** Draft browser profile 0.5 adds the `pageSettings` manifest field and the page settings capability `com.ratehighway.rlab.page-settings` 1.0.0. It has been exercised only on local test hosts with synthetic data. Check the capability advertised by the host you use. The published 0.4 checker refuses a 0.5 page. Conforming 0.4 hosts must refuse it before display, and RevenueLab.build refuses 0.5 uploads until it releases the capability. Use persistent controls only after the target host advertises `"status": "supported"` for this contract.

| Candidate file | What it gives you |
| --- | --- |
| [Settings contract](../profiles/browser-0.5/extensions/page-settings-1.0/CONTRACT.md) | Declaration rules, negotiation, digest, messages and error codes |
| [`fleet-outlook.declaration.json`](../profiles/browser-0.5/fixtures/page-settings/fleet-outlook.declaration.json) | The five-field Fleet Outlook declaration |
| [`sdk/rlab-page-settings.js`](../profiles/browser-0.5/sdk/rlab-page-settings.js) | The settings helper a page ships in `app/assets/`: load once, autosave, retry, conflicts and reset |
| [`fleet-outlook/app/`](../profiles/browser-0.5/fixtures/page-settings/fleet-outlook/app/) | The working page, its control bindings in `assets/page.js` and two captured previews |
| [`make_fleet_outlook_page.py`](../profiles/browser-0.5/fixtures/page-settings/make_fleet_outlook_page.py) | Writes the source folder, the one-ZIP upload and the package, and prints their SHA-256 digests. Declares `"required": true` unless you pass `--optional` |
| [`tests/settings-controller.test.cjs`](../profiles/browser-0.5/tests/settings-controller.test.cjs) | Shows the helper sends nothing before the first read, saves only edits and stays visit-only without a host |

## Choose what the page should remember

Give each display choice a stable key, a label, allowed values and a starting value. This is a worksheet for a synthetic Fleet Outlook page. Keep it in the editable source or build notes. The table is not manifest syntax.

| Control | Key | Allowed values | Starting value |
| --- | --- | --- | --- |
| Days ahead | `daysAhead` | Whole number from 1 through 90 | 14 |
| Group by | `groupBy` | `vehicleClass` or `location` | `vehicleClass` |
| Show totals | `showTotals` | On or off | On |

Store only the choices needed to draw the view. Leave reservation records, prices, credentials and service responses out. A display preference grants no access to the data behind a chart.

## Load the view and save a change

On a host that supports the 0.5 capability, declare the fields in `pageSettings`, ship the helper and bind each control with `bindControl`. Fleet Outlook’s `page.js` shows the complete binding.

1. **Open the page.** Ask the host for the effective settings of the signed-in viewer on this page. Wait before drawing the controls or running a query that depends on them. Apply the result without triggering a save. Opening or previewing a page creates no personal choices.
2. **Edit one field.** If Alex chooses 30 days and turns totals off, save just those two choices. Leave Group by inherited. An explicit choice still counts when it equals the current default. Preserve values such as off and zero wherever the field allows them.
3. **Show when a change is saved.** Group rapid edits, keep their order and show “Saved” only after the host confirms. On a failed save, keep the edit visible as unsaved and offer Retry. On a conflict, reload the current value and let the viewer choose which to keep. After a failed load, offer Retry before accepting edits.
4. **Return to a default.** “Use publisher default” removes a personal choice for one field. “Use publisher defaults for this page” removes all of this viewer’s choices for this page. Copying a default into a personal field would prevent it from following later updates.

The host resolves the person, page instance, site and organization from authorized access and stores personal choices server-side. Each site and organization has its own settings. A copied page starts fresh. Use the host’s settings capability for cross-device saves. A browser store, URL, shared page file or business-data write permission cannot provide that guarantee.

## Set the first view as the publisher

In the candidate publisher workflow, open **Your Pages → Page defaults** for Fleet Outlook on the intended site. Choose 14 days, Vehicle class and totals on. Preview the page as a first-time viewer, review the changes and select **Publish defaults**. Normal edits while viewing the page change only your own view. An assistant may prepare the change, but only the person can select **Publish defaults**.

Try a second publication with 7 days and grouping by location. A new viewer should see **7 days, Location, totals on**. Alex should see **30 days, Location, totals off**, including on another device. If Alex resets only Days ahead, the next view should show **7 days, Location, totals off**.

## Give the worksheet to your assistant

> Build Fleet Outlook with the controls in this worksheet and synthetic data. Check the target host’s profile and settings capability. If it advertises `com.ratehighway.rlab.page-settings` 1.0.0 as supported, build to `RLAB-PAGE-0.5` from the Fleet Outlook files above, keep the helper and declaration, show save status, and test reopen and reset. Otherwise, including RevenueLab.build today, build a working 0.4 visit-only page, say so on the page, and keep the worksheet in the source for the upgrade.

**With a connected assistant**, use the public RevenueLab guide to search for “page settings persistence”. Ask it to check the supported profile and host capabilities before adding a field or requesting permission. The signed-in starter tool is `revenuelab_get_page_starter`. Reading a guide or getting a starter grants no settings access.

**Without MCP**, save or copy this Markdown and give it to your assistant with the attachable `rlab-standard.md` and the starter ZIP from **Upload page**. Have it return one ZIP with editable source and previews captured from the page using sample data. Sign in, run **Check before uploading**, upload the ZIP and follow the normal review. If you test only the visit-only preview, record that cross-device saving still needs a supported host.

## Remember a choice from a list the page does not know

**Draft, not offered by any host.** Page settings version 1.1.0 adds a dynamic list: a viewer chooses and orders items from a list that only the host knows, such as the car classes their access allows. No host offers it yet, including RevenueLab.build. A page that requires it is refused everywhere today. An optional one works for the visit only. Read [section 8 of the settings contract](../profiles/browser-0.5/extensions/page-settings-1.0/CONTRACT.md#8-dynamic-lists-contract-110-unadvertised) for the exact rules.

The page names an approved list by its identifier, for example `com.ratehighway.utilization4.car-classes`. The page never supplies a web address, a database query, an organization, a person or code that fetches the list. The host gets the list through its own service connection and shows each viewer only the items they may see. The host saves the item codes the viewer picked. It does not save the list itself or any figures.

| Control | Key | Allowed values | Starting value |
| --- | --- | --- | --- |
| Car classes | `carClasses` | All available classes, or 1 to 100 chosen classes in the viewer’s order | All available classes |

Try it with the synthetic list of 56 invented classes, C01 through C56, in [`catalog-c01-c56.json`](../profiles/browser-0.5/fixtures/page-settings/dynamic-list/catalog-c01-c56.json):

1. **Choose ten.** Load the list a page at a time. Pick ten classes including C56, and put C56 first. Save once. The saved value is the ten codes in that order.
2. **Open it on another device.** The same ten classes appear in the same order. The utilization figures are fresh. Only the choice was saved.
3. **A second viewer** on the same page still sees all available classes until they choose their own.
4. **Fewer classes here.** If two of the ten are not available at another location, the page says “8 of your 10 classes are available here.” The two are not deleted. They come back when they are available again.
   **Keep them when the viewer edits here.** When the saved value shows a `withheld` count above 0, save the edited list with `keepWithheld: true`, for example `selection.value(ids, true)`. The host then keeps the classes the viewer cannot see at this location. Save without it only when the viewer chooses to replace the whole list.
5. **Start over.** “Use publisher default” for Car classes, or “Use publisher defaults for this page”, removes the personal choice.

A save that includes a class the viewer can no longer see is refused as a whole, with nothing changed. Load the list again and choose from what it shows.

> Build the Utilization Grid with a Car classes control from page settings 1.1.0 section 8 and synthetic classes C01 through C56. Check the target host first. Only if it advertises page settings 1.1.0 as supported and lists `com.ratehighway.utilization4.car-classes` under `dynamicLists`, declare the `dynamicList` field and use `createCatalogReader` and `selection` from the helper. When the saved value shows a `withheld` count above 0, save edits with `keepWithheld: true` so classes not available at this location are kept. Otherwise build a visit-only page, say so on the page, and keep this worksheet in the source for the upgrade.

## Check the result before release

On the candidate host, test a first visit, a returning viewer on a second device, a later publisher revision and both reset actions. Repeat with two sites in one organization and with two organizations, including a person authorized for both. Give each site a different sample default. Within each authorized context, confirm its default and a successful personal save. Across each boundary, verify that a read reveals no other values and a write changes nothing there. Release requires separate passing evidence for both boundaries.
