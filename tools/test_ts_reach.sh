#!/usr/bin/env bash
# Tests the Tailscale part of tools/add-cloudflare.sh (req 198) the way dash runs it — `--method tailscale`, nobody to ask,
# the auth key in the environment — without a server, a tailnet or the internet: `ssh` is a stand-in that runs what the
# script sends "to the server" in a folder that plays the server's disk, with a stand-in `tailscale` whose answers each
# case sets (a key it takes or rejects, a name that is taken, Funnel off, a tailnet that wants every machine approved).
# Shown: the key never is on a command line (here or on the server) and its file is gone afterwards; every stop says
# whether the next run needs a NEW key or none (req 202: dash makes that key itself, with your API access token); Tailscale
# runs as the installed system's own service, which starts with the server (req 203).
#   bash tools/test_ts_reach.sh
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
T=$(mktemp -d "${TMPDIR:-/tmp}/sp-ts-reach.XXXXXX"); trap 'rm -rf "$T"' EXIT
FAILS=0
check(){ if [ "$2" = 0 ]; then echo "ok   $1"; else echo "FAIL $1${3:+  [$3]}"; FAILS=$((FAILS+1)); fi; }
KEY_GOOD="tskey-auth-""kTESTtest1CNTRL-0123456789abcdefABCDEF0123456789"     # made up: the shape of a key, no key (in two halves: no line here holds a key's shape)
KEY_SPENT="tskey-auth-""kTESTtest2CNTRL-9876543210fedcbaFEDCBA9876543210"

# ── this computer: ssh and curl are stand-ins ─────────────────────────────────────────────────────────────────────────────
mkdir -p "$T/local" "$T/srv/bin"
cat > "$T/local/ssh" <<'EOF'
#!/usr/bin/env bash
# "the server": the last argument is the command; its files live under $SRV/fs; every command line is noted
cmd="${@: -1}"
printf '%s\n' "$*" >> "$SRV/ssh-argv"
cmd=$(printf '%s' "$cmd" | sed -E "s#(^|[ '\"=:(])/(root|run|etc|var)/#\1$SRV/fs/\2/#g")
PATH="$SRV/bin:$PATH" exec bash -c "$cmd"
EOF
cat > "$T/local/curl" <<'EOF'
#!/usr/bin/env bash
exit "$(cat "$SRV/curl-rc" 2>/dev/null || echo 0)"
EOF
# ── the server: systemctl says yes; tailscale answers from the files a case wrote ─────────────────────────────────────────
cat > "$T/srv/bin/systemctl" <<'EOF'
#!/usr/bin/env bash
printf '%s\n' "$*" >> "$SRV/systemctl-argv"
# `cat <unit>`: the system's own units are there — but a server installed from an image older than req 203 has no Tailscale service
if [ "$1" = cat ] && [ "$(cat "$SRV/ts/image" 2>/dev/null)" = old ]; then exit 1; fi
exit 0
EOF
cat > "$T/srv/bin/nix" <<'EOF'
#!/usr/bin/env bash
# the stand-in server runs its commands on THIS computer: an install there would land in your own nix profile
echo "nix on the stand-in server: refused (it would install on this computer)" >&2; exit 1
EOF
cat > "$T/srv/tailscale" <<'EOF'
#!/usr/bin/env bash
printf '%s\n' "$*" >> "$SRV/ts-argv"
S="$SRV/ts"; state=$(cat "$S/state"); name=$(cat "$S/name")
case " $* " in
  *" status --json "*)   # pretty-printed, as the real one prints it
    printf '{\n  "BackendState": "%s",\n  "Self": {\n    "HostName": "selfprivacy",\n    "DNSName": "%s.tail0000.ts.net."\n  }\n}\n' "$state" "$name";;
  *" up "*)
    f=$(printf '%s\n' "$@" | sed -n 's/^--auth-key=file://p'); [ -n "$f" ] || { echo "no --auth-key=file: given"; exit 1; }
    stat -c '%a' "$f" > "$S/keyfile-mode"; key=$(cat "$f")
    if [ "$key" != "$(cat "$S/good-key")" ]; then echo "backend error: invalid key: API key does not exist"; exit 1; fi
    cat "$S/after-up" > "$S/state"; cat "$S/name-given" > "$S/name";;
  *" funnel status "*)
    [ "$(cat "$S/funnel")" = on ] && printf '# Funnel on:\n#     - https://%s.tail0000.ts.net\n\nhttps://%s.tail0000.ts.net (Funnel on)\n|-- / proxy https+insecure://localhost:443\n' "$name" "$name";;
  *" funnel --bg "*)
    n=$(cat "$S/funnel-after" 2>/dev/null || echo 0)   # (req 202: Funnel's line reaches the server only after n more tries)
    if [ "$n" -gt 0 ]; then echo $((n - 1)) > "$S/funnel-after"; printf 'Funnel is not enabled on your tailnet.\nTo enable, visit:\n\n         https://login.tailscale.com/f/funnel?node=nTESTnodeCNTRL\n'; exit 0; fi
    if [ "$(cat "$S/funnel-allowed")" = yes ]; then echo on > "$S/funnel"; echo "Available on the internet:"; echo "https://$name.tail0000.ts.net/"
    else printf 'Funnel is not enabled on your tailnet.\nTo enable, visit:\n\n         https://login.tailscale.com/f/funnel?node=nTESTnodeCNTRL\n'; fi;;
  *" logout "*) echo NeedsLogin > "$S/state";;
