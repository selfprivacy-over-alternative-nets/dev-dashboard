#!/usr/bin/env bash
# req 205: the backups to Backblaze B2, end to end, without a Backblaze account. Three NixOS VMs on the nixpkgs the server is
# built from (the backend flake's lock): `b2` plays Backblaze (tools/b2_standin.py — B2's native API, as Backblaze answers it)
# AND this computer (dash's tools/b2_api.py and the step tools/add_backup.py, which reaches the servers over SSH as it does a
# real one); `server1` and `server2` run the real API (the backend flake's pin) with the backend's selfprivacy-https-core.nix
# and nixos/sp-backup.nix — restic and rclone as the server has them; only rclone's B2 address points at the stand-in.
#   1. this computer: the key looked at; the bucket of example.org made (private); a key limited to it made for server1
#   2. server1 (with a file in /var/dkim to find later): new backups — the repository made by the API, the encryption key
#      taken off the stream into a file only its owner can read, every day from now on, a first backup of the server's
#      settings; from "this computer", with the server's key: the bucket holds the snapshot
#   3. server2, a NEW server for the same domain (server1 lost): the bucket is found again, holding server1's backups; a wrong
#      encryption key is refused; with the right one server2 joins them and lists server1's snapshot; automatic backups stay
#      off there; server1's key is deleted
#   4. server2 restores server1's snapshot through its API: server1's file is back
#   bash tools/test_backup_vm.sh --flake <backend dir>        (needs nix and /dev/kvm; about 10 minutes, the first time longer)
set -euo pipefail
FLAKE=""
while [ $# -gt 0 ]; do case "$1" in
  --flake) FLAKE="${2:?--flake <backend dir>}"; shift 2;;
  *) echo "unknown argument: $1 (usage: --flake <backend dir>)" >&2; exit 2;;
esac; done
[ -n "$FLAKE" ] || { echo "--flake <backend dir> is required: the modules, the API's pin and the server's nixpkgs are read from it" >&2; exit 2; }
FLAKE=$(cd "$FLAKE" && pwd)
for f in flake.nix flake.lock nixos/sp-backup.nix nixos/selfprivacy-https-core.nix; do
  [ -f "$FLAKE/$f" ] || { echo "no $f in $FLAKE (nixos/sp-backup.nix: a backend from before req 205)" >&2; exit 2; }
done
[ -w /dev/kvm ] || { echo "/dev/kvm is not usable here: the VMs need it" >&2; exit 2; }
HERE=$(cd "$(dirname "$0")" && pwd)
T=$(mktemp -d "$HOME/.cache/sp-b2-vm.XXXXXX"); trap 'rm -rf "$T"' EXIT    # not /tmp: that is RAM here
mkdir -p "$T/tools" "$T/backend"
cp "$HERE/b2_standin.py" "$HERE/b2_api.py" "$HERE/add_backup.py" "$HERE/sp_backup_server.py" "$T/tools/"
# the backend as a path flake (its git state does not matter here): the modules, the lock with the API's pin
cp -r "$FLAKE/flake.nix" "$FLAKE/flake.lock" "$FLAKE/nixos" "$T/backend/"
ssh-keygen -q -t ed25519 -N "" -C "test_backup_vm (throwaway)" -f "$T/id"       # this computer's key to the test servers
cat > "$T/test.nix" <<'EOF'
{ backend, tools, idPub, idKey }:   # backend: the directory as a string (getFlake takes no store path)
let
  flake = builtins.getFlake "path:${backend}";
  pkgs = flake.inputs.nixpkgs.legacyPackages.x86_64-linux;
  api = flake.inputs.selfprivacy-api.packages.x86_64-linux.default;
  server = { config, pkgs, lib, ... }: {
    imports = [ "${flake}/nixos/selfprivacy-https-core.nix" "${flake}/nixos/sp-backup.nix" ];
    _module.args.selfprivacy-api-package = api;
    _module.args.selfprivacy-domain = "example.org";
    virtualisation.memorySize = 1024;
    virtualisation.diskSize = 4096;
    services.openssh.enable = true;
    users.users.root.openssh.authorizedKeys.keys = [ idPub ];
    # as nixos/sp-box.nix does on a real server: the API's token and userdata.json, made at the first start
    systemd.tmpfiles.rules = [ "d /etc/selfprivacy 0700 root root - -" "d /etc/sp-modules 0755 root root - -" ];
    systemd.services.sp-test-first-start = {
      wantedBy = [ "multi-user.target" ];
      before = [ "selfprivacy-api.service" "selfprivacy-api-worker.service" ];
      requiredBy = [ "selfprivacy-api.service" "selfprivacy-api-worker.service" ];
      serviceConfig = { Type = "oneshot"; RemainAfterExit = true; };
      path = [ pkgs.coreutils pkgs.openssl ];
      script = ''
        umask 077; mkdir -p /etc/selfprivacy /etc/nixos
        [ -s /etc/selfprivacy/secrets.json ] || printf '{"api":{"token":"%s"}}\n' "$(openssl rand -hex 32)" > /etc/selfprivacy/secrets.json
        [ -s /etc/nixos/userdata.json ] || cp ${pkgs.writeText "userdata.json" (builtins.toJSON {
          username = "admin"; hashedPassword = ""; sshKeys = [ ]; dns = { provider = "NONE"; }; server = { provider = "NONE"; };
          domain = "example.org"; hostname = "example"; autoUpgrade = { enable = false; }; timezone = "UTC";
          modules = { monitoring = { enable = true; }; };
        })} /etc/nixos/userdata.json
      '';
    };
    # the only difference with a real server: rclone's B2 address is the stand-in's
    systemd.services.selfprivacy-api.environment.RCLONE_B2_ENDPOINT = "http://b2:8787";
    systemd.services.selfprivacy-api-worker.environment.RCLONE_B2_ENDPOINT = "http://b2:8787";
  };
