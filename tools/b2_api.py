#!/usr/bin/env python3
"""b2_api — your Backblaze B2 account made ready for the server's backups, from this computer (requirements.md req 205).

Asked 2026-12-10: "prepare the backups to Backblaze (I do not yet have an account, prep everything so that when I give it /
set it up, it works)". SelfPrivacy's API backs up with restic through rclone to a B2 bucket; its app asks for a Backblaze key,
makes a private bucket and a key limited to that bucket, and hands the server only that limited key. dash does the same,
here, so nothing is typed into the app or on the server:

What stays by hand: the Backblaze account (a browser — B2 has no sign-up API) and, once, its MASTER application key
(secure.backblaze.com ▸ B2 Cloud Storage ▸ Application Keys ▸ Generate New Master Application Key: a keyID and an
applicationKey). dash asks both hidden (or reads them from your KeePass database) and this tool does the rest with them:
  look   from this network: does Backblaze's API answer? (nothing is sent but a sign-in without a key)
  setup  the key accepted and able to make buckets and keys · the server's bucket found by the domain it is for (its bucket
         info `selfprivacy-domain`), or made: private, a name of its own (sp-<domain>-<8 hex digits>: bucket names are
         unique across all of Backblaze), hidden files deleted after 30 days (what the app sets) · whether it already holds
         backups (restic's `config`, its `snapshots/`). Prints one JSON line on stdout for dash; the rest on stderr.
  mint   a key for the SERVER, limited to that one bucket, with the rights the app gives it (list, read and write files — not
         delete: a server that falls into the wrong hands can hide files, which Backblaze keeps 30 days, but not destroy
         them). Printed on stdout for dash ({"keyId": …, "key": …}), which hands it to the server over SSH: the master key
         never leaves this computer
  prune  deletes the keys made for that bucket before, all but the one named — they belong to a server that is gone
  drop   deletes one key by its ID (a key made by a run that did not finish)
  count  how many snapshots the bucket holds (restic's snapshots/), with any key that may list it — the server's too

The keys come in the environment (B2_KEY_ID, B2_APP_KEY), never on a command line. Nothing printed holds a key. A bucket is
named by its name; the domain appears in it, as you chose it.

  B2_KEY_ID=… B2_APP_KEY=… python3 tools/b2_api.py look
  B2_KEY_ID=… B2_APP_KEY=… python3 tools/b2_api.py setup --domain <YOUR_DOMAIN>
  B2_KEY_ID=… B2_APP_KEY=… python3 tools/b2_api.py mint --bucket-id <ID>
  B2_KEY_ID=… B2_APP_KEY=… python3 tools/b2_api.py prune --bucket-id <ID> --keep <KEY ID>
  B2_KEY_ID=… B2_APP_KEY=… python3 tools/b2_api.py drop --key-id <KEY ID>
  B2_KEY_ID=… B2_APP_KEY=… python3 tools/b2_api.py count --bucket-id <ID>

Exit: 0 done · 1 something only you can put right (it says where and what) · 3 Backblaze's API could not be reached from here.
SP_B2_API points it at another address (the test's stand-in, tools/b2_standin.py).
"""
import argparse, base64, json, os, re, secrets, sys, urllib.error, urllib.request

API = "https://api.backblazeb2.com"
V = "/b2api/v3"
# Backblaze's pages, as its docs name them (read 2026-12-10). A change at the site is a change here, and in the how-to (FR162).
KEYS_PAGE = "https://secure.backblaze.com/app_keys.htm"
BUCKETS_PAGE = "https://secure.backblaze.com/b2_buckets.htm"
SIGNUP_PAGE = "https://www.backblaze.com/sign-up/cloud-storage"
DOMAIN_INFO = "selfprivacy-domain"                     # the bucket info that says which server's backups a bucket holds
HIDDEN_DAYS = 30                                       # a hidden (deleted) file is kept this long — what the app sets
SERVER_CAPS = ["listBuckets", "listFiles", "readFiles", "writeFiles"]    # the app's own choice for the server's key
NEED = {"listBuckets": "see your buckets", "listKeys": "see your keys", "writeKeys": "make the server's key",
        "deleteKeys": "delete an old server's key", "listFiles": "count the backups"}
NEED_TO_MAKE = {"writeBuckets": "make the server's bucket"}


class Unreachable(Exception):
    """No answer from Backblaze's API (no network, a filter, a time-out)."""


class Refused(Exception):
    """Backblaze answered no: (HTTP status, B2's code, its message)."""

    def __init__(self, status, code, message):
        super().__init__(f"{status} {code}: {message}")
        self.status, self.code, self.message = status, code, message


def say(*a):
    print(*a, file=sys.stderr, flush=True)


def base():
    return (os.environ.get("SP_B2_API") or API).rstrip("/")


