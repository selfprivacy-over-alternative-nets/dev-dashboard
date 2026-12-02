#!/usr/bin/env python3
"""Tests dash's VPN axis (req 191) without a box, a VPN account or IPv6: the setup diagram's VPN toggle — four levels — as a matrix
axis (alignment), where --vpn is taken and where it is refused, what the Mullvad app's answer is read as, how an IPv6 connection
attempt from this computer is classified, how the box's tunnel is read, every decision of the level check (a claim the facts
contradict, a derived level, a tunnel on the box that must be named, a computer with no IPv6 way out), the route check knowing the
level, that no address ever reaches the evidence, and the wiring: refused before the app runs, the level onto the record and into
the recorded command, a wrapped command, a manual `report` must say it. Every probe is stood in for; the last part only PRINTS what
this computer really answers. Writes nothing.
  python3 tools/test_vpn_gate.py ./dash"""
import contextlib, copy, importlib.machinery, importlib.util, io, json, re, sys, types

sys.dont_write_bytecode = True   # no __pycache__ next to dash
path = sys.argv[1] if len(sys.argv) > 1 else "./dash"
loader = importlib.machinery.SourceFileLoader("dash", path)
spec = importlib.util.spec_from_loader("dash", loader)
d = importlib.util.module_from_spec(spec)
loader.exec_module(d)

ok = True


def check(name, cond, extra=""):
    global ok
    ok &= bool(cond)
    print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if extra else ""))


cat = d.load_catalog()
rows = {r["id"]: r for r in cat["reach_rows"]}
L3 = next(t for t in cat["tests"] if t["id"] == "L3.connect.desktop")
L1 = next(t for t in cat["tests"] if t.get("level") == "L1")
REACH = next(e for e in cat["reaches"] if e["id"] == "reach.ipv6-duckdns")
ALL = ["off", "v6", "pf", "v6pf"]

print("== 1. the VPN toggle is a matrix axis, aligned with the diagram")
check("the catalog matches the diagram (./dash setups --check)", d.diagram_alignment(cat) == [], d.diagram_alignment(cat))
check("the catalog's levels, in the diagram's order", [v["id"] for v in cat["setup_map"]["vpns"]] == ALL)
c2 = copy.deepcopy(cat)
next(r for r in c2["setup_map"]["reaches"] if r["id"] == "portfwd")["vpns"] = ALL
check("a reach whose VPN choices differ from the diagram's is a mismatch", any("Reach=portfwd: diagram VPN choices" in m for m in d.diagram_alignment(c2)))
c2 = copy.deepcopy(cat)
next(m for m in c2["setup_map"]["methods"] if m["id"] == "vm")["vpns"] = ALL
check("an install method whose VPN choices differ is a mismatch", any("Install=vm: diagram VPN choices" in m for m in d.diagram_alignment(c2)))
c2 = copy.deepcopy(cat)
c2["setup_map"]["vpns"][1]["label"] = "Some VPN"
check("a level's label that differs is a mismatch", any("toggle 'vpn'" in m for m in d.diagram_alignment(c2)))
c2 = copy.deepcopy(cat)
c2["setup_map"]["vpns"].reverse()
check("the diagram's default (no VPN) must be the catalog's first entry", any("default" in m and "'vpn'" in m for m in d.diagram_alignment(c2)))

print("== 2. where the diagram offers it: Direct IPv6 (all four) and Port-forward (three), the box views")
check("ipv6 on usb-0a: the four levels", d.vpns_of("ipv6", "usb-0a", cat) == ALL)
check("portfwd on cable-0b: off, pf, v6pf", d.vpns_of("portfwd", "cable-0b", cat) == ["off", "pf", "v6pf"])
check("ipv6 / portfwd on the VM: none", d.vpns_of("ipv6", "vm", cat) == [] and d.vpns_of("portfwd", "vm", cat) == [])
check("tailscale / cloudflare / onion on a box: none", all(d.vpns_of(r, "cable-0a", cat) == [] for r in ("tailscale", "cloudflare", "onion")))

