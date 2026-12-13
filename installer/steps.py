#!/usr/bin/env python3
"""The installer's work: from your own disc image to a folder for the SD card.

    steps.py <disc image> <output folder> [--mii <RFL_Res.dat | RFLRes01.arc | disc image>] [--cover <picture>]

Nothing here contains game code or data. Everything is made on this PC from the image you pick, and stays on it.
server.py runs this and shows it in the browser; it also works alone, from a command prompt.
Lines that start with "@@" are for server.py: "@@step <n> <text>", "@@done <folder>".
"""
import argparse
import hashlib
import json
import os
import shutil
import struct
import subprocess
import sys
import tarfile
import time
import urllib.request
import zipfile
from pathlib import Path

TOP = Path(__file__).resolve().parent.parent
WORK, BUILD = TOP / "work", TOP / "build"
STEPS = ["Prepare the tools", "Read your disc", "Build the first game", "Build the second game",
         "Build the launcher", "Make the SD card folder"]

# Other people's projects, fetched from their own pages at the versions this port was made with.
SOURCES = {
    "wiicompiled": ("patchzyy/Wiicompiled", "1912292c804ff9b1b79938de89369ec4496f9fff"),
    "resortcompiled": ("redluigi323/ResortCompiled", "604878918c5384cbc0b3928c6bc58877ff3c3128"),
    "kartpadnx": ("KawaiiBunga/KartPadNX", "014cd11c83f740c8b5e38728a31356a1974432ea"),  # the Mii code and disc reader
    "kartpadnx050": ("KawaiiBunga/KartPadNX", "8b4721a3c2506bef981cd5af13cb6daed5e74748"),
}
TOOLKIT = ("https://github.com/KawaiiBunga/KartPadNX/releases/download/0.5.0-Beta/KartPadNX-Builder.zip", 286108694,
           "sha256", "274563df6ad3be5ccbff750dd8ef3b6b71ecc551cd84e438e66390a85b35c368")
DOTNET_SDK = ("https://builds.dotnet.microsoft.com/dotnet/Sdk/9.0.300/dotnet-sdk-9.0.300-win-x64.zip", 0, "sha512",
              "52581e558d9aa8c74a3907095640f23c7827e10a1b6ccbb7073dfc17ac7b4f4daef4f008c8f967d8db46283ac1c97cf096fecb688ec721ca"
              "67cfbbe54f190407")

DISC_ID = "SP2E01"
GAMES = [
    dict(key="sports", nro="wiisports", prefix="US/sys/sports/", dol="US/sys/sports/SportsPackUP.dol", movie=False,
         sha256="96fa73be7916342c1425ca339f193598000ef7e41037b70ecade1b08068418a7", icon="icon-sports.jpg"),
    dict(key="resort", nro="wiisportsresort", prefix="US/sys/resort/", dol="US/sys/resort/WiiSports2P.dol", movie=True,
         sha256="74df8d651a8f769b802997df5fa20b393e84f45e4a135aa997c950ffcf55ae7a", icon="icon-resort.jpg"),
]


class Stop(Exception):
    """A problem the person can read and act on."""


def say(text):
    print(text, flush=True)


def step(n):
    say(f"@@step {n} {STEPS[n]}")


def file_hash(path, kind="sha256"):
    h = hashlib.new(kind)
    with open(path, "rb") as f:
        while block := f.read(1 << 20):
            h.update(block)
    return h.hexdigest()


def download(url, dest, size=0, kind=None, digest=None):
    """Resumes after a dropped connection. A file with a known hash is never used without checking it."""
    dest = Path(dest)
    if dest.exists() and (digest is None or file_hash(dest, kind) == digest):
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    for attempt in range(1, 9):
        have = part.stat().st_size if part.exists() else 0
        try:
            if not (size and have == size):
                request = urllib.request.Request(url, headers={"User-Agent": "sports-collection-nx", **({"Range": f"bytes={have}-"} if have else {})})
                with urllib.request.urlopen(request, timeout=60) as r:
                    resumed = r.status == 206
                    total = int(r.headers.get("Content-Length") or 0) + (have if resumed else 0)
                    got, shown = have if resumed else 0, 0.0
                    with open(part, "ab" if resumed else "wb") as out:
                        while block := r.read(1 << 18):
                            out.write(block)
                            got += len(block)
                            if time.time() - shown > 1:
                                shown = time.time()
                                say(f"{dest.name}: {got >> 20} of {total >> 20} MB" if total else f"{dest.name}: {got >> 20} MB")
                    if total and got != total:
                        raise OSError("the connection closed early")
            if digest and file_hash(part, kind) != digest:
                part.unlink()
                raise OSError("the file does not match its checksum")
            os.replace(part, dest)
            return dest
        except OSError as e:
            say(f"{dest.name}: {e} (attempt {attempt} of 8)")
            time.sleep(min(attempt * 2, 10))
    raise Stop(f"Could not download {url}. Check the connection and start again: it continues where it stopped.")


