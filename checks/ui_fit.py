# ui_fit.py — FR190: a diagram opens FITTED: its outermost drawn points (the boxes and the lines, their labels; not what moves) 2 % of the
# canvas's height from its top, 1 % from its bottom, 2 % of the free width from its left and from the side pane (with its ▸) — whichever
# pair is reached first sets the zoom; the other way it is centred (sideways) or starts at the top. In a story it frames the last step.
# A view you moved yourself comes back when the page is opened again — while the same ./dash serve runs (the view is stamped with
# /api/ping's `start`); with another start it opens fitted again. ⤢ fit forgets it; a resized window refits a view you did not move.
#
# The margins are measured in the PICTURE, as you see it: a screenshot of the canvas with its grid dots, the side pane and what moves
# hidden — the drawing's own pixels, never the page's own sums (getBoundingClientRect once counted in Firefox what is not drawn, and a
# check that measures the way the page measures cannot see that). They are measured in Chromium AND in Firefox (the one people use):
# Firefox = nixpkgs' firefox + geckodriver (selenium), skipped with a note when they are not in the nix store:
#     nix build --no-link nixpkgs#firefox nixpkgs#geckodriver
# Never saves (aborts **/save** in Chromium; Firefox only opens views). Run from dev-dashboard with `./dash serve 8099` running.
import glob, io, json, re, time
import numpy as np
from PIL import Image
from playwright.sync_api import sync_playwright
c = sorted(glob.glob("/nix/store/*playwright-chromium/chrome-linux64/chrome"))
bad = 0
def same(a, b):   # two views (the viewport's transforms) alike to half a pixel: text measures a hair differently at another zoom
    x, y = (list(map(float, re.findall(r"-?[\d.]+(?:e-?\d+)?", t))) for t in (a, b))
    return len(x) == len(y) == 3 and abs(x[0] - y[0]) < 0.5 and abs(x[1] - y[1]) < 0.5 and abs(x[2] - y[2]) < 0.001
def check(cond, what):
    global bad
    print(("ok   " if cond else "FAIL ") + what); bad += not cond
URL = "http://localhost:8099/flow.html#setup-map;"
VIEWS = ["method=usb;net=0d;reach=tailscale;tor=on;scenario=first;step=6;play=0",   # the user's example (next_steps6.md): its last step
         "method=usb;net=0d;reach=cloudflare;name=buy;tor=on;scenario=first;step=all;play=0",   # a whole view
         "method=cable;net=0a;reach=portfwd;name=duckdns;scenario=first;play=0"]   # a story at its last step (no step= in the link)
EARLY = "method=usb;net=0d;reach=tailscale;tor=on;scenario=first;step=4;play=0"   # an earlier step of the first: framed as its last (VIEWS[0])
SIZES = [(1920, 950), (1500, 900), (2560, 1300), (1280, 1000)]   # (1920 × 950: a maximized browser on a 1920 × 1080 screen)
BG = np.array([0x0b, 0x0e, 0x14])   # var(--bg)
# hide what is not the drawing (the grid dots, the side pane, what moves) and say where the free room is: the canvas, and the side pane's
# left edge (its ▸ included) when it holds a step or warnings, else the top band its buttons and legend take
PREP = """() => {
  let st = document.getElementById("fit-test-css");
  if (!st) { st = document.createElement("style"); st.id = "fit-test-css"; document.head.appendChild(st); }
  st.textContent = "#svg { background: #0b0e14 !important; } #sidepane, #sidepane * { visibility: hidden !important; } "
    + ".actor, .usb-trip, .gh-anim, .pb-anim, .handle, .actor * { visibility: hidden !important; }";
  document.getElementById("svg").pauseAnimations();
  const s = document.getElementById("svg").getBoundingClientRect(), p = document.getElementById("sidepane"), big = !p.hidden && !p.classList.contains("collapsed")
    && (!document.getElementById("warnings").hidden || !document.getElementById("stepcap").hidden);
  const right = big ? Math.min(p.getBoundingClientRect().left, document.getElementById("sidetoggle").getBoundingClientRect().left) : s.right;
  const top = big ? s.top : Math.max(s.top, ...["sidetoggle", "stepnav", "stepenter", "sp-warn"].map((i) => { const b = document.getElementById(i).getBoundingClientRect(); return b.height ? b.bottom + 4 : 0; }));
  return { s: [s.left, s.top, s.right, s.bottom], right, top, t: document.getElementById("viewport").getAttribute("transform") };
}"""
UNPREP = """() => { const st = document.getElementById("fit-test-css"); if (st) st.remove(); document.getElementById("svg").unpauseAnimations(); }"""
def margins(png, g):
    a = np.asarray(Image.open(io.BytesIO(png)).convert("RGB")).astype(int)
    L, T, R, B = (int(round(v)) for v in g["s"])
    reg = a[T:B, L:R]; ink = np.abs(reg - BG).max(axis=2) > 24
    ys, xs = np.where(ink)
    if not len(xs): return None
    H, right, top = B - T, int(round(g["right"] - L)), int(round(g["top"] - T))
    return {"top": int(ys.min()) - top, "bottom": H - 1 - int(ys.max()), "left": int(xs.min()), "right": right - 1 - int(xs.max()), "H": H, "W": right,
            "spill": int(ink[:, right:].sum()) if right < reg.shape[1] else 0, "t": g["t"]}
