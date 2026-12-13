"""Run one of the project's Python scripts on plain Windows.

    run_step.py <script.py> [args...]

The embeddable Python does not put a script's folder on sys.path, and the scripts call GNU patch.
This adds the folder, and answers "patch" with winpatch.py. Scripts started by scripts get the same.
"""
import os
import runpy
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import winpatch  # noqa: E402

real_run = subprocess.run


def run(cmd, *args, **kw):
    if isinstance(cmd, (list, tuple)) and cmd:
        head = [str(c) for c in cmd]
        if Path(head[0]).stem.lower() == "patch":
            root = kw.get("cwd") or (head[head.index("-d") + 1] if "-d" in head else os.getcwd())
            text = kw.get("input")
            if text is None:
                text = Path(head[head.index("-i") + 1]).read_bytes().decode("utf8", "surrogateescape")
            out, ok = winpatch.apply(text, root)
            print(out, end="")
            if not ok and kw.get("check"):
                raise subprocess.CalledProcessError(1, head, out)
            return subprocess.CompletedProcess(head, 0 if ok else 1, out, "")
        if head[0] == sys.executable and len(head) > 1 and head[1].endswith(".py"):
            cmd = [sys.executable, str(Path(__file__).resolve()), *head[1:]]
    return real_run(cmd, *args, **kw)


subprocess.run = run
script = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(script.parent))
sys.argv = [str(script), *sys.argv[2:]]
runpy.run_path(str(script), run_name="__main__")
