#!/usr/bin/env bash
# add-cloudflare.sh — give a SelfPrivacy box PUBLIC https reachability WITHOUT needing admin on the
# upstream router (the box dials OUT, nothing is forwarded IN — this is what beats double-NAT /
# third-party gateways).
#
# TWO phases, because the public-access method DECIDES THE DOMAIN, and the domain is baked into the
# box at deploy time (vhost routing + LE cert) — so the choice must be made UP-FRONT, not at the end:
#
#   --plan   (early, no box)  Ask the 3 questions, decide METHOD + DOMAIN, print them as KEY=VALUE on
#                             stdout for the installer to consume. Run by resolve_flake.sh at the
#                             "your web address" prompt, right after the device is connected.
#   (apply)  (end, box up)    Actually configure the chosen tunnel/route ON THE BOX over SSH.
#
# The 3 questions (reqs 125-131):
#   Q1 paid domain?   -> we print the exact DNS records to set.
#   Q2 free domain?   -> a quick/pinggy/localtunnel tunnel needs NONE (random *.trycloudflare.com /
#                        *.pinggy.link / *.loca.lt); a free CUSTOM domain comes from a source you pick
#                        (nic.eu.org = delegable to Cloudflare; DuckDNS/afraid = router method only).
#   Q3 transport?     -> cloudflare | tailscale | ipv6 | ngrok | pinggy | localtunnel | router | none (free).
#
# Standalone / non-interactive apply (every choice explicit, no silent defaults):
#   bash tools/add-cloudflare.sh --key ~/.ssh/pcname_ed25519 --ip <BOX_LAN_IP> \
#        --method cloudflare --domain-kind free [--cf-named|--cf-quick] [--domain example.com] \
#        [--ngrok-token <tok>] [--setup cable-0a]
#   bash tools/add-cloudflare.sh --plan --default-domain example.com      # decide early, no box
#
# --key/--ip are required to APPLY; --plan needs neither.
set -uo pipefail
. "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/prompt_lib.sh"   # shared input validators (is_domain, …)
. "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/net_lib.sh"      # box_global_ipv6 (routable-IPv6 autodetect)
. "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/cf_lib.sh"       # cf_settings: the look at Cloudflare and the registrar (req 196)
. "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/onion_lib.sh"    # sp_onion_way: the onion route — Tor, the second way in (req 209)

PLAN=0; KEY=""; IP=""; METHOD=""; DOMAIN_KIND=""; DOMAIN=""; CF_MODE=""; NGROK_TOKEN=""
CF_TUNNEL_TOKEN="${CF_TUNNEL_TOKEN:-}"   # req 192: the tunnel token comes in the environment (dash asks it hidden), never on a command line
PINGGY_TOKEN=""; LT_SUBDOMAIN=""; DOMAIN_SOURCE=""
DUCKDNS_TOKEN="${DUCKDNS_TOKEN:-}"   # verify item 60: the DuckDNS token comes in the environment too (dash asks it hidden), never on a command line
TAILSCALE_AUTHKEY="${TAILSCALE_AUTHKEY:-}"   # req 198: the auth key comes in the environment too (dash asks it hidden), never on a command line
DEFAULT_DOMAIN=""; SETUP="${SP_SETUP:-cable-0a}"; EXPERT_MODE=0
while [ $# -gt 0 ]; do
  case "$1" in
    --plan)           PLAN=1;            shift 1;;
    --key)            KEY="$2";          shift 2;;
    --ip)             IP="$2";           shift 2;;
    --method)         METHOD="$2";       shift 2;;   # cloudflare | ngrok | router | none
    --domain-kind)    DOMAIN_KIND="$2";  shift 2;;   # paid | free | none
    --domain)         DOMAIN="$2";       shift 2;;
    --cf-named)       CF_MODE=named;     shift 1;;    # Cloudflare NAMED tunnel (custom domain, all subs)
    --cf-quick)       CF_MODE=quick;     shift 1;;    # Cloudflare QUICK tunnel (free *.trycloudflare.com)
    --ngrok-token)    NGROK_TOKEN="$2";  shift 2;;
    --cf-tunnel-token) CF_TUNNEL_TOKEN="$2"; shift 2;; # (still taken; prefer CF_TUNNEL_TOKEN in the environment or the hidden question: a flag lands in shell history)
    --pinggy-token)   PINGGY_TOKEN="$2";  shift 2;;   # pinggy.io token (persistent + custom *.pinggy.link)
    --lt-subdomain)   LT_SUBDOMAIN="$2";  shift 2;;   # localtunnel requested subdomain prefix
    --domain-source)  DOMAIN_SOURCE="$2"; shift 2;;   # eu-org | duckdns | afraid | other (free-domain source)
    --duckdns-token)  DUCKDNS_TOKEN="$2"; shift 2;;   # DuckDNS token (auto-update the A/AAAA record)
    --tailscale-authkey) TAILSCALE_AUTHKEY="$2"; shift 2;;  # (still taken; prefer TAILSCALE_AUTHKEY in the environment or the question: a flag lands in shell history)
    --default-domain) DEFAULT_DOMAIN="$2"; shift 2;;  # suggested domain (plan only)
    --setup)          SETUP="$2";        shift 2;;
    --expert-mode)    EXPERT_MODE=1;      shift 1;;   # show the FULL method menu instead of the recommended default
    -h|--help)        sed -n '2,38p' "$0"; exit 0;;
    *) echo "unknown arg: $1" >&2; exit 2;;
  esac
done
if [ "$PLAN" = 0 ]; then
  [ -n "$KEY" ] || { echo "required to apply: --key <ssh deploy key>" >&2; exit 2; }
  [ -n "$IP"  ] || { echo "required to apply: --ip <box LAN IP> (its 192.168.x.x address, to SSH in — not a public IP)" >&2; exit 2; }
  KEY=${KEY/#\~/$HOME}
fi

# interactive = is a terminal attached at all (stdout may be captured in --plan, so test /dev/tty)
INTERACTIVE=0; if { true >/dev/tty; } 2>/dev/null; then INTERACTIVE=1; fi
# under `./dash run reach.<row>` every input is on the command line (req 172) and a prompt could not show
# through dash's line-by-line relay — so never ask, fail fast on a missing value instead
[ "${SP_NONINTERACTIVE:-0}" = 1 ] && INTERACTIVE=0

G=$'\e[32m'; C=$'\e[36m'; B=$'\e[1m'; R=$'\e[31m'; Y=$'\e[33m'; GR=$'\e[90m'; X=$'\e[0m'
# req 217: run by dash in an install line (its run log, SP_RUN_LOG) the step shows the short version: what only repeats what the
# install's own steps showed goes into the run's log ("[sp-detail] " lines — dash puts them there), and a heading shows only once a
# line under it does (say_quiet). On its own, or in any other run, everything shows, as before.
BRIEF=""; [ -n "${SP_RUN_LOG:-}" ] && BRIEF=1
HEAD=""   # a heading said with say_quiet that has not shown yet
msg(){ if [ -n "$HEAD" ]; then printf '\n%s== %s ==%s\n' "$B" "$HEAD" "$X" >&2; HEAD=""; fi; printf '%s\n' "$*" >&2; }   # human output -> stderr (safe in --plan)
say(){ HEAD=""; printf '\n%s== %s ==%s\n' "$B" "$*" "$X" >&2; }
say_quiet(){ if [ -n "$BRIEF" ]; then HEAD="$*"; printf '[sp-detail] %s\n' "" "== $* ==" >&2; else say "$*"; fi; }
detail(){ if [ -n "$BRIEF" ]; then printf '[sp-detail] %s\n' "$*" >&2; else msg "$*"; fi; }   # for the run's log only, in an install line
ask(){ local p="$1" v=""; printf '%s' "$p" >&2; { read -r v </dev/tty; } 2>/dev/null || v=""; printf '%s' "$v"; }
ask_secret(){ local p="$1" v=""; printf '%s' "$p" >&2; { read -rs v </dev/tty; } 2>/dev/null || v=""; printf '\n' >&2; printf '%s' "$v"; }   # typed or pasted, not shown
need(){ local val="$1" flag="$2" prompt="$3"
  if [ -z "$val" ]; then
    if [ "$INTERACTIVE" = 1 ]; then
      # Rule (req 142): a required answer is re-asked until non-empty — never accept blank and move on.
      while :; do val=$(ask "$prompt"); [ -n "$val" ] && break; msg "${Y}  this can't be empty — please type a value (Ctrl-C aborts)${X}"; done
    else
      msg "${R}non-interactive: missing required choice '$flag' (no default — pass it explicitly)${X}"; exit 2; fi
  fi; printf '%s' "$val"; }
# Ask a FIXED-CHOICE question, re-asking until the lower-cased answer is one of the allowed tokens.
# Include "" among the tokens to permit an empty answer (= the shown default). Never silently defaults.
ask_choice(){ local prompt="$1" err="$2"; shift 2; local a v
  while :; do a=$(ask "$prompt"); a="${a,,}"
    for v in "$@"; do [ "$a" = "$v" ] && { printf '%s' "$a"; return; }; done
    msg "$err"
  done; }
SSHO="-i ${KEY:-/dev/null} -o IdentitiesOnly=yes -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o LogLevel=ERROR -o ConnectTimeout=8 -o BatchMode=yes"   # (LogLevel=ERROR: no "Warning: Permanently added …" for every look — req 217)
box(){ ssh $SSHO "root@$IP" "$@"; }
box_tty(){ ssh -t $SSHO "root@$IP" "$@"; }
putfile(){ ssh $SSHO "root@$IP" "cat > '$1'"; }
NIXX="nix --extra-experimental-features 'nix-command flakes'"
SUBS=(api auth cloud git matrix meet)   # auth: Kanidm, the logins of Nextcloud and the app's users (req 207)
# Any step that leaves the route NOT working records why; the script then exits non-zero at the end, so a
# `./dash run reach.<row>` (or finish_box_setup's step 8) never records a half-applied route as a success.
APPLY_FAILED=""
fail_later(){ APPLY_FAILED="${APPLY_FAILED:+$APPLY_FAILED; }$1"; }

# Free-domain SOURCE menu (used when a free CUSTOM domain is wanted). Sets DOMAIN_SOURCE.
pick_domain_source(){ local ctx="$1" a   # ctx: tunnel (needs NS delegation) | router (A-record only)
  [ -n "$DOMAIN_SOURCE" ] && return 0
  [ "$INTERACTIVE" = 1 ] || { DOMAIN_SOURCE=eu-org; return 0; }
  msg "    Free-domain source:"
  msg "      ${B}1) nic.eu.org${X}  a real DELEGABLE domain (NS → Cloudflare) — works with tunnels AND router; SLOW manual approval (days)."
  msg "      ${B}2) duckdns${X}     *.duckdns.org — INSTANT, but A/TXT only (no NS delegation): ${Y}router method only, not a Cloudflare tunnel${X}."
  msg "      ${B}3) afraid${X}      freedns.afraid.org — instant free subdomains; like DuckDNS, router-method only."
  msg "      ${B}4) other${X}       a domain you already control somewhere else."
  a=$(ask_choice "      choose 1-4 [1]: " "${Y}      please choose 1-4${X}" "" 1 2 3 4 eu-org duckdns afraid other)
  case "$a" in 2|duckdns) DOMAIN_SOURCE=duckdns;; 3|afraid) DOMAIN_SOURCE=afraid;; 4|other) DOMAIN_SOURCE=other;; *) DOMAIN_SOURCE=eu-org;; esac
  if [ "$ctx" = tunnel ] && [ "$DOMAIN_SOURCE" != eu-org ] && [ "$DOMAIN_SOURCE" != other ]; then
    msg "      ${Y}$DOMAIN_SOURCE can't host a Cloudflare tunnel (no NS delegation) — use nic.eu.org for a tunnel, or pick the router method.${X}"
  fi; }

