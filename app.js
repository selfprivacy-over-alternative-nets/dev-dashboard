"use strict";

// The test matrix, aligned with the setup diagram (flow.html#setup-map, data docs/diagrams/setup-map.json):
//   columns = setups = the diagram's Install × Network views (cable-0a … usb-0c, vm), every one, always  [× local | ci]
//   rows    = the tests of ONE Reach × Name × Scenario × VPN view (+ the harness-only / greyed-out / future rows the
//             diagram doesn't have), picked in the toolbar with the diagram's own toggles — single-select, like the
//             diagram (reqs 185–187; VPN = the visitor's side, req 191)
// The URL is the diagram's (#method=…;net=…;reach=…;name=…;scenario=…;vpn=…): method/net mark the column of the view
// you came from (◧), they never hide columns; ▦ opens a diagram view.
const ENVS = ["local", "ci"];
const GLYPH = { pass: "🟢", slow: "🟠", fail: "🔴", skip: "⚪" };
const IS_PAGES = location.hostname.endsWith("github.io");
const $ = (id) => document.getElementById(id);
const DIAGRAM_JSON = "docs/diagrams/setup-map.json";

let CATALOG = null;
let RECORDS = [];
let ALIGN = null;          // [] = matrix matches the diagram; else the mismatches
let DIAG = null;           // the setup diagram's JSON (its toggles: alignment, and FR155's n/a explanations)
const OPEN = new Set();    // open cell ids
const FOLD = new Set();    // folded reach groups
// The selection = the diagram's toggles (req 185): reach / name / scenario / vpn pick the row group shown (one view at a
// time, like the diagram); method / net mark the column of the diagram view you came from (req 186 — never a filter).
const SEL = { method: null, net: null, reach: null, name: null, scenario: null, vpn: null };
// The harness's own client filter (desktop / android flows): a set of the HIDDEN values.
const HIDE = { client: new Set() };
let RECS = [];   // req 222: the recordings ./dash record made here (media/recordings/index.json), or none

async function fetchFirst(paths) {
  for (const p of paths) {
    try { const r = await fetch(p, { cache: "no-store" }); if (r.ok) return await r.text(); } catch (_) {}
  }
  return "";
}

async function boot() {
  try {
    const [cat, jsonl, diag, recs] = await Promise.all([
      fetch("catalog.json", { cache: "no-store" }).then((r) => r.json()),
      // dash writes to the separate testresults repo when it is cloned here; data/ holds the older history (and is
      // all the Pages build has). Show both, one record per run_id.
      Promise.all(["testresults/results.jsonl", "data/results.jsonl"].map((p) => fetchFirst([p]))).then((t) => t.join("\n")),
      fetch(DIAGRAM_JSON, { cache: "no-store" }).then((r) => (r.ok ? r.json() : null)).catch(() => null),
      // the recordings ./dash record made on this computer (req 219; media/ is never in git): shown in the cells they are of (req 222)
      IS_PAGES ? Promise.resolve([]) : fetch("media/recordings/index.json", { cache: "no-store" }).then((r) => (r.ok ? r.json() : { recordings: [] })).then((x) => x.recordings || []).catch(() => []),
    ]);
    CATALOG = cat;
    RECS = recs;
    const seen = new Set();
    RECORDS = jsonl.split("\n").filter((l) => l.trim()).map((l) => { try { return JSON.parse(l); } catch { return null; } }).filter(Boolean)
      .filter((r) => { const k = r.run_id || JSON.stringify(r); if (seen.has(k)) return false; seen.add(k); return true; });
    ALIGN = diag ? alignment(diag) : ["could not load " + DIAGRAM_JSON];
    DIAG = diag;
  } catch (e) {
    $("appmatrix").innerHTML = `<div class="empty">Could not load data (${e}). Serve with <b>./dash serve</b>.</div>`;
    return;
  }
  readHash();
  // Bind defensively: a stale/cached index.html could be missing a newer control (e.g. #f-allruns).
  // One absent element must never abort boot() and leave the whole board blank.
  const on = (id, ev, fn) => { const el = $(id); if (el) el.addEventListener(ev, fn); };
  ["f-commit", "f-config", "f-demo", "f-allruns"].forEach((id) => on(id, "change", render));
  on("f-commit", "change", buildConfigOptions);
  on("f-demo", "change", () => { buildCommitOptions(); buildConfigOptions(); });
  on("reload", "click", boot);
  window.addEventListener("hashchange", () => { readHash(); render(); });
  buildCommitOptions();
  buildConfigOptions();
  render();
}

// ── the catalog's view of the setup diagram ─────────────────────────────────
const SM = () => CATALOG.setup_map || { methods: [], nets: [], reaches: [], names: [] };
const SETUPS = () => CATALOG.setups || [];
const ROWS = () => CATALOG.reach_rows || [];
const setupById = (id) => SETUPS().find((s) => s.id === id) || (CATALOG.harness_setups || []).find((s) => s.id === id);
const rowById = (id) => ROWS().find((r) => r.id === id);
const kindOf = (s) => (s && s.backend === "box" ? "box" : "vm");
const labelOf = (list, id) => ((list || []).find((x) => x.id === id) || {}).label || id;
const diagUrl = () => SM().url || "flow.html#setup-map";
// A record's canonical setup: diagram setup ids, the harness test-vm, or a legacy alias (lan-setup-0d → cable-0d,
// vm-local → vm). Unknown legacy ids (lan-setup-0, native-ethernet, usb) map to no column.
function setupOf(r) {
  const m = r.method;
  if (!m || m === "-") return m;
  const s = [...SETUPS(), ...(CATALOG.harness_setups || [])].find((x) => x.id === m || (x.aliases || []).includes(m));
  return s ? s.id : m;
}
// A record's reach row: recorded by dash since the diagram alignment; older records are derived from the transport
// where that is unambiguous (tor → .onion, chutney → .onion over chutney, https on the VM/test-VM → local).
function rowOf(r) {
  if (r.reach_row) return r.reach_row;
  if (r.reach) {
    const hit = ROWS().find((x) => x.reach === r.reach && (x.name || null) === (r.reach_name || null) && x.net === r.transport);
    if (hit) return hit.id;
  }
  if (r.transport === "tor") return "onion";
  if (r.transport === "chutney") return "onion-chutney";
  if (r.transport === "tor+https") return "onion-https";               // the old matrix's placeholder networks
  if (r.transport === "chutney+https") return "onion-chutney-https";
  if (r.transport === "https" && kindOf(setupById(setupOf(r))) === "vm") return "local";
  return null;
}
// The diagram view of a (setup, row) cell → flow.html#setup-map;method=…;net=…;reach=…;name=… — "" when there is
// none: the harness test-vm, a future or greyed-out row, or a harness row whose reach isn't a diagram Reach (local
// https). A harness row whose reach IS one (onion over chutney) maps to that view, which it simulates. Mirrors dash's
// diagram_view.
function cellDiagram(setupId, row) {
  const s = SETUPS().find((x) => x.id === setupId);
  if (!s) return "";
  const parts = [`method=${s.method}`].concat(s.net ? [`net=${s.net}`] : []);
  if (row) {
    if (row.future || row.greyed || !SM().reaches.some((x) => x.id === row.reach)) return "";
    parts.push(`reach=${row.reach}`); if (row.name) parts.push(`name=${row.name}`);
    if (SEL.scenario && scenariosOf(row.reach).length) parts.push(`scenario=${SEL.scenario}`);   // the view's story (req 187)
    if (SEL.vpn && vpnsFor(row.reach, setupId).includes(SEL.vpn)) parts.push(`vpn=${SEL.vpn}`);   // …and its visitor (req 191)
  }
  return `${diagUrl()};${parts.join(";")}`;
}
// A reach row's own diagram view (catalog reach_rows[].diagram) in the selected scenario (and VPN) — "" when it has none
const rowDiagram = (row) => row.diagram ? row.diagram + (SEL.scenario && scenariosOf(row.reach).length ? `;scenario=${SEL.scenario}` : "")
  + (SEL.vpn && vpnsOf(row.reach).length && !/method=vm/.test(row.diagram) ? `;vpn=${SEL.vpn}` : "") : "";
const dLink = (href, title) => href ? `<a class="dlink" href="${esc(href)}" target="_blank" title="${esc(title || "open this view of the setup diagram")}">▦</a>` : "";

