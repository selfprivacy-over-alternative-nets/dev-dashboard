#!/usr/bin/env python3
"""
install.native-ethernet verifier — proves the deployed box is reachable over the
requested transport and serving validly.

Transports (--transport):
  https  (default)  PUBLIC domain, from ANYWHERE, any device: api.<domain> must resolve
                    via PUBLIC DNS to a PUBLIC/routable IP (NOT a LAN/private address and
                    NOT via /etc/hosts), be reachable on :443 over the internet, present a
                    system-trusted (Let's Encrypt) cert, and accept the API token.
  onion             Reachable over Tor from anywhere (SOCKS 127.0.0.1:9050), token accepted.
  https-lan         On your home network, right after an install (req 192): the server at --lan-ip answers for
                    api.<domain> with a certificate made for <domain> (the proof the domain went into the install)
                    and accepts the token. Nothing public is checked: how the world gets in is the route's part —
                    its make-reachable step proves that. With the token it also asks what the app's Server ▸ Resource
                    usage asks (req 218): the server's monitoring must answer from its first start.

Takes the required data up front, checks it's present + well-formed, then verifies against
the target. Run it from OFF the LAN (e.g. mobile hotspot) to truly prove "from anywhere".

Usage:
  verify_install_native_ethernet.py --transport https --domain example.com \
      [--token <64hex>] [--ssh-key ~/.ssh/pcname_ed25519]
  verify_install_native_ethernet.py --transport onion --onion <56>.onion [--token <64hex>]
  verify_install_native_ethernet.py --transport https-lan --domain example.com --lan-ip <BOX_LAN_IP> [--token <64hex>]
  (the token may come in the environment instead: SP_API_TOKEN=<64hex> — then it is on no command line)

Exit 0 iff every REQUIRED check passes. https-lan: exit 4 when only the resource usage does not answer (the server is installed and
verified; the install line then still runs the route after it).
"""
import argparse, ipaddress, json, os, re, shutil, socket, ssl, subprocess, sys, time
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import runlog   # req 217: run by the install line (dash's run log, SP_RUN_LOG): the parts the screen does not need go into the log only

G="\033[32m"; R="\033[31m"; Y="\033[33m"; Z="\033[0m"
# colour only where it can show (req 194): a terminal, or dash says so (SP_COLOR=1); never with SP_COLOR=0 or NO_COLOR, never in a file
_c = os.environ.get("SP_COLOR")
if not (_c == "1" or (_c != "0" and sys.stdout.isatty() and not os.environ.get("NO_COLOR"))):
    G = R = Y = Z = ""
fails=0; warns=0; monfails=0
def ok(m): print(f"{G}PASS{Z} {m}")
def bad(m):
    global fails; fails+=1; print(f"{R}FAIL{Z} {m}")
def monbad(m):   # (req 218: a FAIL of the resource usage only — the rest of the server can be right)
    global monfails; monfails+=1; print(f"{R}FAIL{Z} {m}")
def warn(m):
    global warns; warns+=1; print(f"{Y}WARN{Z} {m}")
def sec(m): print(f"\n=== {m} ===")

def sh(cmd, timeout=45, stdin=None):
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, input=stdin)

def auth(c, token):
    """curl gets the token's header on its stdin (-K -), never on its command line (any user of this computer reads those)."""
    if not token: return None
    c += ["-K", "-"]
    return 'header = "Authorization: Bearer %s"\n' % token.replace("\\", "\\\\").replace('"', '\\"')

def is_public_ip(ip):
    try: o=ipaddress.ip_address(ip)
    except ValueError: return False
    return not (o.is_private or o.is_loopback or o.is_link_local or o.is_reserved
                or o.is_multicast or o in ipaddress.ip_network("100.64.0.0/10"))  # CGNAT

def curl(url, token=None, socks=None, insecure=False, timeout=45, resolve=None):
    c=["curl","-s","--max-time",str(timeout),"-w","\n%{http_code}"]
    if socks: c+=["--socks5-hostname",socks]
    if resolve: c+=["--resolve",resolve]
    if insecure: c+=["-k"]
    cfg=auth(c,token)
    c+=[url]
    r=sh(c,timeout+5,cfg); out=r.stdout.rsplit("\n",1)
    body=out[0] if len(out)>1 else ""
    code=out[-1].strip() if out else ""
    return code, body

def graphql(base, query, token=None, socks=None, insecure=False, resolve=None):
    c=["curl","-s","--max-time","45","-X","POST",base+"/graphql",
       "-H","Content-Type: application/json","-d",json.dumps({"query":query})]
    if socks: c+=["--socks5-hostname",socks]
    if resolve: c+=["--resolve",resolve]
    if insecure: c+=["-k"]
    cfg=auth(c,token)
    return sh(c,stdin=cfg).stdout

