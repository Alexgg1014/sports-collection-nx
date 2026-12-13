#!/usr/bin/env python3
"""Lay out out-switch/SD: everything that goes on the card. Local use only: it holds the user's game."""
import hashlib
import os
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SD = ROOT / "out-switch/SD"
HOME = SD / "switch/wiisportsresort"
NRO = ROOT / "work/switch/ws/build/switch-fullapp/wiisportsresort.nro"
GAME = ROOT / "work/disc_wsr"
FACELIB = ROOT / "out/UserData/NAND/shared2/menu/FaceLib"


def link_tree(src, dst):
    shutil.copytree(src, dst, copy_function=os.link, dirs_exist_ok=True)


def main():
    shutil.rmtree(SD, ignore_errors=True)
    data = HOME / "data"
    data.mkdir(parents=True)
    os.link(NRO, SD / "switch/wiisportsresort.nro")
    link_tree(GAME / "sys", data / "sys")
    link_tree(GAME / "files", data / "files")
    # The runtime's gate reads only the first line; this tree does not come from its extractor.
    (data / ".kartpad-extraction-complete").write_text("KARTPAD-DVD-EXTRACT-V1\n", newline="\n")
    for name in ("font_western.bin", "font_japanese.bin"):
        os.link(ROOT / "out" / name, HOME / name)
    nand = HOME / "NAND/shared2/menu/FaceLib"
    nand.mkdir(parents=True)
    os.link(FACELIB / "RFL_Res.dat", nand / "RFL_Res.dat")
    (HOME / "controls.cfg").write_text(
        "left_remote 0\nacc_sign_x -1\nacc_sign_y 1\nacc_sign_z 1\nacc_clamp 3.4\npointer_yaw 35\npointer_pitch 25\n",
        newline="\n")
    # KartPadNX's display-list shortcuts were measured on Mario Kart's lists. Until they are measured
    # on these, the plain paths: the same ones the PC build runs.
    (HOME / "perf.cfg").write_text("lyt_direct 0\ndl_class_cache 0\ndl_vat_gen_skip 0\ndl_vat_row_mask 0\nztex_skip 0\ngxh_ef_dummy_strip 0\ngxh_inline_capture 0\ngxh_vertex_payload_shadow 0\ngxh_vtx_setter_batch 0\n", newline="\n")
    size = sum(f.stat().st_size for f in SD.rglob("*") if f.is_file())
    print(f"{SD}: {size / 2**30:.2f} GiB, nro sha256 {hashlib.sha256(NRO.read_bytes()).hexdigest()}")


if __name__ == "__main__":
    main()
