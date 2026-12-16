#!/usr/bin/env python3
"""Tests req 226 without GitHub or the real testresults: `./dash publish` pushes only results.jsonl and logs/, each file first
rewritten in place with the stand-ins (the deny list's values → req 200's stand-ins, onion addresses, printed passwords, *_TOKEN=
values, 64-hex secrets), and refuses — nothing committed — while the scan still finds something, while a `dash run` is going, without
the scanner or the deny list, or without a testresults repo. A stand-in remote (a bare repo) in a temporary folder; a made-up deny
list (every value put together from two halves, so the scan of this file stays quiet); the real scan_sensitive.py when it is next to
this checkout (else the end-to-end part is skipped and says so).
  python3 tools/test_publish.py ./dash"""
import atexit, contextlib, importlib.machinery, importlib.util, io, os, shutil, subprocess, sys, tempfile, time

sys.dont_write_bytecode = True
path = sys.argv[1] if len(sys.argv) > 1 else "./dash"
loader = importlib.machinery.SourceFileLoader("dash", path)
spec = importlib.util.spec_from_loader("dash", loader)
d = importlib.util.module_from_spec(spec)
loader.exec_module(d)
bad = 0


def check(name, cond, extra=""):
    global bad
    print(("ok   " if cond else "FAIL ") + name + (f"  [{extra}]" if extra and not cond else ""))
    bad += not cond


DOMAIN = "quill" + "-orchard.net"
LABEL = "quill" + "-orchard"
WIFI = "Orchard" + "Guest 5G"
LAN1 = "192.168." + "77.14"
KEPT = "192.168." + "56.1"            # stands for <lan-ip-5>: kept (req 200)
ONION_KNOWN = "q" * 20 + "w" * 36     # in the deny list as <onion-9>
ONION_OTHER = "abcdefgh" + "ijklmnop" * 6   # a VM's: only the generic pattern knows it
TOKEN_FULL = "f1" * 16 + "e2" * 16
TSKEY = "tskey-" + "auth-" + "kN3x9" * 4
PASSWORD = "LKo" + "pw7Qz-9mXr"
PW, PW_LOW, OK_, OK_UP, OK_LOW = "Pass" + "word", "pass" + "word", "Pa" + "ss", "PA" + "SS", "pa" + "ss"   # (the scan of this file stays quiet)
deny_rows = [("<your-domain>", DOMAIN), ("<your-domain-label>", LABEL), ("<wifi-ssid-1>", WIFI), ("<lan-ip-1>", LAN1),
             ("<lan-ip-5>", KEPT), ("<onion-9>", ONION_KNOWN), ("<api-token-1-full>", TOKEN_FULL), ("<odd-thing>", "zz" + "-unusual-q")]

print("== 1. the stand-ins (req 200's table, by placeholder name)")
st = d.publish_standin
check("the domain, its label, the wifi, a LAN address keep req 200's stand-ins",
      (st("<your-domain>"), st("<your-domain-label>"), st("<wifi-ssid-1>"), st("<lan-ip-1>")) ==
      ("your-domain.example", "your-domain", "Example WiFi", "192.168.1.201"))
check("a numbered onion / public address follows req 200's pattern", (st("<onion-9>"), st("<public-ip-12>")) ==
      ("redacted-onion-address-9", "203.0.113.12"))
check("an API token (whole · short), a recovery password, anything else", (st("<api-token-3-full>"), st("<api-token-3>"),
      st("<recovery-password-4>"), st("<odd-thing>")) == ("REDACTED-api-token", "REDACTED-api-token-short",
      "REDACTED-recovery-password", "redacted-odd-thing"))
tmp = tempfile.mkdtemp(prefix="sp-publish."); atexit.register(shutil.rmtree, tmp, True)
deny_file = os.path.join(tmp, "deny.txt")
with open(deny_file, "w") as f:
    f.write("# a made-up deny list\n" + "".join(f"{p}\t{v}\n" for p, v in deny_rows) + "<api-token-2>\tTOKEN-PARTIAL:" + "Zx81" + "qq0P\n"
            + "<example>\t<not-a-value>\n")
deny = d.read_deny_map(deny_file)
check("the deny list read as scan_sensitive.py reads it (a TOKEN-PARTIAL value, an <example> skipped)",
      ("<api-token-2>", "Zx81qq0P") in deny and not any(p == "<example>" for p, _ in deny) and len(deny) == len(deny_rows) + 1)