print("== 3. --vpn, args only")
r6, rpf, ronion = rows["ipv6-duckdns"], rows["portfwd-duckdns"], rows["onion"]
check("an L3 flow over ipv6 on a box: four choices, --vpn may be left out", d.resolve_vpn(L3, r6, "usb-0a", None, cat) == (ALL, None))
check("--vpn v6 / pf / v6pf there are taken", all(d.resolve_vpn(L3, r6, "usb-0a", v, cat) == (ALL, None) for v in ("v6", "pf", "v6pf")))
ch, why = d.resolve_vpn(L3, r6, "usb-0a", "mullvad", cat)
check("an old value (mullvad) is refused, with the choices", ch is None and "off | v6 | pf | v6pf" in why, why)
check("--vpn pf over port-forward is taken", d.resolve_vpn(L3, rpf, "usb-0a", "pf", cat) == (["off", "pf", "v6pf"], None))
ch, why = d.resolve_vpn(L3, rpf, "usb-0a", "v6", cat)
check("--vpn v6 over port-forward is refused: the diagram offers no 'IPv6 only' there", ch is None and "off | pf | v6pf" in why, why)
ch, why = d.resolve_vpn(L3, ronion, "vm", "pf", cat)
check("--vpn over .onion is refused", ch is None and "has no VPN choice" in why, why)
ch, why = d.resolve_vpn(L3, r6, "vm", "pf", cat)
check("--vpn on the VM is refused: no VPN in that view", ch is None and "no VPN in the vm view" in why, why)
ch, why = d.resolve_vpn(L1, None, None, "pf", cat)
check("a test without a visitor takes no --vpn", ch is None and "takes no --vpn" in why, why)
ch, why = d.resolve_vpn(REACH, r6, "usb-0a", "pf", cat)
check("a make-reachable step takes no --vpn (it configures the box)", ch is None and "takes no --vpn" in why, why)
check("without --vpn the other routes simply have no VPN axis", d.resolve_vpn(L3, rows["tailscale"], "usb-0a", None, cat) == ([], None))

print("== 4. the Mullvad app's answer (never an address)")
ADDR = "203.0.113.77"   # a documentation address standing in for this computer's public IP in the app's output
J_OFF = json.dumps({"state": "disconnected", "details": {"location": {"ipv4": ADDR, "ipv6": None, "mullvad_exit_ip": False, "hostname": None, "city": "Somewhere", "country": "Nowhere"}, "locked_down": False}})
J_ON6 = json.dumps({"state": "connected", "details": {"endpoint": {"address": ADDR + ":51820"}, "location": {"ipv4": ADDR, "ipv6": "2001:db8::77", "mullvad_exit_ip": True, "hostname": "xx-yyy-wg-001", "city": "Somewhere", "country": "Nowhere"}}})
J_ON4 = json.dumps({"state": "connected", "details": {"location": {"ipv4": ADDR, "ipv6": None, "mullvad_exit_ip": True, "hostname": "xx-yyy-wg-001"}}})
cli = lambda js=None, txt="": (lambda argv: (0, js) if "--json" in argv and js is not None else (2, "") if "--json" in argv else (0, txt))
check("disconnected (JSON)", d.mullvad_state(cli(J_OFF)) == ("disconnected", {"exit": False, "ipv6": False, "relay": None}))
check("connected with an IPv6 exit (JSON)", d.mullvad_state(cli(J_ON6)) == ("connected", {"exit": True, "ipv6": True, "relay": "xx-yyy-wg-001"}))
check("connected, no IPv6 exit seen (JSON)", d.mullvad_state(cli(J_ON4)) == ("connected", {"exit": True, "ipv6": False, "relay": "xx-yyy-wg-001"}))
check("an app without --json: the first word of `mullvad status`", d.mullvad_state(cli(None, f"Connected to xx-yyy-wg-001 in Somewhere\n    Visible location: Nowhere. IPv4: {ADDR}\n"))[0] == "connected")
check("…and Disconnected", d.mullvad_state(cli(None, "Disconnected\n"))[0] == "disconnected")
check("an app that does not answer: unknown", d.mullvad_state(lambda argv: (1, "")) == ("unknown", {}))
for js in (J_OFF, J_ON6, J_ON4):
    st, facts = d.mullvad_state(cli(js))
    check(f"no address in the facts ({st})", ADDR not in json.dumps(facts) and "2001:db8" not in json.dumps(facts), facts)

