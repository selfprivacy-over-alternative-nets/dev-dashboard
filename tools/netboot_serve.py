#!/usr/bin/env python3
"""Start the server over the network, for ONE install (dev-dashboard verify item 58: the LAN-cable and wifi install lines,
req 190 as the stick's line has it — no SSH key, no MAC, no address on the line; the installer from the public repo).

The server starts the same live installer a stick carries, but from this computer: its network card asks for an address
(PXE), gets iPXE by TFTP, iPXE gets the boot script here over HTTP, and that script loads the installer (the kernel and its
initrd, about 700 MB) with this install's public key on its kernel command line (`sp.key=`, backend nixos/sp-netboot.nix). The
installer then trusts that key only, and waits: it erases nothing until the chain has shown you the computer and copied
what the install needs over SSH. Two ways:

  --mode cable    the server's network port is cabled to THIS computer's port --iface (not your way to the internet). This
                  computer is the DHCP server on that cable (an address of its own there, 192.168.100.1 unless that is in use),
                  its DNS, and shares its internet with the server (NAT) while the install runs.
  --mode router   the server is cabled to your router, and this computer is on the router's network through --iface (wifi,
                  or a cable). The router keeps handing out the addresses; this computer only answers the network boot
                  (proxy DHCP), next to it. Nothing at the router is set.

Only ONE computer is started this way: the first one that loads the installer completely. A computer that asks after that
— the server itself when it restarts from its own disk, another one on your network — gets "start from your own disk".
When the chain has found the installer it writes <run-dir>/booted: from then on every computer gets that.

Runs as root (the chain starts it with sudo, once) until <run-dir>/stop exists or the process --watch-pid ends; then
everything it changed is put back: the port's address and NetworkManager's hold on it, IP forwarding, the firewall rules it
added (only its own, by their exact text). Nothing of it stays: no file outside <run-dir>, no service, no rule.
What happens is written as lines to stdout and appended to <run-dir>/events:
  ready addr=<a> port=<p> mode=<m> net=<n>     dhcp ip=<i> mac=<m>     tftp ip=<i> file=<f>     http ip=<i> file=<f>
  progress ip=<i> done=<bytes> total=<bytes>   loaded ip=<i> mac=<m>   other ip=<i>   warn <text>   error <text>   stopped

--dry-run: no root, nothing changed — prints what it would write and run (tools/test_netboot_serve.py reads that).
"""
import argparse
import base64
import signal
import ipaddress
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = 8079                     # the boot files' port: fixed, the iPXE in the backend's image asks for it (netboot-embed.ipxe)
CABLE_NETS = ["192.168.100.0/24", "10.42.100.0/24", "172.30.100.0/24"]   # the cable's network: the first one not in use here
TFTP_PORTS = (30690, 30699)     # TFTP's transfers (router mode opens exactly these)
PUBKEY_RE = re.compile(r"^(ssh-ed25519|ssh-rsa|ecdsa-sha2-[a-z0-9-]+) [A-Za-z0-9+/=]+( .*)?$")


# ── what it serves ────────────────────────────────────────────────────────────────────────────────────────────────────────
def boot_script(addr, port, cmdline, pubkey, append=""):
    """The installer's boot script: the kernel with the image's command line and this install's key, then the initrd."""
    key = base64.b64encode(pubkey.strip().encode()).decode()
    return ("#!ipxe\n"
            "echo SelfPrivacy installer: loading it from dash on your computer (about 700 MB, a minute or two) ...\n"
            f"kernel http://{addr}:{port}/bzImage {cmdline.strip()}{' ' + append if append else ''} sp.key={key}\n"
            f"initrd http://{addr}:{port}/initrd\n"
            "boot\n")


def disk_script(why):
    """A computer that is not (or no longer) the one to install: back to its own disk."""
    return ("#!ipxe\n"
            f"echo SelfPrivacy: {why}\n"
            "echo It starts from its own disk now.\n"
            "sleep 4\n"
            "exit\n")


