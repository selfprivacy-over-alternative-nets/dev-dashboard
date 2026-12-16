"""FR145–FR146 — the Cloudflare stories: a Cloudflare Tunnel with a bought domain (FR145) and the free quick tunnel (FR146), each told in
the three scenarios. Run from dev-dashboard AFTER fr124_steps_apply.py, fr139_scenarios_apply.py and fr141_ipv6_steps_apply.py:
    python3 checks/fr145_cloudflare_steps_apply.py docs/diagrams/setup-map.json
Re-runnable: it replaces what it wrote before (the steps whose id starts with "cf" or "tc", the Cloudflare views' share line).
FR163: the steps that run something carry their dash commands (checks/cf_step_cmds.py, from catalog.json the way the matrix builds its cells):
    python3 checks/fr145_cloudflare_steps_apply.py --check docs/diagrams/setup-map.json   # writes nothing; exit 1 when a step's commands drifted from the catalog"""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); from keep_layout import put   # an editor change to an item survives a re-run
from cf_step_cmds import step_cmds

CHECK = "--check" in sys.argv
p = [a for a in sys.argv[1:] if a != "--check"][0]
d = json.load(open(p))
CMDS = step_cmds(json.load(open(os.path.join(os.path.dirname(HERE), "catalog.json"))))   # FR163: {step id: cmdWhen}
if CHECK:   # the diagram's Cloudflare steps carry exactly the commands catalog.json gives (the rest of the story is the script's own business)
    have = {s["id"]: s.get("cmdWhen") for s in d["steps"] if s["id"].startswith(("cf", "tc"))}
    off = [sid for sid in sorted(set(have) | set(CMDS)) if have.get(sid) != CMDS.get(sid)]
    if off:
        print(f"Cloudflare step commands ≠ catalog — {', '.join(off)} — re-run: python3 checks/fr145_cloudflare_steps_apply.py {os.path.relpath(p)}")
        sys.exit(1)
    print(f"Cloudflare step commands aligned — {len(CMDS)} steps in {os.path.relpath(p)} carry what catalog.json gives.")
    sys.exit(0)
SC = ["first", "reinstall", "restore"]
# the Scenario toggle is offered in the Cloudflare views too — a Cloudflare view's key ends in ;scenario=first (FR113 hideIn)
tg = next(t for t in d["meta"]["toggles"] if t["id"] == "scenario")
tg["optionsWhen"]["reach"]["cloudflare"] = SC
for o in d["nodes"] + d["edges"]:
    if o.get("hideIn"):
        o["hideIn"] = [k + ";scenario=first" if "reach=cloudflare" in k and "scenario=" not in k else k for k in o["hideIn"]]
E = {e["id"]: e for e in d["edges"]}
N = {n["id"]: n for n in d["nodes"]}
# the backup device and its pipe (FR140) serve the Cloudflare restore views too (right of the book, left of the lookup line, as at Tailscale)
for oid in ("backupdev", "e_backup"):
    (N if oid in N else E)[oid]["showWhen"]["reach"] = ["tailscale", "cloudflare"]
E["e_sharevm"]["showWhen"]["reach"] = ["tailscale", "ipv6"]
# the Cloudflare box views' share line runs ABOVE the "Buy a domain" box (the Tailscale / IPv6 one would thread between that box and the token
# box and hide under your line to the registrar), from your computer's top, over everything, down beside the phone and in from its right
SHARE_E = {"from": "you", "to": "friend", "kind": "plain", "role": "info", "dir": "to", "cost": "free", "label": "you send your friend the link", "_H": True, "eo": -640.5, "es": 100, "ef": 0}
put(d["edges"], {"id": "e_sharecf", **SHARE_E, "so": -405, "ss": -10, "showWhen": {"method": ["cable", "wifi", "usb"], "reach": ["cloudflare"]}})
put(d["edges"], {"id": "e_sharevmcf", **SHARE_E, "so": -452.5, "ss": -60, "showWhen": {"method": ["vm"], "reach": ["cloudflare"]}})   # (the VM views: your computer is a box around the server)
# FR158: your line to Cloudflare the company (the account, the tunnel and its token — as e4 to Tailscale: down from your computer, along the
# bottom under the router, up into Cloudflare's cloud); the token-box line e_cf_you / e_cf_tok stay in the whole view only
put(d["edges"], {"id": "e4cf", "from": "you", "to": "relayCF", "kind": "plain", "role": "action", "dir": "both", "cost": "central", "label": "",
                 "so": 648, "mo": 382, "eo": 21, "showWhen": {"method": ["cable", "wifi", "usb"], "reach": ["cloudflare"], "name": ["buy"]}})
