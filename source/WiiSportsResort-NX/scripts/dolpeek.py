#!/usr/bin/env python3
"""Print a DOL function's words with the few PowerPC forms these ports need decoded.
    dolpeek.py [--dol path] addr [count]
"""
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class Dol:
    def __init__(self, path):
        self.d = Path(path).read_bytes()
        self.offs = struct.unpack(">18I", self.d[:0x48])
        self.addrs = struct.unpack(">18I", self.d[0x48:0x90])
        self.sizes = struct.unpack(">18I", self.d[0x90:0xD8])

    def word(self, a):
        for o, b, s in zip(self.offs, self.addrs, self.sizes):
            if s and b <= a < b + s:
                return struct.unpack(">I", self.d[o + a - b:o + a - b + 4])[0]
        raise ValueError(hex(a))


def simm(w):
    v = w & 0xFFFF
    return v - 0x10000 if v & 0x8000 else v


def decode(w, a):
    op, rd, ra = w >> 26, (w >> 21) & 31, (w >> 16) & 31
    names = {14: "addi", 15: "addis", 32: "lwz", 36: "stw", 34: "lbz", 38: "stb", 40: "lhz", 44: "sth", 37: "stwu", 24: "ori"}
    if op == 15 and ra == 0:
        return f"lis r{rd},0x{w & 0xFFFF:04X}"
    if op == 18:
        li = w & 0x03FFFFFC
        li = li - 0x04000000 if li & 0x02000000 else li
        t = li if w & 2 else a + li
        return f"b{'l' if w & 1 else ''} 0x{t & 0xFFFFFFFF:08X}"
    if op == 24:
        return f"ori r{ra},r{rd},0x{w & 0xFFFF:04X}"
    if op in names:
        return f"{names[op]} r{rd},{simm(w)}(r{ra})"
    if w == 0x4E800020:
        return "blr"
    return ""


def main():
    args = sys.argv[1:]
    dol = ROOT / "work/extracted/sys/main.dol"
    if args[0] == "--dol":
        dol, args = Path(args[1]), args[2:]
    d = Dol(dol)
    a = int(args[0], 16)
    for i in range(int(args[1]) if len(args) > 1 else 24):
        w = d.word(a + 4 * i)
        print(f"{a + 4 * i:08X}  {w:08X}  {decode(w, a + 4 * i)}")


if __name__ == "__main__":
    main()
