#!/usr/bin/env python3
# Builds the native-Windows desktop app bundle (no WSL2): a .zip laid out the
# way the app expects on Windows, the Windows counterpart of
# scripts/build-appimage.sh.
#
#   Ounce2NX/
#     bin/ounce2nx-gui.exe (+ resources/, engine/, runtime DLLs)
#     share/ounce2nx/payload/
#       payload.json                              the commit, a SHA-256 each
#       source.zip                                git archive of the commit
#       ounce2nx-toolkit-windows-x86_64.zip       its prebuilt tools
#       hacbrewpack-source-<commit>.zip           hacBrewPack's source (GPL-2.0)
#       python/                                   Python with the extractor's
#                                                 packages (python.exe at top)
#     Ounce2NX.bat                                launcher for bin\ounce2nx-gui.exe
#
# The app resolves payloadDir() as <exe dir>\..\share\ounce2nx\payload, so the
# executable lives under bin\ and the payload one level up (engine.cpp). At
# first start the app installs the payload into %LOCALAPPDATA%\Ounce2NX
# (tools/engine/o2n_fetch.py bundled), exactly as the AppImage does on Linux.
#
# Run it on a Windows build host (MSYS2/MinGW + .NET + Python) after:
#   make app                           (the Switch binaries; OS-independent)
#   O2N_XLATE_SELF_CONTAINED=1 make shader-tools
#   scripts/build-hacbrewpack.sh
#   scripts/build-gui.sh               (build/gui/ounce2nx-gui.exe)
#   python scripts/build-toolkit.py --out dist
#
# usage: python scripts/pack-windows.py --gui build/gui --toolkit dist --out out
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tarfile
import urllib.request
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Pinned download, the Windows counterpart of the Python in build-appimage.sh
# (the same version and release; a SHA-256, from the release's SHA256SUMS).
PY_REL = "20261026"
PY_NAME = "cpython-3.12.16+" + PY_REL
PY_FILE = PY_NAME + "-x86_64-pc-windows-msvc-install_only.tar.gz"
PY_SHA = "590dfcbe3a34c07301e6332e13e2188b98655cd072b08afa45a7998dc4c22bc5"
PY_URL = ("https://github.com/astral-sh/python-build-standalone/releases/download/"
          + PY_REL + "/" + PY_FILE)

CACHE = os.path.join(ROOT, "build", "windows-cache")


def fail(msg):
    print("pack-windows: " + msg, file=sys.stderr)
    sys.exit(1)


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def fetch(url, name, want):
    os.makedirs(CACHE, exist_ok=True)
    dst = os.path.join(CACHE, name)
    if not os.path.isfile(dst) or sha256(dst) != want:
        print("pack-windows: fetching " + name)
        tmp = dst + ".part"
        req = urllib.request.Request(url, headers={"User-Agent": "generic-client"})
        with urllib.request.urlopen(req) as r, open(tmp, "wb") as f:
            shutil.copyfileobj(r, f)
        os.replace(tmp, dst)
    if sha256(dst) != want:
        fail(name + " does not match its SHA-256")
    return dst


def run(cmd, **kw):
    subprocess.run(cmd, check=True, **kw)


def git_out(*args):
    return subprocess.run(["git"] + list(args), cwd=ROOT, check=True,
                          capture_output=True, text=True).stdout.strip()