# FR160: what the free plan does and doesn't give this setup (Cloudflare's own pages, 2026-12-02) — in the picture from the first step on
# (FR184: the user's shorter text; left out: the nameservers move — cf0 says it —, a leaked token, HTTPS only)
# FR192: red ("paid") — the route needs a bought domain (€/yr)
put(d["nodes"], {"id": "cfwarn", "nodeType": "info", "color": "red", "cost": "paid", "x": 1295, "y": -150, "w": 310, "h": 262, "showWhen": {"reach": ["cloudflare"], "name": ["buy"]},
                 # FR184 (captions_proposal2.md, the user's text): numbered points, a bold first word — a warning card in the side pane (FR183)
                 "label": "Free Cloudflare Tunnel = at a company\n"
                          "1. **Domain** — you need to purchase a domain at a(nother) company (€/yr)\n"
                          "2. **Account** — a (free) Cloudflare account\n"
                          "3. **Privacy** — Cloudflare unlocks your traffic on the way: it can read everything that SelfPrivacy does not encrypt\n"
                          "4. **Size** — uploads up to 100 MB; a slow request stops after 2 minutes\n"
                          "5. **No video calls** — Jitsi's sound and video can't pass\n"
                          "6. **Movies** — Cloudflare may slow down a site that is mostly video or big files"})
NAME1, NAME2 = "pink-owl-sky.trycloudflare.com", "quiet-river-fog.trycloudflare.com"
STAMP_NEW = "Dec 2 03:00"   # FR161: tonight's copy, and what the backup device's vault already holds (oldest first)
ARCHIVE = {"at": "backupdev", "keep": 3, "snaps": ["Nov 29 03:00", "Nov 30 03:00", "Dec 1 03:00"]}
N["trybook"]["entryWhen"] = {"scenario": {s: f"https://{NAME2}\n→ Cloudflare's relay, like: 98.76.54.32" for s in ("reinstall", "restore")}}   # a restart = a new random name
INSTALL = ["server", "router", "e_cable", "e_usb", "e_wifi", "e_scable"]
TUN = ["relayCF", "e_cf_up", "inet", "e_cf_run"]   # Cloudflare, the tunnel to it, and its way on to the internet
HOME = [{"run": ["e_cable", "e_usb"], "back": True}]
SHARE = ["e_sharecf", "e_sharevmcf"]
READS = "Cloudflare ends the encryption here: it can read everything"
def jazz_call(book, lookup):   # FR136 / FR148: Jazz (who got the address from Mario in the share step) looks it up, goes to Cloudflare's relay (which reads the traffic) and down the tunnel to the server, and back with the call
    return [{"who": "jazz", "run": "e_friend"}, {"who": "jazz", "run": lookup, "back": True}, {"who": "jazz", "lookup": book},
            {"who": "jazz", "run": lookup}, {"who": "jazz", "run": "e_cf_run", "back": True}, {"who": "jazz", "pop": READS, "bad": True, "dur": 2},
            {"who": "jazz", "run": "e_cf_up", "back": True}, {"who": "jazz", "put": "answer", "in": "server"}, {"who": "jazz", "show": "jitsi", "at": "server"},
            {"who": "jazz", "get": "jitsi", "from": "server"}, {"who": "jazz", "run": "e_cf_up"}, {"who": "jazz", "run": "e_cf_run"},
            {"who": "jazz", "run": "e_friend", "back": True}, {"who": "jazz", "show": "jitsi", "at": "friend"}, {"wait": 1}]
