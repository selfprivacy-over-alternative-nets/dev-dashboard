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
import importlib.machinery, importlib.util, datetime, glob, json, os, socket, sys
sys.dont_write_bytecode = True   # no __pycache__ next to dash
path = sys.argv[1] if len(sys.argv) > 1 else "./dash"
loader = importlib.machinery.SourceFileLoader("dash", path)
spec = importlib.util.spec_from_loader("dash", loader)
d = importlib.util.module_from_spec(spec)
loader.exec_module(d)
os.environ["SP_KEEPASS_ASK"] = "0"   # (req 216: an install line here chooses no KeePass database — never its questions on the screen)
import tempfile as _tf, atexit as _ax, shutil as _sh; d.RUN_LOGS = _tf.mkdtemp(prefix="dash-run-logs-"); _ax.register(_sh.rmtree, d.RUN_LOGS, True)   # (req 216: never the real run logs)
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
_l = d.strip_ansi(ov).split("\n")
check("req 216: the path you gave in brackets on a line of its own, a blank line, then the drive (▶)",
      _l[0] == "USB drive to write — it will be ERASED." and _l[1] == f"(You gave: {MNT}):" and _l[2] == "" and _l[3].startswith("  ▶ mmcblk0"), "\n".join(_l[:4]))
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
def ask(prompt):   # req 216 (was req 142: the drive's name): an answer that is not ERASE re-asks — "erase" too (capitals) —, ERASE confirms
    asked.append(prompt); return ["sdb", "erase", "ERASE"][min(len(asked), 3) - 1]
prep = d.install_run_prep(a, cat, tree=TREE, ask=ask, keygen=keygen, resolve=gai_ok, when=when, isatty=True)
check("req 216: the drive is confirmed with ERASE; another answer re-asks (also 'erase')", prep is not None and len(asked) == 3 and "Type" in asked[0] and "ERASE" in asked[0], str(asked))
wrong = []
check("…three answers that are not ERASE: nothing written, no fourth question",
      d.install_run_prep(a, cat, tree=TREE, ask=lambda p: (wrong.append(p), "mmcblk0")[1], keygen=keygen, resolve=gai_ok, when=when, isatty=True) is None and len(wrong) == 3, str(len(wrong)))
