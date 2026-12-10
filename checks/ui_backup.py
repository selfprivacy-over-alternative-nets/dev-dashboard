# ui_backup.py — FR167: the Backup toggle in the editor (localhost:8099) and in the static renderer: offered only in the restore stories
# (elsewhere it is left out of the top bar); Backblaze first, then your own device (the default); each choice says on hover what it means;
# Backblaze draws the backup device as its storage (icon ic-b2, orange, "Backblaze B2 (a company)") with the vault and its dated copies
# still in it, and rewords the restore story (no "backup device" left); your own device is the story as drawn before; the choice is in the
# link but not in a view's key (a box hidden in a view stays hidden with either choice) nor in the matrix link. Never saves. Run from
# dev-dashboard with ./dash serve 8099 running.
import glob, json, re, sys
sys.path.insert(0, "docs"); import gen_flow_svg as G
from playwright.sync_api import sync_playwright
c = sorted(glob.glob("/nix/store/*playwright-chromium/chrome-linux64/chrome")); bad = 0
d = json.load(open("docs/diagrams/setup-map.json"))
def check(cond, what):
    global bad
    print(("ok   " if cond else "FAIL ") + what); bad += not cond
RESTORE = [("tailscale", None, "backupdev"), ("ipv6", "duckdns", "backupdev6"), ("ipv6", "buy", "backupdev6"), ("cloudflare", "buy", "backupdev"),
           ("cloudflare", "trycf", "backupdev")]
