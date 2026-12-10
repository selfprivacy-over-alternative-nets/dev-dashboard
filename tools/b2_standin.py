#!/usr/bin/env python3
"""b2_standin — a stand-in for Backblaze B2's native API, for the tests of the backups to Backblaze (requirements.md req 205).

Nothing here talks to Backblaze. It answers what the backups' two clients ask of B2, the way B2 answers (its documented
replies, read 2026-12-10 — https://www.backblaze.com/apidocs):
  - dash's tools/b2_api.py (this computer: the key looked at, the server's bucket and its key made, the bucket's snapshots
    counted), on API version 3;
  - rclone 1.76, which restic runs on the server (`rclone serve restic --stdio … :b2:<bucket>`): b2_authorize_account on
    version 4, everything else on version 1 — files uploaded, listed, hidden, downloaded by name or by ID, with Range.
Keys have B2's capabilities and its bucket restriction, so a key limited to one bucket is refused the others here too.

  python3 tools/b2_standin.py --port 8787 --keys-out <file.json>     (127.0.0.1 unless --host)

<file.json> gets the made-up master key: {"keyId": …, "key": …, "accountId": …, "url": "http://127.0.0.1:8787"}. Every key is
made up when the stand-in starts. State is in memory: it is gone when the stand-in stops. Large files (more than one upload)
are not answered: restic's files stay far below rclone's 200 MiB cut-off. rclone reaches the stand-in with --b2-endpoint
(or RCLONE_B2_ENDPOINT), dash's tool with SP_B2_API.
"""
import argparse, base64, hashlib, http.server, json, os, re, secrets, string, sys, threading, time, urllib.parse

MASTER_CAPS = ["listKeys", "writeKeys", "deleteKeys", "listAllBucketNames", "listBuckets", "readBuckets", "writeBuckets",
               "deleteBuckets", "readBucketRetentions", "writeBucketRetentions", "readBucketEncryption", "writeBucketEncryption",
               "listFiles", "readFiles", "shareFiles", "writeFiles", "deleteFiles", "readFileLegalHolds", "writeFileLegalHolds",
               "readFileRetentions", "writeFileRetentions", "bypassGovernance"]
BUCKET_NAME = re.compile(r"(?!b2-)[A-Za-z0-9-]{6,50}")
B62 = string.ascii_letters + string.digits


class Err(Exception):
    def __init__(self, status, code, message):
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


