# ui_recordings.py — FR170 / req 219: the recordings in the site, with made recordings of its own (two small videos, three
# index entries, served by this check — media/recordings/ on this computer is not read and not touched):
#   · flow.html: a recording of the view plays on the two laptops' screens (the one whose `when` names the most toggles wins;
#     a view no recording is of shows none) and the app's on your phone (FR197: per box — from the story's share step on; FR198: over the
#     left half); the pointer over a screen shows it larger; a click opens the player, a drag stays
#     the diagram's; the player: two videos side by side, a click pauses / plays both, dragging one bar moves the other to the
#     same moment (the server's video starts later: before that it waits), a chapter jumps, "goes with it" opens the app's
#     recording, Esc closes; the diagram's link (its hash) is as it was; nothing is saved.
#   · recordings.html: the list (and what is not made on this computer, with its command), a recording's link to its view of the
#     diagram, a click opens the player and names it in the link, "goes with it" changes the link, Esc clears it.
# Run from dev-dashboard with `./dash serve 8099` running:  python3 checks/ui_recordings.py [<dir for the pictures>]
# (SP_PORT=<port> for a server on another port.) Needs ffmpeg (it makes the two videos).
import functools, glob, http.server, json, os, shutil, subprocess, sys, tempfile, threading
from playwright.sync_api import sync_playwright
sys.path.insert(0, os.getcwd())
from tools.range_http import RangeRequestMixin
OUT = sys.argv[1] if len(sys.argv) > 1 else None
PORT = os.environ.get("SP_PORT", "8099")
SITE = "http://localhost:%s/" % PORT
bad = 0


def check(cond, what):
    global bad
    print(("ok   " if cond else "FAIL ") + what); bad += not cond


if not shutil.which("ffmpeg"):
    sys.exit("ui_recordings: needs ffmpeg (to make its two small videos)")
tmp = tempfile.mkdtemp(prefix="sp-ui-rec-")
os.makedirs(tmp + "/fx")
for name, secs, col in (("host", 8, "navy"), ("server", 5, "darkgreen"), ("app", 4, "purple")):
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=320x200:r=10:d=%d" % secs, "-vf", "format=yuv420p",
                    "-c:v", "libx264", "-g", "10", "-movflags", "+faststart", "%s/fx/%s.mp4" % (tmp, name)], check=True)
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "color=c=%s:s=96x60:r=2:d=1" % col, "%s/fx/%s.gif" % (tmp, name)], check=True)
pane = lambda k, label, secs, off=0, **kw: dict({"key": k, "label": label, "mp4": "fx/%s.mp4" % k, "gif": "fx/%s.gif" % k, "seconds": secs, "offset": off, "speedup": 2}, **kw)
both = [pane("host", "Your computer: the install line", 8), pane("server", "The server's own screen", 5, 3, before="the server is still switched off")]
rec = lambda rid, title, when, panes=both, **kw: dict({"id": rid, "title": title, "group": "Install", "recorded": "2026-01-01T00:00:00Z", "commits": {"dev-dashboard": "abcdef1234"},
                                                       "command": "./selfprivacy install …", "result": {"ok": True, "text": "the line ended with exit 0"}, "speed": 1, "panes": panes,
                                                       "chapters": [{"t": 0.5, "text": "$ the line", "kind": "cmd"}, {"t": 4, "text": "1/2 a heading"}],
                                                       "show": {"diagram": "setup-map", "when": when, "screens": {"you": "host", "server": "server"}}, "notes": ["a note"]}, **kw)