with sync_playwright() as p:
    b = p.chromium.launch(args=["--no-sandbox"], **({"executable_path": c[0]} if c else {})); pg = b.new_page(viewport={"width": 1600, "height": 1000}); errs = []
    pg.on("pageerror", lambda e: errs.append(str(e))); pg.route("**/save**", lambda r: (errs.append("SAVE " + r.request.url), r.abort()))
    go = lambda h: (pg.goto("about:blank"), pg.goto("http://localhost:8099/flow.html#" + h, wait_until="networkidle"), pg.wait_for_timeout(400))
    grp = lambda: pg.locator("#togglebar .tg").filter(has=pg.locator("label", has_text=re.compile(r"^Backup$")))   # (not Scenario's "Restore a backup")
    # where it applies — and where not
    for h in ("setup-map;method=cable;net=0a;reach=tailscale;scenario=first", "setup-map;method=usb;net=0a;reach=tailscale;scenario=reinstall",
              "setup-map;method=cable;net=0a;reach=portfwd;name=duckdns", "setup-map;method=cable;net=0a;reach=onion"):
        go(h)
        check(grp().count() == 0 and "backup=" not in pg.evaluate("location.hash"), f"{h}: no Backup in the top bar, none in the link")
    go("setup-map;method=usb;net=0a;reach=tailscale;scenario=restore;step=0")
    check(grp().count() == 1, "a restore view: the Backup group is in the top bar")
    opts = grp().locator("button").all_text_contents() if grp().count() else []
    check(opts == ["Backblaze", "Own device"], f"its choices, Backblaze first: {opts}")
    on = grp().locator("button.on").all_text_contents() if grp().count() else []
    h = pg.evaluate("location.hash")
    check(on == ["Own device"] and ";scenario=restore;backup=own;" in h, f"your own device by default (the story as drawn before): {on}, {h}")
    tags = pg.evaluate("[...document.querySelectorAll('#togglebar .tg label')].map(l => l.textContent)")
    check(tags.index("Backup") == tags.index("Scenario") + 1, f"right after Scenario in the bar: {tags}")
    # hover: what each choice means
    for name, words in (("Backblaze", "where SelfPrivacy backs up to today"), ("Own device", "Not in SelfPrivacy yet")):
        grp().locator("button", has_text=name).hover(); pg.wait_for_timeout(250)
        tip = pg.evaluate("(() => { const t = [...document.querySelectorAll('div')].find(x => x.style && x.style.display === 'block' && /Backblaze|own device/i.test(x.textContent)); return t ? t.textContent : ''; })()")
        check(words in tip, f"hover on {name}: says what it means ({tip[:90]}…)")
    pg.mouse.move(5, 500)
    ml = pg.evaluate("document.getElementById('matrixlink') ? document.getElementById('matrixlink').getAttribute('href') : ''")
    check("backup=" not in ml and "scenario=restore" in ml, f"the matrix link leaves it out: {ml}")
    # each restore story, both choices: the box's look, the vault, the words
    for reach, nm, box in RESTORE:
        base = f"setup-map;method=cable;net=0a;reach={reach}" + (f";name={nm}" if nm else "") + ";scenario=restore"
        for bk in ("own", "b2"):
            go(f"{base};backup={bk};step=0"); pg.wait_for_timeout(300)
            icon = pg.evaluate("[...document.querySelectorAll('use.nicon')].map(u => u.getAttribute('href'))")
            lab = pg.locator(f'#nodes > .node[data-id="{box}"] text').all_text_contents()
            stamps = re.findall(r"(?:Nov|Dec) \d+ 03:00", " ".join(pg.locator("svg text").all_text_contents()))
            caps = []
            n_ = len([s for s in d["steps"] if G.when_ok(s.get("showWhen"), G.full_state(d["meta"]["toggles"], {"method": "cable", "net": "0a", "reach": reach, "name": nm, "scenario": "restore", "backup": bk}))])
            for i in range(n_):
                go(f"{base};backup={bk};step={i}")
                caps.append((pg.locator("#stepcap b").first.text_content() or "") + " " + (pg.locator("#stepcap .sc-body").text_content() or ""))
            words = " ".join(caps)
            if bk == "b2":
                check("#ic-b2" in icon and lab == ["Backblaze B2", "(a company)"], f"{base} Backblaze: drawn as its storage ({lab})")
                check(len(stamps) >= 3, f"{base} Backblaze: the vault with its dated copies ({sorted(set(stamps))})")
                check("backup device" not in words and "Backblaze B2" in words and "cannot read it" in caps[0], f"{base} Backblaze: the story says Backblaze, never 'backup device'")
                check("through Tailscale" not in words and "tunnel and Cloudflare over" not in words, f"{base} Backblaze: the copy is not said to go through the route's relay")
            else:
                check("#ic-b2" not in icon and lab == ["SelfPrivacy", "backup device"], f"{base} own device: the green laptop as before ({lab})")
                check("Backblaze" not in words and "backup device" in words, f"{base} own device: the story as written")
    # a view's key without the choice: a box hidden in a restore view is hidden with either choice (the key ends in ;scenario=first)
    go("setup-map;method=cable;net=0a;reach=tailscale;scenario=restore;backup=b2;step=all")
    hid = [o["id"] for o in d["nodes"] + d["edges"] if any(k.endswith("reach=tailscale;scenario=first") for k in (o.get("hideIn") or []))]
    shown_b2 = [i for i in hid if pg.locator(f'#nodes > .node[data-id="{i}"]').count() or pg.locator(f'.edge[data-edge="{i}"]').count()]
    check(not shown_b2, f"the boxes hidden in the Tailscale restore view stay hidden with Backblaze ({len(hid)} hidden, shown: {shown_b2})")
    # the static renderer draws the same
    for bk, want in (("b2", True), ("own", False)):
        G.default_state = lambda t, bk=bk: {"method": "cable", "net": "0a", "reach": "tailscale", "scenario": "restore", "backup": bk, "step": 0}
        svg = G.render(d)
        check(('href="#ic-b2"' in svg) == want and ("Backblaze B2" in svg) == want and ("backup device" in svg) == (not want),
              f"the static SVG, {bk}: {'Backblaze' if want else 'your own device'} drawn and worded")
    print("page errors:", errs, "| problems:", bad); b.close()
sys.exit(1 if bad or errs else 0)
