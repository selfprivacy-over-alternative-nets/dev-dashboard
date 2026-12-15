"""FR186 — the Tor-only story's dash commands (FR152: each story step shows the command that does it), built from catalog.json the
way the matrix builds its cells (app.js cellCmd0), with the view's values filled in and never an address or a key:
  - the install step: on a USB stick ONE line, `./dash run install --to-usb … --domain selfprivacy.box --reach onion` — Tor as the only
    way in (CLAUDE.md, req 214): no account, no domain, nothing asked beforehand (the story is told for the USB stick only);
  - the friend step: the matrix's L3 cells for the `.onion · app over Tor` row.
Used by checks/fr186_onion_steps_apply.py (it writes them) and checks/parity_cmds.py (the matrix twin).
    python3 checks/onion_step_cmds.py --check docs/diagrams/setup-map.json   # writes nothing; exit 1 when a step's commands drifted from the catalog"""
import json, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from fr152_portfwd_steps_apply import FLOWS

NAME = "selfprivacy.box"                  # the placeholder the server is built with (its name is its onion address)
STEPS = {"install": ("on0",), "friend": ("on4",)}


def view_cmd(cmd):
    """A catalog command as this view shows it: the domain is the placeholder, no address (a placeholder)."""
    cmd = cmd.replace("<YOUR_DOMAIN>", NAME)
    return re.sub(r"\b\d{1,3}(?:\.\d{1,3}){3}\b", "<TARGET_IP_ON_CABLE>", cmd)


def install_lines(cat, s):
    ins = next(e for e in cat["installs"] if e["id"] == "install.usb")
    wifi = (ins.get("wifi_args_by_setup") or {}).get(s["id"], ins.get("wifi_args") or "") if s.get("target_wifi") else ""
    return [view_cmd(ins["cmd_template"].replace("{setup}", s["id"]).replace("{wifi}", wifi) + " --reach onion")]


def l3_lines(cat, s):
    row = next(r for r in cat["reach_rows"] if r["id"] == "onion")
    reach = f"--reach onion --net {row['net']}"
    assert "box" in (row.get("l3_wired") or []), "the onion row is no longer wired for a box: say so here, as ts_step_cmds.l3_lines does"
    tail = f" --on {s['id']} {reach}" + (cat["setup_map"].get("box_args") or " --ip <BOX_LAN_IP> --key <SSH_KEY> --token <API_TOKEN>")
    return [view_cmd("./dash run " + " ".join(f"L3.{f}.desktop" for f in FLOWS) + tail), view_cmd("./dash run L3.addremove.desktop" + tail)]


def step_cmds(cat=None):
    """{step id: cmdWhen} for the onion steps that run something — per Network view of the USB stick (the only Install it is told for)."""
    cat = cat or json.load(open(os.path.join(os.path.dirname(HERE), "catalog.json")))
    usb = [s for s in cat["setups"] if s["method"] == "usb"]
    when = lambda f: {"method": {"usb": {"net": {s["net"]: f(cat, s) for s in usb}}}}
    return {**{i: when(install_lines) for i in STEPS["install"]}, **{i: when(l3_lines) for i in STEPS["friend"]}}


if __name__ == "__main__":
    p = [a for a in sys.argv[1:] if a != "--check"][0]
    want = step_cmds()
    steps = [s for s in json.load(open(p))["steps"] if re.match(r"on\d", s["id"])]
    have = {s["id"]: s.get("cmdWhen") for s in steps if s.get("cmdWhen") is not None or s.get("cmd") is not None}
    if have == want:
        print(f"Onion step commands aligned — {len(want)} steps in {os.path.relpath(p)} carry what catalog.json gives.")
        sys.exit(0)
    for sid in sorted(set(have) | set(want)):
        if have.get(sid) != want.get(sid):
            print(f"  - step {sid}: its commands " + ("are missing" if sid not in have else "should not be there" if sid not in want else "differ"))
    print(f"Onion step commands ≠ catalog — re-run: python3 checks/fr186_onion_steps_apply.py {os.path.relpath(p)}")
    sys.exit(1)
