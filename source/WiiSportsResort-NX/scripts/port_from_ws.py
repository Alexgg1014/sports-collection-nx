#!/usr/bin/env python3
"""One-time: rewrite the Wii Sports addresses in the scripts copied from Wii Sports-NX to this game's.

Each pair was found by hand (notes/PLAN.md, "Direcciones"): through Mario Kart's original in both
address maps (scripts/ws_to_wsr.py), ResortCompiled's PAL address (scripts/pal_to_pack.py), or the
instruction that holds it (scripts/dolpeek.py). Kept so the derivation can be read and re-run.
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WS_TO_WSR = {
    # GX (ws_to_wsr.py: Mario Kart original re-keyed both ways)
    "800fbff0": "800395e0",  # GXSetBreakPtCallback
    "800fc040": "80039630",  # GXEnableBreakPt (= ResortCompiled PAL 80033620 via pal_to_pack)
    "800fc0e0": "800396d0",  # GXDisableBreakPt (= PAL 800336C0)
    "80101800": "8003ee90",  # GXInitFogAdjTable
    "800fdb00": "8003b0f0",  # GXDrawDone
    "800fde60": "8003b470",  # __GXFinishInterruptHandler
    "800feef0": "8003c500",  # GXCopyTex
    "80159530": "8009aa80",  # DVDReadPrio
    "8010fd20": "8004d350",  # OSLoadContext
    "801043f4": "80041244",  # IOS_Open's body (IOS_Open + 4)
    # By name in both maps
    "800d1d7c": "80016ee8",  # __ieee754_sqrt
    "800d1fc8": "80017134",  # sqrt
    # Same function word for word (dolpeek.py)
    "800db150": "800cbea0",  # KPADReadEx (PAL 800CB890 sits in an unpaired gap)
    # ResortCompiled PAL hook -> pack (pal_to_pack.py)
    "800e5a80": "80023040",  # WPADIsDpdEnabled (PAL 80022F90)
    "801165e0": "80053eb0",  # OSReadROM: Wii Sports' address for ResortCompiled 0006 (PAL 8004D4A0)
    "800e5a20": "80022fe0",  # WPADSetSensorBarPower: for ResortCompiled 0007 (PAL 80022F30)
    # Data
    "804ff500": "806fa6c0",  # r13 (_SDA_BASE_, from __init_registers)
    "804f9184": "806f658c",  # GXSetDrawDoneCallback's slot: stw -16692(r13)
    "804f94a8": "806f68b8",  # AXRegisterAuxACallback: stw -15880(r13)
    "804f94a4": "806f68b4",  # B: -15884(r13)
    "804f94a0": "806f68b0",  # C: -15888(r13)
    "80511118": "807ecbf8",  # __ArenaLo: OSInit lis 0x807F / addi -13320
    "801ac4d0": "800ff930",  # RFLiIsWorking (the unnamed function before RFLiSetWorking)
}
TOKEN = re.compile(r"(?<![0-9A-Fa-f])(8[01][0-9A-Fa-f]{6})(?![0-9A-Fa-f])")


def sub(match):
    old = match.group(1)
    new = WS_TO_WSR.get(old.lower())
    if new is None:
        return old
    return new.upper() if old.upper() == old and any(c.isalpha() for c in old) else new if old.lower() == old else new.upper()


def main():
    for path in sys.argv[1:]:
        p = Path(path)
        text = p.read_text(errors="surrogateescape")
        new = TOKEN.sub(sub, text)
        left = sorted({m.lower() for m in TOKEN.findall(new) if m.lower() not in WS_TO_WSR.values()})
        p.write_text(new, errors="surrogateescape", newline="")
        print(f"{p.name}: addresses left as they were: {' '.join(left) or 'none'}")


if __name__ == "__main__":
    main()
