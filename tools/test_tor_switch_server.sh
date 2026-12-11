#!/usr/bin/env bash
# req 214, req 215: the app's Tor switch, server side, on a server installed from a stick for the made-up example.org (a VirtualBox
# one: tools/test_usb_vm.sh … --keep) — what the app does on "Apply": changeTorSettings(enable), then runSystemRebuild, polled
# until the job ends; off, then on again:
#
#   bash tools/test_tor_switch_server.sh --ip <server ip> --key <its ssh key>
#
# Nothing is done to the server by hand (req 215; a run that works around a bug by hand proves nothing, req 159): the rebuilds use
# /etc/nixos as the stick and the API's first start left it, and get what they need the way a real server does. So first the
# server's own nightly clean-up runs (nix-gc.service, every night at 03:15), and the server fetches its configuration from GitHub.
# Before: flake.lock pins every input of flake.nix — the API's first start adds the monitoring module when the stick's flake.nix
#   lacks it (upstream's migration add_monitoring); a stick from before req 215 left it unlocked, and the first rebuild locked it
#   from GitHub, at whatever the fork's branch then held.
# Off: no Tor unit, nothing on 7443/7444, the API says off and shows no address, https still answers, the keys stay.
# On again: Tor back with the SAME two onion addresses, the API shows them, both onion web servers answer.
# After: flake.lock as it was — the rebuilds locked nothing from GitHub —, and the server reaches its configuration on GitHub.
set -uo pipefail
IP="" KEY=""
while [ $# -gt 0 ]; do case "$1" in
  --ip) IP=$2; shift 2 ;; --key) KEY=$2; shift 2 ;;
  *) echo "unknown argument: $1"; exit 2 ;;
esac; done
[ -n "$IP" ] && [ -f "$KEY" ] || { sed -n 2,16p "$0"; exit 2; }
SSHO=(-i "$KEY" -o IdentitiesOnly=yes -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o LogLevel=ERROR -o ConnectTimeout=10)
box(){ ssh -n "${SSHO[@]}" "root@$IP" "$@"; }
boxin(){ ssh "${SSHO[@]}" "root@$IP" "$@"; }   # with what comes on stdin
fails=0
ok(){ printf '  ok    %s\n' "$*"; }
bad(){ printf '  FAIL  %s\n' "$*"; fails=$((fails+1)); }
NIXC="nix --extra-experimental-features 'nix-command flakes'"

