#!/usr/bin/env python3
"""Make the recordings again (req 219): `./dash record …` — the real install line typed into a real terminal, against a virtual
server whose screen is recorded too, with made-up values. One command makes them all for the code as it is on GitHub now.

    ./dash record list                       the recordings there are (docs/recordings/scenarios.json), and which are made
    ./dash record <id> [<id> …] | all        make them, one after the other (one virtual server at a time)
            [--keep-vm]                      leave the last recording's server running (to look at it, or to record the app on it)
            [--wait-tor <hours>]             a recording that needs Tor: wait for Tor on this computer to get into the Tor network
                                             (looked at every 10 minutes, that long at most) instead of leaving it out — for a
                                             network that keeps Tor out at times (start it before you go, as a unit). Looked at
                                             again before EACH recording that needs it (the app on a Tor-only server too): Tor can
                                             get in at nine and be kept out at eleven. The hours are for the whole command.
    ./dash record index                      write media/recordings/index.json again from what is there
    ./dash record status                     which recordings are older than the code on GitHub

What one recording is (kind `install`):
  1. a fresh workspace: dev-dashboard, Manager and the API cloned from GitHub side by side (under ~/.cache/sp-rec/ws), at GitHub's
     main — the code a new user gets, and the code the install line itself insists on;
  2. the "server": a VirtualBox VM with a blank disk (tools/rec_vm.sh), switched on by the chain's own hook once the stick's image
     is written (SP_STICK_FILE / SP_STICK_READY, as tools/test_usb_vm.sh does) — VirtualBox records its screen;
  3. the line, typed into a real bash by tools/rec_term.py, which also types the answers a person would (ERASE, the KeePass
     database's folder, tag and password) and takes the stick out when the installer asks for it;
  4. tools/rec_render.py: the terminal's recording and the screen's as videos, small previews and posters, into
     media/recordings/<id>/ — with recording.json (what was typed, when each heading came, the commits, how it ended).
Made up, and only this: the domain (example.org), the USB stick (lsblk's overview shows a "Generic Flash Disk" at /dev/sda — the
stick is a file), the home folder the line runs in (~/.cache/sp-rec/home: its KeePass database, its SSH key), and the server
(a VM on VirtualBox's host-only network). Every line on the screen is the program's own.
The recordings are never in git (media/ is ignored): they are made on the computer that shows them.

Memory: the VM has 4 GB; every other step runs in a systemd scope with a cap (an out-of-memory kill takes the desktop with it).
One VM at a time: this refuses while another VirtualBox VM runs, and waits for a KVM guest (a NixOS VM test) to end — an hour at
most (SP_REC_KVM_WAIT_MIN) — before it starts its own; it holds ~/.cache/sp-vm.lock (flock) from before the stick's image is built
until its server is removed, so a VM test that takes that lock too never starts in between.
"""
import argparse, datetime, json, os, re, secrets, shutil, socket, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
OUT = os.path.join(REPO, "media", "recordings")
SCENARIOS = os.path.join(REPO, "docs", "recordings", "scenarios.json")
WORK = os.path.expanduser(os.environ.get("SP_REC_WORK", "~/.cache/sp-rec"))
GITHUB = "https://github.com/selfprivacy-over-alternative-nets/"
REPOS = [   # folder, GitHub name, branch — side by side, as catalog.json's project_repos expects them
    ("dev-dashboard", "dev-dashboard", "main"),
    ("Manager-Ubuntu-SelfPrivacy-Over-Tor", "Manager-Ubuntu-SelfPrivacy-over-alternative-nets", "main"),
    ("selfprivacy-api", "selfprivacy-api", "main"),
]
COLS, ROWS = 110, 32
# the server's screen (FR196): as many columns as the terminal, in the console's 8 × 16 font — 110 × 35 characters, the terminal's
# own shape (its video is 1010 × 644): side by side, the letters of both are of one size. tools/rec_vm.sh sets it, the video keeps it.
SCREEN = "%dx%d" % (COLS * 8, 35 * 16)
B, G, R_, Y, D, O = "\033[1m", "\033[32m", "\033[31m", "\033[33m", "\033[2m", "\033[0m"
if not sys.stdout.isatty():
    B = G = R_ = Y = D = O = ""


def beside():
    """The folder this checkout's repos are cloned in, side by side — for a git worktree, the main checkout's."""
    p = subprocess.run(["git", "-C", REPO, "rev-parse", "--path-format=absolute", "--git-common-dir"], capture_output=True, text=True)
    common = p.stdout.strip()
    return os.path.dirname(os.path.dirname(common)) if p.returncode == 0 and common else os.path.dirname(REPO)


def say(msg):
    print(msg, flush=True)


def capped(cmd, mem="3G", **kw):
    """Run in a systemd scope with a memory cap (no swap): what grows without end is killed alone."""
    if shutil.which("systemd-run"):
        cmd = ["systemd-run", "--user", "--scope", "-q", "-p", "MemoryMax=" + mem, "-p", "MemorySwapMax=0"] + cmd
    return subprocess.run(cmd, **kw)


def git(repo, *a, check=True):
    p = subprocess.run(["git", "-C", repo] + list(a), capture_output=True, text=True)
    if check and p.returncode != 0:
        raise SystemExit("git %s in %s failed:\n%s" % (" ".join(a), repo, (p.stderr or p.stdout).strip()))
    return p.stdout.strip()


def load_scenarios():
    with open(SCENARIOS, encoding="utf-8") as f:
        return json.load(f)


def find(sc, rid):
    for r in sc["recordings"]:
        if r["id"] == rid:
            return r
    raise SystemExit("no recording '%s' in %s (./dash record list)" % (rid, os.path.relpath(SCENARIOS, REPO)))


# ── the workspace: what a new user clones ─────────────────────────────────────────────────────────────────────────────────────
def prep_workspace():
    ws = os.path.join(WORK, "ws")
    os.makedirs(ws, exist_ok=True)
    heads = {}
    for folder, name, branch in REPOS:
        d = os.path.join(ws, folder)
        if not os.path.isdir(os.path.join(d, ".git")):
            say("   cloning %s from GitHub …" % name)
            ref = os.path.join(beside(), folder)   # (objects that are on this computer already are not fetched again)
            cmd = ["git", "clone", "-q", "--branch", branch]
            if os.path.isdir(os.path.join(ref, ".git")) or os.path.isfile(os.path.join(ref, ".git")):
                cmd += ["--reference-if-able", ref, "--dissociate"]
            p = subprocess.run(cmd + [GITHUB + name + ".git", d], capture_output=True, text=True)
            if p.returncode != 0:
                raise SystemExit("could not clone %s:\n%s" % (name, p.stderr.strip()))
        git(d, "fetch", "-q", "origin")
        git(d, "checkout", "-q", "-f", "-B", branch, "origin/" + branch)
        git(d, "branch", "-q", "--set-upstream-to", "origin/" + branch, branch)
        git(d, "clean", "-q", "-fdx")
        empty_gitlinks(d)
        heads[folder] = git(d, "rev-parse", "HEAD")
    return ws, heads


