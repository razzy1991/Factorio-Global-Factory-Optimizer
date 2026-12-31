"""Run Start-GFOE.ps1 for real on Windows, on spare ports and without a browser."""
import ctypes
import http.server
import importlib.util
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "Start-GFOE.ps1"
SHELL = shutil.which("powershell")
HAS_SCHEMA = importlib.util.find_spec("jsonschema") is not None

# Attach to the launcher's own console and press Ctrl+C there, as a player would.
CTRL_C = """
import ctypes, sys, time
k = ctypes.windll.kernel32
k.FreeConsole()
if not k.AttachConsole(int(sys.argv[1])): sys.exit(3)
k.SetConsoleCtrlHandler(None, True)
k.GenerateConsoleCtrlEvent(0, 0)
time.sleep(.5)
"""


def spare_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def listening(port):
    with socket.socket() as s:
        s.settimeout(1)
        return s.connect_ex(("127.0.0.1", port)) == 0


class LauncherText(unittest.TestCase):
    def test_script_is_plain_ascii_for_windows_powershell(self):
        # Windows PowerShell 5.1 misreads UTF-8 without a byte order mark.
        SCRIPT.read_bytes().decode("ascii")


@unittest.skipUnless(sys.platform == "win32" and SHELL, "Windows PowerShell is not available")
class LauncherTests(unittest.TestCase):
    def setUp(self):
        self.ports = spare_port(), spare_port()

    def command(self, *args, script=SCRIPT, python=sys.executable):
        return [SHELL, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", str(script),
                "-BackendPort", str(self.ports[0]), "-FrontendPort", str(self.ports[1]), "-Python", str(python), *args]

    def launch(self, *args, **kwargs):
        run = subprocess.run(self.command(*args, **kwargs), capture_output=True, text=True, timeout=90,
                             cwd=tempfile.gettempdir(), stdin=subprocess.DEVNULL)
        return run.returncode, run.stdout + run.stderr

    def assert_stopped(self):
        self.assertEqual([p for p in self.ports if listening(p)], [])

    def test_check_starts_both_services_then_stops_them(self):
        code, out = self.launch("-Check")
        self.assertEqual(code, 0, out)
        for text in ("Backend ready", "Frontend ready", "Python 3.", "Stopped"):
            self.assertIn(text, out)
        self.assert_stopped()

    def test_repository_path_with_spaces_and_brackets(self):
        with tempfile.TemporaryDirectory() as folder:
            copy = Path(folder) / "my factory [test] & more"
            for part in ("gfoe", "districts", "gui"):
                shutil.copytree(ROOT / "experimental" / part, copy / "experimental" / part,
                                ignore=shutil.ignore_patterns("data", "__pycache__", "screenshots", "engineering"))
            shutil.copy(SCRIPT, copy)
            code, out = self.launch("-Check", script=copy / SCRIPT.name)
            self.assertEqual(code, 0, out)
            self.assertIn("Frontend ready", out)
            self.assert_stopped()

    def test_occupied_port_is_reported_and_its_owner_left_alone(self):
        for index, name in enumerate(("Backend", "Frontend")):
            with self.subTest(name), socket.socket() as other:
                other.bind(("127.0.0.1", 0))
                other.listen()
                self.ports = [spare_port(), spare_port()]
                self.ports[index] = other.getsockname()[1]
                code, out = self.launch("-Check")
                self.assertEqual(code, 1, out)
                self.assertIn(f"{name} port {self.ports[index]} is already in use", out)
                self.assertIn(f"PID {os.getpid()}", out)
                self.assertTrue(listening(self.ports[index]))
                self.assertFalse(listening(self.ports[1 - index]))

    def test_running_gfoe_is_recognised(self):
        class Healthy(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                body = json.dumps(dict(version="0.1", status="ok")).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass

        server = http.server.ThreadingHTTPServer(("127.0.0.1", self.ports[0]), Healthy)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            code, out = self.launch("-Check")
        finally:
            server.shutdown()
            server.server_close()
        self.assertEqual(code, 1, out)
        self.assertIn("GFOE backend is already running", out)

    def test_missing_python_and_missing_files(self):
        code, out = self.launch("-Check", python="no-such-python")
        self.assertEqual(code, 1, out)
        self.assertIn("Python 3.11 or newer was not found", out)
        with tempfile.TemporaryDirectory() as folder:
            shutil.copy(SCRIPT, folder)
            code, out = self.launch("-Check", script=Path(folder) / SCRIPT.name)
            self.assertEqual(code, 1, out)
            self.assertIn("incomplete", out)
        self.assert_stopped()

    def test_game_data_is_opt_in(self):
        code, out = self.launch("-Check")
        self.assertEqual(code, 0, out)
        self.assertIn("Game data: built-in tables", out)

    def test_unusable_game_data_stops_the_launcher(self):
        # Never a silent fallback to the built-in tables.
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "my game [data].json"
            for text, reason in ((None, "was not found"), ("{}", "snapshot")):
                if text:
                    path.write_text(text)
                code, out = self.launch("-Check", "-GameData", str(path))
                self.assertEqual(code, 1, out)
                self.assertIn(reason, out)
                self.assertNotIn("Backend ready", out)
                self.assert_stopped()

    @unittest.skipUnless(HAS_SCHEMA, "needs experimental/game_data/requirements.txt")
    def test_game_data_path_is_relative_to_the_player(self):
        from .test_game_catalog import snapshot
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "my game [data].json"
            path.write_text(json.dumps(snapshot()))
            code, out = self.launch("-Check", "-GameData", os.path.relpath(path, tempfile.gettempdir()))
            self.assertEqual(code, 0, out)
            self.assertIn("my game [data].json, Factorio 2.1.25", out)

    def test_backend_that_cannot_import_is_explained(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "experimental/gfoe").mkdir(parents=True)
            (root / "experimental/gui").mkdir()
            (root / "experimental/gui/index.html").write_text("GFOE")
            (root / "experimental/gfoe/api.py").write_text("import a_module_nobody_has\n")
            shutil.copy(SCRIPT, root)
            code, out = self.launch("-Check", script=root / SCRIPT.name)
            self.assertEqual(code, 1, out)
            self.assertIn("a_module_nobody_has", out)
            self.assertIn("could not be loaded", out)

    def test_ctrl_c_stops_both_services(self):
        # A parent started with Ctrl+C disabled, as some CI shells are, passes that on. Clear it.
        ctypes.windll.kernel32.SetConsoleCtrlHandler(None, False)
        startup = subprocess.STARTUPINFO(dwFlags=subprocess.STARTF_USESHOWWINDOW)     # hidden
        run = subprocess.Popen(self.command("-NoBrowser"), startupinfo=startup,
                               creationflags=subprocess.CREATE_NEW_CONSOLE)
        try:
            deadline = time.monotonic() + 45
            while not all(map(listening, self.ports)) and time.monotonic() < deadline:
                self.assertIsNone(run.poll())
                time.sleep(.2)
            url = f"http://127.0.0.1:{self.ports[0]}/api/health"
            self.assertEqual(json.load(urllib.request.urlopen(url, timeout=5))["status"], "ok")
            time.sleep(2)
            self.assertIsNone(run.poll())
            subprocess.run([sys.executable, "-c", CTRL_C, str(run.pid)], check=True, timeout=15)
            run.wait(20)
            self.assert_stopped()
        finally:
            if run.poll() is None:
                subprocess.run(["taskkill", "/T", "/F", "/PID", str(run.pid)], capture_output=True)


if __name__ == "__main__":
    unittest.main()