env = dict(kv.split("=", 1) for kv in prep["env"])
check("the chain gets the drive, the confirmation, the domain, the transport, the key and the flakes from git",
      env.get("USB_DEV") == "/dev/mmcblk0" and env.get("USB_CONFIRMED") == "/dev/mmcblk0" and env.get("DOMAIN") == "yourname.duckdns.org"
      and env.get("TRANSPORT") == "https" and env.get("KEY") == kp and env.get("ISO_FLAKE", "").startswith("github:selfprivacy-over-alternative-nets/Manager-Ubuntu-SelfPrivacy-over-alternative-nets")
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
# ---- req 214: --no-tor — a server without the second way in (no Tor on it at all) ----
check("without --no-tor Tor stays on: no TOR for the chain (its default is on), nothing about it on the line",
      not any(kv.startswith("TOR=") for kv in prep["env"]) and "--no-tor" not in full and "TOR" not in full, full)
a6 = A(); a6.__dict__.update(a.__dict__); a6.no_tor = True; a6.env = ["USB_CONFIRMED=/dev/mmcblk0"]
r = d.install_run_prep(a6, cat, tree=TREE, ask=None, keygen=keygen, resolve=gai_ok, when=when, isatty=False)
check("--no-tor → TOR=off for the chain, and --no-tor on the written-out line (not as an --env)",
      r is not None and "TOR=off" in r["env"] and r["cmd_full"].split().count("--no-tor") == 1 and "--env TOR" not in r["cmd_full"], str(r and r["cmd_full"]))
a7 = A(); a7.__dict__.update(a6.__dict__); a7.env = ["USB_CONFIRMED=/dev/mmcblk0", "TOR=off"]; a7.no_tor = False
r = d.install_run_prep(a7, cat, tree=TREE, ask=None, keygen=keygen, resolve=gai_ok, when=when, isatty=False)
check("…--env TOR=off is the same install: written out as --no-tor", r is not None and "TOR=off" in r["env"] and " --no-tor" in r["cmd_full"]
      and "--env TOR" not in r["cmd_full"], str(r and r["cmd_full"]))
a7.env = ["USB_CONFIRMED=/dev/mmcblk0", "TOR=maybe"]
check("…--env TOR=maybe: refused (on or off)", d.install_run_prep(a7, cat, tree=TREE, ask=None, keygen=keygen, resolve=gai_ok, when=when, isatty=False) is None)
a8 = A(); a8.__dict__.update(a6.__dict__); a8.reach = "onion"
check("--no-tor with --reach onion: refused — Tor would be that server's only way in",
      d.install_run_prep(a8, cat, tree=TREE, ask=None, keygen=keygen, resolve=gai_ok, when=when, isatty=False) is None)
a9 = A(); a9.__dict__.update(a6.__dict__); a9.to_usb = None; a9.ids = ["install.cable-0a"]; a9.on = "cable-0a"; a9.env = []
check("--no-tor without --to-usb: refused (it decides what the stick installs)",
      d.install_run_prep(a9, cat, tree=TREE, ask=None, keygen=keygen, resolve=gai_ok, when=when, isatty=False) is None)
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
# ---- req 206: the Cloudflare API token's shape (dash makes the tunnel and fetches its token itself) ----
APITOK = "cfut_" + "TESTtokenAbCdEfGhIjKlMnOpQrStUvWxYz012345" + "a1B2c3"   # made up; in halves, so the scan stays quiet
LEGACY = "TESTlegacy" + "AbCdEfGhIjKlMnOpQrStUvWxYz0123"
check("an API token (cfut_…, cfat_…) is taken as it is; so is one of the kind made before 2026 (40 characters)",
      d.cf_apitoken(APITOK) == (APITOK, None) and d.cf_apitoken("cfat_" + APITOK[5:]) == ("cfat_" + APITOK[5:], None) and d.cf_apitoken(LEGACY) == (LEGACY, None))
check("…a pasted Authorization line or curl command is cut down to it", d.cf_apitoken(f'curl -H "Authorization: Bearer {APITOK}"') == (APITOK, None))
for bad_in, why in ((FAKE, "a tunnel token"), ("cfk_" + APITOK[5:], "Global API Key"), ("0123456789abcdef" * 2 + "0123456", "Global API Key"),
                    ("v1.0-" + "ab" * 20, "Origin CA key"), (APITOK[:30], "not one whole API token"), (f"{APITOK} {LEGACY}", "not one whole API token"), ("", "nothing was given")):
    v, msg = d.cf_apitoken(bad_in)
    check(f"refused ({why}): {bad_in[:14]}…", v is None and why in (msg or "") and (not bad_in or bad_in[:20] not in msg), str(msg))
# ---- asked hidden: a wrong paste re-asks, blank aborts, nothing printed but its length ----
cat = d.load_catalog()
CFB = d.entry_by_id(cat, "reach.cloudflare-buy")
check("req 206: the catalog's reach.cloudflare-buy asks for CF_API_TOKEN, checked as an API token, never put on the stick",
      [(a["env"], a["check"], a.get("stick")) for a in CFB.get("asks") or []] == [("CF_API_TOKEN", "cf_apitoken", False)], str(CFB.get("asks")))
check("…its api_setup is tools/cf_api.py, and what that makes — the tunnel's token — rides on the stick",
      CFB.get("api_setup") == "tools/cf_api.py" and [(m["env"], m["stick"]) for m in CFB.get("api_makes") or []] == [("CF_TUNNEL_TOKEN", True)])
# the asking itself (a wrong paste, blank, --env, KeePass) on an entry that asks the tunnel token, as reach.cloudflare-buy did before req 206
CFT = {"id": "test.tunnel-token", "asks": [{"env": "CF_TUNNEL_TOKEN", "what": "the Cloudflare tunnel token", "check": "cf_tunnel_token",
                                            "prompt": "Cloudflare tunnel token (eyJ…, hidden): ", "keepass": "Cloudflare tunnel token"}]}
check("…and its command never puts the token on a command line", "CF_TUNNEL_TOKEN" not in CFB["cmd"] and "--cf-tunnel-token" not in CFB["cmd"] and "TOKEN" not in CFB["cmd_template"], CFB["cmd"])
answers = ["not a token", FAKE]
out = io.StringIO()
with contextlib.redirect_stdout(out):
    env = d.ask_secrets(CFT, ["DOMAIN=x.org"], ask_secret=lambda p: answers.pop(0), isatty=True)
check("a wrong paste re-asks, the right one is kept for the chain's env", env == ["DOMAIN=x.org", f"CF_TUNNEL_TOKEN={FAKE}"] and answers == [], str(env))
check("…and the terminal shows its length, never the token", FAKE not in out.getvalue() and f"{len(FAKE)} characters" in out.getvalue(), out.getvalue())
with contextlib.redirect_stdout(io.StringIO()):
    check("a blank answer aborts", d.ask_secrets(CFT, [], ask_secret=lambda p: "", isatty=True) is None)
    check("no terminal and not given → refused (it is never taken from a prompt that cannot show)", d.ask_secrets(CFT, [], isatty=False) is None)
    check("given with --env CF_TUNNEL_TOKEN=… (automation): checked, not asked", d.ask_secrets(CFT, [f"CF_TUNNEL_TOKEN={FAKE}"], isatty=False) == [f"CF_TUNNEL_TOKEN={FAKE}"])
    check("…and refused when it is not a tunnel token", d.ask_secrets(CFT, ["CF_TUNNEL_TOKEN=abc"], isatty=False) is None)
# ---- --reach on an install ----
class R: pass
def reach_args(reach, name, env=()):
    x = R(); x.reach, x.name, x.env = reach, name, list(env); return x
prep = {"ids": ["install.usb-0a"], "on": "usb-0a", "env": ["USB_DEV=/dev/sdb", "USB_CONFIRMED=/dev/sdb", "DOMAIN=example.org", "TRANSPORT=https", f"KEY={kp}", "ISO_FLAKE=x", "FLAKE=y"], "cmd_full": "…"}
with contextlib.redirect_stdout(io.StringIO()):
    t = d.install_reach_prep(reach_args("cloudflare", "buy"), prep, cat, ask_secret=lambda p: APITOK, isatty=True)
check("--reach cloudflare --name buy on a USB install → reach.cloudflare-buy with the install's key and domain, and the API token",
      t and t["entry"]["id"] == "reach.cloudflare-buy" and sorted(t["env"]) == sorted([f"KEY={kp}", "DOMAIN=example.org", f"CF_API_TOKEN={APITOK}"]), str(t and t["env"]))
with contextlib.redirect_stdout(io.StringIO()):
    t2 = d.install_reach_prep(reach_args("cloudflare", "trycf"), prep, cat, isatty=False)
check("--reach cloudflare --name trycf: nothing to ask, the key and the domain only", t2 and t2["entry"]["id"] == "reach.cloudflare-trycf" and sorted(t2["env"]) == sorted([f"KEY={kp}", "DOMAIN=example.org"]), str(t2 and t2["env"]))
for rr, nn, setup, why in (("cloudflare", "nope", "usb-0a", "no make-reachable entry"), ("cloudflare", "buy", "cable-0a", "USB-stick install")):
    o = io.StringIO()
    with contextlib.redirect_stdout(o):
        t3 = d.install_reach_prep(reach_args(rr, nn), {**prep, "on": setup}, cat, ask_secret=lambda p: FAKE, isatty=True)
    check(f"--reach {rr} --name {nn} on {setup} is refused ({why})", t3 is None and why in o.getvalue(), o.getvalue())
full = d.reach_cmd_full("reach.cloudflare-buy", "usb-0a", "198.51.100.7", [f"KEY={kp}", "DOMAIN=example.org", f"CF_TUNNEL_TOKEN={FAKE}", f"CF_API_TOKEN={APITOK}"])
check("the make-reachable run's written-out command: its setup, the found address, the key, the domain — never the token",
      full == f"./dash run reach.cloudflare-buy --on usb-0a --ip 198.51.100.7 --key {kp} --env DOMAIN=example.org", full)
red = d.redact_cmdline(f"x --cf-tunnel-token {FAKE} --env CF_TUNNEL_TOKEN={FAKE} {FAKE}")
check("a tunnel token is redacted wherever it shows (flag, env, bare)", FAKE not in red and FAKE[:20] not in red, red)
red = d.redact_cmdline(f"x --env CF_API_TOKEN={APITOK} {APITOK}")
check("…and so is a Cloudflare API token (env, bare)", APITOK not in red and APITOK[:12] not in red, red)
# ---- verify item 60: the DuckDNS token is asked hidden (or read from KeePass), never on a command line ----
DDT = "1a2b3c4d-" + "5e6f-4a7b-8c9d-0e1f2a3b4c5d"   # made up; in halves, so the scan stays quiet
check("a DuckDNS token (8-4-4-4-12 hex) is taken as it is; upper case is lowered", d.duckdns_token(DDT) == (DDT, None) and d.duckdns_token(DDT.upper()) == (DDT, None))
check("…a pasted update link is cut down to its token", d.duckdns_token(f"https://www.duckdns.org/update?domains=yourname&token={DDT}&ip=") == (DDT, None))
for bad_in, why in ((DDT[:30], "not one whole DuckDNS token"), (f"{DDT} {DDT[:-1]}0", "not one whole DuckDNS token"), ("", "nothing was given")):
    v, msg = d.duckdns_token(bad_in)
    check(f"refused ({why}): {bad_in[:12]}…", v is None and why in (msg or "") and (not bad_in or bad_in[:20] not in msg), str(msg))
DDE = d.entry_by_id(cat, "reach.ipv6-duckdns")
check("the catalog's reach.ipv6-duckdns asks for DUCKDNS_TOKEN, checked as one, kept in KeePass as \"DuckDNS token\" — req 193: the stick carries it",
      [(a["env"], a["check"], a.get("stick"), a.get("keepass")) for a in DDE.get("asks") or []] == [("DUCKDNS_TOKEN", "duckdns_token", True, "DuckDNS token")], str(DDE.get("asks")))
check("…and the image must have the server's own updater (selfprivacy-duckdns)", DDE.get("image_needs") == ["nixos/sp-duckdns.nix", "nixos/sp-duckdns.sh"], str(DDE.get("image_needs")))
check("…and none of its command lines carries the token", all("DUCKDNS_TOKEN=" not in DDE[k] and "--duckdns-token" not in DDE[k] for k in ("cmd", "run", "cmd_template")), DDE["cmd_template"])
with contextlib.redirect_stdout(io.StringIO()):
    t = d.install_reach_prep(reach_args("ipv6", "duckdns"), {**prep, "env": [kv.replace("example.org", "yourname.duckdns.org") for kv in prep["env"]]}, cat,
                             ask_secret=lambda p: DDT, isatty=True)
check("--reach ipv6 --name duckdns on a USB install → reach.ipv6-duckdns with the install's key and name, and the DuckDNS token asked now",
      t and t["entry"]["id"] == "reach.ipv6-duckdns" and sorted(t["env"]) == sorted([f"KEY={kp}", "DOMAIN=yourname.duckdns.org", f"DUCKDNS_TOKEN={DDT}"]), str(t and t["env"]))
with contextlib.redirect_stdout(io.StringIO()):
    t = d.install_reach_prep(reach_args("ipv6", "buy"), prep, cat, isatty=False)
check("--reach ipv6 --name buy: nothing to ask, the key and the domain only", t and t["entry"]["id"] == "reach.ipv6-buy" and sorted(t["env"]) == sorted([f"KEY={kp}", "DOMAIN=example.org"]), str(t and t["env"]))
full = d.reach_cmd_full("reach.ipv6-duckdns", "usb-0a", "198.51.100.7", [f"KEY={kp}", "DOMAIN=yourname.duckdns.org", f"DUCKDNS_TOKEN={DDT}"])
check("the DuckDNS make-reachable run's written-out command never names the token", DDT not in full and "DUCKDNS" not in full, full)
red = d.redact_cmdline(f"x --env DUCKDNS_TOKEN={DDT}")
check("…and a DuckDNS token given with --env is redacted", DDT not in red, red)
# ---- the whole run: the install (no guided finish, the route's secret kept from its chain), then the route on the found server ----
calls_run = []
def fake_run_entry(e, *a, **k):
    calls_run.append((e["id"], k))
    if e["id"].startswith("install."):
        return {"status": INSTALL_STATUS, **({"found": {"IP": "198.51.100.7", "MAC": "aa:bb:cc:dd:ee:ff"}} if FOUND else {})}
    return {"status": "pass"}
class TTY(io.StringIO):
    def isatty(self): return True
saved = (d.run_entry, d.install_run_prep, d.alignment_gate, getpass.getpass, sys.stdin, d.cloudflare_first, d.cloudflare_setup)
CF_SETUPS, CF_SETUP_OK = [], True   # req 206: the clicks through Cloudflare's API — the real ones in tools/test_cf_api.py; here a stand-in
def fake_cloudflare_setup(args, entry, env, fresh, **k):
    CF_SETUPS.append((list(calls_run), fresh, d._env_get(env, "CF_API_TOKEN")))
    if not CF_SETUP_OK:
        return None
    return [kv for kv in env if not kv.startswith("CF_API_TOKEN=")] + [f"CF_TUNNEL_TOKEN={FAKE}"]
d.cloudflare_setup = fake_cloudflare_setup
d.run_entry, d.install_run_prep, d.alignment_gate = fake_run_entry, lambda args, cat: dict(prep, env=list(prep["env"])), lambda: None
CF_LOOKS, CF_READY = [], True      # req 196: the look at Cloudflare and the registrar is its own test (tools/test_cf_check.py); here a stand-in
def fake_cloudflare_first(args, cat):
    CF_LOOKS.append((args.domain, list(calls_run), getpass_calls[0]))
    return CF_READY
d.cloudflare_first = fake_cloudflare_first
getpass_calls = [0]
def counted_getpass(p=""):
    getpass_calls[0] += 1
    return APITOK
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
    check("req 206: the API set-up ran once, as an install (a new tunnel), with the asked API token, before anything ran",
          CF_SETUPS == [([], True, APITOK)], str([(c[0], c[1]) for c in CF_SETUPS]))
    check("…the install's chain gets the tunnel token it fetched: the stick carries it to the server (req 193) — the API token it does not",
          f"CF_TUNNEL_TOKEN={FAKE}" in (i_k.get("extra_env") or []) and not any(kv.startswith("CF_API_TOKEN=") for kv in i_k.get("extra_env") or []),
          str([kv.split("=")[0] for kv in i_k.get("extra_env") or []]))
    check("…and no list of what the image must carry: this route needs nothing of the installed system (req 203)",
          not any(kv.startswith("SP_IMAGE_NEEDS") for kv in i_k.get("extra_env") or []), str([kv.split("=")[0] for kv in i_k.get("extra_env") or []]))
    _logs = sorted(glob.glob(os.path.join(d.RUN_LOGS, "*.log")), key=os.path.getmtime)
    _log = open(_logs[-1]).read() if _logs else ""
    check("…and dash says so in the run's log (req 216: not on the screen), without the token", "the stick carries CF_TUNNEL_TOKEN to the server" in _log
          and FAKE not in _log and APITOK not in _log, _log[:400])
    check("…the route runs on the server the chain found, with the install's key, the domain and the token",
          r_k.get("ip") == "198.51.100.7" and r_k.get("method") == "usb-0a" and f"KEY={kp}" in r_k.get("extra_env", []) and f"CF_TUNNEL_TOKEN={FAKE}" in r_k.get("extra_env", []), str(r_k))
    check("…recorded with its written-out command, without the token", r_k.get("cmd_full", "").startswith("./dash run reach.cloudflare-buy --on usb-0a --ip 198.51.100.7") and FAKE not in r_k.get("cmd_full", ""), r_k.get("cmd_full"))
    check("…and neither token is anywhere in what dash printed", FAKE not in o and FAKE[:20] not in o and APITOK not in o and APITOK[:12] not in o)
    check("…nor the API token in what the route got", not any(kv.startswith("CF_API_TOKEN=") for kv in r_k.get("extra_env", [])), str(r_k.get("extra_env")))
    check("…and before anything was asked or run, the settings at Cloudflare and the registrar were looked at (req 196)", CF_LOOKS == [("example.org", [], 0)], str(CF_LOOKS))
    CF_READY = False
    o = run()
    check("…a look that finds something to put right stops the run: nothing asked, nothing run", calls_run == [] and CF_LOOKS[-1] == ("example.org", [], CF_LOOKS[-1][2]) and getpass_calls[0] == CF_LOOKS[-1][2], str((calls_run, CF_LOOKS, getpass_calls)))
    CF_READY = True
    CF_SETUP_OK = False
    n_setups = len(CF_SETUPS)
    o = run()
    check("req 206: a set-up that stops (a ✗, or a no) stops the run: nothing run, the stick not written", calls_run == [] and len(CF_SETUPS) == n_setups + 1, str(calls_run))
    CF_SETUP_OK = True
    o = run(status="fail")
    check("a failed install runs no route, and says the command to run once it is installed", [c[0] for c in calls_run] == ["install.usb-0a"] and "./dash run reach.cloudflare-buy --on usb-0a --ip <BOX_LAN_IP>" in o, o[-300:])
    o = run(found=False)
    check("no address reported → no route, the command to run instead", [c[0] for c in calls_run] == ["install.usb-0a"] and "<BOX_LAN_IP>" in o and FAKE not in o, o[-300:])
    # req 193: with a wifi, its password is asked too (hidden) and goes to the install's chain; neither secret is printed
    prep_plain = prep
    prep = dict(prep_plain, ids=["install.usb-0d"], on="usb-0d", env=prep_plain["env"] + ["WIFI_SSID=HomeWifi", "TARGET_DISK=only"])
    getpass.getpass = lambda p="": "wifi-pass-123" if "wifi" in p.lower() else APITOK
    o = run()
    (i_id, i_k), (r_id, r_k) = calls_run if len(calls_run) == 2 else ((None, {}), (None, {}))
    ie = i_k.get("extra_env") or []
    check("a wifi install asks the wifi's password too; the chain gets the wifi, its password and the token (all for the stick)",
          i_id == "install.usb-0d" and "WIFI_SSID=HomeWifi" in ie and "WIFI_PSK=wifi-pass-123" in ie and f"CF_TUNNEL_TOKEN={FAKE}" in ie, str([kv.split("=")[0] for kv in ie]))
    check("…the route gets the token but not the wifi's password", f"CF_TUNNEL_TOKEN={FAKE}" in r_k.get("extra_env", []) and not any(kv.startswith("WIFI_PSK=") for kv in r_k.get("extra_env", [])), str(r_k.get("extra_env")))
    check("…and neither secret is in what dash printed", "wifi-pass-123" not in o and FAKE not in o, o[-300:])
    prep = prep_plain
finally:
    d.run_entry, d.install_run_prep, d.alignment_gate, getpass.getpass, sys.stdin, d.cloudflare_first, d.cloudflare_setup = saved

# ==== req 193: the stick carries the credentials; one password (the KeePass database's) instead of a question per secret ====
import tempfile, types, shutil as _sh, subprocess as _sp
# req 216: the wifi's password is checked against the wifi THIS computer is on (never this laptop's real wifi in a test)
_here = {}
d.ASK_VERIFY["wifi_here"] = lambda env, typed: d.wifi_check_here(env, typed, here=lambda ssid: _here.get(ssid))
check("the key a WPA wifi makes of a password (PBKDF2-SHA1, IEEE 802.11i's test vector)",
      d.wpa_pmk("password", "IEEE") == "f42c6fc52df0ebef9ebb4b90b38a5f90" + "2e83fe1b135a70e23aed762e9710a12e")   # (public; in two halves for the scan)
check("…a 64-hex key is the key itself", d.wpa_pmk("A1" * 32, "x") == "a1" * 32)
_here["HomeWifi"] = "right password"
check("this computer is on that wifi with that password → it works, said",
      d.wifi_check_here(["WIFI_SSID=HomeWifi"], "right password", here=_here.get) == (True, 'it works: the same as this computer\'s for "HomeWifi"'))
r, why = d.wifi_check_here(["WIFI_SSID=HomeWifi"], "wrong password", here=_here.get)
check("…another password → not this computer's (asked again), the password not repeated", r is False and "wrong password" not in why and "HomeWifi" in why, why)
check("…the same wifi as its 64-hex key → the same key, it works", d.wifi_check_here(["WIFI_SSID=HomeWifi"], d.wpa_pmk("right password", "HomeWifi"), here=_here.get)[0] is True)
check("…this computer not on that wifi → not checked, said so", d.wifi_check_here(["WIFI_SSID=Other"], "anything1", here=_here.get) == (None, 'not checked: this computer is not connected to "Other"'))
_nm = {("-t", "-f", "UUID,TYPE", "connection", "show", "--active"): "u-eth:802-3-ethernet\nu-w:802-11-wireless\n",
       ("-g", "802-11-wireless.ssid", "connection", "show", "uuid", "u-w"): "HomeWifi\n",
       ("-s", "-g", "802-11-wireless-security.psk", "connection", "show", "uuid", "u-w"): "right password\n"}
check("…the password read from NetworkManager: the active wifi connection with that name", d.wifi_psk_here("HomeWifi", run=lambda a: _nm.get(tuple(a), "")) == "right password"
      and d.wifi_psk_here("Other", run=lambda a: _nm.get(tuple(a), "")) is None)
answers = ["wrong password", "right password"]
out = io.StringIO()
with contextlib.redirect_stdout(out):
    env = d.ask_secrets(d.entry_by_id(cat, "install.usb-0d"), ["WIFI_SSID=HomeWifi"], ask_secret=lambda p: answers.pop(0), isatty=True)
check("asked: one that is not this computer's re-asks; the right one is kept, with '✓ … it works'", env == ["WIFI_SSID=HomeWifi", "WIFI_PSK=right password"] and answers == []
      and "it works" in out.getvalue() and "right password" not in out.getvalue() and "wrong password" not in out.getvalue(), out.getvalue())
with contextlib.redirect_stdout(io.StringIO()):
    check("given with --env and not this computer's: refused", d.ask_secrets(d.entry_by_id(cat, "install.usb-0d"), ["WIFI_SSID=HomeWifi", "WIFI_PSK=wrong password"], isatty=False) is None)
_here.clear()
# req 216: the wifi is looked for BEFORE any question (2026-12-11: a wrong name stopped the run after the tunnel was made anew)
_a = types.SimpleNamespace(wifi="HomeWifi", to_usb="/dev/sdz")
o = []
check("the wifi in range: it goes on, nothing on the screen", d.wifi_first(_a, scan=lambda: ["Neighbour", "HomeWifi"], out=o.append) is True and o == [], str(o))
o = []
check("not in range: it stops, and says nothing was asked or written", d.wifi_first(_a, scan=lambda: ["Neighbour"], out=o.append) is False
      and "not in range" in o[0] and "nothing asked" in o[1] and "/dev/sdz not written" in o[1], str(o))
o = []
check("…the same name in other capitals: said which (the name is written as the router shows it)", d.wifi_first(_a, scan=lambda: ["homewifi"], out=o.append) is False
      and "'homewifi'" in o[0], str(o))
def never(*a): raise AssertionError("looked or asked: " + str(a))
check("no NetworkManager here, no --wifi, no stick: it goes on", d.wifi_first(_a, scan=lambda: None) is True
      and d.wifi_first(types.SimpleNamespace(wifi=None, to_usb="/dev/sdz"), scan=never) is True and d.wifi_first(types.SimpleNamespace(wifi="x", to_usb=None), scan=never) is True)
check("a wifi password: 8 to 63 characters, or the 64-hex key", d.wpa_psk("12345678")[0] == "12345678" and d.wpa_psk("x" * 63)[0] and d.wpa_psk("a1" * 32)[0] == "a1" * 32)
check("…refused: 7 characters, 64 that are not hex, a letter WPA does not take", all(d.wpa_psk(v)[0] is None and "8 to 63" in d.wpa_psk(v)[1] for v in ("1234567", "z" * 64, "pässword1", "")))
IU = d.entry_by_id(cat, "install.usb-0d")
check("the catalog's USB install asks the wifi's password — only with a wifi — and knows its KeePass entry",
      [(x["env"], x.get("when"), x["check"], x.get("keepass")) for x in IU.get("asks") or []] == [("WIFI_PSK", "WIFI_SSID", "wpa_psk", "Wifi {WIFI_SSID}")], str(IU.get("asks")))
check("…and the Cloudflare route knows its token's KeePass entry", CFB["asks"][0].get("keepass") == "Cloudflare API token")
check("req 216: its section is headed 'Configuring Cloudflare for the <domain> tunnel'", CFB["asks"][0].get("heading") == "Configuring Cloudflare for the {DOMAIN} tunnel", str(CFB["asks"][0].get("heading")))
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
    env = d.ask_secrets(CFT, ["DOMAIN=x.org"], ask_secret=never, isatty=True, kp=kpx)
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
check("req 220: what was typed because the database lacked it is remembered (title + value), to be saved there at the run's end",
      [t["title"] for t in d.TYPED_KEEPS] == ["Wifi Nope", "Wifi Short", "Wifi Twice", "Wifi Old"]
      and all(t["value"] == "typed-pass-1" for t in d.TYPED_KEEPS), str([t["title"] for t in d.TYPED_KEEPS]))
d.TYPED_KEEPS[:] = []
with contextlib.redirect_stdout(io.StringIO()):
    check("a blank database password aborts", d.ask_secrets(CFT, [], ask_secret=never, isatty=True, kp=d.KeePass(os.path.abspath(path), ask_secret=lambda p: "", isatty=True, cli=fake_cli)) is None)
    check("no terminal to ask the database's password on → refused", d.ask_secrets(CFT, [], isatty=False, kp=d.KeePass(os.path.abspath(path), isatty=False, cli=fake_cli)) is None)
    os.environ["SP_KEEPASS_PASSWORD"] = "db-password"
    check("SP_KEEPASS_PASSWORD answers it (automation)", d.ask_secrets(CFT, [], isatty=False, kp=d.KeePass(os.path.abspath(path), isatty=False, cli=fake_cli)) == [f"CF_TUNNEL_TOKEN={FAKE}"])
    os.environ["SP_KEEPASS_PASSWORD"] = "wrong"
    check("…a wrong one is refused, not asked again forever", d.ask_secrets(CFT, [], isatty=False, kp=d.KeePass(os.path.abspath(path), isatty=False, cli=fake_cli)) is None)
    os.environ.pop("SP_KEEPASS_PASSWORD")
check("a value given with --env wins over the database (it is not even opened)", d.ask_secrets(CFT, [f"CF_TUNNEL_TOKEN={FAKE}"], isatty=False, kp=d.KeePass(os.path.abspath(path), ask_secret=never, isatty=True, cli=fake_cli)) == [f"CF_TUNNEL_TOKEN={FAKE}"])
if _sh.which("keepassxc-cli"):   # the real program, on a throwaway database
    tmp = tempfile.mkdtemp(prefix="sp-keepass-test.")
    try:
        db = os.path.join(tmp, "t.kdbx")
        def kx(args, inp): return _sp.run(["keepassxc-cli"] + args, input=inp, capture_output=True, text=True)
        kx(["db-create", "-q", "-p", db], "db-password\ndb-password\n"); kx(["mkdir", "-q", db, "SelfPrivacy"], "db-password\n")
        kx(["add", "-q", "-p", db, "SelfPrivacy/Cloudflare tunnel token"], f"db-password\n{FAKE}\n"); kx(["add", "-q", "-p", db, "Wifi Home Net"], "db-password\nwifi pass with spaces\n")
        real = d.KeePass(db, ask_secret=ask_db(["nope", "db-password"]), isatty=True)
        with contextlib.redirect_stdout(io.StringIO()):
            env = d.ask_secrets(CFT, [], ask_secret=never, isatty=True, kp=real)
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
r, o = prep_with(wifi="HomeWifi", reach="cloudflare", name="buy", keepass="/home/me/secrets.kdbx", env=["USB_CONFIRMED=/dev/mmcblk0", "WIFI_PSK=wifi-pass-123", f"CF_TUNNEL_TOKEN={FAKE}", f"CF_API_TOKEN={APITOK}"])
full = r["cmd_full"] if r else ""
check("the full command of a USB install names the wifi, the disk, the database and the route",
      all(t in full for t in ("--wifi HomeWifi", "--disk only", "--keepass /home/me/secrets.kdbx", "--reach cloudflare --name buy")), full)
check("…and no secret: not the wifi's password, not the token, not even their names", all(t not in full for t in ("wifi-pass-123", FAKE, APITOK, "WIFI_PSK", "CF_TUNNEL_TOKEN", "CF_API_TOKEN", "redacted")), full)
check("the secrets dash never prints, logs or records are named in one place", {"CF_TUNNEL_TOKEN", "CF_API_TOKEN", "WIFI_PSK", "API_TOKEN", "SP_KEEPASS_PASSWORD"} <= set(d.SECRET_ENV))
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
      and len(d._pin_diff(d.stamp_pins({"pins": {}}, show=show), {"selfprivacy-api": "5d8117d0de30", "nixpkgs": "23d72dabcb3b"}, lambda a, b: False)) == 2)
