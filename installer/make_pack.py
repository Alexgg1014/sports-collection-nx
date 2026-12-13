#!/usr/bin/env python3
"""For whoever publishes a release: the installer as one .zip with every tool inside, so players download nothing else.

    make_pack.py <work tree that has built both games> <out.zip>

It takes only files on the lists below, and stops if one of them looks like game code or game data.
"""
import hashlib
import json
import lzma
import subprocess
import sys
import tarfile
import tempfile
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
TREE = [  # folders of the work tree, without what follows them
    ("build/tools", ()),
    # Of "private" only the compiled renderer shaders are needed. The rest was recorded from Mario Kart.
    ("build/toolkit", ("private/pgo", "private/self-build", "private/deko-training/initial_pipeline_cache.db",
                       "private/deko-training/initial_pipeline_cache.id", "launcher", "build/launcher")),
    ("work/external/wiicompiled", ("Launcher",)),
    ("work/external/resortcompiled", ("launcher", "disc")),
    ("work/external/kartpadnx", ()),
    ("work/external/kartpadnx050", ("web",)),
]
PICTURES = {".png", ".jpg", ".jpeg", ".webp", ".ico", ".gif"}
FORBIDDEN = {".dol", ".rel", ".iso", ".wbfs", ".rvz", ".nro", ".arc", ".szs", ".brsar", ".tpl", ".bnr", ".extbin", ".profdata"}


def files(work):
    for top, skip in TREE:
        root = work / top
        if not root.is_dir():
            sys.exit(f"{root} is missing")
        for p in sorted(root.rglob("*"), key=lambda p: (p.suffix, p.name, str(p))):
            name = p.relative_to(root).as_posix()
            if not p.is_file() or name.startswith(".git/") or "__pycache__" in name:
                continue
            if top.startswith("work/") and p.suffix in PICTURES:  # other projects' artwork; the build has no use for it
                continue
            if any(name == s or name.startswith(s + "/") for s in skip):
                continue
            if p.suffix.lower() in FORBIDDEN:
                sys.exit(f"{p} must not be in a release")
            yield p, f"{top}/{name}"
    # The translator, compiled: without it every player would need the .NET SDK (380 MB).
    for project in ("wsports", "wsr"):
        out = work / f"build/ws-{project}/build/wiicompiled-fpscr/translator/src/Translator.Cli/bin/Release/net8.0"
        for p in sorted(q for q in out.rglob("*") if q.is_file()):
            yield p, f"build/translator/{project}/bin/{p.relative_to(out).as_posix()}"
        yield work / f"build/ws-{project}/translator.sha256", f"build/translator/{project}/source.sha256"


def main():
    work, out = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
    tracked = subprocess.run([sys.argv[3] if len(sys.argv) > 3 else "git", "-C", str(REPO), "ls-files"], check=True,
                             capture_output=True, text=True).stdout.splitlines()
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        pack = Path(tmp) / "pack.tar.xz"
        seen, copies, raw = {}, {}, 0
        with lzma.open(pack, "wb", filters=[{"id": lzma.FILTER_LZMA2, "preset": 6, "dict_size": 64 << 20}]) as xz, \
                tarfile.open(fileobj=xz, mode="w|", format=tarfile.PAX_FORMAT) as tar:
            for path, name in files(work):
                digest = hashlib.sha256(path.read_bytes()).hexdigest()
                if path.stat().st_size > 1 << 20 and digest in seen:
                    copies[name] = seen[digest]  # clang++.exe is clang.exe, and so on
                    continue
                seen[digest] = name
                info = tar.gettarinfo(path, name)
                info.uid = info.gid = 0
                info.uname = info.gname = ""
                raw += info.size
                with open(path, "rb") as f:
                    tar.addfile(info, f)
        (Path(tmp) / "pack.json").write_text(json.dumps(dict(sha256=hashlib.sha256(pack.read_bytes()).hexdigest(), copies=copies)))
        part = out.with_name(out.name + ".part")
        with zipfile.ZipFile(part, "w", zipfile.ZIP_DEFLATED) as z:
            for name in tracked:
                z.write(REPO / name, f"sports-nx/{name}")
            for p in sorted(q for q in (work / "build/boot").rglob("*") if q.is_file() and q.suffix != ".pyc"):
                z.write(p, f"sports-nx/build/boot/{p.relative_to(work / 'build/boot').as_posix()}")
            z.write(pack, "sports-nx/pack/pack.tar.xz", zipfile.ZIP_STORED)
            z.write(Path(tmp) / "pack.json", "sports-nx/pack/pack.json")
        part.replace(out)
    print(f"{len(seen)} files, {raw >> 20} MB, in {out} ({out.stat().st_size / 1048576:.0f} MB)")


main()
