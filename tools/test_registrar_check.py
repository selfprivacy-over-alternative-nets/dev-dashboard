#!/usr/bin/env python3
"""Tests tools/registrar_check.py (req 197) without the internet, a domain or a registrar: the registry's database as it comes
over HTTP (against a small web server on this computer, and every shape of an RDAP answer), and every decision — on a pretend
internet (the root, a registry with THREE nameservers and a database, Cloudflare's two nameservers, an earlier provider's,
three public resolvers) set up as each state a domain can be in at a registrar: everything right; each single setting wrong;
a setting passed on but not published by every nameserver of the registry yet; a registry without a database; a domain on
hold, ended, not registered. All names, numbers and addresses here are made up. Writes nothing.
  python3 tools/test_registrar_check.py"""
import contextlib, http.server, importlib.util, io, json, os, struct, base64, sys, threading

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("registrar_check", os.path.join(HERE, "registrar_check.py"))
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
c = m.c

ok = True


def check(name, cond, extra=""):
    global ok
    ok &= bool(cond)
    print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if extra and not cond else ""))


# ── 1. the registry's database, as it comes over HTTP ────────────────────────────────────────────────────────────────────
print("== 1. the registry's database (RDAP)")
KEY = struct.pack(">HBB", 257, 3, 13) + bytes(range(64))        # a DNSKEY as it goes over the wire
DOC = {"objectClassName": "domain", "ldhName": "example.org", "status": ["Active", "client transfer prohibited"],
       "nameservers": [{"ldhName": "TOM.ns.cloudflare.com"}, {"ldhName": "lia.ns.cloudflare.com"}],
       "secureDNS": {"delegationSigned": True, "dsData": [{"keyTag": 4711, "algorithm": 13, "digestType": 2, "digest": "00"}]},
       "entities": [{"roles": ["registrant"], "vcardArray": ["vcard", [["version", {}, "text", "4.0"], ["fn", {}, "text", "REDACTED"]]]},
                    {"roles": ["registrar"], "vcardArray": ["vcard", [["version", {}, "text", "4.0"], ["fn", {}, "text", "Example Registrar B.V."]]]},
                    {"roles": ["reseller"], "vcardArray": ["vcard", [["fn", {}, "text", "Example Hosting"]]]}],
       "events": [{"eventAction": "registration", "eventDate": "2020-01-01T00:00:00Z"},
                  {"eventAction": "last changed", "eventDate": "2026-12-08T18:00:00Z"},
                  {"eventAction": "expiration", "eventDate": "2027-01-01T00:00:00+00:00"}]}
BOOT = {"services": [[["net", "com"], ["https://rdap.registry-one.example/v1"]], [["org"], ["http://plain.example/", "https://rdap.registry-two.example/"]],
                     [["plainonly"], ["http://plain.example/"]]]}


def web(pages):
    """A `get` like http_json, answering from {url: (status, object)}; it notes what was asked."""
    asked = []

    def get(url, timeout=10):
        asked.append(url)
        return pages.get(url, (0, None))
    get.asked = asked
    return get


g = web({m.BOOTSTRAP: (200, BOOT), "https://rdap.registry-two.example/domain/example.org": (200, DOC)})
r = m.rdap_look("Example.ORG.", g)
check("the registry is found by the domain's ending, and asked over https for the domain",
      g.asked == [m.BOOTSTRAP, "https://rdap.registry-two.example/domain/example.org"], str(g.asked))
check("… its status, nameservers, DNSSEC key number, registrar and reseller are read",
      r["found"] and r["status"] == ["active", "client transfer prohibited"] and r["ns"] == ["lia.ns.cloudflare.com.", "tom.ns.cloudflare.com."]
      and r["ds"] == [4711] and r["registrar"] == "Example Registrar B.V." and r["reseller"] == "Example Hosting", str(r))
check("… and when it last changed and when the registration ends", r["changed"] == 1796752800.0 and r["expires"] == 1798761600.0, str(r))
doc = dict(DOC, secureDNS={"delegationSigned": True, "keyData": [{"flags": 257, "protocol": 3, "algorithm": 13, "publicKey": base64.b64encode(bytes(range(64))).decode()}]})
r = m.rdap_look("example.org", web({m.BOOTSTRAP: (200, BOOT), "https://rdap.registry-two.example/domain/example.org": (200, doc)}))
check("a registry that keeps the key itself, not its DS record: the same key number", r["ds"] == [c.key_tag(KEY)], str(r))
r = m.rdap_look("example.org", web({m.BOOTSTRAP: (200, BOOT), "https://rdap.registry-two.example/domain/example.org": (200, dict(DOC, secureDNS={"delegationSigned": False}))}))
check("DNSSEC off in the database: no key (an empty list)", r["ds"] == [], str(r))
doc = {k: v for k, v in DOC.items() if k not in ("secureDNS", "nameservers", "entities", "events")}
r = m.rdap_look("example.org", web({m.BOOTSTRAP: (200, BOOT), "https://rdap.registry-two.example/domain/example.org": (200, doc)}))
check("a database that does not show nameservers or DNSSEC: 'not shown', never 'none'",
      r["found"] and r["ns"] is None and r["ds"] is None and r["registrar"] is None and r["changed"] is None, str(r))
