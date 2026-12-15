"""FR184 — the red boxes the user reviewed (captions_proposal2.md), as warning cards in the side pane (FR183): a heading, then numbered
points with a bold first word. The tswarn / tslife / trywarn texts are set in the JSON by hand (no step script writes them); cfwarn is
written by checks/fr145_cloudflare_steps_apply.py and torinfo by checks/req214_tor_apply.py. A one-off edit, re-runnable:
    python3 checks/fr184_texts_apply.py docs/diagrams/setup-map.json"""
import json, sys

TEXTS = {
    "tswarn": "Free Tailscale Funnel = at a company\n"
              "1. **Account** — a Tailscale login (Google, GitHub, …)\n"
              "2. **Price** — free up to 6 users, then $8–18 per user a month\n"
              "3. **Name** — a name under ts.net, never your own domain\n"
              "4. **One name** — the app only: no cloud., git., matrix. or meet. (for those, choose another route)\n"
              "5. **Speed** — limited: not for big files or movies\n"
              "6. **Privacy** — Tailscale can't read your traffic: it is unlocked only on your server",
    "tslife": "Keeping the same address\n"
              "1. **Restart / move** — same server, same address\n"
              "2. **Reinstall** — say yes when the CLI offers to delete the old machine; else the name gets a \"-1\" and old links stop\n"
              "3. **180 days** — switch key expiry off on Tailscale's Machines page, or the server logs out",
    "trywarn": "Free quick tunnel = for TESTING only\n"
               "1. **Random name** — a new one after every restart: send your friends the new link\n"
               "2. **No promise** — no uptime guarantee; at most 200 requests at once\n"
               "3. **Size** — uploads up to 100 MB\n"
               "4. **No video calls** — Jitsi's sound and video can't pass\n"
               "5. **One name** — the app only: no cloud., git., matrix. or meet.",
}

p = sys.argv[1]
d = json.load(open(p))
N = {n["id"]: n for n in d["nodes"]}
for k, v in TEXTS.items():
    N[k]["label"] = v
N["tslife"].pop("hideIn", None)   # (it was hidden in the box views for lack of room; a card in the side pane takes none — tskeep shows it)
json.dump(d, open(p, "w"), indent=2, ensure_ascii=False, sort_keys=True)
open(p, "a").write("\n")
print("red boxes reworded:", ", ".join(TEXTS))
