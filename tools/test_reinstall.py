#!/usr/bin/env python3
"""Tests req 228 (asked 2026-12-17) without a stick, a server or the network: a USB install line's KeePass database is NEW — one that
is there is refused, by --keepass and in choose_keepass's questions (dash never writes into an earlier database and never deletes
one) — and `--reinstall` is the opposite: the database must be there, every key the line needs is read from it and none is asked
(reinstall_needs → reinstall_check before anything is asked; ask_secrets and _ask_hidden stop instead of asking). The terminal
and keepassxc-cli are stood in for; where keepassxc-cli is installed, one throwaway database in a temp folder checks the real
program's answers. Writes nothing else.
  python3 tools/test_reinstall.py ./dash"""
import contextlib, importlib.machinery, importlib.util, io, os, shutil, subprocess, sys, tempfile, types
sys.dont_write_bytecode = True   # no __pycache__ next to dash
path = sys.argv[1] if len(sys.argv) > 1 else "./dash"
loader = importlib.machinery.SourceFileLoader("dash", path)
spec = importlib.util.spec_from_loader("dash", loader)
d = importlib.util.module_from_spec(spec)
loader.exec_module(d)
TMP = tempfile.mkdtemp(prefix="dash-reinstall-")
d.RUN_LOGS = os.path.join(TMP, "run-logs")
d.ASK_VERIFY["wifi_here"] = lambda env, v: (None, None)   # (whether this computer is on that wifi: not here)
os.environ.pop("SP_KEEPASS_PASSWORD", None)
bad = 0


def check(name, cond, extra=""):
    global bad
    print(("ok   " if cond else "FAIL ") + name + (f"  {extra}" if extra and not cond else ""))
    bad += not cond


def said(fn):
    o = io.StringIO()
    with contextlib.redirect_stdout(o):
        r = fn()
    return r, d.strip_ansi(o.getvalue())


def never(q):
    raise AssertionError("asked: " + q)


class FakeKP:
    def __init__(self, entries, path="/home/u/keys/selfprivacy_example_org_2026-12-01_home.kdbx"):
        self.entries, self.path = dict(entries), path

    def open(self):
        return True

    def get(self, title):
        v = self.entries.get(title)
        return (v, "SelfPrivacy/" + title) if v else (None, f'no entry titled "{title}"')


cat = d.load_catalog()
OLD = os.path.join(TMP, "selfprivacy_example_org_2026-12-01_home.kdbx")
open(OLD, "w").close()
NEW = os.path.join(TMP, "selfprivacy_example_org_2026-12-17_home.kdbx")
line = lambda **k: types.SimpleNamespace(**{**dict(to_usb="/dev/sdx", domain="example.org", wifi=None, on=None, env=None, reach=None,
                                                  name=None, backup=None, keepass=None, reinstall=False), **k})

print("== 1. which database a line may name (keepass_line_refusal)")
r = d.keepass_line_refusal(line(keepass=OLD))
check("an install line naming a database that is there: refused — dash never writes into an earlier one, never deletes one; "
      "--reinstall named", r and "is there already" in r and "delete or move it yourself" in r and "add --reinstall" in r, r)
check("…a new name: fine (dash makes it)", d.keepass_line_refusal(line(keepass=NEW)) is None)
check("…no --keepass: fine (dash asks where it goes)", d.keepass_line_refusal(line()) is None)
r = d.keepass_line_refusal(line(keepass=NEW, reinstall=True))
check("--reinstall naming a database that is not there: refused — the opposite", r and "no such file" in r and "leave --reinstall out" in r, r)
check("…one that is there: fine", d.keepass_line_refusal(line(keepass=OLD, reinstall=True)) is None)
r = d.keepass_line_refusal(line(reinstall=True))
check("--reinstall without --keepass: refused (it reads every key from that database), the name's shape said",
      r and "add --keepass <that file>" in r and "selfprivacy_example_org_<date>_<yourname>.kdbx" in r, r)
r = d.keepass_line_refusal(line(to_usb=None, keepass=OLD, reinstall=True))
check("--reinstall without an install line: refused (--to-usb, --over-cable or --over-wifi)", r and "goes with an install line (--to-usb, --over-cable or --over-wifi" in r, r)
check("a step on an installed server (no --to-usb) reads a database that is there, as before",
      d.keepass_line_refusal(line(to_usb=None, keepass=OLD)) is None)
_home = os.environ.get("HOME")
os.environ["HOME"] = TMP
check("…~ in the path is understood", "is there already" in (d.keepass_line_refusal(line(keepass="~/" + os.path.basename(OLD))) or "")
      and d.keepass_line_refusal(line(keepass="~/" + os.path.basename(OLD), reinstall=True)) is None)