def empty_gitlinks(repo):
    """A submodule's folder in a workspace clone is left as a fresh clone has it: empty. (`git clean` keeps a repository
    that sits there, and the install line's step 2 then refuses the clone as changed — the second `./dash record all`
    ended there when the app was still cloned into the backend clone's submodule folder.)"""
    for line in git(repo, "ls-files", "-s").splitlines():
        mode, _sha, rest = line.split(" ", 2)
        if mode != "160000":
            continue
        d = os.path.join(repo, rest.split("\t", 1)[1])
        if os.path.isdir(d) and os.listdir(d):
            shutil.rmtree(d)
            os.makedirs(d)


def short(folder):
    """A checkout's name as the recordings say it: dev-dashboard, backend (the Manager repo), api, app."""
    return "backend" if folder.startswith("Manager") else "api" if folder == "selfprivacy-api" else "app" if folder.endswith(".app") else folder


def lsblk_shim(rw, stick):
    """This computer as the line's drive overview sees it, with a made-up USB stick in it. Only lsblk's -J (the overview) is made
    up; every other question to lsblk (this computer's own disks' serial numbers: never erased by the stick) gets the real answer."""
    binp = os.path.join(rw, "bin")
    os.makedirs(binp, exist_ok=True)
    part = stick["dev"] + "1"
    tree = {"blockdevices": [
        {"name": "nvme0n1", "path": "/dev/nvme0n1", "type": "disk", "rm": False, "hotplug": False, "tran": "nvme", "size": 512110190592,
         "fsavail": None, "fssize": None, "fstype": None, "label": None, "vendor": None, "model": "Laptop SSD", "mountpoints": [None], "pkname": None,
         "children": [
             {"name": "nvme0n1p1", "path": "/dev/nvme0n1p1", "type": "part", "rm": False, "hotplug": False, "tran": "nvme", "size": 1127219200,
              "fsavail": 1100000000, "fssize": 1124999168, "fstype": "vfat", "label": None, "vendor": None, "model": None, "mountpoints": ["/boot/efi"], "pkname": "nvme0n1"},
             {"name": "nvme0n1p2", "path": "/dev/nvme0n1p2", "type": "part", "rm": False, "hotplug": False, "tran": "nvme", "size": 510981373952,
              "fsavail": 300000000000, "fssize": 500000000000, "fstype": "ext4", "label": None, "vendor": None, "model": None, "mountpoints": ["/"], "pkname": "nvme0n1"}]},
        {"name": os.path.basename(stick["dev"]), "path": stick["dev"], "type": "disk", "rm": True, "hotplug": True, "tran": "usb", "size": stick["bytes"],
         "fsavail": None, "fssize": None, "fstype": None, "label": None, "vendor": stick["vendor"], "model": stick["model"], "mountpoints": [None], "pkname": None,
         "children": [
             {"name": os.path.basename(part), "path": part, "type": "part", "rm": True, "hotplug": True, "tran": "usb", "size": stick["bytes"] - 1048576,
              "fsavail": stick["bytes"] - 16000000, "fssize": stick["bytes"] - 1300000, "fstype": "vfat", "label": os.path.basename(stick["path"]),
              "vendor": None, "model": None, "mountpoints": [stick["path"]], "pkname": os.path.basename(stick["dev"])}]}]}
    js = os.path.join(rw, "lsblk.json")
    with open(js, "w") as f:
        json.dump(tree, f, indent=1)
    real = shutil.which("lsblk") or "/usr/bin/lsblk"
    sh = os.path.join(binp, "lsblk")
    with open(sh, "w") as f:
        f.write("#!/usr/bin/env bash\n# a recording's lsblk (tools/record.py): the -J overview shows a made-up USB stick; the rest is the real lsblk\n"
                'for a in "$@"; do [ "$a" = "-J" ] && exec cat %s; done\nexec %s "$@"\n' % (shq(js), shq(real)))
    os.chmod(sh, 0o755)
    return binp


def shq(s):
    return "'" + s.replace("'", "'\\''") + "'"


def hostonly():
    out = subprocess.run(["VBoxManage", "list", "hostonlyifs"], capture_output=True, text=True).stdout
    name = ip = None
    for line in out.splitlines():
        k, _, v = line.partition(":")
        if k == "Name" and name is None:
            name = v.strip()
        elif k == "IPAddress" and name and ip is None:
            ip = v.strip()
    if not name or not ip:
        raise SystemExit("VirtualBox has no host-only network (VBoxManage list hostonlyifs) — a recording's server is found on it")
    return name, ip.rsplit(".", 1)[0]


KVM_WAIT = float(os.environ.get("SP_REC_KVM_WAIT_MIN", "60"))   # minutes a recording waits for a KVM guest to end before it gives up


def kvm_guest():
    # by the process NAME (qemu-system-x86_64): `pgrep -f` also matched any shell whose command line names it — another chat's wait
    # loop (`until ! pgrep qemu-system …`) held a recording back for 15 minutes with no guest running (2026-12-17)
    return subprocess.run(["pgrep", "qemu-system"], capture_output=True).returncode == 0


def wait_kvm():
    """A KVM guest is another chat's or run's NixOS VM test (minutes): wait for it to end rather than fail — a refused install also
    loses the app's recording on its server (2026-12-16: usb-trycf-https and app-trycf both, for a test that ended a minute later).
    Free = no guest at two looks 30 s apart (a test may start its next guest at once)."""
    if not kvm_guest():
        return
    until = time.time() + KVM_WAIT * 60
    say("   %sa KVM guest (qemu-system) runs%s — a VirtualBox VM started now would kill it: waiting for it to end (%d min at most)" % (Y, O, KVM_WAIT))
    while time.time() < until:
        time.sleep(30)
        if not kvm_guest():
            time.sleep(30)
            if not kvm_guest():
                return
    raise SystemExit("a KVM guest (qemu-system) still runs after %d min — a VirtualBox VM started now would kill it. Wait for its tests to end." % KVM_WAIT)


VM_LOCK = os.path.expanduser(os.environ.get("SP_VM_LOCK", "~/.cache/sp-vm.lock"))
_vm_lock = None


def vm_lock_take():
    """The lock every VM run on this computer takes — flock(2), exclusive, on ~/.cache/sp-vm.lock (`flock ~/.cache/sp-vm.lock <test>`
    in a shell): another chat's KVM test waits for it, and this waits for theirs. Taken before the stick's image is built — a
    VirtualBox VM boots only minutes later, and a test that looked in between would see none — and held until the recording's
    server is removed (vm_lock_give); never while only waiting for Tor. KVM_WAIT minutes at most."""
    global _vm_lock
    if _vm_lock is not None:
        return
    import fcntl
    f = open(VM_LOCK, "a+")
    until, told = time.time() + KVM_WAIT * 60, False
    while True:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            _vm_lock = f
            return
        except BlockingIOError:
            if time.time() >= until:
                f.close()
                raise SystemExit("another VM run has held %s for %d min — one VM at a time. Wait for it to end." % (VM_LOCK, KVM_WAIT))
            if not told:
                say("   %sanother VM run holds the VM lock%s (%s) — waiting for it (%d min at most)" % (Y, O, VM_LOCK, KVM_WAIT))
                told = True
            time.sleep(30)


def vm_lock_give():
    global _vm_lock
    if _vm_lock is not None:
        import fcntl
        fcntl.flock(_vm_lock, fcntl.LOCK_UN)
        _vm_lock.close()
        _vm_lock = None


