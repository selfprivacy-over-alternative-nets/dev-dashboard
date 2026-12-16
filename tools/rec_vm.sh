#!/usr/bin/env bash
# The SERVER of a recording (req 219): a VirtualBox VM that starts from the stick's image an install line wrote, its screen
# filmed from the moment it is switched on — what a monitor on the server would show.
#
#   bash tools/rec_vm.sh new   --tag <name> --work <dir> --hostonly <vboxnetN> [--firmware efi|bios] [--memory 4096] [--screen 880x560]
#        makes the server's blank 40 GB disk and writes <dir>/stick-ready.sh — the program an install line is given as
#        SP_STICK_READY: the chain calls it with the stick's image once that is written, and the "server" is switched on
#   bash tools/rec_vm.sh boot  --tag <name> --work <dir> --hostonly <vboxnetN> --firmware <fw> --memory <MiB> <stick image>
#        (what stick-ready.sh runs) the VM, its first disk the stick (it can be pulled), and `film` started beside it
#   bash tools/rec_vm.sh film  --tag <name> --work <dir> --record <name>
#        a picture of the server's screen about twice a second (VBoxManage's screenshot), until the VM stops or `rec-stop`:
#        <dir>/<name>.frames.d/*.png (a picture that did not change is not kept twice) and <dir>/<name>.frames, one line
#        per look: "<seconds since 1970> <picture>". tools/rec_render.py `frames` makes the video from it.
#   bash tools/rec_vm.sh pull-stick --tag <name>        the stick taken out of the running server (what a hand does)
#   bash tools/rec_vm.sh shot  --tag <name> <file.png>  one picture of its screen, now
#   bash tools/rec_vm.sh rec-stop --tag <name> --work <dir> [--record <name>]   the filming ended (the server runs on)
#   bash tools/rec_vm.sh off   --tag <name> [--work <dir>]   the server switched off (its power button, then the plug)
#   bash tools/rec_vm.sh gone  --tag <name> --work <dir>   the VM and its disks removed (what was filmed stays)
#   bash tools/rec_vm.sh state --tag <name>             running | poweroff | … | none
#   bash tools/rec_vm.sh ip    --hostonly <vboxnetN>    the address the server gets on that network
# The VM is tools/test_usb_vm.sh's (4 processors, NAT for the internet, the host-only network for this computer to find
# it on). Its network card on the host-only network has one fixed MAC, and VirtualBox's DHCP server gives that MAC one
# fixed address (host part 150) for as long as the VM exists: every recording shows the same two made-up values.
# The screen's size (--screen, FR196): 880 × 560 = 110 × 35 characters of the console's 8 × 16 font — as many columns as the install
# line's terminal (tools/record.py COLS), so the two side by side show letters of one size. VirtualBox's VMSVGA screen cannot be that
# small (Linux's vmwgfx takes 1280 × 800 at least: 160 columns, letters a third smaller); its VBoxSVGA screen takes the size it is told
# (Linux's vboxvideo reads VirtualBox's size hint) — told when the VM starts and again while the screen is another size (the firmware's,
# a restart). The firmware's own pictures (before Linux) stay its size; the video scales them into the frame.
# Why pictures and not VirtualBox's own recording (modifyvm --recording): that one is black from the moment Linux takes the
# screen over from the firmware (seen 2026-12-12, VirtualBox 7.2, graphics controller vmsvga) — the screenshot shows what
# the screen shows, at every stage.
# One VM at a time: a KVM guest (a NixOS VM test) and a VirtualBox VM cannot run together on this computer — `new` and
# `boot` refuse while a qemu-system or another VirtualBox VM runs.
# Memory: stick-ready.sh starts the VM in a systemd scope of its own (the VM's memory + 3 GB, no swap) — not inside the
# recorded terminal's allowance, where a second VM once got the whole scope killed, VirtualBox's service with it.
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
CMD=${1:-}; shift || true
TAG=""; WORK=""; NET=""; FW=efi; MEM=4096; REC=server; SCREEN=880x560; ARGS=()
while [ $# -gt 0 ]; do case "$1" in
  --tag) TAG=$2; shift 2 ;; --work) WORK=$2; shift 2 ;; --hostonly) NET=$2; shift 2 ;; --firmware) FW=$2; shift 2 ;;
  --memory) MEM=$2; shift 2 ;; --record) REC=$2; shift 2 ;; --screen) SCREEN=$2; shift 2 ;;
  --*) echo "rec_vm: unknown argument: $1" >&2; exit 2 ;;
  *) ARGS+=("$1"); shift ;;
