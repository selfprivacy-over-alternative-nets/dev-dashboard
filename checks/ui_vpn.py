# ui_vpn.py — FR153 / FR156 / req 191: the VPN toggle, in the editor (localhost:8099/flow.html) and in its matrix twin (index.html).
# Editor: ONE dropdown — "No VPN", then the three levels (Yes · IPv6 · Yes · port forwarding · Yes · IPv6 + port forwarding) as headers that are
# never a choice themselves, each with its providers indented under it (provider · plan · price a month, the side it is for, ↗ its page); a
# provider picked is the view's vpn= value and tells its own story (the friend's VPN, or the server's tunnel). What a view doesn't offer is
# grayed, and hovering a grayed header or provider says why (the toggle's groupWhy, else its naWhy). Direct IPv6 box views: everything
# offered; Port-forward box views: "Yes · IPv6" grayed; every other view: the three levels grayed, "No VPN" the current one, the button itself
# says why on hover, a link's vpn= is dropped. Old level links (vpn=v6|pf|v6pf|mullvad) open a provider of that level; ◧ carries the LEVEL
# to the matrix. Matrix: the four levels per reach, --vpn <level> on the app-flow cells that have the choice, the runs filed per level.
# Never saves (aborts **/save**); never loads a provider's page (every request off localhost is aborted). Run from dev-dashboard with
# ./dash serve 8099 up.
import glob, json
from playwright.sync_api import sync_playwright
c = sorted(glob.glob("/nix/store/*playwright-chromium/chrome-linux64/chrome")); bad = 0
def check(cond, what):
    global bad
    print(("ok   " if cond else "FAIL ") + what); bad += not cond
