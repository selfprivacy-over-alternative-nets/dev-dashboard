#!/usr/bin/env bash
# req 214: the app itself chooses the second way in — the L3 flow flutter/torroute_flow_test.dart against a server installed
# from a stick for the made-up example.org that is still on the network (tools/test_usb_vm.sh … --keep), in two phases:
#
#   bash tools/test_app_tor_route.sh --ip <server ip> --key <its ssh key> --app <app checkout> --phase choose|tor-only --out <dir>
#                                    [--tor-standin <port>]
#
#   choose    example.org leads to the server: the app starts over https, learns the onion address from the server, the
#             icon top right appears, the sheet takes this device over Tor, Nextcloud's page shows Nextcloud's own onion.
#   tor-only  (after choose, the same --out) example.org leads nowhere (192.0.2.1, TEST-NET-1: nothing leaves this computer):
#             the app starts on the way it kept, Tor, and loads real server details over Tor alone.
#
# The app runs headless (Xvfb :97) in a mount namespace of its own whose /etc/hosts names example.org — no sudo, nothing of
# this computer's own /etc/hosts changes; its data in <out>/xdg, never in ~/.local/share/selfprivacy (a debug build with
# a server named on its command line removes every other saved server). Needs a Tor client on 127.0.0.1:9050 (the app's
# port) and the app's `nix develop .#linux` shell. The app checkout's pubspec files are restored byte for byte at the end.
#
# --tor-standin <port>: for a network that keeps Tor out (a Tor client there stays at "Bootstrapped 5%"). The app then goes
# to tools/onion_socks_standin.py on 127.0.0.1:<port> (built with SOCKS_PORT=<port>; a Tor client on 9050 may stay), which
# hands the two onion names to the server's onion web servers over an SSH forward, as Tor hands an onion connection to the
# service's target. NOT the Tor network: everything of ours is in the test, Tor's own part (descriptors, circuits) is not.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
IP="" KEY="" APP="" PHASE="" OUT="" STANDIN=""
while [ $# -gt 0 ]; do case "$1" in
  --ip) IP=$2; shift 2 ;; --key) KEY=$2; shift 2 ;; --app) APP=$2; shift 2 ;; --phase) PHASE=$2; shift 2 ;; --out) OUT=$2; shift 2 ;;
  --tor-standin) STANDIN=$2; shift 2 ;;
  *) echo "unknown argument: $1"; exit 2 ;;
esac; done
[ -n "$IP" ] && [ -f "$KEY" ] && [ -f "$APP/pubspec.yaml" ] && [ -n "$OUT" ] || { sed -n 2,16p "$0"; exit 2; }
case "$PHASE" in choose) TO=$IP ;; tor-only) TO=192.0.2.1 ;; *) echo "--phase choose|tor-only"; exit 2 ;; esac
FLOW="$HERE/../flutter/torroute_flow_test.dart"
SOCKS=9050
if [ -n "$STANDIN" ]; then
  [[ $STANDIN =~ ^[0-9]+$ ]] && [ "$STANDIN" != 9050 ] || { echo "--tor-standin <port>: a free port other than 9050"; exit 2; }
  for p in "$STANDIN" $((STANDIN+1)) $((STANDIN+2)); do
    ! ss -Hltn | grep -q "127.0.0.1:$p " || { echo "--tor-standin $STANDIN: 127.0.0.1:$p is taken (the stand-in uses <port> and the two after it)"; exit 2; }
  done
  SOCKS=$STANDIN
else
  ss -Hltn | grep -q '127.0.0.1:9050 ' || { echo "no Tor client on 127.0.0.1:9050 (the app's port): start one first"; exit 2; }
