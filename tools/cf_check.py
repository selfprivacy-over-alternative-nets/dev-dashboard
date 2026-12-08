#!/usr/bin/env python3
"""cf_check — is a bought domain ready for the Cloudflare route? (requirements.md req 196)

Asked 2026-12-08, after a make-reachable step that waited ten minutes for a name that could never come: "If this cloudflare
option is chosen, can you perform a thorough verification of the cloudflare and registrar settings before flashing the usb?"

It only LOOKS, and only at what anyone on the internet can see: no Cloudflare login, no token, nothing changed anywhere.
  1. your registrar  the registry of the domain's ending (.nl, .org …) is asked where it sends the domain: to Cloudflare's
                     nameservers — the two Cloudflare gave this domain, and no others
  2. DNSSEC          the registry's DNSSEC record (DS) must match the key Cloudflare signs with, or not be there. One left
                     from the provider before makes every checking resolver answer "server failure" for the WHOLE domain
  3. Cloudflare      its nameservers must answer for the domain, and for each name of the route (api cloud git matrix meet)
                     with Cloudflare's own addresses: the name has its route and Cloudflare proxies it. The tunnel's raw
                     name instead = the domain is still "Pending" at Cloudflare, or the record is "DNS only" — which of the
                     two: Cloudflare's edge is asked for the name's certificate (it has one only once the domain is active
                     there); an address of someone else = a record from an earlier provider is in the way; nothing = no route yet
  4. the world       three public resolvers (1.1.1.1, 8.8.8.8, 9.9.9.9) must answer for the domain; when they hold an old
                     DNSSEC record it says for how long
  5. the way in      each name is asked over HTTPS at Cloudflare: a certificate for the name, and Cloudflare's answer —
                     "no server on this tunnel yet" (error 1033) before the install, the API's own answer after it
  6. the routes      (--config: the lines the server's cloudflared logged) what Cloudflare sent the tunnel: every name →
                     https://localhost:443 with certificate verification off

  python3 tools/cf_check.py --domain <your-domain>                                    before an install: is everything in place?
  python3 tools/cf_check.py --domain <your-domain> --server --config <file or ->      after it: … and does the server answer?
        [--names api,cloud,git,matrix,meet] [--token-env CF_TUNNEL_TOKEN] [--json]
  (--token-env: the NAME of the environment variable that holds the tunnel token; only the tunnel's id is read from it, to see
   whether a name points to another tunnel. The token is never printed and never on a command line.)

Exit: 0 everything is right · 1 something is to be put right (each point says where and what) · 2 everything is set right, but
the world's resolvers do not show it yet (it says until when) · 3 it could not look (no way to the nameservers from this network).
"""
import argparse, base64, ipaddress, json, os, random, re, socket, ssl, struct, sys, time

T = {"A": 1, "NS": 2, "CNAME": 5, "SOA": 6, "AAAA": 28, "DS": 43, "DNSKEY": 48}
RCODE = {0: "NOERROR", 1: "FORMERR", 2: "SERVFAIL", 3: "NXDOMAIN", 4: "NOTIMP", 5: "REFUSED"}
ROOTS = ["198.41.0.4", "192.5.5.241", "193.0.14.129", "202.12.27.33"]   # a, f, k, m.root-servers.net
RESOLVERS = ["1.1.1.1", "8.8.8.8", "9.9.9.9"]                             # Cloudflare's, Google's, Quad9's
NAMES = ["api", "cloud", "git", "matrix", "meet"]
# https://www.cloudflare.com/ips-v4/ and /ips-v6/ (read 2026-12-08): the addresses Cloudflare answers with for a proxied name
CF_NETS = [ipaddress.ip_network(n) for n in """173.245.48.0/20 103.21.244.0/22 103.22.200.0/22 103.31.4.0/22 141.101.64.0/18
108.162.192.0/18 190.93.240.0/20 188.114.96.0/20 197.234.240.0/22 198.41.128.0/17 162.158.0.0/15 104.16.0.0/13 104.24.0.0/14
172.64.0.0/13 131.0.72.0/22 2400:cb00::/32 2606:4700::/32 2803:f800::/32 2405:b500::/32 2405:8100::/32 2a06:98c0::/29
2c0f:f248::/32""".split()]
TUNNELS = "https://dash.cloudflare.com/?to=/:account/tunnels"            # (Cloudflare fills in :account and :zone itself)
RECORDS = "https://dash.cloudflare.com/?to=/:account/:zone/dns/records"
OVERVIEW = "https://dash.cloudflare.com/?to=/:account/:zone"
# Cloudflare's docs, read 2026-12-08: a domain not yet active there shows "Pending Nameserver Update" on its Overview page, and
# its nameservers answer every name — also one set to Proxied — with the record's own value; the Overview page can ask for an
# earlier look at the nameservers; only A, AAAA and CNAME records can be proxied (TXT, MX never)
# (developers.cloudflare.com/dns/zone-setups/reference/domain-status/, …/dns/proxy-status/, …/troubleshooting/pending-nameservers/)
PENDING = "Pending Nameserver Update"
EDGE_NAME = "cloudflare.com"     # any address of Cloudflare's edge hands out the certificate of any domain active there
SERVICE = "https://localhost:443"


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


