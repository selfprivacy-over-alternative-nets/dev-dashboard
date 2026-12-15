# ui_howto.py — FR162 / req 206 / req 211: the Cloudflare story's how-to step (making the API token) (FR166: and the Tailscale stories' account / token steps) in the editor (localhost:8099): the block under the caption (where to log in, the
# deep link with :account, what to do, the newest version's date and number), its rows = the static SVG's rows = the manifest's; links open
# in a new tab; FR171 (changed by FR177): "show how" is the caption's small picture — hovering it shows the picture LARGE, over the left
# half of the page — and leaving hides it; other steps have no block. Never saves (aborts **/save**). Run from dev-dashboard:  python3 checks/ui_howto.py <dir for the pictures>
import glob, importlib.util, json, re, sys, urllib.parse
from playwright.sync_api import sync_playwright
OUT = sys.argv[1] if len(sys.argv) > 1 else None
spec = importlib.util.spec_from_file_location("g", "docs/gen_flow_svg.py"); G = importlib.util.module_from_spec(spec); sys.path.insert(0, "docs"); spec.loader.exec_module(G)
spec = importlib.util.spec_from_file_location("cf_api", "tools/cf_api.py"); CF = importlib.util.module_from_spec(spec); spec.loader.exec_module(CF)
d = json.load(open("docs/diagrams/setup-map.json")); M = json.load(open("docs/howto/howto.json")); H = M["cf-api-token"][-1]
c = sorted(glob.glob("/nix/store/*playwright-chromium/chrome-linux64/chrome")); bad = 0
def check(cond, what):
    global bad
    print(("ok   " if cond else "FAIL ") + what); bad += not cond
