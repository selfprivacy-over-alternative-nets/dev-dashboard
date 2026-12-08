#!/usr/bin/env python3
"""Tests dash's install arguments (req 190) without a stick, a box or the network: `--to-usb <path>` resolves to the
removable drive behind that path (never a drive holding the system), the overview names it AND the other removable
drives, the confirm re-asks until the drive's name is typed (blank aborts), the setup is derived (usb-0a, usb-0d, an
explicit --on may agree but never contradict), the transport follows --domain, the domain is checked (a DuckDNS name
must exist), each install gets a fresh key, and the fully written-out command is built and redacted. req 192: a tunnel
token is checked by its shape, asked hidden (a wrong paste re-asks, blank aborts, no terminal refuses) and never printed or
written out; `--reach` on a USB install runs the install, then the route on the server it found (with the install's key),
and only after a passing install with an address. req 193: the stick carries the credentials — the wifi's password is asked
(only with a wifi), the route's token goes to the install's chain too, `--keepass` reads both from a KeePass database whose
password is asked once, `--disk` says which of the server's disks the stick erases, and no secret is ever in the written-out
command. Every probe is mocked (lsblk, DNS, ssh-keygen, the terminal, the runs, keepassxc-cli); writes nothing — but, where
keepassxc-cli is installed, one throwaway database in a temp folder, to check the real program's answers.
  python3 tools/test_install_args.py ./dash"""
import importlib.machinery, importlib.util, datetime, json, os, socket, sys
sys.dont_write_bytecode = True   # no __pycache__ next to dash
path = sys.argv[1] if len(sys.argv) > 1 else "./dash"
loader = importlib.machinery.SourceFileLoader("dash", path)
spec = importlib.util.spec_from_loader("dash", loader)
d = importlib.util.module_from_spec(spec)
loader.exec_module(d)
bad = 0


def check(name, cond, extra=""):
    global bad
    print(("ok   " if cond else "FAIL ") + name + (f"  {extra}" if extra and not cond else ""))
    bad += not cond


G = 1024 ** 3
MNT = "/run/media/a/f4fbd8ee-b585-4759-9f38-e2e32072a9d8"
# this laptop's shape: an SD card (hotplug, tran mmc, rm false) with a mounted partition, the NVMe system disk whose LVM
# holds /, plus a USB stick with a label
TREE = {"blockdevices": [
    {"name": "mmcblk0", "path": "/dev/mmcblk0", "type": "disk", "rm": False, "hotplug": True, "tran": "mmc", "size": int(477.5 * G),
     "fsavail": None, "fssize": None, "fstype": None, "label": None, "vendor": None, "model": None, "mountpoints": [None], "pkname": None,
     "children": [
         {"name": "mmcblk0p1", "path": "/dev/mmcblk0p1", "type": "part", "rm": False, "hotplug": True, "tran": "mmc", "size": G, "fsavail": None,
          "fssize": None, "fstype": "vfat", "label": None, "vendor": None, "model": None, "mountpoints": [None], "pkname": "mmcblk0"},
         {"name": "mmcblk0p2", "path": "/dev/mmcblk0p2", "type": "part", "rm": False, "hotplug": True, "tran": "mmc", "size": 2 * G,
          "fsavail": int(1.4 * G), "fssize": int(1.9 * G), "fstype": "ext4", "label": None, "vendor": None, "model": None, "mountpoints": [MNT], "pkname": "mmcblk0"}]},
    {"name": "nvme0n1", "path": "/dev/nvme0n1", "type": "disk", "rm": False, "hotplug": False, "tran": "nvme", "size": int(476.9 * G),
     "fsavail": None, "fssize": None, "fstype": None, "label": None, "vendor": None, "model": "SK hynix PC801", "mountpoints": [None], "pkname": None,
     "children": [
         {"name": "nvme0n1p2", "path": "/dev/nvme0n1p2", "type": "part", "rm": False, "hotplug": False, "tran": "nvme", "size": 2 * G, "fsavail": G,
          "fssize": 2 * G, "fstype": "ext4", "label": None, "vendor": None, "model": None, "mountpoints": ["/boot"], "pkname": "nvme0n1"},
         {"name": "nvme0n1p3", "path": "/dev/nvme0n1p3", "type": "part", "rm": False, "hotplug": False, "tran": "nvme", "size": int(473.9 * G), "fsavail": None,
          "fssize": None, "fstype": "crypto_LUKS", "label": None, "vendor": None, "model": None, "mountpoints": [None], "pkname": "nvme0n1",
          "children": [{"name": "dm_crypt-0", "path": "/dev/mapper/dm_crypt-0", "type": "crypt", "rm": False, "hotplug": False, "tran": None, "size": int(473.9 * G),
                        "fsavail": None, "fssize": None, "fstype": "LVM2_member", "label": None, "vendor": None, "model": None, "mountpoints": [None], "pkname": "nvme0n1p3",
                        "children": [{"name": "ubuntu--vg-ubuntu--lv", "path": "/dev/mapper/ubuntu--vg-ubuntu--lv", "type": "lvm", "rm": False, "hotplug": False, "tran": None,
                                      "size": int(473.9 * G), "fsavail": int(145.2 * G), "fssize": int(465.4 * G), "fstype": "ext4", "label": None, "vendor": None, "model": None,
                                      "mountpoints": ["/"], "pkname": "dm_crypt-0"}]}]}]},
    {"name": "sdb", "path": "/dev/sdb", "type": "disk", "rm": True, "hotplug": True, "tran": "usb", "size": int(28.7 * G), "fsavail": None, "fssize": None,
     "fstype": None, "label": None, "vendor": "SanDisk", "model": "Ultra", "mountpoints": [None], "pkname": None,
     "children": [{"name": "sdb1", "path": "/dev/sdb1", "type": "part", "rm": True, "hotplug": True, "tran": "usb", "size": int(28.7 * G), "fsavail": int(12 * G),
                   "fssize": int(28.6 * G), "fstype": "vfat", "label": "STICK", "vendor": None, "model": None, "mountpoints": ["/media/a/STICK"], "pkname": "sdb"}]},
    {"name": "loop0", "path": "/dev/loop0", "type": "loop", "rm": False, "hotplug": False, "tran": None, "size": 4096, "fsavail": 0, "fssize": 131072,
     "fstype": "squashfs", "label": None, "vendor": None, "model": None, "mountpoints": ["/snap/bare/5"], "pkname": None}]}

# ---- the drives: which are removable, which hold the system ----
disks = d.usb_disks(TREE)
by = {x["name"]: x for x in disks}
check("removable drives found: the SD card (hotplug, mmc) and the USB stick; loops and the NVMe are not", [x["name"] for x in disks if x["removable"]] == ["mmcblk0", "sdb"], str([x["name"] for x in disks]))
check("the NVMe holds the system (/ through LUKS + LVM, /boot) → protected", by["nvme0n1"]["protected"] and not by["mmcblk0"]["protected"] and not by["sdb"]["protected"])
# ---- --to-usb <path> → the drive behind it ----
disk, part = d.usb_resolve(MNT, TREE)
check("--to-usb <mount path of the SD card> → mmcblk0 (its partition p2)", disk["name"] == "mmcblk0" and part["name"] == "mmcblk0p2")
disk, part = d.usb_resolve(MNT + "/some/folder", TREE)
check("a folder inside the mount resolves to the same drive", disk["name"] == "mmcblk0")
check("--to-usb /dev/sdb1 (a partition) → sdb", d.usb_resolve("/dev/sdb1", TREE)[0]["name"] == "sdb")
check("--to-usb /dev/sdb (the disk) → sdb", d.usb_resolve("/dev/sdb", TREE)[0]["name"] == "sdb")
for p, why in (("/boot", "system"), ("/dev/nvme0n1", "system")):
    try:
        d.usb_resolve(p, TREE); check(f"--to-usb {p} is refused", False)
    except ValueError as ex:
        check(f"--to-usb {p} is refused ({why})", why in str(ex), str(ex))
# ---- a stick formatted whole (no partition table: ext4 straight on /dev/sda, mounted as the disk itself) ----
WMNT = "/run/media/a/selfprivacy"
WTREE = {"blockdevices": [dict(n) for n in TREE["blockdevices"] if n["name"] != "sdb"] + [
    {"name": "sda", "path": "/dev/sda", "type": "disk", "rm": False, "hotplug": True, "tran": "usb", "size": int(953.9 * G),
     "fsavail": int(890 * G), "fssize": int(938 * G), "fstype": "ext4", "label": "selfprivacy", "vendor": "Samsung", "model": "PSSD T7",
     "mountpoints": [WMNT], "pkname": None}]}
wby = {x["name"]: x for x in d.usb_disks(WTREE)}
check("a whole-disk filesystem is the disk's own volume (its mount point is listed)", [p["mountpoints"] for p in wby["sda"]["parts"]] == [[WMNT]], str(wby["sda"]["parts"]))
for p in (WMNT, WMNT + "/", WMNT + "/some/folder", "file://" + WMNT, "file://" + WMNT + "/", "/dev/sda"):
    try:
        check(f"--to-usb {p} → sda (no partition table)", d.usb_resolve(p, WTREE)[0]["name"] == "sda")
    except ValueError as ex:
        check(f"--to-usb {p} → sda (no partition table)", False, str(ex))
