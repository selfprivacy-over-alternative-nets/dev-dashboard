#!/usr/bin/env bash
# Tests the two halves of the self-installing stick (req 193) without a stick, a server or root:
#   the writer   tools/install_lib.sh            sp_remaster_iso (… name=file), sp_write_block, sp_never_erase
#   the stick    ../Manager-Ubuntu-SelfPrivacy-Over-Tor/backend/installer/sp-install.sh   (what the server runs from the stick)
# on files: what is written after the image is found and read by the stick's installer (the credentials, for THIS key only), a used
# stick holds no credential and is told apart, a stick without its block is refused; which disks the installer offers (fake lsblk:
# never the stick, never a disk of the computer that wrote it, never a USB drive, never a memory card, never a small one), which one
# its rule takes by itself (only, a serial number — never a name), that the chosen disk is looked at again before the erase, how it
# takes an answer, and what dash reads from it (status, follow).
#   bash tools/test_sp_install.sh [path-to-the-installer-iso]     (with the ISO: the same on the real image — it needs 1.5 GB in ~/.cache)
set -u
HERE=$(cd "$(dirname "$0")" && pwd); . "$HERE/install_lib.sh"
SPI=${SP_INSTALL_SH:-$HERE/../../Manager-Ubuntu-SelfPrivacy-Over-Tor/backend/installer/sp-install.sh}
[ -f "$SPI" ] || { echo "no $SPI (SP_INSTALL_SH=<path to sp-install.sh>)"; exit 2; }
bad=0; ok(){ echo "ok   $1"; }; fail(){ echo "FAIL $1"; bad=$((bad+1)); }
T=$(mktemp -d "${TMPDIR:-/tmp}/sp-install-test.XXXX"); BIG=""; trap 'rm -rf "$T" $BIG' EXIT
export SP_SUDO=""
TOKEN="eyJ-not-a-real-token-0123456789abcdefghijklmnopqrstuvwxyz"; PSK='pa ss\word=with"odd$chars'
APITOK=$(printf 'a%.0s' {1..32})$(printf 'b%.0s' {1..32}); TSKEY="tskey-auth"-"kMADEUP1CNTRL-$(printf 'x%.0s' {1..20})"; ENCKEY="made-up_backups-key-$(printf 'q%.0s' {1..40})"; DDTOK="0000aaaa-0000-4000-8000-$(printf '0%.0s' {1..12})"

# the stick's installer, with its functions only (its last lines — the subcommands — cut off), on test folders
sed '/^case "\${1:-}" in$/,$d' "$SPI" > "$T/spi-lib.sh"
spi(){   # <stick dir> <run dir> <boot dev file> <shell code>: run code inside the installer's functions
  ( export SP_STICK_DIR="$1" SP_RUN_DIR="$2" SP_BOOT_DEV="$3" SP_SYS="$T/sys" SP_LIST_PAUSE=0 SP_NM_CONNS="${SP_NM_CONNS:-$T/nm-none}"; mkdir -p "$2"; : >> "$2/log"; . "$T/spi-lib.sh"; eval "$4" ) 2>&1
}

mkstick(){   # <dir> <iso>: a small image + key + /sp files → $dir/{key.pub,sp/,keyed.iso,stick}
  local d="$1" iso="$2"
  mkdir -p "$d/sp"
  printf 'ssh-ed25519 AAAATEST%s test@example\n' "$(basename "$d")" > "$d/key.pub"
  printf 'example.org\n' > "$d/sp/domain"; printf 'only\n' > "$d/sp/disk"; printf 'SERIAL-OF-THE-WRITER\nwwn-of-the-writer\n' > "$d/sp/never-erase"
  printf 'CF_TUNNEL_TOKEN WIFI_SSID WIFI_PSK\n' > "$d/sp/secrets"; cp "$d/key.pub" "$d/sp/authorized_keys"
  sp_remaster_iso "$iso" "$d/key.pub" "$d/keyed.iso" "domain=$d/sp/domain" "disk=$d/sp/disk" "never-erase=$d/sp/never-erase" "secrets=$d/sp/secrets" >/dev/null || return 1
  cp "$d/keyed.iso" "$d/stick"
}

# ── 1. the image carries what the stick was given ─────────────────────────────────────────────────────────────────────────────
echo hello > "$T/f"; sp_xorriso -outdev "$T/small.iso" -map "$T/f" /f >/dev/null 2>&1
if mkstick "$T/a" "$T/small.iso" && sp_xorriso -indev "$T/a/keyed.iso" -osirrox on -extract /sp "$T/a/got" >/dev/null 2>&1 \
   && [ "$(cat "$T/a/got/domain")" = example.org ] && [ "$(cat "$T/a/got/disk")" = only ] && cmp -s "$T/a/got/authorized_keys" "$T/a/key.pub" \
   && cmp -s "$T/a/got/never-erase" "$T/a/sp/never-erase" && cmp -s "$T/a/got/secrets" "$T/a/sp/secrets"; then
  ok "re-mastering puts the key, the domain, the disk rule, the never-erase list and the credentials' names into /sp"
else fail "re-master with name=file"; fi
if sp_iso_has "$T/a/keyed.iso" /sp/domain && ! sp_iso_has "$T/a/keyed.iso" /sp/nope; then ok "sp_iso_has: a file that is there, and one that is not"; else fail "sp_iso_has"; fi
# req 203: what the route after the install needs of the installed system — an image from an older backend lacks it (refused before the stick is written)
sp_xorriso -outdev "$T/img-old.iso" -map "$T/f" /selfprivacy-config/nixos/sp-server.nix >/dev/null 2>&1
sp_xorriso -outdev "$T/img-new.iso" -map "$T/f" /selfprivacy-config/nixos/sp-server.nix -map "$T/f" /selfprivacy-config/nixos/sp-tailscale.nix >/dev/null 2>&1
if [ "$(sp_image_lacks "$T/img-old.iso" nixos/sp-server.nix nixos/sp-tailscale.nix)" = nixos/sp-tailscale.nix ] && [ -z "$(sp_image_lacks "$T/img-new.iso" nixos/sp-server.nix nixos/sp-tailscale.nix)" ]; then
  ok "sp_image_lacks: an image without the Tailscale service's module is named as lacking it; one with it lacks nothing (req 203)"
else fail "sp_image_lacks: old=[$(sp_image_lacks "$T/img-old.iso" nixos/sp-server.nix nixos/sp-tailscale.nix)] new=[$(sp_image_lacks "$T/img-new.iso" nixos/sp-server.nix nixos/sp-tailscale.nix)]"; fi
if sp_remaster_iso "$T/small.iso" "$T/a/key.pub" "$T/x.iso" "domain=$T/missing" >/dev/null 2>&1; then fail "a missing file should fail the re-master"; else ok "re-mastering refuses a file that is not there"; fi