want = {"selfprivacy-api": "bf2b18ae6c6d", "nixpkgs": "23d72dabcb3b"}
st = {"selfprivacy-api": "5d8117d0de305de7686e", "nixpkgs": "23d72dabcb3b12469f57"}
check("a server on another API commit is 'other code' — unless both commits hold the very same files; nixpkgs is compared strictly",
      d._pin_diff(st, want, lambda a, b: False) == [("selfprivacy-api", "5d8117d0de305de7686e", "bf2b18ae6c6d")]
      and d._pin_diff(st, want, lambda a, b: True) == []
      and d._pin_diff(st, dict(want, nixpkgs="ffffffffffff"), lambda a, b: True) == [("nixpkgs", "23d72dabcb3b12469f57", "ffffffffffff")])
# ==== req 212: a step against an installed server looks three ways — the server (is it what was installed on it?), GitHub (what would
#      a new install put on it now?), this computer (its checkout against GitHub) — and only the first can stop it ====
A1, A2, NX = "c9c3f4ea99cc" + "a" * 28, "4f750469f1cb", "02c2b5b48355"     # made up: two API commits, one nixpkgs
SYS = "/nix/store/" + "s" * 32 + "-nixos-system-selfprivacy"
st212 = {"pins": {"selfprivacy-api": A1, "nixpkgs": NX + "x" * 28}, "system": SYS}
GH = {"repo": "Manager", "ref": "origin/main", "pins": {"selfprivacy-api": A2, "nixpkgs": NX}, "local_pins": {"selfprivacy-api": A2, "nixpkgs": NX},
      "ahead": 0, "behind": 0, "dirty": False, "fetched": True}
bc = d.box_three_checks(st212, {"system": SYS}, GH)
txt = [(lv, who, t) for lv, who, t in bc["lines"]]
check("the case of 2026-12-10: the server is what the stick installed, GitHub got a newer API during the install — NOT refused; three lines",
      bc["changed"] is None and [(lv, who) for lv, who, _ in txt] == [("ok", "the server"), ("note", "GitHub"), ("ok", "this computer")]
      and "runs what was installed on it (API c9c3f4ea, nixpkgs 02c2b5b4)" in txt[0][2]
      and "API 4f750469 since the server was installed (it has API c9c3f4ea) — a new install takes it; this run tests what the server has" in txt[1][2]
      and txt[2][2] == "the same as GitHub" and bc["newer"] == [("selfprivacy-api", A1, A2)], txt)
bc = d.box_three_checks(st212, {"system": SYS.replace("sss", "ttt", 1)}, GH)
check("…a server whose running system is not the one written at its install IS refused: changed since it was installed (rebuilt or edited)",
      bool(bc["changed"]) and bc["lines"][0][0] == "bad" and "changed since it was installed" in bc["lines"][0][2] and "rebuilt or edited" in bc["lines"][0][2], bc["lines"])
bc = d.box_three_checks({"pins": st212["pins"]}, {"system": SYS}, GH)
bc2 = d.box_three_checks(st212, None, GH)
check("…a record without a running system, or a server whose running system cannot be read: a note, not refused",
      bc["changed"] is None and bc["lines"][0][0] == "note" and "not known" in bc["lines"][0][2]
      and bc2["changed"] is None and bc2["lines"][0][0] == "note" and "could not be read" in bc2["lines"][0][2], (bc["lines"], bc2["lines"]))
bc = d.box_three_checks(dict(st212, pins={"selfprivacy-api": A2 + "0" * 28, "nixpkgs": NX + "x" * 28}), {"system": SYS}, GH)
check("…the server on what GitHub has (a long commit against a short one): ✓ GitHub, a new install would put the same on it",
      bc["newer"] == [] and bc["lines"][1][0] == "ok" and "the same as the server" in bc["lines"][1][2], bc["lines"])
bc = d.box_three_checks(st212, {"system": SYS}, GH, same=lambda a, b: True)
check("…another API commit with the very same files counts as the same (same_tree); nixpkgs is compared strictly",
      bc["newer"] == [] and d.box_three_checks(dict(st212, pins={"selfprivacy-api": A1, "nixpkgs": "f" * 12}), {"system": SYS}, GH,
                                                 same=lambda a, b: True)["newer"] == [("nixpkgs", "f" * 12, NX)])
bc = d.box_three_checks(st212, {"system": SYS}, dict(GH, ahead=1, behind=2, dirty=True), local_notes=["the API checkout has changes not committed — on no server"])
t3 = bc["lines"][2][2]
check("…this computer: behind (git pull), ahead (on no server a stick installs: it is built from GitHub), uncommitted, the API checkout — a note, never refused",
      bc["changed"] is None and bc["lines"][2][0] == "note" and "Manager is 2 commits behind GitHub — git pull there" in t3
      and "Manager has 1 commit not on GitHub — on no server a stick installs (it is built from GitHub)" in t3
      and "Manager has changes not committed" in t3 and "the API checkout has changes not committed" in t3, t3)
bc = d.box_three_checks(st212, {"system": SYS}, dict(GH, fetched=False))
check("…GitHub not reachable now: its last fetched state, said so", bc["lines"][1][1] == "GitHub (as last fetched)", bc["lines"])
bc = d.box_three_checks(st212, {"system": SYS}, {"why": "Manager has no origin/main", "local_pins": {"selfprivacy-api": A2, "nixpkgs": NX}})
check("…no GitHub to look at: said why; this computer's checkout compared with the server instead — still a note",
      bc["changed"] is None and bc["lines"][1] == ("note", "GitHub", "not looked at (Manager has no origin/main)")
      and bc["lines"][2][0] == "note" and "its checkout pins API 4f750469 (the server has API c9c3f4ea)" in bc["lines"][2][2], bc["lines"])
lines = []
d.print_box_checks("reach.cloudflare-buy", d.box_three_checks(st212, {"system": SYS}, GH), out=lines.append)
pl = [d.strip_ansi(x) for x in lines]
check("…printed under the step: one line each, the server · GitHub · this computer, marked ✓ · ✗",
      len(pl) == 4 and pl[1].split()[:3] == ["the", "server", "✓"] and pl[2].split()[:2] == ["GitHub", "·"] and pl[3].split()[:3] == ["this", "computer", "✓"], pl)
