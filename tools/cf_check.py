#!/usr/bin/env python3
"""cf_check — is a bought domain ready for the Cloudflare route? (requirements.md req 196)

Asked 2026-12-08, after a make-reachable step that waited ten minutes for a name that could never come: "If this cloudflare
option is chosen, can you perform a thorough verification of the cloudflare and registrar settings before flashing the usb?"

It only LOOKS, and only at what anyone on the internet can see: no Cloudflare login, no token, nothing changed anywhere.
  1, 2 and 4. your registrar — the part tools/registrar_check.py decides, here and when run by itself (req 197), shown first
                     and under its own heading: registered and active, the nameservers (Cloudflare's, in the registry's
                     database and at every nameserver of the registry), DNSSEC (off, or the key the domain is signed with),
                     and three public resolvers (when they hold something old it says for how long)
  3. Cloudflare      its nameservers must answer for the domain, and for each name of the route (api auth cloud git matrix meet)
                     with Cloudflare's own addresses: the name has its route and Cloudflare proxies it. The tunnel's raw
                     name instead = the domain is still "Pending" at Cloudflare, or the record is "DNS only" — which of the
                     two: Cloudflare's edge is asked for the name's certificate (it has one only once the domain is active
                     there); an address of someone else = a record from an earlier provider is in the way; nothing = no route yet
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
it has not reached everywhere yet (it says until when) · 3 it could not look (no way to the nameservers from this network).
"""
import argparse, base64, ipaddress, json, os, random, re, socket, ssl, sys, time

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dns_wire import T, RCODE, ROOTS, RESOLVERS, CannotCheck, Dns, Reply, fq, key_tag, build_query, parse_reply, system_addrs, _first, find_zone  # noqa: F401
import registrar_check as registrar     # the registrar's part of the look (req 197): one place decides it, here and by itself
import runlog                           # req 216: in an install line the short version on the screen, all of it in the run's log

NAMES = ["api", "auth", "cloud", "git", "matrix", "meet"]   # auth: Kanidm, where Nextcloud and the app's users log in (req 207)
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
API_NEXT = "dash makes it through Cloudflare's API right after this look"   # req 206 (--api)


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


def gather(domain, names=NAMES, dns=None, http=https_get, roots=None, addrs=system_addrs, resolvers=RESOLVERS, server=False,
           rdap=registrar.rdap_look):
    """Everything looked at, as plain data (judge() reads it; --json prints it). "registrar": what tools/registrar_check.py
    gathers — the registry's database and nameservers, the domain's own nameservers, public resolvers."""
    dns = dns or Dns()
    reg = registrar.gather(domain, dns=dns, rdap=rdap, roots=roots, addrs=addrs, resolvers=resolvers)
    domain = reg["domain"]
    f = {"domain": domain, "zone": reg["zone"], "registered": reg["published"], "registrar": reg,
         "names": {}, "wildcard": None, "edge_cert": None, "http": {}}
    if not f["registered"]:
        return f
    good = reg.get("servers") or []     # the domain's nameservers that answer for it: Cloudflare's, when it has them
    if good:
        for n in names:
            f["names"][n] = classify(dns, good, f"{n}.{domain}")
        w = classify(dns, good, f"sp-check-{random.randrange(10**8)}.{domain}")
        f["wildcard"] = w if w["kind"] not in ("missing", "unknown") else None
    # a name that shows the tunnel's raw name: is the domain active at Cloudflare (its edge has a certificate for the name — so
    # the record is "DNS only") or not (no certificate: still Pending)? None = could not ask
    raw = [n for n, c in f["names"].items() if c["kind"] == "raw-tunnel"]
    if raw and http:
        edge = [a for a in addrs(EDGE_NAME) if in_cloudflare(a)]
        if edge:
            h = http(edge[0], f"{raw[0]}.{domain}".rstrip("."), "/")
            f["edge_cert"] = True if "status" in h else False if h.get("error") == "tls" else None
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