# ── 2. the block after the image: written here, read by the stick's installer ────────────────────────────────────────────────
blocktest(){   # <dir> <label>
  local d="$1" l="$2" out size
  out=$(spi "$d/sp" "$d/run0" "$d/stick" 'BLOCK=$(block_find) || BLOCK=""; echo "block=[$BLOCK]"')
  [ "$out" = "block=[]" ] && ok "$l: a stick without its block is seen as incomplete" || fail "$l: no block → '$out'"
  size=$(stat -c %s "$d/keyed.iso")
  printf 'CF_TUNNEL_TOKEN=%s\nWIFI_SSID=%s\nWIFI_PSK=%s\n' "$TOKEN" "Home Wifi" "$PSK" | sp_write_block "$d/stick" "$size" "$d/key.pub" >/dev/null || { fail "$l: sp_write_block"; return; }
  SP_SUDO= sp_verify_written "$d/keyed.iso" "$d/stick" >/dev/null 2>&1 && ok "$l: the image on the stick is untouched by its block" || fail "$l: the block damaged the image"
  out=$(spi "$d/sp" "$d/run1" "$d/stick" 'BLOCK=$(block_find); secrets_load >/dev/null; printf "%s|%s|%s|%s" "${BLOCK##* }" "$SECRET_CF_TUNNEL_TOKEN" "$SECRET_WIFI_SSID" "$SECRET_WIFI_PSK"')
  [ "$out" = "fresh|$TOKEN|Home Wifi|$PSK" ] && ok "$l: the installer finds the block and reads the three credentials, character for character" || fail "$l: read back '$out'"
  # the files it writes onto the server's disk
  out=$(spi "$d/sp" "$d/run1" "$d/stick" 'BLOCK=$(block_find); secrets_load >/dev/null; MNT='"$d"'/mnt; secrets_apply >/dev/null; cat "$MNT/etc/selfprivacy/cloudflared.env"; stat -c %a "$MNT/etc/selfprivacy/cloudflared.env" "$MNT/etc/NetworkManager/system-connections/selfprivacy-wifi.nmconnection"; grep -E "^(ssid|psk)=" "$MNT/etc/NetworkManager/system-connections/selfprivacy-wifi.nmconnection"')
  [ "$out" = "TUNNEL_TOKEN=$TOKEN"$'\n600\n600\n'"ssid=Home Wifi"$'\n''psk=pa ss\\word=with"odd$chars' ] && ok "$l: token file and wifi connection for the server, readable by root only (a backslash escaped)" || fail "$l: secrets_apply → '$out'"
  # req 216: each thing said on a line of its own (✓); a wifi picked on the installer's screen goes onto the disk too — and when it is
  # the stick's own wifi again (its password did not work), the stick's is left out
  mkdir -p "$d/nm1" "$d/nm2"
  printf '[connection]\nid=Cafe\ntype=wifi\n[wifi]\nssid=Cafe\n[wifi-security]\npsk=cafe-pass\n' > "$d/nm1/Cafe.nmconnection"
  printf '[connection]\nid=Wired\ntype=ethernet\n' > "$d/nm1/Wired.nmconnection"
  printf '[connection]\nid=x\ntype=wifi\n[wifi]\nssid=Home Wifi\n' > "$d/nm2/Home Wifi.nmconnection"
  out=$(SP_NM_CONNS="$d/nm1" spi "$d/sp" "$d/run1b" "$d/stick" 'BLOCK=$(block_find); secrets_load >/dev/null; MNT='"$d"'/mnt1; secrets_apply; ls "$MNT/etc/NetworkManager/system-connections" | tr "\n" ,; stat -c %a "$MNT/etc/NetworkManager/system-connections/Cafe.nmconnection"')
  want="   ✓ the Cloudflare tunnel's token is on the server's disk (only root reads it)
   (that the Cloudflare tunnel starts with the server could not be looked at in the installed system)
   ✓ the wifi 'Home Wifi' is on the server's disk (only root reads its password)
   ✓ the wifi 'Cafe', picked on this computer's screen, is on the server's disk (only root reads its password)
   (that the server joins it when it starts could not be looked at in the installed system)
Cafe.nmconnection,selfprivacy-wifi.nmconnection,600"
  [ "$out" = "$want" ] && ok "$l: the credentials on the disk, one line each; a wifi picked on the screen goes along (not a cable's); what is not looked at says so" || fail "$l: secrets_apply, picked wifi: $(diff <(printf '%s\n' "$want") <(printf '%s\n' "$out") | head -8)"
  out=$(SP_NM_CONNS="$d/nm2" spi "$d/sp" "$d/run1c" "$d/stick" 'BLOCK=$(block_find); secrets_load >/dev/null; MNT='"$d"'/mnt2; secrets_apply >/dev/null; ls "$MNT/etc/NetworkManager/system-connections"')
  [ "$out" = "Home Wifi.nmconnection" ] && ok "$l: the stick's wifi picked again on the screen (another password): only the picked one goes onto the disk" || fail "$l: secrets_apply, same wifi picked: $out"
  out=$(spi "$d/sp" "$d/run1d" "$d/stick" 'BLOCK=$(block_find); secrets_load >/dev/null; MNT='"$d"'/mnt3; mkdir -p "$MNT"; chroot(){ [ "$1" = "$MNT" ] && [ "${4##*/}" != nothing ]; }; secrets_apply | grep -c "✓"')
  [ "$out" = 4 ] && ok "$l: … the tunnel and the wifi said to start with the server only once the installed system wants them (looked at in it)" || fail "$l: secrets_apply with the services there: $out ✓ lines"
  # req 193 (verify item 2): every credential on the stick — the app's API token, the server's one-time Tailscale key, the backups' keys
  cp -r "$d/sp" "$d/sp-all"
  printf 'API_TOKEN TAILSCALE_AUTHKEY B2_BUCKET_ID B2_BUCKET_NAME B2_SERVER_KEY_ID B2_SERVER_KEY SP_BACKUP_MODE SP_BACKUP_SECRET\n' > "$d/sp-all/secrets"
  printf 'API_TOKEN=%s\nTAILSCALE_AUTHKEY=%s\nB2_BUCKET_ID=%s\nB2_BUCKET_NAME=%s\nB2_SERVER_KEY_ID=%s\nB2_SERVER_KEY=%s\nSP_BACKUP_MODE=new\nSP_BACKUP_SECRET=%s\n' \
    "$APITOK" "$TSKEY" bid0123456789 sp-example-org-1 k0050000000000000001 'K005made/up+key=' "$ENCKEY" | sp_write_block "$d/stick" "$size" "$d/key.pub" >/dev/null
  out=$(spi "$d/sp-all" "$d/run1e" "$d/stick" 'BLOCK=$(block_find); secrets_load >/dev/null; printf "%s|%s|%s|%s|%s" "$SECRET_API_TOKEN" "$SECRET_TAILSCALE_AUTHKEY" "$SECRET_B2_SERVER_KEY" "$SECRET_SP_BACKUP_MODE" "$SECRET_SP_BACKUP_SECRET"')
  [ "$out" = "$APITOK|$TSKEY|K005made/up+key=|new|$ENCKEY" ] && ok "$l: … and the API token, the Tailscale key and the backups' keys, character for character" || fail "$l: read back the new ones '$out'"
  out=$(spi "$d/sp-all" "$d/run1f" "$d/stick" 'BLOCK=$(block_find); secrets_load >/dev/null; MNT='"$d"'/mnt4; secrets_apply >/dev/null; e=$MNT/etc/selfprivacy
    cat "$e/secrets.json"; cat "$e/tailscale-authkey"; test -s "$e/tailscale" && echo marker; cat "$e/backup-setup.env"; stat -c %a "$e" "$e/secrets.json" "$e/tailscale-authkey" "$e/backup-setup.env"')
  want="{\"api\":{\"token\":\"$APITOK\"}}
$TSKEY
marker
SP_BACKUP_MODE=new
B2_BUCKET_ID=bid0123456789
B2_BUCKET_NAME=sp-example-org-1
B2_SERVER_KEY_ID=k0050000000000000001
B2_SERVER_KEY=K005made/up+key=
SP_BACKUP_SECRET=$ENCKEY
700
600
600
600"
  [ "$out" = "$want" ] && ok "$l: … onto the server's disk for root only: secrets.json with the stick's token, the route's file and the key, the backups' settings" || fail "$l: secrets_apply, the new ones: $(diff <(printf '%s\n' "$want") <(printf '%s\n' "$out") | head -8)"
  out=$(spi "$d/sp-all" "$d/run1g" "$d/stick" 'BLOCK=$(block_find); secrets_load >/dev/null; MNT='"$d"'/mnt5; secrets_apply')
  case "$out" in *"API token, made on your computer, is on the server's disk"*"one-time Tailscale key is on the server's disk"*"Backblaze key and the backups' encryption key are on the server's disk"*) ok "$l: … each said on the screen, never its value" ;; *) fail "$l: secrets_apply's lines: $out" ;; esac
  case "$out" in *"$APITOK"*|*"$TSKEY"*|*"$ENCKEY"*|*"K005made"*) fail "$l: secrets_apply shows a secret" ;; *) ok "$l: … none of them shown" ;; esac
  # … and the DuckDNS token (Direct IPv6 + DuckDNS, verify item 60): the server's own updater (sp-duckdns.nix) reads it at its first start
  printf 'API_TOKEN DUCKDNS_TOKEN\n' > "$d/sp-all/secrets"
  printf 'API_TOKEN=%s\nDUCKDNS_TOKEN=%s\n' "$APITOK" "$DDTOK" | sp_write_block "$d/stick" "$size" "$d/key.pub" >/dev/null
  out=$(spi "$d/sp-all" "$d/run1j" "$d/stick" 'BLOCK=$(block_find); secrets_load >/dev/null; MNT='"$d"'/mnt6; secrets_apply; e=$MNT/etc/selfprivacy
    echo "file:$(cat "$e/duckdns.env") $(stat -c %a "$e/duckdns.env")"')
  case "$out" in *"DuckDNS token is on the server's disk"*"file:DUCKDNS_TOKEN=$DDTOK 600") ok "$l: … the DuckDNS token too: onto the server's disk for root only (duckdns.env), said on the screen" ;;
    *) fail "$l: secrets_apply, the DuckDNS token: $(printf '%s' "$out" | tail -3)" ;; esac
  case "$(printf '%s' "$out" | grep -v '^file:')" in *"$DDTOK"*) fail "$l: secrets_apply shows the DuckDNS token" ;; *) ok "$l: … its value not shown" ;; esac
  printf 'API_TOKEN TAILSCALE_AUTHKEY B2_BUCKET_ID B2_BUCKET_NAME B2_SERVER_KEY_ID B2_SERVER_KEY SP_BACKUP_MODE SP_BACKUP_SECRET\n' > "$d/sp-all/secrets"
  for wrong in "API_TOKEN=has space" "API_TOKEN=short" "TAILSCALE_AUTHKEY=notakey" "SP_BACKUP_MODE=sometimes" "DUCKDNS_TOKEN=not-a-token"; do   # (before anything is erased)
    k=${wrong%%=*}
    { printf 'API_TOKEN=%s\nTAILSCALE_AUTHKEY=%s\nB2_BUCKET_ID=b\nB2_BUCKET_NAME=n\nB2_SERVER_KEY_ID=i\nB2_SERVER_KEY=k\nSP_BACKUP_MODE=new\nSP_BACKUP_SECRET=%s\n' "$APITOK" "$TSKEY" "$ENCKEY" | grep -v "^$k="; echo "$wrong"; } \
      | sp_write_block "$d/stick" "$size" "$d/key.pub" >/dev/null
    out=$(spi "$d/sp-all" "$d/run1h" "$d/stick" 'BLOCK=$(block_find); secrets_load'; echo "rc=$?")
    case "$out" in *"write the stick again"*"rc=1") ok "$l: a $k of the wrong shape is refused before anything is erased" ;; *) fail "$l: $wrong → '$out'" ;; esac
  done
  printf 'API_TOKEN=%s\nB2_SERVER_KEY=k\n' "$APITOK" | sp_write_block "$d/stick" "$size" "$d/key.pub" >/dev/null
  printf 'API_TOKEN\n' > "$d/sp-all/secrets"
  out=$(spi "$d/sp-all" "$d/run1i" "$d/stick" 'BLOCK=$(block_find); secrets_load'; echo "rc=$?")
  case "$out" in *"without B2_BUCKET_ID"*"rc=1") ok "$l: the backups' settings only in part: refused" ;; *) fail "$l: part of the backups' settings → '$out'" ;; esac
  # another install's key: refused
  cp -r "$d/sp" "$d/sp-other"; printf 'ssh-ed25519 AAAAOTHER other@example\n' > "$d/sp-other/authorized_keys"
  out=$(spi "$d/sp-other" "$d/run2" "$d/stick" 'BLOCK=$(block_find); secrets_load'; echo "rc=$?")
  case "$out" in *"belongs to another install"*"rc=1") ok "$l: a block written for another key is refused" ;; *) fail "$l: other key → '$out'" ;; esac
  # a name the stick should hold but does not
  cp -r "$d/sp" "$d/sp-more"; printf 'CF_TUNNEL_TOKEN WIFI_SSID WIFI_PSK\n' > "$d/sp-more/secrets"
  printf 'WIFI_SSID=x\nWIFI_PSK=12345678\n' | sp_write_block "$d/stick" "$size" "$d/key.pub" >/dev/null
  out=$(spi "$d/sp-more" "$d/run3" "$d/stick" 'BLOCK=$(block_find); secrets_load'; echo "rc=$?")
  case "$out" in *"does not hold CF_TUNNEL_TOKEN"*"rc=1") ok "$l: a credential that should be on the stick and is not: refused" ;; *) fail "$l: missing name → '$out'" ;; esac
  grep -qaF "$TOKEN" "$d/stick" && fail "$l: writing the block again left the old token on the stick" || ok "$l: writing the block again leaves nothing of the old one"
  # used: marked, no credential left
  printf 'CF_TUNNEL_TOKEN=%s\nWIFI_SSID=%s\nWIFI_PSK=%s\n' "$TOKEN" "Home Wifi" "$PSK" | sp_write_block "$d/stick" "$size" "$d/key.pub" >/dev/null
  out=$(spi "$d/sp" "$d/run4" "$d/stick" 'BLOCK=$(block_find); secrets_load >/dev/null; stick_done; b=$(block_find); echo "now=${b##* } told=$(cat "$RUN/stick")"')
  case "$out" in *"✓ the stick is marked as used"*"✓ the stick's credentials are erased"*"✓ the stick never erases a disk again"*"now=done told=used") ok "$l: after the install the stick is marked as used (and dash is told so)" ;; *) fail "$l: stick_done → '$out'" ;; esac
  # a stick that cannot be written (read-only): its credentials stay — said loudly, and dash is told
  cp "$d/stick" "$d/stick-ro"; printf 'CF_TUNNEL_TOKEN=%s\nWIFI_SSID=%s\nWIFI_PSK=%s\n' "$TOKEN" "Home Wifi" "$PSK" | sp_write_block "$d/stick-ro" "$size" "$d/key.pub" >/dev/null; chmod a-w "$d/stick-ro"
  out=$(spi "$d/sp" "$d/run4b" "$d/stick-ro" 'BLOCK=$(block_find); secrets_load >/dev/null; stick_done; echo "told=$(cat "$RUN/stick")"')
  chmod u+w "$d/stick-ro"; rm -f "$d/stick-ro"
  case "$out" in *"WARNING: the stick could not be written"*"told=kept") ok "$l: a stick that cannot be wiped says so (stick=kept)" ;; *) fail "$l: read-only stick → '$out'" ;; esac
  if grep -qaF "$TOKEN" "$d/stick" || grep -qaF "Home Wifi" "$d/stick" || grep -qaF 'pa ss' "$d/stick"; then fail "$l: a used stick still holds a credential"; else ok "$l: a used stick holds none of the credentials"; fi
  SP_SUDO= sp_verify_written "$d/keyed.iso" "$d/stick" >/dev/null 2>&1 && ok "$l: … and its image is still intact" || fail "$l: marking damaged the image"
  # no credentials at all: the block is still there (an empty one), and loads
  cp "$d/keyed.iso" "$d/stick0"; : | sp_write_block "$d/stick0" "$size" "$d/key.pub" >/dev/null
  cp -r "$d/sp" "$d/sp-none"; printf '\n' > "$d/sp-none/secrets"
  out=$(spi "$d/sp-none" "$d/run5" "$d/stick0" 'BLOCK=$(block_find); secrets_load; echo "kind=${BLOCK##* } token=[${SECRET_CF_TUNNEL_TOKEN:-}]"')
  [ "$out" = "kind=fresh token=[]" ] && ok "$l: a stick without credentials still carries its (empty) block" || fail "$l: empty block → '$out'"
}
blocktest "$T/a" "small image"
ISO=${1:-}
if [ -n "$ISO" ] && [ -f "$ISO" ]; then
  BIG=$(mktemp -d "$HOME/.cache/sp-install-test.XXXX")     # 1.4 GB twice: on disk, not in /tmp (RAM)
  if mkstick "$BIG/r" "$ISO"; then
    sp_iso_has "$BIG/r/keyed.iso" /selfprivacy-config/installer/sp-install.sh && sp_iso_has "$BIG/r/keyed.iso" /selfprivacy-config/nixos/sp-server.nix \
      && sp_iso_has "$BIG/r/keyed.iso" /selfprivacy-config/server/flake.nix \
      && ok "real image: it carries the self-installer and the configuration for a real computer" || fail "real image: no installer/sp-install.sh, nixos/sp-server.nix or server/flake.nix in it (an older backend?)"
    sp_iso_cat "$BIG/r/keyed.iso" /selfprivacy-config/server/flake.nix | grep -q 'selfprivacy-over-alternative-nets/selfprivacy-nixos-config' \
      && sp_iso_cat "$BIG/r/keyed.iso" /selfprivacy-config/installer/sp-install.sh | grep -q 'tor_setting' \
      && ok "real image: its server is our fork of selfprivacy-nixos-config, Tor a setting its installer writes (req 209, req 214)" \
      || fail "real image: its server is not our fork of selfprivacy-nixos-config, or its installer does not write /sp/tor — Tor neither on nor off as asked (an older backend?)"
    if sp_xorriso -indev "$BIG/r/keyed.iso" -osirrox on -extract /selfprivacy-config/installer/sp-install.sh "$BIG/in-image.sh" >/dev/null 2>&1 && cmp -s "$BIG/in-image.sh" "$SPI"; then
      ok "real image: its sp-install.sh is the one tested here"; else echo "note  the image's sp-install.sh differs from $SPI (the image is older or newer than this checkout)"; fi
    blocktest "$BIG/r" "real image"
  else fail "re-master the real iso"; fi
