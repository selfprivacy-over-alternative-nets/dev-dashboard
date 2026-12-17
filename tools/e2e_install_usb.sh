#!/usr/bin/env bash
# ONE-CHAIN usb install+verify for catalog test case: install.usb
#
#   the installer image + everything this install needs → the stick  ->  you start the SERVER from it: the stick installs
#   SelfPrivacy for your domain BY ITSELF (nothing is typed on the server)  ->  the server is found by its key, stamped with
#   its build identity and verified.  No separate steps; one chain.
#
# What the user gives (req 190): the stick, the domain and the transport — `./dash run install --to-usb <path> --domain <name>`
# derives the rest, prints every value and records the whole line. Nothing is guessed, nothing comes from this computer's checkouts:
#   USB_DEV    the stick's block device (dash shows it with the other removable drives and has it confirmed by name; ERASED)
#   DOMAIN     the server's public name (checked: syntax, and a DuckDNS name must exist)     TRANSPORT  https | none
#   KEY        this install's FRESH key pair (dash makes it); its public half goes INTO the installer image (/sp/authorized_keys),
#              so the live installer and the installed server trust that key and nothing else over SSH
#   ISO_FLAKE  the installer image, built/fetched from the PUBLIC repo (reproducible from any device)
#   FLAKE      what the box is stamped with: that flake's lock, read from git (nix flake metadata) — no deployer checkout needed
#   IP / MAC   discovered after you start the server: it is the one host on the LAN that accepts this install's key (IP may be given)
# What the STICK is given, so that it installs by itself and the server comes live with nothing typed on it (req 193):
#   the domain, the key; TARGET_DISK = only (default: the server's ONE internal disk is erased without a question — never a disk
#   of this computer) | ask (the stick waits for the disk's name: asked here) | <the disk's serial number> (that disk, without a
#   question — a serial number stays the same, a name like sda can be another disk at the next start: a name is refused here);
#   TOR = on (default: the server is also an onion service, the second way in — req 209) | off (dash: --no-tor, req 214: https
#   only, no Tor on the server at all; the app's Server ▸ Settings switches it on later) — /sp/tor, the installer's "tor" in userdata.json;
#   and the credentials — every one the server needs (req 193: nothing typed on the server): API_TOKEN (the app's token: dash
#   makes it; run directly, this chain makes one), WIFI_SSID + WIFI_PSK (the server on wifi), CF_TUNNEL_TOKEN (the Cloudflare
#   tunnel starts with the server), TAILSCALE_AUTHKEY (the server's one-time key: it joins your tailnet at its first start),
#   B2_BUCKET_ID + B2_BUCKET_NAME + B2_SERVER_KEY_ID + B2_SERVER_KEY + SP_BACKUP_MODE + SP_BACKUP_SECRET (the backups to Backblaze:
#   switched on by the server at its first start), DUCKDNS_TOKEN (Direct IPv6 + DuckDNS: the server keeps its name's AAAA record
#   pointed at itself). dash asks the secrets hidden, reads them from your KeePass database or makes
#   them; here they come in the environment, never on a command line. They go into one block after the image, which the
#   installer wipes off the stick once they are on the server.
# A required value that is missing fails fast telling you what to set. Runs directly too (same env, no dash).
# For the test (tools/test_usb_vm.sh): SP_STICK_FILE=<file> is written instead of a USB drive, SP_STICK_READY=<program> then
# gets that file (a VM starts from it).
# Without a stick (verify item 58: the LAN-cable and wifi install lines) — INSTALL_VIA=cable | router, NETBOOT_PORT=<this computer's
# network port>: the same installer is started on the server over the network (tools/netboot_lib.sh; the backend's packages.netboot,
# NETBOOT=<a prebuilt one> or built from NETBOOT_FLAKE), and this computer hands it what the stick would carry — /sp and the
# credentials, over SSH, into its memory. cable: a cable from NETBOOT_PORT straight to the server (this computer is its DHCP server
# and its way to the internet during the install; afterwards its cable goes into your router). router: this computer and the
# server on your router's network (NETBOOT_PORT: this computer's port on it, its wifi) — your router hands out the addresses, this
# computer answers only the network boot. From step 4 on it is the stick's chain.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
. "$HERE/install_lib.sh"
. "$HERE/prompt_lib.sh"
. "$HERE/onion_lib.sh"      # the second way in, Tor (req 209): the last step

DOMAIN=${DOMAIN:?required: the public domain of the server, e.g. DOMAIN=yourname.duckdns.org (dash: --domain)}
TRANSPORT=${TRANSPORT:?required: https | none (install-only); dash derives https from --domain}
KEY=${KEY:?required: the ssh key of THIS install, e.g. KEY=~/.ssh/selfprivacy-<domain>-<date>_ed25519 (dash makes a fresh one)}
SP_STICK_FILE=${SP_STICK_FILE:-}; SP_STICK_READY=${SP_STICK_READY:-}
VIA=${INSTALL_VIA:-usb}                                # usb | cable | router (verify item 58: no stick — over the network)
case "$VIA" in
  usb) [ -n "$SP_STICK_FILE" ] || USB_DEV=${USB_DEV:?required: the block device of the stick to WRITE (ERASED), e.g. USB_DEV=/dev/sdb (dash: --to-usb <path> shows + confirms it)} ;;
  cable|router) NETBOOT_PORT=${NETBOOT_PORT:?required: the network port of this computer the server starts through (dash: --over-cable <port> or --over-wifi <port>)}
                . "$HERE/netboot_lib.sh" ;;
  *) echo "INSTALL_VIA=$VIA: usb (a stick), cable (a cable from this computer to the server) or router (through your router)"; exit 1 ;;