INDEX = {"recordings": [
    rec("fx-usb", "Any USB install", {"method": ["usb"]}),
    rec("fx-usb-notor", "USB install, no Tor", {"method": ["usb"], "tor": ["off"]}, **{"with": ["fx-app"]}),
    dict(rec("fx-app", "The app", {"method": ["usb"], "tor": ["off"]}, panes=[pane("app", "The app on your computer", 4)], **{"with": ["fx-usb-notor"]}), group="The app",
         show={"diagram": "setup-map", "when": {"method": ["usb"], "tor": ["off"]}, "screens": {"myphone": "app"}}),   # FR197: on your phone
]}
json.dump(INDEX, open(tmp + "/index.json", "w"))
json.dump({"recordings": [rec("fx2-notor", "USB install, no Tor", {"method": ["usb"], "tor": ["off"]})]}, open(tmp + "/index2.json", "w"))   # FR177: a world with ONLY the tor=off recording
app_only = lambda i, t, when: dict(rec(i, t, when, panes=[pane("app", t, 4)]), show={"diagram": "setup-map", "when": when, "screens": {"myphone": "app"}})
json.dump({"recordings": [app_only("fx3-app-https", "The app, https", {"method": ["usb"], "tor": ["off"]}),
                          app_only("fx3-app-tor", "The app, through Tor", {"method": ["usb"], "tor": ["on"]})]},
          open(tmp + "/index3.json", "w"))   # FR198: the two apps, https FIRST, and none of the onion route


