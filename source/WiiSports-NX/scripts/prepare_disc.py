#!/usr/bin/env python3
"""Lay out the user's own discs: game tree, executables, Mii parts and replacement fonts.

Everything lands in work/ and out/, which are never committed. Usage:
    prepare_disc.py <Wii Sports + Resort .rvz> <Mario Kart Wii PAL .rvz>
"""
import hashlib
import re
import shutil
import struct
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from rvz import Rvz, fst_entries, SECTOR  # noqa: E402

SPORTS_DOL_SHA1 = "57fa1924a967c4ecbd28c6ec6a61b7e823653dd8"
MKW_DOL_SHA256 = "80d18895b39c63bd80f457398bfcbb91b7d16ac116a41a88967e954080155b05"
FONT_URL = "https://raw.githubusercontent.com/dolphin-emu/dolphin/0f1ce0e1f42ae6f149405778457116abba87af72/Data/Sys/GC/"
FONTS = {
    "font_western.bin": "4ad991be2b0aa305f09b90a79fc50f57833b30b008890b5ef1336cc3d9d0bae0",
    "font_japanese.bin": "38f9f59d505bc4e2d86b0196706195f33ad72b7fe9d029cf263072cde19d044f",
}


def data_partition(r):
    table = r.read_raw(0x40000, 0x20)
    entries = []
    for i in range(4):
        count, offset = struct.unpack(">II", table[i * 8:i * 8 + 8])
        if count:
            raw = r.read_raw(offset << 2, count * 8)
            entries += [struct.unpack(">II", raw[j * 8:j * 8 + 8]) for j in range(count)]
    start = next(a << 2 for a, kind in entries if kind == 0)
    header = r.read_raw(start, 0x2C0)
    first = (start + (struct.unpack(">I", header[0x2B8:0x2BC])[0] << 2)) // SECTOR
    return next(p for p in r.parts if p["pd"][0][0] == first)


def open_disc(path):
    r = Rvz(path)
    part = data_partition(r)
    boot = r.part_read(part, 0, 0x440)
    dol_off, fst_off, fst_size = [v << 2 for v in struct.unpack(">III", boot[0x420:0x42C])]
    fst = r.part_read(part, fst_off, fst_size)
    return r, part, boot, dol_off, fst


def read_file(r, part, offset, size):
    out = bytearray()
    while len(out) < size:
        out += r.part_read(part, offset + len(out), min(size - len(out), 0x400000))
    return bytes(out)


def write_tree(r, part, files, dst, keep):
    """Write the files keep() maps to a path under dst."""
    for path, offset, size in files:
        rel = keep(path)
        if rel is None:
            continue
        target = dst / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(read_file(r, part, offset, size))


def game_path(path):
    """Paths as the pack's menu leaves them: the disc root is US/sys/sports."""
    prefix = "US/sys/sports/"
    if path.startswith(prefix):
        return path[len(prefix):]
    if path in ("banner.tpl", "opening.bnr") or path.startswith("Layout/"):
        return path
    return None


def home_paths(path):
    """The Home Menu files. The game also names /HomeMenu, but the disc has no HomeButtonSe.brsar,
    homeBtn.arc or homeBtnIcon.bti: check the Home button once input exists."""
    for prefix in ("US/HomeButton2/", "HomeButton2/"):
        if path.startswith(prefix):
            return path[len(prefix):]
    return None


