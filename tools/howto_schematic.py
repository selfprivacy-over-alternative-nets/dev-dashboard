"""FR162 — draw a how-to's picture as a SCHEMATIC: one frame per row (one per action of a row that acts), from the manifest's own text only,
so it shows where to go and what to fill in without pretending to be a screenshot of the company's site (neutral colours, no logo, a
'SCHEMATIC — not a screenshot' band on every frame). A recorded one replaces it with tools/record_howto.py.

    python3 tools/howto_schematic.py --manifest docs/howto/howto.json --id cf-tunnel-create --version 1

Writes the version's `image` (an animated GIF, about 2.5 s a frame, looping). Deterministic: the same manifest gives the same bytes.

What a version may say for its picture (FR166; all optional, the Cloudflare how-to uses none of them):
  "tabs": [..]          the site's top menu (only the entries the steps name, in the site's order) — drawn as a tab row; a row's
                        `menu` then names [tab, side-menu entry …]. Without tabs the whole menu is a side menu (Cloudflare).
  row "menu": [A, B]    the menu the row's deep link opens (else read from its text, "Go to A › B"); a frame shows the menu of the
                        last link opened before it. Frames before the first link are outside the dashboard (sign up, log in):
                        with tabs they show no menu.
  row "where": "…"      the address bar of a row without a link of its own that is on another page (no address is made up)
  act "say": "…"        the frame's bottom line, instead of the one made from the act (select …, type …)
  act "choose": [..]    several buttons, one of which is yours (the sign-up page's logins)
  act "type" + "field"  the field's label (default "name")
  act "point" + "before" / "tail" / "label"   the text before the secret on its line, what stands for its rest, the words under it"""
import argparse, json, os, sys
from urllib.parse import urlparse
from PIL import Image, ImageDraw, ImageFont

W, H = 960, 540
BG, PANE, SIDE, BAR, LINE, FG, DIM, HI, BTN = "#0f1318", "#161b22", "#11151b", "#1f242c", "#30363d", "#e6edf3", "#8b949e", "#f2cc60", "#2d333b"
FONTS = "/usr/share/fonts/truetype/dejavu/"


def font(size, bold=False, mono=False):
    name = "DejaVuSansMono.ttf" if mono else ("DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf")
    try:
        return ImageFont.truetype(os.path.join(FONTS, name), size)
    except OSError:
        return ImageFont.load_default(size)


def wrap(d, text, f, width):
    words, lines, cur = text.split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if cur and d.textlength(t, font=f) > width:
            lines.append(cur); cur = w
        else:
            cur = t
    return lines + ([cur] if cur else [])


def shown_url(href):   # the address bar: the deep link's :account shown as <your account>, never a real one
    u = urlparse(href)
    to = dict(p.split("=", 1) for p in u.query.split("&") if "=" in p).get("to")
    path = (to or u.path).replace(":account", "‹your account›")
    return u.netloc + (path if path.startswith("/") else "/" + path)


def frames_of(h):   # [(its number, row, act or None)] — a row with several actions gives a frame per action, numbered 3a, 3b, …
    out = []
    for i, r in enumerate(h["rows"], 1):
        acts = r.get("act") or [None]
        for j, a in enumerate(acts):
            if a and "open" in a and r.get("href") == a["open"]:
                a = dict(a, _menu=True)
            out.append((f"{i}{'abcdefgh'[j]}" if len(acts) > 1 else str(i), r, a))
    return out


def row_menu(r):   # the menu a row's deep link opens: its "menu", else "Go to A › B" → [A, B]
    if r.get("menu"):
        return list(r["menu"])
    s = r["say"].split(" ", 2)[-1] if r["say"].lower().startswith("go to ") else r["say"]
    return [x.strip() for x in s.split("›")]


def menu_of(h):   # the menu of the first deep link
    for r in h["rows"]:
        if r.get("act") and any("open" in a for a in r["act"]):
            return row_menu(r)
    return []


def fit(d, text, f, width):   # one line: cut at a word, with …, when it is wider than the room
    if d.textlength(text, font=f) <= width:
        return text
    words = text.split()
    while words and d.textlength(" ".join(words) + " …", font=f) > width:
        words.pop()
    return " ".join(words) + " …"


