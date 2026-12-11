"""runlog — what a tool shows on the screen during an install line, and what it keeps for the run's log (requirements.md req 216).

dash opens ONE log per install line and names it at the top of the screen; it hands the log's path to the tools it starts as
SP_RUN_LOG. A tool started that way shows the short version on the screen (the brief mode: what it checked, ✓ or ✗) and writes
the whole of it into that file — every explanation, every value. Without SP_RUN_LOG (a tool run by itself, a test) nothing
changes: everything is shown, as before.

    import runlog
    runlog.brief()            # True when dash gave a run log: show the short version
    runlog.keep(text)         # the text into the run's log only (nothing without a run log)
    runlog.say(text, out)     # the text on the screen (out) and into the run's log
    runlog.detail(text, out)  # brief: into the run's log only; else on the screen, as before
"""
import os
import re
import sys

_ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")


def path():
    return os.environ.get("SP_RUN_LOG") or None


def brief():
    return bool(path())


def keep(text):
    p = path()
    if not p:
        return
    with open(p, "a", encoding="utf-8") as f:   # (dash's own lines go to the same file, before and after: appended, never truncated)
        for line in str(text).split("\n"):
            f.write(_ANSI.sub("", line).rstrip() + "\n")


def say(text, out=None):
    print(text, file=out or sys.stdout)
    if out in (None, sys.stdout):   # (a test's buffer is not the screen: nothing of it into a log)
        keep(text)


def detail(text, out=None):
    if brief():
        keep(text)
    else:
        print(text, file=out or sys.stdout)


class LogOnly:
    """A file to print to that goes into the run's log only: a part a tool shows in full elsewhere, kept here whole."""

    def __init__(self):
        self._part = ""

    def write(self, s):
        self._part += s
        while "\n" in self._part:
            line, self._part = self._part.split("\n", 1)
            keep(line)
        return len(s)

    def flush(self):
        pass