def check_https(domain, token, ssh_key, api_sub):
    fqdn=f"{api_sub}.{domain}"
    sec("1. required data present")
    if not domain: bad("missing --domain"); return
    ok(f"domain={domain}" + (f" token=<{len(token)} chars>" if token else " (no token given)"))

    sec("2. data valid (format)")
    (ok if re.fullmatch(r"(?=.{1,253}$)([a-z0-9](-?[a-z0-9])*\.)+[a-z]{2,}",domain) else bad)(f"domain '{domain}' well-formed")
    if token: (ok if re.fullmatch(r"[0-9a-f]{64}",token) else bad)("token is 64 hex chars")

    sec("3. resolves via PUBLIC DNS to a PUBLIC IP (works from anywhere, no LAN, no /etc/hosts)")
    # /etc/hosts must not shadow it
    try: hosts=open("/etc/hosts").read()
    except OSError: hosts=""
    overridden=set()
    for line in hosts.splitlines():
        line=line.split("#",1)[0].strip()
        if not line: continue
        toks=line.split()  # ip host1 host2 ...
        for h in toks[1:]:
            if h==domain or h==fqdn: overridden.add(h+" -> "+toks[0])
    if overridden:
        bad(f"/etc/hosts overrides {sorted(overridden)} — a client-only redirect, NOT public DNS. Remove it.")
    else:
        ok("no /etc/hosts override for the domain (resolution is real public DNS)")
    pub_ips=set()
    if shutil.which("dig"):
        for res in ("1.1.1.1","8.8.8.8"):
            got=sh(["dig","+short","@"+res,fqdn,"A"],10).stdout.split()
            got=[x for x in got if re.fullmatch(r"[0-9.]+",x)]
            if got: pub_ips.update(got); ok(f"{res}: {fqdn} -> {got}")
            else: bad(f"{res}: NO public A record for {fqdn}")
    else:
        warn("dig not installed; using system resolver only")
        try: pub_ips.update(ai[4][0] for ai in socket.getaddrinfo(fqdn,443,proto=socket.IPPROTO_TCP))
        except socket.gaierror: bad(f"cannot resolve {fqdn}")
    target=None
    for ip in pub_ips:
        if is_public_ip(ip): ok(f"{fqdn} points to PUBLIC IP {ip}"); target=ip
        else: bad(f"{fqdn} points to {ip} which is PRIVATE/non-routable — not reachable from anywhere (LAN-only)")
    if not target: bad("no public IP for the domain — set an A record to the box's PUBLIC IP (+ open :443)");

    sec("4. reachable on :443 over the internet")
    if target:
        try:
            with socket.create_connection((target,443),timeout=8): ok(f"TCP {target}:443 reachable from here")
        except OSError as e: bad(f"{target}:443 not reachable over the internet ({e}) — open/forward port 443 to the box")

    sec("5. system-trusted TLS (Let's Encrypt, no CA import) via real DNS")
    code,body=curl(f"https://{fqdn}/api/version")   # no -k, no --resolve: real DNS + system trust
    if code=="200" and '"version"' in body: ok(f"https://{fqdn}/api/version -> {body.strip()} (trusted)")
    elif code=="000": bad(f"could not establish trusted TLS to {fqdn} (unreachable or cert not trusted)")
    else: bad(f"unexpected response {code}: {body[:120]}")
    try:
        raw=socket.create_connection((target or fqdn,443),timeout=8)
        cert=ssl.create_default_context().wrap_socket(raw,server_hostname=fqdn).getpeercert(); raw.close()
        org=dict(x[0] for x in cert.get("issuer",[])).get("organizationName","?")
        sans=[v for k,v in cert.get("subjectAltName",()) if k=="DNS"]
        (ok if "Encrypt" in org or "Let" in org else warn)(f"issuer {org}")
        (ok if any(s==fqdn or s=="*."+domain for s in sans) else bad)(f"cert SAN covers {fqdn}")
        ok(f"cert valid until {cert.get('notAfter')}")
    except Exception as e: warn(f"cert inspect: {e}")

    sec("6. API token accepted")
    if token:
        no=graphql(f"https://{fqdn}","{api{devices{creationDate}}}")
        yes=graphql(f"https://{fqdn}","{api{devices{creationDate}}}",token=token)
        try:
            (ok if "auth" in no.lower() else warn)("unauthenticated request rejected")
            (ok if (json.loads(yes).get("data",{}).get("api",{}) or {}).get("devices") is not None else bad)("token accepted by target")
        except Exception as e: bad(f"token check: {e} ({yes[:100]})")
    else: warn("no --token given; skipping auth check")

    if ssh_key and target:
        sec("7. optional SSH cross-check")
        base=["ssh","-i",ssh_key,"-o","IdentitiesOnly=yes","-o","BatchMode=yes","-o","StrictHostKeyChecking=no",
              "-o","UserKnownHostsFile=/dev/null","-o","ConnectTimeout=6",f"root@{target}"]
        hn=sh(base+["hostname"],15).stdout.strip()
        (ok if hn else warn)(f"ssh hostname={hn or '(unreachable — fine if SSH not exposed publicly)'}")

