"""Enough of GNU patch for this project: unified diffs, offsets, fuzz up to 2, mixed line endings.

Context is compared without trailing whitespace; added lines take the target file's line ending.
"""
import re
from pathlib import Path

HUNK = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


def parse(text):
    """[(old path, new path, [(old start, [(tag, line), ...]), ...]), ...]"""
    lines = text.replace("\r\n", "\n").split("\n")
    files, i = [], 0
    while i < len(lines):
        if lines[i].startswith("--- ") and i + 1 < len(lines) and lines[i + 1].startswith("+++ "):
            old = lines[i][4:].split("\t")[0].strip()
            new = lines[i + 1][4:].split("\t")[0].strip()
            hunks = []
            i += 2
            while i < len(lines):
                m = HUNK.match(lines[i])
                if not m:
                    break
                left, right = int(m[2] or 1), int(m[4] or 1)
                i += 1
                body = []
                while left > 0 or right > 0:
                    line = lines[i] if i < len(lines) else ""
                    i += 1
                    if line.startswith("\\"):
                        continue
                    tag, rest = (line[0], line[1:]) if line else (" ", "")
                    body.append((tag, rest))
                    if tag != "+":
                        left -= 1
                    if tag != "-":
                        right -= 1
                while i < len(lines) and lines[i].startswith("\\"):
                    i += 1
                hunks.append((int(m[1]), body))
            files.append((old, new, hunks))
        else:
            i += 1
    return files


def _strip(path, levels):
    return "/".join(path.split("/")[levels:])


def _find(have, want, guess):
    n = len(want)
    last = len(have) - n
    for distance in range(0, max(guess, last - guess, 0) + 1):
        for at in {guess - distance, guess + distance}:
            if 0 <= at <= last and all(have[at + k] == want[k] for k in range(n)):
                return at
    return None


def apply(text, root, strip=1):
    """Apply a diff under root. Returns (log, ok); a file with a failed hunk is left unchanged."""
    log, ok = [], True
    for old, new, hunks in parse(text):
        name = _strip(new if new != "/dev/null" else old, strip)
        path = Path(root) / name
        creating = old == "/dev/null" or not path.exists()
        if creating and any(tag != "+" for _, body in hunks for tag, _ in body):
            log.append(f"{name}: file not found")
            ok = False
            continue
        raw = "" if creating else path.read_bytes().decode("utf8", "surrogateescape")
        eol = "\r\n" if raw.count("\r\n") * 2 > raw.count("\n") else "\n"
        lines = [] if creating else raw.split("\n")
        shift, failed = 0, False
        for number, (start, body) in enumerate(hunks, 1):
            lead = next((k for k, (t, _) in enumerate(body) if t != " "), 0)
            trail = next((k for k, (t, _) in enumerate(reversed(body)) if t != " "), 0)
            for fuzz in range(3):
                a, b = min(fuzz, lead), min(fuzz, trail)
                part = body[a:len(body) - b]
                want = [s.rstrip() for t, s in part if t != "+"]
                guess = max(start - 1 + a + shift, 0)
                at = _find([s.rstrip() for s in lines], want, guess) if not creating else 0
                if at is not None:
                    break
            if at is None:
                log.append(f"{name}: hunk {number} FAILED at {start}")
                failed = True
                break
            out, k = [], at
            for tag, rest in part:
                if tag == " ":
                    out.append(lines[k])
                    k += 1
                elif tag == "-":
                    k += 1
                else:
                    out.append(rest + ("\r" if eol == "\r\n" else ""))
            if creating:
                lines = out + [""]
            else:
                lines[at:k] = out
            if at != guess or fuzz:
                log.append(f"{name}: hunk {number} offset {at - guess} fuzz {fuzz}")
            shift += (at - guess) + len(out) - (k - at)
        if failed:
            ok = False
            continue
        if new == "/dev/null":
            path.unlink()
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            if path.exists():
                path.unlink()
            path.write_bytes("\n".join(lines).encode("utf8", "surrogateescape"))
        log.append(f"patched {name}")
    return "\n".join(log) + "\n", ok