def judge(f, server=False, routes="absent", tunnel=None, now=None, api=False):
    """The facts → [{"level": ok|bad|wait|note, "text", "fix": [lines], "part"}], in the order a person puts things right: the
    registrar first (parts registered · nameservers · dnssec · world: tools/registrar_check.py decides those, req 197), then
    Cloudflare (part cloudflare). `routes`: "absent" = not looked at; None = the tunnel's log holds none; else
    routes_from_log()'s result. `server`: a server is connected to the tunnel (after the install). `api` (req 206): dash makes the
    tunnel, its routes and the names' records through Cloudflare's API right after this look — what that puts right (a name
    without its record, a record in the way, a record "DNS only") is a note then, not a point for you."""
    out = []

    def add(level, text, *fix, short=None):
        """short (req 216): what the screen shows in an install line — a line, or several; the text is the log's"""
        out.append({"level": level, "text": text, "fix": list(fix), "part": "cloudflare", **({"short": short} if short else {})})

    def by_api(text, *fix, then=API_NEXT):
        """A point the API puts right: a note under `api`, else a point to put right by hand."""
        if api:
            add("note", f"{text} — {then}")
        else:
            add("bad", text, *fix)

    dom, zone = f["domain"].rstrip("."), f["zone"].rstrip(".")
    names = f.get("names") or {}
    kinds = {n: c["kind"] for n, c in names.items()}
    http = f.get("http") or {}
    all_proxied = bool(names) and all(k == "proxied" for k in kinds.values())
    # 1, 2 and 4. the registrar: registered, the nameservers, DNSSEC, the world's resolvers
    reg = f.get("registrar") or {}
    out.extend(registrar.judge(reg, now=now, via_cloudflare=all_proxied))
    if not f.get("registered", True):
        return out
    answers = reg.get("ns_answers") or {}
    if answers and all(a is None for a in answers.values()):
        raise CannotCheck(f"the nameservers of {zone} ({_short(sorted(answers))}) do not answer from this network")

    def open_point(parts, levels):
        return any(x["part"] in parts and x["level"] in levels for x in out)

    # Cloudflare activates a domain only once the registry publishes its nameservers; a wrong DNSSEC record breaks every answer
    reg_ok = not open_point(("registered", "nameservers"), ("bad", "wait"))
    ds_bad = open_point(("dnssec",), ("bad",))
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
        add("ok", f"Cloudflare: {', '.join(proxied)} — each name has its record and Cloudflare proxies it",
            short=[f"Cloudflare records: {', '.join(proxied)}", f"proxied by Cloudflare: {', '.join(proxied)}"])
    elif proxied:
        add("ok", f"Cloudflare: {', '.join(proxied)} — proxied")
    if plain:
        where = "; ".join(f"{n} → {', '.join(names[n].get('addrs') or [names[n].get('target', '?').rstrip('.')])}" for n in plain)
        by_api(f"Cloudflare: a record that is not the tunnel's is in the way — {where} (left from an earlier provider?)",
               f"Delete those records:  {RECORDS}", *route_help(dom, plain, zone), then="dash replaces it through Cloudflare's API once you say yes")
    if missing:
        by_api(f"Cloudflare: no route yet for {', '.join(missing)}", *route_help(dom, missing, zone))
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
            by_api(f"Cloudflare: {said} are set to \"DNS only\" — Cloudflare gives out the tunnel's own name instead of its "
                       "addresses, and that name leads nowhere",
                f"Switch {'each of them' if len(raw) > 1 else 'it'} to Proxied:  {RECORDS}",
                "   the record ▸ Edit ▸ Proxy status: Proxied ▸ Save",
                "   " + txt.replace("(A TXT", "(Only these. A TXT"), then="dash sets them to Proxied through Cloudflare's API right after this look")
        else:
            by_api(f"Cloudflare: for {said} it answers with the tunnel's own name, not with its addresses — Cloudflare is "
                       f"not proxying {zone}",
                f"Look at the domain's Overview page:  {OVERVIEW}",
                f"   it says \"{PENDING}\" → Cloudflare has not activated the domain yet: the button there checks the",
                "     nameservers now (or wait: at most a day, Cloudflare sends an email when it is done) — nothing to change",
                f"   it says Active → the records are \"DNS only\": switch {said} to Proxied —  {RECORDS}",
                "     the record ▸ Edit ▸ Proxy status: Proxied ▸ Save",
                "   " + txt, then="dash asks Cloudflare's API right after this look: it says which, and sets the records to Proxied")
    if not names and reg_ok:
        add("bad", f"Cloudflare's nameservers gave no answer about the names of {dom}")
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
        by_api("Cloudflare answers with an error of its own: " + "; ".join(f"{n}.{dom} → error {h['code']}" for n, h in other_err.items()),
            f"The record of that name does not lead to your tunnel. Delete it ({RECORDS}) and add the name's route again:", *route_help(dom, sorted(other_err), zone))
    if not server:
        if no_server:
            add("ok", f"the way in: {', '.join(no_server)} reach a Cloudflare tunnel that has no server yet (error 1033) — "
                      "as it should be before the install", short=f"the way in: {', '.join(no_server)} reach the Cloudflare tunnel")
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


