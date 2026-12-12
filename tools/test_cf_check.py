#!/usr/bin/env python3
"""Tests tools/cf_check.py (req 196) without the internet, a domain or a Cloudflare account: the DNS questions as they go over
the wire (against a small nameserver on this computer: every record kind it reads, a cut-off answer asked again over TCP, a
server that stays silent), and every decision — on a pretend internet (the root, a registry, the domain's nameservers, three
public resolvers, Cloudflare's edge) set up as each state of a real domain: everything in place, the three states of the domain
this was built on (2026-12-08), each single thing that can be wrong at the registrar, at Cloudflare and in the tunnel's routes,
before the install and after it. Then the wiring in dash: the look comes before any question, stops the run when something is
to be put right, and lets it go on when it could not look. Writes nothing.
  python3 tools/test_cf_check.py [./dash]"""
import contextlib, importlib.machinery, importlib.util, io, json, os, socket, struct, sys, threading, types

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("cf_check", os.path.join(HERE, "cf_check.py"))
c = importlib.util.module_from_spec(spec)
spec.loader.exec_module(c)

ok = True


def check(name, cond, extra=""):
    global ok
    ok &= bool(cond)
    print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if extra and not cond else ""))


# ── 1. over the wire ─────────────────────────────────────────────────────────────────────────────────────────────────────
print("== 1. the questions and answers as they go over the wire")


def wname(n):
    out = b""
    for label in n.rstrip(".").split("."):
        if label:
            out += bytes([len(label)]) + label.encode()
    return out + b"\0"


KEY = bytes([1, 1, 3, 13]) + bytes(range(64))            # a DNSKEY: flags 257, protocol 3, algorithm 13, 64 bytes of key


