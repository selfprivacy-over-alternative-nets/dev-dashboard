"""FR162 — record a how-to in the company's REAL dashboard, in your own logged-in browser, and add it as a new version (v + 1, today's date)
with the secrets masked. The recorder follows the how-to's newest rows: it opens the deep link, marks the button or field each step names,
clicks / types there (--drive auto) or lets you do it (--drive hand), and takes a frame of each; every frame is masked before it is kept:
tokens (eyJ…), e-mail addresses, 32-hex strings (account IDs) and every --hide text become black boxes. No page address is stored.

A bot check guards the login, so the recorder never logs in: you do, once, in a browser it can attach to (a profile of its own — Chrome
refuses remote control of your everyday profile):

    google-chrome --remote-debugging-port=9222 --user-data-dir=$HOME/.cache/sp-howto-chrome https://dash.cloudflare.com/login
    # log in there by hand (best: a spare account, so the tunnel the recording makes is not in your real one), then:
    python3 tools/record_howto.py --manifest docs/howto/howto.json --id cf-tunnel-create --cdp http://127.0.0.1:9222 --drive auto \\
        --type-as selfprivacy --hide "Your account's name"

Then LOOK at every frame of the GIF it names, run checks/howto_check.py, and delete the tunnel it made if it was only for the recording.

Tailscale (FR166, req 202): the same, logged in at https://login.tailscale.com/login — `--id ts-api-token` (or ts-account-key: its sign-up
and welcome rows become cards, the recorder never signs up). --drive auto goes as far as the token's dialog and its description; a
token you make for the recording: best in a spare tailnet, and revoke it afterwards (Settings ▸ Keys). Masked as well: tskey-… keys and tokens and every name under .ts.net (your tailnet's
DNS name, your machines'); your tailnet's own name (e.g. a GitHub login) only with --hide.
--type-as: the value typed where a step types (the rows say what to type; a name already taken in that account needs another value).
--hide: more text to black out (your account's name, …); give it once per text, or --hide none."""
import argparse, datetime, json, os, re, sys
from PIL import Image, ImageDraw, ImageFont

FONTS = "/usr/share/fonts/truetype/dejavu/"
HI, FG, DIM, BAND = "#f2cc60", "#e6edf3", "#8b949e", "#161b22"
SECRET_RE = [r"eyJ[A-Za-z0-9_\-.=]{8,}", r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}", r"\b[0-9a-f]{32}\b",
             r"tskey-[a-z]+-[A-Za-z0-9\-]{4,}", r"\b[a-z0-9\-]+(?:\.[a-z0-9\-]+)*\.ts\.net\b"]   # (FR166: a Tailscale key, a tailnet's names)
FIND_JS = r"""([pats, hide]) => {   // the rects of every secret on the page: a text's own part (a Range), or a whole field whose value is one
  const res = pats.map((p) => new RegExp(p, "g")), out = [], vw = innerWidth, vh = innerHeight;
  const add = (r, why) => { if (r.width > 0 && r.height > 0 && r.right > 0 && r.bottom > 0 && r.left < vw && r.top < vh) out.push({ x: r.left, y: r.top, w: r.width, h: r.height, why }); };
  const tw = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  for (let n = tw.nextNode(); n; n = tw.nextNode()) {
    const t = n.nodeValue; if (!t || !t.trim()) continue;
    const hits = [];
    res.forEach((re, k) => { re.lastIndex = 0; for (let m = re.exec(t); m; m = re.exec(t)) hits.push([m.index, m.index + m[0].length, ["token", "e-mail", "account ID", "key", "tailnet name"][k]]); });
    for (const h of hide) { let i = t.indexOf(h); while (h && i >= 0) { hits.push([i, i + h.length, "name"]); i = t.indexOf(h, i + h.length); } }
    for (const [a, b, why] of hits) { const r = document.createRange(); r.setStart(n, a); r.setEnd(n, b); for (const q of r.getClientRects()) add(q, why); }
  }
  for (const el of document.querySelectorAll("input, textarea")) {
    const v = el.value || ""; if (!v) continue;
    if (res.some((re) => { re.lastIndex = 0; return re.test(v); }) || hide.some((h) => h && v.includes(h))) add(el.getBoundingClientRect(), "field");
  }
  return out;
}"""
POINT_JS = r"""(t) => {   // the element whose own text holds t (the command with the token)
  const tw = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  for (let n = tw.nextNode(); n; n = tw.nextNode()) if (n.nodeValue && n.nodeValue.includes(t)) { const r = n.parentElement.getBoundingClientRect(); return { x: r.left, y: r.top, w: r.width, h: r.height }; }
  for (const el of document.querySelectorAll("input, textarea")) if ((el.value || "").includes(t)) { const r = el.getBoundingClientRect(); return { x: r.left, y: r.top, w: r.width, h: r.height }; }
  return null;
}"""