class B2:
    """The account, its keys, buckets and files."""

    def __init__(self, base):
        self.base = base
        self.lock = threading.RLock()
        self.account = secrets.token_hex(6)                   # a master key's ID is the account's ID: 12 hex digits
        self.keys = {self.account: {"key": "K005" + "".join(secrets.choice(B62) for _ in range(27)), "caps": MASTER_CAPS,
                                    "bucket": None, "name": "Master Application Key", "prefix": None}}
        self.n_keys = 0
        self.tokens = {}         # account token → key ID
        self.upload_tokens = {}  # upload token → (key ID, bucket ID)
        self.buckets = {}        # bucket ID → {name, type, info, lifecycle, revision}
        self.files = {}          # bucket ID → [version …], every version of every file, oldest first
        self.calls = []          # (name, key ID) of every call, for a test that wants to see what was asked

    # ── keys and tokens ─────────────────────────────────────────────────────────────────────────────────────────────────
    def master(self):
        return {"keyId": self.account, "key": self.keys[self.account]["key"], "accountId": self.account, "url": self.base}

    def authorize(self, header):
        m = re.match(r"Basic\s+(\S+)$", header or "")
        try:
            kid, _, key = base64.b64decode(m.group(1)).decode().partition(":") if m else ("", "", "")
        except Exception:
            kid, key = "", ""
        k = self.keys.get(kid)
        if not k or not secrets.compare_digest(k["key"], key):
            raise Err(401, "bad_auth_token", "")   # what B2 answers a wrong key (2026-12-10), and no more
        token = "4_" + secrets.token_urlsafe(30)
        self.tokens[token] = kid
        return kid, token

    def who(self, token, cap, bucket_id=None):
        kid = self.tokens.get(token or "")
        if not kid or kid not in self.keys:
            raise Err(401, "bad_auth_token", "Invalid authorization token")
        k = self.keys[kid]
        if cap and cap not in k["caps"]:
            raise Err(401, "unauthorized", f"unauthorized: the key lacks {cap}")
        if bucket_id is not None and k["bucket"] and k["bucket"] != bucket_id:
            raise Err(401, "unauthorized", "unauthorized: the key is restricted to another bucket")
        return kid, k

    def allowed(self, kid, version):
        k = self.keys[kid]
        b = self.buckets.get(k["bucket"]) if k["bucket"] else None
        out = {"capabilities": k["caps"], "namePrefix": k["prefix"]}
        if version >= 4:
            out["buckets"] = [{"id": k["bucket"], "name": b["name"] if b else None}] if k["bucket"] else None
        else:
            out["bucketId"], out["bucketName"] = k["bucket"], (b["name"] if b else None)
        return out

    # ── buckets ─────────────────────────────────────────────────────────────────────────────────────────────────────────
    def bucket_json(self, bid):
        b = self.buckets[bid]
        return {"accountId": self.account, "bucketId": bid, "bucketName": b["name"], "bucketType": b["type"],
                "bucketInfo": b["info"], "lifecycleRules": b["lifecycle"], "corsRules": [], "options": [], "revision": b["revision"],
                "defaultServerSideEncryption": {"isClientAuthorizedToRead": True, "value": {"algorithm": None, "mode": None}},
                "fileLockConfiguration": {"isClientAuthorizedToRead": True, "value": {"defaultRetention": {"mode": None, "period": None},
                                                                                     "isFileLockEnabled": False}}}

    def bucket_by_name(self, name):
        return next((bid for bid, b in self.buckets.items() if b["name"] == name), None)

    # ── files ───────────────────────────────────────────────────────────────────────────────────────────────────────────
    def file_json(self, bid, v, with_length=True):
        out = {"accountId": self.account, "action": v["action"], "bucketId": bid, "contentLength": len(v["data"]),
               "contentSha1": v["sha1"], "contentMd5": None, "contentType": v["ctype"], "fileId": v["id"], "fileInfo": v["info"],
               "fileName": v["name"], "fileRetention": {"isClientAuthorizedToRead": True, "value": None},
               "legalHold": {"isClientAuthorizedToRead": True, "value": None}, "serverSideEncryption": {"algorithm": None, "mode": None},
               "uploadTimestamp": v["ts"]}
        out["size"] = len(v["data"])   # (b2_list_file_names gives both names for the length)
        return out

    def latest(self, bid):
        """name → its newest version, the names whose newest version is a hide left out — what b2_list_file_names lists."""
        out = {}
        for v in self.files.get(bid, []):
            out[v["name"]] = v
        return {n: v for n, v in out.items() if v["action"] == "upload"}

    def find_version(self, file_id):
        for bid, vs in self.files.items():
            for v in vs:
                if v["id"] == file_id:
                    return bid, v
        return None, None

    def add_version(self, bid, name, action, data=b"", ctype="application/octet-stream", info=None, sha1=None):
        v = {"id": f"4_z{bid}_f{secrets.token_hex(12)}", "name": name, "action": action, "data": data, "ctype": ctype,
             "info": info or {}, "sha1": sha1 if sha1 is not None else (hashlib.sha1(data).hexdigest() if action == "upload" else "none"),
             "ts": int(time.time() * 1000)}
        self.files.setdefault(bid, []).append(v)
        return v

    # ── the calls ───────────────────────────────────────────────────────────────────────────────────────────────────────
    def call(self, name, token, body, version):
        with self.lock:
            fn = getattr(self, "api_" + name, None)
            if not fn:
                raise Err(400, "bad_request", f"{name} is not answered by this stand-in")
            return fn(token, body, version)

    def api_b2_list_buckets(self, token, body, version):
        kid, k = self.who(token, "listBuckets")
        if body.get("accountId") != self.account:
            raise Err(400, "bad_request", "accountId does not match")
        want_id, want_name = body.get("bucketId"), body.get("bucketName")
        if k["bucket"]:   # B2: a key limited to one bucket has to name that bucket
            b = self.buckets.get(k["bucket"], {})
            if not ((want_id and want_id == k["bucket"]) or (want_name and want_name == b.get("name"))):
                raise Err(401, "unauthorized", "unauthorized: name the bucket this key is restricted to")
        out = [self.bucket_json(bid) for bid, b in sorted(self.buckets.items(), key=lambda x: x[1]["name"])
               if (not want_id or bid == want_id) and (not want_name or b["name"] == want_name)]
        return {"buckets": out}

    def api_b2_create_bucket(self, token, body, version):
        kid, k = self.who(token, "writeBuckets")
        if k["bucket"]:
            raise Err(401, "unauthorized", "unauthorized: a key restricted to a bucket cannot make buckets")
        name = body.get("bucketName") or ""
        if not BUCKET_NAME.fullmatch(name):
            raise Err(400, "bad_request", "Invalid bucketName: 6 to 50 letters, digits and -, not starting with b2-")
        if self.bucket_by_name(name) or name in getattr(self, "taken", ()):
            raise Err(400, "duplicate_bucket_name", "Bucket name is already in use.")
        if body.get("bucketType") not in ("allPrivate", "allPublic"):
            raise Err(400, "bad_request", "bucketType must be allPrivate or allPublic")
        info = body.get("bucketInfo") or {}
        if len(info) > 10:
            raise Err(400, "bad_request", "bucketInfo holds at most 10 entries")
        bid = secrets.token_hex(12)
        self.buckets[bid] = {"name": name, "type": body["bucketType"], "info": info, "lifecycle": body.get("lifecycleRules") or [],
                             "revision": 1}
        return self.bucket_json(bid)

    def api_b2_create_key(self, token, body, version):
        kid, k = self.who(token, "writeKeys")
        if k["bucket"]:
            raise Err(401, "unauthorized", "unauthorized: a key restricted to a bucket cannot make keys")
        caps, name = body.get("capabilities") or [], body.get("keyName") or ""
        if not caps or not re.fullmatch(r"[A-Za-z0-9-]{1,100}", name):
            raise Err(400, "bad_request", "capabilities and a keyName (letters, digits and -) are required")
        bucket = body.get("bucketId")
        if version >= 4:
            ids = body.get("bucketIds") or []
            bucket = ids[0] if ids else None
        if bucket and bucket not in self.buckets:
            raise Err(400, "bad_request", "no such bucket")
        self.n_keys += 1
        new_id = "005" + self.account + f"{self.n_keys:010d}"
        self.keys[new_id] = {"key": "K005" + "".join(secrets.choice(B62) for _ in range(27)), "caps": list(caps), "bucket": bucket,
                             "name": name, "prefix": body.get("namePrefix")}
        out = self.key_json(new_id)
        out["applicationKey"] = self.keys[new_id]["key"]
        return out

    def key_json(self, key_id):
        k = self.keys[key_id]
        out = {"accountId": self.account, "applicationKeyId": key_id, "capabilities": k["caps"], "keyName": k["name"],
               "namePrefix": k["prefix"], "expirationTimestamp": None, "options": ["s3"]}
        out["bucketId"] = k["bucket"]
        return out

    def api_b2_list_keys(self, token, body, version):
        self.who(token, "listKeys")
        ids = sorted(i for i in self.keys if i != self.account)
        start, count = body.get("startApplicationKeyId"), int(body.get("maxKeyCount") or 100)
        ids = [i for i in ids if not start or i >= start]
        return {"keys": [self.key_json(i) for i in ids[:count]], "nextApplicationKeyId": ids[count] if len(ids) > count else None}

    def api_b2_delete_key(self, token, body, version):
        self.who(token, "deleteKeys")
        kid = body.get("applicationKeyId")
        if kid not in self.keys or kid == self.account:
            raise Err(400, "bad_request", "no such application key")
        out = self.key_json(kid)
        del self.keys[kid]
        for t in [t for t, i in self.tokens.items() if i == kid]:
            del self.tokens[t]
        return out

    def api_b2_get_upload_url(self, token, body, version):
        bid = body.get("bucketId")
        kid, _ = self.who(token, "writeFiles", bid)
        if bid not in self.buckets:
            raise Err(400, "bad_request", "no such bucket")
        up = "2_" + secrets.token_urlsafe(24)
        self.upload_tokens[up] = (kid, bid)
        return {"bucketId": bid, "uploadUrl": f"{self.base}/b2api/v1/upload/{bid}", "authorizationToken": up}

    def _list(self, token, body, versions):
        bid = body.get("bucketId")
        self.who(token, "listFiles", bid)
        if bid not in self.buckets:
            raise Err(400, "bad_request", "no such bucket")
        prefix, delim = body.get("prefix") or "", body.get("delimiter")
        start, count = body.get("startFileName") or "", min(int(body.get("maxFileCount") or 100), 10000)
        if versions:   # every version, by name, the newest first
            rows = sorted(self.files.get(bid, []), key=lambda v: (v["name"].encode(), -v["ts"], v["id"]))
        else:
            rows = [v for _, v in sorted(self.latest(bid).items(), key=lambda x: x[0].encode())]
        entries, seen = [], set()
        for v in rows:
            n = v["name"]
            if not n.startswith(prefix):
                continue
            rest = n[len(prefix):]
            if delim and delim in rest:
                folder = prefix + rest.split(delim, 1)[0] + delim
                if folder in seen:
                    continue
                seen.add(folder)
                entries.append({"fileName": folder, "action": "folder", "fileId": None, "contentLength": 0, "size": 0,
                                "contentSha1": None, "contentType": None, "fileInfo": {}, "uploadTimestamp": 0})
                continue
            entries.append(self.file_json(bid, v))
        entries = [e for e in entries if e["fileName"].encode() >= start.encode()]
        nxt = entries[count] if len(entries) > count else None
        out = {"files": entries[:count], "nextFileName": nxt["fileName"] if nxt else None}
        if versions:
            out["nextFileId"] = nxt["fileId"] if nxt else None
        return out

    def api_b2_list_file_names(self, token, body, version):
        return self._list(token, body, False)

    def api_b2_list_file_versions(self, token, body, version):
        return self._list(token, body, True)

    def api_b2_hide_file(self, token, body, version):
        bid, name = body.get("bucketId"), body.get("fileName")
        self.who(token, "writeFiles", bid)
        if name not in self.latest(bid):
            raise Err(400, "bad_request", "no such file (or it is hidden already)")
        return self.file_json(bid, self.add_version(bid, name, "hide"))

    def api_b2_delete_file_version(self, token, body, version):
        bid, v = self.find_version(body.get("fileId"))
        self.who(token, "deleteFiles", bid)
        if not v or v["name"] != body.get("fileName"):
            raise Err(400, "bad_request", "no such file version")
        self.files[bid].remove(v)
        return {"fileId": v["id"], "fileName": v["name"]}

    def api_b2_get_file_info(self, token, body, version):
        bid, v = self.find_version(body.get("fileId"))
        self.who(token, "readFiles", bid)
        if not v:
            raise Err(404, "not_found", "no such file")
        return self.file_json(bid, v)

    def upload(self, bid, token, headers, data):
        with self.lock:
            kid, up_bid = self.upload_tokens.get(token or "", (None, None))
            if not kid or up_bid != bid or kid not in self.keys:
                raise Err(401, "bad_auth_token", "Invalid upload authorization token")
            name = urllib.parse.unquote(headers.get("X-Bz-File-Name") or "")
            if not name:
                raise Err(400, "bad_request", "X-Bz-File-Name is required")
            sha = (headers.get("X-Bz-Content-Sha1") or "").lower()
            if sha == "hex_digits_at_end":
                data, sha = data[:-40], data[-40:].decode().lower()
            elif sha.startswith("unverified:"):
                sha = sha[len("unverified:"):]
            elif sha == "do_not_verify":
                sha = hashlib.sha1(data).hexdigest()
            if sha != hashlib.sha1(data).hexdigest():
                raise Err(400, "bad_request", "Checksum did not match data received")
            info = {k[len("x-bz-info-"):]: urllib.parse.unquote(v) for k, v in ((k.lower(), v) for k, v in headers.items())
                    if k.startswith("x-bz-info-")}
            ctype = headers.get("Content-Type") or "b2/x-auto"
            if ctype == "b2/x-auto":
                ctype = "application/octet-stream"
            return self.file_json(bid, self.add_version(bid, name, "upload", data, ctype, info, sha))

    def download(self, token, file_id=None, bucket_name=None, name=None):
        with self.lock:
            if file_id:
                bid, v = self.find_version(file_id)
                if v and v["action"] != "upload":
                    v = None
            else:
                bid = self.bucket_by_name(bucket_name)
                v = self.latest(bid).get(name) if bid else None
            self.who(token, "readFiles", bid)
            if not v:
                raise Err(404, "not_found", "File not present")
            return bid, v


