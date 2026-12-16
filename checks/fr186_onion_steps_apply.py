"""FR186 — the Tor-only story (captions_proposal2.md, the user's text): the `.onion` route told in steps, for the USB stick (the install
line `… --domain selfprivacy.box --reach onion`: Tor as the only way in — no account, no domain, no company). Run from dev-dashboard
LAST, after the eight step scripts (CLAUDE.md):
    python3 checks/fr186_onion_steps_apply.py docs/diagrams/setup-map.json
    python3 checks/fr186_onion_steps_apply.py --check docs/diagrams/setup-map.json   # writes nothing; exit 1 when the file is not what this writes
Re-runnable: it replaces what it wrote before (the steps on0…on4, the onion view's share line, the Scenario toggle's words for .onion).
The steps' commands come from checks/onion_step_cmds.py (catalog.json, the way the matrix builds its cells)."""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from keep_layout import put, same_story   # an editor change to an item survives a re-run
from onion_step_cmds import step_cmds

ON = {"method": ["usb"], "reach": ["onion"]}   # the onion route has no Scenario (it reads n/a there): the first install only, from a stick
STICK = "The stick is \"reformatted\" after the installation to prevent your secrets from leaking if you forget about the usb."
SHARE = "You invite someone to co-edit a document with you, live, in your own cloud, with a simple link."   # (true over Tor: Nextcloud has its own onion)
INSTALL = ["you", "server", "router", "e_cable", "e_usb", "e_wifi", "e_scable", "torinfo"]
TOR = ["inet", "tor", "tn1", "tn2", "tn3", "tn4", "e_tor_up", "e_tor_h1", "e_tor_h2", "e_tor_run", "e_m1", "e_m2", "e_m3", "v6block8"]
DOWN = ["e_tor_run", "e_tor_h2", "e_tor_h1", "e_tor_up"]   # the internet → three relays → your server (each line run backwards)


def build(d):
    CMDS = step_cmds()
    # the line your friend gets the link over, in the onion view (as the Tailscale one, e_share: from your computer's top, over
    # everything, down beside the phone and in from its right) — a line of its own, so the other routes' scripts keep theirs
    put(d["edges"], {"id": "e_shareon", "from": "you", "to": "friend", "kind": "plain", "role": "info", "dir": "to", "cost": "free",
                     "label": "you send your friend the link", "_H": True, "so": -275, "ss": -41, "eo": -510.5, "es": 78, "ef": 0, "showWhen": ON})
    sc = next(t for t in d["meta"]["toggles"] if t["id"] == "scenario")
    sc.setdefault("naWhy", {}).setdefault("reach", {})["onion"] = (
        "Not available: only the first install is told for the Tor-only route so far (Install › USB stick) — its reinstall and restore "
        "stories are not drawn yet.")
    T = {"domain": "abc…xyz.onion"}
    steps = [
        {"id": "on0", "showWhen": ON, "label": "install", "title": "One line, nothing beforehand", "show": INSTALL, "texts": T,
         "cmdWhen": CMDS["on0"],
         "caption": "Start CLI installation on your computer with the command below. No account, no domain, no company, no nothing! "
                    "Just you and the Tor network. " + STICK,
         "visual": "The CLI plays on your computer's screen; your KeePass vault slides out of it and waits at the laptop's lower-left "
                   "corner. The install light rides the stick to the server, which is built out of it; the stick burns.",
         "play": [{"appear": "you", "foot": True}, {"get": "vault", "from": "you", "screen": True}, {"put": "vault", "beside": "you"},
                  {"get": "light"}, {"run": ["e_cable", "e_usb"]}, {"hammer": 3, "at": "server"}, {"wait": 0.6}]},
        {"id": "on1", "showWhen": ON, "label": "onion", "title": "The server makes its onion address", "show": TOR,
         "caption": "Your server makes its own onion address (a name made from its own key, so nobody can take it) and announces it in "
                    "the Tor network.",
         "visual": "Your server takes its new onion address up its tunnel into the Tor network: announced ✓. No DNS phonebook: an "
                   "onion address is found inside Tor.",
         "play": [{"get": "domain", "from": "server"}, {"run": "e_tor_up"}, {"pop": "onion address announced ✓"},
                  {"run": "e_tor_up", "back": True}, {"put": "domain", "in": "server", "copy": True}, {"wait": 0.4}]},
        {"id": "on2", "showWhen": ON, "label": "backup", "title": "The CLI keeps the server's keys in KeePass", "show": [],
         "caption": "The CLI reaches your server through Tor and locks the keys to it in your KeePass vault.",
         "visual": "A keyring with the server's keys (its onion address among them) rides home into the vault at your computer's "
                   "corner. Hover over the vault: what it holds; a click: the whole list.",
         "play": [{"get": "keyring", "from": "server"}, {"run": ["e_cable", "e_usb"], "back": True}, {"put": "keyring", "in": "vault"}, {"wait": 0.6}]},
        {"id": "on3", "showWhen": ON, "label": "share", "title": "Send your friend the link", "show": ["friend", "e_shareon"],
         "caption": SHARE,
         "visual": "The link travels along the dotted line to your friend's phone; your friend comes out of it and takes it.",
         "play": [{"get": "domain"}, {"run": "e_shareon"}, {"who": "jazz", "appear": "friend"}, {"give": "domain", "to": "jazz"},
                  {"run": "e_shareon", "back": True}, {"wait": 0.4}]},
        {"id": "on4", "showWhen": ON, "label": "friend", "title": "A friend opens the link with Tor", "show": ["e_friend"], "visitors": True,
         "cmdWhen": CMDS["on4"],
         "caption": "Your friend opens the link in Tor Browser (on a phone: Orbot) and gets access. (The connection goes through several "
                    "Tor relays to your SelfPrivacy server (and back); nobody on the way learns where your server is (unless you(r "
                    "server) leak(s) data).)",
         "visual": "Your friend goes over the internet into the Tor network, hops from relay to relay down the tunnel to your server, "
                   "and comes back the same way with the movie.",
         "play": [{"who": "jazz", "run": "e_friend"}] + [{"who": "jazz", "run": e, "back": True} for e in DOWN]
                 + [{"who": "jazz", "put": "answer", "in": "server"}, {"who": "jazz", "show": "jitsi", "at": "server"}, {"who": "jazz", "get": "jitsi", "from": "server"}]
                 + [{"who": "jazz", "run": e} for e in reversed(DOWN)]
                 + [{"who": "jazz", "run": "e_friend", "back": True}, {"who": "jazz", "show": "jitsi", "at": "friend"}, {"wait": 1.5}]},
    ]
    d["steps"] = [s for s in d["steps"] if s["id"] not in {x["id"] for x in steps}] + steps
    return [s["id"] for s in steps]


if __name__ == "__main__":
    check = "--check" in sys.argv
    p = [a for a in sys.argv[1:] if a != "--check"][0]
    before = open(p).read()
    d = json.loads(before)
    ids = build(d)
    if check:
        if same_story(json.loads(before), d, lambda i: i in ids):
            print(f"Onion story aligned — {os.path.relpath(p)} holds what this script writes.")
            sys.exit(0)
        print(f"Onion story drifted — re-run: python3 checks/fr186_onion_steps_apply.py {os.path.relpath(p)}")
        sys.exit(1)
    json.dump(d, open(p, "w"), indent=2, ensure_ascii=False, sort_keys=True)
    open(p, "a").write("\n")
    print("Onion steps written:", ids)
