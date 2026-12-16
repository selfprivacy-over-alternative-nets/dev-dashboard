"""FR124 — the Tailscale view told in steps (docs/diagrams/network_explanations.md "Steps and components").
Writes d["steps"] into the diagram. Run from dev-dashboard: python3 checks/fr124_steps_apply.py docs/diagrams/setup-map.json
FR164: the steps that run something carry their dash commands (checks/ts_step_cmds.py, from catalog.json the way the matrix builds its
cells): python3 checks/ts_step_cmds.py --check docs/diagrams/setup-map.json says whether the file's are current."""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); from keep_layout import put   # an editor change to an item survives a re-run
from ts_step_cmds import step_cmds
CMDS = step_cmds()   # FR164: {step id: cmdWhen}

p = sys.argv[1]
d = json.load(open(p))
TS = {"reach": ["tailscale"], "scenario": ["first"]}   # FR139: the first install is one of three scenarios (then run fr139_scenarios_apply.py)
# e4 (the user's you <-> Tailscale line) ran off the drawing: route it down from the laptop, along the bottom under the
# router, and up into Tailscale (FR79 offsets, so the line still follows the boxes if they move)
E = {e["id"]: e for e in d["edges"]}
# FR130: the line your friend gets the link over — from the top of your computer, over everything, down beside the phone and in from
# its right (box views; the VM views, where your computer is a box around the server, have their own copy)
SHARE = {"kind": "plain", "role": "info", "dir": "to", "cost": "free", "label": "you send your friend the link", "from": "you", "to": "friend",
         "_H": True, "eo": -510.5, "es": 100, "ef": 0}
for eid, extra in (("e_share", {"so": -275, "ss": -41, "showWhen": {"method": ["cable", "wifi", "usb"], "reach": ["tailscale"]}}),
                   ("e_sharevm", {"so": -322.5, "ss": -60, "showWhen": {"method": ["vm"], "reach": ["tailscale"]}})):
    put(d["edges"], {"id": eid, **SHARE, **extra})
if "e4" in E and E["e4"].get("so") != 648 and "bp" in E["e4"]:   # (the one-time re-route of FR124; a later editor change to e4 is kept)
    for k in ("bp", "ss", "es", "sf", "ef", "ah", "path"):
        E["e4"].pop(k, None)
    E["e4"].update(so=648, mo=382, eo=21)
if "e4" in E:
    E["e4"]["showWhen"] = {"method": ["cable", "wifi", "usb"], "reach": ["tailscale"]}   # every box view (in the VM view it would cut through the tslife note)
