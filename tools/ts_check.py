#!/usr/bin/env python3
"""ts_check — is Tailscale ready for the server? (requirements.md req 198)

Asked 2026-12-08: "ensure the tailscale usb command also performs any necessary checks it needs to do a-priori like the
cloudflare usb installation option does".

It only LOOKS: nothing is sent to Tailscale but a question anyone may ask, nothing is changed anywhere.
Unlike a domain at Cloudflare (tools/cf_check.py), nothing of a tailnet is public: its settings can be read only from a
machine that is in it. So this look has two parts:
  1. Tailscale itself  its control server must answer from this network — the server dials it from the same network
  2. your tailnet      where the Tailscale app runs on THIS computer, logged in, it is asked (`tailscale status --json`):
                         MagicDNS on · HTTPS certificates on · Funnel allowed for your machines · and, before a fresh
                         install, no machine named selfprivacy left from an earlier one (the new server would be named
                         selfprivacy-1 and the run stops at its last step — req 157)
                       without the app (or logged out) it cannot be seen from here: the look says so, and where you see
                       each of the points yourself.
The auth key is no part of this look. Tailscale tells whether a key is still good only when a machine joins with it, and
that uses a one-time key up; dash checks the key's shape when you paste it (dash: ts_authkey).
It never prints, keeps or returns the tailnet's name, a machine's address or a key.

  python3 tools/ts_check.py --fresh      before an install: the server is not in the tailnet yet
  python3 tools/ts_check.py --net-only   only part 1 (req 202: on the run's route, the tailnet itself is looked at — and set
                                         right — through Tailscale's API with your API access token: tools/ts_api.py)
  python3 tools/ts_check.py              the make-reachable step on an installed server (it may be in the tailnet already)
        [--machine selfprivacy] [--json]

Exit: 0 everything is seen and right · 1 something is to be put right (each point says where and what) · 3 not everything
could be looked at from this computer (it says what, and where you see it yourself).
"""
import argparse, json, os, re, shutil, subprocess, sys, urllib.error, urllib.request

MACHINE = "selfprivacy"                                   # the name the server asks Tailscale for (tools/add-cloudflare.sh)
CONTROL = "https://controlplane.tailscale.com/key?v=100"   # what every Tailscale machine asks first: the control server's public key
ELSEWHERE = "https://github.com/"                          # the installer image comes from there: "is it this network, or Tailscale?"
# Tailscale's admin console, its pages and buttons as its own documentation names them (read 2026-12-08: kb/1085 auth keys,
# kb/1081 MagicDNS, kb/1153 HTTPS, kb/1223 Funnel). A change at the site is a change here.
MACHINES = "https://login.tailscale.com/admin/machines"
DNS = "https://login.tailscale.com/admin/dns"
ACLS = "https://login.tailscale.com/admin/acls"
OTHER_TAILNET = "(Is the app here logged in to another tailnet than the one your auth key is from? Then this look says nothing: SP_TS_CHECK=0 skips it.)"


