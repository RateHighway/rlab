# Browser Page Profile 0.5

**Draft Standard 0.5, in development:** `RLAB-PAGE-0.5`, standard version
`0.5`, host API `0.5.0`. **No host supports 0.5 yet.** RevenueLab.build
accepts only `RLAB-PAGE-0.4` pages; moving it to 0.5 needs a separate release
approval and an upgrade of every tester page.

0.5 is the published 0.4 browser page plus one essential field:

- **`pageSettings`.** A top-level manifest field that lists the display
  choices a host may remember for each signed-in viewer, for example how many
  days ahead a forecast shows. Capability `com.ratehighway.rlab.page-settings`,
  contract 1.0. `"required": false` (recommended) launches with visit-only
  controls on a host without the capability; `"required": true` is refused
  there (RL025). A host states support in the `pageSettings` field of its
  capability document (`status` `supported` or `unavailable`).

Everything else is as in 0.4: required preview images, `utilization.manage`
for Utilization 4 group changes with the same host and page write duties.
`extensions` stays nonessential metadata.

**Why a new profile:** a 0.4 host may ignore `extensions`, so it could show a
page that needs saved settings. Every 0.4 checker and host refuses a 0.5
manifest, so a 0.5 page is never shown by a host that cannot honor it.
`RLAB-PAGE-0.4` and `RLAB-PAGE-READONLY-0.2` are unchanged.

## Read in this order

1. [Standard: what changed from 0.4, and the write rules](docs/RLAB-PAGE-STANDARD.md)
2. [Page settings capability 1.0 (no host supports it yet)](extensions/page-settings-1.0/CONTRACT.md)
3. [Create and check a 0.5 page](docs/DEVELOPER-GUIDE.md)
4. [Host 0.5 pages](docs/HOST-INTEGRATION-GUIDE.md)

The profile includes closed manifest and host schemas, the two page-settings
schemas, the synthetic Car Group Manager example with real captured preview
images, a generator for the synthetic Fleet Outlook page that declares saved
settings, an offline packer and checker, and tests.

## Run the tools

Python 3, no third-party packages. From this directory:

```sh
python -B tools/rlab.py pack examples/group-manager build/group-manager-0.1.0.rlab
python -B tools/rlab.py validate build/group-manager-0.1.0.rlab --host examples/host-capabilities.json
python -B fixtures/page-settings/make_fleet_outlook_page.py build/fleet-outlook
python -B tools/rlab.py validate build/fleet-outlook/fleet-outlook-1.0.0.rlab --host examples/host-capabilities.json
python -B -m unittest discover -s tests -v
```

The last validate exits 1 with RL025: the example host says page settings are
`unavailable`, and the generated page requires them. Add `--optional` to the
generator for a page that runs visit-only.

Exit 0 means only that the offline checks passed. The checker reads the
preview images' headers for type and pixel size; it does not judge what they
show. It does not test a browser runtime, the host's write or settings
handling, storage isolation, permissions or certification. The host fixture
uses reserved example domains and is not a live service.
