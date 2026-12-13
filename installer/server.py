#!/usr/bin/env python3
"""The helper behind the web installer: shows docs/install in the browser and runs steps.py.

It listens on this PC only (127.0.0.1) and answers only the page it opened: every request needs the key in that
page's address, so no other website can start or read anything.
"""
import json
import os
import secrets
import subprocess
import sys
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOP = HERE.parent
SITE = TOP / "docs/install"
PORT = 8642
KEY = secrets.token_urlsafe(24)
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
         ".jpg": "image/jpeg"}
FILTERS = {
    "image": "Wii disc images|*.iso;*.wbfs;*.rvz;*.wia;*.ciso;*.gcz;*.nkit.iso|All files|*.*",
    "mii": "Mii parts or a disc image|RFL_Res.dat;RFLRes01.arc;*.iso;*.wbfs;*.rvz|All files|*.*",
    "cover": "Pictures|*.jpg;*.jpeg;*.png;*.webp;*.bmp|All files|*.*",
}


class Job:
    def __init__(self):
        self.lock = threading.Lock()
        self.process, self.step, self.state, self.error, self.folder = None, -1, "idle", "", ""
        self.lines, self.started = [], 0.0

    def start(self, options):
        with self.lock:
            if self.state == "running":
                return "It is already running."
            cmd = [sys.executable, "-u", str(HERE / "steps.py"), options["image"], options["out"]]
            for name in ("mii", "cover"):
                if options.get(name):
                    cmd += [f"--{name}", options[name]]
            (TOP / "build").mkdir(exist_ok=True)
            self.process = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf8",
                                            errors="replace", cwd=TOP, env=dict(os.environ, PYTHONUTF8="1"),
                                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            self.step, self.state, self.error, self.folder, self.lines, self.started = 0, "running", "", "", [], time.time()
            threading.Thread(target=self.follow, args=(self.process,), daemon=True).start()
        return ""

    def follow(self, process):
        with open(TOP / "build/installer.log", "w", encoding="utf8") as log:
            for line in process.stdout:
                line = line.rstrip()
                log.write(line + "\n")
                log.flush()
                with self.lock:
                    if line.startswith("@@step "):
                        self.step = int(line.split()[1])
                    elif line.startswith("@@error "):
                        self.error = json.loads(line[8:])
                    elif line.startswith("@@done "):
                        self.folder = line[7:]
                    elif line:
                        self.lines = (self.lines + [line[:300]])[-200:]
        code = process.wait()
        with self.lock:
            if self.state == "stopping":
                self.state = "idle"
            elif code == 0 and self.folder:
                self.state = "done"
            else:
                self.state = "failed"
                self.error = self.error or "\n".join(self.lines[-8:]) or f"It stopped with code {code}."

    def stop(self):
        with self.lock:
            if self.state != "running":
                return
            self.state = "stopping"
            pid = self.process.pid
        # The compilers it started are its children: the whole tree of this one process ends.
        subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True)

    def view(self):
        with self.lock:
            return dict(state=self.state, step=self.step, error=self.error, folder=self.folder, lines=self.lines[-60:],
                        seconds=int(time.time() - self.started) if self.started else 0)


JOB = Job()
DIALOG = threading.Lock()


def ask(kind):
    """Windows' own file window, because a browser does not tell a page where a file is."""
    if kind == "out":
        body = "$d = New-Object Windows.Forms.FolderBrowserDialog; $d.Description = 'Folder for the finished files'; $r = { $d.SelectedPath }"
    else:
        body = f"$d = New-Object Windows.Forms.OpenFileDialog; $d.Filter = '{FILTERS[kind]}'; $r = {{ $d.FileName }}"
    script = ("[Console]::OutputEncoding = [Text.Encoding]::UTF8; Add-Type -AssemblyName System.Windows.Forms; "
              "$o = New-Object Windows.Forms.Form -Property @{TopMost = $true; ShowInTaskbar = $false; Opacity = 0}; $o.Show(); $o.Activate(); "
              f"{body}; if ($d.ShowDialog($o) -eq 'OK') {{ & $r }}; $o.Dispose()")
    ps = Path(os.environ.get("WINDIR", r"C:\Windows")) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    with DIALOG:
        return subprocess.run([str(ps), "-NoProfile", "-STA", "-Command", script], capture_output=True, text=True, encoding="utf8",
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout.strip()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send(self, code, body, kind="application/json"):
        if not isinstance(body, bytes):
            body = json.dumps(body).encode("utf8")
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def allowed(self):
        return (self.headers.get("Host") == f"127.0.0.1:{self.server.server_port}"
                and secrets.compare_digest(self.headers.get("X-Key", ""), KEY))

    def do_GET(self):
        path = self.path.split("?")[0]
        if path == "/api/status":
            return self.send(200, JOB.view()) if self.allowed() else self.send(403, {})
        name = "index.html" if path == "/" else path[1:]
        file = SITE / name
        if "/" in name or "\\" in name or ".." in name or not file.is_file() or file.suffix not in TYPES:
            return self.send(404, b"Not found", "text/plain")
        self.send(200, file.read_bytes(), TYPES[file.suffix])

    def do_POST(self):
        if not self.allowed():
            return self.send(403, {})
        size = int(self.headers.get("Content-Length") or 0)
        if size > 65536:
            return self.send(413, {})
        try:
            body = json.loads(self.rfile.read(size) or b"{}")
        except ValueError:
            return self.send(400, {})
        if self.path == "/api/pick" and body.get("kind") in (*FILTERS, "out"):
            return self.send(200, {"path": ask(body["kind"])})
        if self.path == "/api/start" and body.get("image") and body.get("out"):
            return self.send(200, {"error": JOB.start({k: str(v) for k, v in body.items() if v})})
        if self.path == "/api/stop":
            JOB.stop()
            return self.send(200, {})
        if self.path == "/api/open" and JOB.folder and Path(JOB.folder).is_dir():
            os.startfile(JOB.folder)
            return self.send(200, {})
        self.send(400, {})


def main():
    server = None
    for port in range(PORT, PORT + 10):
        try:
            server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
            break
        except OSError:
            continue
    if not server:
        sys.exit("No free port between 8642 and 8651.")
    # After the "#": the browser keeps that part to itself.
    address = f"http://127.0.0.1:{server.server_port}/#{KEY}"
    print(f"The installer is open in your browser.\nIf it is not, open this address:\n\n  {address}\n\nKeep this window open. Close it to stop.", flush=True)
    if "--no-browser" not in sys.argv:
        webbrowser.open(address)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        JOB.stop()


if __name__ == "__main__":
    main()
