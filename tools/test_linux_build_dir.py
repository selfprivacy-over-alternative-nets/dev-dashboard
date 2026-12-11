#!/usr/bin/env python3
"""Tests that the app's Linux build dir is started clean when CMake configured it with another C++ compiler than the
one a build will run (req 180: dash's L3 run in the app flake's `.#linux` shell; req 199: `./dash app` with the system
Flutter) — without the app, Flutter, Nix or a box: a made-up app dir with made-up CMake caches, and `flutter` stood in
for. Writes only in a temporary folder of its own.
  python3 tools/test_linux_build_dir.py ./dash"""
import contextlib, json, importlib.machinery, importlib.util, io, os, re, sys, tempfile, types

sys.dont_write_bytecode = True   # no __pycache__ next to dash
path = sys.argv[1] if len(sys.argv) > 1 else "./dash"
loader = importlib.machinery.SourceFileLoader("dash", path)
spec = importlib.util.spec_from_loader("dash", loader)
d = importlib.util.module_from_spec(spec)
loader.exec_module(d)

ok = True
HOST = "/usr/bin/clang++"
NIX = "/nix/store/00000000000000000000000000000000-clang-wrapper-21.1.8/bin/clang++"   # made up


def check(name, cond, extra=""):
    global ok
    ok &= bool(cond)
    print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if extra else ""))


def app_with(caches):
    """A made-up app dir: pubspec.yaml, and per {"x64/debug": compiler or None} a CMakeCache.txt (None = a cache
    that names no compiler) plus a file of the build next to it."""
    app = tempfile.mkdtemp(dir=TMP)
    open(os.path.join(app, "pubspec.yaml"), "w").write("name: selfprivacy\n")
    for sub, cxx in caches.items():
        bd = os.path.join(app, "build", "linux", *sub.split("/"))
        os.makedirs(os.path.join(bd, "bundle"))
        lines = ["CMAKE_BUILD_TYPE:STRING=Debug"] + ([f"CMAKE_CXX_COMPILER:FILEPATH={cxx}"] if cxx else [])
        open(os.path.join(bd, "CMakeCache.txt"), "w").write("\n".join(lines) + "\n")
        open(os.path.join(bd, "bundle", "selfprivacy"), "w").write("")
    return app


def clear(app, cxx, whose="this computer's"):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        msg = d.clear_stale_linux_build(app, cxx, whose)
    return msg, out.getvalue(), os.path.isdir(os.path.join(app, "build", "linux"))