def cert_names(ip, sni, port=443):
    """The DNS names in the certificate the server at ip:443 shows for sni (self-signed is fine: the names are what count)."""
    if not shutil.which("openssl"): return None
    pem=subprocess.run(["openssl","s_client","-connect",f"{ip}:{port}","-servername",sni],input="",capture_output=True,text=True,timeout=20)
    m=re.search(r"-----BEGIN CERTIFICATE-----.*?-----END CERTIFICATE-----",pem.stdout or "",re.S)
    if not m: return []
    ext=subprocess.run(["openssl","x509","-noout","-ext","subjectAltName"],input=m.group(0),capture_output=True,text=True,timeout=10).stdout
    return re.findall(r"DNS:([^,\s]+)",ext)

def check_https_lan(domain, ip, token, api_sub, port=443):
    # req 217: the install line's step 8 shows these checks as "Verify …" under its own heading; the first one has no heading of its
    # own on the screen there (the run's log keeps it)
    fqdn=f"{api_sub}.{domain}" if domain else ""
    runlog.detail("\n=== 1. required data present ===")
    if not domain: bad("missing --domain"); return
    if not ip: bad("missing --lan-ip"); return
    ok(f"domain={domain} lan-ip={ip}" + (f" SelfPrivacy API token=<{len(token)} chars>" if token else " (no SelfPrivacy API token given)"))
    sec(f"2. Verify the server's certificate for {domain}")
    names=cert_names(ip,fqdn,port)
    if names is None: warn("openssl not installed; certificate names not checked")
    elif not names: bad(f"no certificate from {ip}:{port} — is the web server up?")
    elif any(n==fqdn or n=="*."+domain for n in names): ok(f"(certificate names {', '.join(names)} cover {fqdn})")
    else: bad(f"the server was built for another name: its certificate is for {', '.join(names)}, not {domain} — the domain did not reach the install")
    sec(f"3. Verify the SelfPrivacy API answers for {fqdn} at {ip}")
    rs,base=f"{fqdn}:{port}:{ip}",f"https://{fqdn}"+("" if port==443 else f":{port}")
    code,body=curl(f"{base}/api/version",insecure=True,resolve=rs)
    if code=="200" and '"version"' in body: ok(f"https://{fqdn}/api/version at {ip} -> {body.strip()}")
    else: bad(f"https://{fqdn}/api/version at {ip}: HTTP '{code}' {body[:120]}")
    sec("4. Verify the API token is accepted")
    if token:
        no=graphql(base,"{api{devices{creationDate}}}",insecure=True,resolve=rs)
        yes=graphql(base,"{api{devices{creationDate}}}",token=token,insecure=True,resolve=rs)
        taken=False
        try:
            (ok if "auth" in no.lower() else warn)("unauthenticated request rejected")
            taken=(json.loads(yes).get("data",{}).get("api",{}) or {}).get("devices") is not None
            (ok if taken else bad)("token accepted by the server")
        except Exception as e: bad(f"token check: {e} ({yes[:100]})")
        if taken: check_resource_usage(base,token,rs)   # (req 218: asked with the token — only once the server takes it)
    else: warn("no --token given; skipping auth check")

# req 218: what the app's Server ▸ Resource usage asks first (its GetOverallCpuAndNetworkMetrics, the CPU half; no range = the last 20
# minutes). The API answers "Prometheus is not running" when the server's monitoring is off — on a stick from before req 218 it was,
# until the server's first rebuild — and the app then says "Could not load resource usage data.".
RESOURCE_USAGE_QUERY=("{monitoring{cpuUsage(step:60){overallUsage{__typename ... on MonitoringQueryError{error}"
                      " ... on MonitoringValues{values{value}}}}}}")

def resource_usage(base, token, rs):
    """('values', n) — the app gets its chart; ('down', error) — the API's own answer that monitoring does not run; ('no-data', what)
    — Prometheus answers, without two samples yet (the API's CPU query then ends in "list index out of range", about a minute after
    Prometheus starts) or something else went wrong on the way."""
    raw=graphql(base,RESOURCE_USAGE_QUERY,token=token,insecure=True,resolve=rs)
    try: a=json.loads(raw or "null") or {}
    except ValueError: return "no-data", f"not JSON: {raw[:100]!r}"
    u=(((a.get("data") or {}).get("monitoring") or {}).get("cpuUsage") or {}).get("overallUsage") or {}
    if u.get("__typename")=="MonitoringValues": return "values", len(u.get("values") or [])
    if u.get("__typename")=="MonitoringQueryError": return "down", u.get("error") or "(no message)"
    errs=a.get("errors") or []
    return "no-data", "; ".join(str(e.get("message", e)) for e in errs) if errs else (raw or "(no answer)")[:100]

