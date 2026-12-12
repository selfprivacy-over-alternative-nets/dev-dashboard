#!/usr/bin/env bash
# Tests tools/install_lib.sh without a stick or a box: a re-mastered image carries /sp/authorized_keys and (the real installer ISO)
# keeps its boot images; the read-back verify passes on a matching image and fails on one differing byte (on files, no sudo);
# discovery finds the one host that accepts the key (ssh faked, neighbours faked); the stamp pins come from a directory's lock and
# from the public repo (network).   bash tools/test_install_lib.sh [path-to-the-installer-iso]
# (What the stick is given beyond the key, and its block after the image: tools/test_sp_install.sh.)
set -u
HERE=$(cd "$(dirname "$0")" && pwd); . "$HERE/install_lib.sh"
bad=0; ok(){ echo "ok   $1"; }; fail(){ echo "FAIL $1"; bad=$((bad+1)); }
T=$(mktemp -d "${TMPDIR:-/tmp}/sp-lib-test.XXXX"); trap 'rm -rf "$T"' EXIT
# 1. the re-mastered image carries the key
echo "hello" > "$T/f"; printf 'ssh-ed25519 AAAATEST test@example\n' > "$T/key.pub"
sp_xorriso -outdev "$T/small.iso" -map "$T/f" /f >/dev/null 2>&1
if sp_remaster_iso "$T/small.iso" "$T/key.pub" "$T/small2.iso" >/dev/null && sp_xorriso -indev "$T/small2.iso" -osirrox on -extract /sp/authorized_keys "$T/got.pub" >/dev/null 2>&1 && cmp -s "$T/key.pub" "$T/got.pub"; then
  ok "re-mastering puts the public key at /sp/authorized_keys"; else fail "re-master a small iso"; fi
ISO=${1:-}
if [ -n "$ISO" ] && [ -f "$ISO" ]; then
  if sp_remaster_iso "$ISO" "$T/key.pub" "$T/real.iso" >/dev/null; then
    b1=$(sp_xorriso -indev "$ISO" -report_el_torito plain 2>/dev/null | grep -c 'El Torito boot img')
    b2=$(sp_xorriso -indev "$T/real.iso" -report_el_torito plain 2>/dev/null | grep -c 'El Torito boot img')
    if [ "$b1" -gt 0 ] && [ "$b1" = "$b2" ]; then ok "the real installer ISO keeps its $b1 boot image(s) after re-mastering"; else fail "boot images $b1 → $b2"; fi
    rm -f "$T/real.iso"
  else fail "re-master the real iso"; fi
