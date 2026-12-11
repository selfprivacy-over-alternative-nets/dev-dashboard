#!/usr/bin/env python3
"""req 206 — tools/cf_api.py without Cloudflare: a stand-in for Cloudflare's API (a local HTTP server holding a pretend account:
its domains, their DNS records, its tunnels with their routes, connections and secrets, and API tokens) answers every request
the tool makes, over real HTTP, in Cloudflare's own envelope ({"success", "errors", "messages", "result"}).
Shown: a new account gets the tunnel, its six routes and the six records; the state of 2026-12 (a tunnel made by hand, a server
connected to it, the names pointing at it) is replaced only after a yes — and on a no nothing changes; a tunnel that also routes
another name of yours keeps that route; a record of an earlier provider in a name's way goes only after a yes; an earlier
install's own tunnel goes without a question; the step alone keeps the server's tunnel and writes nothing; tokens that are
refused, run out, or lack a permission, a domain still Pending, one not in the account, one inside a bigger one — nothing
written; the tunnel token for the stick; nothing printed holds a token, the account's ID or a zone's ID. req 211: the
token form's link (filled in), in every fix and above dash's question; an account token that may list no account.

    python3 tools/test_cf_api.py [./dash]"""
import base64, contextlib, copy, datetime, http.server, io, json, os, socket, sys, threading, urllib.parse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cf_api as C

TOKEN = "cfut_" + "TESTtokenAbCdEfGhIjKlMnOpQrStUvWxYz012345" + "a1B2c3"          # made up; in halves, so the scan stays quiet
ACCT_TOKEN = "cfat_" + "TESTacctAbCdEfGhIjKlMnOpQrStUvWxYz0123456" + "d4E5f6"
NODNS = "cfut_" + "TESTnodnsAbCdEfGhIjKlMnOpQrStUvWxYz012345" + "g7H8i9"
NOTUN = "cfut_" + "TESTnotunAbCdEfGhIjKlMnOpQrStUvWxYz012345" + "j1K2l3"
OLDKIND = "TESTlegacy" + "AbCdEfGhIjKlMnOpQrStUvWxYz0123"                       # a pre-2026 token: 40 characters
ACCT = "0f1e2d3c4b5a6978" + "8796a5b4c3d2e1f0"
ZONE = "a1b2c3d4e5f60718" + "293a4b5c6d7e8f90"
D = "example.org"
NS = ["ada.ns.cloudflare.com", "bob.ns.cloudflare.com"]
HAND = "11111111-2222-4333-8444-555555555555"     # the tunnel made by hand in the dashboard
EARLIER = "66666666-7777-4888-9999-aaaaaaaaaaaa"  # a tunnel an earlier install of dash made
NOW = datetime.datetime(2026, 12, 10, 2, 30, tzinfo=datetime.timezone.utc)
bad = 0


def check(what, ok, more=""):
    global bad
    bad += not ok
    print(("ok   " if ok else "FAIL ") + what + ("" if ok or not more else f"  [{str(more)[:900]}]"))


# ── the stand-in API ──────────────────────────────────────────────────────────────────────────────────────────────────────
S = {}
LOG = []
SEQ = [0]


def tunnel(tid, name, hosts=(), live=False, others=(), remote=True):
    rules = [{"hostname": f"{h}.{D}", "service": "https://localhost:443", "originRequest": {"noTLSVerify": True}} for h in hosts]
    rules += [{"hostname": h, "service": "http://localhost:8080", "originRequest": {}} for h in others] + [{"service": "http_status:404"}]
    return {"id": tid, "name": name, "remote_config": remote, "config_src": "cloudflare" if remote else "local", "created_at": "2026-12-01T10:00:00Z",
            "deleted_at": None, "tun_type": "cfd_tunnel", "status": "healthy" if live else "down", "secret": "old-secret",
            "connections": [{"client_id": "c0ffee00-0000-4000-8000-000000000001", "origin_ip": "198.51.100.23", "colo_name": "ams01"}] if live else [],
            "config": {"ingress": rules}}