# ── interactive wizard with single-step BACK navigation ──────────────────────────────────────────
# Type  <  (or 'back') at any decision to step back one question. (A literal Backspace key can't be
# caught in a line-based shell read, so '<' is the back key.) Runs ONLY in a from-scratch interactive
# session; non-interactive / flag-driven runs use the plain logic below (unchanged). Never covers the
# install/deploy itself — those are the irreversible steps and happen later, outside this wizard.
BACK=$'\x02BACK'
askb(){ local v; v=$(ask "$1"); case "$v" in '<'|back|Back|BACK) printf '%s' "$BACK";; *) printf '%s' "$v";; esac; }
run_wizard(){
  local st=method a d bk="${GR}[ < = back ]${X}"
  while :; do
    case "$st" in
      method)   # rule: one of 1-8 / a transport name. empty or anything else → re-ask.
        msg "  ${B}1) cloudflare${X}   Cloudflare Tunnel — FREE, outbound, works behind CGNAT (centralised)"
        msg "  ${B}2) tailscale${X}    Tailscale Funnel — FREE stable https://<name>.ts.net, valid cert, no port-forward, CGNAT-proof (recommended)"
        msg "  ${B}3) ipv6${X}         Direct IPv6 — DECENTRALISED, free, no relay (needs ISP IPv6; server AT HOME: you open the router's IPv6 firewall)"
        msg "  ${B}4) ngrok${X}        ngrok — free tier = 1 static *.ngrok-free.app (browser interstitial)"
        msg "  ${B}5) pinggy${X}       Pinggy — SSH-based, nothing to install; free random *.pinggy.link (~60 min)"
        msg "  ${B}6) localtunnel${X}  LocalTunnel — free *.loca.lt with a custom prefix"
        msg "  ${B}7) router${X}       forward :443 on your own router, + :80 for an HTTP-01 certificate (needs router admin)"
        msg "  ${B}8) none${X}         LAN / .onion only — just set my domain"
        a=$(askb "    choose 1-8 (or name): ")
        [ "$a" = "$BACK" ] && { msg "${GR}  (already at the first question)${X}"; continue; }
        case "${a,,}" in 1|cloudflare|c) METHOD=cloudflare;; 2|tailscale|ts|t) METHOD=tailscale;; 3|ipv6|v6) METHOD=ipv6;; 4|ngrok|n) METHOD=ngrok;; 5|pinggy|p) METHOD=pinggy;; 6|localtunnel|lt|l) METHOD=localtunnel;; 7|router|r) METHOD=router;; 8|none|skip) METHOD=none;; *) msg "${Y}  please choose 1-8 (or a name from the list)${X}"; continue;; esac
        CF_MODE=""; DOMAIN=""; DOMAIN_KIND=""; DOMAIN_SOURCE=""; LT_SUBDOMAIN=""   # fresh start for this method
        case "$METHOD" in cloudflare) st=cfmode;; ipv6|router) st=dkind;; ngrok) st=ngd;; localtunnel) st=lts;; pinggy|tailscale) DOMAIN_KIND=none; st=done;; none) st=noned;; esac ;;
      cfmode)   # rule: A or B (empty = A, the shown default). anything else → re-ask.
        msg ""
        msg "  ${B}A)${X} free throwaway ${C}*.trycloudflare.com${X} — no domain, ONE service, temporary"
        msg "  ${B}B)${X} a stable ${B}custom domain${X} — all 5 services, survives restarts"
        a=$(askb "    choose A or B [A]  $bk: ")
        [ "$a" = "$BACK" ] && { st=method; continue; }
        case "${a,,}" in ""|a) CF_MODE=quick; DOMAIN=""; st=done;; b) CF_MODE=named; st=dkind;; *) msg "${Y}    please type A or B${X}"; continue;; esac ;;
      dkind)    # rule: exactly 'paid' or 'free'. no silent default — anything else → re-ask.
        a=$(askb "    Do you OWN the domain (paid), or want a FREE one? [paid/free]  $bk: ")
        [ "$a" = "$BACK" ] && { [ "$METHOD" = cloudflare ] && st=cfmode || st=method; continue; }
        case "${a,,}" in free|f) DOMAIN_KIND=free; st=dsrc;; paid|p) DOMAIN_KIND=paid; st=dval;; *) msg "${Y}    please type 'paid' or 'free'${X}"; continue;; esac ;;
      dsrc)     # rule: 1-4 / a source name (empty = 1, the shown default). anything else → re-ask.
        msg "    Free-domain source:"
        msg "      ${B}1) nic.eu.org${X}  delegable NS → works with tunnels AND router; SLOW approval (days)"
        msg "      ${B}2) duckdns${X}     *.duckdns.org — instant, A/AAAA only (no NS): router/IPv6, NOT a CF tunnel"
        msg "      ${B}3) afraid${X}      freedns.afraid.org — instant; like DuckDNS, no NS"
        msg "      ${B}4) other${X}       a domain you already control"
        a=$(askb "      choose 1-4 [1]  $bk: ")
        [ "$a" = "$BACK" ] && { st=dkind; continue; }
        case "${a,,}" in ""|1|eu-org|euorg) DOMAIN_SOURCE=eu-org;; 2|duckdns) DOMAIN_SOURCE=duckdns;; 3|afraid) DOMAIN_SOURCE=afraid;; 4|other) DOMAIN_SOURCE=other;; *) msg "${Y}      please choose 1-4${X}"; continue;; esac
        [ "$METHOD" = cloudflare ] && [ "$DOMAIN_SOURCE" != eu-org ] && [ "$DOMAIN_SOURCE" != other ] && \
          msg "      ${Y}$DOMAIN_SOURCE can't host a Cloudflare tunnel — use nic.eu.org, or switch to router/ipv6.${X}"
        st=dval ;;
      dval)     # rule: a valid domain; for a DuckDNS source it must end in .duckdns.org. empty/invalid → re-ask.
        a=$(askb "    the domain (e.g. grandma-1.duckdns.org)  $bk: ")
        [ "$a" = "$BACK" ] && { [ "$DOMAIN_KIND" = free ] && st=dsrc || st=dkind; continue; }
        if [ -z "$a" ]; then msg "${Y}    a domain is required here${X}"; continue; fi
        if ! is_domain "$a"; then msg "${Y}    '$a' is not a valid domain (e.g. name.duckdns.org)${X}"; continue; fi
        if [ "$DOMAIN_SOURCE" = duckdns ] && [[ "$a" != *.duckdns.org ]]; then msg "${Y}    a DuckDNS name must end in .duckdns.org${X}"; continue; fi
        DOMAIN="$a"; st=done ;;
      ngd)      # rule: blank (free random) OR a valid domain. invalid non-blank → re-ask.
        a=$(askb "    paid ngrok custom domain (blank = free random *.ngrok-free.app)  $bk: ")
        [ "$a" = "$BACK" ] && { st=method; continue; }
        if [ -n "$a" ] && ! is_domain "$a"; then msg "${Y}    '$a' is not a valid domain${X}"; continue; fi
        DOMAIN="$a"; [ -n "$DOMAIN" ] && DOMAIN_KIND=paid || DOMAIN_KIND=free; st=done ;;
      lts)      # rule: blank (random) OR a single DNS label (letters/digits/hyphens). invalid → re-ask.
        a=$(askb "    localtunnel subdomain prefix (blank = random *.loca.lt)  $bk: ")
        [ "$a" = "$BACK" ] && { st=method; continue; }
        if [ -n "$a" ] && ! is_label "$a"; then msg "${Y}    letters, digits and hyphens only (no dots)${X}"; continue; fi
        LT_SUBDOMAIN="$a"; DOMAIN=""; DOMAIN_KIND=none; st=done ;;
      noned)    # rule: a valid domain (empty = the flake default if there is one). invalid → re-ask.
        a=$(askb "    your web address (domain)${DEFAULT_DOMAIN:+ [$DEFAULT_DOMAIN]}  $bk: ")
        [ "$a" = "$BACK" ] && { st=method; continue; }
        d="${a:-$DEFAULT_DOMAIN}"
        if [ -z "$d" ]; then msg "${Y}    a domain is required${X}"; continue; fi
        if ! is_domain "$d"; then msg "${Y}    '$d' is not a valid domain${X}"; continue; fi
        DOMAIN="$d"; DOMAIN_KIND=none; st=done ;;
      done) return 0 ;;
    esac
  done
}