# ── the network ───────────────────────────────────────────────────────────────────────────────────────────────────────────
def ip_json(*args):
    out = subprocess.run(["ip", "-j", *args], capture_output=True, text=True).stdout
    return json.loads(out or "[]")


def default_ifaces(routes):
    return {r.get("dev") for r in routes if r.get("dst") == "default"}


def iface_v4(addrs, iface):
    """The port's IPv4 address with its prefix ('192.168.1.23/24'), or None."""
    for a in addrs:
        if a.get("ifname") != iface:
            continue
        for i in a.get("addr_info", []):
            if i.get("family") == "inet" and i.get("scope") == "global":
                return f"{i['local']}/{i['prefixlen']}"
    return None


def pick_cable_net(routes, iface, wanted=None):
    """The cable's network: `wanted`, else the first of CABLE_NETS that no route of another port overlaps."""
    taken = []
    for r in routes:
        if r.get("dev") == iface or r.get("dst") in (None, "default"):
            continue
        try:
            taken.append(ipaddress.ip_network(r["dst"], strict=False))
        except ValueError:
            pass
    for n in ([wanted] if wanted else CABLE_NETS):
        net = ipaddress.ip_network(n, strict=False)
        if not any(net.overlaps(t) for t in taken):
            return net
    raise SystemExit(f"the networks {', '.join([wanted] if wanted else CABLE_NETS)} are all in use on this computer — "
                     "give the cable one with --net <a.b.c.0/24>")


def dnsmasq_conf(mode, iface, addr, net, tftp_root, port, leases, resolv):
    """dnsmasq's whole configuration for this run (no other file of it is read: --conf-file only)."""
    c = [f"interface={iface}", "bind-interfaces", "except-interface=lo",
         f"dhcp-leasefile={leases}",
         "enable-tftp", f"tftp-root={tftp_root}", f"tftp-port-range={TFTP_PORTS[0]},{TFTP_PORTS[1]}",
         "log-dhcp",
         "dhcp-userclass=set:ipxe,iPXE"]   # iPXE itself asks again: it is not sent iPXE a second time (its script goes on by HTTP)
    if mode == "cable":
        n = ipaddress.ip_network(net)
        hosts = list(n.hosts())
        c += [f"listen-address={addr}",
              f"resolv-file={resolv}" if resolv else "no-resolv",
              f"dhcp-range={hosts[9]},{hosts[99]},{n.netmask},1h",
              f"dhcp-option=option:router,{addr}",
              f"dhcp-option=option:dns-server,{addr}",
              "dhcp-authoritative",
              "dhcp-match=set:efi64,option:client-arch,7", "dhcp-match=set:efi64,option:client-arch,9",
              "dhcp-boot=tag:!ipxe,tag:efi64,ipxe.efi",
              "dhcp-boot=tag:!ipxe,tag:!efi64,undionly.kpxe",
              f"dhcp-boot=tag:ipxe,http://{addr}:{port}/boot.ipxe"]
        if not resolv:
            c += ["server=9.9.9.9", "server=1.1.1.1"]
    else:
        n = ipaddress.ip_network(net, strict=False)
        # A network card's own firmware gets a PXE menu (it then asks this computer, the boot server, for iPXE); iPXE gets NO menu
        # but the boot script's address and this computer's (proxydhcp/next-server): iPXE's `dhcp` never follows a menu
        # (tools/test_netboot_vm.sh found it so — it asked the router). As LTSP does it.
        c += ["port=0",               # no DNS: the router's
              f"dhcp-range={n.network_address},proxy,{n.netmask}",
              'pxe-service=tag:!ipxe,x86PC,"SelfPrivacy installer",undionly.kpxe',
              'pxe-service=tag:!ipxe,X86-64_EFI,"SelfPrivacy installer",ipxe.efi',
              f"dhcp-boot=tag:ipxe,http://{addr}:{port}/boot.ipxe,dash,{addr}"]
    return "\n".join(c) + "\n"


