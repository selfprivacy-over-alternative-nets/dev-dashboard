"""FR162 — the how-tos are sound (offline, no server): every story step's `howto` names one that exists; each id's versions count up from
v1 with dates that never go back; each version's picture exists and its file name carries its version and date; every link is https; a
dashboard link carries the :account placeholder, never an account ID; no 32-hex string (an account ID) or eyJ… token anywhere in the file;
FR166: no Tailscale key (tskey-…-…) or tailnet name (….ts.net), and every further docs page (`also`) is https with the text it rests on.

    python3 checks/howto_check.py --manifest docs/howto/howto.json --diagram docs/diagrams/setup-map.json"""
import argparse, datetime, json, os, re, sys

ap = argparse.ArgumentParser(); ap.add_argument("--manifest", required=True); ap.add_argument("--diagram", required=True); a = ap.parse_args()
root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(a.manifest))))
raw = open(a.manifest, encoding="utf-8").read(); m = json.loads(raw); d = json.load(open(a.diagram))
bad = 0
def check(ok, what):
    global bad
    bad += not ok; print(("ok   " if ok else "FAIL ") + what)
check(not re.search(r"\b[0-9a-f]{32}\b", raw), "no 32-hex string (an account ID) in the manifest")
check(not re.search(r"eyJ[A-Za-z0-9_-]{12,}", raw), "no token-like eyJ… string in the manifest")
check(not re.search(r"tskey-[a-z]+-[A-Za-z0-9]{4,}", raw), "no Tailscale key (tskey-…-…) in the manifest")
check(not re.search(r"\b[a-z0-9-]+\.ts\.net\b", raw), "no tailnet name (….ts.net) in the manifest")
for s in d.get("steps") or []:
    if s.get("howto"):
        check(isinstance(m.get(s["howto"]), list) and m[s["howto"]], f"step {s['id']}: how-to {s['howto']!r} exists")
for hid, L in m.items():
    if hid.startswith("_"):
        continue
    prev = None
    for k, h in enumerate(L, 1):
        tag = f"{hid} v{h.get('v')}"
        check(h.get("v") == k, f"{tag}: versions count up from v1 (expected v{k})")
        try:
            day = datetime.date.fromisoformat(h.get("checked", ""))
        except ValueError:
            day = None
        check(day is not None, f"{tag}: checked is a date ({h.get('checked')!r})")
        if prev and day:
            check(day >= prev, f"{tag}: checked {day} is not before the version before ({prev})")
        prev = day or prev
        img = h.get("image") or ""
        check(os.path.isfile(os.path.join(root, img)), f"{tag}: its picture exists ({img})")
        check(f".v{h.get('v')}.{h.get('checked')}." in os.path.basename(img), f"{tag}: the picture's name carries its version and date")
        check(h.get("imageKind") in ("schematic", "recorded"), f"{tag}: imageKind is schematic or recorded ({h.get('imageKind')!r})")
        check(str(h.get("source", "")).startswith("https://") and h.get("expect"), f"{tag}: a https source and the text it rests on (expect)")
        for x in h.get("also") or []:
            check(str(x.get("source", "")).startswith("https://") and x.get("expect"), f"{tag}: also {x.get('source')}: https, with the text it rests on")
        check(all(r.get("say") for r in h.get("rows") or []) and h.get("rows"), f"{tag}: rows, each with its text")
        for r in h.get("rows") or []:
            for u in [r.get("href")] + [x.get("open") for x in r.get("act") or [] if "open" in x]:
                if u:
                    check(u.startswith("https://"), f"{tag}: {u} is https")
                    if "dash." in u and "/login" not in u and "/profile/" not in u:   # (req 206: a user's own page, /profile/…, has no account in its address)
                        check(":account" in u, f"{tag}: {u} carries the :account placeholder")
print(f"total problems: {bad}"); sys.exit(1 if bad else 0)