def cname(n, tid, comment=None, rid=None):
    return {"id": rid or f"rec-{n}", "type": "CNAME", "name": f"{n}.{D}", "content": f"{tid}.cfargotunnel.com", "proxied": True, "comment": comment}


def account(**kw):
    S.clear(); LOG.clear(); SEQ[0] = 0
    S.update(zone_status="active", zone_name=D, records=[], tunnels={}, token_status="active", expires=None)
    S.update(kw)


class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, st, result=None, errors=None, info=None):
        b = json.dumps({"success": st < 300, "errors": errors or [], "messages": [], "result": result,
                        **({"result_info": info} if info else {})}).encode()
        self.send_response(st); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(b)))
        self.end_headers(); self.wfile.write(b)

    def _no(self, st, code, msg):
        return self._send(st, None, [{"code": code, "message": msg}])

    def _do(self, method):
        n = int(self.headers.get("Content-Length") or 0)
        body = json.loads(self.rfile.read(n).decode()) if n else None
        u = urllib.parse.urlsplit(self.path)
        q = dict(urllib.parse.parse_qsl(u.query))
        p = u.path[len("/client/v4"):]
        LOG.append({"m": method, "p": p, "q": q, "auth": self.headers.get("Authorization"), "body": body})
        auth = (self.headers.get("Authorization") or "").removeprefix("Bearer ")
        if auth not in (TOKEN, ACCT_TOKEN, NODNS, NOTUN, OLDKIND):
            return self._no(400 if p.endswith("/verify") else 403, 1000 if p.endswith("/verify") else 9109, "Invalid API Token")
        if p == "/user/tokens/verify":
            if auth == ACCT_TOKEN:
                return self._no(401, 1000, "Invalid API Token")
            return self._send(200, {"id": "tok1", "status": S["token_status"], **({"expires_on": S["expires"]} if S["expires"] else {})})
        if p == "/accounts" and method == "GET":   # (accounts_hidden: an account token with only the three permissions may list none — req 211)
            return self._send(200, [] if S.get("accounts_hidden") and auth == ACCT_TOKEN else [{"id": ACCT, "name": "Pretend account"}])
        if p == f"/accounts/{ACCT}/tokens/verify":
            return self._send(200, {"id": "tok2", "status": "active"}) if auth == ACCT_TOKEN else self._no(401, 1000, "Invalid API Token")
        if p == "/zones" and method == "GET":
            z = {"id": ZONE, "name": S["zone_name"], "status": S["zone_status"], "name_servers": NS, "paused": False,
                 "account": {"id": ACCT, "name": "Pretend account"}}
            return self._send(200, [z] if q.get("name") == S["zone_name"] else [], info={"count": 1})
        if p.startswith(f"/zones/{ZONE}/dns_records"):
            if auth == NODNS:
                return self._no(403, 10000, "Authentication error")
            rid = p.split("/")[-1] if p.count("/") == 4 else None
            if method == "GET" and not rid:
                return self._send(200, [r for r in S["records"] if r["name"] == q.get("name")])
            if method == "POST":
                if any(r["name"] == body["name"] for r in S["records"]):   # a CNAME stands alone at its name (Cloudflare refuses: 81053)
                    return self._no(400, 81053, "An A, AAAA, or CNAME record with that host already exists.")
                SEQ[0] += 1
                S["records"].append(dict(body, id=f"new-{SEQ[0]}"))
                return self._send(200, S["records"][-1])
            r = next((r for r in S["records"] if r["id"] == rid), None)
            if not r:
                return self._no(404, 81044, "Record does not exist.")
            if method == "PATCH":
                r.update(body)
                return self._send(200, r)
            if method == "DELETE":
                S["records"].remove(r)
                return self._send(200, {"id": rid})
        if p.startswith(f"/accounts/{ACCT}/cfd_tunnel"):
            if auth == NOTUN:
                return self._no(403, 10000, "Authentication error")
            parts = p.split("/")[4:]          # [], [id], [id, "configurations"], [id, "connections"], [id, "token"]
            if not parts and method == "GET":
                return self._send(200, [{k: v for k, v in t.items() if k not in ("config", "secret")} for t in S["tunnels"].values()
                                        if q.get("is_deleted") != "false" or not t["deleted_at"]])
            if not parts and method == "POST":
                if any(t["name"] == body["name"] and not t["deleted_at"] for t in S["tunnels"].values()):
                    return self._no(400, 1013, "You already have a tunnel with that name")
                SEQ[0] += 1
                tid = f"{SEQ[0]:08d}-0000-4000-8000-00000000{SEQ[0]:04d}"
                S["tunnels"][tid] = dict(tunnel(tid, body["name"]), status="inactive", config={"ingress": []}, secret="s" + tid[:4],
                                         config_src=body.get("config_src", "local"), remote_config=body.get("config_src") == "cloudflare")
                t = S["tunnels"][tid]
                return self._send(200, {k: v for k, v in t.items() if k not in ("config", "secret")})
            t = S["tunnels"].get(parts[0])
            if not t or t["deleted_at"]:
                return self._no(404, 1003, "Tunnel not found")
            sub = parts[1] if len(parts) > 1 else None
            if sub is None and method == "PATCH":
                t["secret"] = body.get("tunnel_secret", t["secret"])
                return self._send(200, {k: v for k, v in t.items() if k not in ("config", "secret")})
            if sub is None and method == "DELETE":
                if t["connections"]:
                    return self._no(400, 1022, "Cannot delete a tunnel that has active connections")
                t["deleted_at"] = "2026-12-10T02:30:00Z"
                return self._send(200, {k: v for k, v in t.items() if k not in ("config", "secret")})
            if sub == "connections" and method == "DELETE":
                t["connections"] = [] if t["secret"] != "old-secret" else t["connections"]   # the old server reconnects while its secret is good
                return self._send(200, None)
            if sub == "configurations" and method == "GET":
                return self._send(200, {"tunnel_id": t["id"], "version": 3, "config": copy.deepcopy(t["config"]), "source": "cloudflare"})
            if sub == "configurations" and method == "PUT":
                t["config"] = body["config"]
                return self._send(200, {"tunnel_id": t["id"], "version": 4, "config": t["config"]})
            if sub == "token" and method == "GET":
                return self._send(200, base64.b64encode(json.dumps({"a": ACCT, "t": t["id"], "s": t["secret"]}).encode()).decode())
        return self._no(404, 7003, "no such path in the stand-in")

    def do_GET(self): self._do("GET")
    def do_POST(self): self._do("POST")
    def do_PUT(self): self._do("PUT")
    def do_PATCH(self): self._do("PATCH")
    def do_DELETE(self): self._do("DELETE")


srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
os.environ["SP_CF_API"] = f"http://127.0.0.1:{srv.server_address[1]}/client/v4"
writes = lambda: [x for x in LOG if x["m"] != "GET"]
live_tunnels = lambda: {t["id"]: t for t in S["tunnels"].values() if not t["deleted_at"]}
names_point = lambda: sorted({r["content"].split(".")[0] for r in S["records"] if r["type"] == "CNAME"})


def run_setup(token=TOKEN, fresh=True, answer=None, domain=D):
    asked = []

    def confirm(q):
        asked.append(q); return answer
    o = io.StringIO()
    with contextlib.redirect_stdout(o):
        fs = C.setup(token, domain, fresh=fresh, confirm=confirm, now=NOW)
        v = C.render(fs, domain)
    return fs, v, o.getvalue(), asked


def secrets_kept(out):
    return all(x not in out for x in (TOKEN, ACCT_TOKEN, ACCT, ZONE, "old-secret", "198.51.100.23", "c0ffee00"))


def routes_of(tid):
    return [(r.get("hostname"), r["service"], (r.get("originRequest") or {}).get("noTLSVerify")) for r in S["tunnels"][tid]["config"]["ingress"]]


WANT = [(f"{n}.{D}", "https://localhost:443", True) for n in C.NAMES] + [(None, "http_status:404", None)]

print("== 1. a new account: the domain active, no tunnel, no record")
account()
fs, v, out, asked = run_setup()
t = list(live_tunnels().values())
check("one tunnel made, named for the domain and the time, managed by Cloudflare (its routes in the dashboard)", len(t) == 1
      and t[0]["name"] == "selfprivacy-example-org-20261210-0230" and t[0]["remote_config"], [x["name"] for x in t])
