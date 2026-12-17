# Test matrix — run by hand, track per commit

> Rule (enforced): **every command here is written in full with all args explicit, and the
> tooling REQUIRES them — no implicit defaults.** Omitting an arg fails fast telling you what
> to set. Reason: prove a random person on a random network/device can run these from the
> text alone; hidden defaults silently do the wrong thing and mask real bugs.

---

## How to run & see results
- Run one/many automated tests (see full commands below).
- Log a **manual** (click-through / video) result with the same args as a run — `--reach` [`--name`] `--net` only
  for an L3 flow, and `--ip --key` for a box so its deployed build is recorded:
  `./dash report L3.<flow>.desktop --status pass|fail --duration <sec> --on <SETUP> --reach <REACH> [--name <NAME>] --net <NET> --ip <BOX_LAN_IP> --key <SSH_KEY> [--error "…"]`
  `./dash report install.<SETUP> --status pass|fail --duration <sec> --on <SETUP> --ip <BOX_LAN_IP> --key <SSH_KEY> [--error "…"]`
- See what ran + output **per commit**: `./dash serve 8099` → http://localhost:8099/index.html (every setup × the tests of one Reach × Name × Scenario view, picked in its toolbar)
  and http://localhost:8099/matrix.html (per code state); or `grep <id> testresults/results.jsonl`. Each record
  carries `commit`,`dirty`,`diff_hash`,`status`,`duration_s`,`error`,`method` (setup),`reach`,`reach_name`,
  `transport`,`diagram_view`,`log_path` (full output in `testresults/logs/<run_id>.log`).
- **Storing ≠ publishing:** results stay local; push them with `./dash publish` only when you mean to. testresults is public:
  publish puts the stand-ins in for every real value, scans, and pushes only `results.jsonl` and `logs/` (req 226).
- Re-map a test→command: edit `catalog.json`. Fix a recorded row: edit its line in
  `testresults/results.jsonl` or re-`report` it.

## The axes = the setup diagram
The matrix uses the setup diagram's toggles ([`flow.html#setup-map`](flow.html#setup-map), data
`docs/diagrams/setup-map.json`): **Install × Network** → setup (`--on`, a column), **Reach × Name** → reach row
(`--reach` [`--name`], a row group), plus the transport the app speaks (`--net`). `./dash setups` lists them and
checks they still match the diagram. **Every `run` / `wrap` / `report` runs that same check first and refuses
if the matrix and the diagram have drifted apart** (no override, not even `--allow-dirty`): fix `catalog.json`
until `./dash setups --check` says `aligned`. Full tables + diagram links: [`networks.md`](networks.md).

| axis | flag | values |
|---|---|---|
| setup = Install × Network | `--on` | `cable-0a` `cable-0b` `cable-0d` `cable-0c` · `wifi-0a` `wifi-0d` · `usb-0a` `usb-0d` `usb-0c` · `vm` |
| reach = Reach (× Name) | `--reach` [`--name`] | `onion` · `tailscale` · `cloudflare --name buy\|trycf` · `ipv6 --name buy\|duckdns` · `portfwd --name buy\|duckdns` · harness: `local` |
| transport the app speaks | `--net` | `tor` (onion) · `chutney` (onion on a private test Tor, vm only) · `https` (every other reach) |
| scenario = Scenario | — (not recordable yet: `dash` takes no `--scenario`, req 187) | `first` (every run so far — a valid run is always from scratch) · `reinstall` · `restore`, told for `tailscale` / `cloudflare` / `ipv6`; the matrix shows one Reach × Name × Scenario view at a time, picked in its toolbar |
| vpn = VPN level | `--vpn` (an L3 flow over `--reach ipv6` or `portfwd` on a box; left out, `dash` derives `off|v6` from the Mullvad app on this computer and prints + records it; given, it is checked — req 191) | `off` (no VPN: on Direct IPv6 this computer needs IPv6 of its own) · `v6` (IPv6 through a VPN: Mullvad here, `mullvad tunnel set ipv6 on && mullvad connect`, and/or a tunnel on the box that lets IPv6 in) · `pf` (the box has a WireGuard tunnel to a VPN with a public IPv4 of its own) · `v6pf` (both); `portfwd` offers `off|pf|v6pf`; a run that recorded none went without; `n/a` on every other reach and on the VM |

