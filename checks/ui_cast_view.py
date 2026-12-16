# ui_cast_view.py — FR193: the CLI's hover previews drawn as TEXT from the recorded terminal (cast_view.js), not as the 480-pixel GIF
# stretched. Three parts (localhost:8099, `./dash serve 8099`; never saves):
#   1. the terminal itself on made-up lines: \r \n \b \t, a progress line redrawn (\r + erase), wrapping at the last column, scrolling,
#      colours (16 / 256 / true), bold, OSC titles and links, a wide character, a combining one, erase in display, cursor moves;
#   2. every recording this computer has (media/recordings/*/*.cast, testresults/media/*.cli.cast — local only, never in git) played to its
#      end: no escape code left on the screen, and its last line is the last line the recording printed;
#   3. the two popups: the diagram's "Your computer" screen (#recpop over the left half, FR171) and the matrix's ⌨ (#clipop) show the
#      terminal as text, no wider than the popup and filling it, and playing; the server's screen plays its full-size video (FR195),
#      as fast as its GIF did. Skipped (said so) when
#      this computer has no such recording. Run from dev-dashboard.
import glob, json, os, re
from playwright.sync_api import sync_playwright
c = sorted(glob.glob("/nix/store/*playwright-chromium/chrome-linux64/chrome"))
bad = 0
def check(cond, what):
    global bad
    print(("ok   " if cond else "FAIL ") + what); bad += not cond

CASES = [   # (cols, rows, what is written, the screen's text after it)
    (20, 4, "abc\r\nde", "abc\nde"),
    (20, 4, "50%\r\x1b[K100% done", "100% done"),
    (5, 4, "abcdefg", "abcde\nfg"),
    (5, 4, "abcde\r\nx", "abcde\nx"),   # (the wrap waits: a full line then \r\n is ONE line break)
    (10, 2, "a\r\nb\r\nc", "b\nc"),
    (10, 2, "ab\bc", "ac"),
    (10, 2, "a\tb", "a       b"),
    (30, 2, "\x1b]0;title\x07\x1b]8;;https://x.test\x1b\\link\x1b]8;;\x1b\\ end", "link end"),
    (10, 2, "\x1b[1;31mX\x1b[0mY\x1b[38;5;208mZ\x1b[38;2;1;2;3mW", "XYZW"),
    (10, 2, "日本x", "日本x"),
    (10, 2, "ét", "ét"),
    (10, 3, "aaa\r\nbbb\x1b[2Jc", "\n   c"),
    (10, 3, "abc\x1b[2DX\x1b[2;1HY", "aXc\nY"),
    (10, 2, "\x1b[?2004h$ ls\x1b[?2004l", "$ ls"),
]