check("… its routes: the six names → https://localhost:443, certificate verification off, the catch-all last", t and routes_of(t[0]["id"]) == WANT, t and routes_of(t[0]["id"]))
recs = sorted((r["name"], r["type"], r["content"], r["proxied"], r["comment"]) for r in S["records"])
check("… the six records: CNAME → <tunnel>.cfargotunnel.com, Proxied, with dash's comment", t and recs == sorted(
      (f"{n}.{D}", "CNAME", f"{t[0]['id']}.cfargotunnel.com", True, C.COMMENT) for n in C.NAMES), recs)
check("… exit 0, nothing asked, each change said (tunnel, routes, records)", v == 0 and asked == [] and "(3 things set just now)" in out
      and "made for the server" in out and f"the tunnel's routes: {', '.join(C.NAMES)}" in out and f"{', '.join(C.NAMES)} made" in out, out)
SHOW1 = out
check("every request: the token in the Authorization header, never in an address", all(x["auth"] == f"Bearer {TOKEN}" for x in LOG)
      and not any(TOKEN in x["p"] or TOKEN in json.dumps(x["q"]) for x in LOG))
check("nothing printed holds a token, the account's ID or the zone's ID", secrets_kept(out), out)
o = io.StringIO()
with contextlib.redirect_stdout(o):
    tok, why = C.tunnel_token(TOKEN, D)
dec = json.loads(base64.b64decode(tok)) if tok else {}
check("token: the token of the tunnel the six names point at (what the stick carries)", why is None and dec.get("t") == (t and t[0]["id"]), why)
n0 = len(writes())
fs, v, out, asked = run_setup(fresh=False)
check("the same again as the step alone: the tunnel kept, nothing written, nothing asked; exit 0", v == 0 and len(writes()) == n0 and asked == []
      and "kept — its token stays the one the server has" in out, out)

print("== 2. the state of 2026-12: a tunnel made by hand, its server connected right now, the six names pointing at it")
def by_hand(**kw):
    account(**kw)
    S["tunnels"][HAND] = tunnel(HAND, "home", C.NAMES, live=True)
    S["records"] = [cname(n, HAND) for n in C.NAMES] + [{"id": "rec-txt", "type": "TXT", "name": D, "content": "v=spf1 -all", "proxied": False}]
by_hand()
fs, v, out, asked = run_setup(answer=False)
check("you say no: nothing written, exit 1, with what the next run asks", v == 1 and writes() == [] and "answer y" in out and "you said no" in out, out)
check("… the question named the tunnel by its name, and that its server is connected and would lose its way in",
      len(asked) == 1 and "tunnel home (11111111…): a server is connected to it right now" in out and "loses its way in" in out, out)
by_hand()
fs, v, out, asked = run_setup(answer=True)
SHOW2 = out
new = [x for x in live_tunnels() if x != HAND]
check("you say yes: a new tunnel; the six names pointed at it (changed in place); exit 0", v == 0 and len(new) == 1 and names_point() == new
      and sum(1 for x in writes() if x["m"] == "PATCH" and "dns_records" in x["p"]) == len(C.NAMES), out)
check("… the hand-made tunnel: a new secret first (its server cannot connect again), its connections cleaned, then deleted",
      S["tunnels"][HAND]["deleted_at"] and S["tunnels"][HAND]["secret"] != "old-secret"
      and [x["m"] for x in writes() if HAND in x["p"]] == ["PATCH", "DELETE", "DELETE"], [(x["m"], x["p"]) for x in writes()])
check("… the TXT record of the domain itself untouched", any(r["id"] == "rec-txt" for r in S["records"]))
check("… nothing printed holds a token, an ID of the account or zone, a secret or the server's address", secrets_kept(out), out)