`--reach` is required for every L3 run. Valid L3 combinations today:

| setup | `--reach` [`--name`] `--net` | |
|---|---|---|
| `vm` | `onion --net tor` · `onion --net chutney` · `local --net https` | runnable on this computer |
| `vm` | `tailscale` / `cloudflare` / `ipv6` / `portfwd` | ○ diagram views, not wired for the VM yet |
| a box (`cable-*`, `wifi-*`, `usb-*`) | `onion --net tor` · `cloudflare --name buy --net https` · `ipv6 --name buy\|duckdns --net https --vpn off\|v6\|pf\|v6pf` · `portfwd --name buy\|duckdns --net https --vpn off\|pf\|v6pf` | needs `--ip --key --token`; over `ipv6` with `off|v6` this computer needs an IPv6 way out — its own or Mullvad's — and with `pf|v6pf` the box its tunnel, or the run is refused before the app starts (req 191) |
| a box | `tailscale` · `cloudflare --name trycf` | ○ one-hostname tunnels: no automated L3 yet — `./dash app --domain <HOST> --apex`, then `./dash report … --reach tailscale --net https --ip <BOX_LAN_IP> --key <SSH_KEY>` |
| a box | `onion --net chutney` · `local --net https` | N/A (harness-only rows) |
| any | greyed out: `onion --net tor+https` · `onion --net chutney+https` | can't run — kept in the matrix for reference; no diagram view, no test (`dash` refuses them) |

## Your deployment values (fill these for YOUR rig; shown with the current pcname box)
```
FLAKE=/home/a/git/personal/selfprivacy/selfprivacy-altnet-deployer      # the deploy flake (#box)
KEY=/home/a/.ssh/pcname_ed25519                            # ssh deploy key
MAC=<TARGET_NIC_MAC>                                       # target NIC MAC
DOMAIN=<YOUR_DOMAIN>                                       # public domain (reach rows with --name buy)
# IP: for install.cable-* the direct-cable installer's address (your netboot pin); for install.wifi-* / install.usb-* the
# target's address on router R. After ANY install (reach.*, L3, report) the box is on router R:
# use its LAN IP there.
# API token: per box + secret, never written down here — read it from your KeePass (state/keepass/<host>.kdbx).
```

## Scope legend (decides sharing)
🟢 READ (no server change) · 🔵 REVERSIBLE (undoes itself) · 🟡 PERSISTENT (dirties baseline) ·
🔴 DESTRUCTIVE (data/connectivity/terminal) · ⟳ rebuild · 🔑 external (B2/DNS/provider)

## Deployment groups
D0 provisioning (the install) · D1 shared clean box (🟢, order-free) · D3 service lifecycle (fresh,⟳) ·
D4 backup lifecycle (fresh,🔑,ends🔴) · D5 system/settings (fresh) · D6 destructive/terminal (isolated)

---

## Matrix — RUNNABLE NOW on this computer (setup `vm`, no hardware)
One-time prerequisites on this computer (the runs refuse with the fix if one is missing): VirtualBox; host Tor
(`sudo apt install tor`; dash starts a user-level tor on 9050); the trusted local https name
(`bash setup-theory7-https.sh` → `/etc/hosts` entry, mkcert CA, Caddy user service); chutney cloned at `../chutney`
with its Python deps (`pip install tomli_w tomli paramiko rpyc`) for the chutney rows.

