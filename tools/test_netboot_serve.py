#!/usr/bin/env python3
"""tools/netboot_serve.py without root, a network card or a server (verify item 58): what it serves, to whom, what dnsmasq is
told, which firewall rules it adds and takes away again, which network the cable gets, and what it refuses.
The real thing — DHCP, TFTP, iPXE, the installer, NAT, everything put back — is tools/test_netboot_vm.sh (NixOS VMs).
    python3 tools/test_netboot_serve.py
"""
import base64
import importlib.util
import json
import os
import socket
import subprocess
import sys
import tempfile
import threading
import types
import urllib.request
from http.server import ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("netboot_serve", os.path.join(HERE, "netboot_serve.py"))
ns = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ns)

FAILS = []
PUB = "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAI" + "Ftest0000000000000000000000000000000000000000 sp-install-test"


def check(ok, what):
    print(("  ok   " if ok else "  FAIL ") + what)
    if not ok:
        FAILS.append(what)


def files_dir(t):
    d = os.path.join(t, "nb")
    os.makedirs(d)
    for f, n in (("bzImage", 3000), ("initrd", 5 * 1048576 + 17), ("ipxe.efi", 10), ("undionly.kpxe", 10)):
        with open(os.path.join(d, f), "wb") as fh:
            fh.write(os.urandom(n))
    with open(os.path.join(d, "cmdline"), "w") as fh:
        fh.write("init=/nix/store/x-nixos-system/init initrd=initrd loglevel=4\n")
    return d


print("1. the boot scripts")
s = ns.boot_script("192.168.100.1", 8079, "init=/x/init initrd=initrd loglevel=4\n", PUB + "\n")
kern = [l for l in s.splitlines() if l.startswith("kernel ")]
check(s.startswith("#!ipxe\n") and s.rstrip().endswith("boot"), "an iPXE script that ends by booting")
check(len(kern) == 1 and kern[0].startswith("kernel http://192.168.100.1:8079/bzImage init=/x/init initrd=initrd loglevel=4 sp.key="),
      "the kernel from this computer, the image's command line as it is")
key = kern[0].split("sp.key=")[1]
check(base64.b64decode(key).decode() == PUB and " " not in key, "sp.key = this install's public key, one word (base64)")
check("initrd http://192.168.100.1:8079/initrd" in s, "the initrd from this computer, under the name the command line gives (initrd=initrd)")
check("console=ttyS0 sp.key=" in ns.boot_script("a", 1, "x", PUB, "console=ttyS0"), "--append goes before the key")
d = ns.disk_script("why")
check("exit" in d.splitlines() and "kernel" not in d, "a computer that is not the one: back to its own disk (exit), no installer")

print("2. the cable's network")
routes = [{"dst": "default", "dev": "wlp0s20f3", "gateway": "192.168.1.1"}, {"dst": "192.168.1.0/24", "dev": "wlp0s20f3"},
          {"dst": "172.17.0.0/16", "dev": "docker0"}]
check(str(ns.pick_cable_net(routes, "enp0s31f6")) == "192.168.100.0/24", "192.168.100.0/24 when nothing here uses it")
check(str(ns.pick_cable_net(routes + [{"dst": "192.168.100.0/24", "dev": "vboxnet0"}], "enp0s31f6")) == "10.42.100.0/24",
      "the next one when another port uses it")
check(str(ns.pick_cable_net(routes + [{"dst": "192.168.100.0/24", "dev": "enp0s31f6"}], "enp0s31f6")) == "192.168.100.0/24",
      "a route on the cable's own port does not count (a run before this one)")
try:
    ns.pick_cable_net(routes + [{"dst": "0.0.0.0/1", "dev": "tun0"}, {"dst": "128.0.0.0/1", "dev": "tun0"}], "enp0s31f6")
    check(False, "all of them in use (a VPN's 0/1 + 128/1): refused")
