# cf_lib.sh — sourced by tools/add-cloudflare.sh (req 196): the look at Cloudflare and the registrar once a server's tunnel is
# connected. Uses the caller's box() (a command on the server, over SSH), msg(), SUBS, DOMAIN, CF_TUNNEL_TOKEN and colours.
# Its test: bash tools/test_cf_reach.sh
CF_LIB_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# What the server's cloudflared logged about its routes, since its service last started — printed by the server:
#   the newest "Updated to new configuration" line (the routes Cloudflare sent THIS tunnel), when there is one, and
#   "sp-log-whole" when the server's journal still reaches back to the start of that service: then a tunnel without such a
#   line was sent no routes. (A journal that no longer reaches back — a server up for months — proves nothing by an absent line.)
cf_tunnel_log(){ local unit="$1"
  box "u=$unit; id=\$(systemctl show -p InvocationID --value \$u 2>/dev/null); [ -n \"\$id\" ] || exit 0
j(){ journalctl --no-pager \"\$@\" _SYSTEMD_INVOCATION_ID=\$id 2>/dev/null; }
t0=\$(date -d \"\$(systemctl show -p ActiveEnterTimestamp --value \$u)\" +%s 2>/dev/null); t1=\$(j -o short-unix | grep -m1 -oE '^[0-9]+')
[ -n \"\$t0\" ] && [ -n \"\$t1\" ] && [ \$((t1 - t0)) -lt 120 ] && echo sp-log-whole
j -o cat | grep 'Updated to new configuration' | tail -1" 2>/dev/null; }

# The settings this route rests on — at your registrar and at Cloudflare — read back now that the server's tunnel is connected
# (tools/cf_check.py; it only looks): the nameservers, DNSSEC, each name's record, the world's resolvers, what Cloudflare's edge
# answers for each name, and the routes Cloudflare sent this tunnel. A server that has only just connected can take a moment to
# show at Cloudflare, so a look that finds something to put right is repeated (SP_CF_LOOKS times, default 4, SP_CF_LOOK_WAIT
# seconds apart, default 20) before its report is shown — once. Settings that are wrong stay wrong for that minute; the ten
# minutes of "address not published yet" that used to follow are not waited any more.
# Returns cf_check's exit: 0 everything right · 1 something to put right · 2 right, the world's resolvers not yet · 3 could not look.
cf_settings(){ local unit="$1" tries="${SP_CF_LOOKS:-4}" wait="${SP_CF_LOOK_WAIT:-20}" n=0 log rep rc cfg
  local tool="${CF_CHECK_TOOL:-$CF_LIB_DIR/cf_check.py}"
  command -v python3 >/dev/null 2>&1 && [ -f "$tool" ] || return 3
  while :; do
    n=$((n+1))
    log=$(cf_tunnel_log "$unit")
    cfg=()
    if grep -q 'Updated to new configuration' <<< "$log" || grep -qx 'sp-log-whole' <<< "$log"; then cfg=(--config -); fi
    rep=$({ grep 'Updated to new configuration' <<< "$log" || true; } | CF_TUNNEL_TOKEN="${CF_TUNNEL_TOKEN:-}" SP_COLOR="${SP_COLOR:-1}" \
          python3 "$tool" --domain "$DOMAIN" --names "$(IFS=,; echo "${SUBS[*]}")" --server ${cfg[@]+"${cfg[@]}"} --token-env CF_TUNNEL_TOKEN 2>&1)
    rc=$?
    { [ "$rc" = 1 ] && [ "$n" -lt "$tries" ]; } || break
    msg "${GR:-}   · not everything shows at Cloudflare yet — looking again in ${wait}s (look $n of $tries) …${X:-}"
    sleep "$wait"
  done
  # req 217: in an install line (dash's run log, SP_RUN_LOG) the registrar and Cloudflare were looked at before the stick was written —
  # all right now too, the look stays in the run's log (cf_check wrote it there itself); something to put right or to wait for shows
  [ -n "${SP_RUN_LOG:-}" ] && [ "$rc" = 0 ] || printf '%s\n' "$rep" >&2
  return "$rc"; }

# The routes, said by hand — for when the look could not be made. Labels as Cloudflare's dashboard has them (docs read 2026-12-08).
cf_routes_howto(){ local s
  msg "In the Cloudflare dashboard that tunnel needs a route for each of these names:  ${B:-}https://dash.cloudflare.com/?to=/:account/tunnels${X:-}"
  for s in "${SUBS[@]}"; do msg "   ${B:-}$s.$DOMAIN${X:-}"; done
  msg "   your tunnel ▸ ${B:-}Routes${X:-} ▸ ${B:-}Add route${X:-} ▸ ${B:-}Published application${X:-} — Subdomain: the name · Domain: $DOMAIN · Service URL: ${B:-}https://localhost:443${X:-}"
  msg "   ▸ Additional application settings ▸ TLS ▸ ${B:-}Disable TLS certificate verification${X:-}: on ▸ Add route"
  msg "${GR:-}(Cloudflare then writes each name's DNS record by itself — still no box access.)${X:-}"; }