def act_text(a):
    if not a: return ""
    if a.get("say"): return a["say"]
    if "click" in a: return f"select  {a['click']}"
    if "type" in a: return f"type  {a['type']}"
    if "choose" in a: return "select the one you log in with"
    if "point" in a: return f"copy the part that starts with  {a['point']}…"
    if "open" in a: return "the link opens it in your account"   # (after the row's own text: "Go to … — the link opens it …")
    return ""


def draw(h, n, total, row, act, url, menu, inside=True):
    im = Image.new("RGB", (W, H), BG); d = ImageDraw.Draw(im)
    # the browser's address bar
    d.rectangle([0, 0, W, 40], fill=BAR)
    d.rounded_rectangle([16, 8, W - 16, 32], 6, fill=PANE, outline=LINE)
    d.text((28, 12), url, font=font(14, mono=True), fill=DIM)
    # SCHEMATIC band — on every frame
    band = f"SCHEMATIC — not a screenshot · after {h['site']}'s docs, checked {h['checked']} · v{h['v']}"
    d.rectangle([0, 40, W, 62], fill="#3a2f12"); d.text((16, 44), band, font=font(13, bold=True), fill=HI)
    tabs = h.get("tabs")
    if not tabs:
        # the site's menu (only the entries the steps name)
        d.rectangle([0, 62, 200, H - 96], fill=SIDE); d.line([200, 62, 200, H - 96], fill=LINE)
        y = 82
        for k, m in enumerate(menu):
            hi = act and act.get("_menu") and k == len(menu) - 1
            x = 20 + 16 * k
            if hi: d.rounded_rectangle([x - 8, y - 5, 192, y + 21], 4, outline=HI, width=3)
            d.text((x, y), ("▾ " if k < len(menu) - 1 else "") + m, font=font(15, bold=hi), fill=FG if hi or k == len(menu) - 1 else DIM); y += 30
        px, pw, yy = 230, W - 260, 84
    else:
        # the site's top menu as tabs (only those the steps name), the open one underlined; its side menu, when the row names one
        top, side = (menu[:1], menu[1:]) if inside else ([], [])
        if inside:
            d.rectangle([0, 62, W, 100], fill=SIDE); d.line([0, 100, W, 100], fill=LINE)
            x = 24
            for t in tabs:
                on = bool(top) and t == top[0]; hi = on and act and act.get("_menu") and not side
                f = font(15, bold=on); tw = d.textlength(t, font=f)
                if hi: d.rounded_rectangle([x - 10, 67, x + tw + 10, 95], 5, outline=HI, width=3)
                d.text((x, 72), t, font=f, fill=FG if on else DIM)
                if on: d.line([x, 97, x + tw, 97], fill=FG, width=3)
                x += tw + 40
        if side:
            d.rectangle([0, 101, 200, H - 96], fill=SIDE); d.line([200, 101, 200, H - 96], fill=LINE)
            y = 120
            for k, m in enumerate(side):
                hi = act and act.get("_menu") and k == len(side) - 1
                if hi: d.rounded_rectangle([12, y - 5, 192, y + 21], 4, outline=HI, width=3)
                d.text((20, y), m, font=font(15, bold=hi), fill=FG if hi or k == len(side) - 1 else DIM); y += 30
        px = 230 if side else 30
        pw, yy = W - px - 30, (122 if inside else 84)
    # the page: the row's text as its heading, then the element this frame is about
    for ln in wrap(d, row["say"], font(19, bold=True), pw):
        d.text((px, yy), ln, font=font(19, bold=True), fill=FG); yy += 27
    yy += 18
    if act and "click" in act:
        f = font(16, bold=True); tw = d.textlength(act["click"], font=f)
        d.rounded_rectangle([px, yy, px + tw + 36, yy + 40], 6, fill=BTN, outline=LINE); d.text((px + 18, yy + 10), act["click"], font=f, fill=FG)
        d.rounded_rectangle([px - 6, yy - 6, px + tw + 42, yy + 46], 8, outline=HI, width=3)
        d.polygon([(px + tw + 20, yy + 26), (px + tw + 20, yy + 52), (px + tw + 27, yy + 45), (px + tw + 33, yy + 56), (px + tw + 37, yy + 54), (px + tw + 31, yy + 43), (px + tw + 40, yy + 43)], fill=FG, outline=BG)
    elif act and "choose" in act:
        f = font(16, bold=True); bw = max(d.textlength(c, font=f) for c in act["choose"]) + 36
        for c in act["choose"]:
            d.rounded_rectangle([px, yy, px + bw, yy + 34], 6, fill=BTN, outline=LINE); d.text((px + 18, yy + 8), c, font=f, fill=FG); yy += 42
        top = yy - 42 * len(act["choose"])
        d.rounded_rectangle([px - 6, top - 6, px + bw + 6, yy - 2], 8, outline=HI, width=3)
        d.text((px + bw + 18, top + 4), "the one you", font=font(14, bold=True), fill=HI)
        d.text((px + bw + 18, top + 24), "already use", font=font(14, bold=True), fill=HI)
    elif act and "type" in act:
        d.text((px, yy), act.get("field", "name"), font=font(13), fill=DIM); yy += 20
        d.rounded_rectangle([px, yy, px + 360, yy + 38], 5, fill=PANE, outline=LINE)
        f = font(16, mono=True); d.text((px + 12, yy + 9), act["type"], font=f, fill=FG)
        cx = px + 14 + d.textlength(act["type"], font=f); d.line([cx, yy + 8, cx, yy + 30], fill=FG, width=2)
        d.rounded_rectangle([px - 6, yy - 6, px + 366, yy + 44], 8, outline=HI, width=3)
    elif act and "point" in act:
        f = font(15, mono=True); pre, tok = act.get("before", "$ sudo cloudflared service install "), act["point"] + act.get("tail", "hIjoi……")
        d.rounded_rectangle([px, yy, px + pw, yy + 40], 5, fill="#0b0e14", outline=LINE)
        d.text((px + 12, yy + 11), pre, font=f, fill=DIM); tx = px + 12 + d.textlength(pre, font=f)
        d.text((tx, yy + 11), tok, font=f, fill=FG); tw = d.textlength(tok, font=f)
        d.rounded_rectangle([tx - 6, yy + 3, tx + tw + 6, yy + 37], 6, outline=HI, width=3)
        d.text((max(px, tx - 6), yy + 48), act.get("label", "↑ your tunnel token: copy this part"), font=font(14, bold=True), fill=HI)
    elif row.get("href") and not act:
        d.text((px, yy), "with your own account", font=font(15), fill=DIM)
    # the step, big, at the bottom
    d.rectangle([0, H - 96, W, H], fill=PANE); d.line([0, H - 96, W, H - 96], fill=LINE)
    d.text((20, H - 84), f"{n}", font=font(34, bold=True), fill=HI)
    big = act_text(act)
    where = f"Go to {' › '.join(menu)}" if row.get("menu") else row["say"]   # (a row with a menu says more than where it goes)
    big = f"{where} — {big}" if act and "open" in act else (big or row["say"])
    d.text((88, H - 80), fit(d, big, font(20, bold=True), W - 88 - 16), font=font(20, bold=True), fill=FG)
    d.text((88, H - 46), f"frame {total[0]} of {total[1]} · {h['title']}", font=font(13), fill=DIM)
    return im


