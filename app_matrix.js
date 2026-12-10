/* SelfPrivacy test matrix dashboard.
 * Reshapes testresults/results.jsonl into: branch/commit → group → test → network × setup × {local,ci}.
 * Collapsed cell = latest run's status dot; click a dot → drawer with that config's full run
 * history on the selected commit, each run expandable to its log + screenshots + video.
 * Networks and setups are a FIXED canonical list; absent combos render as ⚪ N/A.
 */
(() => {
  "use strict";

  // Columns and rows come from the catalog, which mirrors the setup diagram (flow.html#setup-map):
  // a column = a setup (--on) = one Install × Network view; a row = a reach row (--reach [--name] + --net)
  // = one Reach × Name view, or a harness-only row (chutney, local https) the diagram doesn't have.
  let NETWORKS = [];   // [reach-row id, label] — filled from catalog reach_rows in load()
  let SETUPS = [];     // diagram setup ids, in diagram order — filled from catalog setups in load()
  const HOSTS = [["local", "L"], ["ci", "C"]];
  const IS_PAGES = location.hostname.endsWith("github.io");

  const $ = (s, r = document) => r.querySelector(s);
  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const relTime = (iso) => {
    if (!iso) return "";
    const d = (Date.now() - Date.parse(iso)) / 1000;
    if (isNaN(d)) return iso;
    if (d < 90) return Math.round(d) + "s ago";
    if (d < 5400) return Math.round(d / 60) + "m ago";
    if (d < 172800) return Math.round(d / 3600) + "h ago";
    return Math.round(d / 86400) + "d ago";
  };
  const groupOf = (r) => r.group || r.level || r.category || "misc";
  const hostOf = (r) => (r.env === "ci" ? "ci" : "local");

  let MODEL = null, SEL = null, CELLS = [], CAT = {};
  const SM = () => CAT.setup_map || {};
  const rowById = (id) => (CAT.reach_rows || []).find((r) => r.id === id);
  const setupById = (id) => [...(CAT.setups || []), ...(CAT.harness_setups || [])].find((s) => s.id === id);
  const kindOf = (s) => (s && s.backend === "box" ? "box" : "vm");
  const diagUrl = () => SM().url || "flow.html#setup-map";
  // A run's canonical setup: a diagram setup id, the harness test-vm, or a legacy alias (lan-setup-0d → cable-0d,
  // vm-local → vm). Unknown legacy ids (lan-setup-0, native-ethernet, usb) stay as-is and land in no column.
  function setupOf(r) {
    const m = r.method;
    if (!m || m === "-") return m;
    const s = [...(CAT.setups || []), ...(CAT.harness_setups || [])].find((x) => x.id === m || (x.aliases || []).includes(m));
    return s ? s.id : m;
  }
  // A run's reach row: recorded by dash since the diagram alignment; older runs are derived from the transport
  // where that is unambiguous (tor → onion, chutney → onion over chutney, https on the VM/test-VM → local).
  function rowOf(r) {
    if (r.reach_row) return r.reach_row;
    if (r.reach) {
      const hit = (CAT.reach_rows || []).find((x) => x.reach === r.reach && (x.name || null) === (r.reach_name || null) && x.net === r.transport);
      if (hit) return hit.id;
    }
    if (r.transport === "tor") return "onion";
    if (r.transport === "chutney") return "onion-chutney";
    if (r.transport === "tor+https") return "onion-https";               // the old matrix's placeholder networks
    if (r.transport === "chutney+https") return "onion-chutney-https";
    if (r.transport === "https" && kindOf(setupById(setupOf(r))) === "vm") return "local";
    return "";
  }
  // The exact command for a (test, reach row, setup) cell — every arg explicit, <PLACEHOLDERS> = your values.
  function cmdFor(e, rowId, setup) {
    const row = rowById(rowId), s = setupById(setup);
    if (e.cmd_template) {
      if (!setup || setup === "<setup>") return e.cmd_template;
      return e.cmd_template.split("{setup}").join(setup).replace("{wifi}", s && s.target_wifi ? (e.wifi_args || "") : "");
    }
    if (e.level === "L2") return `./dash run ${e.id}` + (row ? ` --net ${row.net}` : "");
    if (e.level === "L3" && e.implemented === false && row && setup && setup !== "<setup>")
      return `# not automated yet (${e.cmd}) — drive the ${e.client} app by hand, then log the result:\n` +
        `./dash report ${e.id} --status <pass|fail> --duration <seconds> --on ${setup} --reach ${row.reach}` +
        `${row.name ? " --name " + row.name : ""} --net ${row.net}${kindOf(s) === "box" ? " --ip <BOX_LAN_IP> --key <SSH_KEY>" : ""}`;
    if (e.level === "L3") {
      if (!row || !setup || setup === "<setup>")
        return `./dash run ${e.id} --on <SETUP> --reach <REACH> [--name <NAME>] --net <tor|chutney|https>  (box: ${SM().box_args || ""})`;
      const reach = `--reach ${row.reach}${row.name ? " --name " + row.name : ""} --net ${row.net}`;
      if (!(row.l3_wired || []).includes(kindOf(s))) {
        if (kindOf(s) !== "box") return `# not wired: L3 over ${row.label} on the VM has no automated test yet`;
        return `# no automated L3 over ${row.label} yet — drive the app, then log the result:\n` +
          `./dash app --domain <HOST> --token <API_TOKEN> --apex\n` +
          `./dash report ${e.id} --status <pass|fail> --duration <seconds> --on ${setup} ${reach} --ip <BOX_LAN_IP> --key <SSH_KEY>`;
      }
      let c = `./dash run ${e.id} --on ${setup} ${reach}`;
      if (kindOf(s) === "box") c += SM().box_args || " --ip <BOX_LAN_IP> --key <SSH_KEY> --token <API_TOKEN>";
      return c;
    }
    return `./dash run ${e.id}`;
  }
  // The setup-diagram view of a (setup, row) cell — "" when there is none: the harness test-vm, a future or greyed-out
  // row, or a harness row whose reach isn't a diagram Reach (local https); onion over chutney maps to the onion view it
  // simulates. Mirrors dash's diagram_view and app.js.
  function cellDiagram(setup, rowId) {
    const s = (CAT.setups || []).find((x) => x.id === setup), row = rowById(rowId);
    if (!s) return "";
    const parts = [`method=${s.method}`].concat(s.net ? [`net=${s.net}`] : []);
    if (row) {
      if (row.future || row.greyed || !(SM().reaches || []).some((x) => x.id === row.reach)) return "";
      parts.push(`reach=${row.reach}`); if (row.name) parts.push(`name=${row.name}`);
    }
    return `${diagUrl()};${parts.join(";")}`;
  }
  const isInstall = (e) => e.category === "install" || e.level === "install";
  // Which setup columns a test's grid shows:
  //  - explicit per-entry `setups` (install + reach.* entries)       → those;
  //  - an entry with a declared `method` (self-contained L2 test-vm) → just that;
  //  - L3 runs the app against a backend deployed per setup          → all diagram SETUPS;
  //  - otherwise a self-contained nixosTest (L1)                     → a single "test-vm" column.
  function setupsFor(e) {
    if (Array.isArray(e.setups) && e.setups.length) return e.setups;
    if (e.method) return [e.method];
    if (e.level === "L3") return SETUPS;
    return ["test-vm"];
  }
  // Which rows a test's grid shows: L2 → its reach rows; L3 → every reach row; a reach.* entry → its own row;
  // installs / L1 → a single network-free row.
  function rowsFor(e) {
    if (e.reach_row) { const r = rowById(e.reach_row); return [[r.id, r.label]]; }
    if (Array.isArray(e.reach_rows)) return e.reach_rows.map(rowById).filter(Boolean).map((r) => [r.id, r.label]);
    if (e.level === "L3") return NETWORKS;
    return [["", isInstall(e) ? "(deploy)" : "(any)"]];
  }
  // Which column a run lands in: its (canonical) --on setup if that is one of the columns, else the test's
  // primary column (so a self-contained run recorded with method "-" still shows).
  function colOf(run, cols) {
    const m = setupOf(run);
    if (!m || m === "-" || (cols.length === 1 && cols[0] === "test-vm")) return cols[0];   // L1/L2: ran in the test VM
    return cols.includes(m) ? m : null;   // e.g. a coarse legacy lan-setup-0 / usb run: not a diagram setup
  }
  // Why a (row, setup) cell can't run — or "" when it is applicable. Mirrors dash's resolve_reach.
  function naReason(e, rowId, setup) {
    const row = rowById(rowId), s = setupById(setup);
    if (e.reach_row) {
      if (kindOf(s) === "vm") return row && row.reach === "onion" ? "the VM's .onion is created by install.vm itself (always on)"
        : "not wired for the VM: tools/add-cloudflare.sh drives an installed BOX over SSH";
      return "";
    }
    if (!row) return "";
    if (row.future) return `${row.label}: roadmap transport — not wired yet.`;
    if (row.greyed) return `${row.label}: ${row.greyed}.`;
    if (row.setups && !row.setups.includes(setup)) return `${row.label} is harness-only (${row.setups.join(" / ")}): ${row.desc}`;
    if (!(e.networks || []).includes(row.net)) return `${e.id} doesn't run over ${row.net} (its networks: ${(e.networks || []).join(", ") || "none"}).`;
    if (e.level === "L3" && e.implemented !== false && !(row.l3_wired || []).includes(kindOf(s)))
      return `not wired into dash yet — ${row.desc}`;
    return "";
  }
  // The "run group" popover: commands that run as written — one per entry where each needs its own setup/args.
  function groupCmd(g, ents) {
    const ids = ents.map((e) => e.id).join(" ");
    if (g === "L1") return `./dash run ${ids}`;
    if (g === "L2") return ["tor", "https"].map((n) => `./dash run ${ids} --net ${n}`).join("\n");
    if (g === "L3") {
      const desk = ents.filter((e) => e.client === "desktop" && e.cmd === "@flutter").map((e) => e.id).join(" ");
      return `# the desktop flows (android: not automated yet), on the VM:\n./dash run ${desk} --on vm --reach onion --net tor\n` +
        `# on a box (pick its setup + reach):\n./dash run ${desk} --on <SETUP> --reach <REACH> [--name <NAME>] --net <tor|https>${SM().box_args || ""}`;
    }
    return ents.map((e) => {
      if (!e.cmd_template) return `./dash run ${e.id}`;
      const wifiSetups = (e.setups || []).filter((x) => (setupById(x) || {}).target_wifi);
      return e.cmd_template.split("{setup}").join("<SETUP>").replace("{wifi}", "") +
        (wifiSetups.length && e.wifi_args ? `\n  # ${wifiSetups.join(" / ")} leave the server on wifi — add:${e.wifi_args}` : "");
    }).join("\n");
  }
  // Hover text: what a group (= level) tests, straight from the catalog `levels`.
  function groupDesc(g) {
    return (CAT.levels && CAT.levels[g]) ||
      (g === "install"
        ? "Install — provision a real backend onto a device/VM via a setup method, then verify it is reachable and correct."
        : "");
  }

  async function fetchFirst(paths) {
    for (const p of paths) {
      try { const r = await fetch(p, { cache: "no-store" }); if (r.ok) return await r.text(); } catch (e) {}
    }
    return "";
  }

  async function load() {
    const [catTxt, trTxt, dataTxt] = await Promise.all([
      fetchFirst(["catalog.json"]),
      fetchFirst(["testresults/results.jsonl"]),   // where dash writes (the separate testresults repo)
      fetchFirst(["data/results.jsonl"]),          // the older history (all the Pages build has)
    ]);
    try { CAT = JSON.parse(catTxt || "{}"); } catch (e) { CAT = {}; }
    NETWORKS = (CAT.reach_rows || []).map((r) => [r.id, r.label]);
    SETUPS = (CAT.setups || []).map((s) => s.id);
    const seen = new Set();
    const recs = (trTxt + "\n" + dataTxt).split("\n").filter(Boolean).map((l) => { try { return JSON.parse(l); } catch (e) { return null; } }).filter(Boolean)
      .filter((r) => !r.demo)   // DEMO records (./dash demo) are illustrative only — index.html shows them behind its "demo" toggle
      .filter((r) => { const k = r.run_id || JSON.stringify(r); if (seen.has(k)) return false; seen.add(k); return true; });
    MODEL = build(recs);
    renderStates();
    // Always show the catalog overview (every test as TODO). A selected state overlays its results.
    if (MODEL.states.length) selectState(MODEL.states[0]);
    else { SEL = null; renderTop(); renderMatrix(); }
  }

  // Each run records the state of ALL config repos in `repos[]` (name/branch/commit/dirty/diff).
  // Older records carry only the single top-level repo/commit → treated as a 1-repo state.
  function reposList(r) {
    if (Array.isArray(r.repos) && r.repos.length)
      return r.repos.map((x) => ({ name: x.name || x.repo || "?", repo: x.repo || x.name || "?", branch: x.branch || "", commit: x.commit || "?", dirty: !!x.dirty, diff: x.diff_hash || x.diff || "" }));
    return [{ name: r.repo || "?", repo: r.repo || "?", branch: r.branch || "", commit: r.commit || "?", dirty: !!r.dirty, diff: r.diff_hash || "" }];
  }
  const stateKeyOf = (r) => reposList(r).map((x) => x.name + ":" + x.commit).sort().join("|");

  // Mismatch between the local selfprivacy-api checkout and the DEPLOYED flake.lock pin:
  // the deploy builds the pinned rev, so if the api checkout differs/is dirty the api under
  // test ≠ what ran. Derived from the recorded repos[] (api commit) + pins (api rev).
  function pinMismatch(s) {
    const api = (s.repos || []).find((x) => x.name === "api" || x.repo === "selfprivacy-api");
    const pin = s.pins && s.pins["selfprivacy-api"];
    if (!api || !pin) return null;
    const a = String(api.commit || ""), p = String(pin), n = Math.min(a.length, p.length);
    if (n && a.slice(0, n) !== p.slice(0, n)) return { kind: "rev", checkout: api.commit, pin: p };
    if (api.dirty) return { kind: "dirty", checkout: api.commit, pin: p };
    return null;
  }

  // A "state" = one combination of all repo commits — i.e. exactly what was under test.
  function build(recs) {
    const smap = new Map(), byState = new Map();
    for (const r of recs) {
      const list = reposList(r), key = stateKeyOf(r);
      if (!byState.has(key)) byState.set(key, []);
      byState.get(key).push(r);
      let s = smap.get(key);
      if (!s) { s = { key, repos: list, pins: r.pins || null, ts: r.ts || "", dirty: false, n: 0 }; smap.set(key, s); }
      s.n++;
      if ((r.ts || "") > s.ts) s.ts = r.ts;
      if (list.some((x) => x.dirty)) s.dirty = true;
      if (r.pins && !s.pins) s.pins = r.pins;
      if (r.box_stamp) s.fromBox = true;        // server identity recorded from the box stamp
      if (r.box_stale) s.staleBox = true;       // a run forced against a server changed since its install (req 212)
      if (list.length > s.repos.length) s.repos = list;   // keep the richest snapshot for the combo
    }
    const states = [...smap.values()].sort((a, b) => (b.ts || "").localeCompare(a.ts || ""));
    return { states, byState };
  }

  function renderStates() {
    const host = $("#commits"); host.innerHTML = "";
    if (!MODEL.states.length) { const d = document.createElement("div"); d.className = "repo"; d.textContent = "no runs yet — grid shows todo"; host.appendChild(d); return; }
    for (const s of MODEL.states) {
      const el = document.createElement("div");
      el.className = "commit"; el.dataset.key = s.key;
      const chips = s.repos.map((x) => `<span class="chip${x.dirty ? " d" : ""}" title="${esc(x.name)} @ ${esc(x.branch || "?")}${x.dirty ? " · dirty" : ""}">${esc(x.name)}:${esc(x.commit)}</span>`).join(" ");
      const pm = pinMismatch(s);
      el.innerHTML = `<div class="chips">${chips}${s.dirty ? ' <span class="dirty">⚠</span>' : ""}` +
        `${pm ? ' <span class="dirty" title="api checkout ≠ deployed pin">≠pin</span>' : ""}` +
        `${s.staleBox ? ' <span class="dirty" title="a run was forced (--allow-dirty) against a server that had changed since it was installed (req 212)">⚠ server changed</span>' : ""}` +
        `${s.fromBox ? ' <span class="chip" title="server state recorded from the box stamp (source of truth)">📌 box</span>' : ""}</div>` +
        `<span class="meta">${esc(relTime(s.ts))} · ${s.n} run${s.n === 1 ? "" : "s"}</span>`;
      el.onclick = () => selectState(s);
      host.appendChild(el);
    }
  }

  function selectState(s) {
    SEL = s;
    for (const el of document.querySelectorAll(".commit")) el.classList.toggle("sel", el.dataset.key === s.key);
    renderTop(); renderMatrix();
  }

  // All repos of the selected combination (clean AND dirty) + deployed flake.lock pins.
  function configDetailsHtml() {
    const s = SEL;
    let h = `<div class="poptitle">Config under test — all repos used:</div><ul class="dirtylist">`;
    for (const x of s.repos)
      h += `<li><b>${esc(x.name)}</b> @ <span class="br">${esc(x.branch || "(unknown branch)")}</span> · <code>${esc(x.commit)}</code> ` +
        (x.dirty ? `<span class="dirty">⚠ dirty (diff ${esc(x.diff || "?")})</span>` : `<span class="muted">clean</span>`) + `</li>`;
    h += `</ul>`;
    if (s.pins && Object.keys(s.pins).length)
      h += `<div class="poptitle" style="margin-top:8px">Deployed versions (flake.lock pins):</div><ul class="dirtylist">` +
        Object.entries(s.pins).map(([k, v]) => `<li>${esc(k)} · <code>${esc(v)}</code></li>`).join("") + `</ul>`;
    if (s.fromBox) h += `<div class="poptitle" style="margin-top:8px">📌 server state recorded from the box's /etc/dev-test-build.json (the device — source of truth).</div>`;
    if (s.staleBox) h += `<div class="poptitle err" style="margin-top:8px">⚠ a run here was forced (--allow-dirty) against a server that had changed since it was installed: it did not test the installed code (req 212).</div>`;
    const pm = pinMismatch(s);
    if (pm) h += `<div class="poptitle err" style="margin-top:8px">⚠ api checkout ≠ deployed pin: ` +
      (pm.kind === "dirty" ? `checkout <code>${esc(pm.checkout)}</code> matches the pin but was DIRTY` : `checkout <code>${esc(pm.checkout)}</code> vs deployed pin <code>${esc(pm.pin)}</code>`) +
      ` — the api under test was NOT what the deploy built.</div>`;
    return h;
  }

  function renderTop() {
    const top = $("#top"); top.innerHTML = "";
    if (!SEL) {
      const m = document.createElement("span"); m.className = "subj";
      m.textContent = "Overview — no runs recorded yet; every applicable cell is ☐ todo (hover a cell for its command). Run tests, then pick a state on the left.";
      top.append(m);
      const lg0 = document.createElement("span"); lg0.className = "legend";
      lg0.textContent = "☐ todo · 🟢 pass · 🔴 fail · 🟠 slow · ⚪ N/A · ⭕ring=qualified run (forced/manual/cached/substituted/behind) · ▾ expands a config's runs (newest top→oldest bottom; the green/red sequence = flakiness)   (L=local · C=CI)";
      top.append(lg0);
      return;
    }
    const s = SEL;
    const chips = document.createElement("span"); chips.className = "chips";
    chips.innerHTML = s.repos.map((x) => `<span class="chip${x.dirty ? " d" : ""}">${esc(x.name)} ${esc(x.branch || "?")}@${esc(x.commit)}</span>`).join(" ");
    top.append(chips);
    if (s.pins && Object.keys(s.pins).length) {
      const p = document.createElement("span"); p.className = "pins";
      p.textContent = "deployed: " + Object.entries(s.pins).map(([k, v]) => `${k.replace("selfprivacy-", "")}@${String(v).slice(0, 8)}`).join(" · ");
      top.append(p);
    }
    const info = document.createElement("span"); info.className = "cmdbtn"; info.style.cursor = "help"; info.textContent = "ⓘ config";
    attachPop(info, configDetailsHtml);  // hover/click → every repo+branch+commit used (even clean) + pins
    top.append(info);
    if (s.dirty) {
      const w = document.createElement("span"); w.className = "warn"; w.style.cursor = "help"; w.textContent = "⚠ dirty state";
      attachPop(w, configDetailsHtml);
      top.append(w);
    }
    if (pinMismatch(s)) {
      const w = document.createElement("span"); w.className = "warn"; w.style.cursor = "help"; w.textContent = "⚠ api ≠ pin";
      attachPop(w, configDetailsHtml);
      top.append(w);
    }
    if (s.staleBox) {
      const w = document.createElement("span"); w.className = "warn"; w.style.cursor = "help"; w.textContent = "⚠ server changed";
      attachPop(w, configDetailsHtml);
      top.append(w);
    }
    if (s.fromBox) {
      const b = document.createElement("span"); b.className = "pins"; b.title = "server state recorded from the box's stamp (source of truth)";
      b.textContent = "📌 from box stamp";
      top.append(b);
    }
    const lg = document.createElement("span"); lg.className = "legend";
    lg.textContent = "☐ todo · 🟢 pass · 🔴 fail · 🟠 slow · ⚪ N/A · ⭕ring=qualified run (forced/manual/cached/substituted/behind) · ▾ expands a config's runs (newest top→oldest bottom; the green/red sequence = flakiness)   (L=local · C=CI)";
    top.append(lg);
  }

  function statusClass(s) { return s === "pass" ? "pass" : s === "fail" ? "fail" : s === "slow" ? "slow" : "na"; }

  // Trust qualifiers on a run: things that make a "pass" NOT a clean, fresh, automated, verified
  // run against the latest committed code. A qualified dot gets an amber ring so it's never mistaken
  // for a clean pass; hover/drawer spell out why.
  function qualifiers(r) {
    const q = [];
    if (r.source === "manual") q.push("✍manual");
    if (r.forced) q.push("⚠forced" + (r.forced_reasons && r.forced_reasons.length ? `(${r.forced_reasons.join(";")})` : ""));
    if (r.from_cache) q.push("⚡cached");
    if (r.substituted) q.push("⬇substituted");
    if (r.flaky) q.push("flaky");
    if (r.behind_upstream && Object.keys(r.behind_upstream).length)
      q.push("⬆behind:" + Object.entries(r.behind_upstream).map(([k, v]) => `${k}-${v}`).join(","));
    return q;
  }
  // Which qualifiers get an amber RING on a circle: the per-run "nature" ones (forced/manual/cached/
  // substituted/behind). NOT flaky — flakiness is the green/red SEQUENCE in the stack, not a ring.
  function ringQualifiers(r) { return qualifiers(r).filter((q) => q !== "flaky"); }
  // The exact build closure recorded for a run (req 92): a self-contained test's derivation path, or a
  // box run's running-system store path — the full build identity (every transitive input), beyond the
  // 3 pins. Two runs on the same code state with different closures = a transitive input changed.
  const closureOf = (r) => r.closure || r.drv || "";
  const closureShort = (c) => String(c).replace("/nix/store/", "");

  // Results for the SELECTED state, grouped by test id. Empty when no state selected.
  function entryIdOf(r) {
    if (!String(r.id || "").startsWith("install.")) return r.id;
    const s = (CAT.setups || []).find((x) => x.id === setupOf(r));
    const m = s && (SM().methods || []).find((x) => x.id === s.method);
    return (m && m.install) || r.id;
  }
  function resultsByTest() {
    const idx = new Map();
    if (!SEL) return idx;
    for (const r of (MODEL.byState.get(SEL.key) || [])) {
      const id = entryIdOf(r);
      if (!idx.has(id)) idx.set(id, []);
      idx.get(id).push(r);
    }
    return idx;
  }

  // The matrix is CATALOG-driven: every test is shown as the overview (☐ todo per applicable
  // network×setup×host), with results from the selected state overlaid on top. Columns are
  // PER TEST (setupsFor): self-contained nixosTests (L1/L2) get a single "test-vm" column,
  // L3 gets the deploy setups, an install gets its own method.
  function renderMatrix() {
    CELLS = [];
    const RES = resultsByTest();
    const entries = [...(CAT.tests || []), ...(CAT.installs || []), ...(CAT.reaches || []), ...(CAT.backups || [])];
    const groups = new Map();
    for (const e of entries) {
      const g = e.group || e.level || e.category || "misc";
      if (!groups.has(g)) groups.set(g, []);
      groups.get(g).push(e);
    }
    const host = $("#matrix"); host.innerHTML = "";
    if (!entries.length) { host.innerHTML = '<p class="muted" style="padding:16px">catalog.json has no tests.</p>'; return; }
    for (const [g, ents] of [...groups.entries()].sort()) {
      ents.sort((a, b) => a.id.localeCompare(b.id));
      const gd = document.createElement("details"); gd.className = "group"; gd.open = true;
      const gsum = document.createElement("summary");
      gsum.innerHTML = `<span class="caret">▶</span><span title="${esc(groupDesc(g))}">${esc(g)}</span><span class="count">${ents.length}</span>`;
      const gcmd = mkCmdBtn("run group"); attachCmd(gcmd, groupCmd(g, ents)); gsum.appendChild(gcmd);
      gd.appendChild(gsum);
      for (const e of ents) {
        const td = document.createElement("details"); td.className = "test";
        const tsum = document.createElement("summary");
        tsum.innerHTML = `<span class="caret">▶</span><span class="tname" title="${esc(e.desc || "")}">${esc(e.id)}</span>`;
        const tcmd = mkCmdBtn("run"); attachCmd(tcmd, e.run || cmdFor(e, "", "<setup>")); tsum.appendChild(tcmd);
        const built = buildGrid(e, RES.get(e.id) || []);
        const roll = document.createElement("span"); roll.className = "roll"; roll.innerHTML = built.counts; tsum.appendChild(roll);
        td.appendChild(tsum);
        const wrap = document.createElement("div"); wrap.className = "mtx"; wrap.appendChild(built.el);
        td.appendChild(wrap);
        gd.appendChild(td);
      }
      host.appendChild(gd);
    }
  }

  function buildGrid(e, runs) {
    const cols = setupsFor(e);
    const rows = rowsFor(e);
    const single = rows.length === 1 && rows[0][0] === "";
    // bucket this test's runs into the grid by row|column|host (newest first). A network-free entry (install,
    // L1) has one row ""; a reach.* entry's runs all sit in its own row. colOf maps a setup-less run
    // (method "-", e.g. a self-contained L1/L2 nixosTest) to the primary column, so a recorded pass always
    // lands in a cell instead of being orphaned.
    const buckets = new Map();
    for (const r of runs) {
      const rk = single ? "" : (e.reach_row || rowOf(r));
      const col = colOf(r, cols);
      if (col === null) continue;
      const k = rk + "|" + col + "|" + hostOf(r);
      if (!buckets.has(k)) buckets.set(k, []);
      buckets.get(k).push(r);
    }
    for (const a of buckets.values()) a.sort((x, y) => (y.ts || "").localeCompare(x.ts || ""));
    let p = 0, f = 0, s = 0, todo = 0;
    const tbl = document.createElement("table"); tbl.className = "grid";
    let head = '<thead><tr><th class="net"></th>';
    for (const col of cols) {
      const st = setupById(col);
      head += `<th title="${esc(st ? st.desc || st.label : col)}">${esc(col)}` +
        (st && st.diagram ? ` <a class="dl" href="${esc(st.diagram)}" target="_blank" title="open this setup's view in the setup diagram">▦</a>` : "") + `</th>`;
    }
    // sub-header: each setup column holds two dots (local, then CI) — label the split.
    head += '</tr><tr><th class="net"></th>';
    for (const col of cols) head += `<th class="sub">local · ci</th>`;
    head += "</tr></thead>";
    let body = "<tbody>";
    for (const [nk, nlabel] of rows) {
      const rdef = rowById(nk);
      const rlink = rdef && rdef.diagram && !rdef.harness && !rdef.future && !rdef.greyed
        ? ` <a class="dl" href="${esc(rdef.diagram)}" target="_blank" title="open this Reach view of the setup diagram">▦</a>` : "";
      body += `<tr${rdef && rdef.greyed ? ' class="greyed"' : ""}><th class="net" title="${esc(rdef ? rdef.desc + (rdef.greyed ? "\n\ngreyed out: " + rdef.greyed : "") : "")}">${esc(nlabel)}${rlink}</th>`;
      for (const col of cols) {
        body += '<td><span class="cell">';
        for (const [hk, hl] of HOSTS) {
          const rr = buckets.get(nk + "|" + col + "|" + hk) || [];
          if (rr.length) {
            const idx = CELLS.push({ id: e.id, net: nk, setup: col, host: hk, runs: rr, cmd: cmdFor(e, nk, col), diag: cellDiagram(col, nk) }) - 1;
            const st = statusClass(rr[0].status);   // headline = latest run → the rollup counts
            if (st === "pass") p++; else if (st === "fail") f++; else if (st === "slow") s++;
            // ONE circle PER RUN, newest first (top). Collapsed (CSS) shows only the first; the ▾
            // handle expands the stack in place so flakiness reads as the green/red sequence
            // (bottom = oldest → top = newest). Each circle → that run's log/media. Per-run nature
            // qualifiers (forced/manual/cached/substituted/behind) ring their own circle; flakiness
            // is the sequence itself, not a ring.
            let stack = "";
            rr.forEach((r, ri) => {
              const rq = ringQualifiers(r), aq = qualifiers(r);
              const ttl = `${hl}: ${r.status}${aq.length ? " [" + aq.join(" ") + "]" : ""} · ${relTime(r.ts)} · click for log/media`;
              stack += `<span class="dot ${statusClass(r.status)}${rq.length ? " q" : ""}" data-cell="${idx}" data-run="${ri}" title="${esc(ttl)}"></span>`;
            });
            const xp = rr.length > 1 ? `<button class="xpand" title="${rr.length} runs — expand history (newest on top)">▾</button>` : "";
            body += `<span class="runstack">${stack}${xp}</span>`;
          } else {
            const why = naReason(e, nk, col);
            if (!why) {
              todo++;
              const idx = CELLS.push({ id: e.id, net: nk, setup: col, host: hk, runs: [], cmd: cmdFor(e, nk, col), diag: cellDiagram(col, nk) }) - 1;
              body += `<span class="runstack"><span class="dot todo" data-cell="${idx}" title="${esc(hl)}: todo — hover for the command"></span></span>`;
            } else {
              body += `<span class="runstack"><span class="dot na" title="${esc(why)}"></span></span>`;
            }
          }
        }
        body += "</span></td>";
      }
      body += "</tr>";
    }
    body += "</tbody>";
    tbl.innerHTML = head + body;
    tbl.addEventListener("mouseover", (ev) => {
      const d = ev.target.closest(".dot[data-cell]"); if (!d) return;
      const c = CELLS[+d.dataset.cell]; if (c && c.cmd) showPop(d, `<button class="copy" data-cmd="${esc(c.cmd)}">copy</button><pre>${esc(c.cmd)}</pre>`);
    });
    tbl.addEventListener("mouseout", (ev) => { if (ev.target.closest(".dot[data-cell]")) popTimer = setTimeout(() => { pop.style.display = "none"; }, 300); });
    tbl.addEventListener("click", (ev) => {
      const x = ev.target.closest(".xpand");
      if (x) { const rs = x.closest(".runstack"); if (rs) rs.classList.toggle("open"); return; }
      const d = ev.target.closest(".dot[data-cell]"); if (!d) return;
      const c = CELLS[+d.dataset.cell]; if (c && c.runs.length) openCell(+d.dataset.cell, +(d.dataset.run || 0));
    });
    const counts = `<span title="pass">🟢${p}</span> <span title="fail">🔴${f}</span> <span title="slow">🟠${s}</span> <span title="todo">☐${todo}</span>`;
    return { el: tbl, counts };
  }

  // ---- shared hover/click popover (commands with copy, dirty-state details, …) ----
  const pop = $("#pop"); let popTimer = null;
  function mkCmdBtn(label) { const b = document.createElement("span"); b.className = "cmdbtn"; b.textContent = "⌘ " + label; return b; }
  function showPop(el, html) {
    clearTimeout(popTimer);
    pop.innerHTML = html;
    const r = el.getBoundingClientRect();
    pop.style.display = "block";
    pop.style.left = Math.max(8, Math.min(r.left, window.innerWidth - pop.offsetWidth - 12)) + "px";
    pop.style.top = (r.bottom + 6) + "px";
  }
  function attachPop(el, html) {
    const get = () => (typeof html === "function" ? html() : html);
    el.addEventListener("mouseenter", () => showPop(el, get()));
    el.addEventListener("click", (e) => { e.preventDefault(); showPop(el, get()); });
    el.addEventListener("mouseleave", () => { popTimer = setTimeout(() => { pop.style.display = "none"; }, 300); });
  }
  function attachCmd(el, cmd) { attachPop(el, `<button class="copy" data-cmd="${esc(cmd)}">copy</button><pre>${esc(cmd)}</pre>`); }
  pop.addEventListener("mouseenter", () => clearTimeout(popTimer));
  pop.addEventListener("mouseleave", () => { pop.style.display = "none"; });
  pop.addEventListener("click", (e) => { const b = e.target.closest(".copy"); if (b && b.dataset.cmd != null) { navigator.clipboard.writeText(b.dataset.cmd); b.textContent = "copied ✓"; } });

  // ---- detail drawer: a config's run history on this commit ----
  function openCell(idx, focus = 0) {
    const c = CELLS[idx]; if (!c) return;
    const netLabel = (NETWORKS.find((n) => n[0] === c.net) || [c.net, c.net || "(no network)"])[1];
    $("#dtitle").textContent = `${c.id} · ${netLabel} · ${c.setup} · ${c.host.toUpperCase()}`;
    const cmd = c.cmd || `./dash run ${c.id}`;
    let h = `<div style="position:relative;margin-bottom:10px"><button class="copy" style="position:absolute;top:0;right:0" onclick="navigator.clipboard.writeText(this.nextElementSibling.textContent)">copy</button><pre style="white-space:pre-wrap;margin:0;padding-right:48px">${esc(cmd)}</pre></div>`;
    if (c.diag) h += `<p class="muted">▦ <a href="${esc(c.diag)}" target="_blank">this cell's view in the setup diagram</a></p>`;
    h += `<p class="muted">${c.runs.length} run(s) on ${esc((SEL.repos || []).map((x) => x.name + ":" + x.commit).join(" "))}, newest first:</p>`;
    // Closure-divergence: same code state (sidebar key = repo commits) but >1 distinct build closure
    // means a transitive input changed between runs — the collision req 92 guards against, surfaced.
    const _cls = [...new Set(c.runs.map(closureOf).filter(Boolean))];
    if (_cls.length > 1)
      h += `<p class="err">⚠ ${_cls.length} distinct build closures across these runs on the same code state — a transitive input changed (same commits, different actual build).</p>`;
    c.runs.forEach((r, i) => {
      h += `<details class="run" ${i === focus ? "open" : ""} data-run="${idx}:${i}">` +
        `<summary><span class="dot ${statusClass(r.status)}"></span><b>${esc(r.status)}</b>` +
        `<span class="rmeta">${esc(r.ts)} · ${esc(relTime(r.ts))} · ${esc(r.duration_s)}s · exit ${esc(r.exit_code)}${qualifiers(r).length ? " · " + esc(qualifiers(r).join(" · ")) : ""} · ${esc(r.host || "")}</span></summary>` +
        `<div class="rbody">${r.error ? `<div class="err">${esc(r.error)}</div>` : ""}<div class="lazy muted">opening…</div></div></details>`;
    });
    const db = $("#dbody"); db.innerHTML = h;
    db.querySelectorAll("details.run").forEach((d) => {
      const [ci, ri] = d.dataset.run.split(":").map(Number);
      const r = CELLS[ci].runs[ri];
      const fill = () => { if (d.dataset.filled) return; d.dataset.filled = "1"; fillRun(d.querySelector(".rbody"), r); };
      if (d.open) fill();
      d.addEventListener("toggle", () => { if (d.open) fill(); });
    });
    $("#drawer").classList.add("open");
  }

  async function fillRun(box, r) {
    const a = r.artifacts || {};
    let h = "";
    // build closure identity (req 92) — the exact derivation / running-system, beyond the pins.
    const cl = closureOf(r);
    if (cl) h += `<p class="muted">closure: <code>${esc(closureShort(cl))}</code>${r.state_id ? ` · id <code>${esc(r.state_id)}</code>` : ""}</p>`;
    // log
    const logPath = r.log_path || a.client_log;
    if (logPath && !IS_PAGES) {
      try { const t = await fetch(logPath, { cache: "no-store" }).then((x) => (x.ok ? x.text() : "")); h += `<pre class="log">${esc(t || "(empty log)")}</pre>`; }
      catch (e) { h += `<p class="muted">log: ${esc(logPath)} (fetch failed)</p>`; }
    } else if (logPath) { h += `<p class="muted">log: ${esc(logPath)} — run the dashboard locally to view</p>`; }
    // screenshots (local hosting only)
    const shots = a.screenshots || [];
    if (shots.length) {
      h += IS_PAGES ? `<p class="muted">📷 ${shots.length} screenshot(s) — run locally to view</p>`
        : `<div class="shots">` + shots.map((p) => `<a href="${esc(p)}" target="_blank"><img loading="lazy" src="${esc(p)}"></a>`).join("") + `</div>`;
    }
    // video (local only, never committed)
    if (a.video) {
      h += IS_PAGES ? `<p class="muted">▶ video — local artifact, run locally to view</p>`
        : `<p><a href="${esc(a.video)}" target="_blank">▶ play recording</a></p>`;
    }
    if (a.server_log && !IS_PAGES) h += `<p><a href="${esc(a.server_log)}" target="_blank">server log</a></p>`;
    box.querySelector(".lazy").outerHTML = h || `<p class="muted">no log/media recorded</p>`;
  }

  load();
})();
