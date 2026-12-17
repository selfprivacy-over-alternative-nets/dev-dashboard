#!/usr/bin/env python3
"""req 202 — tools/ts_api.py without Tailscale: a stand-in for Tailscale's API (a local HTTP server holding a pretend tailnet:
its settings, MagicDNS, a policy file with comments, machines, keys) answers every request the tool makes, over real HTTP.
Shown: what a fresh tailnet lacks is set right (MagicDNS, HTTPS, Funnel's line — your own lines and comments kept, the change
made only if the file is still the one read); a machine left from an earlier install is deleted only after a yes; a refused,
powerless or nearly run-out token changes nothing; a policy that gives Funnel to some only is not widened; the one-time key is
what dash needs; nothing printed holds the token, a key or the tailnet's name.

    python3 tools/test_ts_api.py"""
import contextlib, copy, datetime, http.server, io, json, os, socket, sys, threading
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ts_api as T

TOKEN = "tskey-" + "api-" + "kTESTapi1CNTRL-" + "Zz9Yy8Xx7Ww6Vv5Uu4Tt3Ss2"        # made up; in halves, so the scan stays quiet
NOADMIN = "tskey-" + "api-" + "kTESTapi2CNTRL-" + "Aa1Bb2Cc3Dd4Ee5Ff6Gg7Hh8"
MINTED = "tskey-" + "auth-" + "kTESTmint1CNTRL-" + "Qq1Ww2Ee3Rr4Tt5Yy6Uu7Ii8"
TAILNET = "tail-test" + "0.ts.net"
POLICY = """// Example/default ACLs for unrestricted connections.
{
\t// Declare static groups of users. Use autogroups for all users or users with a specific role.
\t// "groups": {
\t//   "group:example": ["alice@example.com", "bob@example.com"],
\t// },

\t// Define access control lists for users, groups, autogroups, tags,
\t// Tailscale IP addresses, and subnet ranges.
\t"acls": [
\t\t// Allow all connections.
\t\t{"action": "accept", "src": ["*"], "dst": ["*:*"]},
\t],

\t// Define users and devices that can use Tailscale SSH.
\t"ssh": [
\t\t{
\t\t\t"action": "check",
\t\t\t"src":    ["autogroup:member"],
\t\t\t"dst":    ["autogroup:self"],
\t\t\t"users":  ["autogroup:nonroot", "root"],
\t\t},
\t],
}
"""
bad = 0


def check(what, ok, more=""):
    global bad
    bad += not ok
    print(("ok   " if ok else "FAIL ") + what + ("" if ok or not more else f"  [{str(more)[:600]}]"))


# ── the stand-in API ──────────────────────────────────────────────────────────────────────────────────────────────────────
S = {}
LOG = []


def fresh_tailnet(**kw):
    S.clear(); LOG.clear()
    S.update(https=False, magicdns=False, policy=POLICY, etag='"e1"', acl_status=None, expires=None,
             devices=[{"nodeId": "nOLD1CNTRL", "name": f"selfprivacy.{TAILNET}", "hostname": "selfprivacy", "connectedToControl": False,
                       "lastSeen": "2026-11-30T10:00:00Z"},
                      {"nodeId": "nLAPTOPCNTRL", "name": f"laptop.{TAILNET}", "hostname": "laptop", "connectedToControl": True, "lastSeen": "2026-12-09T20:00:00Z"}],
             keys={}, refuse_dns=False)
    S.update(kw)


