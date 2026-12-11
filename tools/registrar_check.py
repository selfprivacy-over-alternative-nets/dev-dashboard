#!/usr/bin/env python3
"""registrar_check — are the settings at your registrar right for a route over Cloudflare? (requirements.md req 197)

Asked 2026-12-08, with the registrar's own DNSSEC page ("not active") next to a look that still stopped: "Can you make a separate
check on the registrar whether the dnssec is off setting and other required settings from the registrar are configured
correctly?"

A registrar's own pages cannot be read: they are behind your login there, and every registrar has its own. But a setting at a
registrar plays a part in the route only through what the registrar passes on to the REGISTRY of the domain's ending (.nl, .org
…) — and that anyone can read, in two places. This reads both, and nothing else; it changes nothing anywhere:
  the registry's database   (RDAP, where the registry offers it) what your registrar has passed on: the domain's status, its
                            nameservers, its DNSSEC key, the registrar's name, the time of the last change
  the registry's nameservers  what the registry publishes from that — EVERY one of them is asked: a change reaches them one
                            after another, and the two places can differ for a while. That tells "not passed on by the
                            registrar" (to put right there) from "passed on, not published everywhere yet" (only to wait for)

  1. registered     the domain is in the registry and active — not on hold, not ended, not without nameservers
  2. nameservers    the registry names Cloudflare's nameservers and no others; all its nameservers publish that; and they are
                    the two Cloudflare gave THIS domain (Cloudflare's own nameservers are asked)
  3. DNSSEC         off (no key at the registry, no record published) — or on with the very key the domain is signed with. A
                    key left from the provider before makes every checking resolver answer "server failure" for the WHOLE domain
  4. the world      three public resolvers (1.1.1.1, 8.8.8.8, 9.9.9.9): do they go to Cloudflare's nameservers for the domain
                    yet, and do they answer; if not yet, for how much longer

Not looked at, because it plays no part while the nameservers are Cloudflare's: glue records, the registrar's own DNS records,
DynDNS. Not visible from outside at all: automatic renewal (where a registry shows when a registration ends, a near end is said).

  python3 tools/registrar_check.py --domain <your-domain> [--json]

Exit: 0 everything is right · 1 something is to be put right at the registrar (each point says what) · 2 everything is set
right, but it has not reached everywhere yet (it says until when) · 3 it could not look (no way to the nameservers from here).
"""
import argparse, base64, datetime, json, os, struct, sys, time, urllib.error, urllib.request

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import dns_wire as c      # the DNS questions as they go over the wire, and the walk from the root down to the registry
import runlog             # req 216: in an install line the short version on the screen, all of it in the run's log

BOOTSTRAP = "https://data.iana.org/rdap/dns.json"     # RFC 9224: which registry's database answers for which ending
SOON = 30 * 86400                                      # a registration that ends within 30 days is said
# RDAP status values (RFC 9083 §10.2.2, RFC 8056) under which a registry publishes nothing for a domain: what it means, what to do
OFF_AIR = {
    "inactive": ("no nameservers are set for it at the registry",
                 "At your registrar set the domain's nameservers to the two Cloudflare shows on the domain's Overview page."),
    "client hold": ("your registrar has put it on hold",
                    "Ask your registrar why — usually an unpaid bill, or the holder's email address was never confirmed "
                    "(look for a mail from the registrar)."),
    "server hold": ("the registry has put it on hold", "Ask your registrar: only it can sort this out with the registry."),
    "redemption period": ("the registration has ended; for a short time it can still be restored",
                          "Ask your registrar to restore the domain — soon: after this period anyone can register it."),
    "pending delete": ("the registration has ended and the domain is about to be given up",
                       "Ask your registrar at once whether it can still be restored."),
    "pending create": ("its registration is not finished yet", "Wait for your registrar's confirmation, then look again."),
}
LOCKS = ("locked", "update prohibited", "client update prohibited", "server update prohibited")
DNSSEC_AGAIN = ("(To have DNSSEC again, afterwards: at Cloudflare, DNS ▸ Settings ▸ Enable DNSSEC, and enter the DS record it "
                "shows at your registrar.)")
WAIT = "Nothing to do but wait: the registry publishes a change by itself, usually within the hour."