esac; done
[[ "$SCREEN" =~ ^[0-9]+x[0-9]+$ ]] || { echo "rec_vm: --screen <width>x<height>" >&2; exit 2; }
SW=${SCREEN%x*}; SH=${SCREEN#*x}
MAC=0800270000A1; MAC_C=08:00:27:00:00:A1; HOSTPART=150   # the server's card on the host-only network (08:00:27 = VirtualBox) and its address there
vb(){ VBoxManage "$@"; }
# This computer's own address on the host-only network: VirtualBox's setting for it (what the network's DHCP server serves), not
# what the interface has now — NetworkManager can put another profile on it (guard_net).
own_ip(){
  local a; a=$(vb getextradata global "HostOnly/$NET/IPAddress" 2>/dev/null | sed -n 's/^Value: //p')
  [ -n "$a" ] || a=$(vb list hostonlyifs | awk -v n="$NET" '$1=="Name:"{on=($2==n)} on&&$1=="IPAddress:"{print $2; exit}')
  echo "$a"
}
# The host-only network is VirtualBox's: NetworkManager leaves it alone for as long as this runs (not kept past a restart), and its
# address is VirtualBox's own again if it changed. Seen 2026-12-16: a wired profile bound to no device (a static address of another
# network) was put on vboxnet0 in the middle of an install — the server's address no longer on this computer's network, the line
# looking for it 15 minutes.
guard_net(){
  [ -n "$NET" ] || return 0
  if command -v nmcli >/dev/null 2>&1 && [ "$(nmcli -g GENERAL.STATE device show "$NET" 2>/dev/null | cut -d' ' -f1)" != 10 ]; then
    nmcli device set "$NET" managed no >/dev/null 2>&1 || true   # (10 = unmanaged)
  fi
  local want have mask; want=$(own_ip); [ -n "$want" ] || return 0
  have=$(ip -4 -o addr show dev "$NET" 2>/dev/null | awk '{print $4}' | cut -d/ -f1 | head -1)
  if [ "$have" != "$want" ]; then
    mask=$(vb getextradata global "HostOnly/$NET/IPNetMask" 2>/dev/null | sed -n 's/^Value: //p')
    [ -n "$mask" ] || mask=$(vb list hostonlyifs | awk -v n="$NET" '$1=="Name:"{on=($2==n)} on&&$1=="NetworkMask:"{print $2; exit}')
    vb hostonlyif ipconfig "$NET" --ip "$want" ${mask:+--netmask "$mask"} >/dev/null 2>&1 || true
  fi
}
if [ "$CMD" = ip ]; then
  P=$(own_ip | sed 's/\.[0-9]*$//')
  [ -n "$P" ] || { echo "rec_vm: no host-only network '$NET' (VBoxManage list hostonlyifs)" >&2; exit 2; }
  echo "$P.$HOSTPART"; exit 0
fi
[[ "$TAG" =~ ^[A-Za-z0-9-]+$ ]] || { echo "rec_vm: --tag <name> is required (letters, digits and -)" >&2; exit 2; }
VM="sp-rec-$TAG"
vm_state(){ local s; s=$(vb showvminfo "$VM" --machinereadable 2>/dev/null | sed -n 's/^VMState="\(.*\)"/\1/p'); echo "${s:-none}"; }
need_work(){ [ -n "$WORK" ] || { echo "rec_vm: --work <dir> is required" >&2; exit 2; }; }
alone(){   # one VM at a time on this computer
  # by the process NAME: `pgrep -f` also matched shells that only name it in their command line (another chat's wait loop)
  if pgrep qemu-system >/dev/null 2>&1; then echo "rec_vm: a KVM guest (qemu-system) runs — a VirtualBox VM started now would kill it. Wait for it to end." >&2; return 1; fi
  local other; other=$(vb list runningvms 2>/dev/null | grep -v "^\"$VM\" " || true)
  if [ -n "$other" ]; then echo "rec_vm: another VirtualBox VM runs ($(echo "$other" | cut -d' ' -f1 | tr '\n' ' ')) — one VM at a time." >&2; return 1; fi
}
film_stop(){   # the filming of <name> ended, its last line written
  [ -n "$WORK" ] || return 0
  [ -e "$WORK/$1.frames" ] && [ ! -e "$WORK/$1.film.end" ] || return 0
  : > "$WORK/$1.film.stop"
  for _ in $(seq 1 40); do [ -e "$WORK/$1.film.end" ] && return 0; sleep 0.25; done
}

case "$CMD" in
  new)
    need_work
    vb list hostonlyifs | grep -qx "Name: *$NET" || { echo "rec_vm: --hostonly <vboxnetN> is required (VBoxManage list hostonlyifs)" >&2; exit 2; }
    vb list dhcpservers | grep -q "HostInterfaceNetworking-$NET" || { echo "rec_vm: no DHCP server on $NET (VBoxManage dhcpserver add --interface=$NET …)" >&2; exit 2; }
    case "$FW" in efi|bios) ;; *) echo "rec_vm: --firmware efi|bios" >&2; exit 2 ;; esac
    alone || exit 1
    guard_net
    "$0" gone --tag "$TAG" --work "$WORK" >/dev/null 2>&1 || true
    mkdir -p "$WORK"
    vb createmedium disk --filename "$WORK/target.vdi" --size 40000 --format VDI >/dev/null || exit 1
    # The hook runs inside the recorded terminal (a made-up HOME, a memory allowance of its own). The server is VirtualBox's, with
    # the settings of the person who records — their HOME — and in a scope of its own: outside that allowance, and outliving it.
    SCOPE=""; command -v systemd-run >/dev/null 2>&1 && SCOPE="systemd-run --user --scope -q -p MemoryMax=$((MEM + 3072))M -p MemorySwapMax=0 "
    printf '#!/usr/bin/env bash\n# written by tools/rec_vm.sh new: the chain calls this with the stick'"'"'s image once it is written\nexport HOME=%q\nexec %sbash %q boot --tag %q --work %q --hostonly %q --firmware %q --memory %q --screen %q "$1"\n' \
      "$HOME" "$SCOPE" "$HERE/rec_vm.sh" "$TAG" "$WORK" "$NET" "$FW" "$MEM" "$SCREEN" > "$WORK/stick-ready.sh"
    chmod +x "$WORK/stick-ready.sh"
    echo "$WORK/stick-ready.sh" ;;
  boot)
    need_work; STICK=${ARGS[0]:-}
    [ -f "$STICK" ] || { echo "rec_vm boot: the stick's image is missing ('$STICK')" >&2; exit 2; }
    alone || exit 1
    guard_net
    ADDR=$("$0" ip --hostonly "$NET") || exit 2
    vb convertfromraw "$STICK" "$WORK/stick.vdi" --format VDI >/dev/null || exit 1
    vb createvm --name "$VM" --ostype Linux_64 --register --basefolder "$WORK/vm" >/dev/null || exit 1
    vb modifyvm "$VM" --memory "$MEM" --cpus 4 --firmware "$FW" --nic1 nat --nic2 hostonly --hostonlyadapter2 "$NET" --macaddress2 "$MAC" \
      --boot1 disk --boot2 none --boot3 none --boot4 none --audio-driver none --graphicscontroller vboxsvga --vram 32 --rtc-use-utc on || exit 1
    vb storagectl "$VM" --name SATA --add sata --controller IntelAhci --portcount 4 || exit 1
    vb storageattach "$VM" --storagectl SATA --port 0 --device 0 --type hdd --medium "$WORK/stick.vdi" --hotpluggable on || exit 1   # the "stick": first, and it can be pulled
    vb storageattach "$VM" --storagectl SATA --port 1 --device 0 --type hdd --medium "$WORK/target.vdi" || exit 1
    vb dhcpserver modify --interface="$NET" --mac-address="$MAC_C" --fixed-address="$ADDR" >/dev/null || exit 1   # (taken back by `gone`)
    echo "$NET" > "$WORK/hostonly"
    vb startvm "$VM" --type headless >/dev/null || exit 1
    vb controlvm "$VM" setvideomodehint "$SW" "$SH" 32 >/dev/null 2>&1 || true   # (the screen's size: read by Linux when it takes the screen)
    # the camera: beside the VM, in its scope, with nothing of the recorded terminal held open
    setsid bash "$0" film --tag "$TAG" --work "$WORK" --record "$REC" --screen "$SCREEN" --hostonly "$NET" </dev/null >/dev/null 2>&1 &
    ;;
  film)
    need_work
    D="$WORK/$REC.frames.d"; L="$WORK/$REC.frames"
    rm -rf "$D" "$L" "$WORK/$REC.film.stop" "$WORK/$REC.film.end"; mkdir -p "$D"
    n=0; prev=""; miss=0
    while [ ! -e "$WORK/$REC.film.stop" ]; do
      n=$((n + 1)); f=$(printf '%s/%06d.png' "$D" "$n"); t=$(date +%s.%N)
      if vb controlvm "$VM" screenshotpng "$f" >/dev/null 2>&1 && [ -s "$f" ]; then
        miss=0
        [ $((n % 15)) -ne 0 ] || guard_net   # (the host-only network still VirtualBox's: every 5 s or so)
        # another size than --screen (the firmware's, or Linux started again): tell the size again, every 5 s or so
        if [ $((n % 15)) -eq 0 ] && [ "$(od -An -tu1 -j16 -N8 "$f" | awk '{print ($1*16777216+$2*65536+$3*256+$4) "x" ($5*16777216+$6*65536+$7*256+$8)}')" != "$SCREEN" ]; then
          vb controlvm "$VM" setvideomodehint "$SW" "$SH" 32 >/dev/null 2>&1 || true
        fi
        if [ -n "$prev" ] && cmp -s "$f" "$prev"; then rm -f "$f"; else prev=$f; fi
        printf '%s %s\n' "$t" "$(basename "$prev")" >> "$L"
      else
        rm -f "$f"; miss=$((miss + 1))
        # (no picture: the VM is starting, restarting — or gone: after 20 looks without one and no running VM, the film ends)
        if [ "$miss" -ge 20 ] && [ "$(vm_state)" != running ]; then break; fi
      fi
      sleep 0.3
    done
    date +%s.%N > "$WORK/$REC.film.end" ;;
  pull-stick) vb storageattach "$VM" --storagectl SATA --port 0 --device 0 --medium none ;;
  shot) vb controlvm "$VM" screenshotpng "${ARGS[0]:?rec_vm shot: <file.png>}" ;;
  rec-stop) need_work; film_stop "$REC" ;;
  off)
    film_stop "$REC"
    [ "$(vm_state)" = running ] || exit 0
    vb controlvm "$VM" acpipowerbutton >/dev/null 2>&1 || true
    for _ in $(seq 1 20); do [ "$(vm_state)" = poweroff ] && exit 0; sleep 2; done
    vb controlvm "$VM" poweroff >/dev/null 2>&1 || true; sleep 3 ;;
  gone)
    need_work
    film_stop "$REC"
    if vb showvminfo "$VM" >/dev/null 2>&1; then vb controlvm "$VM" poweroff >/dev/null 2>&1 || true; sleep 2; vb unregistervm "$VM" --delete >/dev/null 2>&1 || true; fi
    for m in "$WORK/stick.vdi" "$WORK/target.vdi"; do vb closemedium disk "$m" --delete >/dev/null 2>&1 || true; rm -f "$m"; done
    if [ -s "$WORK/hostonly" ]; then vb dhcpserver modify --interface="$(cat "$WORK/hostonly")" --mac-address="$MAC_C" --remove-config >/dev/null 2>&1 || true; rm -f "$WORK/hostonly"; fi
    rm -rf "$WORK/vm" ;;
  state) vm_state ;;
  *) sed -n '2,23p' "$0" | sed 's/^# \{0,1\}//'; exit 2 ;;
esac
