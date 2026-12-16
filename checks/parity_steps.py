# parity_steps.py — FR124: per step of a view, the editor (localhost:8099) and the static renderer show the same boxes +
# lines (FR183: and the side pane's warnings — FR188: the same cards run round the legend), animate the runner alike (every animateMotion / animate / animateTransform in the .actor group: path, key
# points, key times, values, dur) and carry the same caption. Run from dev-dashboard. Never saves (aborts **/save**).
import glob, sys, json, re, html
sys.path.insert(0, "docs"); import gen_flow_svg as G
from playwright.sync_api import sync_playwright
c = sorted(glob.glob("/nix/store/*playwright-chromium/chrome-linux64/chrome"))
d = json.load(open("docs/diagrams/setup-map.json"))
VIEWS = [("cable", "0a", "tailscale", None, i) for i in range(7)] + [("cable", "0a", "tailscale", None, i, sc) for sc in ("reinstall", "restore") for i in range(3)] \
        + [("vm", None, "tailscale", None, i, "restore") for i in range(3)] + [("usb", "0c", "tailscale", None, 0, "restore"), ("wifi", "0d", "tailscale", None, 1, "reinstall")] + [("wifi", "0d", "tailscale", None, 0), ("wifi", "0d", "tailscale", None, 1), ("usb", "0c", "tailscale", None, 1),
         ("vm", None, "tailscale", None, 1), ("vm", None, "tailscale", None, 2), ("vm", None, "tailscale", None, 3),
         ("vm", None, "tailscale", None, 4), ("vm", None, "tailscale", None, 5), ("wifi", "0d", "tailscale", None, 5), ("usb", "0c", "tailscale", None, 5)]   # FR136: Jazz in every kind of view
VIEWS += [("cable", "0a", "ipv6", nm, i) for nm in ("duckdns", "buy") for i in range(6)] \
       + [("cable", "0a", "ipv6", nm, i, sc) for nm in ("duckdns", "buy") for sc, n in (("reinstall", 4), ("restore", 5)) for i in range(n)] \
       + [("wifi", "0d", "ipv6", "duckdns", 3), ("usb", "0c", "ipv6", "buy", 5), ("vm", None, "ipv6", "duckdns", 3), ("vm", None, "ipv6", "duckdns", 0, "restore")]   # FR141–FR144: the IPv6 stories
VIEWS += [("wifi", "0d", "ipv6", "duckdns", 4), ("wifi", "0d", "ipv6", "duckdns", 5), ("vm", None, "ipv6", "duckdns", 4), ("vm", None, "ipv6", "duckdns", 5)]   # FR149: the two friends (wifi) and the VM views' one friend
VIEWS += [("wifi", "0d", "ipv6", "buy", 4), ("vm", None, "ipv6", "buy", 4), ("vm", None, "ipv6", "buy", 5)]   # FR150: the two friends with a bought domain (cable: above, usb: FR144's line) and the VM views' one friend
VIEWS += [("cable", "0a", "cloudflare", "buy", i) for i in range(7)] + [("cable", "0a", "cloudflare", "buy", i, sc) for sc, n in (("reinstall", 2), ("restore", 3)) for i in range(n)] \
       + [("cable", "0a", "cloudflare", "trycf", i) for i in range(6)] + [("cable", "0a", "cloudflare", "trycf", i, sc) for sc, n in (("reinstall", 3), ("restore", 4)) for i in range(n)] \
       + [("vm", None, "cloudflare", "buy", 5), ("wifi", "0d", "cloudflare", "trycf", 1), ("usb", "0c", "cloudflare", "buy", 2), ("vm", None, "cloudflare", "trycf", 0, "restore")]   # FR145–FR146: the Cloudflare stories
VIEWS += [("usb", "0a", "portfwd", "duckdns", i) for i in range(6)] + [("cable", "0a", "portfwd", "buy", i) for i in range(6)] \
       + [("wifi", "0d", "portfwd", "duckdns", 1), ("vm", None, "portfwd", "duckdns", 5), ("usb", "0c", "portfwd", "buy", 2), ("vm", None, "portfwd", "buy", 1)]   # FR152: the port-forward stories, with their commands