else echo "skip  the real-ISO test (no ISO given)"; fi
# 2. the read-back verify, on files
cp "$T/small2.iso" "$T/dev"; printf 'tail' >> "$T/dev"
if SP_SUDO= sp_verify_written "$T/small2.iso" "$T/dev" >/dev/null; then ok "verify: a device that starts with the image passes"; else fail "verify pass"; fi
printf 'x' | dd of="$T/dev" bs=1 seek=100 conv=notrunc 2>/dev/null
if SP_SUDO= sp_verify_written "$T/small2.iso" "$T/dev" >/dev/null 2>&1; then fail "verify should fail on a differing byte"; else ok "verify: one differing byte fails"; fi
# 3. discovery: a fake ssh that accepts the key only from root@10.9.9.9, fake neighbours, no sweep
mkdir -p "$T/bin"; printf '#!/usr/bin/env bash\nfor a in "$@"; do [ "$a" = "root@10.9.9.9" ] && exit 0; done; exit 255\n' > "$T/bin/ssh"; chmod +x "$T/bin/ssh"
hit=$(PATH="$T/bin:$PATH" SP_SWEEP=0 SP_NEIGH_CMD="printf '10.9.9.8 dev eth0 lladdr aa:aa:aa:aa:aa:08 STALE\n10.9.9.9 dev eth0 lladdr aa:aa:aa:aa:aa:09 REACHABLE\n10.9.9.7 dev eth0  FAILED\n'" sp_discover_by_key "$T/key" 5)
if [ "$hit" = "10.9.9.9 aa:aa:aa:aa:aa:09" ]; then ok "discovery: the one host that accepts the key, with its MAC"; else fail "discovery got '$hit'"; fi
hit=$(PATH="$T/bin:$PATH" SP_SWEEP=0 SP_NEIGH_CMD="printf '10.9.9.8 dev eth0 lladdr aa:aa:aa:aa:aa:08 STALE\n'" sp_discover_by_key "$T/key" 1) && fail "discovery should give up" || ok "discovery: gives up after its time when no host accepts the key"
# 3b. req 193: the same key opens the installer the stick started AND the server it installs — discovery tells them apart
printf '#!/usr/bin/env bash\nhost=""; for a in "$@"; do case "$a" in root@*) host=${a#root@} ;; esac; done; cmd="${*: -1}"\ncase "$host:$cmd" in\n  10.9.9.8:*"/iso/sp/authorized_keys"*) exit 0 ;;\n  10.9.9.9:*"/etc/sp-installed"*) exit 0 ;;\n  10.9.9.8:true|10.9.9.9:true) exit 0 ;;\nesac\nexit 1\n' > "$T/bin/ssh"; chmod +x "$T/bin/ssh"
NB="printf '10.9.9.8 dev eth0 lladdr aa:aa:aa:aa:aa:08 STALE\n10.9.9.9 dev eth0 lladdr aa:aa:aa:aa:aa:09 REACHABLE\n'"
hit=$(PATH="$T/bin:$PATH" SP_SWEEP=0 SP_NEIGH_CMD="$NB" sp_sweep_by_key "$T/key" live)
[ "$hit" = "10.9.9.8 aa:aa:aa:aa:aa:08" ] && ok "discovery (live): the installer the stick started, not the installed server" || fail "discovery live got '$hit'"
hit=$(PATH="$T/bin:$PATH" SP_SWEEP=0 SP_NEIGH_CMD="$NB" sp_sweep_by_key "$T/key" installed)
[ "$hit" = "10.9.9.9 aa:aa:aa:aa:aa:09" ] && ok "discovery (installed): the server the stick installed, not the installer" || fail "discovery installed got '$hit'"
hit=$(PATH="$T/bin:$PATH" SP_SWEEP=0 SP_NEIGH_CMD="$NB" sp_sweep_by_key "$T/key" installed 10.9.9.8)
[ "$hit" = "10.9.9.9 aa:aa:aa:aa:aa:09" ] && ok "discovery: an address to try first is only taken when it is what is looked for" || fail "discovery first-ip got '$hit'"
hit=$(PATH="$T/bin:$PATH" SP_SWEEP=0 SP_NEIGH_CMD="$NB" sp_sweep_by_key "$T/key" live 10.9.9.8)
[ "$hit" = "10.9.9.8 aa:aa:aa:aa:aa:08" ] && ok "discovery: … and taken at once when it is" || fail "discovery first-ip (hit) got '$hit'"
# 4. the pins for the stamp
p=$(sp_pins_from_flake "$HERE/../../Manager-Ubuntu-SelfPrivacy-Over-Tor/backend")
if echo "$p" | python3 -c 'import json,sys; d=json.load(sys.stdin); assert set(d["pins"])=={"selfprivacy-api","nixpkgs"} and all(len(v)>=12 for v in d["pins"].values())' 2>/dev/null; then ok "pins from a directory's flake.lock"; else fail "pins dir: $p"; fi
p=$(sp_pins_from_flake "github:selfprivacy-over-alternative-nets/Manager-Ubuntu-SelfPrivacy-over-alternative-nets?dir=backend#packages.x86_64-linux.default")
if echo "$p" | python3 -c 'import json,sys; d=json.load(sys.stdin); assert d["revision"] and set(d["pins"])=={"selfprivacy-api","nixpkgs"}' 2>/dev/null; then ok "pins from the public repo (git), with its revision"; else fail "pins git: $p"; fi
# the stick to write is still opened on this computer: unmounted the desktop's way first; what holds it is named and waited for
U="$T/um"; mkdir -p "$U/bin"
cat > "$U/bin/findmnt" <<'EOT'
#!/usr/bin/env bash
u="$(dirname "$0")/.."; [ -e "$u/mounted" ] || exit 1
case " $* " in *" -o SOURCE "*) echo /dev/sdz1 ;; *" -o TARGET "*) echo "/run/media/x/My Stick" ;; *) echo "/run/media/x/My Stick /dev/sdz1" ;; esac
EOT
cat > "$U/bin/gio" <<'EOT'
#!/usr/bin/env bash
u="$(dirname "$0")/.."; echo "gio $*" >> "$u/calls"; [ -e "$u/gio-works" ] && rm -f "$u/mounted"; [ ! -e "$u/mounted" ]
EOT
cat > "$U/bin/udisksctl" <<'EOT'
#!/usr/bin/env bash
u="$(dirname "$0")/.."; echo "udisksctl $*" >> "$u/calls"; n=$(cat "$u/busy" 2>/dev/null || echo 0)
if [ "$n" = never ]; then exit 1; elif [ "$n" -gt 0 ]; then echo $((n - 1)) > "$u/busy"; exit 1; fi
[ -e "$u/udisks-works" ] && rm -f "$u/mounted"; [ ! -e "$u/mounted" ]
EOT
cat > "$U/bin/lsof" <<'EOT'
#!/usr/bin/env bash
u="$(dirname "$0")/.."; [ -e "$u/holder" ] || exit 1; c=$(cat "$u/holder"); c=${c:-nautilus}
printf 'COMMAND    PID USER   FD   TYPE DEVICE SIZE/OFF NODE NAME\n%-9s 4242    a  65r   DIR    8,0     4096    2 /run/media/x/My Stick\n' "$c"
EOT
cat > "$U/bin/umount" <<'EOT'
#!/usr/bin/env bash
u="$(dirname "$0")/.."; echo "umount $*" >> "$u/calls"; [ -e "$u/root-works" ] && rm -f "$u/mounted"; [ ! -e "$u/mounted" ]
EOT
chmod +x "$U/bin"/*
um(){   # <state files to make …>: one try of sp_unmount_all on the stand-in stick → its output, then rc=…
  rm -f "$U"/{mounted,gio-works,udisks-works,root-works,holder,busy,calls}; : > "$U/mounted"; : > "$U/calls"
  local f; for f in "$@"; do case "$f" in busy=*) echo "${f#busy=}" > "$U/busy" ;; holder=*) echo "${f#holder=}" > "$U/holder" ;; unmounted) rm -f "$U/mounted" ;; *) : > "$U/$f" ;; esac; done
  ( PATH="$U/bin:$PATH" SP_SUDO="" SP_UNMOUNT_PAUSE=0 SP_UNMOUNT_TRIES=4 sp_unmount_all /dev/sdz 2>&1; echo "rc=$?" )
}
out=$(um gio-works)
[ "$out" = "   ✓ unmounted /dev/sdz1"$'\n'"rc=0" ] && grep -qx "gio mount -u /run/media/x/My Stick" "$U/calls" && ! grep -q "^udisksctl\|^umount" "$U/calls" \
  && ok "unmount: the desktop's own way first (a path with a space, whole) — nothing else is needed then" || fail "unmount by gio: $out / $(cat "$U/calls")"
out=$(um holder udisks-works busy=2)
case "$out" in *"/dev/sdz1 is opened at /run/media/x/My Stick and still in use — by: nautilus (pid 4242)."*"goes on by itself once it is free"*"unmounted /dev/sdz1"*"rc=0") grep -q "^umount" "$U/calls" && fail "unmount: root was asked while a program of yours held the stick" || ok "unmount: a program that has the stick open is named, and the run goes on by itself once it lets go (no failure, no root)" ;; *) fail "unmount, busy then free: $out" ;; esac
case "$out" in *"Your file manager shows the stick in a window: close that window (or that tab), or click on another folder in it."*) ok "unmount: … a file manager: which window to close is said" ;; *) fail "unmount: no file-manager line: $out" ;; esac
out=$(um holder=bash udisks-works busy=1)
case "$out" in *"by: bash (pid 4242)."*"Close what has it open: a file-manager window that shows the stick, a terminal standing in its folder"*"unmounted /dev/sdz1"*"rc=0") ok "unmount: … another program: the general hint" ;; *) fail "unmount, held by a shell: $out" ;; esac
out=$(um holder udisks-works busy=2)
[ "$(printf '%s\n' "$out" | grep -c "still in use")" = 1 ] && ok "unmount: … said once, not at every try" || fail "unmount: the busy message $(printf '%s\n' "$out" | grep -c "still in use") times"
out=$(um holder busy=never)
case "$out" in *"still in use — by: nautilus (pid 4242)."*"could not unmount /dev/sdz1 — still in use by nautilus (pid 4242). Nothing erased."*"rc=1") ok "unmount: never free → it stops after its tries, naming what holds the stick; nothing erased" ;; *) fail "unmount, never free: $out" ;; esac
out=$(um root-works busy=never)
[ "$out" = "   ✓ unmounted /dev/sdz1"$'\n'"rc=0" ] && grep -q "^umount /dev/sdz1" "$U/calls" && ok "unmount: nothing of yours holds it and the desktop cannot → as root" || fail "unmount as root: $out / $(cat "$U/calls")"
out=$(um unmounted)
[ "$out" = "rc=0" ] && [ ! -s "$U/calls" ] && ok "unmount: a stick that is not opened anywhere — nothing to do" || fail "unmount, not mounted: $out"
# what the stick prints while it installs, as the watching computer shows it: the steps, and nixos-install's flood as progress
H="aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
cat > "$T/follow.txt" <<EOT
== installing: erasing /dev/sdb and installing SelfPrivacy for example.org on it
-- 4/6  nixos-install: downloads and builds the system (10 to 40 minutes)
building the flake in path:/mnt/etc/nixos?lastModified=1&narHash=sha256-x
copying path '/nix/store/$H-source' from 'https://cache.nixos.org'...
these 2 derivations will be built:
  /nix/store/$H-unit-a.service.drv
  /nix/store/$H-nixos-system-selfprivacy-25.11.drv
these 3 paths will be fetched (1.50 MiB download, 9.00 MiB unpacked):
  /nix/store/$H-glibc-2.40-66
  /nix/store/$H-xz-5.8.1-bin
  /nix/store/$H-bash-5.3
copying path '/nix/store/$H-glibc-2.40-66' to 'local'...
copying path '/nix/store/$H-xz-5.8.1-bin' from 'https://cache.nixos.org'...
warning: something worth a line
copying path '/nix/store/$H-bash-5.3' from 'https://cache.nixos.org'...
building '/nix/store/$H-unit-a.service.drv'...
building '/nix/store/$H-nixos-system-selfprivacy-25.11.drv'...
installing the boot loader...
installation finished!
-- 5/6  finishing
== installed: SelfPrivacy for example.org is on /dev/sdb — restarting from it (the stick can come out)
EOT
feed(){ ( "$@"; sp_show_init; sp_stick_reset; SP_DETAIL="$T/detail.txt"; : > "$SP_DETAIL"; while IFS= read -r l; do sp_stick_line "$l"; done < "$T/follow.txt"; sp_progress_end ) 2>&1; }
out=$(feed export SP_COLOR=0 | sed 's/ parts fetched and built in [0-9]*s$/ parts fetched and built in 0s/')
want='   == installing: erasing /dev/sdb and installing SelfPrivacy for example.org on it
   -- 4/6  nixos-install: downloads and builds the system (10 to 40 minutes)
   reading the configuration and working out what this server needs (minutes without news are normal) ...
   2 parts to build, 3 to fetch (1.50 MiB download, 9.00 MiB unpacked)
[sp-progress] 20 1 5 copying glibc-2.40-66
[sp-progress] 40 2 5 downloading xz-5.8.1-bin
   warning: something worth a line
[sp-progress] 60 3 5 downloading bash-5.3
[sp-progress] 80 4 5 building unit-a.service
[sp-progress] 100 5 5 building nixos-system-selfprivacy-25.11
   5 parts fetched and built in 0s
   installing the boot loader...
   installation finished!
   -- 5/6  finishing
   == installed: SelfPrivacy for example.org is on /dev/sdb — restarting from it (the stick can come out)'
[ "$out" = "$want" ] && ok "the install's output: the steps and every other line as they are, the lists and the part-by-part lines as progress reports (parts done of parts announced)" \
  || fail "the stick's lines: $(diff <(printf '%s\n' "$want") <(printf '%s\n' "$out") | head -8)"
cmp -s "$T/detail.txt" "$T/follow.txt" && ok "… and every line the stick printed is kept in the detail file" || fail "the detail file differs from what the stick printed"
out=$(feed export SP_COLOR=1); e=$'\033'
case "$out" in *"   $e[36m-- 4/6  nixos-install"*"$e[0m"*"   $e[1;32m== installed: SelfPrivacy"*) ok "… in colour when dash says so (SP_COLOR=1): the stick's steps cyan, its good end green" ;; *) fail "no colour with SP_COLOR=1: $(printf '%s' "$out" | head -3 | cat -v)" ;; esac
out=$(feed export SP_COLOR=1 NO_COLOR=); out0=$(feed export SP_COLOR=0)
case "$out0" in *"$e["*) fail "colour codes with SP_COLOR=0" ;; *) ok "… and never with SP_COLOR=0 (a file, a test)" ;; esac
out=$( ( sp_show_init; SP_BAR_TTY=1; SP_COLS=80; sp_progress 1 4 "building x"; sp_progress 4 4 "building y"; sp_progress_end; echo next ) 2>&1 | cat -v )
case "$out" in "^M^[[K   [######------------------]  25%  1 of 4  building x^M^[[K   [########################] 100%  4 of 4  building y^M^[[Knext") ok "on a terminal the progress is ONE line redrawn in place, and it gives way to the next line" ;; *) fail "the in-place bar: $out" ;; esac
out=$(printf '104857600 bytes (105 MB, 100 MiB) copied, 1 s, 105 MB/s\r209715200 bytes (210 MB, 200 MiB) copied, 2 s, 105 MB/s\r\n50+0 records in\n50+0 records out\n209715200 bytes (210 MB, 200 MiB) copied, 2.5 s, 84 MB/s\n' | ( sp_show_init; sp_dd_bar 209715200 "writing the stick" ) 2>&1)
[ "$out" = "[sp-progress] 50 104857600 209715200 writing the stick"$'\n'"[sp-progress] 100 209715200 209715200 writing the stick" ] \
  && ok "writing the stick: dd's running count becomes progress reports (its records lines say nothing new)" || fail "dd's progress: $out"
out=$(printf "104857600 bytes (105 MB, 100 MiB) copied, 1 s, 105 MB/s\rdd: error writing '/dev/sdz': No space left on device\n" | ( sp_show_init; sp_dd_bar 209715200 "writing the stick" ) 2>&1)
case "$out" in *"   dd: error writing '/dev/sdz': No space left on device") ok "… and what dd says when it fails is shown" ;; *) fail "dd's error line: $out" ;; esac
# req 216: the stick's details ("~ ") only in dash's run log ([sp-detail]), its headings ("## "), its count ([sp-progress]), what YOU do (red)
cat > "$T/follow216.txt" <<EOT
~ == starting: reading what the stick was given
== countdown: ERASING sdb (disk, 32 GB) — this computer's only internal disk — in 30 seconds. SWITCH THIS COMPUTER OFF NOW to stop.
   ✓ erasing sdb in 30 s (switch the computer off to stop)
~ == installing: erasing /dev/sdb and installing SelfPrivacy for example.org on it
## Getting internet access
[sp-progress] 10 18 180 Connecting through a network cable or wifi (whichever is quicker) (162s remaining)
== wifi: no internet: pick a wifi on this computer's screen, or plug in a network cable
   ✓ joined 'Home Wifi'
-- 4/6  nixos-install: downloads and builds the system (10 to 40 minutes)
~ building the flake in path:/mnt/etc/nixos?lastModified=1
~ this path will be fetched (1.00 MiB download, 2.00 MiB unpacked):
~   /nix/store/$H-bash-5.3
~ copying path '/nix/store/$H-bash-5.3' from 'https://cache.nixos.org'...
~ installation finished!
   ✓ installation finished
✓ installed: SelfPrivacy for example.org is on /dev/sdb
## 6/6  restarting
== remove-stick: TAKE THE STICK OUT NOW — this computer then restarts by itself, from its own disk
>>> Great — the stick is out. Restarting now.
EOT
feed216(){ ( export SP_RUN_LOG=/dev/null "$@"; sp_show_init; sp_stick_reset; while IFS= read -r l; do sp_stick_line "$l"; done < "$T/follow216.txt"; sp_progress_end ) 2>&1; }
out=$(feed216 SP_COLOR=0 | sed 's/ in [0-9]*s$/ in 0s/')
want="[sp-detail]    == starting: reading what the stick was given
   == countdown: ERASING sdb (disk, 32 GB) — this computer's only internal disk — in 30 seconds. SWITCH THIS COMPUTER OFF NOW to stop.
      ✓ erasing sdb in 30 s (switch the computer off to stop)
[sp-detail]    == installing: erasing /dev/sdb and installing SelfPrivacy for example.org on it

== Getting internet access ==
[sp-progress] 10 18 180 Connecting through a network cable or wifi (whichever is quicker) (162s remaining)
   >>> no internet: pick a wifi on this computer's screen, or plug in a network cable
      ✓ joined 'Home Wifi'
   -- 4/6  nixos-install: downloads and builds the system (10 to 40 minutes)
[sp-detail]    building the flake in path:/mnt/etc/nixos?lastModified=1
   reading the configuration and working out what this server needs (minutes without news are normal) ...
[sp-detail]    this path will be fetched (1.00 MiB download, 2.00 MiB unpacked):
[sp-detail]      /nix/store/$H-bash-5.3
[sp-detail]    copying path '/nix/store/$H-bash-5.3' from 'https://cache.nixos.org'...
[sp-detail]    1 to fetch (1.00 MiB download, 2.00 MiB unpacked)
[sp-progress] 100 1 1 downloading bash-5.3
[sp-detail]    1 parts fetched and built in 0s
[sp-detail]    installation finished!
      ✓ installation finished
   ✓ installed: SelfPrivacy for example.org is on /dev/sdb

== 6/6  restarting ==
   >>> TAKE THE STICK OUT NOW — this computer then restarts by itself, from its own disk
   >>> Great — the stick is out. Restarting now."
[ "$out" = "$want" ] && ok "req 216, under dash: the stick's details and nixos-install's lines into the run log only, its headings as sections, the wifi count as progress, what you do as >>>" \
  || fail "the stick's lines, req 216: $(diff <(printf '%s\n' "$want") <(printf '%s\n' "$out") | head -10)"
out=$(feed216 SP_COLOR=1); e=$'\033'
case "$out" in *"$e[1;33m== countdown: ERASING sdb"*"$e[1;31mSWITCH THIS COMPUTER OFF NOW to stop.$e[0m"*"   $e[1;31m>>> TAKE THE STICK OUT NOW"*"   $e[1;32m>>> Great"*) ok "… in colour: what stops the erase red, the stick to take out red, the good end green" ;;
  *) fail "req 216 colours: $(printf '%s' "$out" | grep -E 'countdown|TAKE|Great' | cat -v | head -3)" ;; esac
# what YOU have to do while the stick is held open is red when colours are on (a terminal, or dash says so)
out=$(SP_COLOR=1; sp_show_init; um holder udisks-works busy=2); e=$'\033'
case "$out" in *"   $e[1;31mYour file manager shows the stick in a window: close that window (or that tab), or click on another folder in it.$e[0m"*) ok "unmount: … the file-manager line is red" ;; *) fail "unmount: the file-manager line not red: $(printf '%s' "$out" | cat -v | head -3)" ;; esac
out=$(SP_COLOR=1; sp_show_init; um holder=bash udisks-works busy=1)
case "$out" in *"   $e[1;31mClose what has it open:"*"$e[0m"*) ok "unmount: … and so is the general hint" ;; *) fail "unmount: the general hint not red" ;; esac
case "$(um holder udisks-works busy=2)" in *"$e["*) fail "unmount: colour codes without colours on" ;; *) ok "unmount: … no colour codes when colours are off (a file, a test)" ;; esac
# the name the stick installs for, as DNS sees it — the placeholder of a route that names the server is never looked up
mkdir -p "$T/dns"; printf '#!/bin/sh\necho "getent $*" >> "%s/dns/calls"\n[ "$2" = "exists.example.org" ]\n' "$T" > "$T/dns/getent"; chmod +x "$T/dns/getent"
dl(){ ( PATH="$T/dns:$PATH"; sp_domain_look "$1"; echo "rc=$?" ); }
: > "$T/dns/calls"; out=$(dl selfprivacy.box)
[ "$out" = "   selfprivacy.box: the placeholder name the server is built with — its public name comes from the route (Tailscale, Cloudflare's quick tunnel)"$'\n'"rc=0" ] && [ ! -s "$T/dns/calls" ] \
  && ok "domain: the placeholder selfprivacy.box — said what it is, never looked up (no \"does not resolve, a typo?\")" || fail "domain, placeholder: $out / $(cat "$T/dns/calls")"
out=$(dl Selfprivacy.Box); case "$out" in *"the placeholder name"*"rc=0") ok "domain: … in any case of letters" ;; *) fail "domain, placeholder in capitals: $out" ;; esac
[ "$(dl exists.example.org)" = "   exists.example.org exists in DNS ✓"$'\n'"rc=0" ] && ok "domain: a name DNS knows" || fail "domain, known: $(dl exists.example.org)"
case "$(dl nobody-here.duckdns.org)" in *"unknown to DNS — claim the name at duckdns.org first"*"rc=1") ok "domain: an unclaimed DuckDNS name stops the run" ;; *) fail "domain, duckdns: $(dl nobody-here.duckdns.org)" ;; esac
case "$(dl not-yet.example.org)" in *"warning: not-yet.example.org does not resolve yet"*"rc=0") ok "domain: a bought name that does not resolve yet is a warning" ;; *) fail "domain, not yet: $(dl not-yet.example.org)" ;; esac
# the installer image's `nix build -L`: what is fetched and built as one progress bar, its build log (mksquashfs, xorriso) only in the file
H="bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"
cat > "$T/build.txt" <<EOT
unpacking 'github:example/repo/0123456789abcdef' into the Git cache...
evaluation warning: something worth knowing
this derivation will be built:
  /nix/store/$H-nixos-minimal-26.05-x86_64-linux.iso.drv
these 2 paths will be fetched (1.50 MiB download, 9.00 MiB unpacked):
  /nix/store/$H-squashfs-tools-4.7
  /nix/store/$H-xorriso-1.5.6
copying path '/nix/store/$H-squashfs-tools-4.7' from 'https://cache.nixos.org'...
copying path '/nix/store/$H-xorriso-1.5.6' from 'https://cache.nixos.org'...
building '/nix/store/$H-nixos-minimal-26.05-x86_64-linux.iso.drv'...
nixos-minimal> structuredAttrs is enabled
nixos-minimal> Parallel mksquashfs: Using 16 processors
nixos-minimal>
nixos-minimal> xorriso : UPDATE :  56.13% done
EOT
bfeed(){ ( SP_COLOR=0; SP_PROGRESS_ALL=1; sp_show_init; sp_build_reset; SP_DETAIL="$T/bdetail.txt"; : > "$SP_DETAIL"; while IFS= read -r l; do sp_build_line "$l"; done < "$1"; sp_build_end ) 2>&1 | sed 's/ built in [0-9]*s$/ built in 0s/'; }
out=$(bfeed "$T/build.txt")
want='   evaluation warning: something worth knowing
   3 parts to fetch and build (1.50 MiB download, 9.00 MiB unpacked)
[sp-progress] 0 0 3 fetching squashfs-tools-4.7
[sp-progress] 33 1 3 fetching xorriso-1.5.6
[sp-progress] 66 2 3 building nixos-minimal-26.05-x86_64-linux.iso
[sp-progress] 66 2 3 building nixos-minimal-26.05-x86_64-linux.iso: structuredAttrs is enabled
[sp-progress] 66 2 3 building nixos-minimal-26.05-x86_64-linux.iso: Parallel mksquashfs: Using 16 processors
[sp-progress] 66 2 3 building nixos-minimal-26.05-x86_64-linux.iso: xorriso : UPDATE :  56.13% done
[sp-progress] 100 3 3 building nixos-minimal-26.05-x86_64-linux.iso
   3 parts fetched and built in 0s'
[ "$out" = "$want" ] && ok "the image's build: one progress bar (its log's newest line on it), a warning as it is, no \"nixos-minimal>\" line on the screen" \
  || fail "the image's build: $(diff <(printf '%s\n' "$want") <(printf '%s\n' "$out") | head -8)"
cmp -s "$T/bdetail.txt" "$T/build.txt" && ok "… and every line of nix's output is kept in the build log" || fail "the build log differs from nix's output"
printf "unpacking 'github:example/repo/0123456789abcdef' into the Git cache...\n" > "$T/build0.txt"
[ "$(bfeed "$T/build0.txt")" = "   nothing to fetch or build: this image was made before" ] && ok "… an image made before: one line says so" || fail "the image's build, nothing to do: $(bfeed "$T/build0.txt")"
echo; if [ "$bad" = 0 ]; then echo "all good"; else echo "$bad problem(s)"; fi; exit $(( bad > 0 ))
