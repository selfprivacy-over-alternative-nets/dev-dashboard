# ui_controls.py — FR154: the story's controls in the editor (localhost:8099). The buttons ⇤ ⏮ ⏪ ▶/⏸ ⏩ ⏭ ✕ are a bar of their own —
# since FR191 the side pane's top card, top-right of the canvas —, on the same pixels in every step and story (counted from the canvas's
# top: the toggles above it take one row or two, by view) whatever the text under them (short and long captions, dash commands,
# a selected box's ☐ in step), so a button can be clicked over and over without moving the mouse; space pauses where everything is
# and plays on; ← / → jump 2 s, held they go to the step before / after; ⇤ (FR165) goes back to step 0 and moves none of the six
# others. Never saves (aborts **/save**). Run from dev-dashboard.
import glob, re
from playwright.sync_api import sync_playwright
c = sorted(glob.glob("/nix/store/*playwright-chromium/chrome-linux64/chrome"))
bad = 0
def check(cond, what):
    global bad
    print(("ok   " if cond else "FAIL ") + what); bad += not cond
URL = "http://localhost:8099/flow.html#setup-map;"
TS = "method=cable;net=0a;reach=tailscale;scenario=first"
VIEWS = [TS, "method=cable;net=0a;reach=portfwd;name=duckdns", "method=cable;net=0a;reach=ipv6;name=buy;scenario=first;vpn=mullvad",
         "method=cable;net=0a;reach=cloudflare;name=buy;scenario=first"]   # Tailscale; port-forward (dash commands); the longest caption (vpb6); the shortest (cf4)
