#!/usr/bin/env python3
"""Tests the USB install's verify on your home network (req 192: verify_install_native_ethernet.py --transport https-lan) against a
stand-in server on this computer: a self-signed certificate like the box's (SAN = the domain and *.domain), /api/version and a
/graphql that wants the token. Passes for the right domain and token; fails when the server was built for another name (the domain
never reached the install), when the token is wrong, or when nothing answers. req 218: the stand-in's monitoring answers the app's
Resource usage, or says "Prometheus is not running" (exit 4: only that failed), or has no data yet (the API's own error) and then
values. Needs openssl and curl; no root, no network.
  python3 tools/test_verify_lan.py"""
import http.server, json, os, ssl, subprocess, sys, tempfile, threading, shutil

HERE = os.path.dirname(os.path.abspath(__file__))
VERIFY = os.path.join(HERE, "verify_install_native_ethernet.py")
TOKEN = "t" * 64
bad = 0
# req 218: what the stand-in's monitoring answers — "values", "down" (monitoring off), "no-data" (the API's error while Prometheus has
# fewer than two samples), "late" (no data for the first two questions, then values); and how many times it was asked
MON = {"mode": "values", "asked": 0}
os.environ["SP_MONITORING_WAIT"], os.environ["SP_MONITORING_EVERY"] = "2", "0.2"   # (the install line: 150 s, every 5 s)


def check(name, cond, extra=""):
    global bad
    print(("ok   " if cond else "FAIL ") + name + (f"\n{extra}" if extra and not cond else ""))
    bad += not cond


class API(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, body):
        b = json.dumps(body).encode()
        self.send_response(200); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(b)))
        self.end_headers(); self.wfile.write(b)

    def do_GET(self):
        self._send({"version": "3.0.0"} if self.path == "/api/version" else {"error": "no"})

    def do_POST(self):
        q = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}").get("query", "")
        if self.headers.get("Authorization") == f"Bearer {TOKEN}" and "monitoring" in q:
            MON["asked"] += 1
            mode = MON["mode"] if MON["mode"] != "late" else ("no-data" if MON["asked"] <= 2 else "values")
            usage = {"values": {"__typename": "MonitoringValues", "values": [{"value": "3.5"}] * 3},
                     "down": {"__typename": "MonitoringQueryError", "error": "Prometheus is not running"}}.get(mode)
            self._send({"data": {"monitoring": {"cpuUsage": {"overallUsage": usage}}}} if usage else
                       {"data": None, "errors": [{"message": "list index out of range"}]})
        elif self.headers.get("Authorization") == f"Bearer {TOKEN}":
            self._send({"data": {"api": {"devices": [{"creationDate": "2026-12-04"}]}}})
        else:
            self._send({"errors": [{"message": "You must be authenticated to access this resource"}]})


def serve(domain, tmp):
    key, crt = os.path.join(tmp, f"{domain}.key"), os.path.join(tmp, f"{domain}.crt")
    subprocess.run(["openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1", "-nodes", "-days", "1",
                    "-keyout", key, "-out", crt, "-subj", f"/CN={domain}", "-addext", f"subjectAltName=DNS:{domain},DNS:*.{domain}"],
                   check=True, capture_output=True)
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), API)
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER); ctx.load_cert_chain(crt, key)
    srv.socket = ctx.wrap_socket(srv.socket, server_side=True)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def verify(domain, port, token=TOKEN):
    r = subprocess.run([sys.executable, VERIFY, "--transport", "https-lan", "--domain", domain, "--lan-ip", "127.0.0.1",
                        "--lan-port", str(port), "--token", token], capture_output=True, text=True, timeout=120)
    return r.returncode, r.stdout