print("== 3. the hand-made tunnel also routes another name of yours")
account()
S["tunnels"][HAND] = tunnel(HAND, "home", C.NAMES, live=False, others=["photos.example.org"])
S["records"] = [cname(n, HAND) for n in C.NAMES]
fs, v, out, asked = run_setup(answer=True)
check("no server connected, so no question; the tunnel stays, with only your other route and the catch-all",
      v == 0 and asked == [] and not S["tunnels"][HAND]["deleted_at"]
      and routes_of(HAND) == [("photos.example.org", "http://localhost:8080", None), (None, "http_status:404", None)], (routes_of(HAND), out))

print("== 4. a record of an earlier provider in a name's way")
account(records=[{"id": "rec-a", "type": "A", "name": f"meet.{D}", "content": "203.0.113.7", "proxied": False}])
fs, v, out, asked = run_setup(answer=False)
check("asked about it by name and value; no: nothing written, exit 1", v == 1 and writes() == [] and f"record meet.{D}  A 203.0.113.7" in out, out)
account(records=[{"id": "rec-a", "type": "A", "name": f"meet.{D}", "content": "203.0.113.7", "proxied": False}])
fs, v, out, asked = run_setup(answer=True)
check("yes: the A record deleted, then meet's CNAME made (a CNAME stands alone at its name)", v == 0 and not any(r["id"] == "rec-a" for r in S["records"])
      and len([r for r in S["records"] if r["type"] == "CNAME"]) == len(C.NAMES), out)

print("== 5. a reinstall: an earlier install's own tunnel, its server off")
account()
S["tunnels"][EARLIER] = tunnel(EARLIER, "selfprivacy-example-org-20261201-1000", C.NAMES, live=False)
S["records"] = [cname(n, EARLIER, C.COMMENT) for n in C.NAMES]
fs, v, out, asked = run_setup(answer=None)
new = [x for x in live_tunnels() if x != EARLIER]
check("no question; a new tunnel, the names moved to it, the earlier one deleted; exit 0", v == 0 and asked == [] and len(new) == 1
      and names_point() == new and S["tunnels"][EARLIER]["deleted_at"] and "of an earlier install deleted" in out, out)
check("… no new secret needed for a tunnel nobody is connected to", S["tunnels"][EARLIER]["secret"] == "old-secret")
account()
S["tunnels"][EARLIER] = tunnel(EARLIER, "selfprivacy-example-org-20261201-1000", C.NAMES, live=True)
S["records"] = [cname(n, EARLIER, C.COMMENT) for n in C.NAMES]
fs, v, out, asked = run_setup(answer=True)
check("… its server still on: asked first (it would be cut off); yes: deleted", len(asked) == 1 and S["tunnels"][EARLIER]["deleted_at"], out)

print("== 6. the step alone, on a server installed earlier")
account()
S["tunnels"][EARLIER] = tunnel(EARLIER, "selfprivacy-example-org-20261201-1000", ["api", "cloud"], live=True)
S["records"] = [cname(n, EARLIER, C.COMMENT) for n in ("api", "cloud")]
fs, v, out, asked = run_setup(fresh=False, answer=None)
check(f"the server's tunnel (the one api points at) kept and completed: its {len(C.NAMES)} routes, the {len(C.NAMES) - 2} missing records; nothing asked, nothing deleted",
      v == 0 and asked == [] and list(live_tunnels()) == [EARLIER] and routes_of(EARLIER) == WANT and names_point() == [EARLIER]
      and len(S["records"]) == len(C.NAMES), out)

print("== 7. tokens that change nothing")
for tok, said in (("cfut_" + "TESTwrongAbCdEfGhIjKlMnOpQrStUvWxYz012345" + "z9Y8x7", "does not accept this API token"),):
    account()
    fs, v, out, _ = run_setup(token=tok)
    check(f"{said}: exit 1, nothing written, where to make one: Cloudflare's form, filled in (req 211), and the choice left there",
          v == 1 and said in out and writes() == [] and C.token_link(D) in out and f"Specified Domains ▸ {D}" in out, out)
account(token_status="expired")
fs, v, out, _ = run_setup()
check("a token Cloudflare knows but has run out: exit 1, nothing written", v == 1 and "it is expired" in out and writes() == [], out)
account()
fs, v, out, _ = run_setup(token=ACCT_TOKEN)
check("an account's token (cfat_…): verified at the account, then works the same", v == 0 and any(x["p"] == f"/accounts/{ACCT}/tokens/verify" for x in LOG)
      and len(live_tunnels()) == 1, out)
