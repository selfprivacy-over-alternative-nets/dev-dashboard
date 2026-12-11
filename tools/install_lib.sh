#!/usr/bin/env bash
# install_lib.sh — the pieces of the USB-stick install chain that can be tested on their own (tools/test_install_lib.sh):
#   sp_remaster_iso    <in.iso> <pubkey> <out.iso> [name=file …]  put THIS install's public key (/sp/authorized_keys) and what the
#                                                stick needs to install by itself (/sp/<name>: domain, disk, never-erase, secrets —
#                                                req 193) into the installer image
#   sp_iso_has         <iso> <path>                 is that file in the image?
#   sp_iso_cat         <iso> <path>                 that file's text
#   sp_never_erase     <stick device>               the serial numbers of THIS computer's disks (not the stick's): the stick never erases them
#   sp_system_disks                                 the disks this computer runs from (/, /boot, /home …): never a stick to write
#   sp_disk_ident      <disk>                       what tells one drive from another (serial number, WWN, size, model): the drive that was
#                                                confirmed must still be the one at that name when it is written
#   sp_wipe_old_block  <stick>                      a stick written before and never used: what that install left after ITS image is wiped
#   sp_write_block     <stick> <image bytes> <pubkey>  the stick's block after the image, with the credentials (stdin: NAME=value
#                                                lines, may be none): the installer puts them on the server's disk and then
#                                                overwrites the block with its "used" mark — a used stick never installs again
#   sp_unmount_all     <disk>                       unmount every mounted partition of the stick before it is written; a program that
#                                                still has it open (a file manager's window) is named and waited for — never forced
#   sp_verify_written  <iso> <disk>                 read the stick back: it must hold the image byte for byte
#   sp_show_init                                    once per script: colours (a terminal, or SP_COLOR=1 from dash; NO_COLOR and SP_COLOR=0
#                                                switch them off) and how progress is drawn
#   sp_progress        <done> <total> <what…>       one progress report: a bar redrawn in place on a terminal; elsewhere a
#                                                "[sp-progress] <percent> <done> <total> <what>" line, from which dash draws the bar
#   sp_progress_end                                 the bar gives way to the next line
#   sp_countdown       <seconds> <text…>            a wait you can see (req 216): the text with the time left, counted down beside the
#                                                wait — "{t}" in the text is where the time goes (else after it); sp_countdown_end stops it
#   sp_dd_bar          <total bytes> <what…>        dd's status=progress text on stdin → progress reports (its other lines pass)
#   sp_domain_look     <domain>                     what DNS says of the name the stick installs for (the placeholder selfprivacy.box is
#                                                never looked up: the route names the server); 1 = an unclaimed DuckDNS name
#   sp_build_reset / sp_build_line <line> / sp_build_end   `nix build -L` of the installer image as ONE progress bar: its build log
#                                                (mksquashfs, xorriso) only in the file $SP_DETAIL, a warning or an error as it is
#   sp_stick_reset / sp_stick_line <line>           what the stick prints while it installs, as the watching computer shows it: the steps
#                                                in colour, and the thousand lines of nixos-install's fetching and building as ONE
#                                                progress bar (every line is kept in the file $SP_DETAIL, or in dash's run log)
#   sp_detail          <line>                       req 216: a line for the run's log only — under dash (SP_RUN_LOG) marked "[sp-detail] "
#                                                for it; on its own the chain prints it, as before
#   sp_good            <line>                       a step that went right: "   ✓ <line>", the ✓ green when colours are on
#   sp_discover_by_key <key> [seconds] [want] [ip]  the one host on the LAN that accepts this install's key → "IP MAC" (req 190);
#                                                want = any | live (the installer the stick started) | installed (the server it
#                                                installed); ip = an address to try first
#   sp_sweep_by_key    <key> <want> [ip]            the same, one look instead of waiting
#   sp_pins_from_flake <flake url | dir>            {"flake","revision","pins":{…}} for the box's build stamp — from git, or a dir's lock
# Sourced by tools/e2e_install_usb.sh. Every function prints what it did; none asks a question. SP_SUDO (default sudo) runs what
# needs root; the test sets it empty and works on files.
sp_xorriso(){ if command -v xorriso >/dev/null 2>&1; then xorriso "$@"; else nix --extra-experimental-features 'nix-command flakes' shell nixpkgs#xorriso -c xorriso "$@"; fi; }

sp_iso_has(){ sp_xorriso -indev "$1" -find "$2" 2>/dev/null | grep -qF "$2"; }   # <iso> <path in it>
sp_iso_cat(){   # <iso> <path in it>: that file's text (nothing when the image does not carry it)
  local d; d=$(mktemp -d "${TMPDIR:-/tmp}/sp-iso-cat.XXXXXX") || return 1
  sp_xorriso -osirrox on -indev "$1" -extract "$2" "$d/f" >/dev/null 2>&1 && cat "$d/f"
  chmod -R u+w "$d" 2>/dev/null; rm -rf "$d"; }
sp_image_lacks(){   # <iso> <path>…: of these files of the image's flake (/selfprivacy-config/<path>), the ones it does NOT carry, one a line
  local iso="$1" p; shift
  for p in "$@"; do sp_iso_has "$iso" "/selfprivacy-config/$p" || echo "$p"; done; }

sp_remaster_iso(){   # the image from the public repo + this install's public key = the stick's image: the live installer and the
  local in="$1" pub="$2" out="$3" kv maps=()   # installed server trust only that key (backend/nixos/sp-install-key.nix reads
  [ -f "$in" ] && [ -f "$pub" ] || { echo "remaster: missing $in or $pub"; return 1; }   # /iso/sp/authorized_keys). Each further
  shift 3                                                         # name=file goes to /sp/<name> (backend/installer/sp-install.sh)
  maps=(-map "$pub" /sp/authorized_keys)
  for kv in "$@"; do
    [ -f "${kv#*=}" ] || { echo "remaster: missing ${kv#*=}"; return 1; }
    maps+=(-map "${kv#*=}" "/sp/${kv%%=*}")
  done
  rm -f "$out"
  sp_xorriso -indev "$in" -outdev "$out" -boot_image any replay "${maps[@]}" >/dev/null 2>&1 || { echo "remaster: xorriso failed"; return 1; }
  sp_iso_has "$out" /sp/authorized_keys || { echo "remaster: /sp/authorized_keys not in $out"; return 1; }
  for kv in "$@"; do sp_iso_has "$out" "/sp/${kv%%=*}" || { echo "remaster: /sp/${kv%%=*} not in $out"; return 1; }; done
  sp_detail "   installer image with this install's key$( [ $# -gt 0 ] && printf ' and %s' "$(printf '%s ' "$@" | sed 's/=[^ ]*//g; s/ $//; s/ /, /g')" ): $out"
}

sp_detail(){ if [ -n "${SP_RUN_LOG:-}" ]; then printf '[sp-detail] %s\n' "$*"; else printf '%s\n' "$*"; fi; }
sp_good(){ printf '   %s✓%s %s\n' "${C_OK:-}" "${C_0:-}" "$*"; }

sp_never_erase(){   # the serial numbers (and WWNs) of this computer's disks, without the stick's: a stick left in the computer that
  local d c v any                                 # wrote it never offers them. One per line, written as the stick's installer reads
  for d in $(lsblk -dn -o PATH,TYPE 2>/dev/null | awk -v s="$1" '$2 == "disk" && $1 != s { print $1 }'); do   # them (trimmed, no |).
    case "${d##*/}" in zram*|ram*|nbd*|fd*|loop*) continue ;; esac
    any=""
    for c in SERIAL WWN; do
      v=$(lsblk -dn -o "$c" "$d" 2>/dev/null | head -1 | sed 's/^ *//; s/ *$//' | tr -d '|')
      [ -z "$v" ] || { printf '%s\n' "$v"; any=1; }
    done
    [ -n "$any" ] || echo "   note: $d of this computer has no serial number — the stick cannot recognise it: never start THIS computer from the stick" >&2
  done | sort -u
}