### L1 + L2 — self-contained (they start their own throwaway VM; VirtualBox must be stopped meanwhile)
```sh
./dash run L1.onion-routing
./dash run L1.api-suite                # upstream's whole API suite, as its CI runs it (req 204)
./dash run L2.backend --net tor        # matrix row .onion · app over Tor   (harness setup test-vm)
./dash run L2.backend --net https      # matrix row local https            (harness setup test-vm)
```

### D0 — a fresh VM, built from source
```sh
./dash vm-reset                        # remove every old copy of the VM
./dash run install.vm --on vm          # build the image from the committed backend flake, install it
./dash vm-up                           # restart it with stable VirtualBox settings, wait for its .onion
```

### D1 — the 7 read-only flows on that ONE fresh VM (order-free) [🟢]
```sh
./dash run L3.connect.desktop L3.login.desktop L3.services.desktop L3.providers.desktop \
           L3.nextcloud.desktop L3.users.desktop L3.menus.desktop --on vm --reach local --net https
./dash run L3.connect.desktop L3.login.desktop L3.services.desktop L3.providers.desktop \
           L3.nextcloud.desktop L3.users.desktop L3.menus.desktop --on vm --reach onion --net tor
./dash run L3.connect.desktop L3.login.desktop L3.services.desktop L3.providers.desktop \
           L3.nextcloud.desktop L3.users.desktop L3.menus.desktop --on vm --reach onion --net chutney
```

### D3 — service add/remove, each on its OWN fresh VM [🟡⟳]
```sh
./dash vm-reset && ./dash run install.vm --on vm && ./dash vm-up
./dash run L3.addremove.desktop --on vm --reach local --net https
./dash vm-reset && ./dash run install.vm --on vm && ./dash vm-up
./dash run L3.addremove.desktop --on vm --reach onion --net tor
./dash vm-reset && ./dash run install.vm --on vm && ./dash vm-up
./dash run L3.addremove.desktop --on vm --reach onion --net chutney
```

---

## Matrix — boxes (needs the target hardware)
Replace FLAKE/KEY/MAC/DOMAIN/IP with your values above; `<API_TOKEN>` is the box's token from your KeePass.

### D0 — install a fresh box. LAN cable (direct-cable netboot), one command per Network variant:
```sh
./dash run install.cable-0a --on cable-0a \
  --ip <TARGET_IP_ON_CABLE> --key /home/a/.ssh/pcname_ed25519 \
  --env NETBOOT=auto --env TRANSPORT=none \
  --env FLAKE=/home/a/git/personal/selfprivacy/selfprivacy-altnet-deployer \
  --env MAC=<TARGET_NIC_MAC> --env DOMAIN=<YOUR_DOMAIN>
# cable-0b / cable-0d / cable-0c leave the server on wifi — same command plus its wifi spec:
./dash run install.cable-0d --on cable-0d \
  --ip <TARGET_IP_ON_CABLE> --key /home/a/.ssh/pcname_ed25519 \
  --env NETBOOT=auto --env TRANSPORT=none \
  --env FLAKE=/home/a/git/personal/selfprivacy/selfprivacy-altnet-deployer \
  --env MAC=<TARGET_NIC_MAC> --env DOMAIN=<YOUR_DOMAIN> \
  --env WIFI_SSID=<SSID> --env WIFI_PSK=<PASSWORD>
```
`TRANSPORT=none` = install-only (stays on the cable). For the full install **+ live verify** use
`--env TRANSPORT=https` (public `https://api.DOMAIN`) or `--env TRANSPORT=onion` (the .onion); it prompts you to
move the box onto its final network first.