class H(RangeRequestMixin, http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(H, directory=tmp))
srv.daemon_threads = True
threading.Thread(target=srv.serve_forever, daemon=True).start()
FX = "http://127.0.0.1:%d/" % srv.server_address[1]
c = sorted(glob.glob("/nix/store/*playwright-chromium/chrome-linux64/chrome"))
try:
    with sync_playwright() as p:
        b = p.chromium.launch(args=["--no-sandbox", "--autoplay-policy=no-user-gesture-required"], **({"executable_path": c[0]} if c else {}))
        pg = b.new_page(viewport={"width": 1600, "height": 900}); errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.route("**/save**", lambda r: (errs.append("SAVE " + r.request.url), r.abort()))
        pg.route("**/media/recordings/**", lambda r: r.continue_(url=FX + r.request.url.split("/media/recordings/", 1)[1]))
        go = lambda h: (pg.goto("about:blank"), pg.goto(SITE + "flow.html#" + h, wait_until="networkidle"), pg.wait_for_timeout(700))
        screens = lambda: pg.evaluate("""() => [...document.querySelectorAll('.recscreen')].map((g) => { const r = g.getBoundingClientRect();
            return {rec: g.getAttribute('data-rec'), pane: g.getAttribute('data-pane'), node: (g.closest('.node') || {getAttribute: () => null}).getAttribute('data-id'),
                    img: g.querySelector('image').getAttribute('href'), x: r.x, y: r.y, w: r.width, h: r.height}; })""")
        vids = lambda: pg.evaluate("""() => [...document.querySelectorAll('.rec-video')].map((v, i) => ({t: v.currentTime, paused: v.paused, rs: v.readyState,
            err: v.error ? v.error.code : null, veil: !document.querySelectorAll('.rec-veil')[i].hidden, src: v.getAttribute('src')}))""")

        # ── the diagram ──
        go("setup-map;method=usb;tor=off;step=all"); s = screens(); h0 = pg.evaluate("() => location.hash")
        check(sorted((x["node"], x["pane"], x["rec"]) for x in s) == [("myphone", "app", "fx-app"), ("server", "server", "fx-usb-notor"), ("you", "host", "fx-usb-notor")],
              "usb, Tor off: the two laptops show the recording that names both toggles — your computer the install line, the server its own screen —, "
              "and your phone the app's (FR197: each box the recording with a pane for it) (%s)" % [(x["node"], x["rec"]) for x in s])
        check(all("fx/%s.gif" % x["pane"] in x["img"] and x["w"] > 20 and x["h"] > 12 for x in s), "each screen shows its pane's small preview, inside its icon's screen")
        ph = next((x for x in s if x["node"] == "myphone"), None)
        check(ph and ph["h"] > ph["w"], f"FR197: your phone's screen stands upright ({ph})")
        if OUT: pg.screenshot(path=OUT + "/rec-diagram.png")
        a = next(x for x in s if x["node"] == "you")
        pg.mouse.move(a["x"] + a["w"] / 2, a["y"] + a["h"] / 2); pg.wait_for_timeout(400)
        shown_src = "() => { const p = document.getElementById('recpop'), v = p.querySelector('video'); return (v && !v.hidden ? v : p.querySelector('img')).getAttribute('src') || ''; }"   # FR195: a pane's video, else its GIF
        pop = pg.evaluate("(f) => { const p = document.getElementById('recpop'); return p ? {hidden: p.hidden, cap: p.lastChild.textContent, src: eval(f)(), w: p.offsetWidth} : null; }", shown_src)
        check(pop and not pop["hidden"] and "fx/host." in pop["src"] and "install line" in pop["cap"] and "click" in pop["cap"] and pop["w"] > 300,
              "the pointer over a screen shows its preview larger, with what it is and that a click opens it")
        if OUT: pg.screenshot(path=OUT + "/rec-hover.png")
        # FR171: your computer's screen opens over the left half of the page, the server's over the right half
        VW = pg.viewport_size["width"]
        rect = lambda sel: pg.evaluate("(s) => { const e = document.querySelector(s); if (!e || e.hidden) return null; const r = e.getBoundingClientRect(); return {x: r.x, w: r.width, y: r.y, h: r.height, cls: e.className}; }", sel)
        r = rect("#recpop")
        check(r and r["x"] <= 20 and abs(r["x"] + r["w"] - VW / 2) <= 14 and r["y"] >= 0, f"FR171: your computer's screen opens over the LEFT half of the page ({r})")
        sv_ = next(x for x in s if x["node"] == "server")
        pg.mouse.move(sv_["x"] + sv_["w"] / 2, sv_["y"] + sv_["h"] / 2); pg.wait_for_timeout(400)
        r = rect("#recpop")
        check(r and abs(r["x"] - VW / 2) <= 14 and abs(r["x"] + r["w"] - VW) <= 20 and "fx/server." in pg.evaluate(shown_src),
              f"FR171: the server's screen opens over the RIGHT half ({r})")
        if OUT: pg.screenshot(path=OUT + "/rec-hover-server.png")
        # FR197: your phone's screen plays the app's recording; the pointer over it opens it over the LEFT half (FR198: the phone is at the right), all of it in the window
        # once the video knows its size (the popup is placed again when its size changes)
        pg.mouse.move(5, 300); pg.wait_for_timeout(200)
        pg.mouse.move(ph["x"] + ph["w"] / 2, ph["y"] + ph["h"] / 2); pg.wait_for_timeout(1200)
        r = rect("#recpop"); VH = pg.viewport_size["height"]
        check(r and r["x"] <= 20 and abs(r["x"] + r["w"] - VW / 2) <= 14 and "fx/app.mp4" in pg.evaluate(shown_src) and "The app" in pg.evaluate("() => document.getElementById('recpop').lastChild.textContent"),
              f"FR198: your phone's screen opens the app's video over the LEFT half — the phone itself, at the right, stays in sight ({r})")
        check(r and r["y"] >= 0 and r["y"] + r["h"] <= VH + 1 and abs((r["y"] + r["h"] / 2) - VH / 2) <= 30, f"FR197: …all of it in the window, in the middle of its height ({r}, window {VH})")
        if OUT: pg.screenshot(path=OUT + "/rec-hover-phone.png")
        pg.mouse.move(5, 300); pg.wait_for_timeout(200)
        check(pg.evaluate("() => document.getElementById('recpop').hidden"), "away from the screen it is gone")
        # FR177 (next_steps4.md): the CLI plays on your computer's screen from the story's first step on — a how-to never takes the
        # screen over (FR188: nor is it in the caption)
        go("setup-map;method=usb;net=0d;reach=tailscale;scenario=first;tor=off;step=0")
        check(not pg.evaluate("() => document.querySelectorAll('.howscreen').length") and [x["rec"] for x in screens() if x["node"] == "you"] == ["fx-usb-notor"],
              "FR177: the first step (start the install line) plays the install line on your computer's screen")
        # FR177: the CLI spits out the KeePass vault — parked left of the laptop, it stays into the later steps
        kp = pg.evaluate("""() => { const h = document.querySelector('.kp-hot'); if (!h) return null; const r = h.getBoundingClientRect();
            const y = document.querySelector('.node[data-id="you"]').getBoundingClientRect(); return {x: r.x + r.width / 2, y: r.y + r.height / 2, left: r.right <= y.right}; }""")
        check(kp and kp["left"], f"FR177: the KeePass vault is parked beside your computer, from the first step ({kp})")
        # FR178: the pointer over the vault: the table of what dash keeps in it (pan right first: the vault sits at the drawing's left edge)
        pg.mouse.move(800, 250); pg.mouse.down(); pg.mouse.move(1050, 250, steps=5); pg.mouse.up(); pg.wait_for_timeout(300)
        kp = pg.evaluate("""() => { const h = document.querySelector('.kp-hot'); if (!h) return null; const r = h.getBoundingClientRect();
            return {x: r.x + r.width / 2, y: r.y + r.height / 2}; }""")
        check(kp and kp["x"] > 8, f"…panned right, the vault is on the page ({kp})")
        pg.mouse.move(kp["x"], kp["y"]); pg.wait_for_timeout(300)
        r = rect("#kppop")
        check(r and "SSH key" in pg.evaluate("() => document.getElementById('kppop').textContent")
              and "Never in it, on purpose" in pg.evaluate("() => document.getElementById('kppop').textContent"),
              f"FR178: hovering the vault shows what dash keeps in the database, and what never goes in ({r})")
        if OUT: pg.screenshot(path=OUT + "/kp-hover.png")
        pg.mouse.move(5, 300); pg.wait_for_timeout(200)
        check(rect("#kppop") is None, "away from the vault the table is gone")
        check(pg.request.get(SITE + "docs/keepass.html").status == 200, "FR178: the whole list (docs/keepass.html, the vault's click target) is served")
        go("setup-map;method=usb;net=0d;reach=tailscale;scenario=first;tor=off;step=1")
        check(not pg.evaluate("() => document.querySelectorAll('.howscreen').length") and [x["rec"] for x in screens() if x["node"] == "you"] == ["fx-usb-notor"],
              "FR177: the account step still plays the install line on the screen")
        check(bool(pg.evaluate("() => document.querySelector('.kp-hot')")), "FR177: the vault is still parked there in the next step")
        # FR188 (changed FR171): the account step shows only its caption — no how-to block, no small picture, nothing over the left half
        check(not pg.evaluate("() => document.querySelectorAll('#stepcap .sc-how, #stepcap img, #howpop').length"),
              "FR188: the account step's text is its caption only — no how-to block, no picture")
        # FR177: a view whose own recording is not made yet (tor=on, and only the tor=off one exists) plays that one — never a
        # black screen; a recording that holds exactly still wins (fx-usb names only method and matches tor=on above)
        go("setup-map;method=usb;net=0d;reach=tailscale;scenario=first;tor=on;step=0")
        tor_you = [x["rec"] for x in screens() if x["node"] == "you"]
        check(tor_you == ["fx-usb"], f"FR177: tor=on plays the exact match while one holds (fx-usb names only method; {tor_you})")
        pg.route("**/media/recordings/index.json", lambda r: r.fulfill(path=tmp + "/index2.json", content_type="application/json"))
        go("setup-map;method=usb;net=0d;reach=tailscale;scenario=first;tor=on;step=0")
        tor_you = [x["rec"] for x in screens() if x["node"] == "you"]
        check(tor_you == ["fx2-notor"], f"FR177: with only the tor=off recording made, tor=on plays it (its title says --no-tor; {tor_you})")
        pg.unroute("**/media/recordings/index.json")
        # FR198: the Tor-only route reads Tor n/a — both apps differ from it only in tor; the one through Tor stands in, even listed second
        pg.route("**/media/recordings/index.json", lambda r: r.fulfill(path=tmp + "/index3.json", content_type="application/json"))
        go("setup-map;method=usb;net=0d;reach=onion;tor=on;step=all")
        on_phone = [x["rec"] for x in screens() if x["node"] == "myphone"]
        check(on_phone == ["fx3-app-tor"], f"FR198: Tor only (.onion) with no app recording of its own: the phone plays the app through Tor ({on_phone})")
        go("setup-map;method=usb;net=0d;reach=tailscale;scenario=first;tor=off;step=all")
        on_phone = [x["rec"] for x in screens() if x["node"] == "myphone"]
        check(on_phone == ["fx3-app-https"], f"FR198: and Tor off still plays the https one ({on_phone})")
        pg.unroute("**/media/recordings/index.json")
        # FR197: in the story your phone (and its tunnel) comes with the friend's — the share step (step 5 of the Tailscale story) —, not before
        go("setup-map;method=usb;net=0d;reach=tailscale;scenario=first;tor=off;step=4")
        check(not pg.evaluate("() => !!document.querySelector('.node[data-id=\"myphone\"]')") and "myphone" not in [x["node"] for x in screens()],
              "FR197: step 4 (the keys into KeePass) has no phone yet")
        go("setup-map;method=usb;net=0d;reach=tailscale;scenario=first;tor=off;step=5")
        p5 = ([x["rec"] for x in screens() if x["node"] == "myphone"], pg.evaluate("() => document.querySelectorAll('.edge[data-edge=\"e_myphone\"]').length"))
        check(p5 == (["fx-app"], 1), f"FR197: step 5 (send your friend the link) draws your phone with its tunnel, the app playing on it ({p5})")
        go("setup-map;method=usb;tor=off;step=all")
        # a drag on the screen is the diagram's (the box moves or the view pans): no player
        pg.mouse.move(a["x"] + a["w"] / 2, a["y"] + a["h"] / 2); pg.mouse.down(); pg.mouse.move(a["x"] + 120, a["y"] + 90, steps=6); pg.mouse.up(); pg.wait_for_timeout(300)
        check(not pg.evaluate("() => !!document.querySelector('.rec-overlay')"), "a drag that starts on a screen opens nothing")
        go("setup-map;method=usb;tor=off;step=all"); s = screens(); a = next(x for x in s if x["node"] == "server")
        pg.mouse.move(a["x"] + a["w"] / 2, a["y"] + a["h"] / 2); pg.mouse.down(); pg.mouse.up(); pg.wait_for_timeout(1500)
        v = vids()
        check(len(v) == 2 and "fx/host.mp4" in v[0]["src"] and "fx/server.mp4" in v[1]["src"] and pg.inner_text(".rec-title").startswith("USB install, no Tor"),
              "a click on a screen opens the player: the install line left, the server's screen right")
        check(not v[0]["paused"] and v[1]["paused"] and v[1]["veil"] and not any(x["err"] for x in v),
              "it plays; the server's video waits (it starts 3 s into the recording) and says why")
        pg.wait_for_timeout(3200); v = vids()
        check(not v[1]["paused"] and not v[1]["veil"] and abs((v[0]["t"] - 3) - v[1]["t"]) < 0.8, "at its moment the server's video joins, in step (%.1f / %.1f)" % (v[0]["t"], v[1]["t"]))
        pg.click(".rec-video >> nth=1"); pg.wait_for_timeout(300); v = vids()
        check(v[0]["paused"] and v[1]["paused"], "a click on a video pauses both")
        bar = pg.locator(".rec-bar >> nth=0").bounding_box()
        pg.mouse.move(bar["x"] + 6, bar["y"] + bar["height"] / 2); pg.mouse.down(); pg.mouse.move(bar["x"] + bar["width"] * 0.75, bar["y"] + bar["height"] / 2, steps=8); pg.mouse.up()
        pg.wait_for_timeout(700); v = vids()
        check(abs(v[0]["t"] - 6) < 0.7 and abs(v[1]["t"] - (v[0]["t"] - 3)) < 0.5, "dragging the left bar to three quarters moves the right video to the same moment (%.1f / %.1f)" % (v[0]["t"], v[1]["t"]))
        if OUT: pg.screenshot(path=OUT + "/rec-player.png")
        pg.click(".rec-chapter >> nth=0"); pg.wait_for_timeout(500); v = vids()
        check(v[0]["t"] < 1.6 and v[1]["veil"], "a chapter jumps both to its moment (before the server is on: it waits again)")
        pg.click(".rec-alsobtn"); pg.wait_for_timeout(1000); v = vids()
        check(len(v) == 1 and "fx/app.mp4" in v[0]["src"] and pg.inner_text(".rec-title").startswith("The app"), "\"goes with it\" opens the app's recording, one video")
        pg.keyboard.press("Escape"); pg.wait_for_timeout(300)
        check(not pg.evaluate("() => !!document.querySelector('.rec-overlay')") and pg.evaluate("() => location.hash") == h0, "Esc closes it; the diagram's link is as it was")
        go("setup-map;method=usb;tor=on;step=all"); s = screens()
        check(sorted((x["node"], x["rec"]) for x in s) == [("myphone", "fx-app"), ("server", "fx-usb"), ("you", "fx-usb")],
              "usb, Tor on: the recording of any USB install (the one for Tor off does not hold); the phone plays the app's for Tor off (FR177: no other app recording holds)")
        go("setup-map;method=cable;step=all")
        check(screens() == [], "an install by cable: no recording is of it, so no screen plays one")
        check(pg.evaluate("() => !!document.getElementById('reclink') && document.getElementById('reclink').getAttribute('href') === 'recordings.html'"), "the bar links to the list of recordings")

        # ── the list ──
        pg.goto(SITE + "recordings.html", wait_until="networkidle"); pg.wait_for_timeout(500)
        todo = [r["id"] for r in json.load(open("docs/recordings/scenarios.json"))["recordings"]]
        check(pg.evaluate("() => [...document.querySelectorAll('.rec-group')].map(e => e.textContent)") == ["Install", "The app", "Not made on this computer"]
              and pg.evaluate("() => document.querySelectorAll('.rec-item:not(.rec-todo)').length") == 3, "recordings.html lists them by group")
        check(pg.evaluate("() => [...document.querySelectorAll('.rec-todo')].map(e => e.id.replace('item-', ''))") == todo
              and all("./dash record " in t for t in pg.evaluate("() => [...document.querySelectorAll('.rec-todo .rec-meta')].map(e => e.textContent)")),
              "and names what is not made here (every scenario: this check's recordings are its own), each with the command that makes it")
        link = pg.evaluate("() => document.querySelector('#item-fx-usb-notor .rec-indiagram').getAttribute('href')")
        check(link == "flow.html#setup-map;method=usb;tor=off;step=all", "a recording links to the view of the diagram it is of (%s)" % link)
        if OUT: pg.screenshot(path=OUT + "/rec-list.png")
        pg.click("#item-fx-usb-notor .rec-thumbs"); pg.wait_for_timeout(900)
        check(pg.evaluate("() => location.hash") == "#rec=fx-usb-notor" and len(vids()) == 2, "a click opens the player and names the recording in the link")
        pg.click(".rec-alsobtn"); pg.wait_for_timeout(900)
        check(pg.evaluate("() => location.hash") == "#rec=fx-app" and len(vids()) == 1, "\"goes with it\" opens the other one, and the link names it")
        pg.keyboard.press("Escape"); pg.wait_for_timeout(300)
        check(pg.evaluate("() => location.hash") == "" and not pg.evaluate("() => !!document.querySelector('.rec-overlay')"), "Esc closes it and clears the link")
        pg.goto("about:blank"); pg.goto(SITE + "recordings.html#rec=fx-usb-notor;at=5;paused", wait_until="networkidle"); pg.wait_for_timeout(1500); v = vids()
        check(len(v) == 2 and abs(v[0]["t"] - 5) < 0.5 and abs(v[1]["t"] - 2) < 0.5 and v[0]["paused"], "a link with ;at=5;paused opens it there, still (%s)" % [round(x["t"], 1) for x in v])
        check(not errs, "no page error, nothing saved (%s)" % errs[:3])
        b.close()
finally:
    srv.shutdown(); shutil.rmtree(tmp, ignore_errors=True)
print("\nall good" if not bad else "\n%d check(s) FAILED" % bad)
sys.exit(1 if bad else 0)
