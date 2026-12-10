#!/usr/bin/env python3
"""add_backup — the server's backups to Backblaze B2 switched on, over SSH (requirements.md req 205): the step `backup.backblaze`.

dash runs it once your Backblaze account is ready for the server (tools/b2_api.py: the bucket found or made, a key limited to
it made — before anything else, on an install line before the stick is written). This step hands the server what it needs
and watches it work:

  1. tools/sp_backup_server.py, run on the server as the program of `python3 -` over SSH (root, this install's key), with
     the bucket, the server's key and — when the bucket holds an earlier server's backups — their encryption key in that
     stream only (see that file): the server's API makes the repository (or joins the existing one), backs up every day,
     and makes a first backup of its own settings
  2. new backups: the encryption key the server made is taken off that stream and written to SP_BACKUP_KEY_FILE (yours
     only, 0600) — never shown, never in the log. dash puts it into your KeePass database after the step (or tells you
     where the file is): without it no new server can read these backups
  3. from THIS computer, with the server's own key: the bucket at Backblaze holds the snapshot — the pass test of the
     backups (answers1, table B: "a snapshot appears in the Backblaze bucket")

  python3 tools/add_backup.py --key <SSH_KEY> --ip <BOX_LAN_IP>
Its settings come from dash in the environment: DOMAIN, SP_BACKUP_MODE (new|attach), B2_BUCKET_ID, B2_BUCKET_NAME,
B2_SERVER_KEY_ID, B2_SERVER_KEY, SP_BACKUP_SECRET (attach) or SP_BACKUP_KEY_FILE (new). SP_B2_API: tools/b2_api.py's address
(the test's stand-in). Exit 0: the backups work; 1: they do not (it says why); 2: a setting is missing.
"""
import argparse, base64, json, os, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
PERIOD_MIN = 1440                                                 # every day — answers1, table B: "daily backup to Backblaze"
QUOTAS = {"last": 3, "daily": 7, "weekly": 4, "monthly": 12, "yearly": 2}   # what is kept; the app can change both
COLOR = os.environ.get("SP_COLOR") == "1"
G, R, B, O = ("\033[32m", "\033[31m", "\033[1m", "\033[0m") if COLOR else ("", "", "", "")


def need(name):
    v = os.environ.get(name, "")
    if not v:
        print(f"{R}✗{O} {name} is not set — dash sets it before this step (./dash run backup.backblaze …)")
        sys.exit(2)
    return v


def count_here():
    """{"repo", "snapshots"} of the bucket, read from THIS computer with the server's own key (tools/b2_api.py count)."""
    env = dict(os.environ, B2_KEY_ID=need("B2_SERVER_KEY_ID"), B2_APP_KEY=need("B2_SERVER_KEY"))
    c = subprocess.run([sys.executable, os.path.join(HERE, "b2_api.py"), "count", "--bucket-id", need("B2_BUCKET_ID")],
                       env=env, capture_output=True, text=True)
    if c.returncode != 0:
        print((c.stderr or "").rstrip())
        print(f"{R}✗{O} the bucket could not be read from this computer with the server's key")
        sys.exit(1)
    return json.loads(c.stdout)