def yoshi(book, line, handed):   # FR129: Cloudflare's helper comes out of the cloud, takes the name (from Mario, or its own) up the line and writes the book
    return [{"who": "yoshi", "appear": "relayCF"}] + ([{"give": "domain", "to": "yoshi"}] if handed else [{"who": "yoshi", "get": "domain"}]) + \
           [{"who": "yoshi", "run": line}, {"who": "yoshi", "write": book}, {"who": "yoshi", "run": line, "back": True}, {"who": "yoshi", "vanish": True}]
TOKEN_UP = [{"run": "e_cf_up"}, {"put": "key", "in": "relayCF"}]   # the connector dials out and shows the TUNNEL token ("key"): it identifies the tunnel
INSTALL_PLAY = lambda get, token: [{"get": "light"}] + get + [{"run": ["e_cable", "e_usb"]}, {"hammer": 3, "at": "server"}, {"put": "domain", "in": "server"}] + \
    ([{"put": "key", "in": "server", "copy": True}] if token else [])
# req 206: the clicks through Cloudflare's API — dash, on your computer, shows Cloudflare your API token, gets the tunnel, its routes and the six names
# made (Cloudflare's helper writes them in its phonebook) and brings the tunnel's token ("key") home; the API token never leaves your computer for the server
API_CLICKS = lambda say: [{"get": "token", "from": "you"}, {"run": "e4cf"}, {"pop": "API token ✓ — dash makes the clicks", "dur": 1.2}, {"pop": say, "dur": 1.6}]
KEY_HOME = [{"get": "key", "from": "relayCF"}, {"run": "e4cf", "back": True}]
steps = []
W = lambda nm, s: {"reach": ["cloudflare"], "name": [nm], "scenario": [s]}
def S(nm, s, i, sid=None, **k):   # (sid: a step id of its own — FR185's cfkeep / tckeep, slotted between two numbered steps)
    steps.append({"id": sid or f"{'cf' if nm == 'buy' else 'tc'}{s}{i}", "showWhen": W(nm, {"": "first", "r": "reinstall", "s": "restore"}[s]), **k})
KEEP_PLAY = [{"get": "keyring", "from": "server"}, {"run": ["e_cable", "e_usb"], "back": True}, {"put": "keyring", "in": "vault"}, {"wait": 0.6}]   # FR185: as tskeep (FR177)
KEEP_VISUAL = "A keyring with the server's keys rides home into the vault at your computer's corner. Hover over the vault: what it holds; a click: the whole list."
SHARE_VISUAL = "The link travels along the dotted line to your friend's phone; your friend comes out of it and takes it."
# ---------------- a bought domain + a Cloudflare Tunnel (FR145) ----------------
T_BUY = {"domain": "yourdomain.org", "token": "API token", "key": "tunnel key"}   # req 206: the token you make is the API token; the tunnel's is dash's (verify item 23: "tunnel key", as cf2 / cf3 say)
S("buy", "", 0, label="domain", title="Buy a domain, point it to Cloudflare", show=["you", "buy", "e8", "cfbook", "e_cf_move", "cfwarn"], texts=T_BUY,
  # FR184 (captions_proposal.md, the user's text): the explanation; what the figures do is the step's visual
  caption="You buy a domain at a registrar and point your registrar to Cloudflare and store Cloudflare's two nameservers in the registrar "
          "(processing takes up to a day).",
  visual="You go to the registrar (a company): bought ✓. Then the nameservers move to Cloudflare, and your domain gets its entry in "
         "Cloudflare's DNS phonebook.",
  play=[{"run": "e8"}, {"pop": "bought ✓ (€/yr)"}, {"run": "e_cf_move"}, {"pop": "nameservers → Cloudflare ✓"}, {"get": "domain"},
        {"put": "domain", "in": "cfbook", "copy": True}, {"run": "e_cf_move", "back": True}, {"run": "e8", "back": True}, {"wait": 0.6}])
