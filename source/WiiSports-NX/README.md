# WiiSports-NX

Wii Sports as native code through static recompilation with [WiiCompiled](https://github.com/patchzyy/Wiicompiled).
Runs on PC and on Switch: all five sports play. **Start with [notes/HANDOFF.md](notes/HANDOFF.md)** (state, measurements, next steps).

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

State and pending work: [notes/ESTADO.md](notes/ESTADO.md).

## Switch controls

Press a stick for 1.5 s to change the grip:

| Grip | Each player uses | The game sees | After changing |
|---|---|---|---|
| Two Joy-Cons | A pair, or a Pro Controller | Wii Remote + Nunchuk on a pair, Wii Remote on a Pro Controller | The system applet opens |
| One Joy-Con | One Joy-Con, left or right | Wii Remote | Press a button on each controller: first is player 1, next is player 2 |

The choice is saved in `grip.cfg` next to `controls.cfg`. The system applet does not accept a lone Joy-Con, so the one Joy-Con grip does not use it. Attached to the console there is one player and no Nunchuk.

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