os.environ["HOME"] = _home

print("== 2. choose_keepass: an install's database is a new one")
asked = []


def choose(answers):
    a = list(answers)
    asked.clear()
    out = []
    got = d.choose_keepass("example.org", ask=lambda q: (asked.append(q), a.pop(0) if a else "")[1], out=out.append, day="2026-12-01")
    return got, d.strip_ansi("\n".join(out))


got, s = choose([OLD, TMP, "other"])
check("the path of a database that is there, pasted as the folder: said (--reinstall --keepass <it>), asked again — never opened",
      got == os.path.join(TMP, "selfprivacy_example_org_2026-12-01_other.kdbx") and "is a database that is there already" in s
      and f"--reinstall --keepass {OLD}" in s, (got, s))
got, s = choose([TMP, "home", "home2"])
check("a tag whose name is there already: said, another tag asked",
      got == os.path.join(TMP, "selfprivacy_example_org_2026-12-01_home2.kdbx") and "is there already" in s and "another tag" in s, (got, s))
got, s = choose([TMP, "home", "home", "home"])
check("…three times: nothing written", got is None and "no tag given — nothing written" in s, (got, s))

print("== 3. what a reinstall reads (reinstall_needs)")
need = d.reinstall_needs(line(keepass=OLD, reinstall=True, wifi="HomeWifi", reach="cloudflare", name="buy", backup="backblaze"), cat)
check("wifi + Cloudflare + Backblaze: the wifi's password (its SSID in the title), the API token, both halves of the master key",
      [t for t, _ in need] == ["Wifi HomeWifi", "Cloudflare API token", "Backblaze keyID", "Backblaze applicationKey"], need)
need = d.reinstall_needs(line(keepass=OLD, reinstall=True, reach="tailscale"), cat)
check("no wifi (usb-0a), Tailscale: only the API access token", [t for t, _ in need] == ["Tailscale API access token"], need)
need = d.reinstall_needs(line(keepass=OLD, reinstall=True, reach="ipv6", name="duckdns", env=["DUCKDNS_TOKEN=x"]), cat)
check("a key given with --env is not read", need == [], need)
check("no route and no wifi: nothing to read", d.reinstall_needs(line(keepass=OLD, reinstall=True), cat) == [])

print("== 4. the look before anything is asked (reinstall_check)")
FULL = {"Wifi HomeWifi": "wifi-pass-123", "Cloudflare API token": "cfat_" + "A" * 45}
a = line(keepass=OLD, reinstall=True, wifi="HomeWifi", reach="cloudflare", name="buy")
ok, s = said(lambda: d.reinstall_check(a, cat, FakeKP(FULL)))
check("every key there: True, each shown ✓ with its entry, no value shown",
      ok is True and s.count("✓") == 2 and "SelfPrivacy/Cloudflare API token" in s and "cfat_" not in s and "wifi-pass" not in s, s)
ok, s = said(lambda: d.reinstall_check(a, cat, FakeKP({"Cloudflare API token": FULL["Cloudflare API token"]})))
check("one missing: False — ✗ with why, its title, where it goes, and the way to start from scratch; nothing written",
      ok is False and '✗ the wifi\'s password: no entry titled "Wifi HomeWifi"' in s and '"Wifi HomeWifi"' in s
      and "Nothing written" in s and "leave --reinstall out" in s and "dash never deletes" in s, s)

print("== 5. a reinstall never asks (ask_secrets, _ask_hidden)")
IU = d.entry_by_id(cat, "install.usb-0d")
CFB = d.entry_by_id(cat, "reach.cloudflare-buy")
d.REINSTALL = True
try:
    env, s = said(lambda: d.ask_secrets(IU, ["WIFI_SSID=HomeWifi"], ask_secret=never, isatty=True, kp=FakeKP(FULL)))
    check("the key there: read from the database, nothing asked", env == ["WIFI_SSID=HomeWifi", "WIFI_PSK=wifi-pass-123"], (env, s))
    env, s = said(lambda: d.ask_secrets(IU, ["WIFI_SSID=Other"], ask_secret=never, isatty=True, kp=FakeKP(FULL)))
    check("the key not there: stopped (None), never asked; the entry's title said",
          env is None and 'no entry titled "Wifi Other"' in s and "asks none" in s and 'an entry titled "Wifi Other"' in s, (env, s))
    env, s = said(lambda: d.ask_secrets(IU, ["WIFI_SSID=HomeWifi"], ask_secret=never, isatty=True, kp=FakeKP({"Wifi HomeWifi": "123"})))
    check("a key that fails its check: stopped, never asked again", env is None and "the entry" in s and "asks none" in s, (env, s))
    env, s = said(lambda: d.ask_secrets(CFB, ["DOMAIN=example.org"], ask_secret=never, isatty=True, kp=None, fresh=True))
    check("no database at all (a stand-in line): stopped, never asked", env is None and "asks none" in s, (env, s))
    v, s = said(lambda: d._ask_hidden("Encryption key of those backups (hidden; blank = stop): ", d.backup_secret, ask_secret=never, isatty=True))
    check("the backups' encryption key the database lacks: not asked (None) — the caller says which one", v is None and "asks none" in s, s)