// Compare the catalog's axes with the diagram's toggles — the same check as `./dash setups --check`.
function alignment(diag) {
  const out = [];
  const tg = {}; for (const t of ((diag.meta || {}).toggles || [])) tg[t.id] = t;
  // FR156: a dropdown toggle (groups) offers LEVELS to the matrix: its options without a group, then its groups
  const opts = (tid) => (tg[tid] || {}).groups ? [...((tg[tid].options || []).filter((o) => !o.group).map((o) => [o.value, o.label || ""])), ...tg[tid].groups.map((g) => [g.value, g.label || ""])]
    : ((tg[tid] || {}).options || []).map((o) => [o.value, o.label || ""]);
  const levels = (tid, vals) => { const grp = {}; for (const o of ((tg[tid] || {}).options || [])) grp[o.value] = o.group || o.value; return new Set(vals.map((v) => grp[v] || v)); };
  const sm = SM();
  for (const [tid, key] of [["method", "methods"], ["net", "nets"], ["reach", "reaches"], ["name", "names"], ["scenario", "scenarios"], ["vpn", "vpns"]]) {
    const want = JSON.stringify(opts(tid)), have = JSON.stringify((sm[key] || []).map((x) => [x.id, x.label || ""]));
    if (want !== have) out.push(`toggle '${tid}': diagram ${want} ≠ catalog ${have}`);
    // the matrix's default selection = the catalog's first entry, so it must be the diagram's default (req 187)
    const def = (tg[tid] || {}).default, first = ((sm[key] || [])[0] || {}).id;
    if (tg[tid] && def !== first) out.push(`toggle '${tid}': diagram default ${JSON.stringify(def)} ≠ the catalog's first entry ${JSON.stringify(first)}`);
  }
  const diagMethods = opts("method").map((o) => o[0]);
  for (const s of SETUPS()) if (!diagMethods.includes(s.method)) out.push(`setup ${s.id}: Install '${s.method}' is not a diagram option`);
  const netOrder = opts("net").map((o) => o[0]);
  const nw = (((tg.net || {}).optionsWhen || {}).method) || {};
  for (const [m] of opts("method")) {
    const allowed = m in nw ? netOrder.filter((n) => (nw[m] || []).includes(n)) : netOrder;
    const want = allowed.length ? allowed.map((n) => `${m}-${n}`) : [m];
    const have = SETUPS().filter((s) => s.method === m).map((s) => s.id);
    if (JSON.stringify(want) !== JSON.stringify(have)) out.push(`Install=${m}: diagram views ${want.join(",")} ≠ matrix setups ${have.join(",")}`);
  }
  for (const s of SETUPS()) {
    const allowed = s.method in nw ? (nw[s.method] || []) : netOrder;
    const want = allowed.length ? s.id.split("-").slice(1).join("-") : null;
    if ((s.net || null) !== want) out.push(`setup ${s.id}: net field ${JSON.stringify(s.net)} doesn't match its id`);
  }
  const rw = (((tg.name || {}).optionsWhen || {}).reach) || {};
  const rows = ROWS().filter((r) => !r.harness && !r.future && !r.greyed).map((r) => `${r.reach}|${r.name || ""}`);
  const views = [];
  for (const [r] of opts("reach")) {
    const names = r in rw ? opts("name").map((o) => o[0]).filter((n) => (rw[r] || []).includes(n)) : opts("name").map((o) => o[0]);
    const have = ((sm.reaches || []).find((x) => x.id === r) || {}).names || [];
    if (JSON.stringify(have) !== JSON.stringify(names)) out.push(`Reach=${r}: diagram names ${JSON.stringify(names)} ≠ catalog names ${JSON.stringify(have)}`);
    for (const n of (names.length ? names : [""])) {
      views.push(`${r}|${n}`);
      if (!rows.includes(`${r}|${n}`)) out.push(`diagram view reach=${r}${n ? ";name=" + n : ""} has no matrix row`);
    }
  }
  for (const rr of rows) if (!views.includes(rr)) out.push(`matrix reach row ${rr.replace("|", " ")} is not a diagram view`);
  // Scenario (req 187): a reach the toggle's optionsWhen doesn't list offers none (the diagram reads "— n/a"), as flow.js does
  const sw = (((tg.scenario || {}).optionsWhen || {}).reach) || {};
  for (const [r] of opts("reach")) {
    const want = opts("scenario").map((o) => o[0]).filter((v) => (sw[r] || []).includes(v));
    const have = ((sm.reaches || []).find((x) => x.id === r) || {}).scenarios || [];
    if (JSON.stringify(have) !== JSON.stringify(want)) out.push(`Reach=${r}: diagram scenarios ${JSON.stringify(want)} ≠ catalog scenarios ${JSON.stringify(have)}`);
  }
  // VPN (req 191): the toggle is offered where EVERY list of its optionsWhen allows it — per Reach (catalog reaches[].vpns) and
  // per Install method (methods[].vpns); a value a list doesn't name offers none, a toggle that doesn't depend on that axis all
  const vw = (tg.vpn || {}).optionsWhen || {};
  for (const [dep, key, word] of [["reach", "reaches", "Reach"], ["method", "methods", "Install"]]) {
    for (const x of (sm[key] || [])) {
      const want = opts("vpn").map((o) => o[0]).filter((v) => !(dep in vw) || levels("vpn", (vw[dep] || {})[x.id] || []).has(v));
      if (JSON.stringify(x.vpns || []) !== JSON.stringify(want)) out.push(`${word}=${x.id}: diagram VPN choices ${JSON.stringify(want)} ≠ catalog vpns ${JSON.stringify(x.vpns || [])}`);
    }
  }
  for (const dep of Object.keys(vw).filter((k) => k !== "reach" && k !== "method").sort()) out.push(`toggle 'vpn': the diagram makes it depend on '${dep}' too — the catalog knows only reach and method`);
  return out;
}

// ── the selection = the diagram's toggles + URL hash  (#method=cable;net=0a;reach=ipv6;name=buy;scenario=first) ──
// Reach options: the diagram's, then one per reach only the matrix has (today only the harness's local https), labelled
// by its row without the " · net" / "(…)" suffix and shown greyed (offdiag): not a diagram option, but its tests run.
const extraReaches = () => {
  const seen = new Set(SM().reaches.map((x) => x.id)), out = [];
  for (const r of ROWS()) {
    if (seen.has(r.reach)) continue;
    seen.add(r.reach);
    out.push({ id: r.reach, label: r.label.replace(/ · .*$/, "").replace(/\s*\(.*\)$/, ""), desc: r.desc, harness: r.harness, future: r.future, greyed: r.greyed, offdiag: true, names: [], scenarios: [] });
  }
  return out;
};
const reachOpts = () => [...SM().reaches, ...extraReaches()];
const reachOpt = (id) => reachOpts().find((x) => x.id === id);
// The Names / Scenarios the diagram offers for a reach (none = the toggle reads "— n/a" there, as in the diagram)
const namesOf = (reach) => { const r = reachOpt(reach); return SM().names.filter((n) => r && (r.names || []).includes(n.id)); };
const scenariosOf = (reach) => { const r = reachOpt(reach); return (SM().scenarios || []).filter((x) => r && (r.scenarios || []).includes(x.id)); };
// VPN (req 191): the visitor's side. The toolbar offers what the Reach offers; a CELL has the choice only where its setup's
// Install method offers it too (the diagram draws the second, IPv4-only visitor in the box views, not in the VM's)
const vpnsOf = (reach) => { const r = reachOpt(reach); return (SM().vpns || []).filter((x) => r && (r.vpns || []).includes(x.id)); };
const vpnsFor = (reach, setupId) => { const s = SETUPS().find((x) => x.id === setupId), m = s && SM().methods.find((x) => x.id === s.method);
  return vpnsOf(reach).map((x) => x.id).filter((v) => m && (m.vpns || []).includes(v)); };
// Like the diagram's normalizeToggles: an unknown value falls back to the default (= the catalog's first entry, checked
// against the diagram's default by alignment()); a toggle the reach doesn't offer is null; a method/net that is no
// setup column marks nothing.
function normalizeSel() {
  if (!reachOpt(SEL.reach)) SEL.reach = (reachOpts()[0] || {}).id || null;
  const names = namesOf(SEL.reach), scns = scenariosOf(SEL.reach), vpns = vpnsOf(SEL.reach);
  SEL.name = names.length ? (names.some((n) => n.id === SEL.name) ? SEL.name : names[0].id) : null;
  SEL.scenario = scns.length ? (scns.some((x) => x.id === SEL.scenario) ? SEL.scenario : scns[0].id) : null;
  SEL.vpn = vpns.length ? (vpns.some((x) => x.id === SEL.vpn) ? SEL.vpn : vpns[0].id) : null;
  const m = SM().methods.find((x) => x.id === SEL.method);
  if (!m) { SEL.method = SEL.net = null; return; }
  const mine = SETUPS().filter((x) => x.method === m.id);
  const hit = mine.find((x) => (x.net || null) === (SEL.net || null)) || (mine.length === 1 ? mine[0] : null);
  SEL.net = hit ? hit.net || null : null;
  if (!hit) SEL.method = null;
}
// The column of the diagram view you came from ("" = none marked)
const hlSetup = () => { const x = SEL.method && SETUPS().find((y) => y.method === SEL.method && (y.net || null) === (SEL.net || null)); return x ? x.id : ""; };
const TOGGLES = () => [
  { id: "reach", label: "reach", title: "the setup diagram's Reach toggle (+ greyed: local https, the harness's test-only route) — picks the row group shown", opts: reachOpts() },
  { id: "name", label: "name", title: "the setup diagram's Name toggle — the Names this Reach offers (— n/a: none, as in the diagram)", opts: namesOf(SEL.reach) },
  { id: "scenario", label: "scenario", title: "the setup diagram's Scenario toggle — the stories this Reach tells (— n/a: none, as in the diagram)", opts: scenariosOf(SEL.reach) },
  { id: "vpn", label: "vpn", title: "the setup diagram's VPN toggle — what a VPN gives the setup: IPv6 where it is missing (the visitor's phone, the box), a public IPv4 of the box's own through a tunnel, or both; offered for Direct IPv6 and Port-forward (— n/a: the other routes need none)", opts: vpnsOf(SEL.reach) },
];
const CLIENTS = [{ id: "desktop", label: "desktop" }, { id: "android", label: "android" }];
// FR155: why a toggle reads "— n/a" for the selection — the diagram's own text (meta.toggles[].naWhy = {toggle: {value: text}})
const naPick = (w) => { for (const dep in (w || {})) { const v = (w[dep] || {})[SEL[dep]]; if (typeof v === "string") return v;   // (nested like flow.js pickWhen)
  if (v && typeof v === "object") { const r = naPick(v); if (r) return r; } } return ""; };