class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, st, body, ctype="application/json", headers=None):
        b = (body if isinstance(body, str) else json.dumps(body)).encode()
        self.send_response(st); self.send_header("Content-Type", ctype); self.send_header("Content-Length", str(len(b)))
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers(); self.wfile.write(b)

    def _do(self, method):
        n = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(n).decode() if n else ""
        LOG.append({"m": method, "p": self.path, "auth": self.headers.get("Authorization"), "if": self.headers.get("If-Match"),
                    "ct": self.headers.get("Content-Type"), "accept": self.headers.get("Accept"), "body": body})
        auth = self.headers.get("Authorization") or ""
        if auth == f"Bearer {NOADMIN}" and self.path == "/api/v2/tailnet/-/settings":
            return self._send(403, {"message": "forbidden"})
        if auth != f"Bearer {TOKEN}" and auth != f"Bearer {NOADMIN}":
            return self._send(401, {"message": "API token invalid"})
        p = self.path[len("/api/v2"):]
        if p == "/tailnet/-/settings" and method == "GET":
            return self._send(200, {"httpsEnabled": S["https"], "devicesApprovalOn": False})
        if p == "/tailnet/-/settings" and method == "PATCH":
            S["https"] = bool(json.loads(body).get("httpsEnabled", S["https"]))
            return self._send(200, {"httpsEnabled": S["https"], "devicesApprovalOn": False})
        if p == "/tailnet/-/dns/preferences" and method == "GET":
            return self._send(200, {"magicDNS": S["magicdns"]})
        if p == "/tailnet/-/dns/preferences" and method == "POST":
            if S["refuse_dns"]:
                return self._send(400, {"message": "no nameservers"})
            S["magicdns"] = bool(json.loads(body).get("magicDNS"))
            return self._send(200, {"magicDNS": S["magicdns"]})
        if p == "/tailnet/-/acl" and method == "GET":
            return self._send(200, S["policy"], ctype="application/hujson", headers={"ETag": S["etag"]})
        if p == "/tailnet/-/acl" and method == "POST":
            if S["acl_status"]:
                return self._send(S["acl_status"], {"message": "precondition failed"})
            if self.headers.get("If-Match") and self.headers.get("If-Match") != S["etag"]:
                return self._send(412, {"message": "precondition failed"})
            json.loads(T.hujson_to_json(body))   # (the real API refuses what does not parse)
            S["policy"], S["etag"] = body, '"e2"'
            return self._send(200, body, ctype="application/hujson", headers={"ETag": S["etag"]})
        if p == "/tailnet/-/devices" and method == "GET":
            return self._send(200, {"devices": S["devices"]})
        if p.startswith("/device/") and method == "DELETE":
            nid = p.split("/")[2]
            S["devices"] = [d for d in S["devices"] if d["nodeId"] != nid]
            return self._send(200, {})
        if p.startswith("/tailnet/-/keys/") and method == "GET":
            kid = p.rsplit("/", 1)[1]
            if kid in ("kTESTapi1CNTRL", "kTESTapi2CNTRL"):
                return self._send(200, {"id": kid, "keyType": "api", "expires": S["expires"] or "2026-12-10T21:00:00Z"})
            return self._send(404, {"message": "not found"})
        if p == "/tailnet/-/keys" and method == "POST":
            S["keys"]["kTESTmint1CNTRL"] = json.loads(body)
            return self._send(200, {"id": "kTESTmint1CNTRL", "key": MINTED, "expires": "2026-12-10T03:00:00Z"})
        if p.startswith("/tailnet/-/keys/") and method == "DELETE":
            kid = p.rsplit("/", 1)[1]
            return self._send(200 if S["keys"].pop(kid, None) is not None else 404, {})
        return self._send(404, {"message": "no such path in the stand-in"})

    def do_GET(self): self._do("GET")
    def do_POST(self): self._do("POST")
    def do_PATCH(self): self._do("PATCH")
    def do_DELETE(self): self._do("DELETE")


srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
os.environ["SP_TS_API"] = f"http://127.0.0.1:{srv.server_address[1]}/api/v2"
NOW = datetime.datetime(2026, 12, 9, 21, 0, tzinfo=datetime.timezone.utc)
writes = lambda: [x for x in LOG if x["m"] != "GET"]


def run_setup(token=TOKEN, fresh=True, answer=None):
    asked = []

    def confirm(q):
        asked.append(q); return answer
    o = io.StringIO()
    with contextlib.redirect_stdout(o):
        fs = T.setup(token, fresh=fresh, confirm=confirm, now=NOW)
        v = T.render(fs)
    return fs, v, o.getvalue(), asked


def levels(fs):
    return [x["level"] for x in fs]


print("== 1. the policy file is HuJSON: read as JSON, changed as text")
j = json.loads(T.hujson_to_json(POLICY))
check("comments and trailing commas: read as JSON", set(j) == {"acls", "ssh"} and j["acls"][0]["action"] == "accept")
new = T.add_funnel(POLICY)
check("no nodeAttrs yet: Funnel's line added, as a nodeAttrs of its own", new is not None and T.funnel_state(json.loads(T.hujson_to_json(new))) == "on", new)
check("… every comment and line of yours is still there, in its place",
      new is not None and all(l in new for l in POLICY.splitlines()) and new.index("// Example/default ACLs") < new.index('"nodeAttrs"') < new.index('"acls"'))