SPC = "/media/a/MY STICK"
STREE = {"blockdevices": [dict(TREE["blockdevices"][-2], children=[dict(TREE["blockdevices"][-2]["children"][0], mountpoints=[SPC])])]}
check("a file:// link with %20 for a space → the stick", d.usb_resolve("file:///media/a/MY%20STICK/", STREE)[0]["name"] == "sdb")
ov = d.usb_overview(wby["sda"], [], chosen_path=WMNT)
check("the overview shows the whole-disk stick's free space on its mount", "890 GB free on " + WMNT in ov, ov)
SYS = {"blockdevices": [{"name": "vda", "path": "/dev/vda", "type": "disk", "rm": False, "hotplug": True, "tran": "usb", "size": 32 * G,
                         "fstype": "ext4", "mountpoints": ["/"], "pkname": None}]}
try:
    d.usb_resolve("/dev/vda", SYS); check("a whole-disk filesystem holding / is refused", False)
except ValueError as ex:
    check("a whole-disk filesystem holding / is refused (system)", "system" in str(ex), str(ex))
here = os.path.dirname(os.path.abspath(path))   # a folder that exists on this computer's own disk, not under any stick
for p, why in ((here, "own disk"), ("/nowhere/at/all", "no such folder"), ("/dev/sdz", "not a drive")):
    try:
        d.usb_resolve(p, TREE); check(f"--to-usb {p} is refused", False)
    except ValueError as ex:
        check(f"--to-usb {p} is refused and says why ({why})", why in str(ex), str(ex))
# ---- the overview: the chosen drive AND the others, so nobody confirms the wrong one ----
ov = d.usb_overview(by["mmcblk0"], [by["sdb"]], chosen_path=MNT)
check("overview names the chosen drive with its size, free space and path", all(s in ov for s in ("mmcblk0", "477.5 GB", "1.4 GB free", MNT, "ERASED")), ov)
check("…and the other removable drive, marked not chosen", "sdb" in ov and "SanDisk Ultra" in ov and "28.7 GB" in ov and "NOT chosen" in ov, ov)
ov1 = d.usb_overview(by["sdb"], [], chosen_path="/dev/sdb")
check("with one removable drive the overview says there is no other", "no other removable drive" in ov1, ov1)
check("sizes read like a person says them", d.human_size(int(477.5 * G)) == "477.5 GB" and d.human_size(int(1.4 * G)) == "1.4 GB" and d.human_size(512 * 1024 ** 2) == "512 MB")
# ---- the setup: derived from the flags, an explicit --on may agree but never contradict ----
cat = d.load_catalog()
check("--to-usb alone → usb-0a (the server's cable goes into your router)", d.derive_install_setup(MNT, None, None, cat) == ("usb-0a", None))
check("--to-usb --wifi <ssid> → usb-0d (wifi only)", d.derive_install_setup(MNT, "HomeWifi", None, cat) == ("usb-0d", None))
check("--to-usb --wifi --on usb-0c → usb-0c (cable to R, wifi to another router)", d.derive_install_setup(MNT, "Other", "usb-0c", cat) == ("usb-0c", None))
check("--to-usb --on usb-0a agrees", d.derive_install_setup(MNT, None, "usb-0a", cat) == ("usb-0a", None))
s, err = d.derive_install_setup(MNT, None, "cable-0a", cat)
check("--to-usb with --on cable-0a contradicts", s is None and "contradict" in (err or ""), err)
s, err = d.derive_install_setup(MNT, None, "usb-0d", cat)
check("--on usb-0d without --wifi is refused (that setup leaves the server on wifi)", s is None and "wifi" in (err or ""), err)
check("no --to-usb: --on is taken as before", d.derive_install_setup(None, None, "cable-0a", cat) == ("cable-0a", None))
# ---- the transport follows the domain ----
check("--domain → https", d.derive_transport("yourname.duckdns.org", []) == "https")
check("an explicit --env TRANSPORT=onion wins", d.derive_transport("yourname.duckdns.org", ["TRANSPORT=onion"]) == "onion")
check("no domain, nothing explicit → none derived", d.derive_transport(None, []) is None)
# ---- the domain is checked: syntax, and a DuckDNS name must exist (it is claimed on the website first) ----
def gai_fail(*a, **k): raise socket.gaierror("NXDOMAIN")
def gai_ok(*a, **k): return [(2, 1, 6, "", ("203.0.113.7", 0))]
ok, msg = d.domain_check("not a domain", resolve=gai_ok)
check("syntax: 'not a domain' is refused", not ok and "domain" in msg, msg)
ok, msg = d.domain_check("yourname.duckdns.org", resolve=gai_fail)
check("an unclaimed DuckDNS name is refused (claim it at duckdns.org first)", not ok and "duckdns" in msg.lower(), msg)
ok, msg = d.domain_check("yourname.duckdns.org", resolve=gai_ok)
check("a claimed DuckDNS name passes", ok, msg)
ok, msg = d.domain_check("example.org", resolve=gai_fail)
check("a bought domain that does not resolve yet is a warning, not a refusal", ok and "warn" in msg.lower(), msg)
def gai_never(*a, **k): raise AssertionError("the placeholder name was looked up")
ok, msg = d.domain_check("selfprivacy.box", resolve=gai_never)
check("the placeholder name (a Tailscale or quick-tunnel line) is said to be one — not looked up, no 'a typo?' warning (req 198)", ok and "placeholder" in msg and "warning" not in msg, msg)
# ---- a fresh key per install, named after the domain and the moment ----
when = datetime.datetime(2026, 11, 11, 15, 30)
kp = d.fresh_key_path("yourname.duckdns.org", when=when)
check("fresh key path: ~/.ssh/selfprivacy-<domain>-<YYYYMMDD-HHMM>_ed25519", kp == os.path.expanduser("~/.ssh/selfprivacy-yourname.duckdns.org-20261111-1530_ed25519"), kp)
calls = []
def keygen(p): calls.append(p); return p, p + ".pub"
# ---- the whole preparation: env for the chain, the setup, the ids and the fully written-out command ----
class A: pass
a = A(); a.ids = ["install"]; a.to_usb = MNT; a.wifi = None; a.on = None; a.domain = "yourname.duckdns.org"; a.key = None; a.ip = None; a.token = None; a.env = []
asked = []
def ask(prompt):   # a wrong drive name re-asks (req 142): first "sdb" (the other stick), then the right name
    asked.append(prompt); return "sdb" if len(asked) == 1 else "mmcblk0"
prep = d.install_run_prep(a, cat, tree=TREE, ask=ask, keygen=keygen, resolve=gai_ok, when=when, isatty=True)
check("a wrong drive name re-asks, the right one confirms", prep is not None and len(asked) == 2, str(asked))
env = dict(kv.split("=", 1) for kv in prep["env"])
check("the chain gets the drive, the confirmation, the domain, the transport, the key and the flakes from git",
      env.get("USB_DEV") == "/dev/mmcblk0" and env.get("USB_CONFIRMED") == "/dev/mmcblk0" and env.get("DOMAIN") == "yourname.duckdns.org"
      and env.get("TRANSPORT") == "https" and env.get("KEY") == kp and env.get("ISO_FLAKE", "").startswith("github:selfprivacy-over-tor/Manager-Ubuntu-SelfPrivacy-Over-Tor")
      and env.get("FLAKE", "").startswith("github:"), str(env))
check("a fresh key was generated for this install", calls == [kp], str(calls))
check("the run is filed under usb-0a and runs install.usb-0a", prep["on"] == "usb-0a" and prep["ids"] == ["install.usb-0a"], str((prep["on"], prep["ids"])))
full = prep["cmd_full"]
check("the fully written-out command names every value", all(s in full for s in ("./dash run install.usb-0a --on usb-0a", f"--to-usb {MNT}", "--domain yourname.duckdns.org", f"--key {kp}",
                                                                                   "--env USB_DEV=/dev/mmcblk0", "--env TRANSPORT=https", "--env ISO_FLAKE=github:", "--env FLAKE=github:")), full)
check("…and no address, token or password", "192." not in full and "token" not in full.lower(), full)
# blank = abort
a2 = A(); a2.__dict__.update(a.__dict__)
try:
    r = d.install_run_prep(a2, cat, tree=TREE, ask=lambda p: "", keygen=keygen, resolve=gai_ok, when=when, isatty=True); aborted = r is None
except SystemExit:
    aborted = True
check("a blank answer aborts, nothing is written", aborted)
# not a terminal: no question can be asked → refuse, unless the drive was confirmed on the command line
try:
    r = d.install_run_prep(a2, cat, tree=TREE, ask=None, keygen=keygen, resolve=gai_ok, when=when, isatty=False); refused = r is None
except SystemExit:
    refused = True