Wifi (netboot through router R) — **not runnable yet**: it needs R configured for network boot and dash has no
check for that, so its preflight always refuses (printing the router setup). The commands, for when it is wired:
```sh
./dash run install.wifi-0a --on wifi-0a \
  --ip <BOX_LAN_IP> --key /home/a/.ssh/pcname_ed25519 \
  --env NETBOOT=off --env TRANSPORT=https \
  --env FLAKE=/home/a/git/personal/selfprivacy/selfprivacy-altnet-deployer \
  --env MAC=<TARGET_NIC_MAC> --env DOMAIN=<YOUR_DOMAIN>
./dash run install.wifi-0d --on wifi-0d \
  --ip <BOX_LAN_IP> --key /home/a/.ssh/pcname_ed25519 \
  --env NETBOOT=off --env TRANSPORT=https \
  --env FLAKE=/home/a/git/personal/selfprivacy/selfprivacy-altnet-deployer \
  --env MAC=<TARGET_NIC_MAC> --env DOMAIN=<YOUR_DOMAIN> \
  --env WIFI_SSID=<SSID> --env WIFI_PSK=<PASSWORD>
```

USB stick (one chain, req 190: the installer image from the public repo, with a FRESH key for this install, written to the stick
you point at — shown with the other removable drives and confirmed by name — → you start the server from the stick and it installs
SelfPrivacy for your domain BY ITSELF, nothing is typed on the server (req 193) → the server is found on your network by that key →
stamp + verify). You give the stick's path (as opened on this computer) and your domain; everything else is derived and printed in
full before anything runs, and recorded with the run:
```sh
./dash run install --to-usb /run/media/<you>/<id> --domain <YOUR_DOMAIN>
```
And make it reachable in the same run (req 192): add the route — dash asks its secrets hidden before the stick is written (Cloudflare: ONE
API token, with which dash makes the tunnel, its six routes and names and fetches the tunnel token — req 206); the stick carries them to the server (req 193: the tunnel starts with it, and the installer wipes them off the stick),
then dash checks the route on the server it found, with this install's key (recorded as its own run):
```sh
./dash run install --to-usb /run/media/<you>/<id> --domain <YOUR_DOMAIN> --reach cloudflare --name buy
```
Its backups too, at the very end of the same run: add `--backup backblaze --keepass <FILE.kdbx>` (req 205, below) — one database per
server, e.g. `~/Documents/selfprivacy-<YOUR_DOMAIN>.kdbx` (req 210: a run for another server is refused with it; each run that writes
to it leaves a dated copy in `selfprivacy-<YOUR_DOMAIN>-runs/`).
usb-0d (the server on wifi afterwards): add `--wifi <SSID>` (checked in range; its password is asked hidden and goes onto the stick);
usb-0c (cable + another wifi): `--on usb-0c --wifi <SSID>`. Which of the server's disks the stick erases: `--disk only` (the default:
its one internal disk, shown on its screen for 30 s first) | `ask` (you type which, on this computer) | `<its serial number>` (that
disk, the same way; a name like `sda` is refused — it can be another disk at the next start). Your secrets from
your KeePass database instead of one question each: `--keepass <FILE.kdbx>` (its password is asked once; the entries *Cloudflare API
token* and *Wifi <SSID>*, the value as the entry's password). The same line with every value written out (what dash prints and
records; pass any of them to skip its question):
```sh
./dash run install.usb-0a --on usb-0a --to-usb /run/media/<you>/<id> --domain <YOUR_DOMAIN> --disk only --key <SSH_KEY> \
  --env TRANSPORT=https --env USB_DEV=/dev/sdX --env USB_CONFIRMED=/dev/sdX \
  --env ISO_FLAKE=github:selfprivacy-over-alternative-nets/Manager-Ubuntu-SelfPrivacy-over-alternative-nets?dir=backend#packages.x86_64-linux.default \
  --env FLAKE=github:selfprivacy-over-alternative-nets/Manager-Ubuntu-SelfPrivacy-over-alternative-nets?dir=backend
```