sp_system_disks(){   # the disks this computer runs from — through LVM, encryption and RAID down to the disk itself
  local m src
  for m in / /boot /boot/efi /home /nix /var; do
    src=$(findmnt -n -o SOURCE "$m" 2>/dev/null | head -1) || continue
    src=${src%%\[*}; [ -b "$src" ] || continue
    lsblk -sln -o PATH,TYPE "$src" 2>/dev/null | awk '$2 == "disk" { print $1 }'
  done | sort -u
}

sp_disk_ident(){ lsblk -dn -o SERIAL,WWN,SIZE,MODEL "$1" 2>/dev/null | head -1 | tr -s ' '; }   # <disk> → one line that another drive at the same name would not give

sp_wipe_old_block(){   # <stick>: a stick that was written before and never used still holds THAT install's credentials after its image —
  local dev="$1" n b off   # and a bigger old image puts them beyond what the new write covers. Found by the old image's own header.
  [ "$(${SP_SUDO-sudo} dd if="$dev" bs=1 skip=32769 count=5 status=none 2>/dev/null)" = CD001 ] || return 0   # (no installer image on it: nothing of ours)
  n=$(${SP_SUDO-sudo} od -An -tu4 -j 32848 -N4 "$dev" 2>/dev/null | tr -d ' \n') || return 0
  b=$(${SP_SUDO-sudo} od -An -tu2 -j 32896 -N2 "$dev" 2>/dev/null | tr -d ' \n') || return 0
  [[ "$n" =~ ^[0-9]+$ ]] && [[ "$b" =~ ^[0-9]+$ ]] && [ "$n" -gt 0 ] && [ "$b" -gt 0 ] || return 0
  off=$(( (n * b + 1048575) / 1048576 ))
  ${SP_SUDO-sudo} dd if=/dev/zero of="$dev" bs=1M seek="$off" count=65 conv=notrunc,fsync status=none 2>/dev/null || true   # (a stick that ends before it: nothing there)
  sp_good "wiped what an earlier image on this stick may have left after it (MiB $off on)"
}

sp_write_block(){   # ONE block of 1 MiB after the image (the first MiB boundary) — not a file of the image, so the installer can
  local dev="$1" bytes="$2" pub="$3" off fp   # overwrite it. It holds the credentials the server needs to come live (stdin: NAME=value
  off=$(( (bytes + 1048575) / 1048576 ))      # lines; none = an empty stdin). They pass through pipes only — never a file on this
  fp=$(sha256sum < "$pub" | cut -d' ' -f1)    # computer, never a command line. Without this block the stick installs nothing.
  # whatever the stick held before must not be read as a block: zero the installer's whole search window first
  ${SP_SUDO-sudo} dd if=/dev/zero of="$dev" bs=1M seek="$off" count=65 conv=notrunc,fsync status=none 2>/dev/null \
    || { cat >/dev/null; echo "could not write after the image on $dev — is the stick smaller than $(( off + 66 )) MiB?"; return 1; }
  { printf 'SP-SECRETS-V1\nFOR=%s\n' "$fp"; cat; } |   # (conv=sync pads the block with zeros)
    ${SP_SUDO-sudo} dd of="$dev" bs=1M seek="$off" count=1 iflag=fullblock conv=notrunc,sync,fsync status=none 2>/dev/null || { echo "could not write the stick's block to $dev"; return 1; }
  [ "$(${SP_SUDO-sudo} dd if="$dev" bs=1M skip="$off" count=1 status=none 2>/dev/null | head -c 13)" = "SP-SECRETS-V1" ] || { echo "the stick's block did not land on $dev"; return 1; }
  sp_detail "   the stick's block is written after the image (MiB $off): the installer overwrites it once the install is done —"
  sp_detail "   a used stick holds no credential and never installs again"
}

# ── what a run shows: colour and progress ──────────────────────────────────────────────────────────────────────────────────────
sp_show_init(){   # Colour: on a terminal, or when dash says so (SP_COLOR=1 — dash relays this script's lines to its own terminal);
  # never with SP_COLOR=0 or NO_COLOR. The bar: drawn in place when this script itself writes to a terminal.
  local on=""
  case "${SP_COLOR:-}" in
    1) on=1 ;;
    0) ;;
    *) if [ -t 1 ] && [ -z "${NO_COLOR:-}" ] && [ "${TERM:-dumb}" != dumb ]; then on=1; fi ;;
  esac
  if [ -n "$on" ]; then
    C_STEP=$'\033[1;36m'; C_SUB=$'\033[36m'; C_OK=$'\033[1;32m'; C_WARN=$'\033[1;33m'; C_BAD=$'\033[1;31m'; C_B=$'\033[1m'; C_DIM=$'\033[90m'; C_0=$'\033[0m'
  else C_STEP=""; C_SUB=""; C_OK=""; C_WARN=""; C_BAD=""; C_B=""; C_DIM=""; C_0=""; fi
  SP_BAR_TTY=""; if [ -t 1 ] && [ "${TERM:-dumb}" != dumb ]; then SP_BAR_TTY=1; fi
  SP_BAR_OPEN=""; SP_BAR_LAST=""
  SP_COLS=${COLUMNS:-}; [ -n "$SP_COLS" ] || SP_COLS=$(tput cols 2>/dev/null || echo 80)
}

