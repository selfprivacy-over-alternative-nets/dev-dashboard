## Change requirements
After showing the overview for:
http://localhost:3000/flow.html#setup-map;method=cable;net=0a;reach=tailscale
and explaining which steps ("Setting it up") were missing, I got the feedback it was a bit overwelming.
As a solution I want to go through/build the diagrams up in steps, based on what the user will do and only show the 
components that are relevant for the user at that point in time.

## tailscale

Tailscale Funnel gives your server a free `https://selfprivacy.<tailnet>.ts.net` address that works on any home
network, without opening anything on your router. Diagram:
[setup-map, reach = Tailscale](../../flow.html#setup-map;method=usb;net=0d;reach=tailscale) (the story, step by step;
the whole view: [`;step=all`](../../flow.html#setup-map;method=usb;net=0d;reach=tailscale;step=all)).

### Setting it up
1. **By hand, once, at Tailscale's website:** make a Tailscale account (you sign up with Google, GitHub, …: Tailscale
   keeps no password), then an **API key** on the Keys page ▸ *API access tokens* ▸ *Generate access token*
   (`tskey-api-…`; Tailscale calls it an API access token). You choose how long it lasts: 1 to 90 days. That is the
   last thing you do at Tailscale's website: no auth key to copy, no switch to flip.
2. **One line does the rest:** `./selfprivacy install --to-usb <USB_STICK_PATH> --domain selfprivacy.box --wifi <SSID>
   --reach tailscale` (`selfprivacy.box` is a stand-in: Tailscale names the server). Before anything is written to the
   stick it looks whether Tailscale can be reached from this network, then asks for the API key (hidden, or read from
   your KeePass database with `--keepass`).
3. **With the API key the CLI sets your Tailscale account (your *tailnet*) up, through Tailscale's API:** it checks the
   key (accepted, an admin's, valid at least 2 more hours), switches MagicDNS and HTTPS certificates on, and adds to the
   tailnet's policy file the line that lets your machines use Funnel (the line the admin console's *Add Funnel to
   policy* adds; your own lines and comments stay). A machine named `selfprivacy` left from an earlier install is
   deleted, but only once you say yes. If something is not right, it says where and what, and nothing is written.
4. **The CLI makes the server's one-time join key** with the API key (Tailscale's name: an *auth key*,
   `tskey-auth-…`): pre-approved, for one machine, valid 6 hours. The API key itself never leaves your computer.
5. **The stick installs SelfPrivacy by itself** (nothing is typed on the server). The join key rides on the stick
   with everything else the server needs (req 193): the installer puts it into a file only root can read, and at its
   first start the server joins with it by itself and deletes it. Afterwards the CLI only looks; no key goes over SSH.
   Tailscale runs on the server as a service of its own system (`selfprivacy-tailscaled`), which starts whenever the
   server starts.
6. **The server joins your tailnet.** It first creates its own secret identity and keeps it on its disk
   (`/var/lib/tailscale/tailscaled.state`). It shows the join key once, as an entry ticket: Tailscale registers it as
   a new machine and the key is used up. From then on the server proves who it is with its identity file. When the
   run ends the CLI withdraws the key at Tailscale, so an unused one is no good to anyone either. (A stick started
   after the run ended carries a dead key: the server says so on its screen, with the line that joins it with a new
   key: `./selfprivacy run reach.tailscale --on <SETUP> --ip <BOX_LAN_IP> --key <SSH_KEY>`.)
7. **The name is not random:** `selfprivacy` (the name the server asks for) plus your tailnet's fixed name, so
   `selfprivacy.tailXXXX.ts.net`.
8. **Funnel goes on by itself:** the server starts Funnel for its web server, and the policy line of step 3 allows it,
   so there is nothing to click in a browser. (A policy file that gives Funnel to some machines only is never
   widened: the CLI stops at step 3 and says what to add.)
9. **Tailscale writes the name in its own fast DNS phonebook.** The entry points to **Tailscale's relay servers**,
   not to your server: your home IP address never appears in public DNS. A brand-new name can take about 10 minutes
   to work everywhere. (Inside your own Tailscale account the same name points to the server's private `100.x`
   address, which only your own devices can use.)
