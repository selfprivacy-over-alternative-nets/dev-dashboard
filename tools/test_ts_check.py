#!/usr/bin/env python3
"""Tests tools/ts_check.py (req 198) without the internet, a tailnet or the Tailscale app: the control server that answers,
that is blocked on this network, that cannot be asked at all; the app on this computer — not there, not running, logged
out, and logged in to a made-up tailnet in each state that matters (everything in place, MagicDNS / HTTPS certificates /
Funnel off, a machine named like the server left from an earlier install, an app too old to tell); what is said and where
to click; and that nothing of the tailnet is kept or printed (its name, an address, who is logged in). Then the wiring in
dash: the look comes before any question, stops the run when something is to be put right, and lets it go on when this
computer could not see the tailnet. Every value here is made up. Writes nothing.
  python3 tools/test_ts_check.py [./dash]"""
import contextlib, importlib.machinery, importlib.util, io, json, os, sys, types

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("ts_check", os.path.join(HERE, "ts_check.py"))
t = importlib.util.module_from_spec(spec)
spec.loader.exec_module(t)

ok = True


def check(name, cond, extra=""):
    global ok
    ok &= bool(cond)
    print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if extra and not cond else ""))


# ── 1. Tailscale itself, from this network ──────────────────────────────────────────────────────────────────────────────
print("== 1. does Tailscale answer from this network")
KEYS = '{"legacyPublicKey": "mkey:00", "publicKey": "mkey:11"}'


def web(control, elsewhere=(200, "")):
    def fetch(url, timeout=8):
        r = control if "tailscale.com" in url else elsewhere
        if isinstance(r, Exception):
            raise r
        return r
    return fetch


check("the control server answers with its key: reachable", t.net_look(web((200, KEYS))) == {"ok": True})
r = t.net_look(web(OSError("Name or service not known")))
check("no answer from Tailscale while another site answers: it is Tailscale that is blocked here", r["ok"] is False and r["elsewhere"] is True and "not known" in r["why"], str(r))
r = t.net_look(web(OSError("Network is unreachable"), OSError("Network is unreachable")))
check("no answer from anywhere: this computer is offline — nothing is said about Tailscale", r["ok"] is False and r["elsewhere"] is False, str(r))
r = t.net_look(web((200, "<html>Sign in to the hotel wifi</html>")))
check("an answer that is not the control server's (a wifi's sign-in page): not counted as Tailscale", r["ok"] is False and "HTTP 200" in r["why"], str(r))

# ── 2. the Tailscale app on this computer ───────────────────────────────────────────────────────────────────────────────
print("== 2. what the Tailscale app on this computer says")
SUFFIX = "tail0000.ts.net"                       # made up, like every name and address below


def peer(name, online=False, last="2026-10-11T08:00:00Z", suffix=SUFFIX, **more):
    return {"HostName": name.split("-")[0], "DNSName": f"{name}.{suffix}.", "Online": online, "LastSeen": last, "TailscaleIPs": ["100.64.0.9"], **more}


def status(peers=(), caps=("funnel", "https", "https://tailscale.com/cap/funnel-ports?ports=443,8443,10000"), cert=True, magic=True, capmap=True,
           state="Running", me="laptop"):
    self_ = peer(me, online=True, last="0001-01-01T00:00:00Z")
    if caps is not None:
        self_["CapMap" if capmap else "Capabilities"] = {c: None for c in caps} if capmap else list(caps)
    return {"Version": "1.90.0", "BackendState": state, "Self": self_, "MagicDNSSuffix": SUFFIX,
            "CurrentTailnet": {"Name": "someone@example.org", "MagicDNSSuffix": SUFFIX, "MagicDNSEnabled": magic},
            "CertDomains": [f"{me}.{SUFFIX}"] if cert else None,
            "Peer": {f"nodekey:{i:02x}": p for i, p in enumerate(peers)},
            "User": {"1": {"LoginName": "someone@example.org"}}}


def app(st=None, have=True, code=0, err=""):
    asked = []

    def run(argv, timeout=8):
        asked.append(argv)
        return code, (json.dumps(st, indent=2) if st is not None else ""), err
    return t.app_look(run=run, which=lambda n: "/usr/bin/tailscale" if have else None), asked