d = json.load(open("docs/diagrams/setup-map.json")); T = next(t for t in d["meta"]["toggles"] if t["id"] == "vpn")
OPT = {o["value"]: o for o in T["options"]}; GRP = {g["value"]: g for g in T["groups"]}
LEVELS = ["No VPN"] + [g["label"] for g in T["groups"]]   # the matrix's chips (catalog setup_map.vpns) = the dropdown's headers
PANEL = [("opt", o["value"]) for o in T["options"] if not o.get("group")] + [x for g in T["groups"] for x in [("grp", g["value"])] + [("opt", o["value"]) for o in T["options"] if o.get("group") == g["value"]]]
V6 = "setup-map;method=cable;net=0a;reach=ipv6;name=duckdns;scenario=first"
PF = "setup-map;method=usb;net=0a;reach=portfwd;name=duckdns"
PFT = "setup-map;method=usb;net=0a;reach=portfwd;tor=on;name=duckdns"   # FR189: the link lists Fallback (tor) right after Reach
VPNITEMS = ["mullvad", "e_vpn_in", "e_vpn_out", "vpnfriend", "e_vpnf_in", "e_vpnf_out", "vpnsrv", "e_vpn_up", "e_vpn_run", "e_friend4", "e_v6", "e_v4", "e_pf_b", "e5"]
with sync_playwright() as p:
    b = p.chromium.launch(args=["--no-sandbox"], **({"executable_path": c[0]} if c else {})); ctx = b.new_context(viewport={"width": 1500, "height": 900}); pg = ctx.new_page(); errs = []
    pg.on("pageerror", lambda e: errs.append(str(e))); ctx.route("**/save**", lambda r: (errs.append("SAVE " + r.request.url), r.abort()))
    blocked = []   # a provider's page is never loaded by a check: every request off localhost is aborted, its address remembered
    ctx.route(lambda u: "localhost" not in u, lambda r: (blocked.append(r.request.url), r.abort()))
    go = lambda h: (pg.goto("about:blank"), pg.goto("http://localhost:8099/flow.html#" + h, wait_until="networkidle"), pg.wait_for_timeout(400))
    hsh = lambda: pg.evaluate("location.hash")
    has = lambda i: pg.locator(f'#nodes > .node[data-id="{i}"]').count() > 0 or pg.locator(f'.edge[data-edge="{i}"]').count() > 0
    drawn = lambda: [i for i in VPNITEMS if has(i)]
    grp = lambda: pg.locator("#togglebar .tg", has_text="VPN")
    btn = lambda: grp().locator(".selbtn")
    panel = lambda: pg.locator(".selpanel")
    row = lambda v: panel().locator(f'.selopt[data-value="{v}"]')
    head = lambda g: panel().locator(f'.selgroup[data-group="{g}"]')
    title = lambda: pg.locator("#stepcap b").first.text_content() if pg.locator("#stepcap b").count() else None
    runners = lambda: sorted(set(pg.evaluate("() => [...document.querySelectorAll('.actor use')].map(u => u.getAttribute('href')).filter(h => /^#ic-(mario|jazz|cousin|mole|yoshi)$/.test(h))")))
    text_of = lambda i: pg.evaluate("i => { const g = document.querySelector('#nodes > .node[data-id=\"' + i + '\"]'); return g ? g.textContent.replace(/\\s+/g, ' ').trim() : null; }", i)
    edge_text = lambda i: pg.evaluate("i => { const g = document.querySelector('.edge[data-edge=\"' + i + '\"] text'); return g ? g.textContent : null; }", i)
    tip = lambda: pg.evaluate("() => { const t = document.getElementById('tooltip'); return getComputedStyle(t).display === 'none' ? null : t.textContent; }")
    def opn():
        if not panel().count(): btn().click(); pg.wait_for_timeout(150)
    def pick(v):
        opn(); row(v).click(); pg.wait_for_timeout(400)
    def hover(loc):
        pg.mouse.move(5, 880); pg.wait_for_timeout(80); loc.hover(); pg.wait_for_timeout(150); return tip() or ""
    def layout():   # the open panel, top to bottom: ("opt", value) / ("grp", value), and which of them are grayed
        return pg.evaluate("() => [...document.querySelectorAll('.selpanel > div')].map(e => [e.classList.contains('selgroup') ? 'grp' : 'opt', e.dataset.value || e.dataset.group, e.classList.contains('off'), e.classList.contains('ind')])")
    # ---- the editor: Direct IPv6, a box ----
    go(V6)
    check(grp().count() == 1 and btn().count() == 1 and grp().locator(".seg").count() == 0 and btn().text_content() == "No VPN ▾" and "na" not in btn().get_attribute("class"),
          f"Direct IPv6 on a box: the VPN group is one dropdown, reading 'No VPN ▾' ({btn().text_content() if btn().count() else None})")
    check(hsh() == f"#{V6};vpn=off;step=6" and title() == "Two friends open the link", f"a link without vpn= is the view without a VPN, at its last step ({hsh()}, '{title()}')")
    check(panel().count() == 0, "the dropdown starts closed")
    opn()
    L = layout()
    check([(k, v) for k, v, _, _ in L] == PANEL, f"open: 'No VPN', then each level's header with its providers under it ({len(L)} rows, {sum(k == 'grp' for k, *_ in L)} headers)")
    check(all(ind == (k == "opt" and OPT[v].get("group") is not None) for k, v, _, ind in L) and not any(off for _, _, off, _ in L), "the providers are indented under their header; nothing is grayed here")
    check(all(row(v).locator(".nm").text_content() in (OPT[v]["label"], "✓ " + OPT[v]["label"]) for k, v in PANEL if k == "opt") and row("off").locator(".nm").text_content() == "✓ No VPN"
          and all(head(g).text_content() == GRP[g]["label"] for g in GRP), "each row is the provider · plan · price a month; the current one has ✓; the headers are the levels")
    check(all((row(v).locator(".side").text_content() if row(v).locator(".side").count() else None) == OPT[v].get("side") for v in OPT)
          and all((row(v).locator("a.ext").get_attribute("href") if row(v).locator("a.ext").count() else None) == OPT[v].get("href") for v in OPT)
          and all(OPT[v]["href"].startswith("https://") for v in OPT if v != "off"), "each provider says which side it is for (your friend's phone / your server) and links its page (↗)")
    head("pf").click(); pg.wait_for_timeout(200)
    check(panel().count() == 1 and hsh() == f"#{V6};vpn=off;step=6", "a click on a level's header picks nothing: the dropdown stays open, the view stays")
    t = hover(row("v6-mullvad"))
    check(t.startswith(OPT["v6-mullvad"]["label"]) and OPT["v6-mullvad"]["help"] in t, f"hovering a provider says what its plan gives ('{t[:90]}…')")
    pb, tb = panel().bounding_box(), pg.locator("#tooltip").bounding_box()
    check(tb["x"] >= pb["x"] + pb["width"] - 1 or tb["x"] + tb["width"] <= pb["x"] + 1, "…in a box beside the dropdown, not over it")
    pg.keyboard.press("Escape"); pg.wait_for_timeout(150)
    check(panel().count() == 0 and tip() is None, "Escape closes the dropdown (and its help box)")
    opn(); pb = panel().bounding_box(); pg.mouse.click(pb["x"] + pb["width"] + 150, pb["y"] + pb["height"] + 40); pg.wait_for_timeout(150)   # (outside the panel, wherever it ends)
    check(panel().count() == 0 and hsh() == f"#{V6};vpn=off;step=6", "a click elsewhere closes it, picks nothing")
    # a provider's page: ↗ opens it in a new tab and picks nothing
    opn(); href = OPT["pf-ovpn"]["href"]
    with ctx.expect_page() as popup:
        row("pf-ovpn").locator("a.ext").click()
    pp = popup.value; pg.wait_for_timeout(300)
    check(any(u.startswith(href.split("#")[0].rstrip("/")) for u in blocked) and hsh() == f"#{V6};vpn=off;step=6" and not pg.evaluate("document.body.classList.contains('dirty')"),
          f"↗ opens the provider's page in a new tab (asked for {blocked[-1:] or '?'}; the check aborted it) and picks nothing"); pp.close()
    pg.keyboard.press("Escape")
    # the friend's side: Mullvad (the mole), another company (its own box)
    pick("v6-mullvad")
    check(panel().count() == 0 and hsh() == f"#{V6};vpn=v6-mullvad;step=7" and title() == "Two friends open the link", f"Mullvad picked, from the last step: its last step ({hsh()}, '{title()}')")
    check(btn().text_content() == f"Yes · IPv6: {OPT['v6-mullvad']['label']} ▾", f"the button names the level and the provider ({btn().text_content()})")
    check(runners() == ["#ic-cousin", "#ic-jazz", "#ic-mario", "#ic-mole"], f"the friends step: Tux, the two friends and the mole ({runners()})")
    opn(); check("cur" in row("v6-mullvad").get_attribute("class") and row("v6-mullvad").locator(".nm").text_content().startswith("✓ ") and row("off").locator(".nm").text_content() == "No VPN",
                 "opened again: ✓ on Mullvad, not on No VPN"); pg.keyboard.press("Escape")
    ml = pg.get_attribute("#matrixlink", "href")
    check(ml == "index.html#method=cable;net=0a;reach=ipv6;name=duckdns;scenario=first;vpn=v6", f"◧ carries the provider's LEVEL to the matrix ({ml})")
    go(V6 + ";vpn=v6-mullvad;step=all")
    check(drawn() == ["mullvad", "e_vpn_in", "e_vpn_out", "e_v6"], f"Mullvad, the whole view: the friend's tunnel and the direct IPv6 way; no server tunnel, no blocked way ({drawn()})")
    go(V6 + ";vpn=v6-mullvad;step=6;play=0")
    check(title() == "The IPv4-only friend switches on Mullvad" and "In-tunnel IPv6" in pg.locator("#stepcap .sc-body").text_content(), f"the friend's VPN step: the setting to switch on ('{title()}')")
    pick("v6-ivpn")
    check(";vpn=v6-ivpn" in hsh() and title() == "The IPv4-only friend switches on IVPN" and "IVPN" in (text_of("vpnfriend") or ""), f"IVPN picked at that step: the same step, IVPN's own box ({hsh()}, '{title()}')")
    go(V6 + ";vpn=v6-ivpn;step=all")
    check(drawn() == ["vpnfriend", "e_vpnf_in", "e_vpnf_out", "e_v6"], f"IVPN, the whole view: its box and pipes, no mole's box ({drawn()})")
    go(V6 + ";vpn=v6-ivpn")
    check("#ic-mole" not in runners() and "#ic-cousin" in runners(), f"…and no mole among the friends: the cousin goes in person ({runners()})")
    # the server's side: ROUTE64 (IPv6 in), OVPN Public IPv4 (port forwarding), Hoppy (both)
    go(V6 + ";vpn=v6-route64;step=all")
    check(drawn() == ["vpnsrv", "e_vpn_up", "e_vpn_run", "e_friend4", "e_v4"] and "ROUTE64" in (text_of("vpnsrv") or "") and edge_text("e_vpn_up") == "VPN tunnel · IPv6 in",
          f"ROUTE64: the server's IPv6 tunnel; the IPv4-only friend still bounces off the router ({drawn()}, '{edge_text('e_vpn_up')}')")
    check("Nothing to open on your router" in (text_of("v6warn") or ""), "the fire-wall note says the tunnel needs nothing opened")
    check(pg.get_attribute("#matrixlink", "href").endswith(";vpn=v6"), "◧: ROUTE64 is level v6 too")
    go(V6 + ";vpn=pf-ovpn;step=all")
    check(drawn() == ["vpnsrv", "e_vpn_up", "e_vpn_run", "e_friend4", "e_v6"] and "OVPN" in (text_of("vpnsrv") or "") and edge_text("e_vpn_up") == "VPN tunnel · IPv4 in",
          f"OVPN Public IPv4: the server's IPv4 tunnel AND the direct IPv6 way; the friend's own pipe ({drawn()})")
    check("gets in over the VPN's IPv4" in (text_of("v6block") or "") and "Open the fire wall" in (text_of("v6warn") or ""), "the notes: the IPv4-only friend gets in over the VPN's IPv4; the fire wall still opened for IPv6")
    check(pg.get_attribute("#matrixlink", "href").endswith(";vpn=pf"), "◧: OVPN Public IPv4 is level pf")
    pg.locator("#stepenter").click(); pg.wait_for_timeout(300)
    titles = []
    for _ in range(10): titles.append(title()); pg.locator("#stepnav button", has_text="⏭").click(); pg.wait_for_timeout(150)
    check(titles[2] == "The CLI keeps the server's keys in KeePass" and titles[3:8] == [f"OVPN: {OPT['pf-ovpn']['label'].split(' · ', 1)[1]}", "The server dials out: the tunnel is up", "The server writes its own entry", "Open the router's fire wall by hand",
                          "The phonebook: the tunnel's addresses"] and titles[9] == "Two friends open the link",
          f"OVPN with DuckDNS: 10 steps — the keep step (FR201), the plan, the tunnel, the AAAA, the fire wall, the A by hand, share, friends ({titles})")
    go(V6 + ";vpn=pf-ovpn;step=4;play=0")
    check(title() == "The server dials out: the tunnel is up" and pg.locator("#stepcap .sc-cmd").count() == 1 and "not wired" in pg.locator("#stepcap .sc-cmd pre").first.text_content(),
          f"the tunnel step says no dash step sets it up yet ('{title()}')")
    go(V6 + ";vpn=v6pf-hoppy;step=all")
    check(drawn() == ["vpnsrv", "e_vpn_up", "e_vpn_run", "e_friend4"] and "Hoppy" in (text_of("vpnsrv") or "") and edge_text("e_vpn_up") == "VPN tunnel · IPv4 + IPv6 in",
          f"Hoppy: the server's tunnel only, IPv4 + IPv6 in; no direct way, no friend's VPN ({drawn()}, '{edge_text('e_vpn_up')}')")
    check(pg.get_attribute("#matrixlink", "href").endswith(";vpn=v6pf"), "◧: Hoppy is level v6pf")
    # FR157: your own small server (a VPS) under the same level, told like Hoppy
    vps = [v for v in OPT if v in ("v6pf-netcup", "v6pf-digitalocean", "v6pf-linode")]
    check(len(vps) == 3 and all(OPT[v]["group"] == "v6pf" and OPT[v]["side"] == "your server" and "set it up yourself" in OPT[v]["help"] for v in vps),
          f"three rented servers under 'Yes · IPv6 + port forwarding', each saying you set it up yourself ({vps})")
    go(V6 + ";vpn=v6pf-netcup;step=all")
    check(drawn() == ["vpnsrv", "e_vpn_up", "e_vpn_run", "e_friend4"] and "your own VPS" in (text_of("vpnsrv") or "") and pg.get_attribute("#matrixlink", "href").endswith(";vpn=v6pf"),
          f"netcup: the server's tunnel, its box 'your own VPS', level v6pf on ◧ ({drawn()}, '{text_of('vpnsrv')}')")
    go(V6 + ";vpn=v6pf-hoppy;step=all")
    pg.locator("#togglebar .tg", has_text="Scenario").locator("button", has_text="Restore a backup").click(); pg.wait_for_timeout(300)
    check(";scenario=restore;backup=own;vpn=v6pf-hoppy" in hsh() and has("vpnsrv"), f"another scenario keeps the provider ({hsh()})")   # (FR167: a restore link names where the backups go)
    pg.locator("#stepenter").click(); pg.wait_for_timeout(300)
    check("through the tunnel" in pg.locator("#stepcap .sc-body").text_content(), "the restore story's backup goes out through the tunnel")
    for _ in range(3): pg.locator("#stepnav button", has_text="⏭").click(); pg.wait_for_timeout(150)
    check(title() == "The tunnel again: the same address" and ";step=3" in hsh(), f"…and ends with the tunnel again, no fire wall ('{title()}', {hsh()})")
    # old links name a level: they open a provider of that level
    for old, new in (("v6", "v6-mullvad"), ("mullvad", "v6-mullvad"), ("pf", "pf-ovpn"), ("v6pf", "v6pf-hoppy")):
        go(V6 + f";vpn={old};step=all")
        check(hsh() == f"#{V6};vpn={new};step=all", f"an old link's vpn={old} opens {new} ({hsh()})")
    go("setup-map;method=usb;net=0c;reach=ipv6;name=buy;vpn=v6-proton")
    check(hsh() == "#setup-map;method=usb;net=0c;reach=ipv6;tor=on;name=buy;scenario=first;vpn=v6-proton;step=7" and has("vpnfriend"), f"a bought domain, USB stick, two routers: the same story ({hsh()})")
    # ---- the editor: the port-forward route — "Yes · IPv6" grayed, and why ----
    go(PF)
    check(btn().text_content() == "No VPN ▾" and hsh() == f"#{PFT};vpn=off;step=6", f"Port-forward on a box: 'No VPN ▾' ({hsh()})")
    opn(); L = {(k, v): off for k, v, off, _ in layout()}
    check([kv for kv, off in L.items() if off] == [("grp", "v6")] + [("opt", v) for v in OPT if OPT[v].get("group") == "v6"],
          f"'Yes · IPv6' and its six providers are grayed; port forwarding, both, No VPN are not ({[v for (k, v), off in L.items() if off]})")
    why = T["groupWhy"]["v6"]["reach"]["portfwd"]
    t = hover(head("v6"))
    check(t.startswith("Yes · IPv6 — not applicable here") and why in t and head("v6").evaluate("e => getComputedStyle(e).cursor") == "help", f"hovering the grayed header says why ('{t[:100]}…')")
    for v in ("v6-mullvad", "v6-route64"):
        t = hover(row(v))
        check(t.startswith("Yes · IPv6 — not applicable here") and why in t, f"hovering its provider {v} says the same ('{t[:60]}…')")
    row("v6-mullvad").click(); pg.wait_for_timeout(300)
    check(panel().count() == 1 and hsh() == f"#{PFT};vpn=off;step=6", "a grayed provider can't be picked: a click changes nothing")
    t = hover(head("pf"))
    check(t.startswith("Yes · port forwarding") and GRP["pf"]["help"] in t, "hovering a level that applies says what it gives")
    pg.keyboard.press("Escape")
    pick("pf-getastatic")
    check(hsh() == f"#{PFT};vpn=pf-getastatic;step=7" and title() == "A friend opens the link" and runners() == ["#ic-jazz", "#ic-mario"],
          f"GetAStatic picked: its last step, the friend through the VPN ({hsh()}, '{title()}', {runners()})")
    go(PF + ";vpn=pf-getastatic;step=all")
    check(drawn() == ["vpnsrv", "e_vpn_up", "e_vpn_run"] and "No router settings" in (text_of("pfwarn") or ""), f"…the whole view: the VPN does it — no router port-forward, no line to it; the note says so ({drawn()})")
    go(PF + ";vpn=v6pf-getpublicip;step=all")
    check(drawn() == ["vpnsrv", "e_vpn_up", "e_vpn_run"] and "GetPublicIP" in (text_of("vpnsrv") or "") and edge_text("e_vpn_up") == "VPN tunnel · IPv4 + IPv6 in", f"GetPublicIP there: IPv4 + IPv6 in ({drawn()})")
    go(PF + ";vpn=v6-mullvad")
    check(hsh() == f"#{PFT};vpn=off;step=6", f"a link with a provider this view grays opens it without a VPN ({hsh()})")
    # ---- the views where no level adds anything: the three levels grayed, No VPN the current one, the button says why ----
    for h, src in (("setup-map;method=cable;net=0a;reach=tailscale", T["naWhy"]["reach"]["tailscale"]), ("setup-map;method=cable;net=0a;reach=cloudflare;name=buy", T["naWhy"]["reach"]["cloudflare"]),
                   ("setup-map;method=cable;net=0a;reach=onion", T["naWhy"]["reach"]["onion"]), ("setup-map;method=vm;reach=ipv6;name=duckdns", T["naWhy"]["reach"]["ipv6"]["method"]["vm"]),
                   ("setup-map;method=vm;reach=portfwd;name=buy", T["naWhy"]["reach"]["portfwd"]["method"]["vm"]), ("setup-map;method=vm;reach=tailscale", T["naWhy"]["reach"]["tailscale"])):
        go(h + ";vpn=pf-ovpn")
        what = h.split(";", 1)[1]
        check("vpn=" not in hsh() and not has("vpnsrv") and not has("mullvad") and not has("vpnfriend"), f"{what}: a vpn= in the link is dropped, no VPN box ({hsh()})")
        t = hover(btn())
        check("na" in btn().get_attribute("class") and btn().text_content() == "No VPN ▾" and t.startswith("VPN — n/a here") and src in t, f"{what}: the button reads 'No VPN ▾', dimmed; hovering it says why ('{t[14:84]}…')")
        opn(); L = layout()
        check([v for k, v, off, _ in L if not off] == ["off"] and row("off").locator(".nm").text_content() == "✓ No VPN", f"{what}: open, every level and provider grayed; No VPN is the current one")
        t = hover(head("pf"))
        check(t.startswith("Yes · port forwarding — not applicable here") and src in t, f"{what}: hovering a grayed level gives the view's reason")
        t = hover(row("v6pf-hoppy"))
        check(t.startswith("Yes · IPv6 + port forwarding — not applicable here") and src in t, f"{what}: …and its providers too")
        row("off").click(); pg.wait_for_timeout(250)
        check(panel().count() == 0 and "vpn=" not in hsh(), f"{what}: No VPN clicked: the dropdown closes, nothing changes")
    # ---- the matrix twin: levels, not providers ----
    mgo = lambda h: (pg.goto("about:blank"), pg.goto("http://localhost:8099/index.html#" + h, wait_until="networkidle"), pg.wait_for_function("() => !!CATALOG"), pg.wait_for_timeout(300))
    cmd = lambda eid, setup, row: pg.evaluate("([e, s, r]) => cellCmd([...CATALOG.installs, ...CATALOG.reaches, ...CATALOG.tests].find(x => x.id === e), s, r ? CATALOG.reach_rows.find(x => x.id === r) : undefined)", [eid, setup, row])
    chips = lambda t: pg.locator(f'#toggles .nettab[data-t="{t}"]').all_text_contents()
    mgo(ml.split("#", 1)[1])
    check(chips("vpn") == LEVELS and pg.locator('#toggles .nettab.on[data-t="vpn"]').text_content() == "Yes · IPv6", f"the matrix offers the four levels (the dropdown's headers), 'Yes · IPv6' picked ({chips('vpn')})")
    check("✓" in pg.locator("#alignbanner").text_content() and "VPN" in pg.locator("#alignbanner").text_content(), "the banner: the matrix axes are the diagram's toggles, VPN among them (its levels)")
    c1 = cmd("L3.connect.desktop", "cable-0a", "ipv6-duckdns")
    check(c1.endswith(" --vpn v6") and c1.startswith("./dash run L3.connect.desktop --on cable-0a --reach ipv6 --name duckdns --net https"), f"an app-flow cell's command ends in --vpn v6: {c1}")
    check("--vpn" not in cmd("L3.connect.desktop", "vm", "ipv6-duckdns"), "the VM's cell has no VPN choice: no --vpn")
    check("--vpn" not in cmd("reach.ipv6-duckdns", "cable-0a", None) and "--vpn" not in cmd("install.cable", "cable-0a", None), "make-reachable and install commands take no --vpn (the box is set up the same)")
    tl = pg.locator("#toggles a.dlink.big").get_attribute("href")
    check(tl.endswith(";reach=ipv6;name=duckdns;scenario=first;vpn=v6"), f"▦ back to the diagram keeps the level ({tl})")
    pg.evaluate("""() => { const base = { id: 'L3.connect.desktop', method: 'cable-0a', reach_row: 'ipv6-duckdns', reach: 'ipv6', reach_name: 'duckdns', transport: 'https', env: 'local',
        status: 'pass', duration_s: 5, repo: 'r', commit: 'c', level: 'L3' };
      RECORDS.push({ ...base, run_id: 'vpn-t1', ts: '2026-11-12T10:00:00Z', vpn: 'v6', vpn_evidence: { mullvad: 'connected', vpn: 'v6', derived: true, client_ipv6: 'ok', relay: 'xx-yyy-wg-001', box_tunnel: false } },
                   { ...base, run_id: 'vpn-t2', ts: '2026-11-12T10:01:00Z', status: 'fail', vpn: 'off' }, { ...base, run_id: 'vpn-t3', ts: '2026-11-12T09:00:00Z', status: 'fail' },
                   { ...base, run_id: 'vpn-t4', ts: '2026-11-12T10:02:00Z', status: 'pass', vpn: 'pf', vpn_evidence: { mullvad: 'disconnected', vpn: 'pf', derived: false, box_tunnel: true } });
      buildCommitOptions(); render(); }""")
    cell = lambda: pg.locator('.cell[data-cell="L3.connect.desktop|cable-0a|ipv6-duckdns|local"]')
    check(cell().locator(".run").count() == 1 and "st-pass" in cell().locator(".run").first.get_attribute("class"), "'Yes · IPv6' picked: the cell shows the run at that level only")
    cell().click(); pg.wait_for_timeout(200)
    det = pg.locator("tr.details .detail").first.text_content()
    check("VPN level: v6" in det and "derived" in det and "IPv6 from that computer to the box: ok" in det, "its detail says the level, that dash derived it, and the IPv6 way out")
    pg.locator('#toggles .nettab[data-t="vpn"]', has_text="Yes · port forwarding").click(); pg.wait_for_timeout(300)
    check(pg.evaluate("location.hash").endswith(";vpn=pf") and cell().locator(".run").count() == 1 and cmd("L3.connect.desktop", "cable-0a", "ipv6-duckdns").endswith(" --vpn pf"),
          f"'Yes · port forwarding': the hash follows, the pf run shows, the command ends in --vpn pf ({pg.evaluate('location.hash')})")
    if not pg.locator("tr.details .detail").count(): cell().click(); pg.wait_for_timeout(200)   # (the cell stays unfolded across a level switch)
    check("a WireGuard tunnel on the box: true" in pg.locator("tr.details .detail").first.text_content(), "its detail names the box's tunnel")
    pg.locator('#toggles .nettab[data-t="vpn"]', has_text="No VPN").click(); pg.wait_for_timeout(300)
    check("st-fail" in cell().locator(".run").first.get_attribute("class") and "+1" in cell().text_content() and cmd("L3.connect.desktop", "cable-0a", "ipv6-duckdns").endswith(" --vpn off"),
          "No VPN: the two runs without a VPN (one recorded none: it went without); the command ends in --vpn off, written out")
    mgo("method=usb;net=0a;reach=portfwd;name=duckdns")
    check(chips("vpn") == [LEVELS[0], LEVELS[2], LEVELS[3]] and cmd("L3.connect.desktop", "usb-0a", "portfwd-duckdns").endswith(" --vpn off") and "--vpn" not in cmd("L3.connect.desktop", "vm", "portfwd-duckdns"),
          f"port-forward: three levels; its box cells end in --vpn off, the VM's in nothing ({chips('vpn')})")
    mgo("method=usb;net=0a;reach=tailscale")
    vg = pg.locator("#toggles .ctl", has_text="vpn")
    check(chips("vpn") == [] and "n/a" in vg.first.text_content() and pg.evaluate("SEL.vpn") is None, "Tailscale: the VPN group reads '— n/a'")
    print("page errors:", errs, "| total problems:", bad + len(errs)); b.close()