esac
EOF
chmod +x "$T/local/ssh" "$T/local/curl" "$T/srv/bin/systemctl" "$T/srv/bin/nix" "$T/srv/tailscale"
export SRV="$T/srv"

server(){   # a freshly installed server; then the case's own settings: name=value …
  rm -rf "$SRV/fs" "$SRV/ts" "$SRV/ssh-argv" "$SRV/ts-argv" "$SRV/systemctl-argv"
  mkdir -p "$SRV/fs/run/current-system/sw/bin" "$SRV/fs/etc/selfprivacy" "$SRV/fs/etc/nixos" "$SRV/fs/run/systemd/system" "$SRV/fs/var/lib" "$SRV/ts"
  cp "$SRV/tailscale" "$SRV/fs/run/current-system/sw/bin/tailscale"   # the system's (req 203: the image has Tailscale)
  echo '{"api": {"token": "not-a-real-token"}}' > "$SRV/fs/etc/selfprivacy/secrets.json"; echo '{"domain": "selfprivacy.box"}' > "$SRV/fs/etc/nixos/userdata.json"
  mkdir -p "$SRV/fs/run/tailscale"; python3 -c 'import socket, sys; socket.socket(socket.AF_UNIX).bind(sys.argv[1])' "$SRV/fs/run/tailscale/tailscaled.sock"
  echo NeedsLogin > "$SRV/ts/state"; echo selfprivacy > "$SRV/ts/name"; echo "$KEY_GOOD" > "$SRV/ts/good-key"; echo Running > "$SRV/ts/after-up"
  echo selfprivacy > "$SRV/ts/name-given"; echo off > "$SRV/ts/funnel"; echo yes > "$SRV/ts/funnel-allowed"; echo 0 > "$SRV/curl-rc"
  local kv; for kv in "$@"; do echo "${kv#*=}" > "$SRV/ts/${kv%%=*}"; done; }
step(){   # the make-reachable step as dash runs it: nobody to ask; $1 = the auth key in its environment ('' = none given)
  OUT=$(TAILSCALE_AUTHKEY="$1" SP_APP_AT_END="${APP_END:-}" SP_NONINTERACTIVE=1 SP_TS_POLL=0 SP_REACH_TIMEOUT=1 SP_SETUP=usb-0d PATH="$T/local:$PATH" \
        bash "$HERE/add-cloudflare.sh" --key "$T/no-such-key" --ip 192.0.2.10 --setup usb-0d --method tailscale 2>&1); RC=$?; }
nowhere(){ ! grep -qF -- "$1" "$SRV/ssh-argv" "$SRV/ts-argv" 2>/dev/null && ! grep -qF -- "$1" <<< "$OUT"; }

