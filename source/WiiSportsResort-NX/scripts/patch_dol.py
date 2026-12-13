#!/usr/bin/env python3
"""Write the DOL the translator uses: the disc's code with hardware reads that have no HLE replaced.

Translated code touches guest memory directly, so these reads fault on every host. Rewriting the
instruction works the same on PC and Switch. analyze_ws.py and xmatch keep using the original DOL.
"""
import hashlib
import re
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "work/extracted/sys/main.dol"
DST = ROOT / "work/extracted/sys/main_patched.dol"
MANIFEST = ROOT / "projects/wsr/recomp.yml"

# VI registers read inline by the OS font code and the retrace path: display off, analog, 27 MHz clock.
ZERO_READS = {0xCC002002, 0xCC00206C, 0xCC00206E}
LOOKBACK = 16
D_FORM_WRITES = {14, 24, 25, 32, 33, 34, 35, 40, 41, 42, 43}  # addi, ori, oris, loads


def base_register_value(d, section, n, reg):
    """Value of the lis that set reg before instruction n, or None if something else wrote it."""
    for k in range(n - 1, max(n - LOOKBACK, 0) - 1, -1):
        w = struct.unpack(">I", d[section + k * 4:section + k * 4 + 4])[0]
        op = w >> 26
        if op == 15 and (w >> 21) & 31 == reg:
            return (w & 0xFFFF) << 16 if (w >> 16) & 31 == 0 else None
        if (op == 18 and w & 1) or (op in D_FORM_WRITES and (w >> 21) & 31 == reg):  # bl clobbers it
            return None
    return None


def main():
    d = bytearray(SRC.read_bytes())
    off = struct.unpack(">18I", d[:0x48])
    addr = struct.unpack(">18I", d[0x48:0x90])
    size = struct.unpack(">18I", d[0x90:0xD8])
    patched = []
    for i in range(7):
        if not size[i]:
            continue
        for n in range(1, size[i] // 4):
            p = off[i] + n * 4
            w = struct.unpack(">I", d[p:p + 4])[0]
            if w >> 26 != 40:  # lhz
                continue
            rd, ra, imm = (w >> 21) & 31, (w >> 16) & 31, w & 0xFFFF
            base = base_register_value(d, off[i], n, ra)
            if base is not None and base + imm in ZERO_READS:
                d[p:p + 4] = struct.pack(">I", 0x38000000 | rd << 21)  # li rd, 0
                patched.append(addr[i] + n * 4)

    # GXPeekZ (8003B320) reads the EFB through 0xC8000000, which no host maps; the translator inlines
    # it, so no hook can stand in. Only caller: the skydive's sun lens flare (802A8904), console run 6
    # crashed there on jumping out of the plane. Answer the far plane (0x00FFFFFF): nothing in front.
    def word_at(a):
        for i in range(18):
            if size[i] and addr[i] <= a < addr[i] + size[i]:
                return off[i] + a - addr[i]
        sys.exit(f"{a:#x} is not in the DOL")
    peek = {0x8003B330: (0x5006B212, 0x3800FFFF),   # rlwimi r6,r0,22,8,9 -> li r0,-1
            0x8003B334: (0x80060000, 0x5400023E)}   # lwz r0,0(r6)        -> clrlwi r0,r0,8
    for a, (old, new) in peek.items():
        p = word_at(a)
        w = struct.unpack(">I", d[p:p + 4])[0]
        if w != old:
            sys.exit(f"GXPeekZ at {a:#x}: expected {old:#010x}, found {w:#010x}")
        d[p:p + 4] = struct.pack(">I", new)
    patched.append(0x8003B334)
    DST.write_bytes(d)
    sha = hashlib.sha256(d).hexdigest()
    text = MANIFEST.read_text()
    text = re.sub(r"path: \S*main(_patched)?\.dol", f"path: {DST.as_posix()}", text)
    text = re.sub(r"sha256: [0-9a-f]{64}", f"sha256: {sha}", text)
    MANIFEST.write_text(text, newline="\n")
    print(f"patched {len(patched)} reads:", " ".join(hex(a) for a in patched))


if __name__ == "__main__":
    main()