account(accounts_hidden=True)
fs, v, out, _ = run_setup(token=ACCT_TOKEN)
check("req 211: an account's token that may list no account (the form's three permissions only): its account found through the domain, verified there, works the same",
      v == 0 and any(x["p"] == f"/accounts/{ACCT}/tokens/verify" for x in LOG) and len(live_tunnels()) == 1 and secrets_kept(out), out)
account()
fs, v, out, _ = run_setup(token=OLDKIND)
check("a token of the pre-2026 kind (40 characters) works the same", v == 0 and len(live_tunnels()) == 1, out)
account(expires="2026-12-17T00:00:00Z")
fs, v, out, _ = run_setup()
check("a token with an end date: said, in UTC", "valid until 2026-12-17 00:00 UTC" in out, out)
account()
fs, v, out, _ = run_setup(token=NODNS)
check("a token without Zone · DNS · Edit: exit 1, nothing written, which permission it lacks, the form to make a new one",
      v == 1 and writes() == [] and f"it needs DNS · Edit for {D}" in out and C.token_link(D) in out, out)
account()
fs, v, out, _ = run_setup(token=NOTUN)
check("a token without Account · Cloudflare Tunnel · Edit: exit 1, nothing written, which permission it lacks, the form",
      v == 1 and writes() == [] and "it needs Cloudflare Tunnel · Edit" in out and C.token_link(D) in out, out)

print("== 8. the domain: still Pending, not in the account, inside a bigger one")
account(zone_status="pending")
fs, v, out, _ = run_setup()
check("Pending Nameserver Update: exit 1, nothing written, Cloudflare's two nameservers named, the button that checks them",
      v == 1 and writes() == [] and "Pending Nameserver Update" in out and "ada.ns.cloudflare.com, bob.ns.cloudflare.com" in out, out)
account(zone_name="example.net")
fs, v, out, _ = run_setup()
check("a domain this token does not see: exit 1, nothing written, add it or give the token that domain", v == 1 and writes() == []
      and "not among the domains this token may see" in out and "add-site" in out and C.token_link("example.org") in out, out)
account()
fs, v, out, _ = run_setup(domain="home.example.org")
check("home.example.org inside example.org: exit 1, nothing written — the free certificate covers one level only", v == 1 and writes() == []
      and "two levels below example.org" in out, out)

print("== 9. the tool's command line")
account()
os.environ["CF_API_TOKEN"] = TOKEN
os.environ["SP_CF_REPLACE_OLD"] = "no"
o = io.StringIO()
with contextlib.redirect_stdout(o):
    rc = C.main(["setup", "--domain", D, "--fresh"])
check("setup --fresh from the command line, the token from the environment: exit 0", rc == 0 and len(live_tunnels()) == 1, o.getvalue())
# req 216: under dash (SP_RUN_LOG) the screen is the short version — a ✓ per thing set, one closing line; the whole in the run's log
account()
import tempfile as _tf
_lf = _tf.NamedTemporaryFile("w+", suffix=".log", delete=False); _lf.close()
os.environ["SP_RUN_LOG"] = _lf.name
o = io.StringIO()
try:
    with contextlib.redirect_stdout(o):
        rc = C.main(["setup", "--domain", D, "--fresh"])
finally:
    os.environ.pop("SP_RUN_LOG", None)
log = open(_lf.name).read(); os.unlink(_lf.name); t = o.getvalue()
check("req 216, under dash: short lines (no 'certificate verification off', no 'CNAME → the tunnel'), one closing line — the whole in the run's log, no secret in either",
      rc == 0 and "✓ Cloudflare accepts the API token (no end date)" in t and "certificate verification off" not in t and "CNAME → the tunnel" not in t
      and "Cloudflare is ready for the server" in t and "certificate verification off" in log and "CNAME → the tunnel" in log
      and "== Cloudflare:" not in t and secrets_kept(t) and secrets_kept(log), t + "\n---- log:\n" + log)
