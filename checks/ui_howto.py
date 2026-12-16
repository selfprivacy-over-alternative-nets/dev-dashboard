# ui_howto.py — FR188 (changes FR162 / FR166 / FR171 / FR177): a story step done by hand at a company's website (its `howto`: the
# Cloudflare token, the Tailscale account / API token) shows ONLY its caption in the side pane — no how-to block (no "At <site>, by
# hand · checked …" heading, no numbered rows, no "show how" picture, no source link, nothing large over the left half on hover) — in
# the editor (localhost:8099) and in the static SVG alike, in every Install / Network view of the story. The how-tos themselves stay
# (docs/howto/howto.json, their pictures, the weekly checks). Never saves (aborts **/save**).
# Run from dev-dashboard:  python3 checks/ui_howto.py [<dir for the pictures>]
import glob, importlib.util, json, sys
from playwright.sync_api import sync_playwright
OUT = sys.argv[1] if len(sys.argv) > 1 else None
spec = importlib.util.spec_from_file_location("g", "docs/gen_flow_svg.py"); G = importlib.util.module_from_spec(spec); sys.path.insert(0, "docs"); spec.loader.exec_module(G)
d = json.load(open("docs/diagrams/setup-map.json")); M = json.load(open("docs/howto/howto.json"))
c = sorted(glob.glob("/nix/store/*playwright-chromium/chrome-linux64/chrome")); bad = 0
def check(cond, what):
    global bad
    print(("ok   " if cond else "FAIL ") + what); bad += not cond
HOW = [s for s in d["steps"] if s.get("howto")]
check(sorted(s["id"] for s in HOW) == ["cf1", "ts0", "tsr0"] and all(s["howto"] in M for s in HOW),
      f"the steps that name a how-to: {sorted(s['id'] for s in HOW)}, each in the manifest (it stays: the weekly check)")
INSTALLS = (("usb", "0d"), ("usb", "0a"), ("cable", "0a"), ("wifi", "0d"), ("vm", None))
with sync_playwright() as p:
    b = p.chromium.launch(args=["--no-sandbox"], **({"executable_path": c[0]} if c else {})); pg = b.new_page(viewport={"width": 1500, "height": 900}); errs = []
    pg.on("pageerror", lambda e: errs.append(str(e))); pg.route("**/save**", lambda r: (errs.append("SAVE " + r.request.url), r.abort()))
    for s in HOW:
        W = s["showWhen"]
        for m, n in INSTALLS:
            st = {"method": m, **({"net": n} if n else {}), "reach": W["reach"][0], **({"name": W["name"][0]} if W.get("name") else {}), "scenario": W["scenario"][0]}
            tog = G.full_state(d["meta"]["toggles"], st)
            ids = [x["id"] for x in d["steps"] if G.when_ok(x.get("showWhen"), tog)]
            if s["id"] not in ids:
                continue
            i = ids.index(s["id"]); h = "setup-map;" + ";".join(f"{k}={v}" for k, v in st.items()) + f";step={i};play=0"
            pg.goto("about:blank"); pg.goto("http://localhost:8099/flow.html#" + h, wait_until="networkidle"); pg.wait_for_timeout(400)
            js = pg.evaluate("""() => { const c = document.getElementById('stepcap');
                return { shown: !c.hidden, labs: [...c.querySelectorAll('.sc-lab')].map(e => e.textContent.trim().toLowerCase()),
                         block: c.querySelectorAll('.sc-how, [data-how], img').length, pop: !!document.getElementById('howpop'),
                         text: c.textContent, body: (c.querySelector('.sc-body') || {}).textContent || '' }; }""")
            want = " ".join(G.caption_lines(s, tog))
            check(js["shown"] and js["block"] == 0 and not js["pop"] and "by hand" not in js["text"] and "show how" not in js["text"],
                  f"{s['id']} ({m}{'/' + n if n else ''}, step {i}): no how-to block, no picture — only the caption")
            check(" ".join(js["body"].split()) == want, f"…its Explanation is the caption, word for word ({js['body'][:60]!r}…)")
            check(js["labs"][:1] == ["explanation"] and set(js["labs"]) <= {"explanation", "commands", "visual"}
                  and (("visual" in js["labs"]) == bool(s.get("visual"))), f"…its parts: {js['labs']} (Visual only with the step's `visual`)")
            G.default_state = lambda t, st=dict(st, step=i): dict(st); svg = G.render(d)
            check('class="stephow' not in svg and "by hand · checked" not in svg, "…and the static SVG has no how-to block either")
            if OUT and m == "usb" and n == "0d": pg.locator("#sidepane").screenshot(path=f"{OUT}/howto-gone-{s['id']}.png")
    print("page errors:", errs, "| total problems:", bad + len(errs)); b.close()
sys.exit(1 if bad or errs else 0)