# Non-expert DEFAULT: recommend the ONE proven, always-free, always-works, ZERO-config path — Tailscale
# Funnel. It needs no autodetection because it works on ANY network (incl. CGNAT / a router you don't
# control) with only outbound internet. We deliberately do NOT auto-pick the others: the method is chosen
# BEFORE the box exists (req 132), so a box's public IPv6 (ipv6+duckdns) is only knowable post-install
# (req 140), and true inbound :443 reachability (router) can't be tested from behind the NAT without an
# external probe. So we default to the universal path and expose the full list under --expert-mode. (For
# now the only OTHER proven path we point at is ipv6+duckdns, surfaced when THIS machine has IPv6.)
recommend_method(){
  METHOD=tailscale; DOMAIN=""; DOMAIN_KIND=none
  msg ""
  msg "  ${G}▸ Using ${B}Tailscale Funnel${X}${G} — the proven free path that works on ANY home network:${X}"
  msg "    ${GR}no port-forward, no router admin, no paid domain; reachable from anywhere (CGNAT-proof).${X}"
  if curl -6 -s --max-time 4 https://api6.ipify.org >/dev/null 2>&1; then
    msg "    ${GR}(This machine has IPv6 — a decentralised ${X}${B}ipv6 + DuckDNS${X}${GR} path is also proven, IF the box${X}"
    msg "    ${GR} also gets public IPv6 on its final network AND you can open your router's IPv6 firewall for it.${X}"
    msg "    ${GR} Choose it with ${X}${B}--expert-mode${X}${GR}.)${X}"
  fi
  msg "    ${GR}Want a different method? Re-run with ${X}${B}--expert-mode${X}${GR} for the full list.${X}"
  msg ""
}

# ══ shared question phase (Q3 transport first — it governs how the domain is handled) ══════════════
say_quiet "public reachability — how will the box be reached from the internet?"
WIZARD_DONE=0
if [ -z "$METHOD" ] && [ "$INTERACTIVE" = 1 ]; then
  if [ "$EXPERT_MODE" = 1 ]; then run_wizard; else recommend_method; fi
  WIZARD_DONE=1
fi
METHOD=$(need "$METHOD" --method "transport (cloudflare|tailscale|ipv6|ngrok|pinggy|localtunnel|router|none): ") || exit 2

# domain, TAILORED to the method (non-interactive / flag-driven path; the interactive wizard above
# already set these with back-navigation, so skip it then).
if [ "$WIZARD_DONE" = 0 ]; then
case "$METHOD" in
  cloudflare)
    if [ -z "$CF_MODE" ] && [ "$INTERACTIVE" = 1 ]; then
      msg ""
      msg "  ${B}A)${X} free throwaway  ${C}*.trycloudflare.com${X}  — no domain, no account, ONE service, temporary URL"
      msg "  ${B}B)${X} a stable ${B}custom domain${X} — all 5 services (api/cloud/git/matrix/meet), survives restarts"
      a=$(ask_choice "    choose A or B [A]: " "${Y}    please type A or B${X}" "" a b); case "$a" in b) CF_MODE=named;; *) CF_MODE=quick;; esac
    fi
    [ -z "$CF_MODE" ] && { [ -n "$DOMAIN" ] && CF_MODE=named || CF_MODE=quick; }
    if [ "$CF_MODE" = named ]; then
      if [ -z "$DOMAIN_KIND" ] && [ "$INTERACTIVE" = 1 ]; then
        a=$(ask_choice "    Do you already OWN this domain (paid), or want a FREE one? [paid/free]: " "${Y}    please type 'paid' or 'free'${X}" paid p free f)
        case "$a" in free|f) DOMAIN_KIND=free;; *) DOMAIN_KIND=paid;; esac
      fi
      if [ "${DOMAIN_KIND:-paid}" = free ] && [ -z "$DOMAIN" ]; then
        pick_domain_source tunnel
        case "$DOMAIN_SOURCE" in
          eu-org) msg "    Register free at ${C}https://nic.eu.org${X}, add it as a Cloudflare zone + delegate NS, then:";;
          *)      msg "    Add that domain as a Cloudflare zone (NS delegation required) first, then:";;
        esac
      fi
      DOMAIN=$(need "$DOMAIN" --domain "    the custom domain to use (e.g. example.com): ") || exit 2
    else
      DOMAIN=""   # quick tunnel: the box keeps its baked DEFAULT domain internally; public URL is random
    fi ;;
  ngrok)
    if [ -z "$DOMAIN" ] && [ "$INTERACTIVE" = 1 ]; then
      while :; do DOMAIN=$(ask "    paid ngrok custom domain (blank = free random *.ngrok-free.app): ")
        { [ -z "$DOMAIN" ] || is_domain "$DOMAIN"; } && break; msg "${Y}    '$DOMAIN' isn't a valid domain (or leave blank for a free one)${X}"; done
    fi
    [ -n "$DOMAIN" ] && DOMAIN_KIND=paid || DOMAIN_KIND=free ;;
  pinggy)
    DOMAIN=""; DOMAIN_KIND=none ;;   # pinggy serves its own *.pinggy.link hostname
  tailscale)
    DOMAIN=""; DOMAIN_KIND=none ;;   # Tailscale Funnel serves its own *.ts.net hostname
  localtunnel)
    if [ -z "$LT_SUBDOMAIN" ] && [ "$INTERACTIVE" = 1 ]; then
      while :; do LT_SUBDOMAIN=$(ask "    localtunnel subdomain prefix (blank = random *.loca.lt): ")
        { [ -z "$LT_SUBDOMAIN" ] || is_label "$LT_SUBDOMAIN"; } && break; msg "${Y}    letters, digits and hyphens only (no dots), or leave blank${X}"; done
    fi
    DOMAIN=""; DOMAIN_KIND=none ;;
  ipv6)
    msg "    Direct IPv6 needs a domain with an AAAA record (DuckDNS is ideal — free, token API)."
    if [ -z "$DOMAIN_KIND" ] && [ "$INTERACTIVE" = 1 ]; then
      a=$(ask_choice "    OWN the domain (paid) or a FREE one? [paid/free]: " "${Y}    please type 'paid' or 'free'${X}" paid p free f); case "$a" in free|f) DOMAIN_KIND=free;; *) DOMAIN_KIND=paid;; esac
    fi
    [ "${DOMAIN_KIND:-paid}" = free ] && pick_domain_source router
    DOMAIN=$(need "$DOMAIN" --domain "    the domain (e.g. grandma-1.duckdns.org): ") || exit 2 ;;
  router)
    msg "    A router forward needs a domain with public A-records."
    if [ -z "$DOMAIN_KIND" ] && [ "$INTERACTIVE" = 1 ]; then
      a=$(ask_choice "    Do you OWN the domain (paid) or want a FREE one? [paid/free]: " "${Y}    please type 'paid' or 'free'${X}" paid p free f)
      case "$a" in free|f) DOMAIN_KIND=free;; *) DOMAIN_KIND=paid;; esac
    fi
    [ "${DOMAIN_KIND:-paid}" = free ] && pick_domain_source router
    DOMAIN=$(need "$DOMAIN" --domain "    the domain (e.g. myserver.duckdns.org): ") || exit 2 ;;
  none)
    if [ -z "$DOMAIN" ] && [ "$INTERACTIVE" = 1 ]; then
      while :; do DOMAIN=$(ask "    your web address (domain)${DEFAULT_DOMAIN:+ [$DEFAULT_DOMAIN]}: ")
        [ -z "$DOMAIN" ] && { DOMAIN="$DEFAULT_DOMAIN"; break; }; is_domain "$DOMAIN" && break; msg "${Y}    '$DOMAIN' isn't a valid domain${X}"; done
    fi
    DOMAIN_KIND=none ;;
  *) msg "${R}--method must be cloudflare | tailscale | ipv6 | ngrok | pinggy | localtunnel | router | none${X}"; exit 2;;
esac
fi

# Validate the gathered domain on EVERY path (the wizard already checked; this also catches a bad
# --domain flag in a non-interactive run) — a method that needs a name must get a real one.
if [ -n "$DOMAIN" ] && ! is_domain "$DOMAIN"; then
  msg "${R}'$DOMAIN' is not a valid domain (expected e.g. name.duckdns.org)${X}"; exit 2
fi

# ══ --plan: emit the decision for the installer, touch nothing ══════════════════════════════════
if [ "$PLAN" = 1 ]; then
  BAKED="${DOMAIN:-${DEFAULT_DOMAIN:-selfprivacy.box}}"   # what gets baked into the box (flake default; a single-hostname tunnel supplies the PUBLIC name separately, so no real domain is needed)
  cfn=0; [ "$CF_MODE" = named ] && cfn=1
  msg ""
  _prov=0; case "$METHOD" in pinggy|localtunnel|tailscale) _prov=1;; ngrok) [ -z "$DOMAIN" ] && _prov=1;; cloudflare) [ "$CF_MODE" = quick ] && _prov=1;; esac
  if [ "$_prov" = 1 ]; then
    msg "${G}planned:${X} method=${B}$METHOD${X} — you'll get a ${B}FREE public URL from the provider${X}."
    msg "         ${GR}A provider-assigned address (e.g. https://<name>.ts.net / *.trycloudflare.com / *.ngrok-free.app / *.pinggy.link / *.loca.lt), set up right after install. Nothing to register, no domain to choose.${X}"
  else
    msg "${G}planned:${X} method=${B}$METHOD${X} domain=${B}$BAKED${X}$([ "$METHOD" = cloudflare ] && echo " (cloudflare: ${CF_MODE})")"
  fi
  printf 'DOMAIN=%q\n'             "$BAKED"
  printf 'PUBLIC_METHOD=%q\n'      "$METHOD"
  printf 'PUBLIC_DOMAIN_KIND=%q\n' "${DOMAIN_KIND:-none}"
  printf 'PUBLIC_CF_NAMED=%q\n'    "$cfn"
  exit 0
fi

# ══ apply: configure on the box ═════════════════════════════════════════════════════════════════
[ "$CF_MODE" = "" ] && [ "$METHOD" = cloudflare ] && { [ -n "$DOMAIN" ] && CF_MODE=named || CF_MODE=quick; }

