"""FR162 — do the companies' own pages still say what our how-tos rest on? For each how-to's NEWEST version: fetch its `source` page (as
markdown where the site offers it: <page>/index.md at Cloudflare, <page>.md at Tailscale, else the page) and look for every `expect` text —
also on each further page the version names (`also`, FR166) —; and say how old the version is. A
missing text or a version older than --max-age-days = exit 1: re-check the steps at the site, then add a new version (v + 1) with a new
date and picture. Bot-safe: it reads public docs pages only — no login, no account, no secret (the howto-check workflow runs it weekly).

    python3 tools/howto_docs_check.py --manifest docs/howto/howto.json --max-age-days 180"""
import argparse, datetime, json, sys, urllib.request

ap = argparse.ArgumentParser(); ap.add_argument("--manifest", required=True); ap.add_argument("--max-age-days", required=True, type=int); a = ap.parse_args()
m = json.load(open(a.manifest, encoding="utf-8")); bad = 0; today = datetime.date.today()


def fetch(url):
    md = (url.rstrip("/") + "/index.md") if "developers.cloudflare.com" in url else (url.rstrip("/") + ".md") if "tailscale.com/docs/" in url else None
    for u in ([md] if md else []) + [url]:
        try:
            req = urllib.request.Request(u, headers={"User-Agent": "howto-docs-check/1 (+docs check of a public repo)"})
            with urllib.request.urlopen(req, timeout=30) as r:
                return u, r.read().decode("utf-8", "replace")
        except Exception as e:   # (the next form of the page, or the error below)
            err = e
    raise err


for hid, L in m.items():
    if hid.startswith("_") or not L:
        continue
    h = L[-1]; tag = f"{hid} v{h['v']} (checked {h['checked']})"
    for page in [{"source": h["source"], "expect": h.get("expect")}] + (h.get("also") or []):
        try:
            u, text = fetch(page["source"])
        except Exception as e:
            print(f"FAIL {tag}: could not read {page['source']}: {e}"); bad += 1; continue
        for t in page.get("expect") or []:
            ok = t in text; bad += not ok
            print(("ok   " if ok else "FAIL ") + f"{tag}: {u} still says {t!r}")
    age = (today - datetime.date.fromisoformat(h["checked"])).days; ok = age <= a.max_age_days; bad += not ok
    print(("ok   " if ok else "FAIL ") + f"{tag}: {age} days old (at most {a.max_age_days})")
print(f"total problems: {bad}" + ("" if not bad else " — re-check the steps at the site and add a new version (docs/howto/howto.json)"))
sys.exit(1 if bad else 0)