# ── the registry's database (RDAP) ───────────────────────────────────────────────────────────────────────────────────────
def http_json(url, timeout=10):
    """GET a JSON document → (HTTP status, the object or None); status 0 = no connection, or no JSON."""
    req = urllib.request.Request(url, headers={"Accept": "application/rdap+json, application/json", "User-Agent": "registrar_check"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read(2_000_000).decode("utf-8", "replace"))
    except urllib.error.HTTPError as e:
        return e.code, None
    except (OSError, ValueError):
        return 0, None


def rdap_base(ending, get=http_json):
    """The address of the database of an ending's registry → (url, None), or (None, "none": the registry offers no such look |
    "unreachable": the list of registries could not be read)."""
    _st, doc = get(BOOTSTRAP)
    if not isinstance(doc, dict):
        return None, "unreachable"
    for endings, urls in doc.get("services") or []:
        if ending.lower() in [e.lower() for e in endings]:
            for u in urls:
                if u.startswith("https://"):
                    return u if u.endswith("/") else u + "/", None
    return None, "none"


def _when(text):
    try:
        return datetime.datetime.fromisoformat(str(text).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def _entity_name(e):
    card = e.get("vcardArray") or []
    for item in (card[1] if len(card) > 1 and isinstance(card[1], list) else []):
        if isinstance(item, list) and len(item) > 3 and item[0] == "fn" and isinstance(item[3], str):
            return item[3]
    return None


def rdap_look(name, get=http_json):
    """What the registry's database holds for a domain: {"found": True, "status": [...], "ns": [names] (None = not shown), "ds":
    [key numbers] (None = not shown), "registrar", "reseller", "changed", "expires" (seconds, or None)} · {"found": False} (no such
    domain there) · {"error": "none" | "limit" | "unreachable"} (no public look for this ending · the registry takes no more
    questions from here for now · no answer)."""
    name = c.fq(name).rstrip(".")
    base, err = rdap_base(name.rsplit(".", 1)[-1], get)
    if not base:
        return {"error": err}
    st, d = get(base + "domain/" + name)
    if st == 404:
        return {"found": False}
    if st == 429:
        return {"error": "limit"}
    if st != 200 or not isinstance(d, dict) or d.get("objectClassName") != "domain":
        return {"error": "unreachable"}
    out = {"found": True, "status": sorted({str(s).lower() for s in d.get("status") or []}), "ns": None, "ds": None,
           "registrar": None, "reseller": None, "changed": None, "expires": None}
    if isinstance(d.get("nameservers"), list):
        out["ns"] = sorted({c.fq(n["ldhName"]) for n in d["nameservers"] if isinstance(n, dict) and n.get("ldhName")})
    sec = d.get("secureDNS")
    if isinstance(sec, dict):
        tags = {int(x["keyTag"]) for x in sec.get("dsData") or [] if isinstance(x, dict) and "keyTag" in x}
        for k in sec.get("keyData") or []:        # a registry that keeps the key itself and not its DS record: the same number
            try:
                tags.add(c.key_tag(struct.pack(">HBB", int(k["flags"]), int(k.get("protocol", 3)), int(k["algorithm"]))
                                   + base64.b64decode(k["publicKey"])))
            except (KeyError, TypeError, ValueError):
                pass
        if tags or "delegationSigned" in sec:
            out["ds"] = sorted(tags)
    for e in d.get("entities") or []:
        for role in ("registrar", "reseller"):
            if isinstance(e, dict) and role in (e.get("roles") or []) and not out[role]:
                out[role] = _entity_name(e)
    for ev in d.get("events") or []:
        key = {"last changed": "changed", "expiration": "expires"}.get(isinstance(ev, dict) and ev.get("eventAction"))
        if key:
            out[key] = _when(ev.get("eventDate"))
    return out


# ── what is there ────────────────────────────────────────────────────────────────────────────────────────────────────────
def registry_servers(dns, z, addrs=c.system_addrs):
    """The registry's nameservers by name, each with one address: [(name, address)]. Every one of them is asked afterwards."""
    r = c._first(dns, z["parent_servers"], z["parent"], "NS")
    names = sorted(set(r.data("NS"))) if r is not None else []
    glue = {}
    for x in (r.ar if r is not None else []):
        if x["type"] == c.T["A"]:
            glue.setdefault(x["name"], []).append(x["data"])
    out = [(n, (glue.get(n) or addrs(n))[0]) for n in names if glue.get(n) or addrs(n)]
    return out or [(ip, ip) for ip in z["parent_servers"]]


def gather(domain, dns=None, rdap=rdap_look, roots=None, addrs=c.system_addrs, resolvers=c.RESOLVERS):
    """Everything looked at, as plain data (judge() reads it; --json prints it)."""
    dns = dns or c.Dns()
    domain = c.fq(domain)
    z = c.find_zone(dns, domain, roots, addrs)
    zone = z["zone"]
    f = {"domain": domain, "zone": zone, "parent": z["parent"], "published": True}
    if zone != domain and zone.rstrip(".").count(".") == 0:
        # the walk ended at the ending's own registry: it publishes nothing for the domain. Its database may say why — for the
        # domain itself, or for the registered name above it (home.example.org → example.org)
        f["published"], f["parent"], labels = False, zone, domain.rstrip(".").split(".")
        f["zone"], f["db"] = domain, {"error": "none"}
        for i in range(max(0, len(labels) - 4), len(labels) - 1):
            f["db"] = rdap(".".join(labels[i:]))
            if f["db"].get("found"):
                f["zone"] = c.fq(".".join(labels[i:]))
                break
            if f["db"].get("error"):
                break
        return f
    f["db"] = rdap(zone)
    reg = {}
    for name, ip in registry_servers(dns, z, addrs):
        r, d = dns.ask(ip, zone, "NS"), dns.ask(ip, zone, "DS")
        reg[name] = {"ns": None if r is None or r.rcode not in (0, 3) else
                           sorted({x["data"] for x in r.ns + r.an if x["type"] == c.T["NS"] and x["name"] == zone}),
                     "nx": bool(r is not None and r.rcode == 3),
                     "ds": None if d is None or d.rcode != 0 or not d.aa else sorted({x["tag"] for x in d.data("DS")})}
    f["registry"] = reg
    named = set(z["ns"]) | {n for p in reg.values() for n in p["ns"] or []} | set((f["db"].get("ns") or []) if f["db"].get("found") else [])
    per, ips = {}, {}
    for n in sorted(named):
        ips[n] = addrs(n)
        r = c._first(dns, ips[n], zone, "SOA") if ips[n] else None
        per[n] = None if r is None else {"status": r.status, "aa": r.aa}
    f["ns_answers"] = per

    def answering(only_cloudflare):
        return list(dict.fromkeys(a for n in sorted(named) if per[n] and per[n]["status"] == "NOERROR" and per[n]["aa"]
                                  and (n.endswith(".ns.cloudflare.com.") or not only_cloudflare) for a in ips[n]))

    cf = answering(True)
    f["servers"] = cf or answering(False)     # where the domain's own records are asked: Cloudflare's nameservers when it has them
    f["zone_ns"] = f["dnskey"] = None
    if cf:
        r = c._first(dns, cf, zone, "NS")
        f["zone_ns"] = sorted(r.data("NS")) if r is not None else None
    if f["servers"]:
        r = c._first(dns, f["servers"], zone, "DNSKEY", do=True)
        f["dnskey"] = None if r is None else sorted(x["tag"] for x in r.data("DNSKEY") if isinstance(x, dict))
    world = {}
    for ip in resolvers:
        r = dns.ask(ip, zone, "NS", rd=True)
        w = {"status": None if r is None else r.status, "ns": [], "ns_ttl": None}
        if r is not None and r.rcode == 0:
            got = [x for x in r.an if x["type"] == c.T["NS"]]
            w["ns"], w["ns_ttl"] = sorted({x["data"] for x in got}), max([x["ttl"] for x in got], default=None)
        if w["status"] == "SERVFAIL":
            r2 = dns.ask(ip, zone, "SOA", rd=True, cd=True)
            w["unchecked"] = None if r2 is None else r2.status
            r3 = dns.ask(ip, zone, "DS", rd=True, cd=True)
            ttls = [x["ttl"] for x in (r3.an if r3 is not None else []) if x["type"] == c.T["DS"]]
            w["ds_ttl"] = max(ttls) if ttls else None
        world[ip] = w
    f["world"] = world
    return f


# ── what it means ────────────────────────────────────────────────────────────────────────────────────────────────────────
def short(names):
    return ", ".join(n.rstrip(".") for n in names)


def when(ts):
    t = time.localtime(ts)
    return f"{t.tm_mday} {time.strftime('%b %Y, %H:%M', t)}"


def some_of(part, whole, every="all"):
    """'all 3 of the registry's nameservers' · '1 of the registry's 3 nameservers (ns3.dns.example)'"""
    if len(part) == len(whole):
        return f"{every} of the registry's {len(whole)} nameservers" if len(whole) > 1 else "the registry's nameserver"
    return f"{len(part)} of the registry's {len(whole)} nameservers ({short(part)})"


def is_cf(names):
    return bool(names) and all(n.endswith(".ns.cloudflare.com.") for n in names)


def how_long(ttl, now):
    return (f"for up to {max(1, (ttl + 59) // 60)} more minutes (until about {time.strftime('%H:%M', time.localtime(now + ttl + 60))})"
            if ttl else "for up to an hour")


def judge(f, now=None, via_cloudflare=False):
    """The facts → [{"level": ok|bad|wait|note, "text", "fix": [lines], "part": registered|nameservers|dnssec|world}], in the
    order a person puts them right in. bad = to put right at the registrar; wait = set right there, not everywhere yet.
    `via_cloudflare`: the caller has seen the route's names answered by Cloudflare all the same — then nameservers that are not
    Cloudflare's own are no fault (a domain that hands only some names to Cloudflare)."""
    now = now or time.time()
    out, part = [], ["registered"]

    def add(level, text, *fix, short=None):
        """short (req 216): what the screen shows in an install line — a line, or several; the text is the log's"""
        out.append({"level": level, "text": text, "fix": list(fix), "part": part[0], **({"short": short} if short else {})})

    dom, zone = f["domain"].rstrip("."), f["zone"].rstrip(".")
    ending = "." + f["parent"].rstrip(".") if f["parent"].rstrip(".") else "the root"
    db = f.get("db") or {"error": "unreachable"}
    have = db.get("found") is True
    status = db.get("status") or []
    # 1. registered: in the registry, and published by it
    if not f.get("published", True):
        if have:
            why = [s for s in status if s in OFF_AIR] or ["inactive"]
            add("bad", f"registered: {zone} is in the registry of {ending}, but the registry publishes nothing for it — "
                       + "; ".join(OFF_AIR[s][0] for s in why) + f" (its status there: {', '.join(status) or 'none given'})",
                *[OFF_AIR[s][1] for s in why])
        elif db.get("found") is False:
            add("bad", f"registered: the registry of {ending} knows no domain {dom} — not registered (any more), or a typing mistake in --domain")
        else:
            add("bad", f"registered: the registry of {ending} publishes nothing for {dom} — not registered (any more), on hold at "
                       "the registrar, or a typing mistake in --domain", "Your registrar's page of the domain says which.")
        return out
    by = " — registrar: " + db["registrar"] + (f" (through {db['reseller']})" if db.get("reseller") else "") if have and db.get("registrar") else ""
    changed = f"; last change there: {when(db['changed'])}" if have and db.get("changed") else ""
    add("ok", f"registered: {zone} is active at the registry of {ending}{by}" + changed,
        short=f"registered: {zone} is active{by}{changed}")
    if have and db.get("expires"):
        left = db["expires"] - now
        if left < SOON:
            add("note", f"the registration {'ended' if left < 0 else 'ends'} on {when(db['expires'])} — see at your registrar that "
                        "automatic renewal is on (a domain that ends takes the server's names with it)")
    if have and "pending transfer" in status:
        add("note", f"{zone} is being moved to another registrar (status: pending transfer): its settings can change with that")
    if not have:
        add("note", {"none": f"the registry of {ending} offers no public look into its database",
                     "limit": f"the database of the registry of {ending} takes no more questions from this network for now",
                     }.get(db.get("error"), f"the database of the registry of {ending} " + ("has no entry of its own for " + zone
                           if db.get("found") is False else "could not be asked from this network"))
                    + ": the points below are judged by what its nameservers publish")
    locked = [s for s in status if s in LOCKS]
    lock = ([f"(The registry shows {zone} as locked against changes — status: {', '.join(locked)}: at your registrar the lock "
             "has to come off first.)"] if locked else [])
    # 2. nameservers: the database, every nameserver of the registry, and Cloudflare's own word on which two are this domain's
    part[0] = "nameservers"
    reg = f.get("registry") or {}
    said = {s: p["ns"] for s, p in reg.items() if p.get("ns") is not None}
    if not said:
        raise c.CannotCheck(f"none of the nameservers of the registry of {ending} answers from this network")
    db_ns = db.get("ns") if have else None
    agreed = sorted(next(iter(said.values()))) if len({tuple(v) for v in said.values()}) == 1 else None
    want = db_ns if db_ns is not None else agreed if agreed is not None else next((v for v in said.values() if is_cf(v)), None)
    where = "the registry's database" if db_ns is not None else "the registry"
    ns_bad = True
    set_right = f"At your registrar set the nameservers of {zone} to exactly the two Cloudflare shows on the domain's Overview page."
    if not want:
        add("bad", f"nameservers: {where} lists none for {zone}", set_right, *lock)
    elif not is_cf(want) and any(n.endswith(".ns.cloudflare.com.") for n in want):
        other = [n for n in want if not n.endswith(".ns.cloudflare.com.")]
        add("bad", f"nameservers: {where} lists Cloudflare's nameservers for {zone}, and others as well: {short(other)}",
            f"At your registrar remove {short(other)}: only Cloudflare's two may be listed.", *lock)
    elif not is_cf(want) and via_cloudflare:
        ns_bad = False
        add("note", f"nameservers: {zone} is not on Cloudflare's own nameservers ({short(want)}), but its names do go through Cloudflare: fine")
    elif not is_cf(want):
        add("bad", f"nameservers: {where} lists {short(want)} for {zone} — not Cloudflare's",
            f"Add {zone} to your Cloudflare account (dash.cloudflare.com), then at your registrar replace the domain's nameservers "
            "with the two Cloudflare shows you — and no others.", *lock)
    else:
        answers = f.get("ns_answers") or {}
        lame = [n for n in want if answers.get(n) and not (answers[n]["status"] == "NOERROR" and answers[n]["aa"])]
        theirs = f.get("zone_ns")
        behind = sorted(s for s, v in said.items() if sorted(v) != sorted(want))
        if lame:
            add("bad", f"nameservers: {where} lists {short(want)} for {zone} — Cloudflare's, but {short(lame)} "
                       f"do{'es' if len(lame) == 1 else ''} not answer for {zone}",
                f"{zone} is not in a Cloudflare account (or was removed from it), or these are the two of another account: the "
                "domain's Overview page at Cloudflare shows the two that belong to it — set exactly those at your registrar.", *lock)
        elif theirs and sorted(theirs) != sorted(want):
            add("bad", f"nameservers: {where} lists {short(want)} for {zone}, but Cloudflare gave this domain {short(theirs)}",
                f"At your registrar set the nameservers of {zone} to exactly those two (the domain's Overview page at Cloudflare shows them).", *lock)
        elif behind:
            ns_bad = False
            old = sorted({n for s in behind for n in said[s]})
            add("wait", f"nameservers: your registrar has passed on Cloudflare's two ({short(want)}) — "
                        + ("they are in the registry's database" if db_ns is not None else f"{some_of(sorted(set(said) - set(behind)), said)} publish them")
                        + f" —, but {some_of(behind, said)} still publish{'es' if len(behind) == 1 else ''} "
                        + (f"the ones from before ({short(old)})" if old else "none"), WAIT)
        else:
            ns_bad = False
            first = (f"nameservers: Cloudflare's two ({short(want)}) — " + ("in the registry's database, " if db_ns is not None else "")
                     + f"published by {some_of(sorted(said), said)}")
            add("ok", first + (f", and the two Cloudflare gave {zone}" if theirs else ""),
                short=[first, f"the two Cloudflare gave {zone}"] if theirs else None)
            if not theirs:
                add("note", "Cloudflare's own nameservers could not be asked from this network: that these two are the ones "
                            f"Cloudflare gave {zone} is not verified")
    # 3. DNSSEC: the key in the database and the record each nameserver of the registry publishes, against the domain's own keys
    part[0] = "dnssec"
    keys = f.get("dnskey")
    db_ds = db.get("ds") if have else None
    pub = {s: p["ds"] for s, p in reg.items() if p.get("ds") is not None}
    still = sorted(s for s, v in pub.items() if v)
    pub_tags = sorted({t for v in pub.values() for t in v})

    def fits(tags):
        return keys is not None and bool(set(tags) & set(keys))

    def num(tags):
        return f"key {', '.join(map(str, tags))}"

    fails = "Every resolver that checks DNSSEC answers \"server failure\" for the whole domain — its website and mail too"
    signed = "is signed with another key" if keys else "is not signed at Cloudflare" if is_cf(want) else "is not signed"
    off = f"At your registrar switch DNSSEC off for {zone} (remove its key — the DS record)."
    ds_bad = ds_wait = False
    tags = db_ds if db_ds is not None else pub_tags
    if db_ds is None and not pub:
        add("note", f"DNSSEC: the registry's nameservers gave no answer about a DNSSEC record of {zone}")
    elif tags and keys is None and not ns_bad:
        add("note", f"DNSSEC: the registry holds a record for {zone} ({num(tags)}); whether the domain is signed with that key "
                    "could not be asked from this network")
    elif tags and (fits(tags) or ns_bad and keys is None):
        if not ns_bad:
            add("ok", f"DNSSEC: on, and right — the registry's record ({num(tags)}) names the key {zone} is signed with")
        else:    # the nameservers are not Cloudflare's (yet): the key belongs to the provider they name
            add("note", f"DNSSEC: on at the registry ({num(tags)}), for the nameservers named there. Switch it off at your registrar "
                        "BEFORE the nameservers go to Cloudflare: the key is the old provider's, and with it the whole domain fails")
    elif tags and db_ds is None and len(still) < len(pub):
        ds_wait = True      # no database to say which way it goes: the registry's own nameservers differ, so it is publishing a change
        add("wait", f"DNSSEC: {some_of(still, pub)} publish{'es' if len(still) == 1 else ''} a DNSSEC record for {zone} ({num(tags)}) "
                    f"that the domain {signed}, the other{'s' if len(pub) - len(still) != 1 else ''} none: the "
                    "registry is in the middle of a change", "Look again in half an hour: it must be gone from all of them.")
    elif tags:
        ds_bad = True
        add("bad", f"DNSSEC: {where} holds a DNSSEC record for {zone} ({num(tags)}), and the domain {signed}. {fails}", off,
            "Done that already? Your registrar has not passed it on: " + ("the registry's database still holds the key."
            if db_ds is not None else "the registry still publishes the record (it follows within the hour)."), DNSSEC_AGAIN, *lock)
    elif still and not fits(pub_tags):
        ds_wait = True
        add("wait", f"DNSSEC: switched off at your registrar — the registry's database holds no key any more —, but "
                    f"{some_of(still, pub)} still publish{'es' if len(still) == 1 else ''} the old record ({num(pub_tags)}). "
                    "Until they stop, resolvers that check DNSSEC can answer \"server failure\" for the whole domain", WAIT)
    else:
        add("ok", "DNSSEC: off — " + ("no key in the registry's database" if db_ds is not None else "")
                  + (", " if db_ds is not None and pub else "") + (f"no record at {some_of(sorted(pub), pub, 'any')}" if pub else ""),
            short="DNSSEC: off")
    # 4. the world: which nameservers public resolvers go to, and whether they answer
    part[0] = "world"
    world = f.get("world") or {}
    seen = {ip: w for ip, w in world.items() if w.get("status")}
    down = {ip: w for ip, w in seen.items() if w["status"] == "SERVFAIL"}
    stale = {ip: w for ip, w in seen.items() if w["status"] == "NOERROR" and w.get("ns") and want and sorted(w["ns"]) != sorted(want)}
    if not seen:
        add("note", f"the world: the public resolvers ({', '.join(world)}) could not be asked from this network")
    elif ns_bad or ds_bad:
        if down:
            add("note", f"the world: public resolvers ({', '.join(down)}) answer \"server failure\" for {zone} — that follows from "
                        "the point above; nothing to do for this one itself")
    else:
        if down and all(w.get("unchecked") == "NOERROR" for w in down.values()):
            ttl = max((w.get("ds_ttl") or 0) for w in down.values())
            add("wait", f"the world: public resolvers ({', '.join(down)}) still hold the old DNSSEC record of {zone} and answer "
                        f"\"server failure\" — {how_long(ttl, now)}",
                "Nothing to do but wait: resolvers forget an old record by themselves.")
        elif down:
            add("bad", f"the world: public resolvers ({', '.join(down)}) answer \"server failure\" for {zone}, also with DNSSEC "
                       "checking off: the domain's nameservers do not answer them",
                f"Look at the domain's Overview page at Cloudflare: is {zone} still in your account there?")
        if stale:
            ttl = max((w.get("ns_ttl") or 0) for w in stale.values())
            old = sorted({n for w in stale.values() for n in w["ns"]})
            add("wait", f"the world: public resolvers ({', '.join(stale)}) still go to the nameservers from before ({short(old)}) "
                        f"for {zone} — {how_long(ttl, now)}",
                "Nothing to do but wait: a resolver remembers a domain's nameservers for a while.")
        if not down and not stale:
            goes = (f"go to {'Cloudflare' if is_cf(want) else 'the domain'}'s nameservers for {zone} and get an answer"
                    if want and all(w.get("ns") for w in seen.values()) else f"answer for {zone}")
            add("ok" if not ds_wait else "note", f"the world: public resolvers ({', '.join(seen)}) {goes}")
    return out


def verdict(findings):
    levels = {x["level"] for x in findings}
    return 1 if "bad" in levels else 2 if "wait" in levels else 0


def lines_of(x, brief):
    """A finding's lines: the short version in an install line's brief mode (req 216), else its text."""
    sh = x.get("short") if brief else None
    return sh if isinstance(sh, list) else [sh or x["text"]]


def render(findings, domain, color=False, out=None, brief=None, heading=True):
    """The registrar's part under its heading. `brief` (req 216; default: when dash gave a run log): what is right shows as one
    short line per point and the closing words go to the run's log only; a point to put right or to wait for shows whole.
    `heading=False` (brief only): dash has shown a heading of its own before the look began — this one goes to the run's log."""
    brief = runlog.brief() if brief is None else brief
    col = {"ok": "\033[32m", "bad": "\033[1;31m", "wait": "\033[33m", "note": "\033[90m", "b": "\033[1;36m", "0": "\033[0m"} if color else {}
    mark = {"ok": "✓", "bad": "✗", "wait": "…", "note": "·"}
    say = lambda t: runlog.say(t, out)
    det = runlog.keep if brief else say   # (for the run's log only, in brief mode)
    v = verdict(findings)
    (say if heading else det)(f"\n{col.get('b', '')}== Your registrar: are the settings of {domain} right for Cloudflare? =={col.get('0', '')}")
    for x in findings:
        whole = not brief or x["level"] in ("bad", "wait")
        for t in lines_of(x, not whole):
            say(f"   {col.get(x['level'], '')}{mark[x['level']]} {t}{col.get('0', '')}")
        if not whole and lines_of(x, True) != [x["text"]]:
            runlog.keep(f"     (in full: {x['text']})")
        for line in x["fix"]:
            say(f"       {line}")
    n = sum(1 for x in findings if x["level"] == "bad")
    end = say if v else det   # (all right: the closing words are for the log)
    if v == 1:
        end(f"   {col.get('bad', '')}{n} point{'s' if n != 1 else ''} to put right at your registrar{col.get('0', '')}"
            + (" — the first one first: a later one often follows from it." if n > 1 else "."))
    elif v == 2:
        end(f"   {col.get('wait', '')}everything is set right at your registrar; it has not reached everywhere yet — nothing to do "
            f"there but wait.{col.get('0', '')}")
    else:
        end(f"   {col.get('ok', '')}everything at your registrar is right — nothing to do there.{col.get('0', '')}")
    note = (f"{col.get('note', '')}   (Read from the registry, where every setting of your registrar that plays a part ends up; its own "
            "pages are behind your login.\n    Its glue records, its own DNS records and DynDNS play no part while the nameservers "
            f"are Cloudflare's. Automatic renewal shows only there.){col.get('0', '')}")
    (det if v != 1 else say)(note)
    return v


def main(argv=None):
    ap = argparse.ArgumentParser(description="Are the settings at your registrar right for a route over Cloudflare? It only looks.")
    ap.add_argument("--domain", required=True)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    color = os.environ.get("SP_COLOR") == "1" or (os.environ.get("SP_COLOR") != "0" and not os.environ.get("NO_COLOR") and sys.stdout.isatty())
    try:
        facts = gather(a.domain)
        findings = judge(facts)
    except Exception as e:      # CannotCheck, and any fault of this look itself: neither says anything about the settings
        why = str(e) if isinstance(e, c.CannotCheck) else f"the look itself broke off ({type(e).__name__}: {e})"
        if a.json:
            print(json.dumps({"cannot": why}))
        else:
            print(f"\n== Your registrar: {a.domain} could not be looked at ==\n   {why}.\n"
                  "   (Nothing is wrong by that alone; the settings are just not verified from here.)")
        return 3
    if a.json:
        print(json.dumps({"facts": facts, "findings": findings, "verdict": verdict(findings)}, indent=1))
        return verdict(findings)
    return render(findings, a.domain.rstrip("."), color=color)


if __name__ == "__main__":
    sys.exit(main())