print("== 5. an IPv6 connection attempt from this computer, classified")
import errno, socket
real_gai = d.socket.getaddrinfo
d.socket.getaddrinfo = lambda *a, **k: [(socket.AF_INET6, socket.SOCK_STREAM, 6, "", ("2001:db8::1", 443, 0, 0))]


def failing(code):
    def f(sockaddr, tmo):
        raise OSError(code, "stood in")
    return f


for code, want in ((errno.ENETUNREACH, "no-route"), (errno.EADDRNOTAVAIL, "no-route"), (errno.EPERM, "blocked"), (errno.EACCES, "blocked"),
                   (errno.ECONNREFUSED, "refused"), (errno.ETIMEDOUT, "timeout"), (errno.EHOSTUNREACH, "unreachable"), (errno.EPIPE, "error")):
    got = d.client_ipv6_way("api.example.org", connect=failing(code))
    check(f"{errno.errorcode[code]} → {want}", got[0] == want, got)
check("a connection that opens → ok", d.client_ipv6_way("api.example.org", connect=lambda s, t: None) == ("ok", ""))


def timing_out(sockaddr, tmo):
    raise socket.timeout("stood in")


check("a socket timeout → timeout", d.client_ipv6_way("api.example.org", connect=timing_out)[0] == "timeout")


def no_name(*a, **k):
    raise socket.gaierror(-2, "stood in")


d.socket.getaddrinfo = no_name
check("a name without an IPv6 address → no-aaaa", d.client_ipv6_way("api.example.org", connect=lambda s, t: None) == ("no-aaaa", ""))
d.socket.getaddrinfo = real_gai

print("== 5b. the box's tunnel (a WireGuard interface), read over SSH")
T = {"kind": "box", "ip": "192.0.2.10", "key": "/dev/null"}
check("an interface listed → up", d.box_tunnel_up(T, box=lambda cmd: "wg0 _ok") is True)
check("none listed → down", d.box_tunnel_up(T, box=lambda cmd: "_ok") is False)
check("the box did not answer → unknown", d.box_tunnel_up(T, box=lambda cmd: None) is None)
check("an answer without the marker (a broken shell) → unknown", d.box_tunnel_up(T, box=lambda cmd: "bash: ip: command not found") is None)

