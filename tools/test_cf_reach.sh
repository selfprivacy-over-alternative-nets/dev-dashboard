#!/usr/bin/env bash
# Tests tools/cf_lib.sh (req 196) — the look at Cloudflare and the registrar that the make-reachable step makes once the
# server's tunnel is connected — without a server, a domain or the internet: the server is a folder of stand-in commands
# (systemctl, journalctl), the look a stand-in that notes what it was given and answers as told. And that
# tools/add-cloudflare.sh acts on the look's answer: something to put right fails the step at once, without the long wait.
#   bash tools/test_cf_reach.sh
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
T=$(mktemp -d "${TMPDIR:-/tmp}/sp-cf-reach.XXXXXX"); trap 'rm -rf "$T"' EXIT
FAILS=0
check(){ if [ "$2" = 0 ]; then echo "ok   $1"; else echo "FAIL $1${3:+  [$3]}"; FAILS=$((FAILS+1)); fi; }

# ── the server: stand-ins for systemctl and journalctl, fed from files ────────────────────────────────────────────────────
mkdir -p "$T/srv"
cat > "$T/srv/systemctl" <<'EOF'
#!/usr/bin/env bash
case "$*" in
  *InvocationID*)         cat "$SRV/id" 2>/dev/null;;
  *ActiveEnterTimestamp*) cat "$SRV/started" 2>/dev/null;;
esac
EOF
cat > "$T/srv/journalctl" <<'EOF'
#!/usr/bin/env bash
# only this run of the service is asked for — by its invocation id; -o short-unix: "<seconds>.<micro> host unit: line", -o cat: the line
case " $* " in *" _SYSTEMD_INVOCATION_ID=$(cat "$SRV/id") "*) ;; *) exit 0;; esac
case " $* " in
  *" short-unix "*) cat "$SRV/journal";;
  *)                sed -E 's/^[0-9.]+ [^ ]+ [^ ]+ //' "$SRV/journal";;
esac
EOF
chmod +x "$T/srv/systemctl" "$T/srv/journalctl"
export SRV="$T/srv"
ASKED="$T/asked-of-the-server"
box(){ printf '%s\n' "$1" >> "$ASKED"; PATH="$T/srv:$PATH" bash -c "$1"; }
msg(){ printf '%s\n' "$*" >&2; }
B=""; X=""; GR=""
SUBS=(api auth cloud git matrix meet); DOMAIN=example.org; CF_TUNNEL_TOKEN="eyJ-not-a-real-token"

# ── the look: a stand-in that notes its arguments, what it read and whether it could see the token ────────────────────────
cat > "$T/look.py" <<'EOF'
import os, sys
n = int(open(os.environ["LOOK"] + "/n").read()) + 1 if os.path.exists(os.environ["LOOK"] + "/n") else 1
open(os.environ["LOOK"] + "/n", "w").write(str(n))
open(os.environ["LOOK"] + "/args", "w").write(" ".join(sys.argv[1:]))
open(os.environ["LOOK"] + "/stdin", "w").write(sys.stdin.read())
open(os.environ["LOOK"] + "/token", "w").write("seen" if os.environ.get("CF_TUNNEL_TOKEN") == "eyJ-not-a-real-token" else "not seen")
rcs = open(os.environ["LOOK"] + "/answers").read().split()
print(f"report of look {n}")
sys.exit(int(rcs[min(n, len(rcs)) - 1]))
EOF
export LOOK="$T/look"; mkdir -p "$LOOK"
CF_CHECK_TOOL="$T/look.py"
. "$HERE/cf_lib.sh"
SP_CF_LOOK_WAIT=0
looks(){ rm -f "$LOOK"/n "$LOOK"/args "$LOOK"/stdin "$LOOK"/token; echo "$1" > "$LOOK/answers"; }

START=1796760000
LINE5='INF Updated to new configuration config="{\"ingress\":[{\"hostname\":\"api.example.org\",\"originRequest\":{\"noTLSVerify\":true},\"service\":\"https://localhost:443\"},{\"service\":\"http_status:404\"}],\"warp-routing\":{\"enabled\":false}}" version=5'
LINE4=${LINE5/version=5/version=4}
echo "c0ffee00c0ffee00c0ffee00c0ffee00" > "$SRV/id"
date -d "@$START" '+%a %Y-%m-%d %H:%M:%S %Z' > "$SRV/started"

echo "== 1. what is read from the server"
printf '%s\n' "$((START+1)).000001 box cloudflared[9]: INF Starting tunnel" "$((START+3)).5 box cloudflared[9]: INF Registered tunnel connection connIndex=0" \
  "$((START+3)).6 box cloudflared[9]: $LINE4" "$((START+900)).1 box cloudflared[9]: $LINE5" > "$SRV/journal"