print("== 2. publish_redact: what a published file says")
raw = (f"https://{DOMAIN}/ and api.{DOMAIN} · label {LABEL} · wifi {WIFI} · box {LAN1} · vbox {KEPT}\n"
       f"onion {ONION_KNOWN}.onion · vm onion {ONION_OTHER}.onion · {ONION_OTHER}\n"
       f"    Username:  \x1b[0;36madmin\x1b[0m\n    {PW}:  \x1b[0;36m{PASSWORD}\x1b[0m\n"
       f'{{"line": "{PW}:  \\u001b[0;36m{PASSWORD}\\u001b[0m", "{PW_LOW}": "{PASSWORD}"}}\n'
       f"API_TOKEN={TOKEN_FULL} · DUCKDNS_TOKEN=" + "abcd" * 6 + f" · token {'0a' * 32}\n"
       f"      ✓ {OK_}: {ONION_OTHER}.onion\n  T3.3 {OK_UP}: GraphQL answered\n  Zx81qq0P\n")
out = d.publish_redact(raw, deny)
check("no made-up value is left", not any(v in out for _, v in deny if v != KEPT) and ONION_OTHER not in out
      and PASSWORD not in out, repr(out))
check("the domain before its label (longest first): your-domain.example, api.your-domain.example, label your-domain",
      "https://your-domain.example/" in out and "api.your-domain.example" in out and "label your-domain ·" in out)
check("the wifi, the LAN address; VirtualBox's address kept", "wifi Example WiFi" in out and "box 192.168.1.201" in out
      and f"vbox {KEPT}" in out)
check("onions: a known one by its number, any other generic, a bare 56-letter body too",
      "redacted-onion-address-9.onion" in out and "vm onion redacted-onion-address.onion · redacted-onion-address\n" in out)
check("a printed password (in colour, in a JSON line, as a JSON key) → REDACTED-password, the colour kept",
      f"{PW}:  \x1b[0;36mREDACTED-password\x1b[0m" in out and f"{PW}:  \\u001b[0;36mREDACTED-password" in out
      and f'"{PW_LOW}": "REDACTED-password"' in out)
check("*_TOKEN= values (short enough for the scan's 16) and a 64-hex secret redacted; a partial token value too",
      "API_TOKEN=REDACTED-token ·" in out and "DUCKDNS_TOKEN=REDACTED-token" in out and "token REDACTED-hex64" in out
      and "REDACTED-api-token-short" in out, repr(out))
check("a test's verdicts stay as they were", f"✓ {OK_}: redacted-onion-address.onion" in out and f"{OK_UP}: GraphQL answered" in out)
check("publish_redact twice = once", d.publish_redact(out, deny) == out)

scanner = os.path.join(d._publish_tools()[0])
if not os.path.isfile(scanner):
    print(f"(skipped: the scan and the end-to-end publish need {scanner})")
    sys.exit(1 if bad else 0)
sspec = importlib.util.spec_from_file_location("scan_sensitive", scanner)
scan = importlib.util.module_from_spec(sspec); sspec.loader.exec_module(scan)
print("== 3. publish_findings: the scan after the stand-ins")
check("the redacted text: nothing (the stand-ins, VirtualBox's address and the verdicts are not findings)",
      d.publish_findings(out, deny, scan.PATTERNS) == [], d.publish_findings(out, deny, scan.PATTERNS))
fx = d.publish_findings(f"key {TSKEY}\n{OK_LOW}: hunter2-lower\n", deny, scan.PATTERNS)
check("what has no stand-in is a finding — a Tailscale key, a lowercase pa" "ss value — masked",
      {w for w, _ in fx} == {"tailscale auth key", "password = value"} and all(TSKEY not in v for _, v in fx), fx)
check("a deny value left in a text is a finding", [w for w, _ in d.publish_findings(f"x {WIFI}", deny, scan.PATTERNS)] ==
      ["real value of <wifi-ssid-1>"])

print("== 4. ./dash publish end to end (a stand-in remote)")
for k, v in (("GIT_AUTHOR_NAME", "t"), ("GIT_AUTHOR_EMAIL", "t@example.org"), ("GIT_COMMITTER_NAME", "t"),
             ("GIT_COMMITTER_EMAIL", "t@example.org")):
    os.environ[k] = v
os.environ["SP_DENY_MAP"], os.environ["SP_SCANNER"] = deny_file, scanner


def git(*a, cwd=None):
    return subprocess.run(["git", *a], cwd=cwd, capture_output=True, text=True).stdout.strip()


remote, tr = os.path.join(tmp, "remote.git"), os.path.join(tmp, "testresults")
git("init", "-q", "--bare", "-b", "main", remote)
git("clone", "-q", remote, tr)
for rel, body in (("results.jsonl", ""), ("logs/.gitkeep", ""), ("media/.gitkeep", ""), (".gitignore", "media/*\n!media/.gitkeep\n")):
    os.makedirs(os.path.dirname(os.path.join(tr, rel)) or tr, exist_ok=True)
    open(os.path.join(tr, rel), "w").write(body)
git("add", "-A", cwd=tr); git("commit", "-q", "-m", "init", cwd=tr); git("push", "-q", "-u", "origin", "main", cwd=tr)
head0 = git("rev-parse", "main", cwd=remote)
other_dash_runs = d.other_dash_runs   # (the real one, for section 5)
d.other_dash_runs = lambda *a: []