in pkgs.testers.runNixOSTest {
  name = "sp-backups-to-backblaze";
  nodes.server1 = server;
  nodes.server2 = server;
  nodes.b2 = { pkgs, ... }: {
    virtualisation.memorySize = 512;
    networking.firewall.allowedTCPPorts = [ 8787 ];
    environment.systemPackages = [ pkgs.python3 pkgs.openssh ];
    environment.etc."sp-tools".source = tools;
    systemd.services.b2-standin = {
      wantedBy = [ "multi-user.target" ];
      script = "exec ${pkgs.python3}/bin/python3 -I /etc/sp-tools/b2_standin.py --host 0.0.0.0 --port 8787 --public http://b2:8787 --keys-out /run/b2-master.json";
    };
  };
  testScript = ''
    import json, shlex
    start_all()
    b2.wait_for_unit("b2-standin.service")
    b2.wait_for_open_port(8787)
    b2.wait_until_succeeds("test -s /run/b2-master.json")
    b2.succeed("install -d -m 700 /root/.ssh /root/keys && install -m 600 ${idKey} /root/.ssh/id")
    for s in (server1, server2):
        s.wait_for_unit("selfprivacy-api.service")
        s.wait_for_unit("selfprivacy-api-worker.service")
        s.wait_until_succeeds("curl -sf http://127.0.0.1:5050/api/version")
        s.wait_for_unit("sshd.service")

    m = json.loads(b2.succeed("cat /run/b2-master.json"))
    master = f"SP_B2_API=http://b2:8787 B2_KEY_ID={m['keyId']} B2_APP_KEY={m['key']}"
    tool = "python3 -I /etc/sp-tools/b2_api.py"

    def setup(fresh):
        out = b2.succeed(f"{master} {tool} setup --domain example.org" + (" --fresh" if fresh else ""))
        return json.loads(out.strip().splitlines()[-1])

    def mint(bucket):
        return json.loads(b2.succeed(f"{master} {tool} mint --bucket-id {bucket['bucketId']}").strip())

    def step(ip, bucket, key, mode, extra):
        env = (f"SP_B2_API=http://b2:8787 DOMAIN=example.org SP_BACKUP_MODE={mode} B2_BUCKET_ID={bucket['bucketId']} "
               f"B2_BUCKET_NAME={bucket['bucketName']} B2_SERVER_KEY_ID={key['keyId']} B2_SERVER_KEY={key['key']} {extra}")
        return b2.execute(f"{env} python3 -I /etc/sp-tools/add_backup.py --key /root/.ssh/id --ip {ip} 2>&1")

    def gql(s, q):
        tok = s.succeed("python3 -c 'import json;print(json.load(open(\"/etc/selfprivacy/secrets.json\"))[\"api\"][\"token\"])'").strip()
        body = shlex.quote(json.dumps({"query": q}))
        return json.loads(s.succeed(f"curl -sf -H 'Content-Type: application/json' -H 'Authorization: Bearer {tok}' "
                                    f"-d {body} http://127.0.0.1:5050/graphql"))["data"]

    # 1. this computer: the bucket made, server1's key
    bucket = setup(True)
    assert bucket["made"] and not bucket["repo"], bucket
    key1 = mint(bucket)

    # 2. server1: new backups; a file to find later
    server1.succeed("install -d -m 700 /var/dkim && echo from-server1 > /var/dkim/sp-test-marker")
    keyfile = f"/root/keys/{bucket['bucketName']}.key"
    rc, out = step("server1", bucket, key1, "new", f"SP_BACKUP_KEY_FILE={keyfile}")
    print(out)
    assert rc == 0, "the step failed on server1"
    assert "holds the repository and 1 snapshot(s)" in out, "the snapshot is not in the bucket"
    b2.succeed(f"test \"$(stat -c %a {keyfile})\" = 600 && test $(wc -c < {keyfile}) -gt 300")
    assert b2.succeed(f"cat {keyfile}").strip() not in out, "the encryption key was shown"
    c = gql(server1, "query { backup { configuration { autobackupPeriod isInitialized provider } } }")["backup"]["configuration"]
    assert c == {"autobackupPeriod": 1440, "isInitialized": True, "provider": "BACKBLAZE"}, c
    rc, out = step("server1", bucket, key1, "new", "SP_BACKUP_KEY_FILE=/root/keys/again.key")
    print(out)
    assert rc != 0 and "already backs up to" in out, "a second 'new' on the same bucket was not refused"

    # 3. server2, a new server for the same domain: the bucket found again, server1's backups joined
    bucket2 = setup(True)
    assert bucket2["bucketId"] == bucket["bucketId"] and not bucket2["made"] and bucket2["repo"] and bucket2["snapshots"] == 1, bucket2
    key2 = mint(bucket2)
    rc, out = step("server2", bucket2, key2, "attach", "SP_BACKUP_SECRET=not-the-right-key-not-the-right-key")
    print(out)
    assert rc != 0 and "does not open the backups" in out, "a wrong encryption key was not refused"
    rc, out = step("server2", bucket2, key2, "attach", f"SP_BACKUP_SECRET=$(cat {keyfile})")
    print(out)
    assert rc == 0 and "joined the backups" in out and "selfprivacy-api 1" in out, "server2 did not join server1's backups"
    c = gql(server2, "query { backup { configuration { autobackupPeriod isInitialized } } }")["backup"]["configuration"]
    assert c["isInitialized"] and not c["autobackupPeriod"], c
    out = b2.succeed(f"{master} {tool} prune --bucket-id {bucket['bucketId']} --keep {key2['keyId']} 2>&1")
    print(out)
    assert "1 deleted" in out, out

    # 4. server2 restores server1's snapshot: the file is back
    server2.fail("test -e /var/dkim/sp-test-marker")
    snap = gql(server2, "query { backup { allSnapshots { id service { id } } } }")["backup"]["allSnapshots"][0]
    r = gql(server2, 'mutation { backup { restoreBackup(snapshotId: "%s") { success message job { uid } } } }' % snap["id"])
    r = r["backup"]["restoreBackup"]
    assert r["success"], r
    server2.wait_until_succeeds("grep -qx from-server1 /var/dkim/sp-test-marker", timeout=300)
    print("restored on server2: /var/dkim/sp-test-marker = from-server1")
  '';
}
EOF
echo "three NixOS VMs (nixpkgs and the API as the backend flake pins them): the stand-in Backblaze + this computer, server1, server2 ..."
EXPR="import $T/test.nix { backend = \"$T/backend\"; tools = $T/tools; idPub = \"$(cat "$T/id.pub")\"; idKey = $T/id; }"
if nix build --no-link -L --impure --expr "$EXPR" > "$T/vm.log" 2>&1; then
  grep -q "restored on server2" "$T/vm.log" || nix log --impure --expr "$EXPR" > "$T/vm.log" 2>&1 || true
  grep -E "✓|✗|backups to Backblaze|restored on server2|deleted" "$T/vm.log" | sed -E 's/^vm-test-run-[^>]*> //; s/^b2 # //' | sed 's/^/   /' | head -60
  grep -q "restored on server2" "$T/vm.log" || { echo "PROBLEMS: the VM test passed, but its log is not the one expected"; exit 1; }
  echo "all good: new backups made and seen at the stand-in Backblaze; a new server joined them with their key (a wrong one refused) and restored"
else
  cp "$T/vm.log" "$HOME/.cache/sp-b2-vm-last-failed.log"
  grep -v "systemd\|kernel: \|\] audit" "$T/vm.log" | grep -E "✓|✗|backups to Backblaze|server: |Error|assert" | tail -40
  tail -25 "$T/vm.log"; echo "PROBLEMS: the VM test failed (above; the whole log: $HOME/.cache/sp-b2-vm-last-failed.log)"; exit 1
fi
