# ui_install_menu.py — FR187: the Install toggle is USB stick ▾ · VM (LAN cable and Wifi grayed inside the USB stick's menu, each saying on
# hover that it is the same thing over the LAN / the wifi); the Network toggle is a dropdown, wifi-only the default, the others grayed, each
# saying why on hover; a grayed choice can't be picked, a link still opens it. The defaults: USB stick, wifi-only. Never saves.
# Run from dev-dashboard with ./dash serve 8099 up.
import glob, json
from playwright.sync_api import sync_playwright
c = sorted(glob.glob("/nix/store/*playwright-chromium/chrome-linux64/chrome")); bad = 0
def check(cond, what):
    global bad
    print(("ok   " if cond else "FAIL ") + what); bad += not cond
d = json.load(open("docs/diagrams/setup-map.json")); T = {t["id"]: t for t in d["meta"]["toggles"]}
GRAY = {o["value"]: o.get("grayed") for t in ("method", "net") for o in T[t]["options"]}
with sync_playwright() as p:
    b = p.chromium.launch(args=["--no-sandbox"], **({"executable_path": c[0]} if c else {})); pg = b.new_page(viewport={"width": 1600, "height": 900}); errs = []
    pg.on("pageerror", lambda e: errs.append(str(e))); pg.route("**/save**", lambda r: (errs.append("SAVE " + r.request.url), r.abort()))
    go = lambda h: (pg.goto("about:blank"), pg.goto("http://localhost:8099/flow.html#" + h, wait_until="networkidle"), pg.wait_for_timeout(400))
    hsh = lambda: pg.evaluate("location.hash")
    grp = lambda lab: pg.locator("#togglebar .tg").filter(has=pg.locator("label", has_text=lab))
    rows = lambda: pg.evaluate("() => [...document.querySelectorAll('.selpanel .selopt')].map(r => [r.dataset.value, r.classList.contains('off'), r.classList.contains('cur')])")
    tip = lambda: pg.evaluate("() => { const t = document.getElementById('tooltip'); return getComputedStyle(t).display === 'block' ? t.textContent : ''; }")
    check(T["method"]["default"] == "usb" and T["net"]["default"] == "0d", f"the defaults: USB stick, wifi-only ({T['method']['default']}, {T['net']['default']})")
    go("setup-map;reach=tailscale")
    check(";method=usb;net=0d;" in hsh(), f"a link without Install / Network opens the USB stick on wifi-only ({hsh()})")
    ib = grp("Install").locator("button").all_text_contents()
    check(ib == ["USB stick ▾", "VM"], f"Install: two choices, the USB stick a menu ({ib})")
    grp("Install").locator("button", has_text="USB stick").click(); pg.wait_for_timeout(200)
    r = rows()
    check(r == [["usb", False, True], ["cable", True, False], ["wifi", True, False]], f"its menu: USB stick (chosen), LAN cable and Wifi grayed ({r})")
    for v in ("cable", "wifi"):
        pg.locator(f'.selpanel .selopt[data-value="{v}"]').hover(); pg.wait_for_timeout(200)
        check(GRAY[v] and GRAY[v] in tip() and "USB stick" in tip(), f"hovering {v}: '{tip()[:100]}'")
    pg.locator('.selpanel .selopt[data-value="cable"]').click(); pg.wait_for_timeout(200)
    check(";method=usb;" in hsh(), f"a grayed choice can't be picked ({hsh()})")
    pg.mouse.click(800, 600); pg.wait_for_timeout(150)
    nb = grp("Network").locator("button").all_text_contents()
    check(nb == ["wifi-only ▾"], f"Network: a dropdown reading wifi-only ({nb})")
    grp("Network").locator("button").first.click(); pg.wait_for_timeout(200)
    r = rows()
    check(r == [["0d", False, True], ["0a", True, False], ["0b", True, False], ["0c", True, False]], f"its list: wifi-only chosen, the others grayed ({r})")
    pg.locator('.selpanel .selopt[data-value="0a"]').hover(); pg.wait_for_timeout(200)
    check(GRAY["0a"] and GRAY["0a"] in tip(), f"hovering cable→R: '{tip()[:110]}'")
    pg.locator('.selpanel .selopt[data-value="0a"]').click(); pg.wait_for_timeout(200)
    check(";net=0d;" in hsh(), f"a grayed network can't be picked ({hsh()})")
    pg.mouse.click(800, 600); pg.wait_for_timeout(150)
    grp("Install").locator("button", has_text="VM").click(); pg.wait_for_timeout(400)
    check(";method=vm;" in hsh() and "net=" not in hsh() and grp("Network").locator(".empty").count() == 1, f"VM: Network reads n/a ({hsh()})")
    grp("Install").locator("button", has_text="USB stick").click(); pg.wait_for_timeout(200)
    pg.locator('.selpanel .selopt[data-value="usb"]').click(); pg.wait_for_timeout(400)
    check(";method=usb;net=0d;" in hsh(), f"back to the USB stick, on wifi-only ({hsh()})")
    go("setup-map;method=cable;net=0a;reach=tailscale")   # an old link still opens what it names
    ib = grp("Install").locator("button").all_text_contents(); nb = grp("Network").locator("button").all_text_contents()
    check(";method=cable;net=0a;" in hsh() and ib == ["LAN cable ▾", "VM"] and nb == ["cable→R ▾"], f"a link to a LAN cable on cable→R opens it ({hsh()}, {ib}, {nb})")
    print("page errors:", errs, "| total problems:", bad + len(errs)); b.close()