check("without a terminal the drive cannot be confirmed → refused", refused)
a3 = A(); a3.__dict__.update(a.__dict__); a3.env = ["USB_CONFIRMED=/dev/mmcblk0"]
r = d.install_run_prep(a3, cat, tree=TREE, ask=None, keygen=keygen, resolve=gai_ok, when=when, isatty=False)
check("…unless --env USB_CONFIRMED=/dev/mmcblk0 says it was", r is not None and dict(kv.split("=", 1) for kv in r["env"]).get("USB_DEV") == "/dev/mmcblk0")
# an explicit --key is used as given (no fresh key), --ip is passed on
a4 = A(); a4.__dict__.update(a.__dict__); a4.key = "/home/me/.ssh/my_key"; a4.ip = "198.51.100.9"; a4.env = ["USB_CONFIRMED=/dev/mmcblk0"]
calls.clear()
r = d.install_run_prep(a4, cat, tree=TREE, ask=None, keygen=keygen, resolve=gai_ok, when=when, isatty=False)
check("an explicit --key is used and no key is generated; --ip goes into the command", calls == [] and "--key /home/me/.ssh/my_key" in r["cmd_full"] and "--ip 198.51.100.9" in r["cmd_full"], r["cmd_full"])
# the wifi variant: --wifi goes to the chain as WIFI_SSID, the setup is usb-0d
a5 = A(); a5.__dict__.update(a.__dict__); a5.wifi = "HomeWifi"; a5.env = ["USB_CONFIRMED=/dev/mmcblk0"]
r = d.install_run_prep(a5, cat, tree=TREE, ask=None, keygen=keygen, resolve=gai_ok, when=when, isatty=False)
check("--wifi HomeWifi → usb-0d, WIFI_SSID for the chain, in the full command", r["on"] == "usb-0d" and "WIFI_SSID=HomeWifi" in r["env"] and "--wifi HomeWifi" in r["cmd_full"], str((r["on"], r["cmd_full"])))
# ---- redaction of the stored command ----
red = d.redact_cmdline("./dash run L3.connect.desktop --token abc123 --env WIFI_PSK=s3cret --env DOMAIN=x.org")
check("tokens and wifi passwords are redacted in the stored command", "abc123" not in red and "s3cret" not in red and "--token <redacted>" in red and "WIFI_PSK=<redacted>" in red and "DOMAIN=x.org" in red, red)
# ---- what the chain reports back ----
check("a '[dash-found] IP=… MAC=…' line from the chain is read", d.found_marks("[dash-found] IP=203.0.113.9 MAC=aa:bb:cc:dd:ee:ff") == {"IP": "203.0.113.9", "MAC": "aa:bb:cc:dd:ee:ff"} and d.found_marks("hello") is None)

# ==== req 192: a run's secrets are asked hidden; an install can make the server reachable at the end of the same run ====
import base64, contextlib, getpass, io, json
FAKE = base64.b64encode(json.dumps({"a": "0" * 32, "t": "00000000-0000-4000-8000-000000000000", "s": base64.b64encode(b"x" * 32).decode()}).encode()).decode()
# ---- the tunnel token's shape (its content is never printed: "a" is the account's ID) ----
check("a tunnel token is taken as it is", d.cf_tunnel_token(FAKE) == (FAKE, None))
check("the whole install command Cloudflare shows is cut down to its token", d.cf_tunnel_token(f"sudo cloudflared service install {FAKE}") == (FAKE, None))
check("…and so is the docker/run form with --token", d.cf_tunnel_token(f"cloudflared tunnel run --token {FAKE}") == (FAKE, None))
for bad_in, why in (("eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxIn0.c2ln", "dots"), ("hello world", "no eyJ"), (FAKE[:40], "decode"), ("eyJ!!", "letters"),
                    (base64.b64encode(json.dumps({"x": 1}).encode()).decode(), "not to a tunnel token"), ("", "letters")):
    v, msg = d.cf_tunnel_token(bad_in)
    check(f"refused ({why}): {bad_in[:24]}…", v is None and why in (msg or ""), str(msg))
check("no word of a refusal repeats the pasted token", all(FAKE[:30] not in (d.cf_tunnel_token(FAKE[:60])[1] or "") for _ in [0]))
# ---- asked hidden: a wrong paste re-asks, blank aborts, nothing printed but its length ----
cat = d.load_catalog()
CFB = d.entry_by_id(cat, "reach.cloudflare-buy")
check("the catalog's reach.cloudflare-buy asks for CF_TUNNEL_TOKEN, checked as a tunnel token", [(a["env"], a["check"]) for a in CFB.get("asks") or []] == [("CF_TUNNEL_TOKEN", "cf_tunnel_token")])
check("…and its command never puts the token on a command line", "CF_TUNNEL_TOKEN" not in CFB["cmd"] and "--cf-tunnel-token" not in CFB["cmd"] and "TOKEN" not in CFB["cmd_template"], CFB["cmd"])
answers = ["not a token", FAKE]
out = io.StringIO()
with contextlib.redirect_stdout(out):
    env = d.ask_secrets(CFB, ["DOMAIN=x.org"], ask_secret=lambda p: answers.pop(0), isatty=True)
check("a wrong paste re-asks, the right one is kept for the chain's env", env == ["DOMAIN=x.org", f"CF_TUNNEL_TOKEN={FAKE}"] and answers == [], str(env))
check("…and the terminal shows its length, never the token", FAKE not in out.getvalue() and f"{len(FAKE)} characters" in out.getvalue(), out.getvalue())
with contextlib.redirect_stdout(io.StringIO()):
    check("a blank answer aborts", d.ask_secrets(CFB, [], ask_secret=lambda p: "", isatty=True) is None)
    check("no terminal and not given → refused (it is never taken from a prompt that cannot show)", d.ask_secrets(CFB, [], isatty=False) is None)
    check("given with --env CF_TUNNEL_TOKEN=… (automation): checked, not asked", d.ask_secrets(CFB, [f"CF_TUNNEL_TOKEN={FAKE}"], isatty=False) == [f"CF_TUNNEL_TOKEN={FAKE}"])
    check("…and refused when it is not a tunnel token", d.ask_secrets(CFB, ["CF_TUNNEL_TOKEN=abc"], isatty=False) is None)
# ---- --reach on an install ----
class R: pass
def reach_args(reach, name, env=()):
    x = R(); x.reach, x.name, x.env = reach, name, list(env); return x
prep = {"ids": ["install.usb-0a"], "on": "usb-0a", "env": ["USB_DEV=/dev/sdb", "USB_CONFIRMED=/dev/sdb", "DOMAIN=example.org", "TRANSPORT=https", f"KEY={kp}", "ISO_FLAKE=x", "FLAKE=y"], "cmd_full": "…"}
with contextlib.redirect_stdout(io.StringIO()):
    t = d.install_reach_prep(reach_args("cloudflare", "buy"), prep, cat, ask_secret=lambda p: FAKE, isatty=True)
check("--reach cloudflare --name buy on a USB install → reach.cloudflare-buy with the install's key and domain, and the token",
      t and t["entry"]["id"] == "reach.cloudflare-buy" and sorted(t["env"]) == sorted([f"KEY={kp}", "DOMAIN=example.org", f"CF_TUNNEL_TOKEN={FAKE}"]), str(t and t["env"]))
with contextlib.redirect_stdout(io.StringIO()):
    t2 = d.install_reach_prep(reach_args("cloudflare", "trycf"), prep, cat, isatty=False)
check("--reach cloudflare --name trycf: nothing to ask, the key and the domain only", t2 and t2["entry"]["id"] == "reach.cloudflare-trycf" and sorted(t2["env"]) == sorted([f"KEY={kp}", "DOMAIN=example.org"]), str(t2 and t2["env"]))
for rr, nn, setup, why in (("cloudflare", "nope", "usb-0a", "no make-reachable entry"), ("cloudflare", "buy", "cable-0a", "USB-stick install")):
    o = io.StringIO()
    with contextlib.redirect_stdout(o):
        t3 = d.install_reach_prep(reach_args(rr, nn), {**prep, "on": setup}, cat, ask_secret=lambda p: FAKE, isatty=True)
    check(f"--reach {rr} --name {nn} on {setup} is refused ({why})", t3 is None and why in o.getvalue(), o.getvalue())
full = d.reach_cmd_full("reach.cloudflare-buy", "usb-0a", "198.51.100.7", [f"KEY={kp}", "DOMAIN=example.org", f"CF_TUNNEL_TOKEN={FAKE}"])
check("the make-reachable run's written-out command: its setup, the found address, the key, the domain — never the token",
      full == f"./dash run reach.cloudflare-buy --on usb-0a --ip 198.51.100.7 --key {kp} --env DOMAIN=example.org", full)
red = d.redact_cmdline(f"x --cf-tunnel-token {FAKE} --env CF_TUNNEL_TOKEN={FAKE} {FAKE}")
check("a tunnel token is redacted wherever it shows (flag, env, bare)", FAKE not in red and FAKE[:20] not in red, red)
# ---- the whole run: the install (no guided finish, the route's secret kept from its chain), then the route on the found server ----
calls_run = []
def fake_run_entry(e, *a, **k):
    calls_run.append((e["id"], k))
    if e["id"].startswith("install."):
        return {"status": INSTALL_STATUS, **({"found": {"IP": "198.51.100.7", "MAC": "aa:bb:cc:dd:ee:ff"}} if FOUND else {})}
    return {"status": "pass"}
class TTY(io.StringIO):
    def isatty(self): return True
saved = (d.run_entry, d.install_run_prep, d.alignment_gate, getpass.getpass, sys.stdin, d.cloudflare_first)
d.run_entry, d.install_run_prep, d.alignment_gate = fake_run_entry, lambda args, cat: dict(prep, env=list(prep["env"])), lambda: None
CF_LOOKS, CF_READY = [], True      # req 196: the look at Cloudflare and the registrar is its own test (tools/test_cf_check.py); here a stand-in
def fake_cloudflare_first(args, cat):
    CF_LOOKS.append((args.domain, list(calls_run), getpass_calls[0]))
    return CF_READY