print("== 6. the level check: every decision")
S = lambda state, **facts: (lambda: (state, {"exit": None, "ipv6": False, "relay": None, **facts}))
W = lambda w, e="": (lambda host: (w, e))
TUN = lambda v: (lambda: v)
cases = [   # (what, --vpn, the app here, IPv6 from here, the box's tunnel, reach, → ok, value, a word of the reason)
    ("no VPN, native IPv6, no tunnel", None, S("disconnected"), W("ok"), TUN(False), "ipv6", True, "off", ""),
    ("no VPN app at all, native IPv6, the box unreadable", None, S("absent"), W("ok"), TUN(None), "ipv6", True, "off", ""),
    ("--vpn off, agreed", "off", S("disconnected"), W("ok"), TUN(False), "ipv6", True, "off", ""),
    ("connected with IPv6 in the tunnel, --vpn left out: derived v6", None, S("connected", exit=True, ipv6=True), W("ok"), TUN(False), "ipv6", True, "v6", ""),
    ("--vpn v6, Mullvad here", "v6", S("connected", exit=True, ipv6=True), W("ok"), TUN(False), "ipv6", True, "v6", ""),
    ("--vpn v6, a tunnel on the box (IPv6 in through it), this computer has IPv6 of its own", "v6", S("disconnected"), W("ok"), TUN(True), "ipv6", True, "v6", ""),
    ("--vpn v6, but no VPN anywhere", "v6", S("disconnected"), W("ok"), TUN(False), "ipv6", False, None, "no VPN is in play"),
    ("--vpn v6, but no mullvad command and no tunnel", "v6", S("absent"), W("ok"), TUN(False), "ipv6", False, None, "no `mullvad` command"),
    ("--vpn off, but this computer IS on Mullvad", "off", S("connected", exit=True), W("ok"), TUN(False), "ipv6", False, None, "mullvad disconnect"),
    ("--vpn off, but the box has a tunnel up", "off", S("disconnected"), W("ok"), TUN(True), "ipv6", False, None, "VPN tunnel up"),
    ("--vpn left out while the box has a tunnel: say which level", None, S("disconnected"), W("ok"), TUN(True), "ipv6", False, None, "say which level"),
    ("connected, but the exit is not Mullvad's", "v6", S("connected", exit=False), W("ok"), TUN(False), "ipv6", False, "v6", "not one of Mullvad's"),
    ("--vpn pf: the box's tunnel, no IPv6 needed here", "pf", S("disconnected"), W("no-route", "ENETUNREACH"), TUN(True), "ipv6", True, "pf", ""),
    ("--vpn pf, but the box has no tunnel", "pf", S("disconnected"), W("ok"), TUN(False), "ipv6", False, None, "no VPN tunnel up"),
    ("--vpn pf, but the box could not be read", "pf", S("disconnected"), W("ok"), TUN(None), "ipv6", False, None, "could not read"),
    ("--vpn v6pf with the tunnel; Mullvad here changes nothing", "v6pf", S("connected", exit=True), W("ok"), TUN(True), "ipv6", True, "v6pf", ""),
    ("--vpn pf on the port-forward route", "pf", S("disconnected"), W("ok"), TUN(True), "portfwd", True, "pf", ""),
    ("no VPN on the port-forward route from an IPv4-only computer: fine (the route is IPv4)", "off", S("disconnected"), W("no-route", "ENETUNREACH"), TUN(False), "portfwd", True, "off", ""),
    ("no VPN on Direct IPv6 from an IPv4-only computer (the friend on the IPv4-only phone)", None, S("disconnected"), W("no-route", "ENETUNREACH"), TUN(False), "ipv6", False, "off", "IPv4-only"),
    ("on Mullvad, IPv6 inside the tunnel off", "v6", S("connected", exit=True), W("no-route", "ENETUNREACH"), TUN(False), "ipv6", False, "v6", "mullvad tunnel set ipv6 on"),
    ("the box's tunnel brings IPv6 to the box, not here", "v6", S("disconnected"), W("no-route", "ENETUNREACH"), TUN(True), "ipv6", False, "v6", "not to this computer"),
    ("a way out exists, the box refuses: the app run will show it", "v6", S("connected", exit=True, ipv6=True), W("refused", "ECONNREFUSED"), TUN(False), "ipv6", True, "v6", ""),
]
for what, arg, st, way, tun, reach, want_ok, want_val, word in cases:
    got_ok, val, ev, why = d.verify_client_vpn(ALL if reach == "ipv6" else ["off", "pf", "v6pf"], arg, "api.example.org", state=st, way=way, tunnel=tun, reach=reach)
    check(what, got_ok == want_ok and val == want_val and word in why, f"{got_ok} {val} {why[:110]}")
got_ok, val, ev, why = d.verify_client_vpn(ALL, None, "api.example.org", state=S("connected", exit=True, ipv6=True, relay="xx-yyy-wg-001"), way=W("ok"), tunnel=TUN(False), reach="ipv6")
check("the evidence says what was found, and that it was derived",
      ev == {"mullvad": "connected", "mullvad_exit": True, "exit_ipv6": True, "relay": "xx-yyy-wg-001", "box_tunnel": False, "vpn": "v6", "derived": True, "client_ipv6": "ok"}, ev)
got_ok, val, ev, why = d.verify_client_vpn(ALL, "pf", "api.example.org", state=S("disconnected"), way=W("ok"), tunnel=TUN(True), reach="ipv6")
check("…and with --vpn pf: not derived, the box's tunnel, no IPv6 attempt from here", ev.get("derived") is False and ev.get("box_tunnel") is True and "client_ipv6" not in ev, ev)

print("== 6b. the route check knows the level")
import subprocess as real_sp


