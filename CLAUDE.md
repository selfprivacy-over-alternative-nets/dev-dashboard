# dev-dashboard — notes for Claude

Two things live here:

1. **The test-matrix dashboard** — `index.html`, `matrix.html`, `data/`, the `./dash` tool. `./dash serve 8099` serves it
   (and the editor) on http://localhost:8099/. Its requirements: `requirements.md` (numbered reqs).
2. **The setup-map diagram editor** — `flow.html` + `flow.js`; `docs/gen_flow_svg.py` draws the same diagrams as static
   SVGs and must mirror every change made in `flow.js`. Diagrams: `docs/diagrams/*.json`. Requirements:
   `flow_requirements.md` (FR#, in the order they were asked; a later entry can change an earlier one — see their
   *Changed since* lines).

## The story steps (setup-map: Tailscale, Direct IPv6 with DuckDNS or a bought domain, Cloudflare with a bought domain or the quick tunnel, Port-forward with DuckDNS or a bought domain — the two direct routes also at each VPN level —, .onion = Tor only from a USB stick, FR186)
They are written by scripts, run from this folder in this order (all nine, always — each one moves its own steps to the end, and a
later one conditions what an earlier one wrote):

```
python3 checks/fr124_steps_apply.py docs/diagrams/setup-map.json
python3 checks/fr139_scenarios_apply.py docs/diagrams/setup-map.json
python3 checks/fr141_ipv6_steps_apply.py docs/diagrams/setup-map.json
python3 checks/fr145_cloudflare_steps_apply.py docs/diagrams/setup-map.json
python3 checks/fr152_portfwd_steps_apply.py docs/diagrams/setup-map.json
python3 checks/fr153_vpn_steps_apply.py docs/diagrams/setup-map.json
python3 checks/fr167_backup_apply.py docs/diagrams/setup-map.json
python3 checks/req214_tor_apply.py docs/diagrams/setup-map.json
python3 checks/fr186_onion_steps_apply.py docs/diagrams/setup-map.json
```
They keep the layout of items that already exist (`checks/keep_layout.py`), so a re-run never undoes an editor change.
A link without `;step=` opens a story at its last step; `;step=all` is the whole view (FR148).
The page's right side is ONE collapsible pane (FR183, `#sidepane`; `pane_svg` in the static SVGs), read from the top (FR191): the step
controls `#stepnav` (checks press the buttons there; *▶ step by step* in a whole view), the step's text in three parts right under them —
*Explanation* (`caption`), *Commands* (`cmd`/`cmdWhen`), *Visual* (`visual`: what the moving figures show) —, and at the bottom the
warnings with the minimal legend in their top-right corner: a red info box that no line touches (`isWarn` / `is_warn`) is a card there,
never a box in the drawing. Warnings are never folded; a card beside the legend runs round its bottom-left corner — a notch, its edge an
SVG path (FR188: `edgeWarnings` / `warn_edge_path`). A warning's colour is its `cost`, as a line's (FR192: red money · orange a company
· yellow neither — Tor; none = red); the box stays `"color": "red"`, which is what makes it a warning.
A diagram opens fitted (FR190, `fit`): its outermost DRAWN points (not what moves) 2 % of the canvas's height from the top, 1 % from the
bottom, 2 % of the free width from the left and from the pane; a story is framed at its last step. It measures the shapes' own geometry
(`getBBox`, FR194) — never `getBoundingClientRect` (Firefox counts icons' and click areas' invisible room in it: the fit fell to 0.2) — and
only what is painted (no click areas, clipped parts cut, a text's box trimmed to its letters). A pan / zoom you make is kept per
browser until `./dash serve` is started again (`/api/ping` `start`); the diagram JSON holds no view (FR112's `meta.view` is dropped). A caption is the user's reviewed text (FR184,
`~/selfprivacy-private/feedback/cli_cleanup/captions_proposal*.md`): keep its words; what the figures do goes in `visual`.
The defaults are Install › USB stick on Network › wifi-only (FR187): Install reads *USB stick ▾ · VM* (LAN cable and Wifi grayed in the
stick's menu, a toggle's `menu` + an option's `grayed`), Network is a dropdown with the others grayed; a link still opens a grayed
choice. `catalog.json` lists methods / networks / setups in the toggles' order (req 187: its first entry = the diagram's default).
Step mode draws only the union of the steps' `show` lists: a box that is in no list (a warning box, the token note) never shows in a
story — put it in the first step's list (FR160). An item with `stepWith: <id>` is in a step's picture once `<id>` is, in every story,
named by no step script (FR197: your phone `myphone` comes with the friend's, its tunnel `e_myphone` with the phone). In a story step the USB stick is a plan track that moves only under a runner on its line
(FR159; the NT10 loop is the whole view's) and burns once the server is built from it — a story that does not install from it (a restore) never
draws it (FR172: the engine's rule, `stickInstalls`; no step script says so). A restore story's first step declares the backup device's vault of stamped copies (`archive`:
the box, `keep`, the stamps oldest first) and sets `texts.snap`, the new copy's stamp; the plays use `get snap from server`, `put vault in
snap`, `put snap in backupdev` (the oldest burns), `get snap from backupdev`, `take vault from snap` (FR161). The `tswarn` / `trywarn` / `tslife` texts
are set by `checks/fr184_texts_apply.py` (a one-off; `cfwarn`'s by the fr145 script, `torinfo`'s by req214's), the backup devices' size
in the JSON by hand (the scripts keep an existing item's layout).
A step done by hand at a company's website names a how-to (`"howto": "<id>"`, FR162): `docs/howto/howto.json` holds its dated versions
(login, deep link with `:account` — never an account ID —, the rows, a picture). Since FR188 the step's text shows ONLY its caption — no
how-to block, no picture; a how-to never takes the laptop's screen either: the CLI recording plays from the story's first step on (FR177),
and a view whose own recording is not made yet plays the one differing only in `tor` (on the Tor-only route, which reads Tor n/a, the Tor one: FR198). The Tailscale first-install story starts
with `tscli` (*Start the install line*): the KeePass vault slides out of the CLI and parks at the laptop's lower-left corner
(`{"put": …, "beside": …}`, engine branch), and in `tskeep` a keyring (the server's keys) rides home into it (FR177; the Cloudflare, Direct IPv6 and Port-forward first installs too — `cfkeep`, `tckeep`, `v6dkeep`, `v6bkeep`, `pfdkeep`, `pfbkeep`, FR185 / FR201: a step that then starts with the way home stays put, the engine skips a run to the box the runner already stands at); hovering the
parked vault shows what dash keeps in the database, a click opens `docs/keepass.html` — the whole list per method (FR178; keep that
page in step with `keep_in_keepass` / `ask_secrets`). A change at the
site = a NEW version (v + 1, its date, its picture `docs/howto/<id>/<id>.v<N>.<date>.gif`), never an edit of an old one. Pictures:
`tools/howto_schematic.py` (a schematic from the rows) or `tools/record_howto.py` (your own logged-in browser, secrets masked — look at
every frame before committing). `checks/howto_check.py` and `tools/howto_docs_check.py` run weekly in `.github/workflows/howto-check.yml`.
**CI on every push to main (req 229, `.github/workflows/checks.yml`):** `./dash setups --check`, every `tools/test_*.py` and
`checks/parity_cmds.py` — a test that only passes on this computer (a real server, a fixed date) fails there; keep them hermetic.
The Tailscale stories' first steps have theirs too (FR166: `ts0` → `ts-account-key`, `tsr0` → `ts-api-token`, set by the fr124 / fr139 scripts);
what a version may say for its picture beyond Cloudflare's (`tabs`, `also`, a row's `menu` / `where`, the acts `choose` / `say`) is at the top of
`tools/howto_schematic.py`.
A step's dash commands (`cmd` / `cmdWhen`, FR152) are literal strings the fr152 script (port-forward), the fr145 script (Cloudflare,
FR163, via `checks/cf_step_cmds.py`), the fr124 + fr139 scripts (Tailscale, FR164, via `checks/ts_step_cmds.py`) and the fr141 script
(Direct IPv6, verify item 50, via `checks/v6_step_cmds.py`) build from `catalog.json` the way the matrix does — never edit them by hand: change the catalog,
re-run the scripts (each one's `--check` says whether the file is current; so does `./dash setups --check`). `catalog.json` is edited by
hand. On a USB stick the install step is ONE line that also makes the
server reachable (`--reach cloudflare --name buy`, req 192); a secret a run needs (the Cloudflare API token — dash makes the tunnel, its
routes and names and fetches the tunnel token with it, `tools/cf_api.py`, req 206 —, the DuckDNS token, the wifi's password) is in the catalog
entry's `asks`: dash asks it hidden, or reads it from the user's KeePass database (`--keepass <file.kdbx>`: its password is asked once; an
ask's `keepass` is the entry's title) — never put one on a command line or in a step's command. **New or earlier, never a guess (req 228):**
a USB install line makes a NEW database — a `--keepass` that is there is refused, and so is one pasted into `choose_keepass` (dash never
writes into an earlier database and never deletes one); `--reinstall` is the opposite: the database must be there, `reinstall_check`
looks up every key the line needs before anything is asked, and nothing is asked (`REINSTALL`: `ask_secrets` / `_ask_hidden` stop
instead). The setup diagram's Reinstall steps and the matrix's Reinstall view show that line (catalog `install.usb` `reinstall_args`).
**The stick installs by itself (req 193): nothing is typed on the server.** `tools/e2e_install_usb.sh` puts the key, the domain, the disk
rule (`--disk only|ask|<serial number>` — never a name like sda: names change between starts) and the serial numbers of this computer's disks into the image (`/sp/…`), and the credentials into one block
after the image; the backend's `installer/sp-install.sh` (started by `nixos/sp-autoinstall.nix` in the live installer) erases the server's
internal disk, lays `/etc/nixos` out as on every upstream SelfPrivacy server (the backend's `server/` + `nixos/` as `altnet/` +
`userdata.json`) and installs upstream's configuration with `nixos/sp-server.nix` — Nextcloud and Kanidm from the start (req 207;
`./dash run L2.server` starts it in a VM) —, puts the
credentials on the server's disk (all of them, req 193 *Every credential on the stick*: the route's secret, the app's API token dash
made, the Tailscale join key, the backups' keys, the DuckDNS token — root-only files the server's first-start services use by
themselves; dash's steps after the install only look, nothing secret goes over SSH) and overwrites the block with a "used" mark — a used stick holds no secret and never erases a disk again.
The chain watches over SSH (`sp-install status|disks|answer|follow`), finds the installed server by the key, stamps and verifies it.
**What a run shows (req 194):** the chain colours its steps (`sp_show_init` in `tools/install_lib.sh`: on a terminal, or when dash says
`SP_COLOR=1`; never in a file — a log holds no colour codes) and reports a long step as `[sp-progress] <percent> <done> <total> <what>`
lines, which dash draws as ONE bar (`ProgressBar`; the relay is line by line, so the chain cannot redraw a line itself). The stick's
nixos-install output (2000 lines) is such a bar (`sp_stick_line`); every line of it is kept in `~/.cache/selfprivacy-usb/install-logs/`
(under dash: in the run's log, below).
So is the installer image's own build (`nix build -L`, req 208: `sp_build_line` — mksquashfs and xorriso only in
`~/.cache/selfprivacy-usb/image-logs/`, its last lines shown when the build fails); what the user must do while the stick is held open is red.
**One log per run, the short version on the screen (req 216):** an install line opens `~/.cache/selfprivacy-usb/run-logs/<start>.log`
and names it first; the tools it starts get it as `SP_RUN_LOG` (`tools/runlog.py`), the chain marks a log-only line `[sp-detail] `
(`sp_detail`), the stick's installer a detail `~ `, a heading `## `. Without a run log everything shows, as before. A test that runs
`cmd_run` points `RUN_LOGS` (`SP_RUN_LOGS_DIR`) at a folder of its own. The stick asks for itself to be taken out before it restarts
(`remove-stick`); no internet for 3 minutes → the wifi menu on the server's screen (state `wifi`). A USB install line numbers its blue headings
**n/N** (`heading_plan`, `number_heading`; the chain's and the stick's are `CHAIN_HEADS` — a new `say` in the chain or `## ` in the installer
goes there too, `test_install_args.py` says so); a wait is counted down (`sp_countdown` → `[sp-wait]` lines, drawn by `ProgressBar`). A plain
`wait` inside `$(…)` spins for ever while the chain has a background job (bash 5.3): wait for your own children by their numbers.
The checkouts' check shows a row per checkout (local · committed · GitHub: `checkout_table`); with `--keepass` an install line saves the
server's API token and onion address in that database itself — and (req 220) the install's SSH key (the pair fastened to its entry,
`KeePass.attach`) and every secret typed because the database lacked it (`TYPED_KEEPS`, saved under the ask's own `keepass` title) —
and ends by naming its folder and file (`keep_in_keepass`, `app_sections`).
**dash checks before it asks (req 195):** `checks_first` puts every entry a line will run (the install AND the `--reach` step after
it) through the checkout checks — behind / dirty / pin, worded in one place, `state_refusals` — before any question. A pin and a
checkout with the very same files correspond (`same_tree`); a server's stamp always carries the pins of the image's flake
(`stamp_json` in the chain), and one written without them is read through the flake revision it names (`stamp_pins`).
**A step against an installed server looks three ways (req 212, `box_three_checks`):** the server (its running system against the one
written at its install — changed since = the only refusal, `server-changed`), GitHub (what a new install would put on it now: Manager's
`origin/main` lock — newer = a note) and this computer (Manager's / the API's checkout against GitHub — a note). For such a step those two
checkouts are never a gate (`server_side`); the app's checkout of an L3 run is.
**A new house (req 213):** the installed server asks for a wifi on its own screen when it has had no internet for 2 minutes — the one
thing ever typed on it (Manager's `backend/nixos/sp-wifi-prompt.nix`; VM test `tools/test_wifi_prompt_vm.sh --flake <backend dir>`).
**A route over Cloudflare with your own domain is looked at first (req 196):** `cloudflare_first` runs the catalog entry's `look_first`
tool (`tools/cf_check.py --domain …`: it only reads what anyone can see — the registrar's nameservers, DNSSEC, each name's record at
Cloudflare, public resolvers, Cloudflare's edge) before any question; exit 1 (something to put right) stops the run, 2 (resolvers not
yet) and 3 (could not look) let it go on. `tools/add-cloudflare.sh` makes the same look with `--server` once the tunnel is connected
(`tools/cf_lib.sh`: the routes from the server's cloudflared) and fails at once instead of waiting ten minutes. Cloudflare's labels and
its address list are dated in `cf_check.py`: a change at the site is a change there (and in the how-to, FR162).
**The registrar by itself (req 197):** `tools/registrar_check.py --domain …` reads what a registrar has passed on where anyone can
see it — the registry's database (RDAP, where the ending's registry has one) AND every nameserver of the registry — and so tells
"not passed on by the registrar" (exit 1) from "passed on, not published everywhere yet" (exit 2): registered and active, the
nameservers (Cloudflare's, and the two of THIS domain), DNSSEC, the public resolvers. A registrar's own pages are never read (login).
`cf_check.py` takes its registrar part from it (a finding's `part`: registered · nameservers · dnssec · world, then cloudflare) and
shows two headings, *Your registrar* then *Cloudflare*, each with its own count; `tools/dns_wire.py` is the DNS code both use.
**The Tailscale route is looked at first too (req 198):** `tailscale_first` runs its `look_first` tool (`tools/ts_check.py --fresh
--net-only` on an install line: Tailscale's control server from this network; without `--net-only`, where the Tailscale app runs on this
computer logged in, also your tailnet's MagicDNS / HTTPS certificates / Funnel and a machine named `selfprivacy` left from an earlier install
— it never keeps the tailnet's name, an address or who is logged in); exit 1 stops the run, 3 lets it go on.
**Then dash sets the tailnet up through Tailscale's API (req 202):** the entry's `asks` is your **API access token**
(`TAILSCALE_API_TOKEN`, `ts_apitoken`: an auth key pasted there is refused — dash makes that itself), asked hidden or from KeePass,
`"stick": false`. `tailscale_setup` runs the entry's `api_setup` tool, `tools/ts_api.py setup [--fresh]` (the token only in its
environment): the token accepted, an admin's, valid 2 h more · MagicDNS and HTTPS certificates on · Funnel's line put into the policy
file as text (comments kept, saved only with `If-Match`; a narrower Funnel rule is never widened) · on an install a machine left from
an earlier one deleted ONLY after your yes (`SP_TS_DELETE_OLD=yes|no` without a terminal). Then `ts_api.py mint` makes the server's
one-time pre-approved key (6 h), which replaces the token in the run's env; the step after the install hands it to the server over SSH
(stdin → a root-only file → `tailscale up --auth-key=file:` → removed), and `ts_drop_minted` withdraws it when the run ends. The token
never leaves this computer. Any ✗ = nothing written. The USB line is `… --domain selfprivacy.box --reach tailscale`
(`PLACEHOLDER_DOMAIN`: the route names the server).
**The server's backups to Backblaze B2 (req 205):** `--backup backblaze` on a USB install line (last step), or `./dash run
backup.backblaze --on <SETUP> --ip … --key … --env DOMAIN=…` on an installed server. By hand only: the account and its MASTER application
key (how-to `b2-master-key`). `--keepass <FILE.kdbx>` is required with backups and made if missing (`KeePass.create`; never inside a git checkout) —
one per server (req 210), a new one named `selfprivacy_<domain, dots as _>_<date>_<yourname>.kdbx` (req 216 — a USB install line without `--keepass`
asks the folder (its path pasted; no save window), then only your tag, typed after the name's start; a new one's password 63+ characters,
asked once, again on blank; never inside a git checkout, and the pre-push hook refuses a KeePass file by name or by its first bytes; tests set `SP_KEEPASS_ASK=0`); the entry *SelfPrivacy server* names its domain and a run for another
server stops at open; after every write a run makes, a copy goes to `<name>-runs/<name>-<run start>.kdbx` next to it; the master
key is read from it (*Backblaze keyID* / *Backblaze applicationKey*) or asked hidden and saved there once Backblaze accepts it
(`b2_keep_master`, asks items `"keep": true`; `"stick": false`).
`backblaze_first` runs `tools/b2_api.py look` before any question; `backblaze_setup` runs `b2_api.py setup --domain` (the key a master
key · the bucket found by its bucket info `selfprivacy-domain`, or made: `sp-<domain>-<8 hex>`, private, hidden files deleted after 30
days · whether it holds restic's repository) then `mint` (the SERVER's key: that bucket only, list/read/write — not delete), which
replaces the master key in the env: the master key never leaves this computer. A bucket with backups needs their encryption key (KeePass
*SelfPrivacy backups <bucket>*, else `~/.config/selfprivacy/backup-keys/<bucket>.key`, else asked) → mode `attach`; else mode `new`. The
step, `tools/add_backup.py`, sends `tools/sp_backup_server.py` over SSH as `python3 -` (settings in that stream only): the API's GraphQL
`initializeRepository` (with `localSecret` to join) · daily autobackup + quotas (new only: a joined server keeps it off until you
restore, or its quotas would prune the old server's snapshots) · a first backup of `selfprivacy-api` · the key read back (`[sp-secret]`,
written 0600, never shown). Its pass test is from THIS computer with the server's key: the bucket holds a snapshot. `backblaze_after`
puts a new encryption key into KeePass (a NEW entry, never a change; `KeePass.add`) and removes the file, prunes older server keys; a key no
server took is deleted at exit (`b2_drop_minted`). The image needs `nixos/sp-backup.nix` (restic + rclone on the API's units, `/var/dkim`
— the image's API service had neither) — `image_needs`, as req 203.
**The second way in, Tor (req 209, req 214):** every server installed from a stick is also an onion service, unless the line says
`--no-tor` (only with `--to-usb`; refused with `--reach onion`). Since req 214 Tor is upstream's server configuration's own option in OUR fork
of it (`selfprivacy-over-alternative-nets/selfprivacy-nixos-config`, branch `flakes`: `tor/tor.nix`, `selfprivacy.tor.enable` = userdata.json
`"tor": {"enable"}`, which the installer writes from the stick's `/sp/tor`; the app switches it in Server ▸ Settings): the API's onion key made
on the server in `/var/lib/tor/onion/selfprivacy-api` (`/var/lib/tor/hidden_service` on a server from before req 214 — every tool reads
both), Tor hands its 443 to nginx on `127.0.0.1:7443`, Nextcloud's own onion (its `onion` setting) to `7444`; no SOCKS port. Tor off
(`--no-tor`): `sp_onion_way` returns 4 and step 10 checks that NO Tor runs. The install line's last step (step 10, `tools/onion_lib.sh` `sp_onion_way`) looks at it on the server, then through
Tor from this computer (`127.0.0.1:9050`, the app's port; a Tor is started for you when none runs); no Tor here = "NOT checked", not a
failure; exit 5 = only the second way in failed (dash still runs the route). The address shows only shortened in a run; in full only in
`[dash-app] onion=…`, which dash shows with the app's commands at the end (`./dash app|apk --domain <onion> --token …`: no `--apex`; the
phone needs Orbot) and never records. `--reach onion` on an install line (`--domain selfprivacy.box`) = Tor as the only way in.
The sixth toggle, **VPN** (FR153, FR156), is a dropdown: *No VPN*, then the four levels of what a VPN product gives the setup — *Yes · IPv6 ·
Yes · port forwarding · Yes · IPv6 + port forwarding* — as headers that are never a choice, each with its providers (provider · plan · price a
month, the side it is for, ↗ its page) indented under it; a value is a provider (`vpn=pf-ovpn`, `vpn=v6-route64`; old level links are
`aliases`). Offered in the Direct IPv6 box views (all) and the Port-forward box views (*Yes · IPv6* grayed); what a view doesn't offer is
grayed and says why on hover (`groupWhy`, else `naWhy` — FR155: every toggle's *— n/a* explains itself). The last script writes the toggle,
the VPN boxes and pipes (the server's tunnel `vpnsrv` / `e_vpn_up` / `e_vpn_run`, the friend's `mullvad` or another company's `vpnfriend`)
and each provider's steps, slotted among the other scripts' steps (its `--check` is run by `./dash setups --check` too). A view's key and
link list the toggles in their order (`…;scenario=first;vpn=off`); a state or link that leaves one out means its default
(`gen_flow_svg.full_state`, as the editor does); a `showWhen` list may hold `null` = "the toggle reads n/a here" (the VM views).
The **Backup** toggle (FR167, the seventh script) is only in the restore stories (left out of the bar elsewhere): *Backblaze* · *Own device*
(the default). It only changes how a view LOOKS (`"inKey": false`: not in a view's key, a new item's `showWhen` or the matrix link): the
chosen option's `looks` redraw the backup device (`ic-b2`, orange, *Backblaze B2 (a company)*, the vault with its dated copies in its front)
and its `says` reword the steps' titles and captions — in both renderers (`iconOf` / `colorOf` / `labelOf` / `reword`, mirrored in
`gen_flow_svg.py`). A step script that changes a restore caption's words about the backup device needs a new `says` pair: the script and
its `--check` refuse while a restore step still says *backup device* (or the *install light*) with Backblaze chosen.
Its matrix twin is per LEVEL: the `--vpn off|v6|pf|v6pf` flag of `dash` (requirements.md req 191): dash checks the Mullvad app on this computer, this computer's IPv6 way out and a WireGuard tunnel on
the box, and never records an address.

## The recordings (req 219, FR170)
`./dash record all` makes them again, for the code that is on GitHub's `main` now (`./dash record list | status | index | <id> …`;
the list: `docs/recordings/scenarios.json`). One recording = the real install line typed into a real terminal (`tools/rec_term.py`, a
pty; the answers a person types are in the scenario's plan, the hidden one never reaches the file) against a VirtualBox VM as the
server (`tools/rec_vm.sh`; the stick is a file — the chain's own `SP_STICK_FILE` / `SP_STICK_READY`), whose screen is filmed by
screenshots twice a second — a VBoxSVGA screen told 880 × 560 (FR196: 110 columns of the console's font, the terminal's, so both show
letters of one size; VMSVGA cannot go below 1280 × 800; the video pads, never scales, a console picture) — and `guard_net` keeps
vboxnet0 VirtualBox's while it runs (NetworkManager once put a device-less wired profile on it mid-install); then the app (`kind: app`): the real debug build driven by `flutter/<flow>_flow_test.dart` on an Xvfb
screen, against that same server (`tools/rec_forward.py` names the made-up domain for the app only — no hosts file, no namespace). `tools/rec_render.py` makes the videos, the small previews and the posters into
`media/recordings/<id>/` — **never in git** (`media/` is ignored): a recording is of this computer's run. The site shows them in
`recordings.html` and on the screens of the setup diagram — the two laptops the install line and the server's screen, your phone
(`myphone`) the app (FR197) — (`rec_flow.js`; which view shows which recording is the scenario's `show.when`, on which box's screen its
`show.screens`: picked per box), a click opens the player (`rec_player.js`: both videos side by side, on one clock).
- **Made up, and only this:** the domain (`example.org`), the stick (lsblk's `-J` overview, a shim on the recorded terminal's PATH),
  the home folder the line runs in (`~/.cache/sp-rec/home`, new for every recording), the server (a VM with one fixed MAC and one
  fixed address on VirtualBox's host-only network). Nothing printed is written by the recorder; nothing is cut or re-timed (the app's
  video leaves out the minutes between two flows, and says so). A terminal's recording is text: `record.py` looks through it with
  `scan_sensitive.py` and the private map, and says what it found.
- **Never record the real install**, a real domain, a real account. A route that needs a company's account (Cloudflare, Tailscale)
  has no recording until it can run against something made up.
- **Memory:** the VM runs in a systemd scope of its own (its memory + 3 GB), the terminal and the app's build in theirs; one VM at
  a time (`rec_vm.sh` refuses while another VirtualBox VM or a KVM guest runs; `record.py` first waits up to an hour for a KVM
  guest — another chat's NixOS VM test — to end: `wait_kvm`, `SP_REC_KVM_WAIT_MIN`; and holds `~/.cache/sp-vm.lock` (flock) from
  before the stick's image is built until its server is removed: a VM test run as `flock ~/.cache/sp-vm.lock <test>` never starts in between). Run it as a unit, so a VS Code reload does not end it:
  `systemd-run --user --unit sp-rec --working-directory="$PWD" ./dash record all`.
- **The app's flows when filmed:** every `flutter/*_flow_test.dart` waits `SHOT_HOLD_MS` on each screen it calls `shot` for (the
  recorder sets 1500; dash's L3 runs do not set it). A flow for a recording must hold on the server the stick installs — no user
  yet, monitoring on (long pages: scroll to what is checked) — not only on the test VM. The flows' taps move no mouse on the filmed
  screen, so with `SP_REC_POINTER=1` (the recorder sets it) each flow prints its pointer events (`@@pointer <time> <kind> <x> <y>`, a
  global pointer route set up in its `main`) and `rec_render.py parts --pointer` draws the pointer from them — a white arrow in a yellow
  ring that glides there and flashes at each click (FR198; a new flow file needs the same route). A Tor recording needs a Tor
  listening on 127.0.0.1:9050 while `./dash record` runs (`tor_here` looks only there; this computer's own Tor is masked).
- A new recording: an entry in `scenarios.json` (`line`, `answers` for questions only that line asks, `show`), then
  `python3 tools/test_recordings.py` (the scenarios are checked against the diagram's toggles) and `./dash record <id>`.
- **The ten recordings (req 219, 2026-12-16; req 227):** `usb-https` / `usb-tor` (the plain line, `--no-tor` or not: the Direct IPv6 and
  Port-forward routes' line; the Tailscale and Cloudflare-with-a-bought-domain views play `usb-https` as a stand-in — their own lines
  need an account), `usb-onion` (`--reach onion`), `usb-trycf-https` / `usb-trycf-tor` (`--reach cloudflare --name trycf`: no account, no
  domain), and the app on each (`app-https`, `app-tor`, `app-trycf`, `app-trycf-tor`, `app-onion`). The server's ways in come from its
  line (`tor_ways`: `only` = `--reach onion`, `off` = `--no-tor`, else `both`); an app is built for the server's NAME — the name the line
  named at its end (`app_address`: the quick tunnel's, `--apex`) or the made-up example.org through the forwarder — and for the onion
  address only where Tor is the one way in (`app_target`: a line without a route ends with the app over Tor, but the phone must show the
  name — verify item 30). The quick tunnel's name is asked at its own nameservers (`wait_name`, `tools/dns_wire.py`; at this computer's resolver
  where those cannot be asked — a VPN's DNS only: `name_look`) and given to the app through the forwarder (`no_proxy` keeps `.onion` out of it). Every app recording has the `tor` flow second
  (`flutter/tor_flow_test.dart`, `TOR_WAYS` from the recorder): the globe top right, Tor chosen and back, Server ▸ Settings ▸ Onion
  service — the one switch it touches is answered Cancel; with `both` it needs Tor here (`app_over_tor`). `needs: ["tor"]` recordings are left out while Tor does not get into the Tor network here (it stays at "Bootstrapped 5%"
  on this network at times — `tor_here()` looks before each `./dash record`).
- **Every `./dash run` records its own screen (req 221):** `TermCast` in dash writes an asciicast of what the run showed, `rec_render.py
  term` draws it, and the record's `artifacts` carry `cli_cast` / `cli_gif` / `cli_mp4` / `cli_poster` (`testresults/media/<run id>.cli*`,
  local only); the matrix's run chip shows ⌨ (hover: the preview — FR193: the cast drawn as text by `cast_view.js`, sharp, as the diagram's
  "Your computer" screen does; the cell's details: the video and the text). `SP_CLI_CAST=0` turns it
  off (a test that runs `run_entry` many times).
- **Every `./dash run` caps its test's memory (req 223):** `capped` runs the test's command in a systemd scope with `MemoryMax=$SP_RUN_MEMMAX`
  (default 4G, no swap; `0` = off, no systemd-run = as before) — a runaway build dies in its scope, the desktop stays up.

## Checks (`checks/`)
Run from this folder with `./dash serve 8099` running; they never press Save.
`parity_steps.py`, `parity_cmds.py`, `ui_steps.py`, `ui_controls.py`, `ui_scenarios.py`, `ui_vpn.py`, `ui_na_help.py`, `parity_lines.py`, `parity_phonebook.py`,
`overlap_scan.py`, `smoke_all_views.py` (more than 20 minutes), `ui_howto.py` (FR188: a by-hand step shows only its caption), `ui_fit.py` (FR190/FR194: the fit
measured in the screenshot's pixels, in Chromium AND Firefox — nixpkgs' firefox + geckodriver; your own view per dash start), `ui_cast_view.py` (FR193/FR195: the CLI's hover preview as text, the server's screen as its video — the terminal, every local recording, both popups), `ui_backup.py`, `ui_install_menu.py` (FR187), `ui_recordings.py` (FR170: the recordings on the diagram's screens and the player, with videos it makes itself; FR171: the halves; FR188: no how-to in the caption; FR177: the CLI from the first step, the parked vault, the tor stand-in; FR178: the vault's table and page) (each `python3 checks/<name>.py`), plus `./dash setups --check` and, without the
server, `python3 checks/howto_check.py --manifest docs/howto/howto.json --diagram docs/diagrams/setup-map.json`, `python3 tools/test_record_howto.py` and
`python3 checks/fr172_stick_burns.py` (FR172: in every USB story the stick burns once, when the server is built from it; restores never draw it). Pictures: `checks/frames_view.py`,
`checks/shot.sh <out-dir> <name> '<state json>'`. The `fr*_apply.py` / `req*_apply.py` scripts write an FR's steps and texts into the JSON
(re-run in order); the one-off ones whose edits were long in the JSON were deleted 2026-12-17.
The recorder's own parts (req 219), without a VM, the app or the internet: `python3 tools/test_recordings.py` (the terminal recorder — a
hidden answer is nowhere in the file —, the three renderers, the made-up stick, the index, which server stays on for the app's recording,
the scenarios against the diagram) and `python3 tools/test_range_http.py` (`./dash serve` answers a video's Range requests: without them a
browser cannot move in a video).
Without a stick or a box (req 190): `python3 tools/test_install_args.py ./dash` (the install flags: `--to-usb`, `--domain`, `--wifi`,
the drive overview + confirm, the fresh key, the full command; req 192: the asked token — req 206: the API token —, `--reach` on an install),
`python3 tools/test_cf_api.py ./dash` (req 206: the Cloudflare clicks against a stand-in Cloudflare API; req 211: the token form's link, filled in),
`python3 tools/test_verify_lan.py` (the USB install's verify on your home network, against a stand-in HTTPS server; req 218: also the app's Resource usage — the server's monitoring) and `bash tools/test_install_lib.sh <installer.iso>` (the image
re-mastered with the key, the read-back verify, discovery by key, the pins from git). The installer's key module lives in the
backend repo: `Manager-Ubuntu-SelfPrivacy-Over-Tor/backend/nixos/sp-install-key.nix`.
The self-installing stick (req 193): `bash tools/test_sp_install.sh [<installer.iso>]` (no stick, no server, no root: the block after the
image written here and read by the backend's `sp-install.sh`, a used stick, which disks are offered — fake lsblk —, the answer, the status)
and, for real, `bash tools/test_usb_vm.sh --firmware bios|efi --iso <installer.iso> --hostonly <vboxnetN> --flake <backend dir> [--token]
[--two-disks] [--nvme] [--used-disk] [--left-over-id]` (a VirtualBox VM as the server, a complete run of the real chain for example.org; 20 to 50 minutes;
`--nvme --used-disk` = an NVMe disk that holds an earlier install, where the kernel numbers the new partitions' devices in any order — the
installer takes a partition by its NUMBER, never by its place in lsblk's list; `--left-over-id` = the live system's list of IDs still names
the file system that was on the EFI partition before — the installer names `/` and `/boot` by the ID it reads ON the partition (`blkid -p`),
never lets `nixos-generate-config` name a file system, and checks the installed system's own fstab against the disk before it restarts). A change in the backend
reaches a real stick only once it is on the public repo's `main` (the image is built from `github:…?dir=backend`); the chain refuses an
image without the self-installer before anything is erased.
The same installer over the network (req 231: `./dash run install --over-cable <port>` / `--over-wifi <port>`, the chain's
`INSTALL_VIA=cable|router` + `NETBOOT_PORT`; `run install.cable-…` without the line is refused, naming it): the backend's
`packages.netboot` (`nixos/sp-netboot.nix`: the key on the kernel command line, `sp.key=`), served for ONE install by
`tools/netboot_serve.py` (root, started with sudo by `tools/netboot_lib.sh`: `--mode cable` = DHCP, DNS and NAT on a port that is not
the way to the internet; `--mode router` = proxy DHCP next to your router; the first computer that loads the installer whole is the
one, every later one is sent to its own disk; everything it set is put back when it stops). Without root: `python3
tools/test_netboot_serve.py`; for real, in NixOS VMs (KVM; it takes `~/.cache/sp-vm.lock` and waits for VirtualBox to be idle): `bash
tools/test_netboot_vm.sh --flake <backend dir>` — your computer, a router, the internet; a UEFI server with its firmware's own network
boot on the cable, a BIOS one next to the router; the installer found by its key only, nothing left behind; and the chain
itself over a cable up to the installer's disk question (its /sp and credentials handed over, the boot server stopped by TERM).
The look at Cloudflare and the registrar (req 196), without the internet, a domain or a server: `python3 tools/test_cf_check.py ./dash`
and `bash tools/test_cf_reach.sh`; for real it only reads: `python3 tools/cf_check.py --domain <YOUR_DOMAIN>`.
The look at the registrar alone (req 197), without the internet, a domain or a registrar: `python3 tools/test_registrar_check.py`;
for real it only reads: `python3 tools/registrar_check.py --domain <YOUR_DOMAIN>`. A test of either look must hand `gather` a pretend
`rdap` (the registry's database): without one it asks the real registry.
The look at Tailscale and the Tailscale route (req 198), without the internet, a tailnet, the Tailscale app or a server: `python3
tools/test_ts_check.py ./dash` and `bash tools/test_ts_reach.sh` (the real `add-cloudflare.sh --method tailscale` against a stand-in
server); for real it only looks: `python3 tools/ts_check.py --fresh`. Tailscale is a service of the installed system (req 203: the backend's
`nixos/sp-tailscale.nix`, `selfprivacy-tailscaled`, switched on by `/etc/selfprivacy/tailscale` — never a unit in `/run`, which every start
empties); that it starts with the server, in a NixOS VM: `bash tools/test_ts_reboot_vm.sh --flake <backend dir>` (KVM, a few minutes). Tailscale's API (req 202), without the internet or a tailnet:
`python3 tools/test_ts_api.py ./dash` (a stand-in API; also dash's own `tailscale_setup`). Every key and token in a test is made up, and put together from two halves so that the scan below stays quiet.
The second way in, Tor (req 209, req 214): `bash tools/test_onion_reach.sh` (the library and the onion route against a stand-in server, Tor
network and Tor here — Tor off too; no internet). The module itself is tested where it lives, in the fork: `nix build
.#checks.x86_64-linux.tor` (its onions, web servers, certificates and their renewal, a restart, a power cut, Tor not starting — the first
way in still answers) and `.#checks.x86_64-linux.first-boot-tor` (a whole server: the API and Nextcloud at their onions); the real server
both ways in Manager's `checks.server` / `checks.server-no-tor`. Through the real Tor network: `tools/test_usb_vm.sh` (its step 10, and
after the power cycle; `--no-tor`: no Tor on the server). On a server it kept (`--keep`): the app's switch, server side, `bash tools/test_tor_switch_server.sh --ip <ip> --key <key>` (off and on again through the API and a rebuild, after the server's nightly clean-up, with nothing done to the server by hand — req 215: its flake.lock must pin every input, the monitoring module the API's first start would add too, and the rebuilds fetch the configuration from GitHub, so a commit the server's lock names must be pushed first), and the app itself, `bash tools/test_app_tor_route.sh --ip <ip> --key <key> --app <app checkout> --phase choose|tor-only --out <dir>` (headless; on a network that keeps Tor out, `--tor-standin <port>`: NOT the Tor network). The diagram's Tor toggle: `python3 checks/ui_tor.py` (port 8099).
The app's Linux build dir, shared by `./dash app` (the system Flutter) and the L3 run (the app flake's `.#linux` shell), is started clean when the other one configured it (req 199, req 180): `python3 tools/test_linux_build_dir.py ./dash`.
The app's two commands at the end of a run that made a server reachable (`./dash app`, then `./dash apk` — the phone's .apk; req 201), without a server, Flutter, Nix or a phone: `python3 tools/test_app_at_end.py ./dash` (the step's side: `bash tools/test_ts_reach.sh`, section 4).
**An install line's screen from step 8 on (req 217):** each check short (`Verify …`, `✓ Pass`), its details in the run's log; the route is the line's step 11 on (`run_entry(step=…)`, `SP_STEP`; `add-cloudflare.sh`'s `say_quiet`/`detail` in brief mode); the end is *Commands for this server* — the token read ONCE into `TOKEN`, typed back for verification, the commands with `"$TOKEN"`, the integration test — and *Second way in: Tor*. `./dash app` builds (`flutter build linux --debug`), says where, then starts it; `./dash app`/`apk`/`run --token` check the token first. Tests: `python3 tools/test_short_end.py ./dash`, `test_app_at_end.py` §7, `test_verify_lan.py`, `bash tools/test_ts_reach.sh` §5, `test_cf_reach.sh`, `test_onion_reach.sh`.
Without a box, a VPN account or IPv6 (req 191): `python3 tools/test_vpn_gate.py ./dash` (where `--vpn` is taken, the Mullvad app's
answers, the IPv6 way out, the box's tunnel, every decision of the level check, no address in the record).
The API itself (req 204), without a box or the network, in throwaway VMs (KVM; VirtualBox stopped): `./dash run L1.onion-routing`
(our onion URL routing, seconds) and `./dash run L1.api-suite` (upstream SelfPrivacy's whole CI for the API — 1000+ Python tests,
black, i18n, the PAM module, Bandit — about 10 minutes; Nix keeps a passed run, so the same API commit again takes seconds).
The backups to Backblaze (req 205), without an account, a server or the internet: `python3 tools/test_backup.py ./dash` (a stand-in for
B2's API, `tools/b2_standin.py`; dash's own `backblaze_setup` / `backblaze_after`, `add_backup.py` against a pretend server, the real
keepassxc-cli on a throwaway database); the whole chain in NixOS VMs — the real API, restic and rclone against the stand-in, a first
server's backups, a second server joining them with the key (a wrong key refused), a restore: `bash tools/test_backup_vm.sh --flake
<backend dir>` (KVM, about 10 minutes). For real it only looks: `python3 tools/b2_api.py look`.

## Rules
- After editing `docs/diagrams/*.json` directly, ask the user to reload the editor tab before they save — a stale tab
  overwrites the JSON.
- Never stage a `docs/diagrams/*.svg` by hand: with `core.hooksPath` = `.githooks` the pre-commit hook draws each diagram from
  the STAGED JSON and stages its picture (FR21; `bash tools/test_diagram_hook.sh`), and CI's `diagrams.yml` does the same for a
  push made without it. A staged `docs/*.py` other than `gen_flow_svg.py` runs only that generator.
- Keep `flow.js` and `docs/gen_flow_svg.py` in sync; run the checks and look at screenshots before saying it works.
- No secrets and no real domains in diagrams. This repo is **public**: never commit IP addresses, onion addresses,
  tokens, passwords or your domain — check with
  `python3 ../selfprivacy-context/tools/scan_sensitive.py --deny /home/a/selfprivacy-private/redaction-map.txt <files>`.
  Its history was rewritten on 2026-12-09 to take such values out (req 200): a value a run needs (`HTTPS_DEV_DOMAIN`,
  `DOMAIN`, `PIN_IP`, `--domain`) is given on the run, never a default in a file. `git config core.hooksPath .githooks`
  also turns on the pre-push guard, which refuses a push whose commits hold a value of the deny list.
- `testresults/` (its own repo) is public too: only `./dash publish` pushes it (req 226) — `results.jsonl` and `logs/` only, each file
  rewritten in place with req 200's stand-ins (`publish_redact`), then scanned (`publish_findings`): a finding, a running `dash run`, no
  scanner / deny list = nothing committed. `media/` never leaves this computer. Test: `python3 tools/test_publish.py ./dash`.
- Several Claude chats may work in this checkout at once; commit and push only when asked.

The work's wider context —
handovers, decisions, Claude's memory — is in the private repo `selfprivacy-context`, cloned next to this one.
