"""FR153 / FR156 — "use a VPN": the sixth toggle, VPN — a dropdown (FR156): No VPN, then three groups — Yes · IPv6 · Yes · port forwarding ·
Yes · IPv6 + port forwarding — whose items are the PROVIDERS that give it, each with its plan and price per month (a group itself can't be
picked). Each provider is drawn in the role it plays:
  friend   (Yes · IPv6, on your friend's phone: Mullvad, IVPN, AirVPN, OVPN, Proton VPN) — an IPv6 exit: the IPv4-only friend's request goes to
           the VPN over IPv4 and on over IPv6, through the opening in your fire wall (Mullvad's mole does it for Mullvad);
  server6  (Yes · IPv6, on your server: ROUTE64) — a tunnel that lets IPv6 IN: no fire wall to open, behind CGNAT too; IPv4-only friends
           still can't get in;
  pf       (Yes · port forwarding: OVPN's Public IPv4 add-on, NordVPN's Dedicated Server, GetAStatic Pro) — a public IPv4 of the server's own
           through a tunnel, inbound TCP 443 itself: no router port-forward; on Direct IPv6 the IPv4 way in for the IPv4-only friend;
  v6pf     (Yes · IPv6 + port forwarding: Hoppy, GetPublicIP; or your own small server at netcup, DigitalOcean or Linode, FR157) — both from
           one tunnel: every friend gets in, nothing on the router.
The dropdown shows every group everywhere it appears; a group that adds nothing in the view is grayed, and hovering it (or its providers)
says why: on Port-forward "IPv6" adds nothing; on Tailscale, Cloudflare and .onion no level adds anything; the VM views don't draw it.
Run from dev-dashboard AFTER fr124, fr139, fr141, fr145 and fr152 (it orders its own steps among theirs):
    python3 checks/fr153_vpn_steps_apply.py docs/diagrams/setup-map.json
    python3 checks/fr153_vpn_steps_apply.py --check docs/diagrams/setup-map.json   # writes nothing; exit 1 when the file is not what this script writes
Re-runnable: it replaces what it wrote before (the toggle `vpn`, the boxes `mullvad`, `vpnfriend`, `vpnsrv`, the pipes `e_vpn_*` / `e_vpnf_*`,
every step whose id starts with "vp", and the conditions it puts on the other stories' steps) and keeps the layout you gave its items."""
import copy, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); from keep_layout import put, same_story   # an editor change to an item survives a re-run