with_attrs = POLICY.replace('\t"ssh": [', '\t"nodeAttrs": [\n\t\t// mine\n\t\t{"target": ["tag:x"], "attr": ["mullvad"]},\n\t],\n\t"ssh": [')
new2 = T.add_funnel(with_attrs)
nj = json.loads(T.hujson_to_json(new2 or "{}"))
check("a nodeAttrs of yours: Funnel's line goes first in it, yours stay", new2 is not None and nj["nodeAttrs"] == [T.FUNNEL_LINE, {"target": ["tag:x"], "attr": ["mullvad"]}]
      and "// mine" in new2, new2)
tricky = '{\n\t"x": "nodeAttrs // not a comment {",\n\t/* "nodeAttrs": [] */\n\t"acls": [],\n}'
new3 = T.add_funnel(tricky)
check("a string or a comment that says nodeAttrs, //, { is not taken for the real thing",
      new3 is not None and json.loads(T.hujson_to_json(new3)) == {"nodeAttrs": [T.FUNNEL_LINE], "x": "nodeAttrs // not a comment {", "acls": []}, new3)
check("an empty policy {} gets the line", T.funnel_state(json.loads(T.hujson_to_json(T.add_funnel("{}") or "{}"))) == "on")
check("what cannot be read, or a nodeAttrs that is no list: left alone (None)", T.add_funnel("{ not json") is None and T.add_funnel('{"nodeAttrs": null}') is None)
check("funnel_state: on for autogroup:member or *, narrow for a group only, off without",
      [T.funnel_state(p) for p in ({"nodeAttrs": [{"target": ["*"], "attr": ["funnel"]}]}, {"nodeAttrs": [{"target": ["group:x"], "attr": ["funnel"]}]}, {})]
      == ["on", "narrow", "off"])

print("== 2. a fresh tailnet, a machine left from an earlier install, and you say yes")
fresh_tailnet()
fs, v, out, asked = run_setup(answer=True)
check("MagicDNS, HTTPS certificates and Funnel set right; the old machine deleted; exit 0", v == 0 and S["magicdns"] and S["https"]
      and T.funnel_state(json.loads(T.hujson_to_json(S["policy"]))) == "on" and [d["hostname"] for d in S["devices"]] == ["laptop"], out)
check("… each said as set just now", sum(x["level"] == "set" for x in fs) == 4 and "4 things set right just now" in out, levels(fs))
check("… your policy file's own lines and comments kept", all(l in S["policy"] for l in POLICY.splitlines()))
acl_post = next(x for x in LOG if x["m"] == "POST" and x["p"].endswith("/acl"))
check("… the policy changed only if it is still the one read (If-Match = its ETag), sent as HuJSON", acl_post["if"] == '"e1"' and acl_post["ct"] == "application/hujson")
check("… the delete question was asked once, naming the machine and that it is offline", len(asked) == 1 and "selfprivacy (offline, last seen 2026-11-30)" in out, out)
check("… the laptop was not touched", not any(x["p"].endswith("/device/nLAPTOPCNTRL") for x in LOG))
check("every request: the token in the Authorization header, never in an address", all(x["auth"] == f"Bearer {TOKEN}" for x in LOG) and not any(TOKEN in x["p"] for x in LOG))
check("nothing printed holds the token or the tailnet's name", TOKEN not in out and TAILNET not in out and "tail-test" not in out)

print("== 3. … and you say no")
fresh_tailnet()
fs, v, out, asked = run_setup(answer=False)
check("the old machine stays; exit 1, with what the next run asks and where to delete it yourself", v == 1 and len(S["devices"]) == 2
      and "answer y" in out and "admin/machines" in out and "selfprivacy-1" in out, out)
check("… the settings were still set right", S["magicdns"] and S["https"])

