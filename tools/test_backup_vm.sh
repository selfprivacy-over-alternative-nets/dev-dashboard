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
#   req 193 (nothing typed on the server, every credential on the USB stick): the stick carries the bucket, the server's key and
#   the backups' encryption key (dash made it and keeps it in KeePass before the stick is written); the installer puts them in
#   /etc/selfprivacy/backup-setup.env (root only), the server switches its backups on BY ITSELF at its first start (the
#   backend's nixos/sp-backup.nix: selfprivacy-backup-setup) and deletes the file; the install line's step only looks
#   (tools/check_backup.py, over SSH and at "Backblaze" with the server's key). Here the file is put where the installer puts it:
#   5. server3, a fresh server, new backups (the bucket of another domain): a server key Backblaze refuses (as one dash deleted)
#      fails at once; with the right one the repository is made with OUR key, every day, a first snapshot; the file gone; no key
#      in its journal; the step's look passes
#   6. server1 gets a stick's file for that bucket: refused (it backs up to server1's bucket already — not moved); its backups'
#      settings reset (as a fresh server): a wrong encryption key refused; the right one joins server3's backups, automatic
#      backups off; the step's look passes
#   bash tools/test_backup_vm.sh --flake <backend dir>        (needs nix and /dev/kvm; about 10 minutes, the first time longer)
set -euo pipefail
FLAKE=""
while [ $# -gt 0 ]; do case "$1" in
  --flake) FLAKE="${2:?--flake <backend dir>}"; shift 2;;
  *) echo "unknown argument: $1 (usage: --flake <backend dir>)" >&2; exit 2;;
esac; done
[ -n "$FLAKE" ] || { echo "--flake <backend dir> is required: the modules, the API's pin and the server's nixpkgs are read from it" >&2; exit 2; }
FLAKE=$(cd "$FLAKE" && pwd)
for f in flake.nix flake.lock nixos/sp-backup.nix nixos/sp-backup-setup.py nixos/selfprivacy-https-core.nix; do
  [ -f "$FLAKE/$f" ] || { echo "no $f in $FLAKE (nixos/sp-backup.nix: a backend from before req 205; sp-backup-setup.py: before req 193's keys on the stick)" >&2; exit 2; }
done
[ -w /dev/kvm ] || { echo "/dev/kvm is not usable here: the VMs need it" >&2; exit 2; }
HERE=$(cd "$(dirname "$0")" && pwd)
T=$(mktemp -d "$HOME/.cache/sp-b2-vm.XXXXXX"); trap 'rm -rf "$T"' EXIT    # not /tmp: that is RAM here
mkdir -p "$T/tools" "$T/backend"
cp "$HERE/b2_standin.py" "$HERE/b2_api.py" "$HERE/add_backup.py" "$HERE/sp_backup_server.py" "$HERE/check_backup.py" "$T/tools/"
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
    # req 193: a switch-on that cannot finish gives up within 4 minutes here (a real server: 30) — a failure, not a long wait;
    # its own look at "Backblaze" (is the repository there? — a wrong key reads to the API as "no snapshots") goes to the stand-in
    systemd.services.selfprivacy-backup-setup.environment = { SP_BACKUP_WAIT = "240"; SP_B2_API = "http://b2:8787"; };
  };