def tag_of(rd):                                         # the key tag, worked out another way than cf_check does
    words = struct.unpack(f">{len(rd) // 2}H", rd[:len(rd) // 2 * 2])
    total = sum(words) + ((rd[-1] << 8) if len(rd) % 2 else 0)
    return (total + (total >> 16)) & 0xFFFF


def answer(q, cut=False):
    """A nameserver's answer to the question in q: for a.example.org a CNAME that points back into the packet, an A, an AAAA;
    for example.org NS, SOA, DS and DNSKEY; nx.example.org does not exist; refused.example.org is refused."""
    qid, flags = struct.unpack(">HH", q[:4])
    off = 12
    while q[off]:
        off += 1 + q[off]
    qname, (qtype, _) = q[12:off + 1], struct.unpack(">HH", q[off + 1:off + 5])
    name = ".".join(p.decode() for p in _labels(qname)) + "."
    question = qname + struct.pack(">HH", qtype, 1)
    ptr = struct.pack(">H", 0xC000 | 12)                 # "the name of the question"
    rrs, rcode, aa = [], 0, True
    def rr(rtype, rdata, ttl=300):
        rrs.append(ptr + struct.pack(">HHIH", rtype, 1, ttl, len(rdata)) + rdata)
    if name == "nx.example.org.":
        rcode = 3
    elif name == "refused.example.org.":
        rcode, aa = 5, False
    elif name == "a.example.org." and qtype == 1:
        target = b"\x06target" + struct.pack(">H", 0xC000 | (12 + 2))   # target.example.org, its tail pointing into the question
        rr(5, target)
        rr(1, bytes([104, 16, 1, 2]))
    elif name == "a.example.org." and qtype == 28:
        rr(28, socket.inet_pton(socket.AF_INET6, "2606:4700::1"))
    elif name == "example.org." and qtype == 2:
        rr(2, wname("lia.ns.cloudflare.com."))
        rr(2, wname("tom.ns.cloudflare.com."))
    elif name == "example.org." and qtype == 6:
        rr(6, wname("lia.ns.cloudflare.com.") + wname("dns.cloudflare.com.") + struct.pack(">IIIII", 1, 2, 3, 4, 5))
    elif name == "example.org." and qtype == 43:
        rr(43, struct.pack(">HBB", 4711, 13, 2) + bytes(32), ttl=1234)
    elif name == "example.org." and qtype == 48:
        rr(48, KEY)
    if cut:
        return struct.pack(">HHHHHH", qid, 0x8000 | 0x0200 | (flags & 0x0110), 1, 0, 0, 0) + question
    return struct.pack(">HHHHHH", qid, 0x8000 | (0x0400 if aa else 0) | (flags & 0x0110) | rcode, 1, len(rrs), 0, 0) + question + b"".join(rrs)


def _labels(raw):
    out, i = [], 0
    while raw[i]:
        out.append(raw[i + 1:i + 1 + raw[i]])
        i += 1 + raw[i]
    return out


class Wire:
    """A nameserver on 127.0.0.1: UDP, and TCP on the same port; `cut` makes its UDP answers say "cut off, ask over TCP"."""

    def __init__(self):
        self.cut, self.asked, self.stop = False, [], False
        self.u = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.u.bind(("127.0.0.1", 0))
        self.port = self.u.getsockname()[1]
        self.t = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.t.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.t.bind(("127.0.0.1", self.port))
        self.t.listen(4)
        for s in (self.u, self.t):
            s.settimeout(0.2)
        threading.Thread(target=self._udp, daemon=True).start()
        threading.Thread(target=self._tcp, daemon=True).start()

    def _udp(self):
        while not self.stop:
            try:
                q, who = self.u.recvfrom(4096)
            except OSError:
                continue
            self.asked.append(("udp", q))
            self.u.sendto(answer(q, self.cut), who)

    def _tcp(self):
        while not self.stop:
            try:
                conn, _ = self.t.accept()
            except OSError:
                continue
            with conn:
                n = struct.unpack(">H", conn.recv(2))[0]
                q = conn.recv(n)
                self.asked.append(("tcp", q))
                a = answer(q)
                conn.sendall(struct.pack(">H", len(a)) + a)


w = Wire()
dns = c.Dns(timeout=1.0, tries=1, port=w.port)
r = dns.ask("127.0.0.1", "a.example.org", "A")
check("an A answer behind a CNAME whose name points back into the packet", r and r.status == "NOERROR" and r.aa and r.data("CNAME") == ["target.example.org."] and r.data("A") == ["104.16.1.2"], str(r and r.an))
check("an AAAA answer", dns.ask("127.0.0.1", "a.example.org", "AAAA").data("AAAA") == ["2606:4700::1"])
check("NS answers, names in full", dns.ask("127.0.0.1", "Example.ORG.", "NS").data("NS") == ["lia.ns.cloudflare.com.", "tom.ns.cloudflare.com."])
check("a SOA answer: the zone's first nameserver", dns.ask("127.0.0.1", "example.org", "SOA").data("SOA") == ["lia.ns.cloudflare.com."])
r = dns.ask("127.0.0.1", "example.org", "DS")
check("a DS answer: the key it names, and how long it may be kept", r.data("DS") == [{"tag": 4711, "alg": 13}] and r.an[0]["ttl"] == 1234, str(r.an))
r = dns.ask("127.0.0.1", "example.org", "DNSKEY", do=True)
check("a DNSKEY answer: its key tag, worked out as RFC 4034 says", r.data("DNSKEY") == [{"flags": 257, "alg": 13, "tag": tag_of(KEY)}], str(r.an))
check("a name that does not exist, a question that is refused", dns.ask("127.0.0.1", "nx.example.org", "A").status == "NXDOMAIN" and dns.ask("127.0.0.1", "refused.example.org", "A").status == "REFUSED")
q = w.asked[-1][1]
check("a question asks one server directly: no 'look it up for me' flag unless asked for", not struct.unpack(">H", q[2:4])[0] & 0x0100)
dns.ask("127.0.0.1", "example.org", "SOA", rd=True, cd=True)
check("… and with it, and 'do not check DNSSEC', when a public resolver is asked", struct.unpack(">H", w.asked[-1][1][2:4])[0] & 0x0110 == 0x0110)
w.cut = True
r = dns.ask("127.0.0.1", "example.org", "DNSKEY", do=True)
check("an answer that was cut off is asked again over TCP", r and r.data("DNSKEY") and w.asked[-1][0] == "tcp", str(w.asked[-1][0]))
w.cut = False
s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
s.bind(("127.0.0.1", 0))
check("a server that stays silent: no answer, no hang", c.Dns(timeout=0.3, tries=2, port=s.getsockname()[1]).ask("127.0.0.1", "example.org", "A") is None)
s.close()
w.stop = True


def http_answer(raw):
    """What https_get makes of an answer: a plain socket stands in for the TLS one."""
    a_sock, b_sock = socket.socketpair()
    class Ctx:
        def wrap_socket(self, sock, server_hostname=None):
            return sock
    orig_conn, orig_ctx = socket.create_connection, c.ssl.create_default_context
    socket.create_connection, c.ssl.create_default_context = (lambda addr, timeout=None: a_sock), (lambda: Ctx())
    def serve():
        b_sock.recv(4096)
        b_sock.sendall(raw)
        b_sock.close()
    threading.Thread(target=serve, daemon=True).start()
    try:
        return c.https_get("192.0.2.1", "api.example.org", "/api/version")
    finally:
        socket.create_connection, c.ssl.create_default_context = orig_conn, orig_ctx


h = http_answer(b"HTTP/1.1 530 \r\nServer: cloudflare\r\nCF-RAY: 1-AMS\r\n\r\nerror code: 1033")
check("Cloudflare's \"no server on this tunnel\" is read: its status, that Cloudflare answered, its error number", (h.get("status"), h.get("cf"), h.get("code")) == (530, True, 1033), str(h))
h = http_answer(b"HTTP/1.1 200 OK\r\nserver: cloudflare\r\n\r\n<html>Error 1500 in the server's own page</html>")
check("a page of the server's own that says \"Error 1500\" is not an error of Cloudflare's", (h.get("status"), h.get("cf"), h.get("code")) == (200, True, None), str(h))
h = http_answer(b"HTTP/1.1 530 \r\nServer: nginx\r\n\r\nerror code: 1033")
check("an answer that is not Cloudflare's is told apart", (h.get("cf"), h.get("code")) == (False, None), str(h))
check("Cloudflare's addresses are told from others", c.in_cloudflare("104.16.1.2") and c.in_cloudflare("172.67.1.1") and c.in_cloudflare("2606:4700::1")
      and not c.in_cloudflare("198.51.100.7") and not c.in_cloudflare("nonsense"))


# ── 2. a pretend internet ────────────────────────────────────────────────────────────────────────────────────────────────
print("== 2. every state of a domain, on a pretend internet")
ROOT, REG, NS1, NS2, OTHER = "10.0.0.1", "10.0.0.2", "10.0.1.1", "10.0.1.2", "10.0.2.1"
RES = ["10.9.0.1", "10.9.0.2", "10.9.0.3"]
CFNS = ["lia.ns.cloudflare.com.", "tom.ns.cloudflare.com."]
TUN = "0a1b2c3d-0000-4000-8000-000000000001"
EDGE = "104.16.1.2"
A, NS, CN, SOA, DS, KEYT = c.T["A"], c.T["NS"], c.T["CNAME"], c.T["SOA"], c.T["DS"], c.T["DNSKEY"]


def R(rcode=0, aa=False, ra=False, an=(), ns=(), ar=()):
    return c.Reply(rcode, aa, False, ra, list(an), list(ns), list(ar))


def rr(name, rtype, data, ttl=300):
    return {"name": c.fq(name), "type": rtype, "ttl": ttl, "data": data}


class World:
    """root → the registry of .org → the domain's nameservers; three resolvers; Cloudflare's edge. Each field is one thing a
    person can have set, or not, at the registrar or at Cloudflare."""

    def __init__(self, **kw):
        self.zone = "example.org."
        self.registered = True
        self.ns = list(CFNS)            # what the REGISTRAR lists
        self.zone_ns = None             # what the domain itself names (None = the same)
        self.ds = []                    # the registry's DNSSEC record: the key tags it names
        self.keys = []                  # the keys the domain is signed with
        self.known = True               # do the domain's nameservers know the domain?
        self.names = {n: ("proxied",) for n in c.NAMES}   # proxied | raw <tunnel> | plain <ip> | cname <name> | missing
        self.wild = None                # a * record: an address
        self.world = "NOERROR"          # what public resolvers answer; "SERVFAIL" = with DNSSEC checking on
        self.unchecked = "NOERROR"      # … and with it off
        self.ds_ttl = 1800
        self.http = {n: {"status": 530, "cf": True, "code": 1033, "body": "error code: 1033"} for n in c.NAMES}
        self.hijack = self.dead = False
        self.cf_ips = set()             # addresses outside Cloudflare's published list where Cloudflare answers all the same
        self.edge_cert = None           # Cloudflare's edge, asked for a name it does not proxy: True = a certificate (the domain is
                                        # active there), False = none (still Pending), None = no answer
        self.asked_http, self.asked_db = [], []
        for k, v in kw.items():
            setattr(self, k, v)

    def rdap(self, name):
        """The registry's database (tools/registrar_check.py asks it; its own test: tools/test_registrar_check.py): it holds what
        the registrar lists — never the real internet."""
        self.asked_db.append(c.fq(name))
        if self.dead:
            return {"error": "unreachable"}
        if not self.registered or c.fq(name) != self.zone:
            return {"found": False}
        return {"found": True, "status": ["active"], "ns": sorted(c.fq(n) for n in self.ns), "ds": sorted(self.ds),
                "registrar": "Example Registrar B.V.", "reseller": None, "changed": None, "expires": None}

    def addrs(self, name):
        return {"lia.ns.cloudflare.com.": [NS1], "tom.ns.cloudflare.com.": [NS2], "cloudflare.com.": [EDGE]}.get(c.fq(name), [OTHER])

    def ask(self, server, name, rtype, rd=False, cd=False, do=False):
        name, t = c.fq(name), c.T[rtype]
        if self.dead:
            return None
        if server == ROOT:
            if self.hijack:
                return R(ra=True, an=[rr(name, NS, "ns.filter.example.")])
            return R(ns=[rr("org.", NS, "a0.org.afilias-nst.info.")], ar=[rr("a0.org.afilias-nst.info.", A, REG)])
        if server == REG:
            if name == "org." and t == NS:
                return R(aa=True, an=[rr("org.", NS, "a0.org.afilias-nst.info.")], ar=[rr("a0.org.afilias-nst.info.", A, REG)])
            if not self.registered or not (name == self.zone or name.endswith("." + self.zone)):
                return R(3, aa=True, ns=[rr("org.", SOA, "a0.org.afilias-nst.info.")])
            if t == DS and name == self.zone:
                return R(aa=True, an=[rr(self.zone, DS, {"tag": k, "alg": 13}, 3600) for k in self.ds])
            return R(ns=[rr(self.zone, NS, n) for n in self.ns])
        if server in (NS1, NS2, OTHER):
            if getattr(self, "ns_silent", False):
                return None
            if server in (NS1, NS2) and not self.known:
                return R(5)
            if name == self.zone:
                if t == SOA:
                    return R(aa=True, an=[rr(name, SOA, "lia.ns.cloudflare.com.")])
                if t == NS:
                    return R(aa=True, an=[rr(name, NS, n) for n in (self.zone_ns or self.ns)])
                if t == KEYT:
                    return R(aa=True, an=[rr(name, KEYT, {"flags": 257, "alg": 13, "tag": k}) for k in self.keys])
                return R(aa=True)
            label = name[:-len(self.zone) - 1] if name.endswith("." + self.zone) else name
            spec = self.names.get(label) or self.names.get(label.split(".")[0] if label.endswith(".home") else "-")
            if spec is None:
                spec = ("plain", self.wild) if self.wild else ("missing",)
            if spec[0] == "missing":
                return R(3, aa=True)
            if t != A:
                return R(aa=True)
            if spec[0] == "proxied":
                return R(aa=True, an=[rr(name, A, EDGE), rr(name, A, "104.16.2.2")])
            if spec[0] == "raw":
                return R(aa=True, an=[rr(name, CN, f"{spec[1]}.cfargotunnel.com.")])
            if spec[0] == "plain":
                return R(aa=True, an=[rr(name, A, spec[1])])
            return R(aa=True, an=[rr(name, CN, spec[1])])
        if server in RES:
            if self.world == "SERVFAIL" and not cd:
                return R(2, ra=True)
            if self.world == "SERVFAIL" and self.unchecked != "NOERROR":
                return R(2, ra=True)
            if t == DS:
                return R(ra=True, an=[rr(name, DS, {"tag": 4711, "alg": 13}, self.ds_ttl)] if self.ds_ttl else [])
            if t == NS:
                return R(ra=True, an=[rr(name, NS, n, 3000) for n in (self.zone_ns or self.ns)])
            return R(ra=True, an=[rr(name, SOA, "lia.ns.cloudflare.com.")])
        return None

    def get(self, ip, host, path):
        self.asked_http.append((ip, host, path))
        if not (c.in_cloudflare(ip) or ip in self.cf_ips):
            return {"status": 200, "cf": False, "code": None, "body": "the site of an earlier provider"}
        if (self.names.get(host.split(".")[0]) or ("-",))[0] == "raw":
            if self.edge_cert is None:
                return {"error": "connect", "detail": "timed out"}
            return {"status": 403, "cf": True, "code": None, "body": ""} if self.edge_cert else {"error": "tls", "detail": "handshake failure"}
        return dict(self.http[host.split(".")[0]])


NOW = 1796760000          # a fixed moment, so "until about HH:MM" can be checked


def look(wd, domain="example.org", server=False, routes="absent", tunnel=None, names=c.NAMES):
    f = c.gather(domain, names, dns=wd, http=wd.get, roots=[ROOT], addrs=wd.addrs, resolvers=RES, server=server, rdap=wd.rdap)
    found = c.judge(f, server=server, routes=routes, tunnel=tunnel, now=NOW)
    return f, found, c.verdict(found)


def lv(found, level):
    return [x["text"] for x in found if x["level"] == level]


def has(found, level, *parts):
    return any(x["level"] == level and all(p in x["text"] + "\n" + "\n".join(x["fix"]) for p in parts) for x in found)


wd = World()
f, found, v = look(wd)
check("everything in place before the install: nothing to put right (exit 0)", v == 0 and not lv(found, "bad") and not lv(found, "wait"), str(found))
check("… the registrar's part comes first and is the registrar look's (req 197): registered, nameservers, DNSSEC, the world — then Cloudflare's",
      [x["part"] for x in found][:4] == ["registered", "nameservers", "dnssec", "world"] and {x["part"] for x in found[4:]} == {"cloudflare"}
      and wd.asked_db == ["example.org."], str([x["part"] for x in found]) + str(wd.asked_db))
check("… the registrar, DNSSEC, the names, the world and the way in are each said to be right",
      has(found, "ok", "registered: example.org is active at the registry of .org — registrar: Example Registrar B.V.")
      and has(found, "ok", "nameservers: Cloudflare's two (lia.ns.cloudflare.com, tom.ns.cloudflare.com)", "in the registry's database", "the two Cloudflare gave example.org")
      and has(found, "ok", "DNSSEC: off — no key in the registry's database")
      and has(found, "ok", "api, auth, cloud, git, matrix, meet", "Cloudflare proxies it") and has(found, "ok", "public resolvers", "go to Cloudflare's nameservers for example.org")
      and has(found, "ok", "reach a Cloudflare tunnel that has no server yet (error 1033)", "before the install"), str(found))
wd = World()
look(wd)
check("the way in is asked at Cloudflare's own address, for each name — api by its version page",
      sorted(wd.asked_http) == sorted([(EDGE, f"{n}.example.org", "/api/version" if n == "api" else "/") for n in c.NAMES]), str(wd.asked_http))

f, found, v = look(World(ns=["ns1.registrar.example.", "ns2.registrar.example."], names={n: ("missing",) for n in c.NAMES}))
check("the domain is not at Cloudflare: said first, with what to do at the registrar (exit 1)",
      v == 1 and [x["part"] for x in found if x["level"] == "bad"][0] == "nameservers"
      and has(found, "bad", "nameservers: the registry's database lists ns1.registrar.example, ns2.registrar.example for example.org — not Cloudflare's",
              "replace the domain's nameservers with the two Cloudflare shows you"), str(found[:2]))

# the three states of the real domain, 2026-12-08
old = {"api": ("plain", "198.51.100.7"), "cloud": ("plain", "198.51.100.7"), "git": ("plain", "198.51.100.7"), "meet": ("plain", "198.51.100.7"), "matrix": ("missing",)}
f, found, v = look(World(ds=[4711], names=old, world="SERVFAIL"))
check("2026-12-08, first: an old DNSSEC record at the registry → the whole domain fails, with what to do at the registrar",
      v == 1 and has(found, "bad", "DNSSEC: the registry's database holds a DNSSEC record for example.org (key 4711)", "is not signed at Cloudflare",
                     "website and mail too", "At your registrar switch DNSSEC off for example.org"), str(lv(found, "bad")))
check("… records of an earlier provider in the way: which names, where they point, where to delete them, how to add the route",
      has(found, "bad", "is in the way", "api → 198.51.100.7", "meet → 198.51.100.7", c.RECORDS, c.TUNNELS, "Routes ▸ Add route ▸ Published application",
          "Service URL: https://localhost:443", "Disable TLS certificate verification: on") and "matrix →" not in "".join(lv(found, "bad")), str(lv(found, "bad")))
check("… the name that has nothing: no route yet", has(found, "bad", "no route yet for auth, matrix", "Subdomain: the name (auth · matrix)   Domain: example.org"))
check("… and the resolvers' \"server failure\" is laid at the DNSSEC record, not counted as a second point",
      has(found, "note", "public resolvers", "\"server failure\"", "follows from the point above") and not lv(found, "wait") and not has(found, "bad", "public resolvers"), str(found))
raw = {n: ("raw", TUN) for n in c.NAMES}
f, found, v = look(World(ds=[4711], names=raw, world="SERVFAIL"))
check("2026-12-08, second: the routes are added, the registry not yet through → Cloudflare is not proxying: a note that follows from the "
      "DNSSEC point, nothing to do for it itself — one point to put right, not two",
      v == 1 and len(lv(found, "bad")) == 1 and has(found, "note", "it answers with the tunnel's own name, not with its addresses",
                                                     "not proxying example.org yet: that follows from the point above, nothing to do for this one itself")
      and not any("tunnel's own name" in t for t in lv(found, "bad")), str(found))
f, found, v = look(World(world="SERVFAIL", ds_ttl=1790))
check("2026-12-08, third: the registry is through, resolvers still hold the old record → all set right, wait — and until when (exit 2)",
      v == 2 and not lv(found, "bad") and has(found, "wait", "still hold the old DNSSEC record", "for up to 30 more minutes (until about ", "Nothing to do but wait"), str(found))

f, found, v = look(World(names=raw))
check("the names show the tunnel's own name with the registrar right, Cloudflare's edge not reached: which page tells Pending from "
      "DNS only, and what to do for each",
      v == 1 and has(found, "bad", "is not proxying example.org", "Look at the domain's Overview page:  " + c.OVERVIEW,
                     "it says \"Pending Nameserver Update\" → Cloudflare has not activated the domain yet: the button there checks the",
                     "it says Active → the records are \"DNS only\": switch api, auth, cloud, git, matrix, meet to Proxied —  " + c.RECORDS,
                     "Edit ▸ Proxy status: Proxied ▸ Save", "TXT or MX record — SPF, DKIM, DMARC — can never be proxied"), str(lv(found, "bad")))
wd = World(names=raw, edge_cert=False)
f, found, v = look(wd)
check("2026-12-08, fourth: registrar right, the names set to Proxied, the domain not yet active — Cloudflare's edge has no certificate "
      "for it: Pending, said as one cause, where to ask for a look now, and that the records need no change",
      v == 1 and len(lv(found, "bad")) == 1
      and has(found, "bad", "Cloudflare has not activated example.org yet: it is still \"Pending Nameserver Update\" there",
              "also the names set to Proxied (api, auth, cloud, git, matrix, meet: the tunnel's own name)", "Your registrar is right (the ✓ above)",
              "at most a day", "the domain's Overview page  " + c.OVERVIEW + "  ▸ the button that checks the nameservers",
              "Nothing to change in the DNS records.", "\"DNS only\" is right for those")
      and not has(found, "bad", "Proxy status: Proxied") and not has(found, "bad", "it says Active"), str(lv(found, "bad")))
check("… the edge is asked once, at Cloudflare's own address, for the first such name", wd.asked_http == [(EDGE, "api.example.org", "/")], str(wd.asked_http))
f, found, v = look(World(names=dict(raw, cloud=("proxied",)), edge_cert=True))
check("the domain is active at Cloudflare (its edge has the certificate), names still show the tunnel's own name: they are DNS only — "
      "which ones, where, and which records stay DNS only",
      v == 1 and has(found, "bad", "Cloudflare: api, auth, git, matrix, meet are set to \"DNS only\"", "Switch each of them to Proxied:  " + c.RECORDS,
                     "the record ▸ Edit ▸ Proxy status: Proxied ▸ Save", "(Only these. A TXT or MX record — SPF, DKIM, DMARC — can never be proxied")
      and has(found, "ok", "Cloudflare: cloud — proxied") and not has(found, "bad", "Pending"), str(found))
f, found, v = look(World(names=dict({n: ("proxied",) for n in c.NAMES}, meet=("raw", TUN)), edge_cert=True))
check("… one such name: 'it', not 'each of them'", has(found, "bad", "meet are set to \"DNS only\"", "Switch it to Proxied"), str(lv(found, "bad")))
wd = World()
look(wd)
check("all names proxied: the edge is not asked about a certificate", all(h[2] != "/" or h[1].split(".")[0] != "api" for h in wd.asked_http) and len(wd.asked_http) == len(c.NAMES))
f, found, v = look(World(names=raw), tunnel="11111111-2222-4333-8444-555555555555")
check("… and a token of another tunnel than the names point to is said (first eight characters only)",
      has(found, "bad", "point to another tunnel (0a1b2c3d…) than the one whose token you gave (11111111…)") and TUN not in json.dumps(found))
f, found, v = look(World(names=raw), tunnel=TUN)
check("… the token's own tunnel: no such point", not any("another tunnel" in t for t in lv(found, "bad")))
f, found, v = look(World(names={n: ("missing",) for n in c.NAMES}))
check("the domain is right, the names have no route yet: one point, with the link and every value to fill in",
      v == 1 and len(lv(found, "bad")) == 1 and has(found, "bad", "no route yet for api, auth, cloud, git, matrix, meet", "https://dash.cloudflare.com/?to=/:account/tunnels",
                                                    "Subdomain: the name (api · auth · cloud · git · matrix · meet)"), str(lv(found, "bad")))
f, found, v = look(World(ns=CFNS + ["ns1.registrar.example."]))
check("the registrar lists a third nameserver next to Cloudflare's two", v == 1 and has(found, "bad", "and others as well: ns1.registrar.example", "only Cloudflare's two may be listed"))
f, found, v = look(World(zone_ns=["ada.ns.cloudflare.com.", "bob.ns.cloudflare.com."]))
check("the registrar lists two Cloudflare nameservers, but not the two this domain was given", v == 1 and has(found, "bad", "but Cloudflare gave this domain ada.ns.cloudflare.com, bob.ns.cloudflare.com"))
f, found, v = look(World(zone_ns=["ada.ns.cloudflare.com.", "bob.ns.cloudflare.com."], names=raw))
check("… and names that show the tunnel's own name then: a note that follows from the registrar's point — one point, at the registrar",
      v == 1 and [x["part"] for x in found if x["level"] == "bad"] == ["nameservers"]
      and has(found, "note", "not proxying example.org yet: that follows from the point above"), str(found))
try:
    look(World(ns_silent=True))
    check("the domain's own nameservers do not answer from this network: it says it could not look", False)
except c.CannotCheck as e:
    check("the domain's own nameservers do not answer from this network: it says it could not look — never 'no route'",
          "the nameservers of example.org (lia.ns.cloudflare.com, tom.ns.cloudflare.com) do not answer from this network" in str(e), str(e))
f, found, v = look(World(ns=["ns1.registrar.example.", "ns2.registrar.example."]))
check("nameservers of another provider, and every name of the route answered by Cloudflare all the same (only some names handed to "
      "Cloudflare): no fault — a note (exit 0)",
      v == 0 and has(found, "note", "example.org is not on Cloudflare's own nameservers (ns1.registrar.example, ns2.registrar.example), but its names do go through Cloudflare: fine")
      and has(found, "ok", "api, auth, cloud, git, matrix, meet", "Cloudflare proxies it"), str(found))
f, found, v = look(World(known=False))
check("Cloudflare's nameservers refuse the domain: not in a Cloudflare account", v == 1 and has(found, "bad", "do not answer for example.org", "is not in a Cloudflare account"))
f, found, v = look(World(ds=[2371], keys=[2371, 34505]))
check("DNSSEC switched on at Cloudflare and entered at the registrar: right", v == 0 and has(found, "ok", "DNSSEC: on, and right", "(key 2371)"), str(found))
f, found, v = look(World(ds=[4711], keys=[2371], world="SERVFAIL"))
check("DNSSEC on at Cloudflare, the registry still names the old key", v == 1 and has(found, "bad", "(key 4711)", "is signed with another key"))
f, found, v = look(World(world="SERVFAIL", unchecked="SERVFAIL"))
check("resolvers fail also with DNSSEC checking off: the nameservers, not DNSSEC", v == 1 and has(found, "bad", "also with DNSSEC checking off"))
wd = World()
wd.http["git"] = {"error": "tls", "detail": "handshake failure"}
f, found, v = look(wd)
check("Cloudflare has no certificate for a name yet", v == 1 and has(found, "bad", "has no certificate for git.example.org yet", "Edge Certificates"))
wd = World()
wd.http["cloud"] = {"status": 530, "cf": True, "code": 1016, "body": "error code: 1016"}
f, found, v = look(wd)
check("another error of Cloudflare's own for a name (1016): its record does not lead to the tunnel", v == 1 and has(found, "bad", "cloud.example.org → error 1016", "does not lead to your tunnel"))
wd = World()
wd.http["meet"] = {"status": 403, "cf": True, "code": 1020, "body": "error code: 1020"}
f, found, v = look(wd)
check("a firewall rule of the domain refuses the look's own question (1020): noted, not called a fault of the route", v == 0 and has(found, "note", "meet.example.org → error 1020", "firewall or rate rule"))
wd = World()
for n in c.NAMES:
    wd.http[n] = {"status": 200, "cf": True, "code": None, "body": "{}"}
f, found, v = look(wd)
check("before the install a server already answers through the tunnel (an earlier install): noted, not a fault", v == 0 and has(found, "note", "are answered by a server that is connected to the tunnel now"))
f, found, v = look(World(wild="198.51.100.9", names={"api": ("proxied",)}), names=["api", "cloud"])
check("a * record answers for a name without a record of its own: that name has no route (it is not 'in the way')",
      v == 1 and has(found, "bad", "no route yet for cloud") and not any("in the way" in t for t in lv(found, "bad")), str(lv(found, "bad")))
wd = World(names={"api": ("plain", "203.0.113.5")}, cf_ips={"203.0.113.5"})
f, found, v = look(wd, names=["api"])
check("an address that is not in the list of Cloudflare's, but Cloudflare answers there: proxied", v == 0 and f["names"]["api"]["kind"] == "proxied")
f, found, v = look(World(registered=False))
check("a domain the registry does not know: said, and nothing else", v == 1 and len(found) == 1 and has(found, "bad", "the registry of .org knows no domain example.org", "typing mistake"), str(found))
f, found, v = look(World(names={"api": ("missing",)}), domain="home.example.org", names=["api"])
check("a domain inside a bigger one (home.example.org): the registrar and DNSSEC are the bigger one's, the route's fields are split right",
      f["zone"] == "example.org." and has(found, "ok", "registered: example.org is active") and has(found, "ok", "nameservers: Cloudflare's two", "gave example.org")
      and has(found, "bad", "Subdomain: the name (api.home)   Domain: example.org"), str(found))
try:
    look(World(hijack=True))
    check("a network that answers DNS itself (a VPN's filter): it says it could not look", False)
except c.CannotCheck as e:
    check("a network that answers DNS itself (a VPN's filter): it says it could not look", "answers DNS questions itself" in str(e))
try:
    look(World(dead=True))
    check("no way to any nameserver: it says it could not look", False)
except c.CannotCheck as e:
    check("no way to any nameserver: it says it could not look", "answers from this network" in str(e))

# ── 3. after the install ─────────────────────────────────────────────────────────────────────────────────────────────────
print("== 2b. req 206: --api — the names are made through Cloudflare's API right after the look")
def look_api(wd, **kw):
    f = c.gather("example.org", c.NAMES, dns=wd, http=wd.get, roots=[ROOT], addrs=wd.addrs, resolvers=RES, rdap=wd.rdap)
    found = c.judge(f, now=NOW, api=True, **kw)
    return f, found, c.verdict(found)
f, found, v = look_api(World(names={n: ("missing",) for n in c.NAMES}))
check("no route yet for the six names: a note that dash makes them next — nothing to put right by hand (exit 0)",
      v == 0 and not lv(found, "bad") and has(found, "note", f"no route yet for {', '.join(c.NAMES)}", c.API_NEXT)
      and not any("Published application" in "\n".join(x["fix"]) for x in found), str(found))
o = io.StringIO()
c.render(found, "example.org", out=o, api=True)
check("…and the closing line says the rest is dash's, through the API", "nothing to put right by hand — the rest is dash's, through Cloudflare's API, next." in o.getvalue(), o.getvalue())
f, found, v = look_api(World(names={"api": ("plain", "203.0.113.7")}), )
check("a record of an earlier provider in a name's way: a note that dash replaces it once you say yes (exit 0)",
      v == 0 and has(found, "note", "in the way", "once you say yes"), str(found))
f, found, v = look_api(World(names=raw, edge_cert=True))
check("names \"DNS only\": a note that dash sets them to Proxied (exit 0)", v == 0 and has(found, "note", "DNS only", "sets them to Proxied"), str(found))
f, found, v = look_api(World(names=raw, edge_cert=False))
check("still Pending at Cloudflare: still a point to put right — no API makes a domain active (exit 1)", v == 1 and has(found, "bad", "Pending Nameserver Update"), str(found))
f, found, v = look_api(World(ns=["ns1.registrar.example.", "ns2.registrar.example."], names={n: ("missing",) for n in c.NAMES}))
check("the registrar's points stay points: the API cannot set a registrar (exit 1)", v == 1 and any(x["part"] != "cloudflare" for x in found if x["level"] == "bad"), str(found))
f, found, v = look(World(names={n: ("missing",) for n in c.NAMES}))
check("without --api (after the set-up, the look again; or the step by hand): no route = a point with the fields, as before", v == 1 and has(found, "bad", "no route yet"), str(found))

print("== 3. after the install: the server on the tunnel, and the routes Cloudflare sent it")
LINE = ('2026-12-08T18:54:40Z INF Updated to new configuration config="{\\"ingress\\":[' + ",".join(
    '{\\"hostname\\":\\"%s.example.org\\",\\"originRequest\\":{\\"noTLSVerify\\":true},\\"service\\":\\"https://localhost:443\\"}' % n for n in c.NAMES)
    + ',{\\"service\\":\\"http_status:404\\"}],\\"warp-routing\\":{\\"enabled\\":false}}" version=5')
good = c.routes_from_log("2026-12-08T18:17:37Z INF Registered tunnel connection connIndex=0\n" + LINE + "\n")
check("the routes are read from cloudflared's own log line", good and good["version"] == 5 and sorted(good["routes"]) == sorted(f"{n}.example.org" for n in c.NAMES)
      and good["routes"]["api.example.org"] == {"service": "https://localhost:443", "noTLSVerify": True}, str(good))
older = LINE.replace("version=5", "version=4").replace('{\\"hostname\\":\\"meet.example.org\\",\\"originRequest\\":{\\"noTLSVerify\\":true},\\"service\\":\\"https://localhost:443\\"},', "")
check("of several such lines the newest counts", c.routes_from_log(older + "\n" + LINE)["version"] == 5 and "meet.example.org" not in c.routes_from_log(LINE + "\n" + older)["routes"])
check("a log without such a line: Cloudflare has sent no routes", c.routes_from_log("INF Registered tunnel connection\nERR Cannot determine default origin certificate path") is None)


def live(**kw):
    wd = World(**kw)
    for n in c.NAMES:
        wd.http[n] = {"status": 200, "cf": True, "code": None, "body": '{"version":"3.8.3"}'}
    return wd


f, found, v = look(live(), server=True, routes=good)
check("the server answers through Cloudflare and its routes are right: everything in place (exit 0)",
      v == 0 and has(found, "ok", "https://api.example.org/api/version answers through Cloudflare")
      and has(found, "ok", "the tunnel's routes: api, auth, cloud, git, matrix, meet → https://localhost:443, certificate verification off", "no. 5"), str(found))
f, found, v = look(live(), server=True, routes=None)
check("the server's tunnel got no route at all from Cloudflare", v == 1 and has(found, "bad", "has sent this server's tunnel no route at all", c.TUNNELS))
f, found, v = look(live(), server=True, routes=c.routes_from_log(older))
check("a name without a route in the tunnel", v == 1 and has(found, "bad", "the tunnel's routes: none for meet", "Subdomain: the name (meet)"))
f, found, v = look(live(), server=True, routes=c.routes_from_log(LINE.replace('\\"hostname\\":\\"git.example.org\\",\\"originRequest\\":{\\"noTLSVerify\\":true}', '\\"hostname\\":\\"git.example.org\\",\\"originRequest\\":{}')
                                                            .replace('\\"hostname\\":\\"cloud.example.org\\",\\"originRequest\\":{\\"noTLSVerify\\":true},\\"service\\":\\"https://localhost:443\\"', '\\"hostname\\":\\"cloud.example.org\\",\\"originRequest\\":{\\"noTLSVerify\\":true},\\"service\\":\\"http://localhost:80\\"')))
check("a route with certificate verification left on, one with another Service URL: each named, with where to change it",
      v == 1 and has(found, "bad", "git: \"Disable TLS certificate verification\" is off", "cloud: its Service URL is http://localhost:80, not https://localhost:443", "Edit route"), str(lv(found, "bad")))
wd = live()
wd.http["api"] = {"status": 530, "cf": True, "code": 1033, "body": "error code: 1033"}
f, found, v = look(wd, server=True, routes=good)
check("the server's tunnel is connected, but Cloudflare finds no server for api: the name leads to another tunnel", v == 1 and has(found, "bad", "finds no connected server for api.example.org (error 1033)", "another tunnel"))
wd = live()
wd.http["api"] = {"status": 502, "cf": True, "code": None, "body": "Bad gateway"}
f, found, v = look(wd, server=True, routes="absent")
check("the tunnel is connected, the web server does not answer it (502): the route's Service URL and certificate setting", v == 1 and has(found, "bad", "HTTP 502 for api.example.org", "Edit route"))

# ── 4. what a person sees, and the token ─────────────────────────────────────────────────────────────────────────────────
print("== 4. the screen, the exit code, the token")
f, found, v = look(World(ds=[4711], names=old, world="SERVFAIL"))
o = io.StringIO()
rc = c.render(found, "example.org", color=False, out=o)
t = o.getvalue()
check("the screen: your registrar under its own heading, then Cloudflare under its own — a mark for each point, what to do under it, "
      "a count for each — no colour codes in a file",
      rc == 1 and 0 < t.index("== Your registrar: are the settings of example.org right for Cloudflare? ==") < t.index("   ✗ DNSSEC:")
      < t.index("       At your registrar switch DNSSEC off") < t.index("1 point to put right at your registrar.")
      < t.index("== Cloudflare: is example.org ready for the tunnel? ==") < t.index("   ✗ Cloudflare: a record that is not the tunnel's is in the way")
      < t.index("2 points to put right at Cloudflare") and "\033" not in t, t)
o = io.StringIO()
c.render(found, "example.org", color=True, out=o)
check("… colour on a terminal", "\033[1;31m" in o.getvalue() and "\033[32m" in o.getvalue())
o = io.StringIO()
c.render(look(World(names=raw, edge_cert=False))[1], "example.org", out=o)
check("one point, at Cloudflare: the registrar is said to be right, the count says where the point is, and no advice on the order",
      o.getvalue().rstrip().endswith("1 point to put right at Cloudflare.") and "everything at your registrar is right — nothing to do there." in o.getvalue()
      and "first one first" not in o.getvalue() and "top down" not in o.getvalue(), o.getvalue()[-300:])
# req 216: under dash the screen is the short version, shown in two moments — the registrar before any question, Cloudflare after
# the token's question (whose heading dash has shown) — and the whole of it in the run's log
_good = look(World())[1]
o = io.StringIO(); c.render(_good, "example.org", out=o, brief=True, screen="registrar"); t_r = o.getvalue()
o = io.StringIO(); c.render(_good, "example.org", out=o, brief=True, screen="cloudflare"); t_c = o.getvalue()
check("req 216, brief: before any question only the registrar's points, short (DNSSEC: off) — its heading is dash's, said before the look "
      "began; Cloudflare's part, all right, not on the screen",
      "== Your registrar" not in t_r and "   ✓ DNSSEC: off" in t_r and "== Cloudflare" not in t_r and "everything at your registrar is right" not in t_r, t_r)
check("… after the token's question only Cloudflare's points, short (each name proxied), without its heading (dash showed it) or the closing words",
      "== Your registrar" not in t_c and "== Cloudflare" not in t_c and "proxied by Cloudflare" in t_c and "everything is in place" not in t_c
      and "nothing to put right by hand" not in t_c and len(t_c.splitlines()) <= 6, t_c)
o = io.StringIO(); c.render(look(World(ds=[4711], names=old, world="SERVFAIL"))[1], "example.org", out=o, brief=True, screen="registrar")
check("… a point to put right shows whole in brief mode too, where it is", "       At your registrar switch DNSSEC off" in o.getvalue(), o.getvalue())
o = io.StringIO()
c.render(look(World(ds=[4711], names=old, world="SERVFAIL"))[1], "example.org", out=o)
check("several points at Cloudflare: the first one first", "2 points to put right at Cloudflare — the first one first: a later one often follows from it." in o.getvalue(), o.getvalue()[-200:])
o = io.StringIO()
c.render(look(World(ds=[4711], names=raw, world="SERVFAIL"))[1], "example.org", out=o)
check("the one point is at the registrar: Cloudflare's part says so, and counts nothing of its own",
      "1 point to put right at your registrar." in o.getvalue()
      and o.getvalue().rstrip().endswith("nothing to put right at Cloudflare itself — first the point at your registrar, above."), o.getvalue()[-300:])
o = io.StringIO()
rc = c.render(look(World(registered=False))[1], "example.org", out=o)
check("a domain the registry does not know: only the registrar's part is shown", rc == 1 and "== Your registrar:" in o.getvalue() and "== Cloudflare:" not in o.getvalue(), o.getvalue())
o = io.StringIO()
rc = c.render(look(World(world="SERVFAIL", ds_ttl=1790))[1], "example.org", out=o)
check("set right, not everywhere yet (exit 2): both parts say so", rc == 2 and "nothing to do there but wait." in o.getvalue()
      and o.getvalue().rstrip().endswith("everything is set right; it has not reached everywhere yet."), o.getvalue()[-300:])
o = io.StringIO()
check("… the last line says when the server can be installed", c.render(look(World())[1], "example.org", out=o) == 0 and "everything is in place — the server can be installed." in o.getvalue())
import base64
tok = base64.b64encode(json.dumps({"a": "0123456789abcdef0123456789abcdef", "t": TUN.upper(), "s": "c2VjcmV0"}).encode()).decode().rstrip("=")
check("of a tunnel token only the tunnel's id is read (also from a pasted install command)", c.token_tunnel(tok) == TUN and c.token_tunnel("sudo cloudflared service install " + tok) == TUN)
check("… and something that is no token gives none", c.token_tunnel("nonsense") is None and c.token_tunnel("") is None)
orig, ready = c.gather, look(World())[0]
try:
    def boom(*a, **k):
        raise c.CannotCheck("none of the nameservers of '.' answers from this network")
    c.gather = boom
    with contextlib.redirect_stdout(io.StringIO()) as o:
        rc = c.main(["--domain", "example.org"])
    check("it could not look: exit 3, and it says that nothing is wrong by that alone", rc == 3 and "could not be looked at" in o.getvalue() and "Nothing is wrong by that alone" in o.getvalue())
    c.gather = lambda d, names, server=False: ready
    with contextlib.redirect_stdout(io.StringIO()) as o:
        rc = c.main(["--domain", "example.org", "--json"])
    j = json.loads(o.getvalue())
    check("--json: the facts, the points and the verdict", rc == 0 and j["verdict"] == 0 and j["facts"]["zone"] == "example.org." and j["findings"])
finally:
    c.gather = orig

# ── 5. the wiring in dash ────────────────────────────────────────────────────────────────────────────────────────────────
dash_path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "..", "dash")
loader = importlib.machinery.SourceFileLoader("dash", dash_path)
d = importlib.util.module_from_spec(importlib.util.spec_from_loader("dash", loader))
loader.exec_module(d)
os.environ["SP_KEEPASS_ASK"] = "0"   # (req 216: an install line here chooses no KeePass database — never a save window on the screen)
import tempfile as _tf, atexit as _ax, shutil as _sh; d.RUN_LOGS = _tf.mkdtemp(prefix="dash-run-logs-"); _ax.register(_sh.rmtree, d.RUN_LOGS, True)   # (req 216: never the real run logs)
if not hasattr(d, "cloudflare_first"):
    check("dash looks at Cloudflare and the registrar before it asks (cloudflare_first)", False, "this dash has no cloudflare_first")
else:
    print("== 5. dash: the look comes before any question")
    cat = d.load_catalog()

    def args(**kw):
        base = dict(to_usb="/dev/sdz", domain="example.org", wifi=None, on=None, reach="cloudflare", name="buy", env=[], ids=[], allow_dirty=False)
        base.update(kw)
        return types.SimpleNamespace(**base)

    def run(rc, seen):
        def _run(cmd):
            seen.append(cmd)
            return rc
        return _run

    seen, o = [], []
    check("an install with --reach cloudflare --name buy: the domain is looked at, by cf_check.py with that domain, before anything else — "
          "with --api: the names are made through Cloudflare's API right after (req 206)",
          d.cloudflare_first(args(), cat, run=run(0, seen), out=o.append) is True and len(seen) == 1 and seen[0][2:] == ["--domain", "example.org", "--api"]
          and seen[0][1].endswith("tools/cf_check.py") and os.path.isfile(seen[0][1]) and not o, str(seen) + str(o))
    # req 216: in an install line (a run log open) dash says what it looks at BEFORE the look — which takes a few seconds
    import tempfile as _tf2
    _lp = _tf2.NamedTemporaryFile(suffix=".log", delete=False).name
    d.RUNLOG, said = d.RunLog(_lp), io.StringIO()

    def _look(cmd):
        print("[the look]"); seen.append(cmd); return 0
    seen = []
    try:
        with contextlib.redirect_stdout(said):
            r = d.cloudflare_first(args(), cat, run=_look, out=print)
    finally:
        os.close(d.RUNLOG.fd); d.RUNLOG = None; os.unlink(_lp)
    t = said.getvalue()
    check("req 216: in an install line '== Checking if your registrar settings for example.org work for Cloudflare ==' comes first, then the look "
          "(--screen registrar: its own heading goes to the log)", r is True and "--screen" in seen[0]
          and 0 <= t.find("== Checking if your registrar settings for example.org work for Cloudflare ==") < t.find("[the look]"), t)
    seen, o = [], []
    line = ["run", "install", "--to-usb", "/dev/sdz", "--domain", "example.org", "--wifi", "Home Wifi", "--reach", "cloudflare", "--name=buy"]
    check("something to put right (exit 1): the run stops — nothing asked, the stick not written, no disk erased — it writes out the very "
          "line to run again, and the line that installs without the route",
          d.cloudflare_first(args(), cat, run=run(1, seen), out=o.append, argv=line) is False
          and "(looked at first: nothing asked, /dev/sdz not written, no disk erased)" in "\n".join(o)
          and "  Once the ✗ above is done, run this same line again:\n    ./dash run install --to-usb /dev/sdz --domain example.org --wifi 'Home Wifi' --reach cloudflare --name=buy" in "\n".join(o)
          and "top down" not in "\n".join(o) and "Put the points above right" not in "\n".join(o)
          and "without --reach cloudflare --name buy" in "\n".join(o)
          and "    ./dash run install --to-usb /dev/sdz --domain example.org --wifi 'Home Wifi'\n" in "\n".join(o)
          and "    ./dash run reach.cloudflare-buy --on usb-0a --ip <BOX_LAN_IP> --key <SSH_KEY> --env DOMAIN=example.org" in "\n".join(o), "\n".join(o))
    seen, o = [], []
    reach_line = ["run", "reach.cloudflare-buy", "--on", "usb-0a", "--ip", "192.0.2.10", "--key", "/home/u/.ssh/sp_key", "--env", "DOMAIN=example.net"]
    check("… for the make-reachable step alone: nothing sent to the server, its very line to run again, no install line",
          d.cloudflare_first(args(to_usb=None, domain=None, reach=None, name=None, ids=["reach.cloudflare-buy"], env=["DOMAIN=example.net"]), cat, run=run(1, seen), out=o.append, argv=reach_line) is False
          and "(looked at first: nothing asked, nothing sent to the server)" in "\n".join(o)
          and "run this same line again:\n    ./dash run reach.cloudflare-buy --on usb-0a --ip 192.0.2.10 --key /home/u/.ssh/sp_key --env DOMAIN=example.net" in "\n".join(o)
          and "without --reach" not in "\n".join(o), "\n".join(o))
    seen, o = [], []
    check("set right but not visible everywhere yet (exit 2): the run goes on, and says what that means for its last step",
          d.cloudflare_first(args(), cat, run=run(2, seen), out=o.append) is True and "last step" in "\n".join(o), "\n".join(o))
    seen, o = [], []
    check("it could not look (exit 3): the run goes on, and says the settings are not verified",
          d.cloudflare_first(args(), cat, run=run(3, seen), out=o.append) is True and "not verified" in "\n".join(o), "\n".join(o))
    seen = []
    check("the make-reachable step alone (./dash run reach.cloudflare-buy --env DOMAIN=…): the same look, with its domain",
          d.cloudflare_first(args(to_usb=None, domain=None, reach=None, name=None, ids=["reach.cloudflare-buy"], env=["DOMAIN=example.net"]), cat, run=run(0, seen), out=o.append) is True
          and seen and seen[0][2:] == ["--domain", "example.net", "--api"], str(seen))
    seen = []
    check("the quick tunnel (--name trycf) has no domain of yours: nothing is looked at",
          d.cloudflare_first(args(name="trycf"), cat, run=run(1, seen), out=o.append) is True and not seen, str(seen))
    seen = []
    check("an install without --reach: nothing is looked at", d.cloudflare_first(args(reach=None, name=None), cat, run=run(1, seen), out=o.append) is True and not seen)
    seen = []
    check("a run that names no domain yet (it will be asked or refused later): nothing is looked at here",
          d.cloudflare_first(args(to_usb=None, domain=None, reach=None, name=None, ids=["reach.cloudflare-buy"], env=[]), cat, run=run(1, seen), out=o.append) is True and not seen)
    os.environ["SP_CF_CHECK"] = "0"
    seen = []
    check("SP_CF_CHECK=0 (a test's own pretend domain): nothing is looked at", d.cloudflare_first(args(), cat, run=run(1, seen), out=o.append) is True and not seen)
    del os.environ["SP_CF_CHECK"]
    src = open(dash_path, encoding="utf-8").read()
    body = src[src.index("def cmd_run(args):"):]
    check("in a run the look comes right after the checkouts' check and before the first question (KeePass, the drive, the token)",
          0 < body.index("checks_first(") < body.index("cloudflare_first(") < body.index("KeePass(") < body.index("install_run_prep(") < body.index("ask_secrets("))
    check("the catalog names the look on the bought-domain route only (the Tailscale route names a look of its own, req 198)",
          [e["id"] for e in cat["reaches"] if e.get("look_first") == "tools/cf_check.py"] == ["reach.cloudflare-buy"]
          and [e["id"] for e in cat["reaches"] if e.get("look_first") and e.get("reach") == "cloudflare"] == ["reach.cloudflare-buy"])

print("\nall good" if ok else "\nPROBLEMS")
sys.exit(0 if ok else 1)
