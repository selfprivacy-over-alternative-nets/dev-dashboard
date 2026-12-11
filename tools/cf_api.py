#!/usr/bin/env python3
"""cf_api — the Cloudflare clicks made through Cloudflare's API: your domain's tunnel, its six routes and their six DNS records
(requirements.md req 206).

Asked 2026-12-10: "Let the install line do the Cloudflare clicks, with an API token."

What stays by hand: the Cloudflare account, the domain at Cloudflare (bought there, or added there and its nameservers set at
your registrar — tools/registrar_check.py looks at that), and ONE API token with three permissions: Cloudflare Tunnel · Edit (the
account), DNS · Edit and Zone · Read (your one domain). req 211: `link` gives the address of Cloudflare's form with those three
already chosen (Cloudflare's "template URL" for an ACCOUNT token: cfat_…); you choose your domain there and create it.
dash asks that token hidden (or reads it from your KeePass database) and this tool does the rest with it, from this computer:
  look   reads: the token (accepted? until when?), the domain at Cloudflare (active, or still "Pending"?), the six names'
         records, and the tunnels that have to do with them (named for this domain by an earlier install, routing one of the
         names, or the one a name points at) — each with whether a server is connected to it right now
  setup  the look, then makes what the dashboard's Tunnels page and Routes ▸ Add route ▸ Published application make:
         · a tunnel for the server — on an install (--fresh) a NEW one, named selfprivacy-<your domain>-<date>: an earlier
           install's tunnel token stops working (as an install makes a fresh SSH key); on the step alone the one the names
           point at is kept, so the server's token stays good
         · its six routes: api auth cloud git matrix meet .<domain> → https://localhost:443, certificate verification off (the
           server's own certificate is self-signed); routes the tunnel has for other names are kept
         · the six DNS records: CNAME <name> → <tunnel id>.cfargotunnel.com, Proxied, with a comment that dash made it
         · an earlier install's tunnel deleted (or, when it also routes names of yours that are not the server's, only the
           server's names taken out of it)
         What would cut off a server that is connected right now, or delete a record or tunnel dash did not make (a record of
         an earlier provider in a name's way, a tunnel you made by hand), is done only once you say yes — ONE question that
         lists it all (SP_CF_REPLACE_OLD=yes|no where there is no terminal; no terminal and no answer = no). Any ✗ before the
         changes = nothing changed.
  token  the token of the tunnel the six names point at, on stdout for dash — the stick carries it to the server (req 193)
  link   the address of Cloudflare's token form, filled in (req 211) — no token needed for it

The API token comes in the environment (CF_API_TOKEN), never on a command line. Nothing printed holds a token, the account's
ID, a zone ID or an address a server connects from; a tunnel is named by its name and the first 8 characters of its ID.

  CF_API_TOKEN=… python3 tools/cf_api.py look  --domain <YOUR_DOMAIN> [--fresh] [--json]
  CF_API_TOKEN=… python3 tools/cf_api.py setup --domain <YOUR_DOMAIN> [--fresh]
  CF_API_TOKEN=… python3 tools/cf_api.py token --domain <YOUR_DOMAIN>
                 python3 tools/cf_api.py link  --domain <YOUR_DOMAIN>

Exit: 0 everything is set (setup: after what it set right) · 1 something only you can put right (it says where and what) ·
3 Cloudflare's API could not be reached from here (it says how far it got).
SP_CF_API points it at another address (the test's stand-in API).

Cloudflare's API as read 2026-12-10 (its OpenAPI schema, github.com/cloudflare/api-schemas, and developers.cloudflare.com:
create-remote-tunnel-api, create-token, token-formats, account-owned-tokens). A change there is a change here.
"""
import argparse, base64, datetime, json, os, re, sys, urllib.error, urllib.parse, urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import runlog   # req 216: in an install line the short version on the screen, all of it in the run's log

