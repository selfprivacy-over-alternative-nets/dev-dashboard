#!/usr/bin/env bash
# The USB-stick install (req 193), run for real against a VirtualBox VM that stands in for the SERVER — a complete run from
# nothing: the real chain (tools/e2e_install_usb.sh) writes the stick's image to a file, the VM gets that file as its first
# disk and a blank second disk, starts from the "stick" and installs SelfPrivacy for example.org BY ITSELF; the chain finds it by
# the key, follows the install, finds the installed server, stamps it and verifies it on the (host-only) network. Then this
# test looks at what the chain cannot see: the used stick (marked, no credential on it, image intact), the server without the
# stick after a power cycle, and that the used stick erases nothing on another computer.
#
#   bash tools/test_usb_vm.sh --firmware bios|efi --iso <installer.iso> --hostonly <vboxnetN> --flake <backend dir, for the stamp's pins>
#                             [--token]       a (fake) Cloudflare tunnel token goes onto the stick: it must end up on the server's disk,
#                                             root-only, and the chain must report that the tunnel did not connect (its only failure)
#                             [--creds]       req 193 (every credential on the stick): a made-up Tailscale auth key, made-up
#                                             Backblaze keys (bucket, server key, encryption key) and a made-up DuckDNS token go onto
#                                             the stick as well — the server must try each BY ITSELF at its first start and delete
#                                             the file it came in: Tailscale and Backblaze (the real ones) refuse made-up keys, and
#                                             the server says so (state=rejected / state=failed) at once; the DuckDNS updater keeps
#                                             its token (root only) and, the name being example.org, sends nothing (state=failed). The app's API token is always the test's own
#                                             (made here as dash makes it): the server must take it from the stick
#                             [--two-disks]   the VM has two internal disks: the stick is written for the serial number of the first
#                                             (TARGET_DISK=<serial number>) and takes that one by itself, whatever its name is this start
#                             [--screen-answer]  with --two-disks: the stick is told `only`, finds two disks and asks; nobody types at the
#                                             chain (no terminal) — the answer (a name) comes from elsewhere, as from the server's screen
#                             [--nvme]        the server's internal disk is an NVMe SSD (as in most computers of the last years), not a
#                                             SATA one — with --firmware efi (VirtualBox's BIOS starts from no NVMe disk). There the
#                                             kernel hands out the partitions' device numbers as they are free, in any order
#                                             (2026-12-08: partition 2 came first, the system went onto the EFI partition)
#                             [--used-disk]   that disk holds an earlier SelfPrivacy install already (its two partitions, with their
#                                             file systems): the second install on a computer
#                             [--left-over-id]  while the stick counts down, the live installer's list of IDs (/dev/disk/by-uuid) gets a
#                                             left-over name that points at the EFI partition — as the system itself left one there
#                                             on 2026-12-08 (the file system of the install before): nixos-generate-config took it
#                                             for /boot, and the installed server waited at its start for a partition that was
#                                             nowhere. The installer must name / and /boot by the IDs on the partitions themselves
#                             [--no-tor]      the install line's --no-tor (req 214): the stick says Tor off — the server gets no Tor at
#                                             all (userdata.json "tor" off, no Tor service, nothing on 7443/9050), and the chain's last
#                                             step says so. Without it: the server is also an onion service — its API's onion and
#                                             Nextcloud's own (req 214) answer through the real Tor network from this computer
#                             [--tag <name>]  names the VM and the work folder (default: the firmware), so two runs can go side by side
#                             [--keep]        leave the VM and its disks (default: removed at the end)
# Not through dash: no record is written. The domain is example.org, never yours. It takes 20 to 50 minutes and about 18 GB under
# ~/.cache/sp-usb-vm/<firmware>/ (images live on disk, not in /tmp).
# The host-only network needs VirtualBox's DHCP server (VBoxManage list dhcpservers); the VM's first card is NAT (the internet).
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
. "$HERE/install_lib.sh"
. "$HERE/onion_lib.sh"   # sp_onion_short (req 209)
FW=""; ISO=""; NET=""; FLAKE=""; TOKEN=""; CREDS=""; TWO=""; KEEP=""; SCREEN=""; TAG=""; NVME=""; USED=""; STALE=""; NOTOR=""
while [ $# -gt 0 ]; do case "$1" in
  --firmware) FW=$2; shift 2 ;; --iso) ISO=$2; shift 2 ;; --hostonly) NET=$2; shift 2 ;; --flake) FLAKE=$2; shift 2 ;;
  --token) TOKEN=1; shift ;; --creds) CREDS=1; shift ;; --two-disks) TWO=1; shift ;; --keep) KEEP=1; shift ;; --screen-answer) SCREEN=1; shift ;; --tag) TAG=$2; shift 2 ;;
  --nvme) NVME=1; shift ;; --used-disk) USED=1; shift ;; --left-over-id) STALE=1; shift ;; --no-tor) NOTOR=1; shift ;;
  __boot) MODE=boot; STICK=$2; shift 2 ;;
  *) echo "unknown argument: $1"; exit 2 ;;
