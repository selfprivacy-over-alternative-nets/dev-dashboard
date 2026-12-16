# ui_steps.py — FR124–FR128, FR137: click through the step UI in the editor (localhost:8099): ▶ step by step, ⏮ ⏭ ✕, ⏸ / ▶ (stops the
# clock at once), ⏪ / ⏩ (click = 2 s, hold = 4×, across steps), ☐ in step on a selected box (then undone), the hash, the
# gate lights per step and the step clock. Never saves (aborts **/save**). Run from dev-dashboard.
import glob, importlib.util, json, re, sys
from playwright.sync_api import sync_playwright
c = sorted(glob.glob("/nix/store/*playwright-chromium/chrome-linux64/chrome"))
bad = 0
def plan_at(i):   # a step's plan from the static renderer (parity_steps.py: the editor plans alike) — (the story's lengths, the step's plan)
    spec = importlib.util.spec_from_file_location("g", "docs/gen_flow_svg.py"); G = importlib.util.module_from_spec(spec); sys.path.insert(0, "docs"); spec.loader.exec_module(G)
    G.default_state = lambda t: {"method": "cable", "net": "0a", "reach": "tailscale", "scenario": "first", "step": i}   # (FR139: a Tailscale view is in a scenario)
    got, orig = {}, G.step_plans
    G.step_plans = lambda *a, **k: got.setdefault("sp", orig(*a, **k))
    G.render(json.load(open("docs/diagrams/setup-map.json")))
    return got["sp"]["durs"], got["sp"]["P"]
DURS, P6 = plan_at(6)   # FR136 / FR177: the last step (the friend, step 6 since tscli) — its length and when Jazz opens the book
T6, READ6 = DURS[6], P6["reads"][0]["t"]
W3 = plan_at(3)[1]["writes"][0]["t"]   # FR129: when Yoshi writes the book in the phonebook step (FR175: he takes the ladder down first)
def check(cond, what):
    global bad
    print(("ok   " if cond else "FAIL ") + what); bad += not cond
