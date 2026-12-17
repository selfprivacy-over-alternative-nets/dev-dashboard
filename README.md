# SelfPrivacy — the setup diagram, the test matrix, the recordings

Live: https://selfprivacy-over-alternative-nets.github.io/dev-dashboard/ (the matrix) and `flow.html#setup-map` (the setup
diagram). Locally:

```bash
./dash serve 8099          # http://localhost:8099/ — the matrix, the diagram editor (saves to docs/diagrams/), the recordings
./dash setups --check      # the matrix's axes = the diagram's toggles; every story step's commands = the catalog's
./dash sync                # take in the installer's and the tests' specs (contracts/) → catalog.json, docs/recordings/scenarios.json
```

Since 2026-12-17 this repo is the site only (req 230). Beside it, each in its own clone:
- the **installer** — `../Manager-Ubuntu-SelfPrivacy-Over-Tor`: `./dash run install --to-usb … --domain …`, `./dash app`, `./dash apk`;
- the **tests** — `../selfprivacy-tor-tests`: `./dash run L1…L3`, `./dash record`, `./dash publish`; the results and recordings
  this site shows are in that clone (`testresults/`, `data/`, `media/`).

They are held together by specs and CI: each repo writes what the others may rely on (`installer-spec.json`, `tests-spec.json`),
this repo keeps a copy (`contracts/`) and writes its catalog from it, and each repo's CI runs the others' checks against its new
commit — a change that breaks another repo fails before it reaches main.

## The setup diagrams

The diagrams of how a server is set up and reached are on the diagram site,
[`flow.html`](https://selfprivacy-over-alternative-nets.github.io/dev-dashboard/flow.html#setup-map) (the setup map, its stories,
the tunnels and the registrar).
