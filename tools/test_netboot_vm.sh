#!/usr/bin/env bash
# verify item 58: the LAN-cable and wifi install lines start the stick's installer over the network — the backend's
# packages.netboot, served by tools/netboot_serve.py. Real computers on virtual cables (NixOS VMs, KVM), the real installer:
#
#   cable   "your computer" (a NixOS VM, its firewall on, its internet through a second cable) runs netboot_serve.py as root
#           on its port to the server, as the install line does. The server: UEFI, its firmware's OWN network boot (no iPXE in
#           its network card — as on a real computer) → TFTP ipxe.efi → its built-in script → the boot script by HTTP → the
#           installer with this install's key. Then, over SSH with that key only: the key on its command line and nothing
#           else in (no empty password), nothing started (it erases nothing until it is told), the internet and DNS through
#           your computer (NAT). A second computer that starts from the network meanwhile is sent back to its own disk; after
#           "booted" so is everything that asks. When it stops: nothing of it left on your computer (address, rules, forwarding).
#   router  a router hands out the addresses (its own DHCP); your computer is only on its network and answers the network boot
#           next to it (proxy DHCP). A UEFI server (its firmware's own network boot → ipxe.efi → the built-in script, which
#           must take this computer's address from the proxy, not the router's) and a BIOS one; each found by its key only.
#   chain   the install line's own chain (tools/e2e_install_usb.sh, INSTALL_VIA=cable) on "your computer", as dash runs it: it
#           starts the boot server, a UEFI server with an empty disk starts from the network, the chain finds it by its key and
#           hands it what a stick carries (/sp and the credentials, into its memory) — the installer must take them and come to
#           its disk question (--disk ask: nothing is erased, no internet needed). Stopping the chain puts everything back.
#           (From the disk question on it is the stick's install: tools/test_usb_vm.sh.)
#
#   bash tools/test_netboot_vm.sh --flake <backend dir>     (needs nix and /dev/kvm; holds ~/.cache/sp-vm.lock; ~15 minutes,
#                                                             about 7 GB of memory while the server runs)
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
FLAKE=""
while [ $# -gt 0 ]; do case "$1" in
  --flake) FLAKE="${2:?--flake <backend dir>}"; shift 2;;
  *) echo "unknown argument: $1 (usage: --flake <backend dir>)" >&2; exit 2;;
esac; done
[ -n "$FLAKE" ] || { echo "--flake <backend dir> is required: the network installer (packages.netboot) is built from it" >&2; exit 2; }
FLAKE=$(cd "$FLAKE" && pwd)
[ -f "$FLAKE/flake.nix" ] && [ -f "$FLAKE/nixos/sp-netboot.nix" ] || { echo "$FLAKE has no nixos/sp-netboot.nix: a backend without the network installer" >&2; exit 2; }
[ -w /dev/kvm ] || { echo "/dev/kvm is not usable here: the VMs need it" >&2; exit 2; }
T=$(mktemp -d "$HOME/.cache/sp-netboot-vm.XXXXXX"); trap 'rm -rf "$T"' EXIT    # not /tmp: that is RAM here
mkdir -p "$T/tools" && cp "$HERE"/{netboot_serve.py,netboot_lib.sh,e2e_install_usb.sh,install_lib.sh,prompt_lib.sh,onion_lib.sh,net_lib.sh} "$T/tools/"
cat > "$T/test.nix" <<'EOF'
{ flake, tools }:
let
  serve = "${tools}/netboot_serve.py";
  backend = builtins.getFlake "path:${flake}";
  pkgs = backend.inputs.nixpkgs.legacyPackages.x86_64-linux;
  nb = backend.packages.x86_64-linux.netboot;
  qemu = "${pkgs.qemu_test}/bin/qemu-system-x86_64 -machine accel=kvm:tcg -cpu max";
  pxe = { name, mem, mac, uefi }:
    "${qemu} -name ${name} -m ${toString mem} -netdev vde,id=n0,sock=$QEMU_VDE_SOCKET_1 "
    + (if uefi then
        # the firmware's own UEFI network boot: no option ROM, as a real network card (iPXE comes from your computer)
        "-device virtio-net-pci,netdev=n0,mac=${mac},romfile= "
        + "-drive if=pflash,format=raw,unit=0,readonly=on,file=${pkgs.OVMF.firmware} "
        + "-drive if=pflash,format=raw,unit=1,readonly=on,file=${pkgs.OVMF.variables} "
      else "-device virtio-net-pci,netdev=n0,mac=${mac} ")
    + "-boot order=n";
  run = mode: "systemd-run --collect --unit nbs python3 ${serve} --mode ${mode} --iface eth1 --files ${nb} --pubkey /root/k.pub --run-dir /root/nb --dnsmasq ${nb}/dnsmasq --append console=ttyS0,115200";
  # the install line's chain as dash starts it for `./dash run install --over-cable eth1 --domain example.org --disk ask` (here as root:
  # no sudo; the network installer prebuilt — the same packages.netboot)
  chain = "systemd-run --collect --unit chain -p StandardOutput=file:/root/chain.log -p StandardError=file:/root/chain.log "
    + "--setenv=HOME=/root --setenv=PATH=/run/current-system/sw/bin --setenv=DOMAIN=example.org --setenv=TRANSPORT=https "
    + "--setenv=KEY=/root/ck --setenv=INSTALL_VIA=cable --setenv=NETBOOT_PORT=eth1 --setenv=NETBOOT=${nb} --setenv=TARGET_DISK=ask "
    + "--setenv=SP_SUDO= --setenv=SP_CACHE=/root/cc --setenv=SP_NB_APPEND=console=ttyS0,115200 bash ${tools}/e2e_install_usb.sh";