def render(findings, domain, server=False, color=False, out=None, api=False, brief=None, screen="all"):
    """Two parts, each under its own heading: your registrar (tools/registrar_check.py shows it), then Cloudflare. `brief` (req
    216; default: when dash gave a run log) shows what is right as one short line per point, and the closing words only in the run's
    log. `screen` says which part an install line shows at this moment — registrar (the look before any question: Cloudflare's part
    follows once dash has set it up) or cloudflare (the look after that: under dash's own Cloudflare heading) — the other one goes to
    the run's log whole; a part with something to put right or to wait for shows all the same."""
    brief = runlog.brief() if brief is None else brief
    c = {"ok": "\033[32m", "bad": "\033[1;31m", "wait": "\033[33m", "note": "\033[90m", "b": "\033[1;36m", "0": "\033[0m"} if color else {}
    mark = {"ok": "✓", "bad": "✗", "wait": "…", "note": "·"}
    mine = [x for x in findings if x.get("part", "cloudflare") == "cloudflare"]
    theirs = [x for x in findings if x not in mine]
    v = verdict(findings)
    if theirs:
        hide = brief and screen == "cloudflare" and registrar.verdict(theirs) == 0
        registrar.render(theirs, domain, color=color, out=runlog.LogOnly() if hide else out, brief=brief,
                         heading=not (brief and screen == "registrar"))   # (there dash said what it looks at before the look began)
    if theirs and not mine and verdict(theirs) == 1:
        return v        # (a domain the registry does not publish: there is nothing at Cloudflare to look at yet)
    cout = runlog.LogOnly() if brief and screen == "registrar" and verdict(mine) == 0 else out
    say = lambda t: runlog.say(t, cout)
    det = runlog.keep if brief else say   # (for the run's log only, in brief mode)
    title = f"\n{c.get('b', '')}== Cloudflare: is {domain} ready for the tunnel? =={c.get('0', '')}"
    (det if brief and screen == "cloudflare" else say)(title)   # (there dash has shown this heading, above its question)
    for x in mine:
        whole = not brief or x["level"] in ("bad", "wait")
        for t in registrar.lines_of(x, not whole):
            say(f"   {c.get(x['level'], '')}{mark[x['level']]} {t}{c.get('0', '')}")
        if not whole and registrar.lines_of(x, True) != [x["text"]]:
            runlog.keep(f"     (in full: {x['text']})")
        for line in x["fix"]:
            say(f"       {line}")
    n, n_reg = sum(1 for x in mine if x["level"] == "bad"), sum(1 for x in theirs if x["level"] == "bad")
    if n:   # (each point says what to do where: the count only says how many, and for several, which first)
        say(f"   {c.get('bad', '')}{n} point{'s' if n != 1 else ''} to put right at Cloudflare{c.get('0', '')}"
            + (" — the first one first: a later one often follows from it." if n > 1 else "."))
    elif n_reg:
        say(f"   {c.get('bad', '')}nothing to put right at Cloudflare itself{c.get('0', '')} — first the point"
            f"{'s' if n_reg != 1 else ''} at your registrar, above.")
    elif v == 2:
        say(f"   {c.get('wait', '')}everything is set right; it has not reached everywhere yet.{c.get('0', '')}")
    elif api and any(x["level"] == "note" and "Cloudflare's API" in x["text"] for x in mine):
        det(f"   {c.get('ok', '')}nothing to put right by hand — the rest is dash's, through Cloudflare's API, next.{c.get('0', '')}")
    else:
        det(f"   {c.get('ok', '')}everything is in place"
            + (" — the server answers from the internet." if server else " — the server can be installed.") + c.get("0", ""))
    return v


def main(argv=None):
    ap = argparse.ArgumentParser(description="Is a bought domain ready for the Cloudflare route? It only looks.")
    ap.add_argument("--domain", required=True)
    ap.add_argument("--names", default=",".join(NAMES))
    ap.add_argument("--server", action="store_true", help="a server is connected to the tunnel (after the install)")
    ap.add_argument("--config", metavar="FILE|-", help="the server's cloudflared log lines: the routes Cloudflare sent the tunnel")
    ap.add_argument("--token-env", metavar="NAME", help="the NAME of the environment variable that holds the tunnel token")
    ap.add_argument("--api", action="store_true", help="req 206: dash makes the routes and records through Cloudflare's API right after this look")
    ap.add_argument("--screen", choices=("all", "registrar", "cloudflare"), default="all",
                    help="req 216, in an install line (SP_RUN_LOG): which part the screen shows now — the other goes to the run's log")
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
        findings = judge(facts, server=a.server, routes=routes, tunnel=tunnel, api=a.api)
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
    return render(findings, a.domain.rstrip("."), server=a.server, color=color, api=a.api, screen=a.screen)


if __name__ == "__main__":
    sys.exit(main())
