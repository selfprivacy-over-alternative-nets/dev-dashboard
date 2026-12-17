# parity_cmds.py — FR152: every command a setup-map step shows is the command its matrix twin shows for that cell
# (index.html#method=…;net=…;reach=…;name=… builds its cell commands from catalog.json in app.js cellCmd), with the view's
# fixes applied the way checks/fr152_portfwd_steps_apply.py applies them (TRANSPORT=https, the DuckDNS name, no address).
# The install step = the setup's install cell, the phonebook step = the make-reachable cell, the friend step = the L3 cells
# (one line with the seven flows, L3.addremove.desktop on its own). FR163: the Cloudflare stories too (checks/cf_step_cmds.py).
# FR164: and the Tailscale story (checks/ts_step_cmds.py).
# Run from dev-dashboard with ./dash serve 8099 up.
import glob, json, re, sys
sys.path.insert(0, "docs"); import gen_flow_svg as G
sys.path.insert(0, "checks"); from fr152_portfwd_steps_apply import view_cmd, FLOWS, VM_REACH
from playwright.sync_api import sync_playwright
c = sorted(glob.glob("/nix/store/*playwright-chromium/chrome-linux64/chrome"))
d = json.load(open("docs/diagrams/setup-map.json")); cat = json.load(open("catalog.json"))
install_of = {m["id"]: m["install"] for m in cat["setup_map"]["methods"]}
# the methods whose install is ONE line that also makes the server reachable (--reach): the stick's, and since verify item 58 the
# cable's and the wifi's (the same installer, started over the network)
LINE = {m["id"] for m in cat["setup_map"]["methods"] if next(e for e in cat["installs"] if e["id"] == m["install"])["cmd_template"].startswith("./selfprivacy install --")}
vm_ni = re.search(r'niCell\("(not wired for the VM[^"]*)"', open("app.js").read()).group(1)   # the matrix's own words for a reach on the VM
bad = 0
def check(cond, what):
    global bad
    print(("ok   " if cond else "FAIL ") + what); bad += not cond
