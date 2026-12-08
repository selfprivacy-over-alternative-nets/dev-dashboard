#!/usr/bin/env python3
"""dns_wire — DNS questions as they go over the wire, each to the server it is meant for (no resolver in between), and the walk
from the root down to the registry that hands a domain over. Shared by tools/cf_check.py (req 196) and
tools/registrar_check.py (req 197); it only asks, and only what anyone can ask."""
import random, socket, struct

T = {"A": 1, "NS": 2, "CNAME": 5, "SOA": 6, "AAAA": 28, "DS": 43, "DNSKEY": 48}
RCODE = {0: "NOERROR", 1: "FORMERR", 2: "SERVFAIL", 3: "NXDOMAIN", 4: "NOTIMP", 5: "REFUSED"}
ROOTS = ["198.41.0.4", "192.5.5.241", "193.0.14.129", "202.12.27.33"]   # a, f, k, m.root-servers.net
RESOLVERS = ["1.1.1.1", "8.8.8.8", "9.9.9.9"]                             # Cloudflare's, Google's, Quad9's


class CannotCheck(Exception):
    pass


# ── DNS, as it goes over the wire (no resolver in between: each question goes to the server it is meant for) ───────────────
def fq(name):
    return name.strip().rstrip(".").lower() + "."


def key_tag(rdata):
    """RFC 4034 appendix B: the number a DS record names its DNSKEY by."""
    acc = 0
    for i, b in enumerate(rdata):
        acc += b if i & 1 else b << 8
    acc += (acc >> 16) & 0xFFFF
    return acc & 0xFFFF


def build_query(name, rtype, rd=False, cd=False, do=False, qid=None):
    qid = random.randrange(65536) if qid is None else qid
    q = b""
    for label in fq(name).rstrip(".").split("."):
        if label:
            raw = label.encode("ascii") if label.isascii() else label.encode("idna")
            q += bytes([len(raw)]) + raw
    q += b"\0" + struct.pack(">HH", rtype, 1)
    head = struct.pack(">HHHHHH", qid, (0x0100 if rd else 0) | (0x0010 if cd else 0), 1, 0, 0, 1)
    opt = b"\0" + struct.pack(">HHIH", 41, 1232, 0x8000 if do else 0, 0)   # EDNS: answers up to 1232 bytes; DO = send DNSSEC records
    return qid, head + q + opt


def _name(buf, off):
    labels, end, hops = [], None, 0
    while True:
        n = buf[off]
        if n == 0:
            off += 1
            break
        if n & 0xC0 == 0xC0:
            if end is None:
                end = off + 2
            off = ((n & 0x3F) << 8) | buf[off + 1]
            hops += 1
            if hops > 60:
                raise ValueError("a name that points to itself")
            continue
        labels.append(buf[off + 1:off + 1 + n].decode("ascii", "replace").lower())
        off += 1 + n
    return ".".join(labels) + ".", (off if end is None else end)


def _rdata(buf, off, rtype, rd):
    if rtype == 1 and len(rd) == 4:
        return socket.inet_ntoa(rd)
    if rtype == 28 and len(rd) == 16:
        return socket.inet_ntop(socket.AF_INET6, rd)
    if rtype in (2, 5, 6):                      # NS, CNAME: the name; SOA: the zone's first nameserver
        return _name(buf, off)[0]
    if rtype == 43 and len(rd) >= 4:
        return {"tag": struct.unpack(">H", rd[:2])[0], "alg": rd[2]}
    if rtype == 48 and len(rd) >= 4:
        return {"flags": struct.unpack(">H", rd[:2])[0], "alg": rd[3], "tag": key_tag(rd)}
    return rd.hex()


class Reply:
    def __init__(self, rcode=0, aa=False, tc=False, ra=False, an=None, ns=None, ar=None):
        self.rcode, self.aa, self.tc, self.ra = rcode, aa, tc, ra
        self.an, self.ns, self.ar = an or [], ns or [], ar or []

    @property
    def status(self):
        return RCODE.get(self.rcode, f"RCODE{self.rcode}")

    def data(self, rtype, section="an"):
        return [r["data"] for r in getattr(self, section) if r["type"] == T[rtype]]


