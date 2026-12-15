"""FR181 — the thing your friend streams off your server is shown as a MOVIE, no longer as Jitsi's logo
(the user, 2026-12-15, next_steps4.md ## Additional: "Yes change the jitsi to stream movie icon").
meta.images.movie = a screen with a play triangle (one white path, 24 x 24), to sit on the item's blue badge;
meta.images.jitsi (FR136) is removed — nothing reads it any more.
Run from dev-dashboard:  python3 -I checks/fr181_movie_apply.py docs/diagrams/setup-map.json"""
import base64, json, sys

SVG = ('<svg width="24" height="24" viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg">\n'
       '<path d="M21 3H3c-1.1 0-2 .9-2 2v12c0 1.1.9 2 2 2h5v2h8v-2h5c1.1 0 2-.9 2-2V5c0-1.1-.9-2-2-2z'
       'm0 14H3V5h18v12zm-5-6l-7 4V7z" fill="#ffffff"/>\n</svg>\n')
p = sys.argv[1]
d = json.load(open(p))
imgs = d["meta"].setdefault("images", {})
imgs["movie"] = "data:image/svg+xml;base64," + base64.b64encode(SVG.encode()).decode()
imgs.pop("jitsi", None)
json.dump(d, open(p, "w"), indent=2, ensure_ascii=False, sort_keys=True)
open(p, "a").write("\n")
print(f"meta.images.movie: white one-path SVG, {len(SVG)} bytes; meta.images.jitsi removed")
