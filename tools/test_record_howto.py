"""FR162 — the recorder, without Cloudflare: a mock dashboard (served here) with an e-mail address, an account ID and a token in it;
a Chromium started with remote debugging, as you start yours; tools/record_howto.py attached to it (--drive auto). Checks: a frame per
step, every secret's place black in the frame that shows it, the steps' targets marked, the new version in a copy of the manifest
(v + 1, the date, recorded, no secret in it), and checks/howto_check.py on that copy — and that it fails on a manifest with an account ID.

    python3 tools/test_record_howto.py"""
import glob, http.server, json, os, shutil, socket, subprocess, sys, tempfile, threading, time, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import record_howto as R
from PIL import Image

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FAKE_TOKEN = "eyJhIjoiZmFrZS1hY2NvdW50IiwidCI6ImZha2UifQ-test-only-0123456789"
FAKE_ID, FAKE_MAIL, FAKE_NAME = "0123456789abcdef0123456789abcdef", "someone@example.org", "Someone's Account"
FAKE_TSKEY, FAKE_TAILNET = "tskey-" + "auth-" + "kTest0nly" + "CNTRL-0123456789", "tail-test" + "0.ts.net"   # (FR166; two halves: the scan stays quiet)
PAGE = f"""<!doctype html><meta charset=utf-8><style>body{{font:16px sans-serif;margin:0;background:#fff}} header{{padding:10px;background:#eee}}
nav{{position:absolute;left:0;top:60px;width:180px}} main{{margin-left:200px;padding:20px}} button{{font-size:16px;padding:8px 14px}}
pre{{background:#111;color:#eee;padding:10px}}</style>
<header>{FAKE_MAIL} · {FAKE_NAME} · Account ID <span>{FAKE_ID}</span> · <span>{FAKE_TAILNET}</span> · <span>{FAKE_TSKEY}</span></header>
<nav><div>Networking</div><a href="#" id="tun">Tunnels</a></nav>
<main id="m"><h1>Tunnels</h1><button id="c1">Create a tunnel</button></main>
<script>
const m = document.getElementById("m");
document.getElementById("c1").onclick = () => {{ m.innerHTML = '<h1>Name</h1><input type="text" id="nm"> <button id="c2">Create Tunnel</button>';
  document.getElementById("c2").onclick = () => {{ m.innerHTML = '<h1>Install</h1><pre>sudo cloudflared service install {FAKE_TOKEN}</pre>'; }}; }};
</script>"""
bad = 0
def check(ok, what):
    global bad
    bad += not ok; print(("ok   " if ok else "FAIL ") + what)

def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p