else echo "skip  the real-image tests (no ISO given)"; fi

# ── 3. which disks the installer offers (fake lsblk / findmnt) ───────────────────────────────────────────────────────────────
mkdir -p "$T/bin"
cat > "$T/disks.tsv" <<'EOT'
sda	disk	15000000000	usb	1	0	USBSTICK1	-	Generic	Flash Disk	iso9660	nixos-minimal
sda1	part	1400000000	-	1	0	-	-	-	-	iso9660	nixos-minimal
nvme0n1	disk	500107862016	nvme	0	0	NVME-SERIAL-1	eui.0001	-	Fast SSD 500	-	-
nvme0n1p1	part	536870912	-	0	0	-	-	-	-	vfat	EFI
nvme0n1p2	part	499000000000	-	0	0	-	-	-	-	ntfs	Windows
sdb	disk	2000398934016	usb	0	0	BACKUP-SERIAL	-	WD	Elements	-	-
sdb1	part	2000000000000	-	0	0	-	-	-	-	ext4	backups
sdc	disk	256060514304	sata	0	0	SERIAL-OF-THE-WRITER	-	ATA	Laptop SSD	-	-
sdd	disk	256060514304	sata	0	0	OTHER	wwn-of-the-writer	ATA	Laptop SSD 2	-	-
mmcblk0	disk	7948206080	mmc	0	0	MMC1	-	-	eMMC 8G	-	-
mmcblk1	disk	512000000000	mmc	0	0	CARD1	-	-	SD Card 512G	-	-
sr0	rom	1073741312	sata	1	0	-	-	HL	DVD	-	-
sde	disk	256060514304	sata	0	1	RO1	-	ATA	Locked	-	-
loop0	loop	1300000000	-	0	1	-	-	-	-	squashfs	-
EOT
cat > "$T/bin/lsblk" <<'EOT'
#!/usr/bin/env bash
# a stand-in for lsblk over disks.tsv: name type size tran rm ro serial wwn vendor model fstype label
tsv="${FAKE_TSV:-$(dirname "$0")/../disks.tsv}"; cols=""; dev=""; nodeps=""; while [ $# -gt 0 ]; do case "$1" in
  -o) cols=$2; shift 2 ;; -*) case "$1" in *d*) nodeps=1 ;; esac; shift ;; *) dev=${1#/dev/}; shift ;; esac; done
awk -F'\t' -v cols="$cols" -v dev="$dev" -v nodeps="$nodeps" '
  BEGIN { split("NAME TYPE SIZE TRAN RM RO SERIAL WWN VENDOR MODEL FSTYPE LABEL", h, " "); for (i in h) idx[h[i]] = i; n = split(cols, c, ",") }
  { if (dev != "") { if (nodeps) { if ($1 != dev) next } else if (index($1, dev) != 1) next } else if (nodeps && $2 == "part") next
    line = ""
    for (i = 1; i <= n; i++) {
      if (c[i] == "PATH") v = "/dev/" $1
      else if (c[i] == "PKNAME") { v = ($2 == "part") ? $1 : ""; sub(/p?[0-9]+$/, "", v) }
      else v = $(idx[c[i]])
      if (v == "-") v = ""
      line = line (i > 1 ? " " : "") v
    }
    print line }' "$tsv"
EOT
printf '#!/usr/bin/env bash\n[ "${*: -1}" = /iso ] && echo /dev/sda1\n' > "$T/bin/findmnt"; chmod +x "$T/bin/lsblk" "$T/bin/findmnt"
printf '#!/usr/bin/env bash\nexit 0\n' > "$T/bin/udevadm"; chmod +x "$T/bin/udevadm"
mkdir -p "$T/sys/block/mmcblk0/device" "$T/sys/block/mmcblk1/device"; echo MMC > "$T/sys/block/mmcblk0/device/type"; echo SD > "$T/sys/block/mmcblk1/device/type"
rows=$(PATH="$T/bin:$PATH" spi "$T/a/sp" "$T/run-d" "$T/a/stick" 'disk_rows')
offered=$(printf '%s\n' "$rows" | awk -F'|' '$5 == "" { print $1 }' | tr '\n' ' ')
[ "$offered" = "nvme0n1 " ] && ok "disks: only the server's internal disk is offered" || fail "disks: offered '$offered' — rows: $rows"
why(){ printf '%s\n' "$rows" | awk -F'|' -v d="$1" '$1 == d { print $5 }'; }
case "$(why sda)" in *"the stick this installer started from"*) ok "disks: the stick itself is never offered" ;; *) fail "disks: sda → '$(why sda)'" ;; esac
case "$(why sdb)" in *"USB or removable"*) ok "disks: a USB drive (a backup drive) is never offered" ;; *) fail "disks: sdb → '$(why sdb)'" ;; esac
case "$(why sdc)|$(why sdd)" in *"computer that wrote this stick"*"|"*"computer that wrote this stick"*) ok "disks: a disk of the computer that wrote the stick is never offered (by serial number, by WWN)" ;; *) fail "disks: sdc/sdd → '$(why sdc)|$(why sdd)'" ;; esac
case "$(why mmcblk0)|$(why sde)" in *"too small"*"|read-only") ok "disks: too small, read-only: not offered" ;; *) fail "disks: mmcblk0/sde → '$(why mmcblk0)|$(why sde)'" ;; esac
case "$(why mmcblk1)" in *"memory card"*) ok "disks: a memory card in a built-in reader (not USB, not 'removable') is never offered — built-in eMMC storage is not taken for one" ;; *) fail "disks: mmcblk1 → '$(why mmcblk1)'" ;; esac
[ "$(printf '%s\n' "$rows" | awk -F'|' '$1 == "nvme0n1" { print $6 "|" $7 }')" = "NVME-SERIAL-1|eui.0001" ] && ok "disks: each row carries the disk's serial number and WWN" || fail "disks: serial columns → $rows"
printf '%s\n' "$rows" | grep -q '^sr0\|^loop0' && fail "disks: a DVD drive or a loop device is listed" || ok "disks: DVD drives and loop devices are not listed"
case "$(printf '%s\n' "$rows" | awk -F'|' '$1 == "nvme0n1" { print $4 }')" in *'ntfs "Windows"'*) ok "disks: what is on the disk now is shown (ntfs \"Windows\")" ;; *) fail "disks: holds → $rows" ;; esac
view=$(PATH="$T/bin:$PATH" spi "$T/a/sp" "$T/run-d" "$T/a/stick" 'disk_rows | overview')
case "$view" in *"> nvme0n1"*"465.8 GB"*"serial number NVME-SERIAL-1"*"- sda"*) ok "disks: the overview a person reads — the choice first (with its serial number), the others with their reason" ;; *) fail "overview: $view" ;; esac