in pkgs.testers.runNixOSTest {
  name = "sp-backups-to-backblaze";
  nodes.server1 = server;
  nodes.server2 = server;
  nodes.server3 = server;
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
    import base64, json, secrets, shlex
    start_all()
    b2.wait_for_unit("b2-standin.service")
    b2.wait_for_open_port(8787)
    b2.wait_until_succeeds("test -s /run/b2-master.json")
    b2.succeed("install -d -m 700 /root/.ssh /root/keys && install -m 600 ${idKey} /root/.ssh/id")
    for s in (server1, server2, server3):
        s.wait_for_unit("selfprivacy-api.service")
        s.wait_for_unit("selfprivacy-api-worker.service")
        s.wait_until_succeeds("curl -sf http://127.0.0.1:5050/api/version")
        s.wait_for_unit("sshd.service")

    m = json.loads(b2.succeed("cat /run/b2-master.json"))
    master = f"SP_B2_API=http://b2:8787 B2_KEY_ID={m['keyId']} B2_APP_KEY={m['key']}"
    tool = "python3 -I /etc/sp-tools/b2_api.py"

    def setup(domain="example.org"):
        out = b2.succeed(f"{master} {tool} setup --domain {domain}")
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
    bucket = setup()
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
    bucket2 = setup()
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

    # req 193: the stick's keys, the server's own switch-on, the step that only looks
    def stick(s, mode, bucket, key, secret):
        env = "".join(f"{k}={v}\n" for k, v in (("SP_BACKUP_MODE", mode), ("B2_BUCKET_ID", bucket["bucketId"]),
                      ("B2_BUCKET_NAME", bucket["bucketName"]), ("B2_SERVER_KEY_ID", key["keyId"]),
                      ("B2_SERVER_KEY", key["key"]), ("SP_BACKUP_SECRET", secret)))
        b64 = base64.b64encode(env.encode()).decode()      # (as sp-install.sh writes it: root only)
        s.succeed(f"umask 077; install -d -m 700 /etc/selfprivacy; echo {b64} | base64 -d > /etc/selfprivacy/backup-setup.env; "
                  "rm -f /var/lib/selfprivacy/backup-setup; systemctl start selfprivacy-backup-setup")
        s.wait_until_succeeds("grep -Eq '^state=(ok|failed)$' /var/lib/selfprivacy/backup-setup "
                              "&& ! systemctl is-active -q selfprivacy-backup-setup", timeout=900)
        got = dict(x.split("=", 1) for x in s.succeed("cat /var/lib/selfprivacy/backup-setup").splitlines() if "=" in x)
        s.fail("test -e /etc/selfprivacy/backup-setup.env")
        log = s.succeed("journalctl -u selfprivacy-backup-setup -o cat --no-pager")
        assert secret not in log and key["key"] not in log, "a key from the stick is in the server's journal"
        print(f"{s.name} (stick, {mode}): " + " ".join(f"{k}={v}" for k, v in got.items()) + " — the stick's file is gone")
        return got

    def look(ip, bucket, key, mode, domain):
        env = (f"SP_B2_API=http://b2:8787 DOMAIN={domain} SP_BACKUP_MODE={mode} B2_BUCKET_ID={bucket['bucketId']} "
               f"B2_BUCKET_NAME={bucket['bucketName']} B2_SERVER_KEY_ID={key['keyId']} B2_SERVER_KEY={key['key']} "
               "SP_BACKUP_CHECK_WAIT=600")
        rc, out = b2.execute(f"{env} python3 -I /etc/sp-tools/check_backup.py --key /root/.ssh/id --ip {ip} 2>&1")
        print(out)
        assert key["key"] not in out, "the server's key was shown"
        return rc, out

    # 5. server3: new backups from the stick, with the encryption key dash made (and keeps in KeePass)
    bucket3 = setup("example.net")
    assert bucket3["made"] and not bucket3["repo"], bucket3
    key3 = mint(bucket3)
    enc = secrets.token_urlsafe(256)    # as dash makes it (backblaze_setup, on_stick)
    got = stick(server3, "new", bucket3, dict(key3, key="0" * len(key3["key"])), enc)   # a key Backblaze refuses (one dash deleted)
    assert got.get("state") == "failed" and "refuses the server's key" in got.get("why", "-"), got
    got = stick(server3, "new", bucket3, key3, enc)
    assert (got.get("state"), got.get("mode"), got.get("snapshots")) == ("ok", "new", "1"), got
    c = gql(server3, "query { backup { configuration { autobackupPeriod isInitialized provider encryptionKey } } }")["backup"]["configuration"]
    assert c["encryptionKey"] == enc, "server3's backups are not encrypted with the key from the stick"
    assert (c["autobackupPeriod"], c["isInitialized"], c["provider"]) == (1440, True, "BACKBLAZE"), c["autobackupPeriod"]
    rc, out = look("server3", bucket3, key3, "new", "example.net")
    assert rc == 0 and "the first one is there" in out and "holds the repository and 1 snapshot(s)" in out, "the step's look failed"
    assert enc not in out, "the encryption key was shown"
    print("stick new on server3: the server switched its backups on by itself, encrypted with the key from the stick")

    # 6. server1: a stick's file for server3's bucket
    key1b = mint(bucket3)
    got = stick(server1, "attach", bucket3, key1b, enc)
    assert got.get("state") == "failed" and "already" in got.get("why", "-"), got
    gql(server1, "mutation { backup { removeRepository { success } } }")   # (its backups' settings reset: as a fresh server)
    got = stick(server1, "attach", bucket3, key1b, "not-the-right-key-" * 4)
    assert got.get("state") == "failed" and "does not open" in got.get("why", "-"), got
    got = stick(server1, "attach", bucket3, key1b, enc)
    assert (got.get("state"), got.get("mode"), got.get("snapshots")) == ("ok", "attach", "1"), got
    c = gql(server1, "query { backup { configuration { autobackupPeriod isInitialized encryptionKey } } }")["backup"]["configuration"]
    assert c["isInitialized"] and not c["autobackupPeriod"] and c["encryptionKey"] == enc, c["autobackupPeriod"]
    rc, out = look("server1", bucket3, key1b, "attach", "example.net")
    assert rc == 0 and "joined" in out, "the step's look failed"
    print("stick attach on server1: refused while it backs up elsewhere; a wrong key refused; with the right one it joined")
  '';
}
EOF
echo "four NixOS VMs (nixpkgs and the API as the backend flake pins them): the stand-in Backblaze + this computer, server1, server2, server3 ..."
EXPR="import $T/test.nix { backend = \"$T/backend\"; tools = $T/tools; idPub = \"$(cat "$T/id.pub")\"; idKey = $T/id; }"
# the VMs' systems first — nothing runs while they build; then no VirtualBox VM may run: a KVM guest dies next to one
# ("KVM: entry failed, hardware error 0x0")
nix build --no-link --impure --expr "($EXPR).driver" > "$T/build.log" 2>&1 || { tail -30 "$T/build.log"; echo "PROBLEMS: the VMs' systems did not build"; exit 1; }
if command -v VBoxManage >/dev/null && [ -n "$(VBoxManage list runningvms 2>/dev/null)" ]; then
  echo "a VirtualBox VM runs (VBoxManage list runningvms): the KVM guests would die next to it — run this test once it is off"; exit 2