API = "https://api.cloudflare.com/client/v4"
NAMES = ["api", "auth", "cloud", "git", "matrix", "meet"]   # auth: Kanidm, where Nextcloud's users log in (req 207); = cf_check.NAMES
SERVICE = "https://localhost:443"           # the server's nginx, on the same machine as its cloudflared (as the hand-made routes had it)
CATCH_ALL = "http_status:404"               # Cloudflare wants a last rule without a hostname
COMMENT = "SelfPrivacy server: made by dash (req 206)"
PREFIX = "selfprivacy"
# the dashboard's pages, as Cloudflare's docs name them (read 2026-12-10); :account and :zone are filled in by the dashboard itself
TOKENS_PAGE = "https://dash.cloudflare.com/profile/api-tokens"
TUNNELS_PAGE = "https://dash.cloudflare.com/?to=/:account/tunnels"
RECORDS_PAGE = "https://dash.cloudflare.com/?to=/:account/:zone/dns/records"
OVERVIEW_PAGE = "https://dash.cloudflare.com/?to=/:account/:zone"
ADD_SITE_PAGE = "https://dash.cloudflare.com/?to=/:account/add-site"
PERMS = "Account · Cloudflare Tunnel · Edit, Zone · DNS · Edit and Zone · Zone · Read"
# req 211: the token form, filled in — Cloudflare's template URL for an ACCOUNT token (developers.cloudflare.com/fundamentals/api/how-
# to/account-owned-token-template, read 2026-12-10). Only an account token's form takes a permission group ID, and Cloudflare Tunnel
# has no short key, so it goes by its ID: the group Cloudflare named "Argo Tunnel Write" before the rename (the Terraform provider's
# list; a group keeps its ID). A key the form cannot place is named in a notice on the form, and the look below says what is
# missing from a token. DNS · Edit and Zone · Read go by their short keys (dns, zone). No account ID: :account is filled in by
# the dashboard itself; the domain is chosen on the form (Specified Domains).
TUNNEL_EDIT_ID = "c07321b023e944ff818fec44d8203567"
TOKEN_FORM = "https://dash.cloudflare.com/?to=/:account/api-tokens"
TOKEN_KEYS = [{"key": TUNNEL_EDIT_ID, "type": "edit"}, {"key": "dns", "type": "edit"}, {"key": "zone", "type": "read"}]
TUNNEL_HOST = re.compile(r"([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})\.cfargotunnel\.com\.?", re.I)


class Unreachable(Exception):
    """No answer from Cloudflare's API (no network, a filter, a time-out)."""


def base():
    return (os.environ.get("SP_CF_API") or API).rstrip("/")