a, asked = app(have=False)
check("no Tailscale app on this computer: said, nothing run", a == {"have": False} and asked == [])
a, asked = app(code=1, err="failed to connect to local tailscaled; it doesn't appear to be running\n")
check("the app is there but its service does not run: not seen, with its own words", a["have"] and a["seen"] is False and "doesn't appear to be running" in a["why"], str(a))
check("…and it is only asked for its status (nothing is changed)", asked == [["/usr/bin/tailscale", "status", "--json"]], str(asked))
for st_name, why in (("NeedsLogin", "not logged in"), ("Stopped", "switched off"), ("NeedsMachineAuth", "waits for approval"), ("Starting", "not connected")):
    a, _ = app(status(state=st_name))
    check(f"the app in state {st_name}: its tailnet is not seen ({why})", a["seen"] is False and why in a["why"], str(a))
a, _ = app(status([peer("phone", True), peer("nas")]))
check("logged in, everything on, nothing named like the server", a["seen"] and a["magicdns"] is True and a["https"] is True and a["funnel"] is True and a["machines"] == [] and a["count"] == 3, str(a))
a, _ = app(status(capmap=False))
check("an app that lists its rights the older way (Capabilities): read the same", a["funnel"] is True and a["https"] is True, str(a))
a, _ = app(status(caps=("https",)))
check("no funnel right for this computer: Funnel is not allowed", a["funnel"] is False and a["https"] is True, str(a))
a, _ = app(status(caps=(), cert=False))
check("no certificate names and no https right: HTTPS certificates are off", a["https"] is False, str(a))
a, _ = app(status(caps=None, cert=False))
check("an app too old to list its rights: Funnel and HTTPS unknown, not 'off'", a["funnel"] is None and a["https"] is None, str(a))
a, _ = app(status(magic=False))
check("MagicDNS off is read", a["magicdns"] is False, str(a))
a, _ = app(status([peer("selfprivacy"), peer("selfprivacy-2", True), peer("selfprivacy", suffix="tail9999.ts.net"), peer("selfprivacy-old"), peer("myselfprivacy"), peer("phone")]))
check("machines named like the server: selfprivacy and selfprivacy-N of YOUR tailnet — not one shared in from another tailnet, not a longer name",
      [(m["name"], m["online"], m["last"]) for m in a["machines"]] == [("selfprivacy", False, "2026-10-11"), ("selfprivacy-2", True, "2026-10-11")], str(a["machines"]))
blob = json.dumps(a)
check("nothing of the tailnet is kept: not its name, not an address, not who is logged in", all(x not in blob for x in (SUFFIX, "tail0000", "100.64", "someone@", "example.org")), blob)
a, _ = app(None, code=0)
check("an answer that is no status at all: not seen, no crash", a["seen"] is False, str(a))

# ── 3. what it means for the run ────────────────────────────────────────────────────────────────────────────────────────
print("== 3. what is said, and where to click")
UP = {"ok": True}


def said(facts, fresh=True):
    f = t.judge(facts, fresh=fresh)
    o = io.StringIO()
    v = t.render(f, fresh=fresh, out=o)
    return f, v, o.getvalue()


f, v, txt = said({"tailscale": UP, "app": app(status([peer("phone", True)]))[0]})
check("everything seen and right → 0, 'the server can be installed'", v == 0 and all(x["level"] == "ok" for x in f) and "the server can be installed" in txt and "the name is free" in txt, txt)
f, v, txt = said({"tailscale": UP, "app": {"have": False}})
check("no app here → 3 (not everything could be looked at), never a ✗", v == 3 and not any(x["level"] == "bad" for x in f) and "the Tailscale app is not on this computer" in txt, txt)
check("…and it says where you see each point yourself: the Machines, DNS and Access controls pages, with what to look for",
      all(x in txt for x in (t.MACHINES, "no machine named selfprivacy", t.DNS, "Enable HTTPS", "MagicDNS on", t.ACLS, "Add Funnel to policy", "the install is not repeated")), txt)