def route(row_id, domain, A, AAAA, box_answers, vpn=None):
    d._doh = lambda name, rtype: {"A": A, "AAAA": AAAA}[rtype]

    def fake_run(cmd, **k):
        c = cmd[-1]
        out = next((v for key, v in box_answers.items() if key in c), "")
        return types.SimpleNamespace(stdout=out, stderr="", returncode=0 if out else 255)
    d.subprocess = types.SimpleNamespace(run=fake_run)
    try:
        return d.verify_reach_route({"https_domain": f"api.{domain}", "ip": "192.0.2.10", "key": "/dev/null"}, rows[row_id], vpn=vpn)
    finally:
        d.subprocess = real_sp


PUB4, VPN4, V6 = "81.204.10.7", "94.212.5.9", "2a02:a46a:1::42"   # (as test_reach_route.py: the documentation ranges are not "global" to ipaddress, which the check relies on)
up4 = {"api.ipify.org": PUB4}; up6 = {"ip -6 addr": f"fe80::1\n{V6}"}
check("portfwd + pf: the A is the VPN's address, not what the box sees as its own → ok", route("portfwd-buy", "example.nl", [VPN4], [], up4, "pf")[0])
check("portfwd + pf: no A at all → refused", not route("portfwd-buy", "example.nl", [], [], up4, "pf")[0])
check("portfwd + pf: a private A → refused", not route("portfwd-buy", "example.nl", ["192.168.1.9"], [], up4, "pf")[0])
check("portfwd without a VPN: the A must be the box's own public IPv4 (as before)", not route("portfwd-buy", "example.nl", [VPN4], [], up4)[0] and route("portfwd-buy", "example.nl", [PUB4], [], up4)[0])
check("ipv6 + pf: the AAAA is the box's AND an A exists → ok", route("ipv6-buy", "example.nl", [VPN4], [V6], up6, "pf")[0])
check("ipv6 + pf: no A → refused (the IPv4 way in is missing)", not route("ipv6-buy", "example.nl", [], [V6], up6, "pf")[0])
check("ipv6 + v6: the AAAA (the tunnel's) is on the box → ok, no A needed", route("ipv6-buy", "example.nl", [], [V6], up6, "v6")[0])
check("ipv6 + v6pf: the AAAA on the box and a public A → ok", route("ipv6-duckdns", "me.duckdns.org", [VPN4], [V6], up6, "v6pf")[0])

print("== 7. the diagram view of a run")
check("…;vpn=v6 where the diagram offers it", d.diagram_view("usb-0a", "ipv6-duckdns", cat, vpn="v6") == "method=usb;net=0a;reach=ipv6;name=duckdns;vpn=v6")
check("…;vpn=pf on the port-forward route", d.diagram_view("cable-0a", "portfwd-buy", cat, vpn="pf") == "method=cable;net=0a;reach=portfwd;name=buy;vpn=pf")
check("no vpn= for a level the view does not offer (v6 on port-forward)", d.diagram_view("usb-0a", "portfwd-duckdns", cat, vpn="v6") == "method=usb;net=0a;reach=portfwd;name=duckdns")
check("no vpn= on the VM, nor when the run recorded none", d.diagram_view("vm", "ipv6-duckdns", cat, vpn="pf") == "method=vm;reach=ipv6;name=duckdns" and d.diagram_view("usb-0a", "ipv6-duckdns", cat) == "method=usb;net=0a;reach=ipv6;name=duckdns")

print("== 8. the wiring: refused before the app runs; the level onto the record")
target = {"kind": "box", "setup": "usb-0a", "ip": "192.0.2.10", "key": "/dev/null", "token": "t", "socks": 9050, "onion": None, "https_domain": "api.example.org"}
d.resolve_backend_target = lambda *a, **k: dict(target)
seen = {}
d.verify_reach_route = lambda t, row, vpn=None: (seen.update({"vpn": vpn}) or True, {"host": t["https_domain"]}, "")
d._sh = lambda *a, **k: types.SimpleNamespace(returncode=0, stdout="", stderr="")
d._backend_install_id = lambda t: ""
d._port_open = lambda *a, **k: False
ran = []


def fake_flutter(address, token, pf, **k):
    ran.append(k)
    return {"run_id": "r1", "status": "pass"}


