#!/usr/bin/env python3
"""req 205 — the backups to Backblaze without a Backblaze account, a server or the internet: a pretend B2 (tools/b2_standin.py, in this
process, over real HTTP) answers what tools/b2_api.py asks; dash's own backblaze_setup and
backblaze_after run that very tool (subprocesses); tools/add_backup.py talks to a pretend server (SP_BACKUP_SSH: a small
script that plays the server's side of the stream).
Shown: Backblaze's API looked at first; the master key accepted, a key limited to one bucket or without the rights to make
keys refused — and why; the server's bucket made (private, hidden files kept 30 days, the domain in its bucket info) or found
again by the domain, never two; an earlier server's backups found (restic's config, its snapshots counted); the server's key
limited to that one bucket with the app's rights (not delete); old server keys pruned, a key no server took deleted; the
backups' encryption key from KeePass, a kept file or asked — or, for new backups, saved into KeePass after the step (the
real keepassxc-cli, where installed, on a throwaway database); the shapes of what is pasted; `--backup` on the install line
only; and nothing printed holds a key.
The whole chain with a real server (restic, rclone, the API, a restore) is tools/test_backup_vm.sh.

    python3 tools/test_backup.py ./dash"""
import contextlib, importlib.machinery, importlib.util, io, json, os, re, shutil, socket, stat, subprocess, sys, tempfile, types
sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import b2_api as A
import b2_standin as S

bad = 0


def check(what, ok, more=""):
    global bad
    bad += not ok
    print(("ok   " if ok else "FAIL ") + what + ("" if ok or not more else f"  [{str(more)[:700]}]"))


srv, b2 = S.serve()
os.environ["SP_B2_API"] = b2.base
os.environ["SP_COLOR"] = "0"
M = b2.master()                                     # made up when the stand-in started
TMP = tempfile.mkdtemp(prefix="sp-b2-test.")
SAID = []                                           # everything the tools and dash printed — no key may be in it


def tool(*argv, kid=None, key=None):
    """b2_api.py as dash runs it: (exit code, stdout, stderr)."""
    env = dict(os.environ, B2_KEY_ID=kid if kid is not None else M["keyId"], B2_APP_KEY=key if key is not None else M["key"])
    r = subprocess.run([sys.executable, os.path.join(HERE, "b2_api.py")] + list(argv), env=env, capture_output=True, text=True)
    SAID.extend([r.stderr] if argv[0] == "mint" else [r.stdout, r.stderr])   # (mint's stdout is the key, for dash: never shown)
    return r.returncode, r.stdout, r.stderr


def buckets_of(domain):
    return [bid for bid, b in b2.buckets.items() if b["info"].get(A.DOMAIN_INFO) == domain]


def server_keys():
    return {k: v for k, v in b2.keys.items() if v["name"].startswith("selfprivacy-server-")}


def fill(bid, snaps):
    """A restic repository in the bucket, as restic leaves it: its config, keys/, data/ and one file per snapshot."""
    b2.add_version(bid, "config", "upload", b"x" * 155)
    b2.add_version(bid, "keys/" + "a" * 64, "upload", b"k")
    b2.add_version(bid, "data/00/" + "0" * 64, "upload", b"d")
    for i in range(snaps):
        b2.add_version(bid, f"snapshots/{i:064x}", "upload", b"s")


print("== 1. look: does Backblaze's API answer from this network?")
rc, out, err = tool("look", kid="", key="")
check("the stand-in answers: exit 0, said (a sign-in without a key, refused — that refusal is the answer)", rc == 0 and "answers" in err, err)
s = socket.socket(); s.bind(("127.0.0.1", 0)); dead = s.getsockname()[1]; s.close()
os.environ["SP_B2_API"] = f"http://127.0.0.1:{dead}"
rc, out, err = tool("look")
check("nothing answers: exit 3, said that the server will need it too", rc == 3 and "does not answer" in err and "server will need it" in err, err)
rc, out, err = tool("setup", "--domain", "example.org")
check("…and setup on a dead address: exit 3, nothing on stdout", rc == 3 and out == "", err)
os.environ["SP_B2_API"] = b2.base

print("== 2. the key: refused, too weak, or the master key")
rc, out, err = tool("setup", "--domain", "example.org", kid="")
check("no key in the environment: exit 1, said where it comes from", rc == 1 and "environment" in err and out == "", err)
wrong = "K005" + "Wr0ngWr0ng" + "Wr0ngWr0ngWr0ngWr0ng1"
rc, out, err = tool("setup", "--domain", "example.org", key=wrong)
check("a wrong applicationKey: exit 1, 'does not accept', where to make the master key again — no bucket made",
      rc == 1 and "does not accept" in err and "Generate New Master Application Key" in err and not b2.buckets and wrong not in err, err)
RO_ID, RO_KEY = "0051234567" + "890abcdef0123456", "K005" + "ReadOnlyReadOnly" + "ReadOnly12345"
b2.keys[RO_ID] = {"key": RO_KEY, "caps": ["listBuckets", "listFiles", "readFiles"], "bucket": None, "name": "mine", "prefix": None}
rc, out, err = tool("setup", "--domain", "example.org", kid=RO_ID, key=RO_KEY)
check("a key made with 'Add a New Application Key' (cannot make keys): exit 1, names what it may not do and asks for the MASTER key",
      rc == 1 and "listKeys" in err and "writeKeys" in err and "MASTER" in err and not b2.buckets, err)

print("== 3. setup with the master key: the server's bucket made, then found again")
rc, out, err = tool("setup", "--domain", "example.org")
info = json.loads(out.strip().splitlines()[-1]) if rc == 0 else {}
bid = info.get("bucketId")
bk = b2.buckets.get(bid) or {}
check("made: one JSON line on stdout (bucket, made, no repository, no snapshot, no old key), the rest on stderr",
      rc == 0 and len(out.strip().splitlines()) == 1 and info.get("made") is True and info.get("repo") is False
      and info.get("snapshots") == 0 and info.get("oldKeys") == 0 and "made the backups' bucket" in err, out + err)
check("…private, its name sp-<domain>-<8 hex>, the domain in its bucket info, a hidden file deleted after 30 days",
      bk.get("type") == "allPrivate" and re.fullmatch(r"sp-example-org-[0-9a-f]{8}", bk.get("name", "")) is not None
      and bk.get("info") == {A.DOMAIN_INFO: "example.org"}
      and (bk.get("lifecycle") or [{}])[0].get("daysFromHidingToDeleting") == 30, bk)
check("a long domain still gives a name B2 takes (at most 50: letters, digits, dashes)",
      all(re.fullmatch(r"[a-z0-9-]{6,50}", A.bucket_name_for(dm)) for dm in ("a.b", "x" * 80 + ".example.org", "Sub.Domain.Example.ORG")))
rc, out, err = tool("setup", "--domain", "example.org")
again = json.loads(out.strip().splitlines()[-1]) if rc == 0 else {}
check("run again: the same bucket found by the domain (made false) — never a second one",
      rc == 0 and again.get("bucketId") == bid and again.get("made") is False and len(buckets_of("example.org")) == 1, out + err)
rc, out, err = tool("setup", "--domain", "other.example.net")
check("another domain: a bucket of its own", rc == 0 and len(buckets_of("other.example.net")) == 1 and len(b2.buckets) == 2, err)

print("== 4. the server's key: limited to its bucket, the app's rights")
rc, out, err = tool("mint", "--bucket-id", bid)
sk = json.loads(out) if rc == 0 else {}
k = b2.keys.get(sk.get("keyId")) or {}
check("mint: {keyId, key} on stdout, nothing on stderr", rc == 0 and set(sk) == {"keyId", "key"} and err == "", out + err)
check("…limited to this one bucket, list/read/write files — not delete — named selfprivacy-server-<bucket>",
      k.get("bucket") == bid and sorted(k.get("caps") or []) == sorted(A.SERVER_CAPS) and "deleteFiles" not in k.get("caps", [])
      and k.get("name") == f"selfprivacy-server-{bk.get('name')}", k)
