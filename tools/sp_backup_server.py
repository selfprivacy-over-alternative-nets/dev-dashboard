"""sp_backup_server — the part of the backups' step (tools/add_backup.py, requirements.md req 205) that runs ON the server.

tools/add_backup.py sends this file over SSH as the program of `python3 -` (root, the install's key), with its settings
appended as one base64 line: they — the bucket, the server's Backblaze key, on a server that joins existing backups their
encryption key — travel in that stream only: never on a command line, in a file or in the nix store. Standard library only:
the server's own python3. It talks to the server's API on 127.0.0.1:5050 with the API's token, as the app would:

  1. the server is the one meant (its domain), its API answers, and restic and rclone are on the API's PATH (the backend's
     nixos/sp-backup.nix — a server installed from an older image has neither)
  2. what it backs up to now: nothing (normal after an install), or already this bucket (the step run again); another place
     is never replaced here
  3. new backups (`mode` new): initializeRepository with the bucket and the key — the API makes the backups' encryption key
     and the repository — then the key is read back for dash (a line `[sp-secret] …` that add_backup.py takes off the
     stream: it is never shown or logged); automatic backups every day, with how many to keep; a first backup of the
     server's own settings (the API's `selfprivacy-api`), waited for; the snapshot listed
     existing backups (`mode` attach: the bucket holds an earlier server's): initializeRepository with their encryption key
     (`localSecret`): no new repository, the snapshots read — which proves the key. Automatic backups stay as they are
     (off on a new server) until you have restored what you need: a new server's backups would otherwise push the old
     ones out of what is kept
Each line it prints starts with a mark add_backup.py understands: `[sp] ` a line to show, `[sp-secret] ` the key, `[sp-fail] `
why it stopped (then exit 1).
"""
import base64, json, os, subprocess, sys, time, urllib.error, urllib.request

API = "http://127.0.0.1:5050"
SECRETS = "/etc/selfprivacy/secrets.json"
USERDATA = "/etc/nixos/userdata.json"
BACKUP_WAIT_S = 900


def show(m):
    print("[sp] " + m, flush=True)


class Fail(Exception):
    pass


def gql(token, query, variables=None):
    req = urllib.request.Request(API + "/graphql", data=json.dumps({"query": query, "variables": variables or {}}).encode(),
                                 headers={"Content-Type": "application/json", "Authorization": "Bearer " + token}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=600) as r:
            out = json.loads(r.read())
    except urllib.error.HTTPError as e:
        raise Fail(f"the server's API answered {e.code} to a backup request") from None
    except (urllib.error.URLError, OSError) as e:
        raise Fail(f"the server's API did not answer ({getattr(e, 'reason', e)})") from None
    if out.get("errors"):
        raise Fail("the server's API: " + "; ".join(str(e.get("message", e))[:400] for e in out["errors"]))
    return out["data"]


def api_path_has(unit, progs):
    """The programs of `progs` that are NOT on the PATH systemd gives `unit`."""
    env = subprocess.run(["systemctl", "show", "-p", "Environment", "--value", unit], capture_output=True, text=True).stdout
    path = next((w[len("PATH="):] for w in env.split() if w.startswith("PATH=")), "")
    return [p for p in progs if not any(os.access(os.path.join(d, p), os.X_OK) for d in path.split(":") if d)]


CONFIG_Q = "query { backup { configuration { provider isInitialized locationId locationName autobackupPeriod } } }"
INIT_M = """mutation($r: InitializeRepositoryInput!) { backup { initializeRepository(repository: $r) {
  success message code configuration { isInitialized locationName } } } }"""
SNAPS_Q = "query { backup { allSnapshots { id createdAt reason service { id } } } }"


def main(cfg):
    try:
        return run(cfg)
    except Fail as e:
        print("[sp-fail] " + str(e), flush=True)
        return 1