def call(token, method, path, body=None, query=None, timeout=25):
    """(HTTP status, the answer as JSON (or None)) of one request; raises Unreachable without an answer."""
    url = base() + path + ("?" + urllib.parse.urlencode(query) if query else "")
    data = None if body is None else json.dumps(body).encode("utf-8")
    h = {"Authorization": f"Bearer {token}", "Accept": "application/json", "User-Agent": "selfprivacy-cf-api"}
    if data is not None:
        h["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, method=method, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            st, text = r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        st, text = e.code, e.read().decode("utf-8", "replace")
    except (urllib.error.URLError, OSError) as e:
        raise Unreachable(str(getattr(e, "reason", e)) or type(e).__name__)
    try:
        return st, json.loads(text)
    except ValueError:
        return st, None


def ok(st, j):
    return 200 <= st < 300 and isinstance(j, dict) and j.get("success") is not False


def why(st, j):
    """Cloudflare's own words for a refusal (its errors' code and message), cut short — never our request."""
    errs = (j or {}).get("errors") or [] if isinstance(j, dict) else []
    said = "; ".join(f"{e.get('code')}: {str(e.get('message'))[:120]}" for e in errs[:2] if isinstance(e, dict))
    return f"HTTP {st}" + (f" — {said}" if said else "")


def result(j):
    return (j or {}).get("result") if isinstance(j, dict) else None


def slug(domain):
    return re.sub(r"[^a-z0-9-]", "", domain.lower().rstrip(".").replace(".", "-"))


def tunnel_name(domain, now):
    return f"{PREFIX}-{slug(domain)}-{now:%Y%m%d-%H%M}"


def is_ours(name, domain):
    """A tunnel an install of dash made for this domain (selfprivacy-<domain>, with or without its date)."""
    return bool(re.fullmatch(re.escape(f"{PREFIX}-{slug(domain)}") + r"(-\d{8}-\d{4})?", name or ""))


def short(tid):
    return (tid or "")[:8] + "…"


def token_link(domain=None):
    """req 211: Cloudflare's token form with the three permissions already chosen, as Cloudflare's docs build it (the JSON compact,
    URL-encoded whole), the token named for the domain."""
    keys = urllib.parse.quote(json.dumps(TOKEN_KEYS, separators=(",", ":")), safe="")
    name = urllib.parse.quote("SelfPrivacy " + (domain.lower().rstrip(".") if domain else "server"), safe="")
    return f"{TOKEN_FORM}&permissionGroupKeys={keys}&name={name}"


def make_token(domain, what="Make one", then="then run the same line again and paste the new token (cfat_…)."):
    """The lines that say how to make the token (req 211): the filled-in form on a line of its own (a terminal makes it a link),
    and the one choice left on it. dash prints them above its question too (`link --how`)."""
    return [f"{what} in Cloudflare's form — the three permissions are already chosen there (log in first if it asks):",
            f"  {token_link(domain)}",
            f"There: the policy with DNS · Edit and Zone · Read ▸ scope Specified Domains ▸ {domain} ▸ Review token ▸ Create token;",
            then,
            "(Does the form say it could not add a permission? Add Cloudflare Tunnel · Edit under Entire Account yourself.)"]


def _when(iso):
    try:
        return datetime.datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
    except ValueError:
        return None


# ── the look ──────────────────────────────────────────────────────────────────────────────────────────────────────────────
def verify(token, domain=None):
    """{"token": "ok" | "refused" | "inactive", "kind": "user" | "account", "expires": ISO or None, "status"}. A user's token is
    verified at /user/tokens/verify, an account's (cfat_…) only at /accounts/<id>/tokens/verify (Cloudflare's docs). Its account
    is the one /accounts lists, or (req 211: the form's account token may not be allowed to list accounts — it has only the three
    permissions) the one the domain's zone names."""
    st, j = call(token, "GET", "/user/tokens/verify")
    r = result(j)
    if ok(st, j) and isinstance(r, dict):
        return {"token": "ok" if r.get("status") == "active" else "inactive", "kind": "user", "expires": r.get("expires_on"), "status": r.get("status")}
    st2, j2 = call(token, "GET", "/accounts", query={"per_page": 50})
    aids = [(acc or {}).get("id") for acc in ((result(j2) or []) if ok(st2, j2) else [])]
    if domain:
        z, _ = find_zone(token, domain)
        aids.append(((z or {}).get("account") or {}).get("id"))
    for aid in dict.fromkeys(aids):
        if not aid or not re.fullmatch(r"[0-9a-f]{32}", aid):
            continue
        st3, j3 = call(token, "GET", f"/accounts/{aid}/tokens/verify")
        r = result(j3)
        if ok(st3, j3) and isinstance(r, dict):
            return {"token": "ok" if r.get("status") == "active" else "inactive", "kind": "account", "expires": r.get("expires_on"), "status": r.get("status")}
    return {"token": "refused", "why": why(st, j)}


def find_zone(token, domain):
    """(zone, None) — the zone that holds the domain (the domain itself, or one it lies in) — or (None, why)."""
    labels = domain.lower().rstrip(".").split(".")
    last = None
    for i in range(0, max(1, len(labels) - 1)):
        name = ".".join(labels[i:])
        st, j = call(token, "GET", "/zones", query={"name": name, "per_page": 5})
        if not ok(st, j):
            return None, ("denied", why(st, j))
        hits = [z for z in result(j) or [] if (z.get("name") or "").lower() == name]
        if hits:
            return hits[0], None
        last = name
    return None, ("none", last)


def records_of(token, zone_id, fqdn):
    st, j = call(token, "GET", f"/zones/{zone_id}/dns_records", query={"name": fqdn, "per_page": 100})
    if not ok(st, j):
        return None, why(st, j)
    return [r for r in result(j) or [] if (r.get("name") or "").lower().rstrip(".") == fqdn], None


def look(token, domain, names=NAMES):
    """What the API says. {"token", "kind", "expires", "zone": {name, status, name_servers} | None, "zone_why", "names":
    {name: [records]}, "tunnels": [{id, name, live, conns, created, hosts: [hostnames of its routes] | None, ours}], …}"""
    domain = domain.lower().rstrip(".")
    f = dict(verify(token, domain), domain=domain, zone=None, names={}, tunnels=None)
    if f["token"] != "ok":
        return f
    z, bad = find_zone(token, domain)
    if not z:
        f["zone_why"] = bad
        return f
    f["zone"] = {"name": z.get("name"), "status": z.get("status"), "name_servers": z.get("name_servers") or [], "paused": z.get("paused")}
    f["_zone_id"], f["_account"] = z.get("id"), ((z.get("account") or {}).get("id"))
    for n in names:
        recs, w = records_of(token, f["_zone_id"], f"{n}.{domain}")
        if recs is None:
            f["records_why"] = w
            break
        f["names"][n] = [{"id": r.get("id"), "type": r.get("type"), "content": r.get("content"), "proxied": r.get("proxied"),
                          "comment": r.get("comment")} for r in recs]
    acc = f["_account"]
    if not acc:
        f["tunnels_why"] = "the domain's account was not given with it"
        return f
    st, j = call(token, "GET", f"/accounts/{acc}/cfd_tunnel", query={"is_deleted": "false", "per_page": 1000})
    if not ok(st, j):
        f["tunnels_why"] = why(st, j)
        return f
    hosts_of_ours = {f"{n}.{domain}" for n in names}
    pointed = {m.group(1).lower() for recs in f["names"].values() for r in recs if r["type"] == "CNAME"
               for m in [TUNNEL_HOST.fullmatch(r.get("content") or "")] if m}
    tl = []
    for t in result(j) or []:
        if t.get("deleted_at") or (t.get("tun_type") not in (None, "cfd_tunnel")):
            continue
        tid = (t.get("id") or "").lower()
        conns = t.get("connections") or []
        hosts, rules = None, None
        if t.get("remote_config") or t.get("config_src") == "cloudflare":
            st, jc = call(token, "GET", f"/accounts/{acc}/cfd_tunnel/{tid}/configurations")
            if ok(st, jc):
                rules = (((result(jc) or {}).get("config") or {}).get("ingress")) or []
                hosts = [str(r.get("hostname")).lower() for r in rules if r.get("hostname")]
        tl.append({"id": tid, "name": t.get("name") or "", "live": bool(conns) or t.get("status") in ("healthy", "degraded"),
                   "conns": len({c.get("client_id") for c in conns if isinstance(c, dict)}), "created": (t.get("created_at") or "")[:16],
                   "remote": bool(t.get("remote_config") or t.get("config_src") == "cloudflare"), "hosts": hosts, "_rules": rules,
                   "ours": is_ours(t.get("name"), domain), "pointed": tid in pointed,
                   "routes_ours": bool(hosts and hosts_of_ours & set(hosts))})
    f["tunnels"] = tl
    f["pointed"] = sorted(pointed)
    return f


# ── what to do ────────────────────────────────────────────────────────────────────────────────────────────────────────────
def want_rules(domain, names=NAMES):
    return [{"hostname": f"{n}.{domain}", "service": SERVICE, "originRequest": {"noTLSVerify": True}} for n in names]


def _norm(rules):
    """A tunnel's routes as what matters for them (Cloudflare may hand back defaults the PUT did not send)."""
    return [(str(r.get("hostname") or "").lower(), r.get("path") or "", r.get("service") or "",
             bool((r.get("originRequest") or {}).get("noTLSVerify"))) for r in rules or []]


def merged_ingress(rules, domain, names=NAMES):
    """The tunnel's routes with the server's five set: ours first, any route of yours for another name kept (in its order),
    the last rule without a hostname (Cloudflare's catch-all) last."""
    ours = {f"{n}.{domain}" for n in names}
    keep = [r for r in (rules or []) if r.get("hostname") and str(r["hostname"]).lower() not in ours]
    return want_rules(domain, names) + keep + [{"service": CATCH_ALL}]


def without_ours(rules, domain, names=NAMES):
    ours = {f"{n}.{domain}" for n in names}
    keep = [r for r in (rules or []) if not (r.get("hostname") and str(r["hostname"]).lower() in ours)]
    return keep if any(not r.get("hostname") for r in keep) else keep + [{"service": CATCH_ALL}]


def plan(f, fresh, names=NAMES):
    """From the look: {"target": a tunnel to keep (or None = make one), "old": [(tunnel, "delete" | "unroute")], "records":
    {name: [records to delete first]}, "asks": [what needs your yes]}."""
    d = f["domain"]
    ts = f["tunnels"] or []
    ours_hosts = {f"{n}.{d}" for n in names}
    target = None
    if not fresh:
        api = [TUNNEL_HOST.fullmatch(r.get("content") or "") for r in f["names"].get("api") or [] if r["type"] == "CNAME"]
        tid = api[0].group(1).lower() if api and api[0] else None
        target = next((t for t in ts if t["id"] == tid and t["remote"]), None)
        if not target:
            mine = sorted((t for t in ts if t["ours"] and t["remote"]), key=lambda t: t["created"])
            target = mine[-1] if mine else None
    old, asks = [], []
    for t in ts:
        if target and t["id"] == target["id"]:
            continue
        if not (t["ours"] or t["pointed"] or t["routes_ours"]):
            continue
        others = [h for h in (t["hosts"] or []) if h not in ours_hosts]
        if not fresh and not t["pointed"]:
            continue          # the step alone: an earlier install's tunnel that no name points at any more is left alone (a note)
        if t["hosts"] is None and not t["ours"]:
            act = "unpoint"   # a tunnel whose routes are not Cloudflare's to show (made with a file on its server): only the names leave it
        elif others or not fresh:
            act = "unroute"
        else:
            act = "delete"
        old.append((t, act))
        if t["live"]:
            asks.append(f"tunnel {t['name']} ({short(t['id'])}): a server is connected to it right now — "
                        + ("it is deleted, and that server loses its way in" if act == "delete" else
                           "the server's names leave it, and that server loses them"))
        elif act == "delete" and not t["ours"]:
            asks.append(f"tunnel {t['name']} ({short(t['id'])}): not made by dash (by hand?), no server connected — it is deleted")
    rec_del = {}
    for n in names:
        gone = []
        for r in f["names"].get(n) or []:
            m = TUNNEL_HOST.fullmatch(r.get("content") or "") if r["type"] == "CNAME" else None
            if m:
                continue      # a CNAME to a tunnel: changed in place to the server's tunnel
            gone.append(r)
            asks.append(f"record {n}.{d}  {r['type']} {r.get('content') or ''}".rstrip() + " — not the tunnel's: deleted"
                        + (" (made by dash)" if (r.get("comment") or "") == COMMENT else ""))
        if gone:
            rec_del[n] = gone
    return {"target": target, "old": old, "records": rec_del, "asks": asks}


def _ask_yes(question):
    """SP_CF_REPLACE_OLD=yes|no answers without a terminal; else the terminal; else no."""
    given = (os.environ.get("SP_CF_REPLACE_OLD") or "").lower()
    if given in ("yes", "no"):
        runlog.say(f"{question}{given} (SP_CF_REPLACE_OLD)")
        return given == "yes"
    if not sys.stdin.isatty():
        runlog.say(f"{question}— no terminal to answer on: no")
        return False
    a = input(question).strip()
    runlog.keep(f"{question}{a}")
    return a.lower() in ("y", "yes", "j", "ja")


def setup(token, domain, fresh=False, names=NAMES, confirm=None, now=None):
    """The look, then the clicks. [{level: ok | set | bad | note, text, fix: [lines]}] — `set` = changed now. `confirm(question)`
    answers the one question (default: the terminal); `now` stands in for the clock in the test."""
    confirm = confirm or _ask_yes
    now = now or datetime.datetime.now(datetime.timezone.utc)
    out = []

    def add(level, text, *fix, sh=None):
        """sh (req 216): what the screen shows in an install line; the text is the log's"""
        out.append({"level": level, "text": text, "fix": list(fix), **({"short": sh} if sh else {})})

    domain = domain.lower().rstrip(".")
    f = look(token, domain, names)
    new_token = make_token(domain)
    if f["token"] == "refused":
        add("bad", "Cloudflare does not accept this API token (mistyped, cut off, run out, or deleted)", *new_token)
        return out
    if f["token"] == "inactive":
        add("bad", f"Cloudflare knows this API token, but it is {f.get('status')} (no longer usable)", *new_token)
        return out
    exp = _when(f.get("expires")) if f.get("expires") else None
    until = f" (valid until {exp:%Y-%m-%d %H:%M} UTC)" if exp else " (no end date)"
    add("ok", "Cloudflare accepts the API token" + until
        + " — it can change your domain's DNS and tunnels, so it stays on this computer, in this run's memory",
        sh="Cloudflare accepts the API token" + until)
    z = f.get("zone")
    if not z:
        kind, w = f.get("zone_why") or ("none", domain)
        if kind == "denied":
            add("bad", f"the token may not list your domains at Cloudflare ({w}): it needs Zone · Read for {domain}",
                *make_token(domain, "Make a new one"))
        else:
            add("bad", f"{domain} is not among the domains this token may see at Cloudflare",
                f"Is {domain} in your Cloudflare account?  If not: add it ({ADD_SITE_PAGE}), or buy it there.",
                f"If it is: the token may not see it — it needs {domain} with Zone · Read and DNS · Edit (a policy for domains, not "
                "for the account).", *make_token(domain, "Make a new one"))
        return out
    zn = z["name"]
    if zn != domain:
        add("bad", f"{domain} lies inside your domain {zn} at Cloudflare: its names (api.{domain}, …) are two levels below {zn}, and "
                   "Cloudflare's free certificate covers only one",
            f"Install with --domain {zn}, or add {domain} to Cloudflare as a domain of its own.")
        return out
    if z["status"] != "active":
        if z["status"] == "pending":
            add("bad", f"Cloudflare has not activated {zn} yet: it is still \"Pending Nameserver Update\" there",
                f"At your registrar, {zn}'s nameservers must be Cloudflare's two: " + (", ".join(z["name_servers"]) or "see the Overview page")
                + " — the look above says whether the registry has them already.",
                f"Then Cloudflare activates it by itself (within a day), or at once: the domain's Overview page  {OVERVIEW_PAGE}  ▸ the button that checks the nameservers.")
        else:
            add("bad", f"{zn} is \"{z['status']}\" at Cloudflare, not active", f"Look at the domain's Overview page:  {OVERVIEW_PAGE}")
        return out
    add("ok", f"{zn} is active at Cloudflare" + (" (but paused: Cloudflare only answers its DNS)" if z.get("paused") else ""))
    if z.get("paused"):
        out[-1]["level"] = "bad"
        out[-1]["fix"] = [f"Resume it: the domain's Overview page  {OVERVIEW_PAGE}  ▸ Advanced actions ▸ Resume Cloudflare"]
        return out
    if f.get("records_why"):
        add("bad", f"the token may not read {zn}'s DNS records ({f['records_why']}): it needs DNS · Edit for {zn}",
            *make_token(domain, "Make a new one"))
        return out
    if f.get("tunnels") is None:
        add("bad", f"the token may not see your account's tunnels ({f.get('tunnels_why')}): it needs Cloudflare Tunnel · Edit",
            *make_token(domain, "Make a new one"))
        return out
    p = plan(f, fresh, names)
    for t in f["tunnels"]:
        if not fresh and (t["ours"] or t["routes_ours"]) and not t["pointed"] and not (p["target"] and t["id"] == p["target"]["id"]):
            add("note", f"tunnel {t['name']} ({short(t['id'])}) of an earlier install: no name points at it any more — left as it is"
                + (" (a server is connected to it)" if t["live"] else ""))
    if p["asks"]:
        runlog.say(f"\n   For the server's tunnel and its six names, this would change in your Cloudflare account:")
        for a in p["asks"]:
            runlog.say(f"     · {a}")
        if not confirm("   ▸ go ahead? [y/N] "):
            add("bad", "nothing changed at Cloudflare: you said no to the change" + ("s" if len(p["asks"]) > 1 else "") + " above",
                "Run the same line again and answer y — or put it right yourself:  " + TUNNELS_PAGE + "  ·  " + RECORDS_PAGE)
            return out
    acc, zid = f["_account"], f["_zone_id"]
    # 1. the server's tunnel
    t = p["target"]
    if t:
        add("ok", f"the server's tunnel: {t['name']} ({short(t['id'])}), kept — its token stays the one the server has")
        rules = t["_rules"] or []
    else:
        name = tunnel_name(domain, now)
        st, j = call(token, "POST", f"/accounts/{acc}/cfd_tunnel", {"name": name, "config_src": "cloudflare"})
        r = result(j) if ok(st, j) else None
        if not (isinstance(r, dict) and re.fullmatch(r"[0-9a-f-]{36}", str(r.get("id") or "").lower())):
            add("bad", f"Cloudflare made no tunnel ({why(st, j)})", f"Look at  {TUNNELS_PAGE}  — then run the same line again.")
            return out
        t = {"id": r["id"].lower(), "name": name}
        rules = []
        add("set", f"tunnel {name} ({short(t['id'])}) made for the server" + (" — a new one for this install: an earlier install's token no longer works" if fresh else ""),
            sh=f"tunnel {name} ({short(t['id'])}) made for the server")
    # 2. its six routes
    want = merged_ingress(rules, domain, names)
    if _norm(rules) != _norm(want):
        st, j = call(token, "PUT", f"/accounts/{acc}/cfd_tunnel/{t['id']}/configurations", {"config": {"ingress": want}})
        if not ok(st, j):
            add("bad", f"the tunnel's routes could not be set ({why(st, j)})", f"Look at  {TUNNELS_PAGE}  ▸ the tunnel ▸ Routes — then run the same line again.")
            return out
        kept = len(want) - len(names) - 1
        mine = f" ({kept} route{'s' if kept != 1 else ''} of yours for other names kept)" if kept else ""
        add("set", f"the tunnel's routes: {', '.join(names)} → {SERVICE}, certificate verification off" + mine,
            sh=f"the tunnel's routes: {', '.join(names)} → {SERVICE}" + mine)
    else:
        add("ok", f"the tunnel's routes: {', '.join(names)} → {SERVICE}, certificate verification off",
            sh=f"the tunnel's routes: {', '.join(names)} → {SERVICE}")
    # 3. the six records
    target_host = f"{t['id']}.cfargotunnel.com"
    made, moved, same = [], [], []
    for n in names:
        fqdn = f"{n}.{domain}"
        for r in p["records"].get(n) or []:
            st, j = call(token, "DELETE", f"/zones/{zid}/dns_records/{r['id']}")
            if not ok(st, j) and st != 404:
                add("bad", f"the record {fqdn} {r['type']} could not be deleted ({why(st, j)})", f"Delete it:  {RECORDS_PAGE}  — then run the same line again.")
                return out
        cn = [r for r in f["names"].get(n) or [] if r["type"] == "CNAME" and TUNNEL_HOST.fullmatch(r.get("content") or "")]
        body = {"type": "CNAME", "name": fqdn, "content": target_host, "proxied": True, "ttl": 1, "comment": COMMENT}
        if cn and (cn[0]["content"] or "").lower().rstrip(".") == target_host and cn[0].get("proxied"):
            same.append(n)
            continue
        if cn:
            st, j = call(token, "PATCH", f"/zones/{zid}/dns_records/{cn[0]['id']}", body)
            (moved if ok(st, j) else []).append(n)
        else:
            st, j = call(token, "POST", f"/zones/{zid}/dns_records", body)
            (made if ok(st, j) else []).append(n)
        if not ok(st, j):
            add("bad", f"the record {fqdn} could not be {'changed' if cn else 'made'} ({why(st, j)})",
                f"Look at  {RECORDS_PAGE}  — then run the same line again.")
            return out
    gone = sorted(n for n in p["records"])
    if made or moved or gone:
        what = "the DNS records: " + "; ".join(x for x in (
            f"{', '.join(made)} made" if made else "", f"{', '.join(moved)} pointed at this tunnel" if moved else "",
            f"in the way and deleted: {', '.join(gone)}'s record{'s' if len(gone) != 1 else ''}" if gone else "") if x)
        add("set", what + " — CNAME → the tunnel, Proxied", sh=what)
    if same:
        add("ok", f"the DNS records of {', '.join(same)}: CNAME → this tunnel, Proxied")
    # 4. earlier installs' tunnels
    for ot, act in p["old"]:
        if act == "delete":
            if ot["live"]:   # a new secret first: its server's token stops working, so it cannot connect again before the delete
                call(token, "PATCH", f"/accounts/{acc}/cfd_tunnel/{ot['id']}", {"tunnel_secret": base64.b64encode(os.urandom(32)).decode()})
                call(token, "DELETE", f"/accounts/{acc}/cfd_tunnel/{ot['id']}/connections")
            st, j = call(token, "DELETE", f"/accounts/{acc}/cfd_tunnel/{ot['id']}")
            if ok(st, j) or st == 404:
                what = f"tunnel {ot['name']} ({short(ot['id'])}) " + ("of an earlier install" if ot["ours"] else "(not made by dash)") + " deleted"
                add("set", what + (" — its server was cut off" if ot["live"] else ""), sh=what)
            else:
                add("note", f"tunnel {ot['name']} ({short(ot['id'])}) could not be deleted ({why(st, j)}) — no name points at it any more; "
                            f"delete it yourself when you like:  {TUNNELS_PAGE}")
        elif act == "unroute" and ot["_rules"] is not None:
            rest = without_ours(ot["_rules"], domain, names)
            if rest != ot["_rules"]:
                st, j = call(token, "PUT", f"/accounts/{acc}/cfd_tunnel/{ot['id']}/configurations", {"config": {"ingress": rest}})
                add("set" if ok(st, j) else "note", f"tunnel {ot['name']} ({short(ot['id'])}): the server's names taken out of its routes"
                    + ("" if ok(st, j) else f" — not done ({why(st, j)}); no name points at it, so it does no harm")
                    + (" (its routes for your other names kept)" if len(rest) > 1 else ""))
        else:
            add("note", f"tunnel {ot['name']} ({short(ot['id'])}): the names point at the server's tunnel now; this one is left as it is")
    return out


def verdict(findings):
    return 1 if any(x["level"] == "bad" for x in findings) else 0


def render(findings, domain, color=False, out=None, brief=None):
    """`brief` (req 216; default: when dash gave a run log): under dash's own Cloudflare heading, one short line per point; a
    point to put right shows whole, with what to do."""
    brief = runlog.brief() if brief is None else brief
    c = {"ok": "\033[32m", "set": "\033[1;32m", "bad": "\033[1;31m", "note": "\033[90m", "b": "\033[1;36m", "0": "\033[0m"} if color else {}
    mark = {"ok": "✓", "set": "✓", "bad": "✗", "note": "·"}
    say = lambda t: runlog.say(t, out)
    title = f"\n{c.get('b', '')}== Cloudflare: {domain}'s tunnel and names, set up through its API =={c.get('0', '')}"
    (runlog.keep if brief else say)(title)   # (in an install line dash has headed this part, above its question)
    for x in findings:
        whole = not brief or x["level"] == "bad"
        say(f"   {c.get(x['level'], '')}{mark[x['level']]} {x['text'] if whole else x.get('short') or x['text']}{c.get('0', '')}")
        if not whole and x.get("short"):
            runlog.keep(f"     (in full: {x['text']})")
        for line in x["fix"]:
            say(f"       {line}")
    v, n, s = verdict(findings), sum(x["level"] == "bad" for x in findings), sum(x["level"] == "set" for x in findings)
    if v:
        say(f"   {c.get('bad', '')}{n} point{'s' if n != 1 else ''} to put right.{c.get('0', '')}")
    else:
        say(f"   {c.get('ok', '')}{'✓ ' if brief else ''}Cloudflare is ready for the server" + (f" ({s} thing{'s' if s != 1 else ''} set just now)." if s else ".")
            + c.get("0", ""))
    return v


def tunnel_token(token, domain, names=NAMES):
    """(the token of the tunnel all the names point at, None) or (None, why)."""
    domain = domain.lower().rstrip(".")
    z, bad = find_zone(token, domain)
    if not z or z.get("name") != domain:
        return None, f"{domain} is not a domain this token sees at Cloudflare"
    ids = set()
    for n in names:
        recs, w = records_of(token, z["id"], f"{n}.{domain}")
        if recs is None:
            return None, f"the records of {n}.{domain} could not be read ({w})"
        m = [TUNNEL_HOST.fullmatch(r.get("content") or "") for r in recs if r.get("type") == "CNAME"]
        if not m or not m[0]:
            return None, f"{n}.{domain} does not point at a tunnel"
        ids.add(m[0].group(1).lower())
    if len(ids) != 1:
        return None, f"the names point at {len(ids)} different tunnels"
    acc = (z.get("account") or {}).get("id")
    st, j = call(token, "GET", f"/accounts/{acc}/cfd_tunnel/{ids.pop()}/token")
    r = result(j) if ok(st, j) else None
    if not isinstance(r, str) or not r.startswith("eyJ"):
        return None, f"Cloudflare gave no tunnel token ({why(st, j)})"
    return r, None


def main(argv=None):
    ap = argparse.ArgumentParser(description="The Cloudflare clicks made through Cloudflare's API (req 206).")
    sub = ap.add_subparsers(dest="what", required=True)
    for name in ("look", "setup", "token", "link"):
        p = sub.add_parser(name)
        p.add_argument("--domain", required=True)
        p.add_argument("--names", default=",".join(NAMES))
        if name not in ("token", "link"):
            p.add_argument("--fresh", action="store_true", help="an install: a new tunnel for the server")
        if name == "link":
            p.add_argument("--how", action="store_true", help="the lines dash prints above its question, the link among them")
        if name == "look":
            p.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    names = [n for n in a.names.split(",") if n]
    if a.what == "link":   # (req 211: before there is a token)
        d = a.domain.lower().rstrip(".")
        print("\n".join(make_token(d, "No token yet? Make it", "copy it (shown once) and paste it below (cfat_…).")) if a.how else token_link(d))
        return 0
    token = (os.environ.get("CF_API_TOKEN") or "").strip()
    if not token or any(ch.isspace() for ch in token):
        print("cf_api: CF_API_TOKEN holds no API token — it is given in the environment, never on a command line", file=sys.stderr)
        return 1
    color = os.environ.get("SP_COLOR") == "1" or (os.environ.get("SP_COLOR") != "0" and not os.environ.get("NO_COLOR") and sys.stdout.isatty())
    try:
        if a.what == "look":
            f = look(token, a.domain, names)
            if f.get("tunnels") is not None:
                p = plan(f, a.fresh, names)
                f["plan"] = {"keep": (p["target"] or {}).get("name"), "old": [(t["name"], act) for t, act in p["old"]], "asks": p["asks"]}
            for k in [k for k in f if k.startswith("_")]:
                f.pop(k)
            for t in f.get("tunnels") or []:
                t.pop("_rules", None)
            for recs in f.get("names", {}).values():
                for r in recs:
                    r.pop("id", None)
            print(json.dumps(f, indent=1) if a.json else "\n".join(f"{k}: {v}" for k, v in f.items()))
            return 0 if f["token"] == "ok" else 1
        if a.what == "setup":
            return render(setup(token, a.domain, fresh=a.fresh, names=names), a.domain.lower().rstrip("."), color=color)
        tok, w = tunnel_token(token, a.domain, names)
        if not tok:
            print(f"cf_api: {w}", file=sys.stderr)
            return 1
        print(tok)
        return 0
    except Unreachable as e:
        print(f"\ncf_api: Cloudflare's API ({base()}) does not answer from here ({e}) — nothing more was changed. "
              "Is this computer online? Then run the same line again.", file=sys.stderr)
        return 3


if __name__ == "__main__":
    sys.exit(main())
