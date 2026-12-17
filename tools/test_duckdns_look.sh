#!/usr/bin/env bash
# Tests the Direct IPv6 + DuckDNS step of tools/add-cloudflare.sh after a USB install whose stick carried the DuckDNS token
# (req 193, SP_DUCKDNS_ON_STICK=1): the server's own updater (backend nixos/sp-duckdns.nix) keeps the AAAA record, so the step
# only LOOKS at what that updater wrote (/var/lib/selfprivacy/duckdns) — it sends no token and sets nothing up over SSH.
# Without a server or the internet: the step's block runs here, the server is a stand-in that answers from a list.
#   bash tools/test_duckdns_look.sh
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
T=$(mktemp -d "${TMPDIR:-/tmp}/sp-duckdns-look.XXXXXX"); trap 'rm -rf "$T"' EXIT
FAILS=0
check(){ if [ "$2" = 0 ]; then echo "ok   $1"; else echo "FAIL $1${3:+  [$3]}"; FAILS=$((FAILS+1)); fi; }

S="$HERE/add-cloudflare.sh"
blk=$(awk '/SP_DUCKDNS_ON_STICK:-}" = 1 \]/{on=1} on{ if ($0 ~ /^    else$/) exit; print }' "$S")
[ -n "$blk" ] && grep -q 'cat /var/lib/selfprivacy/duckdns' <<< "$blk"
check "tools/add-cloudflare.sh's ipv6 part has the look for a token the stick carried" $?
blk="$blk
fi"
# the server: answers `cat /var/lib/selfprivacy/duckdns` with the next of the given answers (the last one stays); notes what it was asked
answers(){ printf '%s\n' "$@" > "$T/answers"; : > "$T/asked"; }
box(){ printf '%s\n' "$1" >> "$T/asked"; local n; n=$(wc -l < "$T/asked"); local a; a=$(sed -n "${n}p" "$T/answers"); [ -n "$a" ] || a=$(tail -1 "$T/answers")
  [ "$a" = none ] || printf '%b\n' "$a"; }
run_blk(){ local APPLY_FAILED="" DOMAIN=myserver.duckdns.org KEY=/k IP=192.0.2.9 SP_DUCKDNS_ON_STICK=1 SP_DUCKDNS_WAIT=4 G="" R="" B="" X="" GR=""
  msg(){ printf '%s\n' "$*"; }
  fail_later(){ APPLY_FAILED="${APPLY_FAILED:+$APPLY_FAILED; }$1"; }
  sleep(){ :; }
  eval "$blk"
  echo "FAILED=$APPLY_FAILED"; }

answers 'state=ok\nipv6=2001:db8::9\nat=2026-12-17T00:00:00Z'
out=$(run_blk 2>&1)
grep -q 'kept so by the server itself' <<< "$out" && grep -q '2001:db8::9' <<< "$out" && grep -q '^FAILED=$' <<< "$out"
check "the updater says ok → the step passes, with the address" $? "$out"
[ "$(sort -u "$T/asked")" = "cat /var/lib/selfprivacy/duckdns 2>/dev/null" ]
check "… and all it asked the server was to read that file: no token, no updater put there" $? "$(cat "$T/asked")"
answers 'state=refused\nipv6=2001:db8::9\nwhy=DuckDNS refused the update: the token is not your account'"'"'s'
out=$(run_blk 2>&1)
grep -q 'refused' <<< "$out" && grep -q "the token is not your account's" <<< "$out" && grep -q 'FAILED=the server does not keep myserver.duckdns.org' <<< "$out" \
  && [ "$(wc -l < "$T/asked")" = 1 ] && grep -q 'journalctl -u selfprivacy-duckdns' <<< "$out"
check "DuckDNS refused → the step fails at once, says why and where to look" $? "$out"
answers 'state=no-ipv6\nwhy=no public IPv6' 'state=no-ipv6\nwhy=no public IPv6' 'state=ok\nipv6=2001:db8::9'
out=$(run_blk 2>&1)
grep -q '^FAILED=$' <<< "$out" && [ "$(wc -l < "$T/asked")" = 3 ]
check "no IPv6 yet at the server's start → the step waits for the updater's next round, then passes" $? "$out"
answers none
out=$(run_blk 2>&1)
grep -q 'no word from it' <<< "$out" && grep -q 'FAILED=the server does not keep' <<< "$out" && [ "$(wc -l < "$T/asked")" = 4 ]
check "no word from the updater in the time given (SP_DUCKDNS_WAIT) → the step fails" $? "$out"
answers 'state=failed\nwhy=myserver.example.org is not a DuckDNS name'
out=$(run_blk 2>&1)
grep -q 'not a DuckDNS name' <<< "$out" && grep -q 'FAILED=' <<< "$out" && ! grep -q '^FAILED=$' <<< "$out" && [ "$(wc -l < "$T/asked")" = 1 ]
check "the updater gave up (not a DuckDNS name, no token) → the step fails at once" $? "$out"

echo
if [ "$FAILS" = 0 ]; then echo "all good"; else echo "PROBLEMS: $FAILS"; fi
exit "$FAILS"