out=$(cf_tunnel_log selfprivacy-cloudflared)
[ "$(grep -c 'Updated to new configuration' <<< "$out")" = 1 ] && grep -q 'version=5' <<< "$out"
check "of the routes Cloudflare sent the tunnel, the newest line is read" $? "$out"
grep -qx sp-log-whole <<< "$out"; check "… and that the server's log reaches back to the start of the tunnel's service" $?
grep -q '_SYSTEMD_INVOCATION_ID=' "$ASKED" && ! grep -q 'cloudflared.env\|TUNNEL_TOKEN' "$ASKED"
check "… only this run of the service is read (lines of a tunnel before it do not count); the token's file is not touched" $?
printf '%s\n' "$((START+1)).000001 box cloudflared[9]: INF Starting tunnel" "$((START+3)).5 box cloudflared[9]: INF Registered tunnel connection connIndex=0" > "$SRV/journal"
out=$(cf_tunnel_log selfprivacy-cloudflared)
[ "$out" = sp-log-whole ]; check "a tunnel that was sent no routes: the whole log, no such line" $? "$out"
printf '%s\n' "$((START+86400*40)).1 box cloudflared[9]: INF Registered tunnel connection connIndex=2" > "$SRV/journal"
out=$(cf_tunnel_log selfprivacy-cloudflared)
[ -z "$out" ]; check "a server up for weeks, its log's start gone: neither — an absent line proves nothing there" $? "$out"
: > "$SRV/id"; out=$(cf_tunnel_log selfprivacy-cloudflared); [ -z "$out" ]; check "no such service on the server: nothing" $? "$out"
echo "c0ffee00c0ffee00c0ffee00c0ffee00" > "$SRV/id"

echo "== 2. what the look is given, and what its answer does"
printf '%s\n' "$((START+1)).000001 box cloudflared[9]: INF Starting tunnel" "$((START+3)).6 box cloudflared[9]: $LINE5" > "$SRV/journal"
looks "0"; rep=$(cf_settings selfprivacy-cloudflared 2>&1); rc=$?
[ "$rc" = 0 ] && [ "$(cat "$LOOK/args")" = "--domain example.org --names api,auth,cloud,git,matrix,meet --server --config - --token-env CF_TUNNEL_TOKEN" ]
check "the look gets the domain, the six names, 'a server is connected', the routes on its input, and the NAME of the token's variable" $? "$(cat "$LOOK/args")"
grep -q 'version=5' "$LOOK/stdin" && [ "$(wc -l < "$LOOK/stdin")" = 1 ]; check "… the routes line is what it reads" $? "$(cat "$LOOK/stdin")"
[ "$(cat "$LOOK/token")" = seen ] && ! grep -q 'eyJ' "$LOOK/args"; check "… the token reaches it in the environment, never on its command line" $?
[ "$rep" = "report of look 1" ] && [ "$(cat "$LOOK/n")" = 1 ]; check "everything right: one look, its report shown" $? "$rep"
printf '%s\n' "$((START+1)).000001 box cloudflared[9]: INF Starting tunnel" > "$SRV/journal"
looks "0"; cf_settings selfprivacy-cloudflared >/dev/null 2>&1
grep -q -- '--config -' "$LOOK/args" && [ ! -s "$LOOK/stdin" ]; check "a tunnel that was sent no routes: the look is told so (routes asked for, none given)" $? "$(cat "$LOOK/args")"
printf '%s\n' "$((START+86400*40)).1 box cloudflared[9]: INF Registered tunnel connection connIndex=2" > "$SRV/journal"
looks "0"; cf_settings selfprivacy-cloudflared >/dev/null 2>&1
! grep -q -- '--config' "$LOOK/args"; check "a log whose start is gone: the routes are left out of the look, not called missing" $? "$(cat "$LOOK/args")"
printf '%s\n' "$((START+1)).000001 box cloudflared[9]: INF Starting tunnel" "$((START+3)).6 box cloudflared[9]: $LINE5" > "$SRV/journal"
looks "1"; rep=$(SP_CF_LOOKS=3 cf_settings selfprivacy-cloudflared 2>&1); rc=$?
[ "$rc" = 1 ] && [ "$(cat "$LOOK/n")" = 3 ] && [ "$(grep -c '^report of look' <<< "$rep")" = 1 ] && grep -q '^report of look 3$' <<< "$rep" && [ "$(grep -c 'looking again' <<< "$rep")" = 2 ]
check "something to put right: looked at again (a server that has just connected), then the last report — once" $? "$rep"
looks "1 1 0"; rep=$(cf_settings selfprivacy-cloudflared 2>&1); rc=$?
[ "$rc" = 0 ] && [ "$(cat "$LOOK/n")" = 3 ] && grep -q '^report of look 3$' <<< "$rep" && ! grep -q 'report of look 1' <<< "$rep"
check "… and when it comes right in that minute: right" $? "$rep"
looks "0"; rep=$(SP_RUN_LOG=x cf_settings selfprivacy-cloudflared 2>&1); rc=$?
[ "$rc" = 0 ] && [ -z "$rep" ]; check "req 217: in an install line (a run log) everything right → nothing on the screen (the look wrote the run's log itself)" $? "$rep"
looks "2"; rep=$(SP_RUN_LOG=x cf_settings selfprivacy-cloudflared 2>&1); rc=$?
[ "$rc" = 2 ] && [ "$rep" = "report of look 1" ]; check "… not right yet (or to wait for): its report shown" $? "rc=$rc $rep"
looks "2"; cf_settings selfprivacy-cloudflared >/dev/null 2>&1; rc=$?; [ "$rc" = 2 ] && [ "$(cat "$LOOK/n")" = 1 ]
check "set right, the world's resolvers not yet: said at once, no second look" $? "rc=$rc"
looks "3"; cf_settings selfprivacy-cloudflared >/dev/null 2>&1; rc=$?; [ "$rc" = 3 ] && [ "$(cat "$LOOK/n")" = 1 ]
check "it could not look: said at once" $? "rc=$rc"
CF_CHECK_TOOL="$T/none.py"; cf_settings selfprivacy-cloudflared >/dev/null 2>&1; [ $? = 3 ]; check "the look's tool is not there: 'could not look', not a fault of the settings" $?
CF_CHECK_TOOL="$T/look.py"
out=$(cf_routes_howto 2>&1)
grep -q 'https://dash.cloudflare.com/?to=/:account/tunnels' <<< "$out" && grep -q 'Routes ▸ Add route ▸ Published application' <<< "$out" \
  && grep -q 'Disable TLS certificate verification' <<< "$out" && grep -q 'matrix.example.org' <<< "$out" && ! grep -qi 'public hostname\|No TLS Verify' <<< "$out"