def https_get(ip, host, path="/", timeout=10):
    """GET https://<host><path>, connected to <ip>: {"status", "cf" (Cloudflare answered), "code" (its 1xxx error), "body"} or
    {"error": "tls"|"connect", "detail"}."""
    try:
        with socket.create_connection((ip, 443), timeout=timeout) as raw:
            with ssl.create_default_context().wrap_socket(raw, server_hostname=host) as s:
                s.sendall(f"GET {path} HTTP/1.1\r\nHost: {host}\r\nUser-Agent: curl/8\r\nAccept: */*\r\nConnection: close\r\n\r\n".encode())
                data = b""
                while len(data) < 32768:
                    chunk = s.recv(4096)
                    if not chunk:
                        break
                    data += chunk
    except ssl.SSLError as e:
        return {"error": "tls", "detail": str(e)[:120]}
    except OSError as e:
        return {"error": "connect", "detail": str(e)[:120]}
    head, _, body = data.partition(b"\r\n\r\n")
    m = re.match(rb"HTTP/\S+ (\d{3})", head)
    if not m:
        return {"error": "connect", "detail": "no HTTP answer"}
    status, cf = int(m.group(1)), bool(re.search(rb"(?im)^(server: cloudflare|cf-ray:)", head))
    # Cloudflare's own errors come as "error code: 1033" (to a program) or a page titled "… Error 1033" — with a 4xx/5xx status;
    # a page of the server's own that happens to say "Error 1500" is not one
    code = re.search(rb"(?:error code: |Error )(1\d{3})\b", body) if cf and status >= 400 else None
    return {"status": status, "cf": cf, "code": int(code.group(1)) if code else None, "body": body[:300].decode("utf-8", "replace")}


# ── what is there ────────────────────────────────────────────────────────────────────────────────────────────────────────
def in_cloudflare(addr):
    try:
        a = ipaddress.ip_address(addr)
    except ValueError:
        return False
    return any(a in n for n in CF_NETS)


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


def classify(dns, servers, name):
    """What the domain's own nameservers answer for a name: proxied (Cloudflare's addresses) · raw-tunnel (the tunnel's own
    name shows: not proxied) · plain (someone else's address) · cname (to another name) · missing · unknown."""
    r = _first(dns, servers, name, "A")
    if r is None:
        return {"kind": "unknown"}
    cn, a = r.data("CNAME"), r.data("A")
    tun = [c for c in cn if c.endswith(".cfargotunnel.com.")]
    if tun:
        return {"kind": "raw-tunnel", "tunnel": tun[-1].split(".")[0]}
    if not a and not cn:
        r6 = _first(dns, servers, name, "AAAA")
        a = r6.data("AAAA") if r6 is not None else []
    if a:
        return {"kind": "proxied" if all(in_cloudflare(x) for x in a) else "plain", "addrs": a}
    if cn:
        return {"kind": "cname", "target": cn[-1]}
    return {"kind": "missing", "status": r.status}