say_quiet "0/4  checking the box @ $IP"
box true 2>/dev/null || { msg "${R}can't ssh root@$IP with $KEY — is the box up and on this network?${X}"; exit 1; }
box 'test -f /etc/selfprivacy/secrets.json' || { msg "${R}no /etc/selfprivacy/secrets.json — this isn't the installed system (maybe still the installer). Reboot into disk first.${X}"; exit 1; }
BOX_DOMAIN=$(box "python3 -c \"import json;print(json.load(open('/etc/nixos/userdata.json'))['domain'])\" 2>/dev/null" | tr -d '\r'); [ -n "$BOX_DOMAIN" ] || BOX_DOMAIN="${DOMAIN:-selfprivacy.local}"
TOKEN=$(box "python3 -c \"import json;print(json.load(open('/etc/selfprivacy/secrets.json'))['api']['token'])\" 2>/dev/null" | tr -d '\r')
detail "${G}box ok${X} — internal domain ${B}$BOX_DOMAIN${X}"

ensure_on_box(){ local attr="$1" bin="$2" unfree="$3"
  box "test -x /root/.nix-profile/bin/$bin" && { echo "/root/.nix-profile/bin/$bin"; return; }
  msg "installing $attr on the box (nix profile) …"
  if [ "$unfree" = 1 ]; then box "NIXPKGS_ALLOW_UNFREE=1 $NIXX profile install --impure nixpkgs#$attr" >&2
  else box "$NIXX profile install nixpkgs#$attr" >&2; fi
  box "test -x /root/.nix-profile/bin/$bin" || { msg "${R}failed to install $attr on the box${X}"; exit 1; }
  echo "/root/.nix-profile/bin/$bin"; }
install_service(){ local unit="$1" exec="$2"
  # NixOS: /etc/systemd/system is a READ-ONLY symlink into the Nix store, so we can neither write a
  # unit there nor `systemctl enable` (its WantedBy symlink target is read-only too). Units in the
  # writable tmpfs /run/systemd/system ARE loaded by systemd, so write there and `start` directly.
  # Caveat: /run is cleared on reboot — this tunnel does NOT survive a box reboot yet (see notes).
  printf '%s\n' "[Unit]" "Description=SelfPrivacy public tunnel ($unit)" \
    "After=network-online.target selfprivacy-api.service" "Wants=network-online.target" \
    "[Service]" "ExecStart=$exec" "Restart=always" "RestartSec=5" \
    "[Install]" "WantedBy=multi-user.target" | putfile "/run/systemd/system/$unit.service"
  box "systemctl daemon-reload && systemctl restart $unit.service"
  if box "systemctl is-active --quiet $unit.service"; then msg "${G}✓ service $unit started on the box.${X}"
  else msg "${R}service $unit failed to start — ssh root@$IP journalctl -u $unit${X}"; fail_later "service $unit not active"; fi; }
# Locate the SelfPrivacy Flutter app dir (has pubspec.yaml) so the printed command is copy-paste-runnable
# — `flutter run` MUST run from the app's own dir, not from dev-dashboard. Empty if not found locally.
_appdir(){ local root d; root=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." 2>/dev/null && pwd) || return
  for d in "$root"/*/flutter-app/selfprivacy.org.app "$root"/*/selfprivacy.org.app "$root"/selfprivacy.org.app; do
    [ -f "$d/pubspec.yaml" ] && { echo "$d"; return; }; done; }
print_app_cmd(){ local host="$1" app tok k="${KEY/#$HOME/\~}"; app=$(_appdir)
  # The token is printed as a command that READS it over SSH, never as its value (it would land in the
  # terminal transcript and in a dash run log, which ./dash publish commits).
  tok=$(token_cmd "$k" "$IP")
  if [ "${SP_APP_AT_END:-}" = 1 ]; then
    # Run by dash: the app's commands (this computer, then the phone's .apk) are the last lines of the whole run, after the
    # install's and this step's results (req 201) — dash takes this line, shows it nowhere and records it nowhere.
    # req 217: … and so is the integration test's command — the line carries what it needs (setup=, then l3=run|report and the
    # matrix row's flags, or l3=none)
    local cfn0=0 l3=none r=""; [ "$CF_MODE" = named ] && cfn0=1
    if reach_in_diagram "$METHOD"; then
      reach_l3_wired "$METHOD" "$cfn0" && l3=run || l3=report
      set -- $(reach_args "$METHOD" "$cfn0" "$DOMAIN"); while [ $# -gt 1 ]; do r="$r ${1#--}=$2"; shift 2; done
    fi
    printf '[dash-app] host=%s apex=1 ip=%s key=%s setup=%s l3=%s%s\n' "$host" "$IP" "$k" "$SETUP" "$l3" "$r"
    return 0
  else
    # Lead with the `./dash app` command (works from anywhere; all args explicit) — that's the launcher.
    msg ""; msg "${GR}Open the app from anywhere (run from your dev-dashboard checkout; the token is read from the box over SSH on its LAN — elsewhere paste it from your password manager):${X}"
    msg "   ${B}./dash app --domain $host --apex --token $tok${X}"
    if [ -n "$app" ]; then
      msg "${GR}   …or directly, without ./dash (from the Flutter app dir):${X}"
      msg "   ${B}cd $app && flutter run -d linux --dart-define=HTTPS_DOMAIN=$host --dart-define=HTTPS_APEX=1 --dart-define=API_TOKEN=$tok${X}"
    fi
    msg "${GR}Build the app for an Android phone (an .apk that talks to the same server; it says how to put it on the phone):${X}"
    msg "   ${B}./dash apk --domain $host --apex --token $tok${X}"
  fi
  # The matching matrix row = the setup diagram's Reach (+ Name) for this method (tools/net_lib.sh reach_args).
  local cfn=0 where=above; [ "$CF_MODE" = named ] && cfn=1; [ "${SP_APP_AT_END:-}" = 1 ] && where="at the end of this run"
  if ! reach_in_diagram "$METHOD"; then
    msg "${GR}($METHOD has no view in the setup diagram, so no test-matrix row — use the ./dash app command $where.)${X}"
  elif reach_l3_wired "$METHOD" "$cfn"; then
    msg "${GR}Integration test:${X}"
    msg "   ${B}./dash run L3.connect.desktop --on $SETUP $(reach_args "$METHOD" "$cfn" "$DOMAIN") --ip $IP --key $k --token $tok${X}"
  else
    msg "${GR}Integration test: dash has no automated L3 over a one-hostname tunnel yet — drive the app with the ./dash app command $where, then log it:${X}"
    msg "   ${B}./dash report L3.connect.desktop --status <pass|fail> --duration <seconds> --on $SETUP $(reach_args "$METHOD" "$cfn" "$DOMAIN") --ip $IP --key $k${X}"
  fi; }
# WAIT until the box actually answers over the PUBLIC internet — "serving on the box" is not the same as
# "reachable": tunnel providers publish public DNS for a NEW name minutes after it's enabled. We poll the
# URL from the laptop (which uses public DNS, unlike the box's MagicDNS) until it responds, with visible
# progress and a generous ceiling, so a non-technical user just waits and never debugs DNS. (req 149)
# Returns 0 when reachable, 1 on timeout. SP_REACH_TIMEOUT overrides the ceiling (seconds; default 600).
wait_reachable(){ local host="$1" path="${2:-/}" t0=$SECONDS ceil=$(( SECONDS + ${SP_REACH_TIMEOUT:-600} )) n=0 code reason wait=10 most
  # req 217: under a heading of its own (numbered on from the install's steps when dash gives SP_STEP), one line a look
  most=$(( ${SP_REACH_TIMEOUT:-600} >= 120 ? ${SP_REACH_TIMEOUT:-600} / 60 : 0 )); [ "$most" -gt 0 ] && most="$most minutes" || most="${SP_REACH_TIMEOUT:-600} s"
  say "${SP_STEP:+$SP_STEP. }Verify ${host#api.} is reachable from the internet (max $most)"
  detail "${GR}   A brand-new address can take a few minutes to go live — this is automatic, just wait.${X}"
  while :; do
    n=$((n+1))
    curl -fsS -m 12 -o /dev/null "https://$host$path" 2>/dev/null; code=$?
    if [ "$code" = 0 ]; then
      msg "${G}   ✓ check #$n (${B}$((SECONDS-t0))s${X}${G}): https://$host is live${X}"; return 0; fi
    case "$code" in                                   # translate curl's exit code to a plain reason
      6)      reason="address not published yet (DNS)";;
      7)      reason="not accepting connections yet";;
      28)     reason="no response yet (timed out)";;
      35|60)  reason="TLS/cert still warming up";;
      22)     reason="responds, but with an HTTP error";;
      *)      reason="not reachable yet (curl $code)";;
    esac
    if [ "$SECONDS" -ge "$ceil" ]; then
      msg "${Y}   ⚠ check #$n (~$(((SECONDS-t0)/60)) min): still $reason — not waiting longer now.${X}"
      msg "${Y}     The box IS serving correctly; only the PUBLIC address hasn't gone live.${X}"; return 1; fi
    # Gentle backoff (10→30s cap) so a long wait makes ~20 checks, not 40 — avoids hammering DNS/the tunnel.
    msg "${GR}   · check #$n (${B}$((SECONDS-t0))s${X}${GR}): $reason — checking again in ${wait}s …${X}"
    sleep "$wait"; [ "$wait" -lt 30 ] && wait=$((wait+5))
  done; }

# Under `./dash run reach.<row>` (non-interactive) a route only counts once the API answers from the public
# internet on the same endpoint the install verifier checks — printed instructions or a started service are not proof
# (req 130). Interactive runs keep their guided flow.
prove_public(){ [ "$INTERACTIVE" = 1 ] && return 0   # $2 (optional) = what to check when it isn't reachable
  wait_reachable "$1" /api/version || fail_later "https://$1/api/version not reachable from the internet${2:+ — $2}"; }