RCB, L3E = d.entry_by_id(cat, "reach.cloudflare-buy"), next(e for e in cat["tests"] if e.get("level") == "L3")
check("which checkouts a step against an installed server does NOT refuse on: Manager and the API (the server carries their code); "
      "never for an install, a VM, or the app's checkout of an L3 run",
      d.server_side(RCB, "usb-0d") == {"manager", "api"} and d.server_side(RCB, "vm") == set()
      and d.server_side(d.entry_by_id(cat, "install.usb-0d"), "usb-0d") == set() and d.server_side(L3E, "usb-0d") == {"manager", "api"}
      and "app" in d.entry_repos(L3E), (d.server_side(RCB, "usb-0d"), d.server_side(L3E, "usb-0d")))
check("…so the step's own early check has nothing to refuse (no checkout looked at), and a plain run of it goes on to the server",
      d.entry_state(RCB, [], setup="usb-0d") == ({}, [], [], [])
      and d.checks_first(types.SimpleNamespace(to_usb=None, env=[], ids=["reach.cloudflare-buy"], on="usb-0d", allow_dirty=False), cat,
                         out=lines.append) is True)
src = open(os.path.join(d.ROOT, "dash"), encoding="utf-8").read()
check("…run_entry: the old 'stale-box' refusal is gone; a changed server is refused as server-changed (forced: flagged), the looks recorded (box_newer)",
      "stale-box{OFF}" not in src and "server-changed{OFF}" in src and 'f.append("server-changed")' in src and 'base["box_newer"]' in src
      and "state_refusals(entry[\"id\"], _g_behind, _g_dirty, _g_drift, _g_pins)" in src)
with tempfile.TemporaryDirectory() as g:      # github_side on a real checkout with an "origin" (no network: a local bare repo)
    def git(c, *a):
        return subprocess.run(["git", "-C", c, "-c", "user.name=t", "-c", "user.email=t@example.org", "-c", "commit.gpgsign=false"] + list(a),
                              capture_output=True, text=True).stdout.strip()
    lock = lambda api: json.dumps({"nodes": {"selfprivacy-api": {"locked": {"rev": api}}, "nixpkgs": {"locked": {"rev": NX + "y" * 28}}}})
    o, w = os.path.join(g, "origin.git"), os.path.join(g, "mgr")
    git(g, "init", "-q", "--bare", "-b", "main", o); git(g, "clone", "-q", o, w)
    os.makedirs(os.path.join(w, "backend")); open(os.path.join(w, "backend", "flake.lock"), "w").write(lock(A1))
    git(w, "checkout", "-q", "-b", "main"); git(w, "add", "."); git(w, "commit", "-q", "-m", "pin A1"); git(w, "push", "-q", "origin", "main")
    LP = os.path.join(w, "backend", "flake.lock")
    g1 = d.github_side(LP, fetch=False)
    open(LP, "w").write(lock(A2)); git(w, "commit", "-q", "-am", "pin A2")
    g2 = d.github_side(LP, fetch=False)
    open(os.path.join(w, "x"), "w").write("x"); git(w, "add", "x")
    g3 = d.github_side(LP, fetch=False)
    check("github_side: GitHub's pins (origin/main's lock), this checkout's, ahead / behind / uncommitted — read from git, nothing else",
          g1["ref"] == "origin/main" and g1["pins"]["selfprivacy-api"] == A1[:12] and (g1["ahead"], g1["behind"], g1["dirty"]) == (0, 0, False)
          and g2["pins"]["selfprivacy-api"] == A1[:12] and g2["local_pins"]["selfprivacy-api"] == A2[:12] and g2["ahead"] == 1
          and g3["dirty"] is True and d.github_side(os.path.join(g, "none.lock"))["why"], (g1, g2, g3))
# ==== req 198 + req 202: the Tailscale route on a USB install — looked at first; your API ACCESS TOKEN asked before the stick is
#      written; with it your tailnet is set up and the server's one-time auth key made (tools/ts_api.py); req 193: that key rides on
#      the stick (the server joins with it at its first start), the token never ====
def tsk(kind):      # a made-up key of Tailscale's shape, put together here: no line of this file holds the shape of a real one
    return "tskey-" + (kind + "-" if kind else "") + "kTESTtest1" + "CNTRL-" + "a1B2c3D4e5F6g7H8" * 2
TSK = tsk("auth")          # the server's one-time auth key — the one dash makes now
TOK = tsk("api")           # your API access token — the one dash asks
TSE = d.entry_by_id(cat, "reach.tailscale")
TSA = (TSE.get("asks") or [{}])[0]
check("the catalog's reach.tailscale asks for TAILSCALE_API_TOKEN — checked as an API access token, kept off the stick, with its KeePass entry",
      [(x["env"], x["check"], x.get("stick"), x.get("keepass")) for x in TSE.get("asks") or []] == [("TAILSCALE_API_TOKEN", "ts_apitoken", False, "Tailscale API access token")], str(TSE.get("asks")))
check("…and names the tool that sets your tailnet up with it (req 202)", TSE.get("api_setup") == "tools/ts_api.py" and os.path.isfile(os.path.join(d.ROOT, TSE["api_setup"])))
check("…it says what the token does, where it is made, that it stays on this computer — and it may never be left blank",
      "Generate access token" in TSA.get("why", "") and "stays on this computer" in TSA.get("why", "") and "auth key itself" in TSA.get("why", "")
      and not TSA.get("blank") and "run out" in TSA.get("once", ""))
check("…and neither its command, its line in the matrix nor its how-to puts a key or the token on a command line",
      all(x not in TSE[k] for x in ("TAILSCALE_AUTHKEY", "TAILSCALE_API_TOKEN", "--auth", "tskey-api-k") for k in ("cmd", "cmd_template", "run")), TSE["cmd_template"])
check("…the how-to shows the one line of a USB install", "./dash run install --to-usb <USB_STICK_PATH> --domain selfprivacy.box --reach tailscale" in TSE["run"])
check("the token and the auth key are secrets dash never prints, logs or records", {"TAILSCALE_AUTHKEY", "TAILSCALE_API_TOKEN"} <= set(d.SECRET_ENV))
# ---- the auth key's shape (dash checks the key Tailscale's API made, before it hands it on) ----
check("an auth key is taken as it is", d.ts_authkey(TSK) == (TSK, None) and d.ts_authkey(f"  {TSK}\n") == (TSK, None))
check("the whole command Tailscale shows is cut down to its key", d.ts_authkey(f"tailscale up --auth-key={TSK}") == (TSK, None))
for bad_in, why in ((tsk("api"), "an API access token"), (TSK[:30], "not one whole auth key"), ("", "nothing was given")):
    v, msg = d.ts_authkey(bad_in)
    check(f"an auth key refused ({why}): {bad_in[:18]}…", v is None and why in (msg or ""), str(msg))
# ---- the token's shape (whether Tailscale takes it, the set-up asks Tailscale) ----
check("an API access token is taken as it is, or cut out of what was pasted with it", d.ts_apitoken(TOK) == (TOK, None) and d.ts_apitoken(f"  {TOK}\n") == (TOK, None)
      and d.ts_apitoken(f'curl -u "{TOK}:" https://api.tailscale.com/api/v2/tailnet/-/devices') == (TOK, None))
for bad_in, why in ((TSK, "dash makes the server's auth key itself"), (tsk("client"), "an OAuth client's secret"), (TOK[:30], "not one whole API access token"),
                    (TOK + "-more", "not one whole API access token"), ("tskey-api-", "only letters, digits and dashes"), ("hello world", "no tskey-"),
                    ("", "nothing was given"), (FAKE, "no tskey-")):
    v, msg = d.ts_apitoken(bad_in)
    check(f"a token refused ({why}): {bad_in[:18]}…", v is None and why in (msg or ""), str(msg))
check("no word of a refusal repeats what was pasted", all((d.ts_apitoken(x)[1] or "").find(x[11:]) < 0 for x in (TSK, TOK[:30], TOK + "-more")))
red = d.redact_cmdline(f"x --env TAILSCALE_API_TOKEN={TOK} TOKEN={TOK} {TOK} {TSK}")
check("the token and the key are redacted wherever they show (env, bare)", TOK not in red and TSK not in red and "a1B2c3D4" not in red, red)
# ---- asked hidden: always needed (the set-up and the key need it), on an install and for the step on its own ----
answers = ["not a key", TSK, TOK]
out = io.StringIO()
with contextlib.redirect_stdout(out):
    env = d.ask_secrets(TSE, ["KEY=/k"], ask_secret=lambda p: answers.pop(0), isatty=True, fresh=True)
check("a wrong paste re-asks (an auth key pasted: dash makes that one now), the right one is kept", env == ["KEY=/k", f"TAILSCALE_API_TOKEN={TOK}"] and answers == []
      and "dash makes the server's auth key itself" in out.getvalue(), out.getvalue())
check("…the terminal shows its length, never the token; before the question: what it does", TOK not in out.getvalue() and "a1B2c3D4" not in out.getvalue()
      and f"{len(TOK)} characters" in out.getvalue() and "Your Tailscale API access token" in out.getvalue(), out.getvalue())
with contextlib.redirect_stdout(io.StringIO()):
    check("a blank answer aborts — on an install and for the step on its own; no terminal → refused",
          d.ask_secrets(TSE, [], ask_secret=lambda p: "", isatty=True, fresh=True) is None and d.ask_secrets(TSE, [], ask_secret=lambda p: "", isatty=True) is None
          and d.ask_secrets(TSE, [], isatty=False) is None)
    check("given with --env TAILSCALE_API_TOKEN=… (automation): checked, not asked; refused when it is no API access token",
          d.ask_secrets(TSE, [f"TAILSCALE_API_TOKEN={TOK}"], isatty=False, fresh=True) == [f"TAILSCALE_API_TOKEN={TOK}"]
          and d.ask_secrets(TSE, [f"TAILSCALE_API_TOKEN={TSK}"], isatty=False, fresh=True) is None)
# ---- from the KeePass database ----
DB["Tailscale API access token"] = TOK
os.environ.pop("SP_KEEPASS_PASSWORD", None)
out = io.StringIO()
with contextlib.redirect_stdout(out):
    env = d.ask_secrets(TSE, [], ask_secret=never, isatty=True, kp=d.KeePass(os.path.abspath(path), ask_secret=lambda p: "db-password", isatty=True, cli=fake_cli), fresh=True)
check("--keepass: the token comes from the entry \"Tailscale API access token\", nothing else is asked", env == [f"TAILSCALE_API_TOKEN={TOK}"], str(env and [kv.split("=")[0] for kv in env]))
check("…with the note that a run-out token stops the run before anything is written, and never the token itself",
      "has run out" in out.getvalue() and TOK not in out.getvalue() and "a1B2c3D4" not in out.getvalue(), out.getvalue())
DB["Tailscale API access token"] = TSK
out = io.StringIO()
with contextlib.redirect_stdout(out):
    env = d.ask_secrets(TSE, [], ask_secret=lambda p: TOK, isatty=True, kp=d.KeePass(os.path.abspath(path), ask_secret=lambda p: "db-password", isatty=True, cli=fake_cli), fresh=True)
check("--keepass, an entry that holds an auth key (the old route's): said, and asked instead", env == [f"TAILSCALE_API_TOKEN={TOK}"] and "auth key" in out.getvalue() and "asked instead" in out.getvalue(), out.getvalue())
del DB["Tailscale API access token"]
# ---- tailscale_setup (req 202): the set-up with the token, then the server's one-time key in the token's place ----
TSRUN, TSMINT = [], []
def ts_run(rc):
    return lambda argv, env: TSRUN.append((argv, env.get("TAILSCALE_API_TOKEN"))) or rc
def ts_mint(rc, key):
    return lambda argv, env: TSMINT.append((argv, env.get("TAILSCALE_API_TOKEN"))) or types.SimpleNamespace(returncode=rc, stdout=key + "\n", stderr="" if rc == 0 else "Tailscale made no auth key (HTTP 403)")
ua = types.SimpleNamespace(to_usb="/dev/sdz", reach="tailscale")
o = []
env2 = d.tailscale_setup(ua, TSE, [f"KEY={kp}", "DOMAIN=selfprivacy.box", f"TAILSCALE_API_TOKEN={TOK}"], fresh=True, run=ts_run(0), mint=ts_mint(0, TSK), out=o.append)
check("set up with the token (ts_api.py setup --fresh, the token in its environment only), then the key made (ts_api.py mint)",
      [a[1:] for a, _ in TSRUN] == [["/".join([d.ROOT, "tools/ts_api.py"]), "setup", "--fresh"]] and TSRUN[0][1] == TOK
      and [a[2:] for a, _ in TSMINT] == [["mint"]] and TSMINT[0][1] == TOK and not any(TOK in x for a, _ in TSRUN + TSMINT for x in a), str((TSRUN, TSMINT)))
check("…the key takes the token's place: the step after the install gets the key, never the token",
      env2 == [f"KEY={kp}", "DOMAIN=selfprivacy.box", f"TAILSCALE_AUTHKEY={TSK}"], str(env2 and [kv.split("=")[0] for kv in env2]))
check("…the key is kept to be withdrawn when the run ends (by its id, with the token), and said so — never the key itself",
      d._TS_MINTED == [(TOK, "kTESTtest1CNTRL")] and "withdrawn when this run ends" in "\n".join(o) and TSK not in "\n".join(o), str((d._TS_MINTED, o)))