# a GraphQL call on the server itself, to its API at https://api.example.org (the token never leaves the server); its answer
# made compact (no blank after ':' or ','), for the patterns below
compact(){ python3 -c 'import json,sys
s = sys.stdin.read()
try: print(json.dumps(json.loads(s), separators=(",", ":")))
except ValueError: print(s)'; }
gql(){ boxin "t=\$(jq -r .api.token /etc/selfprivacy/secrets.json); curl -sk --max-time 60 --resolve api.example.org:443:127.0.0.1 \
  -H \"Authorization: Bearer \$t\" -H 'Content-Type: application/json' --data @- https://api.example.org/graphql" <<< "$1" | compact; }
q(){ python3 -c 'import json,sys; print(json.dumps({"query": sys.argv[1]}))' "$1"; }

state(){ gql "$(q 'query { system { settings { tor { enable onionAddress } } } services { allServices { id onionUrl } } }')"; }
switch_and_rebuild(){
  local want=$1
  local r; r=$(gql "$(q "mutation { system { changeTorSettings(settings: {enable: $want}) { success code enable onionAddress } } }")")
  echo "   changeTorSettings($want): $r" | sed -E 's/[a-z2-7]{56}\.onion/<onion>/g'
  python3 -c 'import json,sys; d=json.loads(sys.argv[1])["data"]["system"]["changeTorSettings"]; sys.exit(0 if d["success"] and d["enable"]==(sys.argv[2]=="true") else 1)' "$r" "$want" \
    && ok "changeTorSettings($want) taken" || bad "changeTorSettings($want): $r"
  r=$(gql "$(q 'mutation { system { runSystemRebuild { success code message job { uid } } } }')")
  local job; job=$(python3 -c 'import json,sys; print(json.loads(sys.argv[1])["data"]["system"]["runSystemRebuild"]["job"]["uid"])' "$r" 2>/dev/null)
  [ -n "$job" ] || { bad "runSystemRebuild gave no job: $r"; return 1; }
  local st=""; for _ in $(seq 1 120); do
    st=$(gql "$(q "query { jobs { getJob(jobId: \"$job\") { status statusText error } } }")")
    case "$st" in *'"status":"FINISHED"'*|*'"status":"ERROR"'*) break ;; esac; sleep 10
  done
  case "$st" in *'"status":"FINISHED"'*) ok "the rebuild job finished" ;; *) bad "the rebuild job: $st"; box 'journalctl -u sp-nixos-rebuild -n 40 --no-pager' | tail -40 ;; esac
}

echo "== before: /etc/nixos as the stick and the API's first start left it"
LOCK0=$(box 'cat /etc/nixos/flake.lock') || LOCK0=""
unpinned=$(box "$NIXC eval --impure --json --expr 'builtins.attrNames (import /etc/nixos/flake.nix).inputs'" | python3 -c '
import json, sys
names = json.load(sys.stdin); lock = json.loads(sys.argv[1]); pinned = lock["nodes"][lock["root"]]["inputs"]
print(" ".join(n for n in names if n not in pinned))' "$LOCK0") || unpinned="(could not read /etc/nixos/flake.nix and flake.lock)"
[ -z "$unpinned" ] && ok "flake.lock pins every input of flake.nix: a rebuild locks nothing from GitHub" \
  || bad "inputs the server's flake.lock does not pin — its first rebuild locks them from GitHub: $unpinned"

echo "== the server's nightly clean-up (nix-gc.service), as on any day after the install"
NAR=$(python3 -c 'import json,sys; l=json.loads(sys.argv[1]); print(l["nodes"][l["nodes"][l["root"]]["inputs"]["selfprivacy-nixos-config"]]["locked"]["narHash"])' "$LOCK0" 2>/dev/null)
CONFPATH=$(box "nix-store --print-fixed-path --recursive sha256 '$NAR' source" 2>/dev/null)
case "$CONFPATH" in /nix/store/*-source) ;; *) bad "could not work out the store path of the configuration's source from flake.lock"; CONFPATH=/nix/store/none ;; esac
box 'systemctl start nix-gc.service' && ok "nix-gc.service ran" || bad "nix-gc.service failed"
if box "test -e '$CONFPATH'"; then echo "   (the configuration's source, ${CONFPATH:11:9}…, is still in the store: something the running system keeps names it)"
else echo "   (the configuration's source, ${CONFPATH:11:9}…, is out of the store: the first rebuild fetches it from GitHub)"; fi

echo "== before: Tor on (from the stick)"
s0=$(state); echo "   $s0" | sed -E 's/[a-z2-7]{56}\.onion/<onion>/g'
API0=$(box 'cat /var/lib/tor/onion/selfprivacy-api/hostname'); NC0=$(box 'cat /var/lib/tor/onion/nextcloud/hostname')
case "$s0" in *"\"onionAddress\":\"$API0\""*) ok "the API shows its onion" ;; *) bad "the API's onion not shown: $s0" ;; esac
case "$s0" in *"\"onionUrl\":\"https://$NC0\""*) ok "Nextcloud's onionUrl" ;; *) bad "Nextcloud's onionUrl not shown" ;; esac

echo "== the app switches Tor off (changeTorSettings + rebuild)"
switch_and_rebuild false
box 'test ! -e /etc/systemd/system/tor.service' && ok "no Tor unit any more" || bad "the Tor unit is still there"
box 'systemctl is-active --quiet tor.service' && bad "Tor still runs" || ok "Tor does not run"
box "ss -Hltn | grep -qE '127.0.0.1:744[34] '" && bad "something still listens on 7443/7444" || ok "nothing on 7443/7444"
s1=$(state); echo "   $s1" | sed -E 's/[a-z2-7]{56}\.onion/<onion>/g'
case "$s1" in *'"tor":{"enable":false,"onionAddress":null}'*) ok "the API: Tor off, no address" ;; *) bad "the API after off: $s1" ;; esac
case "$s1" in *'.onion'*) bad "an onion address still shown" ;; *) ok "no onion link for any service" ;; esac
box 'jq -e ".tor.enable == false" /etc/nixos/userdata.json >/dev/null' && ok "userdata.json: tor.enable false (kept)" || bad "userdata.json tor"
code=$(box "curl -sk -o /dev/null -w '%{http_code}' --resolve api.example.org:443:127.0.0.1 https://api.example.org/api/version")
[ "$code" = 200 ] && ok "https still answers (the first way in)" || bad "https after off: $code"
box 'test -s /var/lib/tor/onion/selfprivacy-api/hs_ed25519_secret_key' && ok "the onion keys stay on the disk" || bad "the API's onion key is gone"

echo "== the app switches Tor on again"
switch_and_rebuild true
box 'systemctl is-active --quiet tor.service' && ok "Tor runs again" || bad "Tor does not run"
API1=$(box 'cat /var/lib/tor/onion/selfprivacy-api/hostname'); NC1=$(box 'cat /var/lib/tor/onion/nextcloud/hostname')
[ "$API1" = "$API0" ] && [ "$NC1" = "$NC0" ] && ok "the same two onion addresses as before" || bad "the addresses changed"
s2=""; for _ in $(seq 1 30); do s2=$(state); case "$s2" in *"\"onionAddress\":\"$API0\""*) break ;; esac; sleep 2; done
case "$s2" in *"\"onionAddress\":\"$API0\""*) ok "the API shows its onion again" ;; *) bad "the API after on: $s2" ;; esac
case "$s2" in *"\"onionUrl\":\"https://$NC0\""*) ok "Nextcloud's onionUrl again" ;; *) bad "Nextcloud's link after on: $s2" ;; esac
v=$(box "for i in \$(seq 1 30); do curl -sk --max-time 10 --connect-to ::127.0.0.1:7444 https://$NC0/status.php && break; sleep 2; done")
case "$v" in *'"installed":true'*) ok "Nextcloud answers at its onion's web server again" ;; *) bad "Nextcloud's onion: $v" ;; esac
c=$(box "curl -sk -o /dev/null -w '%{http_code}' --connect-to ::127.0.0.1:7443 https://$API0/api/version")
[ "$c" = 200 ] && ok "the API answers at its onion's web server again" || bad "the API's onion web server: $c"

echo "== after: /etc/nixos; then the configuration's address on GitHub (asked only now, so the rebuilds had no help from it)"
[ -n "$LOCK0" ] && [ "$(box 'cat /etc/nixos/flake.lock')" = "$LOCK0" ] && ok "flake.lock as it was: the rebuilds locked nothing from GitHub" \
  || bad "the rebuilds changed flake.lock (an input was locked from GitHub)"
if box "test -e '$CONFPATH'"; then ok "the configuration's source is in the store (${CONFPATH:11:9}…, the commit flake.lock names)"
else bad "the configuration's source is not in the store after the rebuilds"; fi
CONFURL=$(box "$NIXC eval --impure --raw --expr '(import /etc/nixos/flake.nix).inputs.selfprivacy-nixos-config.url'")
head=$(box "$NIXC flake metadata --refresh --json '$CONFURL' 2>/run/sp-switch-test.err" | python3 -c 'import json,sys; print(json.load(sys.stdin)["locked"]["rev"])' 2>/dev/null)
[ -n "$head" ] && ok "the server reaches its configuration on GitHub ($CONFURL: ${head:0:9})" \
  || { bad "the server cannot fetch its configuration ($CONFURL)"; box 'tail -5 /run/sp-switch-test.err'; }

echo; [ "$fails" = 0 ] && echo "tor switch: all ok" || echo "tor switch: $fails FAILED"
[ "$fails" = 0 ]