fi
if nix build --no-link -L --impure --expr "$EXPR" > "$T/vm.log" 2>&1; then
  grep -q "stick attach on server1" "$T/vm.log" || nix log --impure --expr "$EXPR" > "$T/vm.log" 2>&1 || true
  grep -E "✓|✗|backups to Backblaze|restored on server2|deleted|\(stick, |stick new on|stick attach on" "$T/vm.log" | sed -E 's/^vm-test-run-[^>]*> //; s/^b2 # //' | sed 's/^/   /' | head -90
  for w in "restored on server2" "stick new on server3" "stick attach on server1"; do
    grep -q "$w" "$T/vm.log" || { echo "PROBLEMS: the VM test passed, but its log lacks \"$w\""; exit 1; }
  done
  echo "all good: new backups made and seen at the stand-in Backblaze; a new server joined them with their key (a wrong one refused) and restored;"
  echo "          req 193: the stick's keys — a server switched new backups on by itself with the key from the stick, another joined them"
else
  cp "$T/vm.log" "$HOME/.cache/sp-b2-vm-last-failed.log"
  grep -v "systemd\|kernel: \|\] audit" "$T/vm.log" | grep -E "✓|✗|backups to Backblaze|server: |Error|assert" | tail -40
  tail -25 "$T/vm.log"; echo "PROBLEMS: the VM test failed (above; the whole log: $HOME/.cache/sp-b2-vm-last-failed.log)"; exit 1
fi