DROPS = []
o = []
d.ts_drop_minted(run=lambda argv, env: DROPS.append((argv[2:], env.get("TAILSCALE_API_TOKEN"))) or 0, out=o.append)
check("ts_drop_minted: ts_api.py drop <the key's id>, the token in its environment; then nothing is left to withdraw",
      DROPS == [(["drop", "kTESTtest1CNTRL"], TOK)] and d._TS_MINTED == [] and "withdrawn ✓" in d.strip_ansi("\n".join(o)), str((DROPS, o)))
TSRUN.clear(); TSMINT.clear(); o = []
r = d.tailscale_setup(ua, TSE, [f"TAILSCALE_API_TOKEN={TOK}"], fresh=True, run=ts_run(1), mint=ts_mint(0, TSK), out=o.append,
                      argv=["run", "install", "--to-usb", "/dev/sdz", "--domain", "selfprivacy.box", "--reach", "tailscale"])
txt = d.strip_ansi("\n".join(o))
check("a set-up with something to put right stops the run: no key made, the stick not written, the line to run again",
      r is None and TSMINT == [] and d._TS_MINTED == [] and "/dev/sdz not written, no disk erased" in txt
      and "./dash run install --to-usb /dev/sdz --domain selfprivacy.box --reach tailscale" in txt, txt)
o = []
r = d.tailscale_setup(ua, TSE, [f"TAILSCALE_API_TOKEN={TOK}"], fresh=True, run=ts_run(0), mint=ts_mint(1, ""), out=o.append)
check("no key from the API: the run stops, with Tailscale's words", r is None and "HTTP 403" in "\n".join(o) and d._TS_MINTED == [], "\n".join(o))
TSRUN.clear()
check("the step on its own: set up without --fresh (a machine named selfprivacy may be this very server)",
      d.tailscale_setup(types.SimpleNamespace(to_usb=None), TSE, [f"TAILSCALE_API_TOKEN={TOK}"], fresh=False, run=ts_run(0), mint=ts_mint(0, TSK), out=lambda x: None) is not None
      and TSRUN[0][0][2:] == ["setup"], str(TSRUN))
d._TS_MINTED.clear()
check("an entry without api_setup: its env as it was", d.tailscale_setup(ua, d.entry_by_id(cat, "reach.cloudflare-trycf"), ["X=1"], fresh=True, run=never, mint=never) == ["X=1"])
# ---- req 206: one door for the route's company's API; dash's cloudflare_setup with its tool stood in for ----
_seen = []
_saved_api = (d.cloudflare_setup, d.tailscale_setup)
d.cloudflare_setup = lambda a, e, env, fresh, **k: _seen.append(("cloudflare", e["id"], fresh)) or env
d.tailscale_setup = lambda a, e, env, fresh, **k: _seen.append(("tailscale", e["id"], fresh)) or env
d.route_api_setup(ua, d.entry_by_id(cat, "reach.cloudflare-buy"), [], fresh=True); d.route_api_setup(ua, d.entry_by_id(cat, "reach.tailscale"), [], fresh=False)
d.route_api_setup(ua, d.entry_by_id(cat, "reach.cloudflare-trycf"), [], fresh=True)
d.cloudflare_setup, d.tailscale_setup = _saved_api
check("route_api_setup: the Cloudflare route to Cloudflare's, the Tailscale route to Tailscale's; the quick tunnel to none",
      _seen == [("cloudflare", "reach.cloudflare-buy", True), ("tailscale", "reach.tailscale", False)], str(_seen))
CFE = d.entry_by_id(cat, "reach.cloudflare-buy")
def cf_tools(setup_rc, tok_rc, tok_out, look_rcs=()):
    calls, looks = [], list(look_rcs)
    run_ = lambda a, e: calls.append(("setup", a[2:], e.get("CF_API_TOKEN"))) or setup_rc
    fetch = lambda a, e: calls.append(("token", a[2:], e.get("CF_API_TOKEN"))) or types.SimpleNamespace(returncode=tok_rc, stdout=tok_out, stderr="HTTP 403 — 10000: Authentication error")
    look_ = lambda a, e: calls.append(("look", a[2:], e.get("CF_TUNNEL_TOKEN"))) or (looks.pop(0) if looks else 0)
    return calls, run_, fetch, look_
_cf_check = os.environ.pop("SP_CF_CHECK", None)
calls, run_, fetch, look_ = cf_tools(0, 0, FAKE + "\n", (1, 0))
o = []
r = d.cloudflare_setup(types.SimpleNamespace(to_usb="/dev/sdz", domain="example.org"), CFE, [f"KEY={kp}", "DOMAIN=example.org", f"CF_API_TOKEN={APITOK}"], fresh=True,
                       run=run_, fetch=fetch, look=look_, out=o.append, waits=(0, 0))
check("cloudflare_setup: setup --fresh, then the tunnel's token, then the look of req 196 with it — the API token only in the tools' environment",
      [c[0] for c in calls] == ["setup", "token", "look", "look"] and calls[0][1] == ["setup", "--domain", "example.org", "--fresh"]
      and calls[0][2] == APITOK and calls[2][1] == ["--domain", "example.org", "--token-env", "CF_TUNNEL_TOKEN"] and calls[2][2] == FAKE, str(calls))
check("…the look that still finds a ✗ is made again (Cloudflare's nameservers a moment behind); it passed: the tunnel token in the API token's place",
      r == [f"KEY={kp}", "DOMAIN=example.org", f"CF_TUNNEL_TOKEN={FAKE}"], str(r))
check("…said without the token", "fetched just now through the API" in "\n".join(o) and FAKE not in "\n".join(o) and APITOK not in "\n".join(o), "\n".join(o))
for what, args_ in (("setup says ✗ (or you said no)", (1, 0, FAKE, ())), ("no tunnel token", (0, 1, "", ())), ("a token that is none", (0, 0, "garbage", ())),
                    ("the look keeps finding a ✗", (0, 0, FAKE, (1, 1)))):
    calls, run_, fetch, look_ = cf_tools(*args_)
    o = []
    r = d.cloudflare_setup(types.SimpleNamespace(to_usb="/dev/sdz", domain="example.org"), CFE, ["DOMAIN=example.org", f"CF_API_TOKEN={APITOK}"], fresh=True,
                           run=run_, fetch=fetch, look=look_, out=o.append, waits=(0, 0),
                           argv=["run", "install", "--to-usb", "/dev/sdz", "--domain", "example.org", "--reach", "cloudflare", "--name", "buy"])
    txt = d.strip_ansi("\n".join(o))
    check(f"cloudflare_setup, {what}: None — the run stops before the stick is written", r is None and (("/dev/sdz not written" in txt
          and "./dash run install --to-usb /dev/sdz --domain example.org --reach cloudflare --name buy" in txt) or "could not be fetched" in txt), txt)
calls, run_, fetch, look_ = cf_tools(0, 0, FAKE, ())
d.cloudflare_setup(types.SimpleNamespace(to_usb=None, domain=None), CFE, ["DOMAIN=example.net", f"CF_API_TOKEN={APITOK}"], fresh=False, run=run_, fetch=fetch, look=look_, out=lambda x: None)
check("the step on its own: setup without --fresh (the server's tunnel is kept), the domain from --env DOMAIN", calls[0][1] == ["setup", "--domain", "example.net"], str(calls))
if _cf_check is not None:
    os.environ["SP_CF_CHECK"] = _cf_check
# ---- --reach tailscale on an install ----
prep_ts = dict(prep, env=[kv if not kv.startswith("DOMAIN=") else "DOMAIN=selfprivacy.box" for kv in prep["env"]])
with contextlib.redirect_stdout(io.StringIO()):
    t = d.install_reach_prep(reach_args("tailscale", None), prep_ts, cat, ask_secret=lambda p: TOK, isatty=True)
check("--reach tailscale on a USB install → reach.tailscale with the install's key and the token", t and t["entry"]["id"] == "reach.tailscale"
      and sorted(t["env"]) == sorted([f"KEY={kp}", "DOMAIN=selfprivacy.box", f"TAILSCALE_API_TOKEN={TOK}"]), str(t and [kv.split("=")[0] for kv in t["env"]]))
with contextlib.redirect_stdout(io.StringIO()):
    check("…the token is needed there: a blank answer stops the run before the stick is written", d.install_reach_prep(reach_args("tailscale", None), prep_ts, cat, ask_secret=lambda p: "", isatty=True) is None)
o = io.StringIO()
with contextlib.redirect_stdout(o):
    t3 = d.install_reach_prep(reach_args("tailscale", None), {**prep_ts, "on": "cable-0a"}, cat, ask_secret=never, isatty=True)
check("--reach tailscale on a cable install is refused, with the route's own line for afterwards (no domain of yours: Tailscale names the server)",
      t3 is None and "./dash run reach.tailscale --on cable-0a --ip <BOX_LAN_IP> --key <SSH_KEY>" in o.getvalue() and "DOMAIN" not in o.getvalue(), o.getvalue())
full = d.reach_cmd_full("reach.tailscale", "usb-0a", "198.51.100.7", [f"KEY={kp}", f"TAILSCALE_AUTHKEY={TSK}", f"TAILSCALE_API_TOKEN={TOK}"])
check("the make-reachable run's written-out command: its setup, the found address, the key — never the auth key dash made, never the token",
      full == f"./dash run reach.tailscale --on usb-0a --ip 198.51.100.7 --key {kp}", full)
check("an install line's plan with --reach tailscale: the install, then reach.tailscale",
      [e["id"] for e, _ in d.run_plan(types.SimpleNamespace(to_usb="/dev/sdz", domain="selfprivacy.box", wifi="HomeWifi", on=None, env=[], reach="tailscale", name=None, ids=["install"]), cat)]
      == ["install.usb-0d", "reach.tailscale"])
# ---- the whole run: the look, the token asked, the tailnet set up and the key made, the install WITHOUT either, the route WITH the key ----
saved = (d.run_entry, d.install_run_prep, d.alignment_gate, getpass.getpass, sys.stdin, d.cloudflare_first, d.tailscale_first, d.tailscale_setup)
real_cf = d.cloudflare_first
TS_LOOKS, TS_READY, CF_RAN, TS_SETUPS, TS_SET_OK = [], True, [], [], True
getpass_calls = [0]
def counted_ts_getpass(p=""):
    getpass_calls[0] += 1
    return "wifi-pass-123" if "wifi" in p.lower() else DDT if "duckdns" in p.lower() else TOK
def fake_tailscale_first(args, cat):
    TS_LOOKS.append((args.reach, list(calls_run), getpass_calls[0]))
    return TS_READY
def fake_tailscale_setup(args, entry, env, fresh):
    TS_SETUPS.append((entry["id"], fresh, _env_get(env, "TAILSCALE_API_TOKEN") == TOK, list(calls_run), getpass_calls[0]))
    return [kv for kv in env if not kv.startswith("TAILSCALE_API_TOKEN=")] + [f"TAILSCALE_AUTHKEY={TSK}"] if TS_SET_OK else None
def _env_get(env, k):
    return next((kv.split("=", 1)[1] for kv in env if kv.startswith(k + "=")), None)
