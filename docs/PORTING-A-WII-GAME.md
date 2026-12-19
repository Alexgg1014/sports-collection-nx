# Porting a Wii game to the Switch

How this port was made, in the order that works, with the tools it left behind. The examples are from *Wii Sports* and
*Wii Sports Resort*, but the method is not tied to them.

Two rules from the start: use your own disc, and publish the tools, never the result. A finished NRO contains translated
game code.

## 1. How it works

```
main.dol (PowerPC)
   | WiiCompiled's translator: every function becomes a C++ function
   v
C++ shards  +  runtime (guest memory, threads, HLE of the Wii's SDK)  +  Aurora (the Wii's GPU)  +  deko3d
   | clang for aarch64, libnx
   v
game.nro
```

It is not an emulator: there is no CPU interpreter or JIT on the console. What is emulated is the edge of the game: the
SDK functions it calls for graphics, sound, files, threads and controllers.

| Part | From | What it does |
|---|---|---|
| Translator and runtime | [WiiCompiled](https://github.com/patchzyy/Wiicompiled) | PowerPC to C++, guest memory, SDK functions |
| Moving it to another game | [ResortCompiled](https://github.com/redluigi323/ResortCompiled) | Finds the SDK functions in a new game |
| Switch toolkit | [KartPadNX](https://github.com/KawaiiBunga/KartPadNX) | Host, deko3d back end, build tools for plain Windows |
| Graphics | [Aurora](https://github.com/encounter/aurora) | The Wii's GX on WebGPU |

## 2. Find the SDK in your game

The runtime replaces SDK functions by address, and its addresses are Mario Kart Wii's. A new game has the same functions
somewhere else. `scripts/xmatch.py` compares the two executables, function by function, with addresses masked out.
`scripts/rekey.py` then rewrites the runtime for the new game.

That comparison needs a Mario Kart disc once. Its result is saved in `projects/<game>/address_map.csv`, and
`source/rekey_saved.py` uses the saved map, so nobody else needs that disc to build.

**Check the exact executable.** Record its hash and refuse any other. The same game on another disc is often another
build with every address moved.

**Hook the caller, not a tiny function.** The translator inlines small leaf functions, so a replacement for one never
runs, and nothing tells you.

## 3. Get it to boot

1. Let unsupported instructions become traps, so the translation finishes, and fix the ones that are really reached.
2. Log every SDK function that has no replacement, with the caller's address.
3. Work on a PC build as long as you can. It starts in seconds and has a debugger.
4. Games on a shared disc can expect a menu to have prepared things. Here that menu sets the current folder, so the
   port lays the files out as the menu leaves them (`targets()` in `web/build_pc.py`).

## 4. Numbers: where translation goes wrong quietly

The worst bugs here did not crash. They gave slightly or completely wrong numbers.

- **Paired singles.** A Wii float register is one double or two floats. The translator converts where the two meet, and it
  missed three cases: merged loads at a branch target, functions that return a pair on some paths only, and calls through
  a pointer. In Resort the ball's position became invalid and the screen went blank after a serve. The fix is
  `fix_paired_floats()` in `source/build_nx.py`.
- **Find the first bad number, not the last.** `trap_nans()` (set `WSR_NAN_TRAPS=1`) logs the first place that stores an
  invalid float: `[nan] function line`. It is slow, so it is off in normal builds.
- **Run the game's own code on a PC.** The motion was inverted in every MotionPlus sport. Reading code did not settle the
  signs. Running the game's own solver with known movements did: each rotation came out backwards.

## 5. Graphics

- **Match the hardware first, then shorten.** Automatic resolution, texture filtering and barriers were all tuned against
  the GPU timer, and the timer itself was wrong at first: its unit was off, so "13 ms" was 21 ms. Check a timer against
  a known load before believing it.
- **Shaders.** Compile in the background, save the list of pipelines, and prepare them behind a loading screen at the next
  start. Write the list with a journal: homebrew is often closed in the middle of a write.
- **A watchdog must know about pauses.** Ours counted the HOME menu and long shader compiles as a hang and closed the game.

## 6. Speed

Target: 16.7 ms a frame, which is 60 frames a second. **Measure, change one thing, measure again on the console.**

1. Split the frame: game thread, graphics threads, GPU, waiting. The log's `[stages]` line has all of it. Work on the
   longest one only.
2. Record which code takes the time. `prof_race_seconds 20` in `perf.cfg` samples all threads during a match. The ELF in
   `out/` has line tables, so addresses become source lines.
3. Look at time waiting as well as time working.

What made a difference here, biggest first:

| Found | Changed | Where |
|---|---|---|
| Memory became fragmented: after 35 minutes half of the renderer's time went into `malloc` | Small blocks come from fixed pools | `source/tooling/malloc_switch.c` |
| Every object queued about 25 messages nobody read, 1.2 million a second | Dropped when they are written | `extra_edits.py` |
| The game asked the graphics thread for the vertex layout up to 4,700 times a second and waited | Answered from a copy, checked later | `extra_edits.py` |
| Multiply-add ran as a called helper in double precision | One single-precision instruction where the inputs are single | `single_fma()` in `build_nx.py` |
| Collision code was mostly register conversions | Shorter paired load, store and compare | `extra_edits.py` |
| Threads were pinned to cores that were busy | Workers may use any free core | `extra_edits.py` |

Other lessons:

- Do not let a port raise the console's clocks. Safe limits differ per console, and players may not know it happens. Log the
  clocks instead, so that you know what a measurement was made at. The times here were measured with raised clocks.
- Sound that repeats or is missing can be a scheduling fault. Here the sound loader only ran when a frame was on time.
- Run an allocator or lock on a PC under many threads before it goes to a console.

## 7. Controllers

A Wii Remote is a pointer, an accelerometer and, with MotionPlus, a gyroscope. A Joy-Con has the last two, so the pointer
is worked out from rotation and needs a re-center button.

- Each game asks for an extension per sport. Report a Nunchuk only when the game's own check wants one, or it says
  "unplug the extension".
- Decide who is player 2 on purpose. In the first builds any touch of a second Joy-Con made a new player, so one person
  with two Joy-Cons never got a Nunchuk. Then the opposite Joy-Con completed the pair and SL + SR added a player, but
  worn SL and SR buttons are common. Now a menu on screen lists every controller and what it is (`OpenPlayerMenu` in
  `wsports_wiimote.cpp`).

## 8. Miis

Wii games draw Miis with a library that reads every face, eye and hairstyle from a system file, `RFL_Res.dat`. It is on no
game's disc except Mario Kart Wii's. Every Switch has the same parts in a system archive, `0100000000000802`, in more detail
and another format. `source/tooling/mii/` converts them on the console at the first start:

- The order of the parts is the same on both consoles, apart from a few slots for surprised and winking faces.
- The pictures are four times as large, in BC4, BC5 and ASTC. They are averaged down and packed in the Wii's formats.
- The shapes have up to twice the triangles, and the Wii's buffers have a fixed size that nothing checks. Points are removed
  in order of least visible change until everything fits. The face must also stay below the layer with eyes and mouth.

`test_mii_parts.c` runs the same code on a PC.

## 9. The build

`source/build_nx.py` runs on plain Windows, without Git Bash or an installed devkitPro.

| Step | Does |
|---|---|
| `tools` | Unpacks the toolkit and gets the compilers, each checked against its hash |
| `stage` | Copies the toolkit, re-keys the runtime, applies all edits |
| `translate` | Executable to C++, then the post-passes |
| `configure`, `compile` | CMake, clang, NRO |

Every edit names the exact text it replaces and stops the build when that text is not there exactly once. Keep that rule:
a patch that silently does not apply costs days.

| File | Use it for |
|---|---|
| `source/rekey_saved.py` | Building without a reference disc |
| `source/tooling/extra_edits.py` | All shared changes to the runtime and renderer, in order, with reasons |
| `source/tooling/malloc_switch.c` | The pool allocator and the leak tracer |
| `source/tooling/mii/` | The Switch's Mii parts as a Wii file |
| `source/tooling/winpatch.py` | `patch` in Python |
| `source/*/scripts/xmatch.py`, `rekey.py`, `analyze.py` | Finding SDK functions in a new game |
| `launcher/` | A launcher that chains to other NROs, with a PC preview |
| `docs/install/`, `web/` | Letting people build from their own disc, inside a web page |

## 10. Give people a builder

Do not host NROs: they have translated game code in them. Build them in the player's browser instead. The page in
`docs/install` reads the player's own disc, translates and compiles the games with WebAssembly builds of the translator and
of clang, links them with libraries that were compiled beforehand, and writes a folder for the SD card. Nothing is uploaded
and the player installs nothing. [web/README.md](../web/README.md) has the recipe and what to change for another game.

Compare the page's results with your PC build before you publish: the data files must be identical, and so must the machine
code of a few large files.

Test with a real folder in a normal Chrome or Edge too. There they refuse some file names, `.cfg` among them, which the browser's
own storage accepts. Such files get `.txt` added by the page, and the game takes it off at its next start.

## A prompt to start the next port

```text
Port <GAME> (<DISC ID>) to the Nintendo Switch with the method in docs/PORTING-A-WII-GAME.md.
My own disc image: <PATH>. New folder: <PATH>. Treat the disc image and this repository as read only.
Work in this order, and show me evidence before moving on:
1. Read the executable's hash and list which SDK functions were found and which are missing.
2. A PC build that reaches the first screen. List every function without a replacement that was called.
3. The first Switch build. I test on the console and send you the logs.
4. Wrong numbers and broken pictures: find the first wrong value before changing code.
5. Speed: name the longest part of the frame from a recording, change one thing, build, and I test again.
Never publish translated code, NROs or game files.
```