with sync_playwright() as p:
    b = p.chromium.launch(args=["--no-sandbox"], **({"executable_path": c[0]} if c else {})); pg = b.new_page(viewport={"width": 1500, "height": 900}); errs = []
    pg.on("pageerror", lambda e: errs.append(str(e))); pg.route("**/save**", lambda r: (errs.append("SAVE " + r.request.url), r.abort()))
    pg.goto("http://localhost:8099/flow.html#setup-map;method=cable;net=0a;reach=tailscale", wait_until="networkidle"); pg.wait_for_timeout(400)
    cnt = lambda: pg.evaluate("() => [document.querySelectorAll('#nodes > .node[data-id]').length, document.querySelectorAll('.edge[data-edge]:not(.gatehouse)').length]")
    hsh = lambda: pg.evaluate("location.hash")
    # the step clock: the page's clock minus the step's start (= the begin of the step's own animations)
    clock = lambda: pg.evaluate("() => { const s = document.getElementById('svg'), a = document.querySelector('.actor animateMotion, .actor animate, .pb-anim animate');"
                                " return [s.animationsPaused(), s.getCurrentTime(), a ? parseFloat(a.getAttribute('begin')) : null]; }")
    local = lambda: (lambda r: r[1] - r[2])(clock())
    def hold(label, ms):   # press and hold a caption button
        bb = pg.locator("#stepnav button", has_text=label).bounding_box()
        pg.mouse.move(bb["x"] + bb["width"] / 2, bb["y"] + bb["height"] / 2); pg.mouse.down(); pg.wait_for_timeout(ms); pg.mouse.up(); pg.wait_for_timeout(150)
    click = lambda label: (pg.locator("#stepnav button", has_text=label).click(), pg.wait_for_timeout(150))
    # FR137: the steps are run from the caption bottom-right only — no Steps group in the top bar any more
    check(pg.locator("#togglebar .tg", has_text="Steps").count() == 0, "no Steps group in the toggle bar")
    stepno = lambda: (lambda m: int(m.group(1)) if m else None)(re.search(r";step=(\d+)", hsh()))
    # FR148: a link without a step opens the story at its last step (playing); the friend's step starts with Jazz on his way, Mario home
    # already (the hand-over and Mario's way home are in the share step)
    t0 = pg.locator("#stepcap b").text_content() if pg.locator("#stepcap b").count() else None
    check(stepno() == 6 and t0 == "A friend opens the link" and not clock()[0], f"first sight = the last step, playing ({hsh()}, '{t0}')")
    mario_still = pg.evaluate("() => { const u = document.querySelector('.actor use[href=\"#ic-mario\"]'), R = u && u.closest('.actor > g'); return !!R && !R.querySelector(':scope > animateMotion'); }")
    jazz_in = pg.evaluate("() => !!document.querySelector('.actor use[href=\"#ic-jazz\"]')")
    check(mario_still and jazz_in, f"step 6: Mario stands at home from the start (no walk), Jazz is there from the start (Mario still {mario_still}, Jazz {jazz_in})")
    pg.goto("about:blank"); pg.goto("http://localhost:8099/flow.html#setup-map;method=cable;net=0a;reach=tailscale;step=5;play=0", wait_until="networkidle"); pg.wait_for_timeout(300)
    check(pg.evaluate("() => !!document.querySelector('.actor use[href=\"#ic-jazz\"]')"), "step 5 (share): Jazz comes out of the phone and takes the address there")
    pg.goto("about:blank"); pg.goto("http://localhost:8099/flow.html#setup-map;method=cable;net=0a;reach=tailscale;step=all", wait_until="networkidle"); pg.wait_for_timeout(400)
    check(pg.locator("#stepcap").is_hidden() and pg.locator("#stepenter").is_visible() and hsh().endswith(";step=all"), f"…;step=all: the whole view, no caption, a '▶ step by step' button ({hsh()})")
    playbtn = lambda: pg.locator("#stepnav .sc-ctl button").nth(3)   # ⇤ ⏮ ⏪ ▶/⏸ ⏩ ⏭ ✕ (FR154: the caption's last row; ⇤ FR165)
    def go(i):   # to step i: into the steps from the whole view, then ⏭ / ⏮ (round and round)
        if pg.locator("#stepcap").is_hidden():
            pg.locator("#stepenter").click(); pg.wait_for_timeout(200)
        for _ in range(8):
            if stepno() == i: return
            click("⏭" if (i - stepno()) % 7 <= 3 else "⏮"); pg.wait_for_timeout(100)
    full = cnt()
    pg.locator("#stepenter").click(); pg.wait_for_timeout(200)
    check(hsh().endswith(";step=0"), f"▶ step by step: step 0 ({hsh()})")
    titles = []
    for _ in range(7):
        titles.append(pg.locator("#stepcap b").text_content()); click("⏭")
    check(len(set(titles)) == 7 and stepno() == 0, f"⏭ goes through the 7 steps and round to step 0 ({titles})")
    click("⏮")
    check(stepno() == 6, f"⏮ from step 0 goes round to step 6 ({hsh()})")
    go(2)
    check(hsh().endswith(";step=2"), "hash gets ;step=2")
    check(cnt() == [5, 5], f"step 2 (install) shows 5 boxes + 5 lines (got {cnt()})")   # (FR183: the warning box is in the side pane, not a box)
    wn = pg.evaluate("() => [...document.querySelectorAll('#warnings .warn')].map(w => w.dataset.id)")
    check(wn == ["tswarn"] and pg.locator("#sidepane").is_visible(), f"FR183: the warning is a card in the side pane ({wn})")
    # FR191: from the top the navigation, the step's text right under it, the warnings at the bottom right
    lay = pg.evaluate("""() => { const r = (id) => document.getElementById(id).getBoundingClientRect(), p = r('sidepane');
      return { nav: r('stepnav').top - p.top, gap: r('sp-body').top - r('stepnav').bottom, cap: r('sp-body').bottom <= r('sp-warn').top, foot: p.bottom - r('sp-warn').bottom }; }""")
    check(abs(lay["nav"]) < 1 and abs(lay["gap"] - 8) < 1 and lay["cap"] and abs(lay["foot"]) < 1, f"FR191: navigation on top, the step's text under it, the warnings at the bottom ({lay})")
    col = pg.evaluate("() => [...document.querySelectorAll('#warnings .warn')].map(w => [w.dataset.cost, getComputedStyle(w.querySelector('.wn-head')).color, w.querySelector('svg.wn-edge path').getAttribute('stroke')])")
    check(col == [["central", "rgb(255, 164, 92)", "#f97316"]], f"FR192: Tailscale's warning is orange — a company ({col})")
    check(pg.locator("#stepcap b").text_content() == "Install, then register at Tailscale", "caption title")
    check([t for t in pg.locator("#stepnav .sc-ctl button").all_text_contents()] == ["⇤", "⏮", "⏪", "⏸", "⏩", "⏭", "✕"], f"caption controls {pg.locator('#stepnav .sc-ctl button').all_text_contents()}")
    check(playbtn().text_content() == "⏸" and not clock()[0], "playing by default (⏸ offered, the clock runs)")
    # FR128: ⏸ stops everything at once — not at the end of the step
    pg.wait_for_timeout(1200)
    playbtn().click(); pg.wait_for_timeout(200)
    c1 = clock(); pg.wait_for_timeout(800); c2 = clock()
    check(c1[0] and c2[1] == c1[1] and 0.9 < c1[1] - c1[2] < 2.5, f"⏸ freezes at once: paused {c1[0]}, step clock {c1[1] - c1[2]:.2f} s and still {c2[1] - c2[2]:.2f} s 0.8 s later")
    check(playbtn().text_content() == "▶" and hsh().endswith(";step=2;play=0"), f"paused: ▶ offered, hash {hsh()}")
    check(pg.locator(".actor animateMotion").count() >= 1, "the runner is drawn")
    # FR128: ⏪ / ⏩ — a click = 2 s, held = 4× (paused), across steps
    l0 = local(); click("⏩")
    check(abs(local() - (l0 + 2)) < 0.05 and hsh().endswith(";step=2;play=0"), f"⏩ click: 2 s ahead ({l0:.2f} → {local():.2f} s), still step 2, still paused")
    click("⏪")
    check(abs(local() - l0) < 0.05, f"⏪ click: 2 s back ({local():.2f} s)")
    hold("⏩", 1250); l1 = local()
    check(2.5 < l1 - l0 < 5.0 and clock()[0], f"⏩ held 1.25 s: {l1 - l0:.2f} s further (4× after the first 0.25 s), still paused")
    hold("⏪", 1250); l2 = local()
    check(2.5 < l1 - l2 < 5.0, f"⏪ held 1.25 s: {l1 - l2:.2f} s back (backwards at 4×)")
    click("⏭"); click("⏮")
    check(stepno() == 2 and abs(local()) < 0.05 and clock()[0], f"a step chosen while paused (⏭ ⏮) starts at its start ({local():.2f} s) and stays paused")
    click("⏪")
    check(hsh().endswith(";step=1;play=0") and abs(local() - (DURS[1] - 2)) < 0.3, f"⏪ at the start of step 2 goes back into step 1, 2 s before its end ({hsh()}, {local():.2f} s)")
    click("⏩")
    check(hsh().endswith(";step=2;play=0") and abs(local()) < 0.05, f"⏩ from there is the start of step 2 again ({local():.2f} s)")
    go(0); click("⏪")
    check(hsh().endswith(";step=0;play=0") and abs(local()) < 0.05, "⏪ stops at the story's start")
    go(3)
    check(hsh().endswith(";step=3;play=0") and cnt() == [6, 6], f"step 3 (6 boxes + 6 lines, got {cnt()}; still paused)")
    who = pg.evaluate("() => [...document.querySelectorAll('.actor use')].map(u => u.getAttribute('href')).filter(h => /mario|yoshi/.test(h))")
    still = pg.evaluate("() => { const u = document.querySelector('.actor use[href=\"#ic-mario\"]'), R = u && u.closest('.actor > g'); return !!R && !R.querySelector(':scope > animateMotion'); }")
    check(still and "#ic-yoshi" in who, f"step 3: Mario stands where step 2 left him, Yoshi comes out of the Tailscale cloud ({who})")
    # FR129: in the phonebook step the book is written once — when Yoshi is there (W3 into the step; FR175: he takes the ladder down first); no gate lights yet
    b2 = pg.evaluate("() => { const a = document.querySelector('.node[data-id=\"tsbook\"] animate'); return [a && a.getAttribute('begin'), a && a.getAttribute('repeatCount'), document.getElementById('svg').getCurrentTime()]; }")
    check(b2[0] is not None and abs(float(b2[0].rstrip("s")) - (b2[2] + W3)) < 0.4 and b2[1] == "1", f"step 3's book plays once, from when Yoshi writes it (begin {b2[0]}, step start {b2[2]:.2f} s + {W3:.1f}, repeatCount {b2[1]})")
    check(pg.locator(".gatehouse .gh-anim").count() == 0, "step 3: no lights at the router's gates (nobody comes in yet)")
    go(2)
    check(pg.locator(".gatehouse .gh-anim").count() == 0 and pg.locator(".gatehouse").count() == 1, "step 2: the gates are drawn but no light goes through e_ts_up, none bounces off the fire wall")
    # ☐ in step: select the server (in step 2), take it out, put it back
    pg.locator('.node[data-id="server"]').first.click(); pg.wait_for_timeout(150)
    m = pg.locator("#stepmember")
    check(m.text_content() == "☑ in step" and m.is_enabled(), f"selected server shows '{m.text_content()}' (in the caption, FR137)")
    m.click(); pg.wait_for_timeout(200)
    check(cnt()[0] == 4 and m.text_content() == "☐ in step", f"server taken out of step 2 (boxes {cnt()[0]}, button '{m.text_content()}')")
    check(pg.evaluate("document.body.classList.contains('dirty')"), "the diagram is marked dirty (not saved)")
    m.click(); pg.wait_for_timeout(200)
    check(cnt()[0] == 5 and m.text_content() == "☑ in step", "server put back")
    # FR137: a double-click on the caption edits it in place; Esc drops it, Enter keeps it; typing doesn't reach the editor's keys
    body = pg.locator("#stepcap .sc-body"); cap0 = body.text_content()
    body.dblclick(); pg.wait_for_timeout(150)
    check(body.get_attribute("contenteditable") == "true", "double-click: the caption is editable")
    pg.keyboard.press("Backspace"); pg.keyboard.type("x"); pg.keyboard.press("Escape"); pg.wait_for_timeout(200)
    check(pg.locator("#stepcap .sc-body").text_content() == cap0 and cnt()[0] == 5, "Esc drops the edit; Backspace while typing deleted nothing (the server is still there)")
    pg.locator("#stepcap .sc-body").dblclick(); pg.wait_for_timeout(150)
    pg.keyboard.type("A new caption"); pg.keyboard.press("Enter"); pg.wait_for_timeout(200)
    check(pg.locator("#stepcap .sc-body").text_content() == "A new caption" and pg.locator("#stepcap .sc-body").get_attribute("contenteditable") != "true",
          f"Enter keeps it ({pg.locator('#stepcap .sc-body').text_content()!r})")
    pg.locator("#stepcap .sc-body").dblclick(); pg.wait_for_timeout(150)
    pg.keyboard.type(cap0); pg.keyboard.press("Enter"); pg.wait_for_timeout(200)
    check(pg.locator("#stepcap .sc-body").text_content() == cap0, "…and the old caption back the same way")
    click("✕")
    check(hsh().endswith(";step=all") and cnt() == full and pg.locator("#stepcap").is_hidden() and pg.locator("#stepenter").is_visible(), f"✕ = the whole view again, ;step=all ({hsh()}, {cnt()} vs {full})")
    check(pg.locator(".gatehouse .gh-anim").count() == 2 and pg.locator(".pb-anim animate[begin]").count() == 0 and not clock()[0], "the whole view keeps its gate lights, its own clock, and runs")
    # FR136: the book opens only to be written (step 2) or read (step 5) — shut and still in steps 3 and 4
    for lbl in ("4 backup", "5 share"):
        go(int(lbl[0]))
        n = pg.evaluate("() => document.querySelectorAll('.node[data-id=\"tsbook\"] animate, .node[data-id=\"tsbook\"] animateTransform, .pb-lights animateMotion').length")
        check(n == 0, f"step {lbl}: the book stays shut ({n} animations)")
    # ⏩ goes round: from the end of step 6 into step 0
    go(6)
    check(hsh().endswith(";step=6;play=0") and clock()[0], "step 6 (friend), paused")
    n6 = int(T6 // 2) + 1   # FR136: step 6 lasts T6 s (Jazz's trip)
    for _ in range(n6):
        click("⏩")
    check(hsh().endswith(";step=0;play=0") and abs(local() - (2 * n6 - T6)) < 0.3, f"⏩ past the end of step 6 ({T6:.2f} s, {n6} clicks) goes round into step 0 ({hsh()}, {local():.2f} s)")
    # FR125: playing, the last step (its script + fade) hands over to step 0 by itself; ▶ runs the clock on
    go(6)
    playbtn().click(); pg.wait_for_timeout(200)
    check(hsh().endswith(";step=6") and playbtn().text_content() == "⏸" and not clock()[0], "▶: step 6 plays, the clock runs")
    check(pg.locator(".gatehouse .gh-anim").count() == 1, "step 6 (visitors): the stranger at the gates (Jazz takes your friend's way through the tunnel, FR136)")
    who5 = pg.evaluate("() => [...document.querySelectorAll('.actor use')].map(u => u.getAttribute('href')).filter(h => /mario|yoshi|jazz/.test(h))")
    check("#ic-jazz" in who5 and "#ic-mario" in who5, f"step 6: Mario and Jazz ({who5})")
    # FR136: the book plays once, from when Jazz looks the name up
    b5 = pg.evaluate("() => { const a = document.querySelector('.node[data-id=\"tsbook\"] animate'); return [a && a.getAttribute('begin'), a && a.getAttribute('repeatCount'), document.getElementById('svg').getCurrentTime()]; }")
    check(b5[0] is not None and abs(float(b5[0].rstrip("s")) - (b5[2] + READ6)) < 0.5 and b5[1] == "1", f"step 6's book plays once, from when Jazz looks it up (begin {b5[0]}, now {b5[2]:.2f} s + {READ6:.2f}, repeatCount {b5[1]})")
    pg.wait_for_timeout(int((T6 + 0.6) * 1000))
    check(hsh().endswith(";step=0"), f"…and {T6 + 0.6:.1f} s later it is step 0 ({hsh()})")
    playbtn().click(); pg.wait_for_timeout(200)
    pg.goto("about:blank"); pg.goto("http://localhost:8099/flow.html#setup-map;method=cable;net=0a;reach=onion;step=1", wait_until="networkidle")   # a new load (a fragment change alone does not reload); FR152: .onion is the route without a story now
    pg.wait_for_timeout(300)
    check(pg.locator("#stepenter").is_hidden() and pg.locator("#stepcap").is_hidden() and ";step=" not in hsh(), "a view without steps: no step-by-step button, no caption, step dropped from the hash")
    # FR152: a step's commands under its caption — one monospace line each, with a copy button; by-hand steps show none
    pg.context.grant_permissions(["clipboard-read", "clipboard-write"], origin="http://localhost:8099")
    pg.goto("about:blank"); pg.goto("http://localhost:8099/flow.html#setup-map;method=usb;net=0a;reach=portfwd;name=duckdns;step=1;play=0", wait_until="networkidle"); pg.wait_for_timeout(300)
    cmds = pg.locator("#stepcap .sc-cmd pre").all_text_contents()
    check(cmds == ["./dash run install --to-usb <USB_STICK_PATH> --domain <NAME>.duckdns.org"], f"usb-0a port-forward step 1: the new user's install line (req 190) ({cmds})")
    pg.locator("#stepcap .sc-cmd button").first.click(); pg.wait_for_timeout(200)
    check(pg.evaluate("() => navigator.clipboard.readText()") == cmds[0], "its copy button puts the whole command on the clipboard")
    pg.goto("about:blank"); pg.goto("http://localhost:8099/flow.html#setup-map;method=usb;net=0a;reach=portfwd;name=duckdns;play=0", wait_until="networkidle"); pg.wait_for_timeout(300)
    cmds = pg.locator("#stepcap .sc-cmd pre").all_text_contents()
    check(";step=5" in hsh() and len(cmds) == 2 and cmds[0].startswith("./dash run L3.connect.desktop L3.login.desktop ") and cmds[1].startswith("./dash run L3.addremove.desktop --on usb-0a ")
          and all(" --reach portfwd --name duckdns --net https --ip <BOX_LAN_IP> --key <SSH_KEY> --token <API_TOKEN>" in x for x in cmds), f"the last step (the friend's call): the two L3 lines ({cmds})")
    pg.goto("about:blank"); pg.goto("http://localhost:8099/flow.html#setup-map;method=usb;net=0a;reach=portfwd;name=duckdns;step=0;play=0", wait_until="networkidle"); pg.wait_for_timeout(300)
    check(pg.locator("#stepcap .sc-cmd").count() == 0, "step 0 (the account, by hand): no command line")
    print("page errors:", errs, "| total problems:", bad + len(errs)); b.close()