d.run_entry, d.install_run_prep, d.alignment_gate = fake_run_entry, lambda args, cat: dict(prep_ts, env=list(prep_ts["env"])), lambda: None
d.cloudflare_first = lambda args, cat: real_cf(args, cat, run=lambda argv: CF_RAN.append(argv) or 0)
d.tailscale_first, d.tailscale_setup = fake_tailscale_first, fake_tailscale_setup
getpass.getpass, sys.stdin = counted_ts_getpass, TTY()
def run_ts(**over):
    global INSTALL_STATUS, FOUND
    INSTALL_STATUS, FOUND = over.get("status", "pass"), over.get("found", True)
    calls_run.clear()
    a = R(); a.__dict__.update(dict(ids=["install"], on=None, env=[], key=None, token=None, to_usb="/dev/sdb", domain="selfprivacy.box", wifi=None,
                                    reach="tailscale", name=None, config=None, net=None, record=False, server_log=None, ip=None,
                                    allow_dirty=False, vpn=None, all=False, level=None, category=None, tag=None))
    a.__dict__.update(over.get("args", {}))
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
    check("…the token was asked once, before the install", getpass_calls[0] == 1, str(getpass_calls))
    check("…then, still before the install, the tailnet set up with it — as a fresh install (req 202)",
          TS_SETUPS == [("reach.tailscale", True, True, [], 1)], str(TS_SETUPS))
    check("…req 193: the install's chain gets the server's one-time key (the stick carries it), never the token",
          f"TAILSCALE_AUTHKEY={TSK}" in (i_k.get("extra_env") or []) and not any("TAILSCALE_API_TOKEN" in kv or TOK in kv for kv in i_k.get("extra_env") or []),
          str([kv.split("=")[0] for kv in i_k.get("extra_env") or []]))
    check("…and the app's API token, made by dash (64 hex): the stick carries that too",
          any(__import__("re").fullmatch(r"API_TOKEN=[0-9a-f]{64}", kv) for kv in i_k.get("extra_env") or []), str([kv.split("=")[0] for kv in i_k.get("extra_env") or []]))
    check("…the chain is told what the image must carry for this route — the Tailscale service and its first-start join — and looks before it writes the stick (req 203)",
          "SP_IMAGE_NEEDS=nixos/sp-tailscale.nix,nixos/sp-tailscale-join.sh" in (i_k.get("extra_env") or []) and "SP_IMAGE_NEEDS_FOR=reach.tailscale" in (i_k.get("extra_env") or []),
          str([kv for kv in i_k.get("extra_env") or [] if kv.startswith("SP_IMAGE")]))
    _logs = sorted(glob.glob(os.path.join(d.RUN_LOGS, "*.log")), key=os.path.getmtime)
    _log = open(_logs[-1]).read() if _logs else ""
    check("…and dash says so in the run's log (the stick carries the key), and no longer that a key waits in this run's memory",
          "the stick carries TAILSCALE_AUTHKEY to the server" in _log + o and "is not put on the stick" not in _log + o and TSK not in _log, (_log + o)[:900])
    check("…the install without --reach (it is the next run's) and without the guided finish", i_k.get("reach") is None and i_k.get("finish") is False, str(i_k.get("reach")))
    check("…the route runs on the server the chain found, with the install's key — only to look (SP_TS_ON_STICK): neither the key nor the token goes over SSH",
          r_k.get("ip") == "198.51.100.7" and r_k.get("method") == "usb-0a" and f"KEY={kp}" in r_k.get("extra_env", []) and "SP_TS_ON_STICK=1" in r_k.get("extra_env", [])
          and not any(kv.startswith(("TAILSCALE_API_TOKEN=", "TAILSCALE_AUTHKEY=")) for kv in r_k.get("extra_env", [])), str([kv.split("=")[0] for kv in r_k.get("extra_env") or []]))
    check("…recorded with its written-out command, without the key or the token", r_k.get("cmd_full", "").startswith("./dash run reach.tailscale --on usb-0a --ip 198.51.100.7")
          and "tskey" not in r_k.get("cmd_full", "") and "TAILSCALE" not in r_k.get("cmd_full", ""), r_k.get("cmd_full"))
    check("…and neither the key nor the token is in what dash printed", TSK not in o and TOK not in o and "a1B2c3D4" not in o)
    TS_READY = False
    n = getpass_calls[0]; TS_SETUPS.clear()
    o = run_ts()
    check("a look that finds something to put right stops the run: nothing asked, nothing set up, nothing run", calls_run == [] and getpass_calls[0] == n
          and TS_LOOKS[-1] == ("tailscale", [], n) and TS_SETUPS == [], str((calls_run, TS_LOOKS)))
    TS_READY, TS_SET_OK = True, False
    o = run_ts()
    check("a set-up that finds something only you can put right stops the run: the token was asked, nothing run (the stick not written)",
          calls_run == [] and len(TS_SETUPS) == 1, str((calls_run, TS_SETUPS)))
    TS_SET_OK = True
    o = run_ts(status="fail")
    check("a failed install runs no route, and says the command to run once it is installed (the token is asked again there)",
          [c[0] for c in calls_run] == ["install.usb-0a"] and "./dash run reach.tailscale --on usb-0a --ip <BOX_LAN_IP>" in o and "asked again" in o and TSK not in o, o[-300:])
    o = run_ts(found=False)
    check("no address reported → no route, the command to run instead", [c[0] for c in calls_run] == ["install.usb-0a"] and "<BOX_LAN_IP>" in o and TSK not in o, o[-300:])
    prep_ts_plain = prep_ts
    prep_ts = dict(prep_ts_plain, ids=["install.usb-0d"], on="usb-0d", env=prep_ts_plain["env"] + ["WIFI_SSID=HomeWifi", "TARGET_DISK=only"])
    o = run_ts()
    (i_id, i_k), (r_id, r_k) = calls_run if len(calls_run) == 2 else ((None, {}), (None, {}))
    ie = i_k.get("extra_env") or []
    check("a wifi install: the wifi's password is asked too and rides on the stick with the server's key — the token still does not",
          i_id == "install.usb-0d" and "WIFI_PSK=wifi-pass-123" in ie and f"TAILSCALE_AUTHKEY={TSK}" in ie and not any("TAILSCALE_API_TOKEN" in kv for kv in ie)
          and not any(kv.startswith(("WIFI_PSK=", "TAILSCALE_AUTHKEY=")) for kv in r_k.get("extra_env", [])), str(([kv.split("=")[0] for kv in ie], [kv.split("=")[0] for kv in r_k.get("extra_env") or []])))
    check("…and no secret is in what dash printed", "wifi-pass-123" not in o and TSK not in o and TOK not in o, o[-300:])
    # req 193 + verify item 60: Direct IPv6 + DuckDNS — the DuckDNS token rides on the stick too; the server's own updater
    # (backend sp-duckdns.nix) uses it from its first start, and the route's step only looks (SP_DUCKDNS_ON_STICK)
    prep_ts = dict(prep_ts_plain, env=[kv if not kv.startswith("DOMAIN=") else "DOMAIN=yourname.duckdns.org" for kv in prep_ts_plain["env"]])
    n = getpass_calls[0]; TS_LOOKS.clear(); TS_SETUPS.clear()
    o = run_ts(args=dict(reach="ipv6", name="duckdns", domain="yourname.duckdns.org"))
    (i_id, i_k), (r_id, r_k) = calls_run if len(calls_run) == 2 else ((None, {}), (None, {}))
    ie, re_ = i_k.get("extra_env") or [], r_k.get("extra_env") or []
    check("an install line with --reach ipv6 --name duckdns: the install, then reach.ipv6-duckdns; the DuckDNS token asked once (hidden), before the install",
          (i_id, r_id) == ("install.usb-0a", "reach.ipv6-duckdns") and getpass_calls[0] == n + 1 and TS_SETUPS == [], str(([c[0] for c in calls_run], getpass_calls[0] - n)))
    check("…req 193: the install's chain gets the DuckDNS token (the stick carries it) and is told the image must have the server's updater",
          f"DUCKDNS_TOKEN={DDT}" in ie and "SP_IMAGE_NEEDS=nixos/sp-duckdns.nix,nixos/sp-duckdns.sh" in ie and "SP_IMAGE_NEEDS_FOR=reach.ipv6-duckdns" in ie,
          str([kv.split("=")[0] for kv in ie]))
    check("…the route's step only looks (SP_DUCKDNS_ON_STICK=1): the token does not go over SSH, and is not in its written-out command",
          "SP_DUCKDNS_ON_STICK=1" in re_ and not any(kv.startswith("DUCKDNS_TOKEN=") for kv in re_) and DDT not in r_k.get("cmd_full", "x" + DDT),
          str(([kv.split("=")[0] for kv in re_], r_k.get("cmd_full"))))
    _logs = sorted(glob.glob(os.path.join(d.RUN_LOGS, "*.log")), key=os.path.getmtime)
    _log = open(_logs[-1]).read() if _logs else ""
    check("…dash says the stick carries it; the token is in neither what dash printed nor the run's log",
          "DUCKDNS_TOKEN" in (_log + o) and "the stick carries" in (_log + o) and DDT not in o and DDT not in _log, (_log + o)[-600:])
    prep_ts = prep_ts_plain
finally:
    d.run_entry, d.install_run_prep, d.alignment_gate, getpass.getpass, sys.stdin, d.cloudflare_first, d.tailscale_first, d.tailscale_setup = saved
    d._TS_MINTED.clear()   # (nothing this test made may be "withdrawn" at Tailscale when it ends)
# ==== req 193 (verify item 2, 2026-12-16): --backup on a stick install — the stick carries the backups' keys and the encryption key; the
#      step at the end only looks (tools/check_backup.py), with the bucket and the server's key — never the encryption key ====
saved2 = (d.run_entry, d.install_run_prep, d.alignment_gate, d.tailscale_first, d.tailscale_setup, d.install_backup_prep, d.backblaze_setup,
          d.backblaze_first, d.backblaze_after, d.KeePass, d.app_end, getpass.getpass, sys.stdin)
ENC = "enc" + "-made-up-backups-key-" * 4
BK_CALLS = []
class _FKP:
    def __init__(self, path, server=None, **k):
        self.path, self.server, self.stamp = path, server, "2026-12-16_10-00-00"
    def create(self): return True
    def problem(self): return None
    def open(self): return True
    def get(self, title): return None, f'no entry titled "{title}"'
    def add(self, title, v, **k): return True, None
INSTALL_R = {"status": "pass", "found": {"IP": "198.51.100.7"}}   # what the install's chain gave (changed below)
def fake_run_entry2(e, *a, **k):
    calls_run.append((e["id"], dict(k, cmd=e.get("cmd"))))
    return dict(INSTALL_R) if e["id"].startswith("install.") else {"status": "fail" if e["id"].startswith("backup.") and LOOK_FAILS else "pass"}
LOOK_FAILS = False
def fake_bprep(args, prep, cat, **k):
    return {"entry": d.entry_by_id(cat, "backup.backblaze"), "env": [f"KEY={kp}", "DOMAIN=selfprivacy.box", "B2_KEY_ID=K12", "B2_APP_KEY=APPKEY"]}
def fake_bsetup(args, entry, env, kp=None, on_stick=False, **k):
    BK_CALLS.append(on_stick)
    d._B2_RUNS[entry["id"]] = {"sid": "k1"}          # (as backblaze_setup keeps it: the server key this run made…)
    d._B2_MINTED.append(("K12", "APPKEY", "k1"))      # (…deleted when the run ends, unless a server took it)
    return [kv for kv in env if not kv.startswith(("B2_KEY_ID=", "B2_APP_KEY="))] + [
        "B2_BUCKET_ID=b1", "B2_BUCKET_NAME=sp-selfprivacy-box-1", "B2_SERVER_KEY_ID=k1", "B2_SERVER_KEY=SERVERKEYmadeup", "SP_BACKUP_MODE=new", f"SP_BACKUP_SECRET={ENC}"]
try:
    d.run_entry, d.install_run_prep, d.alignment_gate = fake_run_entry2, lambda args, cat: dict(prep_ts, env=list(prep_ts["env"])), lambda: None
    d.tailscale_first, d.tailscale_setup = (lambda args, cat: True), fake_tailscale_setup
    d.install_backup_prep, d.backblaze_setup, d.backblaze_first, d.backblaze_after = fake_bprep, fake_bsetup, (lambda args, cat: True), (lambda *a, **k: None)
    d.KeePass, d.app_end = _FKP, (lambda *a, **k: None)
    getpass.getpass, sys.stdin = counted_ts_getpass, TTY()
    calls_run.clear()
    a = R(); a.__dict__.update(dict(ids=["install"], on=None, env=[], key=None, token=None, to_usb="/dev/sdb", domain="selfprivacy.box", wifi=None,
                                    reach="tailscale", name=None, backup="backblaze", keepass=os.path.join(tempfile.gettempdir(), "never-made.kdbx"),
                                    config=None, net=None, record=False, server_log=None, ip=None, allow_dirty=False, vpn=None, all=False, level=None,
                                    category=None, tag=None))
    o = io.StringIO()
    with contextlib.redirect_stdout(o):
        try:
            d.cmd_run(a)
        except SystemExit:
            pass
    o = o.getvalue()
    ids = [c[0] for c in calls_run]
    ie = (calls_run[0][1].get("extra_env") or []) if calls_run else []
    be = (calls_run[-1][1].get("extra_env") or []) if calls_run else []
    check("--backup on a stick install: the install, the route, then the backups' step", ids == ["install.usb-0a", "reach.tailscale", "backup.backblaze"], str(ids))
    check("…the backups set up as for a stick (on_stick: the encryption key made and kept before the stick is written)", BK_CALLS == [True], str(BK_CALLS))
    check("…the install's chain gets the bucket, the server's key, the mode and the encryption key — for the stick — but never your master key",
          all(any(kv.startswith(k + "=") for kv in ie) for k in d.BACKUP_STICK) and f"SP_BACKUP_SECRET={ENC}" in ie
          and not any(kv.startswith(("B2_KEY_ID=", "B2_APP_KEY=")) for kv in ie), str([kv.split("=")[0] for kv in ie]))
    check("…the chain looks for the server's first-start switch-on in the image too",
          any(kv.startswith("SP_IMAGE_NEEDS=") and "nixos/sp-backup-setup.py" in kv and "nixos/sp-tailscale-join.sh" in kv for kv in ie), str([kv for kv in ie if kv.startswith("SP_IMAGE")]))
    check("…the last step only looks (tools/check_backup.py) with the bucket and the server's key — the encryption key does not go along",
          (calls_run[-1][1].get("cmd") or "").startswith("python3 tools/check_backup.py") and "B2_SERVER_KEY=SERVERKEYmadeup" in be
          and not any(kv.startswith("SP_BACKUP_SECRET=") for kv in be), str((calls_run[-1][1].get("cmd"), [kv.split("=")[0] for kv in be])))
    check("…and no secret in what dash printed", ENC not in o and "SERVERKEYmadeup" not in o and "APPKEY" not in o and TSK not in o, o[-400:])
    check("…the server key is the server's once the chain found the installed server: not deleted when the run ends",
          not any(x[2] == "k1" for x in d._B2_MINTED), str(d._B2_MINTED))

    def line_again(install_r, look_fails=False):
        global INSTALL_R, LOOK_FAILS
        INSTALL_R, LOOK_FAILS = install_r, look_fails
        d._B2_MINTED.clear(); d._B2_RUNS.clear(); calls_run.clear()
        a.env = []
        o = io.StringIO()
        with contextlib.redirect_stdout(o):
            try:
                d.cmd_run(a)
            except SystemExit:
                pass
        return o.getvalue()
    o = line_again({"status": "pass", "found": {"IP": "198.51.100.7"}}, look_fails=True)
    check("…the look at the end fails (the server could not switch them on): the server's key stays all the same — the server has it",
          [c[0] for c in calls_run][-1] == "backup.backblaze" and not any(x[2] == "k1" for x in d._B2_MINTED), str(d._B2_MINTED))
    o = line_again({"status": "fail", "exit_code": 1, "found": {"IP": "198.51.100.7"}})
    check("…an install that found its server but failed later (e.g. the tunnel): the look is not run, the key stays (the server has it), "
          "and dash says the server switches its backups on by itself",
          [c[0] for c in calls_run] == ["install.usb-0a"] and not any(x[2] == "k1" for x in d._B2_MINTED)
          and "has the stick's Backblaze keys on its disk" in o and "--ip 198.51.100.7" in o, d.strip_ansi(o)[-500:])
    o = line_again({"status": "fail", "exit_code": 1})
    check("…an install that never reached its server: the server key is deleted when the run ends (no server took it)",
          [c[0] for c in calls_run] == ["install.usb-0a"] and any(x[2] == "k1" for x in d._B2_MINTED)
          and "Once the server is installed, switch its backups on" in o, str(d._B2_MINTED))