with sync_playwright() as p:
    b = p.chromium.launch(args=["--no-sandbox"], **({"executable_path": c[0]} if c else {})); pg = b.new_page(viewport={"width": 1500, "height": 900}); errs = []
    pg.on("pageerror", lambda e: errs.append(str(e))); pg.route("**/save**", lambda r: (errs.append("SAVE " + r.request.url), r.abort()))
    hsh = lambda: pg.evaluate("location.hash")
    stepno = lambda: (lambda m: int(m.group(1)) if m else None)(re.search(r";step=(\d+)", hsh()))
    boxes = lambda: pg.evaluate("() => { const t = document.getElementById('svg').getBoundingClientRect().top; return [...document.querySelectorAll('#stepnav .sc-ctl button')].map(b => { const r = b.getBoundingClientRect(); return [b.textContent, Math.round(r.x * 10) / 10, Math.round((r.y - t) * 10) / 10, Math.round(r.width), Math.round(r.height)]; }); }")   # (y: from the canvas's top)
    looks = lambda: pg.evaluate("() => { const c = document.getElementById('stepcap'), r = c.getBoundingClientRect(); return [Math.round(r.height), c.querySelector('.sc-body').textContent.length, c.querySelectorAll('.sc-cmd').length, !!c.querySelector('.sc-foot')]; }")
    clock = lambda: pg.evaluate("() => { const s = document.getElementById('svg'), bs = [...document.querySelectorAll('.actor [begin][fill=freeze]')].map(a => parseFloat(a.getAttribute('begin')));"
                                " return [s.animationsPaused(), s.getCurrentTime(), bs.length ? Math.min(...bs) : null]; }")   # the step's start = the begin of its run-once animations (not the fire's flicker loops)
    local = lambda: (lambda r: r[1] - r[2])(clock())
    def open_(hash_):
        pg.goto("about:blank"); pg.goto(URL + hash_, wait_until="networkidle"); pg.wait_for_timeout(350)

    # 1. the same pixels in every step of every story, whatever the caption holds
    ref, seen, moved = None, [], []
    for v in VIEWS:
        open_(v + ";step=0;play=0")
        first = stepno()
        for k in range(16):
            bx, lk = boxes(), looks()
            if ref is None: ref = bx
            seen.append(lk)
            if bx != ref: moved.append((v, stepno(), bx))
            pg.locator("#stepnav .sc-ctl button", has_text="⏭").click(); pg.wait_for_timeout(120)
            if stepno() == first: break
    hs = sorted({s[0] for s in seen})
    check(not moved and len(seen) >= 20 and len(hs) >= 4 and any(s[2] for s in seen) and any(not s[2] for s in seen),
          f"the seven buttons on the same pixels in {len(seen)} steps of {len(VIEWS)} stories — caption heights {hs[0]}–{hs[-1]} px, "
          f"texts {min(s[1] for s in seen)}–{max(s[1] for s in seen)} chars, with and without dash commands ({moved[:2]})")
    check([x[0] for x in ref] == ["⇤", "⏮", "⏪", "▶", "⏩", "⏭", "✕"] and len({x[3] for x in ref}) == 1, f"⇤ ⏮ ⏪ ▶/⏸ ⏩ ⏭ ✕, all as wide ({ref})")
    vw = pg.viewport_size
    check(ref[-1][1] + ref[-1][3] > vw["width"] - 40 and 0 < ref[-1][2] < 30, f"FR191: top-right of the canvas ({ref[-1]}, viewport {vw})")
    # ▶ ⏸ swap in place; a selected box's ☐ in step row goes above the buttons
    open_(TS + ";step=1;play=0"); b0 = boxes()
    pg.locator("#stepnav .sc-ctl button").nth(3).click(); pg.wait_for_timeout(150)
    check(boxes()[3][0] == "⏸" and [x[1:] for x in boxes()] == [x[1:] for x in b0], "▶ → ⏸ in place, nothing moves")
    pg.locator("#stepnav .sc-ctl button").nth(3).click(); pg.wait_for_timeout(150)
    pg.click("#fit"); pg.wait_for_timeout(250)
    cap = pg.locator("#stepcap").bounding_box()
    nb = pg.evaluate("""cap => [...document.querySelectorAll('#nodes > .node[data-id]')].map(n => n.getBoundingClientRect()).map(r => [r.x + r.width / 2, r.y + r.height / 2])
                         .find(([x, y]) => x > 0 && y > 130 && y < innerHeight - 40 && x < innerWidth && !(x > cap.x && y > cap.y))""", cap)
    pg.mouse.click(nb[0], nb[1]); pg.wait_for_timeout(200)
    check(looks()[3] and boxes() == b0, f"with a box selected (☐ in step shown) the buttons stay put ({looks()})")
    pg.keyboard.press("Escape"); pg.wait_for_timeout(100)
    # smashing: clicks on one spot, the mouse never moved — each one takes the next step
    open_(TS + ";step=0;play=0")
    nx = [x for x in boxes() if x[0] == "⏭"][0]; px = [x for x in boxes() if x[0] == "⏮"][0]; top = pg.evaluate("document.getElementById('svg').getBoundingClientRect().top")
    for _ in range(4): pg.mouse.click(nx[1] + nx[3] / 2, top + nx[2] + nx[4] / 2); pg.wait_for_timeout(60)
    a4 = stepno()
    for _ in range(3): pg.mouse.click(px[1] + px[3] / 2, top + px[2] + px[4] / 2); pg.wait_for_timeout(60)
    check(a4 == 4 and stepno() == 1, f"⏭ clicked 4× fast on one spot: step 4 ({a4}); ⏮ 3× fast: step 1 ({stepno()})")

    # FR165: ⇤ = back to step 0 in one click, from anywhere in the story, paused or playing as it was; it adds a button on the left
    # of ⏮ and moves none of the six others (taken out of the row, they stay on the same pixels)
    open_(TS + ";step=4;play=0"); b4 = boxes(); fb = pg.locator("#stepnav .sc-ctl button", has_text="⇤")
    tip = fb.get_attribute("title"); fb.click(); pg.wait_for_timeout(150)
    check(stepno() == 0 and hsh().endswith(";play=0") and clock()[0] and tip.startswith("to the start (0 "), f"⇤ from step 4: step 0, still paused ({hsh()}, {tip!r})")
    pg.locator("#stepnav .sc-ctl button", has_text="⇤").click(); pg.wait_for_timeout(150)
    check(stepno() == 0 and boxes() == b4, f"⇤ in step 0 stays in step 0, the buttons where they were ({hsh()})")
    pg.evaluate("() => [...document.querySelectorAll('#stepnav .sc-ctl button')].find(b => b.textContent === '⇤').remove()")
    check(boxes() == b4[1:], f"without ⇤ the six others are on the very same pixels ({boxes()[0]} = {b4[1]})")
    open_(TS + ";step=3"); pg.locator("#stepnav .sc-ctl button", has_text="⇤").click(); pg.wait_for_timeout(300)
    check(stepno() == 0 and not clock()[0] and local() < 1.0, f"⇤ while playing: step 0, playing from its start ({hsh()}, {local():.2f} s)")

    # 2. space: pause where everything is, space again: play on
    open_(TS + ";step=1")
    pg.wait_for_timeout(1500)
    pg.keyboard.press("Space"); pg.wait_for_timeout(100)
    t1 = clock(); r1 = pg.evaluate("() => { const u = document.querySelector('.actor use'); const r = u.getBoundingClientRect(); return [r.x, r.y]; }")
    pg.wait_for_timeout(700)
    t2 = clock(); r2 = pg.evaluate("() => { const u = document.querySelector('.actor use'); const r = u.getBoundingClientRect(); return [r.x, r.y]; }")
    check(t1[0] and t2[0] and abs(t2[1] - t1[1]) < 1e-6 and r1 == r2 and hsh().endswith(";play=0") and boxes()[3][0] == "▶",
          f"space pauses at once, {t1[1] - t1[2]:.2f} s into the step: the clock and the runner stand still ({r1} → {r2}), ▶ offered, ;play=0")
    pg.keyboard.press("Space"); pg.wait_for_timeout(600)
    t3 = clock()
    check(not t3[0] and t3[1] - t2[1] > 0.4 and stepno() == 1 and boxes()[3][0] == "⏸" and ";play=" not in hsh(),
          f"space again plays on from there ({t2[1] - t2[2]:.2f} → {t3[1] - t3[2]:.2f} s, step {stepno()})")
    pg.keyboard.press("Space"); pg.wait_for_timeout(100)
    # a focused button is not pressed by space as well
    tg0 = hsh(); pg.evaluate("() => document.querySelector('#togglebar .seg button:not(.on)').focus()")
    pg.keyboard.press("Space"); pg.wait_for_timeout(200)
    check(hsh().replace(";play=0", "") == tg0.replace(";play=0", "") and not clock()[0], f"with a toggle button focused, space only plays on — the view stays ({hsh()})")
    pg.keyboard.press("Space"); pg.wait_for_timeout(100)
    # holding space: one pause, not a flicker
    pg.keyboard.down("Space"); pg.evaluate("() => document.body.dispatchEvent(new KeyboardEvent('keydown', { key: ' ', code: 'Space', repeat: true, bubbles: true }))"); pg.keyboard.up("Space"); pg.wait_for_timeout(100)
    check(not clock()[0], "a repeated space (key held) doesn't toggle again")

    # 3. ← / →: a press jumps 2 s, held = the step before / after
    open_(TS + ";step=2;play=0"); pg.keyboard.press("ArrowRight"); pg.wait_for_timeout(150); l0 = local()
    pg.keyboard.press("ArrowRight"); pg.wait_for_timeout(150); l1 = local()
    pg.keyboard.press("ArrowLeft"); pg.wait_for_timeout(150); l2 = local()
    check(stepno() == 2 and abs(l0 - 2) < 0.1 and abs(l1 - 4) < 0.1 and abs(l2 - 2) < 0.1 and clock()[0], f"→ ahead 2 s, → again 4 s, ← back to 2 s, still paused in step 2 ({l0:.2f}, {l1:.2f}, {l2:.2f})")
    for _ in range(3): pg.keyboard.press("ArrowRight"); pg.wait_for_timeout(40)
    check(abs(local() - 8) < 0.15 or stepno() == 3, f"→ pressed 3× fast: 3 jumps ({stepno()}, {local():.2f} s)")
    open_(TS + ";step=2;play=0"); pg.keyboard.press("ArrowRight"); pg.wait_for_timeout(100)
    pg.keyboard.down("ArrowRight"); pg.wait_for_timeout(650); pg.keyboard.up("ArrowRight"); pg.wait_for_timeout(150)
    check(stepno() == 3 and abs(local()) < 0.1 and clock()[0], f"→ held: step 3 from its start, still paused ({hsh()}, {local():.2f} s)")
    pg.keyboard.down("ArrowLeft"); pg.wait_for_timeout(650); pg.keyboard.up("ArrowLeft"); pg.wait_for_timeout(150)
    check(stepno() == 2 and abs(local()) < 0.1, f"← held: step 2 from its start ({hsh()}, {local():.2f} s)")
    pg.keyboard.down("ArrowRight"); pg.wait_for_timeout(1650); pg.keyboard.up("ArrowRight"); pg.wait_for_timeout(1200)
    check(stepno() == 4, f"→ held 1.65 s: two steps on (step 4), and no more once let go ({hsh()})")
    open_(TS + ";step=0;play=0"); pg.keyboard.down("ArrowLeft"); pg.wait_for_timeout(650); pg.keyboard.up("ArrowLeft"); pg.wait_for_timeout(150)
    check(stepno() == 6, f"← held in step 0 goes round to the last step, like ⏮ ({hsh()})")
    open_(TS + ";step=1"); pg.keyboard.down("ArrowRight"); pg.wait_for_timeout(650); pg.keyboard.up("ArrowRight"); pg.wait_for_timeout(300)
    check(stepno() == 2 and not clock()[0] and local() < 1.0, f"→ held while playing: step 2, playing from its start ({hsh()}, {local():.2f} s)")
    # the whole view (no step): the keys are left alone
    open_(TS + ";step=all"); h0 = hsh(); pg.keyboard.press("ArrowRight"); pg.keyboard.press("Space"); pg.wait_for_timeout(150)
    check(hsh() == h0 and pg.locator("#stepcap").is_hidden(), f"in the whole view the keys do nothing ({hsh()})")
    print("page errors:", errs, "| total problems:", bad)
    b.close()