echo "== 1. a fresh server, a good key"
server; step "$KEY_GOOD"
[ "$RC" = 0 ] && grep -q 'auth key accepted' <<< "$OUT" && grep -q 'done (tailscale)' <<< "$OUT"; check "the server joins, Funnel comes up, the step passes" $? "rc=$RC $(tail -3 <<< "$OUT")"
nowhere "$KEY_GOOD"; check "the key is on no command line — not ssh's on this computer, not tailscale's on the server — and not in what the step printed" $?
grep -q -- '--auth-key=file:' "$SRV/ts-argv" && [ "$(cat "$SRV/ts/keyfile-mode")" = 600 ]; check "… it reached tailscale as a file only root reads" $? "$(cat "$SRV/ts/keyfile-mode" 2>/dev/null)"
[ ! -e "$SRV/fs/run/tailscale/sp-authkey" ]; check "… and that file is gone again" $?
grep -q 'https://selfprivacy.tail0000.ts.net' <<< "$OUT"; check "the address Tailscale gave is shown" $?
[ -f "$SRV/fs/etc/selfprivacy/tailscale" ] && grep -qx 'start selfprivacy-tailscaled.service' "$SRV/systemctl-argv" && grep -q 'starts whenever the server starts' <<< "$OUT"
check "req 203: the step switches on the system's own Tailscale service (/etc/selfprivacy/tailscale): it starts whenever the server starts" $?
! grep -qE 'nix profile install|/run/systemd/system' "$SRV/ssh-argv" && [ -z "$(ls -A "$SRV/fs/run/systemd/system")" ]
check "… nothing is installed on the server, and the step writes no unit of its own into /run (which every start empties)" $?
grep -q '/run/current-system/sw/bin/tailscale' "$SRV/ssh-argv" && ! grep -q 'nix-profile' "$SRV/ssh-argv"; check "… the tailscale it uses is the system's, the version the image pins" $?
! grep -q tskey "$SRV/fs/etc/selfprivacy/tailscale"; check "… and the file that switches it on holds no key" $?
server image=old; step "$KEY_GOOD"
[ "$RC" != 0 ] && grep -q 'installed from an image made before req 203' <<< "$OUT" && grep -q 'Install it again from a stick made now' <<< "$OUT" \
  && [ ! -e "$SRV/fs/etc/selfprivacy/tailscale" ] && ! grep -q ' up ' "$SRV/ts-argv" 2>/dev/null
check "a server from an image without that service: stopped at once — install again from a stick made now; nothing tried" $? "rc=$RC"

echo "== 2. the key's question left blank"
server; step ""
[ "$RC" = 2 ] && grep -q 'not in your tailnet yet, and no Tailscale auth key was given' <<< "$OUT" && grep -q "makes the server's one-time key itself" <<< "$OUT"
check "a server that has not joined: stopped at once — dash makes a NEW key when the step runs again" $? "rc=$RC"
! grep -q ' up ' "$SRV/ts-argv"; check "… nothing was tried on the server" $?
server state=Running; step ""
[ "$RC" = 0 ] && grep -q 'already on your tailnet' <<< "$OUT" && ! grep -q ' up ' "$SRV/ts-argv"; check "a server that is in the tailnet already: no key needed, none used" $? "rc=$RC"
server state=Running; step "$KEY_GOOD"
[ "$RC" = 0 ] && ! grep -q ' up ' "$SRV/ts-argv" && nowhere "$KEY_GOOD"; check "… and a key given anyway is not spent on it" $?