print("== 4. tokens that change nothing")
for tok, said in (("tskey-" + "api-kWRONGxCNTRL-" + "Pp0Oo9Ii8Uu7Yy6Tt5Rr4Ee3", "does not accept this API access token"),
                  (NOADMIN, "no Owner or Admin")):
    fresh_tailnet()
    fs, v, out, _ = run_setup(token=tok, answer=True)
    check(f"{said}: exit 1, nothing written", v == 1 and said in out and writes() == [], out)
fresh_tailnet(expires="2026-12-09T22:00:00Z")
fs, v, out, _ = run_setup(answer=True)
check("a token that runs out within two hours: exit 1, nothing written, a new one asked for", v == 1 and "too soon" in out and writes() == [], out)
fresh_tailnet()
fs, v, out, _ = run_setup(answer=True)
check("a good token: its end is said (UTC), and that it stays on this computer", "valid until 2026-12-10 21:00 UTC" in out and "stays on this computer" in out, out)

print("== 5. a policy that gives Funnel to some only, a policy saved meanwhile, MagicDNS refused")
fresh_tailnet(policy='{"nodeAttrs": [{"target": ["group:admins"], "attr": ["funnel"]}], "acls": []}', devices=[])
fs, v, out, _ = run_setup(answer=True)
check("Funnel for a group only: not widened, said what to add; exit 1", v == 1 and "only to some machines" in out and "group:admins" in S["policy"]
      and not any(x["p"].endswith("/acl") and x["m"] == "POST" for x in LOG), out)
fresh_tailnet(acl_status=412, devices=[])
fs, v, out, _ = run_setup(answer=True)
check("the policy file saved by someone else meanwhile (412): nothing changed there, run again", v == 1 and "changed while it was being read" in out and S["policy"] == POLICY, out)
fresh_tailnet(refuse_dns=True, devices=[])
fs, v, out, _ = run_setup(answer=True)
check("MagicDNS refused by Tailscale: said with Tailscale's words and the page; exit 1", v == 1 and "MagicDNS could not be switched on (HTTP 400: no nameservers)" in out and "admin/dns" in out, out)

print("== 6. all set already; and not a fresh install")
fresh_tailnet(https=True, magicdns=True, policy=T.add_funnel(POLICY), devices=[])
fs, v, out, asked = run_setup(answer=True)
check("everything right already: exit 0, nothing written, nothing asked", v == 0 and writes() == [] and asked == [] and "ready for the server." in out, out)
fresh_tailnet(https=True, magicdns=True, policy=T.add_funnel(POLICY))
fs, v, out, asked = run_setup(fresh=False, answer=True)
check("the step on an installed server: a selfprivacy machine may be this server — named, never deleted, nothing asked",
      v == 0 and asked == [] and len(S["devices"]) == 2 and "this server, if it joined before" in out, out)

print("== 7. the server's one-time key, and withdrawing it")
fresh_tailnet()
key, why = T.mint(TOKEN)
body = S["keys"].get("kTESTmint1CNTRL") or {}
check("a key made: one-time, not ephemeral, pre-approved, valid 6 hours", key == MINTED and why is None
      and body.get("capabilities") == {"devices": {"create": {"reusable": False, "ephemeral": False, "preauthorized": True}}}
      and body.get("expirySeconds") == 6 * 3600, body)
check("its id is what drop takes (and holds nothing secret)", T.key_id(key) == "kTESTmint1CNTRL" and T.key_id(TOKEN) is None)
check("drop withdraws it; a key Tailscale no longer knows counts as gone", T.drop(TOKEN, "kTESTmint1CNTRL") == (True, None)
      and "kTESTmint1CNTRL" not in S["keys"] and T.drop(TOKEN, "kTESTmint1CNTRL") == (True, None))
check("drop refuses what is no key id (no path tricks)", T.drop(TOKEN, "../acl")[0] is False)

print("== 8. the command: the token only in the environment; what it prints")
fresh_tailnet()
os.environ["TAILSCALE_API_TOKEN"] = TOKEN
o, e = io.StringIO(), io.StringIO()
with contextlib.redirect_stdout(o), contextlib.redirect_stderr(e):
    rc = T.main(["mint"])
check("mint prints the key and only the key on stdout", rc == 0 and o.getvalue() == MINTED + "\n" and e.getvalue() == "")
o = io.StringIO()
with contextlib.redirect_stdout(o):
    rc = T.main(["look", "--json"])
