#!/usr/bin/env python3
"""Re-key the runtime from the saved address map instead of a Mario Kart Wii disc.

rekey.py works out "Mario Kart address -> this game's address" by comparing both games' executables.
Its result is kept in projects/<game>/address_map.csv, so the comparison does not have to be repeated.
This runs rekey.py with only that step replaced. Addresses the saved map lacks come from
address_extra.csv (mkw_addr,new_addr,how,note); an address in neither file stops the run.

    rekey_saved.py <port root> --project <wsports|wsr> --out <runtime dir>
"""
import argparse
import csv
import re
import sys
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("root", type=Path)
ap.add_argument("--project", required=True)
ap.add_argument("--out", type=Path, required=True)
opts = ap.parse_args()

root = opts.root.resolve()
scripts = root / "scripts"
sys.path.insert(0, str(scripts))
project = root / "projects" / opts.project

saved, missing = {}, {}


def load(path, addr_column):
    with path.open(newline="") as fh:
        for row in csv.DictReader(fh):
            new = row[addr_column].strip()
            saved[int(row["mkw_addr"], 16)] = (int(new, 16) if new else None, row["how"])


load(project / "address_map.csv", "wsr_addr")
if (project / "address_extra.csv").exists():
    load(project / "address_extra.csv", "new_addr")


def bases(path):
    text = path.read_text(encoding="utf8")
    return tuple(int(re.search(rf"\b{k}:\s*(0x[0-9A-Fa-f]+)", text)[1], 16) for k in ("sda_base", "sda2_base"))


def map_addr(a):
    if a in saved:
        return saved[a]
    missing[a] = True
    return None, "other"


source = (scripts / "rekey.py").read_text(encoding="utf8")
start = source.index("    rd, td = xmatch.Dol(")
end_mark = "        return None, kind  # rel / other: leave alone\n"
end = source.index(end_mark) + len(end_mark)
source = (source[:start]
          + "    ref_sda, tgt_sda, map_addr = _saved_ref_sda, _saved_tgt_sda, _saved_map_addr\n"
          + "    mkw_names = analyze.mkw_symbol_names()\n"
          + source[end:])
# The map is an input here, so it is not written back.
source = source.replace('"address_map.csv"', '"address_map.last_run.csv"')

import analyze  # noqa: E402

env = {"__name__": "rekey_saved", "__file__": str(scripts / "rekey.py"), "_saved_map_addr": map_addr,
       "_saved_ref_sda": bases(analyze.WIICOMPILED / "projects/mkwii/recomp.yml") if (analyze.WIICOMPILED / "projects/mkwii/recomp.yml").exists()
       else bases(analyze.MKW_MAP.parent / "recomp.yml"),
       "_saved_tgt_sda": bases(project / "recomp.yml")}
exec(compile(source, str(scripts / "rekey.py"), "exec"), env)
here = str(project / "recomp.yml")  # any file that exists: rekey.py only checks that its inputs are there
sys.argv = ["rekey.py", "--ref-dol", here, "--target-dol", here, "--target-symbols", here, "--out", str(opts.out)]
env["main"]()
if missing:
    print("NOT IN THE SAVED MAP:", " ".join(f"0x{a:08X}" for a in sorted(missing)))
    sys.exit(2)