with sync_playwright() as p:
    b = p.chromium.launch(args=["--no-sandbox"], **({"executable_path": c[0]} if c else {}))
    pg = b.new_page(viewport={"width": 1500, "height": 900}); errs = []
    pg.on("pageerror", lambda e: errs.append(str(e))); pg.route("**/save**", lambda r: (errs.append("SAVE " + r.request.url), r.abort()))
    pg.goto("about:blank"); pg.add_script_tag(path="cast_view.js")

    # 1. the terminal
    for cols, rows, txt, want in CASES:
        got = pg.evaluate("([c, r, s]) => { const t = new SPCast.Term(c, r); t.write(s); return t.text(); }", [cols, rows, txt])
        check(got == want, f"{txt!r} on {cols}×{rows} → {got!r}" + ("" if got == want else f" (wanted {want!r})"))
    attrs = pg.evaluate("() => { const t = new SPCast.Term(10, 1); t.write('\\x1b[1;31mX\\x1b[0mY\\x1b[38;5;208mZ\\x1b[38;2;1;2;3mW\\x1b[7mV'); return t.g[0].slice(0, 5).map(c => c.a); }")
    check(attrs == ["#dd3c69||1", "", "#ff8700", "#010203", "#010203||||||1"], f"the colours: red bold, plain, 256-colour 208, true colour, inverse ({attrs})")
    html = pg.evaluate("() => { const t = new SPCast.Term(10, 1); t.write('<b>&'); return t.html(); }")
    check(html.startswith("&lt;b&gt;&amp;"), f"text is text, never markup ({html[:40]!r})")

    # 2. every recording here, played to its end
    casts = sorted(glob.glob("media/recordings/*/*.cast")) + sorted(glob.glob("testresults/media/*.cli.cast"))
    if not casts:
        print("skip no recording on this computer (media/recordings, testresults/media): ./dash record, or any ./dash run")
    for path in casts:
        with open(path, encoding="utf-8") as f:
            head = json.loads(f.readline()); ev = [json.loads(l) for l in f if l.strip()]
        out = "".join(e[2] for e in ev if e[1] == "o")
        last = [l for l in re.sub(r"\x1b\[[0-9;?]*[A-Za-z]|\x1b\][^\x07\x1b]*(\x07|\x1b\\)", "", out).replace("\r\n", "\n").split("\n") if l.strip()]
        last = last[-1].split("\r")[-1].strip() if last else ""
        scr = pg.evaluate("([c, r, s]) => { const t = new SPCast.Term(c, r); t.write(s); return t.text(); }", [head["width"], head["height"], out])
        lines = [l for l in scr.split("\n") if l.strip()]
        check("\x1b" not in scr and not re.search(r"\[[0-9;]*m", scr) and lines and lines[-1].strip().endswith(last[-30:].strip()),
              f"{path} ({len(ev)} pieces, {head['width']}×{head['height']}): played to its end, no escape code left, ends with {last[-40:]!r}")

    # 3. the popups
    def popup(sel_pop, hover_sel, url, wait=2500):
        pg.goto(url, wait_until="networkidle"); pg.wait_for_timeout(1200)
        if not pg.locator(hover_sel).count(): return None
        t = pg.locator(hover_sel).first; t.scroll_into_view_if_needed(); bb = t.bounding_box()
        pg.mouse.move(bb["x"] + bb["width"] / 3, bb["y"] + bb["height"] / 3); pg.wait_for_timeout(300)
        a = pg.evaluate(f"() => {{ const v = document.querySelector('{sel_pop} .castview pre'); return v ? v.innerText : null; }}")
        pg.mouse.move(bb["x"] + bb["width"] / 3 + 1, bb["y"] + bb["height"] / 3); pg.wait_for_timeout(wait)
        pg.mouse.move(bb["x"] + bb["width"] / 3 + 2, bb["y"] + bb["height"] / 3); pg.wait_for_timeout(200)
        r = pg.evaluate(f"""() => {{ const p = document.querySelector('{sel_pop}'), v = p && p.querySelector('.castview'), img = p && p.querySelector('img'), pre = v && v.querySelector('pre');
            return p && {{ shown: !p.hidden, cls: p.className, term: !!v && v.offsetParent !== null, gif: !!img && !img.hidden && img.offsetParent !== null,
                          popW: p.clientWidth, w: v ? v.getBoundingClientRect().width : 0, preW: pre ? pre.scrollWidth : 0, boxW: v ? v.clientWidth : 0,
                          h: v ? v.getBoundingClientRect().bottom : 0, text: pre ? pre.innerText : '' }}; }}""")
        r["before"] = a
        pg.mouse.move(5, 5); pg.wait_for_timeout(150)
        r["gone"] = pg.evaluate(f"() => document.querySelector('{sel_pop}').hidden")
        return r
    FLOW = "http://localhost:8099/flow.html#setup-map;method=usb;net=0d;reach=portfwd;name=duckdns;tor=off;scenario=first;step=all;play=0"
    r = popup("#recpop", '.recscreen[data-pane="host"]', FLOW)
    if r is None:
        print("skip the diagram: no recording of the install line here (./dash record usb-https)")
    else:
        check(r["shown"] and r["term"] and not r["gif"] and "rp-half" in r["cls"], f"the diagram: Your computer's screen opens the terminal as text over the left half, no GIF ({r['cls']})")
        check(r["preW"] <= r["boxW"] + 1 and (r["w"] > r["popW"] * 0.9 or r["h"] > 900 - 120), f"…as wide as the popup or as tall as the window, never cut ({r['w']:.0f} of {r['popW']} px, text {r['preW']} in {r['boxW']}, bottom {r['h']:.0f})")
        check(r["text"].strip() != (r["before"] or "").strip() and "\x1b" not in r["text"], "…and it plays (its text moved on in 2.5 s)")
        check(r["gone"], "…and it goes when the pointer leaves")
        s = popup("#recpop", '.recscreen[data-pane="server"]', FLOW, wait=300)
        if s:   # FR195: the server's screen (a picture, no terminal) plays its full-size video, not the 480-pixel GIF stretched
            t = pg.locator('.recscreen[data-pane="server"]').first; bb = t.bounding_box()
            pg.mouse.move(bb["x"] + bb["width"] / 3, bb["y"] + bb["height"] / 3); pg.wait_for_timeout(1500)
            v = pg.evaluate("""() => { const p = document.querySelector('#recpop'), v = p.querySelector('video'), r = v.getBoundingClientRect();
                return { shown: !p.hidden && !v.hidden && v.offsetParent !== null, src: v.currentSrc, t: v.currentTime, paused: v.paused, rate: v.playbackRate,
                         nat: v.videoWidth, w: r.width, gif: !p.querySelector('img').hidden, cap: p.querySelector('.rp-cap').textContent }; }""")
            v["src"] = v["src"].split("?")[0]   # (the address carries the recording's date: ?v=…)
            rec = next((r for r in json.load(open("media/recordings/index.json"))["recordings"] for q in r.get("panes", []) if q.get("mp4") and v["src"].endswith(q["mp4"])), None)
            want = next((q.get("speedup") for q in (rec or {}).get("panes", []) if v["src"].endswith(q.get("mp4") or "-")), None)
            check(s["shown"] and v["shown"] and not v["gif"] and not s["term"] and v["src"].endswith(".mp4"), f"the server's screen opens its video, not the GIF ({v['src'].rsplit('/', 2)[-2:]})")
            check(not v["paused"] and v["t"] > 0 and want and abs(v["rate"] - min(16, want)) < 0.01, f"…playing, as fast as its preview ({v['rate']:.2f}× — the recording's {want}×; at {v['t']:.1f} s)")
            check(("%d× faster" % round(v["rate"])) in v["cap"], f"…and its caption says the speed it plays at ({v['cap'].split('·')[1].strip() if '·' in v['cap'] else v['cap']!r})")
            check(v["nat"] and v["w"] <= v["nat"] * 1.15, f"…at about its own pixels, never stretched blurry ({v['w']:.0f} px shown of its {v['nat']})")
            pg.mouse.move(5, 5); pg.wait_for_timeout(200)
            check(pg.evaluate("document.querySelector('#recpop video').paused"), "…and it stops when the pointer leaves")
    m = popup("#clipop", ".climark", "http://localhost:8099/index.html")
    if m is None:
        print("skip the matrix: no run here recorded its screen (any ./dash run does, req 221)")
    else:
        check(m["shown"] and m["term"] and not m["gif"] and "cp-text" in m["cls"], f"the matrix: ⌨ opens the run's terminal as text ({m['cls']})")
        check(m["preW"] <= m["boxW"] + 1, f"…never cut sideways (text {m['preW']} in {m['boxW']})")
        check(m["gone"], "…and it goes when the pointer leaves")
    print(f"page errors: {errs} | total problems: {bad + len(errs)}")
    b.close()
raise SystemExit(1 if bad or errs else 0)
