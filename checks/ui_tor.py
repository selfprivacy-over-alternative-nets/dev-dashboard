# ui_tor.py — req 214: the Tor toggle in the editor (localhost:8099) and in the static renderer: offered where a USB stick is written for a
# route with a public way in (left out of the top bar elsewhere, and on the onion route, where Tor is the only way in); On (the default)
# then Off; each choice says on hover what it means; Off puts --no-tor into the install line the story shows (On: the line as written);
# the choice is in the link but not in the matrix link. Never saves. Run from dev-dashboard with ./dash serve 8099 running.
# FR189: the toggle is *Fallback* (Tor · None), right after Reach; Reach's onion choice reads "Tor only (.onion)", and there the
# Fallback group reads "— Tor is the way in" (no buttons, the reason on hover, still nothing in the link).
import glob, json, re, sys
sys.path.insert(0, "docs"); import gen_flow_svg as G
from playwright.sync_api import sync_playwright
c = sorted(glob.glob("/nix/store/*playwright-chromium/chrome-linux64/chrome")); bad = 0
d = json.load(open("docs/diagrams/setup-map.json"))
def check(cond, what):
    global bad
    print(("ok   " if cond else "FAIL ") + what); bad += not cond
# the USB stories with an install line, and the step that shows it
USB = [("tailscale", None), ("cloudflare", "buy"), ("cloudflare", "trycf"), ("portfwd", "duckdns"), ("portfwd", "buy")]
def install_step(reach, nm):
    st = G.full_state(d["meta"]["toggles"], {"method": "usb", "net": "0a", "reach": reach, "name": nm, "scenario": "first"})
    steps = [s for s in d["steps"] if G.when_ok(s.get("showWhen"), st)]
    for i, s in enumerate(steps):
        if any("--to-usb" in x for x in G.cmds_of(s, st)):
            return i
    return None
with sync_playwright() as p:
    b = p.chromium.launch(args=["--no-sandbox"], **({"executable_path": c[0]} if c else {})); pg = b.new_page(viewport={"width": 1600, "height": 1000}); errs = []
    pg.on("pageerror", lambda e: errs.append(str(e))); pg.route("**/save**", lambda r: (errs.append("SAVE " + r.request.url), r.abort()))
    go = lambda h: (pg.goto("about:blank"), pg.goto("http://localhost:8099/flow.html#" + h, wait_until="networkidle"), pg.wait_for_timeout(400))
    grp = lambda: pg.locator("#togglebar .tg").filter(has=pg.locator("label", has_text=re.compile(r"^Fallback$")))
    # where it applies — and where not
    for h in ("setup-map;method=cable;net=0a;reach=tailscale;scenario=first", "setup-map;method=wifi;net=0d;reach=cloudflare;name=buy",
              "setup-map;method=vm;reach=tailscale"):
        go(h)
        check(grp().count() == 0 and "tor=" not in pg.evaluate("location.hash"), f"{h}: no Fallback in the top bar, none in the link")
    go("setup-map;method=usb;net=0a;reach=onion")   # FR189: Tor only — the Fallback group says what holds instead
    ro = pg.evaluate("[...document.querySelectorAll('#togglebar .tg')].filter(g => g.querySelector('label').textContent === 'Reach').map(g => g.querySelector('button.on') ? g.querySelector('button.on').textContent : '')")
    check(ro == ["Tor only (.onion)"], f"Reach's onion choice reads 'Tor only (.onion)': {ro}")
    txt = grp().locator(".empty").all_text_contents() if grp().count() else []
    check(grp().count() == 1 and txt == ["— Tor is the way in"] and grp().locator("button").count() == 0 and "tor=" not in pg.evaluate("location.hash"),
          f"Tor only: 'Fallback — Tor is the way in', no buttons, nothing in the link: {txt}")
    if grp().count():
        grp().locator(".empty").hover(); pg.wait_for_timeout(250)
        tip = pg.evaluate("(() => { const t = [...document.querySelectorAll('div')].find(x => x.style && x.style.display === 'block' && /fall back/.test(x.textContent)); return t ? t.textContent : ''; })()")
        check("nothing to fall back to" in tip, f"hover: why there is no fallback ({tip[:90]}…)")
    pg.mouse.move(5, 500)
    go("setup-map;method=usb;net=0a;reach=cloudflare;name=buy;scenario=first;step=0")
    check(grp().count() == 1, "a USB stick for Cloudflare: the Fallback group is in the top bar")
    opts = grp().locator("button").all_text_contents() if grp().count() else []
    check(opts == ["Tor", "None"], f"its choices, Tor first: {opts}")
    on = grp().locator("button.on").all_text_contents() if grp().count() else []
    h = pg.evaluate("location.hash")
    check(on == ["Tor"] and ";reach=cloudflare;tor=on;" in h, f"Tor by default (every install so far), right after Reach in the link: {on}, {h}")
    tags = pg.evaluate("[...document.querySelectorAll('#togglebar .tg label')].map(l => l.textContent)")
    check(tags[tags.index("Reach") + 1:tags.index("Reach") + 2] == ["Fallback"], f"right after Reach in the bar: {tags}")
    for name, words in (("Tor", "Tor as the fallback"), ("None", "--no-tor")):
        grp().locator("button", has_text=re.compile(f"^{name}$")).hover(); pg.wait_for_timeout(250)
        tip = pg.evaluate("(() => { const t = [...document.querySelectorAll('div')].find(x => x.style && x.style.display === 'block' && /onion|Tor/.test(x.textContent)); return t ? t.textContent : ''; })()")
        check(words in tip, f"hover on {name}: says what it means ({tip[:90]}…)")
    pg.mouse.move(5, 500)
    ml = pg.evaluate("document.getElementById('matrixlink') ? document.getElementById('matrixlink').getAttribute('href') : ''")
    check("tor=" not in ml and "reach=cloudflare" in ml, f"the matrix link leaves it out: {ml}")
    # each USB story's install line, both choices
    for reach, nm in USB:
        i = install_step(reach, nm)
        base = f"setup-map;method=usb;net=0a;reach={reach}" + (f";name={nm}" if nm else "") + ";scenario=first"
        if i is None:
            check(False, f"{base}: no step shows the install line"); continue
        for tor in ("on", "off"):
            go(f"{base};tor={tor};step={i}")
            cmds = [x.strip() for x in pg.locator(".sc-cmd").all_text_contents()]
            line = [x for x in cmds if "--to-usb" in x]
            if tor == "off":
                check(line and all(x.startswith("./selfprivacy install --no-tor --to-usb") for x in line), f"{base} Off: the install line says --no-tor ({line[:1]})")
            else:
                check(line and not any("--no-tor" in x for x in line), f"{base} On: the install line as written ({line[:1]})")
    # the static renderer draws the same
    i = install_step("cloudflare", "buy")
    for tor, want in (("off", True), ("on", False)):
        G.default_state = lambda t, tor=tor: {"method": "usb", "net": "0a", "reach": "cloudflare", "name": "buy", "scenario": "first", "tor": tor, "step": i}
        svg = G.render(d)
        check(("--no-tor" in svg) == want, f"the static SVG, {tor}: {'--no-tor in' if want else 'no --no-tor in'} the install line")
    print("page errors:", errs, "| problems:", bad); b.close()
sys.exit(1 if bad or errs else 0)
