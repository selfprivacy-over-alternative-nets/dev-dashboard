#!/usr/bin/env bash
# The site against the installer and the tests BESIDE it (their clones' specs — not contracts/): the setup diagram's story steps and
# the matrix still show what they give. The installer's CI and the tests' CI run this on their new commit before it reaches main;
# the site's CI runs it on their main. (The repo split of 2026-12-17, req 230.)
#   bash .github/site-check.sh            (in a dev-dashboard clone, with the installer's and the tests' clones beside it)
set -uo pipefail
./dash sync || exit 1                      # catalog.json + docs/recordings/scenarios.json from the specs beside
./dash setups --check || { echo "::error::the setup diagram no longer matches the installer / the tests: re-run the step scripts (CLAUDE.md, checks/) with their new catalog, then commit"; exit 1; }
# (the pages ask for the published results and the recordings' index — neither is in git: empty stand-ins, or the browser never
# sees the page settle)
mkdir -p testresults media/recordings
[ -e testresults/results.jsonl ] || : > testresults/results.jsonl
[ -e media/recordings/index.json ] || echo '{"generated": null, "recordings": []}' > media/recordings/index.json
./dash serve 8099 > "${RUNNER_TEMP:-/tmp}/site-serve.log" 2>&1 &
srv=$!
for i in $(seq 30); do curl -sf -o /dev/null http://localhost:8099/index.html && break; sleep 1; done
rc=0
python3 checks/parity_cmds.py || rc=$?
kill "$srv" 2>/dev/null
[ "$rc" = 0 ] || echo "::error::a story step's command is not the matrix's command for its cell (checks/parity_cmds.py)"
exit "$rc"
