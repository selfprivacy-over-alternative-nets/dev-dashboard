#!/usr/bin/env python3
"""Turn what was recorded into what the website plays (req 219) — re-timing nothing.

    python3 tools/rec_render.py term   --cast <file.cast> --out <dir> --name host   [--preview-seconds 40]
    python3 tools/rec_render.py screen --video <file.webm|.mp4> --out <dir> --name server [--preview-seconds 40] [--from <s>] [--to <s>]
    python3 tools/rec_render.py frames --list <file.frames> --dir <file.frames.d> --out <dir> --name server [--size 880x560]
    python3 tools/rec_render.py parts  --part <file>:<from>:<to> [--part …] --out <dir> --name app [--preview-seconds 40]

`term`   a terminal recording (tools/rec_term.py): agg draws its frames — every piece of output at the moment it came, no pause
         shortened (`--idle-time-limit` far above any wait) — and ffmpeg makes the video from them.
`screen` a recording of a screen (a video file): the same video, as H.264.
`frames` --list <file> --dir <folder>: the pictures tools/rec_vm.sh `film` took of the server's screen (about two a second;
         the list says when each was taken) — each on the screen from its moment to the next one's.
`parts`  --part <file>:<from>:<to> [--part …]: those stretches of screen recordings one after the other, as one video (the app:
         each of its flows from the moment its window is on the screen until it closes — the minutes in between, while the
         next one is built and no window is open, are not in the video; the page says so).
All write into <dir>:
    <name>.mp4            the whole recording at its own speed (constant frame rate, a keyframe every 2 s: the bar can be dragged)
    <name>.preview.gif    the whole recording again, small and sped up to about --preview-seconds: what plays inside the diagram
    <name>.poster.png     its last picture
and print one JSON line: {"mp4", "gif", "poster", "seconds", "width", "height", "speedup"}.
The preview is the only thing that is not at the recording's own speed; its factor is in that line and the page says it.
Needs agg (asciinema's GIF generator) and ffmpeg on PATH; without agg it is taken from nixpkgs (`nix shell nixpkgs#asciinema-agg`).
"""
import argparse, json, os, shutil, subprocess, sys

FPS = 10          # the video's frame rate: a terminal and a server's console change a few times a second at most
PREVIEW_W = 480
PREVIEW_FPS = 6


def run(cmd, **kw):
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, **kw)
    if p.returncode != 0:
        tail = "\n".join((p.stderr or p.stdout or "").strip().splitlines()[-12:])
        raise SystemExit("rec_render: %s failed (exit %d):\n%s" % (cmd[0], p.returncode, tail))
    return p.stdout


def agg_cmd():
    if shutil.which("agg"):
        return ["agg"]
    local = os.path.expanduser("~/.local/bin/agg")
    if os.access(local, os.X_OK):
        return [local]
    if shutil.which("nix"):
        return ["nix", "--extra-experimental-features", "nix-command flakes", "shell", "nixpkgs#asciinema-agg", "-c", "agg"]
    raise SystemExit("rec_render: agg is not installed and there is no nix to take it from (https://github.com/asciinema/agg)")


def probe(path):
    out = run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height:format=duration",
               "-of", "json", path])
    d = json.loads(out)
    s = d["streams"][0]
    return float(d["format"]["duration"]), int(s["width"]), int(s["height"])


def to_mp4(src, dst, extra_in=(), vf_head="", extra_out=()):
    """Constant frame rate, even sizes, a keyframe every 2 s. A GIF's own frame delays are applied while decoding it."""
    vf = (vf_head + "," if vf_head else "") + "fps=%d,scale=trunc(iw/2)*2:trunc(ih/2)*2:flags=lanczos,format=yuv420p" % FPS
    run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", *extra_in, "-i", src, "-vf", vf, "-an",
         "-c:v", "libx264", "-preset", "slow", "-crf", "25", "-tune", "animation", "-g", str(FPS * 2), "-keyint_min", str(FPS * 2),
         "-sc_threshold", "0", "-movflags", "+faststart", *extra_out, dst])