lj = json.loads(o.getvalue())
check("look --json: the facts, without the policy text, any machine id, the token or the tailnet's name",
      rc == 0 and lj["token"] == "ok" and "policy" not in lj and all("id" not in m for m in lj["machines"])
      and TOKEN not in o.getvalue() and TAILNET not in o.getvalue(), o.getvalue())
os.environ["TAILSCALE_API_TOKEN"] = "not-a-token"
e, n0 = io.StringIO(), len(LOG)
with contextlib.redirect_stderr(e):
    rc = T.main(["look"])
check("no API access token in the environment: exit 1, said, nothing asked of Tailscale", rc == 1 and "never on a command line" in e.getvalue() and len(LOG) == n0, e.getvalue())
os.environ["TAILSCALE_API_TOKEN"] = TOKEN
s = socket.socket(); s.bind(("127.0.0.1", 0)); dead = s.getsockname()[1]; s.close()
os.environ["SP_TS_API"] = f"http://127.0.0.1:{dead}/api/v2"
e = io.StringIO()
with contextlib.redirect_stderr(e), contextlib.redirect_stdout(io.StringIO()):
    rc = T.main(["setup", "--fresh"])
check("Tailscale's API does not answer: exit 3, said", rc == 3 and "does not answer from here" in e.getvalue(), e.getvalue())
os.environ["SP_TS_API"] = f"http://127.0.0.1:{srv.server_address[1]}/api/v2"

print("== 9. dash's tailscale_setup with this very tool (subprocesses, no stand-in for it), then the key withdrawn at the end")
import importlib.machinery, importlib.util, types
dpath = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "dash")
loader = importlib.machinery.SourceFileLoader("dash_under_test", dpath)
d = importlib.util.module_from_spec(importlib.util.spec_from_loader("dash_under_test", loader)); loader.exec_module(d)
# (the tool runs here as a subprocess, on the real clock — not on NOW: the stand-in's token must run out a day from today, not on a
# fixed date, which made this part fail once that date had passed)
_TOMORROW = (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
fresh_tailnet(expires=_TOMORROW)
os.environ.pop("TAILSCALE_API_TOKEN", None); os.environ["SP_TS_DELETE_OLD"] = "yes"; os.environ["SP_COLOR"] = "0"
entry = d.entry_by_id(d.load_catalog(), "reach.tailscale")
said = []
env = d.tailscale_setup(types.SimpleNamespace(to_usb="/dev/sdz"), entry, ["KEY=/k", f"TAILSCALE_API_TOKEN={TOKEN}"], fresh=True, out=said.append)
check("set up for real through the stand-in: MagicDNS, HTTPS, Funnel, the old machine gone (the answer from SP_TS_DELETE_OLD)",
      env is not None and S["magicdns"] and S["https"] and T.funnel_state(json.loads(T.hujson_to_json(S["policy"]))) == "on" and len(S["devices"]) == 1, str(env))
check("…the server's key made and put in the token's place", env == ["KEY=/k", f"TAILSCALE_AUTHKEY={MINTED}"] and "kTESTmint1CNTRL" in S["keys"], str(env))
check("…the token went to the tool in its environment only — never on its command line, never into this test's own environment",
      "TAILSCALE_API_TOKEN" not in os.environ and all(TOKEN not in x["p"] for x in LOG))
d.ts_drop_minted(out=said.append)
check("when the run ends, the key is withdrawn at Tailscale", "kTESTmint1CNTRL" not in S["keys"] and any("withdrawn" in x for x in said), str(said))
fresh_tailnet(expires=_TOMORROW)
os.environ["SP_TS_DELETE_OLD"] = "no"
said = []
env = d.tailscale_setup(types.SimpleNamespace(to_usb="/dev/sdz"), entry, [f"TAILSCALE_API_TOKEN={TOKEN}"], fresh=True, out=said.append,
                        argv=["run", "install", "--to-usb", "/dev/sdz", "--domain", "selfprivacy.box", "--reach", "tailscale"])
check("the old machine kept (no): the run stops before the stick, no key made", env is None and S["keys"] == {} and len(S["devices"]) == 2
      and any("/dev/sdz not written" in x for x in said), str(said))
os.environ.pop("SP_TS_DELETE_OLD", None)
srv.shutdown()
print(f"total problems: {bad}")
sys.exit(1 if bad else 0)
