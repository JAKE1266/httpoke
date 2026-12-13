from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import threading
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def _send(self, status, body=b"", headers=()):
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        for name, value in headers:
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/redirect":
            self._send(302, headers=[("Location", "/target")])
        elif self.path == "/target":
            self._send(200, "中文响应".encode("utf-8"))
        else:
            body = json.dumps({"path": self.path, "ua": self.headers.get("User-Agent", "")}).encode("utf-8")
            self._send(200, body)


def run(command, *, cwd: Path, env=None) -> str:
    result = subprocess.run(
        [str(item) for item in command],
        cwd=str(cwd),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if result.returncode != 0:
        raise RuntimeError(
            "Command failed: {}\n{}\n{}".format(
                " ".join(str(item) for item in command),
                result.stdout,
                result.stderr,
            )
        )
    return result.stdout


def main() -> int:
    wheels = sorted((ROOT / "dist").glob("httpoke-*.whl"))
    if len(wheels) != 1:
        raise RuntimeError("Expected exactly one httpoke wheel in dist/, found {}".format(len(wheels)))
    wheel = wheels[0].resolve()

    with zipfile.ZipFile(wheel) as archive:
        names = set(archive.namelist())
        if not {"httpoke/cli.py", "httpoke/core/client.py", "httpoke/_vendor/cjktable/core.py"}.issubset(names):
            raise RuntimeError("Wheel is missing httpoke or its vendored cjktable")
        if any(name.startswith("cjktable/") for name in names):
            raise RuntimeError("Wheel must not ship a top-level cjktable package")
        metadata_name = next(name for name in names if name.endswith(".dist-info/METADATA"))
        metadata = archive.read(metadata_name).decode("utf-8")
        requirements = [line for line in metadata.splitlines() if line.startswith("Requires-Dist:")]
        if requirements:
            raise RuntimeError("Wheel must not declare runtime dependencies: {}".format(requirements))

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base_url = "http://127.0.0.1:{}".format(server.server_address[1])

    try:
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            work = base / "work"
            work.mkdir()
            venv = base / "venv"
            scripts = venv / ("Scripts" if os.name == "nt" else "bin")
            python = scripts / ("python.exe" if os.name == "nt" else "python")
            executable = scripts / ("httpoke.exe" if os.name == "nt" else "httpoke")

            run([sys.executable, "-m", "venv", str(venv)], cwd=work)
            run([python, "-m", "pip", "install", "--no-index", "--no-deps", wheel], cwd=work)

            module_info = run(
                [python, "-c", "import httpoke; from httpoke._vendor import cjktable; print(httpoke.__file__); print(cjktable.__file__); print(httpoke.__version__)"],
                cwd=work,
            ).splitlines()
            if len(module_info) != 3 or any("site-packages" not in line for line in module_info[:2]):
                raise RuntimeError("Installed modules did not resolve from the clean virtual environment")
            installed_version = module_info[2].strip()

            version = run([executable, "--version"], cwd=work).strip()
            if version != "httpoke {}".format(installed_version):
                raise RuntimeError("Console script version mismatch: {}".format(version))
            help_text = run([executable, "--help"], cwd=work)
            if "--json" not in help_text or "--body-only" not in help_text:
                raise RuntimeError("Console script help output is incomplete")

            report = json.loads(run([executable, "GET", base_url + "/get", "--json"], cwd=work))
            if report["status"] != 200 or report["error"] is not None:
                raise RuntimeError("Installed CLI request failed: {}".format(report))
            if json.loads(report["body"])["path"] != "/get":
                raise RuntimeError("Installed CLI returned an incorrect response body")
            timing = report["timing"]
            if timing["connect"] < 0 or timing["ttfb"] < timing["connect"] or timing["total"] < timing["ttfb"]:
                raise RuntimeError("Installed CLI returned invalid timing: {}".format(timing))

            body = run([executable, "GET", base_url + "/redirect", "-L", "--body-only"], cwd=work)
            if body != "中文响应\n":
                raise RuntimeError("Installed CLI lost UTF-8 response text: {!r}".format(body))
            redirect = json.loads(run([executable, "GET", base_url + "/redirect", "-L", "--json"], cwd=work))
            if redirect["status"] != 200 or [hop["status"] for hop in redirect["hops"]] != [302, 200]:
                raise RuntimeError("Installed CLI did not preserve the redirect chain")
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)

    print("Installed wheel smoke test: PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