except SystemExit as e:
    check("--net" in str(e), "all of them in use (a VPN's 0/1 + 128/1): refused, and says --net")
check(ns.default_ifaces(routes) == {"wlp0s20f3"}, "the way to the internet: the port of the default route")
check(ns.iface_v4([{"ifname": "wlp0s20f3", "addr_info": [{"family": "inet6", "scope": "global", "local": "fd00::1", "prefixlen": 64},
                                                          {"family": "inet", "scope": "global", "local": "192.168.1.23", "prefixlen": 24}]}],
                  "wlp0s20f3") == "192.168.1.23/24", "the home network's address of the port (router mode)")

print("3. dnsmasq")
c = ns.dnsmasq_conf("cable", "enp0s31f6", "192.168.100.1", "192.168.100.0/24", "/nix/store/x-nb", 8079, "/r/leases", "/etc/resolv.conf")
cl = c.splitlines()
for want in ("interface=enp0s31f6", "bind-interfaces", "listen-address=192.168.100.1", "resolv-file=/etc/resolv.conf",
             "dhcp-range=192.168.100.10,192.168.100.100,255.255.255.0,1h", "dhcp-option=option:router,192.168.100.1",
             "dhcp-option=option:dns-server,192.168.100.1", "dhcp-authoritative", "enable-tftp", "tftp-root=/nix/store/x-nb",
             "dhcp-boot=tag:!ipxe,tag:efi64,ipxe.efi", "dhcp-boot=tag:!ipxe,tag:!efi64,undionly.kpxe",
             "dhcp-boot=tag:ipxe,http://192.168.100.1:8079/boot.ipxe", "dhcp-userclass=set:ipxe,iPXE"):
    check(want in cl, f"cable: {want}")
check(not any(l.startswith("port=") for l in cl), "cable: DNS on (the server's names through this computer)")
check("server=9.9.9.9" in ns.dnsmasq_conf("cable", "e", "10.42.100.1", "10.42.100.0/24", "/t", 8079, "/l", None),
      "cable: no resolver file here → public resolvers")
r = ns.dnsmasq_conf("router", "wlp0s20f3", "192.168.1.23", "192.168.1.0/24", "/nix/store/x-nb", 8079, "/r/leases", None).splitlines()
for want in ("port=0", "dhcp-range=192.168.1.0,proxy,255.255.255.0", "interface=wlp0s20f3",
             'pxe-service=tag:!ipxe,X86-64_EFI,"SelfPrivacy installer",ipxe.efi', 'pxe-service=tag:!ipxe,x86PC,"SelfPrivacy installer",undionly.kpxe',
             "dhcp-boot=tag:ipxe,http://192.168.1.23:8079/boot.ipxe,dash,192.168.1.23"):
    check(want in r, f"router: {want}")
check(not any(l.startswith("pxe-service=tag:ipxe") for l in r), "router: no PXE menu for iPXE (its dhcp does not follow one: it would ask the router)")
check(not any(l.startswith(("dhcp-authoritative", "dhcp-option=option:router", "listen-address")) for l in r),
      "router: hands out no address, no gateway — the router does (proxy only)")

print("4. the firewall: added at the top, taken away by the same text")
fc = ns.firewall_rules("cable", "enp0s31f6", "192.168.100.0/24", 8079)
ins = [ns.rule_cmd("-I", x) for x in fc]
dels = [ns.rule_cmd("-D", x) for x in fc]
check(ins[0] == ["iptables", "-w", "-I", "INPUT", "1", "-i", "enp0s31f6", "-j", "ACCEPT"], "cable: everything in from the cable")
check(["iptables", "-w", "-t", "nat", "-I", "POSTROUTING", "1", "-s", "192.168.100.0/24", "!", "-o", "enp0s31f6", "-j", "MASQUERADE"] in ins,
      "cable: the server's internet through this computer (NAT)")
