"""req 214 — Tor on the server, as the install line decides it: a Tor toggle in the top bar, On (the server is also an onion service, the
second way in — req 209; the app learns its address and offers Internet · Tor top right) or Off (the install line's --no-tor: https only,
no Tor on the server at all; the app's Server ▸ Settings ▸ Onion service (Tor) switches it on later). Run from dev-dashboard LAST, after
the six step scripts and fr167:
    python3 checks/req214_tor_apply.py docs/diagrams/setup-map.json
    python3 checks/req214_tor_apply.py --check docs/diagrams/setup-map.json   # writes nothing; exit 1 when the file is not what this writes
The toggle only changes how a view LOOKS ("inKey": false — not part of a view's key, so no hidden-in list or layout changes): Off rewords
the install line (its `says` apply to step titles, captions and commands: flow.js reword, docs/gen_flow_svg.py). It is offered where a
stick is written (Install › USB stick) on a route with a public way in; on the onion route Tor is the only way in.
Re-runnable: it replaces the toggle it wrote before, in place."""
import json, os, sys

INSTALL = "./dash run install --to-usb"
SAYS = [[INSTALL, "./dash run install --no-tor --to-usb"]]
ROUTES = ("tailscale", "cloudflare", "ipv6", "portfwd")
TOGGLE = {
    "id": "tor", "label": "Tor", "default": "on", "inKey": False,
    "options": [
        {"value": "on", "label": "On",
         "help": "The server is also an onion service (req 209): its API and Nextcloud at onion addresses of their own — the second way "
                 "in, from anywhere, also when the first one does not work. The install line ends with the onion address; the app learns "
                 "it from the server and offers Internet · Tor top right (req 214). Its Server ▸ Settings switches Tor off."},
        {"value": "off", "label": "Off", "says": SAYS,
         "help": "--no-tor (req 214): no Tor on the server at all — https only, nothing Tor-ish on your network; the install line's last "
                 "step looks that none runs. The app's Server ▸ Settings ▸ Onion service (Tor) switches it on later (a rebuild of about "
                 "a minute; its onion address is made then)."}],
    "optionsWhen": {"method": {"usb": ["on", "off"]}, "reach": {r: ["on", "off"] for r in ROUTES}},
    # FR155: why it reads "— n/a" (hover)
    "naWhy": {"reach": {"onion": "Not applicable: on the onion route Tor is the server's only way in — it cannot be left out."},
              "text": "Not applicable: Tor is decided on the USB-stick install line (Install › USB stick); a server that is installed "
                      "switches it in the app, Server ▸ Settings ▸ Onion service (Tor)."},
}


def build(d):
    tgs = d["meta"]["toggles"]
    ids = [t["id"] for t in tgs]
    if "tor" in ids:
        tgs[ids.index("tor")] = TOGGLE   # in place: the hash lists the toggles in their order
    else:
        tgs.insert(ids.index("vpn") + 1 if "vpn" in ids else len(tgs), TOGGLE)


def unreworded(d):
    """The install lines of the USB stories that Off would not reword (a step script changed the line and SAYS no longer matches it)."""
    def walk(v):
        if isinstance(v, str):
            yield v
        elif isinstance(v, list):
            for x in v:
                yield from walk(x)
        elif isinstance(v, dict):
            for x in v.values():
                yield from walk(x)
    out = []
    for s in d.get("steps") or []:
        for c in walk(s.get("cmdWhen") or s.get("cmd") or []):
            if "--to-usb" in c and not c.startswith(INSTALL):
                out.append(f"{s['id']}: {c[:160]}")
    return out


def dumps(d):
    return json.dumps(d, indent=2, ensure_ascii=False, sort_keys=True) + "\n"


if __name__ == "__main__":
    check = "--check" in sys.argv
    p = [a for a in sys.argv[1:] if a != "--check"][0]
    before = open(p).read()
    d = json.loads(before)
    build(d)
    left = unreworded(d)
    if check:
        same = json.loads(before) == d
        if same and not left:
            print(f"Tor toggle aligned — the Tor choice in {os.path.relpath(p)} is what this script writes, and Off rewords every USB "
                  f"install line.")
            sys.exit(0)
        if not same:
            print(f"Tor toggle drifted — re-run: python3 checks/req214_tor_apply.py {os.path.relpath(p)}")
        for x in left:
            print(f"  an install line Off would not reword — fix SAYS: {x}")
        sys.exit(1)
    if left:
        print("these USB install lines would not get --no-tor with Tor off — fix SAYS:")
        for x in left:
            print("  " + x)
        sys.exit(1)
    open(p, "w").write(dumps(d))
    print("Tor toggle written (On · Off), after VPN.")