d.cloudflare_first = fake_cloudflare_first
getpass_calls = [0]
def counted_getpass(p=""):
    getpass_calls[0] += 1
    return FAKE
getpass.getpass, sys.stdin = counted_getpass, TTY()
def run(**over):
    global INSTALL_STATUS, FOUND
    INSTALL_STATUS, FOUND = over.get("status", "pass"), over.get("found", True)
    calls_run.clear()
    a = R(); a.__dict__.update(dict(ids=["install"], on=None, env=[], key=None, token=None, to_usb="/dev/sdb", domain="example.org", wifi=None,
                                    reach="cloudflare", name="buy", config=None, net=None, record=False, server_log=None, ip=None,
                                    allow_dirty=False, vpn=None, all=False, level=None, category=None, tag=None))
    o = io.StringIO()
    with contextlib.redirect_stdout(o):
        try:
            d.cmd_run(a)
        except SystemExit:
            pass
    return o.getvalue()
try:
    o = run()
    (i_id, i_k), (r_id, r_k) = calls_run if len(calls_run) == 2 else ((None, {}), (None, {}))
    check("one command runs the install, then reach.cloudflare-buy", (i_id, r_id) == ("install.usb-0a", "reach.cloudflare-buy"), str([c[0] for c in calls_run]))
    check("…the install without --reach (it is the next run's) and without the guided finish (the route does its part)", i_k.get("reach") is None and i_k.get("finish") is False, str(i_k))
    check("…the install's chain gets the tunnel token: the stick carries it to the server (req 193)", f"CF_TUNNEL_TOKEN={FAKE}" in (i_k.get("extra_env") or []), str([kv.split("=")[0] for kv in i_k.get("extra_env") or []]))
    check("…and dash says so, without the token", "the stick carries CF_TUNNEL_TOKEN to the server" in o, o[:400])
    check("…the route runs on the server the chain found, with the install's key, the domain and the token",
          r_k.get("ip") == "198.51.100.7" and r_k.get("method") == "usb-0a" and f"KEY={kp}" in r_k.get("extra_env", []) and f"CF_TUNNEL_TOKEN={FAKE}" in r_k.get("extra_env", []), str(r_k))
    check("…recorded with its written-out command, without the token", r_k.get("cmd_full", "").startswith("./dash run reach.cloudflare-buy --on usb-0a --ip 198.51.100.7") and FAKE not in r_k.get("cmd_full", ""), r_k.get("cmd_full"))
    check("…and the token is nowhere in what dash printed", FAKE not in o and FAKE[:20] not in o)
    check("…and before anything was asked or run, the settings at Cloudflare and the registrar were looked at (req 196)", CF_LOOKS == [("example.org", [], 0)], str(CF_LOOKS))
    CF_READY = False
    o = run()
    check("…a look that finds something to put right stops the run: nothing asked, nothing run", calls_run == [] and CF_LOOKS[-1] == ("example.org", [], CF_LOOKS[-1][2]) and getpass_calls[0] == CF_LOOKS[-1][2], str((calls_run, CF_LOOKS, getpass_calls)))
    CF_READY = True
    o = run(status="fail")
    check("a failed install runs no route, and says the command to run once it is installed", [c[0] for c in calls_run] == ["install.usb-0a"] and "./dash run reach.cloudflare-buy --on usb-0a --ip <BOX_LAN_IP>" in o, o[-300:])
    o = run(found=False)
    check("no address reported → no route, the command to run instead", [c[0] for c in calls_run] == ["install.usb-0a"] and "<BOX_LAN_IP>" in o and FAKE not in o, o[-300:])
    # req 193: with a wifi, its password is asked too (hidden) and goes to the install's chain; neither secret is printed
    prep_plain = prep
    prep = dict(prep_plain, ids=["install.usb-0d"], on="usb-0d", env=prep_plain["env"] + ["WIFI_SSID=HomeWifi", "TARGET_DISK=only"])
    getpass.getpass = lambda p="": "wifi-pass-123" if "wifi" in p.lower() else FAKE
    o = run()
    (i_id, i_k), (r_id, r_k) = calls_run if len(calls_run) == 2 else ((None, {}), (None, {}))
    ie = i_k.get("extra_env") or []
    check("a wifi install asks the wifi's password too; the chain gets the wifi, its password and the token (all for the stick)",
          i_id == "install.usb-0d" and "WIFI_SSID=HomeWifi" in ie and "WIFI_PSK=wifi-pass-123" in ie and f"CF_TUNNEL_TOKEN={FAKE}" in ie, str([kv.split("=")[0] for kv in ie]))
    check("…the route gets the token but not the wifi's password", f"CF_TUNNEL_TOKEN={FAKE}" in r_k.get("extra_env", []) and not any(kv.startswith("WIFI_PSK=") for kv in r_k.get("extra_env", [])), str(r_k.get("extra_env")))
    check("…and neither secret is in what dash printed", "wifi-pass-123" not in o and FAKE not in o, o[-300:])
    prep = prep_plain
finally:
    d.run_entry, d.install_run_prep, d.alignment_gate, getpass.getpass, sys.stdin, d.cloudflare_first = saved

# ==== req 193: the stick carries the credentials; one password (the KeePass database's) instead of a question per secret ====
import tempfile, shutil as _sh, subprocess as _sp
check("a wifi password: 8 to 63 characters, or the 64-hex key", d.wpa_psk("12345678")[0] == "12345678" and d.wpa_psk("x" * 63)[0] and d.wpa_psk("a1" * 32)[0] == "a1" * 32)
check("…refused: 7 characters, 64 that are not hex, a letter WPA does not take", all(d.wpa_psk(v)[0] is None and "8 to 63" in d.wpa_psk(v)[1] for v in ("1234567", "z" * 64, "pässword1", "")))
IU = d.entry_by_id(cat, "install.usb-0d")
check("the catalog's USB install asks the wifi's password — only with a wifi — and knows its KeePass entry",
      [(x["env"], x.get("when"), x["check"], x.get("keepass")) for x in IU.get("asks") or []] == [("WIFI_PSK", "WIFI_SSID", "wpa_psk", "Wifi {WIFI_SSID}")], str(IU.get("asks")))
check("…and the Cloudflare route knows the token's KeePass entry", CFB["asks"][0].get("keepass") == "Cloudflare tunnel token")
def never(p): raise AssertionError("asked: " + p)
with contextlib.redirect_stdout(io.StringIO()):
    check("no wifi → the wifi's password is not asked", d.ask_secrets(IU, ["DOMAIN=x.org"], ask_secret=never, isatty=True) == ["DOMAIN=x.org"])
answers = ["short", "long enough 1"]
out = io.StringIO()
with contextlib.redirect_stdout(out):
    env = d.ask_secrets(IU, ["WIFI_SSID=HomeWifi"], ask_secret=lambda p: answers.pop(0), isatty=True)
check("with a wifi it is asked hidden; one that is too short re-asks", env == ["WIFI_SSID=HomeWifi", "WIFI_PSK=long enough 1"] and answers == [], str(env))
check("…and the terminal shows its length, never the password", "long enough 1" not in out.getvalue() and "13 characters" in out.getvalue(), out.getvalue())
with contextlib.redirect_stdout(io.StringIO()):
    check("given with --env WIFI_PSK=… (automation): checked, refused when it cannot be one", d.ask_secrets(IU, ["WIFI_SSID=x", "WIFI_PSK=12345678"], isatty=False) == ["WIFI_SSID=x", "WIFI_PSK=12345678"]
          and d.ask_secrets(IU, ["WIFI_SSID=x", "WIFI_PSK=123"], isatty=False) is None)
# ---- the KeePass database (keepassxc-cli stood in for) ----
DB = {"SelfPrivacy/cloudflare TUNNEL token": FAKE, "Wifi HomeWifi": "wifi-pass-123", "Wifi Short": "123", "Recycle Bin/Wifi Old": "old-password-1",
      "a/Wifi Twice": "twice-pass-1", "b/Wifi Twice": "twice-pass-2", "Empty": ""}
cli_calls = []
def fake_cli(argv, pw, more):
    cli_calls.append((argv[0], pw))
    if pw != "db-password":
        return 1, ""
    if argv[0] == "ls":
        return 0, "".join(k + "\n" for k in DB) + "SelfPrivacy/\nRecycle Bin/\n"
    return (0, DB[argv[-1]] + "\n") if argv[-1] in DB else (1, "")
os.environ.pop("SP_KEEPASS_PASSWORD", None)
pw_asked = []
def ask_db(answers):
    return lambda p: (pw_asked.append(p), answers.pop(0))[1]
kpx = d.KeePass(os.path.abspath(path), ask_secret=ask_db(["wrong", "db-password"]), isatty=True, cli=fake_cli)
check("a database file that is there, with the program to read it: usable", kpx.problem() is None)
check("no such file → said before anything is asked", "no such file" in (d.KeePass("/nowhere/x.kdbx", cli=fake_cli).problem() or ""))
out = io.StringIO()
with contextlib.redirect_stdout(out):
    env = d.ask_secrets(CFB, ["DOMAIN=x.org"], ask_secret=never, isatty=True, kp=kpx)
    env = env and d.ask_secrets(IU, env + ["WIFI_SSID=HomeWifi"], ask_secret=never, isatty=True, kp=kpx)