def check_resource_usage(base, token, rs):
    sec("5. Verify the app's Resource usage: the server's monitoring answers")
    wait=float(os.environ.get("SP_MONITORING_WAIT") or 150)   # (another only for the test)
    every=float(os.environ.get("SP_MONITORING_EVERY") or 5)
    start=time.monotonic(); said=False
    while True:
        kind,what=resource_usage(base,token,rs)
        if kind=="values":
            ok(f"(the API answers the app's CPU chart: {what} value(s) — Prometheus, node-exporter and cAdvisor run)"); return
        took=time.monotonic()-start
        if took>=(min(30,wait) if kind=="down" else wait): break
        if not said:
            runlog.detail(f"   (not yet: {what} — looked at again for up to {int(wait)} s)"); said=True
        time.sleep(every)
    if kind=="down":
        monbad(f"the server's monitoring does not run — the API says \"{what}\": the app's Server ▸ Resource usage says "
               f"\"Could not load resource usage data.\" (monitoring in its userdata.json, on since req 218, runs after a rebuild)")
    else:
        monbad(f"the server's monitoring gave no values in {int(wait)} s — {what}: the app's Server ▸ Resource usage stays empty")

def check_onion(onion, token):
    socks=os.environ.get("SP_TOR_SOCKS") or "127.0.0.1:9050"   # (the app's; another only for a test)
    shost,sport=socks.rsplit(":",1)
    sec("1. required data present");
    if not onion: bad("missing --onion"); return
    ok(f"onion={onion}")
    sec("2. data valid")
    (ok if re.fullmatch(r"[a-z2-7]{56}\.onion",onion) else bad)("onion is a valid v3 address")
    sec("3. Tor SOCKS available")
    try:
        with socket.create_connection((shost,int(sport)),timeout=4): ok(f"SOCKS {socks} up")
    except OSError: bad(f"no Tor SOCKS on {socks} — start tor first"); return
    sec("4. reachable over Tor from anywhere")
    code,body=curl(f"https://{onion}/api/version",socks=socks,insecure=True,timeout=60)
    if code=="200" and '"version"' in body: ok(f"onion /api/version -> {body.strip()}")
    else: bad(f"onion not reachable (HTTP '{code}') — box offline or HS not published")
    sec("5. API token accepted over Tor")
    if token:
        no=graphql(f"https://{onion}","{api{devices{creationDate}}}",socks=socks,insecure=True)
        yes=graphql(f"https://{onion}","{api{devices{creationDate}}}",token=token,socks=socks,insecure=True)
        try:
            (ok if "auth" in no.lower() else bad)("unauthenticated request rejected over Tor")
            (ok if (json.loads(yes).get("data",{}).get("api",{}) or {}).get("devices") is not None else bad)("token accepted over Tor")
        except Exception as e: bad(f"token check: {e} ({yes[:100]})")
    else: warn("no --token; skipping auth check")

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--transport",choices=["https","onion","https-lan"],default="https")
    ap.add_argument("--lan-ip",help="https-lan: the server's address on your home network")
    ap.add_argument("--lan-port",type=int,default=443,help="https-lan: its https port (443; another only for the test)")
    ap.add_argument("--domain"); ap.add_argument("--token"); ap.add_argument("--ssh-key")
    ap.add_argument("--onion"); ap.add_argument("--api-sub",default="api")
    a=ap.parse_args()
    a.token=a.token or os.environ.get("SP_API_TOKEN") or None   # (the chain gives it in the environment: not on a command line)
    runlog.detail(f"# transport = {a.transport}")   # (req 217: the run's log only, when the install line runs it)
    if a.transport=="https": check_https(a.domain,a.token,a.ssh_key,a.api_sub)
    elif a.transport=="https-lan": check_https_lan(a.domain,a.lan_ip,a.token,a.api_sub,a.lan_port)
    else: check_onion(a.onion,a.token)
    label=f"install.native-ethernet [{a.transport}]"
    if fails==0 and monfails==0:   # (req 217: all passed — the PASS lines said it; the summary for the run's log only)
        runlog.detail("\n=== summary ===")
        runlog.detail(f"{G}{label}: VERIFIED{Z} ({warns} warning(s))"); return 0
    sec("summary")
    if fails==0:   # (req 218: installed and verified, only the resource usage does not answer)
        print(f"{R}{label}: VERIFIED, except the resource usage{Z} ({warns} warning(s))"); return 4
    print(f"{R}{label}: {fails + monfails} check(s) FAILED{Z} ({warns} warning(s))"); return 1

if __name__=="__main__": sys.exit(main())