### Reach — make the installed box reachable (one route; `--on` = the setup you installed)
```sh
./dash run reach.onion            --on cable-0a --ip <BOX_LAN_IP> --key /home/a/.ssh/pcname_ed25519
./dash run reach.tailscale        --on <SETUP> --ip <BOX_LAN_IP> --key <SSH_KEY>   # your Tailscale API access token is asked, hidden, or read from KeePass; dash makes the server's join key (req 202); a USB-stick install: … --domain selfprivacy.box --reach tailscale
./dash run reach.cloudflare-buy   --on <SETUP> --ip <BOX_LAN_IP> --key <SSH_KEY> --env DOMAIN=<YOUR_DOMAIN>   # the Cloudflare API token is asked, hidden; dash keeps the tunnel the names point at (req 206)
./dash run reach.cloudflare-trycf --on cable-0a --ip <BOX_LAN_IP> --key /home/a/.ssh/pcname_ed25519
./dash run reach.ipv6-buy         --on cable-0a --ip <BOX_LAN_IP> --key /home/a/.ssh/pcname_ed25519 --env DOMAIN=<YOUR_DOMAIN>
./dash run reach.ipv6-duckdns     --on cable-0a --ip <BOX_LAN_IP> --key /home/a/.ssh/pcname_ed25519 --env DOMAIN=<NAME>.duckdns.org   # the DuckDNS token is asked, hidden, or read from KeePass (verify item 60); a USB install line puts it on the stick (req 193)
./dash run reach.portfwd-buy      --on cable-0a --ip <BOX_LAN_IP> --key /home/a/.ssh/pcname_ed25519 --env DOMAIN=<YOUR_DOMAIN>
./dash run reach.portfwd-duckdns  --on cable-0a --ip <BOX_LAN_IP> --key /home/a/.ssh/pcname_ed25519 --env DOMAIN=<NAME>.duckdns.org
```

### Backups — the server's backups to Backblaze B2 (req 205; `--on` = the setup you installed)
Once, by hand: a Backblaze account and its master application key (how-to `b2-master-key`: sign up, B2 Cloud Storage ▸ Application
Keys ▸ Generate New Master Application Key; paste its keyID and applicationKey when dash asks — once: dash saves them in the KeePass
database `--keepass` names, and makes that database if it is not there). Everything else is dash's: the bucket (found again by the domain, or made: private), a key limited to it for the
server, the server joined over SSH (every day; a first backup), the snapshot seen at Backblaze from this computer, the backups'
encryption key into KeePass as *SelfPrivacy backups <bucket>*. A new server for the same domain joins the backups that are there
(their key from KeePass) — restore them in the app.
```sh
./dash run install --to-usb /run/media/<you>/<id> --domain <YOUR_DOMAIN> --reach cloudflare --name buy --backup backblaze --keepass ~/Documents/selfprivacy-<YOUR_DOMAIN>.kdbx
./dash run backup.backblaze --on <SETUP> --ip <BOX_LAN_IP> --key <SSH_KEY> --env DOMAIN=<YOUR_DOMAIN> --keepass ~/Documents/selfprivacy-<YOUR_DOMAIN>.kdbx   # a server that is installed
```

### D1 — read-only suite on that box (order-free) [🟢]
(No `--token`: dash asks the box's API token hidden, or reads it with `--keepass <FILE.kdbx>` — a token on a command line stays in
the shell's history.)
```sh
./dash run L3.connect.desktop L3.login.desktop L3.services.desktop L3.providers.desktop \
           L3.nextcloud.desktop L3.users.desktop L3.menus.desktop \
           --on cable-0a --reach onion --net tor \
           --ip <BOX_LAN_IP> --key /home/a/.ssh/pcname_ed25519
./dash run L3.connect.desktop L3.login.desktop L3.services.desktop L3.providers.desktop \
           L3.nextcloud.desktop L3.users.desktop L3.menus.desktop \
           --on cable-0a --reach portfwd --name buy --net https \
           --ip <BOX_LAN_IP> --key /home/a/.ssh/pcname_ed25519
```
(Use the `--reach`/`--name` of the route you applied: `cloudflare --name buy`, `ipv6 --name buy|duckdns`,
`portfwd --name buy|duckdns`. Over `ipv6` and `portfwd` add the run's VPN level, `--vpn off|v6|pf|v6pf` (`portfwd`:
no `v6`): `v6` = IPv6 through a VPN — on an IPv4-only network this computer needs it: `mullvad tunnel set ipv6 on &&
mullvad connect`; `pf` / `v6pf` = the box has a WireGuard tunnel to a VPN with a public IPv4 of its own — or leave it out
and `dash` derives `off|v6` from the Mullvad app, prints what it found and records it, req 191.) Over `tailscale` / `cloudflare --name trycf` there is no automated L3 yet — drive the
app and log each flow by hand:
```sh
./dash app --domain <HOST> --apex      # asks the API token, hidden
./dash report L3.connect.desktop --status <pass|fail> --duration <seconds> \
  --on cable-0a --reach tailscale --net https --ip <BOX_LAN_IP> --key /home/a/.ssh/pcname_ed25519
```