esac; done
case "$FW" in bios|efi) ;; *) echo "--firmware bios|efi is required"; exit 2 ;; esac
[ -f "$ISO" ] || { echo "--iso <installer.iso> is required (the image built from the backend: nix build <backend>#packages.x86_64-linux.default)"; exit 2; }
[ -n "$NET" ] && VBoxManage list hostonlyifs | grep -qx "Name: *$NET" || { echo "--hostonly <vboxnetN> is required (VBoxManage list hostonlyifs)"; exit 2; }
[ -f "$FLAKE/flake.lock" ] || { echo "--flake <the backend directory the image was built from> is required (its flake.lock gives the stamp's pins)"; exit 2; }
PREFIX=$(VBoxManage list hostonlyifs | awk -v n="$NET" '$1 == "Name:" { f = ($2 == n) } f && $1 == "IPAddress:" { print $2 }' | cut -d. -f1-3)   # (from VirtualBox: the interface has no address while no VM uses it)
[ -n "$PREFIX" ] || { echo "VirtualBox knows no IPv4 address for $NET (VBoxManage list hostonlyifs)"; exit 2; }
TAG=${TAG:-$FW}; [[ "$TAG" =~ ^[A-Za-z0-9-]+$ ]] || { echo "--tag: letters, digits and - only"; exit 2; }
[ -z "$SCREEN" ] || [ -n "$TWO" ] || { echo "--screen-answer goes with --two-disks"; exit 2; }
[ -z "$NVME" ] || [ "$FW" = efi ] || { echo "--nvme goes with --firmware efi (VirtualBox's BIOS starts from no NVMe disk)"; exit 2; }
[ -z "$NVME" ] || [ -z "$TWO" ] || { echo "--nvme and --two-disks do not go together (VirtualBox gives every NVMe disk the same serial number)"; exit 2; }
[ -z "$STALE" ] || [ "$FW" = efi ] || { echo "--left-over-id goes with --firmware efi (the left-over name is the EFI partition's)"; exit 2; }
[ -z "$USED" ] || [ "$FW" = efi ] || { echo "--used-disk goes with --firmware efi (the earlier install it puts on the disk is a UEFI one)"; exit 2; }
DN='sd[a-z]'; [ -z "$NVME" ] || DN='nvme[0-9]n[0-9]'   # the internal disk's name in the stick's lines
VM="sp-usb-test-$TAG"; WORK="$HOME/.cache/sp-usb-vm/$TAG"
SSHO="-o IdentitiesOnly=yes -o BatchMode=yes -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o LogLevel=ERROR -o ConnectTimeout=6"
FAKE_TOKEN="eyJhIjoidGVzdC1vbmx5IiwidCI6Im5vdC1hLXJlYWwtdHVubmVsIiwicyI6InRlc3Qtb25seS1ub3QtYS1zZWNyZXQifQ"   # {"a":"test-only","t":"not-a-real-tunnel","s":"test-only-not-a-secret"}
APITOK=$(od -An -tx1 -N32 /dev/urandom | tr -d ' \n')   # the app's API token, made as dash makes it (req 193: on the stick, always)
FAKE_TSKEY="tskey-auth"-"kTEST0only-NotARealKey0madeUpForTheTest0"   # --creds: made up (in halves: the push scan stays quiet)
FAKE_DDKEY="0000aaaa-0000-4000-8000-$(od -An -tx1 -N6 /dev/urandom | tr -d ' \n')"   # --creds: a made-up DuckDNS token
FAKE_B2KEY="K000NotARealKeyMadeUpForTheTest0000"; FAKE_ENC="made-up-encryption-key-for-the-test-$(od -An -tx1 -N16 /dev/urandom | tr -d ' \n')"
export SP_NEIGH_CMD="ip neigh | grep ' dev $NET '" SP_SWEEP_NETS="$PREFIX"   # the chain looks on the host-only network only
bad=0; ok(){ echo "ok   $1"; }; fail(){ echo "FAIL $1"; bad=$((bad+1)); }
vb(){ VBoxManage "$@"; }
vm_state(){ vb showvminfo "$VM" --machinereadable 2>/dev/null | sed -n 's/^VMState="\(.*\)"/\1/p'; }
vm_off(){ vb controlvm "$VM" acpipowerbutton >/dev/null 2>&1 || true
  for _ in $(seq 1 20); do [ "$(vm_state)" = poweroff ] && return 0; sleep 2; done
  vb controlvm "$VM" poweroff >/dev/null 2>&1 || true; sleep 3; }
vm_gone(){ if vb showvminfo "$VM" >/dev/null 2>&1; then vb controlvm "$VM" poweroff >/dev/null 2>&1 || true; sleep 2; vb unregistervm "$VM" --delete >/dev/null 2>&1 || true; fi
  local m; for m in "$WORK/stick.vdi" "$WORK/target.vdi" "$WORK/target2.vdi" "$WORK/blank.vdi"; do vb closemedium disk "$m" --delete >/dev/null 2>&1 || true; rm -f "$m"; done; }
pull_stick(){ vb storageattach "$VM" --storagectl SATA --port 0 --device 0 --medium none; }
vb_serial(){   # <vdi>: the serial number VirtualBox gives that disk in the VM — "VB", the first 8 hex digits of its UUID, "-", its last 4 bytes backwards
  local u l; u=$(vb showmediuminfo disk "$1" | awk '$1 == "UUID:" { print $2 }'); l=${u: -8}
  printf 'VB%s-%s%s%s%s\n' "${u%%-*}" "${l:6:2}" "${l:4:2}" "${l:2:2}" "${l:0:2}"
}

if [ "${MODE:-}" = boot ]; then   # (called by the chain once the stick's image is written: the VM starts from it)
  vb convertfromraw "$STICK" "$WORK/stick.vdi" --format VDI >/dev/null || exit 1
  vb createvm --name "$VM" --ostype Linux_64 --register --basefolder "$WORK/vm" >/dev/null || exit 1
  vb modifyvm "$VM" --memory 4096 --cpus 4 --firmware "$FW" --nic1 nat --nic2 hostonly --hostonlyadapter2 "$NET" \
    --boot1 disk --boot2 none --boot3 none --boot4 none --audio-driver none --graphicscontroller vmsvga --vram 16 --rtc-use-utc on || exit 1
  vb storagectl "$VM" --name SATA --add sata --controller IntelAhci --portcount 4 || exit 1
  vb storageattach "$VM" --storagectl SATA --port 0 --device 0 --type hdd --medium "$WORK/stick.vdi" --hotpluggable on || exit 1   # the "stick": first, and it can be pulled
  if [ -n "$NVME" ]; then
    vb storagectl "$VM" --name NVMe --add pcie --controller NVMe --portcount 1 || exit 1
    vb storageattach "$VM" --storagectl NVMe --port 0 --device 0 --type hdd --medium "$WORK/target.vdi" || exit 1
  else vb storageattach "$VM" --storagectl SATA --port 1 --device 0 --type hdd --medium "$WORK/target.vdi" || exit 1; fi
  [ -z "$TWO" ] || vb storageattach "$VM" --storagectl SATA --port 2 --device 0 --type hdd --medium "$WORK/target2.vdi" || exit 1
  vb startvm "$VM" --type headless >/dev/null || exit 1
  echo "   (test: the VM $VM starts from the stick's image — $FW, 4096 MiB, a $( [ -n "$USED" ] && echo "40 GB disk with an earlier install on it" || echo "blank 40 GB disk")$( [ -z "$NVME" ] || echo " (NVMe)")$( [ -z "$TWO" ] || echo " and a blank 20 GB disk"))"
  exit 0
fi

