#!/usr/bin/env python3
"""Record a real terminal session as text, typing what a user types (req 219).

    python3 tools/rec_term.py --out <file.cast> --plan <plan.json> [--cols 110] [--rows 32] [--cwd <dir>] [--timeout <s>]

A real bash runs in a pseudo-terminal of a fixed size; the plan's commands are typed into it one character at a time, the plan's
answers are typed when the program asks its question, and every byte the terminal receives is written, with the moment it came,
to an asciicast v2 file (one JSON line per piece of output: `[seconds, "o", "text"]`). Nothing is added, left out or re-timed:
what the recording shows is what the program printed, when it printed it. `tools/rec_render.py` turns the file into a GIF and a
video; the text file itself is what a check can read (a real value in it is found by `scan_sensitive.py`, as in any other file).

The plan (JSON):
    {"commands": ["./dash run install --to-usb … --domain example.org"],      typed at the prompt, in this order
     "answers":  [{"expect": "<regex>", "send": "<text>", "enter": true,     typed when the regex shows in the output since the
                   "max": 3, "wait": 1.2, "hidden": false, "name": "…"}],     last answer; `max` = how often it may be given
                 {"expect": "<regex>", "run": ["program", "arg"], "name": …}], a thing done BY HAND at that moment (the stick taken
                                                                               out of the server): the program is started, nothing is typed
     "marks":    ["^== (.*) ==$"],                                            lines kept, with their moment, as the video's chapters
     "env": {"SP_COLOR": "1"}, "prompt": "$ ", "idle_exit": 5}

Beside the recording it writes `<file>.marks.json`: when each command was typed and how it ended (its exit status, from the
prompt), every line a `marks` regex found, every answer given (an answer marked `hidden` is named, never written) and every thing
done by hand. An answer asked for more often than its `max` stops the recording (exit 3): a program that asks again without end
must not fill the disk — or the memory (dash asks again by design; 2026-12-10, a test that kept answering reached 26 GB).

Exit status: 0 = every command was typed and ended (their own exit statuses are in the marks file), 2 = bad arguments,
3 = an answer was asked for too often, 4 = the time or the size limit was reached, 5 = the shell ended before the plan did.
"""
import argparse, codecs, errno, fcntl, json, os, pty, re, select, signal, struct, sys, termios, time

OSC_PROMPT = re.compile(r"\x1b\]9999;sp-rec-prompt=(\d+)\x07")
OSC_PART = re.compile(r"\x1b(\](9(9(9(9(;[^\x07]*)?)?)?)?)?)?$")        # the start of our mark at the end of a piece of output
ANSI = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]|\x1b\][^\x07\x1b]*(\x07|\x1b\\)|\x1b[@-Z\\-_]|\r")
MAX_BYTES = 300 * 1024 * 1024


def plain(text):
    return ANSI.sub("", text)