sp_progress(){   # <done> <total> <what…>. Without a terminal: one line per percent (SP_PROGRESS_ALL=1: one per report — dash sets it,
  local d="$1" t="$2" pct fill w what   # so the bar it draws names every part as it comes)
  shift 2; what="$*"
  [ "$t" -gt 0 ] 2>/dev/null || return 0
  [ "$d" -le "$t" ] || d=$t
  pct=$(( d * 100 / t ))
  if [ -n "${SP_BAR_TTY:-}" ]; then
    fill=$(( pct * 24 / 100 )); w=$(( ${SP_COLS:-80} - 50 )); [ "$w" -ge 10 ] || w=10
    printf '\r\033[K   [%s%s%s%s] %3d%%  %d of %d  %s' "${C_OK:-}" "$(printf '%*s' "$fill" '' | tr ' ' '#')" "${C_0:-}" \
      "$(printf '%*s' $(( 24 - fill )) '' | tr ' ' '-')" "$pct" "$d" "$t" "${what:0:w}"
    SP_BAR_OPEN=1
  else
    [ -n "${SP_PROGRESS_ALL:-}" ] || [ "$pct" != "${SP_BAR_LAST:-}" ] || return 0
    SP_BAR_LAST=$pct
    printf '[sp-progress] %d %d %d %s\n' "$pct" "$d" "$t" "$what"
  fi
}