S("buy", "", 1, label="token", title="Make one API token, keep it", show=["relayCF", "inet", "e_cf_run", "e4cf"],
  howto="cf-api-token",   # FR162 / req 206 / req 211 (the form's link): the one thing made by hand at Cloudflare — docs/howto/howto.json (dated, versioned; the newest shows)
  caption="You make ONE API token that the software uses to set up Cloudflare for you.",
  visual="At Cloudflare's ledge safe A holds the API token: you take a copy, lock it in your KeePass vault and park the vault at your "
         "computer's lower-left corner. The small picture shows where to click.",
  # FR158: at Cloudflare — the ledge: safe A holds the API token (two copies: Cloudflare keeps a record of it), the shelf your domain;
  # Mario opens A, takes a copy, locks it in the KeePass vault and goes home with the vault; no fire: nothing is used up
  play=[{"run": "e4cf"}, {"pop": "account ✓"}, {"scene": {"A": ["token", "token"], "S.top": "domain"}}, {"walk": "A"}, {"pop": "API token made ✓", "at": "A"},
        {"open": "A"}, {"take": "token", "from": "A"}, {"close": "A"}, {"get": "vault"}, {"open": "vault"}, {"put": "token", "in": "vault"}, {"close": "vault"},
        {"walk": "O"}, {"scene": False}, {"run": "e4cf", "back": True}, {"put": "vault", "beside": "you"}, {"wait": 0.6}])   # FR185: parked, as FR177's
S("buy", "", 2, label="clicks", title="One line: dash makes the tunnel and the names", show=["e1"], cmdWhen=CMDS["cf2"],
  caption="The API token is used to build the tunnel from your SelfPrivacy server to Cloudflare.",
  visual="The CLI shows Cloudflare your API token along your line: Cloudflare makes the tunnel and its six routes (api, auth, cloud, git, "
         "matrix, meet), and its helper writes the six names in Cloudflare's DNS phonebook. The tunnel key comes home with you.",
  play=API_CLICKS("tunnel + 6 routes ✓ — api · auth · cloud · git · matrix · meet") + [{"get": "domain"}] + yoshi("cfbook", "e1", True) + KEY_HOME + [{"wait": 0.4}])
S("buy", "", 3, label="install", title="The same line installs; the tunnel dials out", show=INSTALL + TUN + ["torinfo"],   # FR184: Tor's box (Tor On) from the install on
  caption="The CLI puts your domain name and the tunnel key (not your API token) on the USB stick, which installs your SelfPrivacy server. "
          "The server then opens the tunnel to Cloudflare by itself. The stick is \"reformatted\" after the installation to prevent your secrets from leaking if you forget about the usb.",
  visual="The install light, the domain and the tunnel key ride the stick to the server, which is built out of them; the stick burns. "
         "The server shows the tunnel key at Cloudflare: tunnel connected (4 connections out).",
  play=INSTALL_PLAY([], True) + TOKEN_UP + [{"pop": "tunnel connected ✓ (4 connections out)"}, {"run": "e_cf_up", "back": True}, {"wait": 0.4}])
S("buy", "", None, sid="cfkeep", label="backup", title="The CLI keeps the server's keys in KeePass", show=[],   # FR185: as tskeep (the code does it on every USB line)
  caption="The CLI locks the keys to your new server in your KeePass vault, next to your Cloudflare API token.", visual=KEEP_VISUAL, play=KEEP_PLAY)
SHARE_PLAY = [{"get": "domain"}, {"run": SHARE}, {"who": "jazz", "appear": "friend"}, {"give": "domain", "to": "jazz"}, {"run": SHARE, "back": True}, {"wait": 0.4}]   # FR148: the hand-over and the way home (FR185: the keep step before it brought you home)
S("buy", "", 4, label="share", title="Send your friend the link", show=["friend"] + SHARE,
  caption="You invite someone to co-edit a document with you, live, in your own cloud, with a simple link.", visual=SHARE_VISUAL, play=SHARE_PLAY)