def http(method, url, body=None, auth=None, timeout=25):
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(url, data=data, method=method)
    if data is not None:
        req.add_header("Content-Type", "application/json")
    if auth:
        req.add_header("Authorization", auth)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        try:
            j = json.loads(e.read() or b"{}")
        except ValueError:
            j = {}
        raise Refused(e.code, j.get("code") or "", j.get("message") or "") from None
    except (urllib.error.URLError, OSError, TimeoutError) as e:
        raise Unreachable(str(getattr(e, "reason", e))) from None


class Account:
    """A signed-in key: its account, token, API address and what it may do."""

    def __init__(self, key_id, key):
        auth = "Basic " + base64.b64encode(f"{key_id}:{key}".encode()).decode()
        a = http("GET", base() + V + "/b2_authorize_account", auth=auth)
        s = (a.get("apiInfo") or {}).get("storageApi") or a
        self.account, self.token, self.api = a["accountId"], a["authorizationToken"], s["apiUrl"].rstrip("/")
        allowed = s.get("allowed") or {}
        self.caps = set(allowed.get("capabilities") or [])
        self.bucket_only = allowed.get("bucketId") or ((allowed.get("buckets") or [{}])[0] or {}).get("id")
        self.expires = a.get("applicationKeyExpirationTimestamp")

    def call(self, name, **body):
        return http("POST", self.api + V + "/" + name, body, auth=self.token)


def signin():
    kid, key = os.environ.get("B2_KEY_ID", "").strip(), os.environ.get("B2_APP_KEY", "").strip()
    if not kid or not key:
        say("✗ no Backblaze key: B2_KEY_ID and B2_APP_KEY are read from the environment (dash asks them hidden)")
        return None
    try:
        return Account(kid, key)
    except Refused as e:
        if e.status in (400, 401):
            say(f"✗ Backblaze does not accept this key (keyID {kid[:6]}…): a wrong or deleted key, or the keyID and the key")
            say(f"  of two different keys. Make the master application key again: {KEYS_PAGE}")
            say("  ▸ Generate New Master Application Key — then give its keyID and applicationKey (shown once).")
            return None
        raise


def bucket_name_for(domain):
    """sp-<the domain, dots as dashes>-<8 hex digits>: at most 50 letters, digits and dashes, as B2 wants a bucket's name."""
    d = re.sub(r"[^a-z0-9]+", "-", domain.lower()).strip("-")
    return f"sp-{d[:50 - 3 - 9].rstrip('-')}-{secrets.token_hex(4)}"


def look(_args):
    """From this network: does Backblaze's API answer? A sign-in without a key is refused — that refusal is the answer."""
    try:
        http("GET", base() + V + "/b2_authorize_account", auth="Basic " + base64.b64encode(b"x:x").decode(), timeout=12)
    except Refused:
        say(f"✓ Backblaze's API answers from this network ({base()})")
        return 0
    except Unreachable as e:
        say(f"✗ Backblaze's API ({base()}) does not answer from this network: {e}")
        say("  The server will need it too, every day, for its backups. Another network, or later.")
        return 3
    return 0


def find_buckets(acc, domain):
    return [b for b in acc.call("b2_list_buckets", accountId=acc.account).get("buckets", [])
            if (b.get("bucketInfo") or {}).get(DOMAIN_INFO) == domain]


def contents(acc, bucket_id):
    """(holds a restic repository?, how many snapshots) of a bucket."""
    r = acc.call("b2_list_file_names", bucketId=bucket_id, prefix="config", maxFileCount=1).get("files") or []
    repo = bool(r) and r[0].get("fileName") == "config"
    n, start = 0, None
    while True:
        body = {"bucketId": bucket_id, "prefix": "snapshots/", "maxFileCount": 1000}
        if start:
            body["startFileName"] = start
        page = acc.call("b2_list_file_names", **body)
        n += sum(1 for f in page.get("files") or [] if f.get("action") == "upload")
        start = page.get("nextFileName")
        if not start:
            return repo, n


