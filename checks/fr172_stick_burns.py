# fr172_stick_burns.py — FR172: a USB stick installs ONE server (its installer then overwrites the stick's secrets with a "used"
# mark), so in a story the stick burns once the server is built from it and the story goes on without it:
#   · a story that installs from the stick (a step rides it to the server and builds the server there) shows the stick from the
#     step its line appears until that step, and the stick burns there ONCE — after the hammer, where it stands (no cover over the
#     line), its own picture gone when the flames are at their highest; no later step of the story draws it;
#   · a story that does not install from it (the restores: the server already stands) never draws it;
#   · a view without a USB line (a cable) never draws one.
# Reads the static renderer's plans (docs/gen_flow_svg.py; parity_steps.py checks the editor animates the same). No server needed.
# Run from dev-dashboard:  python3 checks/fr172_stick_burns.py
import json, sys
sys.path.insert(0, "docs"); import gen_flow_svg as G
d = json.load(open("docs/diagrams/setup-map.json"))
bad = 0


def check(cond, what):
    global bad
    print(("ok   " if cond else "FAIL ") + what); bad += not cond


plans = []
_orig = G.actor_plan
def _spy(*a, **k):
    r = _orig(*a, **k); plans.append(r); return r
G.actor_plan = _spy


def story(st):   # the plans of every step of the view's story (the last step's picture computes them all)
    plans.clear()
    G.default_state = lambda t, st=st: dict(st, step=10 ** 6)
    G.render(d)
    return list(plans)


ROUTES = [("tailscale", None), ("cloudflare", "buy"), ("cloudflare", "trycf"), ("ipv6", "duckdns"), ("ipv6", "buy"), ("portfwd", "duckdns"), ("portfwd", "buy")]
SCEN = {"tailscale": ("first", "reinstall", "restore"), "cloudflare": ("first", "reinstall", "restore"), "ipv6": ("first", "reinstall", "restore"), "portfwd": (None,)}
seen = {"burnt": 0, "never": 0}
for net in ("0a", "0d"):
    for reach, name in ROUTES:
        for scn in SCEN[reach]:
            for vpn in ((None, "v6-route64") if reach == "ipv6" else (None,)):
                st = {"method": "usb", "net": net, "reach": reach, **({"name": name} if name else {}), **({"scenario": scn} if scn else {}), **({"vpn": vpn} if vpn else {})}
                tag = ";".join(f"{k}={v}" for k, v in st.items())
                P = story(st)
                stick = [bool(p) and any(i.startswith("stick#") for i in p["W"]) for p in P]
                sburn = [[b for b in (p or {}).get("burns") or [] if "box" in b] for p in P]
                at = [k for k, b in enumerate(sburn) if b]
                if scn == "restore":
                    check(not any(stick) and not at, f"{tag}: a restore (the server already stands) never draws the stick ({len(P)} steps)")
                    seen["never"] += 1
                    continue
                check(len(at) == 1 and len(sburn[at[0]]) == 1, f"{tag}: the stick burns once, in its install step ({at})")
                if len(at) != 1:
                    continue
                k0, b = at[0], sburn[at[0]][0]
                first_on = next((k for k, s in enumerate(stick) if s), None)
                check(first_on is not None and all(stick[first_on:k0 + 1]) and not any(stick[k0 + 1:]),
                      f"{tag}: the stick is drawn from step {first_on} to step {k0}, the steps after it go on without it")
                p = P[k0]
                hams = [a for A in p["actors"] for a in A["acts"] if a["kind"] == "hammer" and a["at"] == "server"]
                w = next(v for i, v in p["W"].items() if i.startswith("stick#"))
                check(hams and abs(b["t0"] - hams[0]["t1"]) < 1e-6 and abs(w["vis"][-1][1] - (b["t0"] + 2.2)) < 1e-6 and b["t1"] <= p["T"] + 1e-6,
                      f"{tag}: it catches fire when the server is built (t={b['t0']:.2f}), is gone at the flames' height, and the step lasts until it has burnt")
                check(all((q or {}).get("end", {}).get("stickGone") for q in P[k0:]), f"{tag}: every step from then on hands on 'no stick'")
                seen["burnt"] += 1
for st in ({"method": "cable", "net": "0a", "reach": "tailscale", "scenario": "first"}, {"method": "wifi", "net": "0d", "reach": "cloudflare", "name": "buy", "scenario": "first"}):
    P = story(st)
    check(not any(p and any(i.startswith("stick#") for i in p["W"]) for p in P), f"{st['method']}: no USB line, no stick")
check(seen["burnt"] >= 10 and seen["never"] >= 6, f"stories looked at: {seen['burnt']} burn the stick, {seen['never']} never draw it")
print("total problems:", bad)
sys.exit(1 if bad else 0)