def fitted(m, what):
    if not m: check(False, what + ": nothing drawn"); return
    H, W, tol = m["H"], m["W"], 6   # (pixels: a text's box reaches a little above its letters, a line's end a little past its arrow)
    want = {"top": 0.02 * H, "bottom": 0.01 * H, "left": 0.02 * W, "right": 0.02 * W}
    inside = all(m[k] >= want[k] - 3 for k in want) and not m["spill"]
    near = lambda k: abs(m[k] - want[k]) <= tol
    vert, horiz = near("top") and near("bottom"), near("left") and near("right")
    centred = abs(m["left"] - m["right"]) <= max(tol, 0.005 * W)   # (a label's box is a little wider than its letters, on one side)
    ok = inside and (vert and centred or horiz and near("top"))
    check(ok, f"{what}: top {m['top']} px ({m['top'] / H:.1%}) · bottom {m['bottom']} ({m['bottom'] / H:.1%}) · left {m['left']} ({m['left'] / W:.1%}) · "
              f"right {m['right']} ({m['right'] / W:.1%}) of {W}×{H}" + (f" · {m['spill']} px under the side pane" if m["spill"] else "")
              + f" — {'the height' if vert else 'the width' if horiz else 'NO pair'} sets the zoom")

def firefox():   # (selenium + nixpkgs' firefox) or None
    ff = sorted(glob.glob("/nix/store/*-firefox-[0-9]*/bin/firefox")); gd = sorted(glob.glob("/nix/store/*-geckodriver-[0-9]*/bin/geckodriver"))
    if not ff or not gd: return None
    from selenium import webdriver
    from selenium.webdriver.firefox.service import Service
    from selenium.webdriver.firefox.options import Options
    o = Options(); o.binary_location = ff[-1]; o.add_argument("-headless")
    return webdriver.Firefox(options=o, service=Service(gd[-1]))