echo "== the USB-stick install against a VirtualBox VM as the server: $FW$( [ -z "$TOKEN" ] || echo ", with a (fake) tunnel token")$( [ -z "$CREDS" ] || echo ", with (made-up) Tailscale, Backblaze and DuckDNS keys")$( [ -z "$TWO" ] || echo ", two internal disks")$( [ -z "$NVME" ] || echo ", an NVMe disk")$( [ -z "$USED" ] || echo ", an earlier install on the disk")$( [ -z "$NOTOR" ] || echo ", without Tor (--no-tor)") =="
vb list dhcpservers | grep -q "HostInterfaceNetworking-$NET" || { echo "no DHCP server on $NET (VBoxManage dhcpserver add --interface=$NET …)"; exit 2; }
vm_gone; rm -rf "$WORK"; mkdir -p "$WORK"
# the run's files at their largest: the server's disk (about 11 GB) and the stick four times — its image, the VM's copy, the image
# with the key, and the stick read back after the install (about 1.6 GB each). 2026-12-17 a full disk ended the read-back.
free=$(df -B1G --output=avail "$WORK" | tail -1 | tr -d ' ')
[ "$free" -ge 18 ] || { echo "this computer's disk has $free GB free under $WORK — the test needs about 18 GB (the server's disk about 11 GB, the stick about 1.6 GB four times): make room first"; exit 2; }
ssh-keygen -q -t ed25519 -N "" -C "sp-usb-test $FW" -f "$WORK/key"
ssh-keygen -q -t ed25519 -N "" -C "another key" -f "$WORK/other"
# the server's disks exist before the stick is written: the first one's serial number is what a stick can be written for
if [ -n "$USED" ]; then   # what an earlier install left: GPT, a 512 MiB EFI partition (vfat "SPBOOT"), the rest ext4 "selfprivacy"
  raw="$WORK/target.raw"; truncate -s 40000M "$raw"
  printf 'label: gpt\nstart=2048, size=1048576, type=U, name=ESP\nstart=1050624, type=L, name=selfprivacy\n' | /usr/sbin/sfdisk -q "$raw" >/dev/null || { echo "could not partition $raw (sfdisk)"; exit 2; }
  /usr/sbin/mkfs.vfat -F 32 -n SPBOOT --offset 2048 "$raw" $((512 * 1024)) >/dev/null 2>&1 || { echo "could not make the earlier install's EFI file system (mkfs.vfat --offset)"; exit 2; }
  /usr/sbin/mkfs.ext4 -q -F -L selfprivacy -E offset=$((1050624 * 512)) "$raw" $((40000 - 513 - 1))M || { echo "could not make the earlier install's ext4 file system"; exit 2; }
  vb convertfromraw "$raw" "$WORK/target.vdi" --format VDI >/dev/null || exit 1; rm -f "$raw"
else vb createmedium disk --filename "$WORK/target.vdi" --size 40000 --format VDI >/dev/null || exit 1; fi
[ -z "$TWO" ] || vb createmedium disk --filename "$WORK/target2.vdi" --size 20000 --format VDI >/dev/null || exit 1
SER1=$(vb_serial "$WORK/target.vdi"); [[ "$SER1" =~ ^VB[0-9a-f]{8}-[0-9a-f]{8}$ ]] || { echo "could not work out the first disk's serial number ('$SER1')"; exit 2; }
SER2=""; [ -z "$TWO" ] || SER2=$(vb_serial "$WORK/target2.vdi")
READY="$WORK/stick-ready.sh"
printf '#!/usr/bin/env bash\nexec bash %q --firmware %q --iso %q --hostonly %q --flake %q --tag %q %s __boot "$1"\n' "$HERE/test_usb_vm.sh" "$FW" "$ISO" "$NET" "$FLAKE" "$TAG" "$( [ -z "$TWO" ] || echo --two-disks)$( [ -z "$NVME" ] || echo " --nvme")$( [ -z "$USED" ] || echo " --used-disk")" > "$READY"; chmod +x "$READY"
t0=$(date +%s)
( export DOMAIN=example.org TRANSPORT=https KEY="$WORK/key" ISO="$ISO" FLAKE="$FLAKE" SP_STICK_FILE="$WORK/stick.img" SP_STICK_READY="$READY" SP_CACHE="$WORK/cache"
  [ -z "$TOKEN" ] || export CF_TUNNEL_TOKEN="$FAKE_TOKEN"
  export API_TOKEN="$APITOK"
  [ -z "$CREDS" ] || export TAILSCALE_AUTHKEY="$FAKE_TSKEY" SP_BACKUP_MODE=new B2_BUCKET_ID=0000test0only0bucket000 B2_BUCKET_NAME=sp-example-org-test \
    B2_SERVER_KEY_ID=000test0only0key0000000001 B2_SERVER_KEY="$FAKE_B2KEY" SP_BACKUP_SECRET="$FAKE_ENC" DUCKDNS_TOKEN="$FAKE_DDKEY"
  [ -z "$NOTOR" ] || export TOR=off                                   # (dash: --no-tor, req 214)
  [ -z "$TWO" ] || [ -n "$SCREEN" ] || export TARGET_DISK="$SER1"     # (given before the server ever started: its 40 GB disk, by serial number — its name differs from start to start)
  exec bash "$HERE/e2e_install_usb.sh" ) > "$WORK/chain.log" 2>&1 < /dev/null &
