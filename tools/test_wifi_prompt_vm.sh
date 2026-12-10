#!/usr/bin/env bash
# req 213: the wifi in a new house — the backend's nixos/sp-wifi-prompt.nix (+ its sp-wifi-prompt.sh), as the installed system has
# it, in a real NixOS (a VM on the nixpkgs the server is built from: the backend flake's lock) with simulated wifi: the kernel's
# mac80211_hwsim radios, one of them an access point in a network namespace of its own (so the server really goes over the air to
# it) with three wifis — "Cafe-Corner" and "Neighbours" (WPA2) and a hidden "Back-Room" —, DHCP, and a stand-in for "the internet"
# (a port that answers, where the server's check looks). The VM's own network card is a cable into a router without internet.
# The server knows one wifi, "Old-Home", from its install; it is not in range. What must happen:
#   - no internet: no prompt before the set time, then the prompt on the screen (tty1, in place of the login text): the cable and the
#     saved wifi in words, the wifis in range by number, hidden ones not listed;
#   - a wrong password: said so at its first try (not after minutes), nothing saved; what is typed shows nowhere (screen, journal);
#     a number typed slowly (across the prompt's 5-second look) still counts; what the prompt does is in the journal, not on the screen;
#   - the right password (with spaces in it): joined, online, the prompt closes by itself and the login text comes back; the wifi is
#     saved for root only;
#   - the wifi gone: the prompt again; the wifi back: the server rejoins by itself and the prompt closes without a key pressed;
#   - a restart: the saved wifi joined by itself, no prompt;
#   - "0" (a wifi not in the list): the hidden one by its name; an older saved connection of that wifi (an old password) removed;
#   - no wifi device at all: the prompt says so and asks for a cable.
#   bash tools/test_wifi_prompt_vm.sh --flake <backend dir>        (needs nix and /dev/kvm; a few minutes)
set -euo pipefail
FLAKE=""
while [ $# -gt 0 ]; do case "$1" in
  --flake) FLAKE="${2:?--flake <backend dir>}"; shift 2;;
  *) echo "unknown argument: $1 (usage: --flake <backend dir>)" >&2; exit 2;;
esac; done
[ -n "$FLAKE" ] || { echo "--flake <backend dir> is required: the module and the server's nixpkgs (its flake.lock) are read from it" >&2; exit 2; }
FLAKE=$(cd "$FLAKE" && pwd)
[ -f "$FLAKE/flake.lock" ] && [ -f "$FLAKE/nixos/sp-wifi-prompt.nix" ] && [ -f "$FLAKE/nixos/sp-wifi-prompt.sh" ] \
  || { echo "no flake.lock, nixos/sp-wifi-prompt.nix and nixos/sp-wifi-prompt.sh in $FLAKE" >&2; exit 2; }