def token_tunnel(token):
    """The tunnel's id out of a tunnel token (base64 of {"a": account, "t": tunnel, "s": secret}) — nothing else is kept."""
    try:
        t = token.strip().split()[-1]
        obj = json.loads(base64.b64decode(t.replace("-", "+").replace("_", "/").rstrip("=") + "=" * (-len(t.rstrip("=")) % 4)))
        return str(obj["t"]).lower()
    except Exception:
        return None


def routes_from_log(text):
    """The newest "Updated to new configuration" line of a cloudflared log → {"version", "routes": {hostname: {"service",
    "noTLSVerify"}}}; None when the log holds no such line (Cloudflare has sent the tunnel no routes)."""
    found = None
    for m in re.finditer(r'Updated to new configuration\s+config="((?:[^"\\]|\\.)*)"(?:\s+version=(\d+))?', text or ""):
        found = m
    if not found:
        return None
    try:
        cfg = json.loads(json.loads('"' + found.group(1) + '"'))
    except ValueError:
        return {"version": None, "routes": {}, "unreadable": True}
    routes = {}
    for rule in cfg.get("ingress") or []:
        if rule.get("hostname"):
            routes[rule["hostname"].lower()] = {"service": rule.get("service", ""),
                                                "noTLSVerify": bool((rule.get("originRequest") or {}).get("noTLSVerify"))}
    return {"version": int(found.group(2)) if found.group(2) else None, "routes": routes}


def gather(domain, names=NAMES, dns=None, http=https_get, roots=None, addrs=system_addrs, resolvers=RESOLVERS, server=False):
    """Everything looked at, as plain data (judge() reads it; --json prints it)."""
    dns = dns or Dns()
    domain = fq(domain)
    z = find_zone(dns, domain, roots, addrs)
    zone = z["zone"]
    f = {"domain": domain, "zone": zone, "parent": z["parent"], "registry_ns": z["ns"],
         "registered": not (zone != domain and zone.rstrip(".").count(".") == 0)}   # the walk ended at the ending's own registry
    if not f["registered"]:
        return f
    ds = _first(dns, z["parent_servers"], zone, "DS")
    f["ds"] = None if ds is None else sorted(x["tag"] for x in ds.data("DS"))
    per = {}
    for n in z["ns"]:
        ips = addrs(n)
        r = _first(dns, ips, zone, "SOA") if ips else None
        per[n] = None if r is None else {"status": r.status, "aa": r.aa}
    f["ns_answers"] = per
    good = [a for n in z["ns"] if per.get(n) and per[n]["status"] == "NOERROR" and per[n]["aa"] for a in addrs(n)]
    f["zone_ns"] = f["dnskey"] = None
    f["names"], f["wildcard"] = {}, None
    if good:
        r = _first(dns, good, zone, "NS")
        f["zone_ns"] = sorted(r.data("NS")) if r is not None else None
        r = _first(dns, good, zone, "DNSKEY", do=True)
        f["dnskey"] = None if r is None else sorted(x["tag"] for x in r.data("DNSKEY") if isinstance(x, dict))
        for n in names:
            f["names"][n] = classify(dns, good, f"{n}.{domain}")
        w = classify(dns, good, f"sp-check-{random.randrange(10**8)}.{domain}")
        f["wildcard"] = w if w["kind"] not in ("missing", "unknown") else None
    # a name that shows the tunnel's raw name: is the domain active at Cloudflare (its edge has a certificate for the name — so
    # the record is "DNS only") or not (no certificate: still Pending)? None = could not ask
    raw = [n for n, c in f["names"].items() if c["kind"] == "raw-tunnel"]
    f["edge_cert"] = None
    if raw and http:
        edge = [a for a in addrs(EDGE_NAME) if in_cloudflare(a)]
        if edge:
            h = http(edge[0], f"{raw[0]}.{domain}".rstrip("."), "/")
            f["edge_cert"] = True if "status" in h else False if h.get("error") == "tls" else None
    world = {}
    for ip in resolvers:
        r = dns.ask(ip, zone, "SOA", rd=True)
        w = {"status": None if r is None else r.status}
        if w["status"] == "SERVFAIL":
            r2 = dns.ask(ip, zone, "SOA", rd=True, cd=True)
            w["unchecked"] = None if r2 is None else r2.status
            r3 = dns.ask(ip, zone, "DS", rd=True, cd=True)
            ttls = [x["ttl"] for x in (r3.an if r3 is not None else []) if x["type"] == T["DS"]]
            w["ds_ttl"] = max(ttls) if ttls else None
        world[ip] = w
    f["world"] = world
    f["http"] = {}
    for n, c in f["names"].items():
        if c["kind"] in ("proxied", "plain") and http:
            v4 = [a for a in c["addrs"] if ":" not in a] or c["addrs"]
            h = http(v4[0], f"{n}.{domain}".rstrip("."), "/api/version" if n == "api" else "/")
            if c["kind"] == "plain" and h.get("cf"):
                c["kind"] = "proxied"      # an address this list does not know, but Cloudflare answered there
            if c["kind"] == "proxied":
                f["http"][n] = h
    return f