def parse_reply(buf):
    _qid, flags, qd, an, ns, ar = struct.unpack(">HHHHHH", buf[:12])
    r = Reply(flags & 0xF, bool(flags & 0x0400), bool(flags & 0x0200), bool(flags & 0x0080))
    if r.tc:
        return r                                # cut off: asked again over TCP
    off = 12
    for _ in range(qd):
        _, off = _name(buf, off)
        off += 4
    for count, into in ((an, r.an), (ns, r.ns), (ar, r.ar)):
        for _ in range(count):
            name, off = _name(buf, off)
            rtype, _cls, ttl, rdlen = struct.unpack(">HHIH", buf[off:off + 10])
            off += 10
            if rtype != 41:
                into.append({"name": name, "type": rtype, "ttl": ttl, "data": _rdata(buf, off, rtype, buf[off:off + rdlen])})
            off += rdlen
    return r


def _recvn(s, n):
    out = b""
    while len(out) < n:
        chunk = s.recv(n - len(out))
        if not chunk:
            raise OSError("the connection closed early")
        out += chunk
    return out


class Dns:
    """One question to one server: Dns().ask("198.41.0.4", "example.org", "NS") → Reply, or None when it does not answer."""

    def __init__(self, timeout=3.0, tries=2, port=53):
        self.timeout, self.tries, self.port = timeout, tries, port

    def ask(self, server, name, rtype, rd=False, cd=False, do=False):
        qid, pkt = build_query(name, T[rtype], rd, cd, do)
        fam = socket.AF_INET6 if ":" in server else socket.AF_INET
        for _ in range(self.tries):
            try:
                with socket.socket(fam, socket.SOCK_DGRAM) as s:
                    s.settimeout(self.timeout)
                    s.sendto(pkt, (server, self.port))
                    while True:
                        buf, _ = s.recvfrom(4096)
                        if len(buf) >= 12 and struct.unpack(">H", buf[:2])[0] == qid:
                            break
                r = parse_reply(buf)
                if r.tc:
                    with socket.create_connection((server, self.port), timeout=self.timeout) as c:
                        c.sendall(struct.pack(">H", len(pkt)) + pkt)
                        r = parse_reply(_recvn(c, struct.unpack(">H", _recvn(c, 2))[0]))
                return r
            except (OSError, ValueError, struct.error, IndexError):
                continue
        return None


def system_addrs(name):
    """A nameserver's IPv4 addresses, by this computer's own resolver (only for nameservers' own names — never the domain)."""
    try:
        return sorted({a[4][0] for a in socket.getaddrinfo(name.rstrip("."), 53, socket.AF_INET, socket.SOCK_DGRAM)})
    except OSError:
        return []


def _first(dns, servers, name, rtype, **kw):
    for s in servers:
        r = dns.ask(s, name, rtype, **kw)
        if r is not None:
            return r
    return None


def find_zone(dns, domain, roots=None, addrs=system_addrs):
    """From the root down, the way a resolver does it, until the registry hands the domain over: {"zone", "parent",
    "parent_servers", "ns": the nameservers the registry names, "servers": their addresses, "nx"}. The zone is the domain
    itself, or the registered name above it when the domain is a name inside one (home.example.org)."""
    domain, servers, cur, last = fq(domain), list(roots or ROOTS), ".", None
    for _ in range(10):
        r = _first(dns, servers, domain, "NS")
        if r is None:
            raise CannotCheck(f"none of the nameservers of '{cur}' answers from this network")
        refs = [x for x in r.ns if x["type"] == T["NS"]]
        owner = refs[0]["name"] if refs else None
        if cur == "." and (r.ra or r.an or r.aa):
            raise CannotCheck("this network answers DNS questions itself instead of letting them through to the internet's "
                              "nameservers (a VPN's or a router's DNS filter)")
        if r.rcode == 0 and not r.aa and not r.an and owner and owner != cur and (domain == owner or domain.endswith("." + owner)):
            glue = {}
            for x in r.ar:
                if x["type"] == T["A"]:
                    glue.setdefault(x["name"], []).append(x["data"])
            names = sorted({x["data"] for x in refs})
            nxt = [a for n in names for a in (glue.get(n) or addrs(n))]
            last = {"zone": owner, "parent": cur, "parent_servers": servers, "ns": names, "servers": nxt, "nx": False}
            if owner == domain or not nxt:
                return last
            servers, cur = nxt, owner
            continue
        if last is None:
            raise CannotCheck(f"the nameservers of '{cur}' give no way on to {domain.rstrip('.')}")
        last["nx"] = r.rcode == 3          # the servers of the last zone say: no such name under us
        return last
    raise CannotCheck("the nameservers keep sending on to one another")