class Recorder:
    def __init__(self, a, plan):
        self.a, self.plan = a, plan
        self.t0 = None
        self.out = None
        self.size = 0
        self.flushed = 0.0
        self.unflushed = False
        self.dec = codecs.getincrementaldecoder("utf-8")("replace")
        self.carry = ""            # the start of our prompt mark, cut by the end of a read
        self.tail = ""             # plain output since the last answer (what the answers' regexes look at)
        self.line = ""             # the plain line being printed (for the marks)
        self.prompts = []          # exit statuses, in the order the prompt came back
        self.marks = {"commands": [], "lines": [], "answers": [], "hands": []}
        self.children = []
        self.answers = [dict(x, given=0, rx=re.compile(x["expect"], re.S)) for x in plan.get("answers", [])]
        self.mark_rx = [re.compile(m) for m in plan.get("marks", [])]
        self.fd = self.pid = None
        self.ended = None

    def now(self):
        return time.monotonic() - self.t0

    def event(self, text):
        if not text:
            return
        line = json.dumps([round(self.now(), 6), "o", text], ensure_ascii=False)
        self.out.write(line + "\n")
        self.size += len(line) + 1
        self.unflushed = True
        self.flush()
        if self.size > MAX_BYTES:
            raise Stop(4, "the recording grew past %d MB" % (MAX_BYTES // 1048576))

    def flush(self):
        """A recording can be read while it is made: what was printed is in the file half a second later — also the last
        line before a silence (a question that waits for its answer)."""
        if self.unflushed and time.monotonic() - self.flushed > 0.5:
            self.out.flush()
            self.flushed = time.monotonic()
            self.unflushed = False

    def take(self, data):
        """Output from the terminal: kept (without our own prompt mark), and looked at."""
        text = self.carry + self.dec.decode(data)
        self.carry = ""
        m = OSC_PART.search(text)
        if m and m.group(0) and not OSC_PROMPT.search(m.group(0)):
            self.carry, text = m.group(0), text[: m.start()]
        for m in OSC_PROMPT.finditer(text):
            self.prompts.append(int(m.group(1)))
        text = OSC_PROMPT.sub("", text)
        if not text:
            return
        self.event(text)
        p = plain(text)
        self.tail = (self.tail + p)[-20000:]
        t = self.now()
        for ch in p:
            if ch == "\n":
                for rx in self.mark_rx:
                    m = rx.search(self.line)
                    if m:
                        self.marks["lines"].append({"t": round(t, 3), "text": (m.group(1) if m.groups() else m.group(0)).strip()})
                        break
                self.line = ""
            else:
                self.line += ch

    def pump(self, seconds):
        """Read what the terminal prints for `seconds` (0 = only what is there now). False once the shell is gone."""
        end = time.monotonic() + seconds
        while True:
            left = max(0.0, end - time.monotonic())
            try:
                r, _, _ = select.select([self.fd], [], [], min(left, 0.05))
            except InterruptedError:
                continue
            if r:
                try:
                    data = os.read(self.fd, 65536)
                except OSError as e:
                    if e.errno == errno.EIO:
                        data = b""
                    else:
                        raise
                if not data:
                    return False
                self.take(data)
            elif self.out:
                self.flush()
            if self.now() > self.a.timeout:
                raise Stop(4, "the recording took longer than %d s" % self.a.timeout)
            if time.monotonic() >= end and not r:
                return True

    def type(self, text, enter=True, fast=False):
        for ch in text:
            os.write(self.fd, ch.encode())
            if not self.pump(0.012 if fast else (0.11 if ch == " " else 0.055)):
                return False
        if enter:
            if not self.pump(0.45):
                return False
            os.write(self.fd, b"\r")
        return True

    def answer_due(self):
        for x in self.answers:
            if x["rx"].search(self.tail):
                return x
        return None

    def give(self, x):
        x["given"] += 1
        name = x.get("name") or x["expect"]
        if x["given"] > int(x.get("max", 3)):
            raise Stop(3, "asked %d times for %r — the answer is not taken; stopping instead of answering without end" % (x["given"], name))
        self.tail = ""
        if not self.pump(float(x.get("wait", 1.2))):
            return False
        if x.get("run"):                                # done by hand at this moment: started, not waited for, nothing typed
            import subprocess
            self.marks["hands"].append({"t": round(self.now(), 3), "name": name})
            self.children.append(subprocess.Popen(x["run"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
            return True
        self.marks["answers"].append({"t": round(self.now(), 3), "name": name,
                                      "typed": "(hidden)" if x.get("hidden") else x["send"]})
        return self.type(x["send"], enter=x.get("enter", True), fast=bool(x.get("hidden")))

    def run(self):
        a, plan = self.a, self.plan
        env = {k: v for k, v in os.environ.items() if k in ("PATH", "HOME", "USER", "LOGNAME", "LANG", "LC_ALL", "XDG_RUNTIME_DIR",
                                                                "DBUS_SESSION_BUS_ADDRESS", "NIX_PATH", "NIX_PROFILES", "NIX_SSL_CERT_FILE", "TMPDIR")}
        env.update({"TERM": "xterm-256color", "COLORTERM": "truecolor", "SHELL": "/bin/bash", "COLUMNS": str(a.cols), "LINES": str(a.rows),
                    "PS1": r"\[\e]9999;sp-rec-prompt=$?\a\]" + plan.get("prompt", "$ "), "PS2": "> ",
                    "HISTFILE": "/dev/null", "PROMPT_COMMAND": "", "BASH_SILENCE_DEPRECATION_WARNING": "1"})
        env.update({k: str(v) for k, v in plan.get("env", {}).items()})
        self.pid, self.fd = pty.fork()
        if self.pid == 0:
            try:
                fcntl.ioctl(0, termios.TIOCSWINSZ, struct.pack("HHHH", a.rows, a.cols, 0, 0))
                os.chdir(a.cwd)
                os.execvpe("bash", ["bash", "--noprofile", "--norc", "-i"], env)
            finally:
                os._exit(127)
        fcntl.ioctl(self.fd, termios.TIOCSWINSZ, struct.pack("HHHH", a.rows, a.cols, 0, 0))
        self.t0 = time.monotonic()
        started = time.time()
        os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
        self.out = open(a.out, "w", encoding="utf-8")
        head = {"version": 2, "width": a.cols, "height": a.rows, "timestamp": int(started),
                "env": {"TERM": "xterm-256color", "SHELL": "/bin/bash"}}
        if plan.get("title"):
            head["title"] = plan["title"]
        self.out.write(json.dumps(head) + "\n")
        code, why = 0, ""
        try:
            alive = self.wait_prompt(0, 30)
            for i, cmd in enumerate(plan.get("commands", [])):
                if not alive:
                    raise Stop(5, "the shell ended before command %d" % (i + 1))
                self.tail = ""
                self.pump(float(plan.get("before", 0.8)))
                c = {"t": round(self.now(), 3), "cmd": cmd}
                self.marks["commands"].append(c)
                self.type(cmd, enter=True)
                alive = self.wait_prompt(i + 1, None)
                c["end"] = round(self.now(), 3)
                c["exit"] = self.prompts[i + 1] if len(self.prompts) > i + 1 else None
            if alive:
                self.pump(float(plan.get("idle_exit", 3)))
        except Stop as s:
            code, why = s.code, s.why
        finally:
            self.close()
        self.marks.update({"started": started, "seconds": round(self.now(), 3), "cols": a.cols, "rows": a.rows,
                           "ended": {"code": code, "why": why}})
        with open(a.out + ".marks.json", "w", encoding="utf-8") as f:
            json.dump(self.marks, f, indent=1, ensure_ascii=False)
            f.write("\n")
        if why:
            print("rec_term: " + why, file=sys.stderr)
        return code

    def wait_prompt(self, n, limit):
        """Pump, answering questions, until the prompt has come back n+1 times. False = the shell ended."""
        end = None if limit is None else time.monotonic() + limit
        while len(self.prompts) <= n:
            if not self.pump(0.1):
                return False
            x = self.answer_due()
            if x is not None and not self.give(x):
                return False
            if end is not None and time.monotonic() > end:
                raise Stop(5, "no prompt from the shell")
        return True

    def close(self):
        try:
            os.write(self.fd, b"\x04")
        except OSError:
            pass
        end = time.monotonic() + 3
        while time.monotonic() < end:
            try:
                pid, _ = os.waitpid(self.pid, os.WNOHANG)
            except ChildProcessError:
                break
            if pid:
                break
            time.sleep(0.1)
        else:
            for sig in (signal.SIGHUP, signal.SIGTERM, signal.SIGKILL):
                try:
                    os.killpg(os.getpgid(self.pid), sig)
                except (ProcessLookupError, PermissionError):
                    break
                time.sleep(0.5)
        try:
            os.close(self.fd)
        except OSError:
            pass
        if self.out:
            self.out.close()
        for c in self.children:
            try:
                c.wait(timeout=60)
            except Exception:
                c.kill()


class Stop(Exception):
    def __init__(self, code, why):
        super().__init__(why)
        self.code, self.why = code, why


def main():
    ap = argparse.ArgumentParser(description="Record a real terminal session as an asciicast, typing the plan's commands and answers.")
    ap.add_argument("--out", required=True, help="the .cast file to write (its marks go to <out>.marks.json)")
    ap.add_argument("--plan", required=True, help="the plan (JSON): commands, answers, marks, env")
    ap.add_argument("--cols", type=int, default=110)
    ap.add_argument("--rows", type=int, default=32)
    ap.add_argument("--cwd", default=".")
    ap.add_argument("--timeout", type=int, default=3 * 3600, help="seconds after which the recording stops (exit 4)")
    a = ap.parse_args()
    try:
        with open(a.plan, encoding="utf-8") as f:
            plan = json.load(f)
    except (OSError, ValueError) as e:
        print("rec_term: the plan %s cannot be read: %s" % (a.plan, e), file=sys.stderr)
        return 2
    if not plan.get("commands"):
        print("rec_term: the plan names no command to type", file=sys.stderr)
        return 2
    return Recorder(a, plan).run()


if __name__ == "__main__":
    sys.exit(main())
