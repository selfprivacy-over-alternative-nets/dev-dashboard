#!/usr/bin/env bash
# req 209: the second way in, Tor — the backend's nixos/sp-onion.nix, as the installed system has it, in a real NixOS (a VM on the
# nixpkgs the server is built from: the backend flake's lock), with a stand-in for the API and for the first way in (the
# api.<domain> web server on 443). What it must do without the Tor network (the VM has no internet; that the onion answers through
# Tor is proven by the install line itself and by tools/test_usb_vm.sh):
#   - Tor runs as an onion service only — the key and the address made on the server, in its own folder, no SOCKS port;
#   - the onion's web server is on 127.0.0.1:7443 only: the API's /api/version, /graphql with the websocket's headers (each header
#     once, also with nixpkgs' proxy headers on for all of nginx, as upstream's server configuration has them), a page at /;
#   - its certificate is made for the onion address; the same address and the same certificate after a restart and a power cut;
#     a pair a power cut damaged (a file empty or cut short, a key that is not the certificate's) made again at the next start;
#   - a certificate that runs out within 30 days is made again by the daily look, and the running web server takes it;
#   - Tor gone (its folder gone, Tor not starting): the web server still starts and the first way in still answers — the onion's
#     certificate is then made for *.onion; once Tor is back, the daily look makes one for its new address.
#   bash tools/test_onion_vm.sh --flake <backend dir>        (needs nix and /dev/kvm; a few minutes)
set -euo pipefail
FLAKE=""
while [ $# -gt 0 ]; do case "$1" in
  --flake) FLAKE="${2:?--flake <backend dir>}"; shift 2;;
  *) echo "unknown argument: $1 (usage: --flake <backend dir>)" >&2; exit 2;;