def nothing_else_runs():
    vm_lock_take()
    wait_kvm()   # a guest started without the lock
    vms = subprocess.run(["VBoxManage", "list", "runningvms"], capture_output=True, text=True).stdout.strip()
    if vms:
        raise SystemExit("a VirtualBox VM runs already (%s) — one VM at a time. Stop it first." % vms.split()[0])
    free = shutil.disk_usage(WORK if os.path.isdir(WORK) else os.path.expanduser("~")).free
    if free < 14 * 1024 ** 3:
        raise SystemExit("only %.0f GB free under %s — a recording's server needs about 12 GB while it is made" % (free / 1024 ** 3, WORK))


# ── one recording of an install line ──────────────────────────────────────────────────────────────────────────────────────────
def record_install(sc, r, a):
    rid = r["id"]
    rw = os.path.join(WORK, "run", rid)
    home = os.path.join(WORK, "home")
    vm = os.path.join(HERE, "rec_vm.sh")
    nothing_else_runs()
    say("%s== recording %s ==%s  %s" % (B, rid, O, r["title"]))
    ws, heads = prep_workspace()
    say("   the code: " + "  ".join("%s %s" % (short(k), v[:7]) for k, v in heads.items()))
    subprocess.run(["bash", vm, "gone", "--tag", rid, "--work", rw], capture_output=True)
    shutil.rmtree(rw, ignore_errors=True)
    os.makedirs(rw)
    # the home folder the line runs in: a new one — no KeePass database, no key, no installer image from an earlier recording
    shutil.rmtree(home, ignore_errors=True)
    os.makedirs(os.path.join(home, "Documents"))
    net, prefix = hostonly()
    p = subprocess.run(["bash", vm, "new", "--tag", rid, "--work", rw, "--hostonly", net, "--firmware", r.get("firmware", "efi"), "--screen", SCREEN], capture_output=True, text=True)
    if p.returncode != 0:
        raise SystemExit("the recording's server could not be made:\n" + (p.stderr or p.stdout).strip())
    binp = lsblk_shim(rw, sc["stick"])
    line = r["line"].format(stick=sc["stick"]["path"], domain=sc["domain"])
    m = re.search(r"--domain\s+(\S+)", line)
    dom = m.group(1) if m else sc["domain"]   # (the placeholder selfprivacy.box where a route names the server: the database is named after it)
    pw = secrets.token_urlsafe(54)   # the KeePass database's password: made here, typed hidden, kept only in this recording's folder
    with open(os.open(os.path.join(rw, "keepass.pw"), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
        f.write(pw + "\n")
    dom_ = re.escape(dom.replace(".", "_"))
    answers = [
        {"name": "the KeePass database's folder", "expect": r"Folder for it \(paste its path\): $", "send": "~/Documents"},
        {"name": "the KeePass database's tag", "expect": r"selfprivacy_" + dom_ + r"_\d{4}-\d\d-\d\d_$", "send": "demo"},
        {"name": "the KeePass database's password", "expect": r"Specify password for that SelfPrivacy KeePass file[^\n]*: $", "send": pw, "hidden": True},
        {"name": "ERASE", "expect": r"Type ERASE to delete all its data[^\n]*: $", "send": "ERASE"},
        {"name": "the API token typed back: skipped", "expect": r"Now enter the SelfPrivacy API token for verification[^\n]*: $", "send": "", "max": 2},
        {"name": "the onion address typed back: skipped", "expect": r"Enter it again for verification \(Enter = skip\): $", "send": "", "max": 2},
        {"name": "the stick is taken out of the server", "expect": r"TAKE THE STICK OUT NOW", "run": ["bash", vm, "pull-stick", "--tag", rid], "max": 1, "wait": 5},
        # (asked at the end of an install without a route: the guided finish sets a real domain's DNS records — not for a made-up one)
        {"name": "the guided finish (DNS records): no", "expect": r"Finish setup now[^\n]*\[Y/n\] $", "send": "n", "max": 1},
    ] + r.get("answers", [])
    env = {"HOME": home, "PATH": binp + ":" + os.environ.get("PATH", ""), "SP_STICK_FILE": os.path.join(rw, "usb-stick.img"),
           "SP_STICK_READY": os.path.join(rw, "stick-ready.sh"), "SP_NEIGH_CMD": "ip neigh | grep ' dev %s '" % net, "SP_SWEEP_NETS": prefix,
           "GIT_CONFIG_GLOBAL": "/dev/null", "LANG": "C.UTF-8", "LC_ALL": "C.UTF-8"}
    env.update(r.get("env", {}))
    plan = {"title": r["title"], "commands": [line], "answers": answers, "marks": [r"^== (.*) ==$"], "env": env}
    with open(os.open(os.path.join(rw, "plan.json"), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
        json.dump(plan, f, indent=1)
    cast = os.path.join(rw, "host.cast")
    say("   typing:  %s$ %s%s" % (D, line, O))
    say("   (it can be followed while it is made: tail -f %s — a server's install takes 10 to 40 minutes)" % cast)
    t0 = time.time()
    p = capped([sys.executable, os.path.join(HERE, "rec_term.py"), "--out", cast, "--plan", os.path.join(rw, "plan.json"), "--cols", str(COLS),
                "--rows", str(ROWS), "--cwd", os.path.join(ws, "dev-dashboard"), "--timeout", str(int(r.get("timeout", 5400)))], mem="4G")
    rc_rec = p.returncode
    marks = {}
    if os.path.exists(cast + ".marks.json"):
        with open(cast + ".marks.json", encoding="utf-8") as f:
            marks = json.load(f)
    exit_ = (marks.get("commands") or [{}])[0].get("exit")
    say("   the line ended after %d min: exit %s%s" % ((time.time() - t0) / 60, exit_, "" if rc_rec == 0 else "  (the recorder: %s)" % (marks.get("ended") or {}).get("why", "exit %d" % rc_rec)))
    state = subprocess.run(["bash", vm, "state", "--tag", rid], capture_output=True, text=True).stdout.strip()
    if state == "running":
        time.sleep(float(r.get("settle", 20)))   # the server's screen as it stays once the line has ended
    subprocess.run(["bash", vm, "rec-stop", "--tag", rid, "--work", rw], capture_output=True)
    keys = sorted((os.path.join(home, ".ssh", f) for f in os.listdir(os.path.join(home, ".ssh")) if f.endswith("_ed25519")),
                  key=os.path.getmtime) if os.path.isdir(os.path.join(home, ".ssh")) else []
    with open(os.path.join(rw, "server.json"), "w") as f:   # (what a recording of the app on this server needs to find it)
        json.dump({"domain": dom, "ip": subprocess.run(["bash", vm, "ip", "--hostonly", net], capture_output=True, text=True).stdout.strip(),
                   "key": keys[-1] if keys else "", "state": state, "ok": exit_ == 0 and rc_rec == 0, "app": app_address(cast)}, f)
    if a.keep_vm and state == "running":
        say("   %sthe server runs on%s (VM sp-rec-%s) — remove it: bash tools/rec_vm.sh gone --tag %s --work %s" % (Y, O, rid, rid, rw))
    else:
        remove_server(rid)
    return finish(sc, r, rw, heads, marks, line, exit_, rc_rec)


ANSI = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]|\x1b\][^\x07\x1b]*(\x07|\x1b\\)|\x1b[@-Z\\-_]|\r")


def app_address(cast):
    """The address the install line named for the app at its end — `./dash app --domain <host> [--apex|--no-apex] …` in its *Commands
    for this server* (req 201) —, read from the recorded terminal: {"domain", "apex", "onion"}, or {} when the line did not get there.
    A route names the server (the quick tunnel's random name, the onion address): the app of that recording is built for THAT, as a
    person would build it, not for the placeholder the stick was written with."""
    text = []
    with open(cast, encoding="utf-8", errors="replace") as f:
        f.readline()
        for line in f:
            try:
                e = json.loads(line)
            except ValueError:
                continue
            if len(e) == 3 and e[1] == "o":
                text.append(e[2])
    last = None
    for last in re.finditer(r"\./dash app --domain (\S+)(?: (--apex|--no-apex))?", ANSI.sub("", "".join(text))):
        pass
    if not last:
        return {}
    dom = last.group(1)
    return {"domain": dom, "apex": last.group(2) == "--apex", "onion": dom.endswith(".onion")}


def at_its_nameservers(host):
    """A route's name (the quick tunnel's) as the nameservers of its own zone answer it — trycloudflare.com's, which are
    Cloudflare's —, asked from the root down with no resolver in between (tools/dns_wire.py): its IPv4 addresses; [] while they
    say no such name or cannot be asked."""
    sys.path.insert(0, HERE)
    import dns_wire
    dns = dns_wire.Dns()
    try:
        zone = dns_wire.find_zone(dns, host)
    except dns_wire.CannotCheck:
        return []
    for server in zone["servers"]:
        r = dns.ask(server, host, "A")
        if r is not None and r.aa:
            return sorted(r.data("A"))
    return []


def at_resolver_here(host):
    """A route's name as this computer's resolver answers it: its IPv4 addresses; [] while it says no such name."""
    try:
        return sorted({a[4][0] for a in socket.getaddrinfo(host, 443, socket.AF_INET, socket.SOCK_STREAM)})
    except OSError:
        return []


def name_look(host):
    """Where a route's name is asked: (look, words). At its zone's own nameservers (at_its_nameservers) — or, when those cannot be
    asked from this network, at this computer's resolver (at_resolver_here): behind a VPN that lets DNS go to its own resolver only
    (Mullvad, 2026-12-17: Tor was blocked here, the VPN got past it, and every nameserver of '.' was refused). The app is still given
    the address found (the pin), so a resolver that forgets the name later does not reach the app."""
    sys.path.insert(0, HERE)
    import dns_wire
    try:
        dns_wire.find_zone(dns_wire.Dns(), host)
        return at_its_nameservers, "at its own nameservers"
    except dns_wire.CannotCheck:
        return at_resolver_here, "at this computer's resolver (its own nameservers cannot be asked from this network: a VPN?)"


def wait_name(host, need=3, every=10, most=900, look=at_its_nameservers):
    """The addresses of a route's name (the quick tunnel's) once its zone's own nameservers named it `need` looks in a row; None when
    they did not within `most` seconds. Asked THERE, not at this computer's resolver: right after the tunnel is made a public resolver
    that asked too early keeps its "no such name" for minutes, and the name came and went for the app (2026-12-16: app-trycf's flows met
    an NXDOMAIN after three good looks here). The app is then given these addresses for that one name (record_app: the forwarder)."""
    end, row = time.time() + most, 0
    while True:
        got = look(host)
        row = row + 1 if got else 0
        if row >= need:
            return got
        if time.time() >= end:
            return None
        time.sleep(every)


def tor_ways(sc, r):
    """The server's ways in, read from its install line (an app recording: its server's): "only" — Tor is its one way in
    (--reach onion) —, "off" (--no-tor), else "both": a name AND an onion address. With both, the app is on the name and Tor is the
    second way, chosen in the app — the globe top right (verify item 30; the `tor` flow shows it, TOR_WAYS)."""
    line = find(sc, r["server"] if r.get("kind") == "app" else r["id"]).get("line", "")
    return "only" if "--reach onion" in line else "off" if "--no-tor" in line else "both"


def app_target(ways, info, dom):
    """(the address the app is built for, --apex, an onion) for the app on a server whose install wrote `info` (server.json).
    The name the line named for the app (a route's: the quick tunnel's) — or the made-up domain, when the line named only the onion
    address: a line without a route ends with the app over Tor (the only way that works before the name is set up), but a server
    with a name AND Tor is reached at its name, and Tor is chosen in the app (verify item 30: the recording showed the onion as the
    server's name). The onion address only on a server whose one way in is Tor."""
    app_at = info.get("app") or {}
    if app_at.get("onion") and ways != "only":
        app_at = {}
    at = app_at.get("domain") or dom
    return at, bool(app_at.get("apex")), at.endswith(".onion")


def remove_server(rid):
    """A recording's server switched off and removed, with its disks and the stick's image (what was filmed stays)."""
    rw = os.path.join(WORK, "run", rid)
    vm = os.path.join(HERE, "rec_vm.sh")
    subprocess.run(["bash", vm, "off", "--tag", rid, "--work", rw], capture_output=True)
    subprocess.run(["bash", vm, "gone", "--tag", rid, "--work", rw], capture_output=True)
    try:
        os.remove(os.path.join(rw, "usb-stick.img"))
    except OSError:
        pass


def app_over_tor(sc, r):
    """An app's recording that goes through Tor here, so it needs Tor here as an install line that checks the onion does: on a server
    whose one way in is Tor (--reach onion), and on one with both ways when it has the `tor` flow (Tor is chosen in the app there)."""
    if r.get("kind") != "app":
        return False
    ways = tor_ways(sc, r)
    return ways == "only" or (ways == "both" and any(fl["flow"] == "tor" for fl in r.get("flows", [])))


# ── one recording of the app, on a recording's server ─────────────────────────────────────────────────────────────────────────
APP_SUB = "flutter-app/selfprivacy.org.app"   # in the backend repo: a submodule (its ssh URL needs a GitHub key: cloned over https here)
APP_SIZE = "1280x720"                         # the app's own window size (linux/my_application.cc): it fills the screen it is given


def prep_app(ws):
    """The app's code: the commit the backend repo pins, cloned from GitHub BESIDE the workspace's clones — never into the
    backend clone's submodule folder: what a recording does to the app's checkout (packages, a build) would make that clone
    a changed one, which the next install line refuses."""
    mgr = os.path.join(ws, REPOS[1][0])
    want = git(mgr, "rev-parse", "HEAD:" + APP_SUB)
    d = os.path.join(ws, os.path.basename(APP_SUB))
    if not os.path.exists(os.path.join(d, ".git")):
        shutil.rmtree(d, ignore_errors=True)
        say("   cloning the app (selfprivacy.org.app) from GitHub …")
        ref = os.path.join(beside(), REPOS[1][0], APP_SUB)
        cmd = ["git", "clone", "-q", "--no-checkout"]
        if os.path.exists(os.path.join(ref, ".git")):
            cmd += ["--reference-if-able", ref, "--dissociate"]
        p = subprocess.run(cmd + [GITHUB + "selfprivacy.org.app.git", d], capture_output=True, text=True)
        if p.returncode != 0:
            raise SystemExit("could not clone the app:\n%s" % p.stderr.strip())
    if git(d, "cat-file", "-t", want, check=False) != "commit":
        git(d, "fetch", "-q", "origin")
    git(d, "checkout", "-q", "-f", "--detach", want)
    git(d, "clean", "-q", "-fdx")
    return d, want


def free_display():
    for n in range(90, 99):
        if not os.path.exists("/tmp/.X11-unix/X%d" % n) and not os.path.exists("/tmp/.X%d-lock" % n):
            return ":%d" % n
    raise SystemExit("no free X display between :90 and :98 for the app's screen")


def visible(video, start, end):
    """Within [start, end] of a screen recording: from the first picture that is not black to the last one (None: all black)."""
    p = subprocess.run(["ffmpeg", "-hide_banner", "-ss", "%.3f" % start, "-to", "%.3f" % end, "-i", video, "-vf",
                        "blackdetect=d=0.3:pic_th=0.98:pix_th=0.03", "-an", "-f", "null", "-"], capture_output=True, text=True)   # (0.03: the empty screen's black, not an app's dark theme)
    a, b = 0.0, end - start
    for bs, be in re.findall(r"black_start:([\d.]+) black_end:([\d.]+)", p.stderr):
        bs, be = float(bs), float(be)
        if bs <= a + 0.25:
            a = max(a, be)          # black from the start: the app is being built
        elif be >= (end - start) - 0.25:
            b = min(b, bs)          # black to the end: its window is closed
    return (start + a, start + b) if b - a > 1.0 else None


def record_app(sc, r, a):
    rid, srv = r["id"], r["server"]
    rw, srw = os.path.join(WORK, "run", rid), os.path.join(WORK, "run", r["server"])
    vm = os.path.join(HERE, "rec_vm.sh")
    again = "make both, one after the other: ./dash record %s %s" % (srv, rid)
    if not os.path.isfile(os.path.join(srw, "server.json")):
        raise SystemExit("the app is recorded on the server of the recording %s, which is not there — %s" % (srv, again))
    with open(os.path.join(srw, "server.json")) as f:
        info = json.load(f)
    if subprocess.run(["bash", vm, "state", "--tag", srv], capture_output=True, text=True).stdout.strip() != "running" or not info.get("ok"):
        raise SystemExit("the server of the recording %s %s — %s" % (srv, "does not run" if info.get("ok") else "was not installed (its line did not pass)", again))
    say("%s== recording %s ==%s  %s" % (B, rid, O, r["title"]))
    ws, heads = prep_workspace()
    app, heads["selfprivacy.org.app"] = prep_app(ws)
    say("   the code: " + "  ".join("%s %s" % (short(k), v[:7]) for k, v in heads.items()))
    shutil.rmtree(rw, ignore_errors=True)
    os.makedirs(rw)
    dom, ip = info["domain"], info["ip"]
    p = subprocess.run(["ssh", "-o", "StrictHostKeyChecking=no", "-o", "UserKnownHostsFile=/dev/null", "-o", "ConnectTimeout=8", "-o", "BatchMode=yes",
                        "-o", "LogLevel=ERROR", "-i", info["key"], "-o", "IdentitiesOnly=yes", "root@" + ip, "jq -r .api.token /etc/selfprivacy/secrets.json"],
                       capture_output=True, text=True)
    token = p.stdout.strip()
    if p.returncode != 0 or len(token) < 20:
        raise SystemExit("the server's API token could not be read over SSH (%s)" % (p.stderr.strip() or "nothing came back"))
    # the address the app is built for: the one the install line named at its end (app_address) — the made-up domain, or the name a
    # route gave the server (the quick tunnel's, at the name itself: --apex; the onion address: through Tor, as ./dash app builds it)
    ways = tor_ways(sc, r)
    at, apex, onion = app_target(ways, info, dom)
    made_up = not onion and (at == sc["domain"] or at.endswith("." + sc["domain"]))   # in no DNS: the forwarder names it for the app
    if app_over_tor(sc, r) and not tor_here():
        raise SystemExit("the app goes %s through Tor, and Tor on this computer (127.0.0.1:9050) does not get into the Tor network now"
                         % ("to the onion address" if onion else "to the server's onion address in its `tor` flow"))
    defines = {"ONION_DOMAIN": at, "API_TOKEN": token} if onion else {"HTTPS_DOMAIN": at, "API_TOKEN": token, **({"HTTPS_APEX": "1"} if apex else {})}
    talks_to = "https://%s" % (at if onion or apex else "api." + at)
    say("   the app is built for %s%s" % (talks_to, " — through Tor" if onion else " — the way anyone reaches it" if not made_up else " (a made-up name: a forwarder on this computer takes it to the virtual server)"))
    say("   the server's ways in: %s" % {"only": "Tor only", "off": "its name only (no Tor)", "both": "its name, and Tor — chosen in the app (top right)"}[ways])
    pin, under = None, ("%s=%s" % (dom, ip)) if made_up else None
    if not onion and not made_up:
        host = talks_to.split("://", 1)[1]
        look, where = name_look(host)
        say("   asking %s %s until it is named three times in a row (a new tunnel's name comes and goes at the public resolvers) …" % (host, where))
        pin = wait_name(host, look=look)
        if not pin:
            raise SystemExit("%s was not named %s three times in a row within 15 minutes — the tunnel is not there" % (host, where))
        under = "%s=%s" % (host, pin[0])   # for the app only: that one name to the address its zone gives, whatever a resolver here says
    defs = os.path.join(rw, "app-defines.json")   # (the values the app is built with: a file only this user reads, as ./dash app does)
    with open(os.open(defs, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
        json.dump(defines, f)
    flows = r["flows"]
    src = os.path.join(ws, "dev-dashboard", "flutter")
    for fl in flows:
        if not os.path.isfile(os.path.join(src, fl["flow"] + "_flow_test.dart")):
            raise SystemExit("no flow %s (dev-dashboard/flutter/%s_flow_test.dart)" % (fl["flow"], fl["flow"]))
    tmp = os.path.join(WORK, "tmp", rid)          # (/tmp is memory on this computer: the build's temporary files go to the disk)
    shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(tmp)
    # The made-up domain is in no DNS. For the app only (https_proxy in front of its command), a forwarder on 127.0.0.1 takes a
    # connection asked for <domain> or a name under it to the virtual server; the bytes pass as they are (tools/rec_forward.py).
    # A quick tunnel's name: to the address its own nameservers gave (pin). Never an onion address (no_proxy): the app dials that
    # through Tor's SOCKS port itself, and a proxy in between would get a CONNECT inside the TLS it already opened.
    fwd_port, fwd_log = os.path.join(rw, "forward.port"), os.path.join(rw, "forward.log")
    inner = ["set -u", "export FLUTTER_SUPPRESS_ANALYTICS=true", "flutter config --enable-linux-desktop >/dev/null 2>&1",
             # the committed app with its committed packages; then the flows, which need the SDK's integration_test (as dash's L3 run adds it)
             "flutter pub get --enforce-lockfile || exit 90",
             "grep -q '^  integration_test:' pubspec.yaml || sed -i 's/^  flutter_test:$/  integration_test:\\n    sdk: flutter\\n  flutter_test:/' pubspec.yaml",
             "mkdir -p integration_test"]
    inner += ["cp %s integration_test/" % shq(os.path.join(src, fl["flow"] + "_flow_test.dart")) for fl in flows]
    inner += ["flutter pub get || exit 91"]
    for fl in flows:
        inner += ["echo \"@@flow %s start $(date +%%s.%%N)\"" % fl["flow"],
                  "%sflutter test integration_test/%s_flow_test.dart -d linux --dart-define-from-file=%s; rc=$?"
                  % ("https_proxy=\"http://127.0.0.1:$(cat %s)\" no_proxy=127.0.0.1,localhost,.onion " % shq(fwd_port) if under else "", fl["flow"], shq(defs)),
                  "echo \"@@flow %s end $(date +%%s.%%N) exit $rc\"" % fl["flow"]]
    script = os.path.join(rw, "flows.sh")
    with open(script, "w") as f:
        f.write("\n".join(inner) + "\n")
    disp = free_display()
    cap = os.path.join(rw, "app.mkv")
    log = os.path.join(rw, "flutter.log")
    # XDG_DATA_HOME: the app keeps what it knows of its server there — a folder of this recording's, new, never this user's own app's
    # (the flows of one recording share it, as an app that is started again does)
    # SHOT_HOLD_MS: a flow's screens worth a picture stay that long (the flows' own `shot`); a flow is as fast as its checks otherwise
    env = dict(os.environ, DISPLAY=disp, GDK_BACKEND="x11", LIBGL_ALWAYS_SOFTWARE="1", FRAME_POLICY_LIVE="1", TMPDIR=tmp,
               XDG_DATA_HOME=os.path.join(rw, "xdg"), SHOT_HOLD_MS=str(int(r.get("hold_ms", 1500))),
               SP_REC_POINTER="1",   # FR198: the flows print where and when they press; the pointer is drawn from that
               TOR_WAYS=ways)        # verify item 30: the `tor` flow shows what the app has for this server's ways in
    env.pop("WAYLAND_DISPLAY", None)
    say("   the app's screen: Xvfb %s (%s), filmed; the flows: %s" % (disp, APP_SIZE, ", ".join(fl["flow"] for fl in flows)))
    say("   (it can be followed: tail -f %s — the first flow builds the app: minutes)" % log)
    fwd = subprocess.Popen([sys.executable, os.path.join(HERE, "rec_forward.py"), "--under", under, "--port-file", fwd_port, "--log", fwd_log],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) if under else None
    xvfb = subprocess.Popen(["Xvfb", disp, "-screen", "0", APP_SIZE + "x24", "-nolisten", "tcp"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    ff = None
    t0 = time.time()
    try:
        time.sleep(2)
        t_cap = time.time()
        ff = subprocess.Popen(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "x11grab", "-draw_mouse", "0", "-video_size", APP_SIZE, "-framerate", "12", "-i", disp,
                               "-c:v", "libx264", "-preset", "ultrafast", "-crf", "18", "-pix_fmt", "yuv420p", "-g", "24", cap],
                              stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        with open(log, "w") as lf:
            if under and (not os.path.isfile(fwd_port) or fwd.poll() is not None):
                raise SystemExit("the forwarder that names %s for the app did not start (tools/rec_forward.py)" % under.split("=")[0])
            rc = capped(["timeout", str(int(r.get("timeout", 3600))), "nix", "develop", ".#linux", "-c", "bash", script], mem=r.get("memory", "8G"),
                        stdout=lf, stderr=subprocess.STDOUT, env=env, cwd=app).returncode
        time.sleep(1)
    finally:
        for pr, how in ((ff, "q"), (xvfb, None), (fwd, None)):
            if pr is None:
                continue
            try:
                if how:
                    pr.communicate(how.encode(), timeout=20)
                else:
                    pr.terminate()
                    pr.wait(timeout=10)
            except Exception:
                pr.kill()
        shutil.rmtree(tmp, ignore_errors=True)
        try:
            os.remove(defs)
        except OSError:
            pass
    with open(log, errors="replace") as f:
        text = f.read()
    marks = {m.group(1): {"start": float(m.group(2))} for m in re.finditer(r"^@@flow (\S+) start ([\d.]+)$", text, re.M)}
    # FR198: the flows' pointer events, in seconds of the screen recording (its wall clock started at t_cap)
    pointer = [[round(float(m.group(1)) - t_cap, 4), m.group(2), float(m.group(3)), float(m.group(4))]
               for m in re.finditer(r"@@pointer ([\d.]+) (down|up|move|hover|scroll) (-?[\d.]+) (-?[\d.]+)", text)]
    pfile = os.path.join(rw, "pointer.json")
    with open(pfile, "w") as f:
        json.dump(pointer, f)
    for m in re.finditer(r"^@@flow (\S+) end ([\d.]+) exit (\d+)$", text, re.M):
        marks.setdefault(m.group(1), {}).update(end=float(m.group(2)), exit=int(m.group(3)))
    say("   the flows ended after %d min (exit %d): %s" % ((time.time() - t0) / 60, rc, "  ".join(
        "%s %s" % (fl["flow"], "✓" if marks.get(fl["flow"], {}).get("exit") == 0 else "✗") for fl in flows)))
    if under:
        try:
            with open(fwd_log) as f:
                went = f.read().count("to the named server")
        except OSError:
            went = 0
        say("   the app made %d connection(s) to %s" % (went, "the virtual server" if made_up else "the address %s's nameservers gave" % under.split("=")[0]))
    parts, chapters, t, gone = [], [], 0.0, []
    for fl in flows:
        mk = marks.get(fl["flow"], {})
        span = visible(cap, mk["start"] - t_cap, mk["end"] - t_cap) if "start" in mk and "end" in mk and os.path.exists(cap) else None
        if not span:
            gone.append(fl["flow"])
            continue
        parts += ["--part", "%s:%.3f:%.3f" % (cap, span[0], span[1])]
        chapters.append({"t": round(t, 2), "text": fl.get("text", fl["flow"]) + ("" if mk.get("exit") == 0 else "  ✗ this flow did not pass"), "kind": "flow"})
        t += span[1] - span[0]
    ok = rc == 0 and all(marks.get(fl["flow"], {}).get("exit") == 0 for fl in flows) and not gone
    out = os.path.join(OUT, rid)
    shutil.rmtree(out, ignore_errors=True)
    os.makedirs(out)
    panes = []
    if parts:
        say("   rendering …")
        p = capped([sys.executable, os.path.join(HERE, "rec_render.py"), "parts"] + parts + ["--out", out, "--name", "app"]
                   + (["--pointer", pfile] if pointer else []), mem="4G", capture_output=True, text=True)
        if not pointer:
            say("   %sno pointer events in the flows' log%s: the video has no pointer drawn (FR198)" % (Y, O))
        if p.returncode != 0:
            raise SystemExit("the app's screen recording could not be rendered:\n" + (p.stderr or p.stdout).strip())
        panes.append(dict(json.loads(p.stdout.strip().splitlines()[-1]), key="app", label="The app on your computer", offset=0))
        for k in ("mp4", "gif", "poster"):
            panes[0][k] = rid + "/" + panes[0][k]
    else:
        tail = "\n".join(text.strip().splitlines()[-15:])
        say("   %sthe app's window never showed%s — the end of %s:\n%s" % (R_, O, log, tail))
    why = "every flow passed" if ok else ("the app's window never showed in: " + ", ".join(gone)) if gone and rc == 0 else \
        "did not pass: " + (", ".join(fl["flow"] for fl in flows if marks.get(fl["flow"], {}).get("exit") != 0) or "exit %d before the first flow" % rc)
    rec = {"id": rid, "title": r["title"], "group": r.get("group", "Recordings"), "kind": "app",
           "recorded": datetime.datetime.fromtimestamp(t0, datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
           "commits": {short(k): v for k, v in heads.items()},
           "command": "flutter test integration_test/<flow>_flow_test.dart -d linux   # built for %s%s, the flows: %s" % (talks_to, " (through Tor)" if onion else "", " ".join(fl["flow"] for fl in flows)),
           "result": {"ok": ok, "exit": rc, "text": why}, "speed": r.get("speed", 1), "panes": panes, "chapters": chapters, "show": r.get("show", {}),
           "notes": list(r.get("notes", [])) + list(sc.get("notes", [])), "scan": "a video only: no text to look through",
           "pointer": {"presses": sum(1 for e in pointer if e[1] == "down"), "events": len(pointer)}}   # FR198: drawn from these
    with open(os.path.join(out, "recording.json"), "w", encoding="utf-8") as f:
        json.dump(rec, f, indent=1, ensure_ascii=False)
        f.write("\n")
    shutil.copy(log, os.path.join(out, "flutter.log"))
    found = scan(os.path.join(out, "flutter.log"))
    if found != "clean":
        os.remove(os.path.join(out, "flutter.log"))   # (the tests' own log: kept beside the video only when it holds no real value)
    write_index()
    say("   %s%s%s  %s — %s — http://localhost:8099/recordings.html#rec=%s" % (G if ok else R_, "✓ recorded" if ok else "✗ recorded, but " + why, O, rid, os.path.relpath(out, REPO), rid))
    return ok


def finish(sc, r, rw, heads, marks, line, exit_, rc_rec):
    """Render, look for real values, write recording.json and the index."""
    rid = r["id"]
    out = os.path.join(OUT, rid)
    shutil.rmtree(out, ignore_errors=True)
    os.makedirs(out)
    cast = os.path.join(rw, "host.cast")
    panes = []
    say("   rendering …")
    p = capped([sys.executable, os.path.join(HERE, "rec_render.py"), "term", "--cast", cast, "--out", out, "--name", "host"], mem="4G", capture_output=True, text=True)
    if p.returncode != 0:
        raise SystemExit("the terminal's recording could not be rendered:\n" + (p.stderr or p.stdout).strip())
    h = json.loads(p.stdout.strip().splitlines()[-1])
    shutil.copy(cast, os.path.join(out, "host.cast"))
    panes.append(dict(h, key="host", label="Your computer: the install line", offset=0, cast="host.cast"))
    lst = os.path.join(rw, "server.frames")
    first = None
    if os.path.exists(lst):
        with open(lst) as f:
            first = (f.readline().split() or [None])[0]
    if first:
        p = capped([sys.executable, os.path.join(HERE, "rec_render.py"), "frames", "--list", lst, "--dir", lst + ".d", "--out", out, "--name", "server", "--size", SCREEN],
                   mem="4G", capture_output=True, text=True)
        if p.returncode != 0:
            raise SystemExit("the server's screen could not be rendered:\n" + (p.stderr or p.stdout).strip())
        s = json.loads(p.stdout.strip().splitlines()[-1])
        off = float(first) - float(marks.get("started", 0))
        panes.append(dict(s, key="server", label="The server's own screen", offset=round(max(0.0, off), 2),
                          note="a picture of it about twice a second",
                          before="the server is still switched off — the stick is being written"))
    else:
        say("   %sno pictures of the server's screen%s (it was never switched on)" % (Y, O))
    for pn in panes:
        for k in ("mp4", "gif", "poster", "cast"):
            if pn.get(k):
                pn[k] = rid + "/" + pn[k]
    chapters = []
    for c in marks.get("commands", []):
        chapters.append({"t": c["t"], "text": "$ " + c["cmd"], "kind": "cmd"})
    for m in marks.get("lines", []):
        chapters.append({"t": m["t"], "text": m["text"]})
    for x in marks.get("answers", []):
        chapters.append({"t": x["t"], "text": "typed: " + x["name"], "kind": "typed"})
    for x in marks.get("hands", []):
        chapters.append({"t": x["t"], "text": "by hand: " + x["name"], "kind": "hand"})
    chapters.sort(key=lambda c: c["t"])
    found = scan(os.path.join(out, "host.cast"))
    ok = exit_ == 0 and rc_rec == 0
    rec = {"id": rid, "title": r["title"], "group": r.get("group", "Recordings"), "kind": r.get("kind", "install"),
           "recorded": datetime.datetime.fromtimestamp(marks.get("started", time.time()), datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
           "commits": {short(k): v for k, v in heads.items()},
           "command": line, "result": {"ok": ok, "exit": exit_, "text": ("the line ended with exit 0" if ok else "the line ended with exit %s" % exit_ if rc_rec == 0
                                                                         else "the recording stopped: " + ((marks.get("ended") or {}).get("why") or "exit %d" % rc_rec))},
           "speed": r.get("speed", 8), "panes": panes, "chapters": chapters, "show": r.get("show", {}),
           "notes": list(r.get("notes", [])) + list(sc.get("notes", [])), "scan": found}
    with open(os.path.join(out, "recording.json"), "w", encoding="utf-8") as f:
        json.dump(rec, f, indent=1, ensure_ascii=False)
        f.write("\n")
    write_index()
    size = sum(os.path.getsize(os.path.join(out, x)) for x in os.listdir(out)) / 1048576
    say("   %s%s%s  %s — %s (%.0f MB) — http://localhost:8099/recordings.html#rec=%s" % (G if ok else R_, "✓ recorded" if ok else "✗ recorded, but the line did not pass", O, rid,
                                                                                         os.path.relpath(out, REPO), size, rid))
    if found != "clean":
        say("   %s⚠ %s%s" % (R_, found, O))
    return ok


def scan(cast):
    """A terminal's recording is text: the same look for real values as before every push (the private map of them, when it is here)."""
    tool = os.path.join(beside(), "selfprivacy-context", "tools", "scan_sensitive.py")
    deny = os.path.expanduser("~/selfprivacy-private/redaction-map.txt")
    if not (os.path.isfile(tool) and os.path.isfile(deny)):
        return "not looked at for real values (scan_sensitive.py or its map is not on this computer)"
    p = subprocess.run([sys.executable, tool, "--deny", deny, cast], capture_output=True, text=True)
    if p.returncode == 0:
        return "clean"
    return "scan_sensitive.py found something in %s — look before showing it to anyone: %s" % (os.path.basename(cast), " ".join((p.stdout or p.stderr).split())[:300])


def write_index():
    """media/recordings/index.json: every recording that is there. What was recorded is recording.json's word; where the site
    shows it (`show`: which views of the diagram, on which screens) is the scenario's, as it is now."""
    now = {r["id"]: r for r in load_scenarios()["recordings"]}
    order = list(now)
    recs = []
    if os.path.isdir(OUT):
        for rid in sorted(os.listdir(OUT), key=lambda x: (order.index(x) if x in order else len(order), x)):
            f = os.path.join(OUT, rid, "recording.json")
            if os.path.isfile(f):
                with open(f, encoding="utf-8") as fh:
                    rec = json.load(fh)
                rec["show"] = now.get(rid, {}).get("show", rec.get("show", {}))
                rec["with"] = now.get(rid, {}).get("with", rec.get("with", []))
                recs.append(rec)
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "index.json"), "w", encoding="utf-8") as f:
        json.dump({"generated": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "recordings": recs}, f, indent=1, ensure_ascii=False)
        f.write("\n")
    return recs


def made():
    f = os.path.join(OUT, "index.json")
    if not os.path.isfile(f):
        return {}
    with open(f, encoding="utf-8") as fh:
        return {r["id"]: r for r in json.load(fh).get("recordings", [])}


def tor_here():
    """Tor on this computer gets into the Tor network: a page fetched through 127.0.0.1:9050 (dash's own look, _tor_socks_works —
    an open port alone says nothing: on a network that keeps Tor out it opens and no circuit is ever built)."""
    for url in ("https://check.torproject.org/", "https://www.wikipedia.org/"):
        p = subprocess.run(["curl", "-s", "-o", "/dev/null", "-w", "%{http_code}", "--max-time", "20", "--socks5-hostname", "127.0.0.1:9050", url],
                           capture_output=True, text=True)
        if p.stdout.strip() in ("200", "301", "302"):
            return True
    return False


def wait_for_tor(until):
    """Looks every 10 minutes, until the time `until` at most, whether Tor here gets into the Tor network (tor_here); True the moment
    it does. For a network that keeps Tor out at times: `--wait-tor 8` as a unit, and the Tor recordings are made when the way opens."""
    n = 0
    while time.time() < until:
        n += 1
        say("   %swaiting for Tor on this computer to get into the Tor network%s — look %d, %s left (every 10 minutes; a Tor client on 127.0.0.1:9050 must run)"
            % (Y, O, n, "%d min" % ((until - time.time()) / 60)))
        time.sleep(min(600, max(0, until - time.time())))
        if tor_here():
            say("   %sTor gets in now%s" % (G, O))
            return True
    return False


def cmd_list(sc):
    have = made()
    for r in sc["recordings"]:
        h = have.get(r["id"])
        st = ("%s✓%s %s" % (G, O, h["recorded"][:16].replace("T", " ") + " UTC")) if h and h["result"]["ok"] else ("%s✗%s %s" % (R_, O, h["result"]["text"])) if h else "%s— not made%s" % (D, O)
        say("%s%-18s%s %s\n%s   %s%s\n   %s" % (B, r["id"], O, r["title"], D, r.get("line", "").format(stick=sc["stick"]["path"], domain=sc["domain"]), O, st))


def cmd_status(sc):
    have = made()
    stale = 0
    for folder, name, branch in REPOS:
        key = short(folder)
        p = subprocess.run(["git", "ls-remote", GITHUB + name + ".git", "refs/heads/" + branch], capture_output=True, text=True)
        now = p.stdout.split()[0] if p.stdout.split() else ""
        for r in sc["recordings"]:
            h = have.get(r["id"])
            if h and now and h["commits"].get(key) and h["commits"][key] != now:
                say("%s%s%s was recorded at %s %s — GitHub has %s" % (Y, r["id"], O, key, h["commits"][key][:7], now[:7]))
                stale += 1
    for r in sc["recordings"]:
        if r["id"] not in have:
            say("%s%s%s is not made" % (Y, r["id"], O))
            stale += 1
    say("every recording is of the code on GitHub now" if not stale else "\nmake them again: ./dash record all")
    return 1 if stale else 0


def main(argv=None):
    ap = argparse.ArgumentParser(prog="dash record", description="Make the recordings again: the real install line against a virtual server, with made-up values.")
    ap.add_argument("what", nargs="+", help="list | status | index | all | <id> …")
    ap.add_argument("--keep-vm", action="store_true", help="leave the last recording's server running")
    ap.add_argument("--wait-tor", type=float, default=0, metavar="HOURS",
                    help="wait up to this many hours (looking every 10 minutes) for Tor here to get into the Tor network, for a recording that needs it")
    a = ap.parse_args(argv)
    sc = load_scenarios()
    if a.what == ["list"]:
        return cmd_list(sc) or 0
    if a.what == ["status"]:
        return cmd_status(sc)
    if a.what == ["index"]:
        say("%d recording(s) in %s" % (len(write_index()), os.path.relpath(os.path.join(OUT, "index.json"), REPO)))
        return 0
    ids = [r["id"] for r in sc["recordings"]] if a.what == ["all"] else a.what
    todo = [find(sc, i) for i in ids]
    server_of = lambda r: r["id"] if r.get("kind", "install") == "install" else r.get("server")
    bad, left = 0, {}
    tor_until = time.time() + a.wait_tor * 3600   # --wait-tor: the hours are for the whole command, not for each recording
    for i, r in enumerate(todo):
        # A recording that needs what this computer does not have now is left out, not made as a failure: its video would show
        # this network, not the program (a line that checks the server's onion address, on a network that keeps Tor out).
        # Looked at again before each one: a network may let Tor in at nine and keep it out at eleven (2026-12-16: usb-tor and
        # app-tor made, then Tor kept out from 23:03 — app-onion failed and usb-trycf-tor began with a Tor that got nowhere).
        if r.get("kind") == "app" and r.get("server") in left:
            left[r["id"]] = "its server's recording (%s) was left out" % r["server"]
        elif "tor" in r.get("needs", []) or app_over_tor(sc, r):
            tor = tor_here()
            if not tor and time.time() < tor_until:
                tor = wait_for_tor(tor_until)
            if not tor:
                left[r["id"]] = "Tor on this computer does not get into the Tor network now (looked through 127.0.0.1:9050)"
        if r["id"] in left:
            again = r["id"] if r.get("kind") != "app" else "%s %s" % (r["server"], r["id"])
            say("%s— %s left out:%s %s. Make it where that is different: ./dash record %s" % (Y, r["id"], O, left[r["id"]], again))
            if r.get("kind") == "app" and r["server"] not in left:
                remove_server(r["server"])   # its install stayed on for it: nothing is left running
                vm_lock_give()
            continue
        # a server stays on for the recording after it when that one is of the app on this server (and after the last with --keep-vm)
        nxt = todo[i + 1] if i + 1 < len(todo) else None
        stays = (a.keep_vm and nxt is None) or (nxt is not None and nxt.get("kind") == "app" and nxt.get("server") == server_of(r))
        keep, a.keep_vm = a.keep_vm, stays
        try:
            ok = {"install": record_install, "app": record_app}[r.get("kind", "install")](sc, r, a)
        except SystemExit as e:
            say("%s✗ %s: %s%s" % (R_, r["id"], e, O))
            ok = False
        if r.get("kind") == "app" and not stays:
            remove_server(r["server"])
        elif r.get("kind") == "app":
            say("   %sthe server runs on%s (VM sp-rec-%s) — remove it: bash tools/rec_vm.sh gone --tag %s --work %s" % (Y, O, r["server"], r["server"], os.path.join(WORK, "run", r["server"])))
        a.keep_vm = keep
        if not stays:
            vm_lock_give()   # no server of ours runs now: another VM run may start (with --keep-vm the lock goes when this ends)
        bad += 0 if ok else 1
    say("\n%d of %d recording(s) made%s%s" % (len(todo) - bad - len(left), len(todo), "" if not left else " — %d left out (%s)" % (len(left), ", ".join(left)),
                                             "" if not bad else " — %d did not pass (their videos are kept: they show where it stopped)" % bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