check(any(c[3] == "FORWARD" and "-i" in c for c in ins) and any(c[3] == "FORWARD" and "--ctstate" in c for c in ins),
      "cable: forwarded both ways, above a firewall's or Docker's own FORWARD rules")
check(all(d[d.index("-D") + 2:] == i[i.index("-I") + 3:] and d[d.index("-D") + 1] == i[i.index("-I") + 1] for d, i in zip(dels, ins)),
      "each rule taken away with -D and the same text (no rule number)")
fr = [" ".join(ns.rule_cmd("-I", x)) for x in ns.firewall_rules("router", "wlp0s20f3", "192.168.1.0/24", 8079)]
check(len(fr) == 3 and all("-i wlp0s20f3" in x and "INPUT" in x for x in fr) and not any("MASQUERADE" in x or "FORWARD" in x for x in fr),
      "router: only DHCP/TFTP/the boot port in, nothing forwarded")
check(any("67,69,4011" in x for x in fr) and any("--dport 8079" in x for x in fr) and any(f"{ns.TFTP_PORTS[0]}:{ns.TFTP_PORTS[1]}" in x for x in fr),
      "router: 67, 69, 4011, TFTP's transfer ports and 8079")

print("5. one computer only: over real HTTP (127.0.0.1 = the server, 127.0.0.2 = another computer)")
with tempfile.TemporaryDirectory() as t:
    nb = files_dir(t)
    rd = os.path.join(t, "run")
    os.makedirs(rd)
    open(os.path.join(rd, "events"), "w").close()
    a = types.SimpleNamespace(files=nb, run_dir=rd, port=0, append="", watch_pid=None, max_hours=1, dry_run=False)
    run = ns.Run(a)
    run.addr, run.cmdline, run.pubkey = "127.0.0.1", "init=/x/init initrd=initrd", PUB
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), run.handler())
    port = httpd.server_address[1]
    a.port = port
    threading.Thread(target=httpd.serve_forever, daemon=True).start()

    def get(path, src="127.0.0.1"):
        s = socket.create_connection(("127.0.0.1", port), source_address=(src, 0))
        s.sendall(f"GET {path} HTTP/1.0\r\n\r\n".encode())
        b = b""
        while True:
            x = s.recv(1 << 20)
            if not x:
                break
            b += x
        s.close()
        head, _, body = b.partition(b"\r\n\r\n")
        return int(head.split()[1]), body

    def events():
        return open(os.path.join(rd, "events")).read().splitlines()

    st, b = get("/boot.ipxe")
    check(st == 200 and b"sp.key=" in b and f"http://127.0.0.1:{port}/bzImage".encode() in b, "the first computer: the installer's script")
    st2, b2 = get("/boot.ipxe", "127.0.0.2")
    check(b"sp.key=" in b2, "another computer before any has loaded it all: the installer too (whoever loads it first is the one)")
    st, b = get("/initrd")
    check(st == 200 and len(b) == os.path.getsize(os.path.join(nb, "initrd")), "the initrd, whole")
    ev = events()
    check(any(e == "loaded ip=127.0.0.1 mac=?" for e in ev), "event: loaded ip=127.0.0.1")
    pr = [int(e.split("done=")[1].split()[0]) for e in ev if e.startswith("progress ip=127.0.0.1")]
    check(len(pr) >= 5 and pr == sorted(set(pr)) and pr[-1] == os.path.getsize(os.path.join(nb, "initrd")), "events: its progress, to the end")
    st, b = get("/boot.ipxe", "127.0.0.2")
    check(b"another computer" in b and b"exit" in b and b"sp.key" not in b, "another computer after that: back to its own disk")
    check(get("/initrd", "127.0.0.2")[0] == 404 and get("/bzImage", "127.0.0.2")[0] == 404, "… and no installer files for it")
    check("other ip=127.0.0.2" in events(), "event: other ip=127.0.0.2")
    st, b = get("/boot.ipxe")
    check(b"sp.key=" in b, "the server itself again (restarted before the chain found it): the installer again")
    open(os.path.join(rd, "booted"), "w").close()
    for src in ("127.0.0.1", "127.0.0.2"):
        st, b = get("/boot.ipxe", src)
        check(b"already started" in b and b"sp.key" not in b, f"after 'booted', {src}: its own disk")
        check(get("/initrd", src)[0] == 404, f"after 'booted', {src}: no initrd")
    check(get("/etc/passwd")[0] == 404 and get("/../initrd")[0] == 404, "nothing else is served")
    httpd.shutdown()