rc, out, err = tool("count", "--bucket-id", bid, kid=sk.get("keyId"), key=sk.get("key"))
check("count with the server's key: its own bucket", rc == 0 and json.loads(out) == {"repo": False, "snapshots": 0}, out + err)
other = buckets_of("other.example.net")[0]
rc, out, err = tool("count", "--bucket-id", other, kid=sk.get("keyId"), key=sk.get("key"))
check("…but not another bucket (refused by Backblaze, exit 1)", rc == 1 and "unauthorized" in err, out + err)
rc, out, err = tool("setup", "--domain", "example.org", kid=sk.get("keyId"), key=sk.get("key"))
check("the server's key given as the master key: refused, 'limited to one bucket', asks for the master key",
      rc == 1 and "limited to one bucket" in err and "MASTER" in err, err)
rc, out, err = tool("mint", "--bucket-id", "0" * 24)
check("mint for a bucket that is not there: exit 1, no key made", rc == 1 and "no bucket" in err and len(server_keys()) == 1, err)

print("== 5. an earlier server's backups; the keys it had")
fill(bid, 2)
rc, out, err = tool("setup", "--domain", "example.org")
j = json.loads(out.strip().splitlines()[-1]) if rc == 0 else {}
check("setup sees restic's repository and counts its 2 snapshots; the old server's key is counted",
      j.get("repo") is True and j.get("snapshots") == 2 and j.get("oldKeys") == 1 and "earlier server" in err, out + err)
b2.add_version(bid, f"snapshots/{1:064x}", "hide")                   # restic forgot it: rclone hides the file
rc, out, err = tool("count", "--bucket-id", bid)
check("a hidden (deleted) snapshot is not counted", json.loads(out) == {"repo": True, "snapshots": 1}, out)
rc, out, err = tool("mint", "--bucket-id", bid)
sk2 = json.loads(out)
rc, out, err = tool("prune", "--bucket-id", bid, "--keep", sk2["keyId"])
check("prune: the earlier server's key deleted, the new one kept, the other bucket's untouched",
      rc == 0 and "1 deleted" in err and sk["keyId"] not in b2.keys and sk2["keyId"] in b2.keys and M["keyId"] in b2.keys, err)
rc, out, err = tool("prune", "--bucket-id", bid, "--keep", sk2["keyId"])
check("prune again: nothing left to delete, said", rc == 0 and "only the server's own" in err, err)
rc, out, err = tool("drop", "--key-id", sk2["keyId"])
check("drop: that one key deleted", rc == 0 and sk2["keyId"] not in b2.keys, err)

print("== 6. a bucket that would be wrong to use")
twin = b2.call("b2_create_bucket", b2.authorize("Basic " + __import__("base64").b64encode(f"{M['keyId']}:{M['key']}".encode()).decode())[1],
               {"accountId": M["accountId"], "bucketName": "sp-example-org-twin0000", "bucketType": "allPrivate",
                "bucketInfo": {A.DOMAIN_INFO: "example.org"}}, 3)
n0 = len(b2.buckets)
rc, out, err = tool("setup", "--domain", "example.org")
check("two buckets say they hold example.org's backups: exit 1, both named, nothing made", rc == 1 and "2 buckets" in err
      and "sp-example-org-twin0000" in err and len(b2.buckets) == n0 and out == "", err)
del b2.buckets[twin["bucketId"]]
b2.buckets[bid]["type"] = "allPublic"
rc, out, err = tool("setup", "--domain", "example.org")
check("the bucket is public: exit 1, 'make it Private'", rc == 1 and "Make it Private" in err, err)
b2.buckets[bid]["type"] = "allPrivate"
check("nothing printed so far holds the master key, a server key or a made-up wrong one",
      not any(x in "".join(SAID) for x in (M["key"], sk["key"], sk2["key"], wrong, RO_KEY)))

print("== 7. what is pasted: the shapes")
import importlib.machinery as _im
dpath = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(HERE), "dash")
loader = _im.SourceFileLoader("dash_under_test", dpath)
d = importlib.util.module_from_spec(importlib.util.spec_from_loader("dash_under_test", loader)); loader.exec_module(d)
d.RUN_LOGS = tempfile.mkdtemp(prefix="dash-run-logs-", dir=TMP)   # (req 216: the runs below keep their logs there — never in the real folder)
K12, K25, APP = "a1b2c3d4" + "e5f6", "0051a2b3c4d5e6f7" + "a8b9c0d1e", "K005" + "AbCdEfGhIjKlMnOp" + "QrStUvWxYz0"
check("keyID: 12 hex (the master key's) and 25 hex taken; 'keyID: …' as copied from the page, the label dropped",
      d.b2_key_id(K12) == (K12, None) and d.b2_key_id(K25) == (K25, None) and d.b2_key_id("keyID: " + K12) == (K12, None)
      and d.b2_key_id(f"  {K12}\n") == (K12, None))
v, why = d.b2_key_id(APP)
check("keyID: the applicationKey pasted instead — said so, and what was pasted is not repeated", v is None and "applicationKey" in why and APP not in why, why)
check("keyID: cut off, or not hex — refused", d.b2_key_id(K12[:-1])[0] is None and d.b2_key_id("zz" + K12[2:])[0] is None and d.b2_key_id("")[0] is None)
check("applicationKey: taken; 'applicationKey: …' label dropped", d.b2_app_key(APP) == (APP, None) and d.b2_app_key("applicationKey: " + APP) == (APP, None))
v, why = d.b2_app_key(K25)
check("applicationKey: the keyID pasted instead — said so", v is None and "keyID" in why and K25 not in why, why)
check("applicationKey: a space inside, or cut very short — refused", d.b2_app_key(APP[:10] + " " + APP[10:])[0] is None and d.b2_app_key(APP[:12])[0] is None)
SECRET = "Bk" + "x" * 170 + "Q9" + "y" * 168
check("the backups' encryption key: one long word taken; with a space, or short, refused",
      d.backup_secret(SECRET) == (SECRET, None) and d.backup_secret("two words " + SECRET)[0] is None and d.backup_secret("short")[0] is None)
check("ASK_CHECKS knows all three; SECRET_ENV hides the master key, the server's key and the backups' key",
      all(x in d.ASK_CHECKS for x in ("b2_key_id", "b2_app_key", "backup_secret"))
      and all(x in d.SECRET_ENV for x in ("B2_APP_KEY", "B2_SERVER_KEY", "SP_BACKUP_SECRET")))

print("== 8. the catalog entry")
cat = d.load_catalog()
e = d.entry_by_id(cat, "backup.backblaze")
check("backup.backblaze: category backup, on box setups, needs the box, runs tools/add_backup.py with --key and --ip",
      bool(e) and e["category"] == "backup" and e.get("needs_box") is True and "tools/add_backup.py" in e["cmd"]
      and "--key" in e["cmd"] and "--ip" in e["cmd"] and e.get("setups") and not any("vm" in x for x in e["setups"]), e)
asks = {a["env"]: a for a in (e or {}).get("asks") or []}
check("…asks the master keyID and applicationKey hidden (or from KeePass: 'Backblaze keyID' / 'Backblaze applicationKey'), never on the stick",
      set(asks) == {"B2_KEY_ID", "B2_APP_KEY"} and asks["B2_KEY_ID"].get("keepass") == "Backblaze keyID"
      and asks["B2_APP_KEY"].get("keepass") == "Backblaze applicationKey" and all(a.get("stick") is False for a in asks.values())
      and asks["B2_KEY_ID"].get("check") == "b2_key_id" and asks["B2_APP_KEY"].get("check") == "b2_app_key", asks)
check("…looks at Backblaze first and sets up with tools/b2_api.py; the image must hold nixos/sp-backup.nix and its first-start switch-on",
      e.get("look_first") == "tools/b2_api.py" and e.get("api_setup") == "tools/b2_api.py"
      and e.get("image_needs") == ["nixos/sp-backup.nix", "nixos/sp-backup-setup.py"])