o, e = io.StringIO(), io.StringIO()
with contextlib.redirect_stdout(o), contextlib.redirect_stderr(e):
    rc = C.main(["token", "--domain", D])
check("token prints the tunnel's token and only that on stdout", rc == 0 and o.getvalue().startswith("eyJ") and o.getvalue().count("\n") == 1 and e.getvalue() == "", o.getvalue())
o = io.StringIO()
with contextlib.redirect_stdout(o):
    rc = C.main(["look", "--domain", D, "--json"])
lj = json.loads(o.getvalue())
check("look --json: the facts and the plan, without the account's ID, the zone's ID or a record's ID",
      rc == 0 and lj["zone"]["status"] == "active" and "plan" in lj and secrets_kept(o.getvalue()) and '"id": "new-' not in o.getvalue(), o.getvalue())
os.environ["CF_API_TOKEN"] = "two words"
e, n0 = io.StringIO(), len(LOG)
with contextlib.redirect_stderr(e):
    rc = C.main(["look", "--domain", D])
check("no token in the environment: exit 1, said, nothing asked of Cloudflare", rc == 1 and "never on a command line" in e.getvalue() and len(LOG) == n0)
os.environ["CF_API_TOKEN"] = TOKEN
s = socket.socket(); s.bind(("127.0.0.1", 0)); dead = s.getsockname()[1]; s.close()
os.environ["SP_CF_API"] = f"http://127.0.0.1:{dead}/client/v4"
e = io.StringIO()
with contextlib.redirect_stderr(e), contextlib.redirect_stdout(io.StringIO()):
    rc = C.main(["setup", "--domain", D, "--fresh"])
check("Cloudflare's API does not answer: exit 3, said", rc == 3 and "does not answer from here" in e.getvalue(), e.getvalue())
os.environ["SP_CF_API"] = f"http://127.0.0.1:{srv.server_address[1]}/client/v4"
os.environ.pop("CF_API_TOKEN", None); os.environ.pop("SP_CF_REPLACE_OLD", None)

print("== 9b. req 211: the token form, filled in")
u = urllib.parse.urlsplit(C.token_link(D)); q = urllib.parse.parse_qs(u.query)
check("the link is Cloudflare's template URL for an account token: dash.cloudflare.com/?to=/:account/api-tokens, as its docs build it",
      (u.scheme, u.netloc, u.path) == ("https", "dash.cloudflare.com", "/") and q.get("to") == ["/:account/api-tokens"]
      and C.token_link(D).startswith("https://dash.cloudflare.com/?to=/:account/api-tokens&permissionGroupKeys=%5B%7B%22key%22%3A%22"), C.token_link(D))
check("… the three permissions, in Cloudflare's JSON: Cloudflare Tunnel · Edit by its group ID, DNS · Edit and Zone · Read by their short keys",
      json.loads(q["permissionGroupKeys"][0]) == [{"key": C.TUNNEL_EDIT_ID, "type": "edit"}, {"key": "dns", "type": "edit"}, {"key": "zone", "type": "read"}]
      and len(C.TUNNEL_EDIT_ID) == 32, q)
check("… the token named for the domain; no account ID, no zone ID, no token in it",
      q.get("name") == [f"SelfPrivacy {D}"] and C.token_link(None).endswith("&name=SelfPrivacy%20server") and secrets_kept(C.token_link(D)), q)
o, n0 = io.StringIO(), len(LOG)
with contextlib.redirect_stdout(o):
    rc = C.main(["link", "--domain", D.upper() + "."])
check("link: the link alone on stdout, without a token, nothing asked of Cloudflare", rc == 0 and o.getvalue() == C.token_link(D) + "\n" and len(LOG) == n0, o.getvalue())
o = io.StringIO()
with contextlib.redirect_stdout(o):
    rc = C.main(["link", "--how", "--domain", D])
hw = o.getvalue().splitlines()
check("link --how: the lines dash prints above its question — the link on a line of its own, the one choice left, cfat_, what to do on a notice",
      rc == 0 and f"  {C.token_link(D)}" in hw and any(f"Specified Domains ▸ {D}" in x for x in hw) and any("cfat_" in x for x in hw)
      and any("could not add a permission" in x for x in hw), o.getvalue())
