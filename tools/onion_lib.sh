# onion_lib.sh — the second way in, Tor (req 209): what the install line (tools/e2e_install_usb.sh, its last step) and the onion
# route (tools/add-cloudflare.sh --method none, `./dash run reach.onion`) share. An installed server is also an onion service unless it
# was installed with --no-tor (req 214: "tor": {"enable": false} in its userdata.json; the app's Server ▸ Settings switches it on and
# off): our fork of selfprivacy-nixos-config (tor/tor.nix) makes its key and address when Tor first starts, in
# /var/lib/tor/onion/selfprivacy-api (a server installed before req 214: /var/lib/tor/hidden_service, by the backend's sp-onion.nix).
# The caller defines `box` (a command on the server over SSH), and KEY and IP (the server's address on your network).
#
#   sp_onion_way [step]     the server's onion address: looked at on the server (Tor runs, the address is there, the onion's web server
#                           answers for it), then through Tor from this computer (/api/version, and the API's token accepted and a
#                           request without it refused: tools/verify_install_native_ethernet.py --transport onion). The address shows
#                           only shortened (sp_onion_short); last comes "[dash-app] onion=<address> ip=<IP> key=<KEY>", which dash
#                           takes out of the run's output and shows only with the app's commands at the end of the run — never
#                           recorded (without dash, SP_APP_AT_END unset: the app's commands for the onion, here). 0 = it answers through Tor; 1 = it does not (the server's Tor or the onion is not right);
#                           3 = not checked from here (no Tor on this computer, or this network keeps Tor out) — the address is still named;
#                           4 = Tor is off on this server (req 214: --no-tor, or switched off in the app) — nothing to look at
#   sp_tor_here             a Tor client on this computer at 127.0.0.1:9050 — the port the SelfPrivacy app uses — that really gets into the
#                           Tor network: the one running, else one started for you (no sudo; its files in ~/.cache/dash-tor; it keeps
#                           running for the app). 0 = it works; 1 = no Tor on this computer; 2 = Tor here does not get into the Tor network
#   sp_onion_wait <addr> <seconds>   until the onion answers /api/version through it (a new address is published in the Tor network
#                           within a few minutes); 1 = it did not in that time
#   sp_onion_short <addr>   the address as a run's log shows it: its first 8 and last 6 letters, as dash's published records do
#   sp_tor_setting          what the server's userdata.json says: on | off (req 214); on for a server from before req 214 (no key)
#
# req 217: what sp_onion_way shows is two checks — "<step>.a Verify this device runs Tor" (Pass, or orange: not checked from here and
# why), then "<step>.b Verify the server runs Tor" (Pass — through Tor from this computer; or, not checked from here, orange: according
# to the server's own output). The details (the address's note, the onion's own checks) go into dash's run log (sp_detail).
#
# For the tests: SP_TOR_SOCKS (the Tor client's address here; the app's is 127.0.0.1:9050), SP_TOR_DATA (the folder of a Tor started
# here), SP_TOR_BOOT (seconds it may take to get in, 150), SP_ONION_LOOK (looks at the server for its address, 3 s apart: 40),
# SP_ONION_WAIT (seconds the onion may take to answer through Tor, 600).

declare -F token_cmd >/dev/null || . "$(dirname "${BASH_SOURCE[0]}")/net_lib.sh"   # token_cmd: the token read over SSH, never its value

SP_ONION_DIR=/var/lib/tor/onion/selfprivacy-api   # the API's onion (req 214); /var/lib/tor/hidden_service before it
SP_ONION_DIR_OLD=/var/lib/tor/hidden_service
SP_TOR_SOCKS=${SP_TOR_SOCKS:-127.0.0.1:9050}

declare -F sp_detail >/dev/null || sp_detail(){ if [ -n "${SP_RUN_LOG:-}" ]; then printf '[sp-detail] %s\n' "$*"; else printf '%s\n' "$*"; fi; }   # (tools/install_lib.sh's, when it is not read)
sp_onion_ok(){ printf '      %s✓%s %s\n' "${C_OK-${G-}}" "${C_0-${X-}}" "$*"; }      # req 217: a check of the second way in that passed
sp_onion_warn(){ printf '      %s%s%s\n' "${C_WARN-${Y-}}" "$*" "${C_0-${X-}}"; }     # … and one that could not be made from here (orange)