class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    b2 = None

    def log_message(self, fmt, *a):
        if os.environ.get("SP_B2_STANDIN_LOG"):
            sys.stderr.write("b2-standin: " + (fmt % a) + "\n")

    def _send(self, status, body=b"", ctype="application/json", headers=None, head=False):
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if not head and body:
            self.wfile.write(body)

    def _json(self, status, obj, head=False):
        self._send(status, json.dumps(obj).encode(), head=head)

    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        return self.rfile.read(n) if n else b""

    def _route(self, head=False):
        u = urllib.parse.urlsplit(self.path)
        q = dict(urllib.parse.parse_qsl(u.query))
        try:
            m = re.fullmatch(r"/b2api/v([1-4])/([a-z0-9_]+)", u.path)
            mu = re.fullmatch(r"/b2api/v1/upload/([0-9a-f]+)", u.path)
            mf = re.fullmatch(r"/file/([^/]+)/(.+)", u.path)
            if mu and self.command == "POST":
                return self._json(200, self.b2.upload(mu.group(1), self.headers.get("Authorization"), self.headers, self._body()))
            if mf or (m and m.group(2) == "b2_download_file_by_id"):
                if mf:
                    bid, v = self.b2.download(self.headers.get("Authorization") or q.get("Authorization"),
                                              bucket_name=urllib.parse.unquote(mf.group(1)), name=urllib.parse.unquote(mf.group(2)))
                else:
                    bid, v = self.b2.download(self.headers.get("Authorization") or q.get("Authorization"), file_id=q.get("fileId"))
                return self._file(v, head)
            if not m:
                raise Err(404, "not_found", f"no such path: {u.path}")
            version, name = int(m.group(1)), m.group(2)
            self.b2.calls.append(name)
            if name == "b2_authorize_account":
                with self.b2.lock:
                    kid, token = self.b2.authorize(self.headers.get("Authorization"))
                    api = {"apiUrl": self.b2.base, "downloadUrl": self.b2.base, "s3ApiUrl": self.b2.base, "recommendedPartSize": 100000000,
                           "absoluteMinimumPartSize": 5000000, "minimumPartSize": 100000000, "allowed": self.b2.allowed(kid, version)}
                    if version <= 2:
                        return self._json(200, {"accountId": self.b2.account, "authorizationToken": token, **api})
                    return self._json(200, {"accountId": self.b2.account, "authorizationToken": token,
                                            "apiInfo": {"storageApi": {**api, "infoType": "storageApi"}},
                                            "applicationKeyExpirationTimestamp": None})
            raw = self._body() if self.command == "POST" else b""
            body = json.loads(raw) if raw.strip() else dict(q)
            return self._json(200, self.b2.call(name, self.headers.get("Authorization"), body, version))
        except Err as e:
            return self._json(e.status, {"status": e.status, "code": e.code, "message": e.message}, head=head)
        except (ValueError, KeyError) as e:
            return self._json(400, {"status": 400, "code": "bad_request", "message": f"bad request: {e}"}, head=head)

    def _file(self, v, head):
        data, status, extra = v["data"], 200, {"Accept-Ranges": "bytes"}
        rng = re.fullmatch(r"bytes=(\d*)-(\d*)", self.headers.get("Range") or "")
        if rng and (rng.group(1) or rng.group(2)):
            a, b = rng.group(1), rng.group(2)
            size = len(data)
            first, last = (size - int(b), size - 1) if not a else (int(a), min(int(b), size - 1) if b else size - 1)
            first = max(first, 0)
            if first >= size and size:
                return self._send(416, b"", headers={"Content-Range": f"bytes */{size}"}, head=head)
            data, status = data[first:last + 1], 206
            extra["Content-Range"] = f"bytes {first}-{last}/{size}"
        hdr = {"X-Bz-File-Id": v["id"], "X-Bz-File-Name": urllib.parse.quote(v["name"]), "X-Bz-Content-Sha1": v["sha1"],
               "X-Bz-Upload-Timestamp": str(v["ts"]), **extra}
        hdr.update({"X-Bz-Info-" + k: urllib.parse.quote(val) for k, val in v["info"].items()})
        self._send(status, data, ctype=v["ctype"], headers=hdr, head=head)

    def do_GET(self):
        self._route()

    def do_POST(self):
        self._route()

    def do_HEAD(self):
        self._route(head=True)


def serve(host="127.0.0.1", port=0, public=None):
    """(server, B2) — the stand-in started in a thread; for a test in this process."""
    srv = http.server.ThreadingHTTPServer((host, port), Handler)
    srv.daemon_threads = True
    b2 = B2(public or f"http://{host}:{srv.server_address[1]}")
    srv.RequestHandlerClass = type("H", (Handler,), {"b2": b2})
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, b2


def main():
    ap = argparse.ArgumentParser(description="A stand-in for Backblaze B2's native API, for tests (req 205).")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, required=True)
    ap.add_argument("--public", help="the address the clients reach it at, when not http://<host>:<port>")
    ap.add_argument("--keys-out", required=True, help="where the made-up master key is written (JSON)")
    a = ap.parse_args()
    srv = http.server.ThreadingHTTPServer((a.host, a.port), Handler)
    srv.daemon_threads = True
    b2 = B2(a.public or f"http://{a.host}:{a.port}")
    srv.RequestHandlerClass = type("H", (Handler,), {"b2": b2})
    fd = os.open(a.keys_out + ".part", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(b2.master(), f)
    os.replace(a.keys_out + ".part", a.keys_out)
    print(f"b2-standin: listening on {b2.base}", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
