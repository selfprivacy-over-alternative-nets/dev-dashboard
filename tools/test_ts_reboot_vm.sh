#!/usr/bin/env bash
# req 203: the Tailscale route's service is part of the installed system — the backend's nixos/sp-tailscale.nix — and starts
# whenever the server starts. A real NixOS (a VM on the nixpkgs the server is built from: the backend flake's lock) with that
# module: without the route's file it runs nothing (a server on another route); the step's commands switch it on; it stays
# on through a rebuild of the system; it comes back by itself after a restart and after the power was cut (the button held);
# with the file gone it stays off. Each time tailscaled must answer on the socket the step uses. No tailnet, key or internet:
# that the server rejoins with the identity in its state file is Tailscale's part.
#   bash tools/test_ts_reboot_vm.sh --flake <backend dir>        (needs nix and /dev/kvm; a few minutes)
set -euo pipefail
FLAKE=""
while [ $# -gt 0 ]; do case "$1" in
  --flake) FLAKE="${2:?--flake <backend dir>}"; shift 2;;
  *) echo "unknown argument: $1 (usage: --flake <backend dir>)" >&2; exit 2;;
esac; done
[ -n "$FLAKE" ] || { echo "--flake <backend dir> is required: the module and the server's nixpkgs (its flake.lock) are read from it" >&2; exit 2; }
FLAKE=$(cd "$FLAKE" && pwd)
[ -f "$FLAKE/flake.lock" ] && [ -f "$FLAKE/nixos/sp-tailscale.nix" ] || { echo "no flake.lock and nixos/sp-tailscale.nix in $FLAKE" >&2; exit 2; }
[ -w /dev/kvm ] || { echo "/dev/kvm is not usable here: the VM needs it" >&2; exit 2; }
REV=$(python3 -c '
import json, sys; l = json.load(open(sys.argv[1])); n = l["nodes"]; k = n[l["root"]]["inputs"]["nixpkgs"]
k = k if isinstance(k, str) else k[0]; L = n[k]["locked"]
assert L["type"] == "github" and L["owner"] == "NixOS" and L["repo"] == "nixpkgs", L
print(L["rev"])' "$FLAKE/flake.lock")
T=$(mktemp -d "$HOME/.cache/sp-ts-reboot.XXXXXX"); trap 'rm -rf "$T"' EXIT    # not /tmp: that is RAM here
cp "$FLAKE/nixos/sp-tailscale.nix" "$T/sp-tailscale.nix"
cat > "$T/test.nix" <<'EOF'
{ rev, module }:
let
  pkgs = (builtins.getFlake "github:NixOS/nixpkgs/${rev}").legacyPackages.x86_64-linux;
  sock = "/run/tailscale/tailscaled.sock";
  unit = "selfprivacy-tailscaled.service";
  up = ''
    server.wait_for_unit("${unit}")
    server.wait_until_succeeds("tailscale --socket=${sock} status --json | jq -e '.BackendState | strings'", timeout=60)
  '';
  off = ''
    server.wait_for_unit("multi-user.target")
    server.fail("systemctl is-active --quiet ${unit}")
    server.succeed("systemctl show -p ConditionResult --value ${unit} | grep -qx no")
  '';
in pkgs.testers.runNixOSTest {
  name = "sp-tailscale-starts-with-the-server";
  nodes.server = { pkgs, ... }: {
    imports = [ module ];                     # the backend's nixos/sp-tailscale.nix, as the installed system has it
    environment.systemPackages = [ pkgs.jq ];
    virtualisation.memorySize = 1024;
    system.switch.enable = true;              # a test VM leaves switch-to-configuration out; a server has it (every rebuild uses it)
  };
  testScript = ''
    # a server on another route: the service is there, but runs nothing
    ${off}
    # the step (tools/add-cloudflare.sh --method tailscale) switches the route on, then starts it
    server.succeed("systemctl cat ${unit} >/dev/null")
    server.succeed("mkdir -p /etc/selfprivacy && echo 'the Tailscale route' > /etc/selfprivacy/tailscale && systemctl start ${unit}")
    ${up}
    server.succeed("test -d /var/lib/tailscale && test -s /var/lib/tailscale/tailscaled.state")
    # a rebuild of the server's system: it keeps running
    server.succeed("/run/current-system/bin/switch-to-configuration test")
    server.succeed("systemctl is-active --quiet ${unit}")
    # restarted
    server.succeed("sync")
    server.shutdown()
    server.start()
    ${up}
    # switched off hard — the power button held — and on again
    server.succeed("sync")
    server.crash()
    server.start()
    ${up}
    print(server.succeed("systemctl status ${unit} --no-pager | head -4"))
    # the route's file gone: after a restart it stays off
    server.succeed("rm /etc/selfprivacy/tailscale && sync")
    server.shutdown()
    server.start()
    ${off}
  '';
}
EOF
echo "a NixOS VM with the backend's nixos/sp-tailscale.nix (nixpkgs ${REV:0:12}, the server's): off without the route's file; switched on;"
echo "a rebuild; restarted; switched off hard; started; the file gone, restarted ..."
EXPR="import $T/test.nix { rev = \"$REV\"; module = $T/sp-tailscale.nix; }"
if nix build --no-link -L --impure --expr "$EXPR" > "$T/vm.log" 2>&1; then
  # the same module on the same nixpkgs passed before: Nix answers from its store without running the VM again — its log then
  # is that run's, kept by Nix
  grep -q "finished: waiting for unit selfprivacy-tailscaled.service" "$T/vm.log" || nix log --impure --expr "$EXPR" > "$T/vm.log" 2>&1 || true
  n=$(grep -c "finished: waiting for unit selfprivacy-tailscaled.service" "$T/vm.log" || true)
  echo "   selfprivacy-tailscaled came up $n times: switched on by the step, then by itself after the restart and after the power cut"
  grep -E "(Loaded|Active): " "$T/vm.log" | sed -E 's/^.*(Loaded|Active): /\1: /' | sed 's/^/   then: /' || true
  [ "$n" = 3 ] || { echo "PROBLEMS: expected 3"; exit 1; }
  echo "all good: Tailscale starts with the server once the route is taken — after a restart and after the power was cut — and not without it"
else
  tail -40 "$T/vm.log"; echo "PROBLEMS: the VM test failed (its log is above)"; exit 1
fi