def build(h):
    menu, url, ims, inside = menu_of(h), "", [], False
    fr = frames_of(h)
    for k, (n, row, act) in enumerate(fr, 1):
        if act and "open" in act: url = shown_url(act["open"]); menu = row_menu(row); inside = True
        elif row.get("href") and (not act or "choose" in act): url = shown_url(row["href"])
        elif row.get("where"): url = row["where"]
        ims.append(draw(h, n, (k, len(fr)), row, act, url, menu, inside))
    return ims


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--manifest", required=True); ap.add_argument("--id", required=True); ap.add_argument("--version", required=True, type=int)
    a = ap.parse_args()
    m = json.load(open(a.manifest))
    h = next((x for x in m.get(a.id) or [] if x["v"] == a.version), None)
    if not h: sys.exit(f"{a.id} v{a.version}: not in {a.manifest}")
    if h.get("imageKind") != "schematic": sys.exit(f"{a.id} v{a.version} is {h.get('imageKind')!r}, not a schematic: not overwriting its picture")
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(a.manifest))))   # <repo>/docs/howto/howto.json → <repo>
    out = os.path.join(root, h["image"])   # (the manifest's paths are from the repo's root)
    ims = build(h)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    pal = [im.convert("P", palette=Image.ADAPTIVE, colors=64) for im in ims]
    pal[0].save(out, save_all=True, append_images=pal[1:], duration=[2600] * (len(pal) - 1) + [4000], loop=0, optimize=True, disposal=1)
    print(f"{out}: {len(ims)} frames, {os.path.getsize(out)} bytes")


if __name__ == "__main__":
    main()
