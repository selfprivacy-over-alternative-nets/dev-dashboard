#!/usr/bin/env python3
"""Tests req 217 without a stick, a server or the network — dash's part of an install line's screen from step 8 on: the route after
the install is a step of the install line (run_entry's `step`): its look at the server is step 11 ("Checking what actually was
installed"), its own checks go on from 12 (SP_STEP), and it shows the short version as the install does (SP_RUN_LOG; its "▶ …" and
"pass …" lines, and "then — make it reachable …", into the run's log); an install line where everything passed keeps "Done. N/N pass"
for the log, one where something failed shows it. The step's side (tools/add-cloudflare.sh) is tested in tools/test_ts_reach.sh and
tools/test_cf_reach.sh, the commands at the end in tools/test_app_at_end.py. Writes only in temporary folders of its own.
  python3 tools/test_short_end.py ./dash"""
import contextlib, glob, re, importlib.machinery, importlib.util, io, os, sys, tempfile, shutil, atexit, types

sys.dont_write_bytecode = True   # no __pycache__ next to dash
path = sys.argv[1] if len(sys.argv) > 1 else "./dash"
loader = importlib.machinery.SourceFileLoader("dash", path)
spec = importlib.util.spec_from_loader("dash", loader)
d = importlib.util.module_from_spec(spec)
loader.exec_module(d)
os.environ["SP_KEEPASS_ASK"] = "0"   # (req 216: an install line here chooses no KeePass database — never its questions on the screen)
d.RUN_LOGS = tempfile.mkdtemp(prefix="dash-run-logs-"); atexit.register(shutil.rmtree, d.RUN_LOGS, True)   # (never the real run logs)
bad = 0


def check(name, cond, extra=""):
    global bad
    print(("ok   " if cond else "FAIL ") + name + (f"  [{extra}]" if extra and not cond else ""))
    bad += not cond


def plain(s):
    return d.strip_ansi(s)


def newest_log():
    logs = sorted(glob.glob(os.path.join(d.RUN_LOGS, "*.log")), key=os.path.getmtime)
    return open(logs[-1]).read() if logs else ""


print("== 1. the install line's route: run_entry with its step number")
tmp = tempfile.mkdtemp(prefix="sp-short-end."); atexit.register(shutil.rmtree, tmp, True)
saved = {n: getattr(d, n) for n in ("DATA", "LOGS", "MEDIA", "alignment_gate", "repos_behind_upstream")}
d.DATA, d.LOGS, d.MEDIA = os.path.join(tmp, "results.jsonl"), os.path.join(tmp, "logs"), os.path.join(tmp, "media")
os.makedirs(d.LOGS)
d.alignment_gate, d.repos_behind_upstream = (lambda: None), (lambda *a, **k: [])
STEP_CMD = 'echo "SP_STEP=${SP_STEP:-none} SP_RUN_LOG=${SP_RUN_LOG:+given}"; echo "[sp-detail] only for the log"; echo "a line it shows"; exit ${RC:-0}'


def entry_run(step=None, runlog=True, rc=0):
    entry = {"id": "reach.test-short", "name": "stand-in step", "category": "reach", "needs_box": False, "cmd": STEP_CMD.replace("${RC:-0}", str(rc)), "cwd": "."}
    o = io.StringIO()
    with contextlib.redirect_stdout(o):
        if runlog:
            d.open_run_log()
        try:
            rec = d.run_entry(entry, step=step)
        finally:
            d.close_run_log()
    return rec, plain(o.getvalue()), (newest_log() if runlog else "")


try:
    rec, o, lg = entry_run(step=d.INSTALL_LAST_STEP + 1)
    check("the step ran and passed", rec and rec.get("status") == "pass", o)
    check("it is told the number its own checks go on from (SP_STEP=12) and the run's log (SP_RUN_LOG)", "SP_STEP=12 SP_RUN_LOG=given" in o, o)
    check("…its lines show, a line marked for the log does not", "a line it shows" in o and "only for the log" not in o, o)
    check("the '▶ …' line with its command and the 'pass …' line: in the run's log, not on the screen",
          "▶ reach.test-short" not in o and "pass  reach.test-short" not in o and "▶ reach.test-short" in lg and "pass  reach.test-short" in lg
          and "only for the log" in lg, f"{o}\n--- log:\n{lg}")
    rec, o, lg = entry_run(step=d.INSTALL_LAST_STEP + 1, rc=1)
    check("…a step that failed: its 'fail …' line on the screen", "fail  reach.test-short" in o, o)
    rec, o, lg = entry_run(step=None, runlog=True)
    check("a route on its own (no step number), even with a run log: everything shown as before, no SP_STEP",
          "SP_STEP=none SP_RUN_LOG=" in o and "▶ reach.test-short" in o and "pass  reach.test-short" in o and "only for the log" in o, o)