def firewall_rules(mode, iface, net, port):
    """The iptables rules this run adds, each as its arguments after -I/-D (the same text takes it away again)."""
    if mode == "cable":
        return [["INPUT", "-i", iface, "-j", "ACCEPT"],
                ["FORWARD", "-i", iface, "-s", net, "-j", "ACCEPT"],
                ["FORWARD", "-o", iface, "-d", net, "-m", "conntrack", "--ctstate", "RELATED,ESTABLISHED", "-j", "ACCEPT"],
                ["-t", "nat", "POSTROUTING", "-s", net, "!", "-o", iface, "-j", "MASQUERADE"]]
    return [["INPUT", "-i", iface, "-p", "udp", "-m", "multiport", "--dports", "67,69,4011", "-j", "ACCEPT"],
            ["INPUT", "-i", iface, "-p", "udp", "--dport", f"{TFTP_PORTS[0]}:{TFTP_PORTS[1]}", "-j", "ACCEPT"],
            ["INPUT", "-i", iface, "-p", "tcp", "--dport", str(port), "-j", "ACCEPT"]]


def rule_cmd(op, rule):
    """iptables -I <chain> 1 … / -D <chain> … (a -t <table> in front stays in front)."""
    table, rest = ([rule[0], rule[1]], rule[2:]) if rule[0] == "-t" else ([], rule)
    chain, spec = rest[0], rest[1:]
    return ["iptables", "-w", *table, op, chain, *(["1"] if op == "-I" else []), *spec]


def upstream_resolv():
    """Where this computer's own DNS forwards to (systemd-resolved's list of real servers), for the cable's DNS."""
    for f in ("/run/systemd/resolve/resolv.conf", "/etc/resolv.conf"):
        try:
            txt = open(f).read()
        except OSError:
            continue
        if re.search(r"^nameserver\s+\S", txt, re.M):
            return f
    return None