check("…and on an install line its step only looks (req 193: tools/check_backup.py — no secret over SSH)",
      e.get("stick_cmd", "").startswith("python3 tools/check_backup.py ") and "B2_" not in e.get("stick_cmd", "") and "SECRET" not in e.get("stick_cmd", ""))
check("…in dash's list of every entry (so `./dash run backup.backblaze` finds it) and in the matrix page's",
      any(x["id"] == "backup.backblaze" for x in d.all_entries(cat)) and "CAT.backups" in open(os.path.join(os.path.dirname(dpath), "app_matrix.js")).read())

print("== 9. dash's backblaze_setup with the real tool (subprocesses) — new backups")
d.BACKUP_KEYS_DIR = os.path.join(TMP, "backup-keys")
d._B2_MINTED.clear(); d._B2_RUNS.clear()
for x in list(b2.buckets):
    if b2.buckets[x]["info"].get(A.DOMAIN_INFO) == "fresh.example.org":
        del b2.buckets[x]


class FakeKP:
    def __init__(self, entries=None, add_ok=True):
        self.entries, self.added, self.add_ok = dict(entries or {}), [], add_ok

    def open(self):
        return True

    def get(self, title):
        v = self.entries.get(title)
        return (v, title) if v else (None, f'no entry titled "{title}"')

    def add(self, title, pw, username="", notes=""):
        self.added.append((title, pw, username, notes))
        if not self.add_ok:
            return False, "the database is locked by another program"
        self.entries[title] = pw
        return True, None


def runner(a, env):
    r = subprocess.run(a, env=env, capture_output=True, text=True)
    SAID.extend([r.stderr] if "mint" in a else [r.stdout, r.stderr])
    return r


def setup(env, **kw):
    said = []
    got = d.backblaze_setup(kw.pop("args", types.SimpleNamespace(to_usb=None)), e, env, run=runner, out=said.append, **kw)
    SAID.extend(said)
    return got, said


MASTER = [f"B2_KEY_ID={M['keyId']}", f"B2_APP_KEY={M['key']}"]
got, said = setup(["KEY=/k"] + MASTER, argv=["run", "backup.backblaze"])
check("no DOMAIN: nothing done, said how to give it", got is None and any("--env DOMAIN=" in x for x in said) and not d._B2_MINTED, said)
got, said = setup(["DOMAIN=fresh.example.org"])
check("no master key: nothing done", got is None and not d._B2_MINTED, said)
got, said = setup(["DOMAIN=fresh.example.org", f"B2_KEY_ID={M['keyId']}", f"B2_APP_KEY={wrong}"],
                  args=types.SimpleNamespace(to_usb="/dev/sdz"), argv=["run", "install", "--to-usb", "/dev/sdz"])
check("a wrong master key: None, the stick not written, the same line to run again", got is None
      and any("/dev/sdz not written" in x for x in said) and any("./dash run install --to-usb /dev/sdz" in x for x in said), said)
kp = FakeKP()
got, said = setup(["KEY=/k", "DOMAIN=fresh.example.org"] + MASTER, kp=kp)
g = dict(kv.split("=", 1) for kv in got or [])
fbid = (buckets_of("fresh.example.org") or [None])[0]
check("new backups: the env holds the bucket, the server's key, mode new, the key file in BACKUP_KEYS_DIR — and no master key",
      got is not None and g.get("B2_BUCKET_ID") == fbid and g.get("SP_BACKUP_MODE") == "new"
      and g.get("SP_BACKUP_KEY_FILE", "").startswith(d.BACKUP_KEYS_DIR + os.sep) and "B2_KEY_ID" not in g and "B2_APP_KEY" not in g
      and g.get("KEY") == "/k" and g.get("DOMAIN") == "fresh.example.org", got)
check("…the server's key is a real key at 'Backblaze', limited to that bucket; the folder for the key file is yours only (0700)",
      b2.keys.get(g.get("B2_SERVER_KEY_ID"), {}).get("bucket") == fbid and b2.keys[g["B2_SERVER_KEY_ID"]]["key"] == g.get("B2_SERVER_KEY")
      and stat.S_IMODE(os.stat(d.BACKUP_KEYS_DIR).st_mode) == 0o700, g)
check("…remembered for after the step, and to be deleted if no server takes it", len(d._B2_MINTED) == 1 and "backup.backblaze" in d._B2_RUNS)
d.backblaze_after("backup.backblaze", {"status": "fail"}, kp=kp, run=lambda a, env: runner(a, env).returncode, out=SAID.append)
check("the master key, accepted by Backblaze, is saved in KeePass at once: 'Backblaze keyID' and 'Backblaze applicationKey'",
      [(t, v) for t, v, *_ in kp.added] == [("Backblaze keyID", M["keyId"]), ("Backblaze applicationKey", M["key"])], [x[0] for x in kp.added])
check("the step failed before the server made anything: no key file, no encryption key put in KeePass, nothing pruned",
      not any(t.startswith("SelfPrivacy backups") for t, *_ in kp.added) and g["B2_SERVER_KEY_ID"] in b2.keys and len(d._B2_MINTED) == 1)
said = []
d.b2_drop_minted(run=lambda a, env: runner(a, env).returncode, out=said.append)
check("when the run ends, the key no server took is deleted at Backblaze", g["B2_SERVER_KEY_ID"] not in b2.keys and not d._B2_MINTED
      and any("deleted" in x for x in said), said)

print("== 10. … the step passed: the encryption key into KeePass, the old keys pruned")
old = json.loads(tool("mint", "--bucket-id", fbid)[1])["keyId"]                 # a key an earlier run left for this bucket
got, said = setup(["KEY=/k", "DOMAIN=fresh.example.org"] + MASTER, kp=kp)
g = dict(kv.split("=", 1) for kv in got)
with open(g["SP_BACKUP_KEY_FILE"], "w") as f:                                   # what add_backup.py writes
    f.write(SECRET + "\n")
said = []
d.backblaze_after("backup.backblaze", {"status": "pass"}, kp=kp, run=lambda a, env: runner(a, env).returncode, out=said.append)
SAID.extend(said)
title = d.backup_title(b2.buckets[fbid]["name"])
check("the key is saved as a NEW KeePass entry 'SelfPrivacy backups <bucket>', user name the domain, a note on what it opens",
      kp.added and kp.added[-1][0] == title and kp.added[-1][1] == SECRET and kp.added[-1][2] == "fresh.example.org"
      and "fresh.example.org" in kp.added[-1][3] and title.startswith("SelfPrivacy backups sp-fresh-example-org-"), kp.added)
check("…then the file is removed, and dash says where the key is", not os.path.exists(g["SP_BACKUP_KEY_FILE"])
      and any("saved in your KeePass database" in x for x in said), said)
check("…the server's key is the server's now (not deleted at exit); the earlier run's key is pruned",
      not d._B2_MINTED and g["B2_SERVER_KEY_ID"] in b2.keys and old not in b2.keys)

print("== 11. … without KeePass, or KeePass refusing: the key stays in the file, and dash says so")
for x in list(b2.buckets):
    if b2.buckets[x]["info"].get(A.DOMAIN_INFO) == "fresh.example.org":
        del b2.buckets[x]
got, said = setup(["KEY=/k", "DOMAIN=fresh.example.org"] + MASTER)
g = dict(kv.split("=", 1) for kv in got)
with open(g["SP_BACKUP_KEY_FILE"], "w") as f:
    f.write(SECRET + "\n")
said = []
d.backblaze_after("backup.backblaze", {"status": "pass"}, run=lambda a, env: runner(a, env).returncode, out=said.append)
SAID.extend(said)
check("no --keepass: the file stays, dash names it and the KeePass title to give it", os.path.isfile(g["SP_BACKUP_KEY_FILE"])
      and any(g["SP_BACKUP_KEY_FILE"] in x and "SelfPrivacy backups" in x for x in said), said)