fi
mkdir -p "$OUT/xdg" "$OUT/shots" "$OUT/tmp"
SSHO=(-i "$KEY" -o IdentitiesOnly=yes -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o LogLevel=ERROR -o ConnectTimeout=10)
TOKEN=$(ssh -n "${SSHO[@]}" "root@$IP" 'jq -r .api.token /etc/selfprivacy/secrets.json')
ONION=$(ssh -n "${SSHO[@]}" "root@$IP" 'cat /var/lib/tor/onion/selfprivacy-api/hostname')
NC=$(ssh -n "${SSHO[@]}" "root@$IP" 'cat /var/lib/tor/onion/nextcloud/hostname')
[ ${#TOKEN} -gt 20 ] && [[ $ONION == *.onion ]] && [[ $NC == *.onion ]] || { echo "could not read the token and the two onion addresses from the server"; exit 3; }
echo "server $IP: the API's onion ${ONION:0:8}…${ONION: -12}, Nextcloud's ${NC:0:8}…${NC: -12}; example.org -> $TO"
H="$OUT/hosts.$PHASE"
printf '127.0.0.1 localhost\n::1 localhost\n%s api.example.org cloud.example.org example.org\n' "$TO" > "$H"

cp "$APP/pubspec.yaml" "$OUT/pubspec.yaml.bak"; cp "$APP/pubspec.lock" "$OUT/pubspec.lock.bak"
had_it=""; [ -d "$APP/integration_test" ] && had_it=1
XVFB="" FWD="" STAND=""
restore() {
  [ -z "$STAND" ] || kill "$STAND" 2>/dev/null || true
  [ -z "$FWD" ] || kill "$FWD" 2>/dev/null || true
  cp "$OUT/pubspec.yaml.bak" "$APP/pubspec.yaml"; cp "$OUT/pubspec.lock.bak" "$APP/pubspec.lock"
  rm -f "$APP/integration_test/torroute_flow_test.dart"; [ -n "$had_it" ] || rmdir "$APP/integration_test" 2>/dev/null || true
  [ -z "$XVFB" ] || kill "$XVFB" 2>/dev/null || true
}
trap restore EXIT
grep -q "integration_test:" "$APP/pubspec.yaml" || python3 - "$APP/pubspec.yaml" <<'PY'
import sys
p = sys.argv[1]; s = open(p).read()
a = "  flutter_test:\n    sdk: flutter\n"; add = "  integration_test:\n    sdk: flutter\n"
s = s.replace(a, a + add, 1) if a in s else s.replace("dev_dependencies:\n", "dev_dependencies:\n" + add, 1)
open(p, "w").write(s)
PY
mkdir -p "$APP/integration_test"; cp "$FLOW" "$APP/integration_test/torroute_flow_test.dart"

if [ -n "$STANDIN" ]; then
  A=$((STANDIN+1)) N=$((STANDIN+2))
  ssh -N -o ExitOnForwardFailure=yes "${SSHO[@]}" -L "127.0.0.1:$A:127.0.0.1:7443" -L "127.0.0.1:$N:127.0.0.1:7444" "root@$IP" & FWD=$!
  python3 "$HERE/onion_socks_standin.py" --listen "127.0.0.1:$STANDIN" --map "$ONION=127.0.0.1:$A" --map "$NC=127.0.0.1:$N" \
    > "$OUT/standin.$PHASE.log" 2>&1 & STAND=$!
  for _ in $(seq 1 50); do ss -Hltn | grep -q "127.0.0.1:$STANDIN " && ss -Hltn | grep -q "127.0.0.1:$N " && break; sleep 0.2; done
  ss -Hltn | grep -q "127.0.0.1:$STANDIN " && ss -Hltn | grep -q "127.0.0.1:$N " || { echo "the stand-in or the SSH forward did not start"; exit 4; }
  echo "NOT the Tor network: the app's SOCKS port is a stand-in on 127.0.0.1:$STANDIN that hands the two onion names to the"
  echo "server's onion web servers (its 127.0.0.1:7443 and :7444, over SSH), as Tor hands an onion connection to its target"
fi

Xvfb :97 -screen 0 1280x800x24 -nolisten tcp > "$OUT/xvfb.log" 2>&1 & XVFB=$!
sleep 2
# two namespaces: root in the first, only to put the hosts file over /etc/hosts; the app then runs as this user again in a
# second one inside it (the same mount namespace), so the keyring over D-Bus knows it
cat > "$OUT/in-namespace.sh" <<'IN'
set -e
mount --bind "$SP_HOSTS" /etc/hosts
getent hosts api.example.org | grep -q "^$SP_TO " || { echo "the hosts file did not take"; exit 9; }
exec /usr/bin/unshare --user --map-user="$SP_UID" --map-group="$SP_GID" bash "$SP_OUT/as-user.sh"
IN
cat > "$OUT/as-user.sh" <<'IN'
set -e
export DISPLAY=:97 GDK_BACKEND=x11 LIBGL_ALWAYS_SOFTWARE=1 XDG_DATA_HOME="$SP_OUT/xdg" SHOT_DIR="$SP_OUT/shots" SHOT_SIZE=1280x800
export TORROUTE_PHASE="$SP_PHASE" EXPECT_ONION="$SP_ONION" EXPECT_NC_ONION="$SP_NC"
exec flutter test integration_test/torroute_flow_test.dart -d linux --dart-define=HTTPS_DOMAIN=example.org \
  --dart-define=API_TOKEN="$SP_TOKEN" --dart-define=SOCKS_PORT="$SP_SOCKS"
IN
cd "$APP"
export TMPDIR="$OUT/tmp" FLUTTER_SUPPRESS_ANALYTICS=true SP_OUT="$OUT" SP_HOSTS="$H" SP_TO="$TO" SP_PHASE="$PHASE" SP_ONION="$ONION" \
  SP_NC="$NC" SP_TOKEN="$TOKEN" SP_UID="$(id -u)" SP_GID="$(id -g)" SP_SOCKS="$SOCKS"
nix develop .#linux -c bash -c '
  set -e
  export FLUTTER_ROOT=$(dirname $(dirname $(readlink -f $(which flutter))))
  flutter config --enable-linux-desktop >/dev/null 2>&1
  flutter pub get > "$SP_OUT/pub-get.log" 2>&1
  /usr/bin/unshare --user --map-root-user --mount bash "$SP_OUT/in-namespace.sh"
'
