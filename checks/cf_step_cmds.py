"""FR163 — the Cloudflare stories' dash commands (FR152: each story step shows the command that does it), built from catalog.json
the way the matrix builds its cells (app.js cellCmd0), with the view's values filled in and never an address:
  - the install step: on a USB stick ONE line that also makes the server reachable — `./selfprivacy install --to-usb … --domain …
    --reach cloudflare --name <name>`: for a bought domain dash asks for ONE Cloudflare API token (hidden, or reads it from your KeePass
    database) and, before the stick is written, makes the tunnel, its six routes and the six names through Cloudflare's API and
    fetches the tunnel's token (req 206); the stick carries that tunnel token to the server (req 193: nothing is typed there; usb-0c's
    line names its setup) and dash then checks the tunnel on the server it found (req 192); a cable / wifi install ends before the server is on its own network, so there the matrix's install
    cell is followed by its make-reachable cell; the VM: its install cell and the matrix's "not wired for the VM" words;
  - the friend step: the matrix's L3 cells (the seven flows on one line, add/remove on its own; a row not wired: its words, line by line).
Used by checks/fr145_cloudflare_steps_apply.py (writes them; --check compares them) and checks/parity_cmds.py (the matrix twin)."""
import re
from fr152_portfwd_steps_apply import when_by_setup, FLOWS, VM_REACH

NAME = {"buy": "<YOUR_DOMAIN>", "trycf": "selfprivacy.box"}   # trycf: the placeholder the server is built with (the public name is random)
HOST = {"buy": "api.<YOUR_DOMAIN>", "trycf": "<RANDOM_NAME>.trycloudflare.com"}   # what the app dials where the matrix says <HOST>


def view_cmd(cmd, nm):
    """A catalog command as this view shows it: the transport is https, the domain is the view's name, no address (a placeholder)."""
    cmd = cmd.replace("<none|https|onion>", "https").replace("<https|onion>", "https").replace("<YOUR_DOMAIN>", NAME[nm]).replace("<HOST>", HOST[nm])
    return re.sub(r"\b\d{1,3}(?:\.\d{1,3}){3}\b", "<TARGET_IP_ON_CABLE>", cmd)   # (install.cable's --ip is the target's address on the direct cable)


def _install_entry(cat, s):
    return next(e for e in cat["installs"] if e["id"] == next(m["install"] for m in cat["setup_map"]["methods"] if m["id"] == s["method"]))


def install_lines(cat, s, nm, again=False):
    ins = _install_entry(cat, s)
    install = ins["cmd_template"].replace("{setup}", s["id"]).replace("{wifi}", (ins.get("wifi_args_by_setup") or {}).get(s["id"], ins.get("wifi_args") or "") if s.get("target_wifi") else "")
    install += (ins.get("reinstall_args") or "") if again else ""   # req 228: the install again reads every key from its KeePass database
    if s["method"] == "vm":
        return [view_cmd(install, nm), VM_REACH]
    if ins["cmd_template"].startswith("./selfprivacy install --"):   # req 192: the install makes the server reachable at the end of the same run — an install line (a stick, or verify item 58: over a cable or through your router)
        return [view_cmd(install + f" --reach cloudflare --name {nm}", nm)]
    rch = next(e for e in cat["reaches"] if e["id"] == f"reach.cloudflare-{nm}")
    return [view_cmd(install, nm), view_cmd(rch["cmd_template"].replace("{setup}", s["id"]), nm)]


def l3_lines(cat, s, nm):
    row = next(r for r in cat["reach_rows"] if r["id"] == f"cloudflare-{nm}")
    kind, sid = ("vm" if s["method"] == "vm" else "box"), s["id"]
    reach = f"--reach cloudflare --name {nm} --net {row['net']}"
    assert not next(r for r in cat["setup_map"]["reaches"] if r["id"] == "cloudflare").get("vpns"), "the VPN toggle reached Cloudflare: add its flag here (FR153)"
    if kind not in (row.get("l3_wired") or []):
        if kind != "box":
            return [f"# not wired: L3 over {row['label']} on the VM has no automated test yet (the VM is not reachable over a public route)"]
        return [view_cmd(x, nm) for x in (f"# no automated L3 over {row['label']} yet — drive the app, then log the result:",
                                          "./selfprivacy app --domain <HOST> --apex",
                                          f"./dash report L3.connect.desktop --status <pass|fail> --duration <seconds> --on {sid} {reach} --ip <BOX_LAN_IP> --key <SSH_KEY>")]
    tail = f" --on {sid} {reach}" + (cat["setup_map"].get("box_args") or " --ip <BOX_LAN_IP> --key <SSH_KEY>")
    return [view_cmd("./dash run " + " ".join(f"L3.{f}.desktop" for f in FLOWS) + tail, nm), view_cmd("./dash run L3.addremove.desktop" + tail, nm)]


def step_cmds(cat):
    """{step id: cmdWhen} for the Cloudflare steps that run something: the installs (first and again) and the friend's visit."""
    out = {}
    for nm, first, again, friend in (("buy", "cf2", "cfr1", "cf5"), ("trycf", "tc0", "tcr0", "tc4")):
        out[first] = when_by_setup(cat, lambda s: install_lines(cat, s, nm))
        out[again] = when_by_setup(cat, lambda s: install_lines(cat, s, nm, again=True))   # req 228: --reinstall --keepass on a stick
        out[friend] = when_by_setup(cat, lambda s: l3_lines(cat, s, nm))
    return out