echo "== 3. what stops the step, and what the next run needs"
server; step "$KEY_SPENT"
[ "$RC" = 1 ] && grep -q 'rejected by Tailscale' <<< "$OUT" && grep -q 'dash makes a NEW auth key for it' <<< "$OUT" && nowhere "$KEY_SPENT"
check "a key Tailscale rejects (used up, expired): a NEW key, the install is not repeated" $? "rc=$RC $(tail -2 <<< "$OUT")"
[ ! -e "$SRV/fs/run/tailscale/sp-authkey" ]; check "… the rejected key's file is gone too" $?
server; step "eyJ-not-a-tailscale-key"
[ "$RC" = 2 ] && grep -q "isn't a Tailscale auth key" <<< "$OUT" && ! grep -q ' up ' "$SRV/ts-argv"; check "something that is no Tailscale key: not sent to the server" $? "rc=$RC"
server name-given=selfprivacy-1; step "$KEY_GOOD"
[ "$RC" = 3 ] && grep -q 'leftover-node collision' <<< "$OUT" && grep -q 'admin/machines' <<< "$OUT" && grep -q 'dash makes a NEW auth key for it (the one just used is spent' <<< "$OUT"
check "the name was taken (a machine left from an earlier install): delete them, then a NEW key" $? "rc=$RC $(tail -2 <<< "$OUT")"
server funnel-allowed=no; step "$KEY_GOOD"
[ "$RC" = 3 ] && grep -q 'https://login.tailscale.com/f/funnel?node=nTESTnodeCNTRL' <<< "$OUT" && grep -q "the server is in your tailnet: the key dash makes for that run goes unused" <<< "$OUT"
check "Funnel never switched on for the tailnet: the one-click link, and the next run needs NO key" $? "rc=$RC $(tail -2 <<< "$OUT")"
echo yes > "$SRV/ts/funnel-allowed"; step ""
[ "$RC" = 0 ] && grep -q 'already on your tailnet' <<< "$OUT" && grep -q 'done (tailscale)' <<< "$OUT"; check "… that next run, the question left blank, finishes the route" $? "rc=$RC"
server funnel-after=2; step "$KEY_GOOD"
[ "$RC" = 0 ] && grep -q 'done (tailscale)' <<< "$OUT" && ! grep -q 'switch Funnel ON' <<< "$OUT"
check "Funnel's line reaches the server a moment after the API added it (req 202): looked at again, the step passes" $? "rc=$RC $(tail -2 <<< "$OUT")"
server after-up=NeedsMachineAuth; step "$KEY_GOOD"
[ "$RC" = 3 ] && grep -q 'waits for your approval' <<< "$OUT" && grep -q 'Needs approval' <<< "$OUT" && grep -q "the key dash makes for that run goes unused" <<< "$OUT"
check "a tailnet that wants every machine approved: said, with where to approve; the next run needs NO key" $? "rc=$RC $(tail -2 <<< "$OUT")"
step ""
[ "$RC" = 3 ] && grep -q 'waits for your approval' <<< "$OUT" && ! grep -q 'no Tailscale auth key was given' <<< "$OUT"; check "… run again before it is approved: the same, and no key asked for" $? "rc=$RC"
echo Running > "$SRV/ts/state"; step ""
[ "$RC" = 0 ] && grep -q 'done (tailscale)' <<< "$OUT"; check "… and once approved it finishes" $? "rc=$RC"
server; echo 7 > "$SRV/curl-rc"; step "$KEY_GOOD"
[ "$RC" = 1 ] && grep -q 'not reachable from the internet yet' <<< "$OUT"; check "everything set, but the address does not answer from the internet yet: the step does not pass" $? "rc=$RC"

echo "== 4. the app's commands (req 201): this computer's, then the phone's .apk — at the end of the run when dash runs the step"
H=selfprivacy.tail0000.ts.net
server; step "$KEY_GOOD"
A=$(grep -n -- "./dash app --domain $H --apex --token \"\$(ssh -i $T/no-such-key " <<< "$OUT" | cut -d: -f1)
P=$(grep -n -- "./dash apk --domain $H --apex --token \"\$(ssh -i $T/no-such-key " <<< "$OUT" | cut -d: -f1)
[ "$RC" = 0 ] && [ -n "$A" ] && [ -n "$P" ] && [ "$A" -lt "$P" ]; check "run by hand: the step prints the app's command for this computer, then the .apk's — the token read over SSH" $? "app=$A apk=$P"
! grep -q 'not-a-real-token' <<< "$OUT"; check "… and never the token itself" $?
! grep -q '^\[dash-app\]' <<< "$OUT"; check "… and no line meant for dash" $?
APP_END=1; server; step "$KEY_GOOD"; APP_END=
[ "$RC" = 0 ] && grep -qx "\[dash-app\] host=$H apex=1 ip=192.0.2.10 key=$T/no-such-key setup=usb-0d l3=report reach=tailscale net=https" <<< "$OUT"
check "run by dash: one line for dash with the address, the server's IP and the key — dash says the commands at the very end" $? "$(grep 'dash-app' <<< "$OUT")"
! grep -q -- './dash app --domain\|./dash apk --domain' <<< "$OUT"
check "… and the step itself prints neither command" $?
! grep -q 'Integration test' <<< "$OUT"; check "… nor the integration test's (req 217: in the line for dash — l3=report and the matrix row's flags — dash says it at the end)" $?