def font(size, bold=False):
    try:
        return ImageFont.truetype(os.path.join(FONTS, "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"), size)
    except OSError:
        return ImageFont.load_default(size)


def find(page, act):   # the thing a step names, by its text: a button, a link, a field — None when it isn't on the page
    from playwright.sync_api import Error
    tries = []
    if "click" in act:
        n = act["click"]; tries = [page.get_by_role("button", name=n, exact=True), page.get_by_role("link", name=n, exact=True), page.get_by_text(n, exact=True)]
    elif "type" in act:
        tries = [page.locator("input:focus"), page.locator("input[type=text]:visible, input:not([type]):visible")]
    elif "open" in act and act.get("_menu"):
        tries = [page.get_by_role("link", name=act["_menu"], exact=True)]
    for loc in tries:
        try:
            if loc.count() and loc.first.is_visible():
                return loc.first
        except Error:
            pass
    return None


def frame(page, label, sub, head, mark=None, hide=()):   # a screenshot, masked, with the step marked and named
    import io
    arg = [SECRET_RE, [h for h in hide if h]]
    before = page.evaluate(FIND_JS, arg); shot = page.screenshot(); after = page.evaluate(FIND_JS, arg)   # (both: the page may move a little meanwhile)
    masks = before + [m for m in after if m not in before]
    im = Image.open(io.BytesIO(shot)).convert("RGB"); d = ImageDraw.Draw(im)
    for m in masks:
        d.rectangle([m["x"] - 2, m["y"] - 2, m["x"] + m["w"] + 2, m["y"] + m["h"] + 2], fill="#000000")
        d.text((m["x"] + 2, m["y"] + max(0, m["h"] / 2 - 7)), f"{m['why']} hidden", font=font(11, True), fill=HI)
    if mark:
        d.rounded_rectangle([mark["x"] - 6, mark["y"] - 6, mark["x"] + mark["w"] + 6, mark["y"] + mark["h"] + 6], 8, outline=HI, width=4)
    W, H = im.size; out = Image.new("RGB", (W, H + 118), BAND); out.paste(im, (0, 22)); d = ImageDraw.Draw(out)
    d.rectangle([0, 0, W, 22], fill="#3a2f12"); d.text((10, 3), head, font=font(13, True), fill=HI)
    d.text((16, H + 36), label, font=font(30, True), fill=HI); d.text((86, H + 38), sub, font=font(20, True), fill=FG)
    return out, masks