tmp = tempfile.mkdtemp(prefix="howto-test-")
try:
    root = os.path.join(tmp, "repo"); os.makedirs(os.path.join(root, "docs", "howto")); os.makedirs(os.path.join(root, "docs", "diagrams"))
    open(os.path.join(tmp, "dash.html"), "w").write(PAGE)
    hp = free_port()
    H = type("H", (http.server.SimpleHTTPRequestHandler,), {"log_message": lambda *a: None, "__init__": lambda self, *a, **k: http.server.SimpleHTTPRequestHandler.__init__(self, *a, directory=tmp, **k)})
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", hp), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{hp}/dash.html"
    man = json.load(open(os.path.join(HERE, "docs", "howto", "howto.json")))
    h = dict(man["cf-tunnel-create"][-1]); h["rows"] = json.loads(json.dumps(h["rows"]).replace("https://dash.cloudflare.com/?to=/:account/tunnels", url))
    mp = os.path.join(root, "docs", "howto", "howto.json"); json.dump({"demo": [dict(h, image="docs/howto/demo/demo.v1.2026-12-04.gif")]}, open(mp, "w"), indent=2)
    os.makedirs(os.path.join(root, "docs", "howto", "demo")); shutil.copy(os.path.join(HERE, h["image"]), os.path.join(root, "docs", "howto", "demo", "demo.v1.2026-12-04.gif"))
    json.dump({"steps": [{"id": "x", "howto": "demo"}]}, open(os.path.join(root, "docs", "diagrams", "d.json"), "w"))
    chrome = sorted(glob.glob("/nix/store/*playwright-chromium/chrome-linux64/chrome"))
    cp = free_port()
    br = subprocess.Popen([chrome[0] if chrome else "chromium", "--headless=new", "--no-sandbox", f"--remote-debugging-port={cp}", f"--user-data-dir={tmp}/profile", "about:blank"],
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(60):
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{cp}/json/version", timeout=1); break
            except Exception:
                time.sleep(0.25)
        frames, meta, nv = R.main(["--manifest", mp, "--id", "demo", "--cdp", f"http://127.0.0.1:{cp}", "--drive", "auto", "--type-as", "selfprivacy",
                                   "--hide", FAKE_NAME, "--today", "2026-12-05"])
    finally:
        br.terminate(); br.wait(10)
    acts = [x["act"] for x in meta if "act" in x]
    check(len(frames) == 7 and acts == ["2", "3a", "3b", "3c", "4"], f"a frame per row / action ({len(frames)} frames, actions {acts})")
    check(all(x["marked"] for x in meta if "act" in x), "every action's target was found and marked (the menu entry, the two buttons, the field, the command)")
    whys = lambda x: sorted({m["why"] for m in x["masks"]})
    f4 = next(x for x in meta if x.get("act") == "4")
    check({"token", "e-mail", "account ID", "name"} <= set(whys(f4)), f"the token's frame masks the token, the e-mail, the account ID and the --hide text ({whys(f4)})")
    check(all({"e-mail", "account ID", "name"} <= set(whys(x)) for x in meta if "act" in x), "every browser frame masks the e-mail, the account ID and the account's name")
    check(all({"key", "tailnet name"} <= set(whys(x)) for x in meta if "act" in x), "every browser frame masks a Tailscale key and a tailnet's name (FR166)")
    k = meta.index(f4); im = frames[k]; tok = next(m for m in f4["masks"] if m["why"] == "token")
    px = im.getpixel((int(tok["x"] + tok["w"] - 4), int(tok["y"] + tok["h"] / 2) + 22))   # (+22: the band above the screenshot)
    check(px == (0, 0, 0), f"the token's place is black in the picture (pixel {px})")
    gif = os.path.join(root, nv["image"]); g = Image.open(gif)
    check(os.path.isfile(gif) and g.n_frames == 7 and nv["image"].endswith("demo.v2.2026-12-05.gif"), f"the GIF: {nv['image']}, {g.n_frames} frames")
    raw = open(mp).read(); m2 = json.loads(raw)
    check([x["v"] for x in m2["demo"]] == [1, 2] and m2["demo"][-1]["imageKind"] == "recorded" and m2["demo"][-1]["checked"] == "2026-12-05", "the manifest: v2, recorded, today's date; v1 kept")
    check(all(x not in raw for x in (FAKE_TOKEN, FAKE_ID, FAKE_MAIL, FAKE_NAME, FAKE_TSKEY, FAKE_TAILNET)), "no secret and no account name in the manifest")
    raw = raw.replace(url, "https://dash.cloudflare.com/?to=/:account/tunnels"); open(mp, "w").write(raw)   # (the mock's own address back to the real deep link)
    rc = subprocess.run([sys.executable, os.path.join(HERE, "checks", "howto_check.py"), "--manifest", mp, "--diagram", os.path.join(root, "docs", "diagrams", "d.json")], capture_output=True, text=True)
    check(rc.returncode == 0, "checks/howto_check.py passes on it" + ("" if rc.returncode == 0 else ":\n" + rc.stdout[-800:]))
    open(mp, "w").write(raw.replace('"recorded"', f'"recorded", "x": "{FAKE_ID}"', 1))
    rc = subprocess.run([sys.executable, os.path.join(HERE, "checks", "howto_check.py"), "--manifest", mp, "--diagram", os.path.join(root, "docs", "diagrams", "d.json")], capture_output=True, text=True)
    check(rc.returncode == 1 and "FAIL no 32-hex" in rc.stdout, "…and fails on a manifest with an account ID in it")
    for bad_text, said, what in ((FAKE_TSKEY, "FAIL no Tailscale key", "a Tailscale key"), (FAKE_TAILNET, "FAIL no tailnet name", "a tailnet's name")):   # (FR166)
        open(mp, "w").write(raw.replace('"recorded"', f'"recorded", "x": "{bad_text}"', 1))
        rc = subprocess.run([sys.executable, os.path.join(HERE, "checks", "howto_check.py"), "--manifest", mp, "--diagram", os.path.join(root, "docs", "diagrams", "d.json")], capture_output=True, text=True)
        check(rc.returncode == 1 and said in rc.stdout, f"…and on one with {what} in it")
    # FR166: a row outside the dashboard (sign up: "choose") is a card — the recorder never touches the browser for it
    class NoPage:
        viewport_size = {"width": 640, "height": 400}
        def __getattr__(self, name): raise AssertionError(f"the recorder used the browser ({name}) for a sign-up row")
    ts = {"rows": [{"say": "Sign up with a login you already have", "href": "https://login.tailscale.com/start", "act": [{"choose": ["Sign up with Google", "Sign up with GitHub"]}]}]}
    try:
        cf, cm = R.record(NoPage(), ts, "auto", "selfprivacy", [], "head"); ok = len(cf) == 1 and cm == [{"row": 1, "masks": []}]
    except AssertionError as e:
        ok = False; print("   ", e)
    check(ok, "a sign-up row (choose) is a card, made without the browser")
    frames[k].save(os.path.join(tmp, "f4.png")); shutil.copy(os.path.join(tmp, "f4.png"), os.environ.get("HOWTO_TEST_SHOT", os.devnull)) if os.environ.get("HOWTO_TEST_SHOT") else None
    srv.shutdown()
finally:
    shutil.rmtree(tmp, ignore_errors=True)
print(f"total problems: {bad}"); sys.exit(1 if bad else 0)
