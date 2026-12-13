#!/usr/bin/env python3
"""Lay out the user's own Wii Sports Resort: game tree, executable, Mii parts and fonts.

Two discs are accepted:
  pack  the USA "Wii Sports + Wii Sports Resort" pack (SP2E01). The game is US/sys/resort/WiiSports2P.dol
        and the pack's menu enters /US/sys/resort before it starts it, so that folder is the disc root.
  pal   Wii Sports Resort PAL (RZTP01), the revision ResortCompiled is keyed to. sys/main.dol, whole disc.

Everything lands in work/ and out/, which are never committed. Usage:
    prepare_disc.py <resort or pack .rvz> <Mario Kart Wii PAL .rvz>
The Mario Kart disc gives the reference DOL for re-keying and RFL_Res.dat (Mii parts).
Wii Sports-NX's prepare_disc.py is the template; only the Resort parts differ.
"""
import hashlib
import json
import re
import shutil
import struct
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WSNX = __import__("os").environ.get("WSNX", "D:/XboxGames/Switch/WiiSports-NX")
sys.path.insert(0, str(ROOT / "scripts"))
from rvz import Rvz, fst_entries  # noqa: E402

PACK_RESORT_DOL = "US/sys/resort/WiiSports2P.dol"
PAL_DOL_SHA256 = "855e4ffe4f8d69d172c44b05ec3a4ddb89645bebfadca41c98effab69111d448"  # ResortCompiled recomp.yml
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
    first = (start + (struct.unpack(">I", header[0x2B8:0x2BC])[0] << 2)) // 0x8000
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


def read_main_dol(r, part, dol_off):
    header = r.part_read(part, dol_off, 0x100)
    offs = struct.unpack(">18I", header[:0x48])
    sizes = struct.unpack(">18I", header[0x90:0xD8])
    return read_file(r, part, dol_off, max(o + s for o, s in zip(offs, sizes) if s))


def write_tree(r, part, files, dst, keep):
    count = 0
    for path, offset, size in files:
        rel = keep(path)
        if rel is None:
            continue
        target = dst / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(read_file(r, part, offset, size))
        count += 1
    return count


def pack_game_path(path):
    """Paths as the pack's menu leaves them: the disc root is US/sys/resort."""
    prefix = "US/sys/resort/"
    if path.startswith(prefix):
        return path[len(prefix):]
    if path in ("banner.tpl", "opening.bnr") or path.startswith("Layout/") or path.startswith("sys/mpls_movie/"):
        return path
    return None


def home_paths(path):
    for prefix in ("US/HomeButton2/", "HomeButton2/"):
        if path.startswith(prefix):
            return path[len(prefix):]
    return None


def prepare_resort(path):
    r, part, boot, dol_off, fst = open_disc(path)
    game_id = boot[:6].decode("ascii", "replace")
    files = fst_entries(fst)
    table = {p: (o, s) for p, o, s in files}
    if game_id == "SP2E01":
        kind = "pack"
        if PACK_RESORT_DOL not in table:
            sys.exit(f"pack without {PACK_RESORT_DOL}")
        dol = read_file(r, part, *table[PACK_RESORT_DOL])
        keep = pack_game_path
    elif game_id == "RZTP01":
        kind = "pal"
        dol = read_main_dol(r, part, dol_off)
        if hashlib.sha256(dol).hexdigest() != PAL_DOL_SHA256:
            sys.exit("RZTP01 main.dol is not the revision ResortCompiled is keyed to")
        keep = lambda p: p  # noqa: E731
    else:
        sys.exit(f"expected the pack SP2E01 or Resort PAL RZTP01, found {game_id!r}")

    extracted = ROOT / "work/extracted/sys"
    extracted.mkdir(parents=True, exist_ok=True)
    (extracted / "main.dol").write_bytes(dol)

    game = ROOT / "work/disc_wsr"
    shutil.rmtree(game, ignore_errors=True)
    (game / "sys").mkdir(parents=True)
    (game / "sys/boot.bin").write_bytes(boot)
    (game / "sys/fst.bin").write_bytes(fst)
    (game / "sys/bi2.bin").write_bytes(r.part_read(part, 0x440, 0x2000))
    n = write_tree(r, part, files, game / "files", keep)
    if kind == "pack":
        for name in ("HomeButton2", "HomeMenu"):
            write_tree(r, part, files, game / "files" / name, home_paths)
    info = {"kind": kind, "game_id": game_id, "dol_sha256": hashlib.sha256(dol).hexdigest(),
            "dol_sha1": hashlib.sha1(dol).hexdigest(), "dol_bytes": len(dol), "game_files": n}
    (ROOT / "work/disc.json").write_text(json.dumps(info, indent=1), newline="\n")
    print(json.dumps(info))


def prepare_mario_kart(path):
    ref = ROOT / "work/ref/mkw/sys/main.dol"
    facelib = ROOT / "out/UserData/NAND/shared2/menu/FaceLib/RFL_Res.dat"
    if ref.exists() and facelib.exists() and hashlib.sha256(ref.read_bytes()).hexdigest() == MKW_DOL_SHA256:
        return
    r, part, _, dol_off, fst = open_disc(path)
    dol = read_main_dol(r, part, dol_off)
    if hashlib.sha256(dol).hexdigest() != MKW_DOL_SHA256:
        sys.exit("Mario Kart main.dol is not the clean RMCP01")
    ref.parent.mkdir(parents=True, exist_ok=True)
    ref.write_bytes(dol)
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
            facelib.parent.mkdir(parents=True, exist_ok=True)
            facelib.write_bytes(arc[offset:offset + size])
            return
    sys.exit("RFL_Res.dat not found in RFLRes01.arc")


def prepare_output():
    out = ROOT / "out"
    out.mkdir(exist_ok=True)
    (out / "portable.txt").touch()
    config = out / "UserData/Config.toml"
    config.parent.mkdir(parents=True, exist_ok=True)
    line = f'dvd_root = "{(ROOT / "work/disc_wsr").as_posix()}"'
    text = config.read_text() if config.exists() else "[paths]\n"
    text, found = re.subn(r"^dvd_root = .*$", line, text, flags=re.M)
    if not found:
        text = text.replace("[paths]\n", f"[paths]\n{line}\n", 1) if "[paths]\n" in text else f"[paths]\n{line}\n{text}"
    config.write_text(text, newline="\n")
    for name, sha in FONTS.items():
        target = out / name
        if target.exists() and hashlib.sha256(target.read_bytes()).hexdigest() == sha:
            continue
        local = Path(WSNX) / "out" / name  # Wii Sports-NX already fetched and checked them
        data = local.read_bytes() if local.exists() else urllib.request.urlopen(FONT_URL + name).read()
        if hashlib.sha256(data).hexdigest() != sha:
            sys.exit(f"{name}: unexpected download")
        target.write_bytes(data)


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    prepare_resort(sys.argv[1])
    prepare_mario_kart(sys.argv[2])
    prepare_output()


if __name__ == "__main__":
    main()