with sync_playwright() as p:
    b = p.chromium.launch(args=["--no-sandbox"], **({"executable_path": c[0]} if c else {})); pg = b.new_page(viewport={"width": 1400, "height": 800}); errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.goto("http://localhost:8099/index.html#method=usb;net=0a;reach=portfwd;name=duckdns", wait_until="networkidle"); pg.wait_for_function("() => !!CATALOG"); pg.wait_for_timeout(300)
    # (sc: the matrix's Scenario for that cell — req 228: a Reinstall view's install cell is the --reinstall line; None = as the page is)
    cell = lambda eid, setup, row=None, sc=None: pg.evaluate("([e, s, r, sc]) => { const was = SEL.scenario; if (sc) SEL.scenario = sc; try { return cellCmd([...CATALOG.installs, ...CATALOG.reaches, ...CATALOG.tests].find(x => x.id === e), s, r ? CATALOG.reach_rows.find(x => x.id === r) : undefined) } finally { SEL.scenario = was } }", [eid, setup, row, sc])
    for s in cat["setups"]:
        for nm in ("duckdns", "buy"):
            st = G.full_state(d["meta"]["toggles"], {"method": s["method"], "net": s.get("net"), "reach": "portfwd", "name": nm})   # (FR153: completed like a link)
            steps = [x for x in d["steps"] if G.when_ok(x.get("showWhen"), st)]
            view = f"method={s['method']}" + (f";net={s['net']}" if s.get("net") else "") + f";reach=portfwd;name={nm}"
            check(len(steps) == 7, f"{view}: a seven-step story — FR201: with the keep step ({len(steps)})")
            by = {x["label"]: x for x in steps}
            got = {k: G.cmds_of(v, st) for k, v in by.items()}
            check(got.get("install") == [view_cmd(cell(install_of[s["method"]], s["id"]), nm)], f"{view} install: {got.get('install')}")
            want_reach = [VM_REACH] if s["method"] == "vm" else [view_cmd(cell(f"reach.portfwd-{nm}", s["id"]), nm)]
            check(got.get("phonebook") == want_reach and VM_REACH.endswith(vm_ni), f"{view} phonebook: {got.get('phonebook')}")
            l3 = {f: cell(f"L3.{f}.desktop", s["id"], f"portfwd-{nm}") for f in FLOWS + ["addremove"]}
            if s["method"] == "vm":
                want_l3 = [l3["connect"]]   # the matrix's "# not wired" line, once
            else:
                want_l3 = [l3["connect"].replace("L3.connect.desktop", " ".join(f"L3.{f}.desktop" for f in FLOWS), 1), l3["addremove"]]
            check(got.get("friend") == want_l3, f"{view} friend: {got.get('friend')}")
            check(all(not got.get(k) for k in by if k not in ("install", "phonebook", "friend")), f"{view}: the other steps (by hand) show no command")
            for lines in got.values():
                for ln in lines or []:
                    check(not re.search(r"\d+\.\d+\.\d+\.\d+", ln), f"{view}: no address in {ln[:60]}")
    # FR163: the Cloudflare stories — the install step (first and again) = on a USB stick the install cell + `--reach cloudflare --name <name>`
    # (req 192: the same run makes the server reachable), elsewhere the install cell then the make-reachable cell, the VM its install cell and
    # the matrix's "not wired" words; the friend step = the L3 cells; every other step none (by hand, or nothing dash runs yet)
    from cf_step_cmds import view_cmd as cf_view, NAME as CF_NAME
    for s in cat["setups"]:
        for nm in ("buy", "trycf"):
            for sc, ins_lbl, friend_lbl in (("first", "install", "friend"), ("reinstall", "install again", None)):
                if nm == "buy" and sc == "first":
                    ins_lbl = "clicks"   # req 206: the line is run at step 2 — it makes the tunnel and names through the API, then installs (step 3)
                st = G.full_state(d["meta"]["toggles"], {"method": s["method"], "net": s.get("net"), "reach": "cloudflare", "name": nm, "scenario": sc})
                steps = [x for x in d["steps"] if G.when_ok(x.get("showWhen"), st)]
                view = f"method={s['method']}" + (f";net={s['net']}" if s.get("net") else "") + f";reach=cloudflare;name={nm};scenario={sc}"
                by = {x["label"]: x for x in steps}
                got = {k: G.cmds_of(v, st) for k, v in by.items()}
                inst = cell(install_of[s["method"]], s["id"], sc=sc)
                if s["method"] in LINE:
                    want = [cf_view(inst + f" --reach cloudflare --name {nm}", nm)]
                elif s["method"] == "vm":
                    want = [cf_view(inst, nm), VM_REACH]
                else:
                    want = [cf_view(inst, nm), cf_view(cell(f"reach.cloudflare-{nm}", s["id"]), nm)]
                check(got.get(ins_lbl) == want, f"{view} {ins_lbl}: {got.get(ins_lbl)}")
                if s["method"] in LINE:
                    ln = got[ins_lbl][0]
                    check(f" --domain {CF_NAME[nm]}" in ln and ln.endswith(f" --reach cloudflare --name {nm}") and "TOKEN" not in ln, f"{view}: one line installs and makes it reachable; no token on it")
                if friend_lbl:
                    l3 = {f: cell(f"L3.{f}.desktop", s["id"], f"cloudflare-{nm}") for f in FLOWS + ["addremove"]}
                    if l3["connect"].startswith("#"):   # not wired: the matrix's words, line by line
                        want_l3 = [cf_view(x, nm) for x in l3["connect"].split("\n")]
                    else:
                        want_l3 = [cf_view(l3["connect"].replace("L3.connect.desktop", " ".join(f"L3.{f}.desktop" for f in FLOWS), 1), nm), cf_view(l3["addremove"], nm)]
                    check(got.get(friend_lbl) == want_l3, f"{view} {friend_lbl}: {got.get(friend_lbl)}")
                check(all(not got.get(k) for k in by if k not in (ins_lbl, friend_lbl)), f"{view}: the other steps show no command ({[k for k in by if got.get(k) and k not in (ins_lbl, friend_lbl)]})")
                for lines in got.values():
                    for ln in lines or []:
                        check(not re.search(r"\d+\.\d+\.\d+\.\d+|eyJ", ln), f"{view}: no address or token in {ln[:60]}")
    # req 228: the install again on a stick reads every key from the first install's KeePass database — the line says so, the first
    # install's never does (the catalog's reinstall_args, the matrix's Reinstall view)
    ra = next(e for e in cat["installs"] if e["id"] == "install.usb").get("reinstall_args") or ""
    check(ra == " --reinstall --keepass <FILE.kdbx>", f"install.usb's reinstall_args: {ra!r}")
    def lines_of(v):   # every command line in a step's cmd / cmdWhen, however deep its Install × Network nesting
        return [v] if isinstance(v, str) else [ln for y in v for ln in lines_of(y)] if isinstance(v, list) else \
            [ln for y in v.values() for ln in lines_of(y)] if isinstance(v, dict) else []
    for x in d["steps"]:
        for c in lines_of(x.get("cmdWhen")) + lines_of(x.get("cmd")):
            if re.search(r"--(to-usb|over-cable|over-wifi) ", c) and "--reinstall" in c:
                check(x["id"] in ("tsr1", "cfr1", "tcr0", "v6dr1", "v6br1"), f"step {x['id']}: --reinstall only on an install again ({c[:80]})")
    # FR164: the Tailscale story — the install step (first and again) = on a USB stick the install cell + `--reach tailscale` (req 198: the
    # same run makes the server reachable; the auth key is asked, never on the line), elsewhere the install cell then the make-reachable
    # cell, the VM its install cell and the matrix's "not wired" words; the friend step = the L3 cells; every other step none (by hand)
    from ts_step_cmds import view_cmd as ts_view, NAME as TS_NAME
    for s in cat["setups"]:
        for sc, ins_lbl, friend_lbl in (("first", "cli", "friend"), ("reinstall", "install again", None)):   # FR184: the first install's line is its first step, the CLI
            st = G.full_state(d["meta"]["toggles"], {"method": s["method"], "net": s.get("net"), "reach": "tailscale", "scenario": sc})
            steps = [x for x in d["steps"] if G.when_ok(x.get("showWhen"), st)]
            view = f"method={s['method']}" + (f";net={s['net']}" if s.get("net") else "") + f";reach=tailscale;scenario={sc}"
            by = {x["label"]: x for x in steps}
            got = {k: G.cmds_of(v, st) for k, v in by.items()}
            inst = cell(install_of[s["method"]], s["id"], sc=sc)
            if s["method"] in LINE:
                want = [ts_view(inst + " --reach tailscale")]
            elif s["method"] == "vm":
                want = [ts_view(inst), VM_REACH]
            else:
                want = [ts_view(inst), ts_view(cell("reach.tailscale", s["id"]))]
            check(got.get(ins_lbl) == want, f"{view} {ins_lbl}: {got.get(ins_lbl)}")
            if s["method"] in LINE:
                ln = got[ins_lbl][0]
                check(re.match(r"\./selfprivacy install --(to-usb|over-cable|over-wifi) <[A-Z_]+> ", ln) is not None and f" --domain {TS_NAME}" in ln and ln.endswith(" --reach tailscale") and "--name" not in ln
                      and ("--wifi <SSID>" in ln) == bool(s.get("target_wifi")), f"{view}: one line installs and makes it reachable")
            if friend_lbl:
                l3 = {f: cell(f"L3.{f}.desktop", s["id"], "tailscale") for f in FLOWS + ["addremove"]}
                if l3["connect"].startswith("#"):   # not wired: the matrix's words, line by line
                    want_l3 = [ts_view(x) for x in l3["connect"].split("\n")]
                else:
                    want_l3 = [ts_view(l3["connect"].replace("L3.connect.desktop", " ".join(f"L3.{f}.desktop" for f in FLOWS), 1)), ts_view(l3["addremove"])]
                check(got.get(friend_lbl) == want_l3, f"{view} {friend_lbl}: {got.get(friend_lbl)}")
            check(all(not got.get(k) for k in by if k not in (ins_lbl, friend_lbl)), f"{view}: the other steps show no command ({[k for k in by if got.get(k) and k not in (ins_lbl, friend_lbl)]})")
            for lines in got.values():
                for ln in lines or []:
                    check(not re.search(r"\d+\.\d+\.\d+\.\d+|tskey|AUTHKEY|eyJ", ln), f"{view}: no address or key in {ln[:60]}")
    # verify item 50: the Direct IPv6 stories (DuckDNS, a bought domain), without a VPN — the install step (first and again) = on a USB
    # stick the install cell + `--reach ipv6 --name <name>` (req 192; DuckDNS's token asked hidden, never on the line), elsewhere the
    # install cell then the make-reachable cell, the VM its install cell and the matrix's "not wired" words; the friends' step = the L3
    # cells (with --vpn off); every other step none (by hand, the server itself, or the app's restore)
    from fr152_portfwd_steps_apply import NAME as V6_NAME
    for s in cat["setups"]:
        for nm in ("duckdns", "buy"):
            for sc, ins_lbl, friend_lbl in (("first", "install", "friend" if s["method"] == "vm" else "friends"), ("reinstall", "install again", None)):   # (the VM: one friend)
                st = G.full_state(d["meta"]["toggles"], {"method": s["method"], "net": s.get("net"), "reach": "ipv6", "name": nm, "scenario": sc, "vpn": "off"})
                steps = [x for x in d["steps"] if G.when_ok(x.get("showWhen"), st)]
                view = f"method={s['method']}" + (f";net={s['net']}" if s.get("net") else "") + f";reach=ipv6;name={nm};scenario={sc}"
                by = {x["label"]: x for x in steps}
                got = {k: G.cmds_of(v, st) for k, v in by.items()}
                inst = cell(install_of[s["method"]], s["id"], sc=sc)
                if s["method"] in LINE:
                    want = [view_cmd(inst + f" --reach ipv6 --name {nm}", nm)]
                elif s["method"] == "vm":
                    want = [view_cmd(inst, nm), VM_REACH]
                else:
                    want = [view_cmd(inst, nm), view_cmd(cell(f"reach.ipv6-{nm}", s["id"]), nm)]
                check(got.get(ins_lbl) == want, f"{view} {ins_lbl}: {got.get(ins_lbl)}")
                if s["method"] in LINE:
                    ln = got[ins_lbl][0]
                    check(f" --domain {V6_NAME[nm]}" in ln and ln.endswith(f" --reach ipv6 --name {nm}"), f"{view}: one line installs and makes it reachable")
                if friend_lbl:
                    l3 = {f: cell(f"L3.{f}.desktop", s["id"], f"ipv6-{nm}") for f in FLOWS + ["addremove"]}
                    if l3["connect"].startswith("#"):   # not wired: the matrix's words, line by line
                        want_l3 = [view_cmd(x, nm) for x in l3["connect"].split("\n")]
                    else:
                        want_l3 = [view_cmd(l3["connect"].replace("L3.connect.desktop", " ".join(f"L3.{f}.desktop" for f in FLOWS), 1), nm), view_cmd(l3["addremove"], nm)]
                    check(got.get(friend_lbl) == want_l3, f"{view} {friend_lbl}: {got.get(friend_lbl)}")
                check(all(not got.get(k) for k in by if k not in (ins_lbl, friend_lbl)), f"{view}: the other steps show no command ({[k for k in by if got.get(k) and k not in (ins_lbl, friend_lbl)]})")
                for lines in got.values():
                    for ln in lines or []:
                        check(not re.search(r"\d+\.\d+\.\d+\.\d+|DUCKDNS_TOKEN|TOKEN=", ln), f"{view}: no address or token in {ln[:60]}")
    print("page errors:", errs, "| total problems:", bad + len(errs)); b.close()