d["steps"] = [
    {"id": "tscli", "showWhen": TS, "label": "cli", "title": "Start the install line",
     "show": ["you", "tswarn"],   # FR160: the plan's limits are in the picture from the first step on
     # FR177 (next_steps4.md): the CLI plays on your computer's screen from here to the end; first thing, it makes your KeePass
     # database (req 216) — the vault it spits out, parked left of your computer, that every key of this install ends up in
     # (req 220) — and it tells you what to make at Tailscale and where (req 202)
     # FR184 (captions_proposal.md, the user's text): the explanation; the command is the install line (FR164 moved here from ts1)
     "caption": "Start CLI installation on your computer with the command below.", "cmdWhen": CMDS["tscli"],
     "visual": "The CLI plays on your computer's screen from here to the end. First it makes your KeePass vault: the vault slides "
               "out of the screen and waits at the laptop's lower-left corner for every key of this install.",
     "play": [{"appear": "you", "foot": True}, {"get": "vault", "from": "you", "screen": True}, {"put": "vault", "beside": "you"}, {"wait": 0.6}]},
    {"id": "ts0", "showWhen": TS, "label": "account", "title": "Make a Tailscale account",
     "show": ["inet", "relayTS", "e_ts_run", "e4"],
     "howto": "ts-account-key",   # FR166: where to click at Tailscale, by hand — docs/howto/howto.json (dated, versioned; the newest shows; FR171: the caption's small picture, large on hover)
     # req 202: the only things done by hand at Tailscale — the account, and an API access token; dash sets up the rest with it
     "caption": "You make a Tailscale account and get an [API access token](https://console.tailscale.com/admin/settings/keys).",
     "visual": "You go to Tailscale along your line: the account ✓, and you come back with your API key (the API access token).",
     "texts": {"token": "API key"},   # verify item 23 (captions_proposal.md, tskeep): the key YOU make is the API key — the token item, named so in this story
     "play": [{"run": "e4"}, {"pop": "account ✓"}, {"get": "token"}, {"run": "e4", "back": True}, {"wait": 0.8}]},
    {"id": "ts1", "showWhen": TS, "label": "install", "title": "Install, then register at Tailscale",
     "show": ["server", "router", "e_cable", "e_usb", "e_wifi", "e_scable", "e_ts_up", "torinfo"],   # FR184: Tor's box (Tor On) from the install on
     # FR164 / req 198: what the command does before anything is written — it looks at Tailscale, then asks for the token;
     # req 202: with the token it sets the tailnet up and makes the server's one-time auth key itself
     "caption": "The USB stick installs your SelfPrivacy server, which joins Tailscale with a one-time join key. Tailscale notes your "
                "server's IP address and creates a sub-domain name for it. The stick is \"reformatted\" after the installation to prevent your secrets from leaking if you forget about the usb.",
     "visual": "Your API key sinks into the CLI, which makes the one-time join key with it. The install light rides the stick to the server, "
               "which is built out of it; the stick burns, and the join key comes out of the built server. At Tailscale's ledge a copy of "
               "the IP address goes on the shelf; the join key opens safe A and goes into the fire; the tunnel key from A opens safe B: one "
               "copy of the name goes on the shelf, one comes home.",
     # FR173 (changed by FR177: no rolled-up CLI — nothing may cover a screen): the API key sinks into the CLI playing on
     # your computer's screen (which plays on); the install light is laid onto the USB stick (where the stick installs); at
     # the server the light comes off the stick, the server is built out of it — and the key comes back out of the built server
     "play": [{"put": "token", "in": "you", "sink": "screen"}, {"get": "light"}, {"load": True},
              {"run": ["e_cable", "e_usb"]}, {"unload": True}, {"hammer": 3, "at": "server"},
              {"get": "key", "from": "server"}, {"get": "ip"}, {"run": "e_ts_up"},
              # FR128 / FR129 / FR132: at Tailscale — a ledge with the fire bowl, two safes and a shelf with two boards; first a
              # copy of the IP goes on the shelf's bottom board (Mario keeps the IP); the join key opens safe A and is thrown into
              # the fire; the tunnel key from A opens safe B (two copies of the domain): one copy goes on the shelf's top board, the
              # other comes along; back at the server the IP goes back in
              {"scene": {"A": "idkey", "B": ["domain", "domain"]}},
              {"walk": "S"}, {"put": "ip", "in": "S.bottom", "copy": True},
              {"walk": "A"}, {"put": "key", "in": "A.lock"}, {"open": "A"}, {"fire": True},
              {"take": "key", "from": "A.lock"}, {"throw": "key", "in": "F"}, {"take": "idkey", "from": "A"}, {"close": "A"},
              {"walk": "B"}, {"put": "idkey", "in": "B.lock"}, {"open": "B"}, {"take": "domain", "from": "B"},
              {"walk": "S"}, {"put": "domain", "in": "S.top"},
              {"walk": "B"}, {"take": "domain", "from": "B"}, {"take": "idkey", "from": "B.lock"}, {"close": "B"},
              {"walk": "O"}, {"run": "e_ts_up", "back": True}, {"put": "ip", "in": "server"}, {"wait": 1}]},
    {"id": "ts2", "showWhen": TS, "label": "phonebook", "title": "Tailscale writes the name in its phonebook",
     "show": ["tsbook", "e3"],
     "caption": "Tailscale updates the DNS phonebook so people can find you through their relay, which tunnels visitors to your "
                "SelfPrivacy server.",
     "visual": "Tailscale's helper comes out of its cloud, takes the name and the IP address off the shelf, climbs to the DNS phonebook "
               "and writes the entry.",
     # FR129 / FR132: Yoshi comes out of the Tailscale cloud, takes the domain and the IP off the shelf, climbs to the
     # phonebook and writes the entry; the scene from step 1 fades once Yoshi is down again
     "play": [{"who": "yoshi", "appear": "relayTS"}, {"who": "yoshi", "walk": "S"},
              {"who": "yoshi", "take": "domain", "from": "S.top"}, {"who": "yoshi", "take": "ip", "from": "S.bottom"},
              {"who": "yoshi", "walk": "O"}, {"scene": False}, {"who": "yoshi", "run": "e3"}, {"who": "yoshi", "write": "tsbook"},
              {"who": "yoshi", "run": "e3", "back": True}, {"who": "yoshi", "vanish": True}]},
    {"id": "tskeep", "showWhen": TS, "label": "backup", "title": "The CLI keeps the server's keys in KeePass",
     "show": ["tslife"],   # FR184: how the address stays the same — with this step (it was in no step's list)
     "caption": "Tailscale stores the lock belonging to your tunnel key, along with your IP address and sub-domain name, so they can "
                "always verify which SelfPrivacy server is yours, even after a restart. The CLI locks the keys to your new server in "
                "your KeePass vault.",
     "visual": "The tunnel key goes back into the server, which keeps it. A keyring with the server's keys (the app's API token, the "
               "onion address, the install's SSH key) rides home into the vault at your computer's corner. Hover over the vault: what "
               "it holds; a click: the whole list.",
     # FR177 / req 216 + 220: the tunnel key goes into the server; the keyring (its API token, its onion address, the install's
     # SSH key) comes out of the built server, rides home and is locked into the parked vault
     "play": [{"put": "idkey", "in": "server"}, {"get": "keyring", "from": "server"},
              {"run": ["e_cable", "e_usb"], "back": True}, {"put": "keyring", "in": "vault"}, {"wait": 0.6}]},
    {"id": "tsshare", "showWhen": TS, "label": "share", "title": "Send your friend the link",
     "show": ["friend", "e_share", "e_sharevm"],
     # FR184: not the [SHARE] sentence — over Funnel only the app reaches the server (one name), not your cloud
     "caption": "You send your friend the link.",
     "visual": "The link travels along the dotted line to your friend's phone; your friend comes out of it and takes it.",
     # FR130: the line from your computer to the friend's phone; Mario carries the address over, Jazz (your friend) comes out of the
     # phone and takes it, and Mario goes home (FR148: all in this step, so the friend's step starts with your friend on the way)
     "play": [{"run": ["e_share", "e_sharevm"]}, {"who": "jazz", "appear": "friend"}, {"give": "domain", "to": "jazz"}, {"run": ["e_share", "e_sharevm"], "back": True}, {"wait": 0.4}]},
    {"id": "ts3", "showWhen": TS, "label": "friend", "title": "A friend opens the link",
     "show": ["friend", "e_friend", "e_ts_friend"], "visitors": True, "cmdWhen": CMDS["ts3"],   # FR126: someone comes in at the router's gates
     "caption": "Your friend opens the link and gets access. (The connection goes via the DNS phonebook to Tailscale to your "
                "SelfPrivacy server (and back).)",
     "visual": "Your friend looks the name up in the DNS phonebook, goes over the internet to Tailscale's relay and down the tunnel "
               "to your server, and comes back with the movie, which then plays on the phone.",
     # FR136: Jazz (who got the address from Mario in the share step, FR148) goes over the internet to the book, which opens: the name
     # goes in, the ip on Yoshi's line comes out; back over the internet, via Tailscale down the tunnel to your server, where the
     # call (Jitsi Meet) shows up; Jazz takes a copy back through the tunnels to the phone, where it shows up too
     "play": [{"who": "jazz", "run": "e_friend"}, {"who": "jazz", "run": "e_ts_friend", "back": True}, {"who": "jazz", "lookup": "tsbook"},
              {"who": "jazz", "run": "e_ts_friend"}, {"who": "jazz", "run": "e_ts_run", "back": True}, {"who": "jazz", "run": "e_ts_up", "back": True},
              {"who": "jazz", "put": "answer", "in": "server"}, {"who": "jazz", "show": "jitsi", "at": "server"},
              {"who": "jazz", "get": "jitsi", "from": "server"},
              {"who": "jazz", "run": "e_ts_up"}, {"who": "jazz", "run": "e_ts_run"}, {"who": "jazz", "run": "e_friend", "back": True},
              {"who": "jazz", "show": "jitsi", "at": "friend"}, {"wait": 1.5}]},
]
json.dump(d, open(p, "w"), indent=2, ensure_ascii=False, sort_keys=True)
open(p, "a").write("\n")
print("steps:", len(d["steps"]))