S("buy", "", 5, label="friend", title="A friend opens the link", show=["e_friend", "e_cf_net"], visitors=True,
  caption="Your friend opens the link and gets access. (The connection goes via the DNS phonebook to Cloudflare, which can read it, to your "
          "SelfPrivacy server (and back).)",
  visual="Your friend looks the name up in Cloudflare's DNS phonebook and goes to Cloudflare's relay, which reads everything that passes "
         "(the red note), then down the tunnel your server keeps open, and comes back with the movie.",
  play=jazz_call("cfbook", "e_cf_net"), cmdWhen=CMDS["cf5"])
S("buy", "r", 0, label="token", title="Your domain and the API token are still yours", show=["you", "cfwarn"], texts=T_BUY,
  stored=[{"id": "vault", "at": "you", "inside": ["token"]}],
  caption="You install again. Your domain stays in your Cloudflare account, and the API token comes out of KeePass on your computer "
          "(has it run out? Make a new one, as the first time: a minute).",
  play=[{"appear": "you", "foot": True}, {"pop": "same domain, same API token"}, {"get": "token", "from": "you"}, {"get": "domain"}, {"wait": 0.4}])
S("buy", "r", 1, label="install again", title="Install again: a new tunnel, the same addresses", show=INSTALL + TUN, cmdWhen=CMDS["cfr1"],
  caption="The same command. dash makes a NEW tunnel through the API and points the six names at it; the old tunnel is deleted, so its "
          "token (on an old stick, a lost server) no longer works — if the old server is still switched on, dash asks first. The addresses "
          "stay the same and old links keep working; the stick carries the new tunnel token to the server.",
  play=API_CLICKS("a new tunnel, the same six names ✓") + KEY_HOME + INSTALL_PLAY([], True) + TOKEN_UP
       + [{"pop": "the same addresses ✓"}, {"run": "e_cf_up", "back": True}, {"wait": 0.6}])
# FR161: a stamped copy of the server's state (a small laptop), with the KeePass vault of that moment (the token in it) on its screen, goes
# into the vault of the backup device, which keeps the last three and burns the oldest
S("buy", "s", 0, label="backup", title="Back up to your backup device", texts={**T_BUY, "snap": STAMP_NEW}, stored=[{"id": "vault", "at": "you", "inside": ["token"]}],
  show=["you"] + INSTALL + TUN + ["backupdev", "e_backup", "cfwarn"], archive=ARCHIVE,
  caption="Every night your server makes a stamped copy of its state, and your KeePass vault of that moment, with the API token, goes in with "
          "it. It goes through the tunnel and Cloudflare over the internet into the vault of your SelfPrivacy backup device, which keeps the last "
          "three: the oldest goes into the fire.",
  play=[{"appear": "you", "foot": True}, {"get": "vault", "from": "you"}, {"run": ["e_cable", "e_usb"]}, {"get": "snap", "from": "server"}, {"put": "vault", "in": "snap"},
        {"run": "e_cf_up"}, {"run": "e_cf_run"}, {"run": "e_backup", "back": True}, {"put": "snap", "in": "backupdev"}, {"wait": 1.4}])
S("buy", "s", 1, label="fire", title="Your server is lost", show=[],
  caption="Then disaster: your server burns down (or it is stolen, or it breaks). What it held is now only on your backup device.",
  play=[{"burn": "server"}, {"wait": 0.6}])
