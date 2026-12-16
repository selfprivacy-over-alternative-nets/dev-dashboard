# ui_fit.py — FR190: a diagram opens FITTED: its outermost drawn points (the boxes and the lines, their labels; not what moves) 2 % of the
# canvas's height from its top, 1 % from its bottom, 2 % of the free width from its left and from the side pane (with its ▸) — whichever
# pair is reached first sets the zoom; the other way it is centred (sideways) or starts at the top. In a story it frames the last step.
# A view you moved yourself comes back when the page is opened again — while the same ./dash serve runs (the view is stamped with
# /api/ping's `start`); with another start it opens fitted again. ⤢ fit forgets it; a resized window refits a view you did not move.
# Never saves (aborts **/save**). Run from dev-dashboard with `./dash serve 8099` running.
import glob, json, re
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
VIEWS = ["method=usb;net=0d;reach=tailscale;tor=on;scenario=first;step=6;play=0",   # the user's example (next_steps6.md)
         "method=usb;net=0d;reach=cloudflare;name=buy;tor=on;scenario=first;step=all;play=0",   # a whole view
         "method=cable;net=0a;reach=portfwd;name=duckdns;scenario=first;play=0"]   # a story at its last step (no step= in the link)
SIZES = [(1500, 900), (1920, 1080), (2560, 1300), (1280, 1000)]
# the margins, as the page measures them: the same walk as flow.js drawnBounds (what moves, the ground, the handles and what is never
# painted are left out) — in screen pixels, against the canvas and the side pane's left edge (its ▸ included)
MEASURE = """() => {
  const SKIP = ["actor", "ground", "handle", "usb-trip", "gh-anim", "pb-anim", "blocked"], NOP = new Set(["clipPath", "mask", "defs", "marker", "title", "desc", "symbol",
    "pattern", "linearGradient", "radialGradient", "filter", "style", "animate", "animateMotion", "animateTransform", "set"]);
  let x0 = 1e9, y0 = 1e9, x1 = -1e9, y1 = -1e9;
  const walk = (e) => { if (NOP.has(e.tagName) || SKIP.some((k) => e.classList.contains(k))) return;
    for (const k of e.children) if (k.tagName === "animateMotion" || k.tagName === "animateTransform") return;
    if (["g", "a", "svg"].includes(e.tagName)) { for (const k of e.children) walk(k); return; }
    const b = e.getBoundingClientRect(); if (!b.width && !b.height) return;
    x0 = Math.min(x0, b.left); y0 = Math.min(y0, b.top); x1 = Math.max(x1, b.right); y1 = Math.max(y1, b.bottom); };
  for (const id of ["under", "edges", "nodes"]) for (const k of document.getElementById(id).children) walk(k);
  const s = document.getElementById("svg").getBoundingClientRect(), p = document.getElementById("sidepane"), big = !p.hidden && !p.classList.contains("collapsed")
    && (!document.getElementById("warnings").hidden || !document.getElementById("stepcap").hidden);
  const right = big ? Math.min(p.getBoundingClientRect().left, document.getElementById("sidetoggle").getBoundingClientRect().left) : s.right;
  const W = right - s.left, top = big ? s.top : Math.max(s.top, ...["sidetoggle", "stepnav", "stepenter", "sp-warn"].map((i) => { const b = document.getElementById(i).getBoundingClientRect(); return b.height ? b.bottom + 4 : 0; }));
  return { top: (y0 - top) / s.height, bottom: (s.bottom - y1) / s.height, left: (x0 - s.left) / W, right: (right - x1) / W, H: s.height, W,
           t: document.getElementById("viewport").getAttribute("transform") };
}"""
with sync_playwright() as p:
    b = p.chromium.launch(args=["--no-sandbox"], **({"executable_path": c[0]} if c else {}))
    ctx = b.new_context(viewport={"width": 1500, "height": 900}); pg = ctx.new_page(); errs = []
    pg.on("pageerror", lambda e: errs.append(str(e))); pg.route("**/save**", lambda r: (errs.append("SAVE " + r.request.url), r.abort()))
    pg.goto("http://localhost:8099/flow.html"); pg.evaluate("localStorage.clear()")
    def open_(v, size=None):
        if size: pg.set_viewport_size({"width": size[0], "height": size[1]})
        pg.goto("about:blank"); pg.goto(URL + v, wait_until="networkidle"); pg.wait_for_timeout(500)
    def fitted(m, what):
        px = lambda f, n: f * n   # (in pixels: the measure is a share of the canvas / the free width)
        H, W = m["H"], m["W"]; tol = 1.5
        inside = m["top"] * H >= 0.02 * H - tol and m["bottom"] * H >= 0.01 * H - tol and m["left"] * W >= 0.02 * W - tol and m["right"] * W >= 0.02 * W - tol
        vert = abs(m["top"] * H - 0.02 * H) < tol and abs(m["bottom"] * H - 0.01 * H) < tol
        horiz = abs(m["left"] * W - 0.02 * W) < tol and abs(m["right"] * W - 0.02 * W) < tol
        side = abs(m["top"] * H - 0.02 * H) < tol and horiz   # (wide: centred sideways is the pair; it starts at the top)
        check(inside and (vert or side), f"{what}: top {m['top']:.2%} · bottom {m['bottom']:.2%} · left {m['left']:.2%} · right {m['right']:.2%} "
              f"({'the height' if vert else 'the width' if side else 'NO pair'} sets the zoom)")

    # 1. the fit at four window sizes, three views
    for v in VIEWS:
        for sz in SIZES:
            open_(v, sz); fitted(pg.evaluate(MEASURE), f"{v.split(';scenario')[0]} at {sz[0]}×{sz[1]}")
    # a story's first step is framed as its last: the same view at step 0 and at its last step
    open_(VIEWS[2] + ";step=0", SIZES[0]); t0 = pg.evaluate(MEASURE)["t"]
    open_(VIEWS[2]); tl = pg.evaluate(MEASURE)["t"]
    check(same(t0, tl), f"a story's first step opens framed as its last step (the same view: {t0} / {tl})")

    # 2. your own view: kept while this dash runs, fitted again with another start; ⤢ fit forgets it
    open_(VIEWS[0], SIZES[0]); fit_t = pg.evaluate(MEASURE)["t"]
    pg.mouse.move(600, 500); pg.mouse.wheel(0, -300); pg.wait_for_timeout(600)
    mine = pg.evaluate(MEASURE)["t"]
    open_(VIEWS[0]); again = pg.evaluate(MEASURE)["t"]
    check(mine != fit_t and again == mine, f"a zoom you made comes back when the page is opened again ({again == mine})")
    saved = json.loads(pg.evaluate("localStorage.getItem('flow.view.setup-map')") or "{}")
    start = pg.evaluate("fetch('/api/ping').then(r => r.json()).then(j => j.start)")
    check(saved.get("start") == start and start, f"…stamped with this start of ./dash serve ({saved.get('start')} = {start})")
    pg.evaluate("() => { const v = JSON.parse(localStorage.getItem('flow.view.setup-map')); v.start = 'an-earlier-start'; localStorage.setItem('flow.view.setup-map', JSON.stringify(v)); }")
    open_(VIEWS[0]); check(same(pg.evaluate(MEASURE)["t"], fit_t), "a view from an earlier start of dash is not used: the page opens fitted")
    pg.mouse.move(600, 500); pg.mouse.wheel(0, -300); pg.wait_for_timeout(600)
    pg.click("#fit"); pg.wait_for_timeout(400)
    after, kept = pg.evaluate(MEASURE)["t"], pg.evaluate("localStorage.getItem('flow.view.setup-map')")
    check(same(after, fit_t) and kept is None, f"⤢ fit: back to the fitted view, and nothing is remembered ({after} vs {fit_t}; kept {kept})")
    check(not pg.evaluate("document.body.classList.contains('dirty')"), "moving the view is no change to save (the view is not in the diagram)")

    # 3. a resized window refits a view you did not move — and leaves one you moved
    pg.set_viewport_size({"width": 1920, "height": 1080}); pg.wait_for_timeout(600)
    fitted(pg.evaluate(MEASURE), "resized to 1920×1080, not moved: fitted again")
    pg.mouse.move(600, 500); pg.mouse.wheel(0, -300); pg.wait_for_timeout(500); moved = pg.evaluate(MEASURE)["t"]
    pg.set_viewport_size({"width": 1500, "height": 900}); pg.wait_for_timeout(600)
    check(pg.evaluate(MEASURE)["t"] == moved, "resized after you zoomed: your view stays")
    pg.evaluate("localStorage.removeItem('flow.view.setup-map')")
    print(f"page errors: {errs} | total problems: {bad + len(errs)}")
    b.close()
raise SystemExit(1 if bad or errs else 0)