f, v, txt = said({"tailscale": UP, "app": {"have": False}}, fresh=False)
check("…for a server that is installed already, the leftover-machine point is left out (the machine may be the server)", v == 3 and "no machine named" not in txt and t.DNS in txt, txt)
f, v, txt = said({"tailscale": UP, "app": app(status(state="NeedsLogin"))[0]})
check("the app logged out → 3, said with the same list", v == 3 and "not logged in" in txt and t.MACHINES in txt, txt)
f, v, txt = said({"tailscale": UP, "app": app(status([peer("selfprivacy"), peer("phone")]))[0]})
check("a machine named selfprivacy left in the tailnet, before a fresh install → 1: delete it, and where",
      v == 1 and "selfprivacy (offline, last seen 2026-10-11)" in txt and t.MACHINES in txt and "1 point to put right." in txt, txt)
f, v, txt = said({"tailscale": UP, "app": app(status([peer("selfprivacy", True), peer("selfprivacy-1")]))[0]})
check("…two of them, one still online: both named, 'delete them all', and what the online one is", v == 1 and "selfprivacy (online now), selfprivacy-1 (offline" in txt and "Delete them all" in txt and "still switched on" in txt, txt)
f, v, txt = said({"tailscale": UP, "app": app(status([peer("selfprivacy", True)]))[0]}, fresh=False)
check("…the same machine when the step runs on an installed server: a note, not a fault (it may be this server)", v == 0 and "this server, if it joined before" in txt, txt)
for kw, text, where, label in ((dict(cert=False, caps=("funnel",)), "HTTPS certificates are off", t.DNS, "Enable HTTPS"),
                               (dict(caps=("https",)), "Funnel is not allowed", t.ACLS, "Add Funnel to policy"),
                               (dict(magic=False), "MagicDNS is off", t.DNS, "Enable MagicDNS")):
    f, v, txt = said({"tailscale": UP, "app": app(status(**kw))[0]})
    check(f"{text} → 1, with the page and the button", v == 1 and text in txt and where in txt and label in txt and "SP_TS_CHECK=0" in txt, txt)
f, v, txt = said({"tailscale": UP, "app": app(status(caps=None, cert=False))[0]})
check("an app too old to tell: a note that the run checks it on the server — not a fault, not 'everything seen'", v == 0 and "too old to tell" in txt and "Funnel" in txt, txt)
f, v, txt = said({"tailscale": {"ok": False, "why": "Name or service not known", "elsewhere": True}, "app": {"have": False}})
check("Tailscale blocked on this network → 1: the server needs it from the same network", v == 1 and "blocked here" in txt and "controlplane.tailscale.com" in txt, txt)
f, v, txt = said({"tailscale": {"ok": False, "why": "Network is unreachable", "elsewhere": False}, "app": {"have": False}})
check("this computer offline → 3, not a fault of Tailscale", v == 3 and "no way out to the internet" in txt and not any(x["level"] == "bad" for x in f), txt)
f, v, txt = said({"tailscale": UP, "app": app(status([peer("selfprivacy")]))[0]})
check("nothing printed names the tailnet, an address or who is logged in", all(x not in txt for x in (SUFFIX, "100.64", "someone@")), txt)

# req 202: --net-only — only Tailscale from this network (the tailnet is looked at, and set right, through the API: tools/ts_api.py)
ran = []
f = t.gather(fetch=lambda url, timeout=8: (200, '{"publicKey": "mkey:x"}'), run=lambda argv, timeout=8: ran.append(argv) or (0, "{}", ""), which=lambda x: "/usr/bin/tailscale", net_only=True)
check("--net-only: the Tailscale app on this computer is not asked at all", ran == [] and f["app"] == {"have": None}, str(ran))
fs = t.judge(f, fresh=True)
check("--net-only: one finding — Tailscale answers — and exit 0, whatever the app would say", [x["level"] for x in fs] == ["ok"] and t.verdict(fs) == 0, str(fs))
fs = t.judge({"tailscale": {"ok": False, "why": "x", "elsewhere": True}, "app": {"have": None}}, fresh=True)
check("--net-only: Tailscale blocked from this network still stops the run (exit 1)", t.verdict(fs) == 1, str(fs))

