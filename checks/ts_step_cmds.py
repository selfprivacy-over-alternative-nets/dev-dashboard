"""FR164 — the Tailscale story's dash commands (FR152: each story step shows the command that does it), built from catalog.json the
way the matrix builds its cells (app.js cellCmd0), with the view's values filled in and never an address or a key:
  - the install step (the first install and the install again): on a USB stick ONE line that also makes the server reachable —
    `./selfprivacy install --to-usb … --domain selfprivacy.box --reach tailscale`: dash looks at Tailscale first, asks for your
    API access token (req 202; hidden, or read from your KeePass database) before the stick is written, sets the tailnet up
    with it and makes the server's one-time auth key, which it hands to the server it found once that is installed (req 198; usb-0c's line names its setup); a cable / wifi install ends before the server is on its own network,
    so there the matrix's install cell is followed by its make-reachable cell; the VM: its install cell and the matrix's "not wired
    for the VM" words;
  - the friend step: the matrix's L3 cells (Tailscale is not wired for an automated L3: its words, line by line).
Used by checks/fr124_steps_apply.py and checks/fr139_scenarios_apply.py (they write them) and checks/parity_cmds.py (the matrix twin).
    python3 checks/ts_step_cmds.py --check docs/diagrams/setup-map.json   # writes nothing; exit 1 when a step's commands drifted from the catalog"""
import json, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from fr152_portfwd_steps_apply import when_by_setup, FLOWS, VM_REACH

NAME = "selfprivacy.box"                  # the placeholder the server is built with (its public name comes from Tailscale)
HOST = "selfprivacy.<TAILNET>.ts.net"     # what the app dials where the matrix says <HOST>
STEPS = {"install": ("tscli", "tsr1"), "friend": ("ts3",)}   # the steps that run something: the installs (first — FR184: its first step, the CLI — and again), the friend's visit


def view_cmd(cmd):
    """A catalog command as this view shows it: the transport is https, the domain is the placeholder, no address (a placeholder)."""
    cmd = cmd.replace("<none|https|onion>", "https").replace("<https|onion>", "https").replace("<YOUR_DOMAIN>", NAME).replace("<HOST>", HOST)
    return re.sub(r"\b\d{1,3}(?:\.\d{1,3}){3}\b", "<TARGET_IP_ON_CABLE>", cmd)   # (install.cable's --ip is the target's address on the direct cable)


def install_lines(cat, s, again=False):
    ins = next(e for e in cat["installs"] if e["id"] == next(m["install"] for m in cat["setup_map"]["methods"] if m["id"] == s["method"]))
    install = ins["cmd_template"].replace("{setup}", s["id"]).replace("{wifi}", (ins.get("wifi_args_by_setup") or {}).get(s["id"], ins.get("wifi_args") or "") if s.get("target_wifi") else "")
    install += (ins.get("reinstall_args") or "") if again else ""   # req 228: the install again reads every key from its KeePass database
    if s["method"] == "vm":
        return [view_cmd(install), VM_REACH]
    if ins["cmd_template"].startswith("./selfprivacy install --"):   # req 198: the install makes the server reachable at the end of the same run — an install line (a stick, or verify item 58: over a cable or through your router)
        return [view_cmd(install + " --reach tailscale")]
    rch = next(e for e in cat["reaches"] if e["id"] == "reach.tailscale")
    return [view_cmd(install), view_cmd(rch["cmd_template"].replace("{setup}", s["id"]))]


def l3_lines(cat, s):
    row = next(r for r in cat["reach_rows"] if r["id"] == "tailscale")
    kind, sid = ("vm" if s["method"] == "vm" else "box"), s["id"]
    reach = f"--reach tailscale --net {row['net']}"
    assert not next(r for r in cat["setup_map"]["reaches"] if r["id"] == "tailscale").get("vpns"), "the VPN toggle reached Tailscale: add its flag here (FR153)"
    if kind not in (row.get("l3_wired") or []):
        if kind != "box":
            return [f"# not wired: L3 over {row['label']} on the VM has no automated test yet (the VM is not reachable over a public route)"]
        return [view_cmd(x) for x in (f"# no automated L3 over {row['label']} yet — drive the app, then log the result:",
                                      "./selfprivacy app --domain <HOST> --apex",
                                      f"./dash report L3.connect.desktop --status <pass|fail> --duration <seconds> --on {sid} {reach} --ip <BOX_LAN_IP> --key <SSH_KEY>")]
    tail = f" --on {sid} {reach}" + (cat["setup_map"].get("box_args") or " --ip <BOX_LAN_IP> --key <SSH_KEY>")
    return [view_cmd("./dash run " + " ".join(f"L3.{f}.desktop" for f in FLOWS) + tail), view_cmd("./dash run L3.addremove.desktop" + tail)]


def step_cmds(cat=None):
    """{step id: cmdWhen} for the Tailscale steps that run something."""
    cat = cat or json.load(open(os.path.join(os.path.dirname(HERE), "catalog.json")))
    first, again = (when_by_setup(cat, lambda s, a=a: install_lines(cat, s, a)) for a in (False, True))
    friend = when_by_setup(cat, lambda s: l3_lines(cat, s))
    return {STEPS["install"][0]: first, STEPS["install"][1]: again, **{i: friend for i in STEPS["friend"]}}


if __name__ == "__main__":
    p = [a for a in sys.argv[1:] if a != "--check"][0]
    want = step_cmds()
    steps = [s for s in json.load(open(p))["steps"] if s["id"].startswith("ts")]
    have = {s["id"]: s.get("cmdWhen") for s in steps if s.get("cmdWhen") is not None or s.get("cmd") is not None}
    if have == want:
        print(f"Tailscale step commands aligned — {len(want)} steps in {os.path.relpath(p)} carry what catalog.json gives.")
        sys.exit(0)
    for sid in sorted(set(have) | set(want)):
        if have.get(sid) != want.get(sid):
            print(f"  - step {sid}: its commands " + ("are missing" if sid not in have else "should not be there" if sid not in want else "differ"))
    print(f"Tailscale step commands ≠ catalog — re-run the step scripts in their order (CLAUDE.md), starting with: python3 checks/fr124_steps_apply.py {os.path.relpath(p)}")
    sys.exit(1)