kf1 = g["SP_BACKUP_KEY_FILE"]
os.remove(kf1)
for x in list(b2.buckets):
    if b2.buckets[x]["info"].get(A.DOMAIN_INFO) == "fresh.example.org":
        del b2.buckets[x]
locked = FakeKP(add_ok=False)
got, said = setup(["KEY=/k", "DOMAIN=fresh.example.org"] + MASTER, kp=locked)
g = dict(kv.split("=", 1) for kv in got)
with open(g["SP_BACKUP_KEY_FILE"], "w") as f:
    f.write(SECRET + "\n")
said = []
d.backblaze_after("backup.backblaze", {"status": "pass"}, kp=locked, run=lambda a, env: runner(a, env).returncode, out=said.append)
SAID.extend(said)
check("KeePass refuses the entry: the file stays, dash says it could NOT be saved and why", os.path.isfile(g["SP_BACKUP_KEY_FILE"])
      and any("could NOT be saved" in x and "locked" in x for x in said), said)
kf2 = g["SP_BACKUP_KEY_FILE"]

print("== 12. a new server for backups that are there: their encryption key — KeePass, the kept file, or asked")
fbid = buckets_of("fresh.example.org")[0]
fill(fbid, 3)
fname = b2.buckets[fbid]["name"]
got, said = setup(["KEY=/k", "DOMAIN=fresh.example.org"] + MASTER, kp=FakeKP({d.backup_title(fname): SECRET}))
g = dict(kv.split("=", 1) for kv in got or [])
check("from KeePass: mode attach, the key in the env (for the server only), said how long it is — not what it is",
      g.get("SP_BACKUP_MODE") == "attach" and g.get("SP_BACKUP_SECRET") == SECRET and "SP_BACKUP_KEY_FILE" not in g
      and any("from your KeePass database" in x and str(len(SECRET)) in x for x in said), said)
d._B2_RUNS.clear()
got, said = setup(["KEY=/k", "DOMAIN=fresh.example.org"] + MASTER, kp=FakeKP())
g = dict(kv.split("=", 1) for kv in got or [])
check("not in KeePass, but the file dash kept: taken from there", g.get("SP_BACKUP_SECRET") == SECRET and os.path.isfile(kf2)
      and any("from the file dash kept" in x for x in said), said)
os.remove(kf2)
d._B2_RUNS.clear()
asked = []
got, said = setup(["KEY=/k", "DOMAIN=fresh.example.org"] + MASTER, ask_secret=lambda q: asked.append(q) or ["oops two", SECRET][len(asked) - 1], isatty=True)
g = dict(kv.split("=", 1) for kv in got or [])
check("neither: asked hidden — a wrong shape re-asked — then taken", g.get("SP_BACKUP_SECRET") == SECRET and len(asked) == 2
      and any("earlier server" in x for x in said), said)
d._B2_RUNS.clear(); d.b2_drop_minted(run=lambda a, env: runner(a, env).returncode, out=SAID.append)
n_keys = len(server_keys())
got, said = setup(["KEY=/k", "DOMAIN=fresh.example.org"] + MASTER, ask_secret=lambda q: "", isatty=True)
check("asked, and left blank: nothing done (no server key made), and what to do if the key is lost for good",
      got is None and len(server_keys()) == n_keys and not d._B2_MINTED and any("lost for good" in x for x in said), said)

print("== 13. new backups, but KeePass already holds a key for that bucket / a stale file is there")
for x in list(b2.buckets):
    if b2.buckets[x]["info"].get(A.DOMAIN_INFO) == "fresh.example.org":
        b2.files[x] = []                                                       # emptied at Backblaze
got, said = setup(["KEY=/k", "DOMAIN=fresh.example.org"] + MASTER, kp=FakeKP({d.backup_title(fname): SECRET}))
check("KeePass holds 'SelfPrivacy backups <bucket>' but the bucket is empty: refused (dash never changes an entry), no key made",
      got is None and len(server_keys()) == n_keys and any("never changes an entry" in x for x in said), said)
stale = d.backup_keyfile(fname)
with open(stale, "w") as f:
    f.write("old\n")
got, said = setup(["KEY=/k", "DOMAIN=fresh.example.org"] + MASTER)
aside = [x for x in os.listdir(d.BACKUP_KEYS_DIR) if x.startswith(os.path.basename(stale) + ".unused-")]
check("a stale key file for an empty bucket: moved aside (never overwritten), said", got is not None and not os.path.exists(stale)
      and len(aside) == 1 and any("moved to" in x for x in said), said)
d._B2_RUNS.clear(); d.b2_drop_minted(run=lambda a, env: runner(a, env).returncode, out=SAID.append)

print("== 14. the step itself (tools/add_backup.py) against a pretend server")
FAKE = os.path.join(TMP, "fake_server.py")
with open(FAKE, "w") as f:
    f.write(r'''import base64, json, os, re, sys
prog = sys.stdin.read()
cfg = json.loads(base64.b64decode(re.search(r"b64decode\('([^']+)'\)", prog).group(1)))
open(os.environ["FAKE_GOT"], "w").write(json.dumps({"argv": sys.argv, "cfg": cfg, "has_main": "def main(" in prog}))
for line in os.environ["FAKE_SAY"].split("|"):
    print(line.replace("<SECRET>", os.environ.get("FAKE_SECRET", "")), flush=True)
sys.exit(int(os.environ.get("FAKE_RC", "0")))
''')
GOT = os.path.join(TMP, "got.json")
for x in list(b2.buckets):
    if b2.buckets[x]["info"].get(A.DOMAIN_INFO) == "step.example.org":
        del b2.buckets[x]
rc, out, err = tool("setup", "--domain", "step.example.org")
sbid = json.loads(out)["bucketId"]
sname = b2.buckets[sbid]["name"]
ssk = json.loads(tool("mint", "--bucket-id", sbid)[1])


def step(mode, say, extra=None, rc_server=0):
    env = dict(os.environ, DOMAIN="step.example.org", SP_BACKUP_MODE=mode, B2_BUCKET_ID=sbid, B2_BUCKET_NAME=sname,
               B2_SERVER_KEY_ID=ssk["keyId"], B2_SERVER_KEY=ssk["key"], SP_BACKUP_SSH=f"{sys.executable} {FAKE}",
               FAKE_GOT=GOT, FAKE_SAY="|".join(say), FAKE_SECRET=SECRET, FAKE_RC=str(rc_server), **(extra or {}))
    r = subprocess.run([sys.executable, os.path.join(HERE, "add_backup.py"), "--key", "/k", "--ip", "192.0.2.10"], env=env,
                       capture_output=True, text=True)
    SAID.extend([r.stdout, r.stderr])
    return r.returncode, r.stdout + r.stderr


KF = os.path.join(TMP, "step.key")
rc, out = step("new", ["[sp] the repository made", "[sp-secret] <SECRET>", "[sp-result] mode=new snapshots=1"], {"SP_BACKUP_KEY_FILE": KF})
got = json.load(open(GOT))
check("the bucket holds no snapshot after the server said it backed up: exit 1 — the pass test is from THIS computer",
      rc == 1 and "holds no repository" in out, out)
check("…the program and its settings (the server's key) went over the stream; its command line holds no key",
      got["has_main"] and got["cfg"]["key"] == ssk["key"] and got["cfg"]["period_min"] == 1440 and got["cfg"]["mode"] == "new"
      and ssk["key"] not in " ".join(got["argv"]), got["argv"])
check("…the encryption key the server made: in the key file, yours only (0600), never shown",
      open(KF).read().strip() == SECRET and stat.S_IMODE(os.stat(KF).st_mode) == 0o600 and SECRET not in out and "never shown" in out, out)
fill(sbid, 1)
os.remove(KF)
rc, out = step("new", ["[sp-secret] <SECRET>", "[sp-result] mode=new snapshots=1"], {"SP_BACKUP_KEY_FILE": KF})
check("the snapshot is at Backblaze, seen with the server's key: exit 0, 'on, every day'", rc == 0 and "1 snapshot(s)" in out
      and "every day" in out and SECRET not in out, out)
