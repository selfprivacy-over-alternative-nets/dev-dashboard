#!/usr/bin/env python3
"""req 219: `./dash serve` hands out PARTS of a file (a video's bar can be dragged) — tools/range_http.py, without a browser.

    python3 tools/test_range_http.py
"""
import http.client, http.server, os, sys, tempfile, threading

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tools.range_http import RangeRequestMixin   # noqa: E402

bad = 0


def ok(what, cond, got=""):
    global bad
    print(("ok   " if cond else "FAIL ") + what + ("" if cond else "  → " + str(got)))
    bad += 0 if cond else 1


with tempfile.TemporaryDirectory() as d:
    body = bytes(range(256)) * 40          # 10240 bytes, every position known
    with open(os.path.join(d, "v.mp4"), "wb") as f:
        f.write(body)

    class H(RangeRequestMixin, http.server.SimpleHTTPRequestHandler):
        def __init__(self, *a, **k):
            super().__init__(*a, directory=d, **k)

        def log_message(self, *a):
            pass

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    def get(rng=None, path="/v.mp4", method="GET"):
        c = http.client.HTTPConnection("127.0.0.1", srv.server_address[1], timeout=10)
        c.request(method, path, headers={"Range": rng} if rng else {})
        r = c.getresponse()
        data = r.read()
        c.close()
        return r, data

    r, data = get()
    ok("the whole file: 200, all of it, and it says parts can be asked for", r.status == 200 and data == body and r.getheader("Accept-Ranges") == "bytes", (r.status, len(data), r.getheader("Accept-Ranges")))
    r, data = get("bytes=100-199")
    ok("bytes=100-199: 206, those 100 bytes, Content-Range says which", r.status == 206 and data == body[100:200] and r.getheader("Content-Range") == "bytes 100-199/10240" and r.getheader("Content-Length") == "100", (r.status, len(data), r.getheader("Content-Range")))
    r, data = get("bytes=10000-")
    ok("bytes=10000-: from there to the end", r.status == 206 and data == body[10000:] and r.getheader("Content-Range") == "bytes 10000-10239/10240", (r.status, len(data), r.getheader("Content-Range")))
    r, data = get("bytes=-40")
    ok("bytes=-40: the last 40 bytes", r.status == 206 and data == body[-40:], (r.status, len(data)))
    r, data = get("bytes=0-99999")
    ok("an end past the file: up to its last byte", r.status == 206 and data == body and r.getheader("Content-Range") == "bytes 0-10239/10240", (r.status, len(data), r.getheader("Content-Range")))
    r, data = get("bytes=20000-")
    ok("a start past the file: 416, nothing", r.status == 416 and data == b"" and r.getheader("Content-Range") == "bytes */10240", (r.status, len(data), r.getheader("Content-Range")))
    r, data = get("bytes=5-1")
    ok("an end before its start: 416", r.status == 416, r.status)
    r, data = get("bytes=0-9,20-29")
    ok("two ranges at once (never asked by a browser's video): the whole file, plainly", r.status == 200 and data == body, (r.status, len(data)))
    r, data = get("bytes=0-9", path="/nope.mp4")
    ok("a file that is not there: 404", r.status == 404, r.status)
    r, data = get("bytes=0-9", path="/")
    ok("a folder: its list, as before", r.status == 200 and b"v.mp4" in data, r.status)
    r, data = get("bytes=100-199", method="HEAD")
    ok("HEAD with a range: 206 and no body", r.status == 206 and data == b"" and r.getheader("Content-Length") == "100", (r.status, len(data)))
    srv.shutdown()

print("\nall good" if not bad else "\n%d problem(s)" % bad)
sys.exit(1 if bad else 0)