# ── 3b. which disk the stick's rule takes by itself, and the look right before the erase ──────────────────────────────────────
rule(){ PATH="$T/bin:$PATH" spi "$T/a/sp" "$T/run-r" "$T/a/stick" "list_disks; RULE='$1'; r=\$(rule_row) && echo \"\${r%%|*}\" || echo none"; }
[ "$(rule only)" = nvme0n1 ] && ok "rule only: the one internal disk is taken without a question" || fail "rule only → $(rule only)"
[ "$(rule NVME-SERIAL-1)|$(rule eui.0001)" = "nvme0n1|nvme0n1" ] && ok "rule <serial number> (or WWN): that disk is taken without a question" || fail "rule serial → $(rule NVME-SERIAL-1)|$(rule eui.0001)"
[ "$(rule nvme0n1)" = none ] && ok "rule <a name>: never — a name can be another disk at the next start (it asks)" || fail "rule by name → $(rule nvme0n1)"
[ "$(rule BACKUP-SERIAL)|$(rule SERIAL-OF-THE-WRITER)|$(rule NOPE)|$(rule ask)" = "none|none|none|none" ] && ok "rule: a serial number of a disk that is not offered (USB, the writer's), an unknown one, ask → it asks" || fail "rule refusals → $(rule BACKUP-SERIAL)|$(rule SERIAL-OF-THE-WRITER)|$(rule NOPE)|$(rule ask)"
sed 's/^sdc\tdisk\t256060514304\tsata\t0\t0\tSERIAL-OF-THE-WRITER/sdc\tdisk\t256060514304\tsata\t0\t0\tSECOND-INTERNAL/' "$T/disks.tsv" > "$T/two.tsv"
[ "$(FAKE_TSV="$T/two.tsv" rule only)" = none ] && [ "$(FAKE_TSV="$T/two.tsv" rule SECOND-INTERNAL)" = sdc ] && ok "rule only with two internal disks: it asks; a serial number still names one of them" || fail "rule with two disks → $(FAKE_TSV="$T/two.tsv" rule only)|$(FAKE_TSV="$T/two.tsv" rule SECOND-INTERNAL)"
: > "$T/none.tsv"
out=$(FAKE_TSV="$T/none.tsv" PATH="$T/bin:$PATH" spi "$T/a/sp" "$T/run-n" "$T/a/stick" 'list_disks; echo "n=$(offered_n) offered=[$(offered)]"; cat "$RUN/disks"')
case "$out" in "n=0 offered=[]"*"no disk in this computer that SelfPrivacy can go on"*) ok "no disk at all: nothing is offered" ;; *) fail "no disks → $out" ;; esac
same(){ FAKE_TSV="$1" PATH="$T/bin:$PATH" spi "$T/a/sp" "$T/run-s" "$T/a/stick" "CHOSEN='$(printf '%s\n' "$rows" | awk -F'|' '$1 == "nvme0n1"')'; same_disk && echo same"; }
[ "$(same "$T/disks.tsv" | tail -1)" = same ] && ok "before the erase: the chosen disk is still there, the same disk under its name → it goes on" || fail "same_disk → $(same "$T/disks.tsv")"
sed 's/NVME-SERIAL-1/ANOTHER-DISK/' "$T/disks.tsv" > "$T/swap.tsv"
case "$(same "$T/swap.tsv")" in *"now belongs to another disk"*"nothing erased"*) ok "before the erase: another disk under the chosen name (another serial number) → nothing erased" ;; *) fail "same_disk, swapped → $(same "$T/swap.tsv")" ;; esac
grep -v '^nvme0n1' "$T/disks.tsv" > "$T/gone.tsv"
case "$(same "$T/gone.tsv")" in *"is not there any more"*"nothing erased"*) ok "before the erase: the chosen disk gone → nothing erased" ;; *) fail "same_disk, gone → $(same "$T/gone.tsv")" ;; esac
sed 's/^nvme0n1\tdisk\t500107862016\tnvme\t0\t0/nvme0n1\tdisk\t500107862016\tusb\t0\t0/' "$T/disks.tsv" > "$T/usb.tsv"
case "$(same "$T/usb.tsv")" in *"nvme0n1 is a USB or removable drive"*"nothing erased"*) ok "before the erase: the chosen disk no longer one that may be erased → nothing erased" ;; *) fail "same_disk, not offered → $(same "$T/usb.tsv")" ;; esac

# ── 3c. the partitions just made are taken by their NUMBER, and checked before anything goes onto them ───────────────────────
# (2026-12-08, a real computer with an NVMe disk: the kernel gave partition 2 the lower device number, lsblk listed it first, the
#  installer took "the first" for the EFI partition — the system went onto the 512 MiB one and nixos-install ran out of room.)
if grep -q '^take_parts(){' "$SPI"; then
  mkdir -p "$T/sys/block/nvme0n1/nvme0n1p1" "$T/sys/block/nvme0n1/nvme0n1p2" "$T/sys/block/nvme0n1/queue" "$T/sys/block/sdc/sdc1"
  echo 1 > "$T/sys/block/nvme0n1/nvme0n1p1/partition"; echo 2 > "$T/sys/block/nvme0n1/nvme0n1p2/partition"; echo 1 > "$T/sys/block/sdc/sdc1/partition"
  # lsblk's list as it was that day: partition 2 before partition 1
  awk -F'\t' '$1 == "nvme0n1p1" { held = $0; next } { print } $1 == "nvme0n1p2" { print held }' "$T/disks.tsv" > "$T/p2first.tsv"
  [ "$(FAKE_TSV="$T/p2first.tsv" PATH="$T/bin:$PATH" lsblk -ln -o PATH,TYPE /dev/nvme0n1 | awk '$2 == "part" { print $1; exit }')" = /dev/nvme0n1p2 ] || fail "(test: the stand-in list does not have partition 2 first)"
  tp(){ FAKE_TSV="${3:-$T/disks.tsv}" PATH="$T/bin:$PATH" spi "$T/a/sp" "$T/run-p" "$T/a/stick" "FW=$1; DISK=/dev/$2; if take_parts; then echo \"esp=\$ESP root=\$ROOT\"; else echo not-yet; fi"; }
  [ "$(tp uefi nvme0n1 "$T/p2first.tsv")" = "esp=/dev/nvme0n1p1 root=/dev/nvme0n1p2" ] && ok "partitions: taken by their number — partition 1 is the EFI one and partition 2 the system's, also when the list has partition 2 first (an NVMe disk)" || fail "take_parts, partition 2 listed first → $(tp uefi nvme0n1 "$T/p2first.tsv")"
  [ "$(tp uefi nvme0n1)|$(tp bios sdc)" = "esp=/dev/nvme0n1p1 root=/dev/nvme0n1p2|esp= root=/dev/sdc1" ] && ok "partitions: UEFI — the EFI partition and the system's; BIOS — the one partition" || fail "take_parts → $(tp uefi nvme0n1)|$(tp bios sdc)"
  rm -rf "$T/sys/block/nvme0n1/nvme0n1p2"; one=$(tp uefi nvme0n1)
  mkdir -p "$T/sys/block/nvme0n1/nvme0n1p3"; echo 3 > "$T/sys/block/nvme0n1/nvme0n1p3/partition"; odd=$(tp uefi nvme0n1)
  mkdir -p "$T/sys/block/nvme0n1/nvme0n1p2"; echo 2 > "$T/sys/block/nvme0n1/nvme0n1p2/partition"; three=$(tp uefi nvme0n1); rm -rf "$T/sys/block/nvme0n1/nvme0n1p3"
  [ "$one|$odd|$three|$(tp bios nvme0n1)|$(tp uefi sdc)|$(tp uefi sdz)" = "not-yet|not-yet|not-yet|not-yet|not-yet|not-yet" ] && ok "partitions: not all there yet, one too many, another number, another layout than the firmware's → it does not go on" || fail "take_parts on a wrong set → $one|$odd|$three|$(tp bios nvme0n1)|$(tp uefi sdc)|$(tp uefi sdz)"
  sizes(){ FAKE_TSV="$1" PATH="$T/bin:$PATH" spi "$T/a/sp" "$T/run-p" "$T/a/stick" "FW=uefi; DISK=/dev/nvme0n1; ESP=/dev/nvme0n1p1; ROOT=/dev/nvme0n1p2; check_parts 500107862016 && echo sizes-fine"; }
  [ "$(sizes "$T/disks.tsv")" = sizes-fine ] && ok "partitions: the system's is the big one and the EFI one is small → it goes on" || fail "check_parts → $(sizes "$T/disks.tsv")"
  awk -F'\t' -v OFS='\t' '$1 == "nvme0n1p1" { $3 = 499000000000 } $1 == "nvme0n1p2" { $3 = 536870912 } { print }' "$T/disks.tsv" > "$T/sizes.tsv"
  case "$(sizes "$T/sizes.tsv")" in *"== failed: the partition for the system, /dev/nvme0n1p2, is 512.0 MB on a disk of 465.8 GB"*"stopped before anything is installed"*) ok "partitions: a small one where the system should go → stopped before a file system is made, and it says why" ;; *) fail "check_parts, sizes swapped → $(sizes "$T/sizes.tsv")" ;; esac
  mkdir -p "$T/bin2"
  printf '#!/usr/bin/env bash\necho "$FAKE_SRC"\n' > "$T/bin2/findmnt"; printf '#!/usr/bin/env bash\nprintf "Avail\\n%%s\\n" "$FAKE_AVAIL"\n' > "$T/bin2/df"; chmod +x "$T/bin2/findmnt" "$T/bin2/df"
  room(){ FAKE_SRC="$1" FAKE_AVAIL="$2" PATH="$T/bin2:$T/bin:$PATH" spi "$T/a/sp" "$T/run-p" "$T/a/stick" "ROOT=/dev/nvme0n1p2; check_target 1024209543168 && echo target-fine"; }
  [ "$(room /dev/nvme0n1p2 950000000000)" = target-fine ] && ok "before the download: the system's partition is what the install goes onto, with the room of the disk → it goes on" || fail "check_target → $(room /dev/nvme0n1p2 950000000000)"
  case "$(room /dev/nvme0n1p2 288358400)" in *"== failed: the new system partition (/dev/nvme0n1p2) has 275.0 MB of room on a disk of 953.9 GB"*"stopped before anything is installed"*) ok "before the download: 275 MB of room on a 954 GB disk (that day's numbers) → stopped there, and it says why" ;; *) fail "check_target, no room → $(room /dev/nvme0n1p2 288358400)" ;; esac
  case "$(room /dev/nvme0n1p1 950000000000)|$(room "" 950000000000)" in *"holds /dev/nvme0n1p1 instead of /dev/nvme0n1p2"*"|"*"holds nothing instead of /dev/nvme0n1p2"*) ok "before the download: another partition, or nothing, where the install goes → stopped there" ;; *) fail "check_target, wrong source → $(room /dev/nvme0n1p1 950000000000)|$(room "" 950000000000)" ;; esac
  out=$(spi "$T/a/sp" "$T/run-m" "$T/a/stick" 'must "making a thing" sh -c "echo quiet; echo also-quiet >&2"; echo went-on; must "making the swap" sh -c "echo no space left >&2; exit 3"; echo not-reached'; echo "rc=$?")
  [ "$out" = "went-on"$'\n'"no space left"$'\n'"== failed: making the swap did not work — the lines above say why"$'\n'"rc=1" ] && [ "$(cat "$T/run-m/state")" = failed ] \
    && ok "a disk step that fails: what it said is in the log, the install stops and names the step (a step that works says nothing)" || fail "must → $out"
  grep -q 'esp=\${parts\[0\]}' "$SPI" && fail "the installer still takes a partition by its place in lsblk's list" || ok "the installer takes no partition by its place in a list any more"