CH=$!
tail -n +1 -f "$WORK/chain.log" --pid=$CH 2>/dev/null | sed -u 's/\r/\n/g' | grep --line-buffered -v '^[0-9]* bytes .* copied\|^$' &
pulled=""; answered=""; looked=""; planted=""; taken=""
LEFT=0000-0BAD   # (sorts before any real ID: what a tool that takes "the first name that fits" takes)
plant_id(){   # --left-over-id: once the stick has chosen its disk (the countdown), a left-over name for that disk's first partition
  [ -n "$STALE" ] && [ -z "$planted" ] || return 0
  local lip d
  d=$(sed -n "s/.*ERASING \\($DN\\) (.*/\\1/p" "$WORK/chain.log" | head -1); [ -n "$d" ] || return 0
  planted=1; case "$d" in nvme*) d="${d}p1" ;; *) d="${d}1" ;; esac
  lip=$(sed -n 's/.*found: the installer runs on the server at root@\([0-9.]*\).*/\1/p' "$WORK/chain.log" | tail -1)
  timeout 30 ssh -n -i "$WORK/key" $SSHO "root@$lip" "mkdir -p /dev/disk/by-uuid && ln -sfn ../../$d /dev/disk/by-uuid/$LEFT && ls -l /dev/disk/by-uuid/$LEFT" > "$WORK/left-over.txt" 2>&1 \
    && echo "   (test: a left-over name is in the live installer's list of IDs now: /dev/disk/by-uuid/$LEFT → $d)" || echo "   (test: could not put the left-over name there: $(cat "$WORK/left-over.txt"))"
}
look_parts(){   # once the new disk is opened (step 3): the disk as the live installer made it — which partition got which device number, and where the system goes
  [ -z "$looked" ] && grep -q -- "-- 3/6  the configuration from the stick" "$WORK/chain.log" || return 0
  looked=1; local lip
  lip=$(sed -n 's/.*found: the installer runs on the server at root@\([0-9.]*\).*/\1/p' "$WORK/chain.log" | tail -1)
  timeout 30 ssh -n -i "$WORK/key" $SSHO "root@$lip" 'd=$(lsblk -no PKNAME "$(findmnt -n -o SOURCE /mnt)" | head -1); lsblk -ln -b -o NAME,MAJ:MIN,SIZE,FSTYPE,MOUNTPOINT "/dev/$d"' > "$WORK/parts-at-install.txt" 2>/dev/null || true
  # the IDs, three ways: on the partitions themselves, the names the live system lists for the EFI partition, what the hardware file says
  timeout 30 ssh -n -i "$WORK/key" $SSHO "root@$lip" 'e=$(findmnt -n -o SOURCE /mnt/boot); echo "on-esp $(blkid -p -s UUID -o value "$e")"; echo "on-root $(blkid -p -s UUID -o value "$(findmnt -n -o SOURCE /mnt)")"
    for l in /dev/disk/by-uuid/*; do [ "$(readlink -f "$l")" = "$e" ] && echo "listed-for-esp ${l##*/}"; done
    sed -n "s/.*device = \"\\(.*\\)\";.*/in-file \\1/p" /mnt/etc/nixos/hardware-configuration.nix' > "$WORK/ids-at-install.txt" 2>/dev/null || true
}
while kill -0 "$CH" 2>/dev/null; do
  plant_id
  look_parts
  # req 216: the installer asks for the stick at its end, and restarts once it is out; PULL THE STICK OUT = it started from the stick again
  if [ -z "$taken$pulled" ] && grep -q "TAKE THE STICK OUT NOW" "$WORK/chain.log"; then taken=1; sleep 5; pull_stick && echo "   (test: the stick is taken out of the running VM, as asked)"; fi
  if [ -z "$pulled$taken" ] && grep -q "PULL THE STICK OUT" "$WORK/chain.log"; then pulled=1; sleep 5; pull_stick && echo "   (test: the stick is pulled out of the running VM)"; fi
  if [ -n "$SCREEN" ] && [ -z "$answered" ] && grep -q "of the disk to ERASE and put SelfPrivacy on" "$WORK/chain.log"; then answered=1; sleep 12   # (the chain has waited a while)
    lip=$(sed -n 's/.*found: the installer runs on the server at root@\([0-9.]*\).*/\1/p' "$WORK/chain.log" | tail -1)
    rows=$(timeout 30 ssh -n -i "$WORK/key" $SSHO "root@$lip" 'sp-install disks' 2>/dev/null)
    stick=$(printf '%s\n' "$rows" | awk '/the stick this installer started from/ { print $2; exit }')
    good=$(printf '%s\n' "$rows" | awk -v s="serial number $SER1 " '$1 == ">" && index($0, s) { print $2; exit }')   # the 40 GB disk's name THIS start (VirtualBox's BIOS starts from that disk only)
    out=$(timeout 60 ssh -n -i "$WORK/key" $SSHO "root@$lip" "sp-install answer sdz; sp-install answer $stick; sp-install answer $good" 2>&1 | tr '\n' '|')
    echo "   (test: answered as from the server's screen — a disk that is not there, the stick ($stick), then $good: $out)"; printf '%s\n%s\n%s\n' "$out" "$stick" "$good" > "$WORK/screen-answer.txt"
  fi
  sleep 3
done
look_parts   # (an install that stopped right there: the live installer is still up, the disk as it left it)
wait "$CH"; rc=$?; sleep 1
echo; echo "== the chain ended with exit $rc after $(( ($(date +%s) - t0) / 60 )) min; now what the chain cannot see =="
log="$WORK/chain.log"
IP=$(sed -n 's/^\[dash-found\] IP=\([0-9.]*\).*/\1/p' "$log" | tail -1)
box(){ timeout 60 ssh -n -i "$WORK/key" $SSHO "root@$IP" "$@" 2>/dev/null; }

if [ -n "$TOKEN" ]; then
  if [ "$rc" = 1 ] && grep -q "the tunnel did not connect to Cloudflare" "$log" && grep -q "== 9. the Cloudflare tunnel" "$log"; then ok "chain: everything passed up to the tunnel, and the fake token is reported as not connecting (exit 1)"
  else fail "chain with a fake token: exit $rc (expected 1, at the tunnel step)"; fi
else
  [ "$rc" = 0 ] && ok "chain: exit 0" || fail "chain: exit $rc"
fi
grep -q "verified: .* holds the image byte for byte\|✓ .* holds the image byte for byte" "$log" && ok "chain: the stick's image read back" || fail "chain: no read-back verify"
grep -q "found: the installer runs on the server at root@$PREFIX\." "$log" && ok "chain: the live installer found by the key" || fail "chain: live installer not found"
if [ -n "$SCREEN" ]; then
  grep -q "the server has more than one internal disk: the stick cannot choose by itself" "$log" && grep -q "(answered on the server's screen)" "$log" && ok "chain: told 'only', the stick found two internal disks and asked; the answer came from elsewhere and the chain went on" || fail "chain: the 'only' rule with two disks"
  { read -r out; read -r stick; read -r good; } < "$WORK/screen-answer.txt" 2>/dev/null || out=""
  case "$out" in *"'sdz' is not a disk of this computer"*"$stick is the stick this installer started from"*"chosen: $good"*) ok "stick: asked for a disk, it refuses one that is not there and the stick itself, and takes an offered one" ;; *) fail "stick: answers → $out" ;; esac