esac
net(){ [ "$VIA" != usb ]; }
THE=$(net && echo "the installer" || echo "the stick")   # (what installs, in the lines you read)
USB_DEV=${USB_DEV:-}
DOMAIN=${DOMAIN,,}
KEY=${KEY/#\~/$HOME}
PUBKEY=${PUBKEY:-$KEY.pub}
ISO_FLAKE=${ISO_FLAKE:-github:selfprivacy-over-alternative-nets/Manager-Ubuntu-SelfPrivacy-over-alternative-nets?dir=backend#packages.x86_64-linux.default}
! net || ISO_FLAKE=$NETBOOT_FLAKE                     # (over the network: the same backend's packages.netboot)
FLAKE=${FLAKE:-${ISO_FLAKE%%#*}}                       # the stamp's pins: the image's own flake, from git
ISO=${ISO:-}                                           # a prebuilt installer .iso; else built/fetched from ISO_FLAKE
IP=${IP:-}; MAC=${MAC:-}                               # optional: IP is tried first; else the box is discovered by the key
USB_CONFIRMED=${USB_CONFIRMED:-}                       # = USB_DEV when dash already showed the drive and had it confirmed
TARGET_DISK=${TARGET_DISK:-only}                       # only | ask | <the disk's serial number>
WIFI_SSID=${WIFI_SSID:-}; WIFI_PSK=${WIFI_PSK:-}; CF_TUNNEL_TOKEN=${CF_TUNNEL_TOKEN:-}; TAILSCALE_AUTHKEY=${TAILSCALE_AUTHKEY:-}
API_TOKEN=${API_TOKEN:-$(od -An -tx1 -N32 /dev/urandom | tr -d ' \n')}   # the app's token (64 hex, as the server made it before): dash makes it
B2_BUCKET_ID=${B2_BUCKET_ID:-}; B2_BUCKET_NAME=${B2_BUCKET_NAME:-}; B2_SERVER_KEY_ID=${B2_SERVER_KEY_ID:-}; B2_SERVER_KEY=${B2_SERVER_KEY:-}
SP_BACKUP_MODE=${SP_BACKUP_MODE:-}; SP_BACKUP_SECRET=${SP_BACKUP_SECRET:-}; DUCKDNS_TOKEN=${DUCKDNS_TOKEN:-}
[ -z "$DUCKDNS_TOKEN" ] || [[ "$DUCKDNS_TOKEN" =~ ^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$ ]] || { echo "DUCKDNS_TOKEN: 8-4-4-4-12 hex digits (dash asks it)"; exit 1; }
[[ "$API_TOKEN" =~ ^[A-Za-z0-9_-]{32,256}$ ]] || { echo "API_TOKEN: 32 to 256 letters, digits, - and _ (dash makes it)"; exit 1; }
if [ -n "$B2_SERVER_KEY$SP_BACKUP_SECRET" ]; then   # the backups' settings: all of them, or none
  for _v in B2_BUCKET_ID B2_BUCKET_NAME B2_SERVER_KEY_ID B2_SERVER_KEY SP_BACKUP_MODE SP_BACKUP_SECRET; do
    [ -n "${!_v}" ] || { echo "$_v is not set: the backups go on the stick with all their settings (dash: --backup backblaze)"; exit 1; }
  done
fi
TOR=${TOR:-on}                                         # on | off (req 214: dash's --no-tor)
case "$TOR" in on|off) ;; *) echo "TOR=$TOR: on (the server is also an onion service) or off (https only; dash: --no-tor)"; exit 1 ;; esac
SETUP=${SP_SETUP:-$(case "$VIA" in usb) echo usb ;; cable) echo cable ;; router) echo wifi ;; esac)-$( [ -n "$WIFI_SSID" ] && echo 0d || echo 0a )}
CACHE=${SP_CACHE:-$HOME/.cache/selfprivacy-usb}        # images live on disk, not in /tmp (RAM)
SSHO="-i $KEY -o IdentitiesOnly=yes -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o LogLevel=ERROR -o ConnectTimeout=6 -o ServerAliveInterval=15 -o ServerAliveCountMax=4"   # IdentitiesOnly: the box trusts THIS key only; an agent offering other keys first gets cut off (MaxAuthTries)
export NIX_CONFIG='experimental-features = nix-command flakes'
sp_show_init   # colours (a terminal, or dash says so) and how progress is drawn
say(){ sp_progress_end; printf '\n%s== %s ==%s\n' "$C_STEP" "$*" "$C_0"; }
# req 216: under dash (SP_RUN_LOG) a step that went right says so in the run's log only; what you do, and what went wrong, shows
quiet(){ sp_progress_end; sp_detail ""; sp_detail "== $* =="; }
good(){ printf '%s%s%s\n' "$C_OK" "$*" "$C_0"; }     # a step's good news
act(){ printf '%s%s%s\n' "$C_WARN" "$*" "$C_0"; }    # something YOU do now
# (-n: ssh never takes what you type for the chain; timeout: a server that takes the connection and then answers nothing —
#  an installer whose stick was just pulled — must not stall the chain)
ssh_ok(){ timeout 20 ssh -n $SSHO -o BatchMode=yes "root@$1" true 2>/dev/null; }
box(){ timeout 60 ssh -n $SSHO -o BatchMode=yes "root@$IP" "$@"; }
st(){ box 'sp-install status' 2>/dev/null | sed -n "s/^$1=//p" || true; }   # one value of the installer's state (empty when it does not answer)

sp_detail "ran as (every value written out):"
sp_detail "  DOMAIN=$DOMAIN TRANSPORT=$TRANSPORT KEY=$KEY $(net && echo "INSTALL_VIA=$VIA NETBOOT_PORT=$NETBOOT_PORT ")${USB_DEV:+USB_DEV=$USB_DEV }${SP_STICK_FILE:+SP_STICK_FILE=$SP_STICK_FILE }TARGET_DISK=$TARGET_DISK $(net && echo "NETBOOT_FLAKE=$NETBOOT_FLAKE${NETBOOT:+ NETBOOT=$NETBOOT}" || echo "ISO_FLAKE=$ISO_FLAKE") FLAKE=$FLAKE${IP:+ IP=$IP}${MAC:+ MAC=$MAC}${WIFI_SSID:+ WIFI_SSID=${WIFI_SSID@Q} WIFI_PSK=<hidden>}${CF_TUNNEL_TOKEN:+ CF_TUNNEL_TOKEN=<hidden>} bash tools/e2e_install_usb.sh"
[ -f "$KEY" ] && [ -f "$PUBKEY" ] || { echo "KEY=$KEY needs its public half at $PUBKEY (dash makes both: ./dash run install --to-usb … --domain …)"; exit 1; }
is_domain "$DOMAIN" || { echo "DOMAIN='$DOMAIN' is not a domain name (like yourname.duckdns.org or example.org)"; exit 1; }
case "$TRANSPORT" in
  https|none) ;;
  onion) echo "TRANSPORT=onion: the stick installs the HTTPS server for your domain; the backend has no Tor configuration for a real computer yet"; exit 1 ;;
  *) echo "TRANSPORT='$TRANSPORT' is not https or none"; exit 1 ;;
esac
if is_disk_name "$TARGET_DISK"; then
  echo "TARGET_DISK=$TARGET_DISK is a disk's NAME: the server gives its disks their names anew at every start, so $TARGET_DISK can be another"
  echo "disk when the stick starts it. Give the disk's serial number (printed on its label; 'ask' lists them), or 'ask', or 'only'."
  exit 1
fi
[[ "$TARGET_DISK" =~ ^[A-Za-z0-9_.:+-]+$ ]] || { echo "TARGET_DISK='$TARGET_DISK' is not only, ask or a disk's serial number"; exit 1; }
if [ -n "$WIFI_SSID" ]; then
  [[ "$WIFI_SSID" != *$'\n'* ]] && [ "${#WIFI_SSID}" -le 32 ] || { echo "WIFI_SSID is not a wifi name (1 to 32 characters, one line)"; exit 1; }
  [ -n "$WIFI_PSK" ] || { echo "WIFI_SSID=$WIFI_SSID needs its password in WIFI_PSK (dash asks it hidden, or reads it from your KeePass database)"; exit 1; }
  is_wpa_psk "$WIFI_PSK" && [[ "$WIFI_PSK" != *$'\n'* ]] || { echo "WIFI_PSK is not a wifi password (8 to 63 characters, or a 64-character hex key)"; exit 1; }