BOXV = ["cable", "wifi", "usb"]            # the views with a router: the IPv4 way and the second phone are drawn there only (FR149)
OFF = "off"
# The providers — as their own pages said on 2026-11-12 (FR153 lists the pages). label = the dropdown's line (provider · plan · price per
# month); help = the hover text; box = the label of its box in the picture; acct = the account step's caption.
P = [
    dict(id="v6-mullvad", group="v6", role="friend", name="Mullvad", label="Mullvad · one plan · €5/mo", href="https://mullvad.net/en/pricing",
         help="Mullvad: one plan, €5 a month (VAT included), up to 5 devices — you can lend a friend one. \"In-tunnel IPv6\" is on by default on Android; "
              "switch it on on Windows / Linux; a Mac gets no IPv6 from it unless its own network has IPv6.",
         token="Mullvad account number",
         note="The account is just a number (no e-mail address), costs €5 a month and may be on 5 devices — you could lend a friend one of yours. "
              "IPv6 inside the tunnel must be on (\"In-tunnel IPv6\"): an Android phone has it on, on Windows and Linux your friend switches it on in "
              "the app; it does not work on a Mac."),
    dict(id="v6-ivpn", group="v6", role="friend", name="IVPN", label="IVPN · Standard · $6/mo", href="https://www.ivpn.net/en/pricing/",
         help="IVPN Standard: $6 a month ($60 a year), 5 devices; IPv6 comes with its WireGuard connections. Its terms don't allow sharing an account.",
         token="IVPN account ID", box="IVPN\n(a company)",
         note="IVPN Standard costs $6 a month and covers 5 devices (its terms don't allow sharing the account); IPv6 comes with its WireGuard connections."),
    dict(id="v6-airvpn", group="v6", role="friend", name="AirVPN", label="AirVPN · 1 month · €7/mo", href="https://airvpn.org/plans/",
         help="AirVPN: €7 a month, or €49 a year (€4.08/mo); 5 connections at once; its servers carry IPv6 inside the tunnel.",
         token="AirVPN account", box="AirVPN\n(a company)",
         note="AirVPN costs €7 a month (€49 a year) for 5 connections at once; its servers carry IPv6 inside the tunnel."),
    dict(id="v6-ovpn", group="v6", role="friend", name="OVPN", label="OVPN · 36 months · €4.22/mo", href="https://www.ovpn.com/en/pricing",
         help="OVPN: €4.22 a month on 36 months (€4.99 on 12, €12 month to month), 4 to 7 devices; every connection gets a public IPv6 address.",
         token="OVPN account", box="OVPN\n(a company)",
         note="OVPN costs from €4.22 a month (36 months; €12 month to month) for 4 to 7 devices; every connection gets a public IPv6 address."),
    dict(id="v6-proton", group="v6", role="friend", name="Proton VPN", label="Proton VPN · Plus · $9.99/mo", href="https://protonvpn.com/pricing",
         help="Proton VPN Plus: $9.99 a month (less per month yearly), 10 devices; IPv6 only in its Windows (switch it on), Linux and Android apps "
              "and its browser extension — not on a Mac or an iPhone.",
         token="Proton account", box="Proton VPN\n(a company)",
         note="Proton VPN Plus costs $9.99 a month for 10 devices; IPv6 works in its Windows (switch it on), Linux and Android apps — not on a Mac or an iPhone."),
    dict(id="v6-route64", group="v6", role="server6", name="ROUTE64", label="ROUTE64 · IPv6 tunnel · free", href="https://route64.org/",
         help="ROUTE64: free, non-profit, best effort (no guarantees): a routed IPv6 /56 over WireGuard to your server, behind CGNAT too. "
              "Friends on IPv6 come in through it; IPv4-only friends still can't.",
         box="ROUTE64 · IPv6 tunnel\n(volunteers, free)",
         acct="You make an account at ROUTE64 — free, run by volunteers on a best-effort basis (no guarantees) — and set up a tunnelbroker tunnel: a routed "
              "IPv6 /56 over WireGuard, which works behind CGNAT too. You download its WireGuard config: a secret, keep it in KeePass. (A home that "
              "already has IPv6 doesn't need this: the server goes direct.)"),
    dict(id="pf-ovpn", group="pf", role="pf", name="OVPN", label="OVPN · Public IPv4 add-on · €4/mo + plan from €4.22/mo",
         href="https://www.ovpn.com/en/features/public-ipv4",
         help="OVPN Public IPv4 add-on: €4 a month on top of a plan (from €4.22): a static IPv4 only you use, all ports open, one device at a time. "
              "Its terms say personal, non-commercial use — ask them about serving friends.",
         box="OVPN · Public IPv4\n(a company)",
         acct="You take an OVPN plan (from €4.22 a month) with its Public IPv4 add-on (€4 a month): a static IPv4 only you use, all ports open, one "
              "device at a time. You download its WireGuard config: a secret, keep it in KeePass. The address is yours for as long as you pay. "
              "(Its terms say personal, non-commercial use — ask them about serving friends.)"),
    dict(id="pf-nordvpn", group="pf", role="pf", name="NordVPN", label="NordVPN · Dedicated Server add-on · ≈$12/mo + plan",
         href="https://support.nordvpn.com/hc/en-us/articles/46022896056593",
         help="NordVPN Dedicated Server add-on: about $12 a month on top of a plan (from its June 2026 launch notice; its site blocks automated reading): "
              "your own server and static IPv4, up to 20 port rules you pick — 443 isn't on its reserved list, but no page confirms it. No IPv6.",
         box="NordVPN · Dedicated Server\n(a company)",
         acct="You take a NordVPN plan with its Dedicated Server add-on (about $12 a month on top): your own server with a static IPv4, and up to 20 port "
              "rules you set — 443 to your server (it isn't on NordVPN's reserved list, but no page confirms it). You connect with NordVPN's own app "
              "(NordLynx); keep the account in KeePass."),
    dict(id="pf-getastatic", group="pf", role="pf", name="GetAStatic", label="GetAStatic · Pro · $6/mo", href="https://getastatic.com/#pricing",
         help="GetAStatic Pro: $6 a month: a static IPv4 over WireGuard, unlimited open ports, 5 devices per IP; Kansas City, San Jose, Amsterdam, "
              "Singapore. No IPv6.",
         box="GetAStatic · static IP\n(a company)",
         acct="You take GetAStatic's Pro plan ($6 a month): a static IPv4 over WireGuard with unlimited open ports (Kansas City, San Jose, Amsterdam or "
              "Singapore). You download its WireGuard config: a secret, keep it in KeePass. The address is yours for as long as you pay."),
    dict(id="v6pf-hoppy", group="v6pf", role="v6pf", name="Hoppy", label="Hoppy · Standard · $8/mo", href="https://hoppy.network/pricing/",
         help="Hoppy Standard: $8 a month (1 TB; Plus $16, 3 TB): a static IPv4 and an IPv6 /56 over WireGuard, no ports blocked.",
         box="Hoppy · IPv4 + IPv6\n(a company)",
         acct="You take Hoppy's Standard plan ($8 a month, 1 TB; Plus $16, 3 TB): a static IPv4 and an IPv6 /56 over WireGuard, no ports blocked. You "
              "download its WireGuard config: a secret, keep it in KeePass. The addresses are yours for as long as you pay."),
    dict(id="v6pf-getpublicip", group="v6pf", role="v6pf", name="GetPublicIP", label="GetPublicIP · per IP · $8.99/mo",
         href="https://getpublicip.com/cgnat-public-ip",
         help="GetPublicIP: $8.99 a month per IP: a public IPv4 and IPv6 over WireGuard, all ports and protocols, 32 locations.",
         box="GetPublicIP · IPv4 + IPv6\n(a company)",
         acct="You take GetPublicIP ($8.99 a month per IP): a public IPv4 and IPv6 over WireGuard, all ports, 32 locations. You download its config "
              "(or its agent): a secret, keep it in KeePass. The addresses are yours for as long as you pay."),
    # FR157: a small server you rent and run yourself does the same job: WireGuard to your server, TCP 443 on its IPv4 and IPv6 forwarded down
    # the tunnel (as the providers' own pages said on 2026-12-02; FR157 lists the pages and the ones left out)
    dict(id="v6pf-netcup", group="v6pf", role="v6pf", name="netcup", label="netcup · VPS pico, 12 months · €2.21/mo",
         href="https://www.netcup.com/en/server/vps/vps-pico-g11.5s-iv-12m-nue",
         help="Your own small server at netcup (VPS pico G11.5s): €2.21 a month incl. VAT, paid for 12 months at once, in Nuremberg, one per customer; "
              "a public IPv4 and an IPv6 /64, no traffic cap (slowed to 100 Mbit/s when a day's average is above that). You set it up yourself, once: "
              "WireGuard to your server and port 443 forwarded on both addresses — and you keep it updated.",
         box="netcup · your own VPS\n(you run it)",
         acct="You rent netcup's VPS pico (€2.21 a month incl. VAT, paid for 12 months; a public IPv4 and an IPv6 /64) and set it up yourself, once: "
              "WireGuard, and TCP 443 on both its addresses forwarded down the tunnel to your server. The tunnel's config for your server is a secret: "
              "keep it in KeePass. The addresses stay as long as you keep that server — and its updates are yours to do."),
    dict(id="v6pf-digitalocean", group="v6pf", role="v6pf", name="DigitalOcean", label="DigitalOcean · Basic Droplet 512 MiB · $4/mo",
         href="https://www.digitalocean.com/pricing/droplets",
         help="Your own small server at DigitalOcean (Basic Droplet, 512 MiB): $4 a month (plus tax in some countries), billed by the second, no term; "
              "a public IPv4 and 16 IPv6 addresses, 500 GiB out a month ($0.01 per GiB more). You set it up yourself, once: WireGuard to your server "
              "and port 443 forwarded on both addresses — and you keep it updated.",
         box="DigitalOcean · your own VPS\n(you run it)",
         acct="You rent DigitalOcean's Basic Droplet ($4 a month, no term; a public IPv4 and 16 IPv6 addresses) and set it up yourself, once: WireGuard, "
              "and TCP 443 on both its addresses forwarded down the tunnel to your server. The tunnel's config for your server is a secret: keep it in "
              "KeePass. The addresses stay as long as you keep that server — and its updates are yours to do."),
    dict(id="v6pf-linode", group="v6pf", role="v6pf", name="Linode", label="Linode (Akamai) · Nanode 1 GB · $5/mo",
         href="https://www.akamai.com/cloud/pricing/cpu",
         help="Your own small server at Akamai's Linode (Nanode 1 GB): $5 a month, no term; a public IPv4 and an IPv6 address, plus a routed IPv6 /64 "
              "or /56 you can add yourself — so your server can have IPv6 addresses of its own; 1 TB out a month ($0.005 per GB more). You set it up "
              "yourself, once: WireGuard to your server, port 443 forwarded on IPv4, the IPv6 block passed on — and you keep it updated.",
         box="Linode · your own VPS\n(you run it)",
         acct="You rent Akamai's Linode Nanode ($5 a month, no term; a public IPv4, and a routed IPv6 block you add in its Cloud Manager) and set it up "
              "yourself, once: WireGuard, TCP 443 on its IPv4 forwarded down the tunnel, and IPv6 addresses from the block given to your server. The "
              "tunnel's config for your server is a secret: keep it in KeePass. The addresses stay as long as you keep that server — and its updates "
              "are yours to do."),
]
BY = {p["id"]: p for p in P}
ROLE = lambda r: [p["id"] for p in P if p["role"] == r]
F, S6, PFV, BV = ROLE("friend"), ROLE("server6"), ROLE("pf"), ROLE("v6pf")
FO = [x for x in F if x != "v6-mullvad"]   # the friend's VPN that isn't Mullvad: its own box, no mole
ALLV = [OFF] + [p["id"] for p in P]
WITH = S6 + PFV + BV                        # the server's side has a tunnel
SRV4 = PFV + BV                             # …that brings a public IPv4 in
NONE = [None, OFF]                          # "no VPN, or no VPN toggle in this view" (the VM views: the toggle reads n/a, its value is null)
REACHES = ["tailscale", "cloudflare", "ipv6", "portfwd", "onion"]
TOGGLE = {"id": "vpn", "label": "VPN", "kind": "select", "default": OFF,
          "groups": [{"value": "v6", "label": "Yes · IPv6",
                      "help": "IPv6 where it is missing: on your friend's phone (a VPN with an IPv6 exit) or on your server (a tunnel that lets IPv6 in)."},
                     {"value": "pf", "label": "Yes · port forwarding",
                      "help": "A public IPv4 of your server's own, through a tunnel: port 443 itself comes in — no router settings, behind CGNAT too."},
                     {"value": "v6pf", "label": "Yes · IPv6 + port forwarding",
                      "help": "Both from one tunnel: a public IPv4 and IPv6 for your server — from a service, or from a small server you rent and run yourself — every friend gets in, nothing on your router."}],
          "options": [{"value": OFF, "label": "No VPN", "help": "Nothing in between you and your friends but your router."}]
                     + [{"value": p["id"], "group": p["group"], "label": p["label"], "side": "your friend's phone" if p["role"] == "friend" else "your server",
                         "help": p["help"], "href": p["href"]} for p in P],
          # offered where it changes the picture: the two direct routes in the box views (a toggle is offered where every list allows a value);
          # "IPv6" adds nothing on an IPv4 port-forward route
          "optionsWhen": {"reach": {r: (ALLV if r == "ipv6" else [OFF] + SRV4 if r == "portfwd" else []) for r in REACHES},
                          "method": {**{m: ALLV for m in BOXV}, "vm": []}},
          "sameLayout": [ALLV],             # one layout: only the VPN's own boxes and pipes differ (FR115)
          "aliases": {"v6": "v6-mullvad", "mullvad": "v6-mullvad", "pf": "pf-ovpn", "v6pf": "v6pf-hoppy"},   # a level (the matrix's links) or the first version's value
          # FR155 / FR156: why the whole toggle reads n/a (every group grayed) — on these routes no level adds anything; the VM views don't draw it
          "naWhy": {"reach": {"tailscale": "No VPN level adds anything here: Tailscale's relay already lets every friend in — on IPv4 or IPv6 — with nothing to open on your router, behind CGNAT too.",
                              "cloudflare": "No VPN level adds anything here: Cloudflare's tunnel already lets every friend in — on IPv4 or IPv6 — with nothing to open on your router, behind CGNAT too.",
                              "onion": "No VPN level adds anything here: friends come in through Tor, which already crosses CGNAT and needs no public address and nothing on your router.",
                              # (nested, so the route's own reason wins: a file saved with sorted keys would put "method" first)
                              **{r: {"method": {"vm": "Not drawn for the VM: its views have no router and no IPv4-only friend — the two things the VPN levels change. "
                                                      "(A tunnel from the VM to a VPN with a public IP would work; it is just not drawn.)"}} for r in ("ipv6", "portfwd")}}},
          # FR156: why ONE group is grayed while others can be picked
          "groupWhy": {"v6": {"reach": {"portfwd": "Not applicable here: on the port-forward route every friend already gets in over IPv4 (your router "
                                                   "passes TCP 443 on), and phones on IPv6-only networks reach IPv4 too — IPv6 alone adds nothing."}}}}