rc, out = step("new", ["[sp-secret] <SECRET>"], {"SP_BACKUP_KEY_FILE": KF})
others = [x for x in os.listdir(TMP) if x.startswith("step.key.")]
check("a key file there already: never written over — the new key kept beside it, exit 1, both named",
      rc == 1 and open(KF).read().strip() == SECRET and len(others) == 1 and "never writes over" in out, out)
os.remove(KF)
rc, out = step("new", ["[sp-result] mode=new snapshots=1"], {"SP_BACKUP_KEY_FILE": KF})
check("new backups, but no key came back: exit 1 (without it no other server can read them)", rc == 1 and "no encryption key" in out, out)
rc, out = step("new", ["[sp-fail] the API refused: wrong token"], {"SP_BACKUP_KEY_FILE": KF})
check("the server says what failed: exit 1, its words", rc == 1 and "wrong token" in out, out)
rc, out = step("attach", ["[sp-secret] <SECRET>", "[sp-result] mode=attach snapshots=1"], {"SP_BACKUP_SECRET": SECRET})
got = json.load(open(GOT))
check("attach: a key sent back where none was due is refused (exit 1); the secret went over the stream, with the count to expect",
      rc == 1 and "none was due" in out and got["cfg"].get("secret") == SECRET and got["cfg"].get("expect_snapshots") == 1, out)
rc, out = step("attach", ["[sp] joined", "[sp-result] mode=attach snapshots=1"], {"SP_BACKUP_SECRET": SECRET})
check("attach that works: exit 0, 'joined', restore in the app", rc == 0 and "joined" in out and "restored in the app" in out, out)
rc, out = step("new", ["x"], {"SP_BACKUP_KEY_FILE": ""})
check("a setting missing: exit 2, which one", rc == 2 and "SP_BACKUP_KEY_FILE is not set" in out, out)
rc, out = step("new", ["[sp-secret] <SECRET>"], {"SP_BACKUP_KEY_FILE": os.path.join(TMP, "k3.key")}, rc_server=1)
check("the server's side ends badly: exit 1, the code named", rc == 1 and "exit code 1" in out, out)

print("== 14b. on the install line (req 193): the stick carries the keys — new backups get their encryption key from dash, kept first")
for x in list(b2.buckets):
    if b2.buckets[x]["info"].get(A.DOMAIN_INFO) == "stick.example.org":
        del b2.buckets[x]
kpn = FakeKP()
got, said = setup(["KEY=/k", "DOMAIN=stick.example.org"] + MASTER, kp=kpn, on_stick=True)
g = dict(kv.split("=", 1) for kv in got or [])
stitle = d.backup_title(b2.buckets[buckets_of("stick.example.org")[0]]["name"]) if buckets_of("stick.example.org") else None
new_key = g.get("SP_BACKUP_SECRET", "")
check("new backups on a stick: mode new, the encryption key in the env (342 characters, as the API makes it), no key file to read back",
      got is not None and g.get("SP_BACKUP_MODE") == "new" and len(new_key) == 342 and "SP_BACKUP_KEY_FILE" not in g
      and all(k in g for k in d.BACKUP_STICK) and "B2_KEY_ID" not in g and "B2_APP_KEY" not in g, sorted(g))
check("…kept in KeePass BEFORE the stick is written: a new entry 'SelfPrivacy backups <bucket>' with that very key, the domain as user",
      [(t, v, u) for t, v, u, *_ in kpn.added if t.startswith("SelfPrivacy backups")] == [(stitle, new_key, "stick.example.org")], [x[0] for x in kpn.added])
check("…and never shown", new_key not in "\n".join(said) and "saved in your KeePass database" in "\n".join(said), said)
d._B2_RUNS.clear(); d.b2_drop_minted(run=lambda a, env: runner(a, env).returncode, out=SAID.append)
kpe = FakeKP({stitle: SECRET})
got, said = setup(["KEY=/k", "DOMAIN=stick.example.org"] + MASTER, kp=kpe, on_stick=True)
g = dict(kv.split("=", 1) for kv in got or [])
check("KeePass holds a key for that bucket, which holds no backups yet (an install that stopped): that key, no new entry, not refused",
      got is not None and g.get("SP_BACKUP_SECRET") == SECRET and g.get("SP_BACKUP_MODE") == "new"
      and not any(t.startswith("SelfPrivacy backups") for t, *_ in kpe.added), said)
d._B2_RUNS.clear(); d.b2_drop_minted(run=lambda a, env: runner(a, env).returncode, out=SAID.append)
n_keys = len(server_keys())
got, said = setup(["KEY=/k", "DOMAIN=stick.example.org"] + MASTER, kp=FakeKP(add_ok=False), on_stick=True,
                  args=types.SimpleNamespace(to_usb="/dev/sdz"), argv=["run", "install", "--to-usb", "/dev/sdz"])
check("KeePass refuses the new entry: the run stops — the stick not written, no server key made (no key the database lacks rides on it)",
      got is None and len(server_keys()) == n_keys and any("/dev/sdz not written" in x for x in said)
      and any("could not be saved in your KeePass database" in x for x in said), said)
got, said = setup(["KEY=/k", "DOMAIN=stick.example.org"] + MASTER, on_stick=True)
g = dict(kv.split("=", 1) for kv in got or [])
skf = d.backup_keyfile(b2.buckets[g["B2_BUCKET_ID"]]["name"]) if got else ""
check("no KeePass database: the key made all the same, kept in a file only you can read (0600), and said where",
      got is not None and len(g.get("SP_BACKUP_SECRET", "")) == 342 and os.path.isfile(skf) and open(skf).read().strip() == g["SP_BACKUP_SECRET"]
      and stat.S_IMODE(os.stat(skf).st_mode) == 0o600 and any(skf in x for x in said), said)
os.remove(skf)
d._B2_RUNS.clear(); d.b2_drop_minted(run=lambda a, env: runner(a, env).returncode, out=SAID.append)
fill(buckets_of("stick.example.org")[0], 2)
got, said = setup(["KEY=/k", "DOMAIN=stick.example.org"] + MASTER, kp=FakeKP({stitle: SECRET}), on_stick=True)
g = dict(kv.split("=", 1) for kv in got or [])
check("an earlier server's backups on a stick: mode attach, their key from KeePass in the env, as before",
      g.get("SP_BACKUP_MODE") == "attach" and g.get("SP_BACKUP_SECRET") == SECRET, said)
d._B2_RUNS.clear(); d.b2_drop_minted(run=lambda a, env: runner(a, env).returncode, out=SAID.append)

print("== 14c. the install line's step only looks (tools/check_backup.py) — against a pretend server")
LOOKF, LOOKGOT = os.path.join(TMP, "look_server.py"), os.path.join(TMP, "look_got.txt")
with open(LOOKF, "w") as f:
    f.write(r"""import os, sys
open(os.environ["LOOK_GOT"], "a").write(repr(sys.argv[1:]) + "\n")
cmd = sys.argv[-1]
if "journalctl" in cmd:
    print("the server's API answers (version 3.9.2)\nfirst backup of the server's settings (selfprivacy-api): snapshot abc123")
else:
    print(os.environ["LOOK_SAY"].replace("|", "\n"))
""")
cbid = buckets_of("stick.example.org")[0]
cname = b2.buckets[cbid]["name"]
csk = json.loads(tool("mint", "--bucket-id", cbid)[1])


def look(mode, say, **extra):
    open(LOOKGOT, "w").close()
    env = dict(os.environ, DOMAIN="stick.example.org", SP_BACKUP_MODE=mode, B2_BUCKET_ID=cbid, B2_BUCKET_NAME=cname,
               B2_SERVER_KEY_ID=csk["keyId"], B2_SERVER_KEY=csk["key"], SP_BACKUP_SSH=f"{sys.executable} {LOOKF}", LOOK_GOT=LOOKGOT,
               LOOK_SAY="|".join(say), **extra)
    r = subprocess.run([sys.executable, os.path.join(HERE, "check_backup.py"), "--key", "/k", "--ip", "192.0.2.10"], env=env,
                       capture_output=True, text=True, timeout=60)
    SAID.extend([r.stdout, r.stderr])
    return r.returncode, r.stdout + r.stderr