def preview(mp4, gif, seconds, want):
    """The whole video once more, sped up to about `want` seconds, small, as a GIF that loops."""
    speed = max(1.0, seconds / max(1.0, want))
    pal = gif + ".palette.png"
    vf = "setpts=PTS/%.6f,fps=%d,scale=%d:-2:flags=lanczos" % (speed, PREVIEW_FPS, PREVIEW_W)
    run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", mp4, "-vf", vf + ",palettegen=max_colors=64:stats_mode=diff", pal])
    run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", mp4, "-i", pal, "-lavfi",
         vf + " [x]; [x][1:v] paletteuse=dither=none:diff_mode=rectangle", "-loop", "0", gif])
    os.remove(pal)
    return speed


def poster(mp4, png, seconds):
    run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-ss", "%.3f" % max(0.0, seconds - 0.5), "-i", mp4, "-frames:v", "1",
         "-update", "1", png])


def finish(a, mp4):
    seconds, w, h = probe(mp4)
    gif = os.path.join(a.out, a.name + ".preview.gif")
    png = os.path.join(a.out, a.name + ".poster.png")
    speed = preview(mp4, gif, seconds, a.preview_seconds)
    poster(mp4, png, seconds)
    print(json.dumps({"mp4": os.path.basename(mp4), "gif": os.path.basename(gif), "poster": os.path.basename(png),
                      "seconds": round(seconds, 2), "width": w, "height": h, "speedup": round(speed, 2)}))


def term(a):
    os.makedirs(a.out, exist_ok=True)
    full = os.path.join(a.out, a.name + ".full.gif")
    mp4 = os.path.join(a.out, a.name + ".mp4")
    # every pause as long as it was (the default limit is 5 s); the last frame held 2 s
    run(agg_cmd() + ["--font-size", str(a.font_size), "--line-height", "1.3", "--theme", "asciinema", "--idle-time-limit", "1000000",
                     "--fps-cap", str(FPS), "--last-frame-duration", "2", "--no-loop", a.cast, full])
    to_mp4(full, mp4)
    os.remove(full)
    with open(a.cast, encoding="utf-8") as f:
        f.readline()
        last = None
        for line in f:
            last = line
    cast_seconds = json.loads(last)[0] if last else 0.0
    seconds, _, _ = probe(mp4)
    if abs(seconds - 2 - cast_seconds) > max(2.0, cast_seconds * 0.01):   # (the 2 s: the held last frame)
        raise SystemExit("rec_render: the video is %.1f s long, the recording %.1f s — re-timed somewhere; not kept" % (seconds - 2, cast_seconds))
    finish(a, mp4)


def screen(a):
    os.makedirs(a.out, exist_ok=True)
    mp4 = os.path.join(a.out, a.name + ".mp4")
    cut = []
    if a.start is not None:
        cut += ["-ss", "%.3f" % a.start]
    if a.to is not None:
        cut += ["-to", "%.3f" % a.to]
    to_mp4(a.video, mp4, extra_in=cut)
    finish(a, mp4)