check("--keepass: the token and the wifi's password come from the database, by their entry's title (any group, any case)",
      env == ["DOMAIN=x.org", f"CF_TUNNEL_TOKEN={FAKE}", "WIFI_SSID=HomeWifi", "WIFI_PSK=wifi-pass-123"], str(env and [kv.split("=")[0] for kv in env]))
check("…ONE password is typed for both — the database's (a wrong one re-asks) — and no other question is asked", len(pw_asked) == 2 and all("KeePass" in p for p in pw_asked), str(pw_asked))
check("…the password goes to keepassxc-cli on its stdin, never into its arguments", all("db-password" not in " ".join(a) for a, _ in [(c[0:1], 0) for c in cli_calls]) and ("show", "db-password") in cli_calls)
check("…and nothing secret is printed: not the token, not the wifi's password, not the database's", all(v not in out.getvalue() for v in (FAKE, "wifi-pass-123", "db-password")) and "from your KeePass database" in out.getvalue(), out.getvalue())
for ssid, why, what in (("Nope", 'no entry titled "Wifi Nope"', "an entry that is not there"), ("Short", "8 to 63", "an entry whose value cannot be a wifi password"),
                        ("Twice", "2 entries titled", "two entries with that title"), ("Old", 'no entry titled "Wifi Old"', "an entry in the recycle bin")):
    out = io.StringIO(); typed = ["typed-pass-1"]
    with contextlib.redirect_stdout(out):
        env = d.ask_secrets(IU, [f"WIFI_SSID={ssid}"], ask_secret=lambda p: typed.pop(0), isatty=True, kp=kpx)
    check(f"--keepass, {what}: said, and asked instead", env == [f"WIFI_SSID={ssid}", "WIFI_PSK=typed-pass-1"] and why in out.getvalue() and "asked instead" in out.getvalue(), out.getvalue())
check("…the database's password was still asked only that once", len(pw_asked) == 2, str(len(pw_asked)))
with contextlib.redirect_stdout(io.StringIO()):
    check("a blank database password aborts", d.ask_secrets(CFB, [], ask_secret=never, isatty=True, kp=d.KeePass(os.path.abspath(path), ask_secret=lambda p: "", isatty=True, cli=fake_cli)) is None)
    check("no terminal to ask the database's password on → refused", d.ask_secrets(CFB, [], isatty=False, kp=d.KeePass(os.path.abspath(path), isatty=False, cli=fake_cli)) is None)
    os.environ["SP_KEEPASS_PASSWORD"] = "db-password"
    check("SP_KEEPASS_PASSWORD answers it (automation)", d.ask_secrets(CFB, [], isatty=False, kp=d.KeePass(os.path.abspath(path), isatty=False, cli=fake_cli)) == [f"CF_TUNNEL_TOKEN={FAKE}"])
    os.environ["SP_KEEPASS_PASSWORD"] = "wrong"
    check("…a wrong one is refused, not asked again forever", d.ask_secrets(CFB, [], isatty=False, kp=d.KeePass(os.path.abspath(path), isatty=False, cli=fake_cli)) is None)
    os.environ.pop("SP_KEEPASS_PASSWORD")
check("a value given with --env wins over the database (it is not even opened)", d.ask_secrets(CFB, [f"CF_TUNNEL_TOKEN={FAKE}"], isatty=False, kp=d.KeePass(os.path.abspath(path), ask_secret=never, isatty=True, cli=fake_cli)) == [f"CF_TUNNEL_TOKEN={FAKE}"])
if _sh.which("keepassxc-cli"):   # the real program, on a throwaway database
    tmp = tempfile.mkdtemp(prefix="sp-keepass-test.")
    try:
        db = os.path.join(tmp, "t.kdbx")
        def kx(args, inp): return _sp.run(["keepassxc-cli"] + args, input=inp, capture_output=True, text=True)
        kx(["db-create", "-q", "-p", db], "db-password\ndb-password\n"); kx(["mkdir", "-q", db, "SelfPrivacy"], "db-password\n")
        kx(["add", "-q", "-p", db, "SelfPrivacy/Cloudflare tunnel token"], f"db-password\n{FAKE}\n"); kx(["add", "-q", "-p", db, "Wifi Home Net"], "db-password\nwifi pass with spaces\n")
        real = d.KeePass(db, ask_secret=ask_db(["nope", "db-password"]), isatty=True)
        with contextlib.redirect_stdout(io.StringIO()):
            env = d.ask_secrets(CFB, [], ask_secret=never, isatty=True, kp=real)
            env = env and d.ask_secrets(IU, env + ["WIFI_SSID=Home Net"], ask_secret=never, isatty=True, kp=real)
        check("the real keepassxc-cli: a wrong password re-asks, then the token and the wifi's password are read (a title with spaces, in a group)",
              env == [f"CF_TUNNEL_TOKEN={FAKE}", "WIFI_SSID=Home Net", "WIFI_PSK=wifi pass with spaces"], str(env and [kv.split("=")[0] for kv in env]))
    finally:
        _sh.rmtree(tmp, ignore_errors=True)
else:
    print("skip  the real keepassxc-cli (not installed)")
# ---- --disk: which of the server's disks the stick erases ----
def prep_with(**over):
    x = A(); x.__dict__.update(a.__dict__); x.env = ["USB_CONFIRMED=/dev/mmcblk0"]; x.__dict__.update(over)
    o = io.StringIO()
    with contextlib.redirect_stdout(o):
        r = d.install_run_prep(x, cat, tree=TREE, ask=None, keygen=keygen, resolve=gai_ok, when=when, isatty=False)
    return r, o.getvalue()
r, o = prep_with()
check("no --disk → only: the server's one internal disk, said before anything is written and in the full command", r and "TARGET_DISK=only" in r["env"] and "--disk only" in r["cmd_full"] and "ONE internal disk" in o and "never a disk of this computer" in o, o)
check("…as its flag, not as an --env", "--env TARGET_DISK" not in r["cmd_full"], r["cmd_full"])
r, o = prep_with(disk="ask")
check("--disk ask → the stick asks, you answer here", r and "TARGET_DISK=ask" in r["env"] and "--disk ask" in r["cmd_full"])
r, o = prep_with(disk="S3Z9NB0K123456X")
check("--disk <serial number> → that disk, without a question (the stick is told; nobody has to answer it)",
      r and "TARGET_DISK=S3Z9NB0K123456X" in r["env"] and "--disk S3Z9NB0K123456X" in r["cmd_full"] and "serial number S3Z9NB0K123456X" in o, o)
for name in ("sda", "nvme0n1", "/dev/sdb", "mmcblk0", "vda"):
    r, o = prep_with(disk=name)
    check(f"--disk {name}: a disk's NAME is refused (it can be another disk at the next start) — the serial number is asked for",
          r is None and "NAME" in o and "serial number" in o, o)
r, o = prep_with(disk="eui.0025385b71b0a1c2")
check("--disk <WWN> is taken like a serial number", r and "TARGET_DISK=eui.0025385b71b0a1c2" in r["env"], o)
r, o = prep_with(disk="X1; rm -rf /")
check("--disk with anything but a serial number is refused", r is None and "--disk" in o, o)
x = A(); x.__dict__.update(dict(ids=["install.cable-0a"], to_usb=None, wifi=None, on="cable-0a", domain=None, key=None, ip=None, token=None, env=[], disk="only"))
with contextlib.redirect_stdout(io.StringIO()) as o:
    r = d.install_run_prep(x, cat, tree=TREE, ask=None, keygen=keygen, resolve=gai_ok, when=when, isatty=False)
check("--disk without --to-usb is refused (only the stick erases a disk by itself)", r is None and "--to-usb" in o.getvalue(), o.getvalue())
# ---- a wifi name with a space: the written-out command still runs as it stands ----
import shlex
r, o = prep_with(wifi="Home Wifi 5", ids=["install"], on=None)
full = (r or {}).get("cmd_full", "")
check("a wifi name with a space is one quoted word of the written-out command", r and "--wifi 'Home Wifi 5'" in full, full)
words = shlex.split(full) if full else []
check("…so the recorded line gives the shell the same words back", "--wifi" in words and words[words.index("--wifi") + 1] == "Home Wifi 5"
      and "WIFI_SSID=Home Wifi 5" in r["env"], words)
check("…and plain words stay unquoted (the flake address, the key's path)", "--env ISO_FLAKE=github:" in full and "'--" not in full and "--domain yourname.duckdns.org" in full, full)
check("sh_word: a placeholder and plain values stay, what a shell would change is quoted",
      d.sh_word("<BOX_LAN_IP>") == "<BOX_LAN_IP>" and d.sh_word("DOMAIN=example.org") == "DOMAIN=example.org" and d.sh_word("a b") == "'a b'"
      and d.sh_word("x$y") == "'x$y'" and d.sh_word("it's") == "'it'\"'\"'s'")
# ---- the written-out command: the route and the database are on it, a secret never ----
r, o = prep_with(wifi="HomeWifi", reach="cloudflare", name="buy", keepass="/home/me/secrets.kdbx", env=["USB_CONFIRMED=/dev/mmcblk0", "WIFI_PSK=wifi-pass-123", f"CF_TUNNEL_TOKEN={FAKE}"])
full = r["cmd_full"] if r else ""
check("the full command of a USB install names the wifi, the disk, the database and the route",
      all(t in full for t in ("--wifi HomeWifi", "--disk only", "--keepass /home/me/secrets.kdbx", "--reach cloudflare --name buy")), full)
