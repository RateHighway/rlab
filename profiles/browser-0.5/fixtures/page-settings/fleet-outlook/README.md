# Fleet Outlook

Fleet Outlook groups an invented fleet by vehicle class or location. Change the days ahead, utilization target, visible columns or totals. All figures are synthetic. The page requires only `context.read`.

A compatible 0.5 host reads your effective settings before showing the outlook. It saves each edit for the signed-in viewer on this page and site. **Use publisher default** restores inheritance for one control. **Use publisher defaults for this page** restores it for every control. A failed read offers **Retry**. The standalone preview uses the author's starting values for the current visit.

The page includes its declaration in `rlab-page.json` and the browser settings client in `app/assets/rlab-page-settings.js`. The host supplies the signed-in session. The page keeps its view in memory. The two images in `app/assets/preview/` are captures of Fleet Outlook in Chrome with sample data. For local preview, serve the source folder over HTTP and open `app/index.html`.

This source is licensed under the terms in `LICENSE.txt`.
