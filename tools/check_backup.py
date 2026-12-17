#!/usr/bin/env python3
"""check_backup — the install line's backup step (requirements.md req 205 + req 193): it only LOOKS. No secret goes over SSH.

On a USB-stick install the stick carried the server's Backblaze key and the backups' encryption key (dash made it, or took an
earlier server's, and keeps it in your KeePass database), and the server switched its backups on by itself at its first start
(the backend's nixos/sp-backup.nix: selfprivacy-backup-setup). This step:

  1. over SSH (this install's key): waits until the server is done with it and reads what it did — /var/lib/selfprivacy/
     backup-setup (state, mode, snapshots, why; never a secret) and the service's own lines; the stick's file with the keys
     (/etc/selfprivacy/backup-setup.env) must be gone from the server's disk once it is done
  2. from THIS computer, with the server's own key: the bucket at Backblaze holds the repository, and — new backups — the first
     snapshot (the pass test of the backups, answers1 table B: "a snapshot appears in the Backblaze bucket")

  python3 tools/check_backup.py --key <SSH_KEY> --ip <BOX_LAN_IP>
Its settings come from dash in the environment: DOMAIN, SP_BACKUP_MODE (new|attach), B2_BUCKET_ID, B2_BUCKET_NAME, B2_SERVER_KEY_ID,
B2_SERVER_KEY (step 2 only: it never leaves this computer here). SP_B2_API: tools/b2_api.py's address (the test's stand-in);
SP_BACKUP_SSH: the command that reaches the server (the test). Exit 0: the backups work; 1: they do not (it says why); 2: a
setting is missing. A server whose switch-on failed: `./dash run backup.backblaze --on … --ip … --key … --keepass …` sets the
backups up over SSH, with the same encryption key from your KeePass database.
"""
import argparse, os, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from add_backup import count_here, need, G, R, B, O   # noqa: E402  (the same look at Backblaze, the same settings)

WAIT_S = int(os.environ.get("SP_BACKUP_CHECK_WAIT", "2400"))   # the server's own wait (30 min) and a first backup
LOOK = ("cat /var/lib/selfprivacy/backup-setup 2>/dev/null; echo \"unit=$(systemctl is-active selfprivacy-backup-setup 2>/dev/null)\"; "
        "test -e /etc/selfprivacy/backup-setup.env && echo keys=on-disk || echo keys=gone")


def server(ssh, cmd):
    try:
        r = subprocess.run(ssh + [cmd], capture_output=True, text=True, timeout=60)
    except subprocess.TimeoutExpired:
        return None
    return r.stdout if r.returncode == 0 else None


def main(argv=None):
    ap = argparse.ArgumentParser(description="The install line's backup step: looks at the backups the server switched on itself.")
    ap.add_argument("--key", required=True, help="this install's SSH key")
    ap.add_argument("--ip", required=True, help="the server's address on your network")
    a = ap.parse_args(argv)
    mode, bucket = need("SP_BACKUP_MODE"), need("B2_BUCKET_NAME")
    need("B2_BUCKET_ID"), need("B2_SERVER_KEY_ID"), need("B2_SERVER_KEY")
    ssh = ["ssh", "-i", a.key, "-o", "IdentitiesOnly=yes", "-o", "StrictHostKeyChecking=no", "-o", "UserKnownHostsFile=/dev/null",
           "-o", "ConnectTimeout=10", "-o", "BatchMode=yes", "-o", "LogLevel=ERROR", f"root@{a.ip}"]
    if os.environ.get("SP_BACKUP_SSH"):
        ssh = os.environ["SP_BACKUP_SSH"].split()
    print(f"{B}backups to Backblaze B2{O} — the server at {a.ip} ({os.environ.get('DOMAIN', '?')}), bucket {bucket}: switched on by the "
          "server itself at its first start, with the keys the stick carried")
    t0, got, last = time.time(), {}, None
    while True:
        out = server(ssh, LOOK)
        got = dict(line.split("=", 1) for line in (out or "").splitlines() if "=" in line)
        if got.get("state") in ("ok", "failed") and got.get("unit") != "active":
            break
        if out is not None and not got.get("state") and got.get("keys") == "gone" and got.get("unit") != "active":
            break   # (no file, and nothing that runs: the stick carried no backups' keys — said below)
        if got.get("why") and got.get("why") != last:
            last = got["why"]
            print(f"   the server: still at it — {last}")
        if time.time() - t0 > WAIT_S:
            print(f"{R}✗{O} the server did not finish switching its backups on within {WAIT_S // 60} minutes "
                  f"(ssh -i {a.key} root@{a.ip} journalctl -u selfprivacy-backup-setup)")
            return 1
        time.sleep(10)
    for line in (server(ssh, "journalctl -u selfprivacy-backup-setup -o cat --no-pager -n 30") or "").splitlines():
        if line.strip() and not line.startswith(("state=", "Started ", "Finished ", "selfprivacy-backup-setup.service")):
            print("   server: " + line)
    if got.get("keys") != "gone":
        print(f"{R}✗{O} the stick's file with the backups' keys is still on the server's disk (/etc/selfprivacy/backup-setup.env)")
        return 1
    if not got.get("state"):
        print(f"{R}✗{O} the server shows no sign of the backups' keys from the stick (no /var/lib/selfprivacy/backup-setup) — was the "
              "stick written with --backup? Switch them on over SSH: ./dash run backup.backblaze …")
        return 1
    print(f"   the stick's file with the keys is gone from the server's disk ✓")
    if got["state"] != "ok":
        print(f"{R}✗{O} the server could not switch its backups on: {got.get('why') or '(no reason given)'}")
        return 1
    if got.get("mode") != mode:
        print(f"{R}✗{O} the server set up {got.get('mode')!r} backups, where {mode!r} was meant")
        return 1
    print(f"   the server: backups on, {'new — the first one made' if mode == 'new' else 'an earlier server’s, joined'}, "
          f"{got.get('snapshots', '?')} snapshot(s) ✓")
    seen = count_here()
    if not seen.get("repo") or (mode == "new" and seen.get("snapshots", 0) < 1):
        print(f"{R}✗{O} the server says its backups are on, but the bucket {bucket} at Backblaze holds "
              f"{'no repository' if not seen.get('repo') else 'no snapshot'}")
        return 1
    print(f"   at Backblaze, seen from this computer with the server's key: {bucket} holds the repository and {seen['snapshots']} "
          "snapshot(s) ✓")
    print(f"{G}✓{O} backups to Backblaze B2: " + ("on, every day; the first one is there" if mode == "new" else
          f"joined — {seen['snapshots']} snapshot(s) of the earlier server can be restored in the app"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