else fail "this sp-install.sh takes the partitions just made by their place in lsblk's list (take_parts is missing): the install of 2026-12-08 failed on that"; fi

# ── 3d. / and /boot are named by the ID that is ON the partition, and the installed system is checked before the restart ─────
# (2026-12-08, the same computer, the install after: the live system still listed the file system that had been on the EFI
#  partition before — nixos-generate-config took that left-over name for /boot, and the installed server waited at its start for
#  a partition that was nowhere: "Timed out waiting for device /dev/disk/by-uuid/…", emergency mode, the root account locked.)
if grep -q '^hardware_file(){' "$SPI"; then
  mkdir -p "$T/bin3" "$T/mnt/etc/nixos"
  # blkid -p … <partition>: the ID on the partition itself (the stand-in reads it from $FAKE_IDS: "<partition> <id>" lines)
  printf '#!/usr/bin/env bash\ncase " $* " in *" -p "*) ;; *) echo "blkid without -p (the system'"'"'s list, not the partition)" >&2; exit 9;; esac\nawk -v d="${@: -1}" '"'"'$1 == d { print $2; f = 1 } END { exit f ? 0 : 2 }'"'"' "$FAKE_IDS"\n' > "$T/bin3/blkid"
  # nixos-generate-config as it was that day: asked for the file systems it names /boot by the left-over ID
  cat > "$T/bin3/nixos-generate-config" <<'EOG'
#!/usr/bin/env bash
printf '%s\n' "$*" >> "$FAKE_ASKED"
[ -z "${FAKE_HW_BROKEN:-}" ] || { printf '{ ... }:\n{\n  imports = [ ];\n'; exit 0; }
printf '{ config, lib, pkgs, modulesPath, ... }:\n\n{\n  imports =\n    [ (modulesPath + "/installer/scan/not-detected.nix")\n    ];\n\n'
printf '  boot.initrd.availableKernelModules = [ "nvme" "xhci_pci" "usb_storage" "sd_mod" ];\n  boot.kernelModules = [ "kvm-intel" ];\n\n'
case " $* " in *" --no-filesystems "*) ;; *)
  printf '  fileSystems."/" =\n    { device = "/dev/disk/by-uuid/aaaaaaaa-1111-4222-8333-444444444444";\n      fsType = "ext4";\n    };\n\n'
  printf '  fileSystems."/boot" =\n    { device = "/dev/disk/by-uuid/0BAD-01D0";\n      fsType = "vfat";\n      options = [ "fmask=0077" "dmask=0077" ];\n    };\n\n  swapDevices = [ ];\n\n' ;;
esac
printf '  nixpkgs.hostPlatform = lib.mkDefault "x86_64-linux";\n}\n\n'
EOG
  printf '#!/usr/bin/env bash\n[ -n "${FAKE_FSTAB:-}" ] && [ -f "$FAKE_FSTAB" ] && cat "$FAKE_FSTAB"\n' > "$T/bin3/chroot"
  printf '#!/usr/bin/env bash\nexit 1\n' > "$T/bin3/nixos-enter"
  chmod +x "$T/bin3"/*
  printf '/dev/nvme0n1p1 C0DE-0001\n/dev/nvme0n1p2 aaaaaaaa-1111-4222-8333-444444444444\n/dev/sdc1 bbbbbbbb-1111-4222-8333-444444444444\n' > "$T/ids"
  HW="$T/mnt/etc/nixos/hardware-configuration.nix"
  hw(){ rm -f "$HW" "$T/asked"; FAKE_IDS="${3:-$T/ids}" FAKE_ASKED="$T/asked" SP_MNT="$T/mnt" PATH="$T/bin3:$PATH" spi "$T/a/sp" "$T/run-h" "$T/a/stick" "ESP=$1; ROOT=$2; hardware_file; echo written"; }   # called as the install calls it: a plain line, so a command that fails inside it ends the installer (set -e)
  out=$(hw /dev/nvme0n1p1 /dev/nvme0n1p2)
  grep -q 'device = "/dev/disk/by-uuid/C0DE-0001"' "$HW" 2>/dev/null && ! grep -q '0BAD-01D0' "$HW" && [ "$(grep -c 'fileSystems\."/boot"' "$HW")" = 1 ] \
    && ok "the hardware file: /boot is named by the ID read on the EFI partition itself — not by the left-over name nixos-generate-config would have taken" || fail "hardware_file → $out; $(grep -n 'by-uuid' "$HW" 2>&1 | tr '\n' ' ')"
  grep -q 'device = "/dev/disk/by-uuid/aaaaaaaa-1111-4222-8333-444444444444"' "$HW" && [ "$(grep -c 'fileSystems\."/" =' "$HW")" = 1 ] && grep -q 'fsType = "ext4"' "$HW" && grep -q 'options = \[ "fmask=0077" "dmask=0077" \]' "$HW" \
    && ok "the hardware file: / by the ID on the system's partition (ext4); /boot as vfat that only root reads" || fail "hardware_file wrote: $(grep -n 'fileSystems\|fsType\|options' "$HW" | tr '\n' ' ')"
  grep -q -- '--no-filesystems' "$T/asked" && grep -q '"nvme" "xhci_pci"' "$HW" && grep -q 'not-detected.nix' "$HW" && [ "$(tail -n 1 "$HW")" = "}" ] && [ "$(grep -c '^}$' "$HW")" = 1 ] && [ ! -e "$HW.part" ] \
    && ok "the hardware file: nixos-generate-config is asked for the hardware only (--no-filesystems); what it found stays, the file is one closed set" || fail "hardware_file asked '$(cat "$T/asked" 2>/dev/null)' and wrote $(wc -l < "$HW") lines ending in '$(tail -n 1 "$HW")'"
  if command -v nix-instantiate >/dev/null 2>&1; then
    nix-instantiate --parse "$HW" >/dev/null 2>"$T/parse.err" && ok "the hardware file: Nix reads it (nix-instantiate --parse)" || fail "the hardware file is not Nix: $(head -3 "$T/parse.err")"
  else echo "skip  nix-instantiate is not on this computer: the hardware file is not parsed here"; fi
  grep -q '/ is the file system aaaaaaaa-1111-4222-8333-444444444444 on /dev/nvme0n1p2, /boot is C0DE-0001 on /dev/nvme0n1p1' <<< "$out" && ok "… and the install's log says which file system is on which partition" || fail "hardware_file said: $out"
  out=$(hw "" /dev/sdc1); grep -q 'by-uuid/bbbbbbbb-1111-4222-8333-444444444444' "$HW" && ! grep -q '/boot' "$HW" && ok "the hardware file, BIOS: the one partition, no /boot" || fail "hardware_file (bios) → $out"
  printf '/dev/nvme0n1p2 aaaaaaaa-1111-4222-8333-444444444444\n' > "$T/ids-noesp"
  case "$(hw /dev/nvme0n1p1 /dev/nvme0n1p2 "$T/ids-noesp")" in *"== failed: cannot read the ID of the file system just made on /dev/nvme0n1p1, the EFI partition"*) [ "$(cat "$T/run-h/state")" = failed ] && ok "a partition whose file system cannot be read (blkid ends with an error, as the real one does): stopped, naming the partition — not ended without a word" || fail "an unreadable EFI partition: the state is $(cat "$T/run-h/state" 2>/dev/null)" ;; *) fail "an unreadable EFI partition did not stop the install with its reason: $(hw /dev/nvme0n1p1 /dev/nvme0n1p2 "$T/ids-noesp" | tail -2 | tr '\n' ' ')" ;; esac
  case "$(FAKE_HW_BROKEN=1 hw /dev/nvme0n1p1 /dev/nvme0n1p2)" in *"== failed: nixos-generate-config wrote a hardware file this installer cannot put the file systems into"*) ok "a hardware file that is not one closed set: stopped, nothing is guessed" ;; *) fail "a broken hardware file was taken" ;; esac
  # before the restart: the installed system's own list (/etc/fstab) against the disk
  tab(){ printf '# This is a generated file.  Do not edit!\n\n# Filesystems.\n%s\n\n# Swap devices.\n' "$1" > "$T/fstab"; }
  cs(){ FAKE_FSTAB="${3-$T/fstab}" FAKE_IDS="${FAKE_IDS_FOR_CS:-$T/ids}" SP_MNT="$T/mnt" PATH="$T/bin3:$PATH" spi "$T/a/sp" "$T/run-c" "$T/a/stick" "ESP=$1; ROOT=$2; check_start; echo goes-on"; }
  tab "/dev/disk/by-uuid/aaaaaaaa-1111-4222-8333-444444444444 / ext4 x-initrd.mount 0 1"$'\n'"/dev/disk/by-uuid/C0DE-0001 /boot vfat fmask=0077,dmask=0077 0 2"
  out=$(cs /dev/nvme0n1p1 /dev/nvme0n1p2); case "$out" in *"✓ checked: what the server waits for at its start (/ and /boot) is on this disk"*goes-on) ok "before the restart: the installed system waits for / and /boot under the IDs that are on the disk → it restarts" ;; *) fail "check_start → $out" ;; esac
  tab "/dev/disk/by-uuid/aaaaaaaa-1111-4222-8333-444444444444 / ext4 x-initrd.mount 0 1"$'\n'"/dev/disk/by-uuid/0BAD-01D0 /boot vfat fmask=0077,dmask=0077 0 2"
  out=$(cs /dev/nvme0n1p1 /dev/nvme0n1p2); case "$out" in *"== failed: the system just installed would look for /boot on /dev/disk/by-uuid/0BAD-01D0 when it starts, but the file system made for it has the ID C0DE-0001: it would not start — stopped before the restart"*"the stick can be used again"*) [ "$(cat "$T/run-c/state")" = failed ] && ok "before the restart: a system that would wait for a /boot that is not there (that day's fault) → stopped BEFORE the restart, saying which ID it waits for and which one is there" || fail "check_start said it but the state is $(cat "$T/run-c/state")" ;; *) fail "a system waiting for a left-over /boot would have been restarted: $out" ;; esac
  tab "/dev/disk/by-uuid/C0DE-0001 /boot vfat fmask=0077,dmask=0077 0 2"
  case "$(cs /dev/nvme0n1p1 /dev/nvme0n1p2)" in *"would look for / on nothing when it starts"*) ok "before the restart: no / in the installed system's list → stopped" ;; *) fail "a list without / passed" ;; esac
  tab "/dev/disk/by-uuid/aaaaaaaa-1111-4222-8333-444444444444 / ext4 x-initrd.mount 0 1"$'\n'"/dev/disk/by-uuid/C0DE-0001 /boot vfat fmask=0077,dmask=0077 0 2"$'\n'"/dev/disk/by-uuid/dddddddd-1111-4222-8333-444444444444 /data ext4 defaults 0 2"
  case "$(cs /dev/nvme0n1p1 /dev/nvme0n1p2)" in *"would wait for /dev/disk/by-uuid/dddddddd-1111-4222-8333-444444444444 (/data) when it starts, which this installer did not make"*) ok "before the restart: one more partition the system would wait for, which the installer did not make → stopped" ;; *) fail "a list with a partition nobody made passed" ;; esac
  tab "/dev/disk/by-uuid/bbbbbbbb-1111-4222-8333-444444444444 / ext4 x-initrd.mount 0 1"$'\n'"tmpfs /tmp tmpfs defaults 0 0"
  case "$(cs "" /dev/sdc1)" in *"is on this disk"*goes-on) ok "before the restart, BIOS: / alone is enough; what is no partition (tmpfs) is not asked for" ;; *) fail "check_start (bios) → $(cs "" /dev/sdc1)" ;; esac
  out=$(cs /dev/nvme0n1p1 /dev/nvme0n1p2 "$T/no-such-fstab"); case "$out" in *"could not be read back — not checked against the disk"*goes-on) ok "the installed system's list cannot be read back: said, and the install goes on (the file systems were written from the partitions' own IDs)" ;; *) fail "an unreadable list → $out" ;; esac
  tab "/dev/disk/by-uuid/aaaaaaaa-1111-4222-8333-444444444444 / ext4 x-initrd.mount 0 1"$'\n'"/dev/disk/by-uuid/C0DE-0001 /boot vfat fmask=0077,dmask=0077 0 2"
  out=$(FAKE_IDS_FOR_CS="$T/ids-noesp" cs /dev/nvme0n1p1 /dev/nvme0n1p2); case "$out" in *"== failed: the system just installed would look for /boot on /dev/disk/by-uuid/C0DE-0001 when it starts, but the file system made for it has the ID (unreadable)"*) ok "before the restart: a partition that cannot be read any more → stopped, with its reason" ;; *) fail "check_start with an unreadable partition → $(tail -2 <<< "$out" | tr '\n' ' ')" ;; esac
  body=$(awk '/^do_install\(\)\{/,/^}/' "$SPI")
  a=$(grep -n 'hardware_file' <<< "$body" | head -1 | cut -d: -f1); b=$(grep -n 'nixos-install ' <<< "$body" | head -1 | cut -d: -f1)
  c=$(grep -n 'check_start' <<< "$body" | head -1 | cut -d: -f1); d=$(grep -n 'secrets_apply' <<< "$body" | head -1 | cut -d: -f1); e=$(grep -n 'stick_done' <<< "$body" | head -1 | cut -d: -f1)
  [ -n "$a" ] && [ -n "$c" ] && [ "$a" -lt "$b" ] && [ "$b" -lt "$c" ] && [ "$c" -lt "$d" ] && [ "$d" -lt "$e" ] \
    && ok "the install: the hardware file before nixos-install; the check after it and before the credentials go onto the disk and the stick is marked used" || fail "do_install's order: hardware_file $a, nixos-install $b, check_start $c, secrets_apply $d, stick_done $e"
  grep -v '^[[:space:]]*#' "$SPI" | grep 'nixos-generate-config --' | grep -qv -- '--no-filesystems' && fail "the installer still lets nixos-generate-config name the file systems" || ok "the installer never lets nixos-generate-config name a file system"
  grep -v '^[[:space:]]*#' "$SPI" | grep -q 'for [a-z_]* in /dev/disk/by-uuid/\|ls [^|]*/dev/disk/by-uuid\|readlink[^|]*by-uuid' && fail "the installer reads the system's list of IDs" || ok "the installer reads no ID from the system's list (/dev/disk/by-uuid)"