with tempfile.TemporaryDirectory() as tmp:
    good, other = serve("example.org", tmp), serve("example.com", tmp)
    rc, out = verify("example.org", good.server_address[1])
    check("the server built for example.org, the right token → VERIFIED", rc == 0 and "VERIFIED" in out and "cover api.example.org" in out, out)
    check("…and the token is never printed (its length only)", TOKEN not in out and "token=<64 chars>" in out, out)
    rc, out = verify("example.org", other.server_address[1])
    check("a server built for another name (example.com) → FAIL: the domain did not reach the install", rc == 1 and "did not reach the install" in out, out)
    rc, out = verify("example.org", good.server_address[1], token="w" * 64)
    check("a wrong token → FAIL", rc == 1 and "FAIL token accepted" in out.replace("\033[31m", "").replace("\033[0m", ""), out)
    # the chain's way: the token in the environment, on no command line (a stand-in curl writes its own command lines down)
    wrap = os.path.join(tmp, "bin"); os.makedirs(wrap)
    with open(os.path.join(wrap, "curl"), "w") as f:
        f.write('#!/bin/sh\nprintf "%%s\\n" "$*" >> "%s/argv.log"\nexec "%s" "$@"\n' % (tmp, shutil.which("curl")))
    os.chmod(os.path.join(wrap, "curl"), 0o755)
    r = subprocess.run([sys.executable, VERIFY, "--transport", "https-lan", "--domain", "example.org", "--lan-ip", "127.0.0.1",
                        "--lan-port", str(good.server_address[1])], capture_output=True, text=True, timeout=120,
                       env={**os.environ, "SP_API_TOKEN": TOKEN, "PATH": wrap + os.pathsep + os.environ["PATH"]})
    check("the token given in the environment (SP_API_TOKEN) → VERIFIED", r.returncode == 0 and "VERIFIED" in r.stdout and "token=<64 chars>" in r.stdout, r.stdout)
    argv = open(os.path.join(tmp, "argv.log")).read() if os.path.exists(os.path.join(tmp, "argv.log")) else ""
    check("…and it is on none of curl's command lines (curl reads the header from its input)", "graphql" in argv and TOKEN not in argv, argv)
    # req 217: run by the install line (dash's run log): the checks under "Verify …" headings, what they are for in the log only
    runlog_f = os.path.join(tmp, "run.log")
    r = subprocess.run([sys.executable, VERIFY, "--transport", "https-lan", "--domain", "example.org", "--lan-ip", "127.0.0.1",
                        "--lan-port", str(good.server_address[1])], capture_output=True, text=True, timeout=120,
                       env={**os.environ, "SP_API_TOKEN": TOKEN, "SP_RUN_LOG": runlog_f})
    o2, lg = r.stdout, (open(runlog_f).read() if os.path.exists(runlog_f) else "")
    heads = [x for x in o2.splitlines() if x.startswith("===")]
    check("req 217, 218: in an install line — the four checks under their 'Verify' headings, the first line right under the step's",
          r.returncode == 0 and heads == ["=== 2. Verify the server's certificate for example.org ===",
                                          "=== 3. Verify the SelfPrivacy API answers for api.example.org at 127.0.0.1 ===",
                                          "=== 4. Verify the API token is accepted ===",
                                          "=== 5. Verify the app's Resource usage: the server's monitoring answers ==="]
          and o2.lstrip("\n").startswith("PASS domain=example.org lan-ip=127.0.0.1 SelfPrivacy API token=<64 chars>"), o2)
    check("…all passed: no summary on the screen; '# transport', the first heading and VERIFIED in the run's log",
          "VERIFIED" not in o2 and "# transport" not in o2 and "# transport = https-lan" in lg and "=== 1. required data present ===" in lg
          and "VERIFIED" in lg and TOKEN not in lg, f"{o2}\n--- log:\n{lg}")
    # req 218: the app's Resource usage
    plain = lambda o: o.replace("\033[31m", "").replace("\033[32m", "").replace("\033[0m", "")
    MON.update(mode="values", asked=0)
    rc, out = verify("example.org", good.server_address[1])
    check("req 218: the server's monitoring answers the app's Resource usage → PASS, VERIFIED",
          rc == 0 and "PASS (the API answers the app's CPU chart: 3 value(s)" in plain(out) and MON["asked"] == 1, out)
    MON.update(mode="down", asked=0)
    rc, out = verify("example.org", good.server_address[1])
    check("…monitoring off ('Prometheus is not running') → exit 4: only the resource usage failed, and it says what the app shows",
          rc == 4 and 'FAIL the server\'s monitoring does not run — the API says "Prometheus is not running"' in plain(out)
          and "Could not load resource usage data." in out and "VERIFIED, except the resource usage" in out
          and "PASS token accepted" in plain(out), out)
    MON.update(mode="late", asked=0)
    rc, out = verify("example.org", good.server_address[1])
    check("…no data for the first questions (Prometheus just started), then values → PASS", rc == 0 and MON["asked"] == 3, out)
    MON.update(mode="no-data", asked=0)
    rc, out = verify("example.org", good.server_address[1])
    check("…never any data in the time it is given → exit 4, with the API's own error",
          rc == 4 and "gave no values in 2 s — list index out of range" in out, out)
    MON.update(mode="down", asked=0)
    rc, out = verify("example.org", good.server_address[1], token="w" * 64)
    check("…a wrong token → exit 1, the resource usage not even asked (it needs the token)", rc == 1 and MON["asked"] == 0, out)
    MON.update(mode="values", asked=0)
    port = good.server_address[1]
    good.shutdown(); good.server_close()
    rc, out = verify("example.org", port)
    check("nothing answers → FAIL", rc == 1 and "no certificate" in out, out)
    other.shutdown()
print(f"\n{'all good' if not bad else str(bad) + ' problem(s)'}")
sys.exit(1 if bad else 0)
