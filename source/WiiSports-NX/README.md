# WiiSports-NX

Wii Sports as native code through static recompilation with [WiiCompiled](https://github.com/patchzyy/Wiicompiled).
Runs on PC and on Switch: all five sports play.

No Nintendo code or data belongs in this repository. Translated code, DOLs and NROs stay in `work/` and `out/`, which are ignored by git and must not be published.

## You need

- Windows with Git Bash, Python 3.14 (`py -3`) and the GitHub CLI.
- Your own *Wii Sports + Wii Sports Resort* USA dump (`SP2E01`).
- Your own clean *Mario Kart Wii* PAL dump (`RMCP01`). It is the reference for function names and the source of the Mii parts.

## Build

```bash
bash scripts/setup.sh
cp config.env.example config.env
bash scripts/build_all.sh
```

`setup.sh` pins toolchains in `tools/` and sources in `external/`. Edit `config.env` with your dump paths before building. `build_all.sh` regenerates the runtime, translates, compiles and runs a boot test. `--runtime` stops after regenerating the runtime, and `git diff runtime` then shows any change.

## Switch controls

With two or more controllers connected, a players menu opens at start (`OpenPlayerMenu` in `wsports_wiimote.cpp`). Each controller presses a button to be listed; left or right on it picks a player, the Nunchuk of a player holding the opposite Joy-Con, or not playing; + or - starts. A stick pressed with + or - for 1.5 s opens it again. It needs no SL + SR. With one controller at start, the first button press is player 1 and the opposite Joy-Con becomes its Nunchuk. Attached to the console there is one player and no Nunchuk.

| Wii Remote | Right Joy-Con | Left Joy-Con |
|---|---|---|
| A | A | D-pad right |
| B | ZR | ZL |
| 1 | X | D-pad up |
| 2 | Y | D-pad left |
| + | + | SL |
| - | - or B | - |

## Credits

WiiCompiled by patchzyy (GPLv3), ResortCompiled by redluigi323 (GPLv3, `scripts/analyze.py`, `xmatch.py`, `rekey.py` and the runtime patches), KartPadNX by KawaiiBunga (GPLv3), used with their permission; Aurora and nod by Luke Street; Dolphin's replacement fonts; the Joy-Con axis conversion follows nezumiiruka (GPLv2+).

License: GPLv3, as the projects it derives from. See [LICENSE](LICENSE).