fi
[[ "$CF_TUNNEL_TOKEN" != *[[:space:]]* ]] || { echo "CF_TUNNEL_TOKEN holds a space: give the token only (the long eyJ… word)"; exit 1; }
sp_domain_look "$DOMAIN" || exit 1   # (the placeholder selfprivacy.box is not looked up: the route names the server)

# Box build-identity JSON: dash's full $DEV_TEST_STAMP (repos, pins, state) when it runs the chain, else the flake's pins from git;
# always with the flake, its revision and the moment.
stamp_json(){
  local base; base=$(sp_pins_from_flake "$FLAKE")
  DEV_TEST_STAMP="${DEV_TEST_STAMP:-}" BASE="$base" python3 - <<'PY'
import os, json, datetime
b = json.loads(os.environ["BASE"])
d = json.loads(os.environ["DEV_TEST_STAMP"]) if os.environ.get("DEV_TEST_STAMP") else {}
# What was installed is what the IMAGE's flake pins — not what a lock on the installing computer says: dash hands over its own
# view (DEV_TEST_STAMP), and for an image from the public repo that view has no pins at all ("pins": {}). An empty set must not
# win: a stamp without pins makes every later check of this server say "installed from other code".
real = {k: v for k, v in (b.get("pins") or {}).items() if v and v != "unknown"}
d["pins"] = real or d.get("pins") or {}
d["flake"] = b["flake"]; d["flake_revision"] = b.get("revision", "")
d["deployed_at"] = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
for k, v in d["pins"].items():
    d[k] = v   # (top level too: where dash's check of the server reads them)
print(json.dumps(d))
PY
}

# wifi setups (usb-0d/0c) need a wifi spec; confirm the SSID is in range without disturbing the
# current connection (scan only). Internet-through-it can't be checked without connecting.
wifi_preflight(){
  [ -n "$WIFI_SSID" ] || return 0
  if command -v nmcli >/dev/null 2>&1; then
    if nmcli -t -f SSID dev wifi list 2>/dev/null | grep -qxF "$WIFI_SSID"; then
      sp_detail "   wifi '$WIFI_SSID' is in range ✓ (internet via it not verified — that needs connecting)"
    else
      echo "   ⚠ wifi '$WIFI_SSID' is NOT visible in a scan — aborting."; return 1
    fi
  else
    sp_detail "   (nmcli unavailable — cannot scan for wifi '$WIFI_SSID'; skipping check)"
  fi
}

if [ -n "${SP_RUN_LOG:-}" ]; then   # (req 216: under dash steps 0 and 1 are quiet — their section, on the screen)
  if net; then say "Building the network installer"; else say "Building the USB stick"; fi
fi
quiet "0. preflight — setup availability ($(net && echo "network port $NETBOOT_PORT" || echo USB) + wifi spec)"
wifi_preflight || exit 1
if net; then
  [ -e "/sys/class/net/$NETBOOT_PORT" ] || { echo "NETBOOT_PORT $NETBOOT_PORT is not a network port of this computer (ip link shows them) — nothing started."; exit 1; }
  sp_detail "   (no stick: the installer starts on the server over the network, through $NETBOOT_PORT — $( [ "$VIA" = cable ] && echo "a cable straight to the server" || echo "your router's network"))"
elif [ -n "$SP_STICK_FILE" ]; then
  STICK=$SP_STICK_FILE; export SP_SUDO=""
  sp_detail "   (test: the stick is the file $STICK)"
else
  STICK=$USB_DEV
  [ -b "$USB_DEV" ] || { echo "USB_DEV '$USB_DEV' is not a block device — is the stick plugged in? aborting."; exit 1; }
  if sp_system_disks | grep -qxF "$USB_DEV"; then echo "USB_DEV $USB_DEV is a disk THIS computer runs from — not a stick. Nothing erased."; exit 1; fi
  STICK_IDENT=$(sp_disk_ident "$USB_DEV")   # the drive as it is now: the same one must be there when it is written (the image takes minutes)
fi

quiet "1. the installer image, from the public repo, with what this install needs"
mkdir -p "$CACHE"
NB=${NETBOOT:-}                                        # (over the network: a prebuilt packages.netboot, or built here)
if net; then
  if [ -z "$NB" ]; then sp_detail "   building/fetching the network installer from $NETBOOT_FLAKE (nix build) ..."; sp_netboot_build || exit 1
  else sp_detail "   the network installer: $NB (given)"; fi
  [ -f "$NB/initrd" ] && [ -f "$NB/bzImage" ] || { echo "no network installer at '$NB' — NETBOOT=<the backend's packages.netboot> or NETBOOT_FLAKE=<flake#attr>"; exit 1; }
  ISO_FLAKE=$NETBOOT_FLAKE
