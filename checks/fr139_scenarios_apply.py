"""FR139 / FR140 — the Tailscale story's two more scenarios: install again (the old machine is still at Tailscale) and restore
from a backup. Run from dev-dashboard AFTER fr124_steps_apply.py (which writes the first-install steps):
    python3 checks/fr139_scenarios_apply.py docs/diagrams/setup-map.json
Re-runnable: it replaces what it wrote before."""
import copy, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); from keep_layout import put   # an editor change to an item survives a re-run
from ts_step_cmds import step_cmds   # FR164: the install again shows the same dash line as the first install

p = sys.argv[1]
d = json.load(open(p))
SC = ["first", "reinstall", "restore"]
# the Scenario toggle — Tailscale views only; all three share one layout, so a box hidden in a view stays hidden in all three
tg = {"id": "scenario", "label": "Scenario", "default": "first",
      "options": [{"label": "First install", "value": "first"}, {"label": "Reinstall", "value": "reinstall"}, {"label": "Restore a backup", "value": "restore"}],
      "optionsWhen": {"reach": {"tailscale": SC}}, "sameLayout": [SC],
      # FR155: why the toggle reads "— n/a" (hover): the routes with no story per scenario
      "naWhy": {"reach": {"portfwd": "Not available: only the first install is told for the port-forward route so far — its reinstall and restore stories are not drawn yet.",
                          "onion": "Not available: only the first install is told for the .onion route so far (Install › USB stick) — its reinstall and restore "
                                   "stories are not drawn yet."}}}
_tgs = d["meta"]["toggles"]   # (FR153: replaced IN PLACE — a view's key lists the toggles in their order, so a re-run must not move this one behind a later toggle)
d["meta"]["toggles"] = [tg if t["id"] == "scenario" else t for t in _tgs] if any(t["id"] == "scenario" for t in _tgs) else _tgs + [tg]
# a Tailscale view's key now ends in ;scenario=first (FR113 hideIn)
for o in d["nodes"] + d["edges"]:
    if o.get("hideIn"):
        o["hideIn"] = [k + ";scenario=first" if "reach=tailscale" in k and "scenario=" not in k else k for k in o["hideIn"]]
when = lambda s: {"reach": ["tailscale"], "scenario": [s]}
# FR140: your SelfPrivacy backup device — a laptop above the internet (left of your friend's lookup line), on its own pipe; FR161: a big one, with
# a vault in it that keeps the last three stamped copies of the server's state and burns the oldest
put(d["nodes"], {"id": "backupdev", "label": "SelfPrivacy\nbackup device", "nodeType": "device", "icon": "laptop", "color": "green",
                 "x": 1000, "y": -95, "w": 190, "h": 226, "showWhen": when("restore")})
STAMP_NEW = "Dec 2 03:00"   # FR161: tonight's copy, and what the vault already holds (oldest first) — the stamps the story shows
ARCHIVE = {"at": "backupdev", "keep": 3, "snaps": ["Nov 29 03:00", "Nov 30 03:00", "Dec 1 03:00"]}
put(d["edges"], {"id": "e_backup", "from": "backupdev", "to": "inet", "kind": "pipe", "role": "tunnel", "color": "#8b949e", "label": "", "_H": True,   # out of its right side, into
                 "showWhen": when("restore")})   # the internet's left (clear of the label and of your friend's lookup line, which comes down into its top)
# the first install is one scenario of three
FIRST = ["tscli", "ts0", "ts1", "ts2", "tskeep", "tsshare", "ts3"]   # FR177: the story starts with the CLI
S = {s["id"]: s for s in d["steps"]}
for i in FIRST:
    S[i]["showWhen"] = when("first")
d["steps"] = [s for s in d["steps"] if not s["id"].startswith(("tsr", "tsb"))]
# FR139: install again — a new one-time key; at the closet the old machine's name and address go into the fire first, then
# the server registers as in the first install (the same name again); the helper writes the phonebook again
r1 = copy.deepcopy(S["ts1"]["play"])
k = next(i for i, a in enumerate(r1) if isinstance(a.get("scene"), dict))
r1[k] = {"scene": {**r1[k]["scene"], "S.top": "olddomain", "S.bottom": "oldip"}}
r1[k + 1:k + 1] = [{"walk": "S"}, {"fire": True}, {"take": "olddomain", "from": "S.top"}, {"throw": "olddomain", "in": "F"},
                   {"take": "oldip", "from": "S.bottom"}, {"throw": "oldip", "in": "F"}]