def main(argv=None):
    ap = argparse.ArgumentParser(description="The server's backups to Backblaze B2 switched on, over SSH (req 205).")
    ap.add_argument("--key", required=True, help="this install's SSH key")
    ap.add_argument("--ip", required=True, help="the server's address on your network")
    a = ap.parse_args(argv)
    mode = need("SP_BACKUP_MODE")
    if mode not in ("new", "attach"):
        print(f"{R}✗{O} SP_BACKUP_MODE is {mode!r}: new or attach")
        return 2
    cfg = {"mode": mode, "domain": need("DOMAIN"), "bucket_id": need("B2_BUCKET_ID"), "bucket_name": need("B2_BUCKET_NAME"),
           "key_id": need("B2_SERVER_KEY_ID"), "key": need("B2_SERVER_KEY"), "period_min": PERIOD_MIN, "quotas": QUOTAS}
    keyfile = None
    if mode == "attach":
        cfg["secret"] = need("SP_BACKUP_SECRET")
        cfg["expect_snapshots"] = count_here()["snapshots"]   # what the server must list once it has the right key
    else:
        keyfile = need("SP_BACKUP_KEY_FILE")
    print(f"{B}backups to Backblaze B2{O} — the server at {a.ip} ({cfg['domain']}), bucket {cfg['bucket_name']}: "
          + ("new backups" if mode == "new" else "the backups of an earlier server, joined"))
    with open(os.path.join(HERE, "sp_backup_server.py")) as f:
        program = f.read()
    program += ("\nsys.exit(main(json.loads(base64.b64decode('" + base64.b64encode(json.dumps(cfg).encode()).decode() + "'))))\n")
    ssh = ["ssh", "-i", a.key, "-o", "IdentitiesOnly=yes", "-o", "StrictHostKeyChecking=no", "-o", "UserKnownHostsFile=/dev/null",
           "-o", "ConnectTimeout=10", "-o", "BatchMode=yes", "-o", "LogLevel=ERROR", f"root@{a.ip}", "python3", "-"]
    if os.environ.get("SP_BACKUP_SSH"):   # the VM test: the server's side runs where the test says (a command that takes `python3 -`)
        ssh = os.environ["SP_BACKUP_SSH"].split() + ["python3", "-"]
    p = subprocess.Popen(ssh, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
    p.stdin.write(program)
    p.stdin.close()
    del program, cfg                     # (the key and the secret: in no variable longer than needed)
    saved, failed, result = False, None, {}
    for line in p.stdout:
        line = line.rstrip("\n")
        if line.startswith("[sp-secret] "):
            enc_key = line[len("[sp-secret] "):]
            if mode != "new" or saved or len(enc_key) < 16:
                failed = "the server sent an encryption key where none was due"
                continue
            try:
                fd = os.open(keyfile, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)   # never over an existing key
            except FileExistsError:   # (dash moves an old one aside first; should one be there all the same, neither is lost)
                other = f"{keyfile}.{os.getpid()}"
                fd = os.open(other, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                failed = (f"{keyfile} was there already, and this step never writes over a backups' key: the key of the backups "
                          f"just made is in {other} (only you can read it). Put it in KeePass as \"SelfPrivacy backups "
                          f"{os.environ.get('B2_BUCKET_NAME', '')}\" — the one that opens the bucket's backups — and delete both files")
            with os.fdopen(fd, "w") as f:
                f.write(enc_key + "\n")
            saved = True
            print(f"   the backups' encryption key: {len(enc_key)} characters, made on the server, kept for dash in a file only you can read "
                  "(never shown) ✓")
            del enc_key
        elif line.startswith("[sp-fail] "):
            failed = line[len("[sp-fail] "):]
        elif line.startswith("[sp-result] "):
            result = dict(kv.split("=", 1) for kv in line[len("[sp-result] "):].split() if "=" in kv)
        elif line.startswith("[sp] "):
            print("   " + line[len("[sp] "):])
        elif line.strip():
            print("   server: " + line)
    rc = p.wait()
    if failed or rc != 0:
        print(f"{R}✗{O} {failed or f'the server side ended with exit code {rc}'}")
        return 1
    if mode == "new" and not saved:
        print(f"{R}✗{O} the server made the repository but sent no encryption key back — without it no other server can read the "
              "backups. Run the step again")
        return 1
    # 3. the pass test, from here, with the server's own key
    seen = count_here()
    if not seen.get("repo") or seen.get("snapshots", 0) < 1:
        print(f"{R}✗{O} the server says it backed up, but the bucket {os.environ['B2_BUCKET_NAME']} at Backblaze holds "
              f"{'no repository' if not seen.get('repo') else 'no snapshot'}")
        return 1
    print(f"   at Backblaze, seen from this computer with the server's key: {os.environ['B2_BUCKET_NAME']} holds the repository and "
          f"{seen['snapshots']} snapshot(s) ✓")
    print(f"{G}✓{O} backups to Backblaze B2: " + ("on, every day; the first one is there" if mode == "new" else
          f"joined — {result.get('snapshots', seen['snapshots'])} snapshot(s) of the earlier server can be restored in the app"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