[ -w /dev/kvm ] || { echo "/dev/kvm is not usable here: the VM needs it" >&2; exit 2; }
REV=$(python3 -c '
import json, sys; l = json.load(open(sys.argv[1])); n = l["nodes"]; k = n[l["root"]]["inputs"]["nixpkgs"]
k = k if isinstance(k, str) else k[0]; L = n[k]["locked"]
assert L["type"] == "github" and L["owner"] == "NixOS" and L["repo"] == "nixpkgs", L
print(L["rev"])' "$FLAKE/flake.lock")
T=$(mktemp -d "$HOME/.cache/sp-wifi-vm.XXXXXX"); trap 'rm -rf "$T"' EXIT    # not /tmp: that is RAM here
mkdir "$T/m"; cp "$FLAKE/nixos/sp-wifi-prompt.nix" "$FLAKE/nixos/sp-wifi-prompt.sh" "$T/m/"
cat > "$T/test.nix" <<'EOF'
{ rev, module }:
let
  pkgs = (builtins.getFlake "github:NixOS/nixpkgs/${rev}").legacyPackages.x86_64-linux;
  lib = pkgs.lib;
  # three wifis on the first radio, bridged: one network, one DHCP server, one "internet"
  hostapdConf = pkgs.writeText "hostapd.conf" ''
    interface=wlan0
    driver=nl80211
    hw_mode=g
    channel=6
    bridge=br-ap
    ssid=Cafe-Corner
    wpa=2
    wpa_key_mgmt=WPA-PSK
    rsn_pairwise=CCMP
    wpa_passphrase=correct horse 42
    bss=wlan0_1
    bridge=br-ap
    ssid=Neighbours
    wpa=2
    wpa_key_mgmt=WPA-PSK
    rsn_pairwise=CCMP
    wpa_passphrase=not-yours-123
    bss=wlan0_2
    bridge=br-ap
    ssid=Back-Room
    ignore_broadcast_ssid=1
    wpa=2
    wpa_key_mgmt=WPA-PSK
    rsn_pairwise=CCMP
    wpa_passphrase=hidden-room-77
  '';
  inAp = "${pkgs.iproute2}/bin/ip netns exec ap";
in pkgs.testers.runNixOSTest {
  name = "sp-wifi-prompt";
  nodes.server = { pkgs, ... }: {
    imports = [ "${module}/sp-wifi-prompt.nix" ];
    boot.consoleLogLevel = lib.mkForce 3;       # (the test's own level, 7, would print the kernel's wifi messages into the prompt)
    spWifiPrompt.offlineSeconds = 45;
    spWifiPrompt.checkAddress = "192.168.77.1:443";
    virtualisation.memorySize = 1024;
    virtualisation.vlans = [ ];                 # eth0 only (QEMU's user network): a cable with a route but no internet
    boot.kernelModules = [ "mac80211_hwsim" ];  # two radios: wlan0 the access point's, wlan1 the server's
    networking.networkmanager.enable = true;
    networking.networkmanager.unmanaged = [ "wlan0" ];
    networking.wireless.enable = lib.mkOverride 0 true;   # (qemu-vm.nix switches wifi off in a VM; NetworkManager needs it)
    environment.systemPackages = [ pkgs.iw ];
    # the stick's wifi, as the installer writes it — from the old house, not in range here
    environment.etc."NetworkManager/system-connections/selfprivacy-wifi.nmconnection" = {
      mode = "0600";
      text = ''
        [connection]
        id=selfprivacy-wifi
        type=wifi
        autoconnect=true
        [wifi]
        mode=infrastructure
        ssid=Old-Home
        [wifi-security]
        key-mgmt=wpa-psk
        psk=<made-up>
        [ipv4]
        method=auto
        [ipv6]
        method=auto
      '';
    };
    # the access point's side: its radio moved into the network namespace "ap"
    systemd.services.test-ap-netns = {
      wantedBy = [ "multi-user.target" ];
      wants = [ "sys-subsystem-net-devices-wlan0.device" ];
      after = [ "sys-subsystem-net-devices-wlan0.device" ];
      before = [ "NetworkManager.service" ];
      serviceConfig = { Type = "oneshot"; RemainAfterExit = true; };
      path = [ pkgs.iproute2 pkgs.iw ];
      script = ''
        ip netns add ap
        iw phy "$(basename "$(readlink -f /sys/class/net/wlan0/phy80211)")" set netns name ap
        ip netns exec ap ip link set lo up
        ip netns exec ap ip link add br-ap type bridge
        ip netns exec ap ip addr add 192.168.77.1/24 dev br-ap
        ip netns exec ap ip link set br-ap up
      '';
    };
    systemd.services.test-ap = {
      wantedBy = [ "multi-user.target" ];
      requires = [ "test-ap-netns.service" ];
      after = [ "test-ap-netns.service" ];
      serviceConfig.ExecStart = "${inAp} ${pkgs.hostapd}/bin/hostapd ${hostapdConf}";
    };
    systemd.services.test-ap-dhcp = {
      wantedBy = [ "multi-user.target" ];
      requires = [ "test-ap-netns.service" ];
      after = [ "test-ap-netns.service" ];
      serviceConfig.ExecStart = "${inAp} ${pkgs.dnsmasq}/bin/dnsmasq --no-daemon --conf-file=/dev/null --user=root --port=0 "
        + "--interface=br-ap --bind-interfaces --dhcp-range=192.168.77.50,192.168.77.150,12h "
        + "--dhcp-option=option:router,192.168.77.1 --dhcp-leasefile=/run/test-ap.leases";
    };
    systemd.services.test-internet = {
      wantedBy = [ "multi-user.target" ];
      requires = [ "test-ap-netns.service" ];
      after = [ "test-ap-netns.service" ];
      serviceConfig.ExecStart = "${inAp} ${pkgs.socat}/bin/socat TCP-LISTEN:443,bind=192.168.77.1,reuseaddr,fork /dev/null";
    };
  };
  testScript = ''
    import re, time

    def flat():
        return server.get_tty_text("1").replace("\n", "")

    def wait_screen(words, timeout=120):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            s = flat()
            if words in s:
                return s
            time.sleep(1)
        raise Exception(f"not on the screen within {timeout}s: {words!r}; the screen: {server.get_tty_text('1')}")

    def number_of(name, s):
        m = re.search(r"(\d+)\s+" + re.escape(name) + r"\s", s)
        assert m, f"{name} not in the list: {s}"
        return m.group(1)

    def prompt_inactive():
        server.wait_until_fails("systemctl is-active --quiet selfprivacy-wifi-prompt.service", timeout=60)

    def wifis():
        return server.succeed("nmcli -t -f NAME,TYPE connection show | sed -n 's/:802-11-wireless$//p'").split("\n")

    server.wait_for_unit("multi-user.target")
    server.wait_for_unit("test-ap.service")
    server.wait_for_unit("selfprivacy-online-watch.service")

    with subtest("no internet: no prompt before the set time, then the prompt on the screen"):
        server.wait_until_succeeds("journalctl -b -u selfprivacy-online-watch | grep -q 'no internet'", timeout=60)
        server.fail("systemctl is-active --quiet selfprivacy-wifi-prompt.service")
        s = wait_screen("Number (Enter alone: look for wifis again):", timeout=150)
        print("the prompt:\n" + server.get_tty_text("1"))
        assert "SelfPrivacy has no internet." in s, s
        assert "Cable: plugged in, but no internet through it" in s, s
        assert 'wifi "Old-Home": not found' in s, s
        assert "Cafe-Corner" in s and "Neighbours" in s, s
        assert "Back-Room" not in s, s
        assert "0  a wifi not in this list" in s, s
        server.succeed("systemctl is-active --quiet selfprivacy-wifi-prompt.service")
        server.fail("systemctl is-active --quiet getty@tty1.service")
        print("the prompt came after the set time: the cable, the old wifi and the wifis in range in words")

    with subtest("a wrong password: said so, nothing saved, nothing shown"):
        server.send_chars(number_of("Cafe-Corner", s) + "\n")
        wait_screen('Password of wifi "Cafe-Corner"', timeout=30)
        server.send_chars("wrong password 1\n")
        t0 = time.monotonic()
        s = wait_screen('That password did not work for "Cafe-Corner".', timeout=75)   # at its first try, not after minutes
        print(f"(the wrong password refused after {time.monotonic() - t0:.0f}s)")
        assert "wrong password" not in s, s
        assert "Cafe-Corner" not in wifis(), wifis()
        server.fail("journalctl -b | grep -q 'wrong password'")
        server.fail("ls /etc/NetworkManager/system-connections/ | grep -v 'nmconnection$' | grep -q .")   # no half-written file left
        print("a wrong password: said so; nothing saved; not on the screen, not in the journal")

    with subtest("a number typed slowly, then the right one: joined, online, the prompt closes"):
        server.send_chars(number_of("Cafe-Corner", s))
        time.sleep(8)                                    # longer than the prompt's 5-second look at the network
        server.send_chars("\n")
        wait_screen('Password of wifi "Cafe-Corner"', timeout=30)
        server.send_chars("correct horse 42\n")
        s = wait_screen('Online by wifi "Cafe-Corner".', timeout=150)
        assert 'Connected to "Cafe-Corner".' in s, s
        assert "correct horse" not in s, s
        prompt_inactive()
        server.wait_for_unit("getty@tty1.service")
        server.wait_until_tty_matches("1", "login: ", timeout=60)
        assert "Cafe-Corner" in wifis(), wifis()
        f = server.succeed("grep -l '^ssid=Cafe-Corner$' /etc/NetworkManager/system-connections/*.nmconnection").strip()
        assert server.succeed(f"stat -c '%a %U' '{f}'").strip() == "600 root"
        saved = server.succeed("nmcli -s -g 802-11-wireless-security.psk connection show Cafe-Corner").rstrip("\n")
        assert saved == "correct horse 42", saved
        assert server.succeed("nmcli -g connection.autoconnect connection show Cafe-Corner").strip() == "yes"
        jl = server.succeed("journalctl -b -u selfprivacy-wifi-prompt.service --no-pager")
        assert 'joined "Cafe-Corner"; saved' in jl and 'could not join "Cafe-Corner"' in jl, jl
        assert "joining the wifi" not in flat() and "could not join" not in flat()
        server.fail("journalctl -b | grep -q 'correct horse'")
        server.fail("ls /etc/NetworkManager/system-connections/ | grep -v 'nmconnection$' | grep -q .")
        print("the right password (spaces in it): joined, online; the prompt closed by itself, the login text back; saved for root only")

    with subtest("the wifi gone: the prompt again; back: rejoined by itself, the prompt closes without a key"):
        server.succeed("systemctl stop test-ap.service")
        s = wait_screen("Number (Enter alone: look for wifis again):", timeout=150)
        assert 'wifi "Cafe-Corner": not found' in s, s
        server.succeed("systemctl start test-ap.service")
        wait_screen('Online by wifi "Cafe-Corner".', timeout=200)
        prompt_inactive()
        server.wait_until_tty_matches("1", "login: ", timeout=60)
        print("the wifi gone: the prompt came; the wifi back: the server rejoined it by itself and the prompt closed")

    with subtest("a restart: the saved wifi joined by itself, no prompt"):
        server.shutdown()
        server.start()
        server.wait_for_unit("multi-user.target")
        server.wait_until_succeeds("SP_WIFI_CHECK=192.168.77.1:443 bash ${module}/sp-wifi-prompt.sh online", timeout=120)
        time.sleep(60)                                   # past the set time
        server.fail("systemctl is-active --quiet selfprivacy-wifi-prompt.service")
        out = server.succeed("journalctl -b -u selfprivacy-wifi-prompt.service --no-pager")
        assert "the wifi prompt is on the screen" not in out, out
        print("restarted: on the saved wifi by itself, no prompt")

    with subtest("0: a hidden wifi by its name; its older saved connection removed"):
        server.succeed("nmcli connection add type wifi con-name old-back-room ssid Back-Room 802-11-wireless.hidden yes "
                       + "wifi-sec.key-mgmt wpa-psk wifi-sec.psk old-password-1 connection.autoconnect no")
        server.succeed("nmcli connection delete Cafe-Corner")
        s = wait_screen("Number (Enter alone: look for wifis again):", timeout=150)
        server.send_chars("0\n")
        wait_screen("Name of the wifi, exactly as your router shows it", timeout=30)
        server.send_chars("Back-Room\n")
        wait_screen('Password of wifi "Back-Room"', timeout=30)
        server.send_chars("hidden-room-77\n")
        wait_screen('Online by wifi "Back-Room".', timeout=150)
        prompt_inactive()
        names = wifis()
        assert "Back-Room" in names and "old-back-room" not in names, names
        print("0: the hidden wifi joined by its name; its older saved connection removed")

    with subtest("no wifi device: the prompt says so and asks for a cable"):
        server.succeed("systemctl stop test-ap.service test-ap-dhcp.service test-internet.service; rmmod mac80211_hwsim")
        s = wait_screen("This computer shows no wifi", timeout=150)
        assert "plug in a cable" in s, s
        print("no wifi device: the prompt asks for a cable")

    print("all checks passed")
  '';
}
EOF
echo "a NixOS VM with the backend's nixos/sp-wifi-prompt.nix (nixpkgs ${REV:0:12}, the server's) and simulated wifi (three wifis, one"
echo "hidden; a cable without internet): the prompt after the set time, a wrong and a right password, the wifi gone and back, a restart,"
echo "a hidden wifi by its name, no wifi device ..."
EXPR="let t = import $T/test.nix; in t { rev = \"$REV\"; module = builtins.path { path = $T/m; name = \"sp-wifi-prompt\"; }; }"
if nix build --no-link -L --impure --expr "$EXPR" > "$T/vm.log" 2>&1; then
  # the same module on the same nixpkgs passed before: Nix answers from its store without running the VM again — its log then is
  # that run's, kept by Nix
  grep -q "all checks passed" "$T/vm.log" || nix log --impure --expr "$EXPR" > "$T/vm.log" 2>&1 || true
  grep -E "the prompt came after|a wrong password:|the right password|the wifi gone:|restarted:|0: the hidden|no wifi device:|all checks passed" "$T/vm.log" \
    | sed -E 's/^.*(the prompt came after|a wrong password:|the right password|the wifi gone:|restarted:|0: the hidden|no wifi device:|all checks passed)/\1/' | sed 's/^/   /'
  grep -q "all checks passed" "$T/vm.log" || { echo "PROBLEMS: the VM test passed, but its log does not say so"; exit 1; }
  echo "all good: without internet the server's screen asks for a wifi, joins it, keeps it — and gets out of the way when it is online"
else
  tail -60 "$T/vm.log"; echo "PROBLEMS: the VM test failed (its log is above)"; exit 1
fi
