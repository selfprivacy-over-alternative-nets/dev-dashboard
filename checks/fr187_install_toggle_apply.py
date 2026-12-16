"""FR187 — Install is a choice of two, USB stick ▾ · VM; Network is a dropdown; the defaults are the USB stick on wifi-only
(captions_proposal2.md, *Additional changes*: *I want USB and VM to become a toggle. If USB stick is chosen it is a dropdown with Lan cable
and wifi grayed out … Same for network, wifi only is default, still dropdown, other options are grayed out*). A grayed choice can't be
picked in the editor's top bar — hovering it says why —, but a link still opens it (the matrix, the checks, old links). One-off, re-runnable:
    python3 checks/fr187_install_toggle_apply.py docs/diagrams/setup-map.json catalog.json
req 187: the matrix's default selection is the catalog's first entry, so the catalog's methods, nets and setups follow the new order
(a column per setup: the USB stick's first, wifi-only first in each)."""
import json, sys

METHODS = ["usb", "cable", "wifi", "vm"]
NETS = ["0d", "0a", "0b", "0c"]
SAME = ("Basically the same thing: the script just reaches the target SelfPrivacy server via {} instead of via the USB stick.")
NET_WHY = ("If the target cannot find the internet via ethernet or a LAN cable, the user gets a CLI popup on the target SelfPrivacy "
           "server, to pick a wifi.")


def order(items, key, ids):
    return sorted(items, key=lambda x: ids.index(x[key]))


def main(dp, cp):
    d, cat = json.load(open(dp)), json.load(open(cp))
    T = {t["id"]: t for t in d["meta"]["toggles"]}
    m, n = T["method"], T["net"]
    m["options"] = order(m["options"], "value", METHODS)
    m["default"] = "usb"
    m["menu"] = {"usb": ["cable", "wifi"]}   # flow.js: the USB stick's button opens a menu of itself + these (FR187)
    for o in m["options"]:
        o.pop("grayed", None)
        if o["value"] in ("cable", "wifi"):
            o["grayed"] = SAME.format("the LAN" if o["value"] == "cable" else "the wifi")
    n["options"] = order(n["options"], "value", NETS)
    n["default"] = "0d"
    n["kind"] = "select"   # a dropdown (FR156's), its grayed rows say why on hover
    for o in n["options"]:
        o.pop("grayed", None)
        if o["value"] != "0d":
            o["grayed"] = NET_WHY
    sm = cat["setup_map"]
    sm["methods"] = order(sm["methods"], "id", METHODS)
    sm["nets"] = order(sm["nets"], "id", NETS)
    cat["setups"] = sorted(cat["setups"], key=lambda s: (METHODS.index(s["method"]), NETS.index(s["net"]) if s.get("net") else 0))
    json.dump(d, open(dp, "w"), indent=2, ensure_ascii=False, sort_keys=True); open(dp, "a").write("\n")
    return cat


if __name__ == "__main__":
    dp, cp = sys.argv[1], sys.argv[2]
    raw = open(cp).read()
    cat = main(dp, cp)
    indent = 2 if raw.startswith("{\n  ") else None
    open(cp, "w").write(json.dumps(cat, indent=indent, ensure_ascii=False) + ("\n" if raw.endswith("\n") else ""))
    print("Install: USB stick ▾ (LAN cable, Wifi grayed) · VM — default usb; Network: a dropdown, wifi-only the default, the others grayed;",
          "catalog order:", [s["id"] for s in cat["setups"]])
