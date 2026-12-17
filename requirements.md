# Requirements — the site

Numbered across the three repos since the repo split of 2026-12-17 (req 230): a number is never used twice, and a new requirement takes the highest number in all three + 1. Here: 52–64, 67–69, 74–76, 93–97, 165–166, 168–188, 200, 222, 229–230. The others:
- selfprivacy-installer/requirements.md: 19–29, 70–73, 117–158, 160–164, 167, 190, 192–199, 201–203, 205–218, 220, 225, 228, 231–232
- selfprivacy-tests/requirements.md: 1–18, 30–51, 65–66, 77–92, 98–116, 159, 189, 191, 204, 219, 221, 223–224, 226–227
- flow_requirements.md here: the setup diagram's (FR#)

A requirement is in the repo whose purpose it serves; the code of the engine every run goes through (the gates, a run's record) is the installer's dash, which the tests load as their engine.

## Dashboard / visualization
52. An additional dashboard, based on the current one.
53. Scroll through branches and commits (states) and reload the accompanying test history on selection.
54. Hierarchy per test: test group → test → network → network setup → Local/CI.
55. The selectable state at the branch/commit level is the whole repo combination (all repos/commits used), not a single repo.
56. Per test run configuration, fold down the list of past runs for that configuration on the same state.
57. Collapsing a test shows only the latest result for each configuration.
58. Show pass / fail / N/A.
59. Click a status dot to see that run's log/output.
60. For local runs, view the recordings (both screenshots and videos).
61. Commands are not always shown; they appear on hover, with a clickable copy item in the top-right corner.
62. Hover/click the dirty-state warning to see which repos and branches are dirty.
63. Show all repos and branches a test uses (even when clean) and the commits per branch per repo, so the exact config under test is visible.
64. Display the deployed flake.lock pins for the selected state.

## Dashboard / visualization (status model)
67. The matrix is catalog-driven: it shows every test as the overview even with no results — each applicable network × setup × {Local,CI} cell defaults to ☐ todo.
68. Cell statuses are todo / pass / fail / N/A (N/A for an unsupported network or a non-applicable setup).
69. Hovering a ☐ todo cell shows the exact command to run that test (with a copy button).

## Dashboard / visualization (explanatory hovers)
74. Hovering a test group (level) or a test shows a brief explanation of what it tests (sourced from the catalog `levels`/`desc`).
75. Hovering a ⚪ N/A cell shows a brief reason it is not available: a roadmap transport that is not implemented yet (catalog `future_networks`), or not applicable because that test does not exercise that transport.
76. The matrix shows a sub-header row under the setup columns indicating the Local/CI split (each cell holds two dots: local, then CI).

## Dashboard / visualization (run history & flakiness)
93. One circle never represents multiple runs; each run is its own circle.
94. A config's runs are shown chronologically: collapsed shows only the most recent; expanded shows the full sequence, newest on top → oldest on the bottom.
95. Flakiness is represented by the green/red sequence of per-run circles, not by an aggregate marker or count.
96. Each run circle links to that run's log/media.
97. A run carrying trust qualifiers (forced/manual/cached/substituted/behind) is marked per-run (e.g. a ring), distinct from a clean run.

## Diagram conventions & CLI-flow visualisation
165. **Every setup/flow diagram uses ONE shared colour convention; and `networks.md` carries a CLI-flow
   diagram composing the per-method sub-flows.** Colour key (established by the Tailscale Funnel diagram
   `docs/tailscale.svg`, reused everywhere): **blue** = the host / laptop and its CLI container; **purple**
   = a CLI action/choice the user makes; **gray** = a website/browser step; **orange** = something that
   happens on the target box; **green** = an information piece / what gets CREATED (auth key, node, name,
   public URL, `.onion`). `docs/cli-flow.svg` (embedded in `networks.md`) shows WHICH questions the user is
   asked for EACH public-reachability method and WHAT each creates — a composition of the per-method
   sub-flows (tailscale, ipv6+DuckDNS, cloudflare quick/named, ngrok, pinggy, localtunnel, router, none)
   between the common head (`find-target` → reachability choice) and tail (network-setup → install →
   finish → `./dash app`); the tailscale sub-flow's full entity view is the standalone `tailscale.svg`.
   `docs/tunneling.svg` shows the reachability ROUTES (the Tunnel-relay box holds one sub-box per provider:
   Tailscale/Cloudflare/ngrok/Pinggy/LocalTunnel; DuckDNS-over-IPv6 is NOT a tunnel — direct IPv6, no
   relay, so it is a separate route). All diagrams render deterministically via `docs/render-diagrams.sh`
   (pinned plantuml; edit the `.puml`, never the `.svg`); the pre-commit hook + CI enforce they are current. *(Deleted 2026-12-17 with the other PlantUML diagrams (tailscale, cli-flow, tunneling) of README.md / networks.md: the diagram site, flow.html, replaces them — flow_requirements.md FR1.)*

## CLI-flow diagram requirements (`docs/cli-flow.puml`) — tracked, extend as specified *(Deleted 2026-12-17 with the other PlantUML diagrams of README.md / networks.md: the diagram site, flow.html, replaces them — flow_requirements.md FR1.)*
166. **The CLI-flow diagram is a numbered, sovereign-first reachability decision tree** (reuses the
   `setup-flow.puml` intelligence). Running list of its requirements:
   1. **Every step is NUMBERED** so it can be referenced/edited precisely: `[0]` find-target, `[0b]`
      host-IPv6 detect, `[S1]` onion, `[A.1..A.3]`, `[B.0..B.6]`, `[C1..C4]`. (Say "edit A.2" / "add B.7".)
   2. **Fully-sovereign options (your own infra, NO third-party relay) are listed FIRST and coloured
      ORANGE with a ⚠** — `.onion` (S1), router port-forward (A.1), direct IPv6 (A.2, B.6). NB: orange here
      = "sovereign", which DIFFERS from `tailscale.svg` where orange = the target box (documented per-diagram
      in each legend). [if you want one unified colour scheme across diagrams, say so.]
   3. **Port-forward carries explicit warnings:** it is ⚠ difficult; and **the 5 DNS A-records are entered
      DIFFERENTLY at each registrar**.
   4. **`[0b]` auto-detects whether THIS host has working IPv6**; if yes, the direct-IPv6 options are
      surfaced first. The host is only a HINT — the BOX's own IPv6 is re-verified post-install (req 140).
   5. **Structured as A (I already have my own domain) vs B (I don't).** A: port-forward (A.1) / direct
      IPv6 via your registrar's AAAA (A.2) / Cloudflare NAMED tunnel (A.3). B: get a free domain (B.0:
      nic.eu.org delegable but ⚠ ~days approval, or DuckDNS/afraid instant A/AAAA-only) / Tailscale default
      (B.1) / cf-quick (B.2) / ngrok (B.3) / pinggy (B.4) / localtunnel (B.5) / DuckDNS+direct-IPv6 (B.6).
   6. **Facts the diagram must state (verified 2026-10-11):** Tailscale Funnel can NOT serve your own domain
      (cert/SNI is `*.ts.net`); "DuckDNS without port-forward" is really **direct IPv6** (AAAA) — DuckDNS is
      only a free-NAME provider, so with your own domain you set the AAAA at your own registrar; whether
      port-forward is even possible is auto-checked via **CGNAT detection** (public IP vs WAN / `100.64/10`;
      true inbound still needs an external probe).
   7. Same shared colour key as req 165 otherwise (purple = CLI step, gray = website step, green = created).
   8. **CORRECTION to item 2 (orange):** orange now means **the TARGET device** (consistent with
      `tailscale.svg`), NOT sovereign — because this diagram now also draws the target. Sovereign options are
      instead **listed FIRST and marked ⚠** (no orange fill).
   9. **Containment:** a big **HOST** box (blue = your laptop) holds ONE box **per terminal** — Terminal 1 =
      the `sudo ~/netboot/start-netboot-server.sh` server you START FIRST and leave running; Terminal 2 =
      the `./dash` CLI holding the question + input boxes. The **TARGET device** is a separate orange box;
      arrows show Terminal 1 netbooting it over the direct cable and it appearing as a find-target candidate
      (by MAC). ALL CLI steps + the sudo command run on the HOST.
   10. **Every question has an INPUT box to its RIGHT** showing the allowed input: a range (`[1..n]`,
      `[1-8]`, `[1-4]`), a yes/no (`[y/N]`), or a format (`tskey-auth-…`, `<label.example.org>`, `<SSID>` +
      `<password, 8..63 chars>`, `--domain <host> --token <token> --apex`). Values unknown a-priori (the box
      LAN IP, the candidate MACs/IPs) are shown as **examples / `<placeholder>`**.
   11. **`[0]` find-target shows the candidate list** to pick from (`[1] MAC… · IP…`) and the printed
      Terminal-1 sudo command; **`[0b]` is a yes/no decision** (host IPv6? → yes: direct-IPv6 offered first /
      no: relay · .onion).
   12. **The flow is chained question → (answer) → next question** down to the green "public URL + .onion
      ready" outcome.
   13. **Colours in this diagram:** blue = host · white = terminal · purple = a question · **yellow = the
      INPUT you give** · orange = the target device · green = what's created.
   14. **After `[0b]` the flow BRANCHES into a method tree:** `[1.Y]` host-has-IPv6 → direct-IPv6 (1.Y.A ⚠
      sovereign) · DuckDNS+IPv6 (1.Y.B ⚠) · Tailscale (1.Y.C) · relays CF/ngrok/pinggy/localtunnel (1.Y.D);
      `[1.N]` no-IPv6 → IPv4 port-forward (1.N.A ⚠) · Tailscale (1.N.B, recommended) · relays (1.N.C). Each
      method node carries its sub-question inline. Relays are dual-stack (so they appear in BOTH branches);
      direct-IPv6 & DuckDNS-IPv6 REQUIRE IPv6 (1.Y only). A `[1.Y-check]` node sits AFTER `[Q2]` — see items 15-17 + req 167.
   15. **The method options are stacked VERTICALLY WITHIN each branch box.** `[1.Y]` and `[1.N]` are
      ENCLOSING boxes (restored); their options (`1.Y.A..D` / `1.N.A..C`) run top-to-bottom INSIDE each box,
      never side-by-side — forced via hidden layout edges. The two branch boxes themselves may sit
      side-by-side. Vertical spacing minimised (`skinparam ranksep`). A yellow INPUT box to the right of
      its question is also permitted.
   16. **`[1.Y-check]` is placed AFTER `[Q2]`** (it depends on the chosen network) and BRANCHES: **back to
      `[1.Y]`** (re-pick a method) or **forward to run-it-now**. OPTIONAL — only for a 1.Y IPv6 method with
      `[Q2]` = 0c/0d (a different network).
   17. **`[Q2]` lists its real options:** 0a cable→R (no wifi) · 0b cable→R + wifi→R (SAME router) · 0c
      cable→R + wifi→B (a DIFFERENT router) · 0d wifi-only (cable removed). (0b/0c corrected 2026-10-11.)

## Test matrix ↔ setup diagram (2026-10-30)
168. **The test matrix's axes ARE the setup diagram's toggles** (`flow.html#setup-map`, data
   `docs/diagrams/setup-map.json`): a **setup** (`--on`, a matrix column) = one Install × Network view, named
   `<method>-<net>` (`cable-0a` `cable-0b` `cable-0d` `cable-0c` `wifi-0a` `wifi-0d` `usb-0a` `usb-0d` `usb-0c`,
   and `vm`), in the diagram's order; a **reach row** (`--reach` [`--name`], a matrix row group) = one Reach ×
   Name view (`onion`, `tailscale`, `cloudflare` buy|trycf, `ipv6` buy|duckdns, `portfwd` buy|duckdns), tied to
   the transport the app speaks (`--net`). Rows the diagram doesn't have are explicitly **harness-only**
   (`onion` over `chutney`, `local` https — VM only) or **future** (Yggdrasil, Hyphanet); the L1/L2 `test-vm` is
   harness-only too. `catalog.json` (`setup_map`, `setups`, `reach_rows`), `networks.md` and `test_matrix.md`
   say the same thing.
   *Changed since:* FR187 — USB stick first, wifi-only first (`usb-0d usb-0a usb-0c cable-0d cable-0a cable-0b cable-0c wifi-0d
   wifi-0a vm`, defaults usb / 0d); req 188 — the future rows (Yggdrasil, Hyphanet) are gone; req 214 / FR189 / FR167 — the Fallback
   (Tor) and Backup toggles are look-only, not matrix axes (`diagram_alignment` compares method / net / reach / name / scenario /
   vpn).
169. **The alignment is checked, not assumed:** `./dash setups` compares the catalog with the diagram's
   toggles (option values + labels, the Network values each Install offers, the Names each Reach offers, and
   every diagram view has a matrix setup / reach row, every matrix row is a diagram view, every setup's net
   matches its id) and `./dash setups --check` exits 1 on a mismatch; the dashboard runs the same checks for its
   banner.
170. **Every matrix setup and reach row links to its diagram view** (▦ on the column/row headers, and per cell
   `flow.html#setup-map;method=…;net=…;reach=…;name=…`); every run records its `diagram_view`.
171. **`--reach` is required for every L3 run** (+ `--name` exactly when the diagram offers names for that
   reach) and is validated args-only before any I/O: it must fit `--net` (onion → tor|chutney, the rest →
   https), harness-only rows are VM-only, and it must be wired for that backend (one-hostname tunnels —
   tailscale, cloudflare trycf — and the VM over a public route have no automated L3 yet: ○ in the matrix).
   L2 derives its row from `--net` (tor → onion, https → local). Runs record `reach`, `reach_name`, `reach_row`.
172. **Each diagram route's apply step is a matrix row**: `reach.<row>` runs `tools/add-cloudflare.sh` against
   an installed box over SSH with every input explicit (`--on <box setup> --ip --key` + the route's
   `--env` values); it is box-only (the VM's reach is fixed by the harness).
   *Changed since:* req 192 — a route's secrets are asked hidden before the run (the Cloudflare API token, req 206; the Tailscale
   API token, req 202), never on the line; the other inputs stay explicit. Since 2026-12-17 (verify item 60) the DuckDNS token too: `reach.ipv6-duckdns`
   asks it (`asks`, checked by `duckdns_token`: 8-4-4-4-12 hex, a pasted update link cut down to it; KeePass title *DuckDNS token*,
   after another install it goes to the server over SSH, into its updater), `tools/add-cloudflare.sh` takes it from the environment, and a
   USB install line can make the server reachable in the same run, `… --reach ipv6 --name duckdns` (req 192) — there the STICK carries
   the token (`"stick": true`) and the server's own updater uses it from its first start; the step only looks (req 193, *Every
   credential on the stick*, 2026-12-17).