echo "== 5. req 217: in an install line (dash's run log, SP_RUN_LOG; its step number, SP_STEP) — the short version"
APP_END=1; server; SP_RUN_LOG=x SP_STEP=12 step "$KEY_GOOD"; APP_END=
SCREEN=$(grep -v '^\[sp-detail\]' <<< "$OUT" | sed 's/\x1b\[[0-9;]*m//g')   # (without its colours)
[ "$RC" = 0 ] && grep -qx "== 12. Verify $H is reachable from the internet (max 1 s) ==" <<< "$SCREEN" && grep -q "✓ check #1 (.*): https://$H is live" <<< "$SCREEN"
check "the wait for the public address: a step of its own, numbered on from the install's, one line a look" $? "$SCREEN"
! grep -q 'public reachability\|0/4\|box ok\|4/4' <<< "$SCREEN" && grep -qx '\[sp-detail\] == 4/4  done (tailscale) ==' <<< "$OUT" && grep -q '^\[sp-detail\] .*box ok' <<< "$OUT"
check "… what only repeats the install's steps (the headings without news, 'box ok', '4/4 done') in the run's log only" $? "$SCREEN"
grep -q -- '-o LogLevel=ERROR' "$SRV/ssh-argv"; check "ssh asked to keep its 'Warning: Permanently added …' for itself" $?
SP_STEP= step "$KEY_GOOD"; OUT=$(sed 's/\x1b\[[0-9;]*m//g' <<< "$OUT")
grep -qx "== Verify $H is reachable from the internet (max 1 s) ==" <<< "$OUT" && grep -q '0/4  checking the box' <<< "$OUT" && grep -q 'box ok' <<< "$OUT"
check "… on its own: everything shown, the heading without a number" $? "$(head -20 <<< "$OUT")"

echo "== 6. req 193: the stick carried the key — the server joined by itself at its first start; the step only looks"
stick_step(){ OUT=$(SP_TS_ON_STICK=1 SP_TS_JOIN_WAIT=2 SP_NONINTERACTIVE=1 SP_TS_POLL=0 SP_REACH_TIMEOUT=1 SP_SETUP=usb-0d PATH="$T/local:$PATH" \
        bash "$HERE/add-cloudflare.sh" --key "$T/no-such-key" --ip 192.0.2.10 --setup usb-0d --method tailscale 2>&1); RC=$?; }
joined(){ mkdir -p "$SRV/fs/var/lib/selfprivacy"; printf '%s\n' "$@" > "$SRV/fs/var/lib/selfprivacy/tailscale-join"; }
server state=Running funnel=on; joined state=joined name=selfprivacy.tail0000.ts.net funnel=on; stick_step
[ "$RC" = 0 ] && grep -q 'joined your tailnet by itself with the stick' <<< "$OUT" && grep -q 'done (tailscale)' <<< "$OUT" && ! grep -q ' up ' "$SRV/ts-argv" 2>/dev/null
check "the server joined by itself: said, the public way in proven, no key used by the step (it has none)" $? "rc=$RC $(tail -3 <<< "$OUT")"
! grep -q 'tskey' "$SRV/ssh-argv"; check "… and nothing like a key went over SSH" $?
server; joined state=rejected "why=Tailscale refused the key"; stick_step
[ "$RC" = 1 ] && grep -q 'did not join your tailnet with the stick' <<< "$OUT" && grep -q 'Tailscale refused the key' <<< "$OUT" \
  && grep -q -- './dash run reach.tailscale --on usb-0d --ip 192.0.2.10' <<< "$OUT" && ! grep -q ' up ' "$SRV/ts-argv" 2>/dev/null
check "the server could not join (the key refused): said why, and the line that joins it with a new key over SSH; nothing tried" $? "rc=$RC $(tail -3 <<< "$OUT")"
server; joined state=joining; echo "$KEY_GOOD" > "$SRV/fs/etc/selfprivacy/tailscale-authkey"; stick_step
[ "$RC" != 0 ] && grep -q "key is still on the server's disk" <<< "$OUT" && nowhere "$KEY_GOOD"
check "still joining when the wait is over, the key on its disk: said (never the key), the step does not pass" $? "rc=$RC $(tail -3 <<< "$OUT")"

echo
if [ "$FAILS" = 0 ]; then echo "all good"; else echo "PROBLEMS: $FAILS"; fi
exit "$FAILS"