d.run_l3_flutter = fake_flutter
marked = {}
d.mark_record = lambda run_id, **f: marked.update(f)


def dispatch(vpn, st, way, tun, row="ipv6-duckdns", argv=("run", "L3.connect.desktop")):
    ran.clear(); marked.clear(); seen.clear()
    d.mullvad_state = st
    d.client_ipv6_way = way
    d.box_tunnel_up = lambda t: tun
    base = {"reach_row": row, "state_hash": "s", "cmd_full": "./dash " + " ".join(argv)}
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        rec = d._dispatch_l3(L3, "https", "usb-0a", "192.0.2.10", ["KEY=/dev/null", "API_TOKEN=t"], False, base,
                             reach=rows[row]["reach"], reach_name=rows[row]["name"], vpn=vpn, vpn_choices=d.vpns_of(rows[row]["reach"], "usb-0a", cat))
    return rec, out.getvalue(), base


rec, out, base = dispatch(None, S("disconnected"), W("no-route", "ENETUNREACH"), False)
check("an IPv4-only computer without a VPN: refused, the app never started, nothing recorded",
      rec is None and not ran and not marked and "vpn not verified" in out and "no false app failure is recorded" in out)
check("…and the way out is named, in full", "mullvad tunnel set ipv6 on && mullvad connect" in out and "--vpn v6" in out)
rec, out, base = dispatch("pf", S("disconnected"), W("ok"), False)
check("--vpn pf while the box has no tunnel: refused before the app runs", rec is None and not ran and "no VPN tunnel up" in out)
rec, out, base = dispatch(None, S("connected", exit=True, ipv6=True, relay="xx-yyy-wg-001"), W("ok"), False)
m = (ran[0].get("marks") or {}) if ran else {}
check("connected with IPv6: the app runs; vpn=v6 is derived, printed and put on every attempt's record",
      rec and len(ran) == 1 and m.get("vpn") == "v6" and m.get("vpn_evidence", {}).get("derived") is True and "vpn: v6 (derived" in out, m)
check("…its diagram view ends in ;vpn=v6 and the recorded command gets the derived flag written out",
      m.get("diagram_view") == "method=usb;net=0a;reach=ipv6;name=duckdns;vpn=v6" and m.get("cmd_full", "").endswith(" --vpn v6"), (m.get("diagram_view"), m.get("cmd_full")))
rec, out, base = dispatch("pf", S("disconnected"), W("no-route", "ENETUNREACH"), True, argv=("run", "L3.connect.desktop", "--vpn", "pf"))
m = (ran[0].get("marks") or {}) if ran else {}
check("--vpn pf with the box's tunnel, from an IPv4-only computer: runs (the IPv4 way in is the VPN's), recorded as pf, the command as typed",
      rec and m.get("vpn") == "pf" and m.get("vpn_evidence", {}).get("box_tunnel") is True and m.get("cmd_full") == "./dash run L3.connect.desktop --vpn pf" and "as --vpn says" in out, m)
check("…and the route check was told the level", seen.get("vpn") == "pf", seen)
rec, out, base = dispatch("off", S("disconnected"), W("ok"), False, row="portfwd-duckdns", argv=("run", "L3.connect.desktop", "--vpn", "off"))
m = (ran[0].get("marks") or {}) if ran else {}
check("--vpn off on the port-forward route: runs, recorded as off, its diagram view ends in ;vpn=off",
      rec and m.get("vpn") == "off" and m.get("diagram_view") == "method=usb;net=0a;reach=portfwd;name=duckdns;vpn=off", m)
check("no address anywhere in what is recorded", not re.search(r"\d+\.\d+\.\d+\.\d+|[0-9a-f]{1,4}:[0-9a-f:]{4,}", json.dumps(m.get("vpn_evidence"))), m.get("vpn_evidence"))

print("== 8b. a wrapped command (no app run to check against): the Mullvad app's word is recorded")


class Stop(Exception):
    pass


def stop(*a, **k):
    raise Stop()