def unpack(zip_path, dest, strip=0):
    """Into a new folder that gets its name only when everything is out."""
    tmp = dest.with_name(dest.name + ".part")
    shutil.rmtree(tmp, ignore_errors=True)
    with zipfile.ZipFile(zip_path) as z:
        for item in z.infolist():
            parts = [p for p in item.filename.split("/") if p][strip:]
            if not parts or item.is_dir():
                continue
            if ".." in parts or ":" in "".join(parts):
                raise Stop(f"{zip_path.name} has an unsafe name in it")
            target = "\\\\?\\" + str(tmp.joinpath(*parts).resolve())
            os.makedirs(os.path.dirname(target), exist_ok=True)
            with z.open(item) as src, open(target, "wb") as out:
                shutil.copyfileobj(src, out, 1 << 20)
    tmp.rename(dest)


def run(*cmd, env=None):
    p = subprocess.Popen([str(c) for c in cmd], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf8",
                         errors="replace", env=dict(os.environ, PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1", **(env or {})),
                         cwd=TOP)
    tail = []
    for line in p.stdout:
        line = line.rstrip()
        if line:
            say(line)
            tail = (tail + [line])[-12:]
    if p.wait():
        raise Stop(f"{Path(str(cmd[0])).name} stopped with an error:\n" + "\n".join(tail))


def nodtool():
    return BUILD / "tools/nodtool/nodtool.exe"


def sources():
    for name, (repo, commit) in SOURCES.items():
        dest = WORK / "external" / name
        if dest.exists():
            continue
        path = download(f"https://codeload.github.com/{repo}/zip/{commit}", WORK / "dl" / f"{name}-{commit[:12]}.zip")
        with zipfile.ZipFile(path) as z:
            if z.comment.decode("ascii", "replace") != commit:  # GitHub writes the commit into its archives
                raise Stop(f"{path.name} is not the expected version of {repo}. Delete it and start again.")
        unpack(path, dest, strip=1)
        say(f"{repo} at {commit[:12]}")


def release_pack():
    """The tools that come inside a release of the installer. True when they are ready."""
    done = BUILD / "pack.sha256"
    info = TOP / "pack/pack.json"
    if not info.exists():
        return False
    info = json.loads(info.read_text())
    if done.exists() and done.read_text() == info["sha256"]:
        return True
    path = TOP / "pack/pack.tar.xz"
    say("Unpacking the tools. This takes a minute or two, the first time only.")
    if file_hash(path) != info["sha256"]:
        raise Stop("The download is damaged. Download the installer again.")
    root = "\\\\?\\" + str(TOP)  # some of these paths are long
    shown = time.time()
    with tarfile.open(path, "r|xz") as tar:
        for count, item in enumerate(tar):
            tar.extract(item, root, filter="data")
            if time.time() - shown > 2:
                shown = time.time()
                say(f"{count} files")
    for name, original in info["copies"].items():
        os.makedirs(os.path.dirname(root + "\\" + name.replace("/", "\\")), exist_ok=True)
        shutil.copy2(root + "\\" + original.replace("/", "\\"), root + "\\" + name.replace("/", "\\"))
    done.write_text(info["sha256"])
    return True


def has_sdk():
    exe = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "dotnet/dotnet.exe"
    if not exe.exists():
        return False
    found = subprocess.run([str(exe), "--list-sdks"], capture_output=True, text=True).stdout
    return any(line.split(".")[0].isdigit() and int(line.split(".")[0]) >= 9 for line in found.splitlines())


def tools():
    if not (BUILD / "toolkit/aio-toolkit.json").exists() or not nodtool().exists():
        url, size, kind, digest = TOOLKIT
        download(url, WORK / "dl/KartPadNX-Builder-0.5.0.zip", size, kind, digest)
    run(sys.executable, TOP / "source/build_nx.py", "tools")
    sdk = BUILD / "dotnet-sdk"
    if not sdk.exists() and not has_sdk():
        url, size, kind, digest = DOTNET_SDK
        unpack(download(url, WORK / "dl/dotnet-sdk.zip", size, kind, digest), sdk)


def targets(path, game):
    """Where a file of the disc goes: each game finds its own files at the root, as the pack's menu leaves them."""
    if path.startswith(game["prefix"]):
        return [path[len(game["prefix"]):]]
    if path in ("banner.tpl", "opening.bnr") or path.startswith("Layout/"):
        return [path]
    if game["movie"] and path.startswith("sys/mpls_movie/"):
        return [path]
    for p in ("US/HomeButton2/", "HomeButton2/"):
        if path.startswith(p):
            return ["HomeButton2/" + path[len(p):], "HomeMenu/" + path[len(p):]]
    return []


def read_disc(image):
    disc = WORK / "disc"
    info = subprocess.run([str(nodtool()), "--no-color", "info", str(image)], capture_output=True, text=True, encoding="utf8",
                          errors="replace")
    if info.returncode:
        raise Stop("This file could not be read as a Wii disc image. Supported: .iso, .wbfs, .rvz, .wia, .ciso, .nkit.iso.")
    if f"Game ID: {DISC_ID}" not in info.stdout:
        found = next((line.split(":", 1)[1].strip() for line in info.stdout.splitlines() if "Game ID:" in line), "unknown")
        raise Stop(f"This is disc {found}. The port needs the American disc with both games on it ({DISC_ID}); other discs hold "
                   "different builds of the games.")
    stamp = f"{Path(image).resolve()} {Path(image).stat().st_size}\n"
    if not (disc / "image.txt").exists() or (disc / "image.txt").read_text(encoding="utf8") != stamp:
        shutil.rmtree(disc, ignore_errors=True)
        say("Reading the disc image. This takes a minute or two.")
        run(nodtool(), "--no-color", "extract", "-q", image, disc)
        (disc / "image.txt").write_text(stamp, encoding="utf8")
    for game in GAMES:
        dol = disc / "files" / game["dol"]
        if not dol.exists() or file_hash(dol) != game["sha256"]:
            raise Stop(f"{game['dol']} is missing or is another revision than the one this port was made from.")
        dest = WORK / "dol" / game["nro"] / "main.dol"
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(dol, dest)
    say("Both games are on the disc, in the right version.")


def mii_file(source):
    """The face parts of the Mii characters: not on this disc, so from another file of yours."""
    source = Path(source)
    data = source.read_bytes() if source.stat().st_size < 64 << 20 else None
    if data is None:  # a disc image: Mario Kart Wii's has them in contents/RFLRes01.arc
        out = WORK / "mii-disc"
        shutil.rmtree(out, ignore_errors=True)
        run(nodtool(), "--no-color", "extract", "-q", source, out)
        arc = next(out.rglob("RFLRes01.arc"), None) or next(out.rglob("RFL_Res.dat"), None)
        data = arc.read_bytes() if arc else b""
        shutil.rmtree(out, ignore_errors=True)
    if data[:4] == b"\x55\xAA\x38\x2D":  # U8 archive
        root = struct.unpack_from(">I", data, 4)[0]
        count = struct.unpack_from(">I", data, root + 8)[0]
        names = root + count * 12
        for i in range(1, count):
            word, at, size = struct.unpack_from(">III", data, root + i * 12)
            begin = names + (word & 0xFFFFFF)
            if word >> 24 == 0 and data[begin:data.index(b"\0", begin)] == b"RFL_Res.dat":
                return data[at:at + size]
        data = b""
    if not 100_000 < len(data) < 4 << 20:
        raise Stop("No Mii parts in that file. Pick RFL_Res.dat from a Wii's memory, RFLRes01.arc, or a disc image that has it.")
    return data


def build_game(game):
    run(sys.executable, "-u", TOP / "source/build_nx.py", game["key"], "stage", env={"NX_JOBS": str(jobs())})


def jobs():
    """Compiler jobs: one per core, but each can need 2.5 GB."""
    try:
        import ctypes

        class Status(ctypes.Structure):
            _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [(f"m{i}", ctypes.c_ulonglong) for i in range(7)]
        s = Status(length=ctypes.sizeof(Status))
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(s))
        by_memory = int(s.m0 / (3 << 30))
    except (AttributeError, OSError):
        by_memory = 2
    return max(1, min(by_memory, (os.cpu_count() or 2) - 1, 8))