rc, out = look("new", ["state=ok", "mode=new", "snapshots=1", "unit=inactive", "keys=gone"])
sent = open(LOOKGOT).read()
check("the server switched its backups on and the bucket holds its snapshot: exit 0 — the server's lines shown, the count from THIS computer",
      rc == 0 and "first backup of the server's settings" in out and "seen from this computer" in out and "the first one is there" in out, out)
check("…nothing secret went to the server: no key, no encryption key on what was sent over SSH",
      csk["key"] not in sent and SECRET not in sent and "B2_" not in sent, sent)
rc, out = look("new", ["state=failed", "why=the server's API: wrong password or no key found", "unit=failed", "keys=gone"])
check("the server could not: exit 1, its reason", rc == 1 and "wrong password or no key found" in out, out)
rc, out = look("new", ["state=ok", "mode=new", "snapshots=1", "unit=inactive", "keys=on-disk"])
check("the stick's file with the keys still on the server's disk: exit 1, said", rc == 1 and "still on the server's disk" in out, out)
rc, out = look("new", ["unit=inactive", "keys=gone"])
check("no sign of the stick's keys on the server: exit 1, with the step that sets them up over SSH", rc == 1 and "no sign" in out
      and "./dash run backup.backblaze" in out, out)
rc, out = look("attach", ["state=ok", "mode=new", "snapshots=1", "unit=inactive", "keys=gone"])
check("the server set up other backups than meant: exit 1", rc == 1 and "where 'attach' was meant" in out, out)
rc, out = look("new", ["state=working", "why=the server's API does not answer yet", "unit=active", "keys=on-disk"], SP_BACKUP_CHECK_WAIT="0")
check("still at it when the wait is over: exit 1, what it waited for, where to look", rc == 1 and "did not finish" in out
      and "journalctl -u selfprivacy-backup-setup" in out, out)
b2.files[cbid] = []
rc, out = look("new", ["state=ok", "mode=new", "snapshots=1", "unit=inactive", "keys=gone"])
check("the server says yes, but the bucket at Backblaze holds nothing: exit 1 — the pass test is from THIS computer",
      rc == 1 and "holds no repository" in out, out)
rc, out = look("", [])
check("a setting missing: exit 2, which one", rc == 2 and "SP_BACKUP_MODE is not set" in out, out)

print("== 15. the install line: --backup")
ns = types.SimpleNamespace(to_usb="/dev/sdz", domain="example.org", wifi=None, on=None, env=[], reach="cloudflare", name="buy",
                           backup="backblaze", ids=["install"], disk=None, keepass=None, ip=None)
d.derive_install_setup = lambda *a, **k: ("usb-0a", None)
plan = [x["id"] for x, _ in d.run_plan(ns, cat)]
check("run_plan: the install, the route, then the backups — the last step", plan == ["install.usb-0a", "reach.cloudflare-buy", "backup.backblaze"], plan)
line = d.full_install_cmd(["install.usb-0a"], "usb-0a", ns, ["KEY=/home/u/.ssh/k", "DOMAIN=example.org", f"B2_APP_KEY={APP}"])
check("the written-out line carries --backup backblaze — and no Backblaze key", "--backup backblaze" in line and APP not in line, line)
prep = {"on": "usb-0a", "env": ["KEY=/k", "DOMAIN=example.org", "TRANSPORT=x", "USB_DEV=/dev/sdz", "WIFI_PSK=pw" + "pw1234"]}
kp = FakeKP({"Backblaze keyID": K12, "Backblaze applicationKey": APP})
o = io.StringIO()
with contextlib.redirect_stdout(o):
    bp = d.install_backup_prep(ns, prep, cat, kp=kp, isatty=False)
benv = dict(kv.split("=", 1) for kv in (bp or {}).get("env") or [])
check("install_backup_prep: the entry, the install's key and domain, the master key read from KeePass — nothing else of the install",
      bp and bp["entry"]["id"] == "backup.backblaze" and benv == {"KEY": "/k", "DOMAIN": "example.org", "B2_KEY_ID": K12, "B2_APP_KEY": APP}
      and K12 not in o.getvalue() and APP not in o.getvalue(), o.getvalue())
o = io.StringIO()
with contextlib.redirect_stdout(o):
    bp = d.install_backup_prep(ns, dict(prep, on="cable-0a"), cat, kp=kp, isatty=False)
check("…on a setup that is no USB-stick install: refused, with the line for an installed server", bp is None
      and "./dash run backup.backblaze --on cable-0a" in o.getvalue(), o.getvalue())
r = subprocess.run([os.path.abspath(dpath), "run", "backup.backblaze", "--backup", "backblaze", "--on", "usb-0a", "--allow-dirty"], capture_output=True, text=True,
                   env=dict(os.environ, SP_B2_CHECK="0", SP_RUN_LOGS_DIR=d.RUN_LOGS))
check("`--backup` without an install line (--to-usb, --over-cable, --over-wifi): exit 1 before anything is asked, with the line for an installed server",
      r.returncode == 1 and "--backup goes on an install line (--to-usb, --over-cable or --over-wifi" in r.stderr + r.stdout
      and "./dash run backup.backblaze --on <SETUP>" in r.stderr + r.stdout, r.stdout + r.stderr)
looked = []
ok = d.backblaze_first(ns, cat, run=lambda a: looked.append(a) or 3, out=SAID.append)
check("backblaze_first: Backblaze unreachable stops the run before anything is asked (look run once, with b2_api.py)",
      ok is False and len(looked) == 1 and looked[0][-2:] == [os.path.join(d.ROOT, "tools/b2_api.py"), "look"], looked)
os.environ["SP_B2_CHECK"] = "0"
check("…SP_B2_CHECK=0 skips the look", d.backblaze_first(ns, cat, run=lambda a: 1 / 0) is True)
os.environ.pop("SP_B2_CHECK")
bl = d.backup_cmd_full("backup.backblaze", "usb-0a", "192.0.2.10", ["KEY=/k", "DOMAIN=example.org", f"B2_SERVER_KEY={APP}", f"SP_BACKUP_SECRET={SECRET}"])
check("the step's own line, written out: domain, key and the KeePass database — no secret",
      bl == "./dash run backup.backblaze --on usb-0a --ip 192.0.2.10 --key /k --env DOMAIN=example.org --keepass <FILE.kdbx>", bl)
bl = d.backup_cmd_full("backup.backblaze", "usb-0a", "192.0.2.10", ["KEY=/k", "DOMAIN=example.org"], "/home/u/My Keys.kdbx")
check("…with this run's database, quoted where a shell would split it", bl.endswith("--keepass '/home/u/My Keys.kdbx'"), bl)

print("== 15b. the master key into KeePass (asked 2026-12-10): only once Backblaze accepts it; an entry there is never changed")
for x in list(b2.buckets):
    if b2.buckets[x]["info"].get(A.DOMAIN_INFO) == "keep.example.org":
        del b2.buckets[x]
kpw = FakeKP()
got, said = setup(["DOMAIN=keep.example.org", f"B2_KEY_ID={M['keyId']}", f"B2_APP_KEY={wrong}"], kp=kpw)
check("a key Backblaze refuses is NOT saved", got is None and kpw.added == [], kpw.added)
kps = FakeKP({"Backblaze keyID": M["keyId"], "Backblaze applicationKey": M["key"]})
got, said = setup(["DOMAIN=keep.example.org"] + MASTER, kp=kps)
check("read from KeePass and accepted: nothing written again", got is not None and kps.added == [], kps.added)
d._B2_RUNS.clear()
kpo = FakeKP({"Backblaze keyID": M["keyId"], "Backblaze applicationKey": "K005" + "OldOldOldOldOld" + "OldOldOldOld1234"})
got, said = setup(["DOMAIN=keep.example.org"] + MASTER, kp=kpo)
check("KeePass holds another applicationKey than the one accepted: said, the entry left as it is",
      got is not None and kpo.added == [] and any("holds another value" in x and "Backblaze applicationKey" in x for x in said), said)
