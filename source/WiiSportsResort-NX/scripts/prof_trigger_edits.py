"""KartPadNX's sampling profiler (switch/src/prof_switch.cpp) for this game.

Its automatic capture starts on Mario Kart's race clock (RaceManager at 0x809BD730), which this game
never has. Here a second of play is one with more than 3000 display-list draws: fights run at
~9500, a tennis match at ~16000, the menus below 1500. perf.cfg:

    prof_race_seconds 30    seconds recorded per capture (0 = off, the default)
    prof_race_every 1       one capture per stretch of play, sdmc:/switch/wiisportsresort/prof-race-NN.bin
    prof_race_start 10      seconds of play skipped before recording (the fight intro)

Report: python tools/kartpad-toolkit/builder/prof-report.py PROF.bin work/switch/kartpad_full-<NRO>.elf
(the ELF of the very build that recorded it).
"""

EDITS = [
    ("                if (w20 - last20 > 30 && kartpad_prof_race_second) kartpad_prof_race_second();\n",
     "                // Mario Kart's race clock: this game has none there (prof_trigger_edits.py).\n"
     "                (void)last20;\n"),
    ("        line += part;\n        std::copy(dl, dl + 10, lastDl);\n",
     "        line += part;\n"
     "        // Wii Sports: a second of play (scripts/prof_trigger_edits.py) drives the profiler's race capture.\n"
     "        if (dl[3] - lastDl[3] > 3000 && kartpad_prof_race_second) kartpad_prof_race_second();\n"
     "        std::copy(dl, dl + 10, lastDl);\n"),
]