sp_progress_end(){ if [ -n "${SP_BAR_OPEN:-}" ]; then printf '\r\033[K'; SP_BAR_OPEN=""; fi; SP_BAR_LAST=""; }

# The countdown runs beside the wait, in the background, one tick a second: under dash on a terminal (SP_PROGRESS_ALL) as
# "[sp-wait] <seconds left> <seconds at most> <text>" lines, which dash draws in place like the bar; on a terminal of this script's
# own, the line itself; elsewhere (a pipe, a file) nothing — the line said once the wait is over is enough. It stops with the
# script too. (A plain `wait` inside $(…) spins for ever while this runs in the script — bash 5.3: wait for your own children by
# their numbers.)
sp_countdown(){   # <seconds> <text…>
  local max="$1" parent=$$
  shift
  sp_countdown_end
  [ -n "${SP_BAR_TTY:-}${SP_PROGRESS_ALL:-}" ] || return 0
  ( text="$*" t0=$SECONDS
    while kill -0 "$parent" 2>/dev/null; do
      left=$(( max - (SECONDS - t0) )); [ "$left" -gt 0 ] || left=0
      if [ -n "${SP_BAR_TTY:-}" ]; then
        tm="${C_WARN:-}$(( left / 60 )):$(printf '%02d' $(( left % 60 )))${C_0:-}"
        case "$text" in *"{t}"*) printf '\r\033[K   %s' "${text//\{t\}/$tm}" ;; *) printf '\r\033[K   %s %s' "$text" "$tm" ;; esac
      else printf '[sp-wait] %d %d %s\n' "$left" "$max" "$text"; fi
      [ "$left" -gt 0 ] || break
      sleep 1
    done ) </dev/null &
  SP_TICK=$!
}
sp_countdown_end(){
  [ -n "${SP_TICK:-}" ] || return 0
  kill "$SP_TICK" 2>/dev/null || true
  wait "$SP_TICK" 2>/dev/null || true
  SP_TICK=""
  [ -z "${SP_BAR_TTY:-}" ] || printf '\r\033[K'
}

sp_dd_bar(){   # <total bytes> <what…>: dd writes "<bytes> bytes (…) copied, …" again and again on one line (ended by \r); each one
  local total="$1" l n   # becomes a progress report. Its "N+M records in/out" lines say nothing new; any other line (an error) passes.
  shift
  while IFS= read -r l || [ -n "$l" ]; do
    n=${l%% *}
    case "$n" in
      [0-9]*+[0-9]*) ;;
      ''|*[!0-9]*) [ -z "$l" ] || { sp_progress_end; printf '   %s\n' "$l"; } ;;
      *) sp_progress "$n" "$total" "$*" ;;
    esac
  done < <(tr '\r' '\n')
  sp_progress_end
}

sp_dur(){ local s="$1"; if [ "$s" -lt 90 ]; then printf '%ss' "$s"; else printf '%sm%02ds' $(( s / 60 )) $(( s % 60 )); fi; }

sp_domain_look(){   # <domain>: what DNS says of the name the stick installs for — one line; 1 = refuse (an unclaimed DuckDNS name).
  # selfprivacy.box is the placeholder an install line names where the ROUTE gives the server its public name (dash's PLACEHOLDER_DOMAIN:
  # Tailscale, Cloudflare's quick tunnel): never looked up — it is no name of yours, and "does not resolve yet, a typo?" would mislead
  local d="${1,,}"
  if [ "$d" = selfprivacy.box ]; then
    echo "   $1: the placeholder name the server is built with — its public name comes from the route (Tailscale, Cloudflare's quick tunnel)"
  elif getent hosts "$d" >/dev/null 2>&1; then sp_detail "   $1 exists in DNS ✓"
  elif [[ "$d" == *.duckdns.org ]]; then echo "   $1 is unknown to DNS — claim the name at duckdns.org first, or check the spelling"; return 1
  else echo "   warning: $1 does not resolve yet — fine before its records are written, wrong if it is a typo"; fi
}