def _fetch(url, timeout=8):
    """(HTTP status, body) of a GET; raises OSError when there is no answer."""
    req = urllib.request.Request(url, headers={"User-Agent": "selfprivacy-ts-check"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read(4096).decode("utf-8", "replace")
    except urllib.error.HTTPError as e:      # an answer, though not a good one
        return e.code, ""


def _run(argv, timeout=8):
    """(exit code, stdout, stderr) of a command; (None, "", why) when it could not run or did not come back in time."""
    try:
        r = subprocess.run(argv, capture_output=True, text=True, timeout=timeout)
        return r.returncode, r.stdout, r.stderr
    except (OSError, subprocess.TimeoutExpired) as e:
        return None, "", str(e)


def net_look(fetch=None):
    """Does Tailscale's control server answer from this network? {"ok": True} · {"ok": False, "why", "elsewhere": bool} —
    `elsewhere` says whether another site answers at this moment (yes: it is Tailscale that is blocked here, not the network)."""
    fetch = fetch or _fetch
    try:
        status, body = fetch(CONTROL)
        if status == 200 and "publicKey" in body:
            return {"ok": True}
        why = f"it answers, but not as Tailscale's control server does (HTTP {status})"
    except Exception as e:
        why = str(getattr(e, "reason", e)) or type(e).__name__
    try:
        elsewhere = fetch(ELSEWHERE)[0] < 500
    except Exception:
        elsewhere = False
    return {"ok": False, "why": why, "elsewhere": elsewhere}


def _label(peer):
    """A machine's name in the tailnet: the first label of its DNS name (what Tailscale may have given a -N to), else its host name."""
    return ((peer.get("DNSName") or "").split(".")[0] or peer.get("HostName") or "").lower()


def app_look(run=None, which=None, machine=MACHINE):
    """What the Tailscale app on this computer says of the tailnet it is logged in to. {"have": False} without the app;
    {"have": True, "seen": False, "why"} when it is not connected; else "seen": True with magicdns / https / funnel (True,
    False, or None = this app does not tell) and the machines named like the server ("name", "online", "last", "me")."""
    which, run = which or shutil.which, run or _run
    exe = which("tailscale")
    if not exe:
        return {"have": False}
    code, out, err = run([exe, "status", "--json"])
    try:
        st = json.loads(out) if code == 0 else None
    except ValueError:
        st = None
    if not isinstance(st, dict):
        first = (err or out or "").strip().splitlines()
        return {"have": True, "seen": False, "why": "it does not answer" + (f" ({first[0][:120]})" if first else "")}
    state = st.get("BackendState") or ""
    if state != "Running":
        return {"have": True, "seen": False, "why": {"NeedsLogin": "it is not logged in", "Stopped": "it is switched off",
                                                     "NeedsMachineAuth": "this computer still waits for approval in your tailnet",
                                                     }.get(state, f"it is not connected ({state or 'no state'})")}
    me = st.get("Self") or {}
    tailnet = st.get("CurrentTailnet") or {}
    suffix = (st.get("MagicDNSSuffix") or tailnet.get("MagicDNSSuffix") or "").strip(".").lower()
    caps = None
    if "CapMap" in me or "Capabilities" in me:        # (an app too old to tell: funnel stays unknown)
        caps = set(me.get("Capabilities") or []) | set(me.get("CapMap") or {})
    peers = [dict(p, _me=False) for p in (st.get("Peer") or {}).values() if isinstance(p, dict)] + [dict(me, _me=True)]
    like = re.compile(re.escape(machine) + r"(-\d+)?")
    machines = []
    for p in peers:
        dns = (p.get("DNSName") or "").strip(".").lower()
        if suffix and dns and not dns.endswith("." + suffix):
            continue                                   # a machine shared in from someone else's tailnet: not yours to name
        name = _label(p)
        if like.fullmatch(name):
            last = (p.get("LastSeen") or "")[:10]
            machines.append({"name": name, "online": bool(p.get("Online")), "last": "" if last.startswith("0001") else last, "me": p["_me"]})
    return {"have": True, "seen": True,
            "magicdns": tailnet.get("MagicDNSEnabled") if "MagicDNSEnabled" in tailnet else None,
            "https": bool(st.get("CertDomains")) or (None if caps is None else "https" in caps),
            "funnel": None if caps is None else "funnel" in caps,
            "machines": sorted(machines, key=lambda m: m["name"]), "count": len(peers)}


def gather(fetch=None, run=None, which=None, machine=MACHINE, net_only=False):
    return {"tailscale": net_look(fetch), "app": {"have": None} if net_only else app_look(run, which, machine)}


def by_hand(machine, fresh):
    """Where you see the tailnet's settings yourself, signed in at Tailscale — said when this computer cannot look."""
    out = []
    if fresh:
        out += [f"Machines   {MACHINES}",
                f"   no machine named {machine} (or {machine}-1, -2 …) may be left from an earlier install: delete it there (its ⋯ menu).",
                f"   One left behind makes Tailscale name the new server {machine}-1, and the run stops at its last step."]
    out += [f"DNS        {DNS}",
            "   MagicDNS on · under HTTPS Certificates: Enable HTTPS",
            f"Funnel     {ACLS}",
            "   the Funnel section ▸ Add Funnel to policy — once for a tailnet.",
            "   Never done? Then the run's last step stops with a one-click link that does both; you click it and run that",
            "   step again (the install is not repeated)."]
    return out


def judge(facts, fresh=False, machine=MACHINE):
    """[{level: ok | bad | note | unseen, text, fix: [lines]}] — what the facts mean for the run."""
    out = []

    def add(level, text, *fix):
        out.append({"level": level, "text": text, "fix": list(fix)})

    ts, app = facts["tailscale"], facts["app"]
    if ts.get("ok"):
        add("ok", "Tailscale answers from this network (the server dials it from the same one)")
    elif ts.get("elsewhere"):
        add("bad", f"Tailscale does not answer from this network, while other sites do ({ts.get('why')})",
            "controlplane.tailscale.com is blocked here — a DNS filter, an ad blocker on the router, a firewall? The server",
            "needs it from the same network: let it through, then run the same line again.")
    else:
        add("unseen", f"Tailscale could not be asked: this computer has no way out to the internet at the moment ({ts.get('why')})")
    if app.get("have") is None:   # --net-only (req 202): the tailnet is the API's part
        return out
    if not app.get("have"):
        add("unseen", "your tailnet's settings cannot be seen from here: the Tailscale app is not on this computer.",
            "(Where the app runs, logged in to your tailnet, this look reads them itself.) You see them signed in at Tailscale:",
            *by_hand(machine, fresh))
        return out
    if not app.get("seen"):
        add("unseen", f"your tailnet's settings cannot be seen from here: the Tailscale app on this computer — {app.get('why')}.",
            "You see them signed in at Tailscale:", *by_hand(machine, fresh))
        return out
    seen = "as the Tailscale app on this computer sees its tailnet"
    if app.get("magicdns") is False:
        add("bad", f"MagicDNS is off ({seen})", f"Switch it on:  {DNS}  ▸ Enable MagicDNS", OTHER_TAILNET)
    elif app.get("magicdns"):
        add("ok", "MagicDNS is on")
    if app.get("https") is False:
        add("bad", f"HTTPS certificates are off ({seen}): Funnel cannot serve without them",
            f"Switch them on:  {DNS}  ▸ under HTTPS Certificates: Enable HTTPS", OTHER_TAILNET)
    elif app.get("https"):
        add("ok", "HTTPS certificates are on")
    if app.get("funnel") is False:
        add("bad", f"Funnel is not allowed for your machines ({seen})",
            f"Allow it:  {ACLS}  ▸ the Funnel section ▸ Add Funnel to policy", OTHER_TAILNET)
    elif app.get("funnel"):
        add("ok", "Funnel is allowed for this computer — and so for the server, when the policy's usual line (every member's machines) allows it")
    if any(app.get(k) is None for k in ("magicdns", "https", "funnel")):
        add("note", "the Tailscale app here is too old to tell all of it: " + ", ".join(
            {"magicdns": "MagicDNS", "https": "HTTPS certificates", "funnel": "Funnel"}[k] for k in ("magicdns", "https", "funnel") if app.get(k) is None)
            + " — the run checks that on the server at its last step")
    named = app.get("machines") or []

    def say(m):
        return m["name"] + (" (this computer)" if m["me"] else " (online now)" if m["online"] else f" (offline, last seen {m['last']})" if m["last"] else " (offline)")
    if named and fresh:
        add("bad", f"your tailnet already holds a machine named like the server: {', '.join(say(m) for m in named)}",
            f"Tailscale would give the new server another name ({machine}-1, -2 …), and the run stops at its last step until {machine} is free.",
            f"Delete {'it' if len(named) == 1 else 'them all'} (the ⋯ menu of the machine):  {MACHINES}",
            *(["One of them is online: an earlier install that is still switched on. Its address goes to the new server once it is deleted."]
              if any(m["online"] and not m["me"] for m in named) else []), OTHER_TAILNET)
    elif named:
        add("note", f"in your tailnet: {', '.join(say(m) for m in named)} — this server, if it joined before; the step says so")
    else:
        add("ok", f"no machine named {machine} among the {app.get('count', 0)} this computer sees in your tailnet: the name is free")
    return out


def verdict(findings):
    levels = {x["level"] for x in findings}
    return 1 if "bad" in levels else 3 if "unseen" in levels else 0


def render(findings, fresh=False, color=False, out=None):
    out = out or sys.stdout
    c = {"ok": "\033[32m", "bad": "\033[1;31m", "unseen": "\033[33m", "note": "\033[90m", "b": "\033[1;36m", "0": "\033[0m"} if color else {}
    mark = {"ok": "✓", "bad": "✗", "unseen": "?", "note": "·"}
    print(f"\n{c.get('b', '')}== Tailscale: is your tailnet ready for the server? =={c.get('0', '')}", file=out)
    for x in findings:
        print(f"   {c.get(x['level'], '')}{mark[x['level']]} {x['text']}{c.get('0', '')}", file=out)
        for line in x["fix"]:
            print(f"       {line}", file=out)
    v = verdict(findings)
    n = sum(1 for x in findings if x["level"] == "bad")
    if v == 1:
        print(f"   {c.get('bad', '')}{n} point{'s' if n != 1 else ''} to put right.{c.get('0', '')}", file=out)
    elif v == 3:
        print(f"   {c.get('unseen', '')}not everything could be looked at from this computer{c.get('0', '')} — the ? above says what, and where you see it yourself.", file=out)
    else:
        print(f"   {c.get('ok', '')}everything this computer can see is in place"
              + (" — the server can be installed." if fresh else ".") + c.get("0", ""), file=out)
    return v


def main(argv=None):
    ap = argparse.ArgumentParser(description="Is Tailscale ready for the server? It only looks.")
    ap.add_argument("--fresh", action="store_true", help="before an install: the server is not in the tailnet yet")
    ap.add_argument("--machine", default=MACHINE, help="the name the server asks Tailscale for")
    ap.add_argument("--net-only", action="store_true", help="only Tailscale's control server from this network (the tailnet: tools/ts_api.py)")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    color = os.environ.get("SP_COLOR") == "1" or (os.environ.get("SP_COLOR") != "0" and not os.environ.get("NO_COLOR") and sys.stdout.isatty())
    try:
        facts = gather(machine=a.machine, net_only=a.net_only)
        findings = judge(facts, fresh=a.fresh, machine=a.machine)
    except Exception as e:      # a fault of this look itself says nothing about the settings
        why = f"the look itself broke off ({type(e).__name__}: {e})"
        if a.json:
            print(json.dumps({"cannot": why}))
        else:
            print(f"\n== Tailscale: could not be looked at ==\n   {why}.\n   (Nothing is wrong by that alone; the settings are just not verified from here.)")
        return 3
    if a.json:
        print(json.dumps({"facts": facts, "findings": findings, "verdict": verdict(findings)}, indent=1))
        return verdict(findings)
    return render(findings, fresh=a.fresh, color=color)


if __name__ == "__main__":
    sys.exit(main())