# main(): the exit code, and --json
saved = t.gather
try:
    for facts, argv, want in (({"tailscale": UP, "app": app(status())[0]}, ["--fresh"], 0), ({"tailscale": UP, "app": app(status([peer("selfprivacy")]))[0]}, ["--fresh"], 1),
                              ({"tailscale": UP, "app": app(status([peer("selfprivacy")]))[0]}, [], 0), ({"tailscale": UP, "app": {"have": False}}, ["--fresh"], 3)):
        t.gather = lambda machine=t.MACHINE, _f=facts, **kw: _f
        with contextlib.redirect_stdout(io.StringIO()) as o:
            rc = t.main(argv)
        check(f"exit {want} for {argv or ['(an installed server)']} · {'app' if facts['app'].get('have') else 'no app'} · {len(facts['app'].get('machines') or [])} machine(s) named like the server", rc == want, f"{rc}")
    with contextlib.redirect_stdout(io.StringIO()) as o:
        rc = t.main(["--fresh", "--json"])
    j = json.loads(o.getvalue())
    check("--json: the facts, the findings and the verdict", rc == 3 and j["verdict"] == 3 and j["facts"]["app"] == {"have": False} and j["findings"])

    def boom(machine=t.MACHINE, **kw):
        raise RuntimeError("x")
    t.gather = boom
    with contextlib.redirect_stdout(io.StringIO()) as o:
        rc = t.main(["--fresh"])
    check("a fault of the look itself → 3 (could not look), never 'something to put right'", rc == 3 and "Nothing is wrong by that alone" in o.getvalue(), o.getvalue())
finally:
    t.gather = saved

# ── 4. the wiring in dash ───────────────────────────────────────────────────────────────────────────────────────────────
print("== 4. dash looks before it asks")
path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(HERE), "dash")
loader = importlib.machinery.SourceFileLoader("dash", path)
dspec = importlib.util.spec_from_loader("dash", loader)
d = importlib.util.module_from_spec(dspec)
loader.exec_module(d)
os.environ["SP_KEEPASS_ASK"] = "0"   # (req 216: an install line here chooses no KeePass database — never its questions on the screen)
import tempfile as _tf, atexit as _ax, shutil as _sh; d.RUN_LOGS = _tf.mkdtemp(prefix="dash-run-logs-"); _ax.register(_sh.rmtree, d.RUN_LOGS, True)   # (req 216: never the real run logs)
if not hasattr(d, "tailscale_first"):
    check("dash looks at Tailscale before it asks (tailscale_first)", False, "this dash has no tailscale_first")