173. **Old setup ids keep working as aliases** (`lan-setup-0a..0d` → `cable-0a..0d`, `lan-setup-1/2` →
   `wifi-0a/0d`, `vm-local` → `vm`; `install.<old>` → `install.<new>`) and old records land in the new columns;
   ids with no diagram view are refused with the reason (`usb-0b`; the coarse `lan-setup-0` / `usb` /
   `native-ethernet` need their Network variant).
174. **A run forced past a gate with `--allow-dirty` is recorded as forced for L3 too** (req 85): the outer
   gate's forced reasons are carried onto the inner flutter record — on every attempt, incl. a retried (flaky)
   one (before, an `--allow-dirty` L3 run was recorded as a clean pass). Bypassing the box-identity gate (box
   unreachable / not stamped / no `--ip --key`) is a forced reason too: `box-unverified:<why>`.
175. **`install.vm` builds the VM image from source** (`SP_BUILD_MODE=build`, the committed backend flake) — a
   downloaded release image would not be the code under test (req 77) — and `./dash vm-up` starts the
   installed VM with the harness's stable VirtualBox settings and waits for its .onion, so the VM procedure
   in `test_matrix.md` is complete with no hidden step.
176. **A run log never contains the box API token.** `dash` redacts the token values a run knows (`--token` /
   `API_TOKEN`, `--dart-define=API_TOKEN=…`) and any 64-hex string from the echoed command, the log header and
   every streamed line; the installer/apply scripts print a command that READS the token over SSH
   (`tools/net_lib.sh token_cmd`), never its value (logs are committed by `./dash publish`; round0 R1).
   *Changed since (2026-12-17, verify item 55):* the token is also kept off the command line itself — the L3 lines and `./dash app`
   / `apk` ask it hidden or read it from KeePass (req 99), so the shell's history never holds it. And `./dash publish` now puts the
   stand-ins in and scans before it pushes (req 226): a token value a log still held, a `*_TOKEN=` value or a 64-hex string is
   replaced, anything else found stops the publish.