def prepare_sports(path):
    r, part, boot, _, fst = open_disc(path)
    if boot[:6] != b"SP2E01":
        sys.exit(f"expected the pack SP2E01, found {boot[:6]!r}")
    files = fst_entries(fst)
    table = {p: (o, s) for p, o, s in files}
    dol = read_file(r, part, *table["US/sys/sports/SportsPackUP.dol"])
    if hashlib.sha1(dol).hexdigest() != SPORTS_DOL_SHA1:
        sys.exit("SportsPackUP.dol does not match the supported revision")
    extracted = ROOT / "work/extracted/sys"
    extracted.mkdir(parents=True, exist_ok=True)
    (extracted / "main.dol").write_bytes(dol)

    game = ROOT / "work/disc_ws"
    shutil.rmtree(game, ignore_errors=True)
    (game / "sys").mkdir(parents=True)
    (game / "sys/boot.bin").write_bytes(boot)
    (game / "sys/fst.bin").write_bytes(fst)
    (game / "sys/bi2.bin").write_bytes(r.part_read(part, 0x440, 0x2000))
    write_tree(r, part, files, game / "files", game_path)
    for name in ("HomeButton2", "HomeMenu"):
        write_tree(r, part, files, game / "files" / name, home_paths)
    print("game files:", sum(1 for f in (game / "files").rglob("*") if f.is_file()))


def prepare_mario_kart(path):
    r, part, _, dol_off, fst = open_disc(path)
    header = r.part_read(part, dol_off, 0x100)
    offs = struct.unpack(">18I", header[:0x48])
    sizes = struct.unpack(">18I", header[0x90:0xD8])
    size = max(o + s for o, s in zip(offs, sizes) if s)
    dol = read_file(r, part, dol_off, size)
    if hashlib.sha256(dol).hexdigest() != MKW_DOL_SHA256:
        sys.exit("Mario Kart main.dol is not the clean RMCP01")
    ref = ROOT / "work/ref/mkw/sys"
    ref.mkdir(parents=True, exist_ok=True)
    (ref / "main.dol").write_bytes(dol)

    # Mii parts live in a real Wii's NAND; Mario Kart's disc carries a copy.
    table = {p: (o, s) for p, o, s in fst_entries(fst)}
    arc = read_file(r, part, *table["contents/RFLRes01.arc"])
    if arc[:4] != b"\x55\xAA\x38\x2D":
        sys.exit("RFLRes01.arc is not a U8 archive")
    root = struct.unpack(">I", arc[4:8])[0]
    total = struct.unpack(">I", arc[root + 8:root + 12])[0]
    strings = root + total * 12
    for i in range(1, total):
        w0, offset, size = struct.unpack(">III", arc[root + i * 12:root + i * 12 + 12])
        name_at = strings + (w0 & 0xFFFFFF)
        if w0 >> 24 == 0 and arc[name_at:arc.index(b"\0", name_at)] == b"RFL_Res.dat":
            facelib = ROOT / "out/UserData/NAND/shared2/menu/FaceLib"
            facelib.mkdir(parents=True, exist_ok=True)
            (facelib / "RFL_Res.dat").write_bytes(arc[offset:offset + size])
            return
    sys.exit("RFL_Res.dat not found in RFLRes01.arc")


def prepare_output():
    out = ROOT / "out"
    out.mkdir(exist_ok=True)
    (out / "portable.txt").touch()
    config = out / "UserData/Config.toml"
    config.parent.mkdir(parents=True, exist_ok=True)
    line = f'dvd_root = "{(ROOT / "work/disc_ws").as_posix()}"'
    text = config.read_text() if config.exists() else "[paths]\n"  # also holds the player's settings
    text, found = re.subn(r"^dvd_root = .*$", line, text, flags=re.M)
    if not found:
        text = text.replace("[paths]\n", f"[paths]\n{line}\n", 1) if "[paths]\n" in text else f"[paths]\n{line}\n{text}"
    config.write_text(text, newline="\n")
    for name, sha in FONTS.items():
        target = out / name
        if target.exists() and hashlib.sha256(target.read_bytes()).hexdigest() == sha:
            continue
        data = urllib.request.urlopen(FONT_URL + name).read()
        if hashlib.sha256(data).hexdigest() != sha:
            sys.exit(f"{name}: unexpected download")
        target.write_bytes(data)


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    prepare_sports(sys.argv[1])
    prepare_mario_kart(sys.argv[2])
    prepare_output()


if __name__ == "__main__":
    main()
