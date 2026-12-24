# Updates without building again

The games are made from each player's own disc, so they can never be offered for download. A patch can: it lists which parts
of the player's own NRO stay, and carries only what the port itself added. Between two versions it is 1 to 1.5 MB for each game.
The launcher downloads it, makes the new NRO out of the old one, checks it, and only then swaps the files.

## Putting out a version

1. Raise `docs/install/version.json`, for example from 1.2.0 to 1.2.1. Three numbers. What is new goes in `notes`.
2. Build both games and the launcher.
3. Remake the page's engine (`web/README.md`): `make_kit.py`, then `make_engine.py`. **From this same build**, because the
   patches start from the files the page makes.
4. `py updates/make_update.py <wiisports-launcher.nro>`, with the same launcher that went into the engine. It needs numpy once:
   `py -m pip install numpy`.
5. Commit `docs/install` (engine, `updates` and `version.json` together) and push.

Step 4 keeps a copy of the version in `out/releases/<version>/`. **Do not delete that folder, and never publish it**: the next
patches are made from it, and it holds game code. Git ignores it. Without the copy of a version, players who have it must build
again on the page. The five versions before the new one can update.

The first version with this updater has no patches: players build it on the page one last time. Run step 4 for it too, so that
the next version has something to start from.

## When players have to build again anyway

- The translator or its settings changed, so the game's own code came out differently. `make_update.py` notices and stops.
  Publish that version without `docs/install/updates`, and the launcher tells players to build again.
- Their NRO is not the one the page made for their version, for example one of their own builds.
- The launcher's pictures changed size: its patch keeps the player's own.

A changed `perf.cfg` or other settings file does not reach players who update. It holds their settings, so a new default
belongs in the code. New files in `source/sd` do reach them.

## What the script checks

- Every translated function (`func_XXXXXXXX`) must be the player's own one, with nothing but addresses changed.
- No stretch of the new build that the patch adds to may match either game's program from the disc.

It stops and writes nothing if one of them fails.

## On the console

`launcher/src/updater.c` does the update, `patch.c` applies one patch, and `update.c` has the network and the thread. Every
download has its size and SHA-256 in the list. The old files stay as `.bak` until the next update. If the console loses power
during the swap, the launcher puts them back at its next start.

`tests/run.py` runs the same C code on a PC with real builds: the update itself, broken downloads, stopping at any moment, another
build of a game, damaged patches, and a patch maker that is offered game code.