finally:
    d._B2_MINTED.clear(); d._B2_RUNS.clear()
    (d.run_entry, d.install_run_prep, d.alignment_gate, d.tailscale_first, d.tailscale_setup, d.install_backup_prep, d.backblaze_setup,
     d.backblaze_first, d.backblaze_after, d.KeePass, d.app_end, getpass.getpass, sys.stdin) = saved2
    d._TS_MINTED.clear()
# ==== req 216: a USB install line numbers its blue headings "n/N"; the waits after "Restarting now" and in step 10 are counted down
print("\n== req 216: the headings numbered n/N, the waits counted down")
import re as _re, subprocess as _sp, types as _ty
_cat = d.load_catalog()
_line = lambda **k: _ty.SimpleNamespace(**{**dict(to_usb="/x", wifi=None, on=None, env=None, reach=None, name=None, backup=None,
                                                  no_tor=False, ids=None, domain="example.org"), **k})
check("N of a line over Cloudflare with a wifi and Tor: 22 (the run log, the checkouts, the registrar, the drive, Cloudflare's and "
      "the wifi's questions, the chain's 12, the route's 2, the commands and Tor at the end)",
      d.heading_plan(_line(wifi="W", reach="cloudflare", name="buy"), _cat) == 22)
check("…without the wifi 21; Tailscale 19; the install alone 16, with --no-tor 14; --allow-dirty (no checkouts' check) 21",
      [d.heading_plan(_line(reach="cloudflare", name="buy"), _cat), d.heading_plan(_line(reach="tailscale"), _cat),
       d.heading_plan(_line(), _cat), d.heading_plan(_line(no_tor=True), _cat),
       d.heading_plan(_line(wifi="W", reach="cloudflare", name="buy", allow_dirty=True), _cat)] == [21, 19, 16, 14, 21])
check("…with --keepass two more: the database opened before the stick, and where it is at the end (24); --no-tor and no route: 15",
      d.heading_plan(_line(wifi="W", reach="cloudflare", name="buy", keepass="k.kdbx"), _cat) == 24
      and d.heading_plan(_line(no_tor=True, keepass="k.kdbx"), _cat) == 15)
_rows = {"manager": {"name": "manager", "changed": 0, "head": "4d5d51e", "up": "4d5d51e", "ahead": 0, "behind": 0},
         "api": {"name": "api", "changed": 2, "head": "0930f0d", "up": "1a2b3c4", "ahead": 0, "behind": 3}}
_out = []
_ok = d.checks_first(plan_args, cat, state=lambda e, env: ({}, [], [], []), out=_out.append, table=True, row=lambda n: _rows[n])
_t = d.strip_ansi("\n".join(_out))
check("the checkouts' check (asked: \"a proper check … its 3 outputs (local, committed and github)\"): a row per checkout the line is "
      "checked on — Manager, the API", _ok and [l.split()[0] for l in _t.splitlines()[1:]] == ["Manager", "API"]
      and _t.splitlines()[0].split() == ["local", "committed", "GitHub"], _t)
check("…local ✓ no changes / ✗ 2 files changed · committed: its commit · GitHub: ✓ the same / ✗ newer (git pull)",
      "Manager   ✓ no changes        4d5d51e     ✓ 4d5d51e" in _t and "API       ✗ 2 files changed   0930f0d     ✗ 1a2b3c4 (3 newer — git pull)" in _t, _t)
_out = []
d.checks_first(plan_args, cat, state=lambda e, env: ({}, [], [], []), out=_out.append, row=lambda n: _rows[n])
check("…shown only where asked (an install line's run log): elsewhere a clean state is still silent", _out == [], _out)
_e2e = open(os.path.join(d.ROOT, "tools/e2e_install_usb.sh")).read()
_said = [m.group(1) for m in _re.finditer(r'(?:^\s*|[;{|]\s*|then |else (?:echo; )?)say "([^"]*)"', _e2e, _re.M)]
_said = [x.replace("${C_OK}✓${C_STEP}", "✓") for x in _said]
_heads = [h for h in dict.fromkeys(d.CHAIN_HEADS + d.CHAIN_HEADS_NET + d.CHAIN_HEADS_TUNNEL) if not h.startswith("## ")]
check("every heading the chain shows (its `say` lines) is one of dash's CHAIN_HEADS (a stick's, CHAIN_HEADS_NET over the network), and each of those is said",
      all(any(x.startswith(h) for h in _heads) for x in _said) and all(any(x.startswith(h) for x in _said) for h in _heads),
      [x for x in _said if not any(x.startswith(h) for h in _heads)] or [h for h in _heads if not any(x.startswith(h) for x in _said)])
_inst = os.environ.get("SP_INSTALL_SH") or os.path.join(d.ROOT, "..", "Manager-Ubuntu-SelfPrivacy-Over-Tor", "backend", "installer", "sp-install.sh")
if os.path.isfile(_inst):
    _logged = _re.findall(r'log "## ([^"]*)"', open(_inst).read())
    _want = [h[3:] for h in d.CHAIN_HEADS if h.startswith("## ")]
    check("…and the stick's (`log \"## …\"` in the installer) are CHAIN_HEADS' '## ' ones",
          len(_logged) == len(_want) and all(x.startswith(w) for x, w in zip(_logged, _want)), _logged)
else:
    print(f"   (the installer is not next to this checkout — SP_INSTALL_SH=<its sp-install.sh> checks the stick's headings too)")
d.HEADS = {"n": 0, "N": 3}
_h = [d.head_text("Log output at:"), d.number_heading("\x1b[1;36m== 2. write the stick (ERASED): /dev/sdz ==\x1b[0m\n"),
      d.number_heading("== 6/6  restarting ==\n"), d.number_heading("   == countdown: 9 s\n"),
      d.number_heading("\x1b[1;36m== \x1b[1;32m✓\x1b[1;36m done — you may REMOVE the USB from this device. ==\x1b[0m\n")]
d.HEADS = None
check("a heading numbered n/N, its colours kept; the step's own number ('2.', '6/6') gives way, the word after it capitalised",
      _h[:3] == ["1/3 Log output at:", "\x1b[1;36m== 2/3 Write the stick (ERASED): /dev/sdz ==\x1b[0m\n", "== 3/3 Restarting ==\n"], _h)
check("…a line that is no heading (an installer state) as it is; one more heading than counted: N grows with it (4/4)",
      _h[3] == "   == countdown: 9 s\n" and "== 4/4 \x1b[1;32m✓" in _h[4], _h[3:])
check("…outside an install line nothing is numbered", d.head_text("Wifi") == "Wifi" and d.number_heading("== 2. x ==\n") == "== 2. x ==\n")
_p = d.progress_mark("[sp-wait] 252 300 Waiting for the system to come online (5 min max). {t}\n")
_b = d.ProgressBar(tty=True, colour=False, cols=200)
check("a countdown ('[sp-wait] <left> <most> <text>') is drawn in place: the text with the time left where {t} is",
      _b.text(_p) == "   Waiting for the system to come online (5 min max). 4:12"
      and _b.text(d.progress_mark("[sp-wait] 61 180 10.a Verify this device runs Tor {t}:")) == "   10.a Verify this device runs Tor 1:01:",
      _b.text(_p))
_lib = os.path.join(d.ROOT, "tools/install_lib.sh")
_r = _sp.run(["timeout", "20", "bash", "-c", f'. "{_lib}"; SP_PROGRESS_ALL=1; sp_countdown 2 "Waiting {{t}}"; '
              'x=$(f(){ sleep 0.1 & pids=($!); wait "${pids[@]}"; echo swept; }; f); sleep 2.5; sp_countdown_end; echo "$x"; '
              'SP_PROGRESS_ALL=; sp_countdown 2 quiet; echo "tick=${SP_TICK:-none}"'], capture_output=True, text=True)
check("the chain's countdown: a '[sp-wait]' line a second under dash, down to 0; none without dash or a terminal",
      _r.stdout.splitlines() == ["[sp-wait] 2 2 Waiting {t}", "[sp-wait] 1 2 Waiting {t}", "[sp-wait] 0 2 Waiting {t}", "swept", "tick=none"],
      _r.stdout + _r.stderr)
check("…the stick says it restarts: the chain stops following it and counts down 5 minutes to the installed server",
      '[ -z "$greeted" ] || break ;;' in _e2e and 'sp_countdown 300 "Waiting for the system to come online (5 min max). {t}"' in _e2e
      and "sp_countdown_end\nsp_good \"online after" in _e2e)
_onion = open(os.path.join(d.ROOT, "tools/onion_lib.sh")).read()
check("…step 10's two waits counted down on their own lines (10.a, 10.b)",
      'sp_countdown $(( 30 + ${SP_TOR_BOOT:-150} )) "${sa}Verify this device runs Tor {t}:"' in _onion
      and 'sp_countdown "${SP_ONION_WAIT:-600}" "${sb}Verify the server runs Tor {t}:"' in _onion)
check("…a plain `wait` inside $(…) would spin while the countdown runs (bash 5.3): the sweep waits for its own pings by number",
      "wait 2>/dev/null" not in open(_lib).read())

print("\n== req 216: the KeePass database — the folder you paste, named with your tag (selfprivacy_<domain>_<date>_<yourname>.kdbx), never in a push")
_kt = _tf.mkdtemp(prefix="dash-kpchoose-")
_ax.register(_sh.rmtree, _kt, True)
_DAY = "2026-12-12"


_ASKED = []


def _choose(answers):
    a, said = list(answers), []
    _ASKED.clear()
    def ask(q):
        _ASKED.append(q)
        return a.pop(0) if a else ""
    got = d.choose_keepass("example.org", ask=ask, out=said.append, day=_DAY)
    return got, d.strip_ansi("\n".join(said))


_want = os.path.join(_kt, "selfprivacy_example_org_2026-12-12_home.kdbx")
got, said = _choose([_kt, "home"])
check("the folder first (its path pasted), then only the tag, typed after the name's start: the database's path",
      got == _want and _ASKED == ["   Folder for it (paste its path): ", "   selfprivacy_example_org_2026-12-12_"], (got, _ASKED))
check("…short (the user, 2026-12-12: 'Way to verbose'): one line before the questions, the name not written out twice",
      said == "   All the server's passwords (its API token, its onion address, the keys this line asks) go into a KeePass database.", said)
check("…no save window any more ('The gui annoyed me'): dash opens none", "save_dialog" not in open(path).read()
      and "zenity" not in open(path).read() and "kdialog" not in open(path).read())
got, said = _choose([_kt, "home.kdbx"])
check("…the tag typed with .kdbx after it: the same name", got == _want, (got, said))
_home = os.environ.get("HOME")
os.environ["HOME"] = os.path.dirname(_kt)
got, said = _choose(["~/" + os.path.basename(_kt), "home"])
os.environ["HOME"] = _home
check("…a folder given as ~/…: understood", got == _want, (got, said))
got, said = _choose(["", os.path.join(_kt, "nope"), _kt, "my server!", "home"])
check("…no folder (blank), one that is not there, a tag with other characters: each said, asked again — not stopped",
      got == _want and "please paste the path of a folder" in said and "there is no folder" in said
      and "a tag of letters, digits, - and _" in said and "aborted" not in said, said)
got, said = _choose(["", "", ""])
check("…no folder in three tries: nothing written", got is None and "no folder given — nothing written" in said, said)
got, said = _choose([_kt, "", "", ""])
check("…no tag in three tries: nothing written", got is None and "no tag given — nothing written" in said, said)
os.makedirs(os.path.join(_kt, "repo", ".git")); os.makedirs(os.path.join(_kt, "repo", "keys"))
got, said = _choose([os.path.join(_kt, "repo", "keys"), _kt, "home"])
check("…a folder inside a git checkout: refused (it could be pushed), asked again", got == _want and "inside the git checkout" in said, said)
_old = os.path.join(_kt, "selfprivacy-example.org.kdbx")
open(_old, "w").close()
got, said = _choose([_old, _kt, "home"])
check("…the path of a database that is there (any name), pasted as the folder: never opened by an install (req 228) — said, asked again",
      got == _want and "is a database that is there already" in said and "--reinstall --keepass" in said, (got, said))
_o = io.StringIO()
import contextlib as _cl, io as _io
with _cl.redirect_stdout(_o):
    _made = d.KeePass(os.path.join(_kt, "secrets.kdbx"), ask_secret=lambda q: "x" * 20, cli=lambda *a: (0, "")).create()