sp_build_reset(){ B_ANN=0; B_DONE=0; B_SIZE=""; B_CUR=""; B_ON=""; B_T0=$(date +%s); }

sp_build_line(){   # <line>: one line of `nix build -L` (the installer image) as this computer shows it. What nix announces ("this derivation
  # will be built:", "these 12 paths will be fetched (…)") and then starts ("copying path '…'", "building '…'") is ONE progress bar; the
  # build's own log ("nixos-minimal> …": mksquashfs and xorriso, 50 lines and more) goes only into $SP_DETAIL, its newest line riding on the
  # bar; the flake's own source being unpacked says nothing; anything else nix says (a warning, an error) shows as it is. sp_build_reset
  # before the first line, sp_build_end after the last.
  local l="$1" n p
  [ -z "${SP_DETAIL:-}" ] || printf '%s\n' "$l" >> "$SP_DETAIL"
  case "$l" in
    "these "[0-9]*" derivations will be built:") n=${l#these }; B_ANN=$(( B_ANN + ${n%% *} )); return 0 ;;
    "this derivation will be built:") B_ANN=$(( B_ANN + 1 )); return 0 ;;
    "these "[0-9]*" paths will be fetched"*|"this path will be fetched"*)
      case "$l" in these*) n=${l#these }; n=${n%% *} ;; *) n=1 ;; esac
      B_ANN=$(( B_ANN + n ))
      case "$l" in *"("*")"*) B_SIZE=${l#*\(}; B_SIZE=${B_SIZE%%\)*} ;; esac
      return 0 ;;
    "  /nix/store/"*) return 0 ;;   # (the lists under those lines)
    "unpacking '"*"' into the Git cache..."|"copying '"*"' to the store"*) return 0 ;;   # (the flake's own source)
    "copying path '"*|"building '/nix/store/"*)
      [ "$B_ANN" -gt 0 ] || return 0
      if [ -z "$B_ON" ]; then B_ON=1; sp_progress_end; printf '   %s%s parts to fetch and build%s\n' "${SP_RUN_LOG:+building the installer image: }" "$B_ANN" "${B_SIZE:+ ($B_SIZE)}"; fi
      B_DONE=$(( B_DONE + 1 ))
      p=${l#*\'}; p=${p%%\'*}; p=${p##*/}; p=${p#*-}; p=${p%.drv}
      case "$l" in building*) B_CUR="building $p" ;; *) B_CUR="fetching $p" ;; esac
      sp_progress $(( B_DONE - 1 )) "$B_ANN" "$B_CUR"   # (a part is done when the next one starts, or at the end)
      return 0 ;;
  esac
  if [[ "$l" =~ ^[A-Za-z0-9][A-Za-z0-9._+-]*\>(\ |$) ]]; then   # the build's own log, "<name>> <text>"
    n=${l#*>}; n=${n#"${n%%[![:space:]]*}"}
    if [ -n "$n" ] && [ -n "$B_ON" ]; then sp_progress $(( B_DONE - 1 )) "$B_ANN" "$B_CUR: $n"; fi
    return 0
  fi
  sp_progress_end; printf '   %s\n' "$l"
}

sp_build_end(){   # after the last line of `nix build`: the bar gives way to one line that says what it took
  sp_progress_end
  if [ -n "${B_ON:-}" ]; then
    sp_progress "$B_ANN" "$B_ANN" "${B_CUR:-}"; sp_progress_end
    if [ -n "${SP_RUN_LOG:-}" ]; then sp_good "the installer image: $B_ANN parts fetched and built in $(sp_dur $(( $(date +%s) - B_T0 )))"
    else printf '   %s%s parts fetched and built in %s%s\n' "${C_OK:-}" "$B_ANN" "$(sp_dur $(( $(date +%s) - B_T0 )))" "${C_0:-}"; fi
  else sp_detail "   nothing to fetch or build: this image was made before"; fi
}

sp_stick_reset(){ F_ON=""; F_BUILD=0; F_FETCH=0; F_DONE=0; F_SIZE=""; F_TOLD=""; F_T0=0; F_LAST=""; }