check "the routes said by hand use Cloudflare's labels of today, and a link that needs no account number" $? "$out"

echo "== 3. what the make-reachable step does with the answer"
S="$HERE/add-cloudflare.sh"
blk=$(awk '/req 196: the route rests on settings/,/print_app_cmd "api.\$DOMAIN"/' "$S")
[ -n "$blk" ] && grep -q '^\. .*cf_lib.sh' "$S"; check "tools/add-cloudflare.sh reads this file and makes the look in its named-tunnel part" $?
# the block, run here with stand-ins for what it calls: which of them it reaches for each answer of the look
run_blk(){ local APPLY_FAILED="$2" INTERACTIVE="${3:-0}" CFU=selfprivacy-cloudflared _rc="$1" CALLS=""
  cf_settings(){ CALLS="$CALLS look"; return "$_rc"; }
  cf_routes_howto(){ CALLS="$CALLS howto"; }
  prove_public(){ CALLS="$CALLS prove${2:+(hint)}"; }
  print_app_cmd(){ :; }
  fail_later(){ CALLS="$CALLS FAIL"; }
  eval "$blk"
  echo "$CALLS"; }
( . "$HERE/cf_lib.sh"
  [ "$(run_blk 0 "")" = " look prove" ];            check "everything right → the proof from the internet (it passes at once)" $?
  [ "$(run_blk 1 "")" = " look FAIL" ];             check "something to put right → the step fails now: no ten-minute wait" $? "$(run_blk 1 "")"
  [ "$(run_blk 1 "" 1)" = " look" ];                check "… in the guided, by-hand flow: the report, no failure recorded" $?
  [ "$(run_blk 2 "")" = " look prove(hint)" ];      check "right but not yet seen everywhere → the wait, and if it fails: what to wait for" $? "$(run_blk 2 "")"
  [ "$(run_blk 3 "")" = " look howto prove" ];      check "the look could not be made → the routes said by hand, then the wait as before" $? "$(run_blk 3 "")"
  [ "$(run_blk 0 "cloudflared connector not connected")" = " howto" ]; check "the tunnel did not connect → no look (nothing to read back), no wait" $?
  exit "$FAILS" ); FAILS=$?

echo
if [ "$FAILS" = 0 ]; then echo "all good"; else echo "PROBLEMS: $FAILS"; fi
exit "$FAILS"
