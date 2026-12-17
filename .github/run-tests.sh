#!/usr/bin/env bash
# Every tools/test_*.py of this repo, each given this repo's dash (they load it with stand-ins for the terminal, the stick, the
# network and the companies' APIs), each with a time limit and no terminal to wait on. Used by CI here and by the other repos' CI
# (the repo split of 2026-12-17, req 230: a change that breaks a repo which uses this one fails in its own CI).
#   bash .github/run-tests.sh ./dash
set -uo pipefail
dash=${1:?usage: bash .github/run-tests.sh ./dash}
failed=""
for t in tools/test_*.py; do
  [ -e "$t" ] || continue
  echo "::group::$t"
  if timeout 600 python3 "$t" "$dash" < /dev/null; then echo "--> passed"; else failed="$failed $t"; fi
  echo "::endgroup::"
done
if [ -n "$failed" ]; then echo "::error::failed:$failed"; exit 1; fi
echo "all passed"