else:
    cat = d.load_catalog()
    TS = d.entry_by_id(cat, "reach.tailscale")
    check("the catalog's Tailscale route names the look, and the tool is in this checkout", TS.get("look_first") == "tools/ts_check.py" and os.path.isfile(os.path.join(d.ROOT, TS["look_first"])))

    def args(**over):
        return types.SimpleNamespace(**{**dict(to_usb="/dev/sdz", domain="selfprivacy.box", wifi="HomeWifi", on=None, env=[], reach="tailscale", name=None, ids=["install"], allow_dirty=False), **over})

    def run(rc, seen):
        def f(argv):
            seen.append(argv)
            return rc
        return f
    os.environ.pop("SP_TS_CHECK", None)
    LINE = ["run", "install", "--to-usb", "/dev/sdz", "--domain", "selfprivacy.box", "--wifi", "Home Wifi", "--reach", "tailscale"]
    seen, o = [], []
    check("a USB install line with --reach tailscale: the look runs — told that the server is not installed yet (--fresh), and (req 202) only at Tailscale from "
          "this network (--net-only: the tailnet is set up through the API) — and the run goes on when all is right",
          d.tailscale_first(args(), cat, run=run(0, seen), out=o.append) is True and len(seen) == 1 and seen[0][1].endswith("tools/ts_check.py")
          and seen[0][2:] == ["--fresh", "--net-only"] and o == [], str((seen, o)))
    seen, o = [], []
    r = d.tailscale_first(args(), cat, run=run(1, seen), out=o.append, argv=LINE)
    txt = d.strip_ansi("\n".join(o))
    check("something to put right stops the run — and says what was not done yet", r is False and "nothing asked, /dev/sdz not written, no disk erased" in txt, txt)
    check("…the very line to run again (a wifi name with a space stays one word)", "./dash run install --to-usb /dev/sdz --domain selfprivacy.box --wifi 'Home Wifi' --reach tailscale" in txt, txt)
    check("…and the way to install now and make it reachable later: the line without --reach, then the make-reachable line",
          "./dash run install --to-usb /dev/sdz --domain selfprivacy.box --wifi 'Home Wifi'\n" in txt and "./dash run reach.tailscale --on usb-0d --ip <BOX_LAN_IP> --key <SSH_KEY>" in txt, txt)
    seen, o = [], []
    check("Tailscale could not be asked from here (3): said — the tailnet is looked at through the API once the token is given — and the run goes on",
          d.tailscale_first(args(), cat, run=run(3, seen), out=o.append) is True and "the run goes on" in "\n".join(o) and "through Tailscale's API" in "\n".join(o), "\n".join(o))
    seen, o = [], []
    one = args(to_usb=None, domain=None, wifi=None, reach=None, ids=["reach.tailscale"])
    check("the make-reachable step on its own: looked at too — without --fresh (the server may be in the tailnet already)",
          d.tailscale_first(one, cat, run=run(0, seen), out=o.append) is True and len(seen) == 1 and seen[0][2:] == ["--net-only"], str(seen))
    seen, o = [], []
    r = d.tailscale_first(one, cat, run=run(1, seen), out=o.append, argv=["run", "reach.tailscale", "--on", "usb-0d", "--ip", "192.0.2.10", "--key", "/k"])
    check("…stopped there: nothing was sent to the server, and its line to run again", r is False and "nothing sent to the server" in "\n".join(o)
          and "./dash run reach.tailscale --on usb-0d --ip 192.0.2.10 --key /k" in "\n".join(o) and "without --reach" not in "\n".join(o), "\n".join(o))
    seen, o = [], []
    check("a Cloudflare line, an install without --reach, another step: Tailscale is not looked at",
          d.tailscale_first(args(reach="cloudflare", name="buy", domain="example.org"), cat, run=run(1, seen), out=o.append) is True
          and d.tailscale_first(args(reach=None), cat, run=run(1, seen), out=o.append) is True
          and d.tailscale_first(args(to_usb=None, reach=None, ids=["reach.portfwd-buy"]), cat, run=run(1, seen), out=o.append) is True and not seen, str(seen))
    seen, o = [], []
    os.environ["SP_CF_CHECK"] = "1"
    check("…and the look at Cloudflare is not made for a Tailscale line (its tool takes a domain; this one has only a placeholder)",
          d.cloudflare_first(args(), cat, run=run(1, seen), out=o.append) is True and not seen, str(seen))
    os.environ.pop("SP_CF_CHECK", None)
    os.environ["SP_TS_CHECK"] = "0"
    seen = []
    check("SP_TS_CHECK=0 (the app here is logged in to another tailnet than the key's): nothing is looked at", d.tailscale_first(args(), cat, run=run(1, seen), out=o.append) is True and not seen)
    os.environ.pop("SP_TS_CHECK", None)
    import inspect
    body = inspect.getsource(getattr(d, "_cmd_run", d.cmd_run))   # (req 216: cmd_run closes the run's log around it)
    check("in a run the look comes after the checkouts' check and before every question (the KeePass password, the drive, the secrets)",
          0 < body.index("checks_first(") < body.index("tailscale_first(") < body.index("KeePass(") < body.index("install_run_prep(") < body.index("ask_secrets("))
    check("req 202: the tailnet is set up after the token's question (install_reach_prep / ask_secrets) and before anything runs (run_entry)"
          " — through route_api_setup, the one door for a route's company's API (req 206)",
          body.index("install_reach_prep(") < body.index("route_api_setup(") < body.index("run_entry(")
          and body.index("ask_secrets(") < body.rindex("route_api_setup(") < body.index("run_entry(")
          and "tailscale_setup" in inspect.getsource(d.route_api_setup))

print("\nall good" if ok else "\nPROBLEMS")
sys.exit(0 if ok else 1)