sp_stick_line(){   # <line>: one line of what the stick prints while it installs (`sp-install follow`), as this computer shows it.
  # nixos-install first says what it will do — "these 276 derivations will be built:", "these 698 paths will be fetched (…)", each
  # with its list — and then prints one line per part ("copying path '…'", "building '…'"): a thousand lines and more. Here that is
  # ONE progress bar (parts done of parts announced); every other line shows as it is, the stick's steps in colour. Nothing is lost:
  # every line goes into $SP_DETAIL — or, under dash (req 216), each line the screen does not show goes into the run's log.
  # req 216: the stick marks its notes "~ " (and nixos-install's own lines: the screen shows the bar and the stick's ✓), a heading
  # "## ", and reports a countdown of its own as "[sp-progress] …" (it redraws here, as a bar).
  local l="$1" n p c="" q="" pct t what
  : "${pct:=}"
  [ -z "${SP_DETAIL:-}" ] || printf '%s\n' "$l" >> "$SP_DETAIL"
  case "$l" in "~ "*|"~") l=${l#"~"}; l=${l#" "}; q=1 ;; esac
  case "$l" in
    "[sp-progress] "*)
      read -r pct p t what <<< "${l#"[sp-progress] "}"
      sp_progress "${p:-0}" "${t:-0}" "$what"; return 0 ;;
    "these "[0-9]*" derivations will be built:") sp_stick_keep "$l"; n=${l#these }; F_BUILD=$(( F_BUILD + ${n%% *} )); F_ON=1; return 0 ;;
    "this derivation will be built:") sp_stick_keep "$l"; F_BUILD=$(( F_BUILD + 1 )); F_ON=1; return 0 ;;
    "these "[0-9]*" paths will be fetched"*|"this path will be fetched"*)
      sp_stick_keep "$l"
      case "$l" in these*) n=${l#these }; n=${n%% *} ;; *) n=1 ;; esac
      F_FETCH=$(( F_FETCH + n )); F_ON=1
      case "$l" in *"("*")"*) F_SIZE=${l#*\(}; F_SIZE=${F_SIZE%%\)*} ;; esac
      return 0 ;;
    "  /nix/store/"*) sp_stick_keep "$l"; return 0 ;;   # the lists under those lines
    "building the flake in "*) sp_stick_keep "$l"; q=""; l="reading the configuration and working out what this server needs (minutes without news are normal) ..." ;;
    "copying path '"*|"building '/nix/store/"*)
      sp_stick_keep "$l"
      [ -n "$F_ON" ] || return 0   # (before anything is announced: the configuration's own sources)
      if [ -z "$F_TOLD" ]; then
        F_TOLD=1; F_T0=$(date +%s)
        p=""; [ "$F_BUILD" = 0 ] || p="$F_BUILD parts to build"
        [ "$F_FETCH" = 0 ] || p="${p:+$p, }$F_FETCH to fetch${F_SIZE:+ ($F_SIZE)}"
        sp_progress_end; sp_detail "   $p"
      fi
      F_DONE=$(( F_DONE + 1 ))
      p=${l#*\'}; p=${p%%\'*}; p=${p##*/}; p=${p#*-}; p=${p%.drv}
      case "$l" in building*) F_LAST="building $p" ;; *"' from '"*) F_LAST="downloading $p" ;; *) F_LAST="copying $p" ;; esac
      sp_progress "$F_DONE" $(( F_BUILD + F_FETCH )) "$F_LAST"
      return 0 ;;
  esac
  sp_progress_end
  if [ -n "$F_TOLD" ]; then   # the fetching and building is over: at the stick's next step, or once every announced part has come
    n=""; case "$l" in "-- "*|"== "*|"## "*|*"✓ "*|"installing the boot loader"*|"setting up /etc"*|"installation finished"*) n=1 ;; esac
    if [ -n "$n" ] || [ "$F_DONE" -ge $(( F_BUILD + F_FETCH )) ]; then
      if [ -n "${SP_RUN_LOG:-}" ]; then sp_detail "   $F_DONE parts fetched and built in $(sp_dur $(( $(date +%s) - F_T0 )))"
      else printf '   %s%s parts fetched and built in %s%s\n' "${C_OK:-}" "$F_DONE" "$(sp_dur $(( $(date +%s) - F_T0 )))" "${C_0:-}"; fi
      sp_stick_reset
    fi
  elif [ -n "$F_ON" ]; then case "$l" in "-- "*|"== "*|"## "*) sp_stick_reset ;; esac   # (announced, and nothing came)
  fi
  if [ -n "$q" ]; then sp_detail "   $l"; return 0; fi
  case "$l" in
    "## "*) printf '\n%s== %s ==%s\n' "${C_STEP:-}" "${l#"## "}" "${C_0:-}"; return 0 ;;
    "== countdown:"*"SWITCH THIS COMPUTER OFF NOW"*)   # (what stops it, red)
      printf '   %s%s%s%s%s\n' "${C_WARN:-}" "${l%%SWITCH THIS COMPUTER OFF NOW*}" "${C_BAD:-}" "SWITCH THIS COMPUTER OFF NOW${l#*SWITCH THIS COMPUTER OFF NOW}" "${C_0:-}"
      return 0 ;;
    "== remove-stick: "*|"== wifi: "*) printf '   %s>>> %s%s\n' "${C_BAD:-}" "${l#== *: }" "${C_0:-}"; return 0 ;;   # (what YOU do now)
    ">>> "*) c=${C_OK:-} ;;
    "== countdown:"*|"== choose:"*|"== pull-stick:"*) c=${C_WARN:-} ;;
    "== installed:"*|"✓ "*) c=${C_OK:-} ;;
    "== failed:"*) c=${C_BAD:-} ;;
    "== "*) c=${C_B:-} ;;
    "-- "*) c=${C_SUB:-} ;;
    *"✓ "*) l=${l/✓/${C_OK:-}✓${C_0:-}} ;;
  esac
  printf '   %s%s%s\n' "$c" "$l" "${c:+${C_0:-}}"
}