def frames(a):
    """The pictures tools/rec_vm.sh `film` took of a screen, each shown from the moment it was taken until the next one."""
    os.makedirs(a.out, exist_ok=True)
    mp4 = os.path.join(a.out, a.name + ".mp4")
    looks = []
    with open(a.list, encoding="utf-8") as f:
        for line in f:
            t, _, name = line.strip().partition(" ")
            if name:
                looks.append((float(t), name))
    if len(looks) < 2:
        raise SystemExit("rec_render: %s holds %d picture(s) — nothing to make a video from" % (a.list, len(looks)))
    runs = []                                   # (picture, seconds it was on the screen)
    for i, (t, name) in enumerate(looks):
        nxt = looks[i + 1][0] if i + 1 < len(looks) else t + 0.5
        if runs and runs[-1][0] == name:
            runs[-1][1] += nxt - t
        else:
            runs.append([name, nxt - t])
    w, h = (int(x) for x in a.size.split("x"))
    size = {}
    for name in dict.fromkeys(r[0] for r in runs):
        src = os.path.join(os.path.abspath(a.dir), name)
        with open(src, "rb") as f:
            head = f.read(24)
        if head[:8] != b"\x89PNG\r\n\x1a\n":
            raise SystemExit("rec_render: %s is not a PNG picture" % src)
        size[name] = (int.from_bytes(head[16:20], "big"), int.from_bytes(head[20:24], "big"))
    # The frame: --size, made as tall as the tallest picture that is not wider (FR196: the installer's console is 880 × 560, the installed
    # system's 800 × 600 — both kept at their own pixels, so their letters stay one size); an even height (the video's colours need it).
    h = max([h] + [ph for pw, ph in size.values() if pw <= w]); h += h % 2
    # Every picture into that frame first, none stretched and none enlarged — a smaller one gets a black border, a larger one (the
    # firmware's) is made smaller: a picture of another size in the middle of the list makes ffmpeg start its filters again, and
    # the pictures before it are lost.
    fit = mp4 + ".fit.d"
    shutil.rmtree(fit, ignore_errors=True)
    path = {}
    for name in size:
        src = os.path.join(os.path.abspath(a.dir), name)
        if size[name] == (w, h):
            path[name] = src
            continue
        os.makedirs(fit, exist_ok=True)
        path[name] = os.path.join(fit, name)
        run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", src, "-vf",
             "scale='min(iw,%d)':'min(ih,%d)':force_original_aspect_ratio=decrease:flags=lanczos,pad=%d:%d:(ow-iw)/2:(oh-ih)/2:black" % (w, h, w, h),
             "-frames:v", "1", "-update", "1", path[name]])
    lst = mp4 + ".frames.txt"
    q = lambda x: x.replace("'", "'\\''")
    with open(lst, "w", encoding="utf-8") as f:
        for name, sec in runs:
            f.write("file '%s'\nduration %.3f\n" % (q(path[name]), sec))
        # (the last picture once more: without it its duration is not kept; with it the video runs on past the end — cut by -t below)
        f.write("file '%s'\n" % q(path[runs[-1][0]]))
    want = looks[-1][0] - looks[0][0] + 0.5
    to_mp4(lst, mp4, extra_in=["-f", "concat", "-safe", "0"], extra_out=["-t", "%.3f" % want])
    os.remove(lst)
    shutil.rmtree(fit, ignore_errors=True)
    seconds, _, _ = probe(mp4)
    if abs(seconds - want) > max(2.0, want * 0.01):
        raise SystemExit("rec_render: the video is %.1f s long, the pictures span %.1f s — re-timed somewhere; not kept" % (seconds, want))
    finish(a, mp4)


def parts(a):
    """Stretches of screen recordings, one after the other, as one video (the app's flows: each from the moment its window is on
    the screen until it closes). --part FILE:FROM:TO, seconds in that file."""
    os.makedirs(a.out, exist_ok=True)
    mp4 = os.path.join(a.out, a.name + ".mp4")
    ins = []
    for spec in a.part:
        f, start, end = spec.rsplit(":", 2)
        ins += ["-ss", "%.3f" % float(start), "-to", "%.3f" % float(end), "-i", f]
    n = len(a.part)
    fc = "".join("[%d:v]" % i for i in range(n)) + "concat=n=%d:v=1:a=0,fps=%d,scale=trunc(iw/2)*2:trunc(ih/2)*2:flags=lanczos,format=yuv420p[v]" % (n, FPS)
    run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", *ins, "-filter_complex", fc, "-map", "[v]", "-an",
         "-c:v", "libx264", "-preset", "slow", "-crf", "24", "-g", str(FPS * 2), "-keyint_min", str(FPS * 2),
         "-sc_threshold", "0", "-movflags", "+faststart", mp4])
    finish(a, mp4)


def main():
    ap = argparse.ArgumentParser(description="Render a recording into the video, the small preview and the poster the website shows.")
    sub = ap.add_subparsers(dest="what", required=True)
    t = sub.add_parser("term")
    t.add_argument("--cast", required=True)
    t.add_argument("--font-size", type=int, default=15)
    s = sub.add_parser("screen")
    s.add_argument("--video", required=True)
    s.add_argument("--from", dest="start", type=float)
    s.add_argument("--to", type=float)
    j = sub.add_parser("parts")
    j.add_argument("--part", action="append", required=True, metavar="FILE:FROM:TO")
    fr = sub.add_parser("frames")
    fr.add_argument("--list", required=True)
    fr.add_argument("--dir", required=True)
    fr.add_argument("--size", default="1280x800")   # (the least: taller when a picture no wider is taller; tools/record.py gives 880x560)
    for p in (t, s, j, fr):
        p.add_argument("--out", required=True)
        p.add_argument("--name", required=True)
        p.add_argument("--preview-seconds", type=float, default=40)
    a = ap.parse_args()
    {"term": term, "screen": screen, "parts": parts, "frames": frames}[a.what](a)


if __name__ == "__main__":
    main()
