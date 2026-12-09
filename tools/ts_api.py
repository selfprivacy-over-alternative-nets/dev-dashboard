#!/usr/bin/env python3
"""ts_api — your tailnet set up for the server through Tailscale's API (requirements.md req 202).

Asked 2026-12-09: "Yes just build the api so that it is configured automatically for tailscale from CLI."

What stays by hand: the Tailscale account (a browser — Tailscale has no sign-up API) and, once, an API access token for it
(console.tailscale.com/admin/settings/keys ▸ API access tokens ▸ Generate access token; it starts with tskey-api-). dash asks
that token hidden (or reads it from your KeePass database) and this tool does the rest with it, from this computer:
  look   reads: the token (accepted? allowed to change the tailnet's settings? until when?), MagicDNS, HTTPS certificates,
         Funnel in the policy file, and the machines named like the server
  setup  the look, then sets right what is not: MagicDNS on · HTTPS certificates on (your machine names go into the public
         certificate log, as every HTTPS certificate's do) · the policy file's line that lets your machines use Funnel (what
         the admin console's "Add Funnel to policy" adds; your own lines and comments are kept, and the change is made only
         if the file is still the one read) · and, before a fresh install, a machine left from an earlier install deleted —
         only once you say yes (else Tailscale would name the new server selfprivacy-1)
  mint   a ONE-TIME auth key for the server (pre-approved, valid KEY_HOURS hours), printed on stdout for dash, which hands it
         to the server over SSH — the token itself never leaves this computer
  drop   withdraws an auth key by its id (dash, at the end of the run: a key left unused is no key at all)

The token comes in the environment (TAILSCALE_API_TOKEN), never on a command line. Nothing printed holds the token, a key,
the tailnet's name or a machine's address: a machine is named by its first label (selfprivacy, selfprivacy-1).

  TAILSCALE_API_TOKEN=… python3 tools/ts_api.py look [--fresh] [--json]
  TAILSCALE_API_TOKEN=… python3 tools/ts_api.py setup [--fresh]
  TAILSCALE_API_TOKEN=… python3 tools/ts_api.py mint
  TAILSCALE_API_TOKEN=… python3 tools/ts_api.py drop <key id>

Exit: 0 everything is set (setup: after what it set right) · 1 something only you can put right (it says where and what) ·
3 Tailscale's API could not be reached from here (it says how far it got).
SP_TS_API points it at another address (the test's stand-in API); SP_TS_DELETE_OLD=yes|no answers the delete question
where there is no terminal to ask it on (automation, the test).
"""
import argparse, datetime, json, os, re, sys, urllib.error, urllib.request

API = "https://api.tailscale.com/api/v2"
MACHINE = "selfprivacy"                    # the name the server asks Tailscale for (tools/add-cloudflare.sh)
KEY_HOURS = 6                              # the server's one-time key: a stick install takes 20-50 minutes, plus your walk to the server
MIN_TOKEN_HOURS = 2                        # a token that runs out sooner cannot see a stick install through
# Tailscale's admin console, its pages as Tailscale's docs name them (read 2026-12-09). A change at the site is a change here.
KEYS_PAGE = "https://console.tailscale.com/admin/settings/keys"
MACHINES_PAGE = "https://console.tailscale.com/admin/machines"
DNS_PAGE = "https://console.tailscale.com/admin/dns"
ACLS_PAGE = "https://console.tailscale.com/admin/acls"
USERS_PAGE = "https://console.tailscale.com/admin/users"
FUNNEL_LINE = {"target": ["autogroup:member"], "attr": ["funnel"]}   # what "Add Funnel to policy" adds (kb/1223)
FUNNEL_NOTE = "// SelfPrivacy (req 202): your machines may use Funnel - the line the admin console's \"Add Funnel to policy\" adds"
TOKEN_RE = re.compile(r"tskey-api-([A-Za-z0-9]+)-[A-Za-z0-9]+")


class Unreachable(Exception):
    """No answer from Tailscale's API (no network, a filter, a time-out)."""


def base():
    return (os.environ.get("SP_TS_API") or API).rstrip("/")