def trim_python(pyroot):
    """Drop tkinter/Tcl/Tk and IDLE from the bundled Python, as the AppImage
    does (left out for their licences and unused by the extractor). Windows
    layout: Lib/, DLLs/, tcl/ under pyroot."""
    lib = os.path.join(pyroot, "Lib")
    dlls = os.path.join(pyroot, "DLLs")
    for rel in ("Lib/tkinter", "Lib/idlelib", "Lib/turtledemo", "tcl"):
        shutil.rmtree(os.path.join(pyroot, rel), ignore_errors=True)
    for f in (os.path.join(lib, "turtle.py"),):
        if os.path.isfile(f):
            os.remove(f)
    if os.path.isdir(dlls):
        for n in os.listdir(dlls):
            low = n.lower()
            if low.startswith(("_tkinter", "tcl", "tk")) and low.endswith((".pyd", ".dll")):
                os.remove(os.path.join(dlls, n))
    # Any stragglers would be shipped without a listed licence; warn, do not
    # fail (the Windows archive's layout can shift between releases).
    left = []
    for base, _dirs, names in os.walk(pyroot):
        for n in names:
            low = n.lower()
            if low.startswith(("_tkinter", "libtcl", "libtk", "tcl", "tk")) and \
                    low.endswith((".pyd", ".dll")):
                left.append(os.path.join(base, n))
    if left:
        print("pack-windows: warning: Tcl/Tk files remain: " + ", ".join(left),
              file=sys.stderr)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--gui", default=os.path.join(ROOT, "build", "gui"),
                    help="the built GUI dir (ounce2nx-gui.exe + resources/ + engine/)")
    ap.add_argument("--toolkit", default=os.path.join(ROOT, "dist"),
                    help="where build-toolkit.py wrote the toolkit zip")
    ap.add_argument("--out", default=os.path.join(ROOT, "out"),
                    help="output dir for the .zip")
    a = ap.parse_args()

    gui = os.path.abspath(a.gui)
    tkdir = os.path.abspath(a.toolkit)
    out = os.path.abspath(a.out)

    exe = os.path.join(gui, "ounce2nx-gui.exe")
    if not os.path.isfile(exe):
        exe = os.path.join(gui, "ounce2nx-gui")  # a cross-build may omit .exe
    if not os.path.isfile(exe):
        fail("no ounce2nx-gui.exe in " + gui + " (run scripts/build-gui.sh)")
    if not os.path.isdir(os.path.join(gui, "resources")):
        fail("no resources/ beside the GUI (the build assembles it)")

    tk = os.path.join(tkdir, "ounce2nx-toolkit-windows-x86_64.zip")
    if not os.path.isfile(tk):
        fail(tk + " is missing (python scripts/build-toolkit.py)")
    hbp = [os.path.join(tkdir, n) for n in os.listdir(tkdir)
           if n.startswith("hacbrewpack-source-") and n.endswith(".zip")]
    if not hbp:
        fail("no hacbrewpack-source-*.zip in " + tkdir + " (build-toolkit.py)")
    hbp = hbp[0]

    commit = git_out("rev-parse", "HEAD")
    with zipfile.ZipFile(tk) as z:
        man = json.loads(z.read("manifest.json"))
    if man.get("commit") != commit or man.get("os") != "windows":
        fail("the toolkit is not the windows toolkit of commit " + commit[:12])

    repo = os.environ.get("O2N_APPIMAGE_REPO") or os.environ.get("GITHUB_REPOSITORY") or ""
    if not repo:
        try:
            url = git_out("remote", "get-url", "origin")
            repo = url.split("github.com", 1)[-1].lstrip(":/").removesuffix(".git")
        except subprocess.CalledProcessError:
            pass
    if repo.count("/") != 1:
        fail("no owner/repo (set O2N_APPIMAGE_REPO=<owner>/<repo>)")
    try:
        ref = git_out("symbolic-ref", "--quiet", "--short", "HEAD")
    except subprocess.CalledProcessError:
        ref = os.environ.get("O2N_APPIMAGE_REF") or commit

    # --- lay out the tree -----------------------------------------------------
    work = os.path.join(ROOT, "build", "windows")
    appdir = os.path.join(work, "Ounce2NX")
    shutil.rmtree(work, ignore_errors=True)
    bindir = os.path.join(appdir, "bin")
    pay = os.path.join(appdir, "share", "ounce2nx", "payload")
    os.makedirs(bindir)
    os.makedirs(pay)

    # the app, next to its resources and the download helper
    shutil.copy2(exe, os.path.join(bindir, "ounce2nx-gui.exe"))
    shutil.copytree(os.path.join(gui, "resources"), os.path.join(bindir, "resources"))
    shutil.copytree(os.path.join(gui, "engine"), os.path.join(bindir, "engine"))
    # Any runtime DLLs the build placed beside the exe (SDL2, MinGW runtime).
    for n in os.listdir(gui):
        if n.lower().endswith(".dll"):
            shutil.copy2(os.path.join(gui, n), os.path.join(bindir, n))

    # the bundled Python (python.exe at the top on Windows)
    arch = fetch(PY_URL, PY_FILE, PY_SHA)
    with tarfile.open(arch) as t:
        t.extractall(pay)  # yields pay/python/
    pyroot = os.path.join(pay, "python")
    pyexe = os.path.join(pyroot, "python.exe")
    if not os.path.isfile(pyexe):
        fail("the Python archive holds no python/python.exe")
    run([pyexe, "-I", "-m", "pip", "install", "--quiet", "--no-cache-dir",
         "--disable-pip-version-check", "--only-binary=:all:",
         "-r", os.path.join(ROOT, "tools", "shaders", "requirements.txt")])
    run([pyexe, "-I", "-c",
         "import lz4.block\n"
         "try:\n from compression import zstd\n"
         "except ImportError:\n from backports import zstd"])
    for base, dirs, _names in os.walk(pyroot):
        for d in list(dirs):
            if d == "__pycache__":
                shutil.rmtree(os.path.join(base, d), ignore_errors=True)
                dirs.remove(d)
    trim_python(pyroot)

    # the payload's files and its manifest
    run(["git", "archive", "--format=zip",
         "--prefix=" + repo.split("/", 1)[1] + "-" + commit + "/",
         "-o", os.path.join(pay, "source.zip"), commit], cwd=ROOT)
    shutil.copy2(tk, os.path.join(pay, os.path.basename(tk)))
    shutil.copy2(hbp, os.path.join(pay, os.path.basename(hbp)))
    owner, name = repo.split("/", 1)
    doc = {"owner": owner, "repo": name, "ref": ref, "commit": commit,
           "python": PY_NAME,
           "source": "source.zip", "source_sha256": sha256(os.path.join(pay, "source.zip")),
           "toolkit": os.path.basename(tk),
           "toolkit_sha256": sha256(os.path.join(pay, os.path.basename(tk))),
           "hacbrewpack_source": os.path.basename(hbp),
           "hacbrewpack_source_sha256": sha256(os.path.join(pay, os.path.basename(hbp)))}
    with open(os.path.join(pay, "payload.json"), "w") as f:
        json.dump(doc, f, indent=1)

    # a double-click launcher, so bin\ need not be opened
    with open(os.path.join(appdir, "Ounce2NX.bat"), "w", newline="\r\n") as f:
        f.write('@echo off\r\nstart "" "%~dp0bin\\ounce2nx-gui.exe" %*\r\n')
    with open(os.path.join(appdir, "README-WINDOWS.txt"), "w", newline="\r\n") as f:
        f.write(
            "Ounce2NX for Windows (native, no WSL2)\r\n"
            "======================================\r\n\r\n"
            "Unzip this folder anywhere, then run Ounce2NX.bat (or bin\\ounce2nx-gui.exe).\r\n"
            "On first start the app installs its tools into %LOCALAPPDATA%\\Ounce2NX.\r\n\r\n"
            "You also need, on your PATH, for movie re-encoding only:\r\n"
            "  ffmpeg with libvpx (VP9), from ffmpeg.org.\r\n\r\n"
            "To pack a title you need your own console's prod.keys. USB SD-card\r\n"
            "transfer is Linux-only; on Windows use FTP or the mounted card folder.\r\n")

    # --- zip ------------------------------------------------------------------
    os.makedirs(out, exist_ok=True)
    zip_path = os.path.join(out, "Ounce2NX-windows-x86_64.zip")
    if os.path.exists(zip_path):
        os.remove(zip_path)
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
        for base, _dirs, names in os.walk(appdir):
            for n in names:
                p = os.path.join(base, n)
                z.write(p, os.path.relpath(p, work))
    size = os.path.getsize(zip_path) // (1 << 20)
    print("pack-windows: %s (%d MiB, commit %s, %s %s)"
          % (zip_path, size, commit[:12], repo, ref))


if __name__ == "__main__":
    main()