d._B2_RUNS.clear(); d.b2_drop_minted(run=lambda a, env: runner(a, env).returncode, out=SAID.append)
o = io.StringIO()
with contextlib.redirect_stdout(o):
    env2 = d.ask_secrets(e, ["DOMAIN=keep.example.org"], ask_secret=lambda q: K12 if "keyID" in q else APP, isatty=True, kp=FakeKP(), fresh=True)
check("asked because the database lacks it: dash says it will put it there itself (not 'keep it there')",
      env2 and "dash puts it there itself" in o.getvalue() and "keep it there" not in o.getvalue() and K12 not in o.getvalue(), o.getvalue())
for argv, what in ((["run", "backup.backblaze", "--on", "cable-0a", "--ip", "192.0.2.10", "--key", "/k", "--env", "DOMAIN=example.org"], "the backup step on its own"),
                   (["run", "install", "--to-usb", "/nonexistent-stick", "--domain", "example.org", "--backup", "backblaze"], "the install line with --backup")):
    r = subprocess.run([os.path.abspath(dpath)] + argv + ["--allow-dirty"], capture_output=True, text=True, stdin=subprocess.DEVNULL,
                       env=dict(os.environ, SP_B2_CHECK="0", SP_RUN_LOGS_DIR=d.RUN_LOGS))
    rs = r.stdout + r.stderr
    if "--to-usb" in argv:   # (req 216: a USB install line asks where its database goes — on a terminal; without one it stops there)
        check(f"{what} without --keepass and without a terminal: exit 1 at the KeePass question, before anything is asked or written",
              r.returncode == 1 and "no terminal to ask on where to keep this server's KeePass database" in rs and "add --keepass" in rs, rs)
    else:
        check(f"{what} without --keepass: exit 1 before anything is asked — the database is required (and made if it is not there)",
              r.returncode == 1 and "add --keepass <FILE.kdbx>" in rs and "is made" in rs, rs)
o = io.StringIO()
with contextlib.redirect_stdout(o):
    nok1 = d.KeePass(os.path.join(TMP, "no-folder", "x.kdbx"), ask_secret=lambda q: "x").create()
    nok2 = d.KeePass(os.path.join(TMP, "x.txt"), ask_secret=lambda q: "x").create()
check("a new database is not made in a folder that is not there, nor under a name without .kdbx", nok1 is False and nok2 is False
      and "no folder" in o.getvalue() and ".kdbx" in o.getvalue(), o.getvalue())
os.makedirs(os.path.join(TMP, "checkout", ".git", "objects")); os.makedirs(os.path.join(TMP, "checkout", "state"))
o = io.StringIO()
with contextlib.redirect_stdout(o):
    nok3 = d.KeePass(os.path.join(TMP, "checkout", "state", "keys.kdbx"), ask_secret=lambda q: "x" * 20).create()
check("…nor inside a git checkout (thrown away and cloned again; a file there can end up in a commit) — said where instead",
      nok3 is False and not os.path.exists(os.path.join(TMP, "checkout", "state", "keys.kdbx")) and "inside the git checkout" in o.getvalue()
      and f"~/Documents/{d.kdbx_name('<yourname>')}" in o.getvalue(), o.getvalue())

