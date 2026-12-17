# The install line over the network (dev-dashboard verify item 58): the LAN-cable and wifi lines start the stick's installer on the
# server over the network instead of from a stick — the backend's packages.netboot, served by tools/netboot_serve.py — and from
# then on are the stick's chain (tools/e2e_install_usb.sh: the disk, the install, the server on your network, the checks).
# Sourced by that chain after install_lib.sh. What differs from a stick:
#   the image      packages.netboot of the public repo (the kernel, the installer as its initrd, iPXE), not the ISO; its
#                  selfprivacy-config/ is the configuration it installs (looked at as the ISO's is, before anything starts)
#   the key        on the kernel command line, put there by the boot script this computer serves (a fresh one, as for a stick)
#   /sp + block    not on a stick: copied over SSH into the installer's /iso/sp once it has been found — the credentials in its
#                  memory only (/iso/sp/block, the stick's block as a file), through the SSH connection, never a file here
#   the start      sp-autoinstall is started by this chain once /iso/sp is complete; until then the installer erases nothing
#   afterwards     no stick to take out: the boot server stops (everything it set on this computer put back), and on the cable
#                  method you move the server's cable from this computer into your router (or out, for wifi only)

NETBOOT_FLAKE=${NETBOOT_FLAKE:-github:selfprivacy-over-alternative-nets/Manager-Ubuntu-SelfPrivacy-over-alternative-nets?dir=backend#packages.x86_64-linux.netboot}

sp_nb_has(){ [ -e "$1/${2#/}" ]; }                               # <netboot dir> </selfprivacy-config/…>: the image carries it
sp_nb_cat(){ cat "$1/${2#/}" 2>/dev/null || true; }             # <netboot dir> </selfprivacy-config/…>: that file's text
sp_nb_lacks(){ local nb="$1" p; shift; for p in "$@"; do sp_nb_has "$nb" "/selfprivacy-config/$p" || echo "$p"; done; }

sp_netboot_build(){   # → $NB: the network installer, built/fetched from $NETBOOT_FLAKE (one progress bar; its build log in a file)
  local log _rc=1 _l
  mkdir -p "$CACHE/image-logs"; log="$CACHE/image-logs/$(date +%Y%m%d-%H%M%S)-netboot.log"; ( umask 077; : > "$log" )
  ls -1t "$CACHE/image-logs"/*.log 2>/dev/null | tail -n +11 | while IFS= read -r _old; do rm -f "$_old"; done
  SP_DETAIL=$log; sp_build_reset
  while IFS= read -r _l; do case "$_l" in "__sp_build_rc="*) _rc=${_l#*=} ;; *) sp_build_line "$_l" ;; esac
  done < <(nix build -L "$NETBOOT_FLAKE" --out-link "$CACHE/netboot" 2>&1 && echo "__sp_build_rc=0" || echo "__sp_build_rc=$?")
  SP_DETAIL=""
  if [ "$_rc" != 0 ]; then
    sp_progress_end
    if grep -q "does not provide attribute.*netboot" "$log"; then
      echo "   $NETBOOT_FLAKE has no network installer (packages.netboot): its backend is older than this dev-dashboard."
      echo "   Nothing was started. (A USB stick works with it: --to-usb <path>.)"
    else
      echo "   ${C_BAD:-}the network installer could not be built${C_BAD:+${C_0:-}} — the last lines of its log ($log):"
      tail -n 30 "$log" | sed 's/^/     /'
    fi
    return 1
  fi
  sp_build_end
  NB=$(readlink -f "$CACHE/netboot")
  local f; for f in bzImage initrd ipxe.efi undionly.kpxe cmdline dnsmasq selfprivacy-config; do
    [ -e "$NB/$f" ] || { echo "   the network installer $NB has no $f — not the backend's packages.netboot"; return 1; }
  done
  sp_detail "   the network installer: $NB ($(( $(stat -Lc %s "$NB/initrd") / 1048576 )) MiB, loaded into the server's memory)"
}

sp_nb_alive(){ [ -n "${NB_PID:-}" ] && [ -e "/proc/$NB_PID" ]; }   # the boot server still runs (/proc, not kill -0: under sudo it is root's)

sp_netboot_start(){   # <cable|router> <this computer's port> <pubkey>: the boot server, as root (sudo once) → $NB_RUN, $NB_ADDR
  local mode="$1" iface="$2" pub="$3" i l sud=()
  NB_RUN=$(mktemp -d "$CACHE/netboot-run.XXXXXX"); : > "$NB_RUN/events"
  if [ "${SP_SUDO-sudo}" = sudo ] && ! sudo -n true 2>/dev/null; then
    sudo -v -p "   [sudo] your password, to start the server over the network ($iface): " \
      || { echo "no password given — nothing started, nothing changed on this computer."; return 1; }
  fi
  if [ "${SP_SUDO-sudo}" = sudo ]; then sud=(sudo -n); elif [ -n "${SP_SUDO:-}" ]; then read -r -a sud <<< "$SP_SUDO"; fi   # (a test: SP_SUDO="")
  "${sud[@]}" python3 "$HERE/netboot_serve.py" --mode "$mode" --iface "$iface" --files "$NB" --pubkey "$pub" \
    --run-dir "$NB_RUN" --dnsmasq "$NB/dnsmasq" --watch-pid "$$" ${SP_NB_APPEND:+--append "$SP_NB_APPEND"} > "$NB_RUN/out" 2>&1 &
  NB_PID=$!
  for i in $(seq 1 60); do
    l=$(grep -m1 -E '^(ready|error) ' "$NB_RUN/events" 2>/dev/null || true)
    case "$l" in
      ready*) NB_ADDR=${l#*addr=}; NB_ADDR=${NB_ADDR%% *}
              sp_detail "   this computer answers the network boot on $iface ($l)"; return 0 ;;
      error*) echo "   the network boot could not start: ${l#error }"; return 1 ;;
    esac
    sp_nb_alive || { echo "   the network boot could not start:"; sed 's/^/     /' "$NB_RUN/out"; return 1; }
    sleep 0.5
  done
  echo "   the network boot did not say it is ready within 30 s (its lines: $NB_RUN/out)"; return 1
}

sp_netboot_wait(){   # <seconds>: until a computer has loaded the installer completely → NB_IP, NB_MAC; its loading as a progress bar
  local secs="$1" t0 n=0 l ip told=""
  t0=$(date +%s)
  while :; do
    while IFS= read -r l; do
      n=$((n + 1))
      case "$l" in
        dhcp\ *) sp_detail "   $l" ;;
        tftp\ *) sp_detail "   $l"; [ -n "$told" ] || { told=1; good "   a computer starts from the network: ${l#tftp ip=}"; } ;;
        progress\ *) set -- ${l#progress }; sp_progress "${2#done=}" "${3#total=}" "the installer, into the server's memory (${1#ip=})" ;;
        loaded\ *) sp_progress_end; ip=${l#loaded ip=}; NB_IP=${ip%% *}; NB_MAC=${l##*mac=}; return 0 ;;
        other\ *) sp_progress_end; echo "   another computer (${l#other ip=}) started from the network too — it is sent back to its own disk" ;;
        warn\ *) sp_detail "   (network boot: ${l#warn })" ;;
        error\ *) sp_progress_end; echo "   the network boot stopped: ${l#error }"; return 1 ;;
      esac
    done < <(tail -n +$((n + 1)) "$NB_RUN/events")
    sp_nb_alive || { sp_progress_end; echo "   the network boot ended by itself (its lines: $NB_RUN/out)"; return 1; }
    [ $(( $(date +%s) - t0 )) -lt "$secs" ] || { sp_progress_end; return 1; }
    sleep 1
  done
}

sp_netboot_hand_over(){   # <ip> <dir with /sp's files> <pubkey>, the credentials on stdin (NAME=value lines): what the stick would
  local ip="$1" spd="$2" pub="$3" fp       # carry → the installer's /iso/sp, then it starts
  fp=$(sha256sum < "$pub" | cut -d' ' -f1)
  # every boot from now on goes to the computer's own disk: the installer was found
  : > "$NB_RUN/booted"
  tar -C "$spd" -cf - . < /dev/null | timeout 60 ssh $SSHO -o BatchMode=yes "root@$ip" 'umask 077 && install -d -m 700 /iso/sp && tar -C /iso/sp -xf - --no-same-owner' \
    || { echo "   could not copy what the install needs to the installer at $ip"; return 1; }
  # the credentials: from this run's memory through SSH into the installer's memory — the stick's block, as a file there
  { printf 'SP-SECRETS-V1\nFOR=%s\n' "$fp"; cat; } | timeout 60 ssh $SSHO -o BatchMode=yes "root@$ip" 'umask 077 && cat > /iso/sp/block.new && mv /iso/sp/block.new /iso/sp/block' \
    || { echo "   could not hand the credentials to the installer at $ip"; return 1; }
  timeout 60 ssh -n $SSHO -o BatchMode=yes "root@$ip" 'systemctl start --no-block sp-autoinstall && systemctl restart getty@tty1' \
    || { echo "   the installer at $ip did not start"; return 1; }
  sp_detail "   the installer at $ip has what the install needs (/iso/sp: $(ls "$spd" | tr '\n' ' ')+ the credentials in its memory) and starts"
}

sp_netboot_stop(){   # the boot server ends; everything it set on this computer is put back (it says so, or what it could not)
  local i
  [ -n "${NB_RUN:-}" ] && [ -d "$NB_RUN" ] || return 0
  if ! [ -s "$NB_RUN/events" ] && ! sp_nb_alive; then   # it never ran (no sudo password, a refusal): it changed nothing
    sp_detail "   the network boot never started: nothing on this computer was changed"; NB_RUN_DONE=$NB_RUN; NB_RUN=""; return 0
  fi
  : > "$NB_RUN/stop"
  for i in $(seq 1 60); do grep -qx stopped "$NB_RUN/events" 2>/dev/null && break; sleep 0.5; done
  if grep -q '^error could not put back' "$NB_RUN/events" 2>/dev/null; then
    printf '%s   %s%s\n' "${C_BAD:-}" "$(grep -m1 '^error could not put back' "$NB_RUN/events" | sed 's/^error //')" "${C_0:-}"
    echo "   (restarting this computer puts all of it back too: nothing of it was saved)"
  elif grep -qx stopped "$NB_RUN/events" 2>/dev/null; then
    sp_detail "   the network boot stopped; this computer is as it was"
  else
    echo "   the network boot did not say it stopped (its lines: $NB_RUN/out) — restarting this computer puts everything back"
  fi
  NB_RUN_DONE=$NB_RUN; NB_RUN=""
}