# ── the run ───────────────────────────────────────────────────────────────────────────────────────────────────────────────
class Run:
    def __init__(self, a):
        self.a = a
        self.events = os.path.join(a.run_dir, "events")
        self.undo = []            # (what, command): taken back in reverse order, every one tried
        self.lock = threading.Lock()
        self.loaded_by = None     # the first computer that loaded the installer completely
        self.macs = {}            # ip → mac, from dnsmasq's lines
        self.dnsmasq = None
        self.httpd = None

    def say(self, line):
        with self.lock:
            print(line, flush=True)
            with open(self.events, "a") as f:
                f.write(line + "\n")

    def sh(self, cmd, undo=None, what=""):
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode != 0:
            raise SystemExit(f"{' '.join(cmd)}: {(r.stderr or r.stdout).strip()}")
        if undo:
            self.undo.append((what or " ".join(cmd), undo))
        return r.stdout

    def booted(self):
        return os.path.exists(os.path.join(self.a.run_dir, "booted"))

    def mac_of(self, ip):
        if ip in self.macs:
            return self.macs[ip]
        try:
            for line in open("/proc/net/arp").read().splitlines()[1:]:
                f = line.split()
                if f[0] == ip and f[3] != "00:00:00:00:00:00":
                    return f[3]
        except OSError:
            pass
        return "?"

    # the HTTP side: boot.ipxe, bzImage, initrd
    def handler(run):
        files = {"/bzImage": os.path.join(run.a.files, "bzImage"), "/initrd": os.path.join(run.a.files, "initrd")}

        class H(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def send_text(self, text):
                b = text.encode()
                self.send_response(200)
                self.send_header("Content-Type", "text/plain")
                self.send_header("Content-Length", str(len(b)))
                self.end_headers()
                self.wfile.write(b)

            def do_GET(self):
                ip = self.client_address[0]
                path = self.path.split("?")[0]
                if path == "/boot.ipxe":
                    run.say(f"http ip={ip} file=boot.ipxe")
                    if run.booted():
                        return self.send_text(disk_script("this computer was already started for its install by dash."))
                    if run.loaded_by and run.loaded_by != ip:
                        run.say(f"other ip={ip}")
                        return self.send_text(disk_script("dash on your computer is installing another computer."))
                    return self.send_text(boot_script(run.addr, run.a.port, run.cmdline, run.pubkey, run.a.append))
                f = files.get(path)
                if not f or run.booted() or (run.loaded_by and run.loaded_by != ip):
                    self.send_error(404)
                    return
                total = os.path.getsize(f)
                self.send_response(200)
                self.send_header("Content-Type", "application/octet-stream")
                self.send_header("Content-Length", str(total))
                self.end_headers()
                run.say(f"http ip={ip} file={path[1:]}")
                done, step = 0, max(total // 20, 1)
                nxt = step
                try:
                    with open(f, "rb") as fh:
                        while True:
                            chunk = fh.read(1 << 20)
                            if not chunk:
                                break
                            self.wfile.write(chunk)
                            done += len(chunk)
                            if path == "/initrd" and (done >= nxt or done == total):   # (one line a twentieth: 78 MB of the real one)
                                run.say(f"progress ip={ip} done={done} total={total}")
                                while nxt <= done:
                                    nxt += step
                except (BrokenPipeError, ConnectionResetError):
                    run.say(f"warn {ip} stopped loading {path[1:]} after {done} of {total} bytes")
                    return
                if path == "/initrd" and done == total:
                    with run.lock:
                        first = run.loaded_by is None
                        if first:
                            run.loaded_by = ip
                    if first or run.loaded_by == ip:
                        run.say(f"loaded ip={ip} mac={run.mac_of(ip)}")
        return H

    def read_dnsmasq(self):
        for line in self.dnsmasq.stderr:
            line = line.rstrip("\n")
            with open(os.path.join(self.a.run_dir, "dnsmasq.log"), "a") as f:
                f.write(line + "\n")
            m = re.search(r"DHCPACK\([^)]*\) (\d+\.\d+\.\d+\.\d+) ([0-9a-f:]{17})", line)
            if m:
                self.macs[m.group(1)] = m.group(2)
                self.say(f"dhcp ip={m.group(1)} mac={m.group(2)}")
            m = re.search(r"sent (\S+) to (\d+\.\d+\.\d+\.\d+)", line)
            if m:
                self.say(f"tftp ip={m.group(2)} file={os.path.basename(m.group(1))}")
            if re.search(r"(failed|cannot|error|refused)", line, re.I) and "dnsmasq-tftp" not in line:
                self.say(f"warn dnsmasq: {line.split(': ', 1)[-1]}")

    def setup(self):
        a = self.a
        if not os.path.isdir(f"/sys/class/net/{a.iface}"):
            raise SystemExit(f"this computer has no network port {a.iface} (ip -br link lists them)")
        routes, addrs = ip_json("-4", "route"), ip_json("-4", "addr")
        self.cmdline = open(os.path.join(a.files, "cmdline")).read()
        self.pubkey = open(a.pubkey).read().strip()
        if not PUBKEY_RE.match(self.pubkey):
            raise SystemExit(f"{a.pubkey} is not an SSH public key")
        for f in ("bzImage", "initrd", "ipxe.efi", "undionly.kpxe"):
            if not os.path.exists(os.path.join(a.files, f)):
                raise SystemExit(f"{a.files} has no {f}: not the backend's network-boot installer (packages.netboot)")
        if a.mode == "cable":
            if a.iface in default_ifaces(routes):
                raise SystemExit(f"{a.iface} is this computer's way to the internet. The cable method needs the server on a cable "
                                 "of its own into this computer; a server cabled to your router: --over-wifi <this computer's port>")
            net = pick_cable_net(routes, a.iface, a.net)
            self.net = str(net)
            self.addr = str(list(net.hosts())[0])
        else:
            v4 = iface_v4(addrs, a.iface)
            if not v4:
                raise SystemExit(f"{a.iface} has no IPv4 address: this computer is not on your router's network through it")
            self.addr = v4.split("/")[0]
            self.net = str(ipaddress.ip_interface(v4).network)
        if a.dry_run:
            return
        if os.geteuid() != 0:
            raise SystemExit("runs as root (the chain starts it with sudo)")
        os.makedirs(a.run_dir, exist_ok=True)
        if a.mode == "cable":
            nm = shutil.which("nmcli") and subprocess.run(["nmcli", "-t", "-f", "DEVICE,STATE", "device"],
                                                           capture_output=True, text=True).stdout
            if nm and any(l.split(":")[0] == a.iface and not l.endswith(":unmanaged") for l in nm.splitlines()):
                self.sh(["nmcli", "device", "set", a.iface, "managed", "no"],
                        ["nmcli", "device", "set", a.iface, "managed", "yes"], f"NetworkManager lets go of {a.iface}")
            self.sh(["ip", "link", "set", a.iface, "up"])
            self.sh(["ip", "addr", "add", f"{self.addr}/{ipaddress.ip_network(self.net).prefixlen}", "dev", a.iface],
                    ["ip", "addr", "del", f"{self.addr}/{ipaddress.ip_network(self.net).prefixlen}", "dev", a.iface],
                    f"{a.iface} gets {self.addr}")
            fwd = open("/proc/sys/net/ipv4/ip_forward").read().strip()
            if fwd != "1":
                self.sh(["sysctl", "-qw", "net.ipv4.ip_forward=1"], ["sysctl", "-qw", f"net.ipv4.ip_forward={fwd}"],
                        "IP forwarding (the server's internet through this computer)")
        if shutil.which("iptables"):
            for r in firewall_rules(a.mode, a.iface, self.net, a.port):
                self.sh(rule_cmd("-I", r), rule_cmd("-D", r))
        else:
            self.say("warn no iptables here: if a firewall blocks DHCP (67), TFTP (69) or port "
                     f"{a.port} on {a.iface}, open them{' and let the server through (NAT)' if a.mode == 'cable' else ''}")
        conf = os.path.join(a.run_dir, "dnsmasq.conf")
        with open(conf, "w") as f:
            f.write(dnsmasq_conf(a.mode, a.iface, self.addr, self.net, os.path.realpath(a.files), a.port,
                                 os.path.join(a.run_dir, "leases"), upstream_resolv() if a.mode == "cable" else None))
        self.httpd = ThreadingHTTPServer((self.addr, a.port), self.handler())
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.dnsmasq = subprocess.Popen([a.dnsmasq, f"--conf-file={conf}", "--keep-in-foreground", "--log-facility=-",
                                         "--pid-file="], stderr=subprocess.PIPE, stdout=subprocess.DEVNULL, text=True)
        threading.Thread(target=self.read_dnsmasq, daemon=True).start()
        time.sleep(1)
        if self.dnsmasq.poll() is not None:
            raise SystemExit(f"dnsmasq did not start (its lines: {os.path.join(a.run_dir, 'dnsmasq.log')})")
        self.say(f"ready addr={self.addr} port={a.port} mode={a.mode} net={self.net}")

    def wait(self):
        stop = os.path.join(self.a.run_dir, "stop")
        end = time.time() + self.a.max_hours * 3600
        while not os.path.exists(stop):
            if self.a.watch_pid and not os.path.exists(f"/proc/{self.a.watch_pid}"):
                self.say("warn the install line ended without saying so — stopping")
                break
            if self.dnsmasq.poll() is not None:
                self.say("error dnsmasq ended by itself")
                break
            if time.time() > end:
                self.say(f"warn {self.a.max_hours} hours — stopping")
                break
            time.sleep(0.5)

    def teardown(self):
        # one stop is enough: a second TERM / HUP / Ctrl-C (sudo passing one on, a unit's stop) must not cut the putting back short
        for sig in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
            try:
                signal.signal(sig, signal.SIG_IGN)
            except (ValueError, OSError):
                pass
        if self.dnsmasq and self.dnsmasq.poll() is None:
            self.dnsmasq.terminate()
            try:
                self.dnsmasq.wait(10)
            except subprocess.TimeoutExpired:
                self.dnsmasq.kill()
        bad = []
        for what, cmd in reversed(self.undo):   # (each one tried, whatever the one before did)
            try:
                ok = subprocess.run(cmd, capture_output=True, timeout=30).returncode == 0
            except (OSError, subprocess.SubprocessError):
                ok = False
            if not ok:
                bad.append(f"{what} ({' '.join(cmd)})")
        if self.httpd:   # (after the putting back: a stuck download must not hold it up)
            t = threading.Thread(target=self.httpd.shutdown, daemon=True)
            t.start()
            t.join(5)
            self.httpd.server_close()
        if bad:
            self.say("error could not put back: " + "; ".join(bad))
        self.say("stopped")


def main():
    # ip, iptables, sysctl, nmcli: where systems keep them, whatever PATH sudo (or a service) gave this process
    os.environ["PATH"] = ":".join([os.environ.get("PATH", ""), "/usr/sbin", "/usr/bin", "/sbin", "/bin", "/run/current-system/sw/bin"]).strip(":")
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0], formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--mode", choices=["cable", "router"], required=True)
    p.add_argument("--iface", required=True, help="this computer's network port the server is reached through")
    p.add_argument("--files", required=True, help="the backend's packages.netboot (bzImage, initrd, ipxe.efi, undionly.kpxe, cmdline)")
    p.add_argument("--pubkey", required=True, help="this install's public key (goes onto the kernel command line)")
    p.add_argument("--run-dir", required=True, help="events, dnsmasq's lines, and the chain's booted / stop files")
    p.add_argument("--dnsmasq", default="dnsmasq")
    p.add_argument("--port", type=int, default=PORT)
    p.add_argument("--net", help="cable mode: the cable's network (default: the first free of " + ", ".join(CABLE_NETS) + ")")
    p.add_argument("--watch-pid", type=int, help="stop when this process (the install line) ends")
    p.add_argument("--max-hours", type=float, default=6)
    p.add_argument("--append", default="", help="more kernel arguments (the VM test: console=ttyS0, to read it on the serial line)")
    p.add_argument("--dry-run", action="store_true")
    a = p.parse_args()
    run = Run(a)
    if a.dry_run:
        run.setup()
        print(json.dumps({"addr": run.addr, "net": run.net,
                          "dnsmasq": dnsmasq_conf(a.mode, a.iface, run.addr, run.net, os.path.realpath(a.files), a.port,
                                                  os.path.join(a.run_dir, "leases"), upstream_resolv() if a.mode == "cable" else None),
                          "boot": boot_script(run.addr, a.port, run.cmdline, run.pubkey, a.append),
                          "rules": [rule_cmd("-I", r) for r in firewall_rules(a.mode, a.iface, run.net, a.port)]}, indent=1))
        return 0
    rc = 0
    try:
        # a TERM or HUP (the install line's unit stopped, the terminal closed, sudo passing a kill on) ends it the way the stop file
        # does: everything set on this computer is put back (teardown) — without this the port, the firewall and forwarding stay changed
        for sig in (signal.SIGTERM, signal.SIGHUP):
            signal.signal(sig, lambda *_: (_ for _ in ()).throw(KeyboardInterrupt()))
        run.setup()
        run.wait()
    except SystemExit as e:
        if isinstance(e.code, str):
            try:
                run.say(f"error {e.code}")
            except OSError:
                print(f"error {e.code}", flush=True)
            rc = 1
        else:
            rc = e.code or 0
    except KeyboardInterrupt:
        pass
    finally:
        try:
            run.teardown()
        except Exception as e:   # (still: every undo was tried)
            print(f"error teardown: {e}", flush=True)
            rc = 1
    return rc


if __name__ == "__main__":
    sys.exit(main())