else fail "this sp-install.sh lets nixos-generate-config name / and /boot (hardware_file is missing): the install of 2026-12-08 21:44 could not start on that"; fi

# ── 4. the answer, the status, the log for dash ──────────────────────────────────────────────────────────────────────────────
R="$T/run-a"; mkdir -p "$R"; printf '%s\n' "$rows" > "$R/rows"
ans(){ PATH="$T/bin:$PATH" SP_STICK_DIR="$T/a/sp" SP_RUN_DIR="$R" bash "$SPI" answer "$1" 2>&1; echo "rc=$?"; }
echo starting > "$R/state"
case "$(ans nvme0n1)" in *"no disk is being asked for now"*"rc=2") ok "answer: only while the installer asks (else exit 2)" ;; *) fail "answer outside choose: $(ans nvme0n1)" ;; esac
echo choose > "$R/state"
case "$(ans sdb)" in *"sdb is a USB or removable drive"*"rc=1") ok "answer: a disk that is not offered is refused, with its reason (exit 1)" ;; *) fail "answer sdb: $(ans sdb)" ;; esac
case "$(ans sda)" in *"never erased"*"rc=1") ok "answer: the stick itself is refused" ;; *) fail "answer sda: $(ans sda)" ;; esac
case "$(ans nope)" in *"is not a disk of this computer — one of: nvme0n1"*"rc=1") ok "answer: an unknown name says which disks there are" ;; *) fail "answer nope: $(ans nope)" ;; esac
[ ! -e "$R/choice" ] && ok "answer: nothing is chosen by a refused answer" || fail "a refused answer left a choice"
case "$(ans BACKUP-SERIAL)" in *"sdb is a USB or removable drive"*"rc=1") ok "answer: a serial number of a disk that is not offered is refused, with its reason" ;; *) fail "answer BACKUP-SERIAL: $(ans BACKUP-SERIAL)" ;; esac
[ ! -e "$R/choice" ] || fail "a refused serial number left a choice"
case "$(ans NVME-SERIAL-1)" in "chosen: nvme0n1"*"rc=0") [ "$(cat "$R/choice")" = nvme0n1 ] && [ "$(cat "$R/choice-row")" = "$(printf '%s\n' "$rows" | awk -F'|' '$1 == "nvme0n1"')" ] && ok "answer: an offered disk is taken by its serial number (the disk as it was when chosen is kept, for the look before the erase)" || fail "choice files" ;; *) fail "answer NVME-SERIAL-1: $(ans NVME-SERIAL-1)" ;; esac
rm -f "$R/choice" "$R/choice-row"
case "$(ans /dev/nvme0n1)" in "chosen: nvme0n1"*"rc=0") [ "$(cat "$R/choice")" = nvme0n1 ] && ok "answer: an offered disk is taken (by name or /dev/ path)" || fail "choice file" ;; *) fail "answer nvme0n1: $(ans /dev/nvme0n1)" ;; esac
echo "the detail" > "$R/detail"
st=$(PATH="$T/bin:$PATH" SP_STICK_DIR="$T/a/sp" SP_RUN_DIR="$R" bash "$SPI" status)
case "$st" in "state=choose"*"detail=the detail"*"domain=example.org"*"firmware="*"choice=nvme0n1") ok "status: state, detail, domain, firmware, choice" ;; *) fail "status: $st" ;; esac
printf 'one\ntwo\nthree\n' > "$R/log"; echo installed > "$R/state"
out=$(SP_RUN_DIR="$R" bash "$SPI" follow 2; echo "rc=$?")
[ "$out" = "two"$'\n'"three"$'\n'"[sp-install] state=installed line=4"$'\n'"rc=0" ] && ok "follow: the log from a line on, then how it ended (for dash to go on from)" || fail "follow: $out"
echo used > "$R/stick"; out=$(SP_RUN_DIR="$R" bash "$SPI" follow 4); rm -f "$R/stick"
[ "$out" = "[sp-install] state=installed line=4 stick=used" ] && ok "follow: … and whether the stick was wiped" || fail "follow with stick: $out"
echo failed > "$R/state"
out=$(SP_RUN_DIR="$R" bash "$SPI" follow 4; echo "rc=$?")
[ "$out" = "[sp-install] state=failed line=4"$'\n'"rc=1" ] && ok "follow: a failed install ends it with exit 1" || fail "follow failed: $out"
# req 216: follow goes on through the wifi menu and the stick coming out; the screen's own follow stops there (it shows them itself)
printf 'one\n== wifi: pick a wifi\n' > "$R/log"; echo wifi > "$R/state"; rm -f "$R/console-line"
out=$(SP_RUN_DIR="$R" timeout 10 bash "$SPI" follow 1 console; echo "rc=$?")
[ "$out" = "one"$'\n'"== wifi: pick a wifi"$'\n'"rc=0" ] && [ "$(cat "$R/console-line" 2>/dev/null)" = 3 ] && ok "follow, the screen's: it stops at the wifi menu, saying where to go on from" || fail "follow console at wifi: $out (line $(cat "$R/console-line" 2>/dev/null))"
printf 'one\n== remove-stick: TAKE THE STICK OUT NOW\n' > "$R/log"; echo remove-stick > "$R/state"
( SP_RUN_DIR="$R" timeout 20 bash "$SPI" follow 2 > "$T/fo.out"; echo "rc=$?" >> "$T/fo.out" ) & fp=$!
sleep 3; printf '>>> Great — the stick is out. Restarting now.\n' >> "$R/log"; printf 'installed\n' > "$R/state"; wait "$fp"
[ "$(cat "$T/fo.out")" = "== remove-stick: TAKE THE STICK OUT NOW"$'\n'">>> Great — the stick is out. Restarting now."$'\n'"[sp-install] state=installed line=4"$'\n'"rc=0" ] \
  && ok "follow (dash's): it waits while the stick is to come out, then gives the last line and how it ended" || fail "follow through remove-stick: $(cat "$T/fo.out")"