FRND_M = {"method": BOXV, "reach": ["ipv6"], "name": ["duckdns", "buy"], "vpn": ["v6-mullvad"]}   # Mullvad on the friend's phone: its box with the mole
FRND_O = {"method": BOXV, "reach": ["ipv6"], "name": ["duckdns", "buy"], "vpn": FO}              # another friend-side VPN: its own box
SRV = {"method": BOXV, "reach": ["ipv6", "portfwd"], "vpn": WITH}                                 # the server's tunnel is drawn here
BOOK = {"duckdns": "duck", "buy": "pbook"}
BOOKNAME = {"duckdns": "DuckDNS", "buy": "the registrar's phonebook"}
LOOKUP = {"duckdns": "e_duck", "buy": "e_pb_friend"}
HOST = {"duckdns": "yourname.duckdns.org", "buy": "yourdomain.org"}
ANSWER4 = {"duckdns": "ip 203.0.113.7", "buy": "no IPv4 address"}   # what an IPv4-only phone gets without an IPv4 way in (FR149 / FR150)
SAY4 = {"duckdns": "✕ refused over IPv4", "buy": "✕ no IPv4 address"}
# documentation addresses only (RFC 3849 / 5737), never a real one
IP6T = "Your IPv6 through the tunnel:\n2001:db8:64::1"
IP4T = "Your public IPv4 (the VPN's):\n203.0.113.9"
IP46T = "Your public IPv4 + IPv6 (the VPN's):\n203.0.113.9 · 2001:db8:64::1"
A4 = "203.0.113.9"
NOTE = "Not everyone has IPv6\nan IPv4-only friend\ncan't open the link"                 # the IPv6 views' note (FR120) …
NOTE_BY = {**{v: "Not everyone has IPv6\nan IPv4-only friend\ngets in through its VPN" for v in F},   # … and what it says per provider's role
           **{v: "Not everyone has IPv6\nan IPv4-only friend\ngets in over the VPN's IPv4" for v in SRV4}}
V6WARN_TUNNEL = ("Direct IPv6 through a tunnel\n\nNothing to open on your router:\nthe tunnel goes outwards, and\nvisitors come in through it\n\n"
                 "Works on the move too (café,\noffice…): the address is the\ntunnel's, not the network's")