VIEWS += [("cable", "0a", "ipv6", "duckdns", i, "first", "v6-mullvad") for i in (4, 5, 6)] + [("cable", "0a", "ipv6", "buy", i, "first", "v6-proton") for i in (5, 6)] \
       + [("cable", "0a", "ipv6", "duckdns", i, "first", "v6-route64") for i in (2, 3, 4, 6)] \
       + [("cable", "0a", "ipv6", "duckdns", i, "first", "pf-ovpn") for i in (2, 3, 4, 6, 8)] + [("usb", "0c", "ipv6", "buy", i, "first", "pf-nordvpn") for i in (3, 4, 7)] \
       + [("cable", "0a", "ipv6", "duckdns", i, "first", "v6pf-hoppy") for i in (3, 4, 6)] + [("wifi", "0d", "ipv6", "buy", 6, "first", "v6pf-getpublicip")] \
       + [("cable", "0a", "ipv6", "duckdns", 2, "reinstall", "v6-route64"), ("cable", "0a", "ipv6", "buy", 2, "reinstall", "pf-ovpn"), ("cable", "0a", "ipv6", "duckdns", 1, "reinstall", "v6-ivpn")] \
       + [("cable", "0a", "ipv6", "duckdns", i, "restore", "v6-route64") for i in (0, 2, 3)] + [("cable", "0a", "ipv6", "buy", 3, "restore", "pf-getastatic"), ("cable", "0a", "ipv6", "duckdns", 3, "restore", "v6pf-hoppy"),
          ("cable", "0a", "ipv6", "duckdns", 4, "restore", "v6-mullvad")] \
       + [("usb", "0a", "portfwd", "duckdns", i, None, "pf-ovpn") for i in (2, 3, 4, 6)] + [("cable", "0a", "portfwd", "buy", i, None, "v6pf-hoppy") for i in (3, 4, 6)] + [("usb", "0a", "portfwd", "duckdns", 4, None, "pf-getastatic")] \
       + [("cable", "0a", "ipv6", "duckdns", i, "first", "v6pf-netcup") for i in (2, 3, 6)] + [("usb", "0a", "portfwd", "buy", 2, None, "v6pf-linode")] \
       + [("cable", "0a", "ipv6", "duckdns", 5, "first", "off"), ("wifi", "0d", "portfwd", "duckdns", 5, None, "off"), ("cable", "0a", "ipv6", "duckdns", 6, "first", "v6")]   # FR153 / FR156 / FR157: a provider of every role (and your own VPS) (the friend's VPN: Mullvad with its mole, another company's box; the server's tunnel: IPv6 in, IPv4 in, both), a view named without vpn= (no VPN), and an old level link (vpn=v6 → Mullvad, on both sides)
VIEWS += [("cable", "0a", "tailscale", None, i, "restore", None, "b2") for i in range(3)] + [("usb", "0c", "tailscale", None, 0, "restore", None, "own")] \
       + [("cable", "0a", "ipv6", nm, i, "restore", None, "b2") for nm in ("duckdns", "buy") for i in (0, 2)] + [("vm", None, "ipv6", "duckdns", 0, "restore", None, "b2")] \
       + [("cable", "0a", "cloudflare", nm, i, "restore", None, "b2") for nm in ("buy", "trycf") for i in (0, 2)] \
       + [("cable", "0a", "ipv6", "duckdns", i, "restore", "v6-route64", "b2") for i in (0, 3)]   # FR167: where the backups go — Backblaze's look and words (and "own" named outright)
VIEWS += [("usb", "0a", "onion", None, i) for i in range(5)] + [("usb", "0d", "onion", None, 0), ("usb", "0c", "onion", None, 4)] \
       + [("usb", "0a", "tailscale", None, i) for i in (2, 4)] + [("usb", "0a", "cloudflare", "buy", i) for i in (3, 4)] + [("usb", "0a", "cloudflare", "trycf", i) for i in (0, 3)]   # FR184–FR186: the Tor box (Tor On), the keep steps, the onion story
