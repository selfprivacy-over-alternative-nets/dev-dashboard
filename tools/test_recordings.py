#!/usr/bin/env python3
"""The recorder's own parts (req 219), without a VM, a server, the app or the internet:

    python3 tools/test_recordings.py

  1. tools/rec_term.py   a real bash in a pty: a typed command, a typed answer, a hidden answer (never in the recording), a
                         heading marked, something "done by hand", exit statuses, a question that waits is in the file at once,
                         a question asked too often ends the recording
  2. tools/rec_render.py `frames` (a server's screen from pictures of two sizes: each on the screen for its own time, none lost),
                         `parts` (stretches of a screen recording, joined; FR198: --pointer, the flows' presses drawn), `term` (when agg is here) — needs ffmpeg
  3. tools/record.py     the made-up USB stick in lsblk's overview only, the index (where the site shows a recording is the
                         scenario's word), which stretch of an app's recording shows its window, a server stays on exactly for the
                         app recording that follows it, and every scenario in docs/recordings/scenarios.json is well formed
  4. tools/rec_vm.sh     refuses what it must (no tag, an unknown argument)
  5. tools/rec_forward.py  a made-up name and a name under it go to the address given, any other name where it was asked to go,
                         the bytes pass both ways as they are, only CONNECT is answered, its log holds names and no address
"""
import json, os, shutil, subprocess, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, REPO)
bad = 0


def check(cond, what):
    global bad
    print(("ok   " if cond else "FAIL ") + what)
    bad += 0 if cond else 1


def ff(*a):
    return subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y"] + list(a), capture_output=True, text=True)


def colour_at(video, t):
    """The video's picture at second t, as one (r, g, b)."""
    p = subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-ss", "%.3f" % t, "-i", video, "-frames:v", "1", "-vf", "scale=1:1",
                        "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True)
    return tuple(p.stdout[:3]) if len(p.stdout) >= 3 else None


def pixel_at(video, t, x, y):
    """The video's pixel (x, y) at second t, as (r, g, b)."""
    p = subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-ss", "%.3f" % t, "-i", video, "-frames:v", "1", "-vf", "format=rgb24,crop=1:1:%d:%d" % (x, y),
                        "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True)
    return tuple(p.stdout[:3]) if len(p.stdout) >= 3 else None


def near(c, want):
    return c is not None and all(abs(a - b) < 60 for a, b in zip(c, want))