S("buy", "s", 2, label="restore", title="Restore from the backup: a new tunnel, the same addresses", show=[],
  caption="You install again from the backup device: the install light and a copy of the newest backup (Dec 2 03:00), with the KeePass vault "
          "inside, come back the same way. The server is built up again and gets its state back; the install line takes the API token from "
          "KeePass, makes a new tunnel with it and points the six names there: the same addresses, nothing to change.",
  play=[{"get": "light", "from": "backupdev"}, {"get": "snap", "from": "backupdev"},
        {"run": "e_backup"}, {"run": "e_cf_run", "back": True}, {"run": "e_cf_up", "back": True}, {"hammer": 3, "at": "server"},
        {"take": "vault", "from": "snap"}, {"put": "snap", "in": "server"}, {"open": "vault"}, {"take": "token", "from": "vault"}, {"close": "vault"}]
       + HOME + [{"run": "e4cf"}, {"pop": "API token ✓ — a new tunnel, the same six names", "dur": 1.6}] + KEY_HOME
       + [{"run": ["e_cable", "e_usb"]}, {"put": "key", "in": "server", "copy": True}] + TOKEN_UP
       + [{"pop": "the same addresses ✓"}, {"run": "e_cf_up", "back": True}, {"wait": 0.6}])
# ---------------- the free quick tunnel (FR146) ----------------
T1, T2 = {"domain": NAME1}, {"domain": NAME2}
S("trycf", "", 0, label="install", title="Install, with a placeholder name", show=["you", "trywarn", "torinfo"] + INSTALL, texts=T1,   # FR160: the quick tunnel's limits in the picture (FR184: Tor's too)
  cmdWhen=CMDS["tc0"],
  caption="Start CLI installation on your computer with the command below. No account and no domain needed: the USB stick installs your "
          "SelfPrivacy server. The stick is \"reformatted\" after the installation to prevent your secrets from leaking if you forget about the usb.",
  visual="The CLI plays on your computer's screen; your KeePass vault slides out of it and waits at the laptop's lower-left corner. The "
         "install light rides the stick to the server, which is built with the placeholder name selfprivacy.box; the stick burns.",
  play=[{"appear": "you", "foot": True}, {"get": "vault", "from": "you", "screen": True}, {"put": "vault", "beside": "you"},   # FR185: the vault, as FR177's
        {"get": "light"}, {"run": ["e_cable", "e_usb"]}, {"hammer": 3, "at": "server"}, {"pop": "placeholder name: selfprivacy.box", "dur": 1.4}, {"wait": 0.6}])
S("trycf", "", 1, label="tunnel", title="A quick tunnel, a random name", show=TUN,
  caption="Your server opens a quick tunnel to Cloudflare, which gives it a random sub-domain name (like pink-owl-sky.trycloudflare.com). "
          "The CLI shows it to you.",
  visual="Your server dials out to Cloudflare (quick tunnel ✓) and brings the random name home.",
  play=[{"run": "e_cf_up"}, {"pop": "quick tunnel ✓"}, {"get": "domain"}, {"run": "e_cf_up", "back": True}, {"put": "domain", "in": "server", "copy": True}, {"wait": 0.6}])
S("trycf", "", 2, label="phonebook", title="Cloudflare writes the random name", show=["trybook", "e2"],
  caption="Cloudflare writes that name in its DNS phonebook so people can find you through their relay, which tunnels visitors to your "
          "SelfPrivacy server.",
  visual="Cloudflare's helper comes out of its cloud and writes the random name in its DNS phonebook.",
  play=yoshi("trybook", "e2", False) + [{"wait": 0.4}])
S("trycf", "", None, sid="tckeep", label="backup", title="The CLI keeps the server's keys in KeePass", show=[],   # FR185: as tskeep
  caption="The CLI locks the keys to your new server in your KeePass vault.", visual=KEEP_VISUAL, play=KEEP_PLAY)
S("trycf", "", 3, label="share", title="Send your friend the link", show=["friend"] + SHARE,   # FR184: not the [SHARE] sentence — one name, the app's
  caption="You send your friend the link.", visual=SHARE_VISUAL, play=SHARE_PLAY)
S("trycf", "", 4, label="friend", title="A friend opens the link", show=["e_friend", "e_try_friend"], visitors=True,
  caption="Your friend opens the link and gets access. (The connection goes via the DNS phonebook to Cloudflare, which can read it, to your "
          "SelfPrivacy server (and back).)",
  visual="Your friend looks the name up in Cloudflare's DNS phonebook and goes to Cloudflare's relay, which reads everything that passes "
         "(the red note), then down the tunnel your server keeps open, and comes back with the movie.",
  play=jazz_call("trybook", "e_try_friend"), cmdWhen=CMDS["tc4"])
