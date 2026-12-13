#!/usr/bin/env python3
"""Disassemble a stretch of the extracted DOL with capstone (PowerPC, big-endian).
    ppcdis.py [--dol path] addr [count]
Stops at count instructions; a blr is marked so function ends are easy to spot.
"""
import sys
from pathlib import Path

import capstone

sys.path.insert(0, str(Path(__file__).resolve().parent))
from dolpeek import Dol, ROOT  # noqa: E402


def main():
    args = sys.argv[1:]
    dol = ROOT / "work/extracted/sys/main.dol"
    if args and args[0] == "--dol":
        dol, args = Path(args[1]), args[2:]
    d = Dol(dol)
    a = int(args[0], 16)
    n = int(args[1]) if len(args) > 1 else 64
    md = capstone.Cs(capstone.CS_ARCH_PPC, capstone.CS_MODE_32 | capstone.CS_MODE_BIG_ENDIAN)
    for i in range(n):
        addr = a + 4 * i
        w = d.word(addr)
        ins = list(md.disasm(w.to_bytes(4, "big"), addr))
        text = f"{ins[0].mnemonic} {ins[0].op_str}" if ins else f".word 0x{w:08X}"
        print(f"{addr:08X}  {w:08X}  {text}")


if __name__ == "__main__":
    main()