elif [ -z "$ISO" ]; then
  sp_detail "   building/fetching the installer image from $ISO_FLAKE (nix build) ..."
  # one progress bar; the build's own log (mksquashfs, xorriso …) is kept in a file, and shown only when the build fails
  mkdir -p "$CACHE/image-logs"; IMG_LOG="$CACHE/image-logs/$(date +%Y%m%d-%H%M%S).log"; ( umask 077; : > "$IMG_LOG" )
  ls -1t "$CACHE/image-logs"/*.log 2>/dev/null | tail -n +11 | while IFS= read -r _old; do rm -f "$_old"; done   # (the newest ten stay)
  SP_DETAIL=$IMG_LOG; sp_build_reset; _rc=1   # (the loop runs in this shell: it knows how nix ended before it says what the build took)
  while IFS= read -r _l; do case "$_l" in "__sp_build_rc="*) _rc=${_l#*=} ;; *) sp_build_line "$_l" ;; esac
  done < <(nix build -L "$ISO_FLAKE" --out-link "$CACHE/iso" 2>&1 && echo "__sp_build_rc=0" || echo "__sp_build_rc=$?")
  SP_DETAIL=""
  if [ "$_rc" != 0 ]; then
    sp_progress_end
    echo "   ${C_BAD:-}the installer image could not be built${C_BAD:+${C_0:-}} — the last lines of its log ($IMG_LOG):"
    tail -n 30 "$IMG_LOG" | sed 's/^/     /'
    exit 1
  fi
  sp_build_end
  sp_detail "   (the image's whole build log: $IMG_LOG)"
  ISO=$(find -L "$CACHE/iso" -name '*.iso' 2>/dev/null | head -1)
fi
net || { [ -n "$ISO" ] && [ -f "$ISO" ]; } || { echo "no ISO found ('$ISO') — set ISO=<path> or ISO_FLAKE=<flake#attr>"; exit 1; }
net || sp_detail "   image: $ISO"
img_has(){ if net; then sp_nb_has "$NB" "$1"; else sp_iso_has "$ISO" "$1"; fi; }    # <path in the image>
img_cat(){ if net; then sp_nb_cat "$NB" "$1"; else sp_iso_cat "$ISO" "$1"; fi; }
img_lacks(){ if net; then sp_nb_lacks "$NB" "$@"; else sp_image_lacks "$ISO" "$@"; fi; }
# before anything is erased: can this image install by itself, for a real computer?
if ! img_has /selfprivacy-config/installer/sp-install.sh || ! img_has /selfprivacy-config/nixos/sp-server.nix \
   || ! img_has /selfprivacy-config/server/flake.nix; then
  echo "   this installer image cannot install by itself: it has no installer/sp-install.sh, nixos/sp-server.nix and server/flake.nix"
  echo "   (req 193; since req 207 the server is upstream SelfPrivacy's configuration with Nextcloud)."
  echo "   It was built from a backend older than this dev-dashboard — $ISO_FLAKE must carry them (the public repo's main)."
  exit 1
fi
# … and the second way in, Tor, as a setting (req 209, req 214): the server's configuration is our fork of selfprivacy-nixos-config
# (its tor/tor.nix reads "tor" in userdata.json — upstream's drops that key and has no Tor), and the installer writes /sp/tor into it
if ! img_cat /selfprivacy-config/server/flake.nix | grep -q 'selfprivacy-over-alternative-nets/selfprivacy-nixos-config' \
   || ! img_cat /selfprivacy-config/installer/sp-install.sh | grep -q 'tor_setting'; then
  echo "   this installer image has no Tor setting (req 214): its server configuration is not our fork of selfprivacy-nixos-config,"
  echo "   or its installer does not read /sp/tor — the server would get Tor neither on nor off as asked."
  echo "   It was built from a backend older than this dev-dashboard — $ISO_FLAKE must carry it (the public repo's main). Nothing was written."
  exit 1
fi
# … and what the route after the install needs from the installed system (req 203: dash hands the catalog entry's `image_needs`
# over as SP_IMAGE_NEEDS — for the Tailscale route the service that starts with the server)
if [ -n "${SP_IMAGE_NEEDS:-}" ]; then
  LACKS=$(img_lacks ${SP_IMAGE_NEEDS//,/ })
  if [ -n "$LACKS" ]; then
    echo "   this installer image lacks what ${SP_IMAGE_NEEDS_FOR:-the route after the install} needs on the installed server: $(echo $LACKS)"
    echo "   It was built from a backend older than this dev-dashboard — $ISO_FLAKE must carry it (the public repo's main). Nothing was written."
    exit 1
  fi
  sp_detail "   the image carries what ${SP_IMAGE_NEEDS_FOR:-the route after the install} needs: ${SP_IMAGE_NEEDS//,/, }"
fi
SPD=$(mktemp -d "${TMPDIR:-/tmp}/sp-stick.XXXXXX"); trap 'sp_countdown_end; rm -rf "$SPD"; ! net || sp_netboot_stop' EXIT   # what goes into /sp on the stick — no secret among it
printf '%s\n' "$DOMAIN" > "$SPD/domain"
printf '%s\n' "$TARGET_DISK" > "$SPD/disk"          # only | ask | a serial number: the stick decides by itself, nobody has to answer it
printf '%s\n' "$TOR" > "$SPD/tor"                    # on | off (req 214): userdata.json's "tor"
sp_never_erase "${USB_DEV:-}" > "$SPD/never-erase"
SECRET_NAMES="API_TOKEN"
[ -z "$CF_TUNNEL_TOKEN" ] || SECRET_NAMES="$SECRET_NAMES CF_TUNNEL_TOKEN"
[ -z "$WIFI_SSID" ] || SECRET_NAMES="$SECRET_NAMES WIFI_SSID WIFI_PSK"
[ -z "$TAILSCALE_AUTHKEY" ] || SECRET_NAMES="$SECRET_NAMES TAILSCALE_AUTHKEY"
[ -z "$B2_SERVER_KEY" ] || SECRET_NAMES="$SECRET_NAMES B2_BUCKET_ID B2_BUCKET_NAME B2_SERVER_KEY_ID B2_SERVER_KEY SP_BACKUP_MODE SP_BACKUP_SECRET"
[ -z "$DUCKDNS_TOKEN" ] || SECRET_NAMES="$SECRET_NAMES DUCKDNS_TOKEN"
# before anything is erased: the image's installer takes every one of them off the stick (an image older than this dev-dashboard
# would stop at the server: "the stick does not hold …")
_spi=$(img_cat /selfprivacy-config/installer/sp-install.sh)
_lacks=""; for _n in $SECRET_NAMES; do grep -q "$_n" <<< "$_spi" || _lacks="$_lacks $_n"; done
if [ -n "$_lacks" ]; then
  echo "   this installer image does not take$_lacks off the stick (req 193: every credential on the stick) — it was built from a"
  echo "   backend older than this dev-dashboard; $ISO_FLAKE must carry it (the public repo's main). Nothing was written."
  exit 1
fi
# … and over the network: it takes them from a file dash sends (/iso/sp/block), not from a stick
if net && ! grep -q 'on_net' <<< "$_spi"; then
  echo "   this network installer cannot take what the install needs over the network (/iso/sp/block) — it was built from a backend"
  echo "   older than this dev-dashboard; $NETBOOT_FLAKE must carry it (the public repo's main). Nothing was started."
  exit 1
fi
printf '%s\n' "$SECRET_NAMES" > "$SPD/secrets"
if ! net; then
  ISO_KEYED="$CACHE/installer-with-key.iso"
  sp_remaster_iso "$ISO" "$PUBKEY" "$ISO_KEYED" "domain=$SPD/domain" "disk=$SPD/disk" "tor=$SPD/tor" "never-erase=$SPD/never-erase" "secrets=$SPD/secrets" || exit 1
else
  cp "$PUBKEY" "$SPD/authorized_keys"   # (the installer has it from the boot line already; this copy is the very file the credentials are for)
fi
sp_detail "   the $(net && echo installer || echo stick) will install SelfPrivacy for $DOMAIN by itself; the disk it erases: $(
  case "$TARGET_DISK" in only) echo "the server's ONE internal disk, without a question (with several it asks)" ;; ask) echo "it asks for its name — here, on this computer" ;; *) echo "the one with the serial number $TARGET_DISK, without a question (no such disk in the server: it asks)" ;; esac)"
net || sp_detail "   never erased by this stick: the $(wc -l < "$SPD/never-erase") serial number(s) of this computer's own disks"
sp_detail "   credentials it $(net && echo "is handed" || echo carries): ${SECRET_NAMES:-none}"
if [ "$TOR" = on ]; then sp_detail "   Tor: on — the server is also an onion service, the second way in (switched off with --no-tor, or later in the app)"
else sp_detail "   Tor: off (--no-tor) — https only, no Tor on the server at all; the app's Server ▸ Settings ▸ Onion service (Tor) switches it on later"; fi

creds(){   # the credentials, NAME=value a line: from this run's memory onto the stick, or through SSH into the installer's memory
  printf 'API_TOKEN=%s\n' "$API_TOKEN"
  [ -z "$CF_TUNNEL_TOKEN" ] || printf 'CF_TUNNEL_TOKEN=%s\n' "$CF_TUNNEL_TOKEN"
  [ -z "$WIFI_SSID" ] || printf 'WIFI_SSID=%s\nWIFI_PSK=%s\n' "$WIFI_SSID" "$WIFI_PSK"
  [ -z "$TAILSCALE_AUTHKEY" ] || printf 'TAILSCALE_AUTHKEY=%s\n' "$TAILSCALE_AUTHKEY"
  [ -z "$B2_SERVER_KEY" ] || printf 'B2_BUCKET_ID=%s\nB2_BUCKET_NAME=%s\nB2_SERVER_KEY_ID=%s\nB2_SERVER_KEY=%s\nSP_BACKUP_MODE=%s\nSP_BACKUP_SECRET=%s\n' \
    "$B2_BUCKET_ID" "$B2_BUCKET_NAME" "$B2_SERVER_KEY_ID" "$B2_SERVER_KEY" "$SP_BACKUP_MODE" "$SP_BACKUP_SECRET"
  [ -z "$DUCKDNS_TOKEN" ] || printf 'DUCKDNS_TOKEN=%s\n' "$DUCKDNS_TOKEN"
  return 0
}

if net; then
say "2. this computer starts the server over the network: $NETBOOT_PORT"
sp_netboot_start "$VIA" "$NETBOOT_PORT" "$PUBKEY" || exit 1
say "3. start the SERVER from the network — it installs by itself"
if [ "$VIA" = cable ]; then act ">>> Connect a network cable from this computer's port $NETBOOT_PORT to the SERVER's network port, and switch the server on so that it starts from the network"
else act ">>> Put the SERVER's network cable into your router, and switch it on so that it starts from the network"; fi
echo
kw(){ printf '%s%s%s' "$C_WARN" "$*" "$C_0"; }
echo ">>> (its $(kw boot menu): often $(kw F12), $(kw F11), $(kw F9) or $(kw Esc) right after switching on — pick $(kw Network), $(kw PXE), $(kw IPv4)"
echo ">>> or the name of its network card; in its setup \"$(kw Network boot)\" or \"$(kw PXE)\" may have to be switched on first)."
[ "$TARGET_DISK" != ask ] || act ">>> It asks for the disk to erase — the question comes here, on this computer."
echo "Once it starts, wait and type nothing."
sp_detail "    Nothing is typed on the server: this computer hands it your domain${SECRET_NAMES:+ and the credentials} and it installs by itself."
echo
echo "waiting for the server to start from the network (up to 30 min) ..."
sp_netboot_wait 1800 || { echo "no computer started from the network within 30 minutes — is $( [ "$VIA" = cable ] && echo "the cable in, and the server's" || echo "the server's cable in your router, and its") network boot on? Nothing was erased. Run again."; exit 1; }
IP=$NB_IP; MAC=$NB_MAC
good ">>> the server loaded the installer: $IP (MAC $MAC) — it starts now (a minute or two)"
ok=""; for _ in $(seq 1 120); do ssh_ok "$IP" && { ok=1; break; }; sleep 3; done
[ -n "$ok" ] || { echo "the installer did not answer at root@$IP within 6 minutes (its SSH accepts only $KEY) — its screen says why. Nothing was erased."; exit 1; }
if [ "$VIA" = router ]; then   # your router's network: another computer may start from the network too — the one that did is shown, and confirmed
  what=$(box 'printf "%s %s" "$(cat /sys/class/dmi/id/sys_vendor 2>/dev/null)" "$(cat /sys/class/dmi/id/product_name 2>/dev/null)"' 2>/dev/null | tr -s ' ' || true)
  echo "   the computer that started from the network: ${what:-(it does not say its make)} — MAC $MAC, at $IP; its disks:"
  box 'lsblk -dno NAME,SIZE,MODEL,TRAN' 2>/dev/null | sed 's/^/     /' || true
  if [ "${NET_CONFIRMED:-}" = "$MAC" ]; then sp_detail "   (confirmed on the command line: NET_CONFIRMED=$MAC)"
  else
    while :; do
      echo "Is this your server, the one to put SelfPrivacy on? Type yes (blank = abort):"
      read -r _c || _c=""
      [ -n "$_c" ] || { echo "aborted — nothing erased."; exit 1; }
      [ "$_c" = yes ] && break
      echo "  type yes, or press Enter to abort."
    done
  fi
fi
creds | sp_netboot_hand_over "$IP" "$SPD" "$PUBKEY" || exit 1
else
say "2. write the stick (ERASED): $STICK"
echo
if [ -z "$SP_STICK_FILE" ]; then
  if [ "$USB_CONFIRMED" = "$USB_DEV" ]; then
    sp_detail "   (confirmed on the command line: dash showed this drive with the other removable drives, and ERASE was typed)"
  else
    echo "Block devices (the stick — NOT your system disk):"
    lsblk -dpno NAME,SIZE,MODEL,TRAN 2>/dev/null | sed 's/^/   /'
    echo "About to ERASE ${USB_DEV} and write ${ISO_KEYED}."
    # Rule (req 142): a mismatched device path RE-ASKS (a typo shouldn't drop the whole flow); empty = abort
    # (this is a destructive erase, so proceeding still requires an EXACT match to $USB_DEV).
    while :; do
      echo "Re-type the device path to confirm (empty = abort):"
      read -r _c || _c=""
      [ -z "${_c:-}" ] && { echo "aborted — nothing erased."; exit 1; }
      [ "${_c}" = "$USB_DEV" ] && break
      echo "  that doesn't match ${USB_DEV} — try again, or press Enter to abort."
    done
  fi
  # the drive that was shown and confirmed must still be the one at that name (a drive pulled and another one plugged in meanwhile takes it)
  [ -b "$USB_DEV" ] && [ "$(sp_disk_ident "$USB_DEV")" = "$STICK_IDENT" ] \
    || { echo "$USB_DEV is not the drive it was when this run started (unplugged, or another drive took its name) — nothing erased. Run again."; exit 1; }
  sp_unmount_all "$USB_DEV" || exit 1
  # req 216: the one password this run asks for itself (sudo's), with words that say what it is for
  if [ "${SP_SUDO-sudo}" = sudo ] && ! sudo -n true 2>/dev/null; then
    sudo -v -p "   [sudo] your password, to ERASE the USB stick: " || { echo "no password given — the stick is not written (nothing erased)."; exit 1; }
  fi
  sp_wipe_old_block "$USB_DEV"
fi
_isz=$(stat -c %s "$ISO_KEYED"); _t2=$(date +%s)
${SP_SUDO-sudo} dd if="$ISO_KEYED" of="$STICK" bs=4M status=progress conv=fsync 2>&1 | sp_dd_bar "$_isz" "writing the stick" \
  || { echo "writing the stick failed (the line above says why) — the stick is not usable as it is. Run again."; exit 1; }
sp_good "$(( _isz / 1048576 )) MiB written in $(sp_dur $(( $(date +%s) - _t2 )))"
sync
sp_verify_written "$ISO_KEYED" "$STICK" || exit 1
# the stick's block, with the credentials: straight from this run's memory onto the stick, after the image (never a file on this computer)
creds | sp_write_block "$STICK" "$(stat -c %s "$ISO_KEYED")" "$PUBKEY" || exit 1
sync
if [ -n "$SP_STICK_READY" ]; then "$SP_STICK_READY" "$STICK" || { echo "SP_STICK_READY failed"; exit 1; }
else echo; say "${C_OK}✓${C_STEP} done — you may REMOVE the USB from this device."; fi

say "3. start the SERVER from the stick — it installs by itself"
if [ -z "$SP_STICK_READY" ]; then   # (req 216: what you do, short; the rest in the run's log)
  if [ "${SETUP#*-}" = 0d ]; then act ">>> Put the USB stick into the SERVER and switch it on so that it starts from the USB stick"
  else act ">>> Put the USB stick into the SERVER, its network cable into your router, and switch it on so that it starts from the USB stick"; fi
  echo
  kw(){ printf '%s%s%s' "$C_WARN" "$*" "$C_0"; }   # (req 216: the first line yellow; in these three only the keys and words to look for)
  echo ">>> (its $(kw boot menu): often $(kw F12), $(kw F11), $(kw F9) or $(kw Esc) right after switching on;"
  echo ">>> switch \"$(kw Secure Boot)\" off in its setup if needed)."
  echo ">>> A start menu that lists the stick twice: pick the $(kw UEFI) entry."
  [ "$TARGET_DISK" != ask ] || act ">>> It asks for the disk to erase — the question comes here, on this computer."
  echo "Once it starts, wait and type nothing."
  sp_detail "    Nothing is typed on the server: the stick carries your domain${SECRET_NAMES:+ and the credentials} and installs by itself."
  sp_detail "    $( case "$TARGET_DISK" in only) echo "It ERASES the server's one internal disk — it shows that disk for 30 seconds first (switching the server off stops it)." ;; ask) echo "It asks for the disk to erase — the question comes here, on this computer." ;; *) echo "It ERASES the server's disk with the serial number $TARGET_DISK — it shows that disk for 30 seconds first (switching the server off stops it)." ;; esac )"
  sp_detail "    This computer watches when it is on the same network (the server is the one host that accepts this install's key)."
  echo
fi
echo "looking for the server started from the stick (up to 20 min) ..."
if hit=$(sp_discover_by_key "$KEY" 1200 live "$IP"); then
  IP=${hit%% *}; MAC=${hit##* }
  good ">>> found: the installer runs on the server at root@$IP (MAC $MAC)"
else
  echo "the server did not show up on this network. The stick installs by itself wherever it is started — but this computer"
  echo "can only watch, stamp and verify a server on its own network: is its cable in the same router? (its SSH accepts only $KEY)"
  exit 1
fi
fi

say "4. the server's disk (ERASED)"
s=""
for _ in $(seq 1 90); do s=$(st state); case "$s" in countdown|choose|installing|wifi|remove-stick|installed|failed|pull-stick) break ;; esac; sleep 2; done
[ -n "$s" ] && [ "$s" != starting ] || { echo "the installer on the server does not answer (sp-install status) — an image without the self-installer?"; exit 1; }
# (req 216: a disk the stick never erases — the stick itself, a disk of this computer — grey: it cannot be chosen)
box 'sp-install disks' 2>/dev/null | while IFS= read -r _d; do case "$_d" in "  - "*) printf '   %s%s%s\n' "$C_DIM" "$_d" "$C_0" ;; *) printf '   %s\n' "$_d" ;; esac; done || true
case "$s" in
  failed) echo "the installer stopped before the install: $(st detail)"; exit 1 ;;
  countdown) echo "   $(st detail)" ;;
  choose)
    case "$TARGET_DISK" in
      only) echo "   the server has more than one internal disk: $THE cannot choose by itself." ;;
      ask) ;;
      *) echo "   the server shows no disk with the serial number $TARGET_DISK that SelfPrivacy can go on: $THE asks instead." ;;
    esac
    echo "Type the name or the serial number of the disk to ERASE and put SelfPrivacy on (blank = abort; the server's screen asks the same):"
    open=1; asked=$(date +%s)
    while :; do
      [ $(( $(date +%s) - asked )) -lt 3600 ] || { echo "no answer within an hour — nothing erased. Run again with --disk <serial number> (they are in the list above), or switch the server off."; exit 1; }
      ans=""; rc=0
      if [ -n "$open" ]; then read -r -t 5 ans || rc=$?; else sleep 5; rc=142; fi
      if [ "$rc" = 0 ]; then
        [ -n "$ans" ] || { echo "aborted — nothing erased. (The server keeps asking on its screen; switch it off to stop.)"; exit 1; }
        if [[ "$ans" =~ ^[A-Za-z0-9/_.:+-]+$ ]]; then
          arc=0; out=$(box "sp-install answer '$ans'" 2>&1) || arc=$?
          echo "   $out"
          [ "$arc" = 1 ] || break
        else
          echo "   '$ans' is not a disk's name or serial number"
        fi
        echo "  try again, or press Enter to abort."
      else
        [ "$rc" -gt 128 ] || open=""          # no terminal to ask on: the server's screen answers
        case "$(st state)" in choose|"") ;; *) echo "   (answered on the server's screen)"; break ;; esac
      fi
    done ;;
esac
FW=$(st firmware)

if net; then say "5. the installer installs SelfPrivacy for $DOMAIN (10 to 40 minutes)"
else say "5. the stick installs SelfPrivacy for $DOMAIN (10 to 40 minutes)"; fi
echo
line=1; end=""; lost=0; wiped=""; t5=$(date +%s); out_now=""; greeted=""
# every line the stick prints is kept: in dash's run log (req 216: SP_RUN_LOG — the screen shows the short version), or on its own in
# a file of this computer; on screen its fetching and building is one progress bar
if [ -z "${SP_RUN_LOG:-}" ]; then
  mkdir -p "$CACHE/install-logs"; SP_DETAIL="$CACHE/install-logs/$(date +%Y%m%d-%H%M%S).log"; ( umask 077; : > "$SP_DETAIL" )
  ls -1t "$CACHE/install-logs"/*.log 2>/dev/null | tail -n +11 | while IFS= read -r _old; do rm -f "$_old"; done   # (the newest ten stay)
  echo "   (every line $THE prints: $SP_DETAIL)"
else SP_DETAIL=""; fi
sp_stick_reset
while [ -z "$end" ]; do
  while IFS= read -r l; do
    case "$l" in
      "[sp-install] state="*) end=${l#*state=}; end=${end%% *}; case "$l" in *" stick=used"*) wiped=yes ;; *" stick=kept"*) wiped=no ;; esac ;;
      *) case "$l" in   # (req 216: the stick asks for itself to be taken out, then says it restarts — after that nothing more may come)
           "== remove-stick:"*) out_now=1 ;; ">>> Great"*) greeted=1 ;;
           *"the stick is marked as used"*|*"the credentials dash sent are erased"*) wiped=yes ;; *"the stick could not be written"*|*"the credentials dash sent could not be erased"*) wiped=no ;;
         esac
         sp_stick_line "$l"; line=$((line + 1))
         [ -z "$greeted" ] || break ;;   # (the stick is out and the computer restarts: nothing more comes — not waiting a minute for
    esac                                 #  the dead connection to time out)
  done < <(ssh -n $SSHO -o BatchMode=yes "root@$IP" "sp-install follow $line" 2>/dev/null || true)   # (as long as the install takes)
  sp_progress_end
  [ -z "$end" ] || break
  [ -z "$greeted" ] || break
  # the connection dropped: a hiccup, the server restarting — or the INSTALLED server already answers at this address
  rc=0; box 'test -d /iso/sp' 2>/dev/null || rc=$?
  case "$rc" in 0) lost=0 ;; 1) break ;; *) lost=$((lost + 1)) ;; esac
  [ "$lost" -lt 6 ] || break
  [ $(( $(date +%s) - t5 )) -lt 14400 ] || { echo "the install has been running for four hours — something is stuck. Look at the server's screen; to try again: this same command."; exit 1; }
  sleep 5
done
DISK=$(st choice 2>/dev/null || true)
case "$end" in
  failed) printf '%sthe install did NOT finish (the lines above say why%s). To try again: this same command — a complete fresh run.%s\n' "$C_BAD" "${F_LAST:+; it was $F_LAST}" "$C_0"
          if [ -n "$SP_DETAIL" ]; then echo "(every line $THE printed: $SP_DETAIL)"; else echo "(every line $THE printed is in this run's log, named at its top)"; fi; exit 1 ;;
  installed) sp_detail "   installed; the server restarts from its own disk." ;;
  pull-stick) echo "   this stick has already installed this server." ;;
  *) if [ -n "$out_now" ]; then [ -n "$greeted" ] || good "   >>> Great — the server restarts now."   # (the stick was pulled: the installer goes with it)
     else echo "   (the connection to the installer ended — the server is restarting, or it lost its network; looking for it)"; fi ;;
esac

if net; then   # the installer is done with this computer: the boot server ends (all it set here put back) — and the server's cable
  sp_netboot_stop   # goes where it stays
  case "$SETUP" in
    cable-0d) act ">>> Pull the network cable out of the server (and out of this computer): from here on it runs on wifi only." ;;
    cable-*) act ">>> Move the server's network cable from this computer into your router now: from here on the server is on your router's network." ;;
  esac
fi

quiet "6. the installed server, on your network"
t0=$(date +%s); told=""; late=""
# req 216: the wait for the restarted server, counted down on the screen; 5 minutes is plenty for a restart — after them the run says
# what to look at, and goes on looking (30 minutes in all: a computer that tries another disk first)
sp_countdown 300 "Waiting for the system to come online (5 min max). {t}"
while :; do
  if hit=$(sp_sweep_by_key "$KEY" installed "$IP"); then IP=${hit%% *}; [ "${hit##* }" = "?" ] || MAC=${hit##* }; break; fi
  if [ -z "$told" ] && live=$(sp_sweep_by_key "$KEY" live "$IP"); then
    lip=${live%% *}
    case "$(timeout 30 ssh -n $SSHO -o BatchMode=yes "root@$lip" 'sp-install status' 2>/dev/null | sed -n 's/^state=//p')" in
      pull-stick) told=1; act ">>> The server started from the stick again (its setup prefers the stick). PULL THE STICK OUT of the server —"
                  act "    it then restarts by itself, from its own disk." ;;
      countdown|choose|installing) sp_countdown_end; echo "the server started from the stick again and the stick does not find its install — nothing more is done."; exit 1 ;;
    esac
  fi
  if [ -z "$late" ] && [ $(( $(date +%s) - t0 )) -ge 300 ]; then
    late=1; sp_countdown_end
    act "   >>> Not online after 5 minutes. Is the server on, and on this network? (Its screen shows a login prompt once it has started.)"
    sp_countdown 1500 "Still looking for it (25 min more at most). {t}"
  fi
  [ $(( $(date +%s) - t0 )) -lt 1800 ] || { sp_countdown_end
    echo "the installed server did not show up within 30 min — is it on, and on this network? (its SSH accepts only $KEY)"
    echo "A computer with several disks may try another disk first: put the disk SelfPrivacy is on${DISK:+ ($DISK)} first in its setup's start order."
    exit 1; }
  sleep 5
done
sp_countdown_end
sp_good "online after $(sp_dur $(( $(date +%s) - t0 )))"
sp_detail "   your server is up at root@$IP (MAC ${MAC:-?})"
case "$wiped" in
  yes) if net; then sp_detail "   (the credentials this computer handed the installer were in its memory only: erased, and gone with the restart)"
       else sp_detail "   (the stick can come out of the server: it holds no credential any more and never installs again)"; fi ;;
  no) if net; then sp_detail "   (the installer could not erase the credentials it was handed: they were in its memory only, and are gone with the restart)"
      else printf '%s   ⚠ THE STICK COULD NOT BE WIPED: it still holds this install'"'"'s credentials%s and would install again.%s\n' "$C_BAD" "${SECRET_NAMES:+ ($SECRET_NAMES)}" "$C_0"
      echo "     Take it out of the server and write over it (or destroy it) before it lies around."; fi ;;
  *) net || sp_detail "   (the stick can come out of the server. Its last lines were not seen here: a wiped stick says \"has done its install\" when a computer is started from it)" ;;
esac

if [ -n "$WIFI_SSID" ]; then
  quiet "6b. the server's wifi '$WIFI_SSID'"
  w=""
  for _ in $(seq 1 40); do
    w=$(box "nmcli -t -f TYPE,STATE,DEVICE dev 2>/dev/null | awk -F: '\$1 == \"wifi\" { print \$2 \":\" \$3; exit }'" 2>/dev/null || true)
    case "$w" in connected:*) break ;; esac
    sleep 3
  done
  case "$w" in
    connected:*)
      wdev=${w#*:}
      wip=$(box "ip -4 -o addr show dev $wdev | awk '{ print \$4 }' | cut -d/ -f1 | head -1" 2>/dev/null || true)
      sp_detail "   the server joined '$WIFI_SSID' (its wifi address: ${wip:-?})" ;;
    "") echo "the server shows no wifi device (or has no driver for it) — it is reachable where it is now: root@$IP"; exit 1 ;;
    *) echo "the server did not join '$WIFI_SSID' (its wifi: ${w%%:*}) — a wrong password, or out of range. It is reachable where it is now: root@$IP"; exit 1 ;;
  esac
  if [ "${SETUP#*-}" = 0d ] && [ -n "$wip" ] && [ "$wip" != "$IP" ]; then   # wifi only: it must work without its cable
    act ">>> Pull the network CABLE out of the server now: from here on it runs on wifi only."
    ok=""
    for _ in $(seq 1 180); do
      if timeout 30 ssh -n $SSHO -o BatchMode=yes "root@$wip" 'for c in /sys/class/net/e*/carrier; do [ "$(cat "$c" 2>/dev/null)" != 1 ] || exit 1; done' 2>/dev/null; then ok=1; break; fi
      sleep 5
    done
    [ -n "$ok" ] || { echo "the server still has a cable in (or does not answer on wifi at $wip) after 15 min"; exit 1; }
    IP=$wip; MAC=$(box "cat /sys/class/net/$wdev/address" 2>/dev/null || echo "$MAC")
    sp_good "the server answers on wifi alone at root@$IP"
  fi