177. **`reach.*` applies never wait on a hidden prompt:** under `./dash run reach.<row>` every input is on the
   command line (req 172), so `dash` sets `SP_NONINTERACTIVE=1` and `add-cloudflare.sh` fails fast on a missing
   value instead of prompting (a prompt could not show through dash's line-by-line output relay).
   *Changed since:* req 192 — the secrets are asked hidden or read from KeePass, not given on the command line;
   `SP_NONINTERACTIVE=1` and failing fast without a terminal still hold.
178. **The VM install gets enough RAM.** `install.vm` runs `build-and-run.sh` with `SP_VM_MEMORY=4096`: the
   installer builds the whole system INSIDE the live ISO (RAM-backed root), and on 2026-10-30 a 2048 MiB guest
   livelocked for 55 min (both vCPUs pegged, sshd unresponsive, no disk writes — recorded as a failed
   `install.vm`); with 4096 MiB the same install peaked at 2469 MiB of guest RAM in use (more than the old VM
   had in total) and completed in 15 min (over the 900 s budget → recorded `slow`).
179. **The L3 lock check matches what L3 actually does.** The committed app is resolved with
   `flutter pub get --enforce-lockfile` (pinned toolchain; req 83) BEFORE anything is injected. The harness's
   injected test needs the SDK's `integration_test`, which the app doesn't declare, so the second resolve (after
   injection) may only ADD packages to the lock (observed: integration_test, flutter_driver,
   fuchsia_remote_debug_protocol, process, sync_http, webdriver); any change to a package the committed lock pins
   fails loud. (Before, `--enforce-lockfile` ran after the injection and could never pass — no L3 run succeeded
   since it was introduced.)
180. **L3 builds the app with ONE consistent toolchain:** the app flake's `.#linux` shell (Flutter engine, GTK, C/C++
   toolchain, Mesa EGL and every tool from the same nixpkgs as its Flutter). The default devShell mixes two nixpkgs:
   its GTK no longer links against the Flutter 3.44 engine, and a build that fell back to the host compiler (a stale
   gitignored `build/linux` CMake cache pointing at `/usr/bin/clang++`) crashed on the host's newer glibc. A Linux
   build dir configured with any other compiler than that shell's is discarded before the build (a hidden build
   input, req 91). Each L3 run's `nix develop` temp files go to its own on-disk TMPDIR, deleted afterwards (they
   filled the RAM-backed /tmp).
