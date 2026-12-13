#!/usr/bin/env python3
"""Find this game's address for an address Wii Sports-NX hard-codes.

Wii Sports-NX's addresses come from re-keying Mario Kart's runtime, so most have a Mario Kart original
in its projects/wsports/address_map.csv. That original re-keyed for Resort (projects/wsr/address_map.csv)
is the answer. ResortCompiled's PAL addresses go through scripts/pal_to_pack.py instead.
    ws_to_wsr.py 800fdb00 80159530 ...
"""
import csv
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WSNX = Path(os.environ.get("WSNX", "D:/XboxGames/Switch/WiiSports-NX"))


def load(path, a, b):
    out = {}
    for row in csv.DictReader(open(path)):
        if row[a] and row[b]:
            out.setdefault(int(row[a], 16), (int(row[b], 16), row["mkw_symbol"], row["how"]))
    return out


def main():
    ws = {v[0]: (k, v[1]) for k, v in load(WSNX / "projects/wsports/address_map.csv", "mkw_addr", "wsr_addr").items()}
    wsr = load(ROOT / "projects/wsr/address_map.csv", "mkw_addr", "wsr_addr")
    for arg in sys.argv[1:]:
        a = int(arg, 16)
        if a not in ws:
            print(f"{a:08X}: not a re-keyed Wii Sports address")
            continue
        mkw, name = ws[a]
        hit = wsr.get(mkw)
        print(f"{a:08X} {name or '?'} mkw {mkw:08X} -> " + (f"{hit[0]:08X} ({hit[2]})" if hit else "unmapped"))


if __name__ == "__main__":
    main()