with sync_playwright() as p:
    b = p.chromium.launch(args=["--no-sandbox"], **({"executable_path": c[0]} if c else {}))
    ctx = b.new_context(viewport={"width": 1500, "height": 900}); pg = ctx.new_page(); errs = []
    pg.on("pageerror", lambda e: errs.append(str(e))); pg.route("**/save**", lambda r: (errs.append("SAVE " + r.request.url), r.abort()))
    pg.goto("http://localhost:8099/flow.html"); pg.evaluate("localStorage.clear()")
    def open_(v, size=None):
        if size: pg.set_viewport_size({"width": size[0], "height": size[1]})
        pg.goto("about:blank"); pg.goto(URL + v, wait_until="networkidle"); pg.wait_for_timeout(500)
    def measure():
        g = pg.evaluate(PREP); m = margins(pg.screenshot(), g); pg.evaluate(UNPREP); return m
    T = lambda: pg.evaluate("document.getElementById('viewport').getAttribute('transform')")
    name = lambda v: v.split(";scenario")[0].replace("method=", "") + " " + v.split(";")[-2]

    # 1. the fit at four window sizes, four views — Chromium
    for v in VIEWS:
        for sz in SIZES:
            open_(v, sz); fitted(measure(), f"Chromium {name(v)} at {sz[0]}×{sz[1]}")
    # a story's first step is framed as its last: the same view at step 0 and at its last step
    open_(VIEWS[2] + ";step=0", SIZES[1]); t0 = T()
    open_(VIEWS[2]); tl = T()
    check(same(t0, tl), f"a story's first step opens framed as its last step (the same view: {t0} / {tl})")
    open_(EARLY, SIZES[0]); t4 = T(); open_(VIEWS[0]); t6 = T()
    check(same(t4, t6), f"Chromium: step 4 of the Tailscale story opens as its last step does ({t4} / {t6})")

    # 1b. the same in Firefox (two sizes)
    d = None
    try:
        d = firefox()
        if d is None: print("note no Firefox in the nix store (nix build --no-link nixpkgs#firefox nixpkgs#geckodriver) — its fit is not checked")
    except Exception as e:
        print(f"note Firefox did not start ({str(e).splitlines()[0][:120]}) — its fit is not checked")
    if d:
        try:
            d.get("http://localhost:8099/flow.html"); d.execute_script("localStorage.clear()")
            ts = {}
            for sz in SIZES[:2]:
                d.set_window_size(*sz); iw, ih = d.execute_script("return [innerWidth, innerHeight]")
                d.set_window_size(2 * sz[0] - iw, 2 * sz[1] - ih)
                for v in VIEWS + [EARLY]:
                    d.get("about:blank"); d.get(URL + v); time.sleep(2.5)
                    g = d.execute_script("return (" + PREP + ")()"); ts[v] = g["t"]
                    if v != EARLY: fitted(margins(d.get_screenshot_as_png(), g), f"Firefox {name(v)} at {sz[0]}×{sz[1]}")
                check(same(ts[EARLY], ts[VIEWS[0]]), f"Firefox: step 4 of the Tailscale story opens as its last step does, at {sz[0]}×{sz[1]} ({ts[EARLY]} / {ts[VIEWS[0]]})")
        finally:
            d.quit()

    # 2. your own view: kept while this dash runs, fitted again with another start; ⤢ fit forgets it
    open_(VIEWS[0], SIZES[1]); fit_t = T()
    pg.mouse.move(600, 500); pg.mouse.wheel(0, -300); pg.wait_for_timeout(600)
    mine = T()
    open_(VIEWS[0]); again = T()
    check(mine != fit_t and again == mine, f"a zoom you made comes back when the page is opened again ({again == mine})")
    saved = json.loads(pg.evaluate("localStorage.getItem('flow.view.setup-map')") or "{}")
    start = pg.evaluate("fetch('/api/ping').then(r => r.json()).then(j => j.start)")
    check(saved.get("start") == start and start, f"…stamped with this start of ./dash serve ({saved.get('start')} = {start})")
    pg.evaluate("() => { const v = JSON.parse(localStorage.getItem('flow.view.setup-map')); v.start = 'an-earlier-start'; localStorage.setItem('flow.view.setup-map', JSON.stringify(v)); }")
    open_(VIEWS[0]); check(same(T(), fit_t), "a view from an earlier start of dash is not used: the page opens fitted")
    pg.mouse.move(600, 500); pg.mouse.wheel(0, -300); pg.wait_for_timeout(600)
    pg.click("#fit"); pg.wait_for_timeout(400)
    after, kept = T(), pg.evaluate("localStorage.getItem('flow.view.setup-map')")
    check(same(after, fit_t) and kept is None, f"⤢ fit: back to the fitted view, and nothing is remembered ({after} vs {fit_t}; kept {kept})")
    check(not pg.evaluate("document.body.classList.contains('dirty')"), "moving the view is no change to save (the view is not in the diagram)")

    # 3. a resized window refits a view you did not move — and leaves one you moved
    pg.set_viewport_size({"width": 1920, "height": 1080}); pg.wait_for_timeout(600)
    fitted(measure(), "resized to 1920×1080, not moved: fitted again")
    pg.mouse.move(600, 500); pg.mouse.wheel(0, -300); pg.wait_for_timeout(500); moved = T()
    pg.set_viewport_size({"width": 1500, "height": 900}); pg.wait_for_timeout(600)
    check(T() == moved, "resized after you zoomed: your view stays")
    pg.evaluate("localStorage.removeItem('flow.view.setup-map')")
    print(f"page errors: {errs} | total problems: {bad + len(errs)}")
    b.close()
raise SystemExit(1 if bad or errs else 0)