nums = lambda s: [float(v) for v in re.findall(r"-?\d+(?:\.\d+)?(?:e-?\d+)?", s or "")]
def close(a, b, tol): return len(a) == len(b) and all(abs(x - y) <= tol for x, y in zip(a, b))
ATTRS = ("attributeName", "path", "keyPoints", "keyTimes", "values", "dur", "type", "repeatCount", "fill", "begin")   # FR131: begin compared from the step's start
def py_anims(svg):
    m = re.search(r'<g class="actor".*', svg, re.S)
    if not m: return []
    blk = m.group(0).split("<g class=\"stepcap\">")[0]
    out = []
    for t in re.finditer(r"<(animateMotion|animateTransform|animate)\b([^>]*)/>", blk):
        at = dict(re.findall(r'(\w+)="([^"]*)"', t.group(2)))
        out.append([t.group(1)] + [at.get(k, "") for k in ATTRS])
    return out
def gate_blocks(svg):   # every <g class="gatehouse">…</g>, matched by counting nested <g> / </g>
    out, i = [], svg.find('<g class="gatehouse">')
    while i >= 0:
        depth, j = 0, i
        for m in re.finditer(r"<g\b[^>]*?(/?)>|</g>", svg[i:]):
            if m.group(0) == "</g>": depth -= 1
            elif not m.group(1): depth += 1
            if depth == 0: j = i + m.end(); break
        out.append(svg[i:j]); i = svg.find('<g class="gatehouse">', j)
    return out
