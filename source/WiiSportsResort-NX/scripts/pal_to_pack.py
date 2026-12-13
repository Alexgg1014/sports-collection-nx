#!/usr/bin/env python3
"""Map Wii Sports Resort PAL (RZTP01) addresses to the pack's Resort (WiiSports2P.dol).

ResortCompiled keys its hooks to RZTP01, and there are no RZTP01 bytes here: only its function map
(external/resortcompiled/projects/wsr/MAP.txt, address and name). The two builds are the same game, so
their functions come in the same order with almost the same sizes. This aligns the two size sequences
(function start to next start) and pairs the functions in equal runs. Inside a paired function an
address keeps its offset.

When the pack's real bytes disagree, nothing here can see it: every hook that uses a mapped address
is listed in work/reports/pal_to_pack.md with how sure the pairing is, and a few are checked by hand
against the pack's code (scripts/check_pairs.py).

Output: work/pal_to_pack.csv (pal,pack,name,run) and work/reports/pal_to_pack.md
Usage as a module: load() -> PalToPack with .func(addr) and .addr(addr).
"""
import bisect
import csv
import difflib
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WSNX = Path(os.environ.get("WSNX", "D:/XboxGames/Switch/WiiSports-NX"))
RC = WSNX / "external/resortcompiled"
OUT = ROOT / "work/pal_to_pack.csv"
SYM_RE = re.compile(r"^(\S+) = \.(\w+):0x([0-9A-Fa-f]{8}); // type:function size:0x([0-9A-Fa-f]+)")


def pal_functions():
    rows = []
    for line in (RC / "projects/wsr/MAP.txt").read_text().splitlines():
        parts = line.split()
        if len(parts) >= 2 and re.fullmatch(r"8[0-9a-fA-F]{7}", parts[0]):
            rows.append((int(parts[0], 16), parts[1]))
    rows.sort()
    return rows


def pack_functions():
    rows = []
    for line in (ROOT / "work/dtk/symbols.txt").read_text().splitlines():
        m = SYM_RE.match(line)
        if m and m[2] in ("init", "text"):
            rows.append((int(m[3], 16), m[1], int(m[4], 16)))
    rows.sort()
    return rows


def sizes(addrs):
    return [b - a for a, b in zip(addrs, addrs[1:])] + [0]


def build():
    pal = pal_functions()
    pack = pack_functions()
    # The PAL map has extra pointer-only entries dtk does not list; dropping entries from the
    # sequence the other side lacks is what the alignment does.
    pa = [a for a, _ in pal]
    ka = [a for a, _, _ in pack]
    sm = difflib.SequenceMatcher(None, sizes(pa), sizes(ka), autojunk=False)
    pairs = []
    for run, (i, j, n) in enumerate(sm.get_matching_blocks()):
        for k in range(n):
            pairs.append((pa[i + k], ka[j + k], pal[i + k][1], n))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["pal", "pack", "name", "run"])
        for p, k, name, n in pairs:
            w.writerow([f"0x{p:08X}", f"0x{k:08X}", name, n])
    named = sum(1 for _, _, name, _ in pairs if not re.match(r"^(fn|func|lbl|sub)_", name))
    short = sum(1 for *_, n in pairs if n < 4)
    report = ROOT / "work/reports/pal_to_pack.md"
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(
        f"# PAL RZTP01 -> pack WiiSports2P.dol\n\n"
        f"PAL map functions: {len(pal)}. Pack dtk functions: {len(pack)}.\n"
        f"Paired: {len(pairs)} ({named} named), of them {short} in runs shorter than 4 (less sure).\n", newline="\n")
    print(f"paired {len(pairs)}/{len(pal)} PAL functions ({len(pack)} in the pack), {short} in short runs")


class PalToPack:
    def __init__(self):
        if not OUT.exists():
            build()
        rows = list(csv.DictReader(OUT.open()))
        self.pal = [int(r["pal"], 16) for r in rows]
        self.pack = [int(r["pack"], 16) for r in rows]
        self.run = [int(r["run"]) for r in rows]
        self.name = [r["name"] for r in rows]
        allpal = [a for a, _ in pal_functions()]
        self.next_pal = {a: b for a, b in zip(allpal, allpal[1:])}
        self.index = {a: i for i, a in enumerate(self.pal)}

    def func(self, addr):
        """Exact function start, or None."""
        i = self.index.get(addr)
        return None if i is None else self.pack[i]

    def addr(self, addr):
        """An address inside a paired function keeps its offset. Returns (pack, run) or None."""
        i = bisect.bisect_right(self.pal, addr) - 1
        if i < 0:
            return None
        start = self.pal[i]
        end = self.next_pal.get(start, start + 4)
        if not start <= addr < end:
            return None
        return self.pack[i] + (addr - start), self.run[i]


def load():
    return PalToPack()


if __name__ == "__main__":
    if "--rebuild" in sys.argv and OUT.exists():
        OUT.unlink()
    build()
