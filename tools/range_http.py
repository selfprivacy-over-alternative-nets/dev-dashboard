"""Parts of a file over HTTP (req 219): what a browser asks for when a video's bar is dragged.

Python's `http.server` answers `Range: bytes=a-b` with the whole file; Chromium then cannot move in a video at all — its position
jumps back to the start. `RangeRequestMixin` in front of `SimpleHTTPRequestHandler` answers 206 with that part of the file (one
range; anything else gets the plain answer), and says `Accept-Ranges: bytes` on every file. `./dash serve` uses it, with one thread
per request: a browser holds a video's connection open while it plays, which must not keep the page's other files waiting.
"""
import os
import re

_RANGE = re.compile(r"bytes=(\d*)-(\d*)")


class RangeRequestMixin:
    _range_left = None

    def send_head(self):
        self._range_left = None
        m = _RANGE.fullmatch((self.headers.get("Range") or "").strip())
        path = self.translate_path(self.path)
        if not m or not (m.group(1) or m.group(2)) or not os.path.isfile(path):
            return super().send_head()
        size = os.path.getsize(path)
        if m.group(1):
            start, end = int(m.group(1)), (int(m.group(2)) if m.group(2) else size - 1)
        else:                                   # bytes=-N: the last N bytes
            start, end = max(0, size - int(m.group(2))), size - 1
        end = min(end, size - 1)
        if start > end:
            self.send_response(416)
            self.send_header("Content-Range", "bytes */%d" % size)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return None
        try:
            f = open(path, "rb")
        except OSError:
            return super().send_head()
        f.seek(start)
        self.send_response(206)
        self.send_header("Content-Type", self.guess_type(path))
        self.send_header("Content-Range", "bytes %d-%d/%d" % (start, end, size))
        self.send_header("Content-Length", str(end - start + 1))
        self.send_header("Last-Modified", self.date_time_string(os.path.getmtime(path)))
        self.end_headers()
        self._range_left = end - start + 1
        return f

    def end_headers(self):
        if self.command in ("GET", "HEAD"):
            self.send_header("Accept-Ranges", "bytes")
        super().end_headers()

    def copyfile(self, source, outputfile):
        left, self._range_left = self._range_left, None
        try:
            if left is None:
                return super().copyfile(source, outputfile)
            while left > 0:
                buf = source.read(min(65536, left))
                if not buf:
                    break
                outputfile.write(buf)
                left -= len(buf)
        except (BrokenPipeError, ConnectionResetError):
            pass                                # the browser has what it wanted of this part (a bar dragged on)