for st, want, what in ((404, {"found": False}, "no such domain there"), (429, {"error": "limit"}, "the registry takes no more questions for now"),
                       (500, {"error": "unreachable"}, "the registry's database fails"), (0, {"error": "unreachable"}, "no connection")):
    r = m.rdap_look("example.org", web({m.BOOTSTRAP: (200, BOOT), "https://rdap.registry-two.example/domain/example.org": (st, None)}))
    check(f"{what} → {want}", r == want, str(r))
r = m.rdap_look("example.org", web({m.BOOTSTRAP: (200, BOOT), "https://rdap.registry-two.example/domain/example.org": (200, {"objectClassName": "error"})}))
check("an answer that is not about a domain → could not look", r == {"error": "unreachable"}, str(r))
check("an ending whose registry offers no such look → 'none'", m.rdap_look("example.de", web({m.BOOTSTRAP: (200, BOOT)})) == {"error": "none"})
g = web({m.BOOTSTRAP: (200, BOOT), "http://plain.example/domain/example.plainonly": (200, DOC)})
check("a registry listed only without https is never asked", m.rdap_look("example.plainonly", g) == {"error": "none"} and g.asked == [m.BOOTSTRAP], str(g.asked))
check("the list of registries cannot be read → could not look", m.rdap_look("example.org", web({})) == {"error": "unreachable"})
g = web({m.BOOTSTRAP: (200, BOOT), "https://rdap.registry-one.example/v1/domain/example.com": (404, None)})
m.rdap_look("example.com", g)
check("a registry's address without a closing slash gets one", g.asked[-1] == "https://rdap.registry-one.example/v1/domain/example.com", str(g.asked))