def setup(args):
    acc = signin()
    if not acc:
        return 1
    say(f"✓ Backblaze accepts the key (account {acc.account[:4]}…)")
    if acc.bucket_only:
        say("✗ this key is limited to one bucket: it cannot make the server's bucket or its key. Give the MASTER application")
        say(f"  key instead: {KEYS_PAGE} ▸ Generate New Master Application Key.")
        return 1
    lacks = [f"{c} ({why})" for c, why in NEED.items() if c not in acc.caps]
    if lacks:
        say(f"✗ this key may not: {', '.join(lacks)}. dash needs the MASTER application key ({KEYS_PAGE}")
        say("  ▸ Generate New Master Application Key): a key you made with \"Add a New Application Key\" cannot make keys.")
        return 1
    found = find_buckets(acc, args.domain)
    if len(found) > 1:
        say(f"✗ {len(found)} buckets say they hold the backups of {args.domain}: {', '.join(b['bucketName'] for b in found)}.")
        say(f"  Keep the one you want ({BUCKETS_PAGE}); delete the other, or take `{DOMAIN_INFO}` out of its Bucket Settings ▸ Bucket Info.")
        return 1
    made = False
    if found:
        b = found[0]
        say(f"✓ the backups' bucket of {args.domain}: {b['bucketName']} (there already)")
        if b.get("bucketType") != "allPrivate":
            say(f"✗ bucket {b['bucketName']} is {b.get('bucketType')}: anyone could read its files. Make it Private ({BUCKETS_PAGE}).")
            return 1
    else:
        if "writeBuckets" not in acc.caps:
            say(f"✗ this key may not make buckets (writeBuckets) — dash needs the MASTER application key ({KEYS_PAGE}).")
            return 1
        for _ in range(3):
            name = bucket_name_for(args.domain)
            try:
                b = acc.call("b2_create_bucket", accountId=acc.account, bucketName=name, bucketType="allPrivate",
                             bucketInfo={DOMAIN_INFO: args.domain},
                             lifecycleRules=[{"fileNamePrefix": "", "daysFromHidingToDeleting": HIDDEN_DAYS, "daysFromUploadingToHiding": None}])
                made = True
                break
            except Refused as e:
                if e.code != "duplicate_bucket_name":
                    raise
        else:
            say("✗ three bucket names in a row were taken at Backblaze — run the same line again")
            return 1
        say(f"✓ made the backups' bucket of {args.domain}: {b['bucketName']} (private; a deleted file is kept {HIDDEN_DAYS} days)")
    repo, snaps = contents(acc, b["bucketId"])
    if repo:
        say(f"  it holds the backups of an earlier server: {snaps} snapshot(s) — the new server is joined to them, with their encryption key")
    old = [k["applicationKeyId"] for k in keys_for(acc, b["bucketName"])]
    print(json.dumps({"bucketId": b["bucketId"], "bucketName": b["bucketName"], "made": made, "repo": repo, "snapshots": snaps,
                      "oldKeys": len(old)}))
    return 0


def key_name(bucket_name):
    return f"selfprivacy-server-{bucket_name}"


def keys_for(acc, bucket_name):
    out, start = [], None
    while True:
        body = {"accountId": acc.account, "maxKeyCount": 1000}
        if start:
            body["startApplicationKeyId"] = start
        page = acc.call("b2_list_keys", **body)
        out += [k for k in page.get("keys") or [] if k.get("keyName") == key_name(bucket_name)]
        start = page.get("nextApplicationKeyId")
        if not start:
            return out


def bucket_by_id(acc, bucket_id):
    r = acc.call("b2_list_buckets", accountId=acc.account, bucketId=bucket_id).get("buckets") or []
    return r[0] if r else None


def mint(args):
    acc = signin()
    if not acc:
        return 1
    b = bucket_by_id(acc, args.bucket_id)
    if not b:
        say(f"✗ no bucket with ID {args.bucket_id} in this account")
        return 1
    k = acc.call("b2_create_key", accountId=acc.account, capabilities=SERVER_CAPS, keyName=key_name(b["bucketName"]),
                 bucketId=args.bucket_id)
    print(json.dumps({"keyId": k["applicationKeyId"], "key": k["applicationKey"]}))
    return 0


def prune(args):
    acc = signin()
    if not acc:
        return 1
    b = bucket_by_id(acc, args.bucket_id)
    if not b:
        say(f"✗ no bucket with ID {args.bucket_id} in this account")
        return 1
    gone = 0
    for k in keys_for(acc, b["bucketName"]):
        if k["applicationKeyId"] != args.keep:
            acc.call("b2_delete_key", applicationKeyId=k["applicationKeyId"])
            gone += 1
    say(f"✓ the keys an earlier server had for {b['bucketName']}: {gone} deleted" if gone else
        f"✓ no other key for {b['bucketName']}: only the server's own")
    return 0


def drop(args):
    acc = signin()
    if not acc:
        return 1
    acc.call("b2_delete_key", applicationKeyId=args.key_id)
    return 0


def count(args):
    acc = signin()
    if not acc:
        return 1
    repo, n = contents(acc, args.bucket_id)
    print(json.dumps({"repo": repo, "snapshots": n}))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description="Your Backblaze B2 account made ready for the server's backups (req 205).")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("look")
    p = sub.add_parser("setup"); p.add_argument("--domain", required=True)
    p = sub.add_parser("mint"); p.add_argument("--bucket-id", required=True)
    p = sub.add_parser("prune"); p.add_argument("--bucket-id", required=True); p.add_argument("--keep", required=True)
    p = sub.add_parser("drop"); p.add_argument("--key-id", required=True)
    p = sub.add_parser("count"); p.add_argument("--bucket-id", required=True)
    a = ap.parse_args(argv)
    try:
        return {"look": look, "setup": setup, "mint": mint, "prune": prune, "drop": drop, "count": count}[a.cmd](a)
    except Unreachable as e:
        say(f"✗ Backblaze's API ({base()}) did not answer: {e}")
        return 3
    except Refused as e:
        say(f"✗ Backblaze refused {a.cmd}: {e.status} {e.code} {e.message}".rstrip())
        return 1


if __name__ == "__main__":
    sys.exit(main())