say_quiet "3/4  configuring: $METHOD"
case "$METHOD" in
  cloudflare)
    # req 193: a server installed from the USB stick runs the tunnel as a service of its own system (selfprivacy-cloudflared,
    # backend nixos/sp-cloudflared.nix): its token lies in /etc/selfprivacy/cloudflared.env (root only), never on a command line, and
    # the tunnel comes back after a restart. Nothing has to be installed on such a server.
    SP_TUNNEL=0; [ "$CF_MODE" = named ] && box "systemctl cat selfprivacy-cloudflared.service >/dev/null 2>&1" && SP_TUNNEL=1
    [ "$SP_TUNNEL" = 1 ] || { CF=$(ensure_on_box cloudflared cloudflared 0) || exit 1; }
    if [ "$CF_MODE" = named ]; then
      DOMAIN=$(need "$DOMAIN" --domain "custom domain (its zone must be on Cloudflare): ") || exit 2
      # HEADLESS / remotely-managed — NOTHING is typed on the box, no browser login on the box. You make
      # the tunnel once in the Cloudflare Zero Trust dashboard (on your laptop) and paste its connector
      # TOKEN here; we install cloudflared on the box and run it with that token, all over SSH.
      if [ -z "$CF_TUNNEL_TOKEN" ] && [ "$INTERACTIVE" = 1 ]; then   # asked hidden (req 192), re-asked until given (req 142)
        msg "${GR}(run through dash, this step makes the tunnel, its routes and its token itself, with ONE Cloudflare API token: req 206)${X}"
        while :; do CF_TUNNEL_TOKEN=$(ask_secret "Cloudflare tunnel token (dash.cloudflare.com ▸ Networking ▸ Tunnels ▸ Create a tunnel ▸ the install command's eyJ… part; hidden): ")
          [ -n "$CF_TUNNEL_TOKEN" ] && break; msg "${Y}  this can't be empty — paste the token (Ctrl-C aborts)${X}"; done
      fi
      CF_TUNNEL_TOKEN=$(need "$CF_TUNNEL_TOKEN" --cf-tunnel-token "") || exit 2
      # (FR162: pasted the whole install command instead? keep only its token — the word that starts with eyJ)
      case "$CF_TUNNEL_TOKEN" in *" "*) for w in $CF_TUNNEL_TOKEN; do case "$w" in eyJ*) CF_TUNNEL_TOKEN="$w";; esac; done;; esac
      if [ "$SP_TUNNEL" = 1 ]; then
        # the token goes over SSH on stdin into its root-only file; when the stick already brought this very token, nothing changes
        if printf 'TUNNEL_TOKEN=%s\n' "$CF_TUNNEL_TOKEN" | box 'umask 077; mkdir -p /etc/selfprivacy; cat > /etc/selfprivacy/cloudflared.env.new; if cmp -s /etc/selfprivacy/cloudflared.env.new /etc/selfprivacy/cloudflared.env; then rm -f /etc/selfprivacy/cloudflared.env.new; systemctl is-active --quiet selfprivacy-cloudflared || systemctl restart selfprivacy-cloudflared; echo same; else mv /etc/selfprivacy/cloudflared.env.new /etc/selfprivacy/cloudflared.env; systemctl restart selfprivacy-cloudflared; echo new; fi' | grep -q same; then
          detail "${G}✓ the server already holds this tunnel token (it came with the stick); its tunnel service is left as it is.${X}"
        else msg "the tunnel token is on the server now (/etc/selfprivacy/cloudflared.env, root only); its tunnel service was restarted with it."; fi
        CFU=selfprivacy-cloudflared
        _reg=""; for _ in $(seq 1 20); do box "systemctl is-active --quiet selfprivacy-cloudflared && journalctl -u selfprivacy-cloudflared --no-pager -n 200 2>/dev/null | grep -q 'Registered tunnel connection'" && { _reg=1; break; }; sleep 3; done
        if [ -n "$_reg" ]; then detail "${G}✓ the tunnel runs as a service of the server (it comes back after a restart) and Cloudflare registered its connection.${X}"
        else msg "${Y}the tunnel service did not connect to Cloudflare — a wrong or deleted token? ssh root@$IP journalctl -u selfprivacy-cloudflared${X}"; fail_later "cloudflared connector not connected"; fi
      else
      CFU=cloudflared-sp
      install_service cloudflared-sp "$CF tunnel --no-autoupdate run --token $CF_TUNNEL_TOKEN"
      if box "systemctl is-active --quiet cloudflared-sp"; then msg "${G}✓ connector running on the box (headless — no box login).${X}"
      else msg "${Y}connector installed but not active yet — ssh root@$IP journalctl -u cloudflared-sp${X}"; fail_later "cloudflared connector not active"; fi
      fi
      # req 196: the route rests on settings at your registrar and at Cloudflare that this script cannot make — they are read
      # back here (the tunnel's routes from the server's own cloudflared, the nameservers, DNSSEC, each name, the world's
      # resolvers, Cloudflare's edge). Something to put right fails the step now, with what to do and where — it is not waited
      # for: ten minutes of "address not published yet" told nobody that a DNSSEC record at the registrar was in the way.
      _cf_hint=""; _cf_wait=1
      if [ -n "$APPLY_FAILED" ]; then cf_routes_howto; _cf_wait=0     # no connected tunnel: nothing to read back yet
      else
        cf_settings "$CFU"
        case "$?" in
          0) ;;                                                       # everything in place: the proof below passes at once
          1) _cf_wait=0
             [ "$INTERACTIVE" = 1 ] || fail_later "the settings at Cloudflare or at your registrar are not right yet — the points above say which, where and what to do; then run this step again" ;;
          2) _cf_hint="the world's resolvers do not all show the settings yet (above: until about when) — run this step again then" ;;
          *) cf_routes_howto ;;                                       # the look could not be made: said by hand, then the wait
        esac
      fi
      [ "$_cf_wait" = 0 ] || prove_public "api.$DOMAIN" "$_cf_hint"
      print_app_cmd "api.$DOMAIN"
    else
      msg "Minting a free ${B}quick tunnel${X} (no account) — Cloudflare assigns you a random public URL (printed below)."
      install_service cloudflared-sp "$CF tunnel --no-autoupdate --no-tls-verify --http-host-header api.$BOX_DOMAIN --url https://localhost:443"
      URL=""; for _ in $(seq 1 12); do URL=$(box "journalctl -u cloudflared-sp --no-pager -n 120 2>/dev/null" | grep -oE 'https://[a-z0-9-]+\.trycloudflare\.com' | tail -1); [ -n "$URL" ] && break; sleep 3; done
      if [ -n "$URL" ]; then msg "${G}✓ quick tunnel up:${X} ${B}$URL${X}"; prove_public "${URL#https://}"; msg "${Y}NOTE: temporary URL (changes on restart), API vhost only. Rerun with a --domain for a stable, all-subdomain setup.${X}"; print_app_cmd "${URL#https://}"
      else msg "${R}started but no trycloudflare URL yet — ssh root@$IP journalctl -u cloudflared-sp${X}"; fail_later "no trycloudflare URL"; fi
    fi ;;
  ngrok)
    NG=$(ensure_on_box ngrok ngrok 1) || exit 1
    NGROK_TOKEN=$(need "$NGROK_TOKEN" --ngrok-token "ngrok authtoken (free at https://dashboard.ngrok.com): ") || exit 2
    box "$NG config add-authtoken '$NGROK_TOKEN'"
    DOMARG=""; [ -n "$DOMAIN" ] && DOMARG="--domain api.$DOMAIN"
    install_service ngrok-sp "$NG http https://localhost:443 --host-header=api.$BOX_DOMAIN $DOMARG"
    URL=""; for _ in $(seq 1 12); do URL=$(box "curl -s --max-time 3 http://localhost:4040/api/tunnels 2>/dev/null" | grep -oE 'https://[a-z0-9.-]+\.ngrok[a-z.-]*' | head -1); [ -n "$URL" ] && break; sleep 3; done
    if [ -n "$URL" ]; then msg "${G}✓ ngrok tunnel up:${X} ${B}$URL${X}"; [ -z "$DOMARG" ] && msg "${Y}NOTE: free ngrok = random *.ngrok-free.app, single endpoint. Custom domain is paid.${X}"; print_app_cmd "${URL#https://}"
    else msg "${R}ngrok started but no URL yet — ssh root@$IP journalctl -u ngrok-sp${X}"; fail_later "no ngrok URL"; fi ;;
  pinggy)
    # SSH-based: the box dials OUT over ssh — NOTHING to install (ssh is already there), no router changes.
    # Free = random *.pinggy.link, ~60-min sessions; a pinggy.io token = persistent + custom subdomain.
    msg "Starting a ${B}Pinggy${X} SSH tunnel from the box."
    PT="${PINGGY_TOKEN:-}"
    install_service pinggy-sp "ssh -p 443 -o StrictHostKeyChecking=no -o ServerAliveInterval=30 -o ExitOnForwardFailure=yes -tt -R0:localhost:443 ${PT:+$PT@}a.pinggy.io x:https"
    URL=""; for _ in $(seq 1 12); do URL=$(box "journalctl -u pinggy-sp --no-pager -n 160 2>/dev/null" | grep -oE 'https://[a-z0-9-]+\.(pinggy\.link|pinggy\.online|free\.pinggy\.link)' | tail -1); [ -n "$URL" ] && break; sleep 3; done
    if [ -n "$URL" ]; then msg "${G}✓ pinggy tunnel up:${X} ${B}$URL${X}"
      [ -z "$PT" ] && msg "${Y}NOTE: free pinggy = random hostname + ~60-min sessions. A pinggy.io token (--pinggy-token) makes it persistent/custom.${X}"
      msg "${GR}SelfPrivacy vhosts are Host-routed on :443 — if the api vhost 404s, add Pinggy's Host-header rewrite (pinggy.io docs).${X}"
      print_app_cmd "${URL#https://}"
    else msg "${R}pinggy started but no URL yet — ssh root@$IP journalctl -u pinggy-sp${X}"; fail_later "no pinggy URL"; fi ;;
  localtunnel)
    LT=$(ensure_on_box nodePackages.localtunnel lt 0) || exit 1
    install_service localtunnel-sp "$LT --port 443 --local-host localhost --local-https --allow-invalid-cert --host https://localtunnel.me ${LT_SUBDOMAIN:+--subdomain $LT_SUBDOMAIN}"
    URL=""; for _ in $(seq 1 12); do URL=$(box "journalctl -u localtunnel-sp --no-pager -n 160 2>/dev/null" | grep -oE 'https://[a-z0-9-]+\.loca\.lt' | tail -1); [ -n "$URL" ] && break; sleep 3; done
    if [ -n "$URL" ]; then msg "${G}✓ localtunnel up:${X} ${B}$URL${X}"
      msg "${Y}NOTE: loca.lt adds a one-time browser interstitial (API/app clients must send header 'Bypass-Tunnel-Reminder: true'). It fronts ONE endpoint; Host-routed cloud/git/… need separate tunnels.${X}"
      print_app_cmd "${URL#https://}"
    else msg "${R}localtunnel started but no URL yet — ssh root@$IP journalctl -u localtunnel-sp${X}"; fail_later "no localtunnel URL"; fi ;;
  tailscale)
    # Tailscale Funnel: FREE, STABLE https://<host>.<tailnet>.ts.net with a valid cert, outbound (no
    # port-forward, CGNAT-proof). tailscaled runs in USERSPACE networking (no kernel TUN needed).
    # req 203: tailscaled is a service of the installed system — the backend's nixos/sp-tailscale.nix, like the Cloudflare
    # tunnel's — so it starts whenever the server starts (a unit of this step's own lived in /run, which every start empties).
    # This step switches it on (/etc/selfprivacy/tailscale) and joins the tailnet; `tailscale` is the system's, pinned.
    TS=/run/current-system/sw/bin/tailscale; SOCK=/run/tailscale/tailscaled.sock
    if ! box "systemctl cat selfprivacy-tailscaled.service >/dev/null 2>&1"; then
      msg "${R}This server's system has no Tailscale service (selfprivacy-tailscaled): it was installed from an image made before req 203.${X}"
      msg "  Install it again from a stick made now — the same line: that image has the service, and it starts with the server."
      exit 1
    fi
    # req 193: on a USB-stick install the stick carried the server's one-time key (SP_TS_ON_STICK=1, dash): the server joined your
    # tailnet by itself at its first start and switched Funnel on (the backend's selfprivacy-tailscale-join) — this step only looks.
    # It waits for that service to be done, and shows what it did (/var/lib/selfprivacy/tailscale-join: never a secret).
    if [ "${SP_TS_ON_STICK:-}" = 1 ]; then
      msg "the server joins your tailnet by itself, with the one-time key the stick carried — looking at it …"
      _jr=""
      for _ in $(seq 1 "${SP_TS_JOIN_WAIT:-180}"); do   # (5 s each: 15 minutes)
        _jr=$(box "cat /var/lib/selfprivacy/tailscale-join 2>/dev/null; echo unit=\$(systemctl is-active selfprivacy-tailscale-join 2>/dev/null); test -e /etc/selfprivacy/tailscale-authkey && echo key=on-disk || echo key=gone" 2>/dev/null)
        case "$_jr" in ""|*state=joining*|*unit=active*|*unit=activating*) sleep 5 ;; *) break ;; esac   # (nothing: SSH did not answer)
      done
      _jst=$(sed -n 's/^state=//p' <<< "$_jr" | head -1); _jwhy=$(sed -n 's/^why=//p' <<< "$_jr" | head -1)
      grep -qx 'key=gone' <<< "$_jr" || { msg "${R}the stick's Tailscale key is still on the server's disk (/etc/selfprivacy/tailscale-authkey)${X}"; fail_later "the server did not use the stick's key"; }
      case "$_jst" in
        joined) msg "${G}✓ the server joined your tailnet by itself with the stick's key (the key is deleted on the server)${X}" ;;
        needs-approval) msg "${Y}the server joined your tailnet, and waits for your approval${X}" ;;
        *) msg "${R}the server did not join your tailnet with the stick's key${X}${_jst:+ ($_jst)}${_jwhy:+: $_jwhy}"
           msg "  ${GR}(ssh -i $KEY root@$IP journalctl -u selfprivacy-tailscale-join)${X}"
           msg "  Join it with a new key — dash makes it through your API token and hands it to the server over SSH:"
           msg "    ./dash run reach.tailscale --on ${SETUP:-<SETUP>} --ip $IP --key $KEY"
           exit 1 ;;
      esac
    fi
    box "mkdir -p /etc/selfprivacy && echo 'the Tailscale route: selfprivacy-tailscaled starts with the server (dev-dashboard req 203)' > /etc/selfprivacy/tailscale && systemctl start selfprivacy-tailscaled.service"
    if box "systemctl is-active --quiet selfprivacy-tailscaled.service"; then
      msg "${G}✓ Tailscale runs on the server: a service of its system, which starts whenever the server starts.${X}"
    else msg "${R}Tailscale's service did not start on the server — ssh root@$IP journalctl -u selfprivacy-tailscaled${X}"; fail_later "selfprivacy-tailscaled not active"; fi
    for _ in $(seq 1 12); do box "test -S $SOCK" && break; sleep 1; done
    # NB: `tailscale status --json` is PRETTY-printed — `"BackendState": "Running"` has a space after the
    # colon, so the matcher must allow optional whitespace (a naive `":"` regex silently never matches).
    ts_state(){ box "$TS --socket=$SOCK status --json 2>/dev/null" | sed -nE 's/.*"BackendState"[[:space:]]*:[[:space:]]*"([^"]+)".*/\1/p' | head -1; }
    # Authenticate ONLY if the box isn't already on the tailnet. Re-running the apply (e.g. to finish
    # Funnel) must NOT log the box out or spawn a DUPLICATE node (selfprivacy-1, -2, …). The service
    # just started tailscaled, so POLL a few seconds for it to reconnect and report its persisted
    # session before deciding — a mid-reconnect 'Starting' would otherwise read as 'not joined' and we'd
    # ask for a key and register a new node. Break early on NeedsLogin (a genuinely logged-out box) so a
    # first-time install doesn't wait needlessly.
    _st=""; for _ in $(seq 1 12); do _st=$(ts_state); { [ "$_st" = Running ] || [ "$_st" = NeedsLogin ] || [ "$_st" = NeedsMachineAuth ]; } && break; sleep "${SP_TS_POLL:-2}"; done
    # Prompt for + verify an auth key, re-asking until the box reaches Running (req 143). Factored into a
    # function so the name-collision gate (req 157) can RE-JOIN after the operator deletes stale nodes.
    # Uses the global TAILSCALE_AUTHKEY, cleared to force a fresh single-use key on each (re)join.
    # req 198: device approval is switched on in the tailnet and the key was not made "Pre-approved": the server is registered
    # (the key is spent) but may not talk until you approve it. Guided like the two gates below: said, then looked at again.
    ts_approval(){
      msg ""
      msg "${Y}${B}── the server waits for your approval ──${X}"
      msg "  Your tailnet has device approval switched on, and this auth key was not made ${B}Pre-approved${X}."
      msg "  Approve the server: ${C}https://login.tailscale.com/admin/machines${X} ▸ the machine with the badge ${B}Needs approval${X} ▸ its menu ▸ ${B}Approve${X}"
      if [ "$INTERACTIVE" != 1 ]; then
        msg "${Y}Then run this step again (the server is registered: the key dash makes for that run goes unused).${X}"; exit 3
      fi
      while [ "$(ts_state)" = NeedsMachineAuth ]; do ask "  ▸ press ENTER once you've approved it: " >/dev/null; done
    }
    ts_join(){
      # A FRESH auth key is needed for EVERY setup: Tailscale keys are SINGLE-USE by default — consumed
      # the instant a box joins. There's no offline way to tell a spent key from a good one, so we VERIFY
      # it the only real way — by trying to join and checking the box reaches Running — and re-ask if not.
      if [ -z "$TAILSCALE_AUTHKEY" ] && [ "$INTERACTIVE" = 1 ]; then
        msg ""
        msg "${B}── one thing left: a Tailscale auth key ──${X}  ${GR}(a one-time code that lets this box join Tailscale; free, ~2 min)${X}"
        msg "  ${B}1.${X} On ${B}this laptop${X} open ${C}https://login.tailscale.com/admin/settings/keys${X}"
        msg "     ${GR}No account yet? Click ${X}${B}Get started${X}${GR} / ${X}${B}Sign up${X}${GR} first — it's free, log in with Google / GitHub / Microsoft / email, then you land on this page.${X}"
        msg "  ${B}2.${X} Click ${B}Generate auth key…${X} — leave every option at its default — then ${B}Generate key${X}."
        msg "  ${B}3.${X} ${B}Copy${X} the key it shows you (it starts with ${B}tskey-auth-${X} and is shown ${B}only once${X})."
        msg "  ${B}4.${X} ${B}Paste${X} it at the prompt below (${GR}right-click, or Ctrl+Shift+V${X}) and press ${B}Enter${X}."
        msg "     ${Y}A key works ONLY ONCE — generate a NEW one for every box you set up.${X} ${GR}(Tick ${X}${B}Reusable${X}${GR} when generating if you'll set up several.)${X}"
        msg ""
      fi
      if [ -z "$TAILSCALE_AUTHKEY" ] && [ "$INTERACTIVE" != 1 ]; then   # req 198: under dash the key's question may be left blank — right only for a server that has joined
        msg "${R}The server is not in your tailnet yet, and no Tailscale auth key was given.${X}"
        msg "  Run this step again through dash: with your API access token it makes the server's one-time key itself (req 202)."
        exit 2
      fi
      while :; do
        TAILSCALE_AUTHKEY=$(need "$TAILSCALE_AUTHKEY" --tailscale-authkey "  ▸ paste the Tailscale auth key (tskey-auth-…) and press Enter: ") || exit 2
        if [ "${TAILSCALE_AUTHKEY#tskey-}" = "$TAILSCALE_AUTHKEY" ]; then
          msg "${Y}  That isn't a Tailscale auth key — it must start with ${B}tskey-auth-${X}${Y}. Copy it again from the Keys page.${X}"
          [ "$INTERACTIVE" = 1 ] && { TAILSCALE_AUTHKEY=""; continue; }
          exit 2
        fi
        # VERIFY the key the only way there is: use it. `up` with a spent/expired key returns an error; a
        # good one drives the node to Running. --timeout + outer `timeout` guarantee it can't hang. We
        # CAPTURE the output so we can tell a rejected key apart from a mere connectivity problem.
        msg "checking your auth key (joining the tailnet) …"
        # req 198: the key goes over SSH on stdin into a file only root reads — never on a command line, here or on the server (the
        # process list shows those) — and the file is gone again when the try is over
        _up=$(printf '%s\n' "$TAILSCALE_AUTHKEY" | box "umask 077; mkdir -p /run/tailscale; cat > /run/tailscale/sp-authkey; timeout 45 $TS --socket=$SOCK up --auth-key=file:/run/tailscale/sp-authkey --hostname=selfprivacy --accept-dns=false --timeout=30s; rc=\$?; rm -f /run/tailscale/sp-authkey; exit \$rc" 2>&1)
        printf '%s\n' "$_up" | grep -v 'Permanently added' | sed 's/^/  /' >&2
        _now=$(ts_state)
        [ "$_now" = Running ] && { msg "${G}✓ auth key accepted — the box is on your tailnet.${X}"; break; }
        [ "$_now" = NeedsMachineAuth ] && { ts_approval; msg "${G}✓ approved — the box is on your tailnet.${X}"; break; }
        msg ""
        if printf '%s' "$_up" | grep -qiE 'invalid key|not valid|expired|already been used|unauthorized'; then
          # Tailscale actually REJECTED the key → it's spent/expired. THIS is the single-use case.
          msg "${R}✗ The auth key was rejected by Tailscale.${X}"
          msg "${Y}${B}Auth keys are SINGLE-USE — generate a NEW one for this setup${X} ${GR}(a key is spent the moment any box joins with it).${X}"
          msg "  ${GR}Fresh key: ${X}${C}https://login.tailscale.com/admin/settings/keys${X}${GR} → ${X}${B}Generate auth key…${X}${GR} (tick ${X}${B}Reusable${X}${GR} for several boxes).${X}"
        else
          # Key wasn't rejected — the box just didn't reach Running. Almost always connectivity.
          msg "${R}✗ The box didn't come online on your tailnet${X} ${GR}(the key was not rejected, so it's not the key).${X}"
          msg "  ${GR}• Make sure the box has internet — it needs outbound HTTPS to controlplane.tailscale.com.${X}"
          msg "  ${GR}• Check you pasted the whole ${X}${B}tskey-auth-…${X}${GR} string (no cut-off).${X}"
          msg "  ${GR}• See the real reason on the box: ${X}${GR}ssh root@$IP journalctl -u selfprivacy-tailscaled -n 20${X}"
        fi
        if [ "$INTERACTIVE" != 1 ]; then
          msg "${Y}Put the above right and run this step again — dash makes a NEW auth key for it (the install is not repeated).${X}"; exit 1
        fi
        msg ""
        TAILSCALE_AUTHKEY=""   # wipe the key and re-prompt in place
      done
    }
    if [ "$_st" = Running ]; then
      msg "${G}box is already on your tailnet${X} — keeping the existing session (no new auth key needed)."
    elif [ "$_st" = NeedsMachineAuth ]; then   # registered by an earlier run of this step, still not approved
      ts_approval; msg "${G}✓ approved — the box is on your tailnet.${X}"
    else
      ts_join
    fi
    # Stable public name — read the box's OWN assigned name (Self is the first DNSName in the pretty-
    # printed JSON). Note Tailscale may suffix it (e.g. selfprivacy-1) if an old offline node still holds
    # the name 'selfprivacy', so don't hard-code it. Whitespace-tolerant for the same reason as ts_state.
    ts_name(){ box "$TS --socket=$SOCK status --json 2>/dev/null" | sed -nE 's/.*"DNSName"[[:space:]]*:[[:space:]]*"([^"]+)\.".*/\1/p' | head -1; }
    # ts_name returns the FULL MagicDNS name (e.g. selfprivacy.<tailnet>.ts.net) — right for the URL, but
    # the collision check must compare only the FIRST LABEL (the hostname Tailscale may suffix): clean =
    # 'selfprivacy', collision = 'selfprivacy-9'. Comparing the whole name would NEVER equal 'selfprivacy'
    # and loop forever even when the name is already clean (fixed 2026-10-11).
    TSHOST=$(ts_name); TSLABEL="${TSHOST%%.*}"
    # req 157: BLOCK until the box got the CLEAN name 'selfprivacy' (not selfprivacy-N). A dead node from
    # an earlier install still owning the base name is the ONLY cause of a suffix; a brand-new account has
    # none, so this is INVISIBLE to a real new user — only a repeat-installing tester hits it. We only
    # DETECT + GUIDE the manual deletion (no API key, no auto-delete, req 156); then re-join to claim it.
    # Loop re-asks forever until the name is clean (interactive) — a bad/no-op answer never ends it; a
    # non-interactive run can't delete nodes for a human, so it names the fix and stops (req 142).
    while [ -n "$TSLABEL" ] && [ "$TSLABEL" != selfprivacy ]; do
      msg ""
      msg "${Y}${B}── the name ${C}$TSLABEL${Y}${B} is a leftover-node collision ──${X}"
      msg "  A dead node from an earlier install still owns ${B}selfprivacy${X}, so Tailscale named this box"
      msg "  ${B}$TSLABEL${X}. For a clean, stable URL, delete the leftover node(s) — then I'll re-claim it:"
      msg "  ${B}1.${X} On ${B}this laptop${X} open ${C}https://login.tailscale.com/admin/machines${X}"
      msg "  ${B}2.${X} Delete ${B}ALL${X} machines named ${B}selfprivacy${X} / ${B}selfprivacy-N${X} — ${B}including this ${C}$TSLABEL${X} (row menu → ${B}Delete${X})."
      msg "     ${GR}A brand-new Tailscale account has none of these; only repeated re-installs create them.${X}"
      if [ "$INTERACTIVE" != 1 ]; then
        msg "${Y}Delete them all at the link above, then run this step again — dash makes a NEW auth key for it (the one just used is spent; the install is not repeated).${X}"
        exit 3
      fi
      ask "  ▸ press ENTER once you've deleted them — I'll re-join and VERIFY the clean name: " >/dev/null
      msg "${GR}re-joining to claim ${B}selfprivacy${X}${GR} (needs a FRESH single-use key — the last one is now spent) …${X}"
      box "$TS --socket=$SOCK logout" >/dev/null 2>&1 || true   # drop the stale local identity so it re-registers fresh
      TAILSCALE_AUTHKEY=""                                      # force a fresh key (explicit, never reused — req 155)
      ts_join
      TSHOST=$(ts_name); TSLABEL="${TSHOST%%.*}"
    done
    [ "$TSLABEL" = selfprivacy ] && msg "${G}✓ clean name:${X} ${B}$TSHOST${X}"
    # Turn Funnel on. Enabling Funnel is a ONE-TIME, browser-based approval that ONLY the tailnet owner
    # can give — it can't be done with the auth key or any CLI flag. So: try to start Funnel; if the
    # tailnet doesn't have it on yet, `tailscale funnel` prints the EXACT pre-filled enable URL for THIS
    # node — capture it, show the operator precisely what to click, wait, and retry until Funnel serves.
    msg "turning on Funnel :443 (Tailscale terminates TLS with a valid cert) …"
    # `funnel --bg` prints the enable notice then BLOCKS when Funnel isn't enabled on the tailnet (and
    # can block on cert provisioning even when it is), so cap it with `timeout` — the notice (incl. the
    # enable URL) is already on stdout by then; when Funnel IS on, the serve config is set before the
    # cap fires and `funnel status` below confirms the live URL.
    FUNNEL="timeout 25 $TS --socket=$SOCK funnel --bg https+insecure://localhost:443"
    _fout=$(box "$FUNNEL" 2>&1)
    # req 202: under dash your tailnet's policy was given Funnel's line just before (tools/ts_api.py) — a change the server may
    # see a moment later: look again a few times before saying Funnel is off
    if [ "$INTERACTIVE" != 1 ]; then
      for _ in 1 2 3; do printf '%s' "$_fout" | grep -qiE 'not enabled|to enable' || break; sleep "${SP_TS_POLL:-5}"; _fout=$(box "$FUNNEL" 2>&1); done
    fi
    while printf '%s' "$_fout" | grep -qiE 'not enabled|to enable'; do
      _enurl=$(printf '%s' "$_fout" | grep -oE 'https://login\.tailscale\.com/[^[:space:]]+' | head -1)
      msg ""
      msg "${B}── one more one-time step: switch Funnel ON for your tailnet ──${X}  ${GR}(only you, the account owner, can approve this — the box cannot)${X}"
      msg "  ${B}1.${X} On ${B}this laptop${X}, open the link below — it is pre-filled for THIS box:"
      msg "     ${C}${_enurl:-https://login.tailscale.com/admin/settings/feature-previews}${X}"
      msg "  ${B}2.${X} On that page click ${B}Enable Funnel${X} (approve any 'funnel' attribute it asks about)."
      msg "     ${GR}If the page has nothing to click, first open ${X}${C}https://login.tailscale.com/admin/dns${X}${GR}, turn on ${X}${B}HTTPS Certificates${X}${GR}, then reopen the link above.${X}"
      msg ""
      if [ "$INTERACTIVE" != 1 ]; then
        msg "${Y}Click Enable Funnel at the link above, then run this step again (the server is in your tailnet: the key dash makes for that run goes unused).${X}"; exit 3
      fi
      _ans=$(ask "  ▸ press ENTER once you've clicked Enable Funnel (or type s then ENTER to skip): ")
      [ "${_ans,,}" = s ] && { msg "${Y}skipped — once Funnel is enabled, finish by running this ${B}on THIS laptop${X}${Y}:${X} ${GR}ssh root@$IP $FUNNEL${X}"; fail_later "Funnel skipped"; break; }
      _fout=$(box "$FUNNEL" 2>&1)
    done
    # Poll for the live Funnel URL. First-ever HTTPS cert issuance can take ~30-40s, so give it room.
    msg "${GR}waiting for Funnel to come up (first HTTPS cert can take ~30s) …${X}"
    URL=""; for _ in $(seq 1 15); do URL=$(box "$TS --socket=$SOCK funnel status 2>/dev/null" | grep -oE 'https://[a-zA-Z0-9.-]+\.ts\.net' | head -1 | sed 's#https://##'); [ -n "$URL" ] && break; sleep 3; done
    if [ -n "$URL" ]; then
      msg "${G}✓ Tailscale Funnel configured on the box:${X} ${B}https://$URL${X}  (valid cert, no port-forward, CGNAT-proof)"
      if ! wait_reachable "$URL"; then
        fail_later "https://$URL not reachable from the internet yet"
        msg "  ${GR}Leave it a few more minutes and open ${X}${C}https://$URL${X}${GR} in a browser. If it NEVER comes${X}"
        msg "  ${GR}live, this box has leftover duplicate identities from earlier re-installs — a one-per-install${X}"
        msg "  ${GR}artifact a real single setup won't hit. (Fix: persist the tailscale identity across installs.)${X}"
      fi
      print_app_cmd "$URL"
    else
      fail_later "Funnel not serving"
      msg "${Y}Funnel isn't serving publicly yet.${X} Confirm it's enabled at ${C}https://login.tailscale.com/admin/dns${X} ${GR}(HTTPS Certificates = on)${X},"
      msg "then run this ${B}on THIS laptop${X} ${GR}(not on the box — it SSHes into the box for you)${X}:"
      msg "   ${GR}ssh root@$IP $FUNNEL && ssh root@$IP $TS --socket=$SOCK funnel status${X}"
      [ -n "$TSHOST" ] && msg "${GR}When it's on, the box is reachable at ${X}${B}https://$TSHOST${X}${GR} — point the app there with ${X}${B}HTTPS_APEX=1${X}${GR}.${X}"
    fi
    msg "${GR}NOTE: Funnel is ONE hostname → the app connects at the apex (HTTPS_APEX, below). The full api./cloud./… suite needs a real domain + Cloudflare named tunnel or port-forward.${X}" ;;
  ipv6)
    # DECENTRALISED: reach B directly over its public IPv6 — no relay, no NAT, no port-forward. The box's own
    # firewall already allows :443 (NixOS opens it for v4+v6), but a home router's IPv6 firewall blocks
    # INBOUND by default: the user opens it for B (TCP 443, + 80 for an HTTP-01 cert). So: a server AT HOME
    # only — on someone else's network (café, office) you can't open their router and the address changes.
    # We publish/track the AAAA record.
    DOMAIN=$(need "$DOMAIN" --domain "domain to point at the box (e.g. grandma-1.duckdns.org): ") || exit 2
    V6=$(box_global_ipv6 "$IP" "$KEY")   # autodetect on the box's CURRENT (final) network
    [ -n "$V6" ] || { msg "${R}no routable public IPv6 on the box's current network (IPv4-only / CGNAT). Use --method cloudflare instead.${X}"; exit 1; }
    msg "${G}box has a public IPv6:${X} ${B}$V6${X} — no NAT; :443 already open in the box's own (NixOS) firewall."
    msg "${Y}Your ROUTER's IPv6 firewall still blocks visitors${X} (most home routers block incoming IPv6 by default)."
    msg "  On your router (admin page ▸ firewall / IPv6 / 'permit access'), allow incoming ${B}TCP 443${X} to ${B}$V6${X}"
    msg "  (+ ${B}TCP 80${X} if the certificate comes via Let's Encrypt HTTP-01; not needed for DNS-01)."
    msg "${GR}  Server at home only: on someone else's network (café, office) you can't open their router, and the address changes per network.${X}"
    if [ "${SP_DUCKDNS_ON_STICK:-}" = 1 ]; then   # req 193: the stick carried the token — the server's own updater (selfprivacy-duckdns,
      # backend sp-duckdns.nix) keeps the AAAA record, from its first start on; this step only looks (no token over SSH)
      _dr=""; for _ in $(seq 1 "${SP_DUCKDNS_WAIT:-80}"); do   # (5 s each: 6 minutes 40 — more than one round of the updater's 5)
        _dr=$(box "cat /var/lib/selfprivacy/duckdns 2>/dev/null" 2>/dev/null)
        case "$(sed -n 's/^state=//p' <<< "$_dr" | head -1)" in ok|refused|failed) break ;; esac   # no-ipv6 / unreachable: it tries again
        sleep 5
      done
      _dst=$(sed -n 's/^state=//p' <<< "$_dr" | head -1); _dwhy=$(sed -n 's/^why=//p' <<< "$_dr" | head -1)
      case "$_dst" in
        ok) msg "${G}✓ AAAA ${B}$DOMAIN${G} → $(sed -n 's/^ipv6=//p' <<< "$_dr" | head -1) — kept so by the server itself, every 5 minutes (with the stick's token).${X}" ;;
        *)  msg "${R}the server's DuckDNS updater: ${_dst:-no word from it}${_dwhy:+ — $_dwhy}${X}"
            msg "  ${GR}(ssh -i $KEY root@$IP journalctl -u selfprivacy-duckdns)${X}"
            fail_later "the server does not keep $DOMAIN's AAAA record up to date" ;;
      esac
    else
    if printf '%s' "$DOMAIN" | grep -q '\.duckdns\.org$' && [ -z "$DUCKDNS_TOKEN" ] && [ "$INTERACTIVE" = 1 ]; then
      DUCKDNS_TOKEN=$(ask "DuckDNS token (auto-update the AAAA; blank = I'll set it manually): ")
    fi
    if printf '%s' "$DOMAIN" | grep -q '\.duckdns\.org$' && [ -n "$DUCKDNS_TOKEN" ]; then
      sub="${DOMAIN%.duckdns.org}"; sub="${sub##*.}"
      putfile /root/duckdns-aaaa.sh <<EOF