finally:
    for n, v in saved.items():
        setattr(d, n, v)

print("== 2. step 11: what the server runs, against what was installed")
SYS = "/nix/store/" + "0" * 32 + "-nixos-system-selfprivacy-26.05"
bc = {"changed": None, "lines": [("ok", "the server", "runs what was installed on it (API 19be1573, nixpkgs 02c2b5b4)"),
                                 ("ok", "GitHub", "the same as the server — a new install would put the same on it"),
                                 ("ok", "this computer", "the same as GitHub")], "newer": [], "local": []}
lines = []
d.print_box_checks("reach.cloudflare-buy", bc, out=lines.append, step=11)
pl = [plain(x) for x in lines]
check("in an install line: a step of its own, '11. Checking what actually was installed', then the three looks",
      pl[0] == "\n== 11. Checking what actually was installed ==" and len(pl) == 4 and pl[1].split()[:3] == ["the", "server", "✓"], pl)
lines = []
d.print_box_checks("reach.cloudflare-buy", bc, out=lines.append)
check("…on its own: under the step it is for, as before", plain(lines[0]) == "  reach.cloudflare-buy — the server it runs against (req 212):", lines[0])

print("== 3. the install line: the route as step 11 on, 'then …' and 'Done.' for the log when everything passed")
calls = []
REACH = {"id": "reach.cloudflare-buy", "category": "reach"}


def fake_run_entry(e, *a, **k):
    calls.append((e["id"], k))
    if e["id"].startswith("install."):
        return {"status": "pass", "found": {"IP": "198.51.100.7"}}
    return {"status": ROUTE, **({"_app": {"host": "api.example.org", "apex": "1", "ip": "198.51.100.7", "key": "~/.ssh/k"}} if ROUTE == "pass" else {})}


keep = {n: getattr(d, n) for n in ("run_entry", "install_run_prep", "install_reach_prep", "route_api_setup", "alignment_gate", "checks_first",
                                   "cloudflare_first", "tailscale_first", "wifi_first", "backblaze_first", "ask_secrets", "run_token_check")}
d.run_entry = fake_run_entry
d.install_run_prep = lambda args, cat: {"ids": ["install.usb-0a"], "on": "usb-0a", "env": ["DOMAIN=example.org", "KEY=~/.ssh/k"], "cmd_full": "./dash run …"}
d.install_reach_prep = lambda args, prep, cat, kp=None: {"entry": REACH, "env": ["KEY=~/.ssh/k", "DOMAIN=example.org"]}
d.route_api_setup = lambda args, e, env, fresh: env
d.alignment_gate = lambda: None
for n in ("checks_first", "cloudflare_first", "tailscale_first", "wifi_first", "backblaze_first"):
    setattr(d, n, lambda *a, **k: True)
d.ask_secrets = lambda e, env, kp=None: env


def line_run():
    calls.clear()
    a = types.SimpleNamespace(ids=["install"], on=None, env=[], key=None, token=None, to_usb="/dev/sdz", domain="example.org", wifi=None,
                              reach="cloudflare", name="buy", config=None, net=None, record=False, server_log=None, ip=None, allow_dirty=False,
                              vpn=None, all=False, level=None, category=None, tag=None, keepass=None, backup=None, disk=None)
    o = io.StringIO()
    with contextlib.redirect_stdout(o):
        try:
            d.cmd_run(a)
        except SystemExit:
            pass
    return plain(o.getvalue()), newest_log()


try:
    ROUTE = "pass"
    o, lg = line_run()
    route = next((k for i, k in calls if i == "reach.cloudflare-buy"), {})
    check("the route runs as the install line's step 11 (INSTALL_LAST_STEP + 1)", route.get("step") == 11 and d.INSTALL_LAST_STEP == 10, calls)
    check("'then — make it reachable' and its command: in the run's log, not on the screen",
          "then — make it reachable" not in o and "then — make it reachable" in lg and "./dash run reach.cloudflare-buy --on usb-0a --ip 198.51.100.7" in lg, o)
    check("everything passed: 'Done. 2/2 pass' and the View line in the run's log only", "Done." not in o and "View:" not in o
          and "Done. 2/2 pass" in lg and "View:  ./dash serve" in lg, o)
    check("…then the commands for this server (req 216: an install line's headings numbered n/N — 21 for this line)",
          re.search(r"== \d+/21 Commands for this server \(run from this folder\) ==", o) and "== 1/21 Log output at: ==" in o
          and './dash app --domain api.example.org --apex --token "$TOKEN"' in o, o[-600:])
    ROUTE = "fail"
    o, lg = line_run()
    check("the route failed: 'Done. 1/2 pass' on the screen, no commands for the server", "Done. 1/2 pass" in o and "Commands for this server" not in o, o[-400:])