grep -q '^cmd_follow(){' "$SPI" && ! sed -n '/^cmd_follow(){/,/^}/p' "$SPI" | grep -Eq '\$\((cat|wc|sed)|[|] *(sed|wc|cat)|^ *(sleep|sed|cat|wc) ' \
  && ok "follow uses no program (bash alone): it goes on after the stick, which holds them all, is out" || fail "follow still starts programs"

# the internet first (req 216): a cable at once; else the stick's wifi, counted down; then the wifi menu; online → it goes on
RN="$T/run-n"; mkdir -p "$T/sys/class/net/wlan0" "$T/nm-n"; rm -f "$T/sys/class/net/wlan0/wireless"
on(){   # <how many looks fail> <wifi device?> <stick wifi?> <SP_WIFI_WAIT>: wait_online with a pretend internet and NetworkManager
  rm -rf "$RN"; echo 0 > "$T/looks"; if [ "$2" = yes ]; then : > "$T/sys/class/net/wlan0/wireless"; else rm -f "$T/sys/class/net/wlan0/wireless"; fi
  SP_NM_CONNS="$T/nm-n" SP_WIFI_WAIT="$4" spi "$T/a/sp" "$RN" "$T/a/stick" '
    curl(){ local n; n=$(( $(cat '"$T"'/looks) + 1 )); echo $n > '"$T"'/looks; [ "$n" -gt '"$1"' ]; }
    nmcli(){ case "$*" in *"--active"*) if [ -s '"$T"'/looks ] && [ -n "${SECRET_WIFI_SSID:-}" ] && [ "$(cat '"$T"'/looks)" -gt 3 ]; then echo "802-11-wireless:selfprivacy-wifi"; else echo "802-3-ethernet:Wired connection 1"; fi ;; esac; return 0; }
    sleep(){ command sleep 0.3; }
    '"$( [ "$3" = yes ] && echo 'SECRET_WIFI_SSID="Home Wifi"; SECRET_WIFI_PSK=12345678' )"'
    DISK=/dev/sdz; DOMAIN=example.org; wait_online; echo "rc=$? state=$(state)"'
}
out=$(on 0 no no 180)
[ "$out" = "## Getting internet access"$'\n'"   ✓ online by cable"$'\n'"rc=0 state=starting" ] && ok "internet: a cable that answers at once — one line" || fail "internet at once: $out"
out=$(on 2 no no 180)
case "$out" in "## Getting internet access"$'\n'"   waiting for the internet — through this computer's network cable into your router"$'\n'"[sp-progress] 0 0 600 Connecting through a network cable (600s remaining)"*"   ✓ online by cable"$'\n'"rc=0 state=starting") ok "internet: no wifi here — it waits for the cable, counting down its 10 minutes" ;; *) fail "internet by a late cable: $out" ;; esac
out=$(on 30 yes yes 4)
case "$out" in *"waiting for the internet — a network cable, or the wifi 'Home Wifi'"*"no internet over a cable — joining the wifi 'Home Wifi'"*"[sp-progress] "*" Connecting through a network cable or wifi (whichever is quicker) ("*"s remaining)"*"== wifi: no internet: pick a wifi on this computer's screen, or plug in a network cable"*"   ✓ joined 'Home Wifi'"$'\n'"~ == installing: erasing /dev/sdz"*"rc=0 state=installing")
  ok "internet: the stick's wifi tried, then the wifi menu (state wifi), then back to installing once online — saying how" ;; *) fail "internet by wifi after the menu: $out" ;; esac
[ -f "$T/nm-n/selfprivacy-wifi.nmconnection" ] && [ "$(stat -c %a "$T/nm-n/selfprivacy-wifi.nmconnection")" = 600 ] && ok "internet: the stick's wifi is a connection only root reads" || fail "internet: the stick's wifi connection"
out=$(on 30 yes no 4)
case "$out" in *"   waiting for the internet — through this computer's network cable"*"== wifi: no internet: pick a wifi"*"rc=0 state=installing") case "$out" in *"joining the wifi"*) fail "internet: it joined a wifi the stick does not have" ;; *) ok "internet: a stick without a wifi, on a computer with one — the menu too, after the wait" ;; esac ;; *) fail "internet, no stick wifi: $out" ;; esac

# the stick comes out (req 216): restart only once it is out — in bash alone; not out in time: it restarts anyway
RS="$T/run-s"; rm -rf "$RS" "$T/sys/block/sdz"; mkdir -p "$T/sys/block/sdz"; : > "$T/sysrq"
( SP_SYSRQ="$T/sysrq" SP_STICK_OUT_WAIT=20 spi "$T/a/sp" "$RS" "$T/a/stick" 'boot_disk(){ echo sdz; }; field(){ echo disk; }; systemctl(){ echo "systemctl $*"; }; DOMAIN=example.org; DISK=/dev/nvme0n1; remove_stick; echo "rc=$?"' > "$T/rs.out" ) & rp=$!
for _ in 1 2 3 4 5 6 7 8 9 10; do [ "$(cat "$RS/state" 2>/dev/null)" = remove-stick ] && break; sleep 0.5; done
st1=$(cat "$RS/state" 2>/dev/null); sleep 1; rb1=$(cat "$T/sysrq")
rm -rf "$T/sys/block/sdz"; wait "$rp"
[ "$st1" = remove-stick ] && [ -z "$rb1" ] && [ "$(cat "$T/sysrq")" = b ] && [ "$(cat "$RS/state")" = installed ] \
  && grep -qx '== remove-stick: TAKE THE STICK OUT NOW — this computer then restarts by itself, from its own disk' "$RS/log" && grep -qx '>>> Great — the stick is out. Restarting now.' "$RS/log" \
  && ok "the stick out: it says TAKE THE STICK OUT NOW, restarts only once it is out (after its 'Great'), state installed" || fail "remove_stick: state $st1, restart before: [$rb1], after: [$(cat "$T/sysrq")], log: $(tr '\n' '|' < "$RS/log")"
after=$(sed -n '/^remove_stick(){/,/^}/p' "$SPI" | awk '/nap 1; left=/ { on = 1; next } on && /^  if \[ -e/ { skip = 1 } on && skip && /^  fi$/ { skip = 0; next } on && !skip')
if grep -Eq '\$\((cat|sed|date|state)|(^|[;|&] *)(sleep|mv|cat|sed|sync|systemctl) |set_state' <<< "$after"; then fail "remove_stick starts a program after the stick is out: $after"; else ok "… after the stick is out it uses bash alone (nothing on the stick is started)"; fi
rm -rf "$RS"; mkdir -p "$T/sys/block/sdz"; : > "$T/sysrq"
out=$(SP_SYSRQ="$T/sysrq" SP_STICK_OUT_WAIT=1 spi "$T/a/sp" "$RS" "$T/a/stick" 'boot_disk(){ echo sdz; }; field(){ echo disk; }; systemctl(){ echo "systemctl $*"; }; sleep(){ :; }; DOMAIN=example.org; DISK=/dev/nvme0n1; remove_stick')
rm -rf "$T/sys/block/sdz"
case "$out" in *"== installed: SelfPrivacy for example.org is on /dev/nvme0n1 — the stick was not taken out within 0 minutes: restarting anyway"*"systemctl reboot") [ -z "$(cat "$T/sysrq")" ] && ok "the stick left in: after the wait it restarts anyway (an ordinary restart)" || fail "stick left in: sysrq used" ;; *) fail "stick left in: $out" ;; esac

out=$(SP_RUN_DIR="$R" bash "$SPI" run 2>&1; echo "rc=$?")
case "$out" in *"root only"*"rc=1"|*"not the live installer from the stick"*"rc=1") ok "run: refused outside the live installer (nothing done)" ;; *) fail "run: $out" ;; esac

# ── 5. this computer's own disks: never erased by a stick it wrote ───────────────────────────────────────────────────────────
ne=$(PATH="$T/bin:$PATH" sp_never_erase /dev/sda | tr '\n' ' ')
case " $ne" in *" BACKUP-SERIAL "*" NVME-SERIAL-1 "*" SERIAL-OF-THE-WRITER "*) case " $ne" in *" USBSTICK1 "*) fail "never-erase lists the stick itself" ;; *) ok "never-erase: the serial numbers of every disk here but the stick" ;; esac ;; *) fail "never-erase: '$ne'" ;; esac
printf 'sda\tdisk\t15000000000\tusb\t1\t0\tUSBSTICK1\t-\tGeneric\tFlash Disk\t-\t-\nsdb\tdisk\t256060514304\tsata\t0\t0\tWD 12 34\t-\tATA\tSpaced\t-\t-\nsdc\tdisk\t256060514304\tsata\t0\t0\t-\t-\tATA\tNameless\t-\t-\nzram0\tdisk\t8000000000\t-\t0\t0\t-\t-\t-\t-\t-\t-\n' > "$T/odd.tsv"
ne=$(FAKE_TSV="$T/odd.tsv" PATH="$T/bin:$PATH" sp_never_erase /dev/sda 2>"$T/ne.err")
[ "$ne" = "WD 12 34" ] && ok "never-erase: a serial number with spaces stays one line (as the stick's installer reads it)" || fail "never-erase, spaces: '$ne'"
printf 'WD 12 34\n' > "$T/a/sp-odd-ne"; out=$(FAKE_TSV="$T/odd.tsv" PATH="$T/bin:$PATH" SP_STICK_DIR="$T/a/sp" spi "$T/a/sp" "$T/run-o" "$T/a/stick" 'SP='"$T"'/spx; mkdir -p "$SP"; cp '"$T"'/a/sp-odd-ne "$SP/never-erase"; disk_rows' | awk -F'|' '$1 == "sdb" { print $5 }')
case "$out" in *"computer that wrote this stick"*) ok "never-erase: … and the installer recognises that disk by it" ;; *) fail "never-erase, spaces, on the stick: '$out'" ;; esac
grep -q "/dev/sdc of this computer has no serial number" "$T/ne.err" && ! grep -q zram "$T/ne.err" && ok "never-erase: a disk without a serial number is named (the stick cannot recognise it) — memory disks are not" || fail "never-erase, no serial: $(cat "$T/ne.err")"
[ "$(FAKE_TSV="$T/odd.tsv" PATH="$T/bin:$PATH" sp_disk_ident /dev/sdb)" != "$(FAKE_TSV="$T/odd.tsv" PATH="$T/bin:$PATH" sp_disk_ident /dev/sdc)" ] && [ -n "$(PATH="$T/bin:$PATH" sp_disk_ident /dev/sda)" ] && ok "the stick to write: another drive at the same name is told apart (serial number, size, model)" || fail "sp_disk_ident"
sys=$(sp_system_disks); if [ -n "$sys" ]; then bads=""; for x in $sys; do [ -b "$x" ] || bads=1; done; [ -z "$bads" ] && ok "this computer's own disks are found (never a stick to write): $(echo $sys)" || fail "sp_system_disks: $sys"; else echo "skip  sp_system_disks (no block device under / here)"; fi