class Pages(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        code, body = {"/ok": (200, b'{"objectClassName": "domain"}'), "/none": (404, b"{}"), "/limit": (429, b""), "/text": (200, b"<html>")}.get(self.path, (500, b""))
        self.seen.append((self.path, self.headers.get("Accept"), self.headers.get("User-Agent")))
        self.send_response(code)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


Pages.seen = []
srv = http.server.HTTPServer(("127.0.0.1", 0), Pages)
threading.Thread(target=srv.serve_forever, daemon=True).start()
url = f"http://127.0.0.1:{srv.server_address[1]}"
check("over a real connection: a JSON answer", m.http_json(url + "/ok") == (200, {"objectClassName": "domain"}))
check("… not found, and 'too many questions', come back as their status", m.http_json(url + "/none") == (404, None) and m.http_json(url + "/limit") == (429, None))
check("… an answer that is no JSON, and no connection at all, are 'no answer'", m.http_json(url + "/text") == (0, None))
check("… it asks for RDAP's JSON and says nothing about this computer or its user",
      all(a and "application/rdap+json" in a and u == "registrar_check" for _p, a, u in Pages.seen), str(Pages.seen))
srv.shutdown()
srv.server_close()
check("… a closed port is 'no answer'", m.http_json(url + "/ok", timeout=2) == (0, None))

# ── 2. a pretend internet ────────────────────────────────────────────────────────────────────────────────────────────────
print("== 2. every state of a domain at its registrar")
ROOT, NS1, NS2, OTHER = "198.41.0.4", "198.51.100.1", "198.51.100.2", "203.0.113.9"
REGS = {"a0.org.example.": "192.0.2.1", "b0.org.example.": "192.0.2.2", "c0.org.example.": "192.0.2.3"}
RA, RB, RC = "a0.org.example.", "b0.org.example.", "c0.org.example."
RES = ["1.1.1.1", "8.8.8.8", "9.9.9.9"]
CFNS = ["lia.ns.cloudflare.com.", "tom.ns.cloudflare.com."]
CFNS2 = ["ann.ns.cloudflare.com.", "bob.ns.cloudflare.com."]
OLDNS = ["ns1.registrar.example.", "ns2.registrar.example."]
A, NS, SOA, DS, KEYT = c.T["A"], c.T["NS"], c.T["SOA"], c.T["DS"], c.T["DNSKEY"]
NOW = 1796760000          # a fixed moment, so "until about HH:MM" can be checked


def R(rcode=0, aa=False, ra=False, an=(), ns=(), ar=()):
    return c.Reply(rcode, aa, False, ra, list(an), list(ns), list(ar))


def rr(name, rtype, data, ttl=300):
    return {"name": c.fq(name), "type": rtype, "ttl": ttl, "data": data}


class World:
    """root → the registry of .org (three nameservers, a database) → the domain's nameservers; three resolvers. Each field is one
    thing a registrar has passed on, or not — or the registry has published, or not yet."""

    def __init__(self, **kw):
        self.zone = "example.org."
        self.published = True           # does the registry publish the domain at all?
        self.db = {"found": True, "status": ["active"], "ns": list(CFNS), "ds": [], "registrar": "Example Registrar B.V.",
                   "reseller": None, "changed": NOW - 3600, "expires": None}      # the registry's database
        self.reg_ns = list(CFNS)        # what the registry's nameservers publish …
        self.reg_ds = []
        self.ns_at = {}                 # … and what a single one of them still publishes instead: {name: [...]}
        self.ds_at = {}
        self.silent = set()             # nameservers of the registry that do not answer
        self.cf = {NS1: CFNS, NS2: CFNS}   # which pair each Cloudflare nameserver says the domain has; None = it does not know the domain
        self.cf_dead = False
        self.keys = []                  # the keys the domain is signed with at Cloudflare
        self.old_keys = []              # … and at the provider before
        self.res = "NOERROR"            # what public resolvers answer; "SERVFAIL" = with DNSSEC checking on
        self.unchecked = "NOERROR"      # … and with it off
        self.res_ns = list(CFNS)        # the nameservers they go to
        self.res_at = {}                # … and a single one of them: {ip: [...]}
        self.ns_ttl, self.ds_ttl = 1200, 1800
        self.hijack = self.dead = False
        self.asked, self.asked_db = [], []
        for k, v in kw.items():
            setattr(self, k, v)

    def addrs(self, name):
        name = c.fq(name)
        return [REGS[name]] if name in REGS else {CFNS[0]: [NS1], CFNS[1]: [NS2], CFNS2[0]: [NS1], CFNS2[1]: [NS2]}.get(name, [OTHER])

    def rdap(self, name):
        self.asked_db.append(c.fq(name))
        return json.loads(json.dumps(self.db)) if c.fq(name) == self.zone or "error" in self.db else {"found": False}

    def ask(self, server, name, rtype, rd=False, cd=False, do=False):
        name, t = c.fq(name), c.T[rtype]
        self.asked.append((server, name, rtype))
        if self.dead:
            return None
        if server == ROOT:
            if self.hijack:
                return R(ra=True, an=[rr(name, NS, "ns.filter.example.")])
            return R(ns=[rr("org.", NS, n) for n in REGS], ar=[rr(n, A, ip) for n, ip in REGS.items()])
        if server in REGS.values():
            me = next(n for n, ip in REGS.items() if ip == server)
            if me in self.silent:
                return None
            if name == "org.":
                return R(aa=True, an=[rr("org.", NS, n) for n in REGS])
            if not self.published or not (name == self.zone or name.endswith("." + self.zone)):
                return R(3, aa=True, ns=[rr("org.", SOA, RA)])
            if t == DS and name == self.zone:
                return R(aa=True, an=[rr(self.zone, DS, {"tag": k, "alg": 13}, 3600) for k in self.ds_at.get(me, self.reg_ds)])
            return R(ns=[rr(self.zone, NS, n) for n in self.ns_at.get(me, self.reg_ns)])
        if server in (NS1, NS2):
            if self.cf_dead:
                return None
            if self.cf.get(server) is None:
                return R(5)
            if name == self.zone and t == SOA:
                return R(aa=True, an=[rr(name, SOA, CFNS[0])])
            if name == self.zone and t == NS:
                return R(aa=True, an=[rr(name, NS, n) for n in self.cf[server]])
            if name == self.zone and t == KEYT:
                return R(aa=True, an=[rr(name, KEYT, {"flags": 257, "alg": 13, "tag": k}) for k in self.keys])
            return R(aa=True)
        if server == OTHER:
            if t == KEYT:
                return R(aa=True, an=[rr(name, KEYT, {"flags": 257, "alg": 13, "tag": k}) for k in self.old_keys])
            return R(aa=True, an=[rr(name, SOA, OLDNS[0])] if t == SOA else [])
        if server in RES:
            if self.res == "SERVFAIL" and (not cd or self.unchecked != "NOERROR"):
                return R(2, ra=True)
            if t == DS:
                return R(ra=True, an=[rr(name, DS, {"tag": 4711, "alg": 13}, self.ds_ttl)] if self.ds_ttl else [])
            if t == NS:
                return R(ra=True, an=[rr(name, NS, n, self.ns_ttl) for n in self.res_at.get(server, self.res_ns)])
            return R(ra=True, an=[rr(name, SOA, CFNS[0])])
        return None


def look(wd, domain="example.org"):
    f = m.gather(domain, dns=wd, rdap=wd.rdap, roots=[ROOT], addrs=wd.addrs, resolvers=RES)
    found = m.judge(f, now=NOW)
    return f, found, m.verdict(found)


def lv(found, level):
    return [x["text"] for x in found if x["level"] == level]


def has(found, level, *parts):
    return any(x["level"] == level and all(p in x["text"] + "\n" + "\n".join(x["fix"]) for p in parts) for x in found)


def db(**kw):
    d = World().db
    d.update(kw)
    return d


wd = World()
f, found, v = look(wd)
check("everything right: nothing to put right, nothing to wait for (exit 0)", v == 0 and len(lv(found, "ok")) == 4 and len(found) == 4, str(found))
check("… registered: active, the registrar by name, the time of the last change there",
      has(found, "ok", "registered: example.org is active at the registry of .org — registrar: Example Registrar B.V.", "last change there: " + m.when(NOW - 3600)), str(found[:1]))
check("… nameservers: in the database, published by all three, and the two Cloudflare gave the domain",
      has(found, "ok", "nameservers: Cloudflare's two (lia.ns.cloudflare.com, tom.ns.cloudflare.com) — in the registry's database, "
                       "published by all of the registry's 3 nameservers, and the two Cloudflare gave example.org"), str(lv(found, "ok")))
check("… DNSSEC: off, in the database and at every nameserver of the registry",
      has(found, "ok", "DNSSEC: off — no key in the registry's database, no record at any of the registry's 3 nameservers"), str(lv(found, "ok")))
check("… the world: public resolvers go to Cloudflare's nameservers",
      has(found, "ok", "the world: public resolvers (1.1.1.1, 8.8.8.8, 9.9.9.9) go to Cloudflare's nameservers for example.org"), str(lv(found, "ok")))
check("EVERY nameserver of the registry is asked, for the nameservers and for the DNSSEC record",
      all((ip, "example.org.", t) in wd.asked for ip in REGS.values() for t in ("NS", "DS")), str(wd.asked))
check("the database is asked for the registered domain", wd.asked_db == ["example.org."], str(wd.asked_db))
check("the facts are plain data (--json)", json.loads(json.dumps(f))["registry"][RC] == {"ns": CFNS, "nx": False, "ds": []}, str(f.get("registry")))

# nameservers
f, found, v = look(World(db=db(ns=OLDNS), reg_ns=OLDNS, res_ns=OLDNS, cf={NS1: None, NS2: None}))
check("the registrar never passed Cloudflare's nameservers on: to put right there (exit 1), with what to do",
      v == 1 and has(found, "bad", "nameservers: the registry's database lists ns1.registrar.example, ns2.registrar.example for example.org — not Cloudflare's",
                     "at your registrar replace the domain's nameservers with the two Cloudflare shows you"), str(found))
check("… that is the one point: nothing else is counted against it", len(lv(found, "bad")) == 1 and not lv(found, "wait"), str(found))
f, found, v = look(World(ns_at={RC: OLDNS}))
check("passed on, but one nameserver of the registry still publishes the old ones: only to wait for (exit 2), and it says which one",
      v == 2 and has(found, "wait", "your registrar has passed on Cloudflare's two", "they are in the registry's database",
                     "1 of the registry's 3 nameservers (c0.org.example) still publishes the ones from before (ns1.registrar.example, ns2.registrar.example)",
                     "Nothing to do but wait") and not lv(found, "bad"), str(found))
f, found, v = look(World(reg_ns=OLDNS, res_ns=OLDNS))
check("… none of them publishes it yet: still only to wait for — the database has it",
      v == 2 and has(found, "wait", "all of the registry's 3 nameservers still publish the ones from before")
      and has(found, "wait", "the world: public resolvers (1.1.1.1, 8.8.8.8, 9.9.9.9) still go to the nameservers from before", "for up to 20 more minutes"), str(found))
f, found, v = look(World(db=db(ns=CFNS + ["ns1.registrar.example."]), reg_ns=CFNS + ["ns1.registrar.example."]))
check("Cloudflare's nameservers and one of the old provider as well: remove the other",
      v == 1 and has(found, "bad", "lists Cloudflare's nameservers for example.org, and others as well: ns1.registrar.example",
                     "At your registrar remove ns1.registrar.example"), str(found))
f, found, v = look(World(db=db(ns=[])))
check("no nameservers in the database any more (the registry's nameservers still publish the old state)",
      v == 1 and has(found, "bad", "nameservers: the registry's database lists none for example.org", "At your registrar set the nameservers"), str(found))
f, found, v = look(World(db=db(ns=[], status=["inactive"]), reg_ns=[]))
check("… and none published either: the domain is off the air, said as the one point",
      v == 1 and len(found) == 1 and has(found, "bad", "the registry publishes nothing for it", "no nameservers are set for it at the registry"), str(found))
f, found, v = look(World(db=db(ns=CFNS2), reg_ns=CFNS2, cf={NS1: None, NS2: None}))
check("two Cloudflare nameservers that do not know the domain (another account's pair)",
      v == 1 and has(found, "bad", "Cloudflare's, but ann.ns.cloudflare.com, bob.ns.cloudflare.com do not answer for example.org",
                     "the two of another account", "set exactly those at your registrar"), str(found))
f, found, v = look(World(cf={NS1: CFNS2, NS2: CFNS2}))
check("the registrar lists another pair than Cloudflare gave this domain",
      v == 1 and has(found, "bad", "lists lia.ns.cloudflare.com, tom.ns.cloudflare.com for example.org, but Cloudflare gave this domain ann.ns.cloudflare.com, bob.ns.cloudflare.com"), str(found))
f, found, v = look(World(cf_dead=True))
check("Cloudflare's nameservers cannot be asked from here: the registrar's part is right, the pair is said not to be verified",
      v == 0 and has(found, "ok", "nameservers: Cloudflare's two", "published by all of the registry's 3 nameservers")
      and not has(found, "ok", "the two Cloudflare gave") and has(found, "note", "that these two are the ones Cloudflare gave example.org is not verified"), str(found))
f, found, v = look(World(silent={RB}))
check("a nameserver of the registry that does not answer is left out of the count, not held against the registrar",
      v == 0 and has(found, "ok", "published by all of the registry's 2 nameservers"), str(found))

# DNSSEC
f, found, v = look(World(db=db(ds=[4711]), reg_ds=[4711], res="SERVFAIL"))
check("the old provider's key is still in the database: to put right at the registrar (exit 1)",
      v == 1 and has(found, "bad", "DNSSEC: the registry's database holds a DNSSEC record for example.org (key 4711), and the domain is not signed at Cloudflare",
                     "website and mail too", "At your registrar switch DNSSEC off for example.org",
                     "Done that already? Your registrar has not passed it on: the registry's database still holds the key"), str(found))
check("… the resolvers' \"server failure\" follows from it: a note, not a second point",
      len(lv(found, "bad")) == 1 and has(found, "note", "the world: public resolvers (1.1.1.1, 8.8.8.8, 9.9.9.9) answer \"server failure\"", "follows from the point above"), str(found))
f, found, v = look(World(ds_at={RB: [4711]}, res="SERVFAIL"))
check("switched off and passed on, one nameserver of the registry still publishes the record: only to wait for (exit 2)",
      v == 2 and not lv(found, "bad") and has(found, "wait", "DNSSEC: switched off at your registrar — the registry's database holds no key any more",
                                              "1 of the registry's 3 nameservers (b0.org.example) still publishes the old record (key 4711)"), str(found))
check("… and the resolvers that still hold it: for how long, until about when",
      has(found, "wait", "still hold the old DNSSEC record of example.org", "for up to 30 more minutes (until about " + __import__("time").strftime("%H:%M", __import__("time").localtime(NOW + 1860)) + ")"), str(lv(found, "wait")))
f, found, v = look(World(res="SERVFAIL", ds_ttl=600))
check("gone from the registry altogether, resolvers still remember it: DNSSEC ✓, the world waits (exit 2)",
      v == 2 and has(found, "ok", "DNSSEC: off") and has(found, "wait", "for up to 10 more minutes") and len(lv(found, "wait")) == 1, str(found))
f, found, v = look(World(db=db(ds=[4711]), reg_ds=[4711], keys=[4711, 222]))
check("DNSSEC on with the key the domain is signed with at Cloudflare: right",
      v == 0 and has(found, "ok", "DNSSEC: on, and right — the registry's record (key 4711) names the key example.org is signed with"), str(found))
f, found, v = look(World(db=db(ds=[4711]), reg_ds=[4711], keys=[222]))
check("DNSSEC on with another key than the domain is signed with: to put right", v == 1 and has(found, "bad", "(key 4711), and the domain is signed with another key"), str(found))
f, found, v = look(World(db=db(ns=OLDNS, ds=[4711]), reg_ns=OLDNS, reg_ds=[4711], res_ns=OLDNS, cf={NS1: None, NS2: None}, old_keys=[4711]))
check("not at Cloudflare yet, the old provider's DNSSEC on: one point (the nameservers), and the warning to switch DNSSEC off first",
      v == 1 and len(lv(found, "bad")) == 1 and has(found, "note", "DNSSEC: on at the registry (key 4711)", "Switch it off at your registrar BEFORE the nameservers go to Cloudflare"), str(found))
f, found, v = look(World(db=db(ns=OLDNS, ds=[4711]), reg_ns=OLDNS, reg_ds=[4711], res_ns=OLDNS, cf={NS1: None, NS2: None}))
check("… and a key there that the old provider does not sign with either: two points",
      v == 1 and len(lv(found, "bad")) == 2 and has(found, "bad", "(key 4711), and the domain is not signed."), str(found))
f, found, v = look(World(db=db(ns=OLDNS), reg_ns=OLDNS, res_ns=OLDNS, cf={NS1: None, NS2: None}))
g2 = m.judge(f, now=NOW, via_cloudflare=True)
check("nameservers of another provider while the route's names are seen to go through Cloudflare all the same (the caller says so): no fault",
      m.verdict(g2) == 0 and has(g2, "note", "example.org is not on Cloudflare's own nameservers (ns1.registrar.example, ns2.registrar.example), but its names do go through Cloudflare: fine")
      and has(g2, "ok", "the world: public resolvers (1.1.1.1, 8.8.8.8, 9.9.9.9) go to the domain's nameservers for example.org"), str(g2))
g3 = m.judge(look(World(db=db(ns=CFNS + ["ns1.registrar.example."]), reg_ns=CFNS + ["ns1.registrar.example."]))[0], now=NOW, via_cloudflare=True)
check("… but Cloudflare's nameservers WITH another one next to them stay a fault", m.verdict(g3) == 1 and has(g3, "bad", "and others as well: ns1.registrar.example"), str(g3))
check("… the domain's own records are then asked at the nameservers it has; at Cloudflare's when it has those",
      f["servers"] == [OTHER] and look(World())[0]["servers"] == [NS1, NS2] and look(World(ns_at={RC: OLDNS}))[0]["servers"] == [NS1, NS2], str(f["servers"]))
f, found, v = look(World(db=db(ds=[4711]), reg_ds=[4711], res="SERVFAIL"))
check("every finding says which part it is about (the look at Cloudflare reads that)",
      [x["part"] for x in found] == ["registered", "nameservers", "dnssec", "world"] and [x["level"] for x in found] == ["ok", "ok", "bad", "note"], str(found))
f, found, v = look(World(db=db(ds=[4711]), reg_ds=[4711], cf_dead=True))
check("a key at the registry, Cloudflare's nameservers not to be asked: said, not judged",
      v == 0 and has(found, "note", "DNSSEC: the registry holds a record for example.org (key 4711)", "could not be asked from this network"), str(found))

# a registry without a public database
f, found, v = look(World(db={"error": "none"}))
check("a registry that offers no look into its database: judged by its nameservers, and it says so (exit 0)",
      v == 0 and has(found, "ok", "registered: example.org is active at the registry of .org") and not has(found, "ok", "registrar:")
      and has(found, "note", "the registry of .org offers no public look into its database", "judged by what its nameservers publish")
      and has(found, "ok", "nameservers: Cloudflare's two (lia.ns.cloudflare.com, tom.ns.cloudflare.com) — published by all of the registry's 3 nameservers")
      and has(found, "ok", "DNSSEC: off — no record at any of the registry's 3 nameservers"), str(found))
f, found, v = look(World(db={"error": "none"}, reg_ns=OLDNS, res_ns=OLDNS, cf={NS1: None, NS2: None}))
check("… the old nameservers published: to put right", v == 1 and has(found, "bad", "nameservers: the registry lists ns1.registrar.example, ns2.registrar.example for example.org — not Cloudflare's"), str(found))
f, found, v = look(World(db={"error": "none"}, ns_at={RA: OLDNS}))
check("… its nameservers do not agree yet: the registry is publishing the change — to wait for",
      v == 2 and has(found, "wait", "2 of the registry's 3 nameservers (b0.org.example, c0.org.example) publish them",
                     "1 of the registry's 3 nameservers (a0.org.example) still publishes the ones from before"), str(found))
f, found, v = look(World(db={"error": "none"}, reg_ds=[4711], res="SERVFAIL"))
check("… an old DNSSEC record at all of them: to put right, 'the registry still publishes the record'",
      v == 1 and has(found, "bad", "DNSSEC: the registry holds a DNSSEC record for example.org (key 4711)", "the registry still publishes the record"), str(found))
f, found, v = look(World(db={"error": "none"}, ds_at={RA: [4711]}))
check("… the record at one of them only: the registry is in the middle of a change — to wait for",
      v == 2 and has(found, "wait", "1 of the registry's 3 nameservers (a0.org.example) publishes a DNSSEC record for example.org (key 4711)",
                     "the others none", "Look again in half an hour"), str(found))
f, found, v = look(World(db={"error": "limit"}))
check("the database takes no more questions for now: said, the nameservers decide", v == 0 and has(found, "note", "takes no more questions from this network for now"), str(found))
f, found, v = look(World(db={"error": "unreachable"}))
check("the database cannot be asked: said, the nameservers decide", v == 0 and has(found, "note", "could not be asked from this network"), str(found))
f, found, v = look(World(db={"found": False}))
check("the database has no entry by this name while the registry publishes it (a domain under a name that is not an ending): the nameservers decide",
      v == 0 and has(found, "note", "has no entry of its own for example.org"), str(found))
f, found, v = look(World(db=db(ns=None, ds=None)))
check("a database that shows neither nameservers nor DNSSEC: the registrar by name, the rest by the nameservers",
      v == 0 and has(found, "ok", "registrar: Example Registrar B.V.") and has(found, "ok", "nameservers: Cloudflare's two", "— published by all")
      and has(found, "ok", "DNSSEC: off — no record at any of the registry's 3 nameservers"), str(found))

# registered?
wd = World(published=False, db={"found": False})
f, found, v = look(wd)
check("not registered: said, and nothing else (exit 1)",
      v == 1 and len(found) == 1 and has(found, "bad", "the registry of .org knows no domain example.org", "typing mistake in --domain"), str(found))
for st, says, does in (("client hold", "your registrar has put it on hold", "usually an unpaid bill, or the holder's email address was never confirmed"),
                       ("server hold", "the registry has put it on hold", "Ask your registrar"),
                       ("inactive", "no nameservers are set for it at the registry", "At your registrar set the domain's nameservers"),
                       ("redemption period", "the registration has ended", "Ask your registrar to restore the domain"),
                       ("pending delete", "about to be given up", "Ask your registrar at once")):
    f, found, v = look(World(published=False, db=db(status=[st, "client transfer prohibited"], ns=[])))
    check(f"registered but not published — {st}: what it means and what to do",
          v == 1 and len(found) == 1 and has(found, "bad", "example.org is in the registry of .org, but the registry publishes nothing for it", says, does, st), str(found))
f, found, v = look(World(published=False, db={"error": "none"}))
check("not published, no database to say why: the three things it can be", v == 1 and has(found, "bad", "publishes nothing for example.org", "not registered (any more), on hold at the registrar, or a typing mistake"), str(found))
wd = World(published=False, db=db(status=["client hold"]))
f, found, v = look(wd, "home.example.org")
check("a name inside a domain that is on hold: the database is asked for the name, then for the registered domain above it",
      wd.asked_db == ["home.example.org.", "example.org."] and has(found, "bad", "registered: example.org is in the registry of .org", "on hold"), str((wd.asked_db, found)))
wd = World()
f, found, v = look(wd, "home.example.org")
check("a name inside a registered domain: the registered domain is what is looked at", v == 0 and wd.asked_db == ["example.org."] and has(found, "ok", "registered: example.org is active"), str(found))

# what else a registry shows
f, found, v = look(World(db=db(expires=NOW + 10 * 86400)))
check("the registration ends within 30 days: said, with automatic renewal — a note, nothing to stop for",
      v == 0 and has(found, "note", "the registration ends on " + m.when(NOW + 10 * 86400), "automatic renewal is on"), str(found))
f, found, v = look(World(db=db(expires=NOW - 86400)))
check("… it has ended already", has(found, "note", "the registration ended on"), str(found))
f, found, v = look(World(db=db(expires=NOW + 200 * 86400)))
check("… it ends in more than a month: not a word", v == 0 and not lv(found, "note"), str(found))
f, found, v = look(World(db=db(status=["active", "pending transfer"])))
check("a move to another registrar under way: a note", v == 0 and has(found, "note", "is being moved to another registrar"), str(found))
f, found, v = look(World(db=db(status=["active", "client update prohibited", "locked"], ds=[4711]), reg_ds=[4711]))
check("something to put right on a domain locked against changes: the lock is named — it has to come off first",
      v == 1 and has(found, "bad", "At your registrar switch DNSSEC off", "locked against changes — status: client update prohibited, locked", "the lock has to come off first"), str(found))
f, found, v = look(World(db=db(status=["active", "locked"])))
check("… a locked domain with everything right: not a word about the lock", v == 0 and "lock" not in json.dumps(found), str(found))
f, found, v = look(World(db=db(reseller="Example Hosting")))
check("bought through a reseller: both are named", has(found, "ok", "registrar: Example Registrar B.V. (through Example Hosting)"), str(found[:1]))

# the world
f, found, v = look(World(res_at={"8.8.8.8": OLDNS}))
check("one public resolver still goes to the old nameservers: to wait for, with for how long (exit 2)",
      v == 2 and has(found, "wait", "the world: public resolvers (8.8.8.8) still go to the nameservers from before (ns1.registrar.example, ns2.registrar.example)",
                     "for up to 20 more minutes (until about") and not lv(found, "bad"), str(found))
f, found, v = look(World(res="SERVFAIL", unchecked="SERVFAIL"))
check("resolvers fail also with DNSSEC checking off: the domain's nameservers do not answer them",
      v == 1 and has(found, "bad", "also with DNSSEC checking off", "is example.org still in your account there?"), str(found))


class NoResolvers(World):
    def ask(self, server, name, rtype, rd=False, cd=False, do=False):
        return None if server in RES else super().ask(server, name, rtype, rd, cd, do)


f, found, v = look(NoResolvers())
check("the public resolvers cannot be asked from this network: a note, the rest stands (exit 0)",
      v == 0 and has(found, "note", "the world: the public resolvers (1.1.1.1, 8.8.8.8, 9.9.9.9) could not be asked"), str(found))

# it could not look
for name, wd in (("a network that answers DNS itself (a VPN's filter)", World(hijack=True)), ("no way to any nameserver", World(dead=True)),
                 ("the registry's nameservers answer the walk's first question and then no more", None)):
    if wd is None:
        class Fading(World):
            def ask(self, server, name_, rtype, rd=False, cd=False, do=False):
                self.n = getattr(self, "n", 0) + (server in REGS.values())
                return None if server in REGS.values() and self.n > 1 else super().ask(server, name_, rtype, rd, cd, do)
        wd = Fading()
    try:
        look(wd)
        check(f"{name}: it says it could not look", False)
    except c.CannotCheck as e:
        check(f"{name}: it says it could not look — never 'wrong'", bool(str(e)), str(e))

wd = World()
servers = m.registry_servers(wd, {"parent": "org.", "parent_servers": ["192.0.2.1"]}, wd.addrs)
check("the registry's nameservers are found by name, each with its address", servers == sorted(REGS.items()), str(servers))
wd = World(silent=set(REGS))
check("… and when it does not name them: the addresses the walk came by", m.registry_servers(wd, {"parent": "org.", "parent_servers": ["192.0.2.1"]}, wd.addrs) == [("192.0.2.1", "192.0.2.1")])

# ── 3. what a person sees ────────────────────────────────────────────────────────────────────────────────────────────────
print("== 3. the command and what it shows")


def run(wd, *argv, env=None):
    real, m.gather = m.gather, lambda domain: real(domain, dns=wd, rdap=wd.rdap, roots=[ROOT], addrs=wd.addrs, resolvers=RES)
    old = {k: os.environ.get(k) for k in ("SP_COLOR", "NO_COLOR")}
    os.environ.pop("NO_COLOR", None)
    os.environ["SP_COLOR"] = (env or {}).get("SP_COLOR", "0")
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            rc = m.main(list(argv))
    finally:
        m.gather = real
        for k, val in old.items():
            os.environ.pop(k, None) if val is None else os.environ.__setitem__(k, val)
    return rc, buf.getvalue()


rc, text = run(World(), "--domain", "example.org")
check("everything right: exit 0, its own heading, four ✓, 'nothing to do there'",
      rc == 0 and "== Your registrar: are the settings of example.org right for Cloudflare? ==" in text and text.count("✓") == 4
      and "everything at your registrar is right — nothing to do there." in text and "✗" not in text, text)
check("… it says where it read this, what plays no part, and what only the registrar's own pages show",
      "Read from the registry" in text and "behind your login" in text and "glue records" in text and "DynDNS" in text and "Automatic renewal" in text, text)
check("… no colour codes when the output is not a terminal", "\033[" not in text, repr(text[:80]))
rc, text = run(World(), "--domain", "example.org", env={"SP_COLOR": "1"})
check("… colour when dash asks for it (SP_COLOR=1)", "\033[32m✓" in text and "\033[1;36m==" in text, repr(text[:120]))
rc, text = run(World(db=db(ds=[4711]), reg_ds=[4711], res="SERVFAIL"), "--domain", "example.org")
check("one point to put right: exit 1, '1 point to put right at your registrar.', each line of what to do under its ✗",
      rc == 1 and text.count("✗") == 1 and "1 point to put right at your registrar." in text and "\n       At your registrar switch DNSSEC off for example.org" in text, text)
rc, text = run(World(db=db(ns=CFNS + ["ns1.registrar.example."], ds=[4711]), reg_ns=CFNS + ["ns1.registrar.example."], reg_ds=[4711]), "--domain", "example.org")
check("two points: the count, and which one first", rc == 1 and "2 points to put right at your registrar — the first one first" in text, text)
rc, text = run(World(ns_at={RC: OLDNS}), "--domain", "example.org")
check("set right, not everywhere yet: exit 2, 'nothing to do there but wait'", rc == 2 and "…" in text and "nothing to do there but wait." in text and "✗" not in text, text)
rc, text = run(World(dead=True), "--domain", "example.org")
check("it could not look: exit 3, and 'nothing is wrong by that alone'",
      rc == 3 and "== Your registrar: example.org could not be looked at ==" in text and "Nothing is wrong by that alone" in text, text)
# req 216: under dash (SP_RUN_LOG) the screen is the short version — a line per point that is right; the rest only in the run's log
import tempfile as _tf
_lf = _tf.NamedTemporaryFile("w+", suffix=".log", delete=False); _lf.close()
os.environ["SP_RUN_LOG"] = _lf.name
try:
    rc, text = run(World(), "--domain", "example.org")
    rc_bad, text_bad = run(World(db=db(ds=[4711]), reg_ds=[4711], res="SERVFAIL"), "--domain", "example.org")
finally:
    os.environ.pop("SP_RUN_LOG", None)
log = open(_lf.name).read(); os.unlink(_lf.name)
check("req 216, under dash: every point right → its short line (registered, DNSSEC: off …), the closing words and the note only in the run's log",
      rc == 0 and "registered: example.org is active" in text and "DNSSEC: off" in text and "everything at your registrar is right" not in text
      and "Read from the registry" not in text and "everything at your registrar is right" in log and "Read from the registry" in log
      and "registered: example.org is active" in log, text)
check("… a point to put right is shown whole, with what to do", rc_bad == 1 and "\n       At your registrar switch DNSSEC off for example.org" in text_bad, text_bad)
check("… and the screen is shorter than the whole", len(text.splitlines()) < len(log.splitlines()), f"{len(text.splitlines())} vs {len(log.splitlines())}")
rc, text = run(World(), "--domain", "example.org", "--json")
j = json.loads(text)
check("--json: the facts, the findings and the verdict", rc == 0 and j["verdict"] == 0 and j["facts"]["db"]["registrar"] == "Example Registrar B.V." and len(j["findings"]) == 4, text[:200])
rc, text = run(World(dead=True), "--domain", "example.org", "--json")
check("--json when it could not look", rc == 3 and "cannot" in json.loads(text), text)
with contextlib.redirect_stderr(io.StringIO()):
    try:
        m.main([])
        check("without --domain it refuses", False)
    except SystemExit as e:
        check("without --domain it refuses (no domain is ever guessed)", e.code == 2)

print("\nALL PASS" if ok else "\nSOME FAILED")
sys.exit(0 if ok else 1)