PFWARN_VPN = "No router settings:\nthe VPN's public IPv4\nforwards 443 to your server\nthrough the tunnel —\nbehind CGNAT too"
UP_LABEL = {**{v: "VPN tunnel · IPv6 in" for v in S6}, **{v: "VPN tunnel · IPv4 in" for v in PFV}, **{v: "VPN tunnel · IPv4 + IPv6 in" for v in BV}}
NOT_WIRED = "# not wired: no dash step puts a VPN tunnel on the box yet (the box is set up by hand: its WireGuard config from the provider)"
C = lambda **k: {"who": "cousin", **k}     # the friend on the IPv4-only phone (Ferris, FR151)
C4 = lambda **k: {"who": "cousin", "when": "friend4", **k}   # (only in the views that draw the second phone)
M = lambda **k: {"who": "mole", **k}       # the mole: it does the VPN's work (Mullvad's mascot, FR153)
J = lambda **k: {"who": "jazz", **k}       # the friend on IPv6
CABLE = ["e_cable", "e_usb"]
HOME = [{"run": CABLE, "back": True}]
IN = [{"run": "e_vpn_run", "back": True}, {"run": "e_vpn_up", "back": True}]   # from the internet down the tunnel to the server
OUT = [{"run": "e_vpn_up"}, {"run": "e_vpn_run"}]                               # …and back up to the internet
W = lambda who, acts: [{**a, "who": who} for a in acts]
CARD = {"server6": ("ip", IP6T), "pf": ("ip4", IP4T), "v6pf": ("ip4", IP46T)}


def book_entry(nm):   # the book's entry per provider's role, under the scenario (FR143's nesting): the tunnel's addresses never change
    h = HOST[nm]
    E = lambda *ips: f"https://{h}\n→ your ip, like: " + " · ".join(ips)
    by = lambda new: {**{v: E("2001:db8:64::1") for v in S6}, **{v: E("2001:db8::2" if new else "2001:db8::1", A4) for v in PFV}, **{v: E("2001:db8:64::1", A4) for v in BV}}
    return {"reach": {"ipv6": {"entry": E("2001:db8::1"), "vpn": by(False),
                               "scenario": {s: {"entry": E("2001:db8::2"), "vpn": by(True)} for s in ("reinstall", "restore")}},
                      "portfwd": {"vpn": {**{v: E(A4) for v in PFV}, **{v: E(A4, "2001:db8:64::1") for v in BV}}}}}


def vpn_on(p):   # the friend's side: the link is kept in the phone; the phone dials out to the VPN, over IPv4 — the account goes into the phone
    if p["id"] == "v6-mullvad":   # Mullvad's mole comes out on top of its badge (clear of it: the two have the same colours) and hands the number over
        return [C(put="domain", **{"in": "friend4"}), C(run="e_vpn_in"), M(appear="mullvad", top=True), M(get="token"), M(give="token", to="cousin"),
                M(vanish=True), C(run="e_vpn_in", back=True), C(put="token", **{"in": "friend4"}), C(pop="VPN on ✓ IPv6 inside"), {"wait": 0.6}]
    return [C(put="domain", **{"in": "friend4"}), C(run="e_vpnf_in"), C(get="token", **{"from": "vpnfriend"}), C(pop="account ✓"),
            C(run="e_vpnf_in", back=True), C(put="token", **{"in": "friend4"}), C(pop="VPN on ✓ IPv6 inside"), {"wait": 0.6}]


def account(p):   # the server's side: an account on the provider's website (Mario is home), its config is a secret
    return HOME + [{"pop": f"account ✓ {p['name']}"}, {"get": "vpnconf"}, {"wait": 0.5}]


def tunnel(role, lan=False):   # the config goes down the cable into the server; the server dials out: Mario takes a copy up the tunnel, the mole
    # on the VPN box hands back the address that is now the server's (for as long as you pay); the old address card goes back into the server
    card = CARD[role][0]
    drop = [{"put": "ip", "in": "server"}] if (role != "pf" or lan) else []   # (pf on Direct IPv6: the home IPv6 stays needed, for the fire wall)
    return [{"run": CABLE}] + drop + [{"put": "vpnconf", "in": "server", "copy": True}, {"run": "e_vpn_up"}, {"put": "vpnconf", "in": "vpnsrv"},
            {"pop": {"server6": "tunnel up ✓ IPv6 comes in through it", "pf": "tunnel up ✓ port 443 goes straight through", "v6pf": "tunnel up ✓ IPv4 + IPv6 come in through it"}[role]},
            M(appear="vpnsrv", top=True), M(get=card), M(give=card, to="mario"), M(vanish=True),
            {"run": "e_vpn_up", "back": True}] + HOME + [{"wait": 0.4}]


def tunnel_again(src):   # a reinstall / restore: the config comes back (from KeePass on your computer, or from the backup device) — the same address
    return HOME + [{"get": "vpnconf", "from": src}, {"run": CABLE}, {"put": "ip", "in": "server"}, {"put": "vpnconf", "in": "server", "copy": True},
                   {"run": "e_vpn_up"}, {"put": "vpnconf", "in": "vpnsrv"}, {"pop": "same tunnel ✓ the same address"}, {"run": "e_vpn_up", "back": True}] + HOME + [{"wait": 0.4}]


def by_hand(book, line, pop):   # Mario writes what he carries into a phonebook, by hand (from home)
    return [{"run": line}, {"write": book}, {"pop": pop}, {"run": line, "back": True}, {"wait": 0.4}]


def call(who):   # the call lands on the server and the runner takes it back
    return [{"who": who, "put": "answer" if who == "jazz" else "answer4", "in": "server"}, {"who": who, "show": "jitsi", "at": "server"}, {"who": who, "get": "jitsi", "from": "server"}]


def jazz_home():
    return [J(run="e_friend", back=True), J(show="jitsi", at="friend")]