def card(size, label, text, head):   # a step with nothing to show in the browser (log in, leave the page): its text on a card
    W, H = size; out = Image.new("RGB", (W, H + 118), "#0f1318"); d = ImageDraw.Draw(out)
    d.rectangle([0, 0, W, 22], fill="#3a2f12"); d.text((10, 3), head, font=font(13, True), fill=HI)
    d.text((40, H // 2), text, font=font(26, True), fill=FG); d.rectangle([0, H + 22, W, H + 118], fill=BAND)
    d.text((16, H + 36), label, font=font(30, True), fill=HI); d.text((86, H + 38), text, font=font(20, True), fill=FG)
    return out


def ask(msg, drive):
    if drive == "auto" and not msg.startswith("!"):
        return
    input(msg.lstrip("!") + "  — then press Enter here … ")


def record(page, h, drive, type_as, hide, head):   # → frames (PIL images) and what was masked per frame
    frames, meta, size = [], [], (page.viewport_size["width"], page.viewport_size["height"])
    from howto_schematic import menu_of, row_menu   # (the menu a row's link opens: its "menu", else "Go to A › B")
    menu = menu_of(h)
    for i, r in enumerate(h["rows"], 1):
        acts = r.get("act") or []
        if not acts or any("choose" in a for a in acts):   # (a row outside the dashboard — log in, sign up — is a card: never done here)
            frames.append(card(size, str(i), r["say"], head)); meta.append({"row": i, "masks": []}); continue
        if any("open" in a for a in acts):
            menu = row_menu(r)
        for j, a in enumerate(acts):
            n = f"{i}{'abcdefgh'[j]}" if len(acts) > 1 else str(i)
            if "open" in a:
                page.goto(a["open"], wait_until="domcontentloaded"); page.wait_for_timeout(2500)
                el = find(page, dict(a, _menu=menu[-1] if menu else None)); sub = r["say"]
            elif "click" in a:
                el = find(page, a); sub = a.get("say") or f"select  {a['click']}"
            elif "type" in a:
                el = find(page, a); sub = f"type  {type_as}"
                if el is not None and drive == "auto":
                    el.fill(type_as); page.wait_for_timeout(300)
                elif el is None or drive == "hand":
                    ask(f"!type {type_as!r} in the browser", drive); el = find(page, a)
            elif "point" in a:
                q = page.evaluate(POINT_JS, a["point"]); el = None; sub = a.get("say") or f"copy the part that starts with  {a['point']}…"
                if q is None:
                    ask(f"!bring the text that starts with {a['point']!r} into view in the browser", drive); q = page.evaluate(POINT_JS, a["point"])
            mark = el.bounding_box() if el is not None else (q if "point" in a else None)
            if mark: mark = {"x": mark["x"], "y": mark["y"], "w": mark.get("width", mark.get("w")), "h": mark.get("height", mark.get("h"))}
            im, masks = frame(page, n, sub, head, mark, hide); frames.append(im); meta.append({"row": i, "act": n, "marked": bool(mark), "masks": masks})
            if "click" in a:
                if el is not None and drive == "auto":
                    el.click(); page.wait_for_timeout(1500)
                else:
                    ask(f"!select {a['click']!r} in the browser", drive); page.wait_for_timeout(500)
    return frames, meta


def save_gif(frames, path, width=960):
    small = [f.resize((width, round(f.height * width / f.width)), Image.LANCZOS) for f in frames]
    pal = [f.convert("P", palette=Image.ADAPTIVE, colors=128) for f in small]
    os.makedirs(os.path.dirname(path), exist_ok=True)
    pal[0].save(path, save_all=True, append_images=pal[1:], duration=[2600] * (len(pal) - 1) + [4000], loop=0, optimize=True, disposal=1)


def add_version(manifest_path, hid, image_rel, today, extra):   # a new version: the newest's rows and sources, today's date, the recording
    m = json.load(open(manifest_path, encoding="utf-8")); L = m[hid]; prev = L[-1]
    v = dict(prev, v=prev["v"] + 1, checked=today, image=image_rel, imageKind="recorded", recorded=extra)
    v["notes"] = (prev.get("notes", "") + " " if prev.get("notes") else "") + f"Recorded {today} with tools/record_howto.py ({extra['drive']}), secrets masked."
    L.append(v); open(manifest_path, "w", encoding="utf-8").write(json.dumps(m, indent=2, ensure_ascii=False) + "\n")
    return v


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--manifest", required=True); ap.add_argument("--id", required=True); ap.add_argument("--cdp", required=True)
    ap.add_argument("--drive", required=True, choices=["auto", "hand"]); ap.add_argument("--type-as", required=True)
    ap.add_argument("--hide", required=True, action="append", help="text to black out; 'none' for nothing more")
    ap.add_argument("--today", default=None, help=argparse.SUPPRESS)   # (the test pins the date)
    a = ap.parse_args(argv)
    from playwright.sync_api import sync_playwright
    m = json.load(open(a.manifest, encoding="utf-8")); h = m[a.id][-1]
    today = a.today or datetime.date.today().isoformat(); v = h["v"] + 1
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(a.manifest))))
    image_rel = f"docs/howto/{a.id}/{a.id}.v{v}.{today}.gif"; hide = [x for x in a.hide if x != "none"]
    head = f"RECORDED in {h['site']}'s dashboard · {today} · v{v} · secrets masked"
    with sync_playwright() as p:
        br = p.chromium.connect_over_cdp(a.cdp); ctx = br.contexts[0] if br.contexts else br.new_context()
        page = ctx.new_page(); page.set_viewport_size({"width": 1280, "height": 800})
        frames, meta = record(page, h, a.drive, a.type_as, hide, head)
        page.close()
    save_gif(frames, os.path.join(root, image_rel))
    nv = add_version(a.manifest, a.id, image_rel, today, {"drive": a.drive, "typed": a.type_as, "frames": len(frames),
                                                         "masked": sum(len(x["masks"]) for x in meta), "unmarked": [x["act"] for x in meta if "act" in x and not x["marked"]]})
    print(f"{image_rel}: {len(frames)} frames, {nv['recorded']['masked']} areas masked; {a.id} is now v{v} ({today}).")
    if nv["recorded"]["unmarked"]:
        print(f"not found on the page (no mark drawn): {', '.join(nv['recorded']['unmarked'])} — the site may have changed: check the rows' text.")
    print("Now LOOK at every frame before committing; run checks/howto_check.py; delete what the recording made if it was only for this.")
    return frames, meta, nv


if __name__ == "__main__":
    main()