HW = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "docs", "howto", "howto.json"), encoding="utf-8"))["cf-api-token"][-1]
check("the how-to's newest version opens the same form (its link = token_link, the token named 'SelfPrivacy server'); its rows say cfat_",
      HW["rows"][1]["href"] == C.token_link(None) and HW["rows"][1]["act"] == [{"open": C.token_link(None), "say": "the form, filled in"}]
      and "cfat_" in HW["rows"][-1]["say"], HW["rows"][1])

if len(sys.argv) > 1:
    print("== 10. dash's cloudflare_setup with this very tool (subprocesses, no stand-in for it)")
    import importlib.machinery, importlib.util, types
    loader = importlib.machinery.SourceFileLoader("dash_under_test", sys.argv[1])
    d = importlib.util.module_from_spec(importlib.util.spec_from_loader("dash_under_test", loader)); loader.exec_module(d)
    os.environ["SP_COLOR"] = "0"; os.environ["SP_CF_CHECK"] = "0"
    entry = d.entry_by_id(d.load_catalog(), "reach.cloudflare-buy")
    ask = [a for a in entry["asks"] if a["env"] == "CF_API_TOKEN"][0]
    prompts, o = [], io.StringIO()
    with contextlib.redirect_stdout(o):
        got = d.ask_secrets(entry, [f"DOMAIN={D}"], ask_secret=lambda pr: (prompts.append((pr, o.getvalue())), TOKEN)[1], isatty=True)
    before = prompts[0][1] if prompts else ""
    check("req 211: dash's question — above it, the form's link for this domain on a line of its own and the one choice left; the question says cfat_",
          got is not None and d._env_get(got, "CF_API_TOKEN") == TOKEN and f"       {C.token_link(D)}\n" in before
          and f"Specified Domains ▸ {D}" in before and prompts[0][0] == "Cloudflare API token (cfat_…, hidden): " and TOKEN not in o.getvalue(), o.getvalue())
    check("… without a domain no link (the question is asked all the same); an item without `link` has none",
          d.ask_link(ask, []) == [] and d.ask_link(dict(ask, link=None), [f"DOMAIN={D}"]) == [])
    by_hand()
    os.environ["SP_CF_REPLACE_OLD"] = "yes"
    said = []
    env = d.cloudflare_setup(types.SimpleNamespace(to_usb="/dev/sdz", domain=D), entry, ["KEY=/k", f"DOMAIN={D}", f"CF_API_TOKEN={TOKEN}"],
                             fresh=True, out=said.append)
    tok = d._env_get(env or [], "CF_TUNNEL_TOKEN")
    new = [x for x in live_tunnels() if x != HAND]
    check("set up for real through the stand-in, the answer from SP_CF_REPLACE_OLD: the new tunnel's token takes the API token's place",
          env is not None and len(new) == 1 and d._env_get(env, "CF_API_TOKEN") is None and tok and d.cf_tunnel_token(tok)[0] == tok
          and json.loads(base64.b64decode(tok))["t"] == new[0], (env, said))
    check("… the API token went to the tool in its environment only — not on its command line, not into this test's environment",
          "CF_API_TOKEN" not in os.environ and all(TOKEN not in x["p"] for x in LOG))
    by_hand()
    os.environ["SP_CF_REPLACE_OLD"] = "no"
    said = []
    env = d.cloudflare_setup(types.SimpleNamespace(to_usb="/dev/sdz", domain=D), entry, [f"DOMAIN={D}", f"CF_API_TOKEN={TOKEN}"], fresh=True,
                             out=said.append, argv=["run", "install", "--to-usb", "/dev/sdz", "--domain", D, "--reach", "cloudflare", "--name", "buy"])
    check("no: the run stops before the stick is written, nothing changed at Cloudflare", env is None and writes() == []
          and any("/dev/sdz not written" in x for x in said), str(said))
    os.environ.pop("SP_CF_REPLACE_OLD", None)
srv.shutdown()
if os.environ.get("SHOW"):
    print(SHOW1, SHOW2)
print(f"total problems: {bad}")
sys.exit(1 if bad else 0)