def friends_friendvpn(p, nm):   # the friend's VPN: Jazz direct through the opening in the fire wall; the IPv4-only friend through its VPN, on over IPv6
    bk, lk = BOOK[nm], LOOKUP[nm]
    jazz = [J(wait=1.6), J(run=lk), J(run="e_v6", back=True)] + call("jazz") + [J(run="e_v6")] + jazz_home()
    if p["id"] == "v6-mullvad":   # the mole goes on in the cousin's place (the address the server sees is Mullvad's)
        return [{"together": [J(run="e_friend"), [C(get="domain", **{"from": "friend4"}), C(run="e_vpn_in"), M(appear="mullvad", top=True), C(give="domain", to="mole"), M(run="e_vpn_out")]]},
                {"together": [[J(run=lk, back=True), J(lookup=bk)], [M(wait=0.6), M(run=lk, back=True, near=140), M(lookup=bk)]]},
                {"together": [[M(run=lk, **{"from": "here"}), M(run="e_v6", back=True), M(put="answer", **{"in": "server"}), M(show="jitsi", at="server"), M(get="jitsi", **{"from": "server"}),
                               M(run="e_v6"), M(run="e_vpn_out", back=True), M(give="jitsi", to="cousin"), M(vanish=True), C(run="e_vpn_in", back=True), C(show="jitsi", at="friend4")],
                              jazz]},
                {"wait": 1}]
    return [{"together": [J(run="e_friend"), [C(get="domain", **{"from": "friend4"}), C(run="e_vpnf_in"), C(run="e_vpnf_out")]]},
            {"together": [[J(run=lk, back=True), J(lookup=bk)], [C(wait=0.6), C(run=lk, back=True, near=140), C(lookup=bk)]]},
            {"together": [[C(run=lk, **{"from": "here"}), C(run="e_v6", back=True), C(put="answer", **{"in": "server"}), C(show="jitsi", at="server"), C(get="jitsi", **{"from": "server"}),
                           C(run="e_v6"), C(run="e_vpnf_out", back=True), C(run="e_vpnf_in", back=True), C(show="jitsi", at="friend4")],
                          jazz]},
            {"wait": 1}]


def friends_tunnel(role, nm):   # the server's tunnel: who gets in through it
    bk, lk = BOOK[nm], LOOKUP[nm]
    start = [{"together": [J(run="e_friend"), C4(run="e_friend4")]},
             {"together": [[J(run=lk, back=True), J(lookup=bk)], [C4(wait=0.6), C4(run=lk, back=True, near=140), C4(lookup=bk, **{"as": "answer4"})]]}]
    if role == "server6":   # IPv6 in through the tunnel; the IPv4-only friend is still bounced at the router (no IPv4 way in)
        return start + [{"together": [[C4(run=lk, **{"from": "here"}), C4(bounce="e_v4", at=40, say=SAY4[nm]), C4(run="e_friend4", back=True),
                                        C4(put="answer4", **{"in": "friend4"}), C4(pop="✕ no file access", bad=True, dur=2)],
                                       [J(wait=0.5), J(run=lk)] + W("jazz", IN) + call("jazz") + W("jazz", OUT) + jazz_home()]},
                        {"wait": 1}]
    jazz_in = [J(run="e_v6", back=True)] if role == "pf" else W("jazz", IN)      # pf: the IPv6 friend still goes direct, through the open fire wall
    jazz_out = [J(run="e_v6")] if role == "pf" else W("jazz", OUT)
    return start + [{"together": [[C4(run=lk, **{"from": "here"})] + [C4(**a) for a in IN] + [C4(**{k: v for k, v in a.items() if k != "who"}) for a in call("cousin")]
                                   + [C4(**a) for a in OUT] + [C4(run="e_friend4", back=True), C4(show="jitsi", at="friend4")],
                                   [J(wait=1.6 if role == "v6pf" else 0.5), J(run=lk)] + jazz_in + call("jazz") + jazz_out + jazz_home()]},
                    {"wait": 1}]


def friend_portfwd(nm):   # the port-forward route + a VPN: the friend's call comes in through the VPN's public address and down the tunnel
    bk, lk = BOOK[nm], LOOKUP[nm]
    return [J(run="e_friend"), J(run=lk, back=True), J(lookup=bk), J(run=lk)] + W("jazz", IN) + call("jazz") + W("jazz", OUT) + jazz_home() + [{"wait": 1}]


TUNNEL_CAP = {
    "server6": ("The config goes into your server, which dials OUT to ROUTE64 and keeps the tunnel open. Through it your server has an IPv6 address "
                "of its own, reachable from the whole internet — the tunnel passes your router like any outgoing connection, so there is nothing "
                "to open, and it works behind CGNAT and wherever the server stands. Gap today: no dash step sets this up."),
    "pf": ("The config goes into your server, which dials OUT to the VPN and keeps the tunnel open. The VPN gives your server a public IPv4 "
           "of its own with every port open: a visitor's TCP 443 goes straight through the tunnel to your server, so your router needs no "
           "port-forward and it works behind CGNAT. Gap today: no dash step sets this up."),
    "v6pf": ("The config goes into your server, which dials OUT to the service and keeps the tunnel open. Through it your server has a public "
             "IPv4 AND an IPv6 of its own, all ports open: visitors come in over either, through the tunnel, so your router needs nothing "
             "at all and it works behind CGNAT. Gap today: no dash step sets this up."),
}
GAPS = {"duckdns": "Today (req 242) these requests arrive: the web server listens on IPv6 too, and the certificate comes from Let's Encrypt by itself "
                   "(the server proves its name at DuckDNS with the token the stick carried). Not yet tried with a real DuckDNS name.",
        "buy": "Gaps today: no automatic certificate for a bought domain (its DNS provider's token is not on the stick yet)."}


def friends_cap(role, nm, pname=None):
    b = BOOKNAME[nm]
    return {
        "friend": (f"Your two friends open the link at the same time, to watch a movie from your server. The phone on IPv6 asks {b} and goes straight to your "
                   f"server through the opening in your fire wall, as without a VPN. The other phone has IPv4 only, but its {pname} VPN is on: its request goes "
                   f"to {pname} over IPv4, and {pname} carries it on over IPv6 — it asks {b} and comes in through the same opening. Both requests arrive. "
                   f"Your server sees {pname}'s address, not that friend's; {pname} sees where the request goes, not what is in it (the encryption ends on your "
                   "server). "),
        "server6": (f"Your two friends open the link at the same time. The phone on IPv6 asks {b}, gets the tunnel's address and goes in through the "
                    "tunnel to your server: no fire wall to open. The other phone has IPv4 only: ROUTE64 brings IPv6 to your server, not IPv4, and "
                    "your router has no port-forward — that friend still can't open the link (it would need a VPN with IPv6 itself, or the IPv6 + "
                    "port forwarding level). "),
        "pf": (f"Your two friends open the link at the same time. The phone on IPv6 goes straight to your server through the opening in your fire wall, "
               f"as without a VPN. The phone with IPv4 only asks {b}, gets the VPN's IPv4 and goes in through the VPN and the tunnel: it needs no VPN "
               "of its own. Both requests arrive. "),
        "v6pf": (f"Your two friends open the link at the same time; both ask {b}. The phone on IPv6 gets the tunnel's IPv6, the IPv4-only phone the "
                 "VPN's IPv4, and both go in through the service and the tunnel to your server: nothing on your router, no VPN on any phone. "),
    }[role] + GAPS[nm]