in pkgs.testers.runNixOSTest {
  name = "sp-netboot";
  globalTimeout = 1800;    # a server VM that keeps retrying its boot must not hold ~/.cache/sp-vm.lock for the driver's default hour
  nodes = {
    laptop = { pkgs, ... }: {
      virtualisation.vlans = [ 1 2 ];          # eth1: the cable to the server (or the home network); eth2: its internet
      virtualisation.memorySize = 1024;
      networking.interfaces.eth1.ipv4.addresses = pkgs.lib.mkForce [ { address = "192.168.1.2"; prefixLength = 24; } ];
      networking.interfaces.eth2.ipv4.addresses = pkgs.lib.mkForce [ { address = "192.168.2.2"; prefixLength = 24; } ];
      networking.defaultGateway = { address = "192.168.2.3"; interface = "eth2"; };   # the "internet" node
      networking.nameservers = [ "192.168.2.3" ];
      networking.firewall.enable = true;        # netboot_serve must open what it needs itself
      environment.systemPackages = [ pkgs.python3 pkgs.iptables pkgs.openssh pkgs.jq pkgs.curl pkgs.gnutar pkgs.util-linux ];
    };
    router = { pkgs, ... }: {                    # the home router: its DHCP is switched on for the router test only
      virtualisation.vlans = [ 1 ];
      networking.interfaces.eth1.ipv4.addresses = pkgs.lib.mkForce [ { address = "192.168.1.1"; prefixLength = 24; } ];
      networking.firewall.enable = false;
      systemd.services.home-dhcp = {
        serviceConfig.ExecStart = "${pkgs.dnsmasq}/bin/dnsmasq -k --port=0 --interface=eth1 --bind-interfaces --dhcp-range=192.168.1.100,192.168.1.150,255.255.255.0,1h --dhcp-option=option:router,192.168.1.1 --dhcp-leasefile=/run/home-dhcp.leases --log-dhcp --log-facility=-";
      };
    };
    internet = { pkgs, ... }: {
      virtualisation.vlans = [ 2 ];
      networking.interfaces.eth1.ipv4.addresses = pkgs.lib.mkForce [ { address = "192.168.2.3"; prefixLength = 24; } ];
      networking.firewall.enable = false;
      systemd.services.web = {
        wantedBy = [ "multi-user.target" ];
        script = "mkdir -p /srv && echo hello-from-the-internet > /srv/index.html && cd /srv && exec ${pkgs.python3}/bin/python3 -m http.server 80";
      };
      systemd.services.dns = {
        wantedBy = [ "multi-user.target" ];
        serviceConfig.ExecStart = "${pkgs.dnsmasq}/bin/dnsmasq -k --no-resolv --address=/example.internet/192.168.2.3 --log-facility=-";
      };
    };
  };
  testScript = ''
    import os, re, shlex
    def ev(pat, timeout=600):
        try:
            return laptop.wait_until_succeeds(f"grep -m1 -E {shlex.quote(pat)} /root/nb/events", timeout=timeout).strip()
        except Exception:
            print(laptop.execute("echo '--- dnsmasq:'; tail -n 100 /root/nb/dnsmasq.log; echo '--- events:'; cat /root/nb/events")[1])
            raise
    def on_server(ip, cmd, ok=True):
        c = f"ssh -i /root/k -o IdentitiesOnly=yes -o BatchMode=yes -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o ConnectTimeout=5 root@{ip} {shlex.quote(cmd)}"
        return laptop.succeed(c) if ok else laptop.fail(c)
    # this computer's firewall rules (every table), IP forwarding and the port's addresses: the same before and after a run
    FW = "for t in filter nat mangle raw; do echo \"== $t\"; iptables -w -t $t -S; done; cat /proc/sys/net/ipv4/ip_forward; ip -4 -o addr show dev eth1"
    def ip_of(line):
        m = re.search(r"ip=(\S+)", line)
        assert m, line
        return m.group(1)
    def stopped():
        laptop.succeed("touch /root/nb/stop")
        laptop.wait_until_succeeds("grep -qx stopped /root/nb/events", timeout=60)
        laptop.wait_until_fails("systemctl is-active --quiet nbs", timeout=30)
        laptop.fail("grep -q '^error' /root/nb/events")

    start_all()
    laptop.wait_for_unit("multi-user.target"); internet.wait_for_unit("web.service"); internet.wait_for_unit("dns.service")
    laptop.succeed("ssh-keygen -q -t ed25519 -N ''' -f /root/k && mkdir -p /root/nb && touch /root/nb/events")
    pub = laptop.succeed("cat /root/k.pub").strip()

    with subtest("cable: your computer is the server's DHCP, DNS and way out; UEFI network boot of the installer"):
        before = laptop.succeed(FW)
        laptop.succeed("${run "cable"}")
        print(ev("^ready "))
        server = create_machine('${pxe { name = "server"; mem = 4096; mac = "52:54:00:12:01:51"; uefi = true; }}', name="server")
        server.start()
        print(ev("^tftp .*file=ipxe.efi", 300))
        loaded = ev("^loaded ", 900)
        print(loaded)
        ip = ip_of(loaded)
        assert ip.startswith("192.168.100."), loaded
        laptop.wait_until_succeeds(f"ssh -i /root/k -o IdentitiesOnly=yes -o BatchMode=yes -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o ConnectTimeout=5 root@{ip} test -e /iso/sp/authorized_keys", timeout=600)
        # the key on its command line, and only that key gets in
        assert pub == on_server(ip, "cat /iso/sp/authorized_keys").strip()
        assert pub == on_server(ip, "cat /root/.ssh/authorized_keys").strip()
        on_server(ip, "grep -q ' sp.key=' /proc/cmdline")
        laptop.fail(f"ssh -o BatchMode=yes -o PubkeyAuthentication=no -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o ConnectTimeout=5 root@{ip} true")
        # it waits: nothing started, nothing erased
        on_server(ip, "! systemctl is-active --quiet sp-autoinstall && test ! -e /iso/sp/domain && test -L /iso/selfprivacy-config && test -f /iso/selfprivacy-config/installer/sp-install.sh")
        on_server(ip, "systemctl is-active --quiet NetworkManager")
        # the internet and DNS through your computer
        assert "hello-from-the-internet" in on_server(ip, "curl -s --max-time 10 http://192.168.2.3/")
        assert "192.168.2.3" in on_server(ip, "getent hosts example.internet")
        # a second computer that starts from the network meanwhile: back to its own disk
        other = create_machine('${pxe { name = "other"; mem = 512; mac = "52:54:00:12:01:61"; uefi = false; }}', name="other")
        other.start()
        print(ev("^other ", 300))
        other.crash()
        # the chain found the installer: from now on every computer that asks starts from its own disk
        laptop.succeed("touch /root/nb/booted")
        assert "already started" in on_server(ip, "curl -s --max-time 10 http://192.168.100.1:8079/boot.ipxe")
        on_server(ip, "curl -s -o /dev/null -w '%{http_code}' --max-time 10 http://192.168.100.1:8079/initrd | grep -qx 404")
        stopped()
        server.crash()
        after = laptop.succeed(FW)
        assert before == after, f"left behind:\n{before}\n---\n{after}"

    router.succeed("systemctl start home-dhcp")
    def router_run(name, start, first):
        # your router hands out the addresses; this computer answers only the network boot, next to it
        laptop.succeed("rm -rf /root/nb && mkdir -p /root/nb && touch /root/nb/events")
        before = laptop.succeed(FW)
        laptop.succeed("${run "router"}")
        print(ev("^ready .*mode=router"))
        m = create_machine(start, name=name)
        m.start()
        print(ev(first, 300))
        loaded = ev("^loaded ", 900)
        print(loaded)
        ip = ip_of(loaded)
        assert re.match(r"192\.168\.1\.1[0-5][0-9]$", ip), loaded     # an address from the router
        laptop.wait_until_succeeds(f"ssh -i /root/k -o IdentitiesOnly=yes -o BatchMode=yes -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o ConnectTimeout=5 root@{ip} test -e /iso/sp/authorized_keys", timeout=600)
        assert pub == on_server(ip, "cat /root/.ssh/authorized_keys").strip()
        on_server(ip, "grep -q ' sp.key=' /proc/cmdline && ! systemctl is-active --quiet sp-autoinstall")
        print(laptop.succeed("cat /root/nb/events"))
        stopped()
        m.crash()
        after = laptop.succeed(FW)
        assert before == after, f"left behind:\n{before}\n---\n{after}"

    with subtest("router + UEFI: the firmware's own network boot finds this computer through the proxy, then iPXE's script does"):
        # (the way a real computer goes: its firmware → ipxe.efi from this computer → the built-in script → proxydhcp/next-server)
        router_run("server2", '${pxe { name = "server2"; mem = 4096; mac = "52:54:00:12:01:52"; uefi = true; }}', "^tftp .*file=ipxe.efi")

    with subtest("router + BIOS: the installer through a BIOS (the kernel and its initrd below 4 GB)"):
        # (QEMU's network card carries iPXE itself: it gets the boot script's address from the proxy at once)
        router_run("server3", '${pxe { name = "server3"; mem = 4096; mac = "52:54:00:12:01:53"; uefi = false; }}', "^http .*file=boot.ipxe")
    with subtest("chain: the install line over a cable — the chain starts the server over the network and hands it what a stick carries"):
        router.succeed("systemctl stop home-dhcp")   # (a cable: only this computer gives out addresses on it)
        laptop.succeed("rm -rf /root/cc /root/ck /root/ck.pub /root/chain.log && mkdir -p /root/cc && ssh-keygen -q -t ed25519 -N ''' -C sp-chain-test -f /root/ck")
        before = laptop.succeed(FW)
        laptop.succeed("${chain}")
        def log(pat, timeout):
            try:
                return laptop.wait_until_succeeds(f"grep -m1 -E {shlex.quote(pat)} /root/chain.log", timeout=timeout).strip()
            except Exception:
                print(laptop.execute("echo '--- the chain:'; cat /root/chain.log; echo '--- its boot server:'; cat /root/cc/netboot-run.*/events")[1])
                raise
        print(log("starts the server over the network", 120))
        disk = os.path.join(os.environ.get("TMPDIR", "/tmp"), "sp-chain-disk.img")   # (the driver's own folder)
        with open(disk, "wb") as f:
            f.truncate(20 << 30)   # (sparse: 20 GB, more than the 16 GB SelfPrivacy needs)
        server4 = create_machine('${pxe { name = "server4"; mem = 4096; mac = "52:54:00:12:01:54"; uefi = true; }}' + f" -drive file={disk},format=raw,if=virtio", name="server4")
        server4.start()
        try:   # (a server made here is not the driver's to stop: it would hold the test open until its global timeout)
            got = log("the server loaded the installer", 900)
            print(got)
            m = re.search(r"installer: (\S+) \(MAC (\S+)\)", got)
            assert m and m.group(1).startswith("192.168.100.") and m.group(2) == "52:54:00:12:01:54", got
            ip = m.group(1)
            print(log("4\\. the server.s disk", 600))
            ck = f"ssh -i /root/ck -o IdentitiesOnly=yes -o BatchMode=yes -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o ConnectTimeout=5 root@{ip} "
            laptop.wait_until_succeeds(ck + "'sp-install status | grep -qx state=choose'", timeout=300)
            # what a stick carries, now in the installer's /iso/sp: the domain, the disk rule, the key the credentials are for — and the
            # credentials themselves (never printed here), for that key, root only
            assert laptop.succeed(ck + "cat /iso/sp/domain").strip() == "example.org"
            assert laptop.succeed(ck + "cat /iso/sp/disk").strip() == "ask"
            assert laptop.succeed(ck + "cat /iso/sp/authorized_keys") == laptop.succeed("cat /root/ck.pub")
            laptop.succeed(ck + "'head -1 /iso/sp/block | grep -qx SP-SECRETS-V1 && grep -q ^API_TOKEN= /iso/sp/block && test $(stat -c %a /iso/sp/block) = 600'")
            laptop.fail(ck + "'grep -qi stick /run/sp-install/detail'")   # (its words: the installer, not a stick)
            # the chain stopped (as when dash is stopped): the boot server ends and puts everything back
            laptop.succeed("systemctl stop chain")
            try:
                laptop.wait_until_succeeds("grep -qx stopped /root/cc/netboot-run.*/events", timeout=60)
            except Exception:
                print(laptop.execute("ls -la /root/cc /root/cc/netboot-run.*; for f in /root/cc/netboot-run.*/events /root/cc/netboot-run.*/out; do echo --- $f; cat $f; done; "
                                     "echo '--- the chain:'; tail -n 40 /root/chain.log; journalctl -u chain --no-pager | tail -n 30; pgrep -af 'netboot_serve|dnsmasq'")[1])
                raise
            laptop.fail("grep -q '^error' /root/cc/netboot-run.*/events")
            after = laptop.succeed(FW)
            assert before == after, f"left behind:\n{before}\n---\n{after}"
            print(laptop.succeed("cat /root/chain.log"))
        finally:
            server4.crash()
    print(laptop.succeed("cat /root/nb/events"))
  '';
}
EOF
echo "NixOS VMs (the backend's nixpkgs): your computer, a router, the internet; servers that start from the network:"
echo "cable + UEFI, router + UEFI, router + BIOS, then the install line's chain over a cable — the backend's packages.netboot ..."
# one VM test at a time (~/.cache/sp-vm.lock, which ./dash record holds too), and never next to a VirtualBox VM: a KVM guest
# beside one dies ("KVM: entry failed") — so inside the lock it waits for VirtualBox to have none running (2 hours at most)
exec 9>"$HOME/.cache/sp-vm.lock"
echo "waiting for ~/.cache/sp-vm.lock (another VM test or recording) ..."; flock 9
for i in $(seq 1 720); do
  command -v VBoxManage >/dev/null && [ -n "$(VBoxManage list runningvms 2>/dev/null)" ] || break
  [ "$i" -gt 1 ] || echo "a VirtualBox VM runs — waiting for it to end ..."
  [ "$i" -lt 720 ] || { echo "a VirtualBox VM still runs after 2 hours — not started" >&2; exit 2; }
  sleep 10
done
# (in a scope of its own, memory capped — a scope is not ended with this script, so a stop of this script is passed on to it)
systemd-run --user --scope -q -p MemoryMax=10G -p MemorySwapMax=0 \
  nix build --no-link -L --max-jobs 2 --impure --expr \
  "let t = import $T/test.nix; in t { flake = \"$FLAKE\"; tools = builtins.path { path = $T/tools; name = \"sp-tools\"; }; }" &
B=$!
trap 'kill "$B" 2>/dev/null; wait "$B" 2>/dev/null; rm -rf "$T"; exit 143' TERM INT
wait "$B"