finally:
    for n, v in keep.items():
        setattr(d, n, v)

print("\n== verify item 55: an L3 run's API token — from KeePass or asked hidden, never on the line; the server's copy only checks it")
TOK, OLD = "a1" * 16 + "Zz" * 8, "b2" * 16 + "Yy" * 8   # made up
L3 = [{"id": "L3.connect.desktop", "level": "L3"}]


class FakeKP:
    def __init__(self, tok, where="SelfPrivacy/SelfPrivacy API token (install of 2026-12-16 14:05)"):
        self.tok, self.where = tok, where
    def open(self):
        return True
    def newest(self, start):
        return (self.tok, self.where) if self.tok else (None, f'no entry whose title starts with "{start}"')


def bat(env=(), entries=L3, on="usb-0a", kp=None, server=TOK, answers=None, tty=True):
    asked, out = [], io.StringIO()
    def ask(prompt):
        asked.append(prompt)
        return answers.pop(0) if answers else ""
    with contextlib.redirect_stdout(out):
        got = d.box_api_token(list(env), entries, on, "198.51.100.7", "/nonexistent/key", kp=kp, read=lambda k, i: server,
                              ask_secret=ask if tty else None, isatty=tty)
    return got, plain(out.getvalue()), asked


g, o, a = bat(env=[f"API_TOKEN={TOK}"])
check("--token given (automation): the env as it is, nothing asked", g == [f"API_TOKEN={TOK}"] and not a, o)
g, o, a = bat(entries=[{"id": "install.usb-0a", "level": "L2"}])
check("no L3 in the run: untouched, nothing asked", g == [] and not a and not o, o)
g, o, a = bat(on="vm")
check("the VM: untouched (its token is the harness's)", g == [] and not a, o)
g, o, a = bat(kp=FakeKP(TOK))
check("--keepass: the newest \"SelfPrivacy API token (install of …)\" entry, checked against the server's — nothing asked, the token never shown",
      g == [f"API_TOKEN={TOK}"] and not a and "from your KeePass database" in o and TOK not in o, o)
g, o, a = bat(kp=FakeKP(OLD), answers=[TOK])
check("…an entry that is not this server's token (an earlier install's): said, then asked hidden", g == [f"API_TOKEN={TOK}"] and len(a) == 1
      and "is not the API token of the server" in o and OLD not in o and TOK not in o, o)
g, o, a = bat(answers=[OLD, TOK])
check("asked hidden: a wrong token re-asks, the right one is kept; neither is printed", g == [f"API_TOKEN={TOK}"] and len(a) == 2
      and "not the API token of the server" in o and OLD not in o and TOK not in o, o)
g, o, a = bat(answers=[""])
check("a blank answer aborts", g is None and "aborted" in o, o)
g, o, a = bat(server=None, answers=[OLD])
check("the server's copy not readable: what you give is taken, and it says so", g == [f"API_TOKEN={OLD}"] and "not compared" in o, o)
g, o, a = bat(tty=False)
check("no terminal, no --keepass: refused, never taken from a command line", g is None and "no terminal" in o and "--keepass" in o, o)
kp = d.KeePass.__new__(d.KeePass)
kp._paths = ["SelfPrivacy/SelfPrivacy API token (install of 2026-12-10 09:00)", "SelfPrivacy/SelfPrivacy API token (install of 2026-12-16 14:05)",
             "Recycle Bin/SelfPrivacy API token (install of 2026-12-20 10:00)", "SelfPrivacy/SelfPrivacy onion address (install of 2026-12-16 14:05)"]
kp.get = lambda title: (title, "x/" + title)
check("KeePass.newest: the newest dated title of that start, never one in the recycle bin",
      kp.newest("SelfPrivacy API token (install of ")[0] == "SelfPrivacy API token (install of 2026-12-16 14:05)", str(kp.newest("SelfPrivacy API token (install of ")))

print(f"\n{'all good' if not bad else str(bad) + ' problem(s)'}")
sys.exit(1 if bad else 0)