print("6. refusals")
with tempfile.TemporaryDirectory() as t:
    nb = files_dir(t)
    pub = os.path.join(t, "k.pub")
    open(pub, "w").write(PUB + "\n")

    def setup(mode, iface, routes, addrs, pubtext=None, drop=None):
        if pubtext is not None:
            open(pub, "w").write(pubtext)
        if drop:
            os.rename(os.path.join(nb, drop), os.path.join(nb, drop + ".x"))
        ns.ip_json = lambda *x: routes if "route" in x else addrs
        a = types.SimpleNamespace(mode=mode, iface=iface, files=nb, pubkey=pub, run_dir=os.path.join(t, "run"), port=8079, net=None,
                                  dry_run=True, append="")
        try:
            r = ns.Run(a)
            r.setup()
            return None, r
        except SystemExit as e:
            return str(e), None
        finally:
            open(pub, "w").write(PUB + "\n")
            if drop:
                os.rename(os.path.join(nb, drop + ".x"), os.path.join(nb, drop))

    rt = [{"dst": "default", "dev": "lo"}]
    err, _ = setup("cable", "lo", rt, [])
    check(err and "way to the internet" in err and "--over-wifi" in err, "cable on this computer's way to the internet: refused, names --over-wifi")
    err, _ = setup("cable", "no-such-port0", [], [])
    check(err and "no network port no-such-port0" in err, "a port this computer does not have: refused")
    err, _ = setup("router", "lo", [], [])
    check(err and "no IPv4 address" in err, "router mode on a port without an address on the home network: refused")
    err, _ = setup("cable", "lo", [], [], pubtext="not a key")
    check(err and "not an SSH public key" in err, "a public key that is none: refused")
    err, _ = setup("cable", "lo", [], [], drop="initrd")
    check(err and "has no initrd" in err and "packages.netboot" in err, "files without the installer: refused")
    err, r = setup("cable", "lo", [], [])
    check(err is None and r.addr == "192.168.100.1" and r.net == "192.168.100.0/24", "cable: this computer is .1 of the cable's network")
    out = subprocess.run([sys.executable, os.path.join(HERE, "netboot_serve.py"), "--mode", "cable", "--iface", "lo", "--files", nb,
                          "--pubkey", pub, "--run-dir", os.path.join(t, "r2"), "--dry-run"], capture_output=True, text=True)
    try:
        j = json.loads(out.stdout)
        check(j["addr"] and "dhcp-range" in j["dnsmasq"] and "sp.key=" in j["boot"] and j["rules"], "--dry-run: shows it all, as itself")
    except (ValueError, KeyError):
        check(False, f"--dry-run: shows it all ({out.stdout[:200]} {out.stderr[:300]})")
    check(not os.path.exists(os.path.join(t, "r2")), "--dry-run: writes nothing")
    r3 = subprocess.run([sys.executable, os.path.join(HERE, "netboot_serve.py"), "--mode", "cable", "--iface", "lo", "--files", nb,
                         "--pubkey", pub, "--run-dir", os.path.join(t, "r3")], capture_output=True, text=True)
    check(r3.returncode != 0 and "root" in r3.stdout + r3.stderr if os.geteuid() != 0 else True, "without root (and not --dry-run): refused")

print()
if FAILS:
    print(f"{len(FAILS)} FAILED:")
    for f in FAILS:
        print("  - " + f)
    sys.exit(1)
print("all passed")