fi
echo "[dash-found] IP=$IP MAC=${MAC:-?}${DISK:+ DISK=$DISK}${FW:+ BOOT=$FW}"

quiet "7. stamp the box with its build identity"
printf '%s' "$(stamp_json)" | ssh $SSHO "root@$IP" "cat > /etc/dev-test-build.json"
# Record the running-system BASELINE so a later run can detect a box rebuilt/edited since install.
ssh $SSHO "root@$IP" 'python3 - <<PY
import json, subprocess
d = json.load(open("/etc/dev-test-build.json"))
d["system"] = subprocess.check_output(["readlink","-f","/run/current-system"]).decode().strip()
try: d["nixos_version"] = subprocess.check_output(["nixos-version"]).decode().strip()
except Exception: pass
json.dump(d, open("/etc/dev-test-build.json","w"))
PY' || echo "   (warning: could not record running-system baseline)"
sp_detail "   stamped."

printf '\n\n%s\n' "=========================================================="   # (req 216: the install is done; from here on, the checks of it)
# req 217: the checks of the installed server, each one short — what they are for stays in the run's log
if [ "$TRANSPORT" = https ]; then say "8. VERIFY https works for: $DOMAIN"
  sp_detail "   (on your home network: the server at its address here answers for $DOMAIN — nothing public is checked yet)"