sp_stick_keep(){ [ -z "${SP_RUN_LOG:-}" ] || printf '[sp-detail] %s\n' "   $1"; }   # (a line of the stick the screen does not show: for dash's run log)

sp_holders(){   # <mount point>: the programs that have something of it open, as this user sees them — "nautilus (pid 1234), bash (pid 99)"
  lsof +f -- "$1" 2>/dev/null | awk 'NR > 1 { print $1 " (pid " $2 ")" }' | sort -u | paste -sd, - | sed 's/,/, /g'
}

sp_unmount_all(){   # a stick that is opened on this computer has mounted partitions; dd needs them unmounted. A program that has the
  # stick open keeps it "busy" — a file manager's window showing it is enough, and no unmount of ours makes that window let go (tried
  # 2026-12-04 with GNOME Files 50: `gio mount -u` answers "one or more programs are preventing the unmount"). Forcing it would only
  # hide the stick's folder while its filesystem lives on and may still write over the new image. So: try the desktop's unmount, then
  # udisks, then (only if nothing of the user's holds it) root; what still holds on is named and waited for — the run goes on by itself
  # once the stick is free, and does not fail over an open window.
  local disk="$1" p t who told i
  for p in $(findmnt -rn -o SOURCE 2>/dev/null | grep -E "^${disk}(p?[0-9]+)?$" | sort -u); do
    told=""; i=0; who=""
    while :; do
      t=$(findmnt -n -o TARGET -S "$p" 2>/dev/null | head -1); [ -n "$t" ] || break
      if command -v gio >/dev/null 2>&1; then timeout 30 gio mount -u "$t" </dev/null >/dev/null 2>&1 || true; fi
      findmnt -n -S "$p" >/dev/null 2>&1 || break
      udisksctl unmount -b "$p" >/dev/null 2>&1 || true
      findmnt -n -S "$p" >/dev/null 2>&1 || break
      who=$(sp_holders "$t")
      if [ -z "$who" ]; then   # nothing of yours has it open: then it takes root
        ${SP_SUDO-sudo} umount "$p" 2>/dev/null || true
        findmnt -n -S "$p" >/dev/null 2>&1 || break
      fi
      if [ -z "$told" ]; then told=1
        echo "   $p is opened at $t and still in use${who:+ — by: $who}."
        case "$who" in
          *nautilus*|*nemo*|*[Tt]hunar*|*dolphin*|*caja*|*pcmanfm*)   # (what YOU have to do: red, when colours are on)
            echo "   ${C_BAD:-}Your file manager shows the stick in a window: close that window (or that tab), or click on another folder in it.${C_BAD:+${C_0:-}}" ;;
          *) echo "   ${C_BAD:-}Close what has it open: a file-manager window that shows the stick, a terminal standing in its folder, a file of it in a program.${C_BAD:+${C_0:-}}" ;;
        esac
        echo "   Leave the stick in. This run goes on by itself once it is free (Ctrl-C stops it; nothing is erased yet) ..."
      fi
      i=$((i + 1))
      [ "$i" -lt "${SP_UNMOUNT_TRIES:-150}" ] || { echo "could not unmount $p — still in use${who:+ by $who}. Nothing erased."; return 1; }
      sleep "${SP_UNMOUNT_PAUSE:-2}"
    done
    sp_good "unmounted $p"
  done
}

sp_verify_written(){   # after dd: the first <image size> bytes of the stick are the image
  local iso="$1" dev="$2" n
  n=$(stat -c %s "$iso")
  if ${SP_SUDO-sudo} cmp -n "$n" "$iso" "$dev" >/dev/null 2>&1; then sp_good "verified: $dev holds the image byte for byte ($n bytes)"; return 0; fi
  echo "VERIFY FAILED: $dev does not hold $iso — do not boot from it"; return 1
}