# ── what it means ────────────────────────────────────────────────────────────────────────────────────────────────────────
def _short(names):
    return ", ".join(n.rstrip(".") for n in names)


def route_help(domain, labels, zone=None):
    zone = zone or domain
    sub = domain[:-len(zone) - 1] if domain != zone and domain.endswith("." + zone) else ""   # a domain inside a bigger one: home.example.org
    subs = [f"{n}.{sub}" if sub else n for n in labels]
    return [f"Add a route for {', '.join(labels)}:  {TUNNELS}",
            "   your tunnel ▸ Routes ▸ Add route ▸ Published application — one for each name:",
            f"   Subdomain: the name ({' · '.join(subs)})   Domain: {zone}   Service URL: {SERVICE}",
            "   Additional application settings ▸ TLS ▸ Disable TLS certificate verification: on   ▸ Add route",
            "   (Cloudflare then writes the name's record in its DNS by itself.)"]


def judge(f, server=False, routes="absent", tunnel=None, now=None):
    """The facts → [{"level": ok|bad|wait|note, "text", "fix": [lines]}], in the order a person puts things right: the registrar
    first, then Cloudflare, then the names. `routes`: "absent" = not looked at; None = the tunnel's log holds none; else
    routes_from_log()'s result. `server`: a server is connected to the tunnel (after the install)."""
    out = []

    def add(level, text, *fix):
        out.append({"level": level, "text": text, "fix": list(fix)})

    dom, zone = f["domain"].rstrip("."), f["zone"].rstrip(".")
    ending = "." + zone.split(".", 1)[1] if "." in zone else "the root"
    if not f.get("registered", True):
        add("bad", f"the registry knows no domain for {dom} — not registered (any more), or a typing mistake in --domain")
        return out
    names = f.get("names") or {}
    kinds = {n: c["kind"] for n, c in names.items()}
    http = f.get("http") or {}
    world = f.get("world") or {}
    all_proxied = bool(names) and all(k == "proxied" for k in kinds.values())
    # 1. the registrar: where the registry sends the domain
    reg = f.get("registry_ns") or []
    cf = [n for n in reg if n.endswith(".ns.cloudflare.com.")]
    other = [n for n in reg if n not in cf]
    reg_ok = False
    if cf and not other:
        zn = f.get("zone_ns")
        if zn and sorted(zn) != sorted(reg):
            add("bad", f"your registrar lists {_short(reg)} for {zone}, but Cloudflare gave this domain {_short(zn)}",
                f"At your registrar set the nameservers of {zone} to exactly those two (the domain's Overview page at Cloudflare shows them).")
        else:
            reg_ok = True
            add("ok", f"your registrar: the registry of {ending} sends {zone} to Cloudflare's nameservers ({_short(reg)})")
    elif cf and other:
        add("bad", f"your registrar lists Cloudflare's nameservers for {zone}, and others as well: {_short(other)}",
            f"At your registrar remove {_short(other)}: only Cloudflare's two may be listed.")
    elif all_proxied:
        reg_ok = True
        add("note", f"{zone} is not on Cloudflare's own nameservers ({_short(reg)}), but its names do go through Cloudflare: fine")
    else:
        add("bad", f"your registrar sends {zone} to {_short(reg) or 'no nameserver at all'} — not to Cloudflare",
            f"Add {zone} to your Cloudflare account (dash.cloudflare.com), then at your registrar — the company the domain is "
            "registered with — replace the domain's nameservers with the two Cloudflare shows you. The switch can take up to a day.")
    # … and whether Cloudflare's nameservers know the domain
    answers = f.get("ns_answers") or {}
    lame = [n for n in cf if answers.get(n) and not (answers[n]["status"] == "NOERROR" and answers[n]["aa"])]
    silent = [n for n in reg if answers.get(n) is None]
    if cf and lame:
        reg_ok = False
        add("bad", f"Cloudflare's nameservers ({_short(lame)}) do not answer for {zone}",
            f"{zone} is not in a Cloudflare account (or was removed from it), or your registrar lists the nameservers of another "
            "account: the domain's Overview page at Cloudflare shows the two that belong to it.")
    elif reg and len(silent) == len(reg):
        raise CannotCheck(f"the nameservers of {zone} ({_short(reg)}) do not answer from this network")
    # 2. DNSSEC: the registry's record against the key the domain is signed with
    ds, keys = f.get("ds"), f.get("dnskey")
    ds_bad = False
    if ds:
        if keys is not None and not set(ds) & set(keys):
            ds_bad = True
            signed = "is signed with another key" if keys else "is not signed there"
            add("bad", f"DNSSEC: the registry still holds a DNSSEC record for {zone} (key {', '.join(map(str, ds))}), and the domain {signed}. "
                       f"Every resolver that checks DNSSEC answers \"server failure\" for the whole domain — its website and mail too",
                f"At your registrar switch DNSSEC off for {zone} (remove its DS record).",
                "Done that already? The registry publishes it within about an hour — look again then; resolvers that hold the old",
                "record forget it within an hour after that.",
                "(To have DNSSEC again, afterwards: at Cloudflare, DNS ▸ Settings ▸ Enable DNSSEC, and enter the DS record it shows at your registrar.)")
        elif keys is not None:
            add("ok", f"DNSSEC: the registry's record matches the key {zone} is signed with")
    elif ds is not None:
        add("ok", f"DNSSEC: no record at the registry for {zone} (DNSSEC is off — that works)")
    # 3. Cloudflare: each name of the route
    raw = [n for n, k in kinds.items() if k == "raw-tunnel"]
    missing = [n for n, k in kinds.items() if k == "missing"]
    plain = [n for n, k in kinds.items() if k in ("plain", "cname")]
    proxied = [n for n, k in kinds.items() if k == "proxied"]
    wild = f.get("wildcard")
    if wild and wild["kind"] in ("plain", "cname"):   # a * record answers for a name that has no record of its own: it has no route
        same = [n for n in plain if names[n].get("addrs") == wild.get("addrs") and names[n].get("target") == wild.get("target")]
        missing += same
        plain = [n for n in plain if n not in same]
    if proxied and not (raw or missing or plain):
        add("ok", f"Cloudflare: {', '.join(proxied)} — each name has its record and Cloudflare proxies it")
    elif proxied:
        add("ok", f"Cloudflare: {', '.join(proxied)} — proxied")
    if plain:
        where = "; ".join(f"{n} → {', '.join(names[n].get('addrs') or [names[n].get('target', '?').rstrip('.')])}" for n in plain)
        add("bad", f"Cloudflare: a record that is not the tunnel's is in the way — {where} (left from an earlier provider?)",
            f"Delete those records:  {RECORDS}", *route_help(dom, plain, zone))
    if missing:
        add("bad", f"Cloudflare: no route yet for {', '.join(missing)}", *route_help(dom, missing, zone))
    if raw:
        ids = sorted({names[n]["tunnel"] for n in raw})
        if tunnel and any(i != tunnel for i in ids):
            add("bad", f"Cloudflare: {', '.join(n for n in raw if names[n]['tunnel'] != tunnel)} point to another tunnel "
                       f"({', '.join(i[:8] + '…' for i in ids if i != tunnel)}) than the one whose token you gave ({tunnel[:8]}…)",
                f"Take the token of the tunnel these names belong to, or move the routes to your tunnel:  {TUNNELS}")
        said = ", ".join(raw)
        txt = "(A TXT or MX record — SPF, DKIM, DMARC — can never be proxied: \"DNS only\" is right for those.)"
        if not reg_ok or ds_bad:
            # Cloudflare activates a domain only once the registrar is right: this follows from the point(s) above
            add("note", f"Cloudflare: for {said} it answers with the tunnel's own name, not with its addresses — Cloudflare is not "
                        f"proxying {zone} yet: that follows from the point" + ("s" if (not reg_ok and ds_bad) else "") + " above, "
                        "nothing to do for this one itself")
        elif f.get("edge_cert") is False:
            add("bad", f"Cloudflare has not activated {zone} yet: it is still \"{PENDING}\" there. Until then Cloudflare answers "
                       f"every name with the record's own value, also the names set to Proxied ({said}: the tunnel's own name)",
                "Your registrar is right (the ✓ above): Cloudflare activates the domain by itself at its next look at the nameservers —",
                "within minutes to hours, at most a day — and sends you an email when it has.",
                f"To have it look now: the domain's Overview page  {OVERVIEW}  ▸ the button that checks the nameservers",
                "   (Cloudflare allows that only now and then).",
                "Nothing to change in the DNS records. " + txt)
        elif f.get("edge_cert"):
            add("bad", f"Cloudflare: {said} are set to \"DNS only\" — Cloudflare gives out the tunnel's own name instead of its "
                       "addresses, and that name leads nowhere",
                f"Switch {'each of them' if len(raw) > 1 else 'it'} to Proxied:  {RECORDS}",
                "   the record ▸ Edit ▸ Proxy status: Proxied ▸ Save",
                "   " + txt.replace("(A TXT", "(Only these. A TXT"))
        else:
            add("bad", f"Cloudflare: for {said} it answers with the tunnel's own name, not with its addresses — Cloudflare is "
                       f"not proxying {zone}",
                f"Look at the domain's Overview page:  {OVERVIEW}",
                f"   it says \"{PENDING}\" → Cloudflare has not activated the domain yet: the button there checks the",
                "     nameservers now (or wait: at most a day, Cloudflare sends an email when it is done) — nothing to change",
                f"   it says Active → the records are \"DNS only\": switch {said} to Proxied —  {RECORDS}",
                "     the record ▸ Edit ▸ Proxy status: Proxied ▸ Save",
                "   " + txt)
    if not names and reg_ok:
        add("bad", f"Cloudflare's nameservers gave no answer about the names of {dom}")
    # 4. the world: public resolvers
    fails = {ip: w for ip, w in world.items() if w.get("status") == "SERVFAIL"}
    seen = [ip for ip, w in world.items() if w.get("status") is not None]
    if seen and not fails:
        add("ok", f"the world: public resolvers ({', '.join(seen)}) answer for {zone}")
    elif fails:
        ips = ", ".join(fails)
        if all(w.get("unchecked") == "NOERROR" for w in fails.values()):
            ttl = max((w.get("ds_ttl") or 0) for w in fails.values())
            if ds_bad:
                add("bad", f"the world: public resolvers ({ips}) answer \"server failure\" for {zone} — the DNSSEC record above")
            else:
                till = time.strftime("%H:%M", time.localtime((now or time.time()) + ttl + 60)) if ttl else None
                add("wait", f"the world: public resolvers ({ips}) still hold the old DNSSEC record of {zone} and answer \"server failure\""
                            + (f" — for up to {max(1, (ttl + 59) // 60)} more minutes (until about {till})" if ttl else " — for up to an hour"),
                    "Nothing to do but wait: the registry no longer has the record.")
        else:
            add("bad", f"the world: public resolvers ({ips}) answer \"server failure\" for {zone}, also with DNSSEC checking off: "
                       "the domain's nameservers do not answer them")
    # 5. the way in, over HTTPS at Cloudflare
    tls = [n for n, h in http.items() if h.get("error") == "tls"]
    if tls:
        add("bad", f"Cloudflare has no certificate for {', '.join(n + '.' + dom for n in tls)} yet",
            f"Cloudflare makes one by itself once {zone} is active there (SSL/TLS ▸ Edge Certificates shows it; it can take from "
            "15 minutes to a day after the domain became active). Run this again then.")
    answered = {n: h for n, h in http.items() if "status" in h}
    no_server = [n for n, h in answered.items() if h.get("code") == 1033]
    # 1000–1004, 1014, 1016, 1018, 1019, 1023: the name's record leads nowhere Cloudflare can use. Other 1xxx (1006–1012, 1015,
    # 1020: a firewall or rate rule of the domain) refuse this look's own question and say nothing about the route.
    other_err = {n: h for n, h in answered.items() if h.get("code") in (1000, 1001, 1002, 1003, 1004, 1014, 1016, 1018, 1019, 1023)}
    refused = {n: h for n, h in answered.items() if h.get("code") and h["code"] != 1033 and n not in other_err}
    if refused:
        add("note", "the way in: Cloudflare refused this look's own question — " + "; ".join(f"{n}.{dom} → error {h['code']}" for n, h in refused.items())
                    + " (a firewall or rate rule of the domain at Cloudflare; the route itself is not seen through it)")
    if other_err:
        add("bad", "Cloudflare answers with an error of its own: " + "; ".join(f"{n}.{dom} → error {h['code']}" for n, h in other_err.items()),
            f"The record of that name does not lead to your tunnel. Delete it ({RECORDS}) and add the name's route again:", *route_help(dom, sorted(other_err), zone))
    if not server:
        if no_server:
            add("ok", f"the way in: {', '.join(no_server)} reach a Cloudflare tunnel that has no server yet (error 1033) — "
                      "as it should be before the install")
        live = [n for n, h in answered.items() if not h.get("code") and h["status"] < 500]
        if live:
            add("note", f"the way in: {', '.join(live)} are answered by a server that is connected to the tunnel now "
                        "(an earlier install that is still switched on?)")
    else:
        api = answered.get("api")
        if api and api["status"] == 200 and not api.get("code"):
            add("ok", f"the way in: https://api.{dom}/api/version answers through Cloudflare")
        elif api and api.get("code") == 1033:
            add("bad", f"the way in: Cloudflare finds no connected server for api.{dom} (error 1033), while this server's tunnel is connected",
                f"The name's record leads to another tunnel than the one this server runs. Delete the record ({RECORDS}) and add "
                "the name's route to this tunnel:", *route_help(dom, ["api"], zone))
        elif api and api["status"] in (502, 503, 504) and not api.get("code"):
            add("bad", f"the way in: the tunnel is connected, but the server's web server does not answer it (HTTP {api['status']} for api.{dom})",
                f"In the route of api.{dom} the Service URL must be {SERVICE} with \"Disable TLS certificate verification\" on:  {TUNNELS}",
                "   your tunnel ▸ Routes ▸ the route's action menu ▸ Edit route ▸ Additional application settings ▸ TLS")
        elif api and api["status"] == 404 and not api.get("code") and routes in ("absent", None):
            add("bad", f"the way in: the tunnel answers \"not found\" for api.{dom}: the name has a record, but the tunnel has no route for it",
                *route_help(dom, ["api"], zone))
    # 6. the routes Cloudflare sent the tunnel (read from the server's cloudflared)
    if routes is None:
        add("bad", "the tunnel's routes: Cloudflare has sent this server's tunnel no route at all", *route_help(dom, list(names) or NAMES, zone))
    elif routes != "absent":
        have = routes.get("routes") or {}
        want = [n for n in (list(names) or NAMES)]
        gone = [n for n in want if f"{n}.{dom}" not in have and f"*.{dom}" not in have]
        wrong = []
        for n in want:
            r = have.get(f"{n}.{dom}") or have.get(f"*.{dom}")
            if not r:
                continue
            svc = r["service"].rstrip("/")
            if svc not in (SERVICE, "https://localhost", "https://127.0.0.1:443", "https://127.0.0.1"):
                wrong.append(f"{n}: its Service URL is {r['service'] or 'empty'}, not {SERVICE}")
            elif not r["noTLSVerify"]:
                wrong.append(f"{n}: \"Disable TLS certificate verification\" is off")
        if gone:
            add("bad", f"the tunnel's routes: none for {', '.join(gone)}", *route_help(dom, gone, zone))
        if wrong:
            add("bad", "the tunnel's routes: " + "; ".join(wrong),
                f"Put that right:  {TUNNELS}",
                "   your tunnel ▸ Routes ▸ the route's action menu ▸ Edit route — "
                f"Service URL: {SERVICE} · Additional application settings ▸ TLS ▸ Disable TLS certificate verification: on")
        if not gone and not wrong:
            add("ok", f"the tunnel's routes: {', '.join(want)} → {SERVICE}, certificate verification off"
                      + (f" (Cloudflare's configuration no. {routes['version']})" if routes.get("version") else ""))
    return out