# ── 6. a stick written before and never used: nothing of that install stays on it ─────────────────────────────────────────────
head -c $((70 * 1024 * 1024)) /dev/zero > "$T/pad"; sp_xorriso -outdev "$T/old.iso" -map "$T/f" /f -map "$T/pad" /pad >/dev/null 2>&1; rm -f "$T/pad"
if [ -s "$T/old.iso" ]; then
  again(){   # <wipe?>: the old stick (a bigger image, its block with a token), then written again with the small image
    cp "$T/old.iso" "$T/reused"; printf 'CF_TUNNEL_TOKEN=%s\n' "$TOKEN" | sp_write_block "$T/reused" "$(stat -c %s "$T/old.iso")" "$T/a/key.pub" >/dev/null
    [ -z "$1" ] || sp_wipe_old_block "$T/reused" >/dev/null
    dd if="$T/a/keyed.iso" of="$T/reused" conv=notrunc status=none; : | sp_write_block "$T/reused" "$(stat -c %s "$T/a/keyed.iso")" "$T/a/key.pub" >/dev/null
    grep -qaF "$TOKEN" "$T/reused" && echo there || echo gone
  }
  [ "$(again "")" = there ] && [ "$(again wipe)" = gone ] && ok "a stick written again: the unused credentials an earlier, bigger image left further up are wiped first" || fail "sp_wipe_old_block: without → $(again ""), with → $(again wipe)"
  rm -f "$T/reused" "$T/old.iso"
else fail "could not make the bigger old image"; fi
# ── 7. started over the network (verify item 58): no stick — dash sends /sp over SSH and the credentials as a FILE, /iso/sp/block ──
if grep -q '^on_net()' "$SPI"; then
  N="$T/net"; mkdir -p "$N/sp"; : > "$N/netboot"   # (/iso/netboot: nixos/sp-netboot.nix makes it at the start)
  printf 'ssh-ed25519 AAAATESTnet test@example\n' > "$N/key.pub"; cp "$N/key.pub" "$N/sp/authorized_keys"
  printf 'example.org\n' > "$N/sp/domain"; printf 'only\n' > "$N/sp/disk"; printf 'CF_TUNNEL_TOKEN WIFI_SSID WIFI_PSK\n' > "$N/sp/secrets"
  out=$(spi "$N/sp" "$N/run0" "" 'BLOCK=$(block_find) || BLOCK=""; echo "block=[$BLOCK] $(it) / $(again)"')
  [ "$out" = "block=[] the installer / start the install line on your own computer again" ] \
    && ok "network: no credentials sent yet — none found, and the words name the installer and the install line, not a stick" || fail "network, no block: '$out'"
  netblock(){ { printf 'SP-SECRETS-V1\nFOR=%s\n' "$(sha256sum < "$1" | cut -d' ' -f1)"; cat; } > "$N/sp/block"; }   # (as tools/netboot_lib.sh hands it over)
  printf 'CF_TUNNEL_TOKEN=%s\nWIFI_SSID=%s\nWIFI_PSK=%s\n' "$TOKEN" "Home Wifi" "$PSK" | netblock "$N/key.pub"
  out=$(spi "$N/sp" "$N/run1" "" 'BLOCK=$(block_find); secrets_load >/dev/null; printf "%s|%s|%s|%s" "$BLOCK" "$SECRET_CF_TUNNEL_TOKEN" "$SECRET_WIFI_SSID" "$SECRET_WIFI_PSK"')
  [ "$out" = "$N/sp/block 0 fresh|$TOKEN|Home Wifi|$PSK" ] && ok "network: the credentials dash sent (a file in the installer's memory) are read as a stick's block is" \
    || fail "network, the block: '$out'"
  out=$(spi "$N/sp" "$N/run2" "" 'BLOCK=$(block_find); secrets_load >/dev/null; stick_done; b=$(block_find); echo "now=${b##* } told=$(cat "$RUN/stick")"')
  case "$out" in *"✓ the credentials dash sent are erased"*"now=done told=used") ok "network: after the install they are erased (dash is told stick=used, as for a stick)" ;; *) fail "network, stick_done: '$out'" ;; esac
  case "$out" in *stick*marked*|*"write it again"*) fail "network: the end of the install speaks of a stick: '$out'" ;; *) ok "… and nothing in it speaks of a stick" ;; esac
  if grep -qaF "$TOKEN" "$N/sp/block" || grep -qaF "Home Wifi" "$N/sp/block"; then fail "network: a credential is still in the file"; else ok "network: none of the credentials is left in the file"; fi
  out=$(spi "$N/sp" "$N/run3" "" 'BLOCK=$(block_find); case "${BLOCK##* }" in done) echo done ;; esac')
  [ "$out" = done ] && ok "network: a second start of the same install finds it done (it erases nothing again)" || fail "network, done: '$out'"
  printf 'CF_TUNNEL_TOKEN=%s\nWIFI_SSID=x\nWIFI_PSK=12345678\n' "$TOKEN" | netblock "$T/a/key.pub"   # (another install's key)
  out=$(spi "$N/sp" "$N/run4" "" 'BLOCK=$(block_find); secrets_load'; echo "rc=$?")
  case "$out" in *"the credentials dash sent belong to another install"*"start the install line on your own computer again"*"rc=1") ok "network: credentials for another install's key are refused, in the network's words" ;;
    *) fail "network, another key: '$out'" ;; esac
  printf 'API_TOKEN=short\nCF_TUNNEL_TOKEN=%s\nWIFI_SSID=x\nWIFI_PSK=12345678\n' "$TOKEN" | netblock "$N/key.pub"
  out=$(spi "$N/sp" "$N/run5" "" 'BLOCK=$(block_find); secrets_load'; echo "rc=$?")
  case "$out" in *"the installer's API token is not one"*"start the install line"*"rc=1") ok "network: a credential of the wrong shape is refused before anything is erased — no stick named" ;; *) fail "network, wrong shape: '$out'" ;; esac
  rm -f "$N/netboot"; rm -f "$N/sp/block"
  out=$(spi "$N/sp" "$N/run6" "" 'echo "$(it)"')
  [ "$out" = "the stick" ] && ok "a stick stays a stick: without /iso/netboot and without the file the words are the stick's" || fail "stick words: '$out'"
else echo "skip  started over the network (this sp-install.sh has no on_net: a backend before verify item 58)"; fi
# the server's own screen (req 194): the installer's steps in colour, a short dash for the long one its font lacks — and the log untouched
if grep -q '^paint(){' "$SPI"; then
  pt(){ ( eval "$(sed -n '/^scr(){/,/^}/p' "$SPI")"; eval "$(sed -n '/^paint(){/,/^}/p' "$SPI")"; K_STEP=$1; K_OK=$2; K_WARN=$3; K_BAD=$4; K_B=$5; K_0=$6; K_DIM=${7:-}
          printf '%s\n' "== countdown: ERASING sdb — this computer's only internal disk — in 30 seconds" "-- 1/6  erasing /dev/sdb — bios layout" "-- 2/6  file systems" \
            "copying path x — not a step" "== installing: erasing" "== failed: it stopped — the lines above say why" "== installed: on /dev/sdb — restarting from it" \
            "[sp-install] state=installed line=9 stick=used" | paint ); }
  out=$(pt S: O: W: B: H: :0)
  want="W:== countdown: ERASING sdb - this computer's only internal disk - in 30 seconds:0
S:-- 1/6  erasing /dev/sdb - bios layout:0
S:-- 2/6  file systems:0
copying path x - not a step
H:== installing: erasing:0
B:== failed: it stopped - the lines above say why:0
O:== installed: on /dev/sdb - restarting from it:0"
  [ "$out" = "$want" ] && ok "the server's screen: each kind of step in its colour — also a line with a long dash —, the dash as a short one, the follow's end line left out" \
    || fail "the screen's painter: $(diff <(printf '%s\n' "$want") <(printf '%s\n' "$out") | head -6)"
  out=$(pt "" "" "" "" "" "" | tail -2)
  [ "$out" = "== installed: on /dev/sdb — restarting from it"$'\n'"[sp-install] state=installed line=9 stick=used" ] \
    && ok "… and where colour cannot show (not a screen) every line passes as it is" || fail "the painter without colour changed a line: $out"
  # req 216: a detail dim, a heading, ✓ as "ok" (the font has none), the count redrawn on one line, the wifi and the stick left to the screen
  out=$( ( eval "$(sed -n '/^paint(){/,/^}/p' "$SPI")"; K_STEP=S:; K_OK=O:; K_WARN=W:; K_BAD=B:; K_B=H:; K_0=:0; K_DIM=D:
          printf '%s\n' "~ nixos-install: a line" "## Getting internet access" "[sp-progress] 10 18 180 Connecting through a network cable or wifi (whichever is quicker) (162s remaining)" \
            "[sp-progress] 20 36 180 Connecting through a network cable or wifi (whichever is quicker) (144s remaining)" "   ✓ joined 'X'" "✓ installed: SelfPrivacy" "== wifi: pick one" "== remove-stick: TAKE IT OUT" \
            "== countdown: ERASING sda — in 30 seconds. SWITCH THIS COMPUTER OFF NOW to stop." | paint ) | cat -v)
  want="D:nixos-install: a line:0

H:== Getting internet access ==:0
^M^[[K   H:Connecting through a network cable or wifi (whichever is quicker) (162s remaining):0^M^[[K   H:Connecting through a network cable or wifi (whichever is quicker) (144s remaining):0
   O:ok:0 joined 'X'
O:ok installed: SelfPrivacy:0
W:== countdown: ERASING sda - in 30 seconds. B:SWITCH THIS COMPUTER OFF NOW to stop.:0"
  [ "$out" = "$want" ] && ok "the server's screen (req 216): details dim, headings, ✓ as ok, the count on one line, what to stop red; the wifi and the stick left to the screen itself" \
    || fail "the screen's painter, req 216: $(diff <(printf '%s\n' "$want") <(printf '%s\n' "$out") | head -12)"
else echo "skip  the screen's colours (this sp-install.sh has no painter yet: a backend before req 194)"; fi
echo; if [ "$bad" = 0 ]; then echo "all good"; else echo "$bad problem(s)"; fi; exit $(( bad > 0 ))