const naText = (tid) => { const t = ((DIAG && DIAG.meta && DIAG.meta.toggles) || []).find((x) => x.id === tid); return naPick(t && t.naWhy); };
function readHash() {
  for (const k in SEL) SEL[k] = null;
  HIDE.client.clear();
  const parts = (location.hash || "").replace(/^#/, "").split(";").filter(Boolean);
  for (const p of parts) {
    const [k, v] = p.split("=");
    if (v == null) continue;
    if (k in SEL) SEL[k] = v;
    else if (k === "client") { const show = new Set(v.split(",").filter(Boolean)); for (const c of CLIENTS) if (!show.has(c.id)) HIDE.client.add(c.id); }
  }
  normalizeSel();
}
function writeHash() {
  const parts = [];
  for (const k of ["method", "net", "reach", "name", "scenario", "vpn"]) if (SEL[k] != null) parts.push(`${k}=${SEL[k]}`);   // the diagram's keys, in its order
  if (HIDE.client.size) parts.push(`client=${CLIENTS.filter((c) => !HIDE.client.has(c.id)).map((c) => c.id).join(",")}`);
  history.replaceState(null, "", parts.length ? "#" + parts.join(";") : location.pathname + location.search);
}
// The diagram view of the selection: the marked column (else the diagram's own default Install × Network) + reach/name/scenario/vpn
// (vpn only where that column's Install offers it — the VM views have none)
const viewLink = () => `${diagUrl()};${["method", "net", "reach", "name", "scenario", "vpn"].filter((k) => SEL[k] != null && (k !== "vpn" || !hlSetup() || vpnsFor(SEL.reach, hlSetup()).includes(SEL.vpn))).map((k) => `${k}=${SEL[k]}`).join(";")}`;
const chipCls = (o, on) => `nettab ${on ? "on" : ""} ${o.harness ? "harness" : ""} ${o.future ? "fut" : ""} ${o.greyed ? "greyed" : ""} ${o.offdiag ? "offdiag" : ""}`;
const chipTitle = (o, how) => (o.desc || o.label) + (o.harness ? " — greyed: harness-only, not a diagram option (its tests still run)" : o.future ? " — roadmap, not wired yet" : o.greyed ? " — greyed out: " + o.greyed : "") + how;
function buildToggles() {
  $("toggles").innerHTML = TOGGLES().map((t) =>
    `<span class="ctl" title="${esc(t.title)}"><label>${esc(t.label)}</label><span class="chips">` +
    (t.opts.length ? t.opts.map((o) => `<span class="${chipCls(o, SEL[t.id] === o.id)}" data-t="${t.id}" data-v="${esc(o.id)}" title="${esc(chipTitle(o, " · click to show this view"))}">${esc(o.label)}</span>`).join("")
      : `<span class="na" title="${esc(naText(t.id) || "the diagram offers no " + t.label + " for this reach")}">— n/a</span>`) +
    `</span></span>`).join("") +
    `<span class="ctl" title="which app the L3 flows drive — show/hide"><label>client</label><span class="chips">` +
    CLIENTS.map((c) => `<span class="nettab ${HIDE.client.has(c.id) ? "" : "on"}" data-c="${c.id}" title="${esc(c.label)} flows · click to show/hide">${esc(c.label)}</span>`).join("") + `</span></span>` +
    `<span class="ctl"><a class="dlink big" href="${esc(viewLink())}" target="_blank" title="open this view of the setup diagram (the marked column, else its default Install × Network)">▦ setup diagram</a></span>`;
  $("toggles").querySelectorAll(".nettab[data-t]").forEach((el) => {
    el.addEventListener("click", () => { SEL[el.dataset.t] = el.dataset.v; normalizeSel(); writeHash(); render(); });
  });
  $("toggles").querySelectorAll(".nettab[data-c]").forEach((el) => {
    el.addEventListener("click", () => { const h = HIDE.client, v = el.dataset.c; h.has(v) ? h.delete(v) : h.add(v); writeHash(); render(); });
  });
}
// The rows of the selected view: every reach row of that Reach (and Name, where the Reach has names) — for .onion that is
// the diagram's row plus the harness chutney row and the greyed-out Tor + https placeholders.
const selectedRows = () => ROWS().filter((r) => r.reach === SEL.reach && (!namesOf(SEL.reach).length || r.name === SEL.name));
// Scenario: a run that recorded no scenario is a first install — every valid run is from scratch (req 159). Dash files a run
// under a scenario only once it takes the catalog's scenario_arg; until then the other scenarios can't be recorded (req 187).
const scenarioOf = (r) => r.scenario || "first";
const scnWired = () => !!SM().scenario_arg;
const scnLabel = () => (((SM().scenarios || []).find((x) => x.id === SEL.scenario) || {}).label || SEL.scenario);
const scenarioBlock = () => (SEL.scenario && SEL.scenario !== "first" && !scnWired())
  ? `not wired into dash yet — a "${scnLabel()}" run can't be filed: dash takes no --scenario (every recorded run is a first install, req 159)` : "";
// VPN (req 191): how the visitor of a run — the app on the test computer — reached the box. dash checks and records it
// (catalog setup_map.vpn_arg = its flag); a run that recorded none went without a VPN.
const vpnOf = (r) => r.vpn || ((SM().vpns || [])[0] || {}).id || "off";
const vpnLabel = () => (((SM().vpns || []).find((x) => x.id === SEL.vpn) || {}).label || SEL.vpn);

// ── commit / config filters ──────────────────────────────────────────────────
const commitKey = (r) => `${r.repo} ${r.commit}`;
const configKey = (r) => (r.dirty ? (r.diff_hash || "dirty") : "clean");
const demoOn = () => $("f-demo").checked;
const scan = () => RECORDS.filter((r) => demoOn() || !r.demo);

function buildCommitOptions() {
  const sel = $("f-commit"), prev = sel.value, by = new Map();
  for (const r of scan()) { const k = commitKey(r); const c = by.get(k); if (!c || r.ts > c.ts) by.set(k, r); }
  const items = [...by.entries()].sort((a, b) => (a[1].ts < b[1].ts ? 1 : -1));
  sel.innerHTML = `<option value="*">● latest (all repos)</option>` +
    items.map(([k, r]) => `<option value="${esc(k)}">${esc(r.commit)} · ${esc(r.repo)} · ${esc(trunc(r.subject, 26))}</option>`).join("");
  if ([...sel.options].some((o) => o.value === prev)) sel.value = prev;
}
function buildConfigOptions() {
  const sel = $("f-config"), ck = $("f-commit").value, cfgs = new Map();
  for (const r of scan()) {
    if (ck !== "*" && commitKey(r) !== ck) continue;
    const k = configKey(r);
    if (!cfgs.has(k)) cfgs.set(k, k === "clean" ? "clean" : `dirty · ${k}${r.config_label ? " — " + r.config_label : ""}`);
  }
  const items = [...cfgs.entries()].sort((a, b) => (a[0] === "clean" ? -1 : b[0] === "clean" ? 1 : 0));
  sel.innerHTML = `<option value="*">any</option>` + items.map(([k, l]) => `<option value="${esc(k)}">${esc(l)}</option>`).join("");
}
function filtered() {
  const ck = $("f-commit").value, cfg = $("f-config").value;
  return RECORDS.filter((r) => {
    if (!demoOn() && r.demo) return false;
    if (ck !== "*" && commitKey(r) !== ck) return false;
    if (cfg !== "*" && configKey(r) !== cfg) return false;
    return true;
  });
}

// ── exact commands (every arg explicit; <PLACEHOLDERS> = your own values) ────
function cellCmd0(e, setupId, row) {
  const s = setupById(setupId);
  if (e.cmd_template) return e.cmd_template.split("{setup}").join(setupId).replace("{wifi}", s && s.target_wifi ? ((e.wifi_args_by_setup || {})[setupId] ?? (e.wifi_args || "")) : "");   // (usb-0c names itself: --on usb-0c --wifi …)
  if (e.level === "L1") return `./dash run ${e.id}`;
  if (e.level === "L2") return row && row.net ? `./dash run ${e.id} --net ${row.net}` : `./dash run ${e.id}`;
  if (e.level === "L3") {
    const reach = `--reach ${row.reach}${row.name ? " --name " + row.name : ""} --net ${row.net}`;
    const boxArgs = kindOf(s) === "box" ? " --ip <BOX_LAN_IP> --key <SSH_KEY>" : "";
    if (e.implemented === false)
      return `# not automated yet (${e.cmd}) — drive the ${e.client} app by hand, then log the result:\n` +
        `./dash report ${e.id} --status <pass|fail> --duration <seconds> --on ${setupId} ${reach}${boxArgs}`;
    if (!(row.l3_wired || []).includes(kindOf(s))) {
      if (kindOf(s) !== "box") return `# not wired: L3 over ${row.label} on the VM has no automated test yet (the VM is not reachable over a public route)`;
      return `# no automated L3 over ${row.label} yet — drive the app, then log the result:\n` +
        `./dash app --domain <HOST> --token <API_TOKEN> --apex\n` +
        `./dash report ${e.id} --status <pass|fail> --duration <seconds> --on ${setupId} ${reach} --ip <BOX_LAN_IP> --key <SSH_KEY>`;
    }
    let c = `./dash run ${e.id} --on ${setupId} ${reach}`;
    if (kindOf(s) === "box") c += SM().box_args || " --ip <BOX_LAN_IP> --key <SSH_KEY> --token <API_TOKEN>";
    return c;
  }
  return `./dash run ${e.id}`;
}
// + the scenario flag on every dash line, once dash takes one (catalog setup_map.scenario_arg; req 187); + the VPN flag on
// an L3 flow's dash lines where the diagram offers the VPN toggle for that cell (catalog setup_map.vpn_arg; req 191)
function cellCmd(e, setupId, row) {
  let c = cellCmd0(e, setupId, row);
  if (e && e.level === "L3" && row && SM().vpn_arg && SEL.vpn && vpnsFor(row.reach, setupId).includes(SEL.vpn))
    c = c.replace(/^(\.\/dash (run|report) .*)$/gm, `$1 ${SM().vpn_arg} ${SEL.vpn}`);
  return scnWired() && SEL.scenario ? c.replace(/^(\.\/dash (run|report) .*)$/gm, `$1 ${SM().scenario_arg} ${SEL.scenario}`) : c;
}

// ── render ───────────────────────────────────────────────────────────────────
function render() {
  $("demobanner").className = "demobanner" + (demoOn() ? " show" : "");
  buildToggles();
  renderAlign();
  const recs = filtered();
  const idx = new Map();
  for (const r of recs) { const k = r.id; if (!idx.has(k)) idx.set(k, []); idx.get(k).push(r); }
  for (const l of idx.values()) l.sort((a, b) => (a.ts < b.ts ? 1 : -1));
  const states = [];
  renderLevels();
  renderUnit(idx, states);
  renderL2(idx, states);
  renderAppMatrix(idx, states);
  renderSummary(states, recs);
  renderLegend();
  bindCells();
}

function renderAlign() {
  const el = $("alignbanner"); if (!el) return;
  if (!ALIGN || !ALIGN.length) { el.className = "alignbanner ok"; el.innerHTML = `✓ matrix axes = the <a href="${esc(diagUrl())}" target="_blank">setup diagram</a>'s toggles (Install × Network → setup columns, Reach × Name × Scenario × VPN → the row group shown)`; return; }
  el.className = "alignbanner bad";
  el.innerHTML = `⚠ the matrix no longer matches the <a href="${esc(diagUrl())}" target="_blank">setup diagram</a> — update catalog.json / networks.md / test_matrix.md (see <code>./dash setups --check</code>):<br>` + ALIGN.map(esc).join("<br>");
}

function renderLevels() {
  const L = CATALOG.levels;
  $("levels").innerHTML = `<div class="grouphead">what the levels mean</div><div class="levels">` +
    Object.keys(L).map((k) => `<span class="lv"><b>${k}</b> — ${esc(L[k])}</span>`).join("") + `</div>`;
}

function runsFor(idx, id, row, setup, env) {
  let l = idx.get(id) || [];
  if (row !== undefined) l = l.filter((r) => rowOf(r) === row);
  if (setup !== undefined) l = l.filter((r) => setupOf(r) === setup);
  if (env !== undefined) l = l.filter((r) => r.env === env);
  if (SEL.scenario) l = l.filter((r) => scenarioOf(r) === SEL.scenario);
  return l;
}
// One matrix cell: its <td> plus (when unfolded) the full-width detail row with the exact command + diagram view.
function cell(cid, runs, entry, cmd, diag, total, cls = "", span = 1) {
  return [`<td class="cell ${OPEN.has(cid) ? "open" : ""}${cls}" data-cell="${esc(cid)}"${span > 1 ? ` colspan="${span}"` : ""}>${cellHtml(runs, entry)}${recMarks(cid)}</td>`,
          detailRow(cid, runs, entry, total, cmd, diag)];
}

// ── req 222: the recordings (./dash record, req 219) in the cells they are of ─────────────────────────────────────────────
// An install recording is the real install line against a virtual server: it is OF the install cell of the setup its line is
// filed under (--on, else --wifi → usb-0d, else usb-0a — dash's own rule) and, with --reach, of that route's make-reachable cell;
// an app recording (the real app, driven by the project's own flows) is of the L3 desktop cells of its flows, under the reach its
// scenario names (show.when), in its server's column. Local only — a recording is of this computer.
function recLine(rec) {
  const c = rec.command || "";
  if (!/--to-usb/.test(c)) return null;
  const on = (c.match(/--on\s+(\S+)/) || [])[1];
  const setup = on ? (setupById(on) || {}).id || on : /--wifi\s/.test(c) ? "usb-0d" : "usb-0a";
  const reach = (c.match(/--reach\s+(\S+)/) || [])[1], name = (c.match(/--name\s+(\S+)/) || [])[1];
  return { setup, row: reach ? reach + (name ? "-" + name : "") : null };
}
function recsFor(cid) {
  const [test, setup, row, env] = cid.split("|");
  if (env !== "local" || !RECS.length) return [];
  const out = [];
  for (const rec of RECS) {
    const panes = rec.panes || [];
    if (!panes.length || !(rec.result || {}).ok) continue;
    if (rec.kind === "install") {
      const line = recLine(rec);
      if (!line || line.setup !== setup) continue;
      const host = panes.find((p) => p.key === "host") || panes[0];
      if (test === "install" || test.startsWith("install.")) out.push({ rec, pane: host, what: "the install line on a virtual server" });
      else if (line.row && test === "reach." + line.row && row === line.row) out.push({ rec, pane: host, what: "the route, at the end of the install line on a virtual server" });
    } else if (rec.kind === "app") {
      const m = test.match(/^L3\.([a-z]+)\.desktop$/);
      if (!m) continue;
      const flows = ((rec.command || "").match(/the flows: (.*)$/) || ["", ""])[1].split(/\s+/).filter(Boolean);
      if (!flows.includes(m[1])) continue;
      const w = ((rec.show || {}).when) || {}, want = (w.reach || [])[0] ? (w.reach || [])[0] + ((w.name || [])[0] ? "-" + (w.name || [])[0] : "") : null;
      if (!want || want !== row) continue;
      const srv = RECS.find((x) => x.kind === "install" && (rec.with || []).includes(x.id)), line = srv && recLine(srv);
      if (!line || line.setup !== setup) continue;
      out.push({ rec, pane: panes.find((p) => p.key === "app") || panes[0], what: "the app on the virtual server of " + (srv ? srv.id : "its recording") });
    }
  }
  return out;
}
const recUrl = (rec, file) => "media/recordings/" + file;
function recMarks(cid) {
  return recsFor(cid).map(({ rec, pane, what }) =>
    ` <span class="climark recmark" data-gif="${esc(recUrl(rec, pane.gif))}" data-cap="${esc(`${rec.title} · recorded ${fmtWhen(rec.recorded)} · ${what}` + (pane.speedup > 1 ? ` · this preview: ${Math.round(pane.speedup)}× faster` : ""))}" title="a recording of this cell's line, made by ./dash record (${esc(rec.id)}) — hover: the preview · click the cell: the player">🎞</span>`).join("");
}
function recDetails(cid) {
  const list = recsFor(cid);
  if (!list.length) return "";
  return `<div class="recs"><div class="runlabel">recorded by <code>./dash record</code> — the real line against a virtual server with made-up values (req 219); not a run of this cell:</div>` +
    list.map(({ rec, pane, what }) => `<div class="recline"><a class="cligif" href="recordings.html#rec=${esc(rec.id)}" target="_blank" title="open the player"><img loading="lazy" src="${esc(recUrl(rec, pane.gif))}" alt="${esc(rec.title)}"></a>` +
      `<div class="clilinks">🎞 <a href="recordings.html#rec=${esc(rec.id)}" target="_blank">${esc(rec.title)}</a> · ${esc(what)} · recorded ${esc(fmtWhen(rec.recorded))} · ${esc(pane.label)}${pane.speedup > 1 ? ` (preview ${Math.round(pane.speedup)}× faster, ${fmtDur(pane.seconds)} in all)` : ""}</div></div>`).join("") + `</div>`;
}

function renderUnit(idx, states) {
  const rows = CATALOG.tests.filter((t) => t.level === "L1");
  const body = rows.map((t) => {
    let details = "";
    let tds = `<td class="rowname" title="${esc(t.desc + runTip(t))}"><span class="lvl">L1 · </span>${esc(t.name)}</td>`;
    for (const env of ENVS) {
      const runs = runsFor(idx, t.id, undefined, undefined, env);
      states.push(runs.length ? runs[0].status : "norun");
      const cid = `${t.id}|-|-|${env}`;
      const [td, det] = cell(cid, runs, t, cellCmd(t), "", 3);
      tds += td; details += det;
    }
    return `<tr>${tds}</tr>` + details;
  }).join("");
  $("unit").innerHTML = `<div class="grouphead">unit (L1) <small>— fast, no setup / reach / network; runs both locally and on CI</small></div>` +
    `<table style="min-width:360px"><thead><tr><th class="rowname">test</th><th class="env">local</th><th class="env">ci</th></tr></thead><tbody>${body}</tbody></table>`;
}

function renderL2(idx, states) {
  const tests = CATALOG.tests.filter((t) => t.level === "L2");
  // its rows are the harness's own (the test-vm's onion / local https) — not the Reach selected above
  const rows = [...new Set(tests.flatMap((t) => t.reach_rows || []))].map(rowById).filter(Boolean);
  if (!rows.length) { $("l2").innerHTML = `<div class="grouphead">backend integration (L2)</div><div class="empty">The catalog's L2 tests name no reach rows.</div>`; return; }
  const total = 1 + rows.length * 2;
  // no ▦ here: L2 runs in the harness test-vm, which is not a view of the setup diagram
  const h1 = rows.map((r) => `<th class="net" colspan="2" title="${esc(r.desc)}">${esc(r.label)}</th>`).join("");
  const h2 = rows.map(() => `<th class="env">local</th><th class="env">ci</th>`).join("");
  const body = tests.map((t) => {
    let tds = `<td class="rowname" title="${esc(t.desc + runTip(t))}"><span class="lvl">L2 · </span>${esc(t.name)}</td>`;
    let details = "";
    if (!(t.reach_rows || []).length) {   // a row with no net of its own (L2.server, req 207): one cell per env across the nets
      for (const env of ENVS) {
        const runs = runsFor(idx, t.id, undefined, undefined, env);
        states.push(runs.length ? runs[0].status : "norun");
        const cid = `${t.id}|test-vm|-|${env}`;
        const [td, det] = cell(cid, runs, t, cellCmd(t, "test-vm"), "", total, "", rows.length);
        tds += td; details += det;
      }
      return `<tr>${tds}</tr>` + details;
    }
    for (const r of rows) {
      for (const env of ENVS) {
        const runs = runsFor(idx, t.id, r.id, undefined, env);
        states.push(runs.length ? runs[0].status : "norun");
        const cid = `${t.id}|test-vm|${r.id}|${env}`;
        const [td, det] = cell(cid, runs, t, cellCmd(t, "test-vm", r), cellDiagram("test-vm", r), total);
        tds += td; details += det;
      }
    }
    return `<tr>${tds}</tr>` + details;
  }).join("");
  $("l2").innerHTML = `<div class="grouphead">backend integration (L2) <small>— a throwaway NixOS backend test-VM (harness setup <code>test-vm</code>, not a diagram view); runs locally AND on CI. tor = the onion route, https = local https inside the VM; its rows are the harness's own, whatever Reach is picked above</small></div>` +
    `<table><thead><tr><th class="rowname" rowspan="2">test</th>${h1}</tr><tr>${h2}</tr></thead><tbody>${body}</tbody></table>`;
}

function renderAppMatrix(idx, states) {
  const setups = SETUPS();                      // every Install × Network view, always (req 186)
  const rows = selectedRows();                  // the tests of the selected Reach × Name × Scenario view (req 185)
  const hl = hlSetup(), hc = (x) => (x.id === hl ? " hlc" : "");   // the marked column
  const block = scenarioBlock();                // "" or why this scenario's cells can't be filed yet (req 187)
  const total = 1 + setups.length * 2;
  const methods = SM().methods.filter((m) => setups.some((s) => s.method === m.id));
  const h1 = `<tr><th class="rowname" rowspan="3">setup →<br>reach ↓ · test</th>` + methods.map((m) => {
    const n = setups.filter((s) => s.method === m.id).length;
    return `<th class="method" colspan="${n * 2}" title="${esc(m.desc)}">${esc(m.label)} ${dLink(`${diagUrl()};method=${m.id}`)}<small>install: ${esc(m.install || "")}</small></th>`;
  }).join("") + `</tr>`;
  const h2 = `<tr>` + setups.map((s) => `<th class="net pick${s.id === hl ? " hl" : ""}" colspan="2" data-setup="${esc(s.id)}" title="${esc(s.desc + (s.aliases && s.aliases.length ? "  (old id: " + s.aliases.join(", ") + ")" : "") + "\n\nclick: mark this column as the diagram view you are looking at (the toolbar's ▦ opens it); ▦ here opens its Install × Network view")}">` +
    `${s.id === hl ? `<span class="hlmark" title="the diagram view you came from (method/net in the URL)">◧</span> ` : ""}${esc(s.net ? labelOf(SM().nets, s.net) : "on this computer")}<br><code>${esc(s.id)}</code> ${dLink(s.diagram)}</th>`).join("") + `</tr>`;
  const h3 = `<tr>` + setups.map(() => `<th class="env">local</th><th class="env">ci</th>`).join("") + `</tr>`;

  const installRow = () => {
    let tds = `<td class="rowname" title="install the backend on this setup (wipe + NixOS), network- and reach-independent">install <span class="lvl">· time</span></td>`;
    let details = "";
    for (const s of setups) {
      const fam = SM().methods.find((m) => m.id === s.method) || {};
      const inst = (CATALOG.installs || []).find((i) => i.id === fam.install) || { id: fam.install || "install." + s.id, level: "install", cmd: "@manual" };
      for (const env of ENVS) {
        if (env === "ci") { tds += npCell("installs can't run on CI (need real VirtualBox / hardware)", hc(s)); continue; }
        if (block) { states.push("todo"); tds += niCell(block, hc(s)); continue; }
        const ids = [...new Set([`install.${s.id}`, inst.id, ...(s.aliases || []).map((a) => "install." + a)])];
        const seenRun = new Set();
        const runs = ids.flatMap((k) => idx.get(k) || [])
          .filter((r) => setupOf(r) === s.id && r.env === env && (!SEL.scenario || scenarioOf(r) === SEL.scenario) && !seenRun.has(r.run_id) && seenRun.add(r.run_id))
          .sort((a, b) => (a.ts < b.ts ? 1 : -1));
        states.push(runs.length ? runs[0].status : "norun");
        const cid = `install|${s.id}|-|${env}`;
        const [td, det] = cell(cid, runs, inst, cellCmd(inst, s.id), cellDiagram(s.id), total, hc(s));
        tds += td; details += det;
      }
    }
    return `<tr>${tds}</tr>` + details;
  };

  const applyRow = (row) => {
    const ent = (CATALOG.reaches || []).find((e) => e.reach_row === row.id);
    if (!ent) return "";
    let tds = `<td class="rowname" title="${esc(ent.desc + runTip(ent))}">make reachable <span class="lvl">· ${esc(ent.id)}</span></td>`;
    let details = "";
    for (const s of setups) {
      for (const env of ENVS) {
        if (env === "ci") { tds += npCell("a reach apply configures a real box over SSH — can't run on CI", hc(s)); continue; }
        if (kindOf(s) === "vm") {
          tds += row.reach === "onion" ? npCell("the VM's .onion is created by install.vm itself (always on)", hc(s))
            : niCell("not wired for the VM: tools/add-cloudflare.sh drives an installed BOX over SSH", hc(s));
          continue;
        }
        if (block) { states.push("todo"); tds += niCell(block, hc(s)); continue; }
        const runs = runsFor(idx, ent.id, undefined, s.id, env);
        states.push(runs.length ? runs[0].status : "norun");
        const cid = `${ent.id}|${s.id}|${row.id}|${env}`;
        const [td, det] = cell(cid, runs, ent, cellCmd(ent, s.id), cellDiagram(s.id, row), total, hc(s));
        tds += td; details += det;
      }
    }
    return `<tr>${tds}</tr>` + details;
  };

  const flowRows = (row, client) => CATALOG.tests.filter((t) => t.level === "L3" && t.client === client).map((t) => {
    let tds = `<td class="rowname" title="${esc(t.desc + runTip(t))}">${esc(t.name)} <span class="lvl">· ${esc(client)}</span></td>`;
    let details = "";
    for (const s of setups) {
      for (const env of ENVS) {
        if (row.setups && !row.setups.includes(s.id)) { tds += npCell(`harness-only on ${row.setups.join(" / ")}: ${row.desc}`, hc(s)); continue; }
        if (!(t.networks || []).includes(row.net)) { tds += npCell(`the ${client} flows don't run over ${row.net}`, hc(s)); continue; }
        if (env === "ci") { tds += npCell("app tests can't run on CI — need VirtualBox / real hardware / Tor", hc(s)); continue; }
        if (block) { states.push("todo"); tds += niCell(block, hc(s)); continue; }
        const vp = SEL.vpn && vpnsFor(row.reach, s.id).includes(SEL.vpn);   // req 191: this cell has the VPN axis → only the runs whose visitor came that way
        const runs = runsFor(idx, t.id, row.id, s.id, env).filter((r) => !vp || vpnOf(r) === SEL.vpn);
        const wired = (row.l3_wired || []).includes(kindOf(s));
        states.push(runs.length ? runs[0].status : (t.implemented === false || !wired ? "todo" : "norun"));
        const cid = `${t.id}|${s.id}|${row.id}|${env}`;
        if (!runs.length && t.implemented !== false && !wired) { tds += niCell(`not wired into dash yet — ${row.desc}`, hc(s)); continue; }
        const [td, det] = cell(cid, runs, t, cellCmd(t, s.id, row), cellDiagram(s.id, row), total, hc(s));
        tds += td; details += det;
      }
    }
    return `<tr>${tds}</tr>` + details;
  }).join("");

  let body = `<tr class="group"><td colspan="${total}">install — per setup (network- &amp; reach-independent)</td></tr>` + installRow();
  for (const row of rows) {
    const folded = FOLD.has(row.id);
    const gr = row.greyed ? " greyed" : "";
    const scn = (SEL.scenario && scenariosOf(row.reach).length ? ` · scenario: ${esc(scnLabel())}${block ? " — not recordable yet (dash takes no --scenario)" : ""}` : "")
      + (SEL.vpn && vpnsOf(row.reach).length ? ` · vpn: ${esc(vpnLabel())} (the app flows' visitor${SM().vpn_arg ? ": " + esc(SM().vpn_arg + " " + SEL.vpn) : ""})` : "");
    body += `<tr class="group reachgrp${gr}" data-fold="${esc(row.id)}"><td colspan="${total}" title="${esc(row.desc + (row.greyed ? "\n\ngreyed out: " + row.greyed : "") + (block ? "\n\n" + block : ""))}"><span class="caret">${folded ? "▸" : "▾"}</span> ` +
      `reach: ${esc(row.label)} ${dLink(rowDiagram(row), row.harness ? "nearest diagram view (this row is harness-only)" : "open this Reach view of the setup diagram")}` +
      `<small> — ${row.future ? "roadmap, no flags yet" : row.greyed ? esc(row.greyed) : esc("--reach " + row.reach + (row.name ? " --name " + row.name : "") + " --net " + row.net)}${scn}</small></td></tr>`;
    if (folded) continue;
    if (row.future || row.greyed) {
      const why = row.future ? "roadmap transport — not wired yet" : `greyed out — ${row.greyed}`;
      body += `<tr class="${gr.trim()}"><td class="rowname">${row.future ? "roadmap transport" : "greyed out"}</td>${setups.map((x) => npCell(why, hc(x)) + npCell(why, hc(x))).join("")}</tr>`;
      continue;
    }
    body += applyRow(row);
    for (const client of ["desktop", "android"]) if (!HIDE.client.has(client)) body += flowRows(row, client);
  }
  const head = `<div class="grouphead">setups × reach — install · make reachable · app flows (L3) <small>— columns = the setup diagram's Install × Network views (all of them; ◧ = the one you came from), rows = the tests of the Reach × Name × Scenario × VPN view picked above (▦ opens that view). N/A = not meant to run here (hover for why), ○ = valid but not automated yet. Click a cell for its exact command, runs, logs &amp; video.</small></div>`;
  if (!rows.length) { $("appmatrix").innerHTML = head + `<div class="empty">No matrix row for reach <b>${esc(SEL.reach)}</b> — pick another reach above.</div>`; return; }
  $("appmatrix").innerHTML = head + `<table class="mtx"><thead>${h1}${h2}${h3}</thead><tbody>${body}</tbody></table>`;
  $("appmatrix").querySelectorAll("tr.reachgrp").forEach((tr) => tr.addEventListener("click", (ev) => {
    if (ev.target.closest("a")) return;
    const id = tr.dataset.fold; FOLD.has(id) ? FOLD.delete(id) : FOLD.add(id); render();
  }));
  // click a setup header: mark that column as the diagram view (method/net in the URL; the toolbar's ▦ follows), again = unmark
  $("appmatrix").querySelectorAll("th.pick[data-setup]").forEach((th) => th.addEventListener("click", (ev) => {
    if (ev.target.closest("a")) return;
    const x = setupById(th.dataset.setup);
    if (!x) return;
    if (hlSetup() === x.id) { SEL.method = SEL.net = null; } else { SEL.method = x.method; SEL.net = x.net || null; }
    writeHash(); render();
  }));
}

// ── cells & details ─────────────────────────────────────────────────────────
const showAllRuns = () => { const el = $("f-allruns"); return el ? el.checked : false; };
function runTip(t) { return t && t.run ? "\n\n▶ how to run (edit the <PLACEHOLDERS>):\n" + t.run : ""; }
function cellHtml(runs, entry) {
  if (runs.length) {
    // Default: only the most recent run per cell (compact). "all runs" stacks the full history.
    // Either way, clicking the cell unfolds every run's details below.
    const shown = showAllRuns() ? runs : runs.slice(0, 1);
    const more = (!showAllRuns() && runs.length > 1)
      ? `<span class="more" title="+${runs.length - 1} older run(s) — tick “all runs” up top, or click the cell for full history">+${runs.length - 1}</span>`
      : "";
    return shown.map(runChip).join("") + more;
  }
  if (entry && entry.implemented === false)
    return `<span class="ni" title="not implemented — no automated test is written for this flow yet">○</span>`;
  return `<span class="norun" title="not run — this test exists and the combination is valid, but no run is recorded for the selected commit / config / env. Click for the exact command.">·</span>`;
}
function runChip(r) {
  const st = r.status || "skip";
  const vid = r.artifacts && r.artifacts.video ? ` <span class="vidmark" title="screen recording">▶</span>` : "";
  // req 221: the run's own screen (its terminal, as it went by) — the small moving preview on hover, the whole thing in the cell's details
  const cli = r.artifacts && r.artifacts.cli_gif && !IS_PAGES
    ? ` <span class="climark" data-gif="${esc(r.artifacts.cli_gif)}" data-cast="${esc(r.artifacts.cli_cast || "")}" data-speedup="${esc(String(r.artifacts.cli_speedup || 1))}" data-cap="${esc(cliCaption(r))}" title="this run's screen, recorded (hover: the preview · click the cell: the video)">⌨</span>` : "";
  const when = fmtWhen(r.ts);
  const where = `${r.repo || ""}@${r.commit || ""}${r.dirty ? ` (dirty ${r.diff_hash})` : ""}`;
  const cfg = r.config_label ? ` · cfg: ${r.config_label}` : "";
  const forced = r.forced ? ` · FORCED past: ${(r.forced_reasons || []).join(", ")}` : "";
  const title = `${st} · ${fmtDur(r.duration_s)} · ${when} · ${where}${cfg}${forced}${r.error ? ` · ${r.error}` : ""}`;
  return `<span class="run st-${st} ${r.demo ? "demo" : ""} ${r.forced ? "forced" : ""}" title="${esc(title)}">` +
    `<span class="g">${GLYPH[st] || "⚪"}</span>${r.forced ? `<span class="fq" title="forced past a gate with --allow-dirty">!</span>` : ""}<span class="d">${st === "skip" ? "—" : fmtDur(r.duration_s)}</span>${vid}${cli}</span>`;
}
// req 221: what the preview of a run's screen says under itself
function cliCaption(r) {
  const a = r.artifacts || {};
  const sp = a.cli_speedup > 1 ? ` · this preview: ${Math.round(a.cli_speedup)}× faster, ${fmtDur(a.cli_seconds)} in all` : "";
  return `${r.id} · ${r.status} · ${fmtWhen(r.ts)}${sp}`;
}
// the preview of a run's screen follows the pointer over its ⌨ mark (one popup for the page, as the diagram's rec_flow.js has) — FR193: the
// run's terminal drawn as TEXT from its cast (cast_view.js: sharp at any size), as fast as the GIF; the GIF only where there is no cast
let cliPop = null, cliTerm = null;
const cliHide = () => { if (cliPop) cliPop.hidden = true; if (cliTerm) cliTerm.pause(); };
document.addEventListener("pointermove", (ev) => {
  const t = ev.target && ev.target.closest ? ev.target.closest(".climark") : null;
  if (!t) { cliHide(); return; }
  if (!cliPop) {
    cliPop = document.createElement("div"); cliPop.id = "clipop"; cliPop.hidden = true;
    cliPop.appendChild(document.createElement("img"));
    cliPop.appendChild(document.createElement("div")).className = "cp-term";
    cliPop.appendChild(document.createElement("div")).className = "cp-cap";
    document.body.appendChild(cliPop);
  }
  const gif = t.getAttribute("data-gif"), cast = t.getAttribute("data-cast"), img = cliPop.querySelector("img"), box = cliPop.querySelector(".cp-term");
  if (cliPop.getAttribute("data-gif") !== gif) {
    cliPop.setAttribute("data-gif", gif);
    if (cliTerm) { cliTerm.stop(); cliTerm = null; }
    const text = !!(cast && window.SPCast);
    img.hidden = text; box.hidden = !text; cliPop.classList.toggle("cp-text", text);
    if (text) { img.removeAttribute("src"); cliTerm = window.SPCast.mount(box, cast, { speedup: +t.getAttribute("data-speedup") || 1, maxHeight: () => innerHeight - 90 }); }
    else img.src = gif;
    cliPop.querySelector(".cp-cap").textContent = t.getAttribute("data-cap") + "  ·  click the cell: the video, the text";
  }
  if (cliTerm) cliTerm.play();
  cliPop.hidden = false;
  const bw = cliPop.offsetWidth || 500, bh = cliPop.offsetHeight || 340, m = 14;
  let px = ev.clientX + 18, py = ev.clientY + 18;
  if (px + bw + m > innerWidth) px = ev.clientX - bw - 18;
  if (py + bh + m > innerHeight) py = ev.clientY - bh - 18;
  cliPop.style.left = Math.max(m, px) + "px"; cliPop.style.top = Math.max(m, py) + "px";
}, true);
document.addEventListener("pointerleave", cliHide, true);
function detailRow(cid, runs, entry, total, cmd, diag) {
  if (!OPEN.has(cid)) return "";
  const inner = runs.length ? runs.map(runDetail).join("")
    : `<div class="meta">No runs for this cell.${entry && entry.cmd === "@todo" ? " The automated test isn't written yet." : ""}</div>`;
  const runBlock = cmd
    ? `<div class="runlabel">run this cell — copy &amp; fill the <code>&lt;PLACEHOLDERS&gt;</code>:</div><pre class="runcmd">${esc(cmd)}</pre>`
    : (entry && entry.run ? `<div class="runlabel">how to run this test — copy &amp; edit the <code>&lt;PLACEHOLDERS&gt;</code>:</div><pre class="runcmd">${esc(entry.run)}</pre>` : "");
  const dl = diag ? `<div class="meta">▦ <a href="${esc(diag)}" target="_blank">this cell's view in the setup diagram</a> <code>${esc(diag.replace(/^.*#/, "#"))}</code></div>` : "";
  return `<tr class="details"><td colspan="${total || 3}"><div class="detail"><div class="head">${esc(cid.replace(/\|/g, "  ·  "))}</div>${dl}${runBlock}${inner}${recDetails(cid)}</div></td></tr>`;
}
// Human, EXPLICIT network provenance — states the network by NAME and explains the port,
// so nobody has to know "9050 = Tor / 9009 = chutney". Data comes from the recorded
// dial_domain/socks_port (parsed from the app's own launch command), not from guessing.
const NET_INFO = {
  tor:     { label: "Tor",     blurb: "the real, public Tor network" },
  chutney: { label: "chutney", blurb: "a private, self-contained Tor test-network — NOT the real Tor" },
  https:   { label: "HTTPS",   blurb: "a direct clearnet connection secured with TLS" },
};
function provenanceHtml(r) {
  if (!r.dial_domain) return "";
  const info = NET_INFO[r.transport] || { label: r.transport, blurb: "" };
  const isOnion = /\.onion$/.test(r.dial_domain) || r.transport === "tor" || r.transport === "chutney";
  let how;
  if (isOnion) {
    // Only cite a port when we actually recorded it — never fabricate 9050/9009.
    how = `through the <b>${esc(info.label)}</b> network's proxy` +
          (r.socks_port ? ` (SOCKS port ${esc(r.socks_port)})` : ``);
  } else {
    how = `directly over TLS (no onion, no proxy)`;
  }
  return `<div class="prov"><span class="provhead">🔌 Connected over ${esc(info.label)}</span>` +
    `<span class="provbody"> — ${esc(info.blurb)}. The app reached the backend at ` +
    `<code>${esc(r.dial_domain)}</code> ${how}.</span></div>`;
}
// req 191: the run's VPN level — the diagram's VPN toggle — as dash checked it (the Mullvad app on the test computer, the box's tunnel,
// that computer's IPv6 way out); never an address
function vpnHtml(r) {
  const ev = r.vpn_evidence; if (!r.vpn || !ev) return "";
  const what = { off: "no VPN", v6: "IPv6 through a VPN", pf: "a public IPv4 of the box's own through a VPN tunnel", v6pf: "a public IPv4 + IPv6 of the box's own through a tunnel" }[r.vpn] || esc(labelOf(SM().vpns, r.vpn));
  return `<div class="prov"><span class="provhead">🧭 VPN level: ${esc(r.vpn)}</span><span class="provbody"> — ${what}` +
    ` (${ev.derived ? "derived: " : "as --vpn said; "}the Mullvad app on the test computer said <code>${esc(ev.mullvad || "?")}</code>${ev.relay ? ", " + esc(ev.relay) : ""}` +
    `${ev.box_tunnel != null ? "; a WireGuard tunnel on the box: <code>" + esc(String(ev.box_tunnel)) + "</code>" : ""}).` +
    `${ev.client_ipv6 ? " IPv6 from that computer to the box: <code>" + esc(ev.client_ipv6) + "</code>." : ""}</span></div>`;
}
function runDetail(r) {
  const media = (label, p) => !p ? "" : (IS_PAGES ? `<span class="local">${label} (local only)</span>` : `<a href="${esc(p)}" target="_blank">${label}</a>`);
  const a = r.artifacts || {};
  let arts = "";
  if (r.level === "L3" || a.client_log || a.server_log || a.video || (a.screenshots && a.screenshots.length) || a.cli_cast || a.cli_note) {
    const vid = a.video ? (IS_PAGES ? `<span class="video">▶ video — run locally to view</span>` : `<a class="video" href="${esc(a.video)}" target="_blank">▶ play recording</a>`)
      : (r.records_video ? `<span class="local">▶ video pending</span>` : "");
    arts = `<div class="arts">${media("client CLI log", a.client_log)}${media("server log", a.server_log)}${vid}</div>`;
    const shots = a.screenshots || [];
    // req 221: the run's own screen, as it went by — the preview (moving), the video at the run's own speed, the recording as text
    if (a.cli_cast || a.cli_note) {
      const sp = a.cli_speedup > 1 ? ` (${Math.round(a.cli_speedup)}× faster; ${fmtDur(a.cli_seconds)} at its own speed)` : "";
      arts += IS_PAGES
        ? `<div class="cli"><span class="local">⌨ the run's screen, recorded — run locally to view</span></div>`
        : `<div class="cli">` + (a.cli_gif ? `<a class="cligif" href="${esc(a.cli_mp4 || a.cli_gif)}" target="_blank" title="the video, at the run's own speed"><img loading="lazy" src="${esc(a.cli_gif)}" alt="the run's screen"></a>` : "")
          + `<div class="clilinks">⌨ the run's screen${sp}: ${a.cli_mp4 ? `<a href="${esc(a.cli_mp4)}" target="_blank">▶ play the video</a> · ` : ""}${a.cli_cast ? `<a href="${esc(a.cli_cast)}" target="_blank">the recording as text (asciicast)</a>` : ""}${a.cli_note ? ` · <span class="local">${esc(a.cli_note)}</span>` : ""}</div></div>`;
    }
    if (shots.length) {
      arts += IS_PAGES
        ? `<div class="shots"><span class="local">📷 ${shots.length} step screenshot(s) — run locally to view</span></div>`
        : `<div class="shots">` + shots.map((p) => {
            const step = (p.split("/").pop() || "").replace(/\.png$/, "").replace(/^\d+-/, "");
            return `<a class="shot" href="${esc(p)}" target="_blank" title="${esc(step)}"><img loading="lazy" src="${esc(p)}" alt="${esc(step)}"><span>${esc(step)}</span></a>`;
          }).join("") + `</div>`;
    }
  }
  const setup = setupOf(r), row = rowOf(r);
  return `<div class="runline"><span class="head">${GLYPH[r.status] || "⚪"} ${esc(r.status)}${r.duration_s ? " · " + fmtDur(r.duration_s) : ""}</span> ` +
    `<span class="meta">· ${esc(fmtWhen(r.ts))} · ${esc(r.env)} · ${esc(r.repo)}@${esc(r.commit)}${r.dirty ? " (dirty " + esc(r.diff_hash) + ")" : ""}` +
    `${r.config_label ? " · " + esc(r.config_label) : ""}${setup && setup !== "-" ? " · " + esc(setup) + (setup !== r.method ? " (recorded as " + esc(r.method) + ")" : "") : ""}` +
    `${row ? " · " + esc(row) : ""}${r.transport && r.transport !== "-" ? " · " + esc(r.transport) : ""}${r.vpn ? " · vpn: " + esc(r.vpn) : ""}</span>` +
    (r.forced ? `<div class="err">FORCED past: ${esc((r.forced_reasons || []).join(", "))} (--allow-dirty) — not a clean pass</div>` : "") +
    provenanceHtml(r) + vpnHtml(r) +
    // req 190: the dash command this run was started with, every derived value written out (repeat it anywhere from this line)
    (r.cmd_full ? `<div class="runlabel">ran as — every value written out:</div><pre class="runcmd">${esc(r.cmd_full)}</pre>` : "") +
    (r.found && Object.keys(r.found).length ? `<div class="meta">found on the LAN during the run: <code>${esc(Object.entries(r.found).map(([k, v]) => k + "=" + v).join(" "))}</code></div>` : "") +
    (r.error ? `<div class="err">${esc(r.error)}</div>` : "") + arts +
    (r.demo ? `<div class="demoflag">— illustrative DEMO record —</div>` : "") + `</div>`;
}

function renderSummary(states, recs) {
  const c = { pass: 0, slow: 0, fail: 0, todo: 0, norun: 0, skip: 0 };
  for (const s of states) c[s] = (c[s] || 0) + 1;
  const done = c.pass + c.slow + c.fail, pct = done ? Math.round((c.pass / done) * 100) : 0;
  const slow = recs.filter((r) => r.duration_s > 0).sort((a, b) => b.duration_s - a.duration_s)[0];
  $("summary").innerHTML =
    `<span><b>${pct}%</b> of run cells pass</span>` +
    `<span class="k-pass">🟢 ${c.pass}</span><span class="k-slow">🟠 ${c.slow}</span><span class="k-fail">🔴 ${c.fail}</span>` +
    `<span class="k-skip">○ ${c.todo} not automated yet · · ${c.norun} not run</span>` +
    `<span>· ${recs.length} runs recorded</span>` +
    (slow ? `<span>· slowest <b>${esc(slow.name)}</b> ${fmtDur(slow.duration_s)}</span>` : "");
}
function renderLegend() {
  $("legend").innerHTML =
    `<b>Axes = the <a href="${esc(diagUrl())}" target="_blank">setup diagram</a>:</b> a column is a <b>setup</b> (<code>--on</code>) = one Install × Network view (<code>cable-0a</code> … <code>usb-0c</code>, <code>vm</code>) — every view is a column, always; the rows are the tests of <b>one</b> Reach × Name × Scenario view, picked in the toolbar with the diagram's own toggles, one at a time like the diagram (a <b>reach</b> = <code>--reach</code> [<code>--name</code>], plus the transport the app speaks, <code>--net</code>). The URL is the diagram's (<code>#method=…;net=…;reach=…;name=…;scenario=…</code>): <code>method</code>/<code>net</code> mark the column you came from (<b>◧</b>; click a column header to move it), they never hide columns. <b>▦</b> opens the matching diagram view. Harness-only rows (chutney, local https) and the <code>test-vm</code> exist only in the test harness, not in the diagram; the one Reach option the diagram doesn't have, <span class="nettab offdiag">local https</span>, is greyed but its tests run (the only https test without a box). <span class="greyed">Greyed-out rows</span> (Tor + https, chutney + https, under .onion) are kept for reference but can't run: no diagram view, no test (hover for why).<br>` +
    `<b>Scenario</b> (First install · Reinstall · Restore a backup — where the diagram tells that story): a run that recorded no scenario is a <b>first install</b>, every valid run being from scratch (req 159), so today's runs sit under First install; Reinstall / Restore cells read <b>○ not wired</b> until <code>dash</code> takes a <code>--scenario</code> (req 187).<br>` +
    `<b>VPN</b> (No VPN · Yes, IPv6 · Yes, port forwarding · Yes, IPv6 + port forwarding — where the diagram offers it: Direct IPv6 and Port-forward, the box setups): what a VPN gives the setup — IPv6 where it is missing (the visitor's phone through Mullvad, the box through a tunnel that lets IPv6 in), a public IPv4 of the box's own through a tunnel (inbound 443 itself), or both. <code>dash</code> checks a run's level before the app runs (<code>--vpn off|v6|pf|v6pf</code>: the Mullvad app on the test computer, that computer's IPv6 way out, a WireGuard tunnel on the box; left out, off|v6 is derived and printed) and records it, so the app-flow cells show the runs of the chosen level only; install and make-reachable rows are the same for every level (no dash step sets a tunnel up yet). A run that recorded none went without a VPN (req 191).<br>` +
    `<b>🟢 pass</b> · <b>🟠 slow</b> · <b>🔴 fail</b> — each shows its duration; <b>!</b> = forced past a gate with <code>--allow-dirty</code> (not a clean pass); <b>hover a run</b> for when · commit · dirty-config, or <b>click</b> to unfold the exact command, error, logs &amp; video. Multiple runs stack newest-first.<br>` +
    `<b>○ not automated yet</b> — a valid combination with no automated test (not written, or not wired into dash for that backend). &nbsp; <b>· not run</b> — test exists &amp; the combo is valid, but no run recorded for this commit/config/env. &nbsp; <b>N/A</b> — this combo isn't meant to run (hover for why: CI can't drive the app/install; harness-only rows are VM-only; greyed-out rows).<br>` +
    `By default each cell shows only its <b>most recent</b> run (older ones as <b>+N</b>); tick <b>all runs</b> up top to stack the full history. Pick a <b>commit</b> then a <b>config</b> to compare clean vs dirty. Videos/logs are local-only (<code>./dash serve</code>); on Pages they're placeholders.`;
}
function bindCells() {
  document.querySelectorAll(".cell[data-cell]").forEach((el) =>
    el.addEventListener("click", (ev) => { if (ev.target.closest("a")) return; const id = el.dataset.cell; OPEN.has(id) ? OPEN.delete(id) : OPEN.add(id); render(); }));
}

// ── utils ────────────────────────────────────────────────────────────────
// "not applicable" — this combination isn't meant to run (CI limits / harness-only row / future transport).
// Shown as a muted "N/A" (NOT a red 🔴, which is reserved for tests that actually ran and failed).
const npCell = (reason, cls = "") => `<td class="cell np${cls}" title="not applicable — ${esc(reason)}">N/A</td>`;
// "not automated yet" — a valid combination (a real diagram view) that no automated test covers yet.
const niCell = (reason, cls = "") => `<td class="cell np ni${cls}" title="○ ${esc(reason)}">○</td>`;
function fmtDur(s) {
  s = Number(s) || 0;
  if (s < 10) return s.toFixed(1) + "s";
  if (s < 90) return Math.round(s) + "s";
  const m = Math.floor(s / 60), sec = Math.round(s % 60);
  return `${m}m${String(sec).padStart(2, "0")}s`;
}
// Records store UTC (ISO + 'Z'); render in the viewer's LOCAL timezone plus a relative "ago", so a
// run made 15 min ago doesn't read as 2h old just because the viewer is in UTC+2.
function relTime(secs) {
  const s = Math.max(0, Math.round(secs));
  if (s < 60) return `${s}s ago`;
  const m = Math.round(s / 60); if (m < 60) return `${m}m ago`;
  const h = Math.floor(m / 60), mm = m % 60; if (h < 24) return `${h}h${mm ? ` ${mm}m` : ""} ago`;
  const days = Math.round(h / 24); return `${days}d ago`;
}
function fmtWhen(ts) {
  if (!ts) return "";
  const d = new Date(ts);
  if (isNaN(d.getTime())) return ts;
  const local = d.toLocaleString(undefined, { year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit" });
  return `${local} (${relTime((Date.now() - d.getTime()) / 1000)})`;
}
function esc(s) { return String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c])); }
function trunc(s, n) { s = String(s || ""); return s.length > n ? s.slice(0, n - 1) + "…" : s; }

boot();
