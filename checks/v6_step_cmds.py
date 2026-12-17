"""Verify item 50 (FR152: each story step shows the dash command that does it) — the Direct IPv6 stories' dash commands, DuckDNS and a
bought domain, built from catalog.json the way the matrix builds its cells (app.js cellCmd0), with the view's values filled in and never an
address or a token:
  - the install step (the first install and the install again): on a USB stick ONE line that also makes the server reachable —
    `./selfprivacy install --to-usb … --domain <name> --reach ipv6 --name duckdns|buy` (req 192): for DuckDNS dash asks the DuckDNS token
    (verify item 60: hidden, or read from your KeePass database) before the stick is written, and once the server is installed it checks
    the server's public IPv6 and puts the updater on it with that token; for a bought domain it prints the AAAA records to write. A cable /
    wifi install ends before the server is on its own network, so there the matrix's install cell is followed by its make-reachable cell;
    the VM: its install cell and the matrix's "not wired for the VM" words;
  - the friends' step: the matrix's L3 cells (the seven flows on one line, add/remove on its own), ending in `--vpn off` — the step is the
    view without a VPN (a VPN level tells its own friends' step, checks/fr153_vpn_steps_apply.py); the VM: the "not wired" words.
The phonebook, fire-wall and share steps are done by hand (or by the server itself), the restore by the app: no command.
Used by checks/fr141_ipv6_steps_apply.py (writes them) and checks/parity_cmds.py (the matrix twin); `./dash setups --check` runs:
    python3 checks/v6_step_cmds.py --check docs/diagrams/setup-map.json   # writes nothing; exit 1 when a step's commands drifted from the catalog"""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from fr152_portfwd_steps_apply import when_by_setup, view_cmd, FLOWS, VM_REACH   # view_cmd: https, the view's name (<NAME>.duckdns.org / <YOUR_DOMAIN>), no address

NAMES = ("duckdns", "buy")
STEPS = {nm: {"install": (f"v6{nm[0]}1", f"v6{nm[0]}r1"), "friends": (f"v6{nm[0]}5", f"v6{nm[0]}5vm")} for nm in NAMES}   # v6d…: DuckDNS, v6b…: bought


def install_lines(cat, s, nm, again=False):
    ins = next(e for e in cat["installs"] if e["id"] == next(m["install"] for m in cat["setup_map"]["methods"] if m["id"] == s["method"]))
    install = ins["cmd_template"].replace("{setup}", s["id"]).replace("{wifi}", (ins.get("wifi_args_by_setup") or {}).get(s["id"], ins.get("wifi_args") or "") if s.get("target_wifi") else "")
    install += (ins.get("reinstall_args") or "") if again else ""   # req 228: the install again reads every key from its KeePass database
    if s["method"] == "vm":
        return [view_cmd(install, nm), VM_REACH]
    if ins["cmd_template"].startswith("./selfprivacy install --"):   # req 192: the install makes the server reachable at the end of the same run — an install line (a stick, or verify item 58: over a cable or through your router)
        return [view_cmd(install + f" --reach ipv6 --name {nm}", nm)]
    rch = next(e for e in cat["reaches"] if e["id"] == f"reach.ipv6-{nm}")
    return [view_cmd(install, nm), view_cmd(rch["cmd_template"].replace("{setup}", s["id"]), nm)]


def l3_lines(cat, s, nm):
    row = next(r for r in cat["reach_rows"] if r["id"] == f"ipv6-{nm}")
    kind, sid, sm = ("vm" if s["method"] == "vm" else "box"), s["id"], cat["setup_map"]
    if kind not in (row.get("l3_wired") or []):
        return [f"# not wired: L3 over {row['label']} on the VM has no automated test yet (the VM is not reachable over a public route)"]
    tail = f" --on {sid} --reach ipv6 --name {nm} --net {row['net']}" + (sm.get("box_args") or " --ip <BOX_LAN_IP> --key <SSH_KEY>")
    # FR153 / req 191: where the diagram offers the VPN toggle the matrix's app-flow cells end in its value — this step is the view without one
    vp = [v["id"] for v in sm.get("vpns", []) if v["id"] in (next(r for r in sm["reaches"] if r["id"] == "ipv6").get("vpns") or [])
          and v["id"] in (next(m for m in sm["methods"] if m["id"] == s["method"]).get("vpns") or [])]
    tail += f" {sm['vpn_arg']} {vp[0]}" if vp and sm.get("vpn_arg") else ""
    return [view_cmd("./dash run " + " ".join(f"L3.{f}.desktop" for f in FLOWS) + tail, nm), view_cmd("./dash run L3.addremove.desktop" + tail, nm)]


def step_cmds(cat=None):
    """{step id: cmdWhen} for the Direct IPv6 steps that run something."""
    cat = cat or json.load(open(os.path.join(os.path.dirname(HERE), "catalog.json")))
    out = {}
    for nm in NAMES:
        first, again = (when_by_setup(cat, lambda s, a=a: install_lines(cat, s, nm, a)) for a in (False, True))   # req 228: again = --reinstall
        friends = when_by_setup(cat, lambda s: l3_lines(cat, s, nm))
        out.update({STEPS[nm]["install"][0]: first, STEPS[nm]["install"][1]: again}, **{i: friends for i in STEPS[nm]["friends"]})
    return out


if __name__ == "__main__":
    p = [a for a in sys.argv[1:] if a != "--check"][0]
    want = step_cmds()
    steps = [s for s in json.load(open(p))["steps"] if s["id"].startswith("v6")]
    have = {s["id"]: s.get("cmdWhen") for s in steps if s.get("cmdWhen") is not None or s.get("cmd") is not None}
    if have == want:
        print(f"Direct IPv6 step commands aligned — {len(want)} steps in {os.path.relpath(p)} carry what catalog.json gives.")
        sys.exit(0)
    for sid in sorted(set(have) | set(want)):
        if have.get(sid) != want.get(sid):
            print(f"  - step {sid}: its commands " + ("are missing" if sid not in have else "should not be there" if sid not in want else "differ"))
    print(f"Direct IPv6 step commands ≠ catalog — re-run the step scripts in their order (CLAUDE.md), starting with: python3 checks/fr141_ipv6_steps_apply.py {os.path.relpath(p)}")
    sys.exit(1)