#!/bin/sh
# keep the DuckDNS AAAA pointed at the box's current global IPv6 (survives reboot / prefix change)
while true; do
  V=\$(ip -6 addr show scope global | awk '{print \$2}' | cut -d/ -f1 | grep -E '^[23]' | head -1)
  [ -n "\$V" ] && curl -fsS "https://www.duckdns.org/update?domains=${sub}&token=${DUCKDNS_TOKEN}&ipv6=\$V" >/dev/null 2>&1
  sleep 300
done
EOF
      box "chmod +x /root/duckdns-aaaa.sh"
      install_service duckdns-aaaa-sp "/bin/sh /root/duckdns-aaaa.sh"
      msg "${G}✓ AAAA ${B}$DOMAIN${G} → $V6 (auto-updated every 5 min via DuckDNS).${X}"
    else
      msg "Set an ${B}AAAA${X} record ${B}$DOMAIN → $V6${X} at your DNS host (DuckDNS: the token in the environment, DUCKDNS_TOKEN — dash asks it hidden — puts an updater on the server)."
    fi
    fi
    msg "${GR}Cert: the box runs Let's Encrypt for $DOMAIN itself (HTTP-01 over :80 opened in the router as above, or DNS-01). Visitors need IPv6 too.${X}"
    prove_public "api.$DOMAIN" "is the router's IPv6 firewall open for $V6 on TCP 443?"
    print_app_cmd "api.$DOMAIN" ;;
  router)
    PUB=$(box "curl -s --max-time 10 https://api.ipify.org"); LAN=$(box 'hostname -I' | awk '{print $1}')
    msg "${B}Router port-forward${X} (free, but needs admin on every NAT hop):"
    msg "  1. On your router, forward ${B}TCP 443 → $LAN:443${X} (+ ${B}TCP 80 → $LAN:80${X} if the certificate comes via Let's Encrypt HTTP-01)."
    msg "  2. Add these A-records at your DNS host, pointing at your PUBLIC IP ${B}${PUB:-<router-public-ip>}${X}:"
    for s in "${SUBS[@]}"; do msg "       A   $s.${DOMAIN:-$BOX_DOMAIN}   ${PUB:-<public-ip>}"; done
    msg "  3. Verify: ${B}bash tools/finish_box_setup.sh --domain ${DOMAIN:-$BOX_DOMAIN} --key ${KEY/#$HOME/\~} --ip $IP --setup $SETUP${X}"
    if [ "${DOMAIN_SOURCE:-}" = duckdns ]; then
      sub="${DOMAIN%.duckdns.org}"
      msg "  ${GR}DuckDNS: keep ${DOMAIN:-<sub>.duckdns.org} pointed at your public IP with a timer on the box:${X}"
      msg "     ${C}*/5 * * * * curl -s 'https://www.duckdns.org/update?domains=${sub:-<sub>}&token=<your-token>&ip='${X}"
      msg "  ${Y}(DuckDNS is dynamic-DNS to YOUR IP — still needs :443 (+ :80 for HTTP-01) forwarded; it canNOT host a Cloudflare tunnel.)${X}"
    fi
    prove_public "api.${DOMAIN:-$BOX_DOMAIN}" "is TCP 443 forwarded to $LAN on the router, and does the A record point at ${PUB:-your public IP}?"
    print_app_cmd "api.${DOMAIN:-$BOX_DOMAIN}" ;;
  none)
    # req 209: an installed server is also an onion service (our fork of selfprivacy-nixos-config, tor/tor.nix) — without a public
    # tunnel that is its way in from anywhere: looked at on the server, then through Tor from this computer; the app's commands name
    # the onion. req 214: a server installed with --no-tor (or switched off in the app) has none — then this route has nothing to give
    msg "${GR}No public tunnel — the server is reachable on your home network, and from anywhere over Tor (its onion address).${X}"
    sp_onion_way >&2; _orc=$?
    case "$_orc" in
      1) fail_later "the server's onion address does not answer (Tor)" ;;
      3) msg "${Y}The onion could not be tried from this computer (no Tor here, or this network keeps Tor out) — try the app's onion command where Tor works.${X}" ;;
      4) fail_later "Tor is off on this server (--no-tor, or switched off in the app): without a public tunnel it has no way in from outside your home network" ;;
    esac ;;
  *) msg "${R}--method must be cloudflare | tailscale | ipv6 | ngrok | pinggy | localtunnel | router | none${X}"; exit 2;;
esac
if [ -n "$APPLY_FAILED" ]; then say "4/4  NOT done ($METHOD): $APPLY_FAILED"; exit 1; fi
if [ -n "$BRIEF" ]; then detail "== 4/4  done ($METHOD) =="; else say "4/4  done ($METHOD)"; fi   # (req 217: in an install line dash says it)