esac; done
[ -n "$FLAKE" ] || { echo "--flake <backend dir> is required: the module and the server's nixpkgs (its flake.lock) are read from it" >&2; exit 2; }
FLAKE=$(cd "$FLAKE" && pwd)
[ -f "$FLAKE/flake.lock" ] && [ -f "$FLAKE/nixos/sp-onion.nix" ] || { echo "no flake.lock and nixos/sp-onion.nix in $FLAKE" >&2; exit 2; }
[ -w /dev/kvm ] || { echo "/dev/kvm is not usable here: the VM needs it" >&2; exit 2; }
REV=$(python3 -c '
import json, sys; l = json.load(open(sys.argv[1])); n = l["nodes"]; k = n[l["root"]]["inputs"]["nixpkgs"]
k = k if isinstance(k, str) else k[0]; L = n[k]["locked"]
assert L["type"] == "github" and L["owner"] == "NixOS" and L["repo"] == "nixpkgs", L
print(L["rev"])' "$FLAKE/flake.lock")
T=$(mktemp -d "$HOME/.cache/sp-onion-vm.XXXXXX"); trap 'rm -rf "$T"' EXIT    # not /tmp: that is RAM here
cp "$FLAKE/nixos/sp-onion.nix" "$T/sp-onion.nix"
cat > "$T/test.nix" <<'EOF'
{ rev, module }:
let
  pkgs = (builtins.getFlake "github:NixOS/nixpkgs/${rev}").legacyPackages.x86_64-linux;
  # the API, stood in for: /api/version, and every other path answered with what nginx handed on (the websocket's headers)
  api = pkgs.writeText "api-stand-in.py" ''
    import json
    from http.server import BaseHTTPRequestHandler, HTTPServer
    class H(BaseHTTPRequestHandler):
        def answer(self):
            if self.path == "/api/version":
                body = {"version": "stand-in"}
            else:
                body = {"path": self.path, "host": self.headers.get("Host"), "hosts": len(self.headers.get_all("Host") or []),
                        "proto": self.headers.get_all("X-Forwarded-Proto"),
                        "upgrade": self.headers.get("Upgrade"), "connection": self.headers.get("Connection")}
            b = json.dumps(body).encode()
            self.send_response(200); self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
        do_GET = answer
        do_POST = answer
    HTTPServer(("127.0.0.1", 5050), H).serve_forever()
  '';
  # the first way in's web server, stood in for: api.example.org on 443, with a certificate made here (test only)
  cert = pkgs.runCommand "first-way-cert" { nativeBuildInputs = [ pkgs.openssl ]; } ''
    mkdir $out
    openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 -days 30 -nodes -keyout $out/key.pem -out $out/cert.pem \
      -subj /CN=api.example.org -addext subjectAltName=DNS:api.example.org 2>/dev/null
  '';
  onion = "$(cat /var/lib/tor/hidden_service/hostname)";
  # (curl resolves no .onion name, --resolve included — RFC 7686: --connect-to keeps the name for TLS and connects to 127.0.0.1:7443)
  at = "--connect-to ::127.0.0.1:7443 https://${onion}";
  served = "openssl s_client -connect 127.0.0.1:7443 -servername ${onion} </dev/null 2>/dev/null | openssl x509 -noout";
  up = ''
    server.wait_for_unit("tor.service")
    server.wait_for_unit("selfprivacy-onion-cert.service")
    server.wait_for_unit("nginx.service")
    server.wait_until_succeeds("curl -sfk ${at}/api/version | grep -q stand-in", timeout=60)
  '';
in pkgs.testers.runNixOSTest {
  name = "sp-onion-the-second-way-in";
  nodes.server = { pkgs, ... }: {
    imports = [ module ];                     # the backend's nixos/sp-onion.nix, as the installed system has it
    environment.systemPackages = [ pkgs.curl pkgs.openssl pkgs.jq pkgs.iproute2 ];
    virtualisation.memorySize = 1024;
    system.switch.enable = true;
    # as upstream SelfPrivacy's server configuration has it (webserver/nginx.nix): nixpkgs' proxy headers on for all of nginx —
    # the onion's locations must then still hand each header on once
    services.nginx.recommendedProxySettings = true;
    systemd.services.api-stand-in = {
      wantedBy = [ "multi-user.target" ];
      serviceConfig.ExecStart = "${pkgs.python3}/bin/python3 ${api}";
    };
    services.nginx.virtualHosts."api.example.org" = {
      listen = [ { addr = "0.0.0.0"; port = 443; ssl = true; } ];
      onlySSL = true;
      sslCertificate = "${cert}/cert.pem";
      sslCertificateKey = "${cert}/key.pem";
      locations."/api".proxyPass = "http://127.0.0.1:5050";
    };
  };
  testScript = ''
    import re
    ${up}
    onion = server.succeed("cat /var/lib/tor/hidden_service/hostname").strip()
    assert re.fullmatch(r"[a-z2-7]{56}\.onion", onion), f"not an onion address: {onion!r}"
    print(f"the onion address made on the server: {onion[:8]}…")
    server.succeed("test \"$(stat -c %a:%U /var/lib/tor/hidden_service)\" = 700:tor")
    server.succeed("test -s /var/lib/tor/hidden_service/hs_ed25519_secret_key")
    # an onion service only: Tor listens on no port (no SOCKS); the onion's web server on loopback only
    server.fail("ss -Hltnp | grep -q '\"tor\"'")
    server.succeed("test \"$(ss -Hltn 'sport = :7443' | awk '{ print $4 }' | sort -u)\" = 127.0.0.1:7443")
    server.succeed("grep -qx 'HiddenServicePort 443 127.0.0.1:7443' $(systemctl cat tor | grep -o '/nix/store/[^ ]*torrc' | head -1)")
    # the certificate: for this address, root and nginx only for its key, more than a year to go
    server.succeed("${served} -ext subjectAltName | grep -qF \"DNS:${onion}\"")
    server.succeed("test \"$(stat -c %a:%U:%G /etc/ssl/selfprivacy-onion/key.pem)\" = 640:root:nginx")
    server.succeed("openssl x509 -in /etc/ssl/selfprivacy-onion/cert.pem -noout -checkend 31536000")
    # what the app uses over Tor, and the page for a browser
    server.succeed("curl -sfk ${at}/api/version | jq -e '.version == \"stand-in\"'")
    # (HTTP/1.1, as the app speaks it: HTTP/2 has no Upgrade header)
    ws = server.succeed("curl -sfk --http1.1 -H 'Upgrade: websocket' -H 'Connection: Upgrade' ${at}/graphql")
    w = __import__("json").loads(ws)
    print(f"/graphql handed on: Upgrade {w['upgrade']}, Connection {w['connection']}, for the onion name: {w['host'] == onion}, "
          f"Host headers: {w['hosts']}, X-Forwarded-Proto: {w['proto']}")
    assert w["host"] == onion and w["hosts"] == 1 and w["proto"] == ["https"], f"the API is handed: {w}"
    server.succeed("curl -sfk --http1.1 -H 'Upgrade: websocket' -H 'Connection: Upgrade' ${at}/graphql | jq -e '.upgrade == \"websocket\" and (.connection | ascii_downcase) == \"upgrade\" and .path == \"/graphql\"'")
    server.succeed("curl -sfk ${at}/ | grep -q 'SelfPrivacy'")
    server.succeed("test \"$(curl -sk -o /dev/null -w '%{http_code}' ${at}/nothing-here)\" = 404")
    # the first way in, next to it
    server.succeed("curl -sfk --resolve api.example.org:443:127.0.0.1 https://api.example.org/api/version | grep -q stand-in")
    server.succeed("systemctl list-timers --all --no-pager | grep -q selfprivacy-onion-cert-renew.timer")
    fp = server.succeed("${served} -fingerprint -sha256").strip()

    # restarted, then switched off hard: the same address, the same certificate
    server.succeed("sync"); server.shutdown(); server.start()
    ${up}
    server.succeed(f"test \"$(cat /var/lib/tor/hidden_service/hostname)\" = {onion}")
    assert server.succeed("${served} -fingerprint -sha256").strip() == fp, "the certificate was made again after a restart"
    server.succeed("sync"); server.crash(); server.start()
    ${up}
    server.succeed(f"test \"$(cat /var/lib/tor/hidden_service/hostname)\" = {onion}")
    assert server.succeed("${served} -fingerprint -sha256").strip() == fp, "the certificate was made again after a power cut"
    print("the same address and the same certificate after a restart and after a power cut")

    # a power cut during the first start (files on the disk but empty or cut short — the generator of the Tor VM's certificate was
    # caught by this, 2026-12-10): each damaged pair is found at the next start and made again, and nginx comes up with it
    for damage, how in (("key.pem emptied", ": > key.pem"), ("cert.pem cut short", "head -c 200 cert.pem > c && mv c cert.pem"),
                        ("a key that is not the certificate's", "openssl genpkey -algorithm ec -pkeyopt ec_paramgen_curve:prime256v1 -out key.pem 2>/dev/null")):
        server.succeed(f"cd /etc/ssl/selfprivacy-onion && {how} && sync")
        server.crash(); server.start()
        for unit in ("tor.service", "selfprivacy-onion-cert.service", "nginx.service"):
            server.wait_for_unit(unit)
        server.wait_until_succeeds("curl -sfk ${at}/api/version | grep -q stand-in", timeout=60)
        server.succeed("journalctl -b -u selfprivacy-onion-cert -o cat --no-pager | grep -q 'made the onion'")
        server.succeed("${served} -ext subjectAltName | grep -qF \"DNS:${onion}\"")
        print(f"{damage}: made again at the next start, served")
    fp = server.succeed("${served} -fingerprint -sha256").strip()

    # a certificate that runs out within 30 days: the daily look makes a new one, and the running web server serves it
    server.succeed(f"cd /etc/ssl/selfprivacy-onion && openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 -days 10 -nodes -keyout key.pem -out cert.pem -subj /CN=old -addext subjectAltName=DNS:{onion} 2>/dev/null && chown root:nginx key.pem && chmod 640 key.pem && systemctl reload nginx")
    server.wait_until_succeeds("! ${served} -checkend 2592000", timeout=20)
    print(server.succeed("systemctl start selfprivacy-onion-cert-renew.service && journalctl -u selfprivacy-onion-cert-renew -n 3 --no-pager -o cat"))
    server.wait_until_succeeds("${served} -checkend 31536000", timeout=20)
    print("a certificate within 30 days of running out: made again by the daily look, served without a restart")

    # Tor gone: its folder gone and Tor not starting (a file where the folder belongs: Tor refuses to start) — the first way in still
    # answers after a restart
    server.succeed("rm -rf /var/lib/tor/hidden_service /etc/ssl/selfprivacy-onion && touch /var/lib/tor/hidden_service && chown tor:tor /var/lib/tor/hidden_service && sync")
    server.shutdown(); server.start()
    server.wait_for_unit("nginx.service")
    server.succeed("curl -sfk --resolve api.example.org:443:127.0.0.1 https://api.example.org/api/version | grep -q stand-in")
    server.fail("systemctl is-active --quiet tor.service")
    server.succeed("openssl x509 -in /etc/ssl/selfprivacy-onion/cert.pem -noout -ext subjectAltName | grep -qF 'DNS:*.onion'")
    print("without Tor: the web server started and the first way in answers (the onion's certificate: *.onion)")
    # Tor back: a new address; the daily look makes the certificate for it
    server.succeed("rm /var/lib/tor/hidden_service && systemctl restart tor.service")
    server.wait_until_succeeds("test -s /var/lib/tor/hidden_service/hostname", timeout=60)
    new = server.succeed("cat /var/lib/tor/hidden_service/hostname").strip()
    assert new != onion and re.fullmatch(r"[a-z2-7]{56}\.onion", new), new
    server.succeed("systemctl start selfprivacy-onion-cert-renew.service")
    server.wait_until_succeeds(f"${served} -ext subjectAltName | grep -qF 'DNS:{new}'", timeout=20)
    server.succeed(f"curl -sfk --connect-to ::127.0.0.1:7443 https://{new}/api/version | grep -q stand-in")
    print("all checks passed")
  '';
}
EOF
echo "a NixOS VM with the backend's nixos/sp-onion.nix (nixpkgs ${REV:0:12}, the server's), a stand-in API and a stand-in first way in:"
echo "the onion made on the server; its web server and certificate; a restart; a power cut; a certificate near its end; Tor gone ..."
EXPR="import $T/test.nix { rev = \"$REV\"; module = $T/sp-onion.nix; }"
if nix build --no-link -L --impure --expr "$EXPR" > "$T/vm.log" 2>&1; then
  # the same module on the same nixpkgs passed before: Nix answers from its store without running the VM again — its log then is
  # that run's, kept by Nix
  grep -q "all checks passed" "$T/vm.log" || nix log --impure --expr "$EXPR" > "$T/vm.log" 2>&1 || true
  grep -E "the onion address made on the server|/graphql handed on|the same address and the same certificate|made again at the next start|made again by the daily look|without Tor:|all checks passed" "$T/vm.log" \
    | sed -E 's/^.*(the onion address|\/graphql handed|the same address|key.pem emptied|cert.pem cut short|a key that is not|a certificate within|without Tor|all checks)/\1/' | sed 's/^/   /'
  grep -q "all checks passed" "$T/vm.log" || { echo "PROBLEMS: the VM test passed, but its log does not say so"; exit 1; }
  echo "all good: every installed server is also an onion service, and Tor never takes the first way in down"
else
  tail -40 "$T/vm.log"; echo "PROBLEMS: the VM test failed (its log is above)"; exit 1
fi