declare -F sp_countdown >/dev/null || { sp_countdown(){ :; }; sp_countdown_end(){ :; }; }   # (tools/install_lib.sh's: the time left, on the line)

sp_onion_short(){ local o=${1%.onion}; printf '%s…%s.onion' "${o:0:8}" "${o: -6}"; }

sp_tor_port_open(){ (exec 3<>"/dev/tcp/${SP_TOR_SOCKS%:*}/${SP_TOR_SOCKS##*:}") 2>/dev/null; }

sp_tor_works(){   # a fetch through the proxy: a port that listens is not yet a Tor that gets anywhere (dash's req 189)
  local u
  for u in https://check.torproject.org/ https://www.wikipedia.org/; do
    case "$(curl -s -o /dev/null -w '%{http_code}' --max-time 20 --socks5-hostname "$SP_TOR_SOCKS" "$u" 2>/dev/null)" in 200|301|302) return 0 ;; esac
  done
  return 1
}

sp_tor_here(){
  local d="${SP_TOR_DATA:-$HOME/.cache/dash-tor}" t0
  if ! sp_tor_port_open; then
    command -v tor >/dev/null 2>&1 || return 1
    mkdir -p "$d" && chmod 700 "$d"
    setsid tor --SocksPort "${SP_TOR_SOCKS##*:}" --DataDirectory "$d" --Log "notice file $d/tor.log" </dev/null >/dev/null 2>&1 &
    SP_TOR_STARTED=1   # (said by the caller, under its line — its countdown is on that line meanwhile)
    for _ in $(seq 1 15); do sleep 2; sp_tor_port_open && break; done
    sp_tor_port_open || return 2
  fi
  t0=$SECONDS
  while :; do
    sp_tor_works && return 0
    [ $(( SECONDS - t0 )) -lt "${SP_TOR_BOOT:-150}" ] || return 2
    sleep 5
  done
}

sp_onion_wait(){   # <address> <seconds>
  local o=$1 secs=$2 t0=$SECONDS n=0
  while :; do
    [ "$(curl -s -o /dev/null -w '%{http_code}' --max-time 30 --socks5-hostname "$SP_TOR_SOCKS" -k "https://$o/api/version" 2>/dev/null)" = 200 ] && return 0
    [ $(( SECONDS - t0 )) -lt "$secs" ] || return 1
    n=$(( n + 1 )); [ $(( n % 6 )) != 0 ] || sp_detail "      … not yet ($(( SECONDS - t0 )) s): a new onion address takes a few minutes to appear in the Tor network"
    sleep 5
  done
}

sp_tor_setting(){
  case "$(box 'jq -r "if has(\"tor\") then .tor.enable else \"none\" end" /etc/nixos/userdata.json' 2>/dev/null | tr -d '[:space:]')" in
    false) echo off ;;
    *) echo on ;;
  esac
}