181. **A box https result is filed under a reach row only if the box really uses that route**, checked live
   before the app runs (`dash verify_reach_route`): Name — duckdns ⇔ the box's domain is `*.duckdns.org`;
   Reach — port-forward ⇔ the public DNS A of `api.<domain>` (DNS-over-HTTPS, never `/etc/hosts`) is the box's
   public IPv4 and none is non-public (private, carrier-grade NAT, loopback, link-local); direct IPv6 ⇔ its public
   AAAA is one of the box's global IPv6s; Cloudflare ⇔ `cloudflared-sp` is active on the box and the name's public A
   records are global and NOT the box's own public IPv4 (that is a port-forward with cloudflared merely running). The TLS chain is checked against the
   system CAs (`curl` without `-k`) and the app gets `HTTPS_CA=/etc/ssl/certs/ca-certificates.crt`, so it validates
   the real certificate (without `HTTPS_CA` the app's dev mode trusts any certificate). A mismatch refuses the run
   (`--allow-dirty` → forced `reach-unverified`); the evidence is recorded (`reach_evidence`). The box-identity gate
   compares the box's stamped setup with `--on` exactly (req 168), not just the install family.
   Tested without a box by `python3 tools/test_reach_route.py ./dash`: live DNS-over-HTTPS + TLS against public
   hosts (badssl.com for broken certificates), every route decision with canned box answers, and the refuse /
   `--allow-dirty` wiring.
   *As built:* the Cloudflare check asks for the service `cloudflared-sp` (dash `verify_reach_route`); a server installed from the USB
   stick runs the tunnel as `selfprivacy-cloudflared` (req 193), so an L3 run over `--reach cloudflare --name buy` against one would
   be refused (found by reading, not run; `add-cloudflare.sh` already knows both names).
182. **The L3 golden baseline is per install, not just per code state:** its key adds the backend's
   `/etc/machine-id` (new on every fresh install), so every fresh VM/box gets its own golden from its first flow
   (or `./dash l3-baseline capture`). Before, a fresh reinstall of the same code was compared with the previous
   install's golden and always reported "drift outside modules/users" (its userdata.json holds per-install values).
183. **Every run checks the matrix still matches the setup diagram first** — the same check as
   `./dash setups --check`, run by `run`, `wrap` and `report` before anything else, and again inside every single
   test run (so `here`, the VM bring-up and the L3 recorder are covered too). On any mismatch nothing runs and
   nothing is recorded; there is no override (not even `--allow-dirty`), because a result filed under drifted axes
   lands in a matrix cell that no longer means what it says.
184. **Rows without a diagram view or a test stay in the matrix, greyed out**, instead of being dropped: Tor + https
   (`onion-https`, `--net tor+https`) and Chutney + https (`onion-chutney-https`, VM only) — the old matrix's
   placeholders. *(Changed by req 188: the ngrok / Pinggy / LocalTunnel rows were removed again.)* Each carries its reason (catalog `reach_rows[].greyed`), shown on
   hover; `dash` refuses to run or report them, they get no diagram link, and the alignment check (req 183)
   ignores them. Giving one a diagram option and a test turns it into a normal row.

## Test matrix layout — one view at a time, like the diagram (2026-11-04)
185. **The matrix shows ONE Reach × Name × Scenario view at a time, chosen with the diagram's own toggles.** The toolbar's
   Reach · Name · Scenario are single-select, in the diagram's order and with its labels (Name / Scenario read *— n/a* where
   the diagram offers none for that Reach); the row group below is that view's tests — install (per setup), make reachable,
   the L3 flows (desktop / android) — the tests stay in the rows. For `.onion` the view's rows are the diagram's row plus the
   harness chutney row and the greyed-out Tor + https placeholders. The matrix-only reaches (harness `local`, the greyed-out
   relays, the future transports) are offered after the diagram's five, styled as before. The URL is the diagram's:
   `index.html#method=…;net=…;reach=…;name=…;scenario=…` (its keys, its order) — the ◧ link of a diagram view lands on that
   view and the matrix's ▦ link goes back to it. L1 / L2 keep their own tables (the harness test-vm's own rows), untouched by
   the selection; the client chips (desktop / android) stay a show/hide filter of the harness.
   *Changed since:* req 188 — of the matrix-only reaches only local https is left (a greyed chip); req 191 — a fourth toggle, VPN.
   *The ask (2026-11-04; the user's words are lost, this is the design spec's
   `docs/superpowers/specs/2026-11-04-matrix-one-view-scenario-design.md` summary):* on
   `index.html#method=cable;net=0a;reach=ipv6;name=buy;scenario=first` make Reach, Name and Scenario selectable; columns per Install
   with a sub-column per Network, local and CI per result; the tests stay in the rows; ready for the Tailscale view's options (Name
   n/a, Scenario First install · Reinstall · Restore); layout only.
