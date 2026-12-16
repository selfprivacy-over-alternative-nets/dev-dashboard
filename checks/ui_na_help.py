# ui_na_help.py — FR155: a toggle that offers no choice in a view explains why on hover, in the editor (localhost:8099/flow.html: the help
# box) and on the matrix page (index.html: the label's title) — VPN: why no level adds anything in that view (the editor's VPN is a dropdown,
# FR156: its button is dimmed and carries the reason; ui_vpn.py checks the grayed rows inside); Name / Scenario / Network: why there is no
# choice ("— n/a"). The text is the toggle's own (meta.toggles[].naWhy, resolved per view like labelWhen). Never saves (aborts **/save**).
# Run from dev-dashboard with ./dash serve 8099 up.
import glob, json
from playwright.sync_api import sync_playwright
c = sorted(glob.glob("/nix/store/*playwright-chromium/chrome-linux64/chrome")); bad = 0
def check(cond, what):
    global bad
    print(("ok   " if cond else "FAIL ") + what); bad += not cond
d = json.load(open("docs/diagrams/setup-map.json")); T = {t["id"]: t for t in d["meta"]["toggles"]}
CASES = [   # (view, toggle label, toggle id, the words the help box must hold, its source in naWhy)
    ("setup-map;method=cable;net=0a;reach=tailscale;scenario=first;step=4", "VPN", "vpn", "Tailscale's relay already lets every friend in", ("reach", "tailscale")),
    ("setup-map;method=cable;net=0a;reach=tailscale;scenario=first;step=4", "Name", "name", "Tailscale Funnel serves only the name it gives", ("reach", "tailscale")),
    ("setup-map;method=cable;net=0a;reach=cloudflare;name=buy;scenario=first", "VPN", "vpn", "Cloudflare's tunnel already lets every friend in", ("reach", "cloudflare")),
    ("setup-map;method=cable;net=0a;reach=onion", "VPN", "vpn", "friends come in through Tor", ("reach", "onion")),
    ("setup-map;method=cable;net=0a;reach=onion", "Name", "name", "a .onion address is made from your server's own key", ("reach", "onion")),
    ("setup-map;method=cable;net=0a;reach=onion", "Scenario", "scenario", "only the first install is told for the Tor-only route", ("reach", "onion")),
    ("setup-map;method=usb;net=0a;reach=portfwd;name=duckdns", "Scenario", "scenario", "only the first install is told for the port-forward route", ("reach", "portfwd")),
    ("setup-map;method=vm;reach=ipv6;name=duckdns", "VPN", "vpn", "Not drawn for the VM", None),
    ("setup-map;method=vm;reach=ipv6;name=duckdns", "Network", "net", "the VM runs inside your computer", ("method", "vm")),
    ("setup-map;method=vm;reach=tailscale", "VPN", "vpn", "Tailscale's relay already lets every friend in", ("reach", "tailscale")),   # the route's own reason wins over the VM's
]
with sync_playwright() as p:
    b = p.chromium.launch(args=["--no-sandbox"], **({"executable_path": c[0]} if c else {})); pg = b.new_page(viewport={"width": 1600, "height": 900}); errs = []
    pg.on("pageerror", lambda e: errs.append(str(e))); pg.route("**/save**", lambda r: (errs.append("SAVE " + r.request.url), r.abort()))
    for view, label, tid, words, src in CASES:
        pg.goto("about:blank"); pg.goto("http://localhost:8099/flow.html#" + view, wait_until="networkidle"); pg.wait_for_timeout(400)
        sel = tid == "vpn"   # FR156: the VPN dropdown's button, dimmed, instead of "— n/a"
        na = pg.locator("#togglebar .tg", has_text=label).locator(".selbtn.na" if sel else ".empty").first
        if not na.count():
            check(False, f"{view}: no {'dimmed dropdown' if sel else chr(39) + '— n/a' + chr(39)} in the {label} group"); continue
        pg.mouse.move(5, 500); pg.wait_for_timeout(100)
        check(pg.evaluate("() => getComputedStyle(document.getElementById('tooltip')).display") == "none", f"{view} · {label}: no help box before the hover")
        na.hover(); pg.wait_for_timeout(200)
        tip = pg.evaluate("() => { const t = document.getElementById('tooltip'); return [getComputedStyle(t).display, t.textContent]; }")
        want = src and T[tid]["naWhy"][src[0]][src[1]]
        check(tip[0] == "block" and tip[1].startswith(f"{label} — n/a") and words.lower() in tip[1].lower() and (not want or want in tip[1]) and (sel or na.evaluate("e => getComputedStyle(e).cursor") == "help"),
              f"{view} · {label}: hovering {'the dimmed dropdown' if sel else chr(39) + '— n/a' + chr(39)} shows '{tip[1][:110]}…'")
        pg.mouse.move(5, 500); pg.wait_for_timeout(150)
        check(pg.evaluate("() => getComputedStyle(document.getElementById('tooltip')).display") == "none", f"{view} · {label}: it goes away when the mouse leaves")
    # a toggle with a choice has no n/a and no help on it; a view with a toggle bar rebuilt (a click) keeps the help on the new n/a
    pg.goto("about:blank"); pg.goto("http://localhost:8099/flow.html#setup-map;method=cable;net=0a;reach=ipv6;name=duckdns;scenario=first", wait_until="networkidle"); pg.wait_for_timeout(400)
    check(pg.locator("#togglebar .empty").count() == 0 and pg.locator("#togglebar .selbtn.na").count() == 0, "Direct IPv6 on a box: every group has a choice, no n/a")
    pg.locator("#togglebar .tg", has_text="Reach").locator("button", has_text="Tailscale").click(); pg.wait_for_timeout(400)
    na = pg.locator("#togglebar .tg", has_text="VPN").locator(".selbtn.na").first; na.hover(); pg.wait_for_timeout(200)
    check("Tailscale's relay" in pg.evaluate("() => document.getElementById('tooltip').textContent"), "after a click to Tailscale (the bar rebuilt), the now dimmed VPN dropdown has its help")
    # the matrix page: the same texts as the label's title
    mg = lambda h: (pg.goto("about:blank"), pg.goto("http://localhost:8099/index.html#" + h, wait_until="networkidle"), pg.wait_for_function("() => !!CATALOG"), pg.wait_for_timeout(300))
    for h, lab, tid, src in (("reach=tailscale", "vpn", "vpn", ("reach", "tailscale")), ("reach=tailscale", "name", "name", ("reach", "tailscale")),
                             ("reach=onion", "scenario", "scenario", ("reach", "onion")), ("reach=portfwd;name=buy", "scenario", "scenario", ("reach", "portfwd"))):
        mg(h)
        t = pg.locator("#toggles .ctl", has_text=lab).locator(".na").first.get_attribute("title")
        check(t == T[tid]["naWhy"][src[0]][src[1]], f"matrix #{h} · {lab}: the n/a's title is the diagram's text ('{(t or '')[:70]}…')")
    print("page errors:", errs, "| total problems:", bad + len(errs)); b.close()