def verdict(findings):
    levels = {x["level"] for x in findings}
    return 1 if "bad" in levels else 2 if "wait" in levels else 0


def render(findings, domain, server=False, color=False, out=None):
    out = out or sys.stdout
    c = {"ok": "\033[32m", "bad": "\033[1;31m", "wait": "\033[33m", "note": "\033[90m", "b": "\033[1;36m", "0": "\033[0m"} if color else {}
    mark = {"ok": "✓", "bad": "✗", "wait": "…", "note": "·"}
    print(f"\n{c.get('b', '')}== Cloudflare and your registrar: is {domain} ready for the tunnel? =={c.get('0', '')}", file=out)
    for x in findings:
        print(f"   {c.get(x['level'], '')}{mark[x['level']]} {x['text']}{c.get('0', '')}", file=out)
        for line in x["fix"]:
            print(f"       {line}", file=out)
    v = verdict(findings)
    n = sum(1 for x in findings if x["level"] == "bad")
    if v == 1:   # (each point says what to do where: the count only says how many, and for several, which first)
        print(f"   {c.get('bad', '')}{n} point{'s' if n != 1 else ''} to put right{c.get('0', '')}"
              + (" — the first one first: a later one often follows from it." if n > 1 else "."), file=out)
    elif v == 2:
        print(f"   {c.get('wait', '')}everything is set right; the world's resolvers do not all show it yet.{c.get('0', '')}", file=out)
    else:
        print(f"   {c.get('ok', '')}everything is in place"
              + (" — the server answers from the internet." if server else " — the server can be installed.") + c.get("0", ""), file=out)
    return v