def wrapped(vpn, st, row="ipv6-duckdns"):
    e = dict(L3, cmd="true")   # ./dash wrap L3.connect.desktop … -- true
    d.mullvad_state = st
    real_git, d.git_state = d.git_state, stop   # stop right after the argument checks: nothing runs, nothing is recorded
    out = io.StringIO()
    try:
        with contextlib.redirect_stdout(out):
            d.run_entry(e, net="https", method="usb-0a", reach=rows[row]["reach"], reach_name=rows[row]["name"], extra_env=["KEY=/dev/null"], vpn=vpn)
    except Stop:
        return out.getvalue(), True
    finally:
        d.git_state = real_git
    return out.getvalue(), False


out, reached = wrapped(None, S("connected", exit=True))
check("--vpn left out while connected: derived as v6, and said so", reached and "vpn: v6 (derived from the Mullvad app on this computer)" in out, out.strip()[-90:])
out, reached = wrapped(None, S("disconnected"))
check("…while disconnected: off", reached and "vpn: off (derived" in out, out.strip()[-60:])
out, reached = wrapped("pf", S("disconnected"))
check("--vpn pf given: recorded as given, not checked on the box", reached and "vpn: pf (as --vpn says; a wrapped command" in out, out.strip()[-70:])
out, reached = wrapped("off", S("connected", exit=True))
check("--vpn off while connected: refused", not reached and "mullvad disconnect" in out, out.strip()[-70:])
out, reached = wrapped("v6", S("disconnected"), row="portfwd-duckdns")
check("--vpn v6 on the port-forward route stops it before anything runs", not reached and "--vpn must be one of" in out, out.strip()[-80:])

print("== 9. a manual result must say it")


def report(*extra):
    args = types.SimpleNamespace(id="L3.connect.desktop", status="pass", duration=10.0, error="", config="", net="https", on="usb-0a",
                                 reach="ipv6", name="duckdns", env=None, host=None, ip=None, key=None, vpn=None)
    for k, v in zip(extra[::2], extra[1::2]):
        setattr(args, k, v)
    recs = []
    d.append_record = recs.append
    d.alignment_gate = lambda c=None: ""
    out = io.StringIO()
    try:
        with contextlib.redirect_stdout(out):
            d.cmd_report(args)
        return recs, ""
    except SystemExit as ex:
        return recs, str(ex)


recs, err = report()
check("report over ipv6 without --vpn: refused, with the four choices", not recs and "--vpn off|v6|pf|v6pf is required" in err, err)
recs, err = report("vpn", "pf")
check("report --vpn pf: recorded with the level and its diagram view", len(recs) == 1 and recs[0]["vpn"] == "pf" and recs[0]["diagram_view"].endswith(";vpn=pf"), err or recs[0].get("diagram_view"))
recs, err = report("reach", "portfwd")
check("report over port-forward without --vpn: refused too now (the diagram offers levels there)", not recs and "--vpn off|pf|v6pf is required" in err, err)
recs, err = report("reach", "portfwd", "vpn", "v6")
check("report --vpn v6 over port-forward: refused", not recs and "must be one of" in err, err)
recs, err = report("reach", "portfwd", "vpn", "off")
check("report --vpn off over port-forward: recorded", len(recs) == 1 and recs[0]["vpn"] == "off" and recs[0]["diagram_view"].endswith(";vpn=off"), err)
recs, err = report("reach", "tailscale", "name", None)
check("report over Tailscale: no VPN axis, nothing required", len(recs) == 1 and recs[0]["vpn"] is None, err)

print("== 10. this computer, for information (nothing asserted about its network)")
loader.exec_module(d)   # the real probes again
st, facts = d.mullvad_state()
print(f"     the Mullvad app here says: {st} {facts}")
way = d.client_ipv6_way("one.one.one.one")
print(f"     IPv6 from here to one.one.one.one:443: {way[0]}" + (f" ({way[1]})" if way[1] else ""))
check("both answers are ones dash knows", st in ("connected", "disconnected", "connecting", "disconnecting", "error", "absent", "unknown")
      and way[0] in ("ok", "no-aaaa", "no-route", "blocked", "refused", "timeout", "unreachable", "error"))

print("ALL PASS" if ok else "SOME FAILED")
sys.exit(0 if ok else 1)