check("…and no secret: not the wifi's password, not the token, not even their names", all(t not in full for t in ("wifi-pass-123", FAKE, "WIFI_PSK", "CF_TUNNEL_TOKEN", "redacted")), full)
check("the secrets dash never prints, logs or records are named in one place", {"CF_TUNNEL_TOKEN", "WIFI_PSK", "API_TOKEN", "SP_KEEPASS_PASSWORD"} <= set(d.SECRET_ENV))
check("usb-0c's line names its setup (the default with --wifi is usb-0d)", (d.entry_by_id(cat, "install.usb").get("wifi_args_by_setup") or {}).get("usb-0c") == " --on usb-0c --wifi <SSID>")
# ---- a long step's progress: one bar on a terminal, a line at every tenth elsewhere and in the log ----
class Out(io.StringIO):
    def __init__(self, tty):
        super().__init__(); self._tty = tty
    encoding = "utf-8"
    def isatty(self):
        return self._tty
pm = d.progress_mark("[sp-progress] 37 358 974 building systemd-boot\n")
check("a chain's progress line is read (percent, done, total, what)", pm == {"pct": 37, "done": 358, "total": 974, "what": "building systemd-boot"}, pm)
check("…and nothing else is taken for one", d.progress_mark("   -- 4/6  nixos-install\n") is None and d.progress_mark("[sp-progress] soon\n") is None
      and d.progress_mark("[dash-found] IP=192.0.2.7\n") is None)
o = Out(True); bar = d.ProgressBar(out=o, colour=False, cols=80)
bar.show(pm); bar.show(d.progress_mark("[sp-progress] 38 371 974 building x\n")); bar.clear(); o.write("   -- 5/6  finishing\n")
v = o.getvalue()
check("on a terminal the bar is ONE line redrawn in place (no new line per report)…", v.count("\n") == 1 and v.count("\r\033[K") == 3
      and "[████████░░░░░░░░░░░░░░░░]  37%  358 of 974  building systemd-boot" in v, repr(v))
