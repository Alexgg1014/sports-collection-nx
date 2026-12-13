# Sports Collection NX

*Wii Sports* and *Wii Sports Resort* as native Nintendo Switch homebrew, with one launcher for both. Made through static
recompilation: the games' code is translated to C++ and compiled for the Switch. It is not an emulator.

**[Open the web installer](https://youlax.github.io/sports-collection-nx/install/)**

> [!IMPORTANT]
> This repository has no game code, game data or finished NROs. The installer makes them on your PC from your own disc.
> Do not share the NROs it makes: they contain translated game code.

**Original author:** Alex, who started the port and got both games running.
**Port continued by:** youla, with the work listed under [What changed](#what-changed-since-the-first-version).

## Known issues

- **Speed depends on clock speed.** The games run smoothly at docked clock speeds, not at stock speeds. They raise the
  clocks while they run (CPU 1785 MHz, GPU 768 MHz handheld and 921 docked, memory 1600 MHz) and put them back when they
  close. Expect more heat and battery use. `cpu_boost = false` in `Config.toml` turns this off.
- **Mii avatars can look corrupted**, mostly the small Mii pictures at the top of the screen. This is flagged and will be
  fixed later, not in this version.
- Memory use in Resort grows slowly during a long session. Restart the game after a few hours.
- The first visit to a sport can stutter or pause while its shaders are prepared. The next start has them ready.
- Wii Sports: golf motion is not finished, and some banners can be missing.

## Install

You need Windows 10 or 11, 16 GB of memory, 12 GB of free space, a Switch that runs homebrew, and:

- your own image of the American disc with both games on it (`SP2E01`). Other discs have different builds and are refused.
- the Mii parts, which are not on that disc: `RFL_Res.dat` from your own Wii, or your own Mario Kart Wii disc image.

1. Download `sports-collection-installer.zip` from the web installer page and unpack it to a short path, such as `C:\sports-nx`.
2. Open `Start-Installer.cmd`. The installer opens in your browser.
3. Pick your disc image and press Start. It makes the launcher and both games and puts the game files next to them.
   Everything it needs is in the .zip.
4. Copy the finished `switch` folder to the root of the SD card.
5. On the Switch, hold **R** while starting any game to open the homebrew menu, then open the launcher. The Album does not
   give the games enough memory.

To build from the source code instead, open the same file in a copy of this repository. It then gets about 1.9 GB of
compilers and tools from their own pages.

The installer makes three programs: `wiisports-launcher.nro`, `wiisports.nro` and `wiisportsresort.nro`.

## Launcher

| Button | Does |
|---|---|
| Left / Right, or touch | Choose a game |
| A | Play |
| Y | Music on or off |
| + | Exit |

The tune is an original one, made for this launcher. To use your own, put `music.mp3` in
`/switch/wiisports-launcher/`. Your own pictures: pick a cover in the installer.

## Controls

Press a button on a Joy-Con to join as player 1.

| You want | Do this |
|---|---|
| Remote and Nunchuk for one player | Press a button on the opposite Joy-Con |
| Another player with one Joy-Con | Hold SL + SR on that Joy-Con |
| Split or join a pair later | Hold SL + SR for 1 second |
| Re-center the pointer | Click the stick |

| Wii Remote | Right Joy-Con | Left Joy-Con |
|---|---|---|
| A | A | Right |
| B | ZR | ZL |
| 1 / 2 | X / Y | Up / Left |
| + / - | + / B | SL / - |

## What changed since the first version

- 60 frames a second in most scenes at docked clocks, up from about 20. How it was done is in
  [the porting guide](docs/PORTING-A-WII-GAME.md#6-speed).
- Motion is no longer inverted, and one person can hold two Joy-Cons.
- Fixed: the blank screen in table tennis, the two-player screen, missing and repeating sound, and several crashes.
- Picture up to 720p, never below the Wii's, and shaders prepared before the game starts.
- A launcher, an installer, and builds that need no second disc.

## Make the next Wii port

[docs/PORTING-A-WII-GAME.md](docs/PORTING-A-WII-GAME.md) has the whole method, what went wrong, the tools in this
repository and a prompt to start another game.

| Folder | What is in it |
|---|---|
| `source/` | The port: build script, runtime changes, controllers, address maps |
| `launcher/` | The launcher and its PC preview |
| `installer/` | The helper behind the web installer |
| `docs/` | The website, the installer page and the guide |

## Credits

| Who | What |
|---|---|
| **Alex** | Original author of both ports |
| **youla** | Author of this version |
| [patchzyy](https://github.com/patchzyy/Wiicompiled) | WiiCompiled, the recompiler |
| [redluigi323](https://github.com/redluigi323/ResortCompiled) | ResortCompiled |
| [KawaiiBunga](https://github.com/KawaiiBunga/KartPadNX) | KartPadNX, the Switch toolkit |
| [Luke Street](https://github.com/encounter/aurora) | Aurora and nod |
| [ChanseyIsTheBest](https://github.com/ChanseyIsTheBest/renut_nx_ultimate_base) | The porting and optimising guides this work followed |
| [Guto Recomp](https://github.com/gerisson1996/gow-collection-nx) | The idea of a collection launcher |
| Dolphin, devkitPro, deko3d, Nunito | Replacement fonts, toolchain, graphics API, typeface |

Parts of this version were written with Claude.

Licence: GPLv3, as the projects it comes from. See [LICENSE](LICENSE) and [NOTICE.md](NOTICE.md).

This is an unofficial fan project, not connected to or approved by Nintendo. Game and console names belong to their owners
and are used only to say what the software works with.