elif [ -n "$TWO" ]; then grep -q "ERASING $DN (.*) — the disk this stick was written for, serial number $SER1 — in 30 seconds" "$log" && ! grep -q "of the disk to ERASE and put SelfPrivacy on" "$log" && ok "chain: two internal disks — the stick took the one whose serial number it was written for, by itself (shown for 30 seconds, no question)" || fail "chain: the stick did not take the disk by its serial number"
else grep -q "ERASING $DN (.*) — this computer's only internal disk — in 30 seconds" "$log" && ok "chain: one internal disk — shown for 30 seconds, then used without a question" || fail "chain: no countdown for the one disk"; fi
[ -z "$USED" ] || { grep -q 'holds now: vfat "SPBOOT", ext4 "selfprivacy"' "$WORK"/cache/install-logs/*.log 2>/dev/null && ok "stick: it found the earlier install on the disk (and erased it after the countdown)" || fail "stick: the earlier install on the disk was not shown"; }
if [ "$FW" = efi ] && [ -s "$WORK/ids-at-install.txt" ]; then   # (looked at while nixos-install ran)
  one=$(awk '$1 == "on-esp" { print $2 }' "$WORK/ids-at-install.txt"); two=$(awk '$1 == "on-root" { print $2 }' "$WORK/ids-at-install.txt")
  [ -n "$one" ] && [ -n "$two" ] && grep -qx "in-file /dev/disk/by-uuid/$one" "$WORK/ids-at-install.txt" && grep -qx "in-file /dev/disk/by-uuid/$two" "$WORK/ids-at-install.txt" && [ "$(grep -c '^in-file ' "$WORK/ids-at-install.txt")" = 2 ] \
    && ok "install: the hardware file names / and /boot by the IDs that are on the two partitions ($two, $one)" || fail "install: the hardware file names other IDs than the partitions hold — $(tr '\n' ';' < "$WORK/ids-at-install.txt")"
  if [ -n "$STALE" ]; then
    grep -qx "listed-for-esp $LEFT" "$WORK/ids-at-install.txt" && ok "install: (the left-over name $LEFT was in the live system's list for the EFI partition when the hardware file was written)" \
      || fail "install: the left-over name was not in the list any more when the hardware file was written — this run did not try what it should ($(tr '\n' ';' < "$WORK/ids-at-install.txt"))"
  fi
elif [ "$FW" = efi ]; then fail "install: the IDs were not looked at while it installed (no $WORK/ids-at-install.txt)"; fi
grep -q "checked: what the server waits for at its start" "$log" && ok "install: before the restart, what the installed system waits for at its start was checked against the disk" \
  || fail "install: the installed system's own list of file systems was not checked before the restart"
if [ -s "$WORK/parts-at-install.txt" ]; then   # (name, device number, bytes, file system, where it is opened — while nixos-install ran)
  first=$(awk '$1 ~ /[0-9]$/ && NF >= 4 { print $1; exit }' "$WORK/parts-at-install.txt" | sed 's/.*[^0-9]\([0-9]*\)$/\1/')
  nums=$(awk 'NR > 1 { printf "%s%s is %s", (n++ ? ", " : ""), $1, $2 }' "$WORK/parts-at-install.txt")
  sysp=$(awk '$NF == "/mnt" { print $3 }' "$WORK/parts-at-install.txt")
  [ "${sysp:-0}" -ge 30000000000 ] && ok "install: the system went onto the big partition ($(( sysp / 1000000000 )) GB) — device numbers this time: $nums$( [ "$first" = 1 ] || echo " (partition $first first in lsblk's list: the order that broke the install of 2026-12-08)")" \
    || fail "install: the system went onto a partition of ${sysp:-?} bytes — $(tr '\n' ';' < "$WORK/parts-at-install.txt")"
else fail "install: could not look at the partitions while it installed"; fi
grep -q "the stick can come out of the server: it holds no credential any more and never installs again" "$log" && ok "chain: told by the stick that it wiped itself" || fail "chain: no word that the stick was wiped"
grep -q -- "-- 4/6  nixos-install" "$log" && grep -q "installed; the server restarts from its own disk\|== installed:\|>>> Great — the stick is out\|>>> Great — the server restarts now" "$log" && ok "chain: the install's own output was followed to its end" || fail "chain: the install was not followed to the end"
[ -n "$IP" ] && ok "chain: the installed server found by the key at $IP" || fail "chain: no [dash-found] IP"
grep -q "== 8. VERIFY https works for: " "$log" && ok "chain: stamped, and verified on the home network (the certificate is for example.org, the token is accepted)" || fail "chain: verify not reached"
# req 209: the second way in — the VM's Tor is on the real Tor network (its first card is NAT), and so is this computer's
if [ -n "$NOTOR" ]; then   # req 214: --no-tor — the stick said Tor off, and the chain's last step looked that none runs
  grep -q "Tor: off (--no-tor)" "$log" && grep -q "== 10. Verify second way in: Tor — off (--no-tor)" "$log" && grep -q "no Tor on this server, as asked" "$log" \
    && ok "chain: --no-tor — the stick said Tor off, and the last step found no Tor on the server" \
    || fail "chain: --no-tor: $(sed -n '/== 10. Verify second way in/,$p' "$log" | head -3 | tr '\n' ' ')"
else
grep -q "== 10. Verify second way in: Tor" "$log" && grep -q "✓ Pass: .* reachable over Tor from this computer" "$log" \
  && ok "chain: the second way in — the server's onion address answers through Tor from this computer, its token taken and a request without it refused" \
  || fail "chain: the second way in (Tor): $(sed -n '/== 10. Verify second way in/,$p' "$log" | grep -E 'NOT checked|did not|FAIL|no second way|does not run|made no' | head -2 | tr '\n' ' ')"
fi
# req 216: the installer asks for the stick before it restarts — so the firmware cannot start the stick again (before: BIOS did, PULL THE STICK OUT)
[ -n "$taken" ] && [ -z "$pulled" ] && grep -q "Great — the stick is out\|Great — the server restarts now" "$log" \
  && ok "the end: TAKE THE STICK OUT NOW, the stick taken out, 'Great', and the server restarted from its disk (the stick never started again)" \
  || fail "the end: asked for the stick: ${taken:-no}; started from it again (PULL THE STICK OUT): ${pulled:-no}"

if [ -n "$IP" ]; then
  [ "$(box 'cat /etc/nixos/domain')" = example.org ] && box 'grep -q "^domain=example.org$" /etc/sp-installed' && ok "server: installed for example.org" || fail "server: domain"
  want=$( [ "$FW" = efi ] && echo uefi || echo bios )
  box "grep -q '^firmware=$want\$' /etc/sp-installed" && ok "server: installed as $want" || fail "server: firmware $(box 'cat /etc/sp-installed' | tr '\n' ' ')"
  [ "$(box 'findmnt -n -o LABEL /')" = selfprivacy ] && [ "$(box 'findmnt -n -o SOURCE /' | sed 's/[0-9]*$//')" != "" ] && ok "server: runs from its own disk ($(box 'findmnt -n -o SOURCE /'))" || fail "server: root is $(box 'findmnt -n -o SOURCE,LABEL /')"
  if [ -n "$TWO" ]; then
    on=$(box 'lsblk -dno SERIAL "/dev/$(lsblk -no PKNAME "$(findmnt -n -o SOURCE /)" | head -1)"' | tr -d ' ')
    [ "$on" = "$SER1" ] && ok "server: it is on the disk that was meant (serial number $SER1, the 40 GB one)" || fail "server: it is on the disk with serial number '$on', not $SER1"
    # (the other disk by ITS serial number: on a UEFI server the stick is still in, with partitions of its own)
    other=$(box "d=\$(lsblk -dn -o NAME,SERIAL | awk -v s=$SER2 '\$2 == s { print \$1 }'); [ -n \"\$d\" ] && lsblk -ln -o TYPE /dev/\$d | grep -c part")
    [ "$other" = 0 ] && ok "server: its other disk (serial number $SER2, the 20 GB one) is untouched: no partition on it" || fail "server: the other disk ($SER2) has '$other' partition(s)"
  fi
  pn(){ box 'cat "/sys/class/block/$(basename "$(readlink -f "$(findmnt -n -o SOURCE '"$1"')")")/partition"'; }   # the partition NUMBER behind a folder
  if [ "$FW" = efi ]; then [ "$(pn /)|$(pn /boot)" = "2|1" ] && [ "$(box 'df -B1 --output=size / | tail -1' | tr -d ' ')" -ge 30000000000 ] && [ "$(box 'df -B1 --output=size /boot | tail -1' | tr -d ' ')" -le 1073741824 ] && ok "server: the system is on partition 2 (the big one), /boot on partition 1 (the 512 MiB EFI partition)" || fail "server: / is partition $(pn /), /boot is partition $(pn /boot) — $(box 'df -h / /boot' | tr '\n' ';')"
  else [ "$(pn /)" = 1 ] && [ "$(box 'df -B1 --output=size / | tail -1' | tr -d ' ')" -ge 30000000000 ] && ok "server: the system is on partition 1, the whole disk" || fail "server: / is partition $(pn /) — $(box 'df -h /' | tr '\n' ';')"; fi
  if [ "$FW" = efi ]; then [ "$(box 'findmnt -n -o FSTYPE /boot')" = vfat ] && box 'test -d /sys/firmware/efi && bootctl is-installed >/dev/null 2>&1' && ok "server: UEFI — systemd-boot on its EFI partition" || fail "server: /boot is $(box 'findmnt -n -o FSTYPE,SOURCE /boot')"
  else box 'test ! -d /sys/firmware/efi && test -d /boot/grub' && ok "server: BIOS — GRUB on the disk" || fail "server: no /boot/grub"; fi
  box 'systemctl is-active --quiet selfprivacy-api nginx sshd' && ok "server: the API, the web server and SSH run" || fail "server: $(box 'systemctl is-active selfprivacy-api nginx sshd' | tr '\n' ' ')"
  if [ -n "$NOTOR" ]; then   # req 214: no Tor at all — what the stick said is what the server has
    box 'jq -e ".tor.enable == false and .modules.nextcloud.onion == false" /etc/nixos/userdata.json >/dev/null' \
      && ok "server: its userdata.json says Tor off (and no onion for Nextcloud), as the stick said" || fail "server: userdata.json → $(box 'jq -c "{tor, nc: .modules.nextcloud.onion}" /etc/nixos/userdata.json')"
    box '! systemctl cat tor.service >/dev/null 2>&1 && ! test -e /var/lib/tor/onion' && [ -z "$(box "ss -Hltn | awk '{ print \$4 }' | grep -E ':(9050|744[0-9])\$'")" ] \
      && ok "server: no Tor service, no onion key, nothing on 7443 or 9050" || fail "server: Tor is there all the same ($(box 'systemctl is-active tor; ls /var/lib/tor 2>&1' | tr '\n' ' '))"
  else
  ONION=$(box 'cat /var/lib/tor/onion/selfprivacy-api/hostname' | tr -d '[:space:]')
  [[ "$ONION" =~ ^[a-z2-7]{56}\.onion$ ]] && box 'systemctl is-active --quiet tor && test "$(stat -c %a:%U /var/lib/tor/onion/selfprivacy-api)" = 700:tor' \
    && ok "server: Tor runs as an onion service, its address made on it ($(sp_onion_short "$ONION")), its key for Tor only" || fail "server: no onion service ($(box 'systemctl is-active tor'))"
  NC_ONION=$(box 'cat /var/lib/tor/onion/nextcloud/hostname' | tr -d '[:space:]')   # req 214: Nextcloud's own onion (its `onion` item, on with Tor)
  [[ "$NC_ONION" =~ ^[a-z2-7]{56}\.onion$ ]] && [ "$NC_ONION" != "$ONION" ] && box 'jq -e ".tor.enable == true and .modules.nextcloud.onion == true" /etc/nixos/userdata.json >/dev/null' \
    && ok "server: Nextcloud has an onion address of its own ($(sp_onion_short "$NC_ONION")), userdata.json says Tor on" || fail "server: no onion of Nextcloud's own ('$NC_ONION')"
  [ -z "$(box "ss -Hltn | awk '{ print \$4 }' | grep -E ':(9050|744[0-9])\$' | grep -vE '^127\.0\.0\.1:744[34]\$'")" ] \
    && ok "server: no Tor SOCKS port, and the onions' web servers on 127.0.0.1:7443 (the API) and :7444 (Nextcloud) only" || fail "server: ports $(box "ss -Hltn | awk '{ print \$4 }'" | tr '\n' ' ')"
  fi
  [ "$(box 'stat -c %a:%U /etc/selfprivacy/secrets.json')" = 600:root ] && [ "$(box 'jq -r .api.token /etc/selfprivacy/secrets.json')" = "$APITOK" ] && ok "server: the app's API token is the one from the stick (made on this computer), root only (req 193)" || fail "server: secrets.json (not the stick's token, or not root-only)"
  grep -q "the server holds the app.s API token the stick carried" "$log" && ok "chain: it checked the server holds the stick's API token" || fail "chain: no word on the stick's API token"
  if [ -n "$CREDS" ]; then   # req 193: the server does each by itself at its first start, from root-only files it deletes once used
    j=""; for _ in $(seq 1 60); do j=$(box 'cat /var/lib/selfprivacy/tailscale-join 2>/dev/null'); case "$j" in *state=rejected*|*state=joined*|*state=needs-approval*|*state=failed*) break ;; esac; sleep 5; done
    case "$j" in *state=rejected*) ok "server: at its first start it tried to join the tailnet BY ITSELF with the stick's auth key — Tailscale refused the made-up key: state=rejected" ;;
      *) fail "server: the Tailscale join → $(echo "${j:-nothing}" | tr '\n' ' ') ($(box 'systemctl is-active selfprivacy-tailscale-join'))" ;; esac
    box 'test ! -e /etc/selfprivacy/tailscale-authkey && test -e /etc/selfprivacy/tailscale' && ok "server: the auth key's file is gone (the marker that Tailscale is this server's way in stays)" || fail "server: the auth key is still on its disk (or no marker)"
    b=""; for _ in $(seq 1 60); do b=$(box 'cat /var/lib/selfprivacy/backup-setup 2>/dev/null'); case "$b" in *state=ok*|*state=failed*) break ;; esac; sleep 5; done
    case "$b" in *state=failed*"refuses the server's key"*) ok "server: at its first start it tried to switch its backups on BY ITSELF with the stick's keys — Backblaze refused the made-up key, said at once (not tried for 30 minutes)" ;;
      *) fail "server: the backups' switch-on → $(echo "${b:-nothing}" | tr '\n' ' ') ($(box 'systemctl is-active selfprivacy-backup-setup'))" ;; esac
    box 'test ! -e /etc/selfprivacy/backup-setup.env' && ok "server: the stick's file with the backups' keys is gone" || fail "server: backup-setup.env is still on its disk"
    [ "$(box 'stat -c %a:%U /etc/selfprivacy/duckdns.env')" = 600:root ] && [ "$(box 'cat /etc/selfprivacy/duckdns.env')" = "DUCKDNS_TOKEN=$FAKE_DDKEY" ] \
      && ok "server: the DuckDNS token from the stick is on its disk, root only (its updater keeps using it)" || fail "server: duckdns.env"
    d=$(box 'cat /var/lib/selfprivacy/duckdns 2>/dev/null')
    case "$d" in *state=failed*"not a DuckDNS name"*) ok "server: its DuckDNS updater ran at the first start — the name is example.org, so it sent nothing (state=failed)" ;;
      *) fail "server: the DuckDNS updater → $(echo "${d:-nothing}" | tr '\n' ' ') ($(box 'systemctl is-active selfprivacy-duckdns'))" ;; esac
    n=$(box "{ journalctl -o cat --no-pager; ps -eo args | grep -v 'grep -cF'; } | grep -cF -e $FAKE_TSKEY -e $FAKE_B2KEY -e $FAKE_ENC -e $FAKE_DDKEY")   # (not this look's own command line)
    [ "$n" = 0 ] && ok "server: none of the stick's keys is in its journal or on a command line" || fail "server: a key from the stick is in its journal or on a command line ($n lines)"
  fi
  n=$(grep -cF -e "$APITOK" $( [ -z "$CREDS" ] || printf -- '-e %s ' "$FAKE_TSKEY" "$FAKE_B2KEY" "$FAKE_ENC" "$FAKE_DDKEY") "$log")
  [ "$n" = 0 ] && ok "chain: no credential in its output" || fail "chain: $n line(s) of its output hold a credential"
  box 'test -s /etc/dev-test-build.json && jq -e .system /etc/dev-test-build.json >/dev/null' && ok "server: stamped with its build identity" || fail "server: no stamp"
  ssh -n -i "$WORK/other" $SSHO "root@$IP" true 2>/dev/null && fail "server: another key gets in" || ok "server: another key is refused"
  out=$(ssh -n -o PreferredAuthentications=password,keyboard-interactive -o PubkeyAuthentication=no -o NumberOfPasswordPrompts=0 $SSHO "root@$IP" true 2>&1)
  echo "$out" | grep -q "Permission denied (publickey)" && ok "server: SSH offers the key only — no password login" || fail "server: password auth → $out"
  case "$(box 'getent shadow root | cut -d: -f2')" in *'$'*) fail "server: root has a password hash" ;; *) ok "server: root has no password (none works on its screen either)" ;; esac
  if [ -n "$TOKEN" ]; then
    [ "$(box 'cat /etc/selfprivacy/cloudflared.env')" = "TUNNEL_TOKEN=$FAKE_TOKEN" ] && [ "$(box 'stat -c %a:%U /etc/selfprivacy/cloudflared.env')" = 600:root ] && ok "server: the tunnel token from the stick is on its disk, root only" || fail "server: cloudflared.env"
    box 'systemctl cat selfprivacy-cloudflared >/dev/null 2>&1 && journalctl -u selfprivacy-cloudflared --no-pager -n 50 | grep -qi "cloudflared\|tunnel"' && ok "server: the tunnel service started with it (and Cloudflare refuses the fake token)" || fail "server: the tunnel service never ran"
    box 'ps -eo args | grep -v grep | grep -q "eyJ"' && fail "server: the token is on a command line" || ok "server: the token is on no command line"
  else
    box 'test ! -e /etc/selfprivacy/cloudflared.env && ! systemctl is-active --quiet selfprivacy-cloudflared' && ok "server: no token given — no tunnel service runs" || fail "server: a tunnel without a token"
  fi
fi

echo "== the used stick =="
vm_off
vb storageattach "$VM" --storagectl SATA --port 0 --device 0 --medium none >/dev/null 2>&1 || true
rm -f "$WORK/stick-after.raw"; out=$(vb clonemedium disk "$WORK/stick.vdi" "$WORK/stick-after.raw" --format RAW 2>&1) \
  || fail "could not read the stick back: $(echo "$out" | grep -oE 'VERR_[A-Z_]+' | head -1)$(echo "$out" | grep -q VERR_DISK_FULL && echo " — this computer's disk is full ($(df -h --output=avail "$WORK" | tail -1 | tr -d ' ') free)")"
if [ -f "$WORK/stick-after.raw" ]; then
  n=$(stat -c %s "$WORK/cache/installer-with-key.iso"); off=$(( (n + 1048575) / 1048576 ))
  cmp -s -n "$n" "$WORK/cache/installer-with-key.iso" "$WORK/stick-after.raw" && ok "stick: its image is intact after the install" || fail "stick: the image changed"
  [ "$(dd if="$WORK/stick-after.raw" bs=1M skip="$off" count=1 status=none | head -c 10)" = "SP-DONE-V1" ] && ok "stick: marked as used" || fail "stick: not marked as used ($(dd if="$WORK/stick-after.raw" bs=1M skip="$off" count=1 status=none | head -c 13 | tr -d '\000'))"
  if [ -n "$TOKEN" ]; then grep -qaF "$FAKE_TOKEN" "$WORK/stick-after.raw" && fail "stick: the token is still on it" || ok "stick: the token is no longer on it"
    grep -qaF "$FAKE_TOKEN" "$WORK/stick.img" && ok "stick: (and it was on it before the install)" || fail "stick: the token was never on the stick"; fi
  for c in "API_TOKEN=$APITOK" $( [ -z "$CREDS" ] || printf '%s ' "TAILSCALE_AUTHKEY=$FAKE_TSKEY" "B2_SERVER_KEY=$FAKE_B2KEY" "SP_BACKUP_SECRET=$FAKE_ENC" "DUCKDNS_TOKEN=$FAKE_DDKEY"); do
    grep -qaF "$c" "$WORK/stick.img" && ! grep -qaF "$c" "$WORK/stick-after.raw" && ok "stick: ${c%%=*} was on it before the install, and is no longer" || fail "stick: ${c%%=*} — on it before: $(grep -qaF "$c" "$WORK/stick.img" && echo yes || echo no), after: $(grep -qaF "$c" "$WORK/stick-after.raw" && echo yes || echo no)"
  done
  vb closemedium disk "$WORK/stick-after.raw" --delete >/dev/null 2>&1 || true; rm -f "$WORK/stick-after.raw"
fi

echo "== the server without the stick, after a power cycle =="
vb startvm "$VM" --type headless >/dev/null
if hit=$(sp_discover_by_key "$WORK/key" 300 installed "$IP"); then IP=${hit%% *}
  for _ in $(seq 1 40); do box 'systemctl is-active --quiet selfprivacy-api nginx' && break; sleep 3; done
  box 'systemctl is-active --quiet selfprivacy-api nginx' && ok "server: starts from its own disk without the stick; the API and the web server run ($IP)" || fail "server: up without the stick, but the API does not run"
  code=""; for _ in $(seq 1 40); do code=$(curl -sk -o /dev/null -w '%{http_code}' --max-time 10 --resolve "api.example.org:443:$IP" https://api.example.org/api/version || true); [ "$code" = 200 ] && break; sleep 3; done   # (the API answers a little after its service says it runs)
  [ "$code" = 200 ] && ok "server: https://api.example.org/api/version answers 200 at its address" || fail "server: api/version → $code"
  # req 207: the server is upstream SelfPrivacy's configuration, and Nextcloud runs on it from the start
  nc=""; for _ in $(seq 1 60); do nc=$(curl -sk --max-time 10 --resolve "cloud.example.org:443:$IP" https://cloud.example.org/status.php || true); case "$nc" in *'"installed":true'*) break ;; esac; sleep 5; done
  case "$nc" in *'"installed":true'*) ok "server: Nextcloud is installed and answers at https://cloud.example.org ($(echo "$nc" | grep -o '"versionstring":"[^"]*"'))" ;;
    *) fail "server: Nextcloud's status.php → ${nc:-no answer} ($(box 'systemctl is-active nextcloud-setup phpfpm-nextcloud kanidm' | tr '\n' ' '))" ;; esac
  if [ -n "${ONION:-}" ]; then   # req 209: the same address after the power cycle, answering through Tor (the chain left a Tor running here)
    [ "$(box 'cat /var/lib/tor/onion/selfprivacy-api/hostname' | tr -d '[:space:]')" = "$ONION" ] && ok "server: the same onion address after the power cycle" || fail "server: another onion address after the power cycle"
    code=""; for _ in $(seq 1 40); do code=$(curl -sk -o /dev/null -w '%{http_code}' --max-time 30 --socks5-hostname 127.0.0.1:9050 "https://$ONION/api/version" || true); [ "$code" = 200 ] && break; sleep 5; done
    [ "$code" = 200 ] && ok "server: after the power cycle it answers over Tor again ($(sp_onion_short "$ONION")/api/version, from this computer through Tor)" || fail "server: over Tor after the power cycle → '$code'"
  fi
  if [ -n "${NC_ONION:-}" ]; then   # req 214: Nextcloud at its own onion — on the server, then through the real Tor network from here
    nco=$(box "curl -sk --max-time 10 --connect-to ::127.0.0.1:7444 https://$NC_ONION/status.php")
    case "$nco" in *'"installed":true'*) ok "server: Nextcloud answers for its onion address on the server (127.0.0.1:7444, its own certificate)" ;; *) fail "server: Nextcloud's onion on the server → ${nco:-no answer}" ;; esac
    nco=""; for _ in $(seq 1 60); do nco=$(curl -sk --max-time 30 --socks5-hostname 127.0.0.1:9050 "https://$NC_ONION/status.php" || true); case "$nco" in *'"installed":true'*) break ;; esac; sleep 5; done
    case "$nco" in *'"installed":true'*) ok "server: Nextcloud answers at its own onion address through Tor, from this computer ($(sp_onion_short "$NC_ONION")/status.php)" ;;
      *) fail "server: Nextcloud's onion through Tor → ${nco:-no answer}" ;; esac
    code=$(curl -sk -o /dev/null -w '%{http_code}' --max-time 30 --socks5-hostname 127.0.0.1:9050 -H "Host: $ONION" "https://$NC_ONION/status.php" || true)
    [ "$code" = 421 ] && ok "server: Nextcloud's onion answers for its own address only (another name: 421)" || fail "server: Nextcloud's onion for another name → '$code'"
  fi
  if [ -n "$NOTOR" ]; then box '! systemctl is-active --quiet tor && ! test -e /var/lib/tor/onion' && ok "server: after the power cycle still no Tor" || fail "server: Tor after the power cycle"; fi
  [ -z "$TOKEN" ] || { [ "$(box 'cat /etc/selfprivacy/cloudflared.env')" = "TUNNEL_TOKEN=$FAKE_TOKEN" ] && ok "server: the token is still there after the restart" || fail "server: the token is gone after the restart"; }
else fail "server: did not come back without the stick"; fi

echo "== the used stick in another computer (a blank disk): it must erase nothing =="
vm_off
if [ -n "$NVME" ]; then vb storageattach "$VM" --storagectl NVMe --port 0 --device 0 --medium none >/dev/null
else vb storageattach "$VM" --storagectl SATA --port 1 --device 0 --medium none >/dev/null; fi
vb storageattach "$VM" --storagectl SATA --port 2 --device 0 --medium none >/dev/null 2>&1 || true   # (--two-disks: the other computer has neither of the first one's disks)
vb createmedium disk --filename "$WORK/blank.vdi" --size 40000 --format VDI >/dev/null
vb storageattach "$VM" --storagectl SATA --port 0 --device 0 --type hdd --medium "$WORK/stick.vdi" --hotpluggable on
vb storageattach "$VM" --storagectl SATA --port 1 --device 0 --type hdd --medium "$WORK/blank.vdi"
[ "$FW" != efi ] || vb modifynvram "$VM" inituefivarstore >/dev/null 2>&1 || true   # another computer: no boot entry of the old install
vb startvm "$VM" --type headless >/dev/null
if hit=$(sp_discover_by_key "$WORK/key" 420 live ""); then LIP=${hit%% *}; s=""
  for _ in $(seq 1 40); do s=$(timeout 30 ssh -n -i "$WORK/key" $SSHO "root@$LIP" 'sp-install status' 2>/dev/null | sed -n 's/^state=//p'); [ "$s" = starting ] || [ -z "$s" ] || break; sleep 3; done
  d=$(timeout 30 ssh -n -i "$WORK/key" $SSHO "root@$LIP" 'sp-install status' 2>/dev/null | sed -n 's/^detail=//p')
  [ "$s" = failed ] && case "$d" in *"has done its install"*"erases nothing any more"*) true ;; *) false ;; esac && ok "used stick: it starts, says it has done its install, and stops" || fail "used stick: state=$s detail=$d"
  sleep 45   # (longer than the countdown: had it gone on, the disk would be partitioned by now)
  # the stick = the disk /iso comes from. Its partition 1 starts at sector 0, so the whole stick and partition 1 carry the
  # same label and /iso is mounted from either one: from the whole stick PKNAME is empty, and the stick itself is meant
  # (the installer's boot_disk does the same). Without that fallback the stick's own 2 partitions were counted, now and then.
  parts=$(timeout 30 ssh -n -i "$WORK/key" $SSHO "root@$LIP" 'src=$(findmnt -n -o SOURCE /iso); s=$(lsblk -no PKNAME "$src" | head -1 | tr -d " "); s=${s:-$(basename "$src")}; lsblk -ln -o NAME,TYPE,PKNAME | awk -v s="$s" '"'"'$2 == "part" && $3 != s'"'"' | wc -l' 2>/dev/null)
  [ "$parts" = 0 ] && ok "used stick: the other computer's disk is untouched (no partition on it)" || fail "used stick: the blank disk has '$parts' partition(s)"
else fail "used stick: the installer did not come up on the blank computer"; fi

if [ -z "$KEEP" ]; then vm_gone; rm -f "$WORK/stick.img" "$WORK/cache/installer-with-key.iso"; echo "(the VM and its disks are removed; the logs stay in $WORK)"; else echo "(kept: VM $VM, $WORK)"; fi
echo; if [ "$bad" = 0 ]; then echo "all good ($FW)"; else echo "$bad problem(s) ($FW)"; fi; exit $(( bad > 0 ))