### D3 — service add/remove, on its OWN fresh box [🟡⟳]
```sh
# (install a fresh box first, as in D0), then:
./dash run L3.addremove.desktop --on cable-0a --reach onion --net tor \
  --ip <BOX_LAN_IP> --key /home/a/.ssh/pcname_ed25519
```

| id | scope | group |
|----|-------|-------|
| L1.onion-routing | 🟢 | D1 |
| L1.api-suite | 🟢 | D1 |
| L2.backend | 🟢 | D1 |
| L3.connect/login/services/providers/nextcloud/users/menus .desktop | 🟢 | D1 |
| L3.addremove.desktop | 🟡⟳ | **D3** |
| install.\<setup\> | 🔴 (wipes the target) | D0 |
| reach.\<route\> | 🟡🔑 (tunnel/DNS on the box) | D0 (after install) |

## Matrix — PLANNED (roadmap; add catalog stubs as you implement)
**D1 (shared 🟢):** dashboard · server-details · server-logs · memory-by-service · monitoring-charts ·
storage-view · services-catalog · service-detail · open-service-ui · users-list · user-details ·
devices-list · tokens-list · dns-view · providers-view · backups-list · app-settings · about ·
developer-settings · jobs-timeline
**D2 (shared 🔵, needs teardown):** user-lifecycle(create→ssh→pw→rm-ssh→delete) · device-lifecycle(authorize→revoke-that-one⚠) · recovery-key-rotate🟡
**D3 (fresh ⟳):** service-enable🟡 · service-settings🟡 · service-disable🟡 · service-move🔴
**D4 (fresh 🔑B2):** backup-config🟡→init🟡⟳→create🟡→settings🟡→restore🔴
**D5 (fresh):** auto-upgrade🟡 · timezone🟡 · ssh-settings🟡 · update-now🟡⟳ · reboot🟡
**D6 (isolated, terminal):** extend-volume🔴 · dns-rewrite🟡🔑 · provider-token-swap🟡🔑 · logout-active-device🔴⚠ · factory-reset🔴(last)
**Reach (not automated yet):** L3 over the one-hostname tunnels (`tailscale`, `cloudflare --name trycf`) · the VM over
any public route · the android app (all flows `@todo`).

**Interference:** enable/disable/settings ↔ services-list/catalog · restore ↔ everything ·
user create/delete ↔ users-list(admin) · revoke-active ↔ your session · recovery-key/provider-token/dns ↔ later auth/conn.

---

## Adding a planned test so `./dash report` tracks it
```json
{ "id": "L3.dashboard.desktop", "name": "Dashboard", "level": "L3",
  "category": "test", "client": "desktop", "networks": ["https","tor"],
  "clean_state": "read", "deployment_group": "D1",
  "repo": "../Manager-Ubuntu-SelfPrivacy-Over-Tor/flutter-app/selfprivacy.org.app",
  "cmd": "@todo" }
```
`clean_state`/`deployment_group` are free-form notes (dash ignores them today). The matrix places it on every
setup × reach row automatically (L3 rows = catalog `reach_rows`, columns = catalog `setups`).