S("trycf", "r", 0, label="install again", title="Install again", show=["you", "trywarn"] + INSTALL, texts=T2, cmdWhen=CMDS["tcr0"],
  caption="You install again, with the same command and the placeholder name as before. A new quick tunnel means a new name, as with any restart.",
  play=[{"get": "light"}, {"run": ["e_cable", "e_usb"]}, {"hammer": 3, "at": "server"}, {"pop": "placeholder name again", "dur": 1.2}, {"wait": 0.6}])
S("trycf", "r", 1, label="tunnel", title="A new quick tunnel, a new name", show=TUN,
  caption="Cloudflare hands out a new random name, quiet-river-fog.trycloudflare.com. Your friends' old links stop working, and the app has "
          "to be pointed at the new name.",
  play=[{"run": "e_cf_up"}, {"pop": "a NEW random name — old links stop working", "bad": True, "dur": 1.8}, {"get": "domain"}, {"run": "e_cf_up", "back": True},
        {"put": "domain", "in": "server", "copy": True}, {"wait": 0.6}])
S("trycf", "r", 2, label="phonebook", title="Cloudflare writes the new name", show=["trybook", "e2"],
  caption="Cloudflare writes the new name in its phonebook; the old one is simply gone.", play=yoshi("trybook", "e2", False) + [{"wait": 0.4}])
S("trycf", "s", 0, label="backup", title="Back up to your backup device", texts={**T2, "snap": STAMP_NEW}, show=["you", "trywarn"] + INSTALL + TUN + ["backupdev", "e_backup"],
  archive=ARCHIVE,
  caption="Every night your server makes a stamped copy of its state. It goes through the quick tunnel and Cloudflare over the internet into the "
          "vault of your SelfPrivacy backup device, which keeps the last three: the oldest goes into the fire. (There is no token to keep: a quick "
          "tunnel has none.)",
  play=[{"appear": "you", "foot": True}, {"run": ["e_cable", "e_usb"]}, {"get": "snap", "from": "server"}, {"run": "e_cf_up"}, {"run": "e_cf_run"},
        {"run": "e_backup", "back": True}, {"put": "snap", "in": "backupdev"}, {"wait": 1.4}])
S("trycf", "s", 1, label="fire", title="Your server is lost", show=[],
  caption="Then disaster: your server burns down (or it is stolen, or it breaks). What it held is now only on your backup device.",
  play=[{"burn": "server"}, {"wait": 0.6}])
S("trycf", "s", 2, label="restore", title="Restore from the backup, a new name", show=[],
  caption="You install again from the backup device: the install light and a copy of the newest backup (Dec 2 03:00) come back the same way, "
          "the server is built up again and gets its state back. The new quick tunnel gets a new random name.",
  play=[{"get": "light", "from": "backupdev"}, {"get": "snap", "from": "backupdev"}, {"run": "e_backup"}, {"run": "e_cf_run", "back": True}, {"run": "e_cf_up", "back": True},
        {"hammer": 3, "at": "server"}, {"put": "snap", "in": "server"}, {"run": "e_cf_up"}, {"pop": "a NEW random name", "bad": True, "dur": 1.4}, {"get": "domain"},
        {"run": "e_cf_up", "back": True}, {"put": "domain", "in": "server", "copy": True}, {"wait": 0.6}])
S("trycf", "s", 3, label="phonebook", title="Cloudflare writes the new name", show=["trybook", "e2"],
  caption="Cloudflare writes the new name in its phonebook; your friends need the new link.", play=yoshi("trybook", "e2", False) + [{"wait": 0.4}])
d["steps"] = [s for s in d["steps"] if not s["id"].startswith(("cf", "tc"))] + steps
json.dump(d, open(p, "w"), indent=2, ensure_ascii=False, sort_keys=True)
open(p, "a").write("\n")
print("Cloudflare steps written:", [s["id"] for s in steps])
