#!/usr/bin/env python3
"""Autopilot scripts for sdmc:/switch/wiisports/wsports_script.txt and the PC build.

    py -3 scripts/gen_autopilot.py boxing|tennis OUT.txt

The clock of these scripts stops during loads on Switch, so the same timing holds on both.
"""
import sys

A, AB, PUNCH = 0x800, 0xC00, 0x10000
SPORTS = {"tennis": -0.64, "bowling": 0.01, "boxing": 0.68}
lines = [(0.0, 0.95, -0.95, 0)]
t = 1.0


def press(x, y, buttons=A, settle=0.8, after=2.5):
    global t
    lines.append((t, x, y, 0))
    t += settle
    lines.append((t, x, y, buttons))
    t += 0.2
    lines.append((t, x, y, 0))
    t += after


def swing(count, x=0.0, y=0.42):
    global t
    for _ in range(count):
        lines.append((t, x, y, PUNCH))
        t += 0.6
        lines.append((t, x, y, 0))
        t += 0.6


sport = sys.argv[1]
for _ in range(6):  # strap, then title; the corner hits nothing on the menu
    press(0.95, -0.95, AB, 0.3, 1.8)
t += 4
press(-0.65, SPORTS[sport])
press(-0.10 if sport == "boxing" else -0.70, -0.20)  # one player
for _ in range(3):
    press(-0.30, -0.25)  # first Mii
for _ in range(16):
    press(0.0, 0.42, AB)  # confirmation buttons and advice screens
if sport == "tennis":
    for _ in range(4):
        press(-0.62, 0.80, AB)  # single game
swing(60)
with open(sys.argv[2], "w", newline="\n") as f:
    for s, x, y, b in lines:
        f.write(f"{s:.2f} {x} {y} {b:x}\n")
print(sport, len(lines), "steps", round(t), "s")