10. **The CLI keeps the server's keys in your KeePass database:** the server's API token (the app logs in with it),
    its onion address, the install's SSH key, and the API key if you typed it. Never the join key: it is spent
    ([docs/keepass.html](../keepass.html)).

### Steps and components.
<nr>=step
<nr.letter>=which components to show.
<nr.roman letter>how to show it/what to animate in which order.
<nr.nr> The text in the side pane (*Explanation*; the step's command under it).

As built (the first-install story, `scenario=first`; written by `checks/fr124_steps_apply.py`, its texts the reviewed
captions of FR184). The first version of this list (2026-11-01, the ask behind FR124) is in git history (6b7bd58).

0. Start the install line (`tscli`).
0.a Your computer icon
0.b the warning card *Free Tailscale Funnel = at a company* (side pane)
0.I The CLI plays on your computer's screen from here to the end. First it makes your KeePass vault: the vault slides
    out of the screen and waits at the laptop's lower-left corner for every key of this install.
0.1 Start CLI installation on your computer with the command below.

1. Make a Tailscale account (`ts0`).
1.a the internet (cloud icon)
1.b the Tailscale company icon
1.c the tunnel between the internet and Tailscale (`e_ts_run`)
1.d your line to Tailscale (`e4`)
1.I The runner walks along your line to Tailscale: the account ✓, and comes back with the API key.
1.1 You make a Tailscale account and get an API access token (a link to Tailscale's Keys page).

2. Install, then register at Tailscale (`ts1`).
2.a Your new private server
2.b the USB stick's line between your computer and the server (on a cable / wifi install, that line)
2.c The router
2.d the tunnel `e_ts_up`
2.e the Tor card (the second way in) in the side pane
2.I The API key sinks into the CLI, which makes the one-time join key with it. The install light rides the stick to
    the server, which is hammered up out of it; the stick burns, and the join key comes out of the built server.
2.II The runner takes the server's IP address and the join key through the tunnel to Tailscale and climbs the ladder
    to its ledge (it walks along every line; the only ladder is the one up to a company's ledge): a copy of the
    IP address goes on the shelf; the join key opens safe A and goes into the fire; the tunnel key from A opens safe B:
    one copy of the name goes on the shelf, one comes home.
2.1 The USB stick installs your SelfPrivacy server, which joins Tailscale with a one-time join key. Tailscale notes
    your server's IP address and creates a sub-domain name for it. The stick is "reformatted" after the installation
    to prevent your secrets from leaking if you forget about the usb.

3. Tailscale writes the name in its phonebook (`ts2`).
3.a the DNS fast phonebook
3.b `e3`
3.I Tailscale's helper comes out of its cloud, takes the name and the IP address off the shelf, climbs to the DNS
    phonebook and writes the entry.
3.1 Tailscale updates the DNS phonebook so people can find you through their relay, which tunnels visitors to your
    SelfPrivacy server.

4. The CLI keeps the server's keys in KeePass (`tskeep`).
4.a the card *Keeping the same address* (side pane)
4.I The tunnel key goes back into the server, which keeps it. A keyring with the server's keys (the app's API token,
    the onion address, the install's SSH key) rides home into the vault at your computer's corner. Hovering the vault
    shows what it holds; a click opens the whole list.
4.1 Tailscale stores the lock belonging to your tunnel key, along with your IP address and sub-domain name, so they
    can always verify which SelfPrivacy server is yours, even after a restart. The CLI locks the keys to your new
    server in your KeePass vault.

5. Send your friend the link (`tsshare`).
5.a A friend's phone
5.b the dotted line `e_share`
5.I The link travels along the dotted line to your friend's phone; your friend comes out of it and takes it.
5.1 You send your friend the link.

6. A friend opens the link (`ts3`).
6.a `e_friend`
6.b `e_ts_friend`
6.I Your friend looks the name up in the DNS phonebook, goes over the internet to Tailscale's relay and down the
    tunnel to your server, and comes back with the movie, which then plays on the phone.
6.1 Your friend opens the link and gets access. (The connection goes via the DNS phonebook to Tailscale to your
    SelfPrivacy server (and back).)

The reinstall (`scenario=reinstall`: a token that is still valid, the old machine cleaned out, the name written again)
and restore (`scenario=restore`) stories are told the same way (`checks/fr139_scenarios_apply.py`).

### When a friend opens the link
Your friend's phone asks the phonebook and gets a Tailscale relay address. It connects to that relay, and the relay
passes the still-encrypted connection on to your server, through the connection your server keeps open to Tailscale.
The encryption ends on your server (it holds the certificate for the name), so the relay can't read the traffic.
Nothing on your router is opened: the server only connects outward.

### Reboot, new home IP, reinstall, expiry
- **Reboot or a new home IP:** the server proves it is the same machine with its identity file, not with the join
  key. Tailscale is a service of the server's own system, so after a restart it simply reconnects outward, with the
  same name and address. Because the phonebook points to Tailscale's relay, a new home IP changes nothing in the
  phonebook. Moved to a house where it has no internet for 2 minutes, the server asks for a wifi on its own screen,
  then reconnects the same way.
- **Reinstall:** the first join key is used up, but you need no new one: the CLI makes it again with your API key, as
  long as that is still valid (else you make a new one at Tailscale: a minute). Reinstalling wipes the disk and with it
  the identity file, so the server becomes a *new* machine. The old machine is still listed in your account (offline)
  and keeps the name `selfprivacy`: the CLI finds it and, once you say yes, deletes it through Tailscale's API before
  the new server joins, so the new one gets `selfprivacy` back and old links keep working. Say no, and the new server
  gets `selfprivacy-1`: a new address, and old links stop working.
  - Planned (round0 R2): carry the identity file into the reinstall (in the backup), so the server stays the same
    machine.
- **Login expiry:** a machine joined with a normal (untagged) key gets Tailscale's default key expiry: its login runs
  out after 180 days and the site goes offline. Switch off key expiry for the server on Tailscale's Machines page
  (machines joined with a tagged key have it off by default). The CLI doesn't do this yet.
- **The API key** runs out after the days you chose (at most 90). A server that has joined doesn't need it: you need a
  valid one only for the next install. It can change your tailnet's settings and machines, so if it leaks, revoke it
  on the Keys page and make a new one.
- **The join key** lasts 6 hours, works once and is withdrawn when the run ends: there is nothing to keep or renew.

Sources: Tailscale docs — [Key expiry](https://tailscale.com/docs/features/access-control/key-expiry),
[Auth keys](https://tailscale.com/docs/features/access-control/auth-keys),
[Key and secret management](https://tailscale.com/docs/reference/key-secret-management) (API access tokens),
[Tailscale Funnel](https://tailscale.com/docs/features/tailscale-funnel); blog —
[Introducing Tailscale Funnel](https://tailscale.com/blog/introducing-tailscale-funnel).

## cloudflare-buy

A Cloudflare Tunnel with a domain you buy gives your server stable addresses (`https://api.yourdomain.org`, plus
`auth.`, `cloud.`, `git.`, `matrix.` and `meet.`) that work on any home network, without opening anything on your router.
The domain costs money every year; Cloudflare itself is free. Diagram:
[setup-map, reach = Cloudflare, name = buy](../../flow.html#setup-map;method=cable;net=0a;reach=cloudflare;name=buy).

### Setting it up
1. **Buy a domain** at a registrar (a shop for domain names, €/yr).
2. **Point it to Cloudflare's phonebook, once, by hand.** Make a free Cloudflare account and add the domain (Free
   plan). Cloudflare shows two nameservers (`….ns.cloudflare.com`). On the registrar's website, replace the
   registrar's nameservers with those two (if DNSSEC is switched on there, switch it off first). From then on
   Cloudflare's phonebook answers for your domain. The switch can take up to a day.
3. **Make one API token and keep it:** dash shows a link (`python3 tools/cf_api.py link --domain <YOUR_DOMAIN>`)
   that opens Cloudflare's token form with the three permissions already chosen — *Cloudflare Tunnel · Edit* for the
   account, *DNS · Edit* and *Zone · Read* for domains. There you set the domains' scope to *Specified Domains ▸ your
   domain*, then *Review token ▸ Create token* (req 211). Cloudflare shows it once (`cfat_…`): keep it in your password
   manager. It is the last thing you do at Cloudflare's website.
4. **One line does the rest** (`./selfprivacy install --to-usb … --domain … --reach cloudflare --name buy`). It asks
   the API token (hidden), and before the stick is written it makes, through Cloudflare's API, what you would
   otherwise click: a tunnel for the server, its six routes (`api`, `auth`, `cloud`, `git`, `matrix` and `meet`, each to
   `https://localhost:443` with certificate verification off — the server's certificate is its own) and the six
   names. Cloudflare's phonebook answers them with **Cloudflare's relay addresses**, not your server's, so your home
   IP address never appears in public DNS. Then dash fetches the tunnel's own token (`eyJ…`).
5. **The installer bakes the domain in.** The server's web server is built for `api.`, `cloud.`, … of exactly that
   name, so changing it later means reinstalling. The stick carries the tunnel token (never the API token) to the
   new server, which starts `cloudflared` with it as a service of its own. This connector dials *out* to Cloudflare
   (four connections to at least two Cloudflare data centers) and keeps them open, so the router's gates stay shut;
   after a restart it dials out again by itself.
6. **Every install makes a new tunnel** for the same six names: the addresses stay, and an old stick's tunnel
   token stops working. If an earlier server is still connected, or something of an earlier provider stands in the
   way of a name, dash asks before it changes that.

### When a friend opens the link
Your friend's phone asks the phonebook and gets a Cloudflare address. It connects to the nearest Cloudflare data
center, which **ends the encryption there**, using Cloudflare's own free certificate for your domain. Cloudflare
then sends the request through one of the connections your server keeps open. `cloudflared` passes it to the
server's web server, which picks the service by name. Unlike Tailscale Funnel, **Cloudflare can read everything
that passes through**: logins, files, messages. (Between Cloudflare and your server the traffic is encrypted
again, but with the server's self-signed certificate, which nobody checks. That is the *No TLS Verify* switch.)
Nothing on your router is opened. Cloudflare's free plan refuses any single request over 100 MB, and its terms
let it limit sites that mostly serve video or other large files.

### Reboot, new home IP, reinstall, expiry
- **Reboot or a new home IP:** the tunnel belongs to its token, not to your address, and the phonebook points to
  Cloudflare, so nothing in the phonebook changes. The connector is a service of the server's own system: after a
  restart it dials out again by itself.
- **Reinstall:** the same line with the same API token (from your password manager; if it has run out, make a new
  one: a minute). dash makes a new tunnel, points the same six names at it and deletes the old one: the addresses
  stay the same and old links keep working, while the old tunnel's token (on an old stick, a lost server) no longer
  connects.
- **A leaked API token** lets someone change your domain's names and tunnels: delete it on Cloudflare's API Tokens
  page and make a new one. A leaked tunnel token lets someone else run your tunnel: install again (a new tunnel,
  the old one deleted), or refresh its token on the tunnel's page.
- **Expiry:** renew the domain every year at the registrar, or it lapses and someone else can buy it. Cloudflare
  renews its certificate by itself.

Sources: Cloudflare docs: [Cloudflare Tunnel](https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/),
[Tunnel configuration](https://developers.cloudflare.com/tunnel/configuration/) (four connections),
[Tunnel tokens](https://developers.cloudflare.com/tunnel/reference/tunnel-tokens/),
[Create an API token](https://developers.cloudflare.com/fundamentals/api/get-started/create-token/),
[Create a tunnel (API)](https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/get-started/create-remote-tunnel-api/),
[Tunnel DNS records](https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/routing-to-tunnel/dns/),
[Change your nameservers](https://developers.cloudflare.com/dns/zone-setups/full-setup/setup/),
[Universal SSL](https://developers.cloudflare.com/ssl/edge-certificates/universal-ssl/),
[Error 413](https://developers.cloudflare.com/support/troubleshooting/http-status-codes/4xx-client-error/error-413/)
(upload limit per plan); [Service-Specific Terms](https://www.cloudflare.com/service-specific-terms-application-services/)
(video and large files).

## cloudflare-trycf

A Cloudflare quick tunnel gives your server a free, random `https://<random-words>.trycloudflare.com` address. It
needs no account, no domain and nothing on your router. It is meant for testing, because the name changes every
time the tunnel restarts. Diagram:
[setup-map, reach = Cloudflare, name = trycf](../../flow.html#setup-map;method=cable;net=0a;reach=cloudflare;name=trycf).

### Setting it up
1. **Nothing to make beforehand:** no account, no domain, no key. One line:
   `./selfprivacy install --to-usb <USB_STICK_PATH> --domain selfprivacy.box --reach cloudflare --name trycf`.
2. **The stick installs SelfPrivacy by itself with a placeholder name** (`selfprivacy.box`). The public name
   doesn't exist yet: Cloudflare picks it at the end.
3. **At the end, the CLI installs `cloudflared` on the server** over SSH (it found the server on your network by
   this install's key) and starts a quick tunnel (`cloudflared tunnel --url https://localhost:443`). Like the paid
   route, it dials out to Cloudflare, so the router's gates stay shut.
4. **Cloudflare writes a random name in its phonebook.** `trycloudflare.com` is Cloudflare's own domain, and the
   entry points to Cloudflare's relay. The server writes the name in its log, and the CLI reads it from there
   and prints it.
5. **One name only:** the CLI aims the tunnel at the app's API (`api.selfprivacy.box` on the server), so the
   app connects to the bare name (`--apex`). The cloud, git, matrix and meet services can't be reached this way.

### When a friend opens the link
The path is the same as with the paid route. The phone gets a Cloudflare address from the phonebook. Cloudflare ends
the encryption with its own `*.trycloudflare.com` certificate, so it **can read the traffic**. It sends the request
through the connection your server keeps open, and `cloudflared` passes it to the API (self-signed certificate, not
checked). Cloudflare's limits: at most 200 requests at once (more get an error), no Server-Sent Events, and no
uptime guarantee.

### Reboot, new home IP, reinstall, expiry
- **A restart means a new name.** The name belongs to the running `cloudflared`. Whenever it starts again (reboot,
  crash, a service restart), Cloudflare hands out a new random name. Old links stop working, and the app has to be
  pointed at the new name. A new home IP on its own usually changes nothing, because the running connector just
  dials out again.
  - **Gap in this project today:** the service is written to `/run` (`install_service` in
    `tools/add-cloudflare.sh`), on a stick-installed server too. After a reboot there is no tunnel at all until you
    run the make-reachable step again (`./selfprivacy run reach.cloudflare-trycf …`), and that run gets a new name.
- **Reinstall:** a new name, as with any restart.
- **Expiry:** without an account there is nothing to renew, but nothing is kept either: Cloudflare can end a quick
  tunnel at any time. For an address friends rely on, use a domain ([cloudflare-buy](#cloudflare-buy)).

Sources: Cloudflare docs: [Quick Tunnels](https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/do-more-with-tunnels/trycloudflare/).

## ipv6-duckdns

Direct IPv6 with a free DuckDNS name gives your server `https://api.yourname.duckdns.org` with **no company in
between**: friends connect straight to your server over IPv6. It needs IPv6 from your internet provider, an opening
in your router's IPv6 fire wall, and friends who have IPv6 too. It only suits a server at home. Diagram:
[setup-map, reach = Direct IPv6, name = DuckDNS](../../flow.html#setup-map;method=cable;net=0a;reach=ipv6;name=duckdns).

### Setting it up
1. **On your computer:** sign in at duckdns.org (with an existing GitHub, Google, … account), claim a free name
   `yourname.duckdns.org` and copy your account's **token**. The token is not used up, so keep it in your password
   manager.
2. **The install line bakes the name in first:** `./selfprivacy install --to-usb <USB_STICK_PATH> --domain
   yourname.duckdns.org --reach ipv6 --name duckdns`. The DuckDNS token is asked hidden (or read from your KeePass
   database) before the stick is written. The server's web server is built for `api.`, `cloud.`, … of exactly that
   name, and the stick installs SelfPrivacy by itself.
3. **At the end, the CLI looks for the server's public IPv6 address** on the network the server ended up on.
   If there is none, it stops and tells you to use Cloudflare. With the token it starts a small loop
   on the server (`/root/duckdns-aaaa.sh`) that **sends the server's current IPv6 address to DuckDNS every 5
   minutes**: your server updates its own phonebook entry. DuckDNS answers for every name under yours, so
   `api.yourname.duckdns.org` gets the same address.
4. **Open the fire wall in your router, once, by hand:** allow incoming TCP 443 to the server's IPv6 address (plus
   TCP 80, but only for a certificate via HTTP-01, see the gaps below). The installer prints the address. This is
   not a port-forward: IPv6 has no NAT, so the server's address can be reached from the whole internet as soon as
   the fire wall lets visitors through. On IPv6 the router has no receptionist, only the fire wall. Most home
   routers block all incoming IPv6 until you do this.
5. **The phonebook entry is your server's own address** (like `2001:db8::1`). Anyone can look it up, and it shows
   your internet provider and roughly your region. (With Tailscale or Cloudflare the phonebook shows their relay
   instead.)

### When a friend opens the link
Your friend's phone asks DuckDNS and gets your server's IPv6 address. It connects **straight to your server**:
across the internet, through the opening in your router's fire wall, to the server's web server, which ends the
encryption with its own certificate. No relay sees the traffic. A friend on an IPv4-only network (still many
offices, hotels and some providers) gets no usable address and can't open the link.

**Unless a VPN brings IPv6 where it is missing** — the diagram's VPN toggle, level *Yes · IPv6*
([reach = Direct IPv6, VPN = IPv6](../../flow.html#setup-map;method=cable;net=0a;reach=ipv6;name=duckdns;vpn=v6)). On the
friend's phone: the phone sends everything through an encrypted tunnel to the VPN company, over IPv4, and the company's
server sends it on over IPv6: it looks up the name, gets your server's IPv6 address and comes in. On your server, when
your home has no IPv6: a tunnel to a provider that routes an IPv6 block to it — ROUTE64 (free, run by volunteers, a
routed /56 over WireGuard, works behind CGNAT) or Hoppy ($8 a month) — and visitors come in through that tunnel, so
there is nothing to open on your router either. With Mullvad, for the friend's phone:
- the account is a number (no e-mail address) and costs €5 a month, for up to 5 devices;
- IPv6 inside the tunnel must be on (the setting *In-tunnel IPv6*, `mullvad tunnel set ipv6 on`): an Android phone has
  it on by default, on Windows and Linux it is off by default. Mullvad's Mac app gives no IPv6 unless the Mac's own
  network has it, so there it does not help; for an iPhone Mullvad's guide doesn't say;
- your server sees Mullvad's exit address, not your friend's. Mullvad can see which server your friend connects to,
  not what is said: the encryption still ends on your server. Its policy is to log none of it;
- it is a company again, but on your friend's side and of your friend's choosing: your server needs nothing for it.

**Mullvad is no way in to your server.** A VPN like this only gives a way out: Mullvad removed port forwarding on
2023-07-01, so nobody can reach a server that sits behind it. The other two levels of the diagram's VPN toggle are for the
server's side and need inbound TCP 443 itself (the app and browsers open `https://api.yourdomain.org`, no port number)
on an address that doesn't change. Most VPNs that forward ports give a random or high port (AirVPN: 2048 and up;
Windscribe: 1024–45000; PIA and Proton: a random port). On the providers' own pages (read 2026-11-12) only these give
443 — level *Yes · port forwarding*
([view](../../flow.html#setup-map;method=cable;net=0a;reach=ipv6;name=duckdns;vpn=pf)): OVPN with its *Public IPv4*
add-on (€4/month on top of a plan from €4.22: a static IPv4 of your own, all ports open — but its terms say personal and
non-commercial use, and not "to provide… any service to any person"), NordVPN's *Dedicated Server* add-on (about
$12/month on top of a plan; you choose the ports; 443 is not reserved but not confirmed) and GetAStatic Pro ($6/month, a
static IPv4 over WireGuard, unlimited ports); and level *Yes · IPv6 + port forwarding*
([view](../../flow.html#setup-map;method=cable;net=0a;reach=ipv6;name=duckdns;vpn=v6pf)), a static-IP service over
WireGuard with both addresses and all ports: Hoppy ($8/month, an IPv4 + an IPv6 /56), GetPublicIP ($8.99/month, an IPv4
+ an IPv6). On the port-forward route the same two levels replace the router's port-forward
([view](../../flow.html#setup-map;method=usb;net=0a;reach=portfwd;name=duckdns;vpn=pf)). No dash step sets such a tunnel
up on the server yet: it is done by hand with the provider's WireGuard config.

### Gaps in this project today
- **The older backend's web server listens on IPv4 only.** A server installed from the USB stick (upstream's
  layout) listens on IPv4 and IPv6: nginx's default `0.0.0.0` and `[::0]` (checked 2026-12-17). The LAN-cable,
  wifi and VM installs set every site to `0.0.0.0:443` (`selfprivacy-altnet-deployer/clearnet-https.nix`,
  `selfprivacy-installer/backend/nixos/selfprivacy-https-core.nix`): there a friend's IPv6
  connection is refused even with the firewall open. Fix there: also listen on `[::]:443`. No test result for an IPv6 route has been recorded yet.
- **No automatic certificate.** The server uses a self-signed certificate, so browsers show a warning. The only
  exception is a Let's Encrypt certificate for exactly this name, made on your computer and put into the install
  (`cert-source.local` = `external-le`), which you then renew by hand every 90 days. Nothing on the server asks
  Let's Encrypt for a certificate, and port 80 is closed in the server's own firewall, so opening port 80 on the
  router does nothing yet. (`tools/add-cloudflare.sh` and req 137 say the server gets its own Let's Encrypt
  certificate. It doesn't.) For DuckDNS the natural fix is DNS-01 with the same token, through DuckDNS's TXT
  record. DuckDNS holds one TXT record at a time, so that means one name per step.
- **The updater may publish a temporary address.** It takes the first global IPv6 address the server lists. The
  server also makes temporary "privacy" addresses (NixOS `networking.tempAddresses = "default"`), which are
  normally listed first and replaced about once a day. If it picks one of those, the phonebook entry and your fire
  wall opening keep going stale. It should skip temporary addresses (`box_global_ipv6` in `tools/net_lib.sh` picks
  the same way).

### Reboot, new home IP, reinstall, expiry
- **Reboot:** on the same network the server normally keeps its IPv6 address.
  - **Gap in this project today:** the updater's service is written to `/run` (`install_service` in
    `tools/add-cloudflare.sh`), which is cleared on reboot. The script stays in `/root`, but nothing starts it until
    you run the make-reachable step again (`./selfprivacy run reach.ipv6-duckdns …`). If the address changed in the meantime, the phonebook still points at the old
    one.
- **New home IPv6 address:** some providers change your IPv6 range now and then, for example after the router
  restarts. The updater sends the new address within 5 minutes, but many routers tie the fire wall opening to the
  old address, so you have to open it again.
- **Moving the server:** on another network (café, office) the server gets a different address, and you can't open
  that router's fire wall. This route is for a server at home only.
- **Reinstall:** the name and the token stay in your DuckDNS account, so use them again. The server probably gets
  a new IPv6 address (it is derived from a secret made during the install). The updater fixes the phonebook, but
  you have to open the router's fire wall again for the new address.
- **Expiry:** DuckDNS is run by volunteers on donations, with no uptime guarantee. A Let's Encrypt certificate
  lasts 90 days, and today it is renewed by hand (see the gaps).

Sources: [DuckDNS spec](https://www.duckdns.org/spec.jsp) (`ipv6=` update, shared TXT record); Let's Encrypt:
[Challenge types](https://letsencrypt.org/docs/challenge-types/). Mullvad (read 2026-11-12):
[using the app](https://mullvad.net/en/help/using-mullvad-vpn-app) (In-tunnel IPv6, the Mac note),
[on Android](https://mullvad.net/en/help/using-mullvad-vpn-on-android), [the CLI](https://mullvad.net/en/help/how-use-mullvad-cli),
[pricing](https://mullvad.net/en/pricing) (€5, 5 devices, no port forwarding),
[port forwarding removed](https://mullvad.net/en/blog/removing-the-support-for-forwarded-ports),
[exit addresses](https://mullvad.net/en/blog/exit-ip-fingerprinting-between-vpn-servers),
[no-logging policy](https://mullvad.net/en/help/no-logging-data-policy).

## ipv6-buy

Direct IPv6 with a domain you buy gives your server `https://api.yourdomain.org` (and the other five names: `auth.`, `cloud.`, `git.`, `matrix.`, `meet.`) with
no company in between, like [ipv6-duckdns](#ipv6-duckdns). The difference: you have your own name, and you edit
the phonebook by hand. Diagram:
[setup-map, reach = Direct IPv6, name = buy](../../flow.html#setup-map;method=cable;net=0a;reach=ipv6;name=buy).

### Setting it up
1. **Buy a domain** at a registrar (€/yr). The registrar's phonebook (its DNS) holds your records, and you edit
   them by hand on its website.
2. **The install line bakes the domain in first:** `./selfprivacy install --to-usb <USB_STICK_PATH> --domain
   yourdomain.org --reach ipv6 --name buy`; the stick installs SelfPrivacy by itself.
3. **At the end, the CLI looks for the server's public IPv6 address** and prints it. If there is none, it
   stops and tells you to use Cloudflare. For this route nothing runs on the server to update the phonebook.
4. **Write the address in the registrar's phonebook, by hand:** an AAAA record (name → IPv6 address) for
   `api.yourdomain.org` pointing to the server's IPv6 address, and the same for `auth.`, `cloud.`, `git.`,
   `matrix.` and `meet.`. Some registrars allow one wildcard record `*.yourdomain.org` instead.
5. **Open the fire wall in your router, once, by hand:** allow incoming TCP 443 to the server's IPv6 address, as
   with DuckDNS. This is not a port-forward: on IPv6 the router has no receptionist.
6. **The phonebook entry is your server's own address.** Anyone can look it up, and it shows your provider and
   roughly your region.

### When a friend opens the link
Your friend's phone asks the registrar's phonebook and gets your server's IPv6 address. It connects straight to
your server through the opening in the router's fire wall, and the server ends the encryption with its own
certificate. No relay sees the traffic. A friend on an IPv4-only network can't open the link — unless that friend
uses a VPN whose servers speak IPv6, as with DuckDNS ([ipv6-duckdns](#ipv6-duckdns), *When a friend opens the link*;
diagram: [reach = Direct IPv6, name = buy, VPN = Mullvad](../../flow.html#setup-map;method=cable;net=0a;reach=ipv6;name=buy;vpn=mullvad)).

### Gaps in this project today
- The first two gaps of [ipv6-duckdns](#ipv6-duckdns) apply here too: the older backend's web server listens on IPv4
  only (a stick-installed server listens on IPv6 too), and there is no automatic certificate. With a bought domain, DNS-01 works through the registrar's DNS API, if it has
  one, and HTTP-01 works over port 80, which the server doesn't answer yet.
- **The installer prints only one record**, for the bare `yourdomain.org`. But the app connects to
  `api.yourdomain.org`, the logins on `auth.`, and the other services on `cloud.`, `git.`, `matrix.` and `meet.`. Set
  all six (step 4). The port-forward route already prints all six.

### Reboot, new home IP, reinstall, expiry
- **Reboot:** this route has nothing to restart (no tunnel, no updater), and the server normally keeps its
  address.
- **New home IPv6 address:** nothing updates the phonebook. Edit the six records by hand, and open the fire wall
  again if your router tied the opening to the old address. Until then friends get the old address, and phonebooks
  along the way may remember it for the record's lifetime (often an hour or more).
- **Moving the server:** home only, as with DuckDNS.
- **Reinstall:** the domain stays yours at the registrar. The server probably gets a new IPv6 address, so edit the
  records and the fire wall opening.
- **Expiry:** renew the domain every year at the registrar, or it lapses and someone else can buy it. The Let's
  Encrypt certificate lasts 90 days, and today it is renewed by hand.

Sources: Let's Encrypt: [Challenge types](https://letsencrypt.org/docs/challenge-types/).