def build(d):
    tgs = d["meta"]["toggles"]
    i = next((k for k, t in enumerate(tgs) if t["id"] == "vpn"), None)
    if i is None:
        tgs.append(TOGGLE)                  # last: a view's key ends in …;vpn=off
    else:
        tgs[i] = TOGGLE
    for o in d["nodes"] + d["edges"]:       # a box-view key of either direct route written before the toggle existed is that view without a VPN
        if o.get("hideIn"):
            o["hideIn"] = [k + ";vpn=off" if ("reach=ipv6" in k or "reach=portfwd" in k) and "method=vm" not in k and "vpn=" not in k else k for k in o["hideIn"]]
    N = {n["id"]: n for n in d["nodes"]}
    E = {e["id"]: e for e in d["edges"]}
    # ---- what each provider's role shows and hides of the direct routes ----
    E["e_friend4"]["showWhen"]["vpn"] = [OFF] + WITH              # the friend's own VPN: the phone's traffic goes through its tunnel instead
    E["e_v6"]["showWhen"]["vpn"] = NONE + F + PFV                 # the direct IPv6 way: wherever the server is not behind an IPv6 tunnel
    E["e_v4"]["showWhen"]["vpn"] = [OFF] + S6                     # the blocked IPv4 way to the router: only where someone still tries it
    E["e_pf_b"]["showWhen"]["vpn"] = NONE                         # the router's port-forward: a VPN with a public IPv4 replaces it
    E["e5"]["showWhen"] = {"vpn": NONE}                           # …and your line to the router note with it
    keep = [k for k in E["e_duck_srv"].get("hideIn") or [] if not k.endswith(";vpn=pf")]   # (the first version's hide keys: they never matched — the VPN values share one layout)
    if keep:
        E["e_duck_srv"]["hideIn"] = keep
    else:
        E["e_duck_srv"].pop("hideIn", None)
    for n in d["nodes"]:                    # the IPv6 views' note says what each provider's role changes for an IPv4-only friend
        if n.get("label") == NOTE and "ipv6" in ((n.get("showWhen") or {}).get("reach") or []) and "vm" not in ((n.get("showWhen") or {}).get("method") or []):
            n["labelWhen"] = {"vpn": dict(NOTE_BY)}
    N["v6warn"]["labelWhen"] = {"vpn": {v: V6WARN_TUNNEL for v in S6 + BV}}
    N["pfwarn"]["labelWhen"] = {"vpn": {v: PFWARN_VPN for v in SRV4}}
    for nm in ("duckdns", "buy"):
        N[BOOK[nm]]["entryWhen"] = book_entry(nm)
    # ---- the VPNs' boxes and pipes ----
    put(d["nodes"], {"id": "mullvad", "label": "Mullvad VPN\n(a company)", "nodeType": "device", "icon": "mullvad", "color": "created",
                     "x": 1102, "y": 395, "w": 170, "h": 110, "showWhen": FRND_M})
    put(d["edges"], {"id": "e_vpn_in", "from": "friend4", "to": "mullvad", "kind": "pipe", "role": "tunnel", "color": "#f5c211",
                     "label": "VPN tunnel · over IPv4", "labelMid": True, "_H": True, "showWhen": FRND_M})
    put(d["edges"], {"id": "e_vpn_out", "from": "mullvad", "to": "inet", "kind": "pipe", "role": "tunnel", "color": "#3584e4",
                     "label": "out · IPv6", "labelMid": True, "_H": False, "showWhen": FRND_M})
    put(d["nodes"], {"id": "vpnfriend", "label": "VPN\n(a company)", "labelWhen": {"vpn": {v: BY[v]["box"] for v in FO}}, "nodeType": "device", "icon": "relay",
                     "color": "created", "x": 1102, "y": 395, "w": 170, "h": 110, "showWhen": FRND_O})
    put(d["edges"], {"id": "e_vpnf_in", "from": "friend4", "to": "vpnfriend", "kind": "pipe", "role": "tunnel", "color": "#f5c211",
                     "label": "VPN tunnel · over IPv4", "labelMid": True, "_H": True, "showWhen": FRND_O})
    put(d["edges"], {"id": "e_vpnf_out", "from": "vpnfriend", "to": "inet", "kind": "pipe", "role": "tunnel", "color": "#3584e4",
                     "label": "out · IPv6", "labelMid": True, "_H": False, "showWhen": FRND_O})
    # the server's VPN: a company's relay below and right of the router (where Cloudflare's stands in its views); the tunnel out of the server
    # goes through the router's lane like Cloudflare's; the VPN's way on to the internet goes up from the box — labelled per provider
    put(d["nodes"], {"id": "vpnsrv", "label": "VPN\n(a company)", "labelWhen": {"vpn": {v: BY[v]["box"] for v in WITH}}, "nodeType": "device", "icon": "relay",
                     "color": "created", "x": 870, "y": 560, "w": 190, "h": 94, "showWhen": SRV})
    put(d["edges"], {"id": "e_vpn_up", "from": "server", "to": "vpnsrv", "via": ["router"], "gate": "router", "kind": "pipe", "role": "tunnel", "color": "#2dd4bf",
                     "label": "VPN tunnel", "labelWhen": {"vpn": dict(UP_LABEL)}, "so": 40, "showWhen": SRV})
    put(d["edges"], {"id": "e_vpn_run", "from": "vpnsrv", "to": "inet", "kind": "pipe", "role": "tunnel", "color": "#2dd4bf", "label": "", "showWhen": SRV})
    d["nodes"] = [n for n in d["nodes"] if n["id"] not in ("vpnwarn", "vpnnote_v6", "vpnnote_pf", "vpnnote_v6pf")]   # (the earlier fine-print boxes: the dropdown holds the providers now)
    # ---- the stories ----
    steps = [s for s in d["steps"] if not s["id"].startswith("vp")]
    byid = lambda i: next(s for s in steps if s["id"] == i)
    def after(anchor, new):   # insert new steps right after the step with that id (a view's story is its steps in file order)
        k = next(j for j, s in enumerate(steps) if s["id"] == anchor)
        steps[k + 1:k + 1] = new
    written = []
    def step(sid, when, **k):
        s = {"id": sid, "showWhen": when, **k}; written.append(sid); return s
    for nm in ("duckdns", "buy"):   # the shared steps of the direct routes: which providers' stories they belong to
        v = "d" if nm == "duckdns" else "b"
        byid(f"v6{v}2")["showWhen"]["vpn"] = NONE + F + (PFV if nm == "duckdns" else [])   # the phonebook (DuckDNS: the server sends its own IPv6 — still so with a public IPv4 from a VPN)
        byid(f"v6{v}3")["showWhen"]["vpn"] = NONE + F + PFV                               # the fire wall: wherever the IPv6 friend still goes direct
        byid(f"v6{v}5")["showWhen"]["vpn"] = [OFF]                                        # the two friends, the IPv4-only one bounced
        for sid in (f"v6{v}r2", f"v6{v}r3", f"v6{v}s0", f"v6{v}s2", f"v6{v}s3", f"v6{v}s4"):   # reinstall / restore: the phonebook and the fire wall again only without a tunnel
            byid(sid)["showWhen"]["vpn"] = NONE + F + PFV
        for sid in (f"pf{v}2", f"pf{v}3", f"pf{v}5"):                                     # the port-forward route: the make-reachable command, the router's gates, the friend through them
            byid(sid)["showWhen"]["vpn"] = NONE
    for nm in ("duckdns", "buy"):
        v, lk, duck = ("d" if nm == "duckdns" else "b"), LOOKUP[nm], nm == "duckdns"
        W6 = lambda vals, scn="first": {"reach": ["ipv6"], "name": [nm], "scenario": [scn], "method": BOXV, "vpn": list(vals)}
        WP = lambda vals: {"reach": ["portfwd"], "name": [nm], "method": BOXV, "vpn": list(vals)}
        # ---- Direct IPv6 · the friend's VPN: the IPv4-only friend switches it on, then the two friends ----
        fr = []
        for x in F:
            p = BY[x]
            fr.append(step(f"vp{v}f-{x}5", W6([x]), label="vpn", title=f"The IPv4-only friend switches on {p['name']}", show=["mullvad", "e_vpn_in", "e_vpn_out", "vpnfriend", "e_vpnf_in", "e_vpnf_out"],
                           texts={"token": p["token"]}, caption=f"Your friend on the IPv4-only network installs {p['name']}, a VPN whose servers also speak IPv6. " + p["note"]
                           + " Then everything the phone sends goes through an encrypted tunnel to the VPN, over IPv4, and on from there over IPv6 too.", play=vpn_on(p)))
            fr.append(step(f"vp{v}f-{x}6", W6([x]), label="friends", title="Two friends open the link", show=["e_friend", lk],
                           caption=friends_cap("friend", nm, p["name"]), play=friends_friendvpn(p, nm)))
        after(f"v6{v}5vm", fr)
        # ---- Direct IPv6 · the server's tunnel, per provider's role ----
        acct, tun, book, friends = [], [], {}, []
        for role, vals in (("server6", S6), ("pf", PFV), ("v6pf", BV)):
            for x in vals:
                p = BY[x]
                acct.append(step(f"vp{v}a-{x}", W6([x]), label="vpn account", title=f"{p['name']}: {p['label'].split(' · ', 1)[1]}", show=["vpnsrv"], caption=p["acct"], play=account(p)))
            card = {CARD[role][0]: CARD[role][1]}
            tun.append(step(f"vp{v}{role}3", W6(vals), label="tunnel", title="The server dials out: the tunnel is up", show=["inet", "e_vpn_up", "e_vpn_run"] + (["v6warn"] if role != "pf" else []),
                            texts=card, cmd=NOT_WIRED, caption=TUNNEL_CAP[role], play=tunnel(role)))
            if duck:
                play = ([{"update": "duck"}, {"pop": "the tunnel's IPv6, every 5 minutes"}, {"wait": 0.4}] if role == "server6" else
                        [{"update": "duck"}, {"pop": "AAAA: the tunnel's IPv6, every 5 minutes"}] + by_hand("duck", "e9", f"A → {A4}, by hand, once") if role == "v6pf" else
                        by_hand("duck", "e9", f"A → {A4}, by hand, once"))
                cap = {"server6": "Your server sends its IPv6 address — the tunnel's now — to DuckDNS every 5 minutes, as before: the entry is the tunnel's address, which never changes.",
                       "pf": "DuckDNS holds your server's own IPv6 (the server sends it, as before) AND the VPN's IPv4 for the IPv4-only friends: that one you set by hand "
                             "on DuckDNS's website, once — it never changes, so no timer is needed for it.",
                       "v6pf": "Your server sends the tunnel's IPv6 to DuckDNS every 5 minutes; the VPN's IPv4 you set by hand on DuckDNS's website, once. Both never change."}[role]
                book[role] = step(f"vp{v}{role}4", W6(vals), label="phonebook", title="The phonebook: the tunnel's addresses", show=["e_duck_srv"] if role != "pf" else [], caption=cap, play=play)
            else:
                pop = {"server6": "×6 AAAA → the tunnel's address", "pf": "×6 AAAA + ×6 A → your IPv6, the VPN's IPv4", "v6pf": "×6 A + ×6 AAAA → the VPN's addresses"}[role]
                cap = {"server6": "You write the tunnel's IPv6 address in the registrar's phonebook by hand: an AAAA record for api., auth., cloud., git., matrix. and meet. It never changes.",
                       "pf": "You write both by hand: AAAA records with your server's own IPv6 (for the friends on IPv6) and A records with the VPN's IPv4 (for everyone else), "
                             "for api., auth., cloud., git., matrix. and meet. The VPN's address never changes.",
                       "v6pf": "You write the VPN's two addresses in the registrar's phonebook by hand: A and AAAA records for api., auth., cloud., git., matrix. and meet. They never change."}[role]
                book[role] = step(f"vp{v}{role}4", W6(vals), label="phonebook", title="Write the addresses in the phonebook, by hand", show=[], caption=cap, play=by_hand("pbook", "e_pb_you", pop))
            friends.append(step(f"vp{v}{role}6", W6(vals), label="friends", title="Two friends open the link", show=["e_friend", lk],
                                texts={"answer4": ANSWER4[nm] if role == "server6" else f"ip {A4}"}, caption=friends_cap(role, nm), play=friends_tunnel(role, nm)))
        after(f"v6{v}keep", acct + tun)   # (verify item 26: after the keep step — the keyring is taken off the server right after the install)
        after(f"v6{v}2", [book["server6"], book["v6pf"]] + ([] if duck else [book["pf"]]))   # in the shared phonebook step's place
        if duck:
            after(f"v6{v}3", [book["pf"]])                 # pf with DuckDNS: the A record by hand, after the fire wall (so only the VPN's card goes into the book)
        after(f"v6{v}5vm", friends)
        # ---- Direct IPv6, reinstall / restore with a tunnel: the config comes back, the address is the VPN's — nothing else to do ----
        again = []
        for role, vals in (("server6", S6), ("pf", PFV), ("v6pf", BV)):
            cap = ("The config comes back out of KeePass and the tunnel is up again: the address is the VPN's, so nothing changes in the phonebook"
                   + (" and nothing on the router." if role != "pf" else "; your server's own IPv6 is new, though: the phonebook and the fire wall again, as without a VPN."))
            again.append(step(f"vp{v}{role}r2", W6(vals, "reinstall"), label="tunnel again", title="The tunnel again: the same address", show=[], caption=cap, play=tunnel_again("you")))
        after(f"v6{v}r1", again)
        s0s, s2s, s3s = [], [], []
        for role, vals in (("server6", S6), ("pf", PFV), ("v6pf", BV)):
            wn = W6(vals, "restore")
            if role != "pf":   # the backup and the restore go through the tunnel (there is no direct way; the fire wall was never opened)
                s0 = copy.deepcopy(byid(f"v6{v}s0")); s0["id"] = f"vp{v}{role}s0"; s0["showWhen"] = wn; s0.pop("gates", None); written.append(s0["id"])
                s0["show"] = [x for x in s0["show"] if x != "e_v6"] + ["vpnsrv", "e_vpn_up", "e_vpn_run"]
                s0["play"] = [a for a in s0["play"] if a.get("run") != "e_v6"]
                k = next(j for j, a in enumerate(s0["play"]) if a.get("run") == "e_backup6"); s0["play"][k:k] = copy.deepcopy(OUT)
                s0["caption"] = s0["caption"].replace("out through your router (the fire wall only stops what comes in) and straight over the internet", "out through the tunnel and over the internet")
                s2 = copy.deepcopy(byid(f"v6{v}s2")); s2["id"] = f"vp{v}{role}s2"; s2["showWhen"] = wn; written.append(s2["id"])
                s2["play"] = [a for a in s2["play"] if a.get("run") != "e_v6"]
                k = next(j for j, a in enumerate(s2["play"]) if a.get("run") == "e_backup6") + 1; s2["play"][k:k] = copy.deepcopy(IN)
                s2["caption"] = s2["caption"].replace("come back over the internet to where the server stood", "come back over the internet and down the tunnel to where the server stood") \
                    .replace("But it is a new install, so it probably has a new IPv6 address.", "Its address is the tunnel's, so it is the same as before.")
                s0s.append(s0); s2s.append(s2)
            s3s.append(step(f"vp{v}{role}s3", wn, label="tunnel again", title="The tunnel again: the same address", show=[],
                            caption="The VPN config comes back from the backup device with the rest, and the tunnel is up again: the same address"
                                    + (", nothing to write, nothing to open." if role != "pf" else " for the IPv4 side; your server's own IPv6 is new: the phonebook and the fire wall again."),
                            play=tunnel_again("backupdev6")))
        after(f"v6{v}s0", s0s); after(f"v6{v}s2", s2s + s3s)
        # ---- the port-forward route: the VPN does the port-forward ----
        pacct, ptun, pbook, pfriend = [], [], [], []
        for role, vals in (("pf", PFV), ("v6pf", BV)):
            for x in vals:
                p = BY[x]
                pacct.append(step(f"vp{v}pa-{x}", WP([x]), label="vpn account", title=f"{p['name']}: {p['label'].split(' · ', 1)[1]}", show=["vpnsrv"], caption=p["acct"], play=account(p)))
            ptun.append(step(f"vp{v}{role}p3", WP(vals), label="tunnel", title="The server dials out: the tunnel is up", show=["inet", "e_vpn_up", "e_vpn_run", "pfwarn"],
                             texts={CARD[role][0]: CARD[role][1]}, cmd=NOT_WIRED, caption=TUNNEL_CAP[role].replace("The config", "The LAN address is not needed now. The config"),
                             play=tunnel(role, lan=True)))
            if duck:
                play = ([{"update": "duck"}, {"pop": "AAAA: the tunnel's IPv6, every 5 minutes"}] if role == "v6pf" else []) + by_hand("duck", "e9", f"→ {A4}, by hand, once")
                cap = ("On DuckDNS's website you set the IPv4 by hand, once: it is the VPN's address and never changes, so no timer on the server is needed."
                       + (" The tunnel's IPv6 the server sends by itself every 5 minutes, for the friends on IPv6." if role == "v6pf" else ""))
                pbook.append(step(f"vp{v}{role}p4", WP(vals), label="phonebook", title="The phonebook: the VPN's address", show=["e_duck_srv"] if role == "v6pf" else [], caption=cap, play=play))
            else:
                pop = {"pf": f"×6 A → {A4}", "v6pf": "×6 A + ×6 AAAA → the VPN's addresses"}[role]
                cap = ("You write the VPN's IPv4 in the registrar's phonebook by hand: A records for api., auth., cloud., git., matrix. and meet. It never changes, so this is once."
                       + (" The AAAA records with the tunnel's IPv6 too, for the friends on IPv6." if role == "v6pf" else ""))
                pbook.append(step(f"vp{v}{role}p4", WP(vals), label="phonebook", title="Write the VPN's address in the phonebook, by hand", show=[], caption=cap, play=by_hand("pbook", "e_pb_you", pop)))
            cap = ("Your friend opens the link to watch a movie from your server. The phone asks " + BOOKNAME[nm] + ", gets the VPN's public IPv4 and the request goes to the VPN, "
                   "which passes TCP 443 down the tunnel to your server: no port-forward, no router settings, and it works behind CGNAT too. Whoever runs "
                   "the tunnel's far end (the VPN company, or you and your server's host) sees who connects, not what: the encryption ends on your server. "
                   + ("Friends on IPv6 come in over the tunnel's IPv6 the same way. " if role == "v6pf" else "")
                   + "Gaps today: a certificate (no automatic Let's Encrypt yet); no dash step sets the tunnel up.")
            pfriend.append(step(f"vp{v}{role}p6", WP(vals), label="friend", title="A friend opens the link", show=["e_friend", lk], caption=cap, play=friend_portfwd(nm)))
        after(f"pf{v}keep", pacct + ptun + pbook)   # (verify item 26: after the keep step, as on Direct IPv6)
        after(f"pf{v}5", pfriend)
    d["steps"] = steps
    return written


def dumps(d):
    return json.dumps(d, indent=2, ensure_ascii=False, sort_keys=True) + "\n"


if __name__ == "__main__":
    check = "--check" in sys.argv
    p = [a for a in sys.argv[1:] if a != "--check"][0]
    before = open(p).read()
    d = json.loads(before)
    ids = build(d)
    after_ = dumps(d)
    if check:   # by content: the answer does not depend on which step script ran last
        if same_story(json.loads(before), d, lambda i: i.startswith("vp")):
            print(f"VPN story aligned — the toggle, the {len(ids)} VPN steps and the VPNs' boxes in {os.path.relpath(p)} are what this script writes.")
            sys.exit(0)
        print(f"VPN story drifted — re-run: python3 checks/fr153_vpn_steps_apply.py {os.path.relpath(p)}")
        sys.exit(1)
    open(p, "w").write(after_)
    print("VPN steps written:", len(ids))