def newest(stem):
    found = sorted((TOP / "out").glob(f"{stem}-????????.nro"), key=lambda p: p.stat().st_mtime)
    if not found:
        raise Stop(f"{stem}.nro was not built. See build/logs.")
    return found[-1]


def launcher(cover):
    assets = TOP / "launcher/assets"
    if cover:
        mine = BUILD / "launcher-assets"
        ps = Path(os.environ.get("WINDIR", r"C:\Windows")) / "System32/WindowsPowerShell/v1.0/powershell.exe"
        run(ps, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", TOP / "launcher/tools/make_assets.ps1", "-Out", mine, "-Cover", cover)
        assets = mine
    run(sys.executable, TOP / "source/build_nx.py", "launcher", assets, BUILD / "wiisports-launcher.nro")
    return assets


def sd_folder(out, assets, mii):
    switch = out / "switch"
    switch.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(BUILD / "wiisports-launcher.nro", switch / "wiisports-launcher.nro")
    disc = WORK / "disc"
    files = [(p, p.relative_to(disc / "files").as_posix()) for p in (disc / "files").rglob("*") if p.is_file()]
    for game in GAMES:
        home = switch / game["nro"]
        run(sys.executable, TOP / "launcher/build_launcher.py", "icon", newest(game["nro"]), assets / game["icon"],
            switch / f"{game['nro']}.nro")
        shutil.copytree(TOP / "source/sd" / game["nro"], home, dirs_exist_ok=True)
        data, marker = home / "data", home / "data/.kartpad-extraction-complete"
        marker.unlink(missing_ok=True)
        (data / "sys").mkdir(parents=True, exist_ok=True)
        for name in ("boot.bin", "bi2.bin", "fst.bin"):
            shutil.copyfile(disc / "sys" / name, data / "sys" / name)
        count = total = 0
        for path, name in files:
            for target in targets(name, game):
                dest = data / "files" / target
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(path, dest)
                count, total = count + 1, total + path.stat().st_size
        if mii:
            face = home / "NAND/shared2/menu/FaceLib/RFL_Res.dat"
            face.parent.mkdir(parents=True, exist_ok=True)
            face.write_bytes(mii)
        marker.write_bytes(b"KARTPAD-DVD-EXTRACT-V1\n")  # last, so a half-made folder is never taken for a good one
        say(f"{game['nro']}: {count} files, {total >> 20} MB")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("image", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--mii", type=Path)
    ap.add_argument("--cover", type=Path)
    o = ap.parse_args()
    for path in (o.image, o.mii, o.cover):
        if path and not path.is_file():
            raise Stop(f"{path} is not there.")
    if len(str(TOP)) > 60 or " " in str(TOP) or not str(TOP).isascii():
        raise Stop(f"Move this folder to a short path without spaces, such as C:\\sports-nx. It is now in {TOP}.")
    if shutil.disk_usage(TOP).free < 12 << 30:
        raise Stop("At least 12 GB must be free on this drive.")
    step(0)
    if not release_pack():  # from the source code: get everything from its own page
        sources()
        tools()
    step(1)
    read_disc(o.image)
    mii = mii_file(o.mii) if o.mii else None
    for n, game in enumerate(GAMES):
        step(2 + n)
        build_game(game)
    step(4)
    assets = launcher(o.cover)
    step(5)
    sd_folder(o.out, assets, mii)
    if not mii:
        say("Without the Mii parts the games stop at the start and ask for them. Run this again with that file to add them.")
    say(f"@@done {o.out}")


if __name__ == "__main__":
    try:
        main()
    except Stop as e:
        say(f"@@error {json.dumps(str(e))}")
        sys.exit(1)
