#!/usr/bin/env python3
"""A stand-in for a Tor client's SOCKS port, for app tests on a network that keeps Tor out (req 214).

  python3 tools/onion_socks_standin.py --listen 127.0.0.1:<port> --map <x>.onion=<host>:<port> [--map …]

It hands each mapped .onion name (port 443) to its address, the server's onion web server reached over an SSH forward.
That is what Tor does at the end of an onion connection: it hands the connection to the service's target, on the server
the onion's web server on 127.0.0.1:7443 / :7444. Any other name or address is refused, as Tor refuses an onion it cannot
reach. So nothing goes to the internet.

It is NOT the Tor network. The onion service's descriptor, its introduction and rendezvous points and the circuits are not
in a test that uses it. What it does test is everything of ours: the app takes the onion route, speaks SOCKS5 with the
onion's name, and the onion's own web server (its certificate, its name) answers.
"""
import argparse
import asyncio


def short(name):
    return f"{name[:8]}…{name[-12:]}" if name.endswith(".onion") and len(name) > 30 else name


async def pipe(src, dst):
    try:
        while data := await src.read(65536):
            dst.write(data)
            await dst.drain()
    except (ConnectionError, asyncio.CancelledError):
        pass
    finally:
        try:
            dst.close()
        except Exception:
            pass


def reply(code):
    # VER 5, REP, RSV, ATYP 1 (IPv4), BND.ADDR 0.0.0.0, BND.PORT 0
    return bytes([5, code, 0, 1]) + bytes(6)


async def handle(reader, writer, mapping):
    try:
        ver, n = await reader.readexactly(2)
        methods = await reader.readexactly(n)
        if ver != 5 or 0 not in methods:  # only "no authentication", as Tor's SOCKS port
            writer.write(b"\x05\xff")
            await writer.drain()
            writer.close()
            return
        writer.write(b"\x05\x00")
        await writer.drain()
        _, cmd, _, atyp = await reader.readexactly(4)
        if atyp == 1:
            host = ".".join(str(b) for b in await reader.readexactly(4))
        elif atyp == 3:
            raw = await reader.readexactly((await reader.readexactly(1))[0])
            # as Tor reads it, a C string: the app's SOCKS library sends the name with a NUL at its end
            host = raw.split(b"\0", 1)[0].decode("ascii", "replace").lower()
        elif atyp == 4:
            host = (await reader.readexactly(16)).hex()
        else:
            writer.close()
            return
        port = int.from_bytes(await reader.readexactly(2), "big")
        target = mapping.get((host, port)) if cmd == 1 else None
        if target is None:
            writer.write(reply(4 if cmd == 1 else 7))  # host unreachable / command not supported
            await writer.drain()
            writer.close()
            print(f"refused   {short(host)}:{port}", flush=True)
            return
        try:
            r2, w2 = await asyncio.open_connection(*target)
        except OSError as e:
            writer.write(reply(4))
            await writer.drain()
            writer.close()
            print(f"no answer {short(host)}:{port} at {target[0]}:{target[1]}: {e}", flush=True)
            return
        writer.write(reply(0))
        await writer.drain()
        print(f"handed    {short(host)}:{port} to {target[0]}:{target[1]}", flush=True)
        await asyncio.gather(pipe(reader, w2), pipe(r2, writer))
    except (asyncio.IncompleteReadError, ConnectionError):
        pass


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--listen", required=True, help="127.0.0.1:<port>")
    ap.add_argument("--map", action="append", default=[], help="<x>.onion=<host>:<port>, for the onion's port 443")
    a = ap.parse_args()
    mapping = {}
    for m in a.map:
        name, _, to = m.partition("=")
        host, _, port = to.rpartition(":")
        if not name.endswith(".onion") or not host or not port.isdigit():
            ap.error(f"--map {m}: want <x>.onion=<host>:<port>")
        mapping[(name.lower(), 443)] = (host, int(port))
    lhost, _, lport = a.listen.rpartition(":")

    async def serve():
        srv = await asyncio.start_server(lambda r, w: handle(r, w, mapping), lhost, int(lport))
        print(f"a stand-in for a Tor client at {a.listen}, NOT the Tor network: "
              + ", ".join(f"{short(n)} -> {h}:{p}" for (n, _), (h, p) in mapping.items()), flush=True)
        async with srv:
            await srv.serve_forever()

    try:
        asyncio.run(serve())
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