def main(argv=None):
    ap = argparse.ArgumentParser(description="Is a bought domain ready for the Cloudflare route? It only looks.")
    ap.add_argument("--domain", required=True)
    ap.add_argument("--names", default=",".join(NAMES))
    ap.add_argument("--server", action="store_true", help="a server is connected to the tunnel (after the install)")
    ap.add_argument("--config", metavar="FILE|-", help="the server's cloudflared log lines: the routes Cloudflare sent the tunnel")
    ap.add_argument("--token-env", metavar="NAME", help="the NAME of the environment variable that holds the tunnel token")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    names = [n for n in a.names.split(",") if n]
    routes = "absent"
    if a.config:
        routes = routes_from_log(sys.stdin.read() if a.config == "-" else open(a.config, encoding="utf-8", errors="replace").read())
    tunnel = token_tunnel(os.environ.get(a.token_env, "")) if a.token_env else None
    color = os.environ.get("SP_COLOR") == "1" or (os.environ.get("SP_COLOR") != "0" and not os.environ.get("NO_COLOR") and sys.stdout.isatty())
    try:
        facts = gather(a.domain, names, server=a.server)
        findings = judge(facts, server=a.server, routes=routes, tunnel=tunnel)
    except Exception as e:      # CannotCheck, and any fault of this look itself: neither says anything about the settings
        why = str(e) if isinstance(e, CannotCheck) else f"the look itself broke off ({type(e).__name__}: {e})"
        if a.json:
            print(json.dumps({"cannot": why}))
        else:
            print(f"\n== Cloudflare and your registrar: {a.domain} could not be looked at ==\n   {why}.\n"
                  "   (Nothing is wrong by that alone; the settings are just not verified from here.)")
        return 3
    if a.json:
        print(json.dumps({"facts": facts, "findings": findings, "verdict": verdict(findings)}, indent=1))
        return verdict(findings)
    return render(findings, a.domain.rstrip("."), server=a.server, color=color)


if __name__ == "__main__":
    sys.exit(main())
