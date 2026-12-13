#!/usr/bin/env python3
"""A view of devkitPro for native CMake. The real install is shared with other projects and stays untouched."""
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

REAL = Path(sys.argv[1])
SHADOW = Path(sys.argv[2])
SHADOW.mkdir(parents=True, exist_ok=True)
for name in ("devkitA64", "libnx", "tools"):
    link = SHADOW / name
    if not link.exists():
        subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(REAL / name)], check=True, capture_output=True)
# Package files name the install prefix, so these two trees are real copies.
portlibs = SHADOW / "portlibs"
if portlibs.is_junction():  # rmtree would refuse it; rmdir drops only the link
    os.rmdir(portlibs)
shutil.rmtree(portlibs, ignore_errors=True)
shutil.copytree(REAL / "portlibs", SHADOW / "portlibs")
here = SHADOW.as_posix().encode()
for f in (SHADOW / "portlibs").rglob("*"):
    if f.is_file() and (f.suffix in (".cmake", ".pc", ".la") or f.name.endswith("-config")):
        data = f.read_bytes()
        if b"/opt/devkitpro" in data:
            f.write_bytes(data.replace(b"/opt/devkitpro", here))
shutil.rmtree(SHADOW / "cmake", ignore_errors=True)
shutil.copytree(REAL / "cmake", SHADOW / "cmake")
init = SHADOW / "cmake/dkp-initialize-path.cmake"
text = init.read_text(encoding="utf8")
text, count = re.subn(r"if\(CMAKE_HOST_WIN32\)\s*message\(FATAL_ERROR[^)]*\)\s*endif\(\)", "", text)
if not count:
    sys.exit("dkp-initialize-path.cmake: host check not found")
init.write_text(text, encoding="utf8", newline="\n")