BASE = "setup-map;method={m}{n};reach=cloudflare;name=buy;scenario=first;step={i};play=0"
with sync_playwright() as p:
    b = p.chromium.launch(args=["--no-sandbox"], **({"executable_path": c[0]} if c else {})); pg = b.new_page(viewport={"width": 1500, "height": 900}); errs = []
    pg.on("pageerror", lambda e: errs.append(str(e))); pg.route("**/save**", lambda r: (errs.append("SAVE " + r.request.url), r.abort()))
    go = lambda h: (pg.goto("about:blank"), pg.goto("http://localhost:8099/flow.html#" + h, wait_until="networkidle"), pg.wait_for_timeout(400))
    rows = lambda: pg.evaluate("() => [...document.querySelectorAll('#stepcap [data-how]')].map(e => [e.dataset.how, e.getAttribute('href') || ''])")
    want = [[r["text"], r["href"]] for r in G.how_rows(H)]
    for m, n in (("usb", ";net=0a"), ("cable", ";net=0a"), ("wifi", ";net=0d"), ("vm", "")):
        go(BASE.format(m=m, n=n, i=1)); got = rows()
        check(got == want, f"{m}: step 1's block = the manifest's newest version ({len(got)} rows)")
        G.default_state = lambda t, st={"method": m, **({"net": n.split("=")[1]} if n else {}), "reach": "cloudflare", "name": "buy", "scenario": "first", "step": 1}: dict(st)
        svg = G.render(d)
        sv = [[G.html.unescape(t), G.html.unescape(h)] for h, t in re.findall(r'<g class="stephow" data-k="[a-z]+" data-href="([^"]*)"><title>(.*?)</title>', svg)]
        check(sv == want, f"{m}: the static SVG's rows are the same ({len(sv)})")
    go(BASE.format(m="usb", n=";net=0a", i=1))
    head = rows()[0][0]
    check(f"checked {H['checked']}" in head and f"v{H['v']}" in head, f"the block says its date and version ({head!r})")
    links = pg.evaluate("() => [...document.querySelectorAll('#stepcap .sc-how a')].map(a => [a.getAttribute('href'), a.target, a.rel])")
    check(all(t == "_blank" and "noopener" in r for _, t, r in links) and len(links) == 4, f"every link opens in a new tab, noopener ({len(links)} links)")
    deep = [h for h, _, _ in links if h.startswith("https://dash.cloudflare.com/") and "/login" not in h]
    # req 211: Cloudflare's token form, filled in — the link dash shows (tools/cf_api.py token_link); :account is filled in by the dashboard
    check(deep == [CF.token_link(None)] and deep[0].startswith("https://dash.cloudflare.com/?to=/:account/api-tokens&permissionGroupKeys="),
          f"the deep link is Cloudflare's token form, filled in, as dash makes it: no account ID in it ({deep})")
    hexes = set(re.findall(r"(?<![0-9a-f])[0-9a-f]{32}(?![0-9a-f])", urllib.parse.unquote(pg.inner_html("#stepcap"))))   # (decoded: %22 before an ID)
    check(hexes <= {CF.TUNNEL_EDIT_ID}, f"no 32-hex string in the caption but the Cloudflare Tunnel permission's public ID (no account ID): {hexes}")
    if OUT: pg.locator("#stepcap").screenshot(path=f"{OUT}/howto-caption.png")
    show = pg.locator("#stepcap .sc-hshow"); thumb = pg.evaluate("() => { const i = document.querySelector('#stepcap .sc-hshow img'); const r = i && i.getBoundingClientRect(); return r ? {h: r.height, src: i.getAttribute('src')} : null; }")
    check(bool(thumb) and 0 < thumb["h"] <= 60 and thumb["src"] == H["image"], f"the how-to is the caption's small picture (FR171; {thumb})")
    show.hover(); pg.wait_for_timeout(500)
    pop = pg.evaluate("""() => { const p = document.getElementById('howpop'), im = p && p.querySelector('img'), c = document.getElementById('stepcap').getBoundingClientRect();
      if (!p || p.hidden) return null; const r = p.getBoundingClientRect();
      return { w: im.naturalWidth, src: im.getAttribute('src'), bottom: r.bottom, capTop: c.top, top: r.top, left: r.left, half: p.classList.contains('hp-half'), text: p.querySelector('.hp-cap').textContent }; }""")
    check(bool(pop) and pop["w"] > 0, f"hover on 'show how': the picture shows, loaded ({pop and pop['src']}, {pop and pop['w']} px wide)")
    check(bool(pop) and pop["half"] and pop["left"] <= 20 and pop["top"] >= 0, f"the picture opens large, over the left half (FR171; {pop and (round(pop['left']), round(pop['top']), pop['half'])})")
    check(bool(pop) and "schematic" in pop["text"] and H["checked"] in pop["text"] and f"v{H['v']}" in pop["text"], f"its line says schematic, the date and the version ({pop and pop['text']!r})")
    if OUT: pg.screenshot(path=f"{OUT}/howto-hover.png")
    pg.mouse.move(200, 200); pg.wait_for_timeout(300)
    check(pg.evaluate("() => document.getElementById('howpop').hidden"), "the mouse away: the picture hides")
    show.hover(); pg.wait_for_timeout(300); pg.keyboard.press("ArrowRight"); pg.wait_for_timeout(200); pg.mouse.move(200, 200)
    for i in (0, 2, 3):
        go(BASE.format(m="usb", n=";net=0a", i=i)); check(rows() == [], f"step {i}: no how-to block")
    # FR166 / req 202: the Tailscale stories' steps done by hand at Tailscale — the first install's account + API access token, the
    # reinstall's new token (only if the old one has run out: dash makes the server's auth key itself)
    for hid, scen in (("ts-account-key", "first"), ("ts-api-token", "reinstall")):
        T = M[hid][-1]; tw = [[r["text"], r["href"]] for r in G.how_rows(T)]
        for m, n in (("usb", ";net=0a"), ("cable", ";net=0a"), ("wifi", ";net=0d")):
            st_i = 1 if scen == "first" else 0   # FR177: the first install starts with the CLI; the account step is its second
            go(f"setup-map;method={m}{n};reach=tailscale;scenario={scen};step={st_i};play=0"); got = rows()
            check(got == tw, f"Tailscale {scen}, {m}: step {st_i}'s block = {hid}'s newest version ({len(got)} rows)")
        G.default_state = lambda t, st={"method": "usb", "net": "0a", "reach": "tailscale", "scenario": scen, "step": st_i}: dict(st)
        sv = [[G.html.unescape(t), G.html.unescape(h)] for h, t in re.findall(r'<g class="stephow" data-k="[a-z]+" data-href="([^"]*)"><title>(.*?)</title>', G.render(d))]
        check(sv == tw, f"Tailscale {scen}: the static SVG's rows are the same ({len(sv)})")
        go(f"setup-map;method=usb;net=0a;reach=tailscale;scenario={scen};step={st_i};play=0")
        if OUT: pg.locator("#stepcap").screenshot(path=f"{OUT}/howto-caption-{hid}.png")
        pg.locator("#stepcap .sc-hshow").hover(); pg.wait_for_timeout(500)
        tp = pg.evaluate("() => { const p = document.getElementById('howpop'), im = p && p.querySelector('img'); return p && !p.hidden ? { w: im.naturalWidth, src: im.getAttribute('src') } : null; }")
        check(bool(tp) and tp["w"] > 0 and tp["src"] == T["image"], f"Tailscale {scen}: hover on 'show how' shows {hid}'s picture, loaded ({tp})")
        if OUT: pg.screenshot(path=f"{OUT}/howto-hover-{hid}.png")
        pg.mouse.move(200, 200); pg.wait_for_timeout(300)
        r = pg.request.get("http://localhost:8099/" + T["image"]); check(r.status == 200 and r.headers.get("content-type", "").startswith("image/gif"), f"{hid}'s picture is served ({r.status})")
    for i in (0, 2, 3):
        go(f"setup-map;method=usb;net=0a;reach=tailscale;scenario=first;step={i};play=0"); check(rows() == [], f"Tailscale first, step {i}: no how-to block")
    go(BASE.format(m="usb", n=";net=0a", i=1)); show = pg.locator("#stepcap .sc-hshow"); show.hover(); pg.wait_for_timeout(300)
    pg.evaluate("() => document.querySelector('#stepcap .sc-ctl button[title^=\"next step\"]').click()"); pg.wait_for_timeout(400)
    check(pg.evaluate("() => document.getElementById('howpop').hidden"), "on to the next step: the picture goes with the block")
    r = pg.request.get("http://localhost:8099/" + H["image"]); check(r.status == 200 and r.headers.get("content-type", "").startswith("image/gif"), f"the picture is served ({r.status})")
    print("page errors:", errs, "| total problems:", bad + len(errs)); b.close()
sys.exit(1 if bad or errs else 0)