sp_onion_way(){
  local o="" k="${KEY/#$HOME/\~}" rc tok out unit=selfprivacy-onion-selfprivacy-api sa="${1:+$1.a }" sb="${1:+$1.b }"
  if [ "$(sp_tor_setting)" = off ]; then
    echo "   Tor is off on this server (installed with --no-tor, or switched off in the app): it has no second way in."
    echo "   To switch it on: the app's Server ▸ Settings ▸ Onion service (Tor) — the server then makes its onion address (a minute)."
    return 4
  fi
  for _ in $(seq 1 "${SP_ONION_LOOK:-40}"); do
    o=$(box "cat $SP_ONION_DIR/hostname 2>/dev/null || cat $SP_ONION_DIR_OLD/hostname" 2>/dev/null | tr -d '[:space:]')
    [[ "$o" =~ ^[a-z2-7]{56}\.onion$ ]] && break
    o=""; sleep 3
  done
  box "test -e /etc/systemd/system/$unit.service" 2>/dev/null || unit=selfprivacy-onion-cert   # a server from before req 214
  if [ -z "$o" ]; then
    if ! box "systemctl cat tor.service >/dev/null 2>&1 && test -e /etc/systemd/system/$unit.service" 2>/dev/null; then
      echo "   this server has no second way in: it was installed from an image made before it (no Tor on it) — write a stick again"
    else
      echo "   the server's Tor has made no onion address — what it says: ssh -i $k root@$IP journalctl -u tor -n 30"
    fi
    return 1
  fi
  if ! box "systemctl is-active --quiet tor && curl -sfk --connect-to ::127.0.0.1:7443 https://$o/api/version >/dev/null" 2>/dev/null; then
    echo "   the server has an onion address, but its Tor or the onion's web server does not run — ssh -i $k root@$IP systemctl status tor nginx $unit"
    return 1
  fi
  sp_detail "   the server's onion address: $(sp_onion_short "$o") (made on the server: the same after every restart; a new install makes a new one)"
  sp_detail "   on the server: Tor runs, and the onion's web server answers for that address"
  # req 216: each wait counted down on its own line ("10.a Verify this device runs Tor 2:41:"), which stays as it is said here after it
  SP_TOR_STARTED=""
  sp_countdown $(( 30 + ${SP_TOR_BOOT:-150} )) "${sa}Verify this device runs Tor {t}:"
  sp_tor_here; rc=$?
  sp_countdown_end
  echo "   ${sa}Verify this device runs Tor:"
  [ -z "$SP_TOR_STARTED" ] || { echo "      started Tor on this computer for you (no sudo; it keeps running for the app)"; sp_detail "      (as you; its files in ~/.cache/dash-tor)"; }
  case "$rc" in
    0) sp_onion_ok "Pass" ;;
    1) sp_onion_warn "NOT checked from this computer: it has no Tor (sudo apt install tor — the app needs it here too, to use this way in)" ;;
    *) sp_onion_warn "NOT checked from this computer: its Tor does not get into the Tor network (does this network keep Tor out?)" ;;
  esac
  if [ "$rc" = 0 ]; then
    sp_detail "      through Tor from this computer (a new address takes a few minutes to be published) …"
    sp_countdown "${SP_ONION_WAIT:-600}" "${sb}Verify the server runs Tor {t}:"
    sp_onion_wait "$o" "${SP_ONION_WAIT:-600}" && rc=0 || rc=$?
    sp_countdown_end
    echo "   ${sb}Verify the server runs Tor:"
    if [ "$rc" != 0 ]; then
      echo "      the onion did not answer through Tor within $(( ${SP_ONION_WAIT:-600} / 60 )) min — the server's Tor: ssh -i $k root@$IP journalctl -u tor -n 30"
      rc=1
    else
      tok=$(box 'jq -r .api.token /etc/selfprivacy/secrets.json' 2>/dev/null)
      out=$(SP_API_TOKEN="$tok" SP_TOR_SOCKS="$SP_TOR_SOCKS" SP_RUN_LOG= python3 "$(dirname "${BASH_SOURCE[0]}")/verify_install_native_ethernet.py" --transport onion --onion "$o")
      rc=$?
      out=$(sed "s/$o/$(sp_onion_short "$o")/g; s/^/      /" <<< "$out")
      if [ "$rc" = 0 ]; then   # (its checks — /api/version, the token taken, a request without it refused — for the run's log)
        while IFS= read -r l; do sp_detail "$l"; done <<< "$out"
        sp_onion_ok "$(printf 'Pass: %s reachable over Tor from this computer (the token taken, a request without it refused)' "$(sp_onion_short "$o")")"
      else printf '%s\n' "$out"; rc=1; fi
    fi
  else
    echo "   ${sb}Verify the server runs Tor:"
    printf '      %s✓%s Pass: %s reachable %s(according to the server'"'"'s own output)%s\n' "${C_OK-${G-}}" "${C_0-${X-}}" "$(sp_onion_short "$o")" "${C_WARN-${Y-}}" "${C_0-${X-}}"
    rc=3
  fi
  if [ "${SP_APP_AT_END:-}" = 1 ]; then
    echo "[dash-app] onion=$o ip=$IP key=$k"   # (run by dash: the app's commands come at the end of the whole run — req 201)
  else
    tok=$(token_cmd "$k" "$IP")
    echo "   The second way in, Tor — save this onion address in KeePass: $o"
    echo "     ./dash app --domain $o --token $tok"
    echo "     ./dash apk --domain $o --token $tok      (a phone needs Orbot running)"
  fi
  return "$rc"
}