def publish(message=None, where=None):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = d.cmd_publish(d.argparse.Namespace(message=message, testresults=where or tr))
    return rc, d.strip_ansi(buf.getvalue())


rc, said = publish()
check("nothing waiting: 0, says so, no commit", rc == 0 and "nothing new" in said and git("rev-parse", "main", cwd=remote) == head0, said)
open(os.path.join(tr, "results.jsonl"), "a").write('{"run_id": "r1", "error": "%s unreachable at %s"}\n' % (DOMAIN, LAN1))
open(os.path.join(tr, "logs", "r1.log"), "w").write(raw)
open(os.path.join(tr, "media", "r1.cli.cast"), "w").write(f"{DOMAIN}\n")
d.other_dash_runs = lambda *a: [(4242, "python3 ./dash run install --to-usb /media/demo/USB-STICK")]
rc, said = publish()
check("a run going: refused, names it, nothing written", rc == 1 and "4242" in said and git("rev-parse", "main", cwd=remote) == head0
      and DOMAIN in open(os.path.join(tr, "logs", "r1.log")).read(), said)
d.other_dash_runs = lambda *a: []
os.environ["SP_SCANNER"] = os.path.join(tmp, "no-scanner.py")
rc, said = publish()
check("no scanner here: refused, nothing written", rc == 1 and "public" in said and git("rev-parse", "main", cwd=remote) == head0
      and DOMAIN in open(os.path.join(tr, "logs", "r1.log")).read(), said)
os.environ["SP_SCANNER"] = scanner
rc, said = publish(message=f"results for {DOMAIN}")
check("a real value in the commit message: refused, nothing committed", rc == 1 and "(the commit message)" in said
      and git("rev-parse", "main", cwd=remote) == head0 and DOMAIN not in said, said)
open(os.path.join(tr, "logs", "r2.log"), "w").write(f"joined with {TSKEY}\n")
rc, said = publish()
check("a value without a stand-in (a Tailscale key): refused, the file named, the key masked, nothing committed",
      rc == 1 and "logs/r2.log: tailscale auth key" in said and TSKEY not in said and git("rev-parse", "main", cwd=remote) == head0, said)
check("… the other files have their stand-ins already (what is in testresults is what is public)",
      DOMAIN not in open(os.path.join(tr, "logs", "r1.log")).read())
os.remove(os.path.join(tr, "logs", "r2.log"))
rc, said = publish()
pushed = git("log", "-p", "--format=%B", "main", cwd=remote)
files = git("ls-tree", "-r", "--name-only", "main", cwd=remote).split()
check("published: 0, pushed", rc == 0 and "published" in said and git("rev-parse", "main", cwd=remote) != head0, said)
check("only results.jsonl and logs/: the CLI cast stays here", "logs/r1.log" in files and "media/r1.cli.cast" not in files
      and os.path.isfile(os.path.join(tr, "media", "r1.cli.cast")), files)
check("no made-up value anywhere in the remote's history", not any(v in pushed for _, v in deny if v != KEPT)
      and ONION_OTHER not in pushed and PASSWORD not in pushed)
check("the stand-ins are what it holds", "your-domain.example unreachable at 192.168.1.201" in pushed)
check("the working tree = the commit (nothing left to publish)", git("status", "--porcelain", cwd=tr) == "")
rc, said = publish()
check("again: nothing new", rc == 0 and "nothing new" in said, said)
rc, said = publish(where=os.path.join(tmp, "none"))
check("no testresults repo: refused (never committed into dev-dashboard)", rc == 1 and "never committed into this repo" in said, said)

print("== 5. other_dash_runs: a `dash run` / `dash record` process is seen, a `dash serve` is not")
fake = os.path.join(tmp, "bin", "dash"); os.makedirs(os.path.dirname(fake))
open(fake, "w").write("import time\ntime.sleep(30)\n")
procs = [subprocess.Popen([sys.executable, fake, *a]) for a in (["run", "L1.x"], ["serve", "3000"], ["record", "all"])]
time.sleep(0.5)
try:
    pids = {pid for pid, _ in other_dash_runs()}
    check("the run's and the recording's processes are listed, the serve's not",
          procs[0].pid in pids and procs[2].pid in pids and procs[1].pid not in pids, pids)
    os.makedirs(os.path.join(tmp, "bin", "testresults"))
    mine = {pid for pid, _ in other_dash_runs(os.path.join(tmp, "bin", "testresults"))}
    elsewhere = {pid for pid, _ in other_dash_runs(tr)}
    check("with a testresults: a dash that has it beside it is counted, one of another checkout (a worktree) is not",
          {procs[0].pid, procs[2].pid} <= mine and not ({procs[0].pid, procs[2].pid} & elsewhere), (mine, elsewhere))
finally:
    for p in procs:
        p.kill(); p.wait()
print("all good" if not bad else f"{bad} FAILED")
sys.exit(1 if bad else 0)
