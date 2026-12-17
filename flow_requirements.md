# flow_requirements.md — an editable, drill-down diagram surface for the dashboard

**Status:** v1 BUILT 2026-10-25 (see "Build status" below). Sibling to `requirements.md` (which runs
to req 167); this file uses its own **FR#** namespace so the two don't collide.
**Written:** 2026-10-25. *Since:* this file runs to FR198 + NT1–NT15, requirements.md to req 225 (2026-12-16).

## Build status (v1)
Chosen stack: **zero-dependency vanilla SVG editor** (not Cytoscape/draw.io) — nothing to fetch, fully
self-hosted, deterministic, and semantic JSON = clean Claude diffs. Files:
- `flow.html` + `flow.js` — the viewer/editor (pan/zoom/fit, drag, add/del node+edge, label, colour
  palette, drill-down, breadcrumbs, mode-aware Save). Icon added top-left in `index.html` (▦).
- `docs/diagrams/*.json` — source of truth; seeded with `overview` → `install` / `reach` (drill-down demo).
  *Since:* the root is `setup-map` (FR32) with the drill-downs `tunnels` (FR85) and `registrar` (FR63); overview / install / reach
  are the 10-25 seed, still in the picker but out of date (*Your laptop (host)*, nixos-anywhere, finish_box_setup).
- `dash serve` — added `GET /api/ping`, `GET /api/diagrams`, `POST /api/diagram/<name>` (localhost-only
  write, path-traversal + payload validation, deterministic dump mirroring `flow.js`).
- `docs/gen_flow_svg.py` — static snapshot `*.svg` per diagram (auto-run by `render-diagrams.sh`).
Satisfied: FR1-FR16, FR17 (vanilla SVG), FR18-FR25. **Verified:** API round-trip, deterministic write
(int coords/sorted keys), traversal/malformed rejection, static-viewer serve, snapshot render.
**Deferred:** FR11 live-reload (manual reload for now); FR12 PR-from-browser (download + copy-JSON only).

## 0. Purpose (what the user asked for)

Add a **page/tab** to the dev-dashboard (reached by **one small icon, top-left**) at
`https://selfprivacy-over-alternative-nets.github.io/dev-dashboard/` that:
1. shows the project's diagrams, and
2. lets the user **edit them by clicking and dragging**, and **by talking with Claude**, and
3. lets the user **edit locally on `localhost` and press Save so Claude can see the change**, and
4. supports **ONE large overview diagram that drills down into subpages / subdiagrams** showing
   more / different information at deeper levels.

It does **not** have to be PlantUML.

## 1. Current state this builds on

- 9 diagrams today (see repo README/networks): PlantUML-authored (`docs/architecture|deployer|flow|
  tunneling|tailscale|cli-flow|setup-flow.puml`) + Python-generated (`docs/gen_levels.py`,
  `gen_l3_coverage.py`). Rendered to `.svg` by `docs/render-diagrams.sh`; pre-commit hook +
  `.github/workflows/diagrams.yml` keep the `.svg` in sync with source.
- The dashboard is **static**: `index.html` + `app.js` + `matrix.html`, published to **GitHub Pages**
  by `.github/workflows/pages.yml` (uploads the whole dir; **no server-side code runs on the public
  site**).
- `./dash serve [port]` (default 8099, binds `127.0.0.1`) serves the dir with Python
  `http.server.SimpleHTTPRequestHandler` — **GET-only, read-only today**.

## 2. THE governing constraint (read before designing anything)

**"Edit → Save → Claude sees it" is only physically possible where a writable backend exists.**
GitHub Pages has none. Therefore the feature has two modes and the requirements are written per-mode:

| | **localhost (`./dash serve`)** | **public Pages site** |
|---|---|---|
| view / pan / zoom / drill-down | ✅ | ✅ |
| click-drag edit in browser | ✅ | ✅ (ephemeral) |
| **Save to disk → Claude reads it** | ✅ (needs a new POST endpoint) | ❌ impossible (static) |
| Save fallback | — | download file · copy-to-clipboard-for-Claude · open PR |

The **authoring + Claude-collaboration loop lives on localhost.** The public site is a **read-only
viewer** (with optional throwaway in-browser edits the user can export). This split must be explicit in
the UI so no one expects "Save" to persist on the public URL.

## 3. Requirements

### A. The page & the entry icon
- **FR1.** A new self-contained page (e.g. `flow.html` / `diagrams.html`) added to the static site; it
  loads with no build step and works when opened directly from Pages.
  flow.html is THE diagram site: it shows its own JSON diagrams only (`docs/diagrams/index.json`: setup-map, tunnels, registrar; the
  10-25 seed diagrams overview / install / reach are deleted, the user's **x**, 2026-12-17). The PlantUML diagrams README.md and
  networks.md showed (architecture, deployer, flow, tunneling, tailscale, cli-flow) are deleted — the user, 2026-12-17: *The diagram
  website is sufficient.*; README.md and networks.md link to flow.html instead. `setup-flow.puml` and `setup-flow.md` were deleted too (2026-12-17, the
  user's deletion list). Left: the coverage pictures generated from code (`levels`, `l3-coverage`, FR19). *(As it is now, accepted 2026-12-17.)*
- **FR2.** **One small icon, top-left** of the existing header bar (`index.html` `.bar`, near the title)
  links to it. Unobtrusive — a single icon, not a row of controls. The diagrams page links back to the
  matrix the same way.
- **FR3.** The page works on the public Pages URL as a **viewer** (FR-D drill-down included) even with
  JavaScript-only, no backend.

### B. Viewing
- **FR4.** Render the current diagram with **pan, zoom, fit-to-screen**.
- **FR5.** A diagram **picker / index** listing all diagrams; selecting one opens it.
- **FR6.** The page detects its mode (localhost-with-backend vs static-Pages) and shows the correct
  Save affordance (FR-C) — never a dead "Save" button on Pages.

### C. Editing + the Claude round-trip (the core)
- **FR7.** **Click-and-drag editing**: move nodes, create/delete nodes and edges, edit labels, set
  colours (reuse the project colour key: blue host · purple CLI step · gray website · orange target ·
  green created · yellow input — see `requirements.md` req 165).
- **FR8. Single source of truth = a structured TEXT file (JSON).** The GUI reads and writes the SAME
  file that Claude reads and writes. The format must be **diff-friendly and deterministic**
  (stable key order, stable number formatting) so a GUI Save and a Claude edit produce clean,
  reviewable diffs — mirrors the project's existing "deterministic render" value.
- **FR9.** **Save on localhost writes that file to disk.** Add a write endpoint to `./dash serve`
  (`do_POST`, e.g. `POST /api/diagram/<name>`), which writes `docs/diagrams/<name>.json` in the working
  tree. After Save, Claude can read the file immediately and the user sees Claude's subsequent edits on
  reload.
- **FR10.** **Claude edits the same JSON as text** ("talking with you"): add/rename/restructure nodes,
  re-wire edges, split a node into a subdiagram, etc. The user reloads and sees the result. Round-trip
  is **bidirectional** and lossless.
- **FR11. (nice-to-have)** Live reload: the localhost page watches the file (or polls) and re-renders
  when Claude writes it, so the user doesn't have to hit reload.
- **FR12.** On the **public site**, "Save" degrades to: **Download JSON** and/or **Copy JSON to
  clipboard** (to paste to Claude) and/or **Open a GitHub PR** (optional, needs the user's auth) — with
  a clear note that edits are not persisted server-side.

### D. Overview → drill-down hierarchy
- **FR13.** Support **ONE top-level overview diagram** whose nodes can be **clicked to descend** into a
  child subdiagram ("go into subpages"). Each child can itself have children (arbitrary depth).
- **FR14.** Deeper levels **show more / different information** (level-of-detail), not just a zoom —
  e.g. the overview's "Install" node opens a subdiagram of the full find-target→install→finish steps.
- **FR15.** The hierarchy is encoded in the JSON (a node references its `childDiagram` id); the index
  (FR5) reflects the tree. **Breadcrumbs** + an "up" control to navigate back toward the overview.
- **FR16.** A node that has a child is visually marked as drillable (e.g. a ⊕ / folder affordance).

### E. Format & migration
- **FR17.** Choose ONE editable format as source of truth (see §4 Open decision). It need **not** be
  PlantUML. Requirement on the format: (a) click-drag positions are stored, (b) it is readable/editable
  as text by Claude, (c) it supports node→child-diagram links (FR13), (d) it can be rendered in-browser
  with no build step, (e) it serialises deterministically (FR8).
- **FR18.** **Static snapshot for Pages:** each diagram also produces a committed `.svg` (or `.png`)
  snapshot so the public viewer shows something even before/without the interactive layer, and so the
  diagram can be embedded in README/networks.md as today. Wire this into `render-diagrams.sh` +
  the pre-commit hook / `diagrams.yml` (same deterministic pipeline as the `.puml` diagrams).
- **FR19.** The new editable surface is the home for the **hand-authored flow diagrams** (the
  setup-flow / cli-flow / tunneling / tailscale / overview family). The **auto-generated** coverage
  diagrams (`levels`, `l3-coverage`) stay generated from code — do not hand-edit those. Existing
  `.puml` diagrams may be **imported once** as a starting point, after which the JSON is source of truth
  (don't maintain two sources for the same diagram).
  No .puml was imported: the setup map and its children were drawn new, and the PlantUML flow diagrams are deleted (FR1), so each
  subject has one source. *(As it is now, accepted 2026-12-17.)*

### F. Determinism, versioning, CI
- **FR20.** Diagrams live under version control (`docs/diagrams/*.json` + their snapshot `.svg`). Git is
  the history/undo of record. **Saving writes the working tree only; committing stays manual** (project
  rule: commit/push only when asked). `dash publish`-style commit of diagrams is opt-in, not automatic.
- **FR21.** The snapshot pipeline (FR18) is enforced by the existing hook + CI so a committed JSON and
  its `.svg` can't drift (same guarantee the `.puml` diagrams have today).
  *Built as (2026-12-17, verify item 37 — before, only a `docs/*.py` / `.puml` change re-rendered, a JSON change relied on someone
  running `docs/gen_flow_svg.py`, and neither the hook nor CI staged `docs/diagrams/*.svg`):* the pre-commit hook
  (`.githooks/pre-commit`) draws every diagram from what is STAGED whenever a `docs/diagrams/*.json`, `docs/gen_flow_svg.py` or
  `docs/icons.svg` is staged (added, changed or deleted) — not from the working tree, which may hold another chat's or the editor's
  unsaved edits — and stages each `docs/diagrams/<id>.svg` with its JSON (the working tree's picture too when its JSON is the staged
  one); the picture of a deleted JSON goes with it (`gen_flow_svg.py` also removes such a picture when it runs). A staged `.puml`
  re-renders the PlantUML pictures as before; another `docs/gen_*.py` runs only that generator (no more PlantUML churn from this
  computer's PlantUML). CI (`.github/workflows/diagrams.yml`) also runs on a `docs/diagrams/*.json` / `docs/icons.svg` push, draws
  everything again and commits what changed, `docs/diagrams/*.svg` included, then starts the Pages workflow (a commit pushed with
  the workflow's token starts none by itself); on a PR it fails while a diagram's picture is not its JSON's. The hook is on once
  `core.hooksPath` is `.githooks`: selfprivacy-context's `bootstrap.sh` sets it for a new clone. `gen_flow_svg.py`'s output is the
  same under Python 3.12 (CI) and 3.13 (here). Test: `bash tools/test_diagram_hook.sh` (a throwaway clone: a JSON change, a half-
  staged JSON, a new and a deleted diagram, `gen_levels.py` alone, an unrelated commit).

### G. Security / safety of the write endpoint
- **FR22.** The localhost write endpoint only accepts writes **within `docs/diagrams/`**, rejects path
  traversal / absolute paths, and validates the payload parses as the chosen format before writing.
- **FR23.** It is a **localhost-only** capability: `dash serve` already binds `127.0.0.1` by default;
  if `DASH_HOST=0.0.0.0` is set (intentional sharing), the write endpoint must be **off by default**
  (explicit opt-in flag) so a writable editor is never exposed on untrusted wifi. The public Pages
  build ships no endpoint at all.
- **FR24.** No secrets in diagrams: the same no-secrets rule as the rest of the repo (no tokens, no
  real/personal domain) applies to diagram JSON + snapshots; the pre-publish secret guard (see
  round0.md R1-D) should also scan `docs/diagrams/`.
  *Changed since:* req 200 — `.githooks/pre-push` scans every pushed line, diagrams included.

### H. Accessibility / fit with existing style
- **FR25.** Reuse `style.css` tokens and the shared diagram colour key (req 165) so the new page looks
  native to the dashboard. Keyboard-usable where practical; readable at the zoom levels users actually
  use.

## 4. Open decisions (need a choice before building — recommendation given)
*Decided 2026-10-25:* 1 → zero-dependency vanilla SVG + JSON (Build status); 2 → on Pages you can view and make throwaway edits,
Save = ⬇ download / ⧉ copy JSON; 3 → SVG.

1. **Editor/format stack (FR17).** Candidates:
   - **Purpose-built node/edge JSON + a light renderer (Cytoscape.js or React Flow).** *Recommended.*
     Cleanest for the Claude round-trip (semantic JSON → tiny, meaningful diffs), fully self-hosted
     (fits the project's pinned/deterministic/no-CDN ethos), native support for parent/child nodes →
     drill-down (FR13-16). Trade-off: we build the editing UI; less "freeform doodling" than a drawing
     app.
   - **draw.io / diagrams.net (mxGraph XML), embedded offline.** Best built-in multi-page + shape
     hyperlinks for drill-down, mature drag editor, postMessage load/save API. Trade-off: large vendored
     dependency; XML is coordinate-heavy → noisier Claude diffs.
   - **Excalidraw (JSON scenes).** Pleasant freeform drag, element hyperlinks for drill-down. Trade-off:
     heavy React dependency; multi-scene drill-down is more manual; JSON carries lots of layout noise.
   - **PlantUML + a visual layer** — rejected: PlantUML auto-lays-out from text, so click-drag node
     positioning isn't a natural fit (and the user already said it needn't be PlantUML).
2. **Does the public site need in-browser editing at all, or view-only?** (FR12 vs pure viewer.)
   Recommendation: **view + drill-down on Pages; editing+Save only on localhost** — simplest, and the
   Claude loop is inherently localhost anyway. Add download/copy-for-Claude on Pages only if wanted.
3. **Snapshot format for Pages (FR18):** SVG (crisp, text-diffable) vs PNG. Recommendation: **SVG**.

## 5. Suggested implementation sketch (for when we build — not now)
*Built 2026-10-25 (Build status); kept as the original sketch.*

- New `flow.html` + `flow.js` (+ the chosen lib vendored under `docs/vendor/`). Small icon in
  `index.html` header → `flow.html`.
- Diagram model: `docs/diagrams/<name>.json` — `{nodes:[{id,label,x,y,color,childDiagram?}], edges:
  [{from,to,label?}], meta:{title,parent?}}`, serialised with sorted keys + fixed float precision.
- `./dash serve`: subclass the handler to add `do_POST` for `/api/diagram/<name>` → validate → write
  `docs/diagrams/<name>.json`; add a `GET /api/diagrams` index; gate writes on localhost + a flag.
- Snapshot: extend `render-diagrams.sh` with a headless render of each JSON → `docs/diagrams/<name>.svg`;
  hook into the pre-commit hook + `diagrams.yml`.
- Drill-down: clicking a node with `childDiagram` loads that diagram; breadcrumb from `meta.parent`.
- Claude loop: Claude reads/writes `docs/diagrams/<name>.json` directly; user Saves from the GUI to the
  same path; live-reload (FR11) closes the loop.

## 6. Out of scope (for now)
- Real-time multi-user co-editing / conflict resolution (single local user + Claude is the model).
- Auth'd server-side persistence on the public site (no backend there by design).
- Replacing the auto-generated coverage diagrams (`levels`, `l3-coverage`) — those stay code-generated.

---

# v2 — the interactive "Setup map" (FR26+)

**Added 2026-10-25** from the user's request (icons for cable/USB, a device/network topology that
reconfigures by a toggle, VM-nesting, reachability-to-a-visitor, and — later — input/output forms with a
KeePass safe). Chosen design defaults below (user may override any line):
- **Structure:** ONE reconfiguring diagram driven by toggles (not split) — FR27.
- **Icons:** self-hosted inline SVG set, NOT the linked stock JPGs (licensing/raster/offline) — FR33.
- **Visitor device:** shown on the reach path, flaggable IPv4-only — FR31.
- **Scope:** write these requirements, then build the v2 engine + the seed `setup-map` diagram.

## The Setup-map diagram
- **FR26. Plain language, no jargon.** Device labels a non-technical user understands: **"Your computer"**
  (the current/parent device — NOT "host"), **"Your new private server"** (the target), **"Your home
  router"**, **"The internet"**, **"A friend's phone"** (the visitor). No "host/target/box/node" in
  user-facing labels.
- **FR27. ONE diagram, reconfigured by toggles across the top** (segmented controls), covering all three
  concerns the user raised — install method, network setup, and reachability — in a single end-to-end
  picture (install → network → internet → a friend). Rationale: 3 methods × ~6 network setups × 5 reach
  routes ≈ 90 static pictures otherwise.
- **FR28. Toggle 1 = Install method:** `LAN cable` · `Wifi` · `USB stick` · `VM`.
  - **LAN cable:** "Your computer" —[ethernet-cable edge]→ "new server" (direct netboot).
  - **Wifi:** "Your computer" —[wifi edge]→ "Your home router" —[wifi/cable]→ "new server" (A reaches B
    THROUGH the router over wifi — the `lan-setup-1/2` case). Uses a wifi icon on the edge.
  - **USB stick:** the server carries a USB-stick icon; "Your computer" is faded/removed (it only wrote
    the stick).
  - **VM:** the server node is drawn **nested INSIDE "Your computer"** (containment, FR36); no install
    edge; it rides the computer's network.
- **FR28b. Possible future install methods (NOT built; flagged for completeness):** **SD-card / flashed
  image** (ARM boards / Raspberry Pi — upstream supports ARM; altnet is x86 so far) and **netboot via the
  router (proxyDHCP)** (a sub-case of LAN/Wifi when cabled to the router, not directly to B — folded into
  those rather than a separate option). Add as toggle options later if the supported set grows.
  *Changed since:* FR115 — LAN cable, wifi and USB share one layout, only the install line differs (Your computer is never faded for
  USB); FR187 — Install = *USB stick ▾* (LAN cable and Wifi grayed in its menu) · VM, default USB stick.
- **FR29. Toggle 2 = Network setup, DEPENDENT on the method.** LAN cable → `0a/0b/0c/0d`; Wifi →
  `w1/w2` (install-over-wifi, B on lan `w1` or wifi `w2`); USB → `usb-0a/0b/0c`; VM → hidden/N-A. The
  option list changes with Toggle 1 (`optionsWhen`, FR34). The chosen setup changes the server↔router link
  (cable vs wifi) and whether a **second router (Y)** appears (0c). (Definitions: `question.md` /
  `networks.md`.) Note: we treat install-method as the *A↔B install transport* and network-setup as *B's
  ongoing internet* — more orthogonal and grandma-friendly than `question.md`'s combined `lan-setup-N`.
  *Changed since:* FR115 — one set of net values 0a / 0b / 0c / 0d (wifi 0a / 0d, USB 0a / 0c / 0d, LAN all four, VM n/a); the old
  w1 / w2 / ua / ub / uc work through `aliases`; FR116 — the order; FR187 — Network is a dropdown, default wifi-only, the others
  grayed.
- **FR30. Toggle 3 = Reach from outside:** `Tailscale` · `Cloudflare` · `Direct IPv6` · `Port-forward` ·
  `.onion`. It draws the outbound path from the server to the visitor: tunnel routes via a relay cloud
  (server ⇢ relay ⇢ internet ⇢ phone); IPv6/port-forward direct (server → router → internet → phone);
  onion via a Tor cloud (server ⇢ Tor ⇢ phone). Mirrors `docs/tunneling.svg`'s routes but live/selectable.
  *Changed since:* FR60 — Tailscale and Cloudflare each have their own company box; FR93 — every tunnel runs through the router;
  FR66 — Tor runs through a mesh of volunteer relays; FR189 — the choice reads *Tor only (.onion)*.
- **FR31. Visitor device on the reach path.** Draw "A friend's phone" at the end; allow flagging it
  **IPv4-only** (ties to the APELL/Timo feedback — "who can actually reach it"; see `round0.md` R5/R8).
  *Changed since:* FR149 / FR150 — no flag: the Direct IPv6 views draw a second phone, *A friend's phone · IPv4 only*, which is
  bounced.
- **FR32. Drill-down still applies (reuses v1 FR13-16).** The setup-map is the overview root; its drill-downs are The internet →
  tunnels and Buy a domain / phonebook → registrar (FR85). The server has no drill-down: the install is told as story steps in the
  map itself (FR124). *(As it is now, accepted 2026-12-17; first designed as: clicking the server opens the install steps.)*

## Engine additions needed for v2 (extend the v1 editor + `dash` writer + snapshot)
- **FR33. Self-hosted inline-SVG icon set** (drawn in the style of the user's references, NOT hotlinked
  stock JPGs — licensing/raster/offline reasons). Minimum set: `laptop` (your computer), `server`,
  `router`, `cloud` (internet), `phone` (visitor), `usb` (USB stick), `ethernet` (cable), `safe` (lock /
  KeePass), `relay`, `tor`. A node gets an optional `icon` field (icon above/beside the label). If the
  user supplies a licensed raster, it may instead be vendored under `docs/diagrams/icons/` — never
  hotlinked.
- **FR34. Toggles in the data model.** `meta.toggles = [{id, label, options:[{value,label}], default,
  optionsWhen?}]`; `optionsWhen` makes an option list depend on another toggle's value (FR29). Rendered
  as segmented controls in the toolbar; the active selection is encoded in the URL hash so a shared link
  opens a specific configuration. Editable in-GUI (add/rename toggle, add option) and by Claude as JSON.
- **FR35. Conditional visibility (`showWhen`).** Every node and edge gets an optional
  `showWhen: {toggleId: [allowedValues]}`; the renderer shows an element only when the active toggle
  values match (default = always shown). GUI: set/clear `showWhen` on the selected element from the
  active toggle state.
- **FR36. Containment / grouping.** A node may be contained in another: `container: "<nodeId>"`
  (optionally `containerWhen: {toggleId:[values]}` so it only nests in certain states — the VM case,
  FR28). The renderer draws contained nodes inside the container's rect and grows the container to fit;
  contained nodes move with the container.
- **FR37. Edge kinds (visual semantics).** `edge.kind ∈ {cable, usb, wifi, lan, internet, tunnel, tor,
  plain}` selects styling: e.g. **cable** = thick solid with the ethernet icon at the joint; **wifi** =
  dashed/arc; **usb** = USB glyph; **tunnel** = dashed to a relay; **tor** = dashed to the Tor cloud.
  *Changed since:* FR58 — tunnel / Tor lines are Mario pipes; FR90 — a line's role (link / tunnel / action / info) sets its pattern;
  FR89 — the medium is a badge on the line; NT14 — a LAN line is a LAN cable.
- **FR38. Deterministic round-trip for all new fields.** `icon`, `showWhen`, `container`, `containerWhen`,
  `kind`, and `meta.toggles` serialise under the same sorted-key / integer-coord rules as v1 (FR8), so GUI
  saves and Claude's hand-edits still diff cleanly; the Python writer in `dash` and the `gen_flow_svg.py`
  snapshot must honour them (snapshot renders the DEFAULT toggle state).

## Phase 2 — Input & Output information forms (the user's "later")
- **FR39. Input form.** A form-style diagram listing what the user must provide, each with a device/field
  icon: **domain**, **wifi SSID + password**, **confirm disk**, **ssh key**, **Tailscale auth key**,
  **reach method**. (Surface grounded in `deployer_questions.md` B *(deleted 2026-12-17)* + `add-cloudflare.sh` flags.)
  **As it is now (accepted 2026-12-17):** no input-form diagram. What you give is asked by the install line (reqs 192 / 216); what
  goes into KeePass is listed by the vault's hover table and `docs/keepass.html` (FR178).
- **FR40. Output form with a KeePass safe.** List what the install produces and **visually sort it into a
  🔒 safe vs shareable**, using a lock/safe icon as a container (reuse FR36):
  - **Into the KeePass safe (secret):** API **token** (`make_keepass_db.sh` already stores it), **recovery
    password**, **wifi PSK**, and the whole `state/` bundle (encryptable one-password via `age -p` —
    `deployer_questions.md` D *(deleted 2026-12-17)*).
  - **Shareable (not secret):** the **.onion** address and the **public URL** (Funnel/tunnel/domain).
  **As it is now (accepted 2026-12-17):** no form diagram. The KeePass vault's hover table and `docs/keepass.html` (FR178) list
  what goes in (API token, onion address, SSH key, what you typed), what is only read, and what never goes in (the database
  password); the .onion address goes INTO the safe; the recovery password and the `state/` bundle are not listed.
- **FR41. Intuitive + icon-led.** Device icons for each actor, the safe icon for anything secret, clear
  "you give these" vs "you get these" grouping; a non-technical user can tell at a glance what to keep
  private. Authored as a diagram "kind" (`meta.kind = "form"`) reusing the FR33 icons + FR36 containment,
  so it lives in the same editor and round-trips to Claude.
  **As it is now (accepted 2026-12-17):** no `meta.kind: "form"`; the vault's hover table and `docs/keepass.html` (FR39 / FR40) are
  the icon-led list.

## v2 open items / notes
- Snapshot (`gen_flow_svg.py`) renders only the DEFAULT toggle state for the static Pages view; the live
  editor is where toggling happens (FR38). Acceptable for an at-a-glance embed.
- Layout of conditionally-shown / contained nodes is author-placed (drag), not auto-laid-out — consistent
  with v1; the author positions each state so toggling looks clean.

---

# v3 — Super-Mario-style tunnels (FR42+)

**Added + BUILT 2026-10-25** from the user's request: visualise the reachability tunnels as Super-Mario-
Bros warp pipes, routed through the router, colour-coded, intermediary-vs-direct, with an onion out of Tor
and an IPv6-only/IPv4-blocked marker. Diagram: `docs/diagrams/tunnels.json` (child of `setup-map`).

- **FR42. Warp-pipe edges (`edge.kind:"pipe"`).** A pipe renders as a fat coloured band (dark rim +
  lighter highlight stripe) with a perpendicular **pipe-mouth rim at each end** — the SMB warp-pipe look.
  Shared renderer in `flow.js` (`drawPipe`) and `gen_flow_svg.py` (`pipe_svg`); deterministic.
  *Changed since:* FR52 — the flat capsule pipe (`drawPipe`) is gone; pipes are NES warp pipes (`drawMarioPipe` / `mario_pipe_svg`).
- **FR43. Per-edge colour (`edge.color`, hex).** Each tunnel is a distinct colour: **Tailscale = blue
  `#3b82f6`, Cloudflare = orange `#f38020`, Tor/.onion = purple `#9b59b6`** (the three the user named),
  plus Direct-IPv6/DuckDNS = green `#2bb673`, Port-forward = yellow `#eab308`, home-LAN = grey. `color`
  also tints non-pipe edges.
  *Changed since:* FR59 — Tailscale gray, Direct IPv6 blue, port-forward yellow; DuckDNS red, then orange (FR103 / FR121).
- **FR44. All tunnels route THROUGH the router.** `server → router` (home-LAN pipe), then one coloured
  pipe per method fans out of the router → its intermediary/marker → the internet → the friend's phone.
  *Changed since:* NT15 — in tunnels the home LAN is a LAN cable (link), not a pipe; FR93 — setup-map's tunnels run through the
  router too.
- **FR45. Intermediary vs direct (the user's grouping, with the precise nuance labelled).** Pipes to
  **Tailscale relay** and **Cloudflare edge** pass through a **company** box. **DuckDNS** is drawn as an
  intermediary too because you depend on it — but labelled **"name only (traffic is direct)"** (DNS, not
  a traffic relay). **Tor goes direct** — a `Tor network (no company — goes direct)` box, no commercial
  intermediary. (Technical reality noted: DuckDNS traffic is direct; Tor routes through the volunteer Tor
  relay network. The grouping reflects *company-dependency*, which is the project's sovereignty lens.)
  *Changed since:* FR66 — the Tor box reads *Tor network · 1000s of volunteer relays · no company*, with relays inside.
- **FR46. An onion comes out of the Tor tunnel.** The Tor pipe runs `router → tornet → .onion (onion
  sprite) → internet`; new `onion` icon in `docs/icons.svg`.
  *Changed since:* FR57 / FR66 — the Tor pipe runs router → three relays → internet; the .onion box sits above the Tor-network box
  (tunnels only), not on the pipe.
- **FR47. Port-forward shows router config.** The port-forward pipe passes through an `Open port 443 in
  the router` node (gear icon), labelled "needs public IPv4" — the one route that needs manual router
  setup.
  *Changed since:* FR56 — a gate box *Open port 443 by hand (IPv4)* sits on the router; FR65 — port-forward is the IPv4 pipe inside
  the direct casing; in setup-map, FR118's port-443 window.
- **FR48. IPv6-only / IPv4-blocked marker.** The Direct-IPv6 (DuckDNS) pipe is labelled "IPv6 only" and
  carries an `IPv4 blocked / IPv6 only` badge (red circle-slash `block` sprite); the relay pipes are
  labelled "IPv4 + IPv6". This directly visualises the APELL/Timo warning that an IPv4-only visitor
  cannot open an IPv6-only link (round0.md R5).
  *Changed since:* FR65 — the direct connection is one casing with an IPv6 and an IPv4 pipe, badge *IPv4-only friend, can't open
  IPv6*; FR142 — in setup-map the IPv4 way is drawn and blocked at the router.
- **FR49. Per-diagram background (`meta.background`).** A diagram may set a canvas colour; `tunnels`
  uses the SMB sky `#5c94fc`. Honoured by both the live editor and the snapshot.
- **FR50. `Show` toggle** (all / tailscale / cloudflare / ipv6 / portfwd / tor) isolates one pipe or
  shows them all at once (default **all**, so every colour is visible together).
  *Changed since:* FR65 — the options are All · Tailscale · Cloudflare · Direct (IPv4+IPv6) · DuckDNS · Tor / .onion.
- **FR51. New sprites** added to `docs/icons.svg`: `onion`, `gear`, `block` (red, fixed colour), `pipe`.
  Original retro-style art — **no Nintendo character sprites** (no Mario/Luigi etc.); the generic warp-
  pipe + onion motifs only, to avoid using Nintendo's IP.
- **Verified:** rendered `tunnels.svg` (cairosvg → PNG) shows the five colour-coded warp pipes through the
  router, the company/direct split, the onion out of Tor, the port-443 config, and the IPv4-blocked badge
  on the green IPv6-only pipe. `flow.js` passes `node --check`; `dash` compiles; save is deterministic.
  *Changed since:* FR124 / FR129 — Mario and Yoshi became runners at the user's ask; FR151 — Mario → Tux, Jazz → Big Buck Bunny, the
  cousin → Ferris; Yoshi kept; the sprite ids stay.

## v3.1 — authentic SMB pipes, orthogonal routing, see-through router (FR52+)
**BUILT 2026-10-25** from the user's refinement (ref images in `/images`: SMB 1-1/3-1 green warp pipes on
sky over a brick ground). Replaces the flat capsule pipes.
- **FR52. Authentic warp-pipe rendering.** A pipe is drawn with a **black outline + coloured body + a
  bright highlight stripe and a dark shade stripe + a wider lip (rim) at each mouth** — the NES warp-pipe
  look (`drawMarioPipe`/`mario_pipe_svg`), in the tunnel's colour.
- **FR53. Strictly orthogonal routing — never diagonal.** Pipes route in H/V segments with 90° elbows
  only. An edge may carry an explicit `path: [{x,y},…]` (used verbatim), else an auto **Z-route** (H-V-H /
  V-H-V, border-to-border) is computed. Both guarantee right angles. Shared `zRoute`/`pipePoly` in
  `flow.js` and `gen_flow_svg.py`.
- **FR54. See-through nodes (`node.seeThrough`).** A translucent node (fill-opacity 0.3) so pipes route
  THROUGH it and stay visible — used for the home router: the coloured pipes rise out of the router and you
  see them passing through it.
- **FR55. Brick ground (`meta.ground`: y).** An SMB brown-brick ground strip across the canvas bottom.
- **FR56. Port-forward manual config is now visualised** — a `gate` sprite node "You must open port 443
  (manual)" sitting ON the router, on the yellow pipe (the one route needing hand configuration). New
  sprites `gate`, `warn`.
- **FR57. The Tor pipe pops an onion** out of its top (the `.onion` node emerges above the Tor pipe, piranha
  -plant style — the user's optional ask, done).
  *Built as:* a .onion box on top of the Tor-network box in tunnels, about 120 px above the pipe; it does not come out of a pipe
  mouth (the user: *not necessary, forget it*); setup-map has no onion box.
- **FR58. setup-map reach edges are now pipes too.** The tunnel/relay/tor/internet edges in `setup-map`
  render as orthogonal Mario pipes (the install *cables* stay thin arrows — they're not tunnels).
- **Verified:** both `tunnels.svg` and `setup-map.svg` rasterised (cairosvg) — orthogonal coloured pipes,
  pipes visibly passing through the translucent router, brick ground, port-443 gate, onion, IPv4-blocked
  badge. Deterministic save preserved (`path`/`seeThrough`/`ground` round-trip through sorted-key dump).

---
  *Changed since:* FR90 — install lines are link lines with no head; NT14 — a LAN line is drawn as a LAN cable.

# v4 — reach colours, split routes, naming, decentralised Tor (FR59+)

**Added 2026-10-25** from the user's message (re-colour the tunnels, split Tailscale/Cloudflare, show the
things each route actually *requires*). **Governing instruction for this round: the deliverable is the
LIVE, editable view** at e.g. `http://localhost:8099/flow.html#setup-map;method=cable;net=0a;reach=portfwd`,
**NOT** the static `*.svg` snapshot. Verify every item below by screenshotting the running `flow.html` at the
*actual* toggle state it concerns (the snapshot only ever renders the DEFAULT toggle state — see FR67).

- **FR59. Reach-route colour key (user-chosen; OVERRIDES FR43).** Each reach route has a fixed colour,
  applied in BOTH `setup-map` reach pipes and the `tunnels` drill-down:
  **Tailscale = gray `#8b949e`, Cloudflare = orange `#f38020`, Direct IPv6 = blue `#3b82f6`,
  DuckDNS = red `#e5484d`, Port-forward = yellow `#eab308`, Tor/.onion = purple `#9b59b6`.** The plain
  local/home + friend pipes use a dim neutral `#6e7681` so they don't compete with the route colours.
  *Changed since:* FR103 / FR121 — DuckDNS is orange (a company you depend on) and drawn as an orange phonebook; FR149 — the
  friend's pipe is blue (IPv6), the IPv4-only friend's yellow. (The DuckDNS tag in tunnels.json is still `red`.)
- **FR60. Tailscale and Cloudflare are SEPARATE routes.** Not one shared blue "Tunnel relay" node — each
  has its own company node (`Tailscale (a company)` gray · `Cloudflare (a company)` orange) and its own
  coloured pipe, because they differ in colour, naming, and what the user must provide.
- **FR61. `setup-map` must render a reach path for EVERY `reach` option.** Today `ipv6` and `portfwd`
  render NOTHING (only tailscale/cloudflare/onion have edges) — so the user's `reach=portfwd` view is blank
  of any reach info. Every option (tailscale · cloudflare · ipv6 · portfwd · onion) must draw its path from
  the server to the friend.
- **FR62. Port-forward shows the MANUAL work.** The `portfwd` route is the only one needing hand
  configuration: a `gate` node ON the router — "Open port 443 by hand in your router settings" (with a
  `warn`) — sits on the yellow pipe, and the route also surfaces the registrar settings (FR63). A
  non-technical user must see "this route = I have to go into the router AND the registrar myself".
  *Changed since:* FR93 — the *open port 443 by hand* note left the router, sits beside it, and an action line goes into the router;
  FR118 — that line ends on the gatehouse's port-443 window (`e6` toOn `e_pf_b:gate`).
- **FR63. Domain must be bought at a registrar (if not .onion).** Non-onion public routes need a domain
  name you **purchase at a registrar (€/yr)** — show a `cart`/`tag` "Buy a domain" node on the routes that
  need it (cloudflare, direct ipv6, port-forward), drilling down (`childDiagram`) to a **`registrar`
  diagram listing the exact DNS records to add** (A → your public IPv4, AAAA → your public IPv6, CNAME for
  tunnels, nameserver change for Cloudflare). **.onion needs NO domain** — call that out explicitly (free,
  automatic name).
  *Changed since:* FR101 / FR107 — a Name toggle: Buy a domain | DuckDNS | free *.trycloudflare.com; FR119 / FR121 — on IPv6 /
  port-forward a bought name is the red phonebook `pbook` (opens registrar), and `buy` shows only for Cloudflare.
  **The Cloudflare CNAME (as it is now, accepted 2026-12-17):** dash makes it with the API token (FR168); you add nothing for it.
  The registrar diagram still shows the line *Cloudflare tunnel: CNAME api → <id>.cfargotunnel.com* among the records it lists.
- **FR64. DuckDNS = name only (red).** Visualise that DuckDNS gives only a **name** (dynamic DNS pointing
  at your changing home IP) — **the traffic goes direct, not through DuckDNS** (contrast with the relay
  companies, whose pipe the traffic actually flows through). It is the **free alternative to buying a
  domain**, used together with a direct route (ipv6 / port-forward): draw it as a red name-tag with a thin
  "just the name" lookup line, not a fat traffic pipe.
  *Changed since:* FR103 / FR119 / FR121 — DuckDNS is an orange ⚡ phonebook with *your server updates its own entry* and *your
  friend looks up the ip* lines; no red tag.
- **FR65. IPv4 + IPv6 = two tunnels within one "normal" tunnel.** The direct connection is drawn as ONE
  wide translucent outer tube (`edge.casing:true`, `edge.pw` sets pipe width) containing **two inner pipes
  — IPv4 (yellow) and IPv6 (blue)** — so a non-technical user sees the normal/direct connection carries
  both, and that **IPv6 may not be available for everyone** (a friend on an IPv4-only network cannot open
  an IPv6-only link — the `block` "not everyone has IPv6" badge, ties to round0 R5/R8). Rendered by
  `drawMarioPipe`/`mario_pipe_svg` honouring `pw` + `casing` (shared flow.js ↔ gen_flow_svg.py).
- **FR66. Tor is decentralised.** Visualise the Tor route as passing through a **network of many
  independent volunteer relays** (a mesh of `tornode` dots / multiple hops inside a see-through "Tor
  network" box) with **no single company or owner** — in deliberate contrast to Tailscale/Cloudflare, which
  route through ONE company. Label it so the sovereignty point (no company, nothing to buy) is explicit.
- **FR67. Verify against the LIVE view at the real toggle state — not the snapshot.** Review/QA must
  screenshot the running `flow.html#<id>;<toggles>` (e.g. via Playwright) at each toggle state a
  requirement concerns. The committed `*.svg` renders only the DEFAULT toggle state (FR38) and is a
  Pages/README embed, NOT the source of truth for reviewing toggle-dependent behaviour. Harness:
  `tools/shot_flow.py '<id>;<toggles>' out.png`.
- **FR69. Arrows anchored at side-midpoints, orthogonal, snap-to-straight.** Plain/arrow edges (and
  auto-routed pipes) connect the **mid-point of one node's side to the mid-point of another's** and route
  with **straight lines or 90° elbows only** (never diagonal) — H-V-H / V-H-V via the shared `zRoute`
  (flow.js ↔ gen_flow_svg.py). When the two anchors are within `EDGE_SNAP` (28px) of being aligned, the
  connector **snaps to a single straight line**. An explicit `edge.path` still wins; arrows render as a
  `<path>` polyline with the arrowhead at the end, label/icon at the polyline's length-midpoint.
- **FR68. Resize nodes by drag (width / height / diagonal).** The selected node shows 8 resize handles —
  4 edge-midpoints (grab to change **width** [e/w] or **height** [n/s]) and 4 corners (grab to resize
  **diagonally** [nw/ne/se/sw]). Left/top handles move the opposite edge in place (adjust `x`/`y`, or
  `cdx`/`cdy` for a contained node); min size 40. Handles stay ~constant size on screen across zoom. The
  new `w`/`h` (and `x`/`y`/`cdx`/`cdy`) round-trip through the deterministic save (FR8).
- **FR70. Arrow lines must always render (regression guard).** The `.wire` is a `<path>` (orthogonal
  arrows, FR69), so CSS must style it **by class** (`.edge .wire`), not by element (`line.wire`) — otherwise
  the arrow line disappears while only the edge's mid-icon shows (the install `netboot` / `install over
  wifi` arrows regressed this way). Both `<path>` and `<line>` wires must get stroke/width/dash/selection
  colour.
- **FR71. Ctrl-drag to draw a new arrow (discoverable).** Holding **Ctrl** switches the editor to
  "draw arrow" mode: the cursor becomes a crosshair and the box edge-dots (normally resize handles, which
  show ↕/↔ resize cursors) become arrow-start anchors. **Ctrl-press on a box (or its edge-dot) and drag to
  another box** draws a new arrow between them; a rubber-band line follows the cursor; releasing on a target
  box creates the arrow (releasing on empty space cancels; Esc cancels). The existing `＋ edge` click-click
  flow still works.
- **FR72. Arrow-direction box on a selected arrow.** Selecting an arrow pops a small contextual box near it
  with **A → B · A ← B · A ↔ B** (A = source box, B = target box), setting `edge.dir` ∈
  `to` / `from` / `both`. The renderer maps this to `marker-end` / `marker-start` / both (shared flow.js ↔
  gen_flow_svg.py); default `to`. Round-trips through the deterministic save.
- **FR74. Arrowheads: hand-drawn, always at the box edge, and styleable.** The arrowhead is a drawn
  triangle (not an SVG `marker`) placed with its tip **exactly on the box border** at the connection point,
  so it is always visible — even for very short arrows (the old `marker` had a min-length blind spot and
  scaled with stroke width). The arrow box (FR72) gains three more controls that write per-edge fields:
  **head size** `edge.ah` (px, default 12), **line width** `edge.lw` (px, default 3 for cable/lan else 2),
  and **arrow colour** `edge.color` (colour picker + *reset* to the theme default). Head direction still
  follows `edge.dir`. For `kind:"pipe"` edges the direction/size rows hide (pipes are tubes), but the colour
  control still applies. All fields round-trip through the deterministic save and are mirrored in
  `gen_flow_svg.py` (shared `drawArrowHead`/`arrow_head`).
- **FR73. Hover help on every toolbar control.** Each control (`＋ node`, `＋ edge`, delete, label, icon,
  edge kind, sub-diagram, show-when, contain, toggles, colour, fit/zoom, save, copy) carries a `data-help`
  string shown as a **clear styled textbox on hover** (not the terse/slow native `title`) that says what the
  button does AND how to use it.
- **FR75. Drag-snap a box into another, or onto an edge-centre (all boxes).** When a box is dragged and
  released so it lands **inside** another box (fully within, not overlapping the parent's borders), it
  becomes **contained** by that box (sets `container` + `cdx`/`cdy`, sits inside, and moves with the parent
  — FR36). When it is dragged so it lands **on an edge** of another box (overlapping/straddling one of the
  four sides), its **centre snaps/fixates to the centre of that side** of the box (plop onto the edge-mid),
  like the `pfgate` "Open port 443…" box sitting on the "Your home router" box. This applies to **every**
  box, not just that one. Releasing in empty space leaves the box free (clears any container). The resulting
  `container`/`cdx`/`cdy`/`x`/`y` round-trip through the deterministic save (FR8).
  *Implemented as:* edge-snap stores `container` + **`snapSide`** ∈ `n|e|s|w` (no cdx/cdy) — the box's centre
  is then **pinned** to that side-midpoint of the parent's rendered box, so it stays on the edge when the
  parent moves or is resized, and the parent's auto-grow (FR36) ignores edge-snapped children. Rules on
  release (dragged box `b`, every other visible box `P`, the dragged box detached first so its old parent's
  auto-grow doesn't skew the test): (1) only a **bigger** box (area) is a target — so dragging a container over
  a small box never snaps the container onto it; (2) **on an edge** = the side line passes through the middle
  half of `b` and `b`'s centre lies within that side's extent — a box that merely clips a neighbour does NOT
  snap; nearest side line wins; (3) else **inside** = `b` strictly within `P`, innermost (smallest) wins;
  (4) else free. A drag shorter than ~3 screen px is a click and changes nothing. Dragging an edge-snapped
  box unpins it; release re-applies the rules. A node with a **conditional** container (`containerWhen`)
  that is inactive in the current toggle state is moved but never re-snapped (would clobber the per-state
  nesting); re-dropping into the same container keeps its `containerWhen`. Never snaps into its own
  descendants. Mirrored in `docs/gen_flow_svg.py` (`side_mid`, `rbox`). Known quirk: an edge-snapped box's
  centre coincides with the selected parent's side resize-handle, so grab the child off-centre to drag it.
- **FR76. Auto see-through parent when a contained box has pipes/arrows.** If a box is placed inside another
  box AND that inner box has edges (pipes or arrows) attached to it, the **surrounding (parent) box is made
  translucent automatically** (`seeThrough`, reusing FR54) so the incoming pipe/arrow is visible passing
  through it — the user shouldn't have to toggle see-through by hand. (Reverts to opaque when the inner box
  no longer has attached edges / is removed from the container.)
  *Implemented as:* **derived at render time, never saved** (so it reverts by itself): a box is translucent
  if `seeThrough` is set OR any visible child it contains (inside or edge-snapped, FR75) has a *drawn* edge
  (edge visible in this toggle state AND both endpoints visible). Same in flow.js (`autoSeeThrough`) and the
  snapshot (`auto_see_through`). The live view applies it as an inline `fill-opacity: 0.3` style, because the
  `.node.container rect { fill-opacity: .55 }` CSS rule otherwise overrode the attribute (this also fixes
  explicit `seeThrough` containers such as Tor rendering at 0.55 live vs 0.3 in the snapshot).
- **FR77. Changing an arrow's width (and colour) must visibly change the drawn line.** The arrow box's
  *width* slider (`edge.lw`, FR74) and *colour* (`edge.color`) are applied to the `.wire` as **inline style**
  — `.edge .wire { stroke-width; stroke }` / `.k-cable` CSS rules otherwise silently override SVG attributes
  (regression: the slider moved but the line stayed 1.6/3 px). The click target (`.hit`) widens with the line.
  A thick line keeps reading as an arrow: the drawn head is `max(ah, 2.5 × lw)` (the *head* slider is the
  minimum) and the line is trimmed back to the head's base so its butt never pokes past the tip; the tip
  stays exactly on the box edge. Mirrored in `docs/gen_flow_svg.py` (`trim_end`, head size).
- **FR78. The arrow box (A→B box) can be moved by click-hold-drag.** Pressing and holding anywhere on the
  arrow box (FR72) that is not one of its controls (buttons, sliders, colour picker) and dragging moves the
  box (⠿ grip + `move` cursor show it's draggable; dragging a slider still only changes the slider). The box
  keeps its moved offset relative to the arrow's midpoint, so it follows the arrow on zoom/pan/fit/re-render
  (zoom previously left the box behind). Double-click its background = back to the default spot; selecting a
  different arrow also starts at the default spot. Pure view state — never saved to the diagram JSON.
  *Superseded by FR98: the moved spot is now stored per line and saved with the diagram.*
- **FR79. Drag an edge's line sideways (perpendicular to its segment); past a box's side it gains a bend.**
  Grabbing any segment of an arrow or pipe and dragging it moves that segment **orthogonally to its own
  direction** (a horizontal run moves up/down, a vertical one left/right) — the 90°-only routing (FR53/FR69)
  is kept. Dragging an **end** run shifts where it **attaches** along the box side (the attachment slides with
  it). When the line is dragged **further to the side than the box's edge runs**, it gets **one extra 90°
  bend** to stay connected: it enters/leaves through that box's top/bottom (or left/right) side instead
  (a "stub"); that stub can itself be dragged to shift where it enters the box. The middle elbow of a Z-route
  can be dragged too. An end run dragged level (within `EDGE_SNAP`) with the other end snaps into one straight
  line. *Stored as offsets on the edge* (so the route stays attached when boxes move/resize, and round-trips
  through the deterministic save): `so`/`eo` = start/end attachment shift along its side, `mo` = middle-elbow
  shift, `ss`/`es` = start/end stub shift along the top/bottom side. An explicit `edge.path` (FR53) instead has
  the grabbed segment's two points moved. The arrow box gets a **reset route** button (drops the offsets) and
  now sits fully **above** the line so it never covers the segment being dragged. Snap-to-straight only applies
  when both ends share one offset, so a set attachment (FR81) stays exact. Mirrored in `docs/gen_flow_svg.py`
  (`zroute(a, b, e)` ↔ `zRouteSegs`; parity-tested on random boxes/offsets).
- **FR80. Attach an edge to a pipe, snapping to the pipe's corner or segment-midpoint.** An arrow end can sit
  **on a pipe** instead of a box. Selecting an edge shows a grab-dot at each of its two ends; dragging an end
  and **releasing in proximity** (≤ 24 screen px, or on the pipe's body) of a pipe **jumps/grid-fixes** it to
  the nearest **corner (elbow)** or **middle of a segment's length** of that pipe. Released elsewhere on/near a
  box → it slides to that spot on the box (the FR79 edge-line shifting); released in empty space → the end
  shifts freely toward the cursor. Ctrl-drawing a new arrow (FR71) can also start or end on a pipe. *Stored
  as* `edge.fromOn` / `edge.toOn` = `"<pipeId>:<spot>"` with spot `c<i>` (pipe polyline point i), `m<i>`
  (middle of segment i) or `s<i>@<t>` (exact fraction t along segment i, FR81); `from`/`to` keep a node id.
  The tip lands on the pipe's outline (an attach box the pipe's girth wide). Only plain pipes (not themselves
  attached to a pipe) are targets; if the pipe re-routes so the spot no longer exists, it falls back to the
  pipe's first segment-mid. Mirrored in `docs/gen_flow_svg.py` (`pipe_spot_box`).
- **FR81. Highlight the attach target while drawing/dragging an edge; Shift = exact position.** While
  Ctrl-drawing a new edge (FR71) or dragging an edge end (FR80), the **box or pipe the edge would connect to is
  highlighted** (magenta outline; magenta dashes along a pipe — visible on every node and pipe colour), its
  **grid points** are shown (box: 4 corners as squares + 4 side-midpoints as dots; pipe: elbows as squares +
  segment-mids as dots), and the **specific corner / side-mid / segment-mid it will snap to on release** is
  marked with a large magenta dot. Away from a grid point on a box (without Shift) a new arrow uses the auto
  side-midpoint. Holding **Shift** (together with Ctrl while drawing; on its own while dragging an end) **overrides the grid snapping**: the end
  attaches to **exactly** the spot under the cursor (nearest point on the box outline, or on the pipe),
  marked with a small red dot. A Shift-press deep inside the *start* box (not near its border) still starts at
  the auto side-midpoint. Starting a draw hides the arrow box so it can't cover a target. *Known limit:* an
  exact spot on the box side facing **away** from the other end is reached from the top/bottom side at that
  side's corner (the route model has at most one extra bend per end). Exact box points are stored with the
  FR79 offsets (`so`/`eo`, `ss`/`es`).
- **FR82. Block types: action vs information vs (hardware) device, with a small legend top-right.** Every
  box can say WHAT it is via `node.nodeType` ∈ `action` | `info` | `device`, shown by **shape** (colour keeps
  its palette meaning, FR25): **action** (something you do) = pill, fully rounded ends (`rx = min(h/2, 26)`);
  **info** (a piece of information) = dotted border (`2 4`) + a folded "document" corner top-right (cut in the
  diagram background colour, `meta.background`); **device** (hardware) = square corners (`rx 2`), thick solid
  border (3.5). Untyped = the plain rounded box. Dotted, not dashed, so it never looks like a *selected* box
  (selection is dashed `5 3`); shape styles are inline so the `.node rect` CSS can't override them (FR77
  lesson). A **small legend** of the three shapes sits in the **top-right** of the canvas (HTML overlay live,
  same key drawn into the snapshot above the content); it's shown only on diagrams that use types, and
  *fit* keeps a band free for it so it never covers a box. `◇ type` toolbar button sets/clears the type
  (with hover help, FR73). The drill marker "⊕ open" is inset by the corner radius so a pill doesn't clip
  it. All six diagrams are typed (devices: computers, server, routers, phone, the internet, Tailscale/
  Cloudflare relays, Tor network + relays; actions: buy a domain, open port 443, install/reach steps, the
  registrar "add these records", the reach-route options, "Compare all routes"; info: free names, DuckDNS,
  warnings, DNS records, .onion). Mirrored in `docs/gen_flow_svg.py` (`NODE_TYPES`, `dog_ear_svg`,
  `legend_svg`).
  *Changed since:* FR89 — a device is drawn as its pictogram, no square box; FR119 — a 4th type, phonebook; FR179 — the legend holds
  only the line colours (the box-shape rows are gone); FR183 — the legend sits in the side pane.
- **FR83. The snapshot renderer draws exactly what the live editor draws.** `docs/gen_flow_svg.py` must stay
  behaviourally in sync with `flow.js` — same geometry and styling for every feature (routing `zRoute`/`zroute`,
  `pipePoly`, Mario pipes, arrowheads + line trimming, `midOfPoly`, containment/`snapSide`, auto see-through,
  block types, legend) — whenever one changes, the other changes in the same edit. The `.svg` files are
  generated: **never edit an `.svg` by hand**; edit the `.json` / `.js` / `.py` and let the pre-commit hook
  re-render (FR18/FR21). After every `flow.js` edit run `node --check flow.js`. ~~Note the hook re-renders
  but leaves the new `.svg` **unstaged** — stage them into the same commit.~~ *Changed since:* FR21 as built 2026-12-17 — the hook
  stages each diagram's picture itself, drawn from the staged JSON.
- **FR84. (PROPOSED by Claude, not yet requested or built) Don't let a stale tab overwrite newer JSON.**
  Seen in practice: Claude added fields to `setup-map.json` while an editor tab that had loaded the OLDER
  file was still open; its 💾 save silently wrote the old content back and dropped Claude's change (FR10's
  shared-file round-trip). Proposal: the page remembers the file's content hash (or mtime) at load; `dash`'s
  write endpoint rejects a save whose base hash ≠ the file on disk, and the page then offers *reload* or
  *overwrite anyway* (or FR11 live-reload makes the tab pick up disk changes before the user edits).
  Until built: **reload the editor tab after Claude edits a diagram, before saving.**
- **FR85. Drill-down must actually open, and the "compare routes" link lives on The internet.** A box with a
  `childDiagram` opens it by **single-clicking its "⊕ open" link** (pointer cursor + underline on hover) or by
  **double-clicking the box** — in edit mode too. (Regression: neither did anything, because every press
  re-renders and replaces the node's element, so the browser's `dblclick` never reached the node, and node text
  had `pointer-events: none`. The double-press is now detected in `pointerdown`, 400 ms window; a double-press on
  a box with no sub-diagram still relabels it.) The free-floating "▸ Compare all 6 routes (pipes)" box
  (`seeroutes`) in `setup-map` was removed — it looked like a step in the setup flow and the install cable ran
  through it. Its link moved onto **The internet** (`inet.childDiagram = "tunnels"`), which is the question that
  drill-down answers (how the internet reaches the box), so `tunnels` stays reachable from the root.
- **FR86. Canonical positions: one object has ONE position in every view (toggle state) it appears in.**
  Moving a box in one toggle state moves it in all other states that show it — e.g. *Your computer*, *Your
  home router*, *Your new private server*, *The internet*. The data model already guarantees this (a node has
  one `x`/`y`; `showWhen` only hides it), so **one concept must be ONE node**, never per-state copies. Allowed
  exception: a deliberate per-state *nesting* (`containerWhen`, e.g. the server sits inside *Your computer*
  only for the VM install — see FR91). *Done:* *Buy a domain* existed three times in `setup-map` (`cfbuy` / `v6buy` /
  `pfbuy`, one per reach option, at different spots) → merged into ONE red node `buy` (shown for reach
  cloudflare / ipv6 / portfwd; red = costs money; the cloudflare and port-forward arrows now start from it). The `tunnels`
  drill-down keeps its own copies of server/router/internet/friend on purpose (separate Mario-style layout).
  *Changed since:* FR113 — items can be added / deleted per view, so some notes exist as per-view copies (`v6block1`…`13`); FR119 —
  on IPv6 / port-forward the bought domain is the phonebook `pbook`; `buy` shows for Cloudflare only.
- **FR87. Hold Shift = see every view at once, with an overlap check.** While **Shift** is held (on its own,
  in normal editing or while dragging a box; while Ctrl-drawing an arrow or dragging an arrow's end it stays
  FR81's "exact spot" instead), the editor overlays **all reachable toggle states** of the diagram
  (dependent option lists respected, e.g. 50 for `setup-map`): every box position and every line/pipe that
  exists in some *other* state is drawn **dashed/translucent** on top of the current view, and every pair of
  boxes that **overlaps in a state where both are shown** is outlined **red** (containers and their nested /
  edge-snapped children don't count). The status bar lists the overlapping pairs with a state where each
  happens (`you × relayTS (cable·0a·tailscale +9)`) or says *✓ no boxes overlap in any state*. It updates live
  while dragging a box with Shift held, so a move in one configuration can be checked against all others.
  Releasing Shift (or the window losing focus) hides it again. View-only; never saved.
- **FR88. Real CLI recordings on the laptops' screens, with a player (as it is now, accepted 2026-12-17; first asked as a
  recording that travels along the diagram and is scrubbed by dragging — see the end).** *The first ask:* for the install wizard (`setup-flow.md`, *deleted 2026-12-17*) the user wants
  to **see how each question is answered**: a **small rectangular box showing the CLI** (a "gif" of the
  terminal) that **moves along the pipes / diagram blocks and lines**; when it sits at a specific question's
  node it shows what happens for that question. **Dragging the box up/down the path rewinds / fast-forwards**
  the recording according to its position along the trajectory. The recordings must be **real, not
  synthetic**, tied directly to the diagram and **regenerated when the code changes**; a **CLI check /
  pre-commit hook verifies that the diagram's nodes and paths still line up with the real CLI** (the questions
  it asks, in order). A node may show **more concise, guiding or illustrative text** than the literal CLI
  question, so the node↔question mapping must allow that (the mapping is what's verified, not identical text).
  The wizard steps correlate strongly with the `setup-map` pipes for the chosen toggles (e.g.
  `setup-map;method=usb;net=ua;reach=onion`), so the wizard view should either **reuse the chosen
  configuration and go one level deeper** to show its setup questions, or **lay the question information on
  top of the existing diagram** — the user asked for a plan comparing these before building.
  *Added (user, when switching this work to the Fable model):* the connection between the **code and the CLI
  recordings must be hard-enforced**, with **perfect timing** while the box slides / is dragged across the network /
  diagram / pipes (position ↔ recording time stays exactly in step); **no synthetic data** ever; and when the code is
  updated, running the **update scripts / CI pipeline regenerates the recordings ("gifs") automatically**. Design
  spec: `docs/superpowers/specs/2026-10-25-cli-replay-design.md` (awaits the user's decisions; not built) *(deleted 2026-12-17)*.
  **What holds now:** the real recordings (reqs 219 / 221) play on the laptops' screens (FR170); a click opens a player with a
  draggable bar and chapters (FR193 / FR195 previews). The recordings are made by `./dash record all`, and each `./dash run`
  records itself — not by CI. There is no CLI box travelling along the pipes, and no check of nodes against the CLI's questions;
  the spec (`docs/superpowers/specs/2026-10-25-cli-replay-design.md`) was never built and is deleted (2026-12-17).
- **FR89. Devices are drawn as their icon; arrow icons are large.** A box with `nodeType: device` and an
  `icon` (laptop, phone, router, server, cloud/internet, relay, Tor relay, …) is drawn **as that icon** — a
  pictogram scaled to fill its box, the name underneath (with a dark halo so it stays readable over lines) —
  **no rectangle**, so a viewer sees *what kind of device* it is at a glance. The (invisible) box still sets
  the size, anchors edges and is the drag/resize/snap target; selecting it shows a thin outline. **Exception:**
  a device that currently **contains** other boxes (Tor network + relays, the router holding the port-443
  gate, *Your computer* holding the VM) keeps its box, because a pictogram can't visibly hold children; its
  icon grows 24→34 px. The legend's device row shows a pictogram. **Arrow icons:** the kind icon on a plain
  arrow (cable/ethernet, wifi, USB, tunnel, Tor) is a **30 px icon on a dark round badge** ringed in the arrow's
  colour, centred ON the line (was an 18 px grey icon beside it); the arrow's label moves above the badge
  with a halo. Mirrored in `docs/gen_flow_svg.py` (`picto_geom`, `EBADGE`, `HALO`).
  *Changed since:* FR179 — the legend has no device row; FR174 — a USB line loses its badge ring, the stick is its sign (the 30 px
  badges on cable, wifi and tunnel lines remain, `EBADGE`).
- **FR90. Four line types, told apart by pattern, with a line legend top-right.** Every line says what it
  MEANS via `edge.role` ∈ `link` | `tunnel` | `action` | `info` (pattern, not colour — colour stays the route's
  own, FR59; it also survives greyscale / colour-blindness):
  - **link** — the two devices are *physically connected* (cable / wifi / USB): thin solid line (wifi dashed),
    **no arrowhead** (traffic goes both ways), the medium's badge on the line (FR89).
  - **tunnel** — a *route that carries traffic* between devices: always drawn as the Mario pipe (FR52).
  - **action** — *someone does this, to that*: thick dashes with an **open chevron** head, pointing from who
    acts to what changes (e.g. *Your computer → manual work → Open port 443*).
  - **info** — *information that must go in or come out* (a name, key, token, DNS record): round **dots** with
    a filled head and a **document badge** on the line (e.g. *Buy a domain → server*, *friend → DuckDNS name*).
  Missing `role` is derived (`pipe` → tunnel, cable/wifi/usb/lan → link; otherwise the old plain arrow), but
  every edge in all diagrams now carries an explicit role. The **arrow box** gets a **type** row (link /
  tunnel / action / info) that switches a line's type (tunnel ⇄ pipe kind); a link hides the direction row.
  The **legend** (top-right) now has two sections — *BOXES* (FR82/89) and *LINES* — each shown only when the
  diagram uses it; `fit` keeps its band free. A *needs / depends on* type was considered and folded into
  *info* (what's needed is almost always a piece of information). Mirrored in `docs/gen_flow_svg.py`
  (`LINE_ROLES`, `role_of`, `line_dash`, `chevron`, two-section `legend_svg`); new `doc` sprite in
  `docs/icons.svg`.
  *Changed since:* FR179 — the legend holds only the cost colours (no BOXES / LINES sections); FR180 — info lines lose the document
  badge; FR182 — an action line is solid with its open V, an info line stays dotted.
- **FR91. A box may have a different position in specific views: *Your new private server* is OUTSIDE *Your
  computer* everywhere, but INSIDE it for the VM install.** Done with conditional nesting: `server.container =
  "you"` + `containerWhen = {method: ["vm"]}` → in the VM view it sits inside the computer at `cdx`/`cdy`; in
  every other view it is free at its own `x`/`y` (now centred below the computer, clear of other boxes). The two
  positions are independent: dragging it in the VM view only moves it **within** *Your computer* (changes
  `cdx`/`cdy`, never `x`/`y`); dropping it outside the computer there **snaps it back** with a status hint
  (instead of silently dropping the VM-only condition, which is how it got lost — a drag out and back in the VM
  view made the nesting unconditional, so the server sat inside the computer in every view). Dragging it in any
  other view only moves its free `x`/`y`. Un-nesting is deliberate: ⊏ contain. The Shift overlay (FR87) shows the
  other position as a dashed ghost.
  *Changed since:* the server stands to the right of the computer, not centred below it (the nesting and the snap-back are as
  described).
- **FR92. A line can attach to ANY side of a box — including the far side — wrapping round it; lines touch a
  pictogram's drawn icon.** (Regression report: on `setup-map;method=usb;net=ua;reach=portfwd` the *Buy a
  domain → A friend's phone* line could not end on the phone's right-edge midpoint — it snapped to the top/
  bottom-right corner — and its last vertical segment could not be dragged further right than the box's right
  edge, so it could never get the extra bend to wrap round.) The route model only knew the side *facing* the
  other end plus a top/bottom "stub" clamped to the box's width. Now: (a) attaching an end to a point on the
  **far side** routes over/under the box (the side nearer the other end), past its far edge, and back in
  horizontally/vertically at **exactly** that point; (b) dragging the stub segment **past** the box's edge
  (|`ss`|/|`es`| > half the box) no longer clamps — it gains one more 90° bend into that side; the new offsets
  `sf`/`ef` set where it enters along that side (0 = midpoint; draggable; *reset route* clears them). (c) For
  **pictograms** (FR89) every line, its attach/snap points and the attach highlight use the **drawn glyph's
  outline**, not the invisible box — each sprite in `docs/icons.svg` carries its measured outline as
  `data-bbox` (24-grid, incl. half the stroke), read by both `flow.js` (`anchorBox`) and `docs/gen_flow_svg.py`
  (`anchor_box`), so an arrow tip lands ON the phone, not ~50 px beside it. The box still does drag / resize /
  nesting / snapping. Mirrored in `docs/gen_flow_svg.py` (`zroute` stub/wrap, `anchor_box`).
- **FR93. Tunnels run THROUGH the home router; port-forward opens a port IN it.** (User: on
  `setup-map;method=cable;net=0b;reach=tailscale` the tunnel must go *from your new private server THROUGH the
  router to Tailscale, then from Tailscale to the internet* — the same for Cloudflare, direct IPv6 and .onion;
  only port-forward shows a small interruption in the middle of the router icon with an icon of a port being
  opened.) New edge fields: **`via`** = boxes a tunnel passes *through* — the route is one continuous pipe
  a → into each via box → across its centre → out towards the next box (hidden via boxes are skipped, e.g. no
  router for the VM install); if it would leave a via box on the side it entered (a dead end, not "through"),
  that leg turns 90° and leaves on the other axis. **`gate`** (a via box) = the pipe is **broken open** at that
  box's centre and an **open-port badge** (new `port` sprite: a network socket) sits in the gap, drawn above the
  device icon. A through-route's label sits on its longest straight stretch; its shape follows the boxes (drag
  the boxes, or drag an end onto another box; segment-dragging came later — FR95). Data: `e_ts_up` / `e_cf_up` /
  `e_tor_up` / `e_v6` now start at the server with `via: ["router"]`; the two-piece port-forward route
  (router → gate box → internet) became ONE pipe `e_pf_b` server → internet, `via` + `gate` router. The
  *Open port 443 by hand* action box left the router (it's beside it, with an **action** line into the router),
  so the router is a clean pictogram in every view. The Tailscale / Cloudflare relays and the Tor network (and
  the *.ts.net note) were moved into the gap between router and internet — they overlapped the router, so
  "through the router, then to the relay" couldn't read; `e_tor_run`'s stale route offsets were cleared. Also
  fixed: an edge attached to a spot ON a pipe used the pipe's box-route, not its drawn (pictogram, FR92) route.
  Mirrored in `docs/gen_flow_svg.py` (`through_box`, `route_axis`/`_H`, `gate_split` *(deleted 2026-12-17, with flow.js `gateSplit`: unused)*, `longest_mid`).
  *Changed since:* FR118 — every tunnel crosses the router as a gatehouse (`gate: router`): port forwarding opens the fire wall +
  port 443, direct IPv6 the fire wall, Tailscale / Cloudflare / Tor run in the lane over the shut gates; the `port` badge is gone.
  The *Open port 443 by hand* box (`pfgate`) became the lower half of the red note `pfwarn` (2026-10-26); its line `e6` ends on the
  port 443 window.
- **FR94. Pan position and zoom are remembered across saves and page loads.** Each diagram's view
  (`x`/`y` pan + zoom `k`) is stored **per browser** in `localStorage` (`flow.view.<diagram-id>`), written
  ~250 ms after any pan / zoom / fit — never in the diagram JSON (it is a viewer preference, not diagram data, so it
  never shows up in diffs). Opening a diagram — page load, reload, the picker, a breadcrumb, a drill-down — restores
  its remembered view; **⤢ fit** is only used when nothing is remembered yet, and pressing ⤢ fit makes the fitted
  view the remembered one. Saving never changes the view. Each diagram keeps its own view. Storage failures
  (private window, blocked site data) silently fall back to fit. `tools/shot_flow.py` is unaffected (fresh
  browser profile + it clicks ⤢ fit).
  *Changed since:* FR190 — only a pan or zoom YOU make is remembered, stamped with the start of `./dash serve`; a new start opens
  every diagram fitted again, and ⤢ fit forgets the remembered view instead of storing the fitted one.
- **FR97. Undo / redo.** **Ctrl+Z** (⌘Z) undoes the last change to the diagram; **Ctrl+Shift+Z** or **Ctrl+Y**
  redoes it; toolbar buttons **↶ / ↷** do the same (with hover help, FR73). One *gesture* is one step: a whole box
  drag / resize / drop-snap, an edge drag or re-attach, a Ctrl-drawn arrow, a button / prompt action (label, icon,
  type, line type, contain, show-when, toggles, delete …), and a continuous slider or colour-picker drag in the arrow
  box all undo in ONE press. History is per diagram (cleared when another diagram is opened), up to 200 steps; a
  new edit after undoing clears the redo list. Undoing back to the last saved state clears the unsaved-changes
  marker. Shortcuts work while an arrow-box slider/picker has focus; in a text field the browser keeps its own
  undo. Only diagram data is undone — not the toggle state, pan/zoom (FR94) or selection. Implemented as JSON
  snapshots recorded in `markDirty` (the single funnel every edit already goes through) and committed when the
  gesture ends.
- **FR95. Every segment of a through-route (FR93) can be dragged, and you pick where it enters / leaves each via box.**
  (User: on `setup-map;method=wifi;net=w1;reach=onion` the Tor pipe server → router → Tor could not be moved —
  neither its horizontal run out of the router nor its vertical run from the server down into it — and *let me pick
  the entry and exit points of the tunnel through the router, whilst still keeping them going through the router*.)
  A through-route is one leg per pair of consecutive boxes (a → via… → b); each leg drags exactly like a plain route
  (FR79: a run sideways = shift its attachment along the side, past the side's extent = one more bend; elbow = `mo`;
  a run dragged level with the other end snaps straight). Dragging the run next to a via box therefore moves where
  the pipe **enters / leaves that box** — it always still crosses the box's centre (the part *inside* the box is
  not draggable; the status bar says to grab it just outside). Storage: the route's own start / end offsets stay
  top-level (`so`/`ss`/`sf`, `eo`/`es`/`ef`, as before — also what the end handles set); everything else lives in
  **`legs["<from>><to>"]`** (e.g. `legs["router>tn1"].so` = where it leaves the router), keyed by box ids so a view
  that hides a via box (VM: no router) simply ignores that leg's offsets. Empty entries are dropped (an untouched
  route saves byte-identically); *reset route* clears `legs` too. The arrow box now opens beside the line wherever it
  would otherwise cover any segment (it covered the vertical run, so a second drag was impossible). Mirrored in
  `docs/gen_flow_svg.py` (`leg_offsets`; `pipe_poly` gets via `(id, box)` pairs) — editor ↔ renderer verified
  point-for-point on the dragged Tor route.
- **FR96. The arrow box names the line, and puts it in front of or behind the boxes.** (User: *give an identifier
  for the line so I can refer to it easily with you, in the box that sets head and width; also add an option to that
  box to move the line (including its arrowhead) to the front or back, w.r.t. the object it crosses and/or attaches
  to.*) The arrow box's first row is **line `<id>`** (the edge's `id`, e.g. `e_tor_up`) — click it to copy the id
  (dragging the box from there does not start a move). A **layer: back | front** row: **back** (default, no field
  saved) draws the line under every box, as before; **front** saves **`z: "front"`** and draws the whole line —
  pipe, wire, arrowhead / chevron, badge, label — above every box (so it also becomes grabbable where it crosses
  one) and above the open-gate badges (FR93/FR100 — changed by FR102), still under the selection handles. Mirrored in `docs/gen_flow_svg.py` (a
  `front` buffer emitted after the boxes and the gate badges) — verified live: DOM order flips router ↔
  `e_tor_up` and back, and `z` is removed again on *back*.
- **FR98. The arrow box keeps the spot you dragged it to — per line, saved with the diagram.** (User: *if I click a
  line and move its line label box (width and head), ensure the position of that box is saved so that if I click
  away and reclick the line, it puts the box in the same position I left it; also include this info in the save.*)
  Dragging a line's arrow box (FR78) stores its top-left as **`edge.bp = {dx, dy}`** — an offset from the line's
  midpoint in **diagram units** — so re-selecting that line (after clicking away, reloading, or on another
  machine after a save) puts the box back exactly there, and it stays at that spot on the line when you pan, zoom
  or move the boxes. Each line remembers its own spot; a line without `bp` uses the automatic spot that keeps
  clear of the line (FR95). The position is part of the diagram JSON (saved, deterministic, rounded to whole
  units), marks the diagram changed, and one box drag is one undo step (FR97); **double-click** the box's
  background = back to the automatic spot (also saved + undoable). A plain click on the box is not a move.
  Editor-only — the static snapshot draws no arrow box.
- **FR99. A device drawn as an icon is selected by, and resized at, its icon — not its larger layout box.**
  (User: *make the hitbox of the router smaller so that its selection edges are on the edges of the router icon.*)
  For every pictogram device (FR89) the **click area, the selection outline and the 8 resize handles** use the
  icon's **drawn outline** (its measured `data-bbox`, the same outline lines attach to — FR92), so clicking empty
  space beside the icon no longer selects it and the dashed outline hugs the icon. Dragging a handle **scales the
  icon evenly** from the opposite edge (a side handle by that side, a corner by the larger of the two), and the
  layout box is set to hug exactly the icon square plus its label, so outline, icon and box stay in step (works
  for a nested pictogram too, via `cdx`/`cdy`). One resize = one undo step (FR97). Moving, snapping and nesting
  still use the layout box. Editor-only (the snapshot draws no selection).
- **FR100. The open port is a barrier gate you can move inside the router; arrows attach to the gate itself.** (User:
  on `setup-map;method=wifi;net=w1;reach=portfwd` *look at how the action line attaches to the port-open icon — allow
  me to move the gate-open icon within the router, use the gate-open icon in `images/` to visualise it, and ensure
  the arrow still attaches to the moved gate icon and not to the router*.) The FR93 open-port badge now shows a
  **boom barrier with its arm raised** (new sprite `ic-barrier` in `docs/icons.svg`, redrawn after
  `images/open-gate-clipart-4.png` — that PNG is a watermarked stock icon, so it is not embedded). **Drag the badge**
  to move the gate anywhere inside its box (the gate box's drawn outline, FR92; the badge always stays fully
  inside): stored as **`gx` / `gy`** on the pipe = offset from the box's centre (absent = centre); a click without
  moving still selects the pipe. The pipe crosses the box **through the gate** (not the centre) and is broken open
  there. An arrow end can attach to the gate: **`toOn` / `fromOn` = `"<pipe>:gate"`** — the end lands on the
  badge's outline and follows the gate when it moves; dropping an arrow end on (or next to) a badge snaps to it.
  Data: `e6` (*Open port 443 by hand* → port) now uses `toOn: "e_pf_b:gate"` — before, it was pinned to a pipe
  elbow (`c3`) that only happened to be beside the badge. Mirrored in `docs/gen_flow_svg.py` (`gate_point` *(deleted 2026-12-17: unused)*,
  `through_box(…, c)`, `pipe_spot_box` key `gate`) — editor ↔ renderer verified point-for-point for `e_pf_b`
  and `e6` after moving the gate.
  *Changed since:* FR118 — no movable gate badge: the router has a fire-wall window and a port 443 window; `gx` / `gy` / `gr`
  retired; `toOn "<pipe>:gate"` ends on the port window (`:firewall` on the fire wall); `e6` starts at the red note `pfwarn`.
- **FR101. *Buy a domain* and *DuckDNS* are either/or — a Name toggle picks one.** (User, on
  `setup-map;method=wifi;net=w1;reach=portfwd`: *port-forward with a registrar domain doesn't give a DuckDNS name,
  right?* — correct: DuckDNS is the free alternative to buying a domain, usable for **both** direct routes
  (port-forward = A record → your public IPv4; direct IPv6 = AAAA → the server), never for a Cloudflare tunnel (no
  NS delegation; `tools/add-cloudflare.sh` says the same). The diagram showed both boxes at once, each with a line to
  the friend's phone, so it read as "you need both".) New `setup-map` toggle **`name`** = *Buy a domain* (`buy`,
  default) | *DuckDNS (free)* (`duckdns`), offered via `optionsWhen` per Reach: IPv6 + Port-forward → both;
  Cloudflare → *Buy a domain* only (shown, so the view says a real domain is needed); Tailscale / .onion → *n/a*
  (those give you a name). `buy` shows only with `name=buy`; `duck` + `e_duck` only with `name=duckdns`; new info
  line **`e_duck_srv`** DuckDNS → server *name + token (keeps it pointing at you)* (the DuckDNS counterpart of the
  registrar's line to the server). The port-forward warning now says *(router + domain name)* instead of *(router +
  registrar)*, true for both choices. A URL with a name that the Reach doesn't offer falls back to the default
  (`reach=cloudflare;name=duckdns` → `name=buy`).
  *Same slot (user: make the Buy-a-domain and DuckDNS-free boxes the same position and size):* because the Name toggle
  shows exactly one of them, both boxes share ONE position and size — 244×85 at (747, −134), centred where *Buy a
  domain* was and sized for DuckDNS's three text lines — so switching the toggle swaps the box in place.
  *Changed since:* FR107 — Cloudflare also offers Free *.trycloudflare.com; FR119 / FR121 / FR122 — Buy a domain (`pbook`) and
  DuckDNS are animated phonebooks in one shared slot (262 × 140); your friend looks the name up through The internet; `e_duck_srv` =
  server → book, *your server updates its own entry*.
- **FR102. A front arrow's head is never hidden by the gate or the box it ends at; the gate is resizable.** (User:
  *line e6's arrowhead, when I click to front, seems to be behind the router icon and behind the gate icon; I want
  to be able to resize the gate icon.*) Three parts:
  1. **Layer order:** *front* lines (FR96) are now drawn above the open-gate badges too (boxes → gate badges →
     front lines → handles), in `flow.js` and `docs/gen_flow_svg.py`.
  2. **Routing — an elbow dragged past the target never doubles back into it.** The cause was `e6`'s elbow (`mo`),
     tuned for its old target: it landed *inside* the gate's extent, so the route turned back into the gate and the
     head sat under the badge. Rule (both renderers, `zRouteSegs` / `zroute`): when the elbow lands within a box's
     extent along the main axis, the line ends on the **side of that box it runs into** (same for the start box).
     Checked over every toggle state of every diagram: only `e6` (now enters the gate from the left, head
     visible), `e_wifi` (looks identical — the part that used to double back was hidden behind the router icon) and
     a ~3 px line in the VM view (`e5`) change.
  3. **Gate size:** the arrow box of a gated pipe has a **gate** slider (10–60) = the badge's radius, stored as
     **`gr`** on the pipe (absent = 20). It sizes the badge and its barrier icon, the gap in the pipe, how close
     to the box edge the gate can be dragged (FR100), and where an arrow on the gate lands — the arrow follows the
     resized gate. Verified live (head drawn above the badge, gate 20 → 40, arrow tip moves out with it) and
     editor ↔ renderer point-for-point.
     *Changed since:* FR118 — the gate badge and its size slider are gone (the gates are windows of the router); the elbow rule and
     front-line layering stand.
- **FR103. An action / information line's COLOUR says what it costs you; the legend explains it.** (User: *red lines
  should be for things you need to do that cost money; orange lines for things you need to do at an intermediary /
  some non-decentralised entity you depend on, like DuckDNS, Cloudflare, Tailscale etc.; yellow lines for actions
  that do not cost money and aren't at a centralised entity, like configuring your router. It is the same for
  getting information (lines). Add this to the legend and implement it in the drawings.*) New edge field
  **`cost`** ∈ `paid` (**red** `#e5484d` — costs money, e.g. buying a domain) | `central` (**orange** `#f97316` — at /
  from a company you depend on: Cloudflare, Tailscale, DuckDNS …) | `free` (**yellow** `#eab308` — free and in your
  own hands, e.g. opening a port in your own router). Applies to **action and information lines** (FR90); links and
  tunnels keep their own meaning/route colours (FR59). When several apply, **money wins**. An explicit `color`
  still overrides; choosing a cost in the arrow box removes a hand-picked colour so the meaning shows. The
  **legend** gets a third section *LINE COLOUR — ACTIONS + INFO* (shown only when a diagram uses it); the
  **arrow box** gets a **cost** row (€ money / company / free / –, hidden for links and tunnels). Data: the
  domain-buying lines are red (*Your computer → Buy a domain*, *Buy a domain → Cloudflare / server / friend*, *→
  manual work (router + domain name)*); DuckDNS / Tailscale / trycloudflare name lines orange (they were drawn red
  before — DuckDNS is a company you depend on); *open port 443 → the router's gate* yellow; the install /
  overview steps on your own machines yellow; the overview's *public URL* orange (the recommended route,
  Tailscale, hands it out). Mirrored in `docs/gen_flow_svg.py` (`COST`, `line_color`, legend section).
  *Changed since:* FR179 / FR183 — the legend is only these three colours, solid, one word each (costs money · a company · free,
  yours), in the side pane; FR192 — warnings take the same colours. *→ manual work (router + domain name)* (`e5`) is yellow (free,
  in your own hands), not red as listed above.
- **FR104. ⌖ Anchor: one box stays on the same screen spot in every view and diagram.** (User: *a button that allows
  one to center the views based on a specific item — default w.r.t. your new private server;* then corrected: *I mean
  center it to the position the item is. So you select an item, and then press center and all of the diagrams that
  contain that item are centered with the center of gravity of that item on the same position in the screen (their zoom
  levels may still be whatever they were). Don't put it in the legend, put it in the Install / Network / Reach / Name bar,
  and don't include the dropdown.*) A **⌖ button at the end of the toggle bar** (no dropdown, nothing in the legend):
  **select a box, press ⌖** → that box's **current spot on screen** becomes the anchor. From then on **every view**
  (each toggle combination) and **every diagram** that contains a box with that id (e.g. the *tunnels* drill-down's own
  *server*) is panned so the box's centre — a pictogram's drawn icon (FR92) — lands on exactly that spot, each view
  **keeping its own zoom** (FR94). It is applied when you switch a toggle and when a diagram opens, so e.g. the server,
  which moves into *Your computer* for the VM install (FR91), no longer jumps on screen. While active the ⌖ button is
  highlighted and its hover help + the status bar name the anchored box (icon-only, so the bar stays one line — FR105). **Nothing selected = the default, *Your new private server***; while anchored,
  **⌖ with nothing selected (or with the anchored box selected) releases it**.
  Panning by hand still works; the next toggle switch puts the box back on its spot. The anchor (box id + screen spot)
  is per browser (localStorage), never in the diagram JSON, and survives reloads. Hover help explains it (FR73).
  *Changed since:* FR112 — a pan / zoom moves the anchor spot with it, so the next toggle no longer puts the box back.
- **FR105. The toggle bar (Install / Network / Reach / Name) is one line whenever it fits.** (User: on
  `setup-map;method=wifi;net=w1;reach=onion` the bar was 3 lines high, on `…;reach=portfwd;name=buy` only 1 — with
  *more* in it.) Cause: an unavailable toggle shows *— n/a* in a `.empty` span, and the page's generic `.empty`
  placeholder style (24 px vertical padding, block) made that one item 64 px tall. `#togglebar .empty` now has no
  padding and is inline; each toggle group is `flex: none; white-space: nowrap`, so a group never breaks inside
  itself and the bar wraps whole groups onto 2…N lines only when the window is too narrow. Verified: 35 px (one
  line) at 1600 px wide for onion, port-forward and VM; at 700 px it wraps to two lines.
- **FR106. 🔨 Fix a box's position everywhere.** (User: *add another button (hammer & nail icon) that fixes all positions
  of that icon across the visualisations — except for the VM private-server-in-computer thing; then just do it for the
  majority configuration group, so in that case for the non-VM install.*) A **hammer-and-nail button** (new `hammer`
  sprite) next to ⌖ in the toggle bar (FR104): **select a box, press 🔨** → its position **and size** are copied onto the
  box with the **same id in every other diagram** (e.g. *server / router / internet / friend* in the *tunnels* drill-down),
  written straight to those files through the dash write-API. *Across the visualisations* means across the OTHER diagram files:
  within the setup map a box already has one position in every view (FR86), so 🔨 changes nothing there. *(As it is now, accepted
  2026-12-17.)* The copied position is the one the **majority of views** use: the box's free `x`/`y`; a **conditional
  nesting** (`containerWhen` — the server inside *Your computer* for the VM install, FR91) is the exception and is **left
  alone** in both diagrams. An always-nested box copies its offset inside its parent, only where the other diagram nests
  it in the same parent; a box nested differently there is skipped and named. The status bar lists the diagrams changed /
  already equal / skipped. Not undoable with Ctrl+Z (it writes other diagrams); needs `./dash serve`. Icon-only (its
  hover help explains it, FR73), so with ⌖ the toggle bar still fits on one line (FR105; checked at 1600 and 1366 px).
- **FR107. Free names are a choice with their limitations shown: *Free \*.trycloudflare.com* and *DuckDNS*.**
  (User, on `setup-map;method=usb;net=ua;reach=cloudflare;name=buy`: *give the choice button for "free
  \*.trycloudflare.com" and indicate a warning with any limitations if it is chosen — duration, MB throughput or
  anything; add that warning for free DuckDNS as well.*) The `name` toggle (FR101) gets a third option
  **`trycf`** = *Free \*.trycloudflare.com*, offered only for Reach = Cloudflare (Cloudflare → *Buy a domain* |
  *Free \*.trycloudflare.com*). The existing `cffree` box now shows only with `name=trycf` (no longer beside *Buy a
  domain*), relabelled *(random name, no account)*. Two red **warning** info boxes (⚠, like the port-forward one):
  - **`trywarn`** (Cloudflare + trycf), from Cloudflare's own Quick-Tunnel docs: for **testing only**; **random
    name that changes on every restart** (shared links stop working); **no uptime guarantee**; **max 200
    requests at once** (more → error 429); **no SSE** (live push updates); **no bandwidth or time cap is
    published** — so no MB/duration limit is claimed. *Changed since:* the box also names the free plan's limits that bind every
    Cloudflare way in (100 MB uploads, a request cut off after 125 s, no UDP) and is in the quick-tunnel stories' first steps (FR160).
  - **`duckwarn`** (IPv6 / Port-forward + duckdns), from duckdns.org's FAQ/spec: **volunteer/donation-run, no
    uptime guarantee**; only *yourname.duckdns.org* (no own domain); **one TXT value at a time** (certificates
    issued one name per step); **~5 names per account** (reported by third parties, not on duckdns.org — marked
    "reported"); IPv6 is **not auto-detected** (the server must send it).
  Verified live: each Reach shows only its own options/boxes, an unavailable name in the URL falls back
  (`reach=portfwd;name=trycf` → `name=buy`), the toggle bar stays one line (FR105), no overlaps.
  *Changed since (later):* FR122 — `cffree` is gone (the phonebook `trybook`); FR184 — `trywarn` is the user's reviewed card (Random
  name · No promise · Size · No video calls · One name); FR183 / FR192 — `trywarn` and `duckwarn` are orange cards in the side pane,
  not boxes in the drawing.
- **FR108. The *Free \*.trycloudflare.com* box is orange and wired like *Buy a domain*.** (User, on
  `setup-map;method=usb;net=ua;reach=cloudflare;name=trycf`: *make it orange and add the lines from your computer,
  to the private server and to the phone like in buy a domain* (`…;name=buy`).) New box colour **`orange`**
  (fill `#2a1a0c`, stroke `#f97316` = the FR103 *central* line colour: *at a company you depend on*) in both
  `flow.js` `PALETTE` and `docs/gen_flow_svg.py` `PALETTE` (also offered as a swatch); `cffree` uses it. Three
  new lines mirror `buy`'s, but coloured **`cost: "central"`** (orange — it's free but at Cloudflare) instead of
  `paid` (red): **`e_try_you`** your computer → box (action, like `e8`), **`e_try_srv`** box → server (info, like
  `e7`), **`e_try_friend`** box → friend's phone (info, like `e4`); their route offsets were copied from the
  `buy` lines (the box sits where *Buy a domain* does), so both views look alike. They follow the box's
  visibility (Cloudflare + `name=trycf` only). Verified live side by side with the `name=buy` view.
  *Changed since:* FR122 — replaced by the orange ⚡ phonebook `trybook` (`e2` *Cloudflare writes a random name*); `e_try_friend`
  runs book → The internet; `cffree`, `e_try_you`, `e_try_srv` are gone. The `orange` box colour stays.
- **FR109. Tailscale's free name is wired the same way, in orange.** (User, on
  `setup-map;method=usb;net=ua;reach=tailscale`: *add the same lines from your computer, private server and friend
  phone for tailscale — also orange.*) The `tsname` box (*Free name: \*.ts.net (nothing to buy)*) is now
  **orange** (FR108) and sits where *Buy a domain* / *Free \*.trycloudflare.com* sit (it was tucked under the
  Tailscale relay; it only shows in Tailscale views, so no other view moves). Three new **`cost: "central"`** lines
  copy the trycloudflare ones (FR108): **`e_ts_you`** your computer → name box (action), **`e_ts_srv`** name box →
  server (info), **`e_ts_friend`** name box → friend's phone (info). `e3` (Tailscale relay → name box) stays.
  Verified live: the Tailscale view now reads like the Cloudflare and Buy-a-domain views.
  *Changed since:* FR122 / FR123 — `tsname` replaced by the phonebook `tsbook` (`e3` *Tailscale writes your name*); `e_ts_you` /
  `e_ts_srv` run through the auth-key box `tskey`; `e_ts_friend` runs book → The internet.
- **FR110. The legend can be moved and reshaped, and remembers where you put it.** (User: *allow people to move the
  legend, store its position; allow people to reshape the legend (use line-wrap); block if it doesn't fit.*)
  **Drag** the legend anywhere on the canvas (kept inside it, also after a window resize). **Drag its corner grip**
  to reshape: labels **wrap** to the width, and each section (caption + its rows) flows into a **new column** when
  the legend is made wide and short. **Blocked if it doesn't fit**: a size at which anything would overflow is
  refused — width and height are tried separately so the corner slides along the limit, otherwise the last shape
  that fit stays (red outline while blocked); e.g. it can't get narrower than its longest word.
  **Double-click** = back to the default top-right spot and natural size. Spot + shape are remembered **per
  browser and per diagram** in `localStorage` (`flow.legend.<diagram-id>`, like the FR94 view) — never in the
  diagram JSON, so it is a viewer preference that can't collide with saves; a remembered shape that no longer fits
  (more legend rows later) falls back to the natural size. The static SVG legend (`docs/gen_flow_svg.py`) is
  unchanged. Verified live: move, wide+short (3 columns), narrow (labels wrap, stops at 174 px), blocked shrink,
  survives reload, other diagrams keep their own default, double-click resets.
  *Changed since:* FR183 — gone: the legend is a small fixed key in the side pane (FR191: at its bottom, with the warnings); no
  dragging, reshaping or remembered spot.
- **FR111. Tailscale gets a limitations warning too.** (User, on `setup-map;method=cable;net=0a;reach=tailscale`:
  *add the warning box if it should have one.*) New red ⚠ info box **`tswarn`** (all Tailscale views, at the
  `trywarn` spot — they never show together), from Tailscale's Funnel docs (kb/1223) + this project's findings:
  needs a **Tailscale account** (Google/GitHub/… login) — at a company; the name is
  **`<machine>.<tailnet>.ts.net`**, no own domain; **one name only → the app's API, not the cloud. / git. /
  matrix. / meet. services** (handover 11: single-hostname tunnels serve the API only); **bandwidth limits (not
  published)**, still **beta**; a new name can take **~10 min** to work (DNS); **reinstall → new name, old links
  stop working** until the box keeps its Tailscale state (handover 13 node-sprawl). Verified live, no overlaps.
  *Changed since:* its text is FR160's (the Personal plan: 6 users, devices unlimited, $8 / $18 a user a month above it; the three
  public ports, HTTPS only; the relay can't read the traffic; the reinstall line is gone — the stories tell it) and it is in the
  Tailscale stories' first steps, so step mode shows it (FR160).
  *Changed since (later):* FR123 / FR160 / FR184 — its text is the user's reviewed card (Account · Price · Name · One name · Speed ·
  Privacy), the reinstall point is in `tslife`; FR183 / FR192 — an orange card in the side pane.
- **FR112. Moving / zooming the whole diagram is a saved change.** (User, on `setup-map;method=cable;net=0a;reach=tailscale`:
  *when I drag the whole system down and right the save button does not become orange; if I change something else too
  and save, the next reload still shows the system at its original place, and the zoom level is not saved either.*)
  **Amends FR94** (view was per-browser only, never in the JSON). Panning, wheel / ＋ / − zoom and ⤢ fit now mark the
  diagram **unsaved** (save button orange) — without an undo step. **Save** writes **`meta.view` = `{cx, cy, k}`**: the
  diagram point at the centre of the canvas and the zoom, so it is right on any window size. **Opening** a diagram uses
  the saved view first, else this browser's remembered one (FR94), else ⤢ fit. Cause of "back at the original place":
  with ⌖ anchored (FR104) every load re-panned to the anchor spot — now **the anchor spot moves along with your pan /
  zoom**, so it agrees with the view you saved. Verified (Save intercepted — nothing written): pan → dirty; Save sends
  `meta.view`; reload with the browser memory cleared restores the same pan + zoom, with and without an anchor.

  *Changed since:* FR190 — the view is no longer the diagram's: a load never reads `meta.view` (a Save drops it), moving the view no
  longer lights the save button.
- **FR113. Adding and deleting work per view.** (User: *on `setup-map;method=cable;net=0c;reach=ipv6;name=buy`, if I
  add e12 it also appears in `…;reach=cloudflare;…`, and if I delete it in Cloudflare it is deleted in the IPv6 one as
  well.*) A view = one toggle combination. **A new line (Ctrl-drag) or box (＋ node) belongs to the view it was made
  in**: it gets `showWhen` = the current value of every toggle (widen it with 👁 show-when). **Delete** removes the
  selected item **from this view only** while other views still show it — stored as **`hideIn`** = a list of view keys
  (`"method=cable;net=0c;reach=cloudflare;name=buy"`, n/a toggles left out); the status bar says how many views still
  show it. When this is its last view, or with **Shift+Delete**, it is removed from the diagram (with its lines, as
  before). Switching views drops a selection the new view doesn't show (so Delete can't hit an invisible item);
  👁 show-when → blank clears `hideIn` too. `docs/gen_flow_svg.py` honours `hideIn` (`shown`). Verified live: a line
  drawn in IPv6 is absent in Cloudflare; deleting `e_scable` in Cloudflare hides it only there (47 other views keep
  it); Shift+Delete removes it everywhere; renderer draws it in IPv6, not in that Cloudflare view.
- **FR114. Copy / paste boxes and lines (also across diagrams); click an icon to change it, or upload one.** (User: *if I
  select the "Not everyone has IPv6 …" box and press Ctrl+C + Ctrl+V it is not copied — make it work, also across
  diagrams. I want to click on the forbidden icon and see a menu where I can scroll through all the icons and select a
  different one, or "upload from PC", or upload through a link.*)
  - **Copy / paste:** **Ctrl+C** on a selected box or line puts it on the editor's own clipboard (kept in this
    browser — `localStorage` `flow.clipboard` — so it survives switching / reloading diagrams; text selections keep
    the browser's normal copy). **Ctrl+V** pastes a copy: a box gets a free id (`v6block` → `v6block1`), lands at the
    mouse (else 30 px offset), un-nested at its drawn spot; a line keeps its ends and needs both of them in the target
    diagram (else the status bar says which box is missing). The pasted item **belongs to the current view** (FR113:
    `showWhen` = this view, no `hideIn`); an uploaded picture it uses travels with it.
  - **Icon menu:** **click a box's icon** (press + release without moving; a drag still moves the box) → a menu with
    **every icon** in `docs/icons.svg` in a scrollable grid (the current one highlighted), **none**, this diagram's
    uploaded pictures, **⬆ upload from PC** and **🔗 from a link**. Escape or a click elsewhere closes it.
  - **Uploaded pictures** are stored **in the diagram**: `meta.images[<name>]` = a PNG data URL scaled to ≤ 128 px
    (SVG kept as-is), and the box's `icon` = `"img:<name>"` — so they work offline and in the published SVG
    (`docs/gen_flow_svg.py` `icon_svg` draws an `<image>`). A link is downloaded the same way; if the site refuses
    that (no CORS), the link itself is stored and the status bar says it needs internet.
  Verified live (nothing saved): copy + paste of `v6block` in the IPv6 view; icon menu (25 icons, current marked) →
  pick *warn*; PC upload → 4 KB PNG data URL drawn as a picture; link upload; pasting into *tunnels* → `v6block1`
  with its uploaded picture. (The "site refuses" fallback could not be reproduced in the test browser.)
- **FR115. LAN cable, wifi and USB installs share ONE layout; only the install line differs.** (User, comparing
  `setup-map;method=cable;net=0a;reach=onion` / `method=wifi;net=w1;…` / `method=usb;net=ua;…`: *make the wifi just the
  same as the LAN except the wifi-vs-LAN-cable difference — ideally collapse to one JSON with only that one edge
  difference; I just cleaned up the LAN diagrams, so use those.*) It already was one JSON with canonical positions;
  the divergence came from (a) each install method having its **own values for the same network** (`w1` / `ua` =
  `0a`, `w2` / `ub` = `0d`, `uc` = `0c`) and (b) per-view copies tied to one method (FR113 / FR114). Now:
  **one set of `net` values** (`0a` cable→R, `0b` cable+wifi→R, `0c` cable→R + wifi→Y, `0d` wifi-only) — wifi offers
  `0a` / `0d`, USB `0a` / `0c` / `0d`, LAN all four; every `showWhen` / `hideIn` was rewritten, and old links keep
  working through the toggle's **`aliases`** (`net=w1` → `0a`, …). The `method` toggle has **`sameLayout`**
  `[["cable", "wifi", "usb"]]`: those values are **one view** for adding, pasting and deleting (FR113 / FR114 — view
  keys use `cable`, new items get all three), so the layouts can't drift apart again; VM stays separate. Migration
  (LAN = the source of truth): items made in a LAN view now show for wifi / USB on the same network (method
  condition widened to the group); the wifi-only copies `v6block11` / `v6block12` were dropped; wifi / USB `hideIn`
  entries dropped, LAN ones kept. Verified: all 24 network × reach × name combinations are identical across LAN /
  wifi / USB except `e_cable` / `e_wifi` / `e_usb`; old `w1` / `w2` / `ua` / `ub` / `uc` links open the matching
  view; a line drawn in wifi appears in LAN + USB (not VM) and one Delete in USB removes it from all three.
  *Changed since:* FR187 — LAN cable and Wifi are grayed choices under *USB stick ▾* (a link still opens them); the USB stick is the
  default.
- **FR116. Network order, and a grandma-friendly questionnaire that opens the right setup.** (User: *Network order: cable→R,
  cable+wifi→R, wifi-only, cable→R + wifi→Y.* And, after a non-techie said *"I don't know what any of that is"*: *a quick
  multiple-choice questionnaire that guides users to the config they should use — do you know what a router is? can
  you configure port forwarding? buy a domain or rely on an intermediary company's free service? — an
  intro_questionnaire page that redirects to the right flow, with minimal, simple questions for a grandma.*)
  (1) The `net` options are ordered `0a` cable→R, `0b` cable+wifi→R, `0d` wifi-only, `0c` cable→R + wifi→Y (each install
  method still shows only its own). (2) **`intro_questionnaire.html`**: one question per screen in plain words, big
  buttons with an icon + one-line explanation, a progress bar and ← Back; light / dark follows the device. Questions:
  *Where should your private cloud live?* (a small computer at home / just try it on this computer = VM) → *How will you
  put SelfPrivacy onto that computer?* (USB stick / network cable / home wifi) → *How will that computer connect to the
  internet?* (cable to the internet box / wifi) → *Do you know what a router is?* → if yes: *Can you change your
  router's settings so visitors can reach your cloud?* ("port forwarding") → if yes: *buy your own address (~€10/yr) or
  a free one (DuckDNS)* → port-forward; else (no router knowledge, or won't change it): *a helper service — free and easy
  (Tailscale) / your own address through Cloudflare / no company at all (Tor)*. The end screen sums up the setup, what
  you'll need, one "good to know" caveat, and **Show me how it works →** opens `flow.html#setup-map;method=…;net=…;
  reach=…;name=…`. The editor's top bar has a **🧭 Help me choose** link to it. Verified: all 56 answer paths
  (35 distinct setups) open exactly their view in the map, no page errors; checked at phone width.
  **Now (accepted 2026-12-17, with FR187):** in the map, wifi-only comes first and is the default; Network is a dropdown, the
  other three grayed. The questionnaire (`intro_questionnaire.html`) still offers the cable and home-wifi installs — grayed in
  the map, a link still opens them — but recommends the USB stick on wifi: *With a USB stick* and *Through wifi* are its
  recommended answers, as in the map (the user: *make usb (and wifi) the default*).
- **FR117. The diagram links to its test-matrix cells.** (Handover 16 §2: *every diagram view links to its matrix cell
  and vice versa.*) The test matrix's axes are this map's toggles (setup `--on` = Install × Network, reach row
  `--reach`/`--name` = Reach × Name; `requirements.md` reqs 168–173). The top-bar **◧** link follows the current view:
  on `setup-map;method=cable;net=0a;reach=tailscale` it opens `index.html#method=cable;net=0a;reach=tailscale` (the
  matrix filtered to that view); on other diagrams it opens the whole matrix. The matrix links back with ▦ per column,
  row group and cell.
  *Changed since:* FR139 / FR156 — the ◧ link also carries the scenario and the VPN level (a provider → its level), e.g.
  `index.html#method=cable;net=0a;reach=tailscale;scenario=first;vpn=off`; toggles with `inKey: false` (Backup, Fallback) are left
  out.
- **FR118. The home router is a gatehouse with two gates: a fire wall and port 443.** (User: *for the router I should not
  only have the port open icon, but also a firewall icon that is opened or not … more space for those 2 icons to act as
  2 gates on the tunnels going through … the firewall and gate open icons go open and close (moving animations) showing a
  white light going through (or being blocked).* Then, choosing the classic-box router from the proposal: *visualise the
  tailscale tunnel going around the port and/or gate to illustrate that users don't have to open it … add small flame
  icons on the bricks so people think "fire wall" … make a bit of room above to let the tunnel(s) run over the gates
  instead of through.*) `ic-router` is the classic box (two antennas, four LEDs). A tunnel with **`gate: "<router id>"`**
  (one of its `via` boxes) crosses that router as a gatehouse; **`open`** lists the gates it opens: port-forward
  `["firewall", "port"]`, direct IPv6 `["firewall"]`; no `open` = an outbound tunnel (Tailscale, Cloudflare, Tor) that
  runs in the **lane above the gates** with both gates shut. Geometry, as fractions of the router's anchor box: lane at
  0.159 h, gate row at 0.611 h, side margins at 0.083 w / 0.917 w, two windows centred at 0.30 w / 0.694 w (0.278 w wide,
  0.333 h → 0.889 h); the **fire wall** is the window nearer the exit side, **port 443** the other one — left out when no
  route opens a port and none uses the lane (IPv6 then shows the fire wall only, plus *"no receptionist"* where the
  port would be). The pipe enters, runs to the row (or lane), crosses and leaves level with it unless a leg's start
  offset was dragged; FR95 leg dragging outside the router still works, the run across it stays put. The fire wall is
  a brick wall with three flickering flames that slides down to open; the port is a striped barrier that lifts.
  Labels *🔥 fire wall* / *🚧 port 443* above the windows. The router body and windows are drawn **under** the pipes,
  the gates and lights **over** them. Animation (8 s loop, SMIL, the same in the editor and the published SVG; hidden
  under `prefers-reduced-motion`): row routes — the wall slides down, the barrier lifts, a friend's white light passes
  both open gates to the server; later the gates shut and a stranger's light bounces red off the fire wall with a ✕.
  Lane routes — the server's light goes out along the lane over the shut gates and back; a stranger bounces off the
  shut fire wall. An arrow can end ON a window: `toOn: "<route>:firewall"` / `"<route>:gate"` (e.g. *open the fire
  wall* from the IPv6 note, *open port 443* from the port-forward note). **Replaces FR100 / FR102's movable,
  resizable gate badge** (`gx` / `gy` / `gr` retired, the line panel's gate-size row hidden). A through-route's label
  sits on its longest **level** stretch, never across an upright pipe (tunnel labels now sit in the lane band over the
  gates). Data: `e_pf_b`, `e_v6`, `e_ts_up`, `e_cf_up`, `e_tor_up` gated; their router-side leg offsets (made for the
  old icon, they looped inside the new body) cleared; `e_scable` / `e_swifi` `nestB` → 0 (the plug covered the fire
  wall label); "Another router (Y)" moved above-right of the router (it sat on the lane exit in every `0c` view) and its
  four lines' offsets reset. Verified: every line, gate window and route label identical in the editor and the SVG
  (8 views); 91 views open without errors (gatehouse in all 72 box views, none in VM where the router is hidden); the
  Shift overlay finds no overlapping boxes in any of the 80 states; frames checked at several times of the loop.
- **FR119. The DNS name is a phonebook: a book, coloured by cost, slow or fast.** (User: *the dns and registrar should
  be visualised like a phonebook … a dns host with an api is too complicated, use the phonebook analogy, and indicate
  ipv6 can work with a fast phonebook (with API) and that most registrars don't have that.* And: *just make it a book
  icon — the colours already say cost / intermediary; "you edit this by hand" as action input vs "your server updates
  its own entry"; a snail for the slow (most registrars) one; https://yourdomain.org and "your ip like: …".*)
  **`nodeType: "phonebook"`** draws a book, no box: cover in the node's colour (red = a domain you buy, orange =
  DuckDNS), spine, *PHONEBOOK* title, an entry card from **`entry`** (monospace, e.g. `https://yourdomain.org` /
  `→ your ip, like: 123.45.67.89` — a valid example address), **`badge`** 🐌 `snail` (slow: most registrars, changed by
  hand) or ⚡ `bolt` (fast: an API, the server updates its own entry); the label goes under the book, the drill-down
  link on the cover. Port-forward + IPv6 views: `pbook` (*Buy a domain*, red, snail, opens the registrar diagram)
  with *you edit this by hand* (action) and `duck` (*DuckDNS*, orange, bolt) with *your server updates its own entry*
  (info); both with *your friend looks up your ip* to the friend's phone. The Cloudflare view keeps its "Buy a
  domain" box (there the name points at Cloudflare's tunnel, not at your address). (The book is drawn as FR121's animated
  DNS book since.)
  *Changed since:* FR122 — the lookup line runs between the book and The internet (*your friend looks up the ip*), not to the
  friend's phone.
- **FR120. Direct IPv6 is for a server at home: you open the router's fire wall.** (User: *it should be clear that ipv6
  is only for a server at home where you can open the firewall on the router — not for a laptop moving from Whole Foods
  to some café.*) IPv6 views get the red note `v6warn`: *Direct IPv6 = only for a server AT HOME · Open the fire wall
  for your server by hand in your router settings (ports 443 + 80) · Not for a laptop on the move (café, office…): a
  new address at each place, and their router won't let friends in*, with an action line from *Your computer* and a
  thick action arrow onto the router's **fire wall** window (FR118). VM views (no router drawn) get their own copy
  `v6warnVM` below the VM's IPv6 pipe; there the *Not everyone has IPv6* note is the friend-side copy (`v6block12`
  buy, new `v6block13` DuckDNS) and the base `v6block` shows in the box views only. `tools/add-cloudflare.sh` no longer
  says nothing needs opening for IPv6: it tells you to allow incoming TCP 443 (+ 80 for a Let's Encrypt HTTP-01
  certificate) to the box's IPv6 address in the router's IPv6 firewall (most block incoming IPv6 by default), and that
  this is for a server at home; the port-forward path also mentions TCP 80 for HTTP-01; a failed reachability check
  says what to look at.
- **FR121. The phonebook is animated: one DNS lookup per loop (the router-gates demo).** (User: *replace the existing
  phonebooks with the new animation in "The DNS phonebook as an icon (demo): one lookup" — use the colouring orange /
  red / green for centralised, costly and free. Also add the "server updates its own entry" line.*) A phonebook node is
  the demo's book: closed, a cover with **DNS PHONEBOOK** in the node's colour = its cost (red = a domain you buy,
  orange = a company you depend on, the new palette colour **green** = free & in your own hands), the 🐌 / ⚡ badge on
  its outer top corner, *⊕ open* on the cover, the label below. It is drawn in the demo's units (a page = 110 × 78),
  scaled so the OPEN book is as wide as the node — resize the node for a bigger book. The node's **`lights`** names
  the lines the lights ride: **`ask`** — your friend's white light (the https address from `entry`) comes in on it and
  slides under the book; the cover opens **toward** that line (a spine-right book when it leaves on the right) and
  the pages flip A → H → P → Y; the entry lights up under the caption *✓ https://… matches ip …*; the ip is packed into a
  gray light that travels along **`answer`** to its far end, which glows (the demo's "sends it on to your server");
  **`update`** — the loop starts with your server's ip coming in on that line (*your server updates its own entry*).
  One lookup = 9 s (+1.6 s with an update), SMIL in the editor and the published SVG; under `prefers-reduced-motion`
  a still, shut book without lights. A line named in `lights` that is hidden, gone or not attached to the book is
  skipped. Data: `pbook` — ask `e_pb_friend`, answer `e_pb_srv`; `duck` — ask `e_duck`, answer + update
  `e_duck_srv`. The entry page takes the domain and the ip from `entry` (`123.45.67.89`; the demo's `…67.69` was a
  slip). Verified: editor = SVG for the book's place, every light's path + timing and the glow in 6 views (LAN / wifi /
  USB / VM × buy / DuckDNS × port-forward / IPv6); line parity, overlap scan and all views open without errors; frames
  checked in both; reduced motion checked in both.
  *Changed since:* FR122 — the lights ride chains through the internet and the friend's pipe (`pbook` ask `[e_friend, e_pb_friend]`,
  answer `[e_pb_friend, e_friend]`; `duck` answer `[e_duck, e_friend]`); the answer goes back to the friend's phone (it glows), not
  to the server; DuckDNS's update still rides `e_duck_srv`.
- **FR122. Every name route has its phonebook; lookups go through the internet; the credentials go into the install.**
  (User: *for Tailscale show that it uses the fast phonebook and sets its own domain: you get an account + credentials
  on your computer, they go into the installation, the server contacts Tailscale, Tailscale gives the domain … the
  phonebook input should come through the internet (cloud icon) instead of from the friend's phone directly.*)
  DNS never forwards traffic — it only answers *name → ip*; what differs per route is who writes the entry and whose ip
  it holds. So: **Tailscale** — the `tsname` box is replaced by `tsbook`, an orange ⚡ phonebook *Tailscale (free)*
  whose entry is `https://selfprivacy.tail1234.ts.net → Tailscale's relay` (`98.76.54.32`); `e3` *Tailscale writes your
  name* (relay → book) is its `update`. A new info box `tskey` *Auth key: tskey-auth-… (single use, from your account)*
  (new `key` icon) sits above the server: `e_ts_you` *make an account, copy a key* (you → key), `e_ts_srv` *pasted
  into the install* (key → server). **Cloudflare + your domain** — `cfbook` (orange ⚡ *Cloudflare*, entry
  `https://yourdomain.org → Cloudflare's relay`), `e1` *Cloudflare writes your name* (relay → book); *Buy a domain*
  moves above the book and says *then once, by hand: point it to Cloudflare's phonebook* (`e_cf_move`, buy → book);
  `cftoken` *Tunnel token (from your Cloudflare account)* with `e_cf_you` / `e_cf_tok` like the auth key; `e7`
  (domain → server) keeps its meaning, the VM views use their own copy `e7vm`; `e4` is gone. **Quick tunnel** — `cffree`,
  `e_try_you`, `e_try_srv` are replaced by `trybook` (orange ⚡ *Cloudflare (free)*, a random `*.trycloudflare.com`
  name), `e2` *Cloudflare writes a random name*. **Every book's lookup** (`e_pb_friend`, `e_duck`, `e_ts_friend`,
  `e_cf_net`, `e_try_friend`) now runs book ↔ *The internet* (both heads, *your friend looks up the ip*), leaving the
  book's right side and dropping into the cloud's top; the warning notes `tswarn` / `trywarn` move right of it.
  **Light chains:** a `lights` entry may be a list of line ids joined at shared boxes (ask/update listed far end →
  book, answer book → far end), and a light can ride a tunnel — so `ask = ["e_friend", <lookup>]` brings the friend's
  white light through their pipe and the internet up to the book, and `answer = [<lookup>, "e_friend"]` takes the ip
  back down to the phone, which glows (the answer no longer goes to the server, handover 17's open choice). **IPv6
  address:** a node's `entryWhen` = `{toggle: {value: entry}}` (like `optionsWhen`) overrides `entry` per view; `pbook`
  and `duck` show `2001:db8::1` in the IPv6 views (the AAAA record), `123.45.67.89` for port-forward; the entry's ip is
  an IPv4 or IPv6 address. Unchanged: the server's DuckDNS update still rides its own line, not the internet.
  Verified: line parity in 11 views (incl. VM Tailscale / Cloudflare / IPv6), book + lights + glow parity in 10 views,
  the entry text equal in editor and SVG, overlap scan, all views open without errors, frames of the Tailscale loop.
  *Changed since:* FR158 / FR168 — Cloudflare's box `cftoken` is ONE API token (*API token (from your Cloudflare account)*;
  `e_cf_you` *account + one API token*, `e_cf_tok` *dash makes the tunnel; its token goes on the stick*) and step mode never draws
  it; FR183 — `tswarn` / `trywarn` are cards in the side pane, not notes beside the book; the id `e4` now names your line to
  Tailscale (FR124).
- **FR123. Tailscale: the key is a one-time ticket; how the server keeps its address.** (User: *update the Tailscale
  diagram to reflect the explanation* — written out in `docs/diagrams/network_explanations.md` § tailscale.) `tskey`
  now says *one-time entry ticket, used up when the server joins*; `e_ts_srv` says *pasted at the end, sent to your
  server* (the installer sends it over SSH after NixOS is installed — it is not part of the install package).
  `tswarn` (company caveats) gains *switch Funnel on once, in your browser* and *the relay passes your traffic on but
  can't read it*; its reinstall bullet moves to a new red note **`tslife`** *Keeping the same address* (left of the
  router, also clear of the VM container): the server proves who it is with its own ID file (`tailscaled.state`), not
  the key; reboot / new home ip keep machine + address, but today the tunnel only comes back after re-running the
  finish step (`install_service` writes to `/run`); reinstall wipes the ID → `selfprivacy-1`, delete the old machine
  first (fix planned: round0 R2); an untagged machine's login runs out after 180 days → switch off key expiry on
  Tailscale's Machines page. Verified: line + book parity, overlap scan, all views open, box + VM views looked at.
  *Changed since:* req 203 — Tailscale is a service of the installed system, a restart keeps the tunnel; req 202 / FR166 — the
  account step gets an API access token, and dash makes the one-time key, switches Funnel on and deletes the old machine once you
  say yes; FR184 — `tswarn` / `tslife` are the user's reviewed cards (`tslife`: Restart / move — same server, same address ·
  Reinstall — say yes when the CLI offers to delete the old machine · 180 days; no Funnel line in `tswarn`); FR183 / FR192 — orange
  cards in the side pane, not red notes in the drawing; verify item 42 (2026-12-17) — `tskey` is in Cloudflare's form (FR158 /
  FR168): *API key (from your Tailscale account)*, `e_ts_you` *account + one API key*, `e_ts_srv` *the CLI makes the server's
  one-time join key* (it drew the auth key of before req 202: *Auth key: tskey-auth-… one-time entry ticket*, *make an account, copy
  a key*, *pasted at the end, sent to your server*); the parked vault's table (FR178) and `docs/keepass.html` call the server's key
  the *join key* (keepass.html adds Tailscale's name, auth key). The moving key's tag is verify item 23's. **The other
  routes explained the same way** (User, 2026-11-01: *write an equivalent explanation for* the Cloudflare bought-domain and
  trycloudflare.com views and the Direct IPv6 DuckDNS and bought-domain views): `docs/diagrams/network_explanations.md` has a
  section for each (cloudflare-buy, cloudflare-trycf, ipv6-duckdns, ipv6-buy), laid out like § tailscale — Setting it up · When a
  friend opens the link · Reboot, new home IP, reinstall, expiry · Sources; the IPv6 ones add *Gaps in this project today*. The
  Direct IPv6 (FR141) and Cloudflare (FR145 / FR146) stories are told from them. § tailscale was rewritten 2026-12-17 (verify item
  46) to the route as built after reqs 198 / 202 / 203 / 213 / 220: one API key made by hand, the CLI sets the tailnet up (MagicDNS,
  HTTPS certificates, Funnel's policy line), deletes the old machine once you say yes, makes the server's one-time join key and
  hands it over SSH, withdraws it at the run's end; Tailscale a service of the server's system (a restart keeps the tunnel); its
  *Steps and components* list is the story as built (`tscli` … `ts3`). Before, it described the auth key pasted at the end, Funnel
  switched on in the browser, the old machine deleted by hand and the tunnel lost on a restart. *Changed since:* req 193
  (2026-12-17, every credential on the stick) — the join key rides on the stick and the server joins by itself at its first
  start; the CLI no longer hands it over SSH (§ tailscale points 5–6 say so).
- **FR124. Step mode: a view is told in steps, each showing only what matters then, acted out by a runner.** (User,
  `docs/diagrams/network_explanations.md` § Change requirements + § Steps and components: *the overview was a bit
  overwhelming — build the diagrams up in steps, based on what the user will do, and only show the components that are
  relevant at that point in time.*) **Data:** `d.steps` = ordered list of `{id, showWhen, label, title, show, caption,
  play}`; the steps whose `showWhen` matches the toggles are the view's steps (0…n−1). Step i shows the union of
  `show` (node + edge ids) of steps 0…i and nothing else (an edge also needs both ends shown); **all** = the normal
  view. **UI:** a *Steps* group after the toggles (`0 account · 1 install · 2 phonebook · 3 friend · all`), the hash
  gains `;step=i`; `☐ in step` adds / removes the selected box or line to / from the current step, `✎ caption` edits
  the step's text; an item added, drawn or pasted while a step is on joins that step, an item deleted everywhere
  leaves every step. **Caption** (`<nr.nr>`): a box bottom-right of the canvas — *Step i of n · title*, ‹ ›, the
  caption. **Runner** (`play`, SMIL, class `actor`, hidden under `prefers-reduced-motion`): one loop per step of the
  actions `run` (walk a line — one id, or alternatives of which the first one drawn wins, e.g. `["e_cable", "e_usb"]`;
  `back` = reversed; 240 px/s, 1.2–5 s per line; hops while running), `get` (an item
  appears in its hands), `pop` (a sign above its head), `hammer` (builds the box it stands at: a hammer swings while
  a cover slides off the icon bottom-up; a carried `light` goes into the box), `vault` (a safe appears next to it:
  the `use` item goes in, the door opens, the `get` item comes out; `burn` = the used item burns in a flame, else it
  is taken back), `wait`. Items: `key` (orange, the auth key), `idkey` (green, the machine's own key), `light` (the
  install), `ip` (*my ip*), `domain` (*selfprivacy.tail1234.ts.net*). The runner fades in at the first line's start
  and out at the end; lines are joined by walking across the box between them. The static renderer draws the same
  (`render_state.py` with `"step": i`), the caption as a text block bottom-right. Phonebook: with no `ask` light
  the entry's caption reads *✎ … → ip … written* (step 2: Tailscale writes, nobody looks up yet). **Tailscale
  steps:** 0 *account* — you, the internet, Tailscale, `e_ts_run`, `e4`; the runner walks `e4` to Tailscale, *account
  ✓*, gets the key, walks back. 1 *install* — + server, router, `e_cable` / `e_usb` / `e_wifi`, `e_scable`,
  `e_ts_up`; runs with key + light down the netboot cable (or the USB line; over wifi it starts at the server),
  hammers the server up, takes *my ip*, runs the tunnel to Tailscale, vault 1: key → own key (the auth key burns),
  vault 2: own key → domain, runs back. 2 *phonebook* — + `tsbook`, `e3` (the book's update light). 3 *friend* — +
  friend, `e_friend`, `e_ts_friend` (the lookup). The user's `e4` (you ↔ Tailscale, both heads) ran off the drawing:
  it now goes down from the laptop, along the bottom under the router and up into Tailscale (`so 648 · mo 382 ·
  eo 21`), in the box views only (in the VM view it would cut through the `tslife` note, so the VM story's step 0 has
  no runner). A step's static render gets room for its caption below the drawing. Verified: `parity_steps.py` (items,
  every runner animation, caption, hash — 7 step views), `ui_steps.py` (buttons, ‹ ›, ☐ in step, hash, a view
  without steps), line + book parity, overlap scan, all views open, frames of both runner loops looked at.
  *Changed since:* the steps are now run from the caption box, not a Steps group in the top bar, and the caption is
  edited by double-clicking it (FR137); the story has six steps (FR130).
  *Changed since (later):* FR177 — seven steps, the first `tscli` (the KeePass vault comes out of the CLI); in step 1 the key sinks
  into the CLI and comes back out of the built server (FR173); FR183 — the caption is the side pane's Explanation · Commands ·
  Visual, and the static SVG puts the pane right of the drawing; FR151 — the runner is Tux; FR166 / req 202 — step 0 fetches an API
  access token, but the figure still brings back an orange key tagged *auth key*; the other routes have stories since FR141 / FR145
  / FR146 / FR152 / FR186.
  **How the runner moves (as it is now, accepted 2026-12-17):** it walks along every line, up or down — no flag pole to slide
  down, no ladder to climb (network_explanations.md § Steps 0.I asked for those); the only ladder is the one up to a company's
  ledge (FR175). The VM view's step 0 has no runner: the line `e4` to Tailscale is drawn in the box views only.
- **FR125. The steps play one after another; a click starts a step from its start; one step's end is the next one's
  start.** (User: *make it loop through the steps automatically; each time a person clicks a step it should start at
  the start state of that step, and the end state of the previous step should be identical to the start state of the
  next step.*) **Play:** a ▶ / ⏸ button in the Steps group and in the caption box; playing (the default) each step
  runs once and the next one starts when it ends — 0 → 1 → 2 → 3 → 0, round and round; paused, a step plays once
  and freezes at its end state; `;play=0` in the link = paused. **Start state:** entering a step (a click, ‹ ›, the
  auto-advance, a toggle change, a link) stamps its start time (`S.stepT0`, SVG seconds); every animation of the
  step begins there and runs once (`repeatCount 1 · fill freeze`), so a click always starts at the beginning, and a
  re-render while editing keeps the step where it is. A step lasts as long as its runner plan, else its `dur`
  (steps 2 + 3: 10.6 s = one loop of the book), else 8 s. **Continuity:** a step's runner plan starts from the previous
  step's end state — its spot, the box it is at and what it holds — and walks from there to its first line; a step
  without a script keeps the runner standing with its things (steps 2 + 3: at the server with the own key and the
  domain); the runner fades in only at the story's first step (or when there is nothing to follow on from) and out
  only at its last, so the wrap 3 → 0 is the only cut. What a step adds to the picture fades in (0.7 s, class
  `stepnew`, also in the static render) as the step starts. The static render of step i chains the plans 0…i the same
  way. Verified: `parity_steps.py` (now also repeatCount / fill), `ui_steps.py` (⏸ pauses and `;play=0`, the standing
  runner in step 2, step 3 hands over to step 0 after 11.6 s), line + book parity, overlap scan, all views open,
  frames of the hand-over 0 → 1 looked at. *Changed since:* ▶ / ⏸ and choosing a step live in the caption box only
  (⏮ / ⏭, FR137).
  *Changed since (later):* ▶ / ⏸ is in the side pane's navigation bar (FR183 / FR191); the Tailscale story wraps from its 7th step
  (FR177); a link without a step opens at the last step (FR148).
- **FR126. In a step nobody comes in unless the step says so; a step's loops start with the step.** (User: *for step
  1 install don't let the light go through e_ts_up; don't let the light be bounced by the firewall, there is nothing
  coming in at that time. I like to keep the diagram clean.*) FR118's moving parts at the router — the light in
  through the route (here out through `e_ts_up` and back), the stranger bounced by the fire wall with its ✕, and, on
  the direct routes, the wall sliding down and the barrier lifting — run in a step only when it has
  **`visitors: true`**; otherwise the gates are drawn shut and still (the flames keep flickering). Tailscale: only step
  3 *friend* has visitors, so steps 1 *install* and 2 *phonebook* are quiet (step 2 follows the same reasoning: the
  friend isn't there yet). The whole view (*all*) is unchanged. **Start state, also for the loops:** with a step on,
  every animation drawn without its own begin (the phonebook's loop, the gates, the USB stick) begins at the step's
  start (`begin = S.stepT0`), so a click shows the book from its first page too, not wherever its 10.6 s loop was;
  the whole view keeps the page's clock. The static render of a step starts at 0 = the step's start already.
  Verified: `parity_steps.py` (gate lights 0 in steps 0–2, 2 in step 3, editor = SVG, USB / wifi / VM too),
  `ui_steps.py` (step 2's book begins at the click; no gate lights in steps 1 + 2; both in step 3; the whole view keeps
  them on the page's clock), line + book parity, overlap scan, all views open; frames of step 1 at the router at 1.0 /
  3.5 / 6.2 / 12 s (only the runner moves) and of step 3 (the friend's light and the stranger) looked at.
  *Changed since:* in a story step the tunnel shows neither the server calling out (FR134) nor the friend's light —
  Jazz takes that way (FR136); only the stranger at the shut fire wall is left.
- **FR127. A picture on an icon's screen: the SelfPrivacy logo on the server's laptop.** (User: *on the screen of the
  laptop icon of "your private server" put the `Screenshot From 2026-11-01 18-56-58.png` icon* — the SelfPrivacy logo;
  the user had just switched the server's icon from `server` to `laptop`.) An icon can declare its screen in
  `docs/icons.svg` (`data-screen="x y w h"` in the 24-grid, like FR92's `data-bbox`); the laptop's is the inside of its
  frame, `4.8 5.8 14.4 8.4`. A node's **`screen: "img:<key>"`** draws that picture there (`preserveAspectRatio meet`),
  under the icon's outline so the frame stays crisp; the picture is kept in the diagram like FR114's uploaded ones
  (`meta.images.selfprivacy` = the logo shrunk to 448 × 264, 64 colours, PNG, 23 KB). Both renderers; it shows wherever
  the server is a pictogram (every view, incl. the VM views inside *Your computer*), and in step mode it appears with
  the server as the runner builds it. Set by `checks/fr127_screen_apply.py` *(deleted 2026-12-17: its edit is in the JSON)*. Verified: the picture's spot
  is the same in the editor and the SVG in 11 views (`parity_lines.py`), close-up and the build in step 1 looked at.
  *Changed since:* FR170 / FR195 — where a recording of the view is on this computer (`media/recordings`, not in git) the server's
  screen plays it instead; the published page and the static SVG keep the logo.
- **FR128. Step 1 at Tailscale: two safes, a fire and real keys; a pause that stops at once; ⏪ / ⏩.** (User: *instead
  of Mario carrying "my ip", make it carry <your SelfPrivacy IP address>. Ensure the pause button actually pauses the
  animation directly when it is pressed, not at the end of each step. Make left / right fast-forward a bit, speed up
  and reverse. Instead of moving / teleporting the orange auth key to the centre of the safe, show how Mario puts it in
  the safe's keyhole. Instead of showing another safe at the same position later, show the 2 safes at the start beside
  each other (with a bit of space in between). Instead of flashing a fire and not showing the key any more, show a fire
  starting and then Mario taking the key out of the open vault door and throwing it into the fire. Show Mario picking
  the green key out of the first locker, taking that key into the lock of the second vault, getting the domain name
  out of it, then taking the key out of the second vault door, taking the url and bringing them both back, and show
  the ip being stored in Tailscale.*)
  **The scene** (`{"scene": {"A": …, "B": …}}`, both renderers, `SCENE` in `flow.js` = `SCENE` in
  `docs/gen_flow_svg.py`): when the runner reaches Tailscale, a brick ledge appears above the Tailscale cloud with safe
  A and safe B side by side (44 × 52, an 18 px gap) and a fire bowl at the right end; it fades in at the start and out
  once the runner has left. Each safe has a door with a yellow keyhole (like the logo's), hinged on the side the runner
  stands (A left, B right); open = the door swung out past its hinge. What a safe holds shows inside once its door is
  open (A: the green own key, B: the domain, tiny). **Actions:** `walk` (to safe A / B, or `O` = back down to where it
  came up; ≥ 0.6 s at 240 px/s, hopping), `put` (`"A.lock"`: the key flies from the runner's hand into the keyhole and
  turns a quarter; `"B"`: into the safe, shrinking), `open` / `close` (a key in the lock moves with the door), `fire`
  (a fire starts in the bowl), `take` (out of a keyhole or out of a safe, back into the hand), `throw` (in an arc over
  the safes into the fire: the key shrinks away, the fire flares, then burns down), `pop` with `at` (a sign above a
  safe). **Step 1's script:** … run to Tailscale · scene · walk A · put the auth key in A's lock · open A · fire · take
  the key out of the open door · throw it into the fire · take the green key out of A · close A · walk B · put the green
  key in B's lock · open B · put *your SelfPrivacy IP address* into B · take the domain out · take the green key out of
  B's door · close B · *ip stored ✓* above B · walk down · run back with the green key and the domain (26.7 s).
  **Carried items** sit at fixed places above the runner: keys left (with their tag), the light right, a text on top —
  the IP is now the text *your SelfPrivacy IP address*. **The runner faces** the way it walks or works (the sprite flips;
  what it holds doesn't), and the facing carries over to the next step. **⏸** stops the page's SVG clock at once —
  everything freezes where it is — and **▶** runs it on from there (and the auto-advance with it); a step clicked while
  paused shows its start state and stays paused; the whole view always runs. **⏪ / ⏩** in the caption box: a click
  moves the story 2 s back / ahead, holding plays it backwards / fast forward at 4× (after 0.25 s); across steps — back
  into the previous step (at the story's start it stops), ahead into the next one, round from step 3 to step 0; a step's
  end is the next step's start. The texts the runner carries use the diagram's font. Set by
  `checks/fr124_steps_apply.py`. Verified: `parity_steps.py` (all 36 animations of step 1 the same in the
  editor and the SVG, in the box, USB and VM views), `ui_steps.py` (⏸ freezes at once and stays frozen, ⏪ / ⏩ clicks =
  2 s, held ≈ 4×, into step 0 and back, stops at the start, goes round from step 3), line + book parity, overlap scan,
  all views open; frames of the whole scene looked at (key into the lock, door open with the key, fire, the throw,
  green key, IP in / domain out, *ip stored ✓*, the way back). *Changed since:* the *ip stored ✓* sign became a shelf
  and the fire moved left of the safes (FR129); the IP reads *Your SelfPrivacy IP address: 192.42.69.314* and the
  safes sit a safe's width further right (FR132); space pauses / plays on, and ← / → jump 2 s like a click on ⏪ / ⏩ (FR154).
  *Changed since (later):* FR173 / FR177 — the auth key sinks into the CLI on your computer's screen and comes back out of the built
  server (it no longer rides the cable); FR175 — the runner climbs a ladder from the company's icon up to the ledge.
- **FR129. Step 1 stores the IP and a copy of the domain on Tailscale's shelf; in step 2 Yoshi writes the phonebook.**
  (User: *instead of showing "ip stored", show it stores the ip in a shelf, and put on the top shelf a COPY of the domain
  it gets out of the vault (or just show the domain twice in the vault, put one on the shelf and let Mario bring one with
  him). For Tailscale let Yoshi pick up the ip and the domain name to the phonebook and show Yoshi writing it in the
  phonebook. Put the fire, awesome, left of the vaults.*) **The scene** (`SCENE` in both renderers) now has, left to
  right on the ledge: the fire bowl, safe A, safe B, and a **shelf** with three boards (`S.top`, `S.mid`, `S.bottom`).
  Safe B holds the domain twice (`"B": ["domain", "domain"]`); Mario takes one, walks to the shelf (`walk S`) and puts it
  on the top board and *your SelfPrivacy IP address* on the middle board, then goes back for the second copy, which he
  keeps. The bottom board already holds **Tailscale's relay address** (`relayip`, *relay ip 98.76.54.32*) — Tailscale's
  own. The *ip stored ✓* sign is gone. The key is now tossed into the fire on the left. **The scene lasts into the next
  step:** a step that doesn't end it (`{"scene": false}`) hands it on as it is (the doors shut, the fire out, what stands
  on the boards and in the safes) — the end state of step 1 is the start state of step 2. **Runners:** a script action
  may name who does it (`"who": "yoshi"`, else Mario); `appear` (out of a box: Yoshi comes out of the Tailscale cloud,
  fading in), `vanish` (back in). New sprite `ic-yoshi` (also in the icon picker). **Step 2:** Yoshi appears, walks up to
  the shelf, takes the domain (top board) and the relay address (bottom board), jumps down — the scene fades — climbs `e3`
  to the phonebook and **writes** it (`{"write": "tsbook"}`): the book plays once from when he arrives (no update light:
  he brings the entry), his two tags go into the book, and a pencil writes the entry line by line while a page-coloured
  cover slides off behind it; then he climbs back down and vanishes into the cloud (15 s). The IP Yoshi carries is the
  relay's, not your server's: Tailscale's phonebook points to its relay (as the book's entry already says), so your
  server's IP stays on the shelf. Step 2's caption says so. Verified: `parity_steps.py` (every runner animation and the
  book's write-mode animations the same in the editor and the SVG, box + VM), `ui_steps.py`, frames of the shelf, Yoshi
  at the shelf, his way down and the book being written looked at. *Changed since:* the shelf has two boards and no
  relay address; Mario puts a copy of the IP on the bottom board first, and Yoshi carries the domain and the IP (FR132).
  The book opens spine-left, the way Yoshi writes it, also when it is read (FR133).
  *Changed since (later):* FR175 — Yoshi climbs the ladder from the cloud to the ledge and back.
- **FR130. Two steps before the friend: back up the server's key in KeePass, send the link.** (User: *let Mario after
  step phonebook put a COPY of the orange state key into a vault locked with the KeePass lock icon at "your new private
  server", then carry that vault (above his head) back to "your computer" along with the Tailscale url. Then add a step
  where a line from "Your computer" to "A friend's phone" is drawn and Mario carries the Tailscale url to the friend's
  phone. Put that before step 3 friend.*) The steps are now `0 account · 1 install · 2 phonebook · 3 backup · 4 share ·
  5 friend`. **3 backup:** the key Mario backs up is the server's own key (green, its ID file `tailscaled.state` — the
  orange auth key was used up and burnt in step 1): it goes into the server (`{"put": "idkey", "in": "server"}` — into
  a box: it flies in and is kept there), a KeePass vault appears above his head (`vault`, the KeePass logo from the
  user's link, kept as `meta.images.keepass`, 96 × 96), a copy of the key comes out of the server into the vault
  (`{"copy": "idkey", "from": "server", "in": "vault"}`), and he carries the vault and the address back along the
  netboot cable and puts the vault into your computer. The caption marks it as planned (round0 R2 — the installer
  doesn't keep the ID file yet). **4 share:** a new line `e_share` (*you send your friend the link*, info, free) from the
  top of your computer over everything, down beside the phone and into it from the right (`e_sharevm` in the VM views,
  where your computer is a box around the server); Mario carries the address along it and puts it into the phone.
  **5 friend:** as before (the lookup, visitors at the gates). The static SVG's legend now also stays above the highest
  line. Verified as FR129, plus frames of the vault being filled and carried home and of the share line.
  *Changed since:* the vault is a small safe with a door locked by the KeePass logo (FR135, from a parallel chat); in
  step 4 Mario keeps the address and hands it to Jazz in step 5, which is now Jazz's trip to the book and the server
  and back with the Jitsi call (FR136).
  *Changed since (later):* FR177 — the story is `tscli, ts0, ts1, ts2, tskeep, tsshare, ts3` (cli · account · install · phonebook ·
  backup · share · friend); the backup step puts the own key back into the server and a keyring of the server's keys (API token,
  onion address, SSH key) rides home into the vault parked at your computer; no vault is made at the server.
- **FR131. In step 1 the light goes into the laptop, which is hammered and built up out of it; a real hammer.** (User: *I
  want the light in step 1 install to go from Mario towards the middle of the SelfPrivacy laptop, which then is hammered
  and built up from the light. I want the hammer icon to be an actual hammer icon.*) **The light:** where Mario hammers,
  the install light leaves his hand and floats into the middle of the box (`ACT.T.give`, 0.7 s, growing a little), and he
  turns to face the box. **The build:** the box is no longer uncovered bottom-up — the cover gets a round hole around the
  light (an SVG mask, `actbuild<n>`) that widens a ring with every hammer blow until the box is whole; the light flares
  at every blow and sinks into the finished box. The hammer comes down 0.15 s into every swing, a swing every
  `ACT.BLOW` (0.5 s); blows land until 0.6 s before the end, so the light has time to sink. **The hammer:** a new filled
  claw hammer (`ic-claw-hammer`: wooden handle with a darker grip, steel head, claw), held in the right hand and turning
  with the sprite, down fast and up slowly; its swing starts with the hammering, so the blows and the growing hole stay
  in step. The toolbar's 🔨 *fix position everywhere* button keeps its outline `ic-hammer`. **The box it builds:** the
  hammer names it (`{"hammer": 3, "at": "server"}`) and builds only once the runner got there — in the wifi view no line
  takes Mario to the server, so nothing is built there (before, it hid and rebuilt *Your computer*). Verified:
  `parity_steps.py` (now also compares when every runner animation begins, and checks the wifi install step),
  `ui_steps.py`, line + book parity, overlap scan, all views open; editor and static-SVG frames of the light flying in,
  the blows, the growing hole and the finished laptop looked at (cable, USB), and of the wifi view.
- **FR132. A two-board shelf you can read; a copy of the IP goes on it first; the IP is shown as a number.** (User: *the
  shelf already contains "relay ip …" — it should not; it should have only 2 shelves, not 3. When Mario arrives there it
  should first store a copy of the ip address below in the shelf, then go to the first locker. "Your selfprivacy IP
  address" should become "Your selfprivacy IP address: 192.42.69.314", so people understand it is an IP address. The
  vaults should move one vault width to the right. The text on the shelf should be larger, so it is more readable; the
  closet should be bigger; the hostname stored on the shelf should be bigger too.*) **The shelf** has two boards
  (`S.top`, `S.bottom`) and is 114 × 72 (was 60 × 66, three boards); what stands on it is drawn at 0.8× (was 0.36×) and
  stands just above its board. It ends left of the pipe from the internet (the ledge now runs to x + 284; the pipe is at
  ≈ 304). **The safes** sit one safe width (44) further right, and so do the spots where a runner works them; the fire
  bowl stays where it was. **Tailscale's relay address is gone** from the shelf and from the things a runner can carry
  (`relayip`). **Step 1:** once the scene is up, Mario first walks to the shelf and puts a **copy** of the IP on the
  bottom board (`{"put": "ip", "in": "S.bottom", "copy": true}` — a copy comes off what he holds and flies there; he
  keeps his own, 1.2 s), then goes to safe A; the domain goes on the top board as before; back at the server the IP goes
  back into it (`{"put": "ip", "in": "server"}`). The caption adds that Tailscale keeps a copy of the IP. **The IP**
  reads *Your SelfPrivacy IP address:* / *192.42.69.314* — a text may have more lines (`\n`): they stack upwards, the
  last one where a single line would be. Carried, the IP sits highest (dy −74), the domain under it (−60), the KeePass
  vault lower (−40), so all three labels stay apart. **Step 2:** Yoshi takes the domain and the IP off the shelf and
  writes them in; the caption says the name points to Tailscale's relay, which passes visitors on to your server (the
  book's entry still names the relay's address). Verified: `parity_steps.py` (12 step views, every runner animation the
  same), the scene's 75 shapes and texts (two-line IP included) the same in the editor and the static SVG, `ui_steps.py`,
  line + book parity, overlap scan, `./dash setups --check`, all views open; frames of the copy going onto the shelf, the
  safes, the domain on the top board, Mario walking down with three labels, the IP going back into the server, Yoshi at
  the shelf and writing the book (cable, VM) looked at.
- **FR133. The book opens and is read the way Yoshi wrote it.** (User: *Yoshi writes at Y under the right page with the
  book opening from left to right, but the friend reads it at the left page with the book opening from right to left.
  Make it both open and read like Yoshi writes it.*) FR121 opens the cover toward the line the question comes in on; the
  friend's lookup comes in from the right, so in step 5 (and the whole view) the Tailscale book turned spine-right with
  the entry on the left-hand page, while in step 2 (no question line) Yoshi wrote it spine-left on the right-hand page.
  Now a book a runner writes anywhere in the view's story (`{"write": <book>}` in a step's script) always opens
  spine-left, the entry on the right-hand page — in every step and in the whole view, also when the question comes in
  from its right. Other books keep FR121. Verified: `parity_steps.py`, `parity_phonebook.py` (the book's root the same
  in the editor and the SVG), frames of step 2 (writing) and step 5 (the friend's light landing on the right-hand page).
- **FR134. After Yoshi wrote the entry, no update light and no light from the server up to Tailscale.** (User: *after
  Yoshi has written, a light with the ip goes from Tailscale up to the phonebook — remove that light. Also, after that,
  a light goes from your new SelfPrivacy server to Tailscale — remove that light.*) **The update light:** in the steps
  of a view's story, a book a runner writes gets no update light (`n.lights.update`, *ip …* on `e3`) in any step — the
  runner brought the entry (before, only the writing step left it out; steps 3–5 still had it). The whole view keeps it:
  there it is how *Tailscale writes your name* is shown. **The tunnel light:** in a story step, a tunnel through the
  router's gates no longer shows your server calling out (the light from the server up the tunnel); only your friend's
  light coming in on it (and the stranger bouncing off the shut fire wall) remain. The whole view keeps the call out.
  **Step 5** lasts one lookup now, 9 s (was 10.6 s = the update + a lookup). Verified: `parity_steps.py` (gate lights
  and book animations the same in the editor and the SVG), `ui_steps.py` (⏩ round from step 5 in 5 clicks, step 5 → 0
  after 9 s + fade), line + book parity, all views open; a list of every moving light in steps 3 and 5 and the whole
  view, and frames of step 5 looked at. *Changed since:* step 5 lasts its script (Jazz, ≈ 32 s) and the book stays
  shut in steps 3 and 4 (FR136).
- **FR135. The own key goes into a vault that has the KeePass logo as its lock — not into the logo.** (User: *after step
  phonebook, Mario should put the own key in a vault that has the KeePass lock as lock, not in the KeePass lock itself.*)
  Before, the vault was a small box filled by the KeePass logo, so the copy of the key flew into the logo. Now the vault
  is a small safe (`VAULT` in both renderers, 34 × 28): a dark inside, a door hinged on the left, and the KeePass logo
  (14 × 14) on the door's right as its lock. Step 3 opens it, puts the copy in, and shuts it:
  `{"get": "vault"}, {"open": "vault"}, {"copy": "idkey", "from": "server", "in": "vault"}, {"close": "vault"}`.
  `open` / `close` work on a vault the runner holds (its door swings like a safe's, `SCENE.OPEN`); a `copy` into a vault
  flies from the box into its inside and lies there (`VAULT.IN`, drawn over the runner while it flies, so the vault
  doesn't hide it); the shut door covers it on the way home. Verified: `parity_steps.py` (the door and what lies inside
  animate the same in the editor and the SVG), `ui_steps.py`, line + book parity, overlap scan, all views open; editor
  and static-SVG frames of the vault shut with the logo, opening, the key going in and lying inside, and the door shutting.
  *Changed since:* FR177 — in the first install the vault is parked at your computer's corner and a keyring is laid in it; open ·
  copy · close stays in the backup stories (`tsb0`, FR161).
- **FR136. The book opens only to be written and to be read; Jazz Jackrabbit makes your friend's call.** (User: *the DNS
  phonebook opens twice after Yoshi wrote the domain and ip in it, then a 3rd time to read out the friend's ip. Only open
  it when Yoshi writes to it, and then when the friend looks up the ip with the domain it got from Mario. Make Jazz
  Jackrabbit receive the domain from Mario at the friend's phone, run with it through the internet to the DNS phonebook,
  get the ip address from the line Yoshi wrote, run back through the internet, through the tunnel via Tailscale to the
  SelfPrivacy server and pick up this Jitsi Meet icon, and run it back through the tunnels to the friend's phone — whilst
  also showing the icon at the SelfPrivacy server, to show they are making a call.*) **The book:** in the steps of a view's
  story, a book a runner writes is shut and still in every step where nobody writes or reads it (steps 3 and 4 — before,
  it looped open and shut there); it plays once when Yoshi writes it (step 2) and once when Jazz reads it (step 5). The
  whole view keeps its looping lookup. **Step 5** has a script now (it lasts its script, ≈ 32 s): Jazz (new sprite
  `ic-jazz`, a green rabbit with a red bandana; also in the icon picker) comes out of the phone; Mario, who brought the
  address in step 4 and still holds it (step 4 no longer puts it into the phone), hands it over (`{"give": "domain", "to":
  "jazz"}`); Jazz runs `e_friend` to the internet and `e_ts_friend` up to the book and looks the name up (`{"lookup":
  "tsbook"}`): the book opens, the name goes in, the entry lights up (*✓ … matches ip …*) and the address on that line
  comes out into Jazz's hand (`answer` — its text is the book's own, *ip 98.76.54.32*). Then back over the internet,
  `e_ts_run` to Tailscale and down the tunnel `e_ts_up` to your server; the address goes in, the call shows up on the
  server (`{"show": "jitsi", "at": "server"}` — the Jitsi Meet icon from the user, drawn white on a blue badge, kept as
  `meta.images.jitsi` by `checks/fr136_jitsi_apply.py` *(deleted 2026-12-17: its edit is in the JSON)*; it stays there); Jazz takes a copy (`{"get": "jitsi",
  "from": "server"}`, tag *Jitsi call*) back up the tunnel, through Tailscale and the internet to the phone, where it shows
  up too (`{"show": "jitsi", "at": "friend"}`). Jazz replaces the book's white / gray lights in that step, and in a story
  step the tunnel's gate light is left out too (Jazz takes your friend's way); the stranger still bounces off the shut
  fire wall. New script actions: `give` (hand to hand), `lookup` (a book), `show` (on a box, kept in view), `get … from`
  (a copy of what a box shows). Verified: `parity_steps.py` (now also step 5 in the wifi, USB and VM views; every runner
  animation, the book's and the gates' the same in the editor and the SVG), step 5's 14 shapes and texts the same in both,
  `ui_steps.py` (the book shut in steps 3 and 4; step 5 has Mario and Jazz, its book plays once from Jazz's lookup, it hands
  over to step 0 after its ≈ 32 s), line + book parity, overlap scan, `./dash setups --check`, all views open; frames of
  the hand-over at the phone, the lookup, the call showing up on the server and the static SVG with the call on both ends.
  *Changed since:* FR148 — Mario hands the address to Jazz in the share step (`tsshare`), so the friend's step starts with Jazz on
  his way; FR151 — Jazz is drawn as Big Buck Bunny (id `jazz` kept); FR181 — the friend fetches a movie (tag *the movie*;
  `meta.images.movie`, the jitsi image gone), not a Jitsi call; it is the story's 7th step (FR177).
- **FR137. The steps are run from the caption only; the caption is edited by double-clicking it.** (User: *besides the
  fast forward and reverse buttons add a "next step" / "previous step" in the bottom right, then remove the Steps (0
  account … all … in step, caption) row from the top menu. Just let me edit the caption by double-clicking the caption
  text.*) **The caption box** (bottom right) has `⏮ ⏪ ▶/⏸ ⏩ ⏭ ✕`: ⏮ / ⏭ = the previous / next step (round and round,
  like playing; the tooltip names it), ✕ = the whole view. **The top bar** has no Steps group any more (no step buttons,
  no *all*, no ▶, no *☐ in step*, no *✎ caption*). **The whole view** of a view with a story shows a `▶ step by step`
  button bottom right instead of the caption; it goes back to the step you left with ✕ (else step 0). **The caption**:
  a double-click on its text (when the editor can save) makes it editable in place, all of it selected; Enter or
  clicking away keeps it (the diagram is then unsaved), Esc drops it; while you type the story waits (no next step) and
  the editor's keys stay off (typing Backspace doesn't delete the selected box). **☐ in step** moved into the caption
  box: it shows under the text while a box or line is selected. Editor only — the static SVG's caption has no buttons.
  Verified: `ui_steps.py` (rewritten for the caption: ▶ step by step, ⏭ through all 6 steps and round, ⏮ round back,
  ⏸ / ⏪ / ⏩ as before, ☐ in step from the caption, the double-click edit with Esc / Enter and Backspace not reaching the
  editor, ✕ to the whole view, no Steps group), `parity_steps.py`, all views open; screenshots of the top bar, the
  whole view's button, the caption box and the caption being edited looked at.
  *Changed since:* a link without a step opens a story at its last step; ✕ goes to the whole view, now `;step=all` (FR148). The buttons moved
  from the caption's top row to its last row, bottom-right, on the same pixels in every step; held ← / → = ⏮ / ⏭ (FR154).
  *Changed since (later):* FR183 / FR191 — the buttons (⇤ ⏮ ⏪ ⏸ ⏩ ⏭ ✕, FR165) are the side pane's navigation bar at its top; *▶ step
  by step* stands there in the whole view; ☐ in step is in the bar; the caption is the pane's *Explanation* (a double-click still
  edits it).
- **FR138. The vault stays on Your computer's screen; Mario goes home after handing over the address.** (User: *when
  Mario returns the vault to "your computer", ensure the vault is stored on the screen of "your computer", so that it
  doesn't disappear. Ensure Mario returns from your friend's phone to your computer once he dropped off the hostname —
  after he handed it to Jazz Jackrabbit, not before.*) **On a screen:** `{"put": X, "in": <box>, "screen": true}` (or
  `"left"` / `"right"`: that half) puts a thing onto the screen of a box drawn as a laptop (its icon's `data-screen`, FR127)
  instead of into it: it flies there, shrinks to fit and **stays** — also in every later step of the story (the step's end
  state carries what lies on which screen, `end.stored`). A copy of it can be got off the screen
  (`{"get": X, "from": <box>}`, FR136); a vault's copy holds what the vault holds. A box without a screen (the VM views'
  *Your computer*, a box around the server) takes the thing in as before. Step 3 now ends with the KeePass vault on Your
  computer's screen, where it stays in steps 4 and 5. **Home again:** step 5 has Mario run back along the share line
  right after Jazz took the address (`{"give": "domain", "to": "jazz"}`, then `{"run": ["e_share", "e_sharevm"], "back":
  true}`); then Jazz makes the call; Mario fades out at Your computer at the story's end. Verified: `parity_steps.py`
  (steps 3–5 in the box, USB, wifi and VM views), `ui_steps.py`, line + book parity, overlap scan, all views open;
  frames of the vault landing on the screen, still there in steps 4–5, and of Mario running home looked at.
  *Changed since:* the hand-over to Jazz and Mario's way home are in the share step, so the friend's step starts with Jazz on his way (FR148).
  *Changed since (later):* FR177 — in the Tailscale, Cloudflare and Tor-only first installs the vault comes out of the CLI and is
  parked at your computer's lower-left corner (`put vault, beside: you`), and that screen plays the CLI recording; laying things on
  a screen is still used by the DuckDNS / port-forward stories and the backups.
- **FR139. A Scenario toggle for the Tailscale story; scenario "Reinstall": the old machine goes out of the closet first.**
  (User, on branch `reinstall-and-backup-restore`: *add the scenario: you install again even though Tailscale already has
  the previous machine registered, so it first should clean out the old machine (data) from the closet at Tailscale.*)
  **The toggle:** `meta.toggles` gains `scenario` — *First install* (`first`, the default) · *Reinstall* · *Restore a
  backup* — offered only in Tailscale views (elsewhere the group says *— n/a* and the hash has no `scenario`). The three
  share one layout (`sameLayout`), so a Tailscale view's key ends in `;scenario=first` for all three: the note hidden in
  cable/0a (`tslife`) now has that key and stays hidden in every scenario. The six first-install steps are
  `"scenario": ["first"]`; each scenario is its own story (step by step from its own step 0). **Reinstall**
  (`fr139_scenarios_apply.py`, run after `fr124_steps_apply.py`; the install steps are copied from the first install, so
  they follow it): **0 new key** — the one-time key was used up, Mario gets a new one at Tailscale; **1 install again** —
  as the first install, but at Tailscale the closet still holds the old machine: its name (*old:
  selfprivacy.tail1234.ts.net*) on the top board and its IP address on the bottom one. Mario lights the fire and throws
  both in, one after the other, then registers as before (caption: remove the old machine in Tailscale's admin console,
  else the new server would get the name *selfprivacy-1*; then it gets the same name back); **2 phonebook** — the helper
  writes the name again. The engine: a fire that is still burning keeps burning when it is lit again, and a second throw
  flares it again (key frames never go back in time).
  *Changed since:* FR143 / FR145 — Scenario is offered for Direct IPv6 and Cloudflare too (port-forward and Tor only: *— n/a*, the
  hover says why, FR155); req 202 / FR166 — the reinstall's step 0 (`tsr0`, *A token that is still valid*) needs only a still-valid
  API access token, and in step 1 dash deletes the old machine through Tailscale's API once you say yes; FR167 — a *Backup* toggle
  follows Scenario in the restore stories; FR184 — `tslife` is a side-pane card in every Tailscale view, no longer hidden in cable /
  0a.
- **FR140. Scenario "Restore a backup": a backup device above the internet, the server burns down, a restore from the
  backup.** (User: *you restore from a backup. Draw a 3rd laptop icon above "the internet" called "SelfPrivacy backup
  device". Make Mario get a backup icon from the SelfPrivacy "your new private server" laptop and carry that through
  Tailscale to the internet cloud to the backup laptop. He brings the KeePass vault (again made at the server) and stores
  that stuff on the screen of the backup laptop. Then, when the restore starts, show the SelfPrivacy laptop burn into
  flames, and restart the process, except Mario gets the light from the backup laptop along with the backup database and
  the SelfPrivacy backup.*) **The box:** `backupdev`, a green laptop (*SelfPrivacy backup device*, "free & in your own
  hands") above the internet, left of your friend's lookup line; its pipe `e_backup` leaves its right side and goes into
  the internet's left (`_H`), clear of its label; both only in the restore scenario. **The backup:** a new icon
  `ic-backup` (a database with a circular arrow, drawn here in the icons' own style rather than taken from an image
  search), carried low on Mario's left so the vault above his head doesn't hide it. **0 backup:** Mario runs the netboot
  cable to the server, a backup comes out of it (`{"get": "backup", "from": "server"}` — out of the box itself), he fills
  a KeePass vault with a copy of the server's own key (open · copy · close, FR135), runs through Tailscale (`e_ts_up`,
  `e_ts_run`) and up the backup pipe, and puts the backup on the left half of the backup laptop's screen and the vault on
  the right half (FR138 — they stay there). **1 fire:** `{"burn": "server"}` — flames grow over the server laptop, it
  fades away, the flames die down; its spot stays empty. **2 restore:** the install light comes out of the backup laptop,
  copies of the backup and of the vault (with the key in it) come off its screen — the originals stay; Mario runs back
  the same way to where the server stood, the server is hammered up out of the light (FR131), the backup goes in, the key
  comes out of the vault (`{"take": "idkey", "from": "vault"}`) into the server, and the vault is shut: the same machine
  for Tailscale, the same name and address, nothing to clean out (the key backup is planned, round0 R2). The light now
  rides a little further right (`dx` 20) so it shows beside the vault. Verified: `parity_steps.py` (all three scenarios,
  box / USB / wifi / VM views), `parity_lines.py` (the restore views' pipe), `parity_phonebook.py`, `ui_steps.py`, the new
  `ui_scenarios.py` (the toggle only in Tailscale views, hash, each scenario's first caption, the backup device only when
  restoring, the hidden note hidden in all three), overlap scan, all views open; frames of the closet being cleaned out,
  the backup and vault reaching the backup laptop's screen, the server burning, and the restore looked at.
  *Changed since:* the backup device is a big laptop with a vault in it that keeps the last three stamped copies of the server's
  state and burns the oldest; a backup is a small laptop (`snap`) with the KeePass vault of that moment on its screen, not an icon
  on the big laptop's screen; the restore takes a copy of the newest out of the vault (FR161).
  *Changed since (later):* FR167 — with *Backup › Backblaze* the device is drawn as Backblaze B2 and the restore is reworded (a new
  stick, the app's restore); FR172 — a restore draws no USB stick.
- **FR141. The Direct IPv6 + DuckDNS route told in steps, like the Tailscale story.** (User: *give the Direct IPv6 + DuckDNS
  route the same step-by-step story the Tailscale route has, reusing its engine and improvements, so the route's real
  behaviour and its gaps become visible … take the Tailscale diagram as a starting point for the DuckDNS free option.*)
  **The story** (`checks/fr141_ipv6_steps_apply.py`, run after the two Tailscale scripts; view
  `setup-map;method=cable;net=0a;reach=ipv6;name=duckdns`, box / wifi / USB / VM views alike): **0 account** — you, the
  DuckDNS book and your line to it (`e9`): Mario runs up to DuckDNS (*name claimed ✓*), gets the name, a KeePass vault
  appears, a copy of the **token** comes out of the book into it (`token`: a new carried thing, an orange key *DuckDNS
  token* — it is not used up, so it is kept), and home the vault goes onto your computer's screen. **1 install** — + the
  server, the router, the cable: the token comes out of KeePass on the screen (`{"get": "token", "from": "you"}`), the light
  and the name go down the cable, the laptop is hammered up, the name and the token go in and the server's **IPv6
  address** comes out (*Your SelfPrivacy IPv6 address: 2001:db8::1* — the documentation prefix, never a real address),
  *IPv6 found ✓*. **2 phonebook** — + `e_duck_srv`: **the server writes its own entry** — the new script action
  `{"update": "duck"}` sends the address up the book's update line as FR121's light and the book plays once in write mode
  (the pencil); nobody carries it, no helper at a company; *again every 5 minutes*. **3 fire wall** — + the internet, the blue
  pipe, the red IPv6 note and its lines: Mario runs home, along the note's line to the router's fire wall and **opens it by
  hand** (`{"open": "firewall", "of": "router"}`: the bricks slide down and stay down, into the next steps — `close` shuts it
  again), the address goes into the router, *TCP 443 → 2001:db8::1 ✓*; on IPv6 there is no receptionist, nothing else opens.
  **4 share** — the share line (`e_share` / `e_sharevm` are drawn in the IPv6 views too; `e9` now leaves your computer's top
  20 px further right, clear of the share line's stub). **5 friend** — Jazz gets the name, looks it up in DuckDNS (the answer
  is the server's own address) and goes **straight to the server** through the opening — no company in between — the call
  shows up on both ends; then a knock on the IPv4 way (FR142). **6 gaps** — Jazz comes again and is refused at the server's
  door (*✕ refused: the server listens on IPv4 only* — a red sign: `{"pop": …, "bad": true, "dur": s}`); the caption lists
  the route's gaps today: the web server listens on IPv4 only, no automatic certificate, the updater may send a temporary
  address, its service is lost on reboot (`docs/diagrams/network_explanations.md` § ipv6-duckdns). **Engine, both
  renderers:** a step's own `texts` for the things carried (`"texts": {"ip": …, "domain": …}`, carried into the next
  steps); `{"appear": box, "foot": true}` puts a runner at the box's bottom edge (Mario in front of your computer); in a
  story step a direct (gate-row) route shows no gate lights — the visitors are runners and the wall is worked by hand —
  and the wall's state is part of a step's end state (`end.gates`); a book the server updates is the story's book like one
  a runner writes (FR133 / FR136: spine-left, still when nobody writes or reads it), only the update step keeps its light.
  Facts: the box's updater sends only `ipv6=` (`tools/add-cloudflare.sh`), and per DuckDNS's spec an explicit `ipv6`
  switches the auto-detected IPv4 off — so the A record is whatever the website filled in when you claimed the name, and
  an IPv4 visitor can only end up at your router (FR142). Verified: `parity_steps.py` (every step of both IPv6 names in all
  three scenarios, plus wifi / USB / VM steps — items, every runner, book and gate animation, caption and hash the same in
  the editor and the SVG; the Tailscale views unchanged), `parity_lines.py`, `parity_phonebook.py`, `ui_scenarios.py`,
  `ui_steps.py`, overlap scan, `./dash setups --check`, all views open; editor frames of every step looked at (the vault
  filling, the token out of the screen, the hammering, the update light and the pencil, the wall sliding open, the hand-over,
  the lookup, Jazz through the opening, the call, the knock, the refusal). *Changed since:* Jazz is bounced at the IPv4
  pipe's entry before he takes the IPv6 way, and step 6 is the caption alone (FR147).
  *Changed since:* the gaps step is gone; the gaps close the friend's caption, the story's last step (FR148).
  *Changed since:* FR149 — in the box views steps 4–5 send the link to two friends, one on IPv6 and one IPv4-only, and only the
  IPv4-only one (Ferris, FR151) is bounced; FR160 — step 0 shows the `duckwarn` card (in the side pane since FR183).
- **FR142. The IPv4 way is drawn too, and it is blocked at the router.** (User: *with portforwarding, and show a separate
  ipv4 tunnel and an ipv6 tunnel and show how the ipv4 is blocked.*) A yellow pipe **`e_v4`** *IPv4 · blocked: no
  port-forward* comes out of the internet's bottom, right of the blue IPv6 pipe, runs below it and ends at the router's
  wall under the IPv6 exit — nothing continues inside: on IPv4 the router has no port-forward (the IPv6 route needs none),
  so no visitor gets in that way, and a friend on an IPv4-only network can't open the link at all. `blocked: true` on a
  pipe: in the whole view a light comes in from its start every 8 s, stops short of its end, turns red with a ✕ and backs
  off (`blockedLoop` / `blocked_svg`); in a story step the script says when — `{"knock": "e_v4"}` (2.6 s; the friend step,
  after the call). `labelMid: true` puts a plain pipe's label on its longest level stretch. Box views only (the VM views
  have no router). Verified: `parity_lines.py` compares the loop's five animations in both IPv6 names (and finds none
  elsewhere); the knock is part of the step parity; frames of the whole view and of the knock looked at. *Changed since:*
  the `knock` action is retired — in the story Jazz himself is bounced (`bounce`, FR147); the whole-view loop stays.
- **FR143. The Scenario toggle in the IPv6 views: Reinstall and Restore a backup — a new address, the fire wall again.**
  (User: *build it for First install, reinstall and restore a backup.*) The toggle is offered for `reach=ipv6` too (same
  layout: an IPv6 view's key ends in `;scenario=first`; `hideIn` keys migrated — none existed). The book's entry follows the
  scenario: an `entryWhen` value may nest one more toggle (`{"reach": {"ipv6": {"entry": "…::1", "scenario": {"reinstall":
  "…::2", "restore": "…::2"}}}}`), so after a reinstall or a restore DuckDNS / the registrar holds the new address
  *2001:db8::2*. A story may start with things in place: `step.stored` (the KeePass vault with the token on your computer's
  screen) and `step.gates` (the fire wall open since the first install). **Reinstall** — 0 *token*: the name and the token
  are still yours, the token comes out of KeePass (*same name, same token*); 1 *install again*: the same name and token,
  but **a new IPv6 address** (it is made from a secret created during the install, so it probably changes); 2 *phonebook*:
  the server overwrites the old entry within 5 minutes; 3 *fire wall*: the old opening named the old address, so the wall
  shuts (`close`, *the old opening: the old address* in red) and Mario opens it again for the new one. **Restore** —
  0 *backup*: a copy of the KeePass vault and the server's backup go out through the router (the fire wall only stops what
  comes in) and straight over the internet to the backup device **`backupdev6`**, a green laptop right of the DuckDNS note
  and left of the lookup line, whose pipe `e_backup6` drops from its right-hand edge into the internet's top; 1 *fire*;
  2 *restore*: the light, the backup and the token come back the same way, the server is built up, gets its data and the
  token — and a new address; 3 *phonebook*; 4 *fire wall again*. Verified as FR141 (`ui_scenarios.py` now also switches the
  IPv6 views through the three scenarios and checks the backup device and the IPv4 pipe); frames of the token out of KeePass,
  the wall shutting and opening again, the backup and the vault on the backup device, the restore looked at.
  *Changed since:* FR161 — a backup is a stamped copy holding the KeePass vault of that moment; the backup device's vault keeps the
  last three and the oldest burns; the restore takes the newest out. FR167 — a Backup toggle (Backblaze · Own device) in the restore
  stories. FR153 — at a VPN level with a server tunnel the address stays the same, so there are no phonebook or fire-wall steps.
- **FR144. The same story for Direct IPv6 with a bought domain.** (User: *and then for
  `setup-map;method=cable;net=0a;reach=ipv6;name=buy`.*) 0 *domain* — Mario runs the *you edit this by hand* line to the
  registrar's book (*bought ✓ (€/yr)*) and gets the domain; 1 *install* — the domain baked in, the address printed: nothing on
  the server updates the phonebook on this route; 2 *phonebook* — Mario carries the address up to the registrar's book and
  **writes it by hand** (the runner's write, FR129; *×5: api · cloud · git · matrix · meet* — gap: the installer prints only
  the bare domain's record); 3 *fire wall*, 4 *share*, 5 *friend* (Jazz reads the registrar's book over `e_pb_friend`) and
  6 *gaps* as in FR141 (a certificate would come from DNS-01 through the registrar's API or HTTP-01 over port 80).
  Reinstall: the domain stays yours, a new address, the five records edited by hand again, the fire wall again. Restore:
  the backup only (no token), then the records by hand and the fire wall again. Verified as FR141 (both names in every
  check); frames of the purchase, the writing by hand, Jazz at the registrar's book looked at.
  *Changed since:* FR147 — Jazz is first bounced at the IPv4 pipe; FR148 — no step 6, the gaps close the friend's caption; FR150 —
  two friends in the box views, the IPv4-only one bounced with *no IPv4 address*; req 207 — six records (auth added): the sign reads
  *×6: api · auth · cloud · git · matrix · meet*; verify item 53 (2026-12-17) — the captions of `v6b2` (fr141 script) and of the VPN
  steps `vpbserver64`, `vpbv6pf4`, `vpbpf4`, `vpbpfp4`, `vpbv6pfp4` (fr153 script) list all six too: *api., auth., cloud., git.,
  matrix. and meet.* (they listed five, without auth; `pfb2` already listed six).
- **FR145. The Cloudflare Tunnel route with a bought domain told in steps, in three scenarios.** (User: *now do the same for
  cloudflare.*) **The story** (`checks/fr145_cloudflare_steps_apply.py`, run fourth, after the Tailscale and IPv6 scripts; view
  `setup-map;method=cable;net=0a;reach=cloudflare;name=buy`): **0 domain** — Mario runs your line to *Buy a domain* (*bought ✓
  (€/yr)*), then the line from there to Cloudflare's book (*nameservers → Cloudflare ✓*): a copy of the domain goes into the
  book — once, by hand, the domain is pointed at Cloudflare's phonebook. **1 token** — along *account + tunnel → copy its
  token* to the token box (*tunnel made ✓*): a KeePass vault appears, a copy of the **tunnel token** comes out of the box into
  it (the `token` thing with the step's own tag — a tag is overridden like a text, but only where a tag would show, not on a
  thing lying in a vault), and home the vault goes onto your computer's screen. **2 install** — the token comes out of KeePass,
  the light and the domain go down the cable, the laptop is hammered up, the domain and the token go in, and Mario takes a copy
  of the token out through the router's lane to Cloudflare: it goes into the company (the token identifies the tunnel),
  *tunnel connected ✓ (4 connections out)*; the internet and Cloudflare's way on to it are shown from here. **3 names** — at
  Cloudflare, *×5 names, by hand: api · cloud · git · matrix · meet*; Mario hands the domain to **Yoshi** (Cloudflare's helper),
  who takes it up *Cloudflare writes your name* and writes the book (spine-left, FR133), comes back and vanishes; Mario runs
  home down the tunnel. **4 share** — home along the cable, the name again, and the share line **`e_sharecf`** (box views;
  `e_sharevmcf` in the VM views): it runs *above* the *Buy a domain* box, since the Tailscale / IPv6 one would thread between
  that box and the token box and hide under your line to the registrar. **5 friend** (`visitors`: the stranger bounces off the
  fire wall) — Jazz gets the name, looks it up (the answer is Cloudflare's relay address) and goes to Cloudflare's relay, where a
  red sign says *Cloudflare ends the encryption here: it can read everything*; then down the tunnel to the server, the call,
  and back. **6 gaps** — Jazz comes again and finds *✕ no tunnel after a reboot: the connector's service is gone* (the
  installer writes the service to `/run`); the caption adds the 100 MB request limit and the video terms. **Reinstall** —
  0 *token*: the token, the tunnel and the five names are still yours (*same token, same tunnel, same names*; the token out of
  KeePass); 1 *install again*: the same token up the tunnel, *same tunnel ✓ — the same addresses*, old links keep working (and
  a leaked token is refreshed on the tunnel's page). **Restore** — 0 *backup*: a copy of the vault and the backup through the
  tunnel and Cloudflare to the backup device (FR140's `backupdev` / `e_backup`, now in the Cloudflare restore views too; the
  Scenario toggle is offered for `reach=cloudflare`, `e12`'s hidden-in key migrated); 1 *fire*; 2 *restore*: the light, the
  backup and the token come back, the server is built up and joins the same tunnel. **Engine:** a step's `texts` are handed on
  even where no runner moves (a wifi view's first step: nothing runs the cable, but the name must not fall back to Tailscale's).
  Verified: `parity_steps.py` (every step of both Cloudflare names in all three scenarios, plus wifi / USB / VM steps, 0
  problems), `parity_lines.py` (the share lines, the restore views), `parity_phonebook.py`, `ui_scenarios.py` (the Cloudflare
  views switched through the three scenarios; the route without a story, port-forward, still has no choices), `ui_steps.py`,
  overlap scan, `./dash setups --check`, all views open; editor frames of every step looked at.
  *Changed since:* the hand-over is in the share step and the gaps step is gone; the gaps close the friend's caption (FR148).
  *Changed since:* step 1 runs your line to Cloudflare the company and takes the token out of a safe there, as the Tailscale story
  does; the token box and its dashed lines stay in the whole view only (FR158). The free plan's limits are a warning box in the
  story's first steps (FR160); the restore story uses the backup device's vault of copies (FR161).
  *Changed since:* FR163 / FR168 — one Cloudflare API token; dash's line makes the tunnel, its routes and names, and brings the
  tunnel token home; the same line installs and the server dials out by itself (`cf0` domain · `cf1` *Make one API token* · `cf2`
  *One line: dash makes the tunnel and the names* · `cf3` *The same line installs; the tunnel dials out* · `cfkeep` · `cf4` ·
  `cf5`). A reinstall or restore makes a NEW tunnel with the same addresses (not *the same token, the same tunnel*). FR185 —
  `cfkeep` puts the server's keys into KeePass (7 steps). FR184 — the captions are the user's.
- **FR146. The free quick tunnel told in steps: nothing beforehand, a random name, a new name at every restart.** (User: *now
  do the same for cloudflare* — the `name=trycf` views.) **0 install** — no account, no domain, no key: the light down the cable,
  the laptop hammered up, *placeholder name: selfprivacy.box*. **1 tunnel** — Mario runs the tunnel to Cloudflare (*quick
  tunnel ✓*) and gets the random name *pink-owl-sky.trycloudflare.com* (the book's entry), carries it back and a copy goes
  into the server (its log, where the installer reads it). **2 phonebook** — Yoshi comes out of Cloudflare with the name and
  writes *Cloudflare (free)*. **3 share**, **4 friend** (as FR145; the caption names the limits: 200 requests at once, no live
  updates, no uptime guarantee), **5 gaps** — *✕ no tunnel after a reboot, and a new name after the next finish step*.
  **Reinstall** — 0 *install again*, 1 *tunnel*: *a NEW random name — old links stop working* (red) and the new name
  *quiet-river-fog.trycloudflare.com* (the book's entry per scenario, nested `entryWhen` on `trybook`), 2 *phonebook*: the
  old name is simply gone. **Restore** — 0 *backup* (no token to keep), 1 *fire*, 2 *restore* with a new random name,
  3 *phonebook*. Verified as FR145.
  *Changed since:* the gaps step is gone; the restart and reboot gap closes the friend's caption (FR148).
  *Changed since:* FR185 — `tc0` starts like `tscli` and a `tckeep` step follows the phonebook (6 steps); FR163 — `tc0` / `tcr0`
  carry the install line (`… --reach cloudflare --name trycf`), `tc4` the app's lines; FR160 / FR184 — a new name at every restart
  and the other limits are on the `trywarn` card; the friend's caption is the user's reviewed text, without gaps.
- **FR147. At the internet, Jazz first tries the IPv4 way and is bounced; the book says ipV6.** (User, on
  `setup-map;method=cable;net=0a;reach=ipv6;name=buy;scenario=first;step=5`: *when it opens the phonebook and finds
  yourdomain.org it says "ip 2001:db8::1" — make that "ipV6 2001:db8::1". Then when Jazz goes to the internet, first make it
  try to enter the yellow IPv4 tunnel (being bounced back), highlight the IPv4-blocked message belonging to that tunnel, then
  let it go through the direct IPv6 blue tunnel. Do not show the extra IPv4 walk saying "refused: the server listens …" — show
  that message directly when it is bounced at the entry of the yellow tunnel, and put the circular forbidden icon over the
  tunnel.*) **ipV6:** wherever a book shows or hands out an address, an IPv6 one is labelled *ipV6* — the entry line on the
  page, the *✓ … matches …* and *✎ … written* captions, the update and answer lights, the address Jazz carries; an IPv4 one
  stays *ip* (`ipTag` / `ip_tag`, both renderers). **The bounce:** a new script action `{"bounce": line, "at": px, "say":
  text, "dur": s}` — the runner runs `at` px (40) into the line from its start, is bounced back to the start (0.5 s) and
  waits there, still facing in, while the forbidden sign (`ic-block`, 0.8 × the pipe's width, on a dark disc) pops onto the
  pipe where it was stopped and **stays**; the line's label lights up in a red frame (both renderers now record where every
  label is drawn, `LABELS` / `labels`) and the reason (*✕ refused over IPv4*) shows under the sign, ending at the sign's
  right edge so it stays clear of the internet's label, for `dur` s (2.4). **Step 5** of both IPv6 names: Jazz looks the
  name up, comes back down to the internet, is bounced at the yellow pipe's entry, then goes through the blue IPv6 pipe to
  the server as before; the knock at the end is gone (`knock` is retired; FR142's whole-view loop stays). **Step 6** *gaps*
  is the caption alone now (12 s, nobody walks): the server's refusal is no longer acted out. The friend captions tell it in
  that order. **Keeping your layout:** re-running the step scripts had overwritten the route you gave the IPv4 pipe in the
  editor; the scripts now go through `checks/keep_layout.py` (`put`): an item they write that already exists keeps its
  position, size, route offsets, hidden-in keys and look, and one-time moves (`e4`, `e9`) are made only once — a re-run of
  all four scripts leaves an edited diagram byte-for-byte unchanged. Verified: `parity_steps.py` (Jazz's run-in and
  spring-back, the sign, the label frame and the text the same in the editor and the SVG; the *ipV6* answer; every story),
  `parity_lines.py`, `parity_phonebook.py`, `ui_steps.py`, `ui_scenarios.py`, overlap scan, `./dash setups --check`, all
  views open; frames of the lookup (*ipV6 2001:db8::1* on the page and in the caption), the bounce with the lit label and
  the sign, Jazz on the blue pipe, the DuckDNS, wifi and USB views looked at; the four scripts run twice on the edited
  diagram leave it unchanged.
  *Changed since:* FR148 — no step 6; FR149 / FR150 — in the box views the IPv4-only friend is the one bounced and Jazz goes
  straight over IPv6 (`v6d5`, `v6b5`); only the VM copies still bounce Jazz.
- **FR148. A story's link opens at its last step; the share step ends with Mario home; each story ends with the friend's call.**
  (User, on `setup-map;method=cable;net=0a;reach=ipv6;name=buy;scenario=first`: *what is shown at first sight should only be
  the last step (…;step=5). The last step should not start with Mario walking back from the friend's phone — that should be
  finished the step before; it starts with the friend going with the URL to the DNS phonebook. For all diagrams, if you open the
  URL it should be the visualisation of the last step.*) **First sight:** a link without `;step=` to a view with a story opens
  at its last step (playing, as `;step=<last>` does; the hash gets the step); the whole view is `;step=all` — ✕ in the caption
  goes there, and `▶ step by step` comes back. From a story's last step, changing a toggle (another scenario, route or install)
  opens the new view at its last step; from any other step the step number is kept, as before. Views without a story and the
  other diagrams are unchanged. The static renderer mirrors it: a state without `"step"` renders the last step (so
  `docs/diagrams/setup-map.svg` is now the Tailscale story's last step with its caption), `"step": "all"` the whole view.
  **The hand-over:** in every story Jazz now comes out of the phone, takes the address from Mario and Mario runs home in the
  **share** step; the friend's step starts with Jazz on his way to the internet and the phonebook (Tailscale, both IPv6 names,
  both Cloudflare names). **The friend's call is the last step:** the separate *gaps* steps (IPv6 step 6, Cloudflare buy
  step 6, quick tunnel step 5) are gone; their gaps close the friend's caption (*Gaps today: …*). Checks: the whole-view
  comparisons (`parity_lines.py`, `parity_phonebook.py`, `overlap_scan.py`) ask for `;step=all`; `smoke_all_views.py` opens
  every view as first seen and every setup-map whole view (491 views); `ui_steps.py` checks the first sight (the last step,
  playing; Mario standing at home and Jazz there from the start) and the hand-over in step 4; `ui_scenarios.py` checks the first
  sight of the IPv6 and Cloudflare stories and the move from one scenario's last step to another's. Verified: all of these and
  `parity_steps.py`, `./dash setups --check`; frames of the first sight, the start and end of the friend's step, the hand-over in
  the share step, the whole view and the static SVG looked at.
  *Changed since:* FR183 / FR191 — ✕ and *▶ step by step* are in the side pane's navigation bar (`#stepnav`), not in the caption;
  FR181 — the friend fetches a movie, not a call.

- **FR149. DuckDNS: two friends, one on IPv6 and one on IPv4 only, set off together; the IPv4 one is bounced, the other goes on.**
  (User, on `setup-map;method=cable;net=0a;reach=ipv6;name=duckdns;scenario=first;step=5`: *instead of 1 phone that sends Jazz out,
  have 2 friends' phones, one IPv6 and one IPv4, and show the IPv4 phone gets bounced. Make Mario bring the domain to both — not walking
  up and down 4 times: visit the one phone, then the other, then go back. Don't let Jazz walk twice: take Jazz and his/her cousin (or
  its parrot), let them go together, and show the one from IPv4 being blocked while the other one continues.*) **The view (DuckDNS,
  the box views):** the phone you had is now *A friend's phone · IPv6* (a box's label can change per view: `labelWhen`, resolved like
  `entryWhen`, both renderers); a second phone, *A friend's phone · IPv4 only* (`friend4`), stands under the internet, clear of the
  step's caption panel, with a short grey pipe straight up into the internet (`e_friend4`); a dotted line runs from under the first
  phone to the second (`e_share2`). **Step 4, Send two friends the link:** Mario takes the link along the share line to the first
  phone, Jazz comes out and gets a copy (a hand-over can give a copy: `give` … `copy: true`), Mario goes on along the new line to the
  second phone, where Jazz's cousin comes out (a new runner, `cousin`: Jazz in yellow, like the IPv4 pipe, with a purple bandana,
  `ic-cousin`) and takes the link, and Mario goes back home. **Step 5, Two friends open the link:** Jazz and his cousin leave their
  phones at the same moment and meet at the internet; they go up to DuckDNS together, the cousin a little behind, and it waits its turn
  in the queue (`near`: it stops 140 px before the line's end); both look the name up — Jazz gets *ipV6 2001:db8::1*, the cousin an
  IPv4 card, *ip 203.0.113.7* (a documentation address; `lookup` … `as: "answer4"`, its text from the step's `texts`). Going down,
  the cousin leads (`from: "here"`: it goes on from where it stands on the line); at the internet it tries the yellow IPv4 pipe and is
  bounced (FR147: the forbidden sign, the lit label, *✕ refused over IPv4*), goes home, puts the address into its phone and shows
  *✕ no call*; meanwhile Jazz goes on through the blue IPv6 pipe to your server and back with the call, as before. Why the IPv4 phone
  gets refused at your router: DuckDNS's update address has no IPv6, but the server's updater sends `ipv6=` only, and then DuckDNS
  skips its IPv4 detection (DuckDNS spec), so the name's IPv4 entry is at most what was noted when you claimed it, your router's address
  if you did that at home. The caption says so. **Engine (both renderers):** `{"together": [branch, …]}` — each branch (an action or a
  list of actions) starts at the same moment and the script goes on when the last one is done (a branch moves only its own runner);
  `{"when": id}` on an action — it happens only where that box or line is drawn. **Not changed:** the VM views of DuckDNS (no router and
  no IPv4 pipe drawn) keep the one friend in their own copies of steps 4 and 5 (`v6d4vm`, `v6d5vm`); the bought-domain story keeps one
  friend. Verified: `parity_steps.py` (the DuckDNS share and friends steps in the cable, wifi and VM views: every runner animation, 36 in the friends step, the same in the editor and the SVG), `ui_steps.py`, `ui_scenarios.py`, `parity_lines.py`, `parity_phonebook.py`, overlap scan (180 states), `smoke_all_views.py` (0 errors), `./dash setups --check`; frames of Mario's trip, the two runners setting off, the queue at DuckDNS, the bounce while Jazz goes on, the cousin's way home, the whole view and the wifi / VM / bought-domain views looked at; the four apply scripts run twice leave the diagram unchanged.
  *Changed since:* the user moved the second phone under the first in the editor and coloured the first phone's pipe blue (IPv6) and the
  second's yellow (IPv4); the bought-domain story has the two friends too (FR150).
  *Changed since:* FR151 — the cousin is Ferris, Rust's crab (not Jazz in a bandana); FR181 — its red sign reads *✕ no file access*.
- **FR150. A bought domain: the same two friends as DuckDNS.** (User: *apply the tunnel structure of
  `setup-map;method=cable;net=0a;reach=ipv6;name=duckdns;scenario=first;step=5`, with the 2 phones, to
  `…;name=buy;scenario=first;step=5`.*) The second phone, its pipe and Mario's line to it (`friend4`, `e_friend4`, `e_share2`) and the
  first phone's *· IPv6* label are drawn in the bought-domain box views too, as the user laid them out (the second phone under the
  first; blue pipe for the IPv6 phone, yellow for the IPv4-only one). Step 4 is FR149's: Mario takes the link to both phones in one
  trip. Step 5 is FR149's, with what the registrar's phonebook really gives the IPv4-only phone: it holds only the IPv6 (AAAA) records
  you wrote by hand in step 2, so the cousin's card reads *no IPv4 address* and at the yellow IPv4 pipe it is bounced with *✕ no IPv4
  address*. The caption adds that an IPv4 record for your router wouldn't help: no port-forward. Jazz goes on over IPv6 and back with
  the call, as with DuckDNS. The VM views keep the one friend in their own steps (`v6b4vm`, `v6b5vm`), with the old caption. The
  scripts now write whole numbers the way the editor saves them (`2`, not `2.0`), so re-running them after an editor save leaves the
  file byte-for-byte unchanged. Verified: `parity_steps.py` (the bought-domain share and friends steps in the cable, wifi, usb and VM
  views: every runner animation, 35 in the friends step, the same in the editor and the SVG), `ui_steps.py`, `ui_scenarios.py`,
  `parity_lines.py`, `parity_phonebook.py`, overlap scan (180 states), `smoke_all_views.py` (0 errors), `./dash setups --check`;
  frames of Mario's trip, the cousin's *no IPv4 address* card, the bounce while Jazz goes on, the cousin's way home and the VM view
  looked at; the four apply scripts run twice leave the diagram unchanged.
  *Changed since:* FR181 — the cousin's sign reads *✕ no file access*.
- **FR151. The runners are open-source mascots, and they walk.** (User: *replace the Mario with the Tux penguin, Jazz with Big Buck
  Bunny and the 2nd Jazz with another open source icon. Show them walking, not as a static picture.*) The sprites in
  `docs/icons.svg`, drawn for this diagram: `ic-mario` is now **Tux** (Linux's penguin, after Larry Ewing's drawing; a light outline
  so the black shows on the dark background), `ic-jazz` **Big Buck Bunny** (Blender Foundation, CC BY 3.0) and `ic-cousin`, the
  friend on the IPv4-only phone (FR149), **Ferris**, Rust's crab (CC0). Yoshi is unchanged. The ids stay `mario` / `jazz` / `cousin`,
  so the stories' scripts (`"who"`) and the apply scripts are untouched. **Walking:** each of the three has two walk frames besides
  its standing picture (`ic-<who>-w1`, `ic-<who>-w2`): Tux waddles (leans over the planted foot, the other foot forward), the bunny
  steps with its ears flopping and its arm swinging, Ferris scuttles sideways (its legs in two sets, a claw up in turn). While it
  moves, a runner in `WALKERS` (flow.js, mirrored in docs/gen_flow_svg.py) shows frame 1 at a low of its hop, standing at the high,
  frame 2 at the next low, and so on (a step every `HOP / 2` = 0.16 s); standing still, it shows its standing picture. The frames are
  three `<use>`s, switched by discrete opacity animations on the step's timeline, so pause, seek and fast-forward hold them like
  everything else. Verified: `parity_steps.py` (every runner animation, the frames included, the same in the editor and the SVG),
  `ui_steps.py`, `ui_scenarios.py`, `smoke_all_views.py` (0 errors); frames 0.08 s apart of Tux (Tailscale step 1), the bunny and
  Ferris (DuckDNS step 5) looked at, in the static SVG and in the editor; the static SVGs re-rendered (only the sprites changed).

- **FR152. Each story step shows the dash command that does it; the port-forward route told in steps.** (User: *add each story
  step's dash command to the setup-map diagram, starting with the view `setup-map;method=usb;net=0a;reach=portfwd;name=duckdns` (its
  matrix twin: `index.html#method=usb;net=0a;reach=portfwd;name=duckdns`); every command written out in full, every argument explicit,
  placeholders in <…>, never a real domain, IP or token in the diagram.*) **Data:** a step may carry **`cmd`** — one command, or a
  list of them — or **`cmdWhen`** = `{toggle: {value: cmd}}`, resolved per view like `labelWhen` / `entryWhen` (nested by Install and
  Network: `{"method": {"usb": {"net": {"0a": …}}, "vm": …}}`, `cmd` the fallback); both renderers resolve it alike (`cmdsOf` /
  `cmds_of`; `pickWhen` / `_pick_when` now take what counts as a value). **Shown** under the caption: one monospace line per command,
  written in full. The editor: a `<pre>` that scrolls sideways (its text selectable) with a **⧉** button that copies the whole command;
  the static SVG: a monospace line cut at 60 characters with an ellipsis and the whole command in its `<title>` (the tooltip in a
  browser); the caption box grows 15 px per line. A step done by hand (the account, the router's gates, sharing the link) shows no
  command. **Where the commands come from:** `catalog.json` — the matrix twin builds its cell commands from it (`app.js cellCmd`), and
  the step script builds them the same way (`matrix_cmds`, mirroring `cellCmd0`) with the view's values filled in (`TRANSPORT=https`,
  the name: `<NAME>.duckdns.org` / `<YOUR_DOMAIN>`) and never an address (`install.cable`'s literal `--ip` becomes
  `<TARGET_IP_ON_CABLE>`), and writes them into the diagram as **literal strings**: the diagram shows exactly what you run, nothing is
  resolved at render time, and drift is caught by a check (below). *Decided by Claude with the user away* — the alternative, a reference
  resolved at render time against catalog.json, would make both renderers read the catalog; to switch, `cmdsOf` / `cmds_of` would do
  that and the twin check stays as it is. **The port-forward stories** (`checks/fr152_portfwd_steps_apply.py`, run FIFTH; `pfd0…pfd5`
  DuckDNS, `pfb0…pfb5` a bought domain; first install only — the Scenario toggle is n/a for this route; the share line `e_share` /
  `e_sharevm` is drawn in the port-forward views too): **0 account / domain** as in the IPv6 story (DuckDNS: the token into KeePass —
  the server's timer needs it). **1 install** — the setup's install command; the server is built up and its **LAN address** comes out
  (*192.0.2.10*, a documentation address: the router will need it). **2 phonebook** — `./dash run reach.portfwd-<name> …`, which
  prints the port-forward to make and (DuckDNS) the timer that keeps the name on your public IPv4 (gap today: you add that timer
  yourself) — the token goes to the server and the server's own light writes the book; a bought domain: you write the five A records
  by hand, they point at your router. **3 router** — both gates by hand: Mario takes the LAN address along the note's lines (`e5`,
  `e6`, which ends ON the port) to the router, the fire wall slides down and the barrier lifts (`{"open": "port", "of": "router"}`
  works like `firewall`), *TCP 443 → 192.0.2.10 ✓*; the caption: TCP 80 too for a Let's Encrypt certificate, nothing behind CGNAT.
  **4 share.** **5 friend** — Jazz looks the name up, gets the router's public IPv4 and goes in over IPv4 (`e_pf_b` back) through both
  open gates to the server, and back with the call; the step's commands are the L3 proof: one line with the seven flows and
  `L3.addremove.desktop` on its own; the gaps close the caption. On the VM the lines are the matrix's own words (`./dash vm-reset &&
  …`, *# not wired for the VM …*, *# not wired: L3 over … on the VM …*). **Checks:** `checks/parity_cmds.py` — every command of every
  port-forward view (10 setups × 2 names) equals its matrix twin's cell command (`cellCmd` evaluated in the live matrix page) with the
  view's fixes applied the same way, by-hand steps show none, no line holds an address; `parity_steps.py` compares each step's command
  lines in the editor, the SVG's titles and the data (and now knows a line ending ON a gate is drawn only where that router is);
  `ui_steps.py` reads the install line, clicks ⧉ and reads the clipboard, counts the friend step's two lines and step 0's none;
  `python3 checks/fr152_portfwd_steps_apply.py --check docs/diagrams/setup-map.json` writes nothing and exits 1 when the diagram's
  port-forward steps are not what catalog.json gives — **`./dash setups --check` runs it too**. The views without a story are now the
  `.onion` ones (`ui_steps.py`, `ui_scenarios.py`). Verified: all of these, `ui_scenarios.py`, `parity_lines.py`, `parity_phonebook.py`,
  overlap scan, `smoke_all_views.py`, the five apply scripts run twice leave the diagram unchanged, the docs SVGs re-rendered unchanged;
  screenshots of the editor's caption with its command lines (steps 1, 2, 3 and 5; the VM view) and the static SVG's, frames of the
  gates opening and of Jazz through them looked at.
  *Changed since:* the USB views' install line is the new user's `./dash run install --to-usb <USB_STICK_PATH> --domain …` (req 190):
  the diagram shows that short form, the matrix's run detail the filled-in one; `--domain` replaced `--env DOMAIN=` in every install template.
  *Changed since:* the two friend steps' captions end with what a VPN does and does not change on this route (FR153); the script's
  `--check` compares by content, since a later step script now runs after it.
  *Changed since:* FR183 / FR191 — the commands are the *Commands* part of the side pane's step text (static SVG: `pane_svg`, cut at
  54 characters, `CMD_CHARS`), not under the caption; FR163 / FR164 / FR186 — the Cloudflare, Tailscale and Tor-only stories carry
  theirs too. *Changed since (2026-12-17, verify item 50 — the user: "Fix that"):* the Direct IPv6 stories carry theirs too
  (`checks/v6_step_cmds.py`, written by the fr141 script): the install step (first and again) — on a USB stick ONE line that also makes
  the server reachable, `./dash run install --to-usb … --domain <NAME>.duckdns.org|<YOUR_DOMAIN> --reach ipv6 --name duckdns|buy` (req
  192), elsewhere the install cell then `./dash run reach.ipv6-… --on <setup> …`, the VM its install cell and the *not wired* words — and
  the friends' step, the L3 lines ending in `--vpn off`. DuckDNS's token is asked hidden or read from KeePass (verify item 60), never on a
  line. Not done yet: the VPN levels' own steps (the friend's VPN, the server's tunnel, their phonebook and friends' steps, in the Direct
  IPv6 AND the port-forward views) still carry no command but the tunnel's `# not wired …`. Checks: `checks/parity_cmds.py` (every IPv6
  view, 10 setups × first and reinstall, against the matrix's cells) and `python3 checks/v6_step_cmds.py --check
  docs/diagrams/setup-map.json`, which `./dash setups --check` runs.

- **FR153. "Use a VPN": a VPN toggle with four levels — what a VPN product gives this setup — each drawn where it helps; Mullvad's mole
  does the VPN's work.** (User: *I want to add an option for "use vpn". For example Mullvad VPN supports IPv6 exit. That may impact /
  simplify some of the diagrams / requirements, e.g. `setup-map;method=usb;net=0a;reach=portfwd;name=duckdns;step=5`. I do not know
  whether the vpn option should be a "network" variable, or a "name" variable for some chosen network variables. You decide, then
  implement it and update the diagram / visualisations accordingly; use the Mullvad mole icon for the vpn tasks if it needs to do
  anything.* Then: *if the user selects vpn, show the options No / Yes (IPv6 & port forwarding) / Yes (IPv6 only) / Yes (port forwarding
  only) / Yes (and any other functionality that may be valuable for this setup); for each option show the available list of providers,
  with their price per month and exactly which tier / plan is required, with a deep link; for each functionality level update the diagrams
  to show how the functionality resolves the issues; take into account that a user can also buy one VPN and use it for both the server to
  the internet and the friend's phone to the server at the same time, for some plans (e.g. Mullvad).*)
  **Where it belongs** (*decided by Claude with the user away, kept at the second ask*): a sixth toggle of its own, **VPN** — not a Network
  value (how your server is wired) nor a Name value (what it is called) — whose values are the LEVELS of what a VPN product gives: *No VPN*
  (`off`, the default) · *Yes · IPv6* (`v6`) · *Yes · port forwarding* (`pf`) · *Yes · IPv6 + port forwarding* (`v6pf`). It is offered where
  it changes the picture: the two direct routes, the ones your own network stands in the way of, in the box views — Direct IPv6 (all four)
  and Port-forward (without *IPv6 only*: IPv6 alone changes nothing on an IPv4 route); *— n/a* everywhere else (Tailscale, Cloudflare and
  .onion get every visitor in already; the VM views have no router). The fifth option the user named, *any other functionality*, is not a
  level of its own: what else a VPN brings — your home address out of DNS, CGNAT crossed, the server usable on the move, one account on
  several devices, a fixed address that never needs a phonebook update — comes with these levels and is said in their fine print; a fifth
  value would not change the picture.
  **What each level is, and why it sits where it sits.** A VPN like Mullvad's gives a way OUT only — in over IPv4, out over IPv6 too — and
  no way in (Mullvad removed port forwarding on 2023-07-01), so: `v6` = IPv6 where it is missing, on the FRIEND's phone (an IPv6 exit: the
  IPv4-only friend of FR149 / FR150 gets in) and/or on the SERVER (a tunnel that lets IPv6 IN — ROUTE64, Hoppy: then there is no fire wall
  to open and CGNAT doesn't matter; a home that already has IPv6 needs no tunnel, the caption says so). `pf` = the server gets a public
  IPv4 of its own through a tunnel, with inbound TCP 443 itself — the app and browsers open `https://api.<domain>` with no port number, so
  a random or high port is no use: on the port-forward route it replaces the router's port-forward (no router settings, behind CGNAT too);
  on Direct IPv6 it is the IPv4 way in for the IPv4-only friend, the IPv6 friend still going direct. `v6pf` = both from one tunnel (a
  static-IP service over WireGuard): every friend gets in, nothing on the router at all. Friends need nothing for `pf` / `v6pf`. The user's
  one-account point holds on the friend's side of `v6` (Mullvad: 5 devices on one account, so the owner's own phone and friends' can share
  it); no single product verified does both sides — Mullvad lets nobody in, the server's side is ROUTE64 or Hoppy — so the caption and the
  fine print say which product does which side.
  **The port-forward view the user asked about:** a VPN does not take its router work away by itself; only `pf` does, by moving the
  port-forward to the VPN (and only that gets past CGNAT). The story without a VPN keeps its router step; its last caption says what a VPN
  would change.
  **The pictures** (`checks/fr153_vpn_steps_apply.py`, run SIXTH): the server's VPN is **`vpnsrv`** — a relay like Cloudflare's, below and
  right of the router, labelled per level (*VPN that lets IPv6 in (ROUTE64 · Hoppy)* / *VPN with a public IPv4 of your own (a company)* /
  *A public IPv4 + IPv6 of your own (a company)*) — with the teal tunnel **`e_vpn_up`** out of the server through the router's lane (the
  gates stay shut; its label per level too: *VPN tunnel · IPv6 in* / *· IPv4 in* / *· IPv4 + IPv6 in* — a line's label can follow the view
  now, `labelWhen` on an edge as on a box) and **`e_vpn_run`** up into the internet; the friend's VPN is **`mullvad`** (the mole badge) with
  `e_vpn_in` / `e_vpn_out`, in `v6` only. What goes with a level: the direct IPv6 way `e_v6` (kept for `pf`: the IPv6 friend still goes
  direct), the blocked IPv4 way `e_v4`, the IPv4-only phone's own pipe (`v6` only: its traffic goes through Mullvad), the router's
  port-forward `e_pf_b` and your line to its note. The notes follow the level (`labelWhen`): the IPv6 note (*an IPv4-only friend needs a
  VPN with IPv6* / *gets in over the VPN's IPv4*), the fire-wall note (*Direct IPv6 through a tunnel — nothing to open on your router: the
  tunnel goes outwards, and visitors come in through it; works on the move too*), the router note (*No router settings: the VPN's public
  IPv4 forwards 443 to your server through the tunnel — behind CGNAT too*). The phonebooks' entries carry the tunnel's addresses per level
  and per scenario (nested `entryWhen`, FR143's way: the tunnel's addresses do not change after a reinstall); on DuckDNS with `pf` on the
  port-forward route the server's updater line is hidden (the VPN's IPv4 never changes: set once, by hand). Addresses are documentation
  ones only: *203.0.113.9*, *2001:db8:64::1*.
  **The fine print with the providers** — one box per level, top right (`vpnnote_v6`, `vpnnote_pf`, `vpnnote_v6pf`): each line a provider
  with its exact plan and price, and at the bottom the plans' pages as **links** (a box may end in `links: [{text, href}]`, drawn as blue
  lines in both renderers; in the editor a click opens the page in a new tab and selects nothing). As the providers' own pages said on
  2026-11-12 (read by three research agents; what a site refused to serve is marked): **`v6`**, for the friend's phone — Mullvad €5/mo (the
  one plan, 5 devices), IVPN Standard $6/mo (5 devices; its terms forbid sharing an account), AirVPN €7/mo or €49/yr (5 connections), OVPN
  from €4.22/mo (4–7 devices), Proton VPN Plus $9.99/mo (10 devices; not on a Mac or an iPhone), Windscribe Pro $9/mo (some locations); the
  setting *In-tunnel IPv6* is on by default on Android, off on Windows / Linux, no use on a Mac (Mullvad); for the server — ROUTE64 (free,
  non-profit, a routed /56 over WireGuard, behind CGNAT too, best effort, no SLA) and Hoppy ($8/mo). **`pf`** — OVPN's Public IPv4 add-on
  (€4/mo on top of a plan from €4.22/mo: a static IPv4 of your own, all ports, one device at a time; its terms say personal, non-commercial
  use and not "to provide any service to any person" — ask them before relying on it), NordVPN's Dedicated Server add-on (about $12/mo on
  top of a plan, from a June 2026 press release — its product page refused automated reading; you choose the ports; 443 is not on its
  reserved list but not confirmed), GetAStatic Pro ($6/mo: unlimited open ports, 5 devices per IP; US, NL, SG). **`v6pf`** — Hoppy ($8/mo
  1 TB, $16/mo 3 TB: a static IPv4 + an IPv6 /56, no ports blocked) and GetPublicIP ($8.99/mo per IP: an IPv4 + an IPv6, all ports,
  32 locations). Cannot do `pf`: Mullvad, IVPN, CyberGhost, Surfshark, ExpressVPN and NordVPN's plain Dedicated IP (no forwarding at all);
  AirVPN (ports ≥ 2048), Windscribe (1024–45000, a static IP shared by a handful), PIA (a random port, renewed every 15 minutes), Proton
  (a random port, a 60-second lease), hide.me (dynamic, none under 10000); Perfect Privacy shut down in January 2026. Pages: Mullvad
  [pricing](https://mullvad.net/en/pricing), [the app](https://mullvad.net/en/help/using-mullvad-vpn-app),
  [Android](https://mullvad.net/en/help/using-mullvad-vpn-on-android), [port forwarding removed](https://mullvad.net/en/blog/removing-the-support-for-forwarded-ports),
  [brand policy](https://mullvad.net/en/help/policy-brand-rights); IVPN [plans](https://www.ivpn.net/en/pricing/),
  [devices](https://www.ivpn.net/knowledgebase/general/how-many-devices-or-simultaneous-connections-can-i-have-to-ivpn/),
  [IPv6](https://www.ivpn.net/knowledgebase/general/do-you-support-ipv6/); AirVPN [plans](https://airvpn.org/plans/),
  [port forwarding](https://airvpn.org/faq/port_forwarding/); OVPN [pricing](https://www.ovpn.com/en/pricing),
  [Public IPv4](https://www.ovpn.com/en/features/public-ipv4), [terms](https://www.ovpn.com/en/tos); Proton [pricing](https://protonvpn.com/pricing),
  [IPv6](https://protonvpn.com/support/prevent-ipv6-vpn-leaks), [port forwarding](https://protonvpn.com/support/port-forwarding); Windscribe
  [Pro](https://windscribe.com/upgrade), [static IPs](https://windscribe.com/features/static-ips),
  [port forwarding](https://windscribe.com/knowledge-base/articles/setting-up-port-forwarding); PIA
  [dedicated IP](https://www.privateinternetaccess.com/vpn-features/dedicated-ip-vpn); NordVPN
  [Dedicated Server](https://support.nordvpn.com/hc/en-us/articles/46022896056593), [set-up](https://support.nordvpn.com/hc/en-us/articles/46024893948305);
  ROUTE64 [home](https://route64.org/), [terms](https://route64.org/terms/); Hoppy [pricing](https://hoppy.network/pricing/),
  [FAQ](https://hoppy.network/docs/frequently-asked-questions/); GetPublicIP [a public IP behind CGNAT](https://getpublicip.com/cgnat-public-ip);
  GetAStatic [plans](https://getastatic.com/).
  **The stories** (steps 0 and 1 are each route's own; the VPN's steps slot in between them in file order, per level; a link without `;vpn=`
  is the story without a VPN, as before): **vpn account** — you take the plan on the provider's website and download its WireGuard config,
  a secret (`vpnconf`, a teal key *VPN config*) to keep in KeePass; the fine print appears. **tunnel** — the config goes down the cable into
  the server; Tux takes a copy up the tunnel through the router's lane to the VPN box (*tunnel up ✓*), and **the mole**, out on top of the
  box, hands back the address that is now the server's: the `ip4` card *Your public IPv4 (the VPN's): 203.0.113.9* (for `v6pf` with the IPv6
  too), or for `v6` the `ip` card re-read *Your IPv6 through the tunnel: 2001:db8:64::1*; the old home-address card goes back into the server
  where it is no longer needed; the step carries the line *# not wired: no dash step puts a VPN tunnel on the box yet*. The notes that
  nothing needs opening show from here. **phonebook** — DuckDNS: the server's updater sends the tunnel's IPv6 as before (`v6`, `v6pf`; its own
  IPv6 for `pf`), the VPN's IPv4 you set on the website by hand, once; a bought domain: the records by hand. **fire wall** — only for `pf` on
  Direct IPv6 (the IPv6 friend still goes direct); its DuckDNS A-by-hand step comes after it, so only the VPN's card goes into the book.
  **share** as before. **vpn** (`v6` only) — the IPv4-only friend switches Mullvad on (the first version's step). **friends** — `v6`: Jazz
  over IPv6 and the mole in the cousin's place both come in through the server's tunnel; `pf`: Jazz direct through the open fire wall, the
  cousin through the VPN's IPv4 and the tunnel; `v6pf`: both through the tunnel; on the port-forward route the one friend through the VPN.
  **Reinstall / restore**: the config comes back (from KeePass, from the backup device) and the tunnel is up again — *the same address*, so no
  phonebook and no fire wall (`v6`, `v6pf`; their backup and restore travel through the tunnel: the fire wall was never opened); for `pf` the
  IPv4 side is unchanged and the server's own IPv6 is new, so the phonebook and fire-wall steps follow as without a VPN. The VM views are
  untouched (no toggle there).
  **Engine, both renderers:** `labelWhen` on an edge; `links` on a box; the carried things `vpnconf` and `ip4`; `{"appear": box, "top": true}`
  (a runner comes out on a box's top edge); `docs/gen_flow_svg.py full_state()` (a state naming only some toggles is completed the way the
  editor completes a link); a `showWhen` list may hold `null` next to values — *the toggle reads n/a here* (the VM views) — which both
  `whenMatches` and `when_ok` take as a value. **Scripts:** `fr139` replaces the Scenario toggle in place (a view's key lists the toggles in
  their order, `…;scenario=first;vpn=off`); `fr152` keeps a `showWhen.vpn` a later script put on its steps, as it keeps a layout; the
  `--check` of `fr152` and `fr153` compares by content (`keep_layout.same_story`); `./dash setups --check` runs both; the port-forward
  stories' L3 lines end in `--vpn off` now, as the matrix's cells do. **The mole** (`docs/icons.svg`): `ic-mullvad` (the badge) and the runner
  `ic-mole` with two walk frames, drawn for this diagram after Mullvad's logo — not the official file (GPL-3.0 in Mullvad's app repository;
  Mullvad's brand policy reserves the logo and asks for permission for commercial use) *(as it is now, accepted 2026-12-17)*; it is the
  VPN's worker on every provider's box. **Not built:** no dash step puts the tunnel on the box (the tunnel step
  says so); the backend's web server still listens on IPv4 only, so even the IPv6 calls shown are refused today
  (`docs/diagrams/network_explanations.md` § ipv6-duckdns). **Its matrix twin** — the four levels as an axis, `./dash run … --vpn
  off|v6|pf|v6pf`, the box's tunnel checked — is `requirements.md` req 191.
  **Checks:** `checks/ui_vpn.py` (the four levels in the editor: the group per route, each level's picture and story, the notes, a link
  opening its page in a new tab, the scenarios kept, ◧; and in the matrix: the group, `--vpn <level>` on the cells that have the choice, the
  runs filed per level); `parity_steps.py` (+ 33 views of the levels' steps, every runner animation the same in the editor and the SVG);
  `parity_lines.py` / `parity_phonebook.py` (+ the levels' views, the tunnel's labels, the books with the tunnel's addresses);
  `parity_cmds.py`; `ui_scenarios.py` (an IPv6 box view's link carries `;vpn=off`); `overlap_scan.py`; `smoke_all_views.py` (every view the
  editor offers).
  Verified (2026-11-12, the whole suite on the final state): `parity_steps.py` (147 views, 0 problems — the levels' steps' runner
  animations, books and gates the same in the editor and the SVG, every earlier story unchanged), `ui_vpn.py` (47 checks), `ui_steps.py`,
  `ui_scenarios.py`, `parity_lines.py`, `parity_phonebook.py`, `parity_cmds.py`, the overlap scan (378 states, no boxes overlap in any),
  `smoke_all_views.py` (767 views, 0 errors), `./dash setups --check` (*aligned* · *step commands aligned* · *VPN story aligned*); the six
  scripts run again leave the diagram byte-for-byte unchanged, and run on the committed diagram (no VPN toggle yet) they give exactly this
  file; the docs SVGs re-rendered (the same but for the four sprites; `tunneling.svg` with its legend); frames of the tunnel step, the
  levels' friends steps, the port-forward friend through the VPN and the restore through the tunnel looked at in the static picture, the
  four whole views and the fine print with its links in the editor, the matrix page at each level. Nothing here runs a real VPN: the
  facts are the providers' own pages, and the real check — an app run at any level — is req 191's, still to do.
  *Changed since:* the toggle's values are the PROVIDERS now, each under its level, picked from one dropdown (FR156); the levels stay the
  dropdown's headers, the matrix's axis and `dash --vpn`'s values. Each provider is drawn on the one side it serves: a friend's VPN with an
  IPv6 exit (Mullvad: its mole badge `mullvad`; IVPN, AirVPN, OVPN, Proton VPN: a box of the company's own, `vpnfriend` with `e_vpnf_in` /
  `e_vpnf_out`, and the cousin switching it on themselves), or the server's tunnel `vpnsrv` labelled with the provider (ROUTE64: IPv6 in, the
  IPv4-only friend still bounces off the router and the caption says what would get them in; OVPN Public IPv4 / NordVPN Dedicated Server /
  GetAStatic: IPv4 in, the IPv6 friend still direct; Hoppy / GetPublicIP: both). So no view needs two VPNs: a server tunnel with a public
  IPv4 lets every friend in without one, and the one-account point is the friend-side plans' devices (*you can lend a friend one*). The
  three fine-print boxes and their links are gone (the dropdown carries each provider's plan, price, side and page; the `links` box
  field went with them, from both renderers); the reinstall's tunnel
  step is titled *The tunnel again: the same address*, as the restore's is. A link with an old level value opens a provider of that level
  (`aliases`: `v6`, `mullvad` → Mullvad, `pf` → OVPN Public IPv4, `v6pf` → Hoppy). The script writes 92 steps.
  *Changed since:* req 214 / FR189 and FR167 — two more toggles, so VPN is the last of eight; the updater line is left out of the
  port-forwarding stories only, and the whole view draws it. As built: each provider is drawn on one side only (Mullvad friend-side
  only, it lets nobody in); no pick combines a server tunnel with a friend's VPN — the one-account point is Mullvad's help text *you
  can lend a friend one*. The port-forward stories' last
  captions with VPN off (`pfd5` / `pfb5`) still carry the first version's text, *A VPN does not change this route: Mullvad lets
  nobody in to your server. It helps on the Direct IPv6 route…* (`checks/fr152_portfwd_steps_apply.py`), although that view's
  dropdown offers port-forwarding providers whose stories drop the router step.

- **FR154. A story's controls stay on the same pixels; space pauses, ← / → jump, and held they change the step.** (User, 2026-11-12:
  *Ensure the play, fastforward fastbackwards etc. buttons are always in the same position (bottom right, also bottom of the block so
  that the amount of text in the step block does not reposition the buttons, so you can smash them repeatedly. Then also make if user
  presses "spacebar" it pauses, exactly where it is, so penguin or whatever stops. Spacebar again is continue. If user presses right
  arrow or left arrow it jumps forward, if user holds right or left arrow it moves to next/previous step. Add this to the (correct)
  requirements .md*) Built on 2026-11-12, but this entry was lost when FR153 was written over it; written back on 2026-12-16 as built.
  - **The buttons** ⏮ ⏪ ▶/⏸ ⏩ ⏭ ✕ stay on the very same pixels in every step of every story, whatever the step's text holds (a short
    or long caption, dash commands, a selected box's ☐ in step). They are all the same width, and ▶ and ⏸ swap in place, so one spot can
    be clicked over and over (⏭ four times fast = step 4).
  - **The keys** work in a story step, but not while typing in a text field, on a slider or in a pick list; in the whole view they do
    nothing. **Space** pauses: the SVG clock stops and every runner freezes where it is; space again plays on from there. A held space
    does not repeat, and a focused button is let go so space doesn't press it too. **← / →** jump 2 s back / ahead at once, like a click
    on ⏪ / ⏩. **Held** 0.4 s (`KEYHOLD`), they go to the step before / after the one they were pressed in (round and round, like ⏮ /
    ⏭), and on by one more step every second (`KEYNEXT`) while still held.
  - The tooltips name the keys (*— or hold ←*, *(space)*, *(← key)*), and a hint beside the buttons reads *space ⏯ · ← → 2 s* / *hold
    ← → step* (`.sc-keys`). Editor only (`flow.js` `keyStepStart` / `keyStepEnd`); the static SVG has no controls.
  - Check: `checks/ui_controls.py` (the same pixels in 20+ steps of four stories, the fast clicking, space, the arrows pressed and held,
    round from step 0).
  *Changed since:* at first the row was the caption's last row, bottom right; FR165 added ⇤ left of ⏮ and moved none of the others;
  FR183 made the controls a bar of their own, `#stepnav`; FR191 put that bar at the top of the side pane, top right of the canvas.

- **FR155. Hovering a toggle that offers no choice says why.** (User: *If I hover over n/a with the mouse I want a short textbox to pop up
  that explains why that option does not add value for the given configuration (for vpn), whereas for name I want it to explain why the
  option is not available. E.g. in `setup-map;method=cable;net=0a;reach=tailscale;scenario=first;step=4`.*) A toggle may carry `naWhy`,
  resolved per view the way `labelWhen` is (`{toggle: {value: text}}`, nested for a second toggle — the VM views of the direct routes:
  `reach → ipv6 → method → vm`); where the toggle offers nothing, its *— n/a* gets `cursor: help` and, on hover, the editor's help box
  (*Name — n/a*, then the text), gone when the mouse leaves; the matrix page puts the same text in the n/a's `title`. The texts: VPN — why no
  level adds anything there (Tailscale's relay / Cloudflare's tunnel already let every friend in, behind CGNAT too; .onion comes in
  through Tor; the VM views have no router and no IPv4-only friend); Name — why there is no choice (Tailscale Funnel serves only the name it
  gives; a .onion address is made from the server's own key); Scenario — no story yet (.onion) or only the first install told (port-forward);
  Network — the VM uses your computer's network. The VPN's own n/a is its dimmed dropdown since FR156 (the same text on its button).
  **Check:** `checks/ui_na_help.py` (every case: no box before the hover, the right text on it, gone after; the bar rebuilt by a click keeps
  it; the matrix's titles are the diagram's texts). Verified 2026-11-12: 38 checks, 0 problems.
  *Changed since:* FR186 — .onion has a first-install story, so its Scenario n/a says only the first install is told for the
  Tor-only route so far; FR189 — on the Tor-only route the Fallback toggle reads *— Tor is the way in* (`naLabel`), with the reason
  on hover.

- **FR156. The VPN toggle is one dropdown: the four options, the providers indented under each, what doesn't apply grayed with the reason
  on hover.** (User: *You now have a long box explaining the vpn options. I want 1 dropdown with the 4 options, e.g. no vpn, yes ipv6, yes
  port forwarding and yes ipv6+port forwarding, and below each of them I want indented the provider, plan and cost per month as an option to
  select. You're never able to select conceptually only the option "yes port forwarding" itself, only the actual providers below it. Also
  if a conceptual option like "yes ipv6" is not applicable / adding value for the given setup, you need to gray it out in that dropdown, and
  if the user hovers over it (or its actual company options), it should explain in a pop-up text why that option is not applicable.*)
  **The toggle** (`kind: "select"`, written by `checks/fr153_vpn_steps_apply.py`): `groups` = the three levels (`v6`, `pf`, `v6pf`, each
  with a `help`), `options` = *No VPN* (`off`, no group) and the providers (eleven; fourteen since FR157), each `{value, group, label: "provider · plan · price a
  month", side: "your friend's phone" | "your server", help, href}` — `v6`: Mullvad · one plan · €5/mo, IVPN · Standard · $6/mo, AirVPN · 1
  month · €7/mo, OVPN · 36 months · €4.22/mo, Proton VPN · Plus · $9.99/mo (friend's phone), ROUTE64 · IPv6 tunnel · free (server); `pf`:
  OVPN · Public IPv4 add-on · €4/mo + plan from €4.22/mo, NordVPN · Dedicated Server add-on · ≈$12/mo + plan, GetAStatic · Pro · $6/mo;
  `v6pf`: Hoppy · Standard · $8/mo, GetPublicIP · per IP · $8.99/mo (the facts and their pages: FR153). `optionsWhen` offers them per view
  as the levels were (Direct IPv6: all; Port-forward: No VPN + `pf` + `v6pf`; elsewhere nothing); `groupWhy` says why a level is grayed
  where the toggle itself applies (*Yes · IPv6* on the port-forward route: every friend already gets in over IPv4 — IPv6 alone adds
  nothing); else the toggle's `naWhy` (FR155) is the reason. All providers share one layout (`sameLayout`), so a view's key canonicalises to
  `vpn=off` as before.
  **The editor** (`flow.js` `selectToggle` / `openSel`, `flow.html` `.selbtn` / `.selpanel`): in the toggle bar a button *No VPN ▾* or
  *Yes · port forwarding: OVPN · Public IPv4 add-on · … ▾*; a click opens a panel under it: *No VPN*, then each level's header (small caps,
  never a choice — a click on it does nothing) with its providers indented under it, each row the label, the side it is for and ↗ (its page
  in a new tab; picks nothing); ✓ on the current one. A provider picked closes the panel and changes the view like a toggle button (the
  step kept, a story's last step to the new story's last, FR148). What the view doesn't offer is grayed (`.off`, `cursor: help`): its
  header and its providers, and hovering any of them shows the help box beside the panel — *Yes · IPv6 — not applicable here* and the
  reason; a grayed provider can't be picked. A provider or a live header hovered says what it gives. In a view where the toggle doesn't
  apply at all (Tailscale, Cloudflare, .onion, the VM), the button is dimmed and says why on hover, the three levels and all providers are
  grayed with the view's reason, and *No VPN* is the current one (the picture is the one without a VPN). Escape or a click elsewhere closes
  the panel; on a short window it scrolls within the space below its button. The static renderer has no toggle bar: nothing to mirror there (a state names its provider, `full_state` resolves aliases).
  **The matrix stays per level:** ◧ maps the provider to its level (`vpn=pf` for OVPN Public IPv4), the matrix's chips are the four levels
  (the dropdown's headers), `dash --vpn off|v6|pf|v6pf` unchanged (req 191); its alignment check compares the catalog's levels with the
  toggle's groups (`./dash setups --check`, `app.js`).
  **Checks:** `checks/ui_vpn.py` (rewritten: the panel's order and indentation, labels, sides and links; a header picks nothing; hover help
  beside the panel; Escape / click elsewhere; ↗ opens the page and picks nothing; each role's picture and story — Mullvad with the mole,
  IVPN's own box, ROUTE64, OVPN Public IPv4's 9 steps, Hoppy and its restore; old level links; the port-forward route's grayed *Yes ·
  IPv6* with its reason on the header and on its providers, unpickable; the six views where nothing applies; the matrix per level);
  `ui_na_help.py` (the VPN's dimmed button); `parity_steps.py` / `parity_lines.py` / `parity_phonebook.py` (their VPN views name providers
  of every role now, and one old level link).
  Verified (2026-11-12, the final state): `ui_vpn.py` 101 checks, `ui_na_help.py` 38, `ui_steps`, `ui_scenarios`, `ui_controls`,
  `parity_steps` (152 views), `parity_lines`, `parity_phonebook`, `parity_cmds` — 0 problems each; the overlap scan 864 states, no boxes
  overlap; `smoke_all_views.py` 1739 views, 0 errors; `./dash setups --check` aligned; the six scripts idempotent. Looked at: the open
  dropdown on Direct IPv6, on port-forward (*Yes · IPv6* grayed, its reason on hover) and on Tailscale (all levels grayed, *No VPN*
  current), IVPN's and ROUTE64's whole views, the panel in a 500 px window.
  The dropdown leaves out Windscribe Pro ($9 a month, IPv6 at some locations only), although FR153's research lists it for the friend's
  phone *(as it is now, accepted 2026-12-17)*. *As built:* Hoppy sits only under *Yes · IPv6 + port forwarding*, not also under
  *Yes · IPv6*.

- **FR157. Your own small server as the tunnel's far end: three rented servers under *Yes · IPv6 + port forwarding*.** (User, asking
  whether OVPN's €4 + €4.22 belongs under *IPv6 + port forwarding* — it doesn't: its add-on is a fixed IPv4 only, and OVPN documents no
  inbound IPv6, its IPv6 changing on every connect — then pasting the OpenVPN project's IPv6 page: *is this enough?* — no, that page is the
  software's, not OVPN's; but it shows how to do it yourself — then: *Continue*, on the offer to add rented servers as options.) A small
  server (VPS) with a public IPv4 and IPv6 does what Hoppy and GetPublicIP sell: your server dials out to it over WireGuard and it forwards
  TCP 443 on both its addresses down the tunnel; a routed IPv6 block lets your server have IPv6 addresses of its own instead. You set it up
  and keep it updated yourself (no dash step does it, as for every provider). As the providers' own pages said on 2026-12-02 (read by two
  research agents):
  - **netcup · VPS pico, 12 months · €2.21/mo** — VPS pico G11.5s, €2.21 a month incl. 19% VAT, 12-month minimum, billed yearly, no setup
    fee, Nuremberg only, one per customer; a public IPv4 and an IPv6 /64; no traffic cap (throttled to 100 Mbit/s when the last 24 hours
    average more). [page](https://www.netcup.com/en/server/vps/vps-pico-g11.5s-iv-12m-nue)
  - **DigitalOcean · Basic Droplet 512 MiB · $4/mo** — billed per second (at most 672 h a month), tax added in some countries; its own
    public IPv4 and 16 IPv6 addresses; 500 GiB out a month, $0.01 per GiB more, inbound free; its policy forbids open proxies, not your own
    tunnel. [page](https://www.digitalocean.com/pricing/droplets)
  - **Linode (Akamai) · Nanode 1 GB · $5/mo** — no term; one public IPv4 and one IPv6 address, plus a routed /64 or /56 you add yourself in
    Cloud Manager (the one that documents a routed block for your server's own addresses); 1 TB out, $0.005 per GB more.
    [page](https://www.akamai.com/cloud/pricing/cpu) (it refuses scripted reads; a browser opens it).
  **Left out**, and why: Hetzner Cloud (CPX02 €6.49/mo excl. VAT in Germany, €5.49 in Helsinki; the cheaper CX23 *currently not
  available*) — dearer than Hoppy; OVHcloud VPS-1 (the page says from €4.53 incl. VAT, its order API €6.49 / €5.52 on 12 months — unclear;
  one IPv6 address, /128); IONOS VPS S+ (€5/mo + €10 setup, an IPv6 /80); Scaleway Stardust (about €0.43 + €3.65 for the IPv4 + storage,
  its own docs say the /64 is routed; most of its pages refused reading); Contabo Cloud VPS 4 (€4.40 only on 24 months); Vultr ($3.50 in
  one location, $5 elsewhere; its pages refused reading, prices from its API); AWS Lightsail ($5, one IPv6 address); Oracle Cloud's Always
  Free (free, a public IPv4 and a /64 subnet — but a credit card is required, and an instance whose CPU, network and memory stay under 20%
  for 7 days *may be reclaimed*: a relay for one home server would look idle).
  **The picture:** each is a `v6pf` provider (`v6pf-netcup`, `v6pf-digitalocean`, `v6pf-linode`), drawn and told like Hoppy — the account
  step says you rent it and set it up yourself, its box reads *netcup · your own VPS (you run it)*. Two shared texts now fit both kinds:
  the tunnel step's *tunnel up ✓ IPv4 + IPv6 come in through it* (was *all ports, both ways* — a VPS forwards what you choose), and the
  port-forward friend's caption *whoever runs the tunnel's far end (the VPN company, or you and your server's host) sees who connects, not
  what*; the level's help: *a public IPv4 and IPv6 for your server — from a service, or from a small server you rent and run yourself*.
  The matrix and dash are unchanged (still level `v6pf`). The script writes 104 VPN steps.
  **Checks:** `ui_vpn.py` (+ the three servers under their level, netcup's picture; its click-elsewhere point now follows the panel's size);
  `parity_steps.py` (+ netcup's account, tunnel and friends steps, Linode on the port-forward route) and `parity_lines.py` (+ DigitalOcean).
  Verified (2026-12-02, the final state): `ui_vpn.py` 103 checks, `ui_na_help`, `ui_steps`, `ui_scenarios`, `ui_controls`, `parity_steps`
  (156 views), `parity_lines`, `parity_phonebook`, `parity_cmds` — 0 problems each; overlap scan 1080 states, no boxes overlap;
  `smoke_all_views.py` 2171 views, 0 errors; `./dash setups --check` aligned; the six scripts idempotent; `test_vpn_gate.py` (101) and the
  other dash tests pass; the docs SVGs = HEAD's but for the sprites. Looked at: the open dropdown with the three servers and netcup's help,
  netcup's account step and whole view.

- **FR158. Cloudflare's token comes from the company, not from a dashed line to a note.** (User, on
  `setup-map;method=usb;net=0a;reach=cloudflare;name=buy;scenario=first;step=5`: *the Cloudflare token is fetched via a dashed line
  instead of from the company icon bottom right, as with Tailscale; I don't know the exact Cloudflare steps regarding the safes, the fire
  and the shelf.*) **The line:** `e4cf`, your computer ↔ Cloudflare's cloud, routed like Tailscale's `e4` (down from the laptop, along the
  bottom under the router, up into the cloud: `so` 648, `mo` 382, `eo` 21), box views of the bought-domain route only; the token box
  `cftoken` and its dashed lines `e_cf_you` / `e_cf_tok` are no longer in any step's `show` list, so step mode never draws them (the
  whole view keeps them). **Step 1 token** (my call on what happens at the company): Mario runs `e4cf` to Cloudflare (*account ✓*);
  the ledge appears (FR128) — **safe A holds two copies of the tunnel token** (one stays: the tunnel exists at Cloudflare; one is for
  you), **the shelf's top board your domain** (added to the account in step 0), **safe B empty, the fire bowl out** — a tunnel token is
  not used up, unlike Tailscale's one-time key, so nothing is burned and nothing needs a key to open: *tunnel made ✓* above A, A opens,
  Mario takes a token, shuts A, a KeePass vault appears, he opens it and **puts the token in** (`{"put": "token", "in": "vault"}` — new:
  into what he holds, FR161's `holds`), shuts it, walks down, the scene fades, he runs home and the vault goes onto your computer's
  screen as before. The step shows Cloudflare, the internet and the way between them from here on (as `ts0`). Scripts:
  `checks/fr145_cloudflare_steps_apply.py` (`put`s the line; the step). *Changed since:* FR168 — safe A holds the API token, not a
  tunnel token; FR185 — the vault is parked at your computer's lower-left corner, not put on its screen.
- **FR159. In a story the USB stick moves only when it really goes from one computer to the other; the whole view keeps its
  up-and-down loop.** (User: *the USB stick light keeps going up
  and down all the time; it must only move when it really goes from the controller PC to the target PC, and back when it really goes
  back, e.g. with the password from the built SelfPrivacy device.*) The NT10 loop (`usbTrip`) is drawn in the **whole view only**
  (`step=all`, no story). In a **story step** the stick is a **plan track** (`stick` in `ACT_ITEMS`: the `ic-usb` badge in a dark
  circle, the radius `usbS` × the line's width as NT12): it is **parked** at the start of the USB line when a story begins (the
  controller computer's side) and **rides the line under the runner** whenever a runner runs that line (`{"run": "e_usb"}`, with or
  without `back` — the stick's own motion starts when the runner reaches its line, so a `run` of several lines works), from one end to
  the other, and **stays where it was left** into the next steps (`end.stick`): to the server with the install light (the install step),
  back to your computer when Mario goes home (the keep-the-key step, the share step), to the server again in a restore. The plan is
  never empty where a USB line is drawn (the stick's track alone counts). Mirrored in `docs/gen_flow_svg.py` (`STK`, `track_svg`'s
  stick look, the `usb_trip_svg` guard). Checked by `parity_steps.py` in every USB view (the stick's track is one more animateMotion).
  *Changed since:* FR172 — the stick burns once it has installed the server and never rides back (what goes home is FR177's keyring);
  FR174 — the big icon without its circle, carried upright over the penguin's head. The whole view (no story, `;step=all`) plays
  NT10's loop: there the stick goes up and down all the time *(as it is now, accepted 2026-12-17)*.
- **FR160. The limits per plan are back in the stories, with the numbers.** (User: *the disadvantages of the methods disappeared from
  the overview — Tailscale and Cloudflare, which has free vs buy-a-domain; I want again a small window with warnings naming the
  limitations per tier / subscription / choice that affect SelfPrivacy use; I don't know the numbers.*) The warning boxes (FR107 /
  FR111) existed but no step's `show` list named them, so step mode (the union of the `show` lists) never drew them. Now the first
  step of every scenario shows its route's box — `tswarn` (ts0, tsr0 via ts0's list, tsb0), new **`cfwarn`** (cf0, cfr0, cfs0),
  `trywarn` (tc0, tcr0, tcs0), `duckwarn` (v6d0, pfd0) — so it stays in the picture through the story. Their texts, from the
  companies' own pages read on 2026-12-02 (Tailscale: Funnel docs + pricing; Cloudflare: plan limits, 524 timeout, Quick-Tunnel docs,
  CDN terms; the `tswarn` / `trywarn` texts are set by hand in the JSON — the scripts keep an existing box's label; the reinstall line
  of the old `tswarn` is gone, the stories tell it):
  - **`tswarn` — Free Tailscale Funnel = at a company:** needs a Tailscale account (Google/GitHub/… login); **Personal plan: free for
    up to 6 users, devices unlimited; Standard $8 · Premium $18 a user a month**; address `selfprivacy.<tailnet>.ts.net` (no own
    domain); switch Funnel on once, in your browser; still beta; **one name only → the app's API**, not the cloud. / git. / matrix. /
    meet. services; **public ports 443 · 8443 · 10000 only, HTTPS only**; **bandwidth limited (no number published)**: not for big
    files or video; a new name can take ~10 min to work; the relay passes your traffic on but can't read it (the encryption ends on
    your server).
  - **`cfwarn` — Free Cloudflare Tunnel = at a company** (new, bought-domain route, at `tswarn`'s spot): needs a Cloudflare account +
    a domain (€/yr); the domain's nameservers move to Cloudflare (its phonebook lives there from then on); **Cloudflare ends the
    encryption: it can read everything that passes**; **free plan: uploads max 100 MB; a request is cut off after 125 s (error
    524)**; **HTTPS only, no UDP: Jitsi's audio/video can't go through the tunnel**, only its web page; mostly video / big files:
    Cloudflare may limit such a site (its terms); a leaked token lets someone else run your tunnel: refresh it on the tunnel's page.
  - **`trywarn` — Free quick tunnel = for TESTING only:** as FR107 (random name on every restart, no uptime guarantee, 200 requests
    at once, no SSE, no cap published) + **the free plan's limits too: 100 MB uploads, 125 s, no UDP (Jitsi video)**.
  - **`duckwarn`**: unchanged (FR107), now shown by the DuckDNS stories' first step.
  (Upload sizes: 100 MB Free and Pro, 200 MB Business, up to 5 GB Enterprise; only the free one is named.)
  *Changed since:* FR183 — the boxes are cards in the side pane, not boxes in the drawing; FR184 — their texts are the user's
  reviewed, numbered points (`tswarn` shown from `tscli` on; `cfwarn` without the nameservers, 125 s and leaked-token lines); the
  lines above are the 2026-12-02 version. `duckwarn` keeps its bullets (no reviewed text for it).
- **FR161. The backup device is a vault of stamped copies; the oldest burns; a restore takes the newest out.** (User: *a big laptop
  with a big vault in it, in which small laptops with a date stamp are stored as backups — a copy of the state made at a certain
  time; a small fire at the bottom of the vault, the oldest laptop burned each time: backups are not infinite; at restore show what
  is fetched from the vault, including the KeePass data of that moment that sits inside the backed-up laptop, and that it is put back
  to restore the setup.*) **The box:** `backupdev` / `backupdev6` grew to 190 × 226 (`backupdev` at (1000, −95), `backupdev6` at
  (1040, −345), above the DuckDNS book — layout keys are kept by the scripts, so these are JSON edits). **The vault (archive):** drawn
  in the big laptop over its screen, extended down to the hinge (`ARCH`: a dark safe body, its door swung open to the left with the
  yellow keyhole, three **slots** top to bottom, a **fire bowl** at the bottom with three flames that flare up when a copy falls in);
  a story's first step declares it — `"archive": {"at": "backupdev", "keep": 3, "snaps": ["Nov 29 03:00", "Nov 30 03:00", "Dec 1
  03:00"]}` (oldest first) — and every later step gets it from the step before (`end.archive`: the rows, their slots, what lies in
  them, the fire's level). **The copy:** `snap`, a small green laptop (*backup* tag) carried low on Mario's left, with a **date stamp**
  beside it (`texts.snap`, *Dec 2 03:00* in the stories: *every night at the time you set, 03:00 here*) and **what lies in it drawn on
  its screen** (`holds: "snap"`: the KeePass vault, with the server's key in it — nested `inside`, both renderers). **Backup step** (every
  route's restore scenario): the copy comes out of the server (`{"get": "snap", "from": "server"}`), the vault is filled as before and
  **put in the copy** (`{"put": "vault", "in": "snap"}`), the copy travels the route to the backup device and **goes into the vault**
  (`{"put": "snap", "in": "backupdev"}`): it flies to the top slot, the older copies shift down one slot, **the one past `keep` drops
  into the fire** (shrinks, fades, the flames flare) — *backups are not kept for ever*. **Restore step:** the light and **a copy of the
  newest copy** come out of the vault (`{"get": "snap", "from": "backupdev"}` — the row stays; the stamp comes along), back the route;
  at the rebuilt server Mario **takes the vault out of the copy** (`{"take": "vault", "from": "snap"}`), puts the copy in the server
  (its state), opens the vault and puts back what it held: the server's own key (Tailscale — *the same machine*), the DuckDNS token
  (IPv6 + DuckDNS), the tunnel token (Cloudflare — *the same tunnel*); the quick-tunnel and bought-domain-IPv6 copies hold no vault.
  The VPN script's restore copies (`vp*s0` / `vp*s2`) inherit all of it (their caption substrings unchanged). Engine: `ARCH`, `archGeo`,
  the archive init, `put … in <held thing>`, `take … from <held thing>` (generalised from the vault), `get snap from <archive box>`,
  `put snap in <archive box>`, nested `inside` on tracks and stored things, `end.archive` — in `flow.js` and `docs/gen_flow_svg.py`.
  **Checks** (2026-12-02, the final state): `parity_steps.py` 157 views, 0 problems, no page errors; the rest of the suite and
  `./dash setups --check` as the handover says. Looked at: the copy going into the vault and *Nov 29* falling into the fire, the
  restore's copy coming out with its stamp, the vault and the key at the rebuilt server, Cloudflare's safe scene, the stick parked and
  riding, the four warning boxes in their first steps, the three restore views whole. *Changed since* (FR168): the Cloudflare
  restore takes the API token out of the vault and makes a new tunnel — the same addresses, not the same tunnel.

- **FR162. A step done by hand at a company's website has a dated, versioned how-to — the login, a deep link, the exact values, a
  schematic picture — kept and checked weekly against the company's docs; the diagram shows only the step's caption (FR188), dash
  prints the link.** (User, on `setup-map;method=usb;net=0a;reach=cloudflare;name=buy;scenario=first;step=1`: *step 1 should
  show at the bottom a deep link to the page, e.g. somewhere in dash.cloudflare.com/<their account ID>/home — I know that may be hard
  because that looks like my user ID, but then at least: login at <url>, go to "Dashboard › tunnel › new tunnel etc"; and if I hover over
  "show how" it should show a screenshot / GIF with the data to fill in, exactly at which field. Make those GIFs and deep links dated and
  versioned. Ideally an automated recording with a dummy account in the pipeline / CLI using a repository secret — though probably not
  possible because Cloudflare blocks bots.*) **The deep link carries no account ID:** Cloudflare's own docs link the page as
  `https://dash.cloudflare.com/?to=/:account/tunnels` — the dashboard fills in the logged-in account (and asks which one if there are
  several), so nothing personal is written anywhere. **The data:** `docs/howto/howto.json` — per how-to id a list of versions, oldest
  first; each version: `v`, `checked` (the date it was checked against the company's page), `site`, `title`, `source` (the official page)
  with `expect` (its exact sentences the rows rest on), `rows` (each `say` — the line shown — with an optional `href`, and `act`: what the
  recorder does there), `image` (`docs/howto/<id>/<id>.v<N>.<date>.gif`), `imageKind` (`schematic` | `recorded`), `notes`. A story step
  names an id (`"howto": "cf-tunnel-create"`, written by `checks/fr145_cloudflare_steps_apply.py` on step 1 of the bought-domain story)
  and shows the NEWEST version; a change at the company = a new version with its own date and picture; the old ones stay. **v1 of
  `cf-tunnel-create`** (checked 2026-12-04 against Cloudflare's *Create a tunnel (dashboard)* page): 1. Log in at dash.cloudflare.com
  (`https://dash.cloudflare.com/login`) · 2. Go to Networking › Tunnels (the deep link) · 3. Create a tunnel › name: selfprivacy › Create
  Tunnel · 4. Any operating system: copy the long eyJ… part of the install command — your tunnel token, into KeePass · 5. Leave the page:
  the tunnel is saved and waits for your server (step 2) — Cloudflare's *wait for the tunnel to connect, then Continue* is skipped: the
  server connects only in step 2, and the tunnel exists once *Create Tunnel* is selected. **The caption** (editor and static SVG alike,
  `howRows` / `how_rows`): under the text a dark block — *At Cloudflare, by hand · checked 2026-12-04 · v1*, the five rows (the two with a
  link open it in a new tab, ↗), then *▸ show how (schematic)* and *source: Cloudflare's docs ↗*. Hovering *show how* shows the picture
  above the caption (`#howpop`, never over it), with *a schematic after Cloudflare's docs, not a screenshot · checked … · v…*; leaving it,
  or another step, hides it; a click opens the picture. The static SVG draws the same rows (`<g class="stephow">`, the row in a `<title>`,
  the link as `<a>`). **The picture now is a schematic** (`tools/howto_schematic.py`, deterministic): one frame per row and per action
  (3a/3b/3c), drawn only from the rows' own text — an address bar with *‹your account›*, the two menu entries the link names, the button /
  the field with *selfprivacy* / the command with its eyJ… part marked — neutral colours, no logo, and a *SCHEMATIC — not a screenshot*
  band on every frame: nobody logged in to Cloudflare to make it (no account was made and none was used). **A real recording**
  (`tools/record_howto.py`): it attaches to YOUR browser, started with remote debugging on a profile of its own, after you logged in
  there by hand (best: a spare account); it follows the newest rows — opens the deep link, finds each button / field by its text, marks it,
  clicks / types (`--drive auto`, it hands over when it can't find one) or lets you (`--drive hand`) — takes a frame of each, masks every
  token (eyJ…), e-mail address, 32-hex string (account ID) and `--hide` text as a black box (measured before and after each screenshot),
  stores no page address, writes `<id>.v<N+1>.<today>.gif` and appends the new version (`imageKind: recorded`, what was typed, how many
  areas were masked, which targets it could not find). Every argument is required (`--manifest --id --cdp --drive --type-as --hide`).
  **The pipeline:** a recording there is not done — the dashboard's login is behind a bot check, and a session cookie kept as a
  repository secret would be a standing key to the account. What runs instead (`.github/workflows/howto-check.yml`, weekly and on every
  change to the how-tos, no secret): `checks/howto_check.py` (the step's id exists; versions count up from v1, dates never go back; the
  picture exists and its name carries its version and date; links https; a dashboard link carries `:account`; no 32-hex string and no
  eyJ… token in the file) and `tools/howto_docs_check.py --max-age-days 180` (each newest version's `source` page, read as markdown, still
  holds every `expect` sentence; the version is at most 180 days old) — a failure says: re-check at the site, add a new version. **Also:**
  `tools/add-cloudflare.sh`'s token prompt named the old path (*Zero Trust ▸ Networks ▸ Tunnels*); it now says *dash.cloudflare.com ▸
  Networking ▸ Tunnels ▸ Create a tunnel ▸ the install command's eyJ… part*, and a whole pasted install command is cut down to its eyJ…
  word. **Checks:** `checks/ui_howto.py` (the block in the USB, cable, wifi and VM views = the manifest = the static SVG's rows; date and
  version shown; links in a new tab, noopener; the deep link with `:account`, no 32-hex in the caption; the hover picture loaded, above
  the caption, its line; hidden when the mouse leaves and on the next step; no block in steps 0, 2, 3 or a Tailscale step; the picture
  served), `checks/howto_check.py`, `tools/howto_docs_check.py`, `tools/test_record_howto.py` (the recorder on a mock dashboard with a
  fake token, e-mail, account ID and account name, through a real remote-debugging Chromium: a frame per action, every target marked, all
  four masked, the token's pixels black, v2 in a copy of the manifest with no secret in it, and `howto_check` failing on an account ID).
  Not done: a recording in Cloudflare's real dashboard (it needs your login); how-tos for the other by-hand steps (step 0 — the domain
  into Cloudflare, step 3 — the five names: *Routes › Add route › Published application*, the same mechanism).
  **As it is now (accepted 2026-12-17):** the step's text shows only its caption — no how-to block, no deep link, no *show how*
  (FR188), on every by-hand step (`ts0`, `tsr0`, `cf1`); dash prints the link on the terminal instead (Cloudflare's pre-filled token
  form, req 211; Tailscale's keys page). The how-tos, their pictures and the weekly checks stay (`docs/howto/howto.json`);
  `checks/ui_howto.py` checks that no block is shown. Every picture is a schematic (`imageKind: schematic`): none is recorded at the
  real site (`tools/record_howto.py` is never run there) and there is no recording in CI — the weekly check of the docs stands in.

- **FR163. The Cloudflare stories show their dash commands; on a USB stick one line installs and makes the server reachable.** (User,
  2026-12-04, on step 2 of `setup-map;method=usb;net=0a;reach=cloudflare;name=buy;scenario=first`: *what should I run to install to the USB
  stick — the installer should prompt me for the credentials it needs; give me the command that can be copied in that step's box (I thought
  this was already a requirement).*) It was: FR152 promised every story step its command but wrote them for the port-forward stories only.
  **Now** the Cloudflare stories carry theirs, built from `catalog.json` the way the matrix builds its cells (`checks/cf_step_cmds.py`,
  written by `checks/fr145_cloudflare_steps_apply.py`): **the install step** (`cf2`, again `cfr1`; the quick tunnel `tc0`, again `tcr0`) — on
  a USB stick ONE line: `./dash run install --to-usb <USB_STICK_PATH> --domain <YOUR_DOMAIN> --reach cloudflare --name buy` (the quick
  tunnel: `--domain selfprivacy.box … --name trycf`), which asks for the tunnel token hidden before the stick is written and sets the tunnel
  up on the server it found (requirements.md req 192); a cable / wifi install ends before the server is on its own network, so there the
  install line is followed by the make-reachable line (`./dash run reach.cloudflare-buy --on <SETUP> --ip <BOX_LAN_IP> --key <SSH_KEY>
  --env DOMAIN=<YOUR_DOMAIN>`, the token asked); the VM: its install line and the matrix's *not wired for the VM* words. **The friend step**
  (`cf5`, `tc4`): the matrix's L3 cells — the seven flows on one line and `L3.addremove.desktop` on its own; the quick tunnel's row is not
  wired yet, so its words line by line (`./dash app --domain <RANDOM_NAME>.trycloudflare.com …`, `./dash report …`). The other steps show
  none: by hand at a company (FR162's how-tos), or nothing dash runs yet (the backup, the restore). No token is ever on a line: the catalog's
  make-reachable template lost its `--env CF_TUNNEL_TOKEN=<CONNECTOR_TOKEN>`. The captions say so: *dash asks for the token first (hidden:
  paste it from KeePass)*; *the same command: dash asks for the token again*; a leaked token → *give the server the new one: ./dash run
  reach.cloudflare-buy asks for it*. **Checks:** `checks/parity_cmds.py` compares every Cloudflare view (10 setups × 2 names × first and
  reinstall) with its matrix twin's cells the same way, and that a USB line ends in `--reach cloudflare --name …` with no token on it;
  `python3 checks/fr145_cloudflare_steps_apply.py --check docs/diagrams/setup-map.json` exits 1 when a Cloudflare step's commands are not
  what the catalog gives — `./dash setups --check` runs it too (only the commands: the script's other edits are later scripts' to change).
  Still without commands: the Tailscale and Direct IPv6 stories (FR152's promise, not kept there yet). *Changed since:* the Tailscale
  story has them (FR164), the Direct IPv6 stories too (2026-12-17, verify item 50 — see FR152); FR168 / req 206 — the line asks for the Cloudflare API token (not the tunnel token) and makes the tunnel
  itself; FR184 — the captions are the user's.

- **FR164. The Tailscale story shows its dash commands; on a USB stick one line installs and makes the server reachable.** (User,
  2026-12-08, on step 1 of `setup-map;method=usb;net=0d;reach=tailscale;scenario=first`: *That does not show the command I need to run to
  install tailscale over usb. Ensure it does …*) FR152's promise — kept for the port-forward stories (FR152) and the Cloudflare stories
  (FR163) — now holds for the Tailscale story: its commands are built from `catalog.json` the way the matrix builds its cells
  (`checks/ts_step_cmds.py`; written by `checks/fr124_steps_apply.py` — `ts1`, `ts3` — and `checks/fr139_scenarios_apply.py` — `tsr1`).
  **The install step** (`ts1` *Install, then register at Tailscale*; again `tsr1`) — on a USB stick ONE line: `./dash run install --to-usb
  <USB_STICK_PATH> --domain selfprivacy.box --reach tailscale` (the server on wifi only: `… --wifi <SSID> --reach tailscale`; cable to R,
  wifi to another router: `… --on usb-0c --wifi <SSID> --reach tailscale`), which looks at Tailscale, asks for the auth key hidden before
  the stick is written and joins the server it found to your tailnet (requirements.md req 198); a cable / wifi install ends before the
  server is on its own network, so there the install line is followed by `./dash run reach.tailscale --on <SETUP> --ip <BOX_LAN_IP> --key
  <SSH_KEY>` (the key asked); the VM: its install line and the matrix's *not wired for the VM* words. **The friend step** (`ts3`): the
  matrix's L3 cells — Tailscale has no automated L3 yet, so its words line by line (`./dash app --domain selfprivacy.<TAILNET>.ts.net …`,
  `./dash report …`). The other steps show none (by hand at Tailscale; the backup). No key is ever on a line. The captions say what the line
  does: `ts1` — *dash looks at Tailscale first, then asks for the one-time auth key (hidden: paste it from KeePass), and builds SelfPrivacy
  with a placeholder name (selfprivacy.box): the public name comes from Tailscale. Once your server is up, dash hands it the key.*; `tsr1` —
  the old machine is deleted on Tailscale's Machines page *before you run the command*, else the new server would be named selfprivacy-1 and
  the run would stop at its last step. **Checks:** `checks/parity_cmds.py` compares every Tailscale view (10 setups × first and reinstall)
  with its matrix twin's cells, and that a USB line ends in `--reach tailscale` with no key on it; `python3 checks/ts_step_cmds.py --check
  docs/diagrams/setup-map.json` exits 1 when a Tailscale step's commands are not what the catalog gives — `./dash setups --check` runs it
  too. Still without commands: the Direct IPv6 stories (*since 2026-12-17 they have them too*, verify item 50 — see FR152). *Changed since:* FR177 / FR184 — the install line is the command of the
  story's first step `tscli` (*Start the install line*), no longer `ts1`'s; it asks for a Tailscale API access token (req 202), not an
  auth key; the captions are the user's.
- **FR165. A story jumps back to its start in one click.** (User, 2026-12-09, on step 5 of
  `setup-map;method=cable;net=0a;reach=tailscale;scenario=first`: *Add a (jump to start button at the start of the buttons in the
  bottom), don't change the existing navigation buttons in the bottom right.*) The caption's last row (FR154) gets a seventh button,
  **⇤** *to the start (0 ‹step 0's name›)*, the first of the buttons — left of ⏮. It goes to step 0 from any step, paused or playing as
  the story was (like ⏮ / ⏭: `setStep(0)`); in step 0 it starts step 0 again. The row is right-aligned, so **⏮ ⏪ ▶/⏸ ⏩ ⏭ ✕ stay on
  the very same pixels** — nothing about them changed. ⇤ is as wide as they are, its arrow drawn at 17 px to weigh as much as the media
  symbols. The keys' hint on the row's left lost the room it needed for one line, so it takes two: *space ⏯ · ← → 2 s* / *hold ← → step*.
  No key does it (Home is not taken; not asked for). Only the editor has these controls — `docs/gen_flow_svg.py` draws no caption, so
  nothing to mirror. **Checks:** `checks/ui_controls.py` — the seven buttons on the same pixels in every step of four stories; ⇤ from
  step 4 → step 0 still paused, in step 0 → step 0 with nothing moved, while playing → step 0 playing from its start; with ⇤ taken out
  of the row the six others are on the same pixels as with it. `checks/ui_steps.py` finds ▶/⏸ as the row's fourth button.
  *Changed since:* FR183 / FR191 (the user's) — the buttons are the side pane's navigation bar `#stepnav`, at its top; ⇤ is still the
  first, left of ⏮.
- **FR166. The Tailscale story's by-hand step shows where to click.** (User, 2026-12-09, on
  `setup-map;method=usb;net=0a;reach=tailscale;scenario=first;step=0`: *Can you add a small gif/video that shows where to click to make
  the account where to configure the tailscale settings etc.?*) Step 0 of the first install (`ts0`) names the how-to **`ts-account-key`**
  (FR162): sign up at login.tailscale.com with a login you already have (Google, Microsoft, GitHub, Apple, OIDC — Tailscale has no
  password of its own) · Welcome › Personal use · DNS › Enable HTTPS, and confirm (MagicDNS is on already) · Access controls › the Funnel
  section › Add Funnel to policy · Settings › Keys › Generate auth key (Description: selfprivacy, the switches off) › Generate key · copy
  the tskey-auth-… key into KeePass. Doing HTTPS and Funnel here spares the stop at the run's last step (req 158). The reinstall's step 0
  (`tsr0`) names **`ts-auth-key`**: log in, then the same two key rows. `ts0`'s caption now names HTTPS and Funnel too. Both pictures are
  SCHEMATICS after Tailscale's docs, checked 2026-12-09 (no Tailscale login was made or used); a recorded one is `tools/record_howto.py`
  in your own logged-in browser (its `--drive auto` really switches HTTPS and Funnel on and makes a key: best a spare tailnet). For them
  the schematic takes a version's `tabs` (the site's top menu), a row's `menu` and `where`, the act `choose` (several buttons, one of
  them yours), a `type`'s `field`, a `point`'s `before` / `tail` / `label` and any act's `say` (the bottom line) — the Cloudflare picture
  is byte for byte what it was. The recorder makes a `choose` row a card (it never signs up), takes a row's `menu`, and masks `tskey-…`
  keys and every name under `.ts.net`. A version's `also` lists further docs pages with the text the rows rest on
  (`tools/howto_docs_check.py` reads Tailscale's `<page>.md`); `checks/howto_check.py` refuses a Tailscale key or a tailnet's name in
  the manifest. **Checks:** `checks/ui_howto.py` — the two Tailscale blocks are the manifest's, in the editor and in the static SVG, for
  USB stick, LAN cable and wifi; the picture on hover is served and loaded; steps 1 and 2 have no block. `tools/test_record_howto.py` —
  both masks black in a real browser, a sign-up row a card made without the browser, the manifest check refusing a key and a tailnet name.
  `tools/howto_docs_check.py` — every text the rows rest on is on Tailscale's live pages. Not done (not asked): the reinstall's *delete
  the old machine* (`tsr1`) has no how-to yet.
  *Changed since* (requirements.md req 202, the same day: dash sets the tailnet up through Tailscale's API): `ts-account-key` v1 is now
  sign up · Welcome › Personal use · Settings › Keys › API access tokens › Generate access token (Description: selfprivacy; 1 day is
  enough) · copy the tskey-api-… token into KeePass — no DNS, Funnel or auth key rows (dash does those). `tsr0` names **`ts-api-token`**
  (log in, the same two token rows; only when the token in KeePass has run out) — `ts-auth-key` and its picture are gone. `tsr1` needs no
  how-to: dash deletes the old machine once you say yes. The `tswarn` line *switch Funnel on once, in your browser* became *Funnel: still
  beta; dash switches it on*, later left out of `tswarn` (FR184). Both pictures redrawn (v1, 2026-12-09: never published before this change).
  *Changed since* (FR188): the step's text no longer shows the how-to — only the caption; the how-tos, their pictures and the weekly
  checks stay (`docs/howto/howto.json`).
- **FR167. Where the backups go: Backblaze or your own device, a choice in the top bar of the restore stories.** (User, 2026-12-10, on
  `setup-map;method=usb;net=0a;reach=tailscale;scenario=restore;step=0`: *In the top bar show 2 options for the backups: blackblaze and
  (selfhosted-selfprivacy-devices). Depending on that choice change the green laptop icon to be the blackblaze icon (ideally still with
  dates etc.) or your own laptop icon.*) **The toggle** (`checks/fr167_backup_apply.py`, run SEVENTH, after the six step scripts; its
  `--check` is in `./dash setups --check`): `backup`, labelled *Backup*, right after *Scenario* — **Backblaze** (`b2`) · **Own device**
  (`own`, the default: every existing link and the story as FR140 / FR161 drew it). Offered only where a restore story is told
  (`optionsWhen` scenario → restore: Tailscale, Cloudflare buy / quick tunnel, Direct IPv6 DuckDNS / bought, the VPN copies); elsewhere it
  is **left out of the bar** — it would change nothing there, and its *— n/a* pushed *VPN* onto a second row in every view (its `naWhy`
  is kept for whoever reads the JSON). Hovering a choice says what it means (`o.help`, a new thing for the segment buttons): Backblaze B2
  is cloud storage at a company, where SelfPrivacy backs up to today — set up by dash from your Backblaze master application key
  (`./dash run install … --backup backblaze --keepass <FILE.kdbx>`, or `./dash run backup.backblaze` for a server that is installed:
  requirements.md req 205, landed the same day by another chat; the key is kept in that KeePass database); the copies are encrypted on your server first, so Backblaze cannot read them; you pay per stored
  terabyte); your own device is a second
  SelfPrivacy device in your own hands — free, nobody else holds your copies, and NOT in SelfPrivacy yet (its API backs up to Backblaze
  only: `selfprivacy_api/backup/providers/` has backblaze, plus none / memory / local file for tests).
  **A toggle that only changes how a view looks** (`"inKey": false`): not part of a view's key (FR113 — no hidden-in list, layout or
  new item's `showWhen` changes; a box hidden in a restore view stays hidden with either choice), nor of the matrix link (◧). Its chosen
  option carries **`looks`** = {box id: {icon, color, label}} and **`says`** = [[words, instead], …]: the editor and the static renderer
  draw a box with the look's icon, colour and label (`iconOf` / `colorOf` / `labelOf` in `flow.js`, `icon_of` / `color_of` / `label_of`
  in `docs/gen_flow_svg.py`) and show every step's title and caption with the words replaced (`reword`, `captionOf` / `titleOf`;
  `caption_lines(s, state)`). So the six step scripts' output is untouched and their `--check` answers stay the same. A caption a choice
  rewords is not edited in place (double-click) — edit it where it reads as written.
  **Backblaze's look:** `backupdev` and `backupdev6` are drawn as **`ic-b2`** (`docs/icons.svg`, in the icons' own style after the
  company's flame mark: a red flame on an orange storage pod, two drive bays and *B2* below), orange (*at a company you depend on*),
  labelled *Backblaze B2 (a company)*; the icon has a `data-screen` like the laptop's, so the **vault with its dated copies, the slots
  and the fire bowl** (FR161) is drawn in its front exactly as in the laptop, and the plays (`put snap in backupdev`, `get snap from
  backupdev`) are the same. **Its words:** *Back up to Backblaze B2*; *into the vault of your storage at Backblaze B2 (a company you pay
  per stored terabyte; the copy is encrypted on your server before it leaves, so Backblaze cannot read it), which keeps the newest ones —
  7 daily, 4 weekly, 12 monthly and 2 yearly as dash sets it up (the app can change that)* (req 205's quotas, not the own device's last
  three); *only at Backblaze B2*; *from Backblaze B2*; an upload to Backblaze leaves the server straight over the internet — *The copy
  goes over the internet into …* instead of *through Tailscale over the internet* / *through the (quick) tunnel and Cloudflare* (those
  carry what comes IN); and **the way back** as req 205 does it — no *install light* out of the storage (the installer is your own
  stick): *You install again from a new stick — the same install line, Backblaze switched on in it: dash finds the server's bucket at
  Backblaze B2 and the backups' encryption key in your KeePass database, and the new server joins those backups. Then in the app (Backups
  ▸ the newest backup ▸ Restore) the copy of Dec 2 03:00 comes back over the internet …* (one pair for each of the seven ways the restore
  steps word it; no flag in a caption — the browser breaks a line after its hyphen; the choice's hover gives the lines). Not changed: the runner still takes the route's line to the internet (the picture has no other way out of the home
  network in those views). The script refuses to write (and `--check` fails) when a restore step would still name *backup device* or the
  *install light* with Backblaze chosen — a step script that rewords a caption must be met by a new `says` pair.
  **Checks:** the new `checks/ui_backup.py` — no *Backup* in the bar and none in the link outside the restore stories (first install,
  reinstall, port-forward, .onion); in a restore view the group is there, right after Scenario, *Backblaze* then *Own device*, the
  default *Own device* (`;backup=own` in the link), each choice's hover text, the matrix link without it; for all five restore stories ×
  both choices: the box's icon and label, the vault's stamps, every step's title + caption (Backblaze named, *backup device* never, the
  copy not said to go through the route's relay; your own device as written); the boxes hidden in the Tailscale restore view stay hidden
  with Backblaze; the static SVG draws and words both. `parity_steps.py` gained 15 Backblaze / own views (171 views, 0 problems: boxes,
  lines, every runner animation and the reworded caption alike in both renderers). `ui_scenarios.py` and `ui_vpn.py`: a restore view's
  link now names `backup=own`. The rest of the suite unchanged; `overlap_scan.py`: 1382 toggle states, no overlap. Looked at: the
  Tailscale and Direct IPv6 restore views with Backblaze (editor, step 0, whole and zoomed; step 2, the copy out of the vault and its
  caption) and the static SVG; your own device's view is the picture it was.
- **FR168. The Cloudflare story's by-hand step is ONE API token; dash's line makes the tunnel, its routes and the names.** (User,
  2026-12-10: *Let the install line do the Cloudflare clicks, with an API token.* — requirements.md req 206.) The bought-domain story
  (`reach=cloudflare;name=buy`), written by `checks/fr145_cloudflare_steps_apply.py`, step ids unchanged: **cf1** *Make one API token,
  keep it* names the how-to **`cf-api-token`** (FR162; v1 checked 2026-12-10 against Cloudflare's *Create API token* page and the
  tunnel-API page's permission table): 1. Log in at dash.cloudflare.com · 2. My Profile › API Tokens › Create token (the link
  `https://dash.cloudflare.com/profile/api-tokens` — a profile page, no account in its address) · 3. Token name: selfprivacy › Start from
  scratch · 4. an Account policy: Cloudflare Tunnel · Edit · 5. a Zone policy for your domain only: DNS · Edit and Zone · Read · 6. Token
  expiration as you like › Continue to summary › Create token · 7. copy the `cfut_…` token into KeePass (entry *Cloudflare API token*:
  the title dash's `--keepass` reads). A schematic of 12 frames; the token's characters are never drawn. **cf2** *One line: dash makes
  the tunnel and the names* carries the install line (FR163): the runner takes the API token from your computer up your line to
  Cloudflare (*API token ✓ — dash makes the clicks*, *tunnel + 5 routes ✓*), Cloudflare's helper writes the five names in its phonebook
  (FR129) and the runner brings the TUNNEL token home. **cf3** *The same line installs; the tunnel dials out*: the stick carries the
  tunnel token, the server dials out with it. The by-hand *add the five names* step is gone. Two tokens, two items: the one you keep is
  labelled *API token* (`token`), the one the server gets *tunnel token* (`key`, the step texts of `T_BUY`). **Reinstall** (`cfr0`,
  `cfr1`): the domain and the API token are still yours; the same line makes a NEW tunnel and points the same five names at it — the
  addresses stay, the old tunnel's token stops working (dash asks first if its server is still on). **Restore** (`cfs2`): the API token
  comes out of the vault in the backup, the line makes a new tunnel, the same addresses. `cfwarn`'s last line: *a leaked API token can
  change your names: delete it on Cloudflare's API Tokens page*. cf5's caption no longer says the tunnel is gone after a restart (a
  service of the server since req 193). `cf-tunnel-create` v1 stays in the manifest (versions are never deleted). **Checks:**
  `checks/ui_howto.py` — step 1's block is `cf-api-token`'s newest version in the editor and the static SVG (USB stick, LAN cable, wifi,
  VM), the deep link is the profile page, hover shows its picture; `checks/howto_check.py` takes a `/profile/` link without `:account`;
  `python3 tools/howto_docs_check.py` — every text the rows rest on is on Cloudflare's live pages. *Changed since:* req 207 — six
  routes and names (auth added): *tunnel + 6 routes ✓ — api · auth · cloud · git · matrix · meet*; FR184 — `cfwarn` is the user's
  reviewed card, without the leaked-token line; FR188 — the how-to is not shown in the step.
- **FR169. The token step opens Cloudflare's form filled in.** (User, 2026-12-10: *Is there an easier way to make the api token?* —
  *yes build the prefilled token link*; requirements.md req 211.) Story step **cf1**'s caption: *dash shows a link to Cloudflare's form
  with the three already chosen: you pick your domain and create it. Cloudflare shows it once (cfat_…)* (written by
  `checks/fr145_cloudflare_steps_apply.py`, as before). Its how-to **`cf-api-token` v2** (checked 2026-12-10 against Cloudflare's *API
  token template URLs*, *Account API tokens* and the tunnel-API page): 1. Log in at dash.cloudflare.com · 2. Open the token form, filled
  in — Manage account › Account API tokens › Create token, with Cloudflare Tunnel · Edit, DNS · Edit and Zone · Read already chosen
  (the link = `tools/cf_api.py` `token_link`, the token named *SelfPrivacy server*; dash's own names it for your domain) · 3. the policy
  with DNS · Edit and Zone · Read › scope Specified Domains › your domain · 4. only if the form says it could not add a permission:
  Entire Account › Cloudflare Tunnel › Edit · 5. Token expiration › Review token › Create token · 6. copy the `cfat_…` token into
  KeePass (entry *Cloudflare API token*). A schematic of 8 frames; v1 (the profile page, from scratch, `cfut_`) stays in the manifest.
  **Checks:** `checks/ui_howto.py` — the deep link is the form as dash makes it, and the caption holds no 32-hex string but the
  Tunnel permission's public ID (never an account's); `tools/test_cf_api.py` — the how-to's link is dash's. *Changed since:* FR184 —
  `cf1`'s caption is the user's (*You make ONE API token that the software uses to set up Cloudflare for you.*); FR188 — the how-to,
  and with it the filled-in link, is not shown in the diagram: the link is printed by dash's install line (req 211).

- **FR170. The recordings play on the diagram's screens; a click opens them side by side.** (User, 2026-12-12: *I want A and B to be
  displayed into the diagrams (ideally on the screens of the laptop and then if the user clicks on it/hovers over it, I want them to jump
  up to the left and right half of the website as a pop up like window in the site itself (clicking the cli movie would cause it to
  pause/play, and bottom should have a bar with a dot that can be dragged for fast forward backwards per gif.* requirements.md req 219
  makes the recordings.) In a view a recording is OF, the laptop *Your computer* shows the install line's terminal and the laptop *Your
  new private server* the server's own screen: each recording's small, sped-up preview (a GIF that loops), under the laptop's outline,
  with a ▶ in the corner. **Which view:** the recording's own word, `docs/recordings/scenarios.json` → `show`:
  `{"diagram": "setup-map", "when": {"method": ["usb"], "tor": ["off"]}, "screens": {"you": "host", "server": "server"}}` — `when` as a
  node's; of several recordings that hold, the one naming the most toggles wins; a view no recording is of shows none (a screen never
  plays another route's install). **The pointer over a screen** shows the same preview larger, with what it is, how much faster than
  the recording it runs, and *click: watch it*. **A click** (a press and release on the spot; a drag stays the diagram's — the box moves,
  the view pans) opens the **player** over the page: the videos side by side — the install line left, the server right — each with its
  own ▶ button, bar (a dot to drag; the chapters as ticks on it) and time; a click on a video pauses / plays; *in step* (on by default)
  keeps both on the recording's one clock — the server's video starts minutes into it and waits until then, saying why (*the server is
  still switched off — the stick is being written*); dragging one bar moves the other to the same moment; with *in step* off each is
  its own. Speed 1× 2× 4× 8× 16× is the browser's playback speed — the videos themselves are at the recording's speed; the player opens at the scenario's `speed` (an install: 8×, the app: 1×). Chapters (the
  line typed, each `== n/N … ==` heading, each answer typed, *by hand: the stick is taken out of the server*) jump both; the header
  says the command, when it was recorded, of which commits, and how the line ended; *goes with it* opens the recording that belongs to
  it (the app on the server this line installed, and back); the notes say what is made up. Esc or × closes; the diagram's link is
  untouched. **The app's recording** has one video; it is reached from the install's (*goes with it*) and from the list — the diagram
  has no screen for it yet (the user: *I do not yet know exactly where the flutter app video should be displayed*). **The list:**
  `recordings.html` (▶ in the bar, next to ◧): every recording by group, its previews, command, date and commits; a click opens the
  player and puts `#rec=<id>` in the link (`;at=<seconds>`, `;paused`). **Not in the diagram's file, not in the static pictures:**
  `flow.js` hands every laptop screen to `SPRecFlow.screen` (one line in `render`) and knows nothing else; `docs/gen_flow_svg.py` does not
  mirror it (a recording is on the computer that made it — `media/` is not in git — and the pictures are in git). Without
  `media/recordings/index.json` (GitHub Pages, a fresh clone) nothing changes in the diagram, and the list says how to make them.
  **`./dash serve`** answers a video's Range requests now (`tools/range_http.py`; one thread per request): without them a browser cannot
  move in a video. **Checks:** `checks/ui_recordings.py` (videos it makes itself; never reads or touches `media/recordings/`): the two
  screens and whose preview, most-specific-wins, no recording → no screen, the hover, a drag opens nothing, the player (plays, the
  server's video waits and joins, a click pauses both, dragging a bar moves the other, a chapter, *goes with it*, Esc, the link as it
  was), the list and its links; `tools/test_range_http.py`. Code: `rec_flow.js`, `rec_player.js`, `rec_player.css`, `recordings.html`,
  `flow.js` (`render`), `flow.html`, `dash` (`cmd_serve`). *Changed since:* the pointer over the screen of *Your computer* opens the preview
  over the left half of the page, the server's over the right half (FR171); a view whose own recording is not made yet plays the one
  that differs only in `tor`, and a how-to never takes the screen (FR177); the install line's hover preview is drawn as text
  (FR193), the server's plays its own video (FR195). A view with no recording of its own route plays the plain line's (`usb-https`,
  whose `when` names no route): the Tailscale and Cloudflare-with-your-own-domain views, and Tor only until `usb-onion` is made (req 219).
- **FR171. Your computer's screen shows what you do in that step; its preview opens over half the page.** (User, 2026-12-15,
  next_steps3.md F-A: *During the tailscale creating an account it shows a gif of the cli. However, instead it should show a gif of creating
  the tailscale account.* F-B: *When I hover over the "Your computer" the gif doesn't occupy the left half of the screen, just a small popup
  bit … Make those popups occupy the left- & right halves of the screen.*) **A step done by hand at a company's website** (it names a
  how-to, FR162): *(changed by FR177 — the user, next_steps4.md: the CLI gif just keeps playing; the how-to gif "should still be in the
  bottom right steps as small icon and if you hover over it, it should get big")* the how-to never takes the laptop's screen (the CLI
  recording plays on, FR170/FR177); instead the caption's *show how* row IS the how-to's **small picture** (`.sc-hthumb`, ≤ 52 px), and
  the pointer over it shows the picture **large, over the left half** of the page (`#howpop.hp-half`; a click still opens the file).
  The static SVG's caption keeps its *show how* text row. **The recordings'
  preview** (`#recpop`) of *Your computer*'s screen opens over the **left half** of the page, of the server's screen over the **right
  half** (`rec_flow.js` `HALF`; as the player puts them side by side), vertically centred; a screen of any other box keeps the small popup
  next to the pointer. Checks: `checks/ui_recordings.py` (both halves, the how-to on the screen, its hover, *show how*, the next step).
  *Changed since* (FR188): no small how-to picture in the step's text and nothing over the left half on hover — the caption only.
- **FR172. The USB stick burns once it has installed the server.** (User, 2026-12-15, next_steps3.md F-G: *I think the usb is destroyed
  after the first installation. So it should be set on fire.*) How the code works: the stick's installer (the backend's
  `installer/sp-install.sh`, req 193) puts the credentials on the server's disk and overwrites the stick's block with a "used" mark — a
  used stick holds no secret and never installs again. So in a story step (FR159) the stick **burns where it stands once the server is
  built from it**: in the step that rides it to the server and hammers the server there (`stickInstalls` / `stick_installs`), flames
  rise over it when the hammer stops (`burns` entry with a `box` and no cover — the line stays), its own picture shrinks and is gone 2.2 s
  in, and the step lasts until the flames are out (3.2 s; the runners go on meanwhile). The steps after it hand on `end.stickGone`: the
  runners still go along the USB line, without the stick. **A story that does not install from the stick** — the restores: the server
  already stands, its stick burnt long ago — never draws it. A reinstall writes a new stick, which burns in its own install step. The
  whole view's NT10 loop is unchanged. No step script and no step's JSON changed: it is the engine's rule (`actorPlan` / `actor_plan`
  take the story's steps as their last argument). *Changes FR159:* the stick no longer rides back to your computer in the keep-the-key
  and share steps. Mirrored in `gen_flow_svg.py`. Checks: `checks/fr172_stick_burns.py` (no server: every USB story's plans — burns once,
  at the hammer's end, gone after; restores never; cable / wifi none), `checks/parity_steps.py` (both renderers alike).
- **FR173. The Tailscale install step tells how the CLI reaches the server.** (User, 2026-12-15, next_steps3.md *## Tailscale flow*: *first
  get the auth key … then the auth key should go into the CLI gif … The CLI gif should then be rolled up like a piece of paper and then the
  cilinder should be shortend into the light that is put onto the usb stick, which is then unrolled into the cli gif on the target server.*)
  (Re-done 2026-12-15 after the user's second look: *the CLI should not flash another screen — it runs the whole time; the key should go
  into that CLI gif screen; nothing purple may stay on the server's screen.*) In `ts1` (checks/fr124_steps_apply.py) the **auth key sinks
  into the CLI playing on *Your computer*'s screen** (`{"put": "key", "in": "you", "sink": "screen"}` — a put into a box may name
  `sink: "screen"`: it lands in the middle of the icon's screen and is gone; the recording plays on, nothing covers it). A **rolled-up
  copy of the CLI slides out from under the screen's lower edge** (`{"get": "cli", "from": "you", "screen": true}` — a get off a box may
  source at its screen's lower edge; `cli` is a new carriable: a dark cylinder with a curled end and two lines of terminal text, tag
  *the CLI*). The runner **packs** it into the install light (`{"pack": "cli"}`: it shrinks from its hand into the light), **lays** the
  light onto the USB stick (`{"load": true}`: it lands on the parked stick and rides ON it for the whole trip; skipped where no stick
  installs — the cable / wifi views keep the light in its hand), **takes it off** at the server (`{"unload": true}`), builds the server
  out of it (the hammer, as before); then the delivered CLI is **taken out of the built server and sunk into its screen**
  (`{"get": "cli", "from": "server"}` + `{"put": "cli", "in": "server", "sink": "screen"}` — it unrolls into the server's own screen and
  nothing stays drawn over it), and the key comes back out of the delivered CLI (`{"get": "key", "from": "server"}`) for the Tailscale
  scene. `actorPlan` / `actor_plan`: the new branches sit between the gate and `wait` branches in both renderers; the loaded light's
  track follows the stick's carry segments 24 px above it. *Changed by FR177* (the user, next_steps4.md: *The purple cli icon should not
  exist*): the rolled-up CLI cylinder is gone — the `cli` carriable, the `pack` verb and the unroll into the server's screen were taken
  out of both renderers. What stays: the key sinks into the CLI playing on the screen (`sink: "screen"`), the install light (`{"get":
  "light"}` as before FR173) rides the stick (`load` / `unload`), and the key comes back out of the built server.
- **FR174. The penguin carries the USB stick.** (User: *Instead of having the large usb stick cable icon and then the small usb stick icon
  that goes up and down just make the penging move the large usb stick from left to right. Don't make the penguing stand on the stick, just
  make it hold the large usb stick icon, with description usb stick still above it, carry it vertically. Don't put the circule around the
  usb stick.*) (Re-done 2026-12-15 after the user's second look: *the stick must point left at your computer, turn 90° clockwise to travel
  upright, turn 90° clockwise again into the server's side, start at the icon's edge, move exactly with the penguin, and its name must move
  with it; it is the stick that burns, not the penguin.*) A usb line loses its **badge ring** (the EBADGE circle — the stick itself is the
  line's sign now); the NT10 whole-view trip and the story stick lose the **circle around the icon**; the story stick is the **big icon**
  (2.6 × its radius, the glyph's plug at its top). It **parks lying flat at the box's edge where its line starts, plug toward that box**
  (pointing left at *Your computer*; parked mid-story it points at the box it was laid at). A runner on its line **picks it up — it turns
  90° clockwise to upright — carries it 34 px over his head exactly in step with him** (the carry window is trimmed by the 0.25 s
  pick-up/lay-down at each end and the path trimmed by the same fraction, so it never drifts off the penguin), and **lays it down turned
  90° clockwise again, its plug into the far box's side** — so the FR172 burn flames stand on the stick,
  clear of the penguin. *(Changed 2026-12-15 — the user: *Make the usb stick the penguin carries … go to bottom right
  (into/touching edge of left bottom side of laptop) instead of the usb stick hanging left behind penguin.* — with FR177: it is laid at the far box's lower corner on the side it was carried in from —
  at the server: touching the laptop's lower-left edge, the plug 2 px into it — not left of the line's end behind the penguin; when the
  destination box is not drawn, the old spot under the line's end stands.)* Its name, **“USB stick”, is drawn by the track outside the turn** (level, above the stick) and **fades in only
  while it is carried**, so it moves with it; in a story that installs from the stick the usb line's own mid-line label stands aside
  (the whole view keeps it). `actorPlan` run branch keeps FR172: a burnt stick no longer rides, `rode` is set as before. Mirrored in
  `gen_flow_svg.py` (`usb_trip_svg`, `look`, `track_svg`, the ride, the badge, the label).
- **FR175. A ladder up to the company's plateau.** (User: *Give a ladder from tailscale company icon up to the platau with the vaults so
  people understand the vault is from tailscale. and make the linux penginuin reach the platform via the ladder.*) The scene (FR128) gets a
  **ladder** from the ground (where it was opened — the company's box) up to the ledge: `SCENE.L` (x −44 of the scene's origin, half-width
  7), drawn as two rails with rungs after the ledge bricks, in both renderers. A `walk` between the ground and a ledge mark (`A`, `B`,
  `S`, and back to `O`) now goes **via the ladder** — to its foot, straight up (or down), then along the ledge — for every runner
  (Yoshi's phonebook trip in `ts2` takes it too). *Changed since* (the user, next_steps4.md: *The ladder should be directly above
  tailscale cloud … it should connect [the company's] icon with [the] platform — so just shift it to the right*): `SCENE.L.x` is 0 —
  the ladder stands straight above the company's own icon, in both renderers.
- **FR176. A computer's name stands on its icon.** (User: *I want the description "Your Computer" to be right above the top bezel
  (basically standing on the laptop icon), instead of below it. Same for the backend.*) A pictogram node may say `labelPos: "top"`: its
  label lines are drawn ending 8 px above the DRAWN icon's top (more lines stack upwards), instead of under it. Set on `you` and `server`
  in `setup-map.json`; every other node is unchanged. Mirrored in `gen_flow_svg.py`.
- **FR177. The Tailscale story starts with the CLI; the KeePass vault comes out of it and the server's keys go back into it.** (User,
  2026-12-15, next_steps4.md: *first comes: start the CLI … the host creates the keepass database at the start with the CLI …
  [over SSH] more keys … are then added to the keepass database after the selfprivacy setup is verified … it is fine if simply the
  installation gif of the CLI … is displayed at "Your computer" from the start … In earlier chats I was inconsistent in this, this is
  final*; and, this chat: *the keepass database should be shown as something that [is] spat out by the cli (towards the left of the pc),
  and … at the end of the building, a keyring goes back from the selfprivacy server through the "yourcomputer" into the keepass vault*.)
  How the code works: dash makes (or opens) the database first thing (req 216) and fills it at the end, over SSH, once the server
  stands (req 216 + req 220). So: **a new first step `tscli`** (*Start the install line*, checks/fr124_steps_apply.py; fr139's FIRST
  list): the KeePass vault **slides out from under the laptop's screen** (`{"get": "vault", "from": "you", "screen": true}` — the CLI
  spits it out) and is **parked at the laptop's lower-left corner** (`{"put": "vault", "beside": "you"}`, a new engine branch: a parked
  thing joins `stored` with `beside: true` and stays into the next steps, like a screen's). *Make a Tailscale account* is the second
  step. **`tskeep`** now tells the truth: the server's own key goes in, a **keyring** (new carriable `keyring`: a ring with three keys —
  the server's API token, its onion address, the install's SSH key) **comes out of the built server, rides home and is locked into the
  parked vault** (`{"put": "keyring", "in": "vault"}` finds the parked vault and lays it inside). The old tale — a vault conjured at
  the server and left on the laptop's screen (FR135/FR138) — is gone from this story; the FR138 screen-slot machinery stays (the backup
  stories use it). **The screen:** the CLI recording plays on *Your computer* from the first step to the end — a how-to never covers it
  (changes FR171), and a view whose own recording is not made yet (the user's `tor=on` link: usb-tor was never recorded there) plays
  the recording that differs **only in `tor`** instead of going black (`rec_flow.js` `pick`: an exact match always wins). The purple
  rolled-up CLI is gone (changes FR173). The reinstall and restore scenarios are unchanged. Both renderers (`flow.js`,
  `docs/gen_flow_svg.py`: the `beside` branch, the parked-vault put, `keyring`, `end.stored` carries `beside`). Checks:
  `checks/parity_steps.py`, `checks/ui_steps.py` (the story is a step longer; the book times from the plan), `checks/ui_recordings.py`
  (the CLI from step 0, the parked vault, the tor stand-in), `checks/ui_howto.py`, `checks/fr172_stick_burns.py`.
  Told this way in the Tailscale, Cloudflare (both names, FR185) and Tor-only (FR186) first installs; the Direct IPv6 and
  Port-forward stories are as they were (no start-the-CLI step, the vault made at the DuckDNS step and laid on the laptop's screen, no
  keyring). The keyring rides home along the install's own line (`e_usb` / `e_cable`, the stick already burnt) — no SSH line is drawn.
- **FR178. The KeePass vault tells what lies in it.** (User, 2026-12-15: *when one hovers over the keypass icon … the above table should
  pop up, and if one clicks it, one should go to the full table where for each installation method the list of things that are stored
  (and not stored with short motivation of why they are not stored).*) The parked vault (FR177) carries an invisible hit area
  (`.kp-hot`, editor only): **the pointer over it** opens `#kppop` — the table of what dash puts into the database (the server's API
  token, its onion address, the install's SSH key, what you typed; with backups the Backblaze master key and the backups' encryption
  key), what it only reads, and what never goes in, each with its why — the pop-up stands at the window's **right** edge, its section
  headings **green** (in the database) and **red** (never in it), as the page's — and **a click** (press and release on the spot; a drag stays
  the diagram's) opens **`docs/keepass.html`**: the whole list per install method, with the motivations. The page follows `dash`
  (`ask_secrets`, `keep_in_keepass` — req 216/220, `b2_keep_master` — req 205); a change there is a change here. The static SVG draws
  the parked vault but has no hover (as FR171's). Checks: `checks/ui_recordings.py` (the table on hover, gone after; the page served).
  *Changed 2026-12-15* (the user: *if the mouse hovers over the keepass vault icon, put it to right of screen in stead of left. Use
  green and red text colour also in pop up window. What does: Missing → asked hidden. mean in wifi? remove it. … (you put it there
  once, or an earlier run did) Make it more consise: You enter(ed) it in CLI*): `#kppop` stands at the right edge of the window, its
  section heads green (in the database) and red (never in it) as on the page; the wifi row's *Missing → asked hidden.* is gone and the
  page says *(you entered it in the CLI)*.
  Only the parked vault has the hover: the vault in the Direct IPv6 / Port-forward DuckDNS steps (`v6d0`, `pfd0`, laid on the laptop's
  screen), in the backup and restore stories, and while it is carried has none.
- **FR179. The legend holds only the line colours, drawn solid.** (User, 2026-12-15, next_steps4.md *## Additional*: *The legend has
  colour lines dashed, but that confuses me as I feel like the meaning is described since it is dashed, but actually the colour has the
  meaning, so even though the lines are dashed in the plots, make the colour lines continuous.* And: *The boxes icon seems not used. …
  the devices are devices. They don't need an icon that speaks for themselves. The lines link physically connected is not needed[,] the
  line icons and usage indicate what it is. The tunnel explanation is also not needed. … in essence, I think only the colour lines are
  still relevant. The rest of the legend can go.*) The legend (FR82/FR90/FR103/FR110) now has ONE section, *line colour — actions +
  info* (FR103's three costs), its samples **solid** — the colour carries the meaning, never the dashing — and shows only where a view
  has cost-coloured lines. The *boxes* and *lines* rows are gone (with them `drawLineSample` / `line_sample` and the `LINE_ROLES`
  table; the four roles still exist — FR90's patterns on the lines themselves are untouched). Mirrored in `gen_flow_svg.py`
  (`legend_svg`, `legend_height`). How an action and an information line should differ was decided the same day: FR182.
- **FR180. The info lines' document badges are gone.** (User, 2026-12-15, next_steps4.md *## Additional*: *I think maybe the contract
  Iconds should go (e.g. from cloudflare to dns phonebook and from your computer to friend phone).*) An `info` line no longer carries
  the round `ic-doc` badge FR90 put on it (the "contract" look); its label now stands just above the line, as a plain line's does. A
  physical line's badge (cable / wifi / tunnel / tor — FR89) and FR174 (a usb line's stick is its badge) are unchanged. Mirrored in
  `gen_flow_svg.py`.
- **FR181. The friend streams a movie, not a Jitsi call.** (User, 2026-12-15, next_steps4.md *## Additional*: *Yes change the jitsi to
  stream movie icon.* — the background: on the real server Jitsi fails as soon as a second person joins, while Nextcloud streams full
  HD, so the thing the friend fetches off the server is shown as a movie.) The `jitsi` plan item (FR136) keeps its id — every story's
  plays still say `show`/`get`/`give jitsi` — but its look is now `meta.images.movie` (a screen with a play triangle, one white path on
  the blue badge; `checks/fr181_movie_apply.py` *(deleted 2026-12-17: its edit is in the JSON)*, which also removes `meta.images.jitsi`) and its tag *the movie*. The Tailscale, Cloudflare,
  quick-tunnel and Tor-only captions are the user's reviewed ones (FR184), which never say Jitsi; the Direct IPv6 and Port-forward
  friend steps (about 20: `v6b5`, `v6d5`, `pfb5`, `pfd5` and their VPN variants) still say "call you on Jitsi Meet" — they were in no
  captions proposal. Mirrored in
  `gen_flow_svg.py` (`ACT_ITEMS`). *Changed since* (the user, 2026-12-16: *At the crab/friend that is denied for the ipv4 at ipv6 setup,
  it still says "no call" instead of "no file access".*): the IPv4-only friend's red sign after the bounce (FR149 / FR150, and the
  server6 tunnel of a VPN level) reads **✕ no file access** — `C4(pop=…)` in `checks/fr141_ipv6_steps_apply.py` and
  `checks/fr153_vpn_steps_apply.py`. *Changed since:* FR199 — the Direct IPv6 and Port-forward friend captions say *to watch a movie
  from your server*, no longer Jitsi.
- **FR182. An action line is solid; an information line stays dotted.** (User, 2026-12-15, next_steps4.md *## Additional*: *I would
  like a difference between the --action and --information lines. Give 5 suggestions, show it in small dummy drawing so I can easily
  decide.* Of the five proposals — solid vs dotted · thick vs thin · double line · wavy · half strength, dummy drawings in the private
  feedback folder, cli_cleanup/line_suggestions.html — the user chose **option 1**: *ok do option 1*.) `lineDash` (FR90): an `action`
  line is a firm, UNBROKEN line ending in its open "V" (its long dashes are gone); an `info` line keeps its round dots and slim
  arrowhead; links and tunnels are untouched. The colour stays the FR103 cost. Mirrored in `gen_flow_svg.py` (`line_dash`).
- **FR183. One collapsible side pane on the right: legend, warnings, the step's text; the controls a bar of their own.** (User,
  2026-12-15, next_steps5.md: *instead of having the 3 boxes 1 with warning, one with legend and one in bottom right for navigation, I
  want just a small pane in the right of the page. It should be collapsible. The legend should be minimal in top right. Any warnings
  should be in top left/center (with potentially a small outtake for the legend). The reviewed text should be split in explanation,
  commands and visual. The navigation bar should be separate from the explanation bar.*) The editor draws **`#sidepane`** (380 px) along
  the right edge; **▸ / ◂** at its top-left corner folds it away and back (remembered in `localStorage` `flow.pane.collapsed`; the
  diagram is fitted into what the pane leaves free).
  - **The legend** (FR179) is minimal: *line colour*, three solid swatches with one word each (*costs money* · *a company* · *free, yours*;
    the full FR103 wording on hover), floated at the pane's top right. It is no longer a box of its own that can be dragged or sized
    (FR110's drag and the stored `meta.legend` geometry are gone). With nothing else in the pane, the legend alone stands in the
    top-right corner and the diagram keeps the whole width.
  - **Warnings** are cards at the pane's top-left, flowing round the legend (the "outtake"). A WARNING is a red information box
    (`color: red`, `nodeType: info`) that no line touches — today `tswarn`, `trywarn`, `cfwarn`, `duckwarn`, `tslife` (the red boxes a line
    points at, `pfwarn` and `v6warn*`, stay in the drawing). Its label's first line is the card's heading, its numbered points a list,
    each point's first word bold. It shows when it would have been drawn (its `showWhen`, in a story the steps' `show` lists — FR160),
    but never as a box in the drawing.
  - **The step's text** (in a story) is split in three: **Explanation** (the caption — `[text](https://…)` is a link — double-click
    edits it, FR137), **Commands** (FR152's dash lines, copy on click) and **Visual** (FR162's how-to picture, and under *what the
    drawing shows* the step's `visual`: what the moving figures do — its own words, kept apart from the explanation).
    *Changed since* (FR188): Visual is only *what the drawing shows*; the how-to picture is gone.
  - **The controls** (⇤ ⏮ ⏪ ⏸ ⏩ ⏭ ✕, the clock, the in-step and speed buttons — FR128/FR137/FR154/FR165) are a separate bar,
    **`#stepnav`**, under the pane.
  Mirrored in `gen_flow_svg.py` (`pane_svg`, `warn_svg`, `caption_svg`, `legend_svg`; `is_warn`): a static SVG of a story step or of
  a view with a warning gets the pane to the right of the drawing; the static SVG has no controls. `checks/parity_steps.py` compares the
  warnings too; the UI checks press the controls in `#stepnav`.
  *Changed since:* FR191 — the pane reads from the top: the navigation (or ▶ step by step), the step's text, and at the bottom the
  warnings with the legend; FR192 — a warning has the colour of what it costs (red · orange · yellow).
- **FR184. The reviewed texts: each step's Explanation, its Visual, and the red boxes.** (User, 2026-12-15: the captions shortened by hand
  in the private `captions_proposal.md` — *look at how I reduced the text suggestions* — and the rest done in that style,
  `captions_proposal2.md`, edited by the user; next_steps5.md: *The reviewed text should be split in explanation, commands and visual*.)
  The ask that started it (2026-12-15): *give proposal, file with per step the text you propose so I can edit it. Same for red
  warning boxes. (Same for cloudflare steps usb) and tor, and tailscale+tor, and cloudflare+tor. (… if the texts are 90% overlap,
  just give the 2/n canonical verisons and let me just edit the +tor delta …)* — the Tor part went in once, as a delta; the user's
  edit dropped the `+tor:` lines, so Tor lives in the `torinfo` card.
  - **Accepted as they are (2026-12-17):** the user's ts2 text is split over `ts1` — which opens with *The USB stick installs your
    SelfPrivacy server, which joins Tailscale with a one-time join key.* — and `ts2` (*Tailscale updates …* for the user's *They
    update …*); `tskeep` ends *even after a restart* (the user had *even after reboots and reinstalls*; a reinstall makes a new tunnel
    key) and adds *The CLI locks the keys to your new server in your KeePass vault.*; the Tailscale and quick-tunnel share steps
    (`tsshare`, `tc3`) say *You send your friend the link.* for the user's [SHARE] (see Explanation below).
  - **Exceptions to "word for word"** (Claude's, never picked by the user): `ts0`'s link is Tailscale's plain Keys page (the user
    asked for a deep link with the token's settings filled in: Tailscale has none — looked again 2026-12-16, verify item 21: Tailscale
    documents no address that fills in its forms, and an API access token's form holds only a description, which may stay empty, and
    an expiry of 1 to 90 days); the red boxes answer the user's questions in them (`tswarn` 4 *(for those, choose another route)* for *So nothing
    works?*, `torinfo` 3 *slower: full HD often plays, 4K usually stutters*), `trywarn` says *requests* for *visitors* and has a
    5th point *One name*, the onion card a 5th point *Only way*.
  - **Explanation** = the user's text, word for word apart from typos and the two points above (Tailscale `tscli`…`ts3`, Cloudflare `cf0`…`cf5`, the quick tunnel
    `tc0`…`tc4`; the [STICK] sentence on each install, the [SHARE] sentence where your friend can reach your cloud). The Tailscale and
    quick-tunnel share steps say *You send your friend the link.* instead of [SHARE]: there only the app's name is public (one name), so
    co-editing in your own cloud is not what your friend gets. The account step links the API access token to Tailscale's Keys page
    (Tailscale has no link that fills in a token's settings).
  - **Visual** (`s.visual`, new) = what the moving figures do in that step, in plain words; the old long captions are gone (git keeps them).
  - **The install line is the first step's command** in the Tailscale story (`tscli`, *Start CLI installation … with the command below*),
    no longer the install step's (`checks/ts_step_cmds.py` `STEPS`, `parity_cmds.py`).
  - **The red boxes** (warning cards, FR183) are numbered, a bold first word: `tswarn`, `tslife` (now shown with `tskeep`; its box-view
    `hideIn` dropped — a card takes no room in the drawing), `trywarn` (+ *One name*) by `checks/fr184_texts_apply.py`, `cfwarn` by the
    fr145 script, and a NEW `torinfo`, *Tor = the second way in* (Address · Apps · Speed · Harassment), by `req214_tor_apply.py`: shown on a
    USB stick with Tor On (`showWhen` `tor: ["on", null]`) from the install step on (`ts1`, `cf3`, `tc0`); on the onion route it reads
    *Tor = the only way in* with a fifth point, *Only way* (`labelWhen`).
  - **A warning an earlier step brought in is folded** to its heading in a later step (a click opens it, and folds it again); the step
    whose `show` list names it shows it whole — so a step's own text stays in sight. Mirrored in `gen_flow_svg.py` (`warn_svg(folded=)`).
    *Changed since* (FR188): no folding — every warning stays open, as it is.
  - **A saved view (FR112) is shown in what the side pane leaves free**: scaled by its free width and centred there (`savedView`);
    `currentView` stores it back as across the whole width, so a load and a save change nothing. *Changed since* (FR190): gone —
    the diagram holds no view; a pan / zoom is kept per browser.
  *Changed since:* FR200 — the moving keys carry the captions' names too (*API key*, *join key*, *tunnel key*).
- **FR185. The Cloudflare stories keep the server's keys in KeePass too** (captions_proposal2.md: *cfkeep*, *tckeep*). `cfkeep` (after
  `cf3`: *The CLI locks the keys to your new server in your KeePass vault, next to your Cloudflare API token.*) and `tckeep` (after `tc2`)
  play as `tskeep` (FR177): a keyring from the server rides home and is locked into the vault parked at your computer's lower-left corner.
  So `cf1` parks the vault beside your computer (it put it on the screen) and `tc0` starts as `tscli` (the vault slides out of the CLI and
  parks); the share steps after them start at home (no way home first). The Cloudflare first-install stories have 7 and 6 steps.
  *Changed since:* FR201 — the Direct IPv6 and Port-forward first installs have their keep step too.
- **FR186. The Tor-only story** (captions_proposal2.md, *Tor only*): Install › USB stick, Reach › .onion (since FR189 it reads
  *Tor only (.onion)*) now tells `on0`…`on4` — the
  install line `… --domain selfprivacy.box --reach onion` (*No account, no domain, no company, no nothing!*), the server makes its onion
  address and announces it in the Tor network, the CLI keeps the keys, [SHARE] (Nextcloud has its own onion), and your friend comes in
  with Tor Browser / Orbot through three relays and back with the movie — no DNS phonebook on the way. Written by
  `checks/fr186_onion_steps_apply.py` (the ninth step script, after req214's), its commands by `checks/onion_step_cmds.py` (the matrix's
  install cell + `--reach onion`, the `.onion · app over Tor` row's L3 cells; `./dash setups --check` runs its `--check`); its own share
  line `e_shareon`. Other installs on the onion route have no story yet (the Scenario toggle's *n/a* says so).
- **FR187. Install = USB stick ▾ · VM; Network = a dropdown; the defaults are the USB stick on wifi-only.** (User, 2026-12-15,
  captions_proposal2.md *Additional changes*: *I want USB and VM to become a toggle. If USB stick is chosen it is a dropdown with Lan cable
  and wifi grayed out, and if the user hovers over that, it just shows a pop saying: "bassically same thing, just script reaches target
  selfprivacy server via lan or wifi instead of via usb stick". Same for network, wifi only is default, still dropdown, other options are
  grayed out, saying: If target cannot find internet via ethernet or lan cable, then user gets CLI popup in target SelfPrivacy server.*)
  The Install toggle shows two buttons: **USB stick ▾** — a menu of the USB stick and, grayed, *LAN cable* and *Wifi* (a toggle's
  `menu: {usb: [cable, wifi]}`; an option's `grayed` = why, shown on hover) — and **VM**. **Network** is a dropdown (`kind: select`, FR156's)
  reading *wifi-only ▾*, the other three grayed with that reason; on the VM it reads *— n/a* as before. A grayed choice can't be picked in
  the top bar, but a link still opens it (the matrix, old links, the checks): then its button names it (*LAN cable ▾*, *cable→R ▾*).
  The defaults are `usb` and `0d`, so a link without them opens the USB stick on wifi-only — and, as the matrix's default selection is
  the catalog's first entry (req 187), `catalog.json` lists the methods `usb, cable, wifi, vm`, the networks `0d, 0a, 0b, 0c` and the
  setups in that order (a reordering only; `checks/fr187_install_toggle_apply.py` *(deleted 2026-12-17: its edit is in the JSON)*). Check: `checks/ui_install_menu.py`.
- **FR188. The warnings stay open and run round the legend; a by-hand step shows only its caption.** (User, 2026-12-16: *Don't fold in
  the warning box after n seconds/steps keep it as is. (Make the top right edge of the warning box run around (bottom left corner) the
  legend, not behind it). So the warning box is not a perfect square anymore, it has a small square outtake in top right)* — and on
  `…reach=tailscale;scenario=first;tor=on;step=1`: the how-to block *At Tailscale, by hand · checked … / 1. Sign up … / show how /
  source* under *You make a Tailscale account and get an API access token.* — *It should only give the sentence I gave, that whole
  textblock should go away.*)
  - **No folding** (FR184's is gone): every warning card is open in every step.
  - **The notch**: a card's dashed edge is drawn (an SVG path behind its text, `edgeWarnings` / `warnEdgePath`), no longer a CSS border.
    Where a card lies beside the legend, its top right runs round the legend's bottom-left corner — a square outtake, 4 px clear of the
    legend (`WN_GAP`), rounded corners — instead of behind it; a card that ends beside the legend is narrowed instead. The legend's
    margin (13 px left, 10 px below) = the gap + the card's padding, so the text keeps its distance from the notch. Redrawn whenever a
    card or the legend changes size (a `ResizeObserver`). Mirrored in `gen_flow_svg.py` (`warn_edge_path`, `warn_svg` — its lines beside
    the legend `LEG_CHARS` = 16 shorter); both renderers mark such a card (`data-notch`), and `checks/parity_steps.py` compares which.
  - **A step done by hand at a company's site** (`ts0`, `tsr0`, `cf1` — a step's `howto`, FR162 / FR166) shows only its caption — every
    such step, the Cloudflare one too, though the user asked it for the Tailscale step *(as it is now, accepted 2026-12-17)*; dash
    prints the link on the terminal. No
    how-to block (the heading, the numbered rows, the *show how* picture and its large view over the left half — FR171 / FR177 —, the
    source link), in the editor and in the static SVG. The steps keep their `howto`; the how-tos, their pictures, `howto_check.py` and the
    weekly workflow stay. Check: `checks/ui_howto.py` (rewritten: every view of those three steps, both renderers) and
    `checks/ui_recordings.py` (the account step: no block, no picture).
- **FR189. Tor's role in the top bar: Reach › *Tor only (.onion)*, and a *Fallback* toggle (Tor · None) right after Reach.** (User,
  2026-12-16: *Currently it says "ONion" and "tor" as togle I think it is a bit double up at the same time I want to be clear those
  networks like cloudflare and tailscale can have tor as secondary backup network, and that tor/onion domains are a separate
  connectivity possibliity.* — of the suggestion given, *Yes, do that.*) Both controls named the same network; what differs is its
  role, so the labels name the role: Reach's `onion` choice reads **Tor only (.onion)** (hover: no company, no router settings, Tor
  is the only way in; `catalog.json`'s setup label too, which the matrix compares with it), and req 214's toggle reads **Fallback**
  with **Tor** · **None** (hover: the app comes in over Tor when the Reach route does not work / `--no-tor`). It stands right after
  Reach, so the two read as a pair; on the Tor-only route, where the toggle offers nothing, it is not left out (FR167) but reads
  **— Tor is the way in**, grayed, why on hover (a toggle's `naLabel` = {toggle: {value: text}}, resolved like `naWhy`; flow.js
  `buildToggles`, the top bar is editor-only). Not *Backup* — that word is the backups' toggle (FR167). The values stay `on` / `off`, so
  every link keeps working; the hash now lists `tor=` right after `reach=` (the toggles' order). Written by `checks/req214_tor_apply.py`
  (the Reach label by hand in the JSON); the side pane's card keeps the user's reviewed words (*Tor = the second way in* / *Tor = the
  only way in*, FR184). Checks: `checks/ui_tor.py`, `checks/ui_vpn.py` (the links), `checks/ui_na_help.py`.

- **FR190. A diagram opens fitted to the screen: its outermost points 2 % from the top, left and right, 1 % from the bottom.** (User,
  2026-12-16, next_steps6.md: *Can you detect what the screen size is that is available in the browser and at the start/by default if a
  page is loaded, zoom in/out of the diagram such that the top text "you send your friend the link is at most 2% from the top bar of the
  website (basically the edge of the black background window, and that the arrow from bottom (e.g. into tailscale: …reach=tailscale;
  tor=on;scenario=first;step=6;play=0)) is at most 1% from the bottom of the screen (and left 2 % and right 2% from that sidebar)
  (Whichever limit horizontal or vertical is reached first). And ofcourse not specifically that line but the outer most points of the
  diagram visualisation. (Allow users to zoom in and out and store it over opening websites again, but if I launch dash it should start
  from the position specified above).*)
  - **The fit** (`fit`, flow.js) measures what is DRAWN, not the boxes' frames: every painted shape of the boxes and the lines — a
    line's route, its label, the friend's link line round the top — in screen pixels (`drawnBounds`); left out is what moves (the runners,
    the USB stick's trip, the gates' and the phonebook's lights: before its start a moving light sits at its group's origin), the ground
    strip, the edit handles and what is never painted (clip paths, markers, titles). Margins: 2 % of the canvas's height from its top,
    1 % from its bottom, 2 % of the free width from the left and from the side pane (its ▸ included: `paneRoom` = 8 + 380 + 30 px while the
    pane tells something; else the band its navigation / ▶ / legend take at the top). Whichever pair is reached first sets the zoom; the
    other way the drawing is centred (sideways) or starts at the top. In a story the fit frames the story's LAST step (`storyBounds`
    draws it, measures, draws the step back), so a step never runs off the screen and stepping never moves the view. The page draws
    first and fits after (it used to fit before drawing, on the boxes alone).
  - **Your own view** (FR94, changed): only a pan or a zoom you make is remembered (`localStorage` `flow.view.<id>`), stamped with
    `/api/ping`'s new **`start`** (which start of `./dash serve` this is). Opening the page again while the same dash runs brings it
    back; after dash is started again the stamp differs and the diagram opens fitted. **⤢ fit** fits and forgets it. A window resized
    while the view is still the fitted one fits again; one you moved stays. The static site (no dash) keeps a moved view across visits.
  - **FR112's saved view is gone**: a load never reads `meta.view` (it overrode both of the above; Save now drops it from the JSON), and
    moving the view is no longer a change to save (the save button stays as it is).
  - Check: `checks/ui_fit.py` — three views (the user's, a whole view, a story at its last step) at 1500×900, 1920×1080, 2560×1300 and
    1280×1000: inside the margins and one pair exact (to 1.5 px); a story's first step framed as its last; a zoom kept on reopening, stamped
    with this start, dropped with another start; ⤢ fit; a resize.
  *Changed since:* FR194 — the fit measures the shapes' own geometry, only what is painted, clip paths and letters included; the check
  measures the screenshot's pixels, in Chromium and in Firefox.
- **FR191. The side pane from the top: the navigation, the step's text right under it, the warnings at the bottom right.** (User,
  2026-12-16, next_steps6.md: *Put the navigation bar in top of right pane, then follow with the steps directly below that, put the
  warnings in the bottom right.*) `#sidepane` is one column (flow.html): **`#stepnav`** (or *▶ step by step* in a whole view) is its top
  card, **`#sp-body`** (the step's Explanation · Commands · Visual) the card right under it, **`#sp-warn`** (the warning cards, the legend in
  their top-right corner — FR188's notch unchanged) the card at the bottom (`margin-top: auto`). The cards scroll on their own when the
  window is too low for both. Without a warning and a step's text the legend alone stands top right under ▶ (the fit keeps that band
  free); folded (◂) only ▸ and the navigation stay. The navigation's buttons are on the same pixels in every step of a story (counted
  from the canvas's top: the toggles above take one row or two, by view — `checks/ui_controls.py`). The static SVG
  (`gen_flow_svg.py pane_svg`) mirrors it: the step's text on top, the warnings' card down at the drawing's foot. Checks:
  `checks/ui_steps.py` (the order), `checks/ui_controls.py`, `checks/parity_steps.py`.
- **FR192. A warning has the colour of what it costs — the legend's colours.** (User, 2026-12-16, next_steps6.md: *Use colour coding for
  warnings (e.g. tor should not be red, it should be yellow cause its not a company, and it does not cost money).*) A warning box gets a
  `cost` as a line has (FR103): **red** `paid` — it costs money; **orange** `central` — at a company; **yellow** `free` — no company, no
  money. The card's dashed edge and fill take the line colour, its heading and numbers a lighter tint (`WARN_TEXT`); without a `cost` a
  warning stays red. The box itself stays `"color": "red"` — that is what makes it a warning (FR183's `isWarn` / `is_warn`). Given:
  `torinfo` yellow (by `checks/req214_tor_apply.py`), `cfwarn` red — the bought domain (by `checks/fr145_cloudflare_steps_apply.py`),
  `tswarn`, `tslife`, `trywarn`, `duckwarn` orange (in the JSON by hand: no step script writes them). The legend's caption reads
  *colour* (hover: of a line or of a warning). Both renderers (`warnCost` / `warn_cost`, a card's `data-cost`); `checks/parity_steps.py`
  compares each card's colour, `checks/ui_steps.py` Tailscale's orange.
- **FR193. The CLI's hover previews are sharp: the recorded terminal drawn as text.** (User, 2026-12-16, next_steps6.md: *The gifs popups
  of the cli when I hover over them are unsharp. Fix it.*) The preview GIF is 480 pixels wide; the diagram's popup over the left half
  (FR171) stretched it about 2× — 6× on a 6K screen. Where the recording is a terminal (the install line's `cast`, a `./dash run`'s
  `cli_cast`, req 221), the popup now draws it as TEXT: **`cast_view.js`** plays the asciicast in a small terminal (text, wide and
  combining characters, \r \n \b \t, colours 16 / 256 / true, bold / dim / italic / underline / inverse, erase in line and display, cursor
  moves, scrolling; modes and OSC titles / links read and left out) in agg's *asciinema* colours — the videos' look —, as fast as the GIF
  (the recording's `speedup`), looping with the last screen held 2 s; the font sized so the 110 columns fill the popup (or its 32 rows
  the window's height). Pointer away = paused, back = on from there. Used by the diagram's "Your computer" screen (`rec_flow.js`,
  `#recpop`) and the matrix's ⌨ (`app.js`, `#clipop`, now up to 1100 px wide). The server's screen and the app are pictures, not text:
  they keep their GIF. Check: `checks/ui_cast_view.py` (the terminal on made-up lines, every recording on this computer played to its
  end with no escape code left, both popups).
  *Changed since:* FR195 — the server's screen opens its full-size video, not its GIF.
- **FR194. The fit counts only what is drawn — in Firefox too.** (User, 2026-12-16, after FR190: *The starting position is way too small,
  I think you have additional hidden objects around it, but I manually zoomed to the right level and position and pressed save at:
  …reach=tailscale;tor=on;scenario=first;step=5 … step=6. Do you see how I changed the positioning change made by me?*) The view the user
  made (kept in Firefox's storage for the page: `flow.view.setup-map` = zoom 0.835) against the fit's: 0.2, the least the fit allows —
  in Firefox only. FR190 measured with `getBoundingClientRect`, and Firefox counts much more in it than is drawn: a box's icon
  (`<use>` of a symbol) as the symbol's whole viewport, a line's wide see-through click area with its full stroke. Chromium measured
  close to the drawing; the checks ran in Chromium and measured the way the page did, so neither saw it. Now `drawnBounds` (flow.js)
  takes each shape's own geometry — `getBBox`, a painted stroke's half width added, an icon or picture as its x / y / width / height —
  carried into the drawing's units by `getScreenCTM`; it leaves out every shape that paints nothing (see-through fill and no stroke: a
  box's click area; hidden; opacity 0; the lines' `hit` paths), cuts a clipped group to its clip (the gates' bricks slid out of their
  window counted 11 % below the drawing in Chromium too), and trims a text's box to its letters (canvas `measureText`: the font's full
  height reaches above and below them — the user's top line sat at 2.4 % instead of 2 %). At 1920 × 950 in Firefox the user's step 6
  now opens at zoom 0.833 (the user's: 0.835), its top line 2.0 % from the top, the arrow into Tailscale 0.9 % from the bottom.
  Check: `checks/ui_fit.py` measures the PICTURE — a screenshot with the grid dots, the side pane and what moves hidden; the drawing's
  own pixels against the margins (6 px slack) — in Chromium (four sizes, 1920 × 950 among them) and in Firefox (nixpkgs' firefox +
  geckodriver through selenium; two sizes; said so and skipped when not in the nix store: `nix build --no-link nixpkgs#firefox
  nixpkgs#geckodriver`), plus: an earlier step of the story opens as its last step does, in both.
- **FR195. The server's screen in the hover preview is sharp: its own video.** (User, 2026-12-16: *The left cli gif is crystal clear,
  the right one is still blurry on the …reach=tailscale;tor=on;scenario=first;step=4*) The server's screen is a picture of a screen,
  not a terminal (no text to draw, FR193): its preview GIF is 480 × 300, and over the right half (FR171) it was stretched about 2×. The
  popup (`rec_flow.js`, `#recpop`) now plays the pane's **video** (`mp4`, the screen's own pixels) — muted, round and round, as fast as
  the GIF was (the recording's `speedup`, at most 16×: what browsers play — the caption says the speed it plays at), its poster
  first, paused when the pointer leaves. The GIF
  stays for the small screens in the drawing. Check: `checks/ui_cast_view.py` (the video shown, playing, at the GIF's speed, never
  wider than about its own pixels, the caption's speed; stopped when the pointer leaves).
- **FR196. The server's recorded screen has letters as big as the install line's.** (User, 2026-12-16: *on the …step=6;play=0 view the
  right half (so server (cli) gif) is sharp/not blurry but its fontsize is too small, make the font size of the right gif the same size
  as the right gif for future recordings and re-record.*) The install line's terminal is recorded at 110 × 32 characters (1010 × 644
  pixels); the server's screen was VirtualBox's VMSVGA at 1280 × 800 — the console's 8 × 16 font gives 160 columns, so side by side
  (both shown as wide) its letters were a third smaller. Linux's VMSVGA driver takes 1280 × 800 at least; the recording's server now
  has VirtualBox's **VBoxSVGA** screen, which takes the size it is told: **880 × 560 = 110 × 35 characters** — the terminal's columns
  and its shape (`tools/record.py` `SCREEN`, `tools/rec_vm.sh --screen`: told when the VM starts and again while the screen has another
  size — the firmware's, a restart). The installed system (VirtualBox's own guest driver, found by the install) starts at 800 × 600 —
  100 columns of the same font — and keeps it; so the video is as wide as the screen asked and as tall as the tallest console picture
  (880 × 600), and no console picture is ever scaled (a black border instead; only the firmware's larger screens are made smaller:
  `rec_render.py frames`). Only the recording's VM changes: the stick, the server it installs and `tools/test_usb_vm.sh` stay as they
  are. A recording made before keeps its 1280 × 800 screen until it is made again (`./dash record <id>`).
  The recorder also keeps its host-only network VirtualBox's (`rec_vm.sh` `guard_net`): on 2026-12-16 NetworkManager put a wired
  profile bound to no device (static 192.168.1.50) on vboxnet0 in the middle of an install, the server's address was no longer on this
  computer's network, and the line looked for it 15 minutes. Now NetworkManager leaves vboxnet0 alone while a recording runs (not kept
  past a restart), and its address is put back to VirtualBox's own (`HostOnly/<net>/IPAddress`) whenever it differs.
  Checks: `tools/test_recordings.py` (an 880 × 560 and an 800 × 600 console into one 880 × 600 video, neither scaled).
- **FR197. Your phone plays the app's recording; in a story it comes with the friend's phone.** (User, 2026-12-16: *Ensure the
  selfprivacy (flutter) app video for the selected configuration (e.g. tailscale (with/without tor), cloudflare (with/without tor), direct
  ipv6, port forward, tor only) is shown on the "your phone controls your SelfPrivacy server" … It should be visible, with that tunnel, as
  of step …reach=tailscale;tor=on;scenario=first;step=5 for practically all Reach options … if people hover over the phone icon it shows
  in the right half of the window.*) The user drew the phone in the editor (`friend1`, by accident inside the Tailscale warning box — a
  card in the side pane, so it was drawn at the box's corner + its offset —, with the friend's IPv6 label copied along) and its purple
  tunnel to the internet (`e13`). They are now **`myphone`** / **`e_myphone`**, at the very spot they were drawn, the friend's label
  dropped, shown in every Reach, network and scenario of the home installs (`showWhen` method cable · wifi · USB: the app's recordings
  are of a USB install, a VM view would have none; Port-forward and Tor only read Scenario *n/a*, so a scenario list hid it there).
  **In a story** it shows from the step that first shows the friend's phone on — Tailscale: step 5, *Send your friend the link*; the share
  step of every route — through a new item key, **`stepWith: <id>`**: the item is in a step's picture once `<id>` is (a chain is followed:
  the tunnel comes with the phone, `stepWith: "myphone"`) and fades in with it (FR125); in both renderers (`withPartners` in flow.js,
  `with_partners` in gen_flow_svg.py). No step script names it: the nine own the steps' `show` lists, and the editor's adding it to
  `ts3` would have gone with the next re-run. A story without the friend (reinstall, restore) shows it only in the whole view.
  **The video:** the phone icon has a screen (`data-screen` in `docs/icons.svg`, between the earpiece and the button); the app's
  recordings name it (`scenarios.json` `show.screens: {"myphone": "app"}`, copied into the local index by `./dash record index`); and
  `rec_flow.js` picks **per box**: of the recordings with a pane for that box's screen, the one whose `when` names the most toggles,
  else the one differing only in Tor (FR177) — the laptops keep the install line, the phone plays the app. The pointer over it opens
  the app's video over the RIGHT half (`HALF`), as the server's. Of the four app recordings only `app-https` is made on this computer
  (`app-tor` / `app-onion` need Tor to get in here, `app-trycf` the quick tunnel's name to stay up — req 219's notes): every route's
  phone plays it, its title saying what it is, until that route's own is made (`./dash record <id>`; the closest then wins by itself).
  Tailscale and Cloudflare with a bought domain never get their own (an account at a company, next_steps2 §2). The app is recorded as
  the desktop build, 1280 × 720: on the upright phone it is letterboxed; the hover shows it whole.
  Fixed on the way: the hover popup was placed by the size it had before its video knew its own — the server's and the app's opened
  with their bottom 150 px below the window until the pointer moved; the popup is now placed again whenever its size changes
  (`ResizeObserver`). `checks/ui_recordings.py` still read the popup's GIF, which FR195 replaced by the video (it stopped at that line):
  it reads whichever shows. Check: `checks/ui_recordings.py` (each box its recording — the phone the app's, upright; its popup over the
  right half, whole in the window; Tailscale step 4 without the phone, step 5 with it, its tunnel and the app).
  *Changed since:* FR198 — the phone's popup opens over the LEFT half.
- **FR198. The app's recording shows the pointer; the phone's popup on the left; the Tor recordings made.** (User, 2026-12-16:
  *ok show the gif of the flutter app on the left. (Is it possible to show a mouse moving and clicking (with yellow circle around it
  (flashing if it clicks))?) Because now it is difficult to follow. ALso why isnt the https+tor and the tor only a gif of the flutter
  app?*) **The left half:** the phone stands at the drawing's right, so its popup over the right half covered it; `HALF.myphone` is
  now `left` (`rec_flow.js`), the way "Your computer"'s opens. **The pointer:** the app is filmed on an Xvfb screen and its flows tap
  through Flutter's test framework, which moves no mouse there (the live test binding's own crosshair lasts from a press until two
  frames after its release — a tap is a few milliseconds: the 12-a-second film hardly ever has it). So each flow (all nine
  `flutter/*_flow_test.dart`) adds a global route to the pointer router when the recorder sets `SP_REC_POINTER=1` and prints every
  pointer event it sends — `@@pointer <wall clock> down|up|move|hover|scroll <x> <y>` in the window's pixels —; `tools/record.py`
  reads them from the flows' log into seconds of the screen recording (`pointer.json`, `recording.json` `pointer`) and
  `tools/rec_render.py parts --pointer` draws them onto the joined video, after joining (each event moved into the video's time
  with its flow's stretch): a white arrow in a yellow ring that waits in the window's middle at each flow's start and glides (eased,
  at most 0.7 s) to where the flow presses next, the ring filled while the button is held (a drag follows its moves), a wave running
  out of it and the ring blinking twice at a click (0.7 s), two chevrons when the wheel turns. Nothing else of the picture changes,
  and each app recording's notes say the pointer is drawn. dash's L3 runs set no `SP_REC_POINTER`: nothing printed. A recording made
  before has no pointer until it is made again. **The Tor recordings:** `usb-tor`, `app-tor`, `usb-onion`, `app-onion` (and
  `usb-trycf-tor`) were never made because `./dash record` looks for Tor at 127.0.0.1:9050 (`tor_here`) and nothing listened there —
  the computer's own Tor is masked —; on 2026-12-16 at 22:01 a Tor here bootstrapped in 6 s. With a Tor on 9050 for the run,
  `./dash record all` makes them; until each is made the phone plays `app-https` (FR197) — except on the Tor-only route: it reads Tor
  n/a, so the app through Tor and the app over https both differ from it only in `tor`, and the one through Tor (its `when` says
  `tor: on`) stands in there (`rec_flow.js` `pick`: `app-tor` reaches its server's onion address through Tor, as `app-onion` will).
  A network may let Tor in at nine and keep it out at eleven (2026-12-16: from 23:03), so `./dash record` looks again before EACH
  recording that needs Tor — an app on a server named by its onion address too (`app_over_tor`) —, `--wait-tor <hours>` is one
  deadline for the whole command, and an app left out removes its server. `app-trycf` also waits until the quick
  tunnel's name resolves here three times in a row (`wait_name`, 15 minutes at most) before its flows start: the name comes and goes
  at first. Checks: `checks/ui_recordings.py` (the phone's popup over the left half), `tools/test_recordings.py` (the pointer drawn
  at the click's moment and place in the joined video, nowhere else, the video not re-timed; where the pointer is before, during and
  after a glide and a click; a flow's stretch without presses has none; Tor looked at before each recording, one deadline, the app on
  an onion-only server left out with its server removed); `checks/ui_recordings.py` also: Tor only plays the app through Tor.

- **FR199. The Direct IPv6 and Port-forward friends watch the movie too.** (User, 2026-12-16, verify_requirements.md item 17: *update
  the captions* — on FR181's leftover: about 20 Direct IPv6 / Port-forward friend captions still said *call you on Jitsi Meet*.) Their
  friend steps (`v6d5`, `v6b5`, the VM views' `v6d5vm` / `v6b5vm`, `pfd5`, `pfb5`, and the VPN levels' friend steps — written by
  `checks/fr141_ipv6_steps_apply.py`, `fr152_portfwd_steps_apply.py`, `fr153_vpn_steps_apply.py`) say *to watch a movie from your
  server*, and in those captions *call(s)* became *request(s)* (*the request arrives at your router*, *so even these requests are still
  refused*, *sees where the request goes, not what is in it*). No step's caption, title or visual says Jitsi or call any more; the
  warning cards keep the user's *No video calls — Jitsi's sound and video can't pass* (a limit of those routes, FR184).
- **FR200. The moving keys carry the captions' names.** (User, 2026-12-16, verify_requirements.md item 23, on the tskeep note *Instead of
  calling it auth key and own key, perhaps name it api key and tunnel key?*: the captions had the new names, the moving items still read
  *auth key* and *own key*.) In the Tailscale stories the key you make at Tailscale (`ts0`, `tsr0`) is the `token` item, tagged
  **API key** by the step's `texts`; it sinks into the CLI in `ts1` / `tsr1`. The orange `key` the server joins with and the fire takes is
  tagged **join key** (the captions' *one-time join key*: the API key and the join key are two keys — captions_proposal2.md); the
  server's green `idkey` is tagged **tunnel key**. Cloudflare's `key` reads **tunnel key** (was *tunnel token*), as `cf2` / `cf3` say;
  its `token` stays *API token*, as its captions say. `tsb0` / `tsb2` say *the server's tunnel key* for *its own key*; `ts1`'s visual
  tells the API key sinking in and the join key coming out of the built server. Mirrored in `docs/gen_flow_svg.py` (`ACT_ITEMS`).
- **FR201. The Direct IPv6 and Port-forward stories keep the keys in KeePass as the others do.** (User, 2026-12-16,
  verify_requirements.md item 26: *Fix that.* — on FR177's vault and keyring being in the Tailscale, Cloudflare and Tor-only stories
  only.) In the first install with DuckDNS or a bought domain, on both routes, the first step (`v6d0`, `v6b0`, `pfd0`, `pfb0`) starts as
  `tscli`: the KeePass vault slides out of the CLI on your computer's screen and parks at its lower-left corner; with DuckDNS the
  token's copy is carried home from DuckDNS into it (before, a vault was conjured at DuckDNS and laid on the screen). Right after the
  install a new step, **`v6dkeep` / `v6bkeep` / `pfdkeep` / `pfbkeep`** — *The CLI keeps the server's keys in KeePass*: *The CLI locks
  the keys to your new server in your KeePass vault*(*, next to your DuckDNS token*). — plays as `tskeep` / `cfkeep`: a keyring from
  the server rides home into the parked vault. The VPN script slots a provider's account, tunnel and phonebook steps in after it
  (`after(…keep)`), so every later step of those stories moves one on (`reach=ipv6;name=buy;vpn=v6-proton` ends at `step=7`). The
  reinstall and restore stories are unchanged. **The engine** (`flow.js` `actorPlan`, `gen_flow_svg.py` `actor_plan`): a `run` that
  would only bring a runner to the box it already stands at (`at` is that box and it stands within 30 px of it; not `from: here`) is
  skipped — before, the runner walked straight to the line's far end and back. That happened wherever a step starts with the way home
  after one that ended at home: after each keep step now, and before already in `v6b3` (after `v6b2`) and in the VPN levels after a
  tunnel step. Checks: `checks/parity_steps.py`, `ui_steps.py`, `ui_vpn.py` (the step numbers).

## Nested-tunnel scope (built on branch `nested-tunnels`, merged into main)

The physical links and the tunnels used to be drawn as separate lines: e.g. on
`setup-map;method=cable;net=0a;reach=portfwd;name=buy` the LAN cable `e_scable` ran server → router on its own, and
the yellow tunnel showed how the server reaches the internet — but in reality that yellow tunnel runs *through* the
LAN cable. This scope draws the tunnel inside the connection that carries it. **No positions change** — no device,
text balloon or line offset in the diagram JSON is touched; only how links are drawn.

- **NT1. A link that carries a tunnel is drawn as a sleeve around it.** A physical link (`role: link` — cable /
  wifi / usb / lan) whose two ends are two **consecutive stops of a visible tunnel's route** (`from` → `via`… →
  `to`, either direction) is drawn as a **larger tunnel around that stretch of the tunnel**, following the
  tunnel's route exactly (not the link's own route). Found automatically for every view (e.g. `e_scable` around the
  yellow / purple / orange / grey / blue tunnel, `e_swifi` on wifi-only), so each Reach shows its own tunnel inside
  the same cable. A link that carries no tunnel (or `nest: false`) stays a plain line.
- **NT2. The sleeve stops short of both ends, by different factors.** It ends **`nestA` × its radius** from the box
  at end A (the link's `from`, default **1**) and **`nestB` × its radius** from end B (`to`, default **2**, wider),
  so the inner tunnel **comes out further from the device** at both ends. The cut is measured along the route (over
  bends if needed); a stretch too short for both cuts falls back to the plain line.
- **NT3. Wider and see-through.** Sleeve width = **`nestW`** × the inner tunnel's width (`pw`, default 22; default
  **1.9**), opacity **`nestOp`** (default **0.4**). It is drawn **above every tunnel** (so the tunnel visibly runs
  *inside* it) and still **below the boxes**; `z: "front"` (FR96) still puts it above the boxes.
- **NT4. The link's icon stays visible on the sleeve.** For now the LAN-cable / wifi / USB badge (FR89) and the
  label are drawn on the sleeve (at its midpoint) instead of changing the ends.
- **NT5. Editing.** Clicking the sleeve selects the link (the arrow box sits by the sleeve); dragging a segment
  drags that segment of the tunnel inside (NT9) — the sleeve follows; the end handles still re-attach the
  link. All four parameters are optional fields on the link edge (absent = the defaults above).
- **NT7. The sleeve's numbers are set in the line's arrow box.** (User: *configure those numbers in the line popup
  when I select the encapsulating line.*) When the selected line is drawn as a sleeve, its arrow box shows a
  **sleeve** section — **end A** / **end B** (0–6 × the sleeve radius, step 0.1), **width** (1.1–4 × the inner
  tunnel, step 0.1), **opacity** (5–100 %) — live while dragging, one undo step per change; the head / width row
  (not meaningful for a sleeve) is hidden. A value equal to the default is removed from the edge (nothing stored).
  Verified live: values 0.5 / 4.0 / 2.6× / 70 % re-shape the sleeve and are saved as `nestA` / `nestB` / `nestW` /
  `nestOp`; setting end A back to 1.0 removes `nestA`.
- **NT8. End gaps can be negative, so the sleeve can touch the icons.** (User: *allow sliding the distance into
  negative values w.r.t. the radius — hit boxes are square but icons aren't; I want it to be able to touch the
  icons.*) `nestA` / `nestB` (and their sliders) go from **−4** to 6: a negative gap **lengthens** the sleeve's
  end segment outward by that many radii, past where the tunnel stretch meets the box's square outline and into
  the box, so it can reach the drawn icon (the boxes are drawn on top, so it disappears under the icon, never over
  it). Mirrored in `docs/gen_flow_svg.py` `trim_poly`. Verified live: end A −1.2 / end B −1.5 makes the sleeve touch
  the server icon and the router's antennas; editor ↔ renderer identical.
- **NT9. Sleeve editing fixes.** (User, on `setup-map;method=wifi;net=w1;reach=cloudflare;name=buy`: *it glitches when
  I go negative; I can't move the rightmost vertical segment of `e_scable` any more; when I grab the box to adjust
  the end distance it jumps ~2.5× its width to the right before I can move it.*) (1) The arrow box of a sleeve is
  anchored to the **tunnel stretch it wraps** (fixed), not to the sleeve itself — before, its midpoint moved with
  end A / B, so the box and the slider under the mouse shifted while sliding (the glitch). (2) Placing and dragging
  the box use that **same anchor** (`panelLine`) — before, the box was placed by the sleeve but dragged relative to
  the link's own, unused route, so the first drag jumped (FR98 `bp` offsets). (3) Dragging a sleeve's segment
  **drags that segment of the tunnel inside** (FR95 leg offsets, stored on the tunnel) and the sleeve follows.
  Verified live: box fixed while sliding end A 1 → −4; a grab moves the box exactly with the mouse; the rightmost
  vertical segment drags (x 938 → 822) and the sleeve follows.
- **NT10. A USB link animates the stick carrying the data.** (User: *show a USB-stick icon travelling across (and
  back) the line for USB transfer, with a small light as payload that comes out of "your computer" and goes into
  "your new private server".*) Every `kind: usb` link (today `e_usb`, USB install views) gets a looping **6 s**
  animation: a small **light** appears at the source box's centre (it shows through the laptop's screen) and moves
  to the line start (0–10 %), rides the **USB stick** (an `ic-usb` badge) along the line (10–45 %), goes into the
  target box's centre and fades out under its icon (45–55 %); the stick waits, then travels **back empty**
  (55–90 %) and waits at the start. Plain SVG `<animateMotion>` along the drawn route (follows any re-routing), the
  same markup in the live page and the static SVG (`usb_trip_svg`); not clickable; hidden when the viewer prefers
  reduced motion (CSS media query, also inside the static SVG). Verified with the SVG timeline paused at 0.3 /
  0.9 / 1.7 / 2.6 / 3.1 / 4.2 / 5.6 s. *Changed since:* the loop runs in the whole view only; in a story step the stick moves only
  under a runner on its line, and stays where it was left (FR159).
- **NT11. A LAN link's sleeve is drawn as a LAN cable** *(look superseded by NT13)*. (User: *change the encapsulating LAN tunnel to an
  encapsulating LAN cable*; agreed reasoning: a cable with RJ45 plugs is recognised without a legend, while a pipe
  around a pipe reads as "a tunnel inside a tunnel".) For `kind` `cable` / `lan` the NT1 sleeve is no longer a
  Mario pipe but a **cable**: a round jacket (dark outline, body in the line colour — default grey `#8b949e`, a
  light and a dark stripe for roundness) ending at each end in a **boot** (darker, 0.6 R long, 2.2 R wide) and a
  **clear RJ45 plug** (1.6 R long, 2.4 R wide, 6 gold contacts at the tip, a latch on one side), R = sleeve radius.
  The plug tips sit exactly where the sleeve ends, so end A / end B (incl. negative, NT8), width and opacity work
  unchanged; a stretch too short for two plugs shows just the jacket. The wifi sleeve stays a see-through pipe.
  Mirrored in `docs/gen_flow_svg.py` `cable_svg`; verified: plug / boot geometry identical in editor and renderer.
- **NT13. The LAN cable is the chosen "design 3, refined".** (User picked it from the galleries — 100 forms, then
  20 duct variants, then 20 end-cap designs — with: *one bland colour; the |||| of the flexible part kept; the latch on
  top of the end block that shows the gold contacts; no flange at the neck — the boot tapers from the grip ribs
  straight into the cable with a small step at the cable's thickness*, and *keep the opacity so the tunnel can show
  through*.) Replaces the NT11 look for `kind` `cable` / `lan` sleeves: the cable is **one flat colour** (the line
  colour, default slate `#7b828a`) with a thin dark outline; at each end a **moulded boot** (straight behind the head,
  six **grip ribs**, then a straight **taper** down to a neck 10 % wider than the cable — the small step), a **clear
  RJ45 head** with **8 gold contacts** at the tip, and the **latch lever on top of the head** (hinged behind the
  contacts, stopping before the ribs). All sizes are multiples of the cable's half-width (`CBL` in `flow.js`, mirrored
  in `docs/gen_flow_svg.py`), so end A / end B (incl. negative), width still apply; the plug tips sit where the sleeve
  ends. **`nestOp` still fades the whole cable** (default 0.4 → the tunnel shows through; 1 = solid). The wifi sleeve
  is unchanged. Verified: plug geometry identical in editor and renderer; screenshots at 40 % and 100 %.
- **NT14. Every LAN line is drawn as that cable.** (User: *replace all LAN cables with that design.*) A `kind`
  `cable` / `lan` link that carries **no** tunnel (today `e_cable`, your computer → server "netboot", cable-install
  views) is now drawn with the NT13 cable design too, along **its own route** (its segments still drag as before,
  FR79), half-width = `nestW` × 22 / 2 like a sleeve, ends cut by `nestA` / `nestB` (incl. negative). Having nothing to
  show through, its **opacity defaults to 1 (solid)**; a cable that carries a tunnel keeps 0.4. The arrow box shows the
  sleeve sliders for every LAN cable; a value equal to its own default is not stored. `nest: false` keeps the old
  thin line. Only `setup-map` has LAN lines (`e_cable`, `e_scable`). Verified: `e_cable` drawn solid (opacity 1),
  `e_scable` 0.4; sliders show 1.0 / 2.0 / 1.9× / 100 %; dragging its own segment still works; editor ↔ renderer identical.
- **NT12. The moving USB stick's size is a parameter.** (User: *a numeric factor w.r.t. the line width to increase
  the size of the moving USB icon.*) Field **`usbS`** on a USB link = the stick's radius ÷ the line width
  (default **1.8**, i.e. today's size on `e_usb`'s width-6 line); the stick's icon and the travelling light scale
  with it. Set with a **usb stick** slider (0.5–6×) in the arrow box of a USB link; the default is not stored.
  Mirrored in `usb_trip_svg`. Verified live: 1.8× → 3.5× grows the stick radius 10.8 → 21, saved as `usbS: 3.5`.
- **NT15. Applied to every diagram (merged into main).** (User: *apply those USB and LAN-cable and tunnel-in-tunnel
  changes to all the diagrams.*) The behaviour is generic — any `kind: cable / lan` link is drawn as the NT13 cable,
  any link between two consecutive stops of a shown tunnel becomes a sleeve, any `kind: usb` link gets the NT10
  stick — so merging puts it in every diagram. Data: the only other physical connection, `tunnels`' **`p_lan`**
  (*home LAN*, server → router), was a grey tunnel pipe with a hand-drawn 130-unit path that reached neither box; it
  is now a **LAN cable** (`kind: cable`, `role: link`) routed box to box (path removed) so its plugs fit. Its routes
  still start at the router (none run server → router), so it carries no sleeve there; `install` / `overview` have
  no USB / LAN connections (their "netboot / USB" arrows are actions). Verified: all 550 view combinations of all
  diagrams render with no page errors.
- **NT6. Mirrored in the static SVG** (`docs/gen_flow_svg.py`: `pipe_legs`, `nest_host`, `trim_poly`, `NEST`).
  Verified: editor ↔ renderer sleeve geometry identical point-for-point in five views (cable/portfwd,
  wifi/onion, wifi-only/tailscale, usb/trycloudflare, cable+wifi/ipv6); no diagram JSON changed.