check("a new database by --keepass under another name: not made — the format said", _made is False and "selfprivacy_" in _o.getvalue()
      and "_<yourname>.kdbx" in _o.getvalue(), _o.getvalue())
check("an install line without --keepass asks for it (choose_keepass) before the KeePass database is opened; the plan counts its two headings",
      "_ask_kp = _usb and not getattr(args, \"keepass\", None)" in open(path).read()
      and d.heading_plan(_line(wifi="W", reach="cloudflare", name="buy"), _cat) == 22)
_hook = os.path.join(d.ROOT, ".githooks", "pre-push")
_g = os.path.join(_kt, "g")
_git = lambda *a, **k: _sp.run(["git", "-C", _g, "-c", "user.email=t@t.invalid", "-c", "user.name=t"] + list(a), capture_output=True, text=True, **k)
_sp.run(["git", "init", "-q", "-b", "main", _g], check=True)
_git("commit", "-q", "--allow-empty", "-m", "base")
_base = _git("rev-parse", "HEAD").stdout.strip()
open(os.path.join(_g, "notes.bin"), "wb").write(bytes.fromhex("03d9a29a67fb4bb5") + b"made up")
_git("add", "-f", "notes.bin"); _git("commit", "-q", "-m", "x")
_head = _git("rev-parse", "HEAD").stdout.strip()
_r = _sp.run(["bash", _hook, "origin"], input=f"refs/heads/main {_head} refs/heads/main {_base}\n", capture_output=True, text=True, cwd=_g,
             env=dict(os.environ, SP_PUSH_SCAN="0"))
check("the pre-push hook refuses a KeePass database in a commit — by its first bytes, whatever its name, even with SP_PUSH_SCAN=0",
      _r.returncode == 1 and "notes.bin (a KeePass database by its first bytes)" in _r.stderr, _r.stderr)
check("…and .gitignore keeps *.kdbx out of `git add`", "*.kdbx" in open(os.path.join(d.ROOT, ".gitignore")).read().split())

# ---- verify item 58: the LAN-cable and wifi lines — the stick's installer, started over the network (no stick, no key, no MAC) ----
print("\n== verify item 58: --over-cable <port> / --over-wifi <port>")
PORTS = [{"name": "enp0s31f6", "kind": "cable", "link": False, "addrs": [], "internet": False},
         {"name": "wlp0s20f3", "kind": "wifi", "link": True, "addrs": ["192.168.1.23/24"], "internet": True}]
check("the setup: --over-cable → cable-0a, with --wifi cable-0d; --on cable-0b / cable-0c with --wifi agree; --over-wifi → wifi-0a, wifi-0d",
      [d.derive_install_setup(None, w, on, cat, via=v) for v, w, on in (("cable", None, None), ("cable", "W", None), ("cable", "W", "cable-0b"),
                                                                        ("cable", "W", "cable-0c"), ("wifi", None, None), ("wifi", "W", None))]
      == [("cable-0a", None), ("cable-0d", None), ("cable-0b", None), ("cable-0c", None), ("wifi-0a", None), ("wifi-0d", None)])
_bad = [d.derive_install_setup(None, None, "usb-0a", cat, via="cable"), d.derive_install_setup(None, None, "cable-0b", cat, via="cable"),
        d.derive_install_setup(None, "W", "wifi-0a", cat, via="wifi")]
check("…never contradicted: --on usb-0a on a cable line, cable-0b without its wifi, wifi-0a with one — each refused, saying why",
      all(sid is None and why for sid, why in _bad) and "--over-cable" in _bad[0][1], _bad)
check("a port check: the cable line takes a cable port that is not this computer's way to the internet", d.port_check("cable", "enp0s31f6", PORTS) == (True, ""))
_ok, _why = d.port_check("cable", "wlp0s20f3", PORTS)
check("…its wifi: refused, naming --over-wifi (the server through your router)", not _ok and "--over-wifi wlp0s20f3" in _why, _why)
_ok, _why = d.port_check("cable", "enp0s31f6", [dict(PORTS[0], internet=True, addrs=["192.168.1.5/24"]), dict(PORTS[1], internet=False)])
check("…the cable port that IS the way to the internet: refused (this computer would be the server's DHCP server on its router's network)",
      not _ok and "way to the internet" in _why and "--over-wifi enp0s31f6" in _why, _why)
_ok, _why = d.port_check("cable", "enp0s31f6", [PORTS[0], dict(PORTS[1], internet=False)])
check("…no way to the internet at all: refused (the server downloads its system through this computer)", not _ok and "no way to the internet" in _why, _why)
_ok, _why = d.port_check("cable", "eth9", PORTS)
check("…a port this computer does not have: refused, naming its ports", not _ok and "enp0s31f6 (cable)" in _why and "wlp0s20f3 (wifi)" in _why, _why)
check("the wifi line takes the port on your router's network (an address); one without an address is refused",
      d.port_check("wifi", "wlp0s20f3", PORTS)[0] and not d.port_check("wifi", "enp0s31f6", PORTS)[0])
_ov = d.strip_ansi(d.port_overview("cable", "enp0s31f6", PORTS))
check("the overview names the chosen port ▶ and the others, not chosen (as the USB drive's)",
      "▶ enp0s31f6" in _ov and "- wlp0s20f3" in _ov and "NOT chosen" in _ov and "your way to the internet" in _ov, _ov)
c1 = A(); c1.__dict__.update(dict(ids=["install"], to_usb=None, over_cable="enp0s31f6", wifi=None, on=None, domain="yourname.duckdns.org",
                                  key=None, ip=None, token=None, env=[]))
calls.clear()
r = d.install_run_prep(c1, cat, tree=TREE, ask=None, keygen=keygen, resolve=gai_ok, when=when, isatty=False, ports=PORTS)
e1 = dict(kv.split("=", 1) for kv in (r or {}).get("env", []))
check("--over-cable enp0s31f6 --domain …: install.cable-0a, nothing asked (no drive), a FRESH key, the chain told INSTALL_VIA=cable and "
      "NETBOOT_PORT, the network installer from the public repo — no stick, no ISO, no MAC, no address",
      r is not None and r["on"] == "cable-0a" and r["ids"] == ["install.cable-0a"] and e1.get("INSTALL_VIA") == "cable"
      and e1.get("NETBOOT_PORT") == "enp0s31f6" and e1.get("NETBOOT_FLAKE", "").startswith("github:selfprivacy-over-alternative-nets/")
      and e1.get("NETBOOT_FLAKE", "").endswith("#packages.x86_64-linux.netboot") and "ISO_FLAKE" not in e1 and "USB_DEV" not in e1
      and "MAC" not in e1 and "IP" not in e1 and calls == [kp] and e1.get("TARGET_DISK") == "only" and e1.get("FLAKE", "").startswith("github:"), str(e1))
check("…every value written out: --over-cable enp0s31f6, the setup, --disk only, the key, the flakes",
      r is not None and all(x in r["cmd_full"] for x in ("./dash run install.cable-0a --on cable-0a", "--over-cable enp0s31f6", "--domain yourname.duckdns.org",
                                                         "--disk only", f"--key {kp}", "--env INSTALL_VIA=cable", "--env NETBOOT_PORT=enp0s31f6",
                                                         "--env NETBOOT_FLAKE=github:")) and "--to-usb" not in r["cmd_full"], r and r["cmd_full"])
c2 = A(); c2.__dict__.update(dict(c1.__dict__, over_cable=None, over_wifi="wlp0s20f3", wifi="HomeWifi", env=[]))
r = d.install_run_prep(c2, cat, tree=TREE, ask=None, keygen=keygen, resolve=gai_ok, when=when, isatty=False, ports=PORTS)
e2 = dict(kv.split("=", 1) for kv in (r or {}).get("env", []))
check("--over-wifi wlp0s20f3 --wifi HomeWifi: wifi-0d, the chain told INSTALL_VIA=router (your router gives the addresses) and the wifi",
      r is not None and r["on"] == "wifi-0d" and e2.get("INSTALL_VIA") == "router" and e2.get("NETBOOT_PORT") == "wlp0s20f3"
      and e2.get("WIFI_SSID") == "HomeWifi" and "--over-wifi wlp0s20f3" in r["cmd_full"] and "--wifi HomeWifi" in r["cmd_full"], str(r and r["cmd_full"]))
c3 = A(); c3.__dict__.update(dict(c1.__dict__, to_usb=MNT, env=[]))
check("--to-usb and --over-cable on one line: refused (one way to start the installer)",
      d.install_run_prep(c3, cat, tree=TREE, ask=None, keygen=keygen, resolve=gai_ok, when=when, isatty=False, ports=PORTS) is None)
c4 = A(); c4.__dict__.update(dict(c1.__dict__, over_cable="wlp0s20f3", env=[]))
check("--over-cable <the wifi port>: refused before anything is asked or made", d.install_run_prep(c4, cat, tree=TREE, ask=None, keygen=keygen,
      resolve=gai_ok, when=when, isatty=False, ports=PORTS) is None)
c5 = A(); c5.__dict__.update(dict(c1.__dict__, reach="cloudflare", name="buy", disk="ask", no_tor=True, env=[]))
r = d.install_run_prep(c5, cat, tree=TREE, ask=None, keygen=keygen, resolve=gai_ok, when=when, isatty=False, ports=PORTS)
check("…--reach, --name, --disk and --no-tor go on the cable line as on the stick's", r is not None and all(x in r["cmd_full"] for x in
      ("--reach cloudflare", "--name buy", "--disk ask", "--no-tor")), r and r["cmd_full"])
check("the run plan of a cable line: install.cable-0a, then the route — as a stick's", [e["id"] for e, _env in d.run_plan(
      _line(to_usb=None, over_cable="p", reach="cloudflare", name="buy"), _cat)] == ["install.cable", "reach.cloudflare-buy"]
      if d.entry_by_id(_cat, "install.cable-0a") is d.entry_by_id(_cat, "install.cable") else
      [e["id"] for e, _env in d.run_plan(_line(to_usb=None, over_cable="p", reach="cloudflare", name="buy"), _cat)][1:] == ["reach.cloudflare-buy"])
check("…its headings: one fewer than the stick's (no \"you may REMOVE the USB\"); the network port's in the drive's place",
      d.heading_plan(_line(to_usb=None, over_cable="p", reach="cloudflare", name="buy"), _cat) == d.heading_plan(_line(reach="cloudflare", name="buy"), _cat) - 1)
check("nothing done yet, in the line's words: a stick 'not written', the network 'the server not started'",
      d.nothing_done(_line()) == "/x not written, no disk erased" and d.nothing_done(_line(to_usb=None, over_wifi="w")) == "the server not started, no disk erased"
      and d.nothing_done(_line(to_usb=None)) == "nothing sent to the server")
for _eid, _flag in (("install.cable", "--over-cable <NETWORK_PORT>"), ("install.wifi", "--over-wifi <WIFI_PORT>")):
    _e = next(x for x in cat["installs"] if x["id"] == _eid)
    check(f"the catalog's {_eid}: the stick's chain, its line `./dash run install {_flag} --domain <YOUR_DOMAIN>` — no key, MAC, address or local flake",
          _e["cmd"] == "tools/e2e_install_usb.sh" and _e["cmd_template"] == f"./dash run install {_flag} --domain <YOUR_DOMAIN>{{wifi}}"
          and _e.get("wifi_args") == " --wifi <SSID>" and "--key" not in _e["cmd_template"]
          and not any(x in _e["cmd_template"] + _e["run"] for x in ("MAC", "--ip <", "PATH_TO_DEPLOY_FLAKE"))
          and [a["env"] for a in _e.get("asks") or []] == ["WIFI_PSK"], _e["cmd_template"])

_old = lambda ids, **kw: d.old_install_form(_line(**dict(dict(to_usb=None, ids=ids), **kw)), _cat)
_o = [_old(["install.cable-0a"], env=["MAC=00:11:22:33:44:55", "DOMAIN=x.org"]), _old(["install.cable-0b"]), _old(["install.wifi-0d"]),
      _old(["install.cable"]), _old(["install.lan-setup-0d"])]
check("the old form (`run install.cable-0a --ip … --key … --env MAC=…`) is refused before anything runs, with the line that does it now "
      "(the wifi a setup needs filled in; a legacy id too)", _o[0] and "./dash run install --over-cable <NETWORK_PORT> --domain <YOUR_DOMAIN>" in _o[0]
      and "--wifi" not in _o[0].split("\n")[0] and "--on cable-0b --wifi <SSID>" in _o[1] and "--over-wifi <WIFI_PORT>" in _o[2] and "--wifi <SSID>" in _o[2]
      and "--over-cable" in _o[3] and "--over-cable" in _o[4] and "--wifi <SSID>" in _o[4], _o)
check("…but not a line, a stick's run, another run, or a test that hands the chain INSTALL_VIA itself",
      not any((_old(["install.cable-0a"], over_cable="p"), _old(["install.usb-0a"]), _old(["install.vm"]), _old(["l3.app"]),
               _old(["install.cable-0a"], env=["INSTALL_VIA=cable"]), d.old_install_form(_line(ids=["install.usb-0a"]), _cat))))

print(f"\n{'all good' if not bad else str(bad) + ' problem(s)'}")
sys.exit(1 if bad else 0)