finally:
    d.REINSTALL = False
env, s = said(lambda: d.ask_secrets(IU, ["WIFI_SSID=Other"], ask_secret=lambda q: "typed-pass-1", isatty=True, kp=FakeKP(FULL)))
check("without --reinstall a missing key is asked, as before", env == ["WIFI_SSID=Other", "WIFI_PSK=typed-pass-1"] and "asked instead" in s, (env, s))

print("== 6. the line as recorded, and the help")
full = d.full_install_cmd(["install.usb-0a"], "usb-0a", line(keepass=OLD, reinstall=True, reach="tailscale"), ["KEY=/k"])
check("the written-out line keeps --reinstall (it can be repeated from the record)", " --reinstall" in full and f"--keepass {OLD}" in full, full)
full = d.full_install_cmd(["install.usb-0a"], "usb-0a", line(keepass=NEW), ["KEY=/k"])
check("…and a first install's has none", "--reinstall" not in full, full)

print("== 7. the real line stops before anything is asked or written")
env = dict(os.environ, SP_RUN_LOGS_DIR=d.RUN_LOGS, SP_B2_CHECK="0")
for argv, want, what in (
        (["--keepass", OLD], ["is there already", "add --reinstall"], "an install line naming a database that is there"),
        (["--keepass", NEW, "--reinstall"], ["no such file"], "a --reinstall line naming one that is not")):
    r = subprocess.run([os.path.abspath(path), "run", "install", "--to-usb", "/nonexistent-stick", "--domain", "example.org"] + argv
                       + ["--allow-dirty"], capture_output=True, text=True, stdin=subprocess.DEVNULL, env=env, timeout=120)
    rs = d.strip_ansi(r.stdout + r.stderr)
    check(f"{what}: exit 1 at once — no question, no stick, no GitHub look", r.returncode == 1 and all(w in rs for w in want)
          and "ERASE" not in rs and "Checking this computer" not in rs, rs[-600:])
check("…the database that is there is left as it was", os.path.isfile(OLD) and os.path.getsize(OLD) == 0 and not os.path.exists(NEW))

if shutil.which("keepassxc-cli"):
    print("== 8. with the real keepassxc-cli: a reinstall reads what an install's database holds")
    db = os.path.join(TMP, "selfprivacy_example_org_2026-12-02_real.kdbx")
    pw = "p" * d.KDBX_MIN_PW
    kp = d.KeePass(db, ask_secret=lambda q: pw, isatty=True, server="example.org")
    _, s = said(kp.create)
    _, s = said(lambda: kp.add("Wifi HomeWifi", "wifi-pass-123"))
    kp2 = d.KeePass(db, ask_secret=lambda q: pw, isatty=True, server="example.org")
    ok, s = said(lambda: (kp2.open(), d.reinstall_check(line(keepass=db, reinstall=True, wifi="HomeWifi", reach="cloudflare", name="buy"),
                                                         cat, kp2))[1])
    check("the wifi's entry found, the Cloudflare token's missing: False, named", ok is False and "✓ the wifi's password" in s
          and '"Cloudflare API token"' in s, s)
    _, s = said(lambda: kp2.add("Cloudflare API token", "cfat_" + "B" * 45))
    ok, s = said(lambda: d.reinstall_check(line(keepass=db, reinstall=True, wifi="HomeWifi", reach="cloudflare", name="buy"), cat, kp2))
    check("…once it is there: True", ok is True, s)
    check("a --reinstall line may name it; an install line may not", d.keepass_line_refusal(line(keepass=db, reinstall=True)) is None
          and "is there already" in (d.keepass_line_refusal(line(keepass=db)) or ""))
else:
    print("(keepassxc-cli is not installed here: the real database's check is skipped)")

shutil.rmtree(TMP, ignore_errors=True)
print(f"\n{'all passed' if not bad else f'{bad} FAILED'}")
sys.exit(1 if bad else 0)