with tempfile.TemporaryDirectory() as TMP:
    print("== 1. the build dir is kept when it was configured with the compiler this build runs")
    msg, out, there = clear(app_with({"x64/debug": HOST}), HOST)
    check("system Flutter after a system build: kept, nothing said", there and msg is None and out == "")
    msg, out, there = clear(app_with({"x64/debug": NIX}), NIX, "this shell's")
    check("L3 run after an L3 run: kept", there and msg is None)
    msg, out, there = clear(app_with({}), HOST)
    check("no build dir: nothing to do", msg is None and not there)

    print("== 2. it is removed when another toolchain configured it — the one this request was about")
    app = app_with({"x64/debug": NIX})
    msg, out, there = clear(app, HOST)
    check("system Flutter after an L3 run: build/linux removed", not there)
    check("…and the app dir itself stays", os.path.isfile(os.path.join(app, "pubspec.yaml")))
    check("the message names the cache, both compilers and whose", msg and all(s in out for s in (
        "build/linux/x64/debug/CMakeCache.txt", NIX, f"this computer's {HOST}", "removing build/linux")), out.strip())
    msg, out, there = clear(app_with({"x64/debug": HOST}), NIX, "this shell's")
    check("L3 run after a system Flutter build (req 180): removed", not there and f"this shell's {NIX}" in out)
    msg, out, there = clear(app_with({"x64/debug": HOST, "x64/release": NIX}), HOST)
    check("one stale cache among several (another mode): the whole build/linux goes", not there and "x64/release" in out)

    print("== 3. not knowing the compiler: any cache is stale, and a cache that names none does not crash")
    msg, out, there = clear(app_with({"x64/debug": HOST}), "")
    check("no clang++ found: removed, and it says so", not there and "clang++ (none found)" in out)
    try:
        msg, out, there = clear(app_with({"x64/debug": None}), "")
        check("a cache without CMAKE_CXX_COMPILER, no clang++: removed, no crash", not there and "no compiler it names" in out)
    except Exception as e:   # the code this replaced in the L3 run raised AttributeError here
        check("a cache without CMAKE_CXX_COMPILER, no clang++: removed, no crash", False, repr(e))
    msg, out, there = clear(app_with({"x64/debug": None}), HOST)
    check("a cache without CMAKE_CXX_COMPILER, clang++ known: kept (as before)", there and msg is None)

    print("== 4. `./dash app` clears it before Flutter builds, then builds the app (req 217: flutter build linux --debug) and starts it")
    saved = (d._flutter_app_dir, d.shutil.which, d.subprocess.run, d.api_token_accepted)
    try:
        for cached, gone in ((NIX, True), (HOST, False)):
            app = app_with({"x64/debug": cached})
            seen = {}

            def fake_run(argv, cwd=None, **kw):
                if argv[:3] == ["flutter", "build", "linux"]:
                    dfile = next((a.split("=", 1)[1] for a in argv if a.startswith("--dart-define-from-file=")), "")
                    seen.update(argv=argv, cwd=cwd, build_there=os.path.isdir(os.path.join(app, "build", "linux")),
                                defines=json.load(open(dfile)) if dfile else None)
                    b = os.path.join(app, "build", "linux", "x64", "debug", "bundle", "selfprivacy")
                    os.makedirs(os.path.dirname(b), exist_ok=True)
                    open(b, "w").write("")
                    os.chmod(b, 0o755)
                else:
                    seen["started"] = argv
                return types.SimpleNamespace(returncode=0)

            d._flutter_app_dir = lambda: app
            d.shutil.which = lambda name: HOST if name == "clang++" else None
            d.subprocess.run = fake_run
            d.api_token_accepted = lambda *a, **k: None   # (the server, stood in for: not asked)
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                d.cmd_app(types.SimpleNamespace(domain="api.example.org", token="t" * 64, apex=True))
            what = "an L3 run's (Nix) build dir" if gone else "a build dir of its own"
            check(f"{what}: {'removed' if gone else 'kept'} before flutter builds", seen.get("build_there") is (not gone))
            check(f"{what}: flutter build linux --debug in the app dir, the values in a file", seen.get("cwd") == app
                  and seen.get("argv", [])[:4] == ["flutter", "build", "linux", "--debug"]
                  and seen.get("defines") == {"HTTPS_DOMAIN": "api.example.org", "HTTPS_APEX": "1", "API_TOKEN": "t" * 64}, seen)
            check(f"{what}: then the built app started", (seen.get("started") or [""])[0].endswith("/bundle/selfprivacy"), seen.get("started"))
            check(f"{what}: the token is not printed", "t" * 64 not in out.getvalue())
    finally:
        d._flutter_app_dir, d.shutil.which, d.subprocess.run, d.api_token_accepted = saved

    print("== 5. the L3 run uses the same function, with the `.#linux` shell's compiler")
    src = open(path).read()
    check("the L3 run calls clear_stale_linux_build(app, <the shell's clang++>, \"this shell's\")",
          re.search(r"command -v clang\+\+.*\n.*\n\s*clear_stale_linux_build\(app, _shell_cxx\[0\], \"this shell's\"\)", src))
    check("no second copy of the cache check is left in dash", src.count("CMAKE_CXX_COMPILER") == 1)

print("\nALL PASS" if ok else "\nSOME CHECKS FAILED")
sys.exit(0 if ok else 1)
