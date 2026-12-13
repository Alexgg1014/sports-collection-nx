# Wii Sports NX: handoff (2026-11-18)

Alex (the author) has stopped working on ports. This file is the starting point for whoever continues.
It says what works, what was measured on the console, what was ruled out, and where to start.
The other notes in this folder are working notes, mostly in Spanish. This file points to the parts
of them that matter.

## What this is

Wii Sports turned into a native Switch homebrew (NRO), through static recompilation with
[WiiCompiled](https://github.com/patchzyy/Wiicompiled). The Switch side is built on Kawaii's
[KartPadNX](https://github.com/KawaiiBunga/KartPadNX) toolkit: Aurora (GX on WebGPU) with a deko3d
backend, plus KartPadNX's runtime host, profiler and thread placement. It also runs on PC.

It uses the Wii Sports of the **"Wii Sports + Wii Sports Resort" pack (USA, `SP2E01`)**, specifically
`US/sys/sports/SportsPackUP.dol` (sha1 `57fa1924a967c4ecbd28c6ec6a61b7e823653dd8`). The standalone Wii
Sports disc (`RSPE01`, `RSPP01`) is a different build and is **not supported**: the addresses in
`scripts/post_rekey.py` and `projects/wsports/` belong to the pack's DOL.

The Wii Sports Resort port is a separate project, `WiiSportsResort-NX`, built the same way from the
same pack disc.

## Rules this project kept

- No Nintendo code or data in the repository or in anything public. Translated code, DOLs, NROs and
  game files live in `work/`, `out/` and `out-switch/`, all git-ignored. The NRO contains translated
  game code: share it only the way the original author did (closed testers), or ship a builder.
- KartPadNX code is used with Kawaii's permission (2026-10-31), with credit. Keep crediting Kawaii.
- Ideas were studied from Melee-NX and spm-nx (Eladerino, Super Paper Mario). No code was copied from
  spm-nx. Nothing derived from dusklight-nx (souldb) is in here; keep it that way.

## Build

See `README.md` (setup, `config.env`, `build_all.sh`) and `notes/WORKFLOW.md`.

The Switch build also needs `tools/kartpad-toolkit` and `tools/kartpad-tools`, which `setup.sh` does
not fetch. They come from `KartPadNX-Builder.zip` in the
[KartPadNX releases](https://github.com/KawaiiBunga/KartPadNX/releases). The toolkit used here is dated
2026-10-28 (`aio-toolkit.json`), which is the 0.1.0-Beta builder. `setup.sh` pins the KartPadNX source
itself to 014cd11; `scripts/deko_native_modules.patch` brings in a251f53's deko3d change on top.

For Switch:

```bash
bash scripts/build_switch.sh            # stage + translate + configure + compile (~10-30 min)
bash scripts/build_switch.sh compile    # incremental, ~75 s
py -3 scripts/package_switch.py         # lays out out-switch/SD (local use only: holds your game)
```

`scripts/stage_switch.py` copies the toolkit into `work/switch/ws` and applies this game's edits on
top of it (SD folder, GPU guard, Joy-Con code, disc gate, deko native shader modules, live core
split, diagnostics). If you change a file under `platform/switch/`, either re-stage or copy it over
the staged copy (the staged path is printed by `stage_switch.py`; for example
`platform/switch/wsports_wiimote.cpp` goes to
`work/switch/ws/build/wiicompiled-fpscr/runtime/src/wsports_wiimote.cpp`).

Build options passed through the environment:
- `WSPORTS_BUILD_DIR`: the build directory (default `work/switch/ws/build/switch-fullapp`).
- `WSPORTS_CMAKE_EXTRA`: extra CMake arguments, for example the sample-PGO profile:
  `-DKARTPAD_PGO_PROFILE=<profile>.extbin -DKARTPAD_PGO_ALL=ON`. To record a profile, build with
  `-DKARTPAD_PROFILE_LINES=ON`, play with `prof_roles` set in `perf.cfg`, then run
  `tools/kartpad-toolkit/builder/pgo-gen.py` on the `prof-*.bin` files with that build's ELF.
  Only sample PGO works: the only llvm-profdata available is 23 and the compiler is clang 19.

Keep every NRO with its ELF, named by the first 8 hex digits of the NRO's sha256
(`work/switch/wiisports-<hash>.nro`, `kartpad_full-<hash>.elf`). Profiles and crash addresses are
only readable with the ELF of the same build.

## Game data on the Switch (fixed 2026-11-18, NRO e282cd87)

`platform/switch/wsports_runtime_host.cpp` replaces KartPadNX's data gate, which only accepted a
Mario Kart Wii PAL dump. On launch it takes, in this order:

1. a laid-out `sdmc:/switch/wiisports/data` (the extractor's marker, or `files/Stage` + `sys/fst.bin`);
2. a Dolphin "Extract Entire Disc" of the pack copied into `data/` (or as `data/DATA/`), rearranged
   in place with renames;
3. any `.wbfs` or `.iso` of the pack in `sdmc:/switch/wiisports`, extracted after pressing A
   (`scripts/wsports_disc_gate.py` adds `expectedId` and a path `remap` to KartPadNX's extractor, so
   only the 131 Wii Sports files are written).

The Mii parts (`NAND/shared2/menu/FaceLib/RFL_Res.dat`) are not on the pack disc. The gate copies
them out of a KartPadNX Mario Kart extraction
(`sdmc:/switch/kartpad/data/files/contents/RFLRes01.arc`) or tells the player where to put them.
All three paths were checked on PC with a harness against `scripts/prepare_disc.py`'s layout. On-console
extraction from a real `.wbfs` has not been run yet.

The game also reads `font_western.bin` and `font_japanese.bin` from `sdmc:/switch/wiisports/`. These
are Dolphin's free replacement fonts (GPL), downloaded by `scripts/prepare_disc.py`.

## State (last console run: NRO 406148ed, 2026-11-10)

Works: all five sports boot and play. Mii select and sync, grip selector, and a Joy-Con pair per player as
Wii Remote + Nunchuk, or a single Joy-Con.

| Scene (handheld, stock clocks) | FPS |
|---|---|
| Menus, 1P most scenes | ~60 |
| Boxing 2P | 39-49 (about 40) |
| Tennis 2P | ~40 |
| Heaviest frames (600+ draws) | 26-32 |

Known bugs:
- WINNER and some other banners missing (`notes/banners-boxeo.md`; `ztex_skip` must stay 0).
- Baseball 2P with separate Joy-Cons can stick on the VS screen.
- The VS screen can show an L/R placeholder with the GX HLE thread on.
- Golf motion isn't right yet.
- Left Joy-Con: the pointer is right with the raw gyro (`left_aim` 0, the default). NRO 4cfda1c7
  and later also take the accelerometer raw (the old half turn made swings register only upside
  down). Swings with the left Joy-Con have not been checked on the console since.
  `left_acc_turn 1` in `controls.cfg` brings back the old turn.

## Performance: what was learned

Read `notes/OPTIMIZACION.md` (measurements), `notes/KAWAII-OPTIMIZACION.md` and `notes/SPM-NX.md`.

- **2P in handheld is GPU-bound.** In boxing 2P (run66) deko3d's frame worker waits about 4 ms per
  present for the previous frame's fence, so the GPU (307 MHz handheld) needs about 22 ms per frame.
  In 1P that wait is 0. No CPU change moved 2P FPS, and this is why. The game already renders at the
  Wii's native resolution (`resolution_multiplier 1.0`), so a lower resolution is not the fix.
  The first thing to measure: boxing 2P docked (GPU 768 MHz). If it reaches 55-60, work on GPU cost
  per frame (passes, EFB copies, shaders). The deko3d log line `[dk] frames ...: frame fence X ms`
  gives the GPU wait per present.
- Ruled out on the console, don't redo:
  - DrawDone wait modes: wait at end of frame, no wait (run67). All the same.
  - Moving the frame worker or the GX worker to gx_hle's core (run68): the same, or much worse
    (18-27 FPS).
  - Sample PGO (ws-run67): not measurably faster. The profile has half its samples without line
    info.
- Off because they produce broken command streams: `gxh_ef_dummy_strip`, `gxh_inline_capture`,
  `gxh_vertex_payload_shadow`, `gxh_vtx_setter_batch`.
- Profiler, box 2P: the GX worker spends 20 % in `aurora::gx::fifo::process`, 4 % hashing pipeline
  configs (already cached per generation), and 3 % in `push_offset_indices`. GX HLE spends its time
  in `GXSetVtxAttrFmt` and `worker::append`.
- Not tried yet:
  - Frame overlap: CopyDisp as an in-order present record, so the game starts the next frame while
    the worker finishes. spm-nx is building this; see `notes/SPM-NX.md`.
  - The uber shader from Melee-NX (`aurora-switch-uber-shader.patch`, Kawaii): days of work.

## Live switches in the current NRO

- + and − together cycle the core split (normal, frame worker with gx_hle, GX worker with gx_hle).
  It was a test; normal is best. `[diag] core split` in the log.
- D-pad down on a left Joy-Con cycles the 4 pointer sign modes and saves `left_aim.cfg`.
- Stick click + (+ or −) held 1.5 s switches the grip.

## Logs

`sdmc:/switch/wiisports/kartpad-runtime.log` (and `.prev`), `perf.txt` (it is appended across
sessions, so split it by session before comparing), `prof-*.bin` when `prof_roles` is set in
`perf.cfg`. `scripts/log_report.py` summarizes a log.

## 2026-11-29: rebase to KartPadNX 0.5.0 and GPU lab

- Rebuilt from the handoff snapshot on KartPadNX 0.5.0 (8b4721a; builder toolkit 2026-11-12 in
  `tools/`). Fixes needed: `post_rekey.py` gx_copy anchors (upstream's bucket index), a broken quote
  in the same file, and `native_shader_modules` now skips (0.5.0 ships it). NRO ae02556d.
- `scripts/dk_gpu_lab.py` (staged): a "[dk] gpu frame: X ms avg, Y ms max; barriers N/frame" line every
  30 s from two GPU timestamps per frame, and perf.cfg `dk_pass_l2 0` to drop the L2 invalidation
  from render pass begin/end barriers (one L2 invalidation at frame start instead). NRO 958d32ce.
  Every render pass and copy in KartPadNX's deko3d backend is wrapped in full barriers with an L2
  invalidation; in split screen that is the suspected GPU cost.
- `scripts/console/bot.py`: sys-botbase remote control (buttons, sticks, screenshots), so tests can
  run without someone holding the controller.

## 2026-11-29 (noche): medidas en consola con sys-botbase + piloto (box 1P)

NRO c0224b69 (958d32ce + `[gxw] split`). Piloto: `scripts/gen_autopilot.py boxing`, control con `scripts/console/bot.py`.
- Cuadro ~21 ms (46-50 FPS); GPU 13 ms -> no es GPU. `dk_pass_l2 0` ahorra 0,4 ms GPU, 0 FPS.
- Perfilador off y las 4 `gxh_*` on: sin cambio (21,1-21,3 ms). perf.cfg final: perfilador off, gxh_* off, ztex_skip 0, dk_pass_l2 0.
- gx_worker: busy 920 ms/s pero CPU 45 %. Split: sealWait <1 ms/s, streams 8 ms/s, closures 710 ms/s (~280k/s, 2,5 us c/u).
  Siguiente: ver si las closures bloquean (mutex/fence del ring de deko3d) o si el hilo se queda sin núcleo
  (core 0 con frame_worker 0x2B y presenter 0x2A, prioridad mayor que gx_worker 0x2B). Medir CPU vs pared por closure.