sp_sweep_by_key(){   # one look: the host that accepts this install's key and is what is wanted → "IP MAC" (MAC "?" when unknown)
  local key="$1" want="${2:-any}" first="${3:-}" remote p n hit pids   # live: the installer the stick started (it carries /iso/sp);
  case "$want" in                                                  # installed: the server that installer made (/etc/sp-installed)
    live) remote='test -e /iso/sp/authorized_keys' ;;
    installed) remote='test -e /etc/sp-installed && ! test -e /iso/sp' ;;
    *) remote=true ;;
  esac
  # every try is cut off after 15 s: an installer whose stick was just pulled still takes the connection, and then answers nothing
  if [ -n "$first" ] && timeout 15 ssh -n -i "$key" -o IdentitiesOnly=yes -o BatchMode=yes -o ConnectTimeout=3 -o ServerAliveInterval=3 -o ServerAliveCountMax=2 -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o LogLevel=ERROR "root@$first" "$remote" >/dev/null 2>&1; then
    echo "$first $(eval "${SP_NEIGH_CMD:-ip neigh}" 2>/dev/null | awk -v i="$first" '$1==i && $4=="lladdr"{print $5; f=1; exit} END{if(!f) print "?"}')"; return 0
  fi
  if [ "${SP_SWEEP:-1}" = 1 ]; then   # sweep every local /24 so the neighbours are known (SP_SWEEP_NETS: the test names its own, like "192.0.2")
    for p in ${SP_SWEEP_NETS:-$(ip -4 -o addr show scope global 2>/dev/null | awk '{print $4}' | awk -F/ '{print $1}' | awk -F. '/^10\.|^192\.168\.|^172\./{print $1"."$2"."$3}' | sort -u)}; do
      pids=()   # (its own pings by number: a plain `wait` in $(…) spins while the script has a job of its own — sp_countdown)
      for n in $(seq 1 254); do ping -c1 -W1 "$p.$n" >/dev/null 2>&1 & pids+=($!); done; wait "${pids[@]}" 2>/dev/null || true
    done
  fi
  hit=$(eval "${SP_NEIGH_CMD:-ip neigh}" 2>/dev/null | awk '$4=="lladdr"{print $1" "$5}' | sort -u |
    SP_REMOTE="$remote" xargs -r -P 32 -n 2 sh -c 'timeout 15 ssh -n -i "$0" -o IdentitiesOnly=yes -o BatchMode=yes -o ConnectTimeout=3 -o ServerAliveInterval=3 -o ServerAliveCountMax=2 -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o LogLevel=ERROR "root@$1" "$SP_REMOTE" >/dev/null 2>&1 && echo "$1 $2"' "$key" 2>/dev/null | head -1)
  [ -n "$hit" ] && { echo "$hit"; return 0; }
  return 1
}

sp_discover_by_key(){   # the server is the ONE host on the LAN that accepts this install's key (nothing else has it): look until it
  local key="$1" secs="${2:-600}" want="${3:-any}" first="${4:-}" t0 hit   # is there; "IP MAC" on stdout
  t0=$(date +%s)
  while :; do
    if hit=$(sp_sweep_by_key "$key" "$want" "$first"); then echo "$hit"; return 0; fi
    [ $(( $(date +%s) - t0 )) -ge "$secs" ] && return 1
    sleep 5
  done
}

sp_pins_from_flake(){   # the build identity for the stamp: the lock of the flake the image came from — a git URL (nix flake metadata
  local f="${1%%#*}"      # needs no checkout) or a directory's flake.lock
  if [ -d "$f" ] && [ -f "$f/flake.lock" ]; then
    python3 - "$f" <<'PY'
import json, sys
f = sys.argv[1]; n = json.load(open(f + "/flake.lock")).get("nodes", {})
print(json.dumps({"flake": f, "revision": "", "pins": {k: (n.get(k, {}).get("locked") or {}).get("rev", "unknown") for k in ("selfprivacy-api", "nixpkgs")}}))
PY
  else
    nix --extra-experimental-features 'nix-command flakes' flake metadata --json "$f" 2>/dev/null | python3 -c '
import json, sys
m = json.load(sys.stdin); n = m.get("locks", {}).get("nodes", {})
print(json.dumps({"flake": m.get("resolvedUrl") or m.get("url", ""), "revision": m.get("revision", ""), "pins": {k: (n.get(k, {}).get("locked") or {}).get("rev", "unknown") for k in ("selfprivacy-api", "nixpkgs")}}))'
  fi
}