else say "8. VERIFY over transport=$TRANSPORT"; fi
if [ "$TRANSPORT" = none ]; then
  echo "   TRANSPORT=none — install-only; skipping the live service verify."
  exit 0
fi
for _ in $(seq 1 80); do   # its first start: the API takes the stick's token, the web server makes its certificate — and the API answers a little after its service says it runs
  [ "$(box "test -s /etc/selfprivacy/secrets.json && systemctl is-active --quiet selfprivacy-api nginx && curl -sk -o /dev/null -w '%{http_code}' --max-time 5 --resolve api.$DOMAIN:443:127.0.0.1 https://api.$DOMAIN/api/version" 2>/dev/null)" = 200 ] && break
  sleep 3
done
# req 193: the app's token came with the stick (dash made it) — the server holds that one (compared here, never shown), and the
# verify below proves the API takes it
if [ "$(box 'jq -r .api.token /etc/selfprivacy/secrets.json' 2>/dev/null)" != "$API_TOKEN" ]; then
  echo "   the server does not hold the API token $THE carried (ssh -i $KEY root@$IP ls -l /etc/selfprivacy/secrets.json)"
  exit 1
fi
sp_detail "   the server holds the app's API token $THE carried (made on this computer)"
TOKEN=$API_TOKEN
# req 192: right after the install nothing public is proven yet — the route's make-reachable step proves the way in from the
# internet. Here: the server at its LAN address answers for api.$DOMAIN with a certificate made for $DOMAIN (the domain went
# into the install) and accepts its token.
# req 218: … and answers what the app's Server ▸ Resource usage asks (the server's monitoring, on from its first start). When only that
# does not answer (the verify's exit 4), the run goes on to the route and the second way in, and fails at its end (exit 5).
lrc=0; SP_API_TOKEN="$TOKEN" python3 "$HERE/verify_install_native_ethernet.py" --transport https-lan --domain "$DOMAIN" --lan-ip "$IP" || lrc=$?   # (the token: not on a command line)
case "$lrc" in
  0) ;;
  4) echo "   look on the server: ssh -i $KEY root@$IP 'jq .modules.monitoring /etc/nixos/userdata.json; systemctl status prometheus'"
     monitoring_bad=1 ;;
  *) exit "$lrc" ;;
