#!/usr/bin/env python3
"""A made-up name is in no DNS. This names it for ONE program, without root and without touching this computer's hosts file:

  rec_forward.py --under example.org=<address> --port-file <file> [--log <file>]

listens on 127.0.0.1 (a free port, written to --port-file) as an HTTP proxy that knows one request, CONNECT. A connection asked
for `example.org:<port>` or `<anything>.example.org:<port>` is taken to <address>:<port>; a connection to any other name goes
where it was asked to go. The bytes pass as they are: TLS stays between the program and the server, the forwarder reads none
of it. The program is pointed at it by `https_proxy=http://127.0.0.1:<port>` in front of its command (Dart's HttpClient, curl
and most others follow that). It ends on SIGTERM.

Why not a hosts file in a mount namespace of the program's own (`unshare -Urm`)? Ubuntu's AppArmor refuses a user namespace to
a program started from a plain terminal or a systemd unit ("write failed /proc/self/uid_map"): it worked only inside VS Code.
"""
import argparse
import select
import socket
import socketserver
import sys
import threading
import time

LOCK = threading.Lock()


def where(host, under):
    """The address a connection to `host` is taken to, or None: where it was asked to go."""
    h = host.lower().rstrip(".")
    for name, addr in under:
        if h == name or h.endswith("." + name):
            return addr
    return None


def target(line):
    """'CONNECT host:port HTTP/1.1' → (host, port), or None."""
    parts = line.split()
    if len(parts) != 3 or parts[0].upper() != "CONNECT" or not parts[2].startswith("HTTP/"):
        return None
    host, sep, port = parts[1].rpartition(":")
    if not sep or not port.isdigit() or not 0 < int(port) < 65536 or not host:
        return None
    return host.strip("[]"), int(port)


class Handler(socketserver.BaseRequestHandler):
    def note(self, text):
        if self.server.log:
            with LOCK:
                with open(self.server.log, "a") as f:
                    f.write("%s %s\n" % (time.strftime("%H:%M:%S"), text))

    def handle(self):
        c = self.request
        c.settimeout(20)
        head = b""
        try:
            while b"\r\n\r\n" not in head and len(head) < 16384:
                got = c.recv(4096)
                if not got:
                    return
                head += got
        except OSError:
            return
        first = head.split(b"\r\n", 1)[0].decode("latin-1")
        t = target(first)
        if t is None:
            self.note("refused: %r" % first[:80])
            c.sendall(b"HTTP/1.1 405 Method Not Allowed\r\nAllow: CONNECT\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
            return
        host, port = t
        to = where(host, self.server.under)
        try:
            s = socket.create_connection((to or host, port), timeout=15)
        except OSError as e:
            self.note("CONNECT %s:%d — %s: no connection (%s)" % (host, port, "the named server" if to else "as asked", e))
            c.sendall(b"HTTP/1.1 502 Bad Gateway\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
            return
        self.note("CONNECT %s:%d — %s" % (host, port, "to the named server" if to else "as asked"))
        with s:
            c.sendall(b"HTTP/1.1 200 Connection established\r\n\r\n")
            rest = head.split(b"\r\n\r\n", 1)[1]
            if rest:
                s.sendall(rest)
            c.settimeout(None)
            s.settimeout(None)
            both = [c, s]
            while True:
                try:
                    ready, _, _ = select.select(both, [], [], 600)
                except (OSError, ValueError):
                    return
                if not ready:
                    return                      # ten minutes without a byte either way: let go
                for a in ready:
                    b = s if a is c else c
                    try:
                        data = a.recv(65536)
                        if not data:
                            return
                        b.sendall(data)
                    except OSError:
                        return


class Server(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


def main(argv=None):
    ap = argparse.ArgumentParser(description="Name a made-up domain for one program (an HTTP CONNECT forwarder on 127.0.0.1).")
    ap.add_argument("--under", action="append", required=True, metavar="NAME=ADDRESS", help="NAME and every name under it is at ADDRESS")
    ap.add_argument("--port-file", required=True, help="the port it listens on is written here, once it listens")
    ap.add_argument("--log", help="one line per connection: the name asked for and where it went (never an address)")
    a = ap.parse_args(argv)
    under = []
    for u in a.under:
        name, sep, addr = u.partition("=")
        if not sep or not name or not addr:
            ap.error("--under takes NAME=ADDRESS, not %r" % u)
        under.append((name.lower().strip("."), addr))
    srv = Server(("127.0.0.1", 0), Handler)
    srv.under, srv.log = under, a.log
    with open(a.port_file, "w") as f:
        f.write("%d\n" % srv.server_address[1])
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