check("…and it gives way to the chain's next line", v.endswith("\r\033[K   -- 5/6  finishing\n"), repr(v[-60:]))
long = dict(pm, what="building " + "x" * 300)
check("the bar never wraps: it is cut to the terminal's width", len(d.ProgressBar(out=Out(True), colour=False, cols=60).text(long)) < 60)
check("in colour the done part is green", d.GREEN + "████████" + d.OFF in d.ProgressBar(out=Out(True), colour=True, cols=80).text(pm))
o = Out(False); bar = d.ProgressBar(out=o)
for n in range(0, 975):
    bar.show({"pct": n * 100 // 974, "done": n, "total": 974, "what": "building p%d" % n})
v = o.getvalue()
check("without a terminal (a pipe, CI): a plain line at every tenth, no control codes", v.count("\n") == 11 and "\r" not in v and "\033" not in v
      and "   … 50% (487 of 974) building p487\n" in v, repr(v[:200]))
bar = d.ProgressBar(out=Out(True), colour=False, cols=80)
lines = [l for l in (bar.log_line({"pct": n * 100 // 974, "done": n, "total": 974, "what": ""}) for n in range(0, 975)) if l]
check("the run's log gets a line at every tenth too (not a thousand)", len(lines) == 11 and lines[-1] == "   … 100% (974 of 974)\n", lines[-2:])
check("colour codes never reach a log", d.strip_ansi("\033[1;36m== 5. the stick installs ==\033[0m\n") == "== 5. the stick installs ==\n"
      and d.strip_ansi("plain ✓\n") == "plain ✓\n")
# ---- req 195: the checkouts' state is checked for every step of a run BEFORE anything is asked ----
import subprocess, tempfile, types
plan_args = types.SimpleNamespace(to_usb="/dev/sdz", domain="example.org", wifi="HomeWifi", on=None, env=[], reach="cloudflare", name="buy",
                                  ids=["install"], allow_dirty=False)
plan = d.run_plan(plan_args, cat)
check("an install line's plan, from its arguments alone: the install, then the make-reachable step",
      [e["id"] for e, _ in plan] == ["install.usb-0d", "reach.cloudflare-buy"], [e["id"] for e, _ in plan])
check("…the install's lock is the public repo's (its image comes from there), the route's is this computer's",
      plan and d._env_get(plan[0][1], "FLAKE") == d.ISO_FLAKE_URL and d._env_get(plan[1][1], "FLAKE") is None)
check("…without --reach only the install; plain ids are taken as they are",
      [e["id"] for e, _ in d.run_plan(types.SimpleNamespace(to_usb="/dev/sdz", wifi=None, on=None, env=[], reach=None, name=None, ids=[]), cat)] == ["install.usb-0a"]
      and [e["id"] for e, _ in d.run_plan(types.SimpleNamespace(to_usb=None, env=["X=1"], ids=["reach.cloudflare-buy", "no.such"]), cat)] == ["reach.cloudflare-buy"])
MM = {"msg": "flake.lock pins selfprivacy-api @ aaaaaaaaaaaa but the local api checkout is @ bbbbbbbbbbbb"}
seen = []
def st_install_ok_route_bad(e, env):
    seen.append(e["id"])
    return ({}, [], [], []) if e["id"].startswith("install.") else ({}, [], [], [MM])
lines = []
ok = d.checks_first(plan_args, cat, state=st_install_ok_route_bad, out=lines.append)
txt = d.strip_ansi("\n".join(lines))
check("a step AFTER the install that would be refused stops the run before anything is asked (the 13-minute install is not started)",
      ok is False and seen == ["install.usb-0d", "reach.cloudflare-buy"] and "pin-mismatch  reach.cloudflare-buy — flake.lock pins selfprivacy-api @ aaaaaaaaaaaa" in txt
      and "nothing was typed, written or erased" in txt and "install.usb-0d" not in txt, txt)
lines = []
ok = d.checks_first(plan_args, cat, state=lambda e, env: ({"manager": 2}, ["manager", "api"], ["api: submodule x"], [MM]), out=lines.append)
txt = d.strip_ansi("\n".join(lines))
check("every reason of every step is said at once (behind, uncommitted, drift, pin) — not one per try",
      ok is False and txt.count("behind-upstream") == 2 and txt.count("dirty  ") == 2 and txt.count("submodule-drift") == 2 and txt.count("pin-mismatch") == 2, txt)
check("a clean state lets the run go on, silently", d.checks_first(plan_args, cat, state=lambda e, env: ({}, [], [], []), out=lines.append) is True)
forced = types.SimpleNamespace(**{**vars(plan_args), "allow_dirty": True})
check("--allow-dirty skips the early check (it forces those gates; the run flags it)", d.checks_first(forced, cat, state=lambda e, env: 1 / 0) is True)
ref = d.state_refusals("install.usb-0d", {"manager": 1}, ["manager"], [], [MM])
check("the gates keep their order and their words (run_entry prints the first)",
      [d.strip_ansi(b[0]).split()[0] for b in ref] == ["behind-upstream", "dirty", "pin-mismatch"]
      and d.strip_ansi(ref[1][0]) == "dirty  install.usb-0d — uncommitted changes in: manager."
      and ref[1][1] == "  commit/sync them so every run shares one state, or pass --allow-dirty."
      and d.state_refusals("x", {}, [], [], []) == [], ref)
# a pin and a checkout with the very same files are the same code
with tempfile.TemporaryDirectory() as g:
    def git(*a):
        return subprocess.run(["git", "-C", g, "-c", "user.name=t", "-c", "user.email=t@example.org", "-c", "commit.gpgsign=false"] + list(a),
                              capture_output=True, text=True).stdout.strip()
    git("init", "-q"); open(os.path.join(g, "f"), "w").write("one\n"); git("add", "f"); git("commit", "-q", "-m", "a"); c1 = git("rev-parse", "HEAD")
    git("commit", "-q", "--allow-empty", "-m", "a merge that changed no file"); c2 = git("rev-parse", "HEAD")
    open(os.path.join(g, "f"), "w").write("two\n"); git("commit", "-q", "-am", "b"); c3 = git("rev-parse", "HEAD")
    check("two commits with the very same files correspond; a changed file, or a commit that is not there, does not",
          c1 != c2 and d.same_tree(g, c1, c2) and not d.same_tree(g, c2, c3) and not d.same_tree(g, c1, "0" * 40) and not d.same_tree(g + "/nope", c1, c2), (c1, c2, c3))
# a server's stamp: its pins, also when the install wrote none
LOCK = json.dumps({"nodes": {"selfprivacy-api": {"locked": {"rev": "5d8117d0de305de7686e"}}, "nixpkgs": {"locked": {"rev": "23d72dabcb3b12469f57"}}}})
asked = []
def show(rev, path):
    asked.append((rev, path)); return LOCK
old_stamp = {"pins": {}, "flake": "github:o/r?dir=backend", "flake_revision": "4251cf14179021f1661089c97fe934dab1df2a3b", "method": "usb-0d"}
check("a stamp written without pins: they are read from the lock of the flake revision it names (…?dir=backend → backend/flake.lock)",
      d.stamp_pins(old_stamp, show=show) == {"selfprivacy-api": "5d8117d0de305de7686e", "nixpkgs": "23d72dabcb3b12469f57"}
      and asked == [("4251cf14179021f1661089c97fe934dab1df2a3b", "backend/flake.lock")], asked)
asked.clear()
check("a stamp with its pins is taken at its word (top level or under pins); nothing is looked up",
      d.stamp_pins({"selfprivacy-api": "aaaa", "nixpkgs": "bbbb", "flake_revision": "4251cf1"}, show=show) == {"selfprivacy-api": "aaaa", "nixpkgs": "bbbb"}
      and d.stamp_pins({"pins": {"selfprivacy-api": "cccc", "nixpkgs": "dddd"}}, show=show)["nixpkgs"] == "dddd" and asked == [])
check("no pins and no revision: unknown — the server then counts as installed from other code",
      d.stamp_pins({"pins": {}}, show=show) == {"selfprivacy-api": "", "nixpkgs": ""}
      and len(d.box_pin_diffs({"pins": {}}, {"selfprivacy-api": "5d8117d0de30", "nixpkgs": "23d72dabcb3b"}, same=lambda a, b: False)) == 2)
want = {"selfprivacy-api": "bf2b18ae6c6d", "nixpkgs": "23d72dabcb3b"}
st = {"selfprivacy-api": "5d8117d0de305de7686e", "nixpkgs": "23d72dabcb3b12469f57"}
check("a server on another API commit is 'other code' — unless both commits hold the very same files; nixpkgs is compared strictly",
      d.box_pin_diffs(st, want, same=lambda a, b: False) == ["selfprivacy-api: box=5d8117d0de30 vs code=bf2b18ae6c6d"]
      and d.box_pin_diffs(st, want, same=lambda a, b: True) == []
      and d.box_pin_diffs(st, dict(want, nixpkgs="ffffffffffff"), same=lambda a, b: True) == ["nixpkgs: box=23d72dabcb3b vs code=ffffffffffff"])
# ==== req 198: the Tailscale route on a USB install — looked at first, its auth key asked before the stick is written, never on the stick ====
def tsk(kind):      # a made-up key of Tailscale's shape, put together here: no line of this file holds the shape of a real one
    return "tskey-" + (kind + "-" if kind else "") + "kTESTtest1" + "CNTRL-" + "a1B2c3D4e5F6g7H8" * 2
TSK = tsk("auth")
TSE = d.entry_by_id(cat, "reach.tailscale")
TSA = (TSE.get("asks") or [{}])[0]
check("the catalog's reach.tailscale asks for TAILSCALE_AUTHKEY — checked as an auth key, kept off the stick, with its KeePass entry",
      [(x["env"], x["check"], x.get("stick"), x.get("keepass")) for x in TSE.get("asks") or []] == [("TAILSCALE_AUTHKEY", "ts_authkey", False, "Tailscale auth key")], str(TSE.get("asks")))
check("…it says that a key works once, where a new one is made, and when the question may be left blank",
      "works once" in TSA.get("why", "") and "Generate auth key" in TSA.get("why", "") and "blank" in TSA.get("blank", "") and "spent" in TSA.get("once", ""))
check("…and neither its command, its line in the matrix nor its how-to puts the key on a command line",
      all("TAILSCALE_AUTHKEY" not in TSE[k] and "--auth" not in TSE[k] for k in ("cmd", "cmd_template", "run")), TSE["cmd_template"])
check("…the how-to shows the one line of a USB install", "./dash run install --to-usb <USB_STICK_PATH> --domain selfprivacy.box --reach tailscale" in TSE["run"])
check("the auth key is one of the secrets dash never prints, logs or records", "TAILSCALE_AUTHKEY" in d.SECRET_ENV)
# ---- the key's shape (whether it is still good, only Tailscale knows — and asking uses a one-time key up) ----
check("an auth key is taken as it is", d.ts_authkey(TSK) == (TSK, None) and d.ts_authkey(f"  {TSK}\n") == (TSK, None))
check("the whole command Tailscale shows is cut down to its key", d.ts_authkey(f"tailscale up --auth-key={TSK}") == (TSK, None)
      and d.ts_authkey(f"curl -fsSL https://tailscale.com/install.sh | sh && sudo tailscale up --auth-key='{TSK}'") == (TSK, None))
check("the older form of an auth key (tskey-<word>-<word>) is taken too", d.ts_authkey(tsk(""))[1] is None)
for bad_in, why in ((tsk("api"), "an API access token"), (tsk("client"), "an OAuth client's secret"),
                    (TSK[:30], "not one whole auth key"), (TSK + "-more", "not one whole auth key"), ("tskey-auth-", "only letters, digits and dashes"),
                    ("hello world", "no tskey-"), ("", "nothing was given"), (FAKE, "no tskey-")):
    v, msg = d.ts_authkey(bad_in)
    check(f"refused ({why}): {bad_in[:18]}…", v is None and why in (msg or ""), str(msg))
check("no word of a refusal repeats what was pasted", all((d.ts_authkey(x)[1] or "").find(x[11:]) < 0 for x in (tsk("api"), TSK[:30], TSK + "-more")))
red = d.redact_cmdline(f"x --auth-key={TSK} --env TAILSCALE_AUTHKEY={TSK} AUTHKEY={TSK} {TSK}")
check("an auth key is redacted wherever it shows (flag, env, bare)", TSK not in red and TSK[:22] not in red and "a1B2c3D4" not in red, red)
# ---- asked hidden: on a fresh install it is needed; for the step on its own it may be left blank (the server joined before) ----
answers = ["not a key", tsk("api"), f"tailscale up --auth-key={TSK}"]
out = io.StringIO()
with contextlib.redirect_stdout(out):
    env = d.ask_secrets(TSE, ["KEY=/k"], ask_secret=lambda p: answers.pop(0), isatty=True, fresh=True)
check("a wrong paste re-asks (and says what it is: an API token is not an auth key), the right one is kept", env == ["KEY=/k", f"TAILSCALE_AUTHKEY={TSK}"] and answers == []
      and "an API access token" in out.getvalue(), out.getvalue())
check("…the terminal shows its length, never the key; before the question: that the key must be a NEW one", TSK not in out.getvalue() and "a1B2c3D4" not in out.getvalue()
      and f"{len(TSK)} characters" in out.getvalue() and "A NEW Tailscale auth key" in out.getvalue(), out.getvalue())
check("…and on a fresh install nothing says it may be left blank (nothing is on the server yet)", "Leave it blank" not in out.getvalue() and "leave blank to abort" in out.getvalue(), out.getvalue())
with contextlib.redirect_stdout(io.StringIO()):
    check("a fresh install: a blank answer aborts; no terminal → refused", d.ask_secrets(TSE, [], ask_secret=lambda p: "", isatty=True, fresh=True) is None
          and d.ask_secrets(TSE, [], isatty=False, fresh=True) is None)
    check("given with --env TAILSCALE_AUTHKEY=… (automation): checked, not asked; refused when it is not an auth key",
          d.ask_secrets(TSE, [f"TAILSCALE_AUTHKEY={TSK}"], isatty=False, fresh=True) == [f"TAILSCALE_AUTHKEY={TSK}"]
          and d.ask_secrets(TSE, ["TAILSCALE_AUTHKEY=abc"], isatty=False, fresh=True) is None)
out = io.StringIO()
with contextlib.redirect_stdout(out):
    env = d.ask_secrets(TSE, ["KEY=/k"], ask_secret=lambda p: "", isatty=True)
check("the step on its own (the server may be in your tailnet already): blank is an answer — the run goes on without a key, and says so",
      env == ["KEY=/k"] and "Leave it blank when this server is in your tailnet already" in out.getvalue() and "none given" in out.getvalue(), out.getvalue())
answers = ["nope", ""]
out = io.StringIO()
with contextlib.redirect_stdout(out):
    env = d.ask_secrets(TSE, [], ask_secret=lambda p: answers.pop(0), isatty=True)
check("…a wrong paste there says that blank goes on without it", env == [] and "leave blank to go on without it" in out.getvalue(), out.getvalue())
with contextlib.redirect_stdout(io.StringIO()) as out:
    check("…and without a terminal the step runs without a key (it says itself when it turns out to need one)", d.ask_secrets(TSE, ["KEY=/k"], isatty=False) == ["KEY=/k"] and out.getvalue() == "", out.getvalue())
# ---- from the KeePass database: read, and warned that a kept key may be the spent one ----
DB["Tailscale auth key"] = TSK
os.environ.pop("SP_KEEPASS_PASSWORD", None)
out = io.StringIO()
with contextlib.redirect_stdout(out):
    env = d.ask_secrets(TSE, [], ask_secret=never, isatty=True, kp=d.KeePass(os.path.abspath(path), ask_secret=lambda p: "db-password", isatty=True, cli=fake_cli), fresh=True)
check("--keepass: the auth key comes from the entry \"Tailscale auth key\", nothing else is asked", env == [f"TAILSCALE_AUTHKEY={TSK}"], str(env and [kv.split("=")[0] for kv in env]))
check("…with the warning that a key works once (an entry kept from an earlier install is spent), and never the key itself",
      "A key works once" in out.getvalue() and "Put a new one in the entry first" in out.getvalue() and TSK not in out.getvalue() and "a1B2c3D4" not in out.getvalue(), out.getvalue())
DB["Tailscale auth key"] = tsk("api")
out = io.StringIO()
with contextlib.redirect_stdout(out):
    env = d.ask_secrets(TSE, [], ask_secret=lambda p: TSK, isatty=True, kp=d.KeePass(os.path.abspath(path), ask_secret=lambda p: "db-password", isatty=True, cli=fake_cli), fresh=True)
check("--keepass, an entry that holds another kind of Tailscale key: said, and asked instead", env == [f"TAILSCALE_AUTHKEY={TSK}"] and "an API access token" in out.getvalue() and "asked instead" in out.getvalue(), out.getvalue())
del DB["Tailscale auth key"]
# ---- --reach tailscale on an install ----
prep_ts = dict(prep, env=[kv if not kv.startswith("DOMAIN=") else "DOMAIN=selfprivacy.box" for kv in prep["env"]])
with contextlib.redirect_stdout(io.StringIO()):
    t = d.install_reach_prep(reach_args("tailscale", None), prep_ts, cat, ask_secret=lambda p: TSK, isatty=True)
check("--reach tailscale on a USB install → reach.tailscale with the install's key and the auth key", t and t["entry"]["id"] == "reach.tailscale"
      and sorted(t["env"]) == sorted([f"KEY={kp}", "DOMAIN=selfprivacy.box", f"TAILSCALE_AUTHKEY={TSK}"]), str(t and [kv.split("=")[0] for kv in t["env"]]))
with contextlib.redirect_stdout(io.StringIO()):
    check("…the key is needed there: a blank answer stops the run before the stick is written", d.install_reach_prep(reach_args("tailscale", None), prep_ts, cat, ask_secret=lambda p: "", isatty=True) is None)
o = io.StringIO()
with contextlib.redirect_stdout(o):
    t3 = d.install_reach_prep(reach_args("tailscale", None), {**prep_ts, "on": "cable-0a"}, cat, ask_secret=never, isatty=True)
check("--reach tailscale on a cable install is refused, with the route's own line for afterwards (no domain of yours: Tailscale names the server)",
      t3 is None and "./dash run reach.tailscale --on cable-0a --ip <BOX_LAN_IP> --key <SSH_KEY>" in o.getvalue() and "DOMAIN" not in o.getvalue(), o.getvalue())
full = d.reach_cmd_full("reach.tailscale", "usb-0a", "198.51.100.7", [f"KEY={kp}", f"TAILSCALE_AUTHKEY={TSK}"])
check("the make-reachable run's written-out command: its setup, the found address, the key — never the auth key",
      full == f"./dash run reach.tailscale --on usb-0a --ip 198.51.100.7 --key {kp}", full)
check("an install line's plan with --reach tailscale: the install, then reach.tailscale",
      [e["id"] for e, _ in d.run_plan(types.SimpleNamespace(to_usb="/dev/sdz", domain="selfprivacy.box", wifi="HomeWifi", on=None, env=[], reach="tailscale", name=None, ids=["install"]), cat)]
      == ["install.usb-0d", "reach.tailscale"])
# ---- the whole run: the look, the key asked, the install WITHOUT the key, then the route WITH it on the found server ----
saved = (d.run_entry, d.install_run_prep, d.alignment_gate, getpass.getpass, sys.stdin, d.cloudflare_first, d.tailscale_first)
real_cf = d.cloudflare_first
TS_LOOKS, TS_READY, CF_RAN = [], True, []
getpass_calls = [0]
def counted_ts_getpass(p=""):
    getpass_calls[0] += 1
    return "wifi-pass-123" if "wifi" in p.lower() else TSK
def fake_tailscale_first(args, cat):
    TS_LOOKS.append((args.reach, list(calls_run), getpass_calls[0]))
    return TS_READY
d.run_entry, d.install_run_prep, d.alignment_gate = fake_run_entry, lambda args, cat: dict(prep_ts, env=list(prep_ts["env"])), lambda: None
d.cloudflare_first = lambda args, cat: real_cf(args, cat, run=lambda argv: CF_RAN.append(argv) or 0)
d.tailscale_first = fake_tailscale_first
getpass.getpass, sys.stdin = counted_ts_getpass, TTY()
def run_ts(**over):
    global INSTALL_STATUS, FOUND
    INSTALL_STATUS, FOUND = over.get("status", "pass"), over.get("found", True)
    calls_run.clear()
    a = R(); a.__dict__.update(dict(ids=["install"], on=None, env=[], key=None, token=None, to_usb="/dev/sdb", domain="selfprivacy.box", wifi=None,
                                    reach="tailscale", name=None, config=None, net=None, record=False, server_log=None, ip=None,
                                    allow_dirty=False, vpn=None, all=False, level=None, category=None, tag=None))
    o = io.StringIO()
    with contextlib.redirect_stdout(o):
        try:
            d.cmd_run(a)
        except SystemExit:
            pass
    return o.getvalue()
try:
    o = run_ts()
    (i_id, i_k), (r_id, r_k) = calls_run if len(calls_run) == 2 else ((None, {}), (None, {}))
    check("one command runs the install, then reach.tailscale", (i_id, r_id) == ("install.usb-0a", "reach.tailscale"), str([c[0] for c in calls_run]))
    check("…before anything was asked or run, Tailscale was looked at (req 198) — and Cloudflare was not (no domain of yours on this route)",
          TS_LOOKS == [("tailscale", [], 0)] and CF_RAN == [], str((TS_LOOKS, CF_RAN)))
    check("…the auth key was asked once, before the install", getpass_calls[0] == 1, str(getpass_calls))
    check("…the install's chain does NOT get the auth key: it is not put on the stick", not any("TAILSCALE" in kv or TSK in kv for kv in i_k.get("extra_env") or []),
          str([kv.split("=")[0] for kv in i_k.get("extra_env") or []]))
    check("…and dash says so: it stays in this run's memory, the window is to be kept open — and never that the stick carries it",
          "TAILSCALE_AUTHKEY is not put on the stick" in o and "keep this window open" in o and "the stick carries" not in o, o[:600])
    check("…the install without --reach (it is the next run's) and without the guided finish", i_k.get("reach") is None and i_k.get("finish") is False, str(i_k.get("reach")))
    check("…the route runs on the server the chain found, with the install's key and the auth key",
          r_k.get("ip") == "198.51.100.7" and r_k.get("method") == "usb-0a" and f"KEY={kp}" in r_k.get("extra_env", []) and f"TAILSCALE_AUTHKEY={TSK}" in r_k.get("extra_env", []),
          str([kv.split("=")[0] for kv in r_k.get("extra_env") or []]))
    check("…recorded with its written-out command, without the auth key", r_k.get("cmd_full", "").startswith("./dash run reach.tailscale --on usb-0a --ip 198.51.100.7")
          and "tskey" not in r_k.get("cmd_full", "") and "TAILSCALE" not in r_k.get("cmd_full", ""), r_k.get("cmd_full"))
    check("…and the auth key is nowhere in what dash printed", TSK not in o and "a1B2c3D4" not in o)
    TS_READY = False
    n = getpass_calls[0]
    o = run_ts()
    check("a look that finds something to put right stops the run: nothing asked, nothing run", calls_run == [] and getpass_calls[0] == n and TS_LOOKS[-1] == ("tailscale", [], n), str((calls_run, TS_LOOKS)))
    TS_READY = True
    o = run_ts(status="fail")
    check("a failed install runs no route, and says the command to run once it is installed (the key is asked again there)",
          [c[0] for c in calls_run] == ["install.usb-0a"] and "./dash run reach.tailscale --on usb-0a --ip <BOX_LAN_IP>" in o and "asked again" in o and TSK not in o, o[-300:])
    o = run_ts(found=False)
    check("no address reported → no route, the command to run instead", [c[0] for c in calls_run] == ["install.usb-0a"] and "<BOX_LAN_IP>" in o and TSK not in o, o[-300:])
    prep_ts_plain = prep_ts
    prep_ts = dict(prep_ts_plain, ids=["install.usb-0d"], on="usb-0d", env=prep_ts_plain["env"] + ["WIFI_SSID=HomeWifi", "TARGET_DISK=only"])
    o = run_ts()
    (i_id, i_k), (r_id, r_k) = calls_run if len(calls_run) == 2 else ((None, {}), (None, {}))
    ie = i_k.get("extra_env") or []
    check("a wifi install: the wifi's password is asked too and rides on the stick — the auth key still does not",
          i_id == "install.usb-0d" and "WIFI_PSK=wifi-pass-123" in ie and not any("TAILSCALE" in kv for kv in ie) and f"TAILSCALE_AUTHKEY={TSK}" in r_k.get("extra_env", [])
          and not any(kv.startswith("WIFI_PSK=") for kv in r_k.get("extra_env", [])), str(([kv.split("=")[0] for kv in ie], [kv.split("=")[0] for kv in r_k.get("extra_env") or []])))
    check("…and neither secret is in what dash printed", "wifi-pass-123" not in o and TSK not in o, o[-300:])
    prep_ts = prep_ts_plain
finally:
    d.run_entry, d.install_run_prep, d.alignment_gate, getpass.getpass, sys.stdin, d.cloudflare_first, d.tailscale_first = saved
print(f"\n{'all good' if not bad else str(bad) + ' problem(s)'}")
sys.exit(1 if bad else 0)