print("== 16. the real keepassxc-cli: the database made when there is none; the key added as a new entry, read back; one that is there never changed")
if shutil.which("keepassxc-cli"):
    db, pw = os.path.join(TMP, "selfprivacy_example_org_2026-12-10_t.kdbx"), "db-" + "password-made-up" * 4   # (made up; 63+ characters, as dash asks of a new one)

    def kx(argv, inp):
        return subprocess.run(["keepassxc-cli"] + argv, input=inp, capture_output=True, text=True)

    asked = []
    answers = iter(["", "short", pw])   # blank · too short · then right (asked once: pasted from the user's own KeePass)
    o = io.StringIO()
    _lp = os.path.join(TMP, "run16.log")
    d.RUNLOG = d.RunLog(_lp)   # (as in an install line: what is not for the screen goes into the run's log)
    try:
        with contextlib.redirect_stdout(o):
            made = d.KeePass(db, ask_secret=lambda q: asked.append(q) or next(answers)).create()
    finally:
        os.close(d.RUNLOG.fd); d.RUNLOG = None
    sh, lg = d.strip_ansi(o.getvalue()), open(_lp).read()
    check("no database there: made — blank, then too short a one: asked again with 'please enter a valid password (min 63 chars)', "
          "not stopped; yours only (0600)",
          made is True and os.path.isfile(db) and stat.S_IMODE(os.stat(db).st_mode) == 0o600 and len(asked) == 3
          and sh.count("please enter a valid password (min 63 chars)") == 2 and "that one has 5" in sh
          and pw not in sh and "aborted" not in sh, sh)
    check("…short (the user, 2026-12-12: 'Way to verbose … That's it'): the question in the user's words, asked once, then '✓ saved.' — "
          "nothing else on the screen",
          asked[-1] == "   Specify password for that SelfPrivacy KeePass file (& store it in your own KeePass database) (min 63 chars): "
          and sh.strip().splitlines()[-1].strip() == "✓ saved." and "there is no KeePass database" not in sh and "a copy of the database" not in sh
          and "made ✓" not in sh, (asked, sh))
    check("…what the screen leaves out is in the run's log: the database made, where, and the run's copy of it",
          "there is no KeePass database at" in lg and f"KeePass database {db}: made ✓" in lg and "a copy of the database as this run leaves it" in lg
          and pw not in lg, lg)
    blank_db, asked_b = os.path.join(TMP, "selfprivacy_example_org_2026-12-10_b.kdbx"), []
    o = io.StringIO()
    with contextlib.redirect_stdout(o):
        made_b = d.KeePass(blank_db, ask_secret=lambda q: asked_b.append(q) or "").create()
    check("…a stand-in that answers blank for ever: asked 10 times, then stopped (no endless loop), nothing made",
          made_b is False and len(asked_b) == 10 and "no valid password in 10 tries" in o.getvalue() and not os.path.exists(blank_db),
          o.getvalue()[-300:])
    os.environ["SP_KEEPASS_PASSWORD"] = "x" * 62
    o = io.StringIO()
    with contextlib.redirect_stdout(o):
        made_s = d.KeePass(blank_db).create()
    check("…SP_KEEPASS_PASSWORD shorter than 63 for a new database: refused, nothing made",
          made_s is False and "at least 63 characters (it has 62)" in o.getvalue() and not os.path.exists(blank_db), o.getvalue())
    check("…and it opens with that password", kx(["ls", "-q", db], pw + "\n").returncode == 0)
    os.environ["SP_KEEPASS_PASSWORD"] = pw
    o = io.StringIO()
    with contextlib.redirect_stdout(o):
        real = d.KeePass(db)
        ok1 = real.add("SelfPrivacy backups sp-example-org-0a1b2c3d", SECRET, username="example.org", notes="what it opens")
        ok2 = real.add("SelfPrivacy backups sp-example-org-0a1b2c3d", "other" + SECRET)
        k2 = d.KeePass(db); k2.open()
    back = k2.get("SelfPrivacy backups sp-example-org-0a1b2c3d")
    user = kx(["show", "-q", "-a", "UserName", db, "SelfPrivacy backups sp-example-org-0a1b2c3d"], pw + "\n").stdout.strip()
    check("added, read back the same, the user name the domain", ok1 == (True, None) and back[0] == SECRET and user == "example.org", (ok1, user))
    check("the same title again: refused, the entry unchanged", ok2[0] is False and "there already" in ok2[1] and back[0] == SECRET, ok2)
    check("nothing printed holds the key or the database's password", SECRET not in o.getvalue() and pw not in o.getvalue(), o.getvalue())
    for x in list(b2.buckets):
        if b2.buckets[x]["info"].get(A.DOMAIN_INFO) == "real.example.org":
            del b2.buckets[x]
    o = io.StringIO()
    with contextlib.redirect_stdout(o):
        rk = d.KeePass(db)
        envr = d.ask_secrets(e, ["DOMAIN=real.example.org"], ask_secret=lambda q: M["keyId"] if "keyID" in q else M["key"], isatty=True, kp=rk, fresh=True)
        got, said = setup(envr, kp=rk)
    shown = lambda t: kx(["show", "-q", "-s", "-a", "Password", db, t], pw + "\n").stdout.strip()
    check("the whole thing with the real database: asked once (not in it yet), accepted by 'Backblaze', then in the database by itself",
          got is not None and shown("Backblaze keyID") == M["keyId"] and shown("Backblaze applicationKey") == M["key"], o.getvalue() + str(said))
    asked2 = []
    with contextlib.redirect_stdout(io.StringIO()):
        envr2 = d.ask_secrets(e, ["DOMAIN=real.example.org"], ask_secret=lambda q: asked2.append(q), isatty=True, kp=d.KeePass(db), fresh=True)
    check("…and the next run reads it from there: nothing asked", asked2 == [] and envr2 and f"B2_APP_KEY={M['key']}" in envr2, asked2)
    d._B2_RUNS.clear(); d.b2_drop_minted(run=lambda a, env: runner(a, env).returncode, out=SAID.append)

    print("== 16b. req 210: one database per server, and a dated copy of it after every run that writes to it")
    docs = os.path.join(TMP, "Documents"); os.makedirs(docs)
    dba = os.path.join(docs, "selfprivacy_a_example_org_2026-12-10_a.kdbx")
    o = io.StringIO()
    with contextlib.redirect_stdout(o):
        ka = d.KeePass(dba, server="a.example.org", stamp="2026-12-10_14-37-05")
        made_a = ka.create()
        add_a = ka.add("SelfPrivacy backups sp-a-example-org-0a1b2c3d", SECRET, notes="what it opens")
    copy_a = os.path.join(docs, "selfprivacy_a_example_org_2026-12-10_a-runs", "selfprivacy_a_example_org_2026-12-10_a-2026-12-10_14-37-05.kdbx")
    marker = kx(["show", "-q", "-a", "UserName", dba, "SelfPrivacy server"], pw + "\n").stdout.strip()
    check("a new database names its server (the entry 'SelfPrivacy server', its user name the domain)",
          made_a is True and add_a == (True, None) and marker == "a.example.org", (made_a, add_a, marker, o.getvalue()))
    check("…and the database as the run left it is copied to <name>-runs/<name>-<the run's start>.kdbx — yours only, said once",
          os.path.isfile(copy_a) and stat.S_IMODE(os.stat(copy_a).st_mode) == 0o600 and o.getvalue().count(copy_a) == 1, o.getvalue())
    cps = lambda t: kx(["show", "-q", "-s", "-a", "Password", copy_a, t], pw + "\n").stdout.strip()
    check("…holding what the run wrote last (the copy follows every write of the run), with the same password",
          cps("SelfPrivacy backups sp-a-example-org-0a1b2c3d") == SECRET, cps("SelfPrivacy backups sp-a-example-org-0a1b2c3d"))
    notes = kx(["show", "-q", "-a", "Notes", dba, "SelfPrivacy backups sp-a-example-org-0a1b2c3d"], pw + "\n").stdout
    check("an entry dash writes says the run and the server", "what it opens" in notes and "2026-12-10_14-37-05" in notes
          and "a.example.org" in notes, notes)
    o = io.StringIO()
    with contextlib.redirect_stdout(o):
        kb = d.KeePass(dba, server="b.example.org", stamp="2026-12-10_15-00-00")
        opened_b = kb.open()
        add_b = kb.add("Backblaze keyID", "x" * 25)
    check("another server's run with it: refused at open, nothing read or written, the database to use said",
          opened_b is False and add_b[0] is False and "the database of the server a.example.org" in o.getvalue()
          and d.kdbx_name("<yourname>", domain="b.example.org") in o.getvalue()
          and not os.path.exists(os.path.join(docs, "selfprivacy_a_example_org_2026-12-10_a-runs", "selfprivacy_a_example_org_2026-12-10_a-2026-12-10_15-00-00.kdbx"))
          and kx(["show", "-q", dba, "Backblaze keyID"], pw + "\n").returncode != 0, o.getvalue())
    o = io.StringIO()
    with contextlib.redirect_stdout(o):
        ka2 = d.KeePass(dba, server="A.example.org", stamp="2026-12-10_16-00-00")
        read_a2 = ka2.open() and ka2.get("SelfPrivacy backups sp-a-example-org-0a1b2c3d")[0]
    check("the same server's next run: opens (upper/lower case alike); a run that only reads makes no copy",
          read_a2 == SECRET and "the server a.example.org" in o.getvalue()
          and sorted(os.listdir(os.path.join(docs, "selfprivacy_a_example_org_2026-12-10_a-runs"))) == ["selfprivacy_a_example_org_2026-12-10_a-2026-12-10_14-37-05.kdbx"],
          o.getvalue())
    with contextlib.redirect_stdout(io.StringIO()):
        ka3 = d.KeePass(dba, server="a.example.org", stamp="2026-12-10_17-00-00")
        ka3.add("Backblaze keyID", "k" * 25)
    check("a later run that writes: its own copy next to the earlier one, which stays as that run left it",
          sorted(os.listdir(os.path.join(docs, "selfprivacy_a_example_org_2026-12-10_a-runs"))) == [
              "selfprivacy_a_example_org_2026-12-10_a-2026-12-10_14-37-05.kdbx", "selfprivacy_a_example_org_2026-12-10_a-2026-12-10_17-00-00.kdbx"]
          and kx(["show", "-q", copy_a, "Backblaze keyID"], pw + "\n").returncode != 0, os.listdir(os.path.join(docs, "selfprivacy_a_example_org_2026-12-10_a-runs")))
    with contextlib.redirect_stdout(io.StringIO()):
        old = d.KeePass(db, server="real.example.org", stamp="2026-12-10_18-00-00")   # made above without a server (before req 210)
        add_old = old.add("SelfPrivacy backups sp-real-example-org-99887766", SECRET)
    check("a database from before (no server named): the first write names this run's server",
          add_old == (True, None) and kx(["show", "-q", "-a", "UserName", db, "SelfPrivacy server"], pw + "\n").stdout.strip() == "real.example.org",
          add_old)
    gitdb = os.path.join(TMP, "checkout", "state", "old.kdbx")
    shutil.copyfile(dba, gitdb)
    o = io.StringIO()
    with contextlib.redirect_stdout(o):
        kg = d.KeePass(gitdb, server="a.example.org", stamp="2026-12-10_19-00-00")
        kg.add("Tailscale API access token", "t" * 30)
    check("a database inside a git checkout (an old one): no copy made there, and said why",
          not os.path.exists(os.path.join(TMP, "checkout", "state", "old-runs")) and "inside the git checkout" in o.getvalue(), o.getvalue())
    os.environ.pop("SP_KEEPASS_PASSWORD")
else:
    print("skip  the real keepassxc-cli (not installed)")

print("== 17. nothing printed by anything above holds a key")
check("not the master key, a server key, the backups' encryption key or a made-up one",
      not any(x and x in "".join(SAID) for x in [M["key"], wrong, RO_KEY, SECRET, APP] + [v["key"] for v in b2.keys.values()]),
      [x for x in [M["key"], SECRET, APP] if x in "".join(SAID)])
srv.shutdown()
shutil.rmtree(TMP, ignore_errors=True)
print(f"total problems: {bad}")
sys.exit(1 if bad else 0)