def call(token, method, path, body=None, ctype="application/json", accept="application/json", headers=None, timeout=25):
    """(HTTP status, body text, headers with lower-case names) of one request to the API; raises Unreachable without an answer."""
    data = None if body is None else (body if isinstance(body, str) else json.dumps(body)).encode("utf-8")
    h = {"Authorization": f"Bearer {token}", "Accept": accept, "User-Agent": "selfprivacy-ts-api"}
    if data is not None:
        h["Content-Type"] = ctype
    h.update(headers or {})
    req = urllib.request.Request(base() + path, data=data, method=method, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read().decode("utf-8", "replace"), {k.lower(): v for k, v in r.headers.items()}
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace"), {k.lower(): v for k, v in (e.headers or {}).items()}
    except (urllib.error.URLError, OSError) as e:
        raise Unreachable(str(getattr(e, "reason", e)) or type(e).__name__)


def _json(text):
    try:
        return json.loads(text)
    except (TypeError, ValueError):
        return None


def _why(status, text):
    """Tailscale's own words for a refusal (its "message"), cut short — never our request."""
    j = _json(text)
    m = j.get("message") if isinstance(j, dict) else None
    return f"HTTP {status}" + (f": {str(m)[:160]}" if m else "")


def token_id(token):
    m = TOKEN_RE.fullmatch(token or "")
    return m.group(1) if m else None


def key_id(key):
    """The id of an auth key (tskey-auth-<id>-<secret>): what `drop` takes, and nothing secret."""
    m = re.fullmatch(r"tskey-auth-([A-Za-z0-9]+)-[A-Za-z0-9]+", key or "")
    return m.group(1) if m else None


# ── the policy file is HuJSON: JSON with comments and trailing commas. Read as JSON to judge it; changed as TEXT, so that
#    your own lines, their order and your comments stay as they are. ───────────────────────────────────────────────────────
def _pieces(text):
    """The text as (kind, start, end): 'str' (a whole string), 'comment', 'ws', or one character of anything else."""
    out, i, n = [], 0, len(text)
    while i < n:
        c = text[i]
        if c == '"':
            j = i + 1
            while j < n and text[j] != '"':
                j += 2 if text[j] == "\\" else 1
            out.append(("str", i, min(j + 1, n))); i = min(j + 1, n)
        elif text.startswith("//", i):
            j = text.find("\n", i); j = n if j < 0 else j
            out.append(("comment", i, j)); i = j
        elif text.startswith("/*", i):
            j = text.find("*/", i + 2); j = n if j < 0 else j + 2
            out.append(("comment", i, j)); i = j
        elif c.isspace():
            j = i
            while j < n and text[j].isspace():
                j += 1
            out.append(("ws", i, j)); i = j
        else:
            out.append(("char", i, i + 1)); i += 1
    return out


def hujson_to_json(text):
    """Standard JSON from a HuJSON text: comments out, a comma before ] or } out; strings untouched."""
    ps, out = _pieces(text), []
    for k, (kind, a, b) in enumerate(ps):
        if kind == "comment":
            continue
        if kind == "char" and text[a] == ",":
            nxt = next((p for p in ps[k + 1:] if p[0] not in ("ws", "comment")), None)
            if nxt and nxt[0] == "char" and text[nxt[1]] in "]}":
                continue
        out.append(text[a:b])
    return "".join(out)


def funnel_state(policy):
    """'on' — a nodeAttrs line gives funnel to every member's machines (autogroup:member, or *); 'narrow' — funnel is given,
    but only to some (a group, a tag, a user: you chose that, so it is not widened here); 'off' — not given at all."""
    lines = [x for x in (policy.get("nodeAttrs") or []) if isinstance(x, dict) and "funnel" in (x.get("attr") or [])]
    if any({"autogroup:member", "*"} & set(x.get("target") or []) for x in lines):
        return "on"
    return "narrow" if lines else "off"


def add_funnel(text):
    """The policy text with Funnel's line added — first in nodeAttrs, or a nodeAttrs of its own first in the file — or None
    when that cannot be done safely (the text is no policy we can read, or the result would differ in more than that line)."""
    try:
        before = json.loads(hujson_to_json(text))
    except ValueError:
        return None
    if not isinstance(before, dict):
        return None
    ps = [p for p in _pieces(text) if p[0] not in ("ws", "comment")]
    depth, top, at, new = 0, None, None, None
    for k, (kind, a, b) in enumerate(ps):
        ch = text[a] if kind == "char" else None   # (None, not "": "" is `in` every string)
        if ch is not None and ch in "{[":
            if depth == 0 and ch == "{" and top is None:
                top = b
            depth += 1
        elif ch is not None and ch in "]}":
            depth -= 1
        elif kind == "str" and depth == 1 and text[a:b] == '"nodeAttrs"' and k + 1 < len(ps) and text[ps[k + 1][1]] == ":":   # (the KEY)
            if k + 2 < len(ps) and ps[k + 2][0] == "char" and text[ps[k + 2][1]] == "[":
                at = ps[k + 2][2]
            break
    line = json.dumps(FUNNEL_LINE)
    if at is not None:
        new = text[:at] + f"\n\t\t{FUNNEL_NOTE}\n\t\t{line}," + text[at:]
    elif top is not None and "nodeAttrs" not in before:
        new = text[:top] + f"\n\t{FUNNEL_NOTE}\n\t\"nodeAttrs\": [{line}]," + text[top:]
    if new is None:
        return None
    want = dict(before, nodeAttrs=[dict(FUNNEL_LINE)] + list(before.get("nodeAttrs") or []))
    try:
        got = json.loads(hujson_to_json(new))
    except ValueError:
        return None
    return new if got == want else None


# ── the look ──────────────────────────────────────────────────────────────────────────────────────────────────────────────
def _label(dev):
    return ((dev.get("name") or "").split(".")[0] or dev.get("hostname") or "").lower()


def look(token, machine=MACHINE):
    """What the API says of the tailnet the token is for. {"token": "ok" | "refused" | "not-admin" | "error", …}; with "ok":
    https, magicdns (True/False/None = could not read), funnel ('on'/'narrow'/'off'/None), policy + etag (the text read),
    expires (ISO time or None), machines [{name, id, online, last}] named like the server."""
    f = {"token": None}
    st, text, _ = call(token, "GET", "/tailnet/-/settings")
    if st == 401:
        return dict(f, token="refused")
    if st == 403:
        return dict(f, token="not-admin")
    if st != 200:
        return dict(f, token="error", why=_why(st, text))
    f.update(token="ok", https=bool((_json(text) or {}).get("httpsEnabled")))
    kid = token_id(token)
    f["expires"] = None
    if kid:
        st, text, _ = call(token, "GET", f"/tailnet/-/keys/{kid}")
        if st == 200:
            f["expires"] = (_json(text) or {}).get("expires")
    st, text, _ = call(token, "GET", "/tailnet/-/dns/preferences")
    f["magicdns"] = (_json(text) or {}).get("magicDNS") if st == 200 else None
    st, text, hd = call(token, "GET", "/tailnet/-/acl", accept="application/hujson")
    f["policy"], f["etag"], f["funnel"] = None, None, None
    if st == 200:
        f["policy"], f["etag"] = text, hd.get("etag")
        try:
            f["funnel"] = funnel_state(json.loads(hujson_to_json(text)))
        except ValueError:
            f["policy_why"] = "the policy file could not be read as HuJSON"
    else:
        f["policy_why"] = _why(st, text)
    st, text, _ = call(token, "GET", "/tailnet/-/devices")
    like = re.compile(re.escape(machine) + r"(-\d+)?")
    f["machines"] = None
    if st == 200:
        devs = (_json(text) or {}).get("devices") or []
        f["machines"] = sorted(({"name": _label(d), "id": d.get("nodeId") or d.get("id"), "online": bool(d.get("connectedToControl")),
                                 "last": (d.get("lastSeen") or "")[:10]} for d in devs if like.fullmatch(_label(d))), key=lambda m: m["name"])
        f["count"] = len(devs)
    else:
        f["machines_why"] = _why(st, text)
    return f


def _expiry(iso):
    try:
        return datetime.datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
    except ValueError:
        return None


def _ask_yes(question):
    """SP_TS_DELETE_OLD=yes|no answers without a terminal; else the terminal; else no."""
    given = (os.environ.get("SP_TS_DELETE_OLD") or "").lower()
    if given in ("yes", "no"):
        print(f"{question}{given} (SP_TS_DELETE_OLD)")
        return given == "yes"
    if not sys.stdin.isatty():
        print(f"{question}— no terminal to answer on: no")
        return False
    return input(question).strip().lower() in ("y", "yes", "j", "ja")


def setup(token, fresh=False, machine=MACHINE, confirm=None, now=None):
    """The look, then what is not right set right. [{level: ok | set | bad | note, text, fix: [lines]}] — `set` = changed now.
    `confirm(question)` answers the delete question (default: the terminal); `now` stands in for the clock in the test."""
    confirm = confirm or _ask_yes
    now = now or datetime.datetime.now(datetime.timezone.utc)
    out = []

    def add(level, text, *fix):
        out.append({"level": level, "text": text, "fix": list(fix)})

    f = look(token, machine)
    if f["token"] == "refused":
        add("bad", "Tailscale does not accept this API access token (mistyped, run out, or revoked)",
            f"Make a new one:  {KEYS_PAGE}  ▸ API access tokens ▸ Generate access token — then run the same line again.")
        return out
    if f["token"] == "not-admin":
        add("bad", "this token's account may not change the tailnet's settings (it is no Owner or Admin of the tailnet)",
            f"Make the token as the tailnet's Owner or an Admin ({USERS_PAGE} says who is), or give this account that role.")
        return out
    if f["token"] != "ok":
        add("bad", f"Tailscale's API refused to show the tailnet's settings ({f.get('why')})", f"Look at {KEYS_PAGE}: is the token there, and still valid?")
        return out
    exp = _expiry(f.get("expires")) if f.get("expires") else None
    if exp and exp < now + datetime.timedelta(hours=MIN_TOKEN_HOURS):
        add("bad", f"the API access token runs out at {exp:%Y-%m-%d %H:%M} UTC — too soon to see an install through",
            f"Make a new one (1 day is enough):  {KEYS_PAGE}  ▸ API access tokens ▸ Generate access token")
        return out
    add("ok", "Tailscale accepts the API access token" + (f" (valid until {exp:%Y-%m-%d %H:%M} UTC)" if exp else "")
        + " — it can do what your account can, so it stays on this computer, in this run's memory")
    # MagicDNS first: Tailscale's HTTPS certificates are for MagicDNS names
    if f.get("magicdns") is True:
        add("ok", "MagicDNS is on")
    else:
        st, text, _ = call(token, "POST", "/tailnet/-/dns/preferences", {"magicDNS": True})
        if st == 200 and (_json(text) or {}).get("magicDNS") is True:
            add("set", "MagicDNS switched on")
        else:
            add("bad", f"MagicDNS could not be switched on ({_why(st, text)})", f"Switch it on:  {DNS_PAGE}  ▸ Enable MagicDNS")
    if f.get("https"):
        add("ok", "HTTPS certificates are on")
    else:
        st, text, _ = call(token, "PATCH", "/tailnet/-/settings", {"httpsEnabled": True})
        if st == 200 and (_json(text) or {}).get("httpsEnabled") is True:
            add("set", "HTTPS certificates switched on — the server's name (selfprivacy.<your tailnet>.ts.net) will be in the public "
                "certificate log, as every HTTPS certificate's name is")
        else:
            add("bad", f"HTTPS certificates could not be switched on ({_why(st, text)})",
                f"Switch them on:  {DNS_PAGE}  ▸ under HTTPS Certificates: Enable HTTPS")
    if f.get("funnel") == "on":
        add("ok", "Funnel is allowed for your machines (the policy file has its line)")
    elif f.get("funnel") == "narrow":
        add("bad", "your policy file gives Funnel only to some machines (a group, a tag or a user you chose) — not widened here",
            f"Give it to the server too:  {ACLS_PAGE}  ▸ in nodeAttrs, the funnel line's target: add autogroup:member (or the account the token is from)")
    elif f.get("funnel") == "off":
        new = add_funnel(f["policy"])
        if new is None:
            add("bad", "Funnel is not in your policy file, and the line could not be added safely to it",
                f"Add it:  {ACLS_PAGE}  ▸ the Funnel section ▸ Add Funnel to policy")
        else:
            hd = {"If-Match": f["etag"]} if f.get("etag") else {}
            st, text, _ = call(token, "POST", "/tailnet/-/acl", new, ctype="application/hujson", accept="application/hujson", headers=hd)
            try:
                ok = st == 200 and funnel_state(json.loads(hujson_to_json(text))) == "on"
            except ValueError:
                ok = False
            if ok:
                add("set", "Funnel allowed for your machines: its line added to your policy file (your own lines and comments are kept)")
            elif st == 412:
                add("bad", "your policy file changed while it was being read (someone saved it just now) — nothing was changed",
                    "Run the same line again.")
            else:
                add("bad", f"Funnel's line could not be added to your policy file ({_why(st, text)})",
                    f"Add it:  {ACLS_PAGE}  ▸ the Funnel section ▸ Add Funnel to policy")
    else:
        add("bad", f"your policy file could not be read ({f.get('policy_why')})", f"Look at it:  {ACLS_PAGE}")
    named = f.get("machines")

    def say(m):
        return m["name"] + (" (online now)" if m["online"] else f" (offline, last seen {m['last']})" if m["last"] else " (offline)")
    if named is None:
        add("bad", f"the tailnet's machines could not be listed ({f.get('machines_why')})", f"Look at them:  {MACHINES_PAGE}")
    elif named and fresh:
        print(f"\n   Your tailnet already holds {'a machine' if len(named) == 1 else str(len(named)) + ' machines'} named like the server: "
              + ", ".join(say(m) for m in named) + ".")
        print(f"   Left in, Tailscale would name the new server {machine}-1 (and the run would stop at its last step).")
        if any(m["online"] for m in named):
            print("   One of them is ONLINE: an earlier install that is still switched on — deleting it takes it off your tailnet.")
        if confirm(f"   ▸ delete {'it' if len(named) == 1 else 'them all'} from your tailnet now? [y/N] "):
            gone = []
            for m in named:
                st, text, _ = call(token, "DELETE", f"/device/{m['id']}")
                if st in (200, 204, 404):
                    gone.append(m["name"])
                else:
                    add("bad", f"{m['name']} could not be deleted ({_why(st, text)})", f"Delete it (its ⋯ menu ▸ Remove):  {MACHINES_PAGE}")
            if gone:
                add("set", f"deleted from your tailnet: {', '.join(gone)} — the name {machine} is free for the new server")
        else:
            add("bad", f"left in your tailnet: {', '.join(m['name'] for m in named)} — the new server would be named {machine}-1",
                f"Run the same line again and answer y, or delete {'it' if len(named) == 1 else 'them'} yourself:  {MACHINES_PAGE}")
    elif named:
        add("note", f"in your tailnet: {', '.join(say(m) for m in named)} — this server, if it joined before; the step says so")
    else:
        add("ok", f"no machine named {machine} among the {f.get('count', 0)} in your tailnet: the name is free")
    return out


def verdict(findings):
    return 1 if any(x["level"] == "bad" for x in findings) else 0


def render(findings, color=False, out=None):
    out = out or sys.stdout
    c = {"ok": "\033[32m", "set": "\033[1;32m", "bad": "\033[1;31m", "note": "\033[90m", "b": "\033[1;36m", "0": "\033[0m"} if color else {}
    mark = {"ok": "✓", "set": "✓", "bad": "✗", "note": "·"}
    print(f"\n{c.get('b', '')}== Tailscale: your tailnet, set up through its API =={c.get('0', '')}", file=out)
    for x in findings:
        print(f"   {c.get(x['level'], '')}{mark[x['level']]} {x['text']}{c.get('0', '')}", file=out)
        for line in x["fix"]:
            print(f"       {line}", file=out)
    v, n, s = verdict(findings), sum(x["level"] == "bad" for x in findings), sum(x["level"] == "set" for x in findings)
    if v:
        print(f"   {c.get('bad', '')}{n} point{'s' if n != 1 else ''} to put right.{c.get('0', '')}", file=out)
    else:
        print(f"   {c.get('ok', '')}your tailnet is ready for the server" + (f" ({s} thing{'s' if s != 1 else ''} set right just now)." if s else ".")
              + c.get("0", ""), file=out)
    return v


def mint(token):
    """A one-time, pre-approved auth key for the server, valid KEY_HOURS hours: (key, None) or (None, why)."""
    body = {"capabilities": {"devices": {"create": {"reusable": False, "ephemeral": False, "preauthorized": True}}},
            "expirySeconds": KEY_HOURS * 3600, "description": "selfprivacy server install"}
    st, text, _ = call(token, "POST", "/tailnet/-/keys", body)
    key = (_json(text) or {}).get("key") if st == 200 else None
    if not key or not key_id(key):
        return None, f"Tailscale made no auth key ({_why(st, text)})"
    return key, None


def drop(token, kid):
    """Withdraws the auth key with that id: (True, None), or (False, why). A key Tailscale no longer knows counts as gone."""
    if not re.fullmatch(r"[A-Za-z0-9]+", kid or ""):
        return False, "that is no key id"
    st, text, _ = call(token, "DELETE", f"/tailnet/-/keys/{kid}")
    return (True, None) if st in (200, 204, 404) else (False, _why(st, text))


def main(argv=None):
    ap = argparse.ArgumentParser(description="Your tailnet set up for the server through Tailscale's API (req 202).")
    sub = ap.add_subparsers(dest="what", required=True)
    for name in ("look", "setup"):
        p = sub.add_parser(name)
        p.add_argument("--fresh", action="store_true", help="before an install: the server is not in the tailnet yet")
        p.add_argument("--machine", default=MACHINE)
        if name == "look":
            p.add_argument("--json", action="store_true")
    sub.add_parser("mint")
    p = sub.add_parser("drop"); p.add_argument("id")
    a = ap.parse_args(argv)
    token = os.environ.get("TAILSCALE_API_TOKEN") or ""
    if not token_id(token):
        print("ts_api: TAILSCALE_API_TOKEN holds no API access token (tskey-api-…) — it is given in the environment, never on a command line",
              file=sys.stderr)
        return 1
    color = os.environ.get("SP_COLOR") == "1" or (os.environ.get("SP_COLOR") != "0" and not os.environ.get("NO_COLOR") and sys.stdout.isatty())
    try:
        if a.what == "look":
            f = look(token, a.machine)
            f.pop("policy", None); f.pop("etag", None)
            for m in f.get("machines") or []:
                m.pop("id", None)
            print(json.dumps(f, indent=1) if a.json else "\n".join(f"{k}: {v}" for k, v in f.items()))
            return 0 if f["token"] == "ok" else 1
        if a.what == "setup":
            return render(setup(token, fresh=a.fresh, machine=a.machine), color=color)
        if a.what == "mint":
            key, why = mint(token)
            if not key:
                print(f"ts_api: {why}", file=sys.stderr)
                return 1
            print(key)
            return 0
        ok, why = drop(token, a.id)
        if not ok:
            print(f"ts_api: the auth key {a.id} could not be withdrawn ({why}) — it runs out by itself within {KEY_HOURS} hours; "
                  f"or withdraw it at {KEYS_PAGE}", file=sys.stderr)
        return 0 if ok else 1
    except Unreachable as e:
        print(f"\nts_api: Tailscale's API ({base()}) does not answer from here ({e}) — nothing more was changed. "
              "Is this computer online? Then run the same line again.", file=sys.stderr)
        return 3


if __name__ == "__main__":
    sys.exit(main())