bad = 0
with sync_playwright() as p:
    b = p.chromium.launch(args=["--no-sandbox"], **({"executable_path": c[0]} if c else {})); pg = b.new_page(viewport={"width": 1400, "height": 800}); errs = []
    pg.on("pageerror", lambda e: errs.append(str(e))); pg.route("**/save**", lambda r: (errs.append("SAVE " + r.request.url), r.abort()))
    for V in VIEWS:   # FR139: (method, net, reach, name, step[, scenario[, vpn]]) — a Tailscale view is in a scenario (first by default)
        m_, n, r, nm, step = V[:5]; scn = V[5] if len(V) > 5 else ("first" if r in ("tailscale", "ipv6", "cloudflare") else None)   # (FR143 / FR145: an IPv6 or Cloudflare view is in a scenario too)
        bk = V[7] if len(V) > 7 else None   # FR167: the Backup toggle (left out: its default, your own device)
        vpn = V[6] if len(V) > 6 else None   # FR153: a view named without vpn= is completed the way a link is (the default: no VPN) — by the editor and by G.full_state alike
        st = {"method": m_, "net": n, "reach": r, "name": nm, **({"scenario": scn} if scn else {}), **({"vpn": vpn} if vpn else {}), **({"backup": bk} if bk else {}), "step": step}
        h = f"setup-map;method={m_}" + (f";net={n}" if n else "") + f";reach={r}" + (f";name={nm}" if nm else "") + (f";scenario={scn}" if scn else "") + (f";backup={bk}" if bk else "") + (f";vpn={vpn}" if vpn else "") + f";step={step}"
        pg.goto("about:blank"); pg.goto(f"http://localhost:8099/flow.html#{h}", wait_until="networkidle"); pg.wait_for_timeout(300)
        js = pg.evaluate("""() => { const A = document.querySelector('.actor'), cap = document.getElementById('stepcap');
          return { nodes: [...document.querySelectorAll('#nodes > .node[data-id]')].map(g => g.getAttribute('data-id')).sort(),
                   warns: [...document.querySelectorAll('#warnings .warn')].map(w => w.dataset.id + '/' + w.dataset.cost + (w.dataset.notch ? ':notch' : '')),   // FR183: the warnings in the side pane (FR188: which runs round the legend; FR192: its colour)
                   edges: [...document.querySelectorAll('.edge[data-edge]:not(.gatehouse)')].map(g => g.getAttribute('data-edge')).sort(),
                   anims: A ? [...A.querySelectorAll('animateMotion, animate, animateTransform')].map(a => [a.tagName, ...['attributeName','path','keyPoints','keyTimes','values','dur','type','repeatCount','fill','begin'].map(k => a.getAttribute(k) || '')]) : [],
                   cap: cap && !cap.hidden ? cap.querySelector('.sc-body').textContent : null, hash: location.hash,
                   cmds: cap && !cap.hidden ? [...cap.querySelectorAll('.sc-cmd pre')].map(p => p.textContent) : [],   // FR152: the step's commands, one line each
                   gh: document.querySelectorAll('.gatehouse .gh-anim').length, ghm: document.querySelectorAll('.gatehouse animateTransform').length,
                   t0: (() => { const a = document.querySelector('.actor animateMotion, .actor animate'); return a ? parseFloat(a.getAttribute('begin')) : null; })(),
                   book: [...document.querySelectorAll('.node')].filter(g => g.querySelector('.pb-still')).flatMap(g => [...g.querySelectorAll('animate, animateTransform, animateMotion')])
                     .map(a => [a.tagName, ...['attributeName','values','keyTimes','dur','type','repeatCount','fill','begin'].map(k => a.getAttribute(k) || '')]) }; }""")   # (FR141: every book)
        G.default_state = lambda t, st=st: dict(st); svg = G.render(d)
        tog = G.full_state(d["meta"]["toggles"], {k: v for k, v in st.items() if k != "step"})
        pn = sorted(x["id"] for x in d["nodes"] if G.shown(x, tog) and not G.is_warn(x, d["edges"])); pset = set(pn)   # FR183: a warning is told in the side pane, not drawn
        E_ = {e["id"]: e for e in d["edges"]}
        def end_ok(on):   # FR118: a line ending ON a route's gate ("<pipe>:gate" / ":firewall") is drawn only where that route's gatehouse router is (flow.js gateOf → null, the SVG's pipe_spot_box → None)
            if not on or not on.endswith((":gate", ":firewall")): return True
            pe_ = E_.get(on.split(":")[0]); return bool(pe_) and pe_.get("gate") in pset
        pe = sorted(e["id"] for e in d["edges"] if G.shown(e, tog) and e["from"] in pset and e["to"] in pset and end_ok(e.get("fromOn")) and end_ok(e.get("toOn")))
        pa = py_anims(svg)
        s_ = [s for s in d["steps"] if G.when_ok(s.get("showWhen"), tog)][step]
        pw = [i_ + "/" + c_ + (":notch" if f_ else "") for i_, c_, f_ in re.findall(r'<g class="warn" data-id="([^"]+)" data-cost="([^"]+)"( data-notch)?', svg)]   # FR183: the side pane's warnings, in the same order (FR188: the notch; FR192: the colour)
        ok_vis = js["nodes"] == pn and js["edges"] == pe and js["warns"] == pw and [w.split("/")[0] for w in pw] == [x["id"] for x in d["nodes"] if G.shown(x, tog) and G.is_warn(x, d["edges"])] \
                 and all(":notch" in w for w in pw[:1])   # (the first card always runs round the legend)
        ok_cnt = len(js["anims"]) == len(pa)
        mism = []
        for i, (a, q) in enumerate(zip(js["anims"], pa)):
            if a[0] != q[0] or a[1] != q[1] or a[6] != q[6] or a[7] != q[7] or a[8] != q[8] or a[9] != q[9] or not close(nums(a[2]), nums(q[2]), 0.06) \
               or not close(nums(a[3]), nums(q[3]), 0.0011) or not close(nums(a[4]), nums(q[4]), 0.0011) or not close(nums(a[5]), nums(q[5]), 0.06) \
               or (a[10] != q[10] and abs((float(a[10].rstrip("s")) - (js["t0"] or 0) if a[10] else 0.0) - (float(q[10].rstrip("s")) if q[10] else 0.0)) > 0.002):   # (the same, or the editor's counted from the page's start)
                mism.append((i, a[:2], q[:2]))
        want_cap = G.plain_text(G.reword(s_.get("caption"), tog))   # FR167: as this view's choices word it (FR184: a link reads as its text)
        ok_cap = (js["cap"] or "") == want_cap and (" ".join(G.caption_lines(s_, tog)) == want_cap)
        ok_hash = js["hash"].endswith(f";step={step}")
        pc = [html.unescape(t) for t in re.findall(r'<g class="stepcmd"><title>(.*?)</title>', svg)]   # FR152: the SVG's command lines carry the full command in a title
        want_c = G.cmds_of(s_, tog)
        ok_cmd = js["cmds"] == pc == want_c and all("\n" not in x for x in want_c)
        bad += not ok_cmd
        py_gh = svg.count('class="gh-anim"'); py_ghm = sum(b_.count("<animateTransform") for b_ in gate_blocks(svg))
        want = bool(s_.get("visitors")) and 'class="gatehouse"' in svg   # FR126: lights at the gates only in a step with visitors (FR136: and gates — the VM view has none)
        # FR129: the phonebook's own animations (once, from when the runner writes it, in a step where one does)
        pbb = gate_blocks(svg.replace('<g class="gatehouse">', '<g class="gh">').replace('<g class="phonebook">', '<g class="gatehouse">'))   # every book (FR141)
        pa_b = [[t.group(1)] + [dict(re.findall(r'(\w+)="([^"]*)"', t.group(2))).get(k, "") for k in ("attributeName", "values", "keyTimes", "dur", "type", "repeatCount", "fill", "begin")]
                for blk in pbb for t in re.finditer(r"<(animateMotion|animateTransform|animate)\b([^>]*)/>", blk)]
        jb = js.get("book") or []
        def bnorm(a, editor):   # the editor's begin counts from the page's start, the SVG's from the step's (no begin = the step's start)
            b = float(a[8].rstrip("s")) if a[8] else 0.0
            if editor and a[8] and js.get("t0") is not None:
                b -= js["t0"]
            return a[:8] + [f"{b:.3f}s"]
        ok_book = len(jb) == len(pa_b) and all(bnorm(x, True)[0:2] == bnorm(y, False)[0:2] and close(nums(x[2]), nums(y[2]), 0.06) and close(nums(x[3]), nums(y[3]), 0.0011)
                                               and x[4:8] == y[4:8] and close(nums(bnorm(x, True)[8]), nums(bnorm(y, False)[8]), 0.002) for x, y in zip(jb, pa_b))
        bad += not ok_book
        ok_gh = js["gh"] == py_gh and (js["gh"] > 0) == want and js["ghm"] == py_ghm
        bad += not ok_gh
        bad += (not ok_vis) + (not ok_cnt) + len(mism) + (not ok_cap) + (not ok_hash)
        print(f"{h}: items {'match' if ok_vis else 'MISMATCH js=' + str((js['nodes'], js['edges'], js['warns'])) + ' py=' + str((pn, pe, pw))} ({len(pn)} boxes, {len(pe)} lines)"
              f" | gate lights {js['gh']}/{py_gh} moves {js['ghm']}/{py_ghm} {'ok' if ok_gh else 'MISMATCH'}"
              f" | book anims {len(jb)}/{len(pa_b)} {'ok' if ok_book else 'MISMATCH'}"
              f" | runner anims {len(js['anims'])}/{len(pa)} {'match' if ok_cnt and not mism else 'MISMATCH ' + str(mism[:3])} | caption {'match' if ok_cap else 'MISMATCH'} | cmds {len(js['cmds'])}/{len(pc)}/{len(want_c)} {'ok' if ok_cmd else 'MISMATCH ' + str((js['cmds'], pc, want_c))} | hash {'ok' if ok_hash else js['hash']}")
    print("page errors:", errs, "| total problems:", bad); b.close()