def test_term(tmp):
    print("== rec_term.py: a real terminal, typed into ==")
    hand = os.path.join(tmp, "hand-was-here")
    plan = {"title": "a test", "commands": [
        "read -p 'name? ' n; echo \"hi $n\"; python3 -c \"import getpass; print(len(getpass.getpass('secret: ')))\"; printf '== 1/2 a heading ==\\n'; echo TAKE IT OUT; sleep 1; false",
        "true"],
        "answers": [{"name": "the name", "expect": r"name\? $", "send": "demo"},
                    {"name": "the secret", "expect": r"secret: $", "send": "s3cret-NEVER-shown", "hidden": True},
                    {"name": "it is taken out", "expect": r"TAKE IT OUT", "run": ["touch", hand], "max": 1}],
        "marks": [r"^== (.*) ==$"], "env": {"SP_TEST_VALUE": "from the plan"}}
    pf, cast = os.path.join(tmp, "plan.json"), os.path.join(tmp, "t.cast")
    with open(pf, "w") as f:
        json.dump(plan, f)
    p = subprocess.run([sys.executable, os.path.join(HERE, "rec_term.py"), "--out", cast, "--plan", pf, "--cols", "100", "--rows", "20", "--cwd", tmp, "--timeout", "60"],
                       capture_output=True, text=True)
    check(p.returncode == 0, "the recorder ends with exit 0 (%d) %s" % (p.returncode, (p.stderr or "").strip()[-200:]))
    lines = open(cast, encoding="utf-8").read().splitlines()
    head, ev = json.loads(lines[0]), [json.loads(x) for x in lines[1:]]
    text = "".join(e[2] for e in ev)
    check(head.get("version") == 2 and head.get("width") == 100 and head.get("height") == 20, "an asciicast v2 file of the size asked for")
    check(all(ev[i][0] <= ev[i + 1][0] for i in range(len(ev) - 1)) and all(e[1] == "o" for e in ev), "its events are in order, output only")
    check("hi demo" in text and "name? " in text, "the typed answer is in it, and what the program said to it")
    check("s3cret-NEVER-shown" not in open(cast, encoding="utf-8").read(), "the hidden answer is nowhere in the recording")
    check("\n18\r\n" in text or "18\r\n" in text, "the program did get the hidden answer (its length is printed)")
    check("sp-rec-prompt" not in text and "\x1b]9999" not in text, "the recorder's own prompt mark is not in the recording")
    m = json.load(open(cast + ".marks.json"))
    check([c["exit"] for c in m["commands"]] == [1, 0], "each command's exit status is kept (%s)" % [c.get("exit") for c in m["commands"]])
    check([x["text"] for x in m["lines"]] == ["1/2 a heading"], "the heading is marked, with its moment")
    typed = {x["name"]: x["typed"] for x in m["answers"]}
    check(typed == {"the name": "demo", "the secret": "(hidden)"}, "what was typed is listed — the hidden answer as (hidden)")
    check(os.path.exists(hand) and [h["name"] for h in m["hands"]] == ["it is taken out"], "the thing done by hand was done, and is listed as that")
    check("s3cret" not in open(cast + ".marks.json").read(), "the marks hold no hidden answer either")

    # a question that waits for its answer is in the file while it waits (what stood still at "4:32" on 2026-12-12)
    plan = {"commands": ["printf 'first\\n'; sleep 0.2; read -p 'Finish now? [Y/n] ' a"], "answers": [], "marks": []}
    with open(pf, "w") as f:
        json.dump(plan, f)
    cast2 = os.path.join(tmp, "w.cast")
    pr = subprocess.Popen([sys.executable, os.path.join(HERE, "rec_term.py"), "--out", cast2, "--plan", pf, "--cwd", tmp, "--timeout", "8"],
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    seen = False
    for _ in range(40):
        time.sleep(0.15)
        if os.path.exists(cast2) and "Finish now? [Y/n] " in open(cast2, encoding="utf-8").read():
            seen = True
            break
    check(seen, "a question that waits is readable in the file within a few seconds")
    rc = pr.wait(timeout=30)
    check(rc == 4, "a question nobody answers ends the recording at its time limit (exit 4, got %d)" % rc)

    # the same question again and again: answered at most `max` times, then the recording stops (no endless loop)
    plan = {"commands": ["while true; do read -p 'again? ' a; done"], "answers": [{"name": "again", "expect": r"again\? $", "send": "x", "max": 2}], "marks": []}
    with open(pf, "w") as f:
        json.dump(plan, f)
    p = subprocess.run([sys.executable, os.path.join(HERE, "rec_term.py"), "--out", os.path.join(tmp, "l.cast"), "--plan", pf, "--cwd", tmp, "--timeout", "30"],
                       capture_output=True, text=True)
    check(p.returncode == 3, "a question asked more often than its answer allows ends the recording (exit 3, got %d)" % p.returncode)


def test_render(tmp):
    print("== rec_render.py ==")
    if not shutil.which("ffmpeg"):
        print("skip (no ffmpeg on this computer)")
        return
    d, out = os.path.join(tmp, "f.d"), os.path.join(tmp, "out")
    os.makedirs(d)
    for name, size, col in (("000001.png", "640x480", "red"), ("000003.png", "1280x800", "lime"), ("000007.png", "1280x800", "blue")):
        ff("-f", "lavfi", "-i", "color=c=%s:s=%s" % (col, size), "-frames:v", "1", "-update", "1", os.path.join(d, name))
    lst = os.path.join(tmp, "s.frames")
    with open(lst, "w") as f:   # red 1 s, green 3.5 s, blue 5.5 s
        f.write("\n".join(["1000.0 000001.png", "1000.5 000001.png", "1001.0 000003.png", "1001.5 000003.png", "1004.0 000003.png",
                           "1004.5 000007.png", "1005.0 000007.png", "1009.5 000007.png"]) + "\n")
    p = subprocess.run([sys.executable, os.path.join(HERE, "rec_render.py"), "frames", "--list", lst, "--dir", d, "--out", out, "--name", "server", "--preview-seconds", "5"],
                       capture_output=True, text=True)
    check(p.returncode == 0, "frames: renders (%s)" % (p.stderr.strip()[-200:] or "ok"))
    if p.returncode == 0:
        j = json.loads(p.stdout.strip().splitlines()[-1])
        mp4 = os.path.join(out, "server.mp4")
        check(abs(j["seconds"] - 10.0) < 0.3 and (j["width"], j["height"]) == (1280, 800), "frames: the video is as long as the pictures span (%.1f s), 1280x800" % j["seconds"])
        got = [colour_at(mp4, t) for t in (0.4, 2.0, 4.2, 4.9, 9.6)]
        # the smaller picture sits in the middle of the frame, black around it: red, darker
        check(got[0] is not None and got[0][0] > 60 and got[0][1] < 60 and near(got[1], (0, 255, 0)) and near(got[2], (0, 255, 0))
              and near(got[3], (0, 0, 255)) and near(got[4], (0, 0, 255)),
              "frames: every picture is on the screen at its own time — the first, smaller one too (%s)" % (got,))
        check(all(os.path.getsize(os.path.join(out, x)) > 100 for x in ("server.preview.gif", "server.poster.png")), "frames: the preview and the poster are there")
        keys = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "packet=pts_time,flags", "-of", "csv=p=0", mp4], capture_output=True, text=True).stdout
        kt = [float(x.split(",")[0]) for x in keys.splitlines() if ",K" in x]
        check(len(kt) >= 4 and max(b - a for a, b in zip(kt, kt[1:])) <= 2.05, "a keyframe every 2 s at most: the bar can be dragged anywhere")
    # FR196: the server's console at two sizes — the installer's 880 × 560 (the size it is told), the installed system's 800 × 600 — and
    # the firmware's larger screen: the video is 880 × 600, both consoles at their own pixels (a black border, never scaled: their
    # letters stay one size), the firmware's screen made smaller
    d2, out2 = os.path.join(tmp, "f2.d"), os.path.join(tmp, "out2")
    os.makedirs(d2)
    for name, size, col in (("000001.png", "1024x768", "white"), ("000002.png", "880x560", "lime"), ("000003.png", "800x600", "blue")):
        ff("-f", "lavfi", "-i", "color=c=%s:s=%s" % (col, size), "-frames:v", "1", "-update", "1", os.path.join(d2, name))
    lst2 = os.path.join(tmp, "s2.frames")
    with open(lst2, "w") as f:   # firmware 1 s, the installer 2 s, the installed system 2.5 s
        f.write("\n".join(["2000.0 000001.png", "2001.0 000002.png", "2003.0 000003.png", "2005.0 000003.png"]) + "\n")
    p = subprocess.run([sys.executable, os.path.join(HERE, "rec_render.py"), "frames", "--list", lst2, "--dir", d2, "--out", out2, "--name", "server",
                        "--size", "880x560", "--preview-seconds", "3"], capture_output=True, text=True)
    check(p.returncode == 0, "frames at the console's size: renders (%s)" % (p.stderr.strip()[-200:] or "ok"))
    if p.returncode == 0:
        j = json.loads(p.stdout.strip().splitlines()[-1]); mp4 = os.path.join(out2, "server.mp4")
        check((j["width"], j["height"]) == (880, 600), "frames: 880 × 560 asked, an 800 × 600 console in it: the video is 880 × 600 (%dx%d)" % (j["width"], j["height"]))
        g = [pixel_at(mp4, 2.0, x, y) for x, y in ((2, 300), (440, 8), (440, 30))]
        check(near(g[0], (0, 255, 0)) and near(g[1], (0, 0, 0)) and near(g[2], (0, 255, 0)),
              "frames: the 880 × 560 console fills the width, a 20-pixel border above — not scaled (%s)" % (g,))
        bl = [pixel_at(mp4, 4.0, x, y) for x, y in ((20, 300), (60, 300), (440, 2))]
        check(near(bl[0], (0, 0, 0)) and near(bl[1], (0, 0, 255)) and near(bl[2], (0, 0, 255)),
              "frames: the 800 × 600 console fills the height, a 40-pixel border at the sides — not scaled (%s)" % (bl,))
    # parts: black 2 s, magenta 3 s, black 2 s — and the visible stretch of it
    cap = os.path.join(tmp, "cap.mkv")
    ff("-f", "lavfi", "-i", "color=c=black:s=320x240:d=2:r=12", "-f", "lavfi", "-i", "color=c=magenta:s=320x240:d=3:r=12", "-f", "lavfi", "-i", "color=c=black:s=320x240:d=2:r=12",
       "-filter_complex", "[0][1][2]concat=n=3:v=1:a=0", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", cap)
    from tools import record
    span = record.visible(cap, 0.0, 7.0)
    check(span is not None and abs(span[0] - 2.0) < 0.4 and abs(span[1] - 5.0) < 0.4, "the stretch of an app's recording that shows its window is found (%s)" % (span,))
    check(record.visible(cap, 0.0, 1.5) is None, "a stretch with no window in it is not a part of the video")
    dark = os.path.join(tmp, "dark.mkv")      # an app with a dark theme (#1c1b1f, darker: #121212) is a window, not the empty screen
    ff("-f", "lavfi", "-i", "color=c=black:s=320x240:d=2:r=12", "-f", "lavfi", "-i", "color=c=0x121212:s=320x240:d=3:r=12", "-f", "lavfi", "-i", "color=c=black:s=320x240:d=2:r=12",
       "-filter_complex", "[0][1][2]concat=n=3:v=1:a=0", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "18", "-pix_fmt", "yuv420p", dark)
    dspan = record.visible(dark, 0.0, 7.0)
    check(dspan is not None and abs(dspan[0] - 2.0) < 0.4 and abs(dspan[1] - 5.0) < 0.4, "a window with a dark theme is not taken for the empty screen (%s)" % (dspan,))
    p = subprocess.run([sys.executable, os.path.join(HERE, "rec_render.py"), "parts", "--part", "%s:%.2f:%.2f" % (cap, span[0], span[1]), "--part", "%s:2.5:4.5" % cap,
                        "--out", out, "--name", "app", "--preview-seconds", "5"], capture_output=True, text=True)
    check(p.returncode == 0, "parts: renders (%s)" % (p.stderr.strip()[-200:] or "ok"))
    if p.returncode == 0:
        j = json.loads(p.stdout.strip().splitlines()[-1])
        check(abs(j["seconds"] - (span[1] - span[0] + 2.0)) < 0.5 and near(colour_at(os.path.join(out, "app.mp4"), 1.0), (255, 0, 255)),
              "parts: the stretches one after the other, nothing black between them (%.1f s)" % j["seconds"])
    # FR198: parts --pointer — the flows' presses drawn as a pointer in a yellow ring, where and when they were (in the joined video's time)
    ev = os.path.join(tmp, "pointer.json")
    with open(ev, "w") as f:
        json.dump([[3.0, "down", 100, 80], [3.01, "up", 100, 80], [4.0, "down", 250, 180], [4.01, "up", 250, 180], [9.0, "down", 10, 10]], f)
    pout = os.path.join(tmp, "ptr")
    p = subprocess.run([sys.executable, os.path.join(HERE, "rec_render.py"), "parts", "--part", "%s:2.0:5.0" % cap, "--out", pout, "--name", "app",
                        "--preview-seconds", "5", "--pointer", ev], capture_output=True, text=True)
    check(p.returncode == 0 and "drawn on" in p.stderr, "parts --pointer: renders (%s)" % (p.stderr.strip()[-200:] or "ok"))
    if p.returncode == 0:
        j, mp4 = json.loads(p.stdout.strip().splitlines()[-1]), os.path.join(pout, "app.mp4")
        g = lambda t, x, y: (pixel_at(mp4, t, x, y) or (0, 0, 0))[1]   # magenta has no green; the yellow ring and the white arrow have
        check(abs(j["seconds"] - 3.0) < 0.3, "parts --pointer: as long as the stretch — nothing re-timed (%.1f s)" % j["seconds"])
        check(g(1.0, 120, 80) > 100 and g(1.0, 300, 220) < 50, "parts --pointer: the click at 3.0 s of the file is at 1.0 s of the video, a yellow ring round (100, 80); none far from it (%d / %d)"
              % (g(1.0, 120, 80), g(1.0, 300, 220)))
        check(g(2.0, 270, 180) > 100 and g(2.0, 120, 80) < 50, "parts --pointer: the next click — the pointer went there (%d / %d)" % (g(2.0, 270, 180), g(2.0, 120, 80)))
    from tools import rec_render as RR
    seg = RR.pointer_segments([[3.0, "down", 100, 80], [3.01, "up", 100, 80], [7.0, "down", 50, 50]], [(2.0, 5.0), (6.0, 8.0)])
    a, b = RR.pointer_at(seg, 0.0, 320, 240), RR.pointer_at(seg, 1.0 - RR.GLIDE / 2, 320, 240)
    c, d = RR.pointer_at(seg, 1.0 + RR.FLASH / 2, 320, 240), RR.pointer_at(seg, 2.9, 320, 240)
    check(a and (a["x"], a["y"]) == (160, 120) and b and 100 < b["x"] < 160 and 80 < b["y"] < 120,
          "pointer: it waits in the middle, then glides to where the flow presses (%s → %s)" % ((a or {}).get("x"), (b or {}).get("x")))
    check(c and c["flash"] is not None and 0.4 < c["flash"] < 0.6 and not c["held"] and d and d["flash"] is None and (d["x"], d["y"]) == (100, 80),
          "pointer: a click flashes for %.1f s, then the pointer stays where it clicked" % RR.FLASH)
    e = RR.pointer_at(seg, 3.0, 320, 240)
    check(e and (e["x"], e["y"]) == (160, 120) and RR.pointer_at(RR.pointer_segments([], [(0.0, 2.0)]), 1.0, 320, 240) is None,
          "pointer: each flow's stretch starts it in the middle again; a stretch without presses has none")
    agg = shutil.which("agg") or (os.path.expanduser("~/.local/bin/agg") if os.access(os.path.expanduser("~/.local/bin/agg"), os.X_OK) else None)
    cast = os.path.join(tmp, "t.cast")
    if agg and os.path.exists(cast):
        p = subprocess.run([sys.executable, os.path.join(HERE, "rec_render.py"), "term", "--cast", cast, "--out", out, "--name", "host", "--preview-seconds", "5"],
                           capture_output=True, text=True)
        check(p.returncode == 0, "term: the terminal's recording renders, not re-timed (%s)" % (p.stderr.strip()[-200:] or "ok"))
    else:
        print("skip term (no agg on this computer)")


def test_record(tmp):
    print("== record.py ==")
    from tools import record
    sc = record.load_scenarios()
    ids = [r["id"] for r in sc["recordings"]]
    check(len(ids) == len(set(ids)) and all(__import__("re").match(r"^[a-z0-9-]+$", i) for i in ids), "scenarios.json: every recording has its own id (%s)" % ", ".join(ids))
    diagram = json.load(open(os.path.join(REPO, "docs", "diagrams", "setup-map.json")))
    toggles = {t["id"]: [o["value"] if isinstance(o, dict) else o for o in t.get("options", [])] for t in diagram["meta"]["toggles"]}
    nodes = {n["id"] for n in diagram["nodes"]}
    ok = True
    for r in sc["recordings"]:
        kind = r.get("kind", "install")
        ok &= kind in ("install", "app") and bool(r.get("title")) and bool(r.get("group"))
        if kind == "install":
            line = r["line"].format(stick=sc["stick"]["path"], domain=sc["domain"])
            # the made-up domain, or — where a route names the server (--reach onion / tailscale / cloudflare trycf) — the placeholder
            ok &= line.startswith("./dash run install --to-usb ") and (sc["domain"] in line or ("--reach " in line and "--domain selfprivacy.box " in line))
        else:
            ok &= r.get("server") in ids and ids.index(r["server"]) < ids.index(r["id"]) and bool(r.get("flows"))
            ok &= all(os.path.isfile(os.path.join(REPO, "flutter", f["flow"] + "_flow_test.dart")) and f.get("text") for f in r.get("flows", []))
        for w in r.get("with", []):
            ok &= w in ids
        ok &= set(r.get("needs", [])) <= {"tor"}
        show = r.get("show") or {}
        for k, vals in (show.get("when") or {}).items():
            ok &= k in toggles and all(v in toggles[k] for v in vals)
        for node, pane in (show.get("screens") or {}).items():
            ok &= node in nodes and pane in ("host", "server", "app")
    check(ok, "scenarios.json: each is an install line or the app on an earlier one's server; `show` names toggles, values and screens the setup diagram has")
    import glob
    flows = sorted(glob.glob(os.path.join(REPO, "flutter", "*_flow_test.dart")))
    held = [f for f in flows if "Platform.environment['SHOT_HOLD_MS']" in open(f).read() and "if (shotHoldMs > 0) {" in open(f).read()]
    check(flows and held == flows, "every flow waits on a screen it has a check for when it is filmed (SHOT_HOLD_MS), and only then (%d of %d)" % (len(held), len(flows)))
    drawn = [f for f in flows if "Platform.environment['SP_REC_POINTER'] == '1'" in open(f).read() and "pointerRouter.addGlobalRoute" in open(f).read()]
    check(drawn == flows, "every flow prints its pointer events when filmed (SP_REC_POINTER, FR198) (%d of %d)" % (len(drawn), len(flows)))
    check(sc["domain"] == "example.org", "the domain every recording uses is example.org")
    # the address the line named for the app, read from the recorded terminal (the app of a route's recording is built for THAT)
    cast = os.path.join(tmp, "app-address.cast")
    with open(cast, "w") as f:
        f.write('{"version": 2, "width": 110, "height": 32}\n')
        for t, text in ((0.5, "\x1b[1m== Commands for this server ==\x1b[0m\r\n"), (0.6, "      \x1b[1m./dash app --domain example.org --no-apex --token \"$TOKEN\"\x1b[0m\r\n"),
                        (0.7, "      ./dash app --domain cold-pine-1234.trycloudflare.com --apex --token \"$TOKEN\"\r\n")):
            f.write(json.dumps([t, "o", text]) + "\n")
    got = record.app_address(cast)
    check(got == {"domain": "cold-pine-1234.trycloudflare.com", "apex": True, "onion": False}, "app_address: the LAST ./dash app line the install named, its --apex read (%s)" % got)
    with open(cast, "w") as f:
        f.write('{"version": 2}\n' + json.dumps([1.0, "o", "./dash app --domain " + "a" * 56 + ".onion --token \"$TOKEN\"\r\n"]) + "\n")
    got = record.app_address(cast)
    check(got.get("onion") is True and got.get("apex") is False, "app_address: an onion address is one, without --apex (%s)" % got)
    with open(cast, "w") as f:
        f.write('{"version": 2}\n' + json.dumps([1.0, "o", "the line stopped before its end\r\n"]) + "\n")
    check(record.app_address(cast) == {}, "app_address: nothing named = {}")
    # verify item 30: the server's ways in, from its install line, and the address the app is built for
    ways = {r["id"]: record.tor_ways(sc, r) for r in sc["recordings"]}
    check(ways.get("usb-https") == ways.get("app-https") == "off" and ways.get("app-tor") == "both" and ways.get("app-trycf") == "off"
          and ways.get("app-trycf-tor") == "both" and ways.get("app-onion") == "only", "tor_ways: read from the server's line (%s)" % ways)
    onion = "b" * 56 + ".onion"
    got = [record.app_target("both", {"app": {"domain": onion, "apex": False, "onion": True}}, "example.org"),
           record.app_target("only", {"app": {"domain": onion, "apex": False, "onion": True}}, "selfprivacy.box"),
           record.app_target("both", {"app": {"domain": "cold-pine-1234.trycloudflare.com", "apex": True, "onion": False}}, "selfprivacy.box"),
           record.app_target("off", {}, "example.org")]
    check(got == [("example.org", False, False), (onion, False, True), ("cold-pine-1234.trycloudflare.com", True, False), ("example.org", False, False)],
          "app_target: a server with a name AND Tor — the app on the name, never the onion the line named; the onion only where Tor is "
          "the one way in; a route's name as the line named it (%s)" % got)
    flows = {r["id"]: [f["flow"] for f in r.get("flows", [])] for r in sc["recordings"] if r.get("kind") == "app"}
    check(flows and all("tor" in f for f in flows.values()), "every app recording shows the second way in as the app has it — the tor flow (%s)" % flows)
    # wait_name: the zone's own nameservers, three good looks IN A ROW; a "no such name" between starts the count again
    answers = iter([["104.16.0.1"], [], ["104.16.0.1"], ["104.16.0.1"], ["104.16.0.1"], ["104.16.0.9"]])
    seen = []
    got = record.wait_name("cold-pine-1234.trycloudflare.com", every=0, look=lambda h: seen.append(h) or next(answers))
    check(got == ["104.16.0.1"] and len(seen) == 5 and set(seen) == {"cold-pine-1234.trycloudflare.com"},
          "wait_name: the addresses once the name was named three times in a row (%s after %d looks)" % (got, len(seen)))
    check(record.wait_name("x.trycloudflare.com", every=0, most=0, look=lambda h: []) is None, "wait_name: never named = None")
    # name_look: the zone's own nameservers where they can be asked; this computer's resolver where they cannot (a VPN's DNS only)
    sys.path.insert(0, record.HERE)
    import dns_wire
    real_find = dns_wire.find_zone

    def refused(dns, host):
        raise dns_wire.CannotCheck("none of the nameservers of '.' answers from this network")
    try:
        dns_wire.find_zone = lambda dns, host: {"servers": []}
        own = record.name_look("cold-pine-1234.trycloudflare.com")[0]
        dns_wire.find_zone = refused
        here = record.name_look("cold-pine-1234.trycloudflare.com")[0]
    finally:
        dns_wire.find_zone = real_find
    check(own is record.at_its_nameservers and here is record.at_resolver_here,
          "name_look: at the zone's own nameservers — at this computer's resolver only where those cannot be asked (%s, %s)" % (own.__name__, here.__name__))
    real_gai = record.socket.getaddrinfo

    def no_such_name(*a, **k):
        raise record.socket.gaierror(-2, "Name or service not known")
    try:
        record.socket.getaddrinfo = no_such_name   # (no resolver asked: these tests go without the internet)
        none = record.at_resolver_here("cold-pine-1234.trycloudflare.com")
    finally:
        record.socket.getaddrinfo = real_gai
    check(record.at_resolver_here("localhost") == ["127.0.0.1"] and none == [],
          "at_resolver_here: the IPv4 addresses the resolver here gives; [] for no such name")
    tor_flow = open(os.path.join(REPO, "flutter", "tor_flow_test.dart")).read()
    check(all(w in tor_flow for w in ("'routeChoice'", "'routeTor'", "'routeInternet'", "Platform.environment['TOR_WAYS']", "'Switch Tor off?'",
                                       "find.text('Cancel')")) and "find.text('Switch off')" not in tor_flow,
          "the tor flow presses the globe, both ways, and answers Cancel — never Switch off: nothing changes on the server")

    # lsblk: only the overview is made up
    rw = os.path.join(tmp, "rw")
    os.makedirs(rw)
    binp = record.lsblk_shim(rw, sc["stick"])
    j = json.loads(subprocess.run([os.path.join(binp, "lsblk"), "-J", "-b", "-o", "NAME"], capture_output=True, text=True).stdout)
    usb = [b for b in j["blockdevices"] if b.get("tran") == "usb"]
    check(len(usb) == 1 and usb[0]["path"] == sc["stick"]["dev"] and usb[0]["children"][0]["mountpoints"] == [sc["stick"]["path"]],
          "the recorded terminal's lsblk shows the made-up stick in its overview (-J)")
    real = subprocess.run(["lsblk", "-dn", "-o", "NAME"], capture_output=True, text=True).stdout
    check(subprocess.run([os.path.join(binp, "lsblk"), "-dn", "-o", "NAME"], capture_output=True, text=True).stdout == real,
          "every other question to lsblk gets this computer's real answer")

    # the index: recording.json says what was recorded, the scenario where the site shows it
    out = os.path.join(tmp, "media")
    keep = record.OUT, record.SCENARIOS
    try:
        record.OUT = out
        for rid, show in (("usb-https", {"old": True}), ("zz-gone-from-the-scenarios", {"diagram": "setup-map"})):
            os.makedirs(os.path.join(out, rid))
            with open(os.path.join(out, rid, "recording.json"), "w") as f:
                json.dump({"id": rid, "title": rid, "result": {"ok": True}, "panes": [], "show": show}, f)
        os.makedirs(os.path.join(out, "no-recording-json-here"))
        recs = record.write_index()
        want = next(r for r in sc["recordings"] if r["id"] == "usb-https")
        check([r["id"] for r in recs] == ["usb-https", "zz-gone-from-the-scenarios"], "the index lists what was recorded, in the scenarios' order, then the rest")
        check(recs[0]["show"] == want.get("show", {}) and recs[0]["with"] == want.get("with", []) and recs[1]["show"] == {"diagram": "setup-map"},
              "where a recording shows is the scenario's word as it is now; one the scenarios no longer name keeps its own")
        check(json.load(open(os.path.join(out, "index.json")))["recordings"][0]["id"] == "usb-https", "index.json is written")
    finally:
        record.OUT, record.SCENARIOS = keep

    # which server stays on: exactly for the app recording that follows it
    calls = []
    orig = record.record_install, record.record_app, record.remove_server, record.load_scenarios
    tor_orig = record.tor_here
    two = {"domain": "example.org", "stick": sc["stick"], "recordings": [
        {"id": "s1", "title": "s1", "group": "g", "line": "x"}, {"id": "a1", "title": "a1", "group": "g", "kind": "app", "server": "s1", "flows": []},
        {"id": "s2", "title": "s2", "group": "g", "line": "x"}]}
    try:
        record.record_install = lambda sc_, r, a: calls.append(("install", r["id"], a.keep_vm)) or True
        record.record_app = lambda sc_, r, a: calls.append(("app", r["id"], a.keep_vm)) or True
        record.remove_server = lambda rid: calls.append(("remove", rid))
        record.load_scenarios = lambda: two
        rc = record.main(["all"])
        check(rc == 0 and calls == [("install", "s1", True), ("app", "a1", False), ("remove", "s1"), ("install", "s2", False)],
              "all: a server stays on for the app's recording after it, is removed after that, and the next install starts alone (%s)" % calls)
        calls.clear()
        record.main(["s1"])
        check(calls == [("install", "s1", False)], "one install alone: its server does not stay")
        calls.clear()
        record.main(["s1", "--keep-vm"])
        check(calls == [("install", "s1", True)], "--keep-vm: the last recording's server stays")
        calls.clear()
        two["recordings"][0]["needs"] = ["tor"]
        record.tor_here = lambda: False
        rc = record.main(["all"])
        check(rc == 0 and calls == [("install", "s2", False)],
              "a recording that needs Tor, where Tor does not get out, is left out with the app's on its server — not made as a failure (%s)" % calls)
        record.tor_here = lambda: True
        calls.clear()
        record.main(["s1"])
        check(calls == [("install", "s1", False)], "where Tor works it is made")
        del two["recordings"][0]["needs"]
        calls.clear()
        record.record_app = lambda sc_, r, a: (_ for _ in ()).throw(SystemExit("no server"))
        rc = record.main(["a1"])
        check(rc == 1 and calls == [("remove", "s1")], "an app recording that cannot start is a failed one, and leaves no server behind (%s)" % calls)
        record.record_app = lambda sc_, r, a: calls.append(("app", r["id"], a.keep_vm)) or True
        # Tor is looked at again before EACH recording that needs it (2026-12-16: in at nine, kept out at eleven)
        two["recordings"][0]["needs"] = two["recordings"][2]["needs"] = ["tor"]
        looks = iter([True, False])
        record.tor_here = lambda: next(looks)
        calls.clear()
        rc = record.main(["s1", "s2"])
        check(rc == 0 and calls == [("install", "s1", False)], "Tor in at the first, kept out at the second: the second is left out (%s)" % calls)
        # --wait-tor: ONE deadline for the whole command, not the hours again for each recording
        waits, wait_orig = [], record.wait_for_tor
        record.wait_for_tor = lambda until: waits.append(until) or False
        record.tor_here = lambda: False
        calls.clear()
        t0 = time.time()
        record.main(["s1", "s2", "--wait-tor", "2"])
        record.wait_for_tor = wait_orig
        check(calls == [] and len(waits) == 2 and waits[0] == waits[1] and abs(waits[0] - t0 - 7200) < 60,
              "--wait-tor 2: both wait for the same moment, two hours after the start (%s)" % waits)
        del two["recordings"][0]["needs"], two["recordings"][2]["needs"]
        # the app on a server whose one way in is Tor needs Tor too, and so does the `tor` flow on a server with both ways (Tor is
        # chosen in the app there); left out, its server does not stay on
        s1, a1 = two["recordings"][0], two["recordings"][1]
        need = []
        for line, flows in (("x --reach onion", []), ("x --no-tor", [{"flow": "tor"}]), ("x", [{"flow": "tor"}]), ("x", [{"flow": "connect"}])):
            s1["line"], a1["flows"] = line, flows
            need.append(record.app_over_tor(two, a1))
        check(need == [True, False, True, False] and not record.app_over_tor(two, s1),
              "app_over_tor: Tor only — yes; no Tor — no; both ways — only with the tor flow; an install — no (%s)" % need)
        s1["line"], a1["flows"] = "x --reach onion", []
        looks = iter([False])
        record.tor_here = lambda: next(looks)
        calls.clear()
        rc = record.main(["s1", "a1"])
        s1["line"] = "x"
        check(rc == 0 and calls == [("install", "s1", True), ("remove", "s1")],
              "Tor kept out after the onion server's line: its app is left out, not failed, and the server is removed (%s)" % calls)
        # a KVM guest (another chat's NixOS VM test): waited for, not a failure; free = two looks in a row without one
        kvm_orig, sleep_orig, wait_orig = record.kvm_guest, time.sleep, record.KVM_WAIT
        slept = []
        time.sleep = lambda n: slept.append(n)
        looks = iter([True, True, False, True, False, False])
        record.kvm_guest = lambda: next(looks)
        record.wait_kvm()
        check(len(slept) == 5 and next(looks, "done") == "done", "a KVM guest: waited for until two looks 30 s apart find none (a guest between them: waited on) (%s)" % slept)
        record.kvm_guest, record.KVM_WAIT = (lambda: True), 0
        try:
            record.wait_kvm()
            check(False, "a KVM guest that does not end: refused when the wait is over")
        except SystemExit as e:
            check("still runs" in str(e), "a KVM guest that does not end: refused when the wait is over")
        record.kvm_guest, time.sleep, record.KVM_WAIT = kvm_orig, sleep_orig, wait_orig
        # a shell that only NAMES qemu-system (another chat's wait loop) is no guest (2026-12-17: one held a recording back 15 min)
        decoy = subprocess.Popen(["bash", "-c", "sleep 4; : qemu-system-x86_64"])
        time.sleep(0.3)
        if subprocess.run(["pgrep", "qemu-system"], capture_output=True).returncode != 0:
            check(not record.kvm_guest(), "a shell whose command line names qemu-system is not a KVM guest")
        else:
            print("skip a KVM guest runs here now: the decoy check needs none")
        decoy.kill()
        # the VM lock (flock ~/.cache/sp-vm.lock, shared with other chats' KVM tests): exclusive while held, waited for, given back
        lock_orig = record.VM_LOCK
        record.VM_LOCK = os.path.join(tmp, "sp-vm.lock")
        free = lambda: subprocess.run(["flock", "-n", record.VM_LOCK, "true"]).returncode == 0
        record.vm_lock_take()
        check(not free(), "the VM lock, taken: a test that takes it with flock(1) cannot start")
        record.vm_lock_give()
        check(free(), "given back: it can")
        holder = subprocess.Popen(["flock", record.VM_LOCK, "sleep", "3"])
        time.sleep(0.5)
        t0 = time.time()
        record.vm_lock_take()
        waited = time.time() - t0
        check(waited > 1.5 and holder.wait() == 0 and not free(), "held by another run: waited for (%.1f s), then ours" % waited)
        record.vm_lock_give()
        # the loop gives it back once no server of ours stays on — after the app on it, not between the install and its app
        held = []
        record.record_install = lambda sc_, r, a: (record.vm_lock_take(), held.append((r["id"], not free())))[1] or True
        record.record_app = lambda sc_, r, a: held.append((r["id"], not free())) or True
        record.remove_server = lambda rid: None
        record.main(["s1", "a1", "s2"])
        check(held == [("s1", True), ("a1", True), ("s2", True)] and free(),
              "the lock is held from the install through the app on its server, and free when the command ends (%s)" % held)
        record.VM_LOCK = lock_orig
    finally:
        record.record_install, record.record_app, record.remove_server, record.load_scenarios = orig
        record.tor_here = tor_orig
    check(record.short("Manager-Ubuntu-SelfPrivacy-Over-Tor") == "backend" and record.short("selfprivacy-api") == "api" and record.short("selfprivacy.org.app") == "app",
          "the checkouts' short names: backend, api, app")


def test_workspace(tmp):
    print("== record.py: a workspace clone stays one the install line takes ==")
    from tools import record
    g = lambda d, *a: subprocess.run(["git", "-C", d, "-c", "user.name=t", "-c", "user.email=t@example.org"] + list(a), capture_output=True, text=True)
    sub, repo = os.path.join(tmp, "subsrc"), os.path.join(tmp, "wsrepo")
    for d in (sub, repo):
        os.makedirs(d)
        g(d, "init", "-q")
    open(os.path.join(sub, "f"), "w").write("1\n")
    g(sub, "add", "f"); g(sub, "commit", "-q", "-m", "s")
    sha = g(sub, "rev-parse", "HEAD").stdout.strip()
    open(os.path.join(repo, "a"), "w").write("a\n")
    g(repo, "add", "a"); g(repo, "update-index", "--add", "--cacheinfo", "160000,%s,deep/app" % sha); g(repo, "commit", "-q", "-m", "r")
    os.makedirs(os.path.join(repo, "deep"), exist_ok=True)
    subprocess.run(["git", "clone", "-q", sub, os.path.join(repo, "deep", "app")], capture_output=True)
    open(os.path.join(repo, "deep", "app", "built"), "w").write("x\n")      # what an app recording leaves: packages, a build
    before = g(repo, "status", "--porcelain").stdout.strip()
    g(repo, "clean", "-q", "-fdx")
    kept = os.path.exists(os.path.join(repo, "deep", "app", "built"))
    record.empty_gitlinks(repo)
    after = g(repo, "status", "--porcelain").stdout.strip()
    check(before != "" and kept and after == "" and os.path.isdir(os.path.join(repo, "deep", "app")) and not os.listdir(os.path.join(repo, "deep", "app")),
          "a submodule's folder that a recording filled is emptied — git clean alone keeps it, and the clone counts as changed (%r → %r)" % (before, after))
    ws = os.path.join(tmp, "ws")
    check(os.path.dirname(os.path.join(ws, os.path.basename(record.APP_SUB))) == ws and not os.path.basename(record.APP_SUB).startswith(record.REPOS[1][0]),
          "the app is cloned beside the backend clone, not into it")


def test_vm():
    print("== rec_vm.sh ==")
    vm = os.path.join(HERE, "rec_vm.sh")
    check(subprocess.run(["bash", "-n", vm]).returncode == 0, "its syntax is right")
    p = subprocess.run(["bash", vm, "state"], capture_output=True, text=True)
    check(p.returncode == 2 and "--tag" in p.stderr, "no --tag: refused")
    p = subprocess.run(["bash", vm, "state", "--tag", "x", "--nonsense", "1"], capture_output=True, text=True)
    check(p.returncode == 2 and "unknown argument" in p.stderr, "an unknown argument: refused")
    src = open(vm).read()
    check("MemoryMax=" in src and "MemorySwapMax=0" in src and "export HOME=" in src, "the VM starts in a scope of its own with a memory limit, with the recording person's own VirtualBox settings")
    import re
    check(not re.search(r"\b\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}\b", src), "no address is written in it (the server's is the host-only network's own, read when it runs)")


def test_forward(tmp):
    import socket, socketserver, threading
    print("== 5. tools/rec_forward.py")

    class Echo(socketserver.BaseRequestHandler):
        def handle(self):
            while True:
                d = self.request.recv(4096)
                if not d:
                    return
                self.request.sendall(b"echo:" + d)

    class S(socketserver.ThreadingTCPServer):
        allow_reuse_address = True
        daemon_threads = True

    echo = S(("127.0.0.1", 0), Echo)
    threading.Thread(target=echo.serve_forever, daemon=True).start()
    eport = echo.server_address[1]
    pf, log = os.path.join(tmp, "fwd.port"), os.path.join(tmp, "fwd.log")
    fwd = subprocess.Popen([sys.executable, os.path.join(HERE, "rec_forward.py"), "--under", "example.org=127.0.0.1", "--port-file", pf, "--log", log])
    try:
        for _ in range(50):
            if os.path.isfile(pf) and open(pf).read().strip():
                break
            time.sleep(0.1)
        port = int(open(pf).read())

        def ask(first, then=None):
            c = socket.create_connection(("127.0.0.1", port), timeout=30)   # (behind a VPN a name that is nowhere takes 10 s to be "not known")
            c.sendall(first.encode() + b"\r\n\r\n")
            got = b""
            while b"\r\n\r\n" not in got:
                d = c.recv(4096)
                if not d:
                    break
                got += d
            back = None
            if then is not None and b" 200 " in got.split(b"\r\n")[0]:
                c.sendall(then)
                back = c.recv(4096)
            c.close()
            return got.split(b"\r\n")[0].decode(), back

        st, back = ask("CONNECT api.example.org:%d HTTP/1.1\r\nHost: api.example.org:%d" % (eport, eport), b"hello")
        check(" 200 " in st and back == b"echo:hello", "a name under the made-up domain goes to the address given, the bytes pass both ways (%s, %r)" % (st, back))
        st, back = ask("CONNECT example.org:%d HTTP/1.1" % eport, b"\x16\x03\x01\x00")
        check(" 200 " in st and back == b"echo:\x16\x03\x01\x00", "the made-up domain itself too — bytes that are no text pass as they are")
        st, back = ask("CONNECT localhost:%d HTTP/1.1" % eport, b"x")
        check(" 200 " in st and back == b"echo:x", "any other name goes where it was asked to go")
        st, _ = ask("CONNECT notexample.org.invalid:%d HTTP/1.1" % eport)
        check(" 502 " in st, "a name that is nowhere: 502, not the named server (%s)" % st)
        st, _ = ask("GET http://example.org/ HTTP/1.1")
        check(" 405 " in st, "only CONNECT is answered (%s)" % st)
        st, _ = ask("CONNECT example.org HTTP/1.1")
        check(" 405 " in st, "a CONNECT without a port is refused (%s)" % st)
        time.sleep(0.3)
        text = open(log).read()
        check(text.count("to the named server") == 2 and text.count("as asked") >= 1, "its log tells which connection went to the named server (%d) and which as asked" % text.count("to the named server"))
        check("127.0.0.1" not in text, "its log holds names, never the address")
        from tools import rec_forward as rf
        check(rf.where("API.Example.Org.", [("example.org", "A")]) == "A" and rf.where("badexample.org", [("example.org", "A")]) is None,
              "a name is under the domain only at a dot (badexample.org is not)")
    finally:
        fwd.terminate()
        fwd.wait(timeout=10)
        echo.shutdown()
    check(fwd.returncode is not None, "it ends when told to")


def main():
    tmp = tempfile.mkdtemp(prefix="sp-rec-test-", dir=os.path.expanduser("~/.cache"))
    try:
        test_term(tmp)
        test_render(tmp)
        test_record(tmp)
        test_workspace(tmp)
        test_vm()
        test_forward(tmp)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("\nall good" if not bad else "\n%d check(s) FAILED" % bad)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