esac
if [ -n "$CF_TUNNEL_TOKEN" ]; then   # the tunnel the stick's token started (req 193): it runs, and Cloudflare took the connection
  say "9. Verify Cloudflare tunnel runs from server"
  ok=""
  for _ in $(seq 1 30); do
    if box 'systemctl is-active --quiet selfprivacy-cloudflared && journalctl -u selfprivacy-cloudflared --no-pager -n 200 2>/dev/null | grep -q "Registered tunnel connection"' 2>/dev/null; then ok=1; break; fi
    sleep 4
  done
  if [ -n "$ok" ]; then sp_good "Pass"; sp_detail "   the tunnel runs and Cloudflare registered its connection (its public names are set at Cloudflare)"
  else
    echo "   the tunnel did not connect to Cloudflare — a wrong or deleted token? (ssh -i $KEY root@$IP journalctl -u selfprivacy-cloudflared)"
    echo "   The server itself is installed and verified on your home network. To give it the right token (dash asks it hidden and puts it on the server):"
    echo "     ./dash run reach.cloudflare-buy --on $SETUP --ip $IP --key $KEY --env DOMAIN=$DOMAIN"
    tunnel_bad=1   # (the run fails — after the second way in is looked at: that is the way in while the first one does not work)
  fi
fi
# req 209: an installed server is also an onion service (our fork of selfprivacy-nixos-config, tor/tor.nix): its address is made on
# the server. Looked at there, then through Tor from this computer; the address itself is named only with the app's commands at the end
# of the run. req 214: with --no-tor (TOR=off) there is no Tor on the server at all — looked at, and nothing else.
if [ "$TOR" = off ]; then
  say "10. Verify second way in: Tor — off (--no-tor)"
  if box 'systemctl is-active --quiet tor || test -e /etc/systemd/system/tor.service' 2>/dev/null; then
    echo "   Tor runs on this server although the install line said --no-tor — its userdata.json: ssh -i $KEY root@$IP jq .tor /etc/nixos/userdata.json"
    exit 5
  fi
  sp_good "no Tor on this server, as asked: https only (the app's Server ▸ Settings ▸ Onion service (Tor) switches it on)"
  [ -z "${tunnel_bad:-}" ] || exit 1
  [ -z "${monitoring_bad:-}" ] || exit 5   # (req 218: installed and verified, only the resource usage does not answer)
  exit 0
fi
say "10. Verify second way in: Tor — the server's onion address (max $(( (${SP_TOR_BOOT:-150} + ${SP_ONION_WAIT:-600} + 3 * ${SP_ONION_LOOK:-40} + 59) / 60 )) minutes)"
orc=0; sp_onion_way 10 || orc=$?   # (not `sp_onion_way; orc=$?`: under set -e a non-zero answer would end the chain right there)
[ -z "${tunnel_bad:-}" ] || exit 1
case "$orc" in
  0) ;;
  3) sp_detail "   (the server's side of it is right; the address is in the app's commands at the end of the run — try it where Tor works)" ;;
  # exit 5 = installed and verified, only the second way in does not answer: dash records the install as failed, and still runs the
  # route after it (the second way in never stands in the way of the first)
  *) exit 5 ;;
esac
[ -z "${monitoring_bad:-}" ] || exit 5   # (req 218: the same for the resource usage — the app works, without its charts)