d["steps"] += [
    {"id": "tsr0", "showWhen": when("reinstall"), "label": "token", "title": "A token that is still valid",
     "show": ["you", "tswarn"] + copy.deepcopy(S["ts0"]["show"]),   # FR177: the first story starts with tscli (you, tswarn); this story's first step is tsr0, so they go here (FR160)
     "howto": "ts-api-token",   # FR166 / req 202: the token part of ts0's how-to
     "caption": "You install again. The first install used up the server's one-time key, but dash makes a new one itself: all it needs is "
                "an API access token that is still valid. If yours has run out, you make a new one at Tailscale.",
     "texts": {"token": "API key"},   # verify item 23: as ts0
     "play": [{"run": "e4"}, {"get": "token"}, {"pop": "token ✓"}, {"run": "e4", "back": True}, {"wait": 0.8}]},
    {"id": "tsr1", "showWhen": when("reinstall"), "label": "install again", "title": "Clean out the old machine, then register again",
     "show": copy.deepcopy(S["ts1"]["show"]), "cmdWhen": step_cmds()["tsr1"],
     # req 202: dash finds the old machine through the API and deletes it once you say yes
     "caption": "Tailscale still has your old machine: its name and its IP address are still in the closet. They go out first: dash finds the "
                "old machine and, once you say yes, deletes it through Tailscale's API. Otherwise the new server would get the name selfprivacy-1 "
                "and the run would stop at its last step. Then it registers as before and gets the same name back.",
     "play": r1},
    {"id": "tsr2", "showWhen": when("reinstall"), "label": "phonebook", "title": "Tailscale writes the name again", "show": copy.deepcopy(S["ts2"]["show"]),
     "caption": "Tailscale's helper writes your name in its phonebook again. It points to Tailscale's relay, which now passes "
                "visitors on to your new server.",
     "play": copy.deepcopy(S["ts2"]["play"])},
    # FR140 / FR161: restore from a backup — a stamped copy of the server's state (a small laptop), with the KeePass vault of that moment
    # (the server's own key in it) on its screen, goes through Tailscale over the internet into the vault of the backup device, which
    # keeps the last three and burns the oldest; the server burns down; the install light and a copy of the newest copy come back from
    # the vault, the server is built up again and gets its state and its own key back: the same machine
    {"id": "tsb0", "showWhen": when("restore"), "label": "backup", "title": "Back up to your backup device",
     "show": ["you", "server", "router", "e_cable", "e_usb", "e_wifi", "e_scable", "e_ts_up", "relayTS", "e_ts_run", "inet", "backupdev", "e_backup", "tswarn"],
     "texts": {"snap": STAMP_NEW}, "archive": ARCHIVE,
     "caption": "Every night at the time you set (03:00 here) your SelfPrivacy server makes a stamped copy of its state, and your KeePass vault of "
                "that moment — with a copy of the server's tunnel key (planned: round0 R2) — goes in with it. The copy goes through Tailscale over the "
                "internet into the vault of your SelfPrivacy backup device, which keeps the last three: when a new one comes in, the oldest goes "
                "into the fire. Backups are not kept for ever.",
     "play": [{"run": ["e_cable", "e_usb"]}, {"appear": "server"}, {"get": "snap", "from": "server"},
              {"get": "vault"}, {"open": "vault"}, {"copy": "idkey", "from": "server", "in": "vault"}, {"close": "vault"}, {"put": "vault", "in": "snap"},
              {"run": "e_ts_up"}, {"run": "e_ts_run"}, {"run": "e_backup", "back": True},
              {"put": "snap", "in": "backupdev"}, {"wait": 1.4}]},
    {"id": "tsb1", "showWhen": when("restore"), "label": "fire", "title": "Your server is lost", "show": [],
     "caption": "Then disaster: your server burns down (or it is stolen, or it breaks). What it held is now only on your backup device.",
     "play": [{"burn": "server"}, {"wait": 0.6}]},
    {"id": "tsb2", "showWhen": when("restore"), "label": "restore", "title": "Restore from the backup", "show": [],
     "caption": "You install again, from the backup device: the install light and a copy of the newest backup (Dec 2 03:00) come out of its "
                "vault and go back the same way, to where the server stood. The server is built up again and gets its state back from the copy; "
                "the KeePass vault that was inside gives back the server's tunnel key, so Tailscale knows it as the same machine: the same name and address, "
                "nothing to clean out.",
     "play": [{"get": "light", "from": "backupdev"}, {"get": "snap", "from": "backupdev"},
              {"run": "e_backup"}, {"run": "e_ts_run", "back": True}, {"run": "e_ts_up", "back": True},
              {"hammer": 3, "at": "server"}, {"take": "vault", "from": "snap"}, {"put": "snap", "in": "server"},
              {"open": "vault"}, {"take": "idkey", "from": "vault"}, {"put": "idkey", "in": "server"}, {"close": "vault"}, {"wait": 1}]},
]
json.dump(d, open(p, "w"), indent=2, ensure_ascii=False, sort_keys=True)
open(p, "a").write("\n")
print("scenarios written:", [s["id"] for s in d["steps"]])