186. **Every Install × Network view is a column, always:** Install → its Network variants → local | CI (the VM's single
   column), in the diagram's order. `method` / `net` in the URL never hide columns: they mark the column of the diagram view
   you came from (◧ in its header, the column tinted; click another column header to move the mark, the same one to clear
   it). The Install / Network show-hide chips are gone.
187. **Scenario is a matrix axis, aligned like the others.** Catalog `setup_map.scenarios` mirrors the diagram's Scenario
   toggle and `reaches[].scenarios` says which scenarios each Reach offers (Tailscale, Cloudflare, Direct IPv6: *First
   install · Reinstall · Restore a backup*; a Reach the toggle's `optionsWhen` doesn't list offers none, as `flow.js` reads
   it). The alignment check (`./dash setups --check`, the gate of every run, the page banner) compares them, and every
   toggle's `default` with the catalog's first entry (the matrix's default selection). A run that recorded no `scenario` is a
   *First install* — every valid run is from scratch (req 159) — so today's runs land under `first`. The other scenarios are
   NOT recordable yet: `dash` takes no `--scenario`, so those cells read ○ *not wired* with that reason, never a command that
   would file a reinstall under *first*. Wiring it = `--scenario` on `run` / `wrap` / `report`, required exactly when the
   diagram offers scenarios for that Reach (the `--name` rule, req 171), recorded on the run and in `diagram_view`, and
   `setup_map.scenario_arg = "--scenario"` so the matrix prints it in every cell command; it changes every documented L3 /
   reach command of the Tailscale, Cloudflare and Direct IPv6 rows (test_matrix.md, networks.md, README, the installer's
   NEXT STEPS block and add-cloudflare.sh's printed lines).
188. **The matrix's Reach toggle offers what the diagram offers, plus local https, greyed.** The ngrok / Pinggy /
   LocalTunnel rows (greyed, req 184) and the Yggdrasil / Hyphanet roadmap rows are removed from the matrix, so their
   options are gone from the toolbar; a route gets a row once the diagram has an option for it. `local https` stays —
   it is the only https test that needs no box (VM L3, L2 `--net https`, the self-hosted `l3-https` CI job) — but its
   chip is greyed, because the diagram has no such option; it stays selectable and its tests run (unlike a greyed-out
   row, which `dash` refuses). The Tor + https / Chutney + https placeholders stay as greyed-out rows under .onion.
   *(The user, 2026-11-04: local https goes once a VM-reachable real route — the Cloudflare quick tunnel — has an automated L3; not
   yet: `cloudflare-trycf` has `l3_wired: []`.)*
200. **No real value of ours in this public repo — not in its files, not in its history; a value a run needs is given on the run.**
   - **Asked 2026-12-08/09**, after req 197 took the tailnet's name out of the files: *"Remove all that data from public
     record."* — the tailnet's name in older commits, and what the scan still found in the repos' history: the domain (and
     its label), the LAN addresses, a MAC address, the wifi's name, the VM test token, API tokens, recovery passwords, onion
     and public addresses.
   - **Done 2026-12-09.** The history of the four public repos (this one, the backend + app repo, the app, tor-tests) was
     rewritten with `git filter-repo` and force-pushed: every real value replaced by a stand-in (`your-domain.example`,
     documentation addresses `203.0.113.N`, a LAN address in the same /24 with another host number, `02:00:00:00:00:01`,
     `Example WiFi`, `tail-example`, `REDACTED-…`); only the commits that held a value and the commits after them changed,
     so every older commit keeps its ID. The VM test token became one made-up value everywhere, so an old commit still
     runs; the submodule and flake pins and the commit IDs named in messages and files point to the rewritten commits.
     The VirtualBox host-only addresses (the same on every computer) stayed.
   - **A value is given on the run, never a default in a file** (the explicit-commands rule): `dash`'s https transport needs
     `HTTPS_DEV_DOMAIN=theory7.<YOUR_DOMAIN>` (it stops and says so without it; `tools/ci_l3_https.py` too),
     `setup-theory7-https.sh` needs `DOMAIN=…`, `tools/retarget_device.sh` needs `PIN_IP=<TARGET_IP_ON_CABLE>`. The
     `L3 https` workflow runs only where the repo variable `L3_HTTPS` is `on`; the name is the repo SECRET
     `HTTPS_DEV_DOMAIN` (a variable would be printed in the step's env at the top of a public log — only secrets are
     masked there; the domain under it is masked by the step). The docs and the catalog show placeholders.
   - **A guard.** `.githooks/pre-push` scans every commit a push sends (its added lines and its message) with
     `selfprivacy-context/tools/scan_sensitive.py` and the local deny list, and refuses the push on a finding; on a
     computer without them it says so and lets it go. `SP_PUSH_SCAN=0 git push …` for a finding that is no real value.
     Enable once per clone: `git config core.hooksPath .githooks` (the same switch as the diagram hook).
   - **Tried 2026-12-09:** the guard on a throwaway clone and remote — a clean change goes, a change with a real LAN
     address is refused, a new branch of commits the remote has goes; the scan of every rewritten branch finds no value
     of the deny list. **NOT verified:** an `L3 https` run with the variable set, a cable install with `PIN_IP` given.
     *What stays outside git:* GitHub keeps the old commits reachable by ID (and in its pull-request refs) until its
     support purges them; forks and clones made before.
   - **Done the same night** (asked: *"Do that for me"*, of deleting the old Actions logs, cancelling the queued L3 run and setting
     `HTTPS_DEV_DOMAIN`): every Actions run from before the rewrite deleted in the four repos (426, with their 11 artifacts and 280
     Pages deployment records; the queued run on the old workflow among them); the L3 name set as the repo **secret**
     `HTTPS_DEV_DOMAIN` (a secret, not a variable: a variable is printed in a public log), with the variable `L3_HTTPS=on`.
222. **The matrix shows the recordings `./dash record` made, in the cells they are of (2026-12-16; proposed on a branch, accepted by
     the user).** The matrix reads `media/recordings/index.json` (req 219's recordings; local only — never on Pages, `IS_PAGES`) into
     `RECS`. An install recording is of the install cell of the setup its line is filed under (its `--on`, else `--wifi` → usb-0d,
     else usb-0a: dash's own rule) and, with `--reach` / `--name`, of that route's `reach.<row>` cell — the plain line of every Direct
     IPv6 / Port-forward row it plays for (`recLine`); an app recording is of the `L3.<flow>.desktop` cells of its flows, in the
     column of its server (the scenario's `with`; `recsFor`). Such a cell carries a violet 🎞 (`.climark.recmark`; a run's own screen
     recording stays the blue ⌨, req 221) — the pointer over it shows the preview GIF with the recording's title and date
     (`recMarks`); the cell's details list each one with its poster and ▶ the player (`recordings.html#rec=<id>`, `recDetails`),
     marked as a recording on a virtual server, not a run of the cell. `app.js` + `style.css`; checked with a Playwright check
     against `./dash serve`.

229. **Every push to main runs the checks that hold the installer, the setup diagram and the test matrix together — in GitHub CI.**
     (Asked 2026-12-17, tough0.md "Next" 1–3: *"Probably each should have a strict api-spec and or CI enforcement so that if either
     is updated and breaking the functionality of the other it throws an error."* — step 1 of the split's plan,
     `~/selfprivacy-private/feedback/repo_split.md`: the net under the move, before anything moves.)
   - `.github/workflows/checks.yml`, on every push to main, every pull request and by hand: `./dash setups --check` (the matrix's axes
     = the diagram's toggles; every story step's commands = what `catalog.json` gives), every `tools/test_*.py` (each loads `./dash`
     with stand-ins; the real keepassxc-cli on throwaway databases), and `checks/parity_cmds.py` in Chromium (a step's commands = the
     matrix's for that cell, per scenario). Manager is checked out next to it (the install line's headings are compared with the
     stick's installer). Until now no CI ran any of them. Nothing in it needs a secret, a server or the self-hosted runner.
   - Found by it: `tools/test_ts_api.py` §9 ran the real tool on the real clock against a stand-in token that ran out on a fixed
     date (2026-12-10) — failing since; its token now runs out a day after the test starts.
   - The pages ask for `testresults/results.jsonl` and `media/recordings/index.json`, which are not in git: CI gives empty stand-ins
     (without them Chromium never sees the page settle).

## The three repos (2026-12-17)
230. **The installer, the tests and the site, each in its own repo — held together by specs and CI, so that a change in one that
    breaks another fails before it is on main.** (Asked 2026-12-17, tough0.md "Next" 1–3: "the diagram website, the testing code
    and the installer each in a separate repo … a strict api-spec and or CI enforcement so that if either is updated and breaking
    the functionality of the other it throws an error". Layout B of the plan; the open choices decided by Claude while the user
    was away: "go with the Manager / tor-tests / dev-dashboard split … use your bests guesses".)
    - **Where.** The installer — `dash` (the install line, `app`, `apk`, `verify-box`, `find-target`, and the engine every run goes
      through), its catalog, its tools and their tests — is in selfprivacy-installer, next to the stick's image and
      the app it builds. The tests — the L1–L3 runner, the recordings, publish, the VMs, the results history, the app's flows — are
      in selfprivacy-tests. The setup diagram, the matrix and the recordings player stay here. Each moved file kept its history.
    - **One engine.** The tests' `dash` loads the installer's into its own namespace and adds its commands; it copies nothing.
    - **Specs.** `installer-spec.json` and `tests-spec.json` — the catalog and every command's flags (the tests' also the
      recordings' list) — are written by `./dash spec` and checked by `./dash spec --check`. This repo keeps a copy of each in
      `contracts/` (`lock.json`: which commits) and writes its `catalog.json` and `docs/recordings/scenarios.json` from them
      (`./dash sync`), never by hand.
    - **CI.** Each repo's CI runs its own checks, then the checks of the repos that use it, against its new commit: the installer's
      runs the tests' tests on itself and this site's story steps and matrix on its spec; the tests' runs this site's checks on its
      spec; this site's checks itself as committed and against the other two's main. On every push to main, every pull request and
      weekly. Tried on purpose before the move, each on its own: (a) the installer changes its install line in its catalog → its own
      `./dash spec --check` fails until the spec is rewritten, and then this site's check fails (the setup diagram's steps no longer
      carry the installer's command); (b) the installer renames a function the tests' runner calls, consistently in its own code →
      the tests' tests fail; (c) the tests rename an app flow's test → their `spec --check` fails, then this site's check fails (a
      story step's command is no longer the matrix's). Nothing changed → every check passes.
    - **The diagram is not a gate before a run any more** (req 183): the installer runs without it; its check runs in CI.
    - **The commands stay.** `./dash run install …` is typed in the installer's clone — since req 232 as `./selfprivacy install …`
      (selfprivacy-installer) —, `./dash serve` here, `./dash record` / `publish` / `run L3…` in the tests'. A command typed in the wrong clone says where it is now and the line to type.
    - **Requirement numbers.** One numbering for the three repos: a number is never used twice; a new one is the highest in all
      three + 1. Each requirement is in the repo whose purpose it serves (the installer's, the tests', the site's).