def run(cfg):
    # 1. the server meant, its API, the backups' tools
    try:
        domain = json.load(open(USERDATA)).get("domain")
    except (OSError, ValueError):
        raise Fail(f"no {USERDATA} here: this is not an installed SelfPrivacy server") from None
    if domain != cfg["domain"]:
        raise Fail(f"this server is for {domain}, not for {cfg['domain']} — the backups of {cfg['domain']} do not go here")
    try:
        token = json.load(open(SECRETS))["api"]["token"]
    except (OSError, ValueError, KeyError):
        raise Fail(f"the API's token is not in {SECRETS}") from None
    try:
        with urllib.request.urlopen(API + "/api/version", timeout=20) as r:
            show(f"the server's API answers (version {json.loads(r.read()).get('version', '?')}) ✓")
    except (urllib.error.URLError, OSError, ValueError) as e:
        raise Fail(f"the server's API does not answer on {API} ({getattr(e, 'reason', e)}) — is selfprivacy-api running?") from None
    for unit in ("selfprivacy-api", "selfprivacy-api-worker"):
        lacks = api_path_has(unit, ["restic", "rclone"])
        if lacks:
            raise Fail(f"{unit} has no {' and no '.join(lacks)} on its PATH: this server was installed from an image older than the "
                       "backups to Backblaze (the backend's nixos/sp-backup.nix, req 205). Install it again from a new stick — "
                       "the line that wrote the old one makes a new one from the public repo")
    show("restic and rclone are on the API's PATH ✓")

    # 2. what it backs up to now
    c = gql(token, CONFIG_Q)["backup"]["configuration"]
    same = c["provider"] == "BACKBLAZE" and c["locationId"] == cfg["bucket_id"]
    if c["isInitialized"] and not same:
        where = f"{c['provider']} {c['locationName'] or ''}".strip()
        raise Fail(f"this server backs up to {where} already. dash does not move a server's backups: remove that in the app "
                   "(Backups ▸ the menu ▸ reset the backups' settings) and run this step again")
    if same and c["isInitialized"]:
        show(f"it backs up to {cfg['bucket_name']} already: it gets the new key for that bucket")
    repo = {"provider": "BACKBLAZE", "locationId": cfg["bucket_id"], "locationName": cfg["bucket_name"],
            "login": cfg["key_id"], "password": cfg["key"]}

    # 3a. existing backups: joined with their encryption key
    if cfg["mode"] == "attach":
        repo["localSecret"] = cfg["secret"]
        try:
            r = gql(token, INIT_M, {"r": repo})["backup"]["initializeRepository"]
        except Fail as e:
            if "wrong password" in str(e) or "no key found" in str(e):
                raise Fail(f"the encryption key given does not open the backups in {cfg['bucket_name']} (restic: wrong password). "
                           "Nothing was changed on Backblaze") from None
            raise
        if not r["success"]:
            raise Fail(f"initializeRepository: {r['code']} {r['message']}")
        # a wrong key is not refused by initializeRepository itself (2026-12-10, API 3.9.2): the API then calls the repository
        # not initialized (restic check fails) and lists no snapshot, where the bucket holds some — counted at Backblaze before
        try:
            gql(token, "mutation { backup { forceSnapshotsReload { success } } }")
            wrong = False
        except Fail as e:
            wrong = "wrong password" in str(e) or "no key found" in str(e)
            if not wrong:
                raise
        ok = gql(token, CONFIG_Q)["backup"]["configuration"]["isInitialized"]
        snaps = [] if wrong else gql(token, SNAPS_Q)["backup"]["allSnapshots"]
        if wrong or not ok or (not snaps and cfg.get("expect_snapshots", 0) > 0):
            raise Fail(f"the encryption key given does not open the backups in {cfg['bucket_name']} (restic: wrong password) — the server "
                       f"cannot read them; nothing was changed at Backblaze. Run the step again with their key (your KeePass database: "
                       f"\"SelfPrivacy backups {cfg['bucket_name']}\")")
        by = {}
        for s in snaps:
            by.setdefault(s["service"]["id"], []).append(s["createdAt"])
        show(f"joined the backups in {cfg['bucket_name']} with their encryption key ✓ — {len(snaps)} snapshot(s): " +
             ", ".join(f"{k} {len(v)} (newest {max(v)[:16].replace('T', ' ')})" for k, v in sorted(by.items())))
        show("automatic backups stay as they are (a new server: off) until you have restored what you need — in the app: "
             "Backups ▸ a snapshot ▸ Restore; then switch them on there (Backups ▸ Automatic backups)")
        print(f"[sp-result] mode=attach snapshots={len(snaps)}", flush=True)
        return 0

    # 3b. new backups: the repository made, its key read back, every day from now on, a first one now
    if same and c["isInitialized"]:
        raise Fail(f"this server already backs up to {cfg['bucket_name']}, but dash found no repository in that bucket")
    r = gql(token, INIT_M, {"r": repo})["backup"]["initializeRepository"]
    if not r["success"] or not (r.get("configuration") or {}).get("isInitialized"):
        raise Fail(f"initializeRepository did not make the repository: {r['code']} {r['message']}")
    show(f"the repository is made in {cfg['bucket_name']}, encrypted on this server ✓")
    key = gql(token, "query { backup { configuration { encryptionKey } } }")["backup"]["configuration"]["encryptionKey"]
    print("[sp-secret] " + key, flush=True)
    q = cfg["quotas"]
    gql(token, "mutation($p: Int) { backup { setAutobackupPeriod(period: $p) { success } } }", {"p": cfg["period_min"]})
    r = gql(token, """mutation($q: AutobackupQuotasInput!) { backup { setAutobackupQuotas(quotas: $q) { success message
      configuration { autobackupPeriod autobackupQuotas { last daily weekly monthly yearly } } } } }""", {"q": q})["backup"]["setAutobackupQuotas"]
    if not r["success"]:
        raise Fail(f"setAutobackupQuotas: {r['message']}")
    got = r["configuration"]
    show(f"automatic backups every {got['autobackupPeriod']} minutes ✓ — kept: the last {q['last']} by hand, "
         f"{q['daily']} daily, {q['weekly']} weekly, {q['monthly']} monthly, {q['yearly']} yearly")
    r = gql(token, """mutation { backup { startBackup(serviceId: "selfprivacy-api") { success message code job { uid } } } }""")
    r = r["backup"]["startBackup"]
    if not r["success"] or not r.get("job"):
        raise Fail(f"startBackup: {r['code']} {r['message']}")
    uid, t0, last = r["job"]["uid"], time.time(), None
    while True:
        jobs = gql(token, "query { jobs { getJobs { uid status statusText progress error } } }")["jobs"]["getJobs"]
        j = next((x for x in jobs if x["uid"] == uid), None)
        if j and j["status"] == "FINISHED":
            break
        if j and j["status"] == "ERROR":
            raise Fail(f"the first backup failed: {j['error'] or j['statusText']}")
        if j and (j["statusText"], j["progress"]) != last:
            last = (j["statusText"], j["progress"])
            show(f"   first backup: {j['statusText'] or j['status']} {j['progress'] or 0}%")
        if time.time() - t0 > BACKUP_WAIT_S:
            raise Fail(f"the first backup did not finish within {BACKUP_WAIT_S // 60} minutes (last: {last})")
        time.sleep(2)
    snaps = [s for s in gql(token, SNAPS_Q)["backup"]["allSnapshots"] if s["service"]["id"] == "selfprivacy-api"]
    if not snaps:
        raise Fail("the first backup finished, but the server lists no snapshot of its settings")
    show(f"first backup of the server's settings (selfprivacy-api) done in {time.time() - t0:.0f} s ✓ — snapshot {snaps[-1]['id']}")
    print(f"[sp-result] mode=new snapshots={len(snaps)}", flush=True)
    return 0
