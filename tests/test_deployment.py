"""Secret-source validation and a real loopback smoke test."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest

from adapter import make_server, resolve_token
from smoke import check

ROOT = Path(__file__).resolve().parents[1]
TOKEN = "x" * 48  # Fictional test credential only.


class SecretTests(unittest.TestCase):
    def test_explicit_environment(self):
        self.assertEqual(resolve_token({"RELAY_TOKEN": TOKEN}), TOKEN)

    def test_secret_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "token"
            path.write_bytes((TOKEN + "\r\n").encode("ascii"))
            self.assertEqual(resolve_token({"RELAY_TOKEN_FILE": str(path)}), TOKEN)

    def test_missing_and_conflicting_sources(self):
        for env in ({}, {"RELAY_TOKEN": TOKEN, "RELAY_TOKEN_FILE": "unused"}):
            with self.subTest(env=env), self.assertRaises(ValueError):
                resolve_token(env)

    def test_invalid_token_values(self):
        for token in ("", "short", "x" * 1025, "x" * 32 + "\n",
                      "x" * 32 + " ", "x" * 32 + "é"):
            with self.subTest(token=token), self.assertRaises(ValueError):
                resolve_token({"RELAY_TOKEN": token})

    def test_invalid_secret_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "token"
            with self.assertRaises(ValueError):
                resolve_token({"RELAY_TOKEN_FILE": str(path)})
            for raw in (b"x" * 1025, b"\xff" * 48, b"x" * 32 + b"\x00"):
                path.write_bytes(raw)
                with self.assertRaises(ValueError):
                    resolve_token({"RELAY_TOKEN_FILE": str(path)})


class SmokeTests(unittest.TestCase):
    def setUp(self):
        self.server = make_server("127.0.0.1", 0, TOKEN)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.thread.join, 2)
        self.addCleanup(self.server.shutdown)

    def test_all_smoke_checks(self):
        report = check(self.server.server_port, TOKEN)
        self.assertEqual(report["status"], "passed")
        self.assertEqual(len(report["checks"]), 7)
        self.assertTrue(all(row["passed"] for row in report["checks"]))

    def test_wrong_token_fails(self):
        report = check(self.server.server_port, "z" * 48)
        self.assertEqual(report["status"], "failed")

    def test_cli_exit_codes_and_no_credential_disclosure(self):
        env = {k: v for k, v in os.environ.items() if k not in ("RELAY_TOKEN", "RELAY_TOKEN_FILE")}
        cmd = [sys.executable, str(ROOT / "smoke.py"), "--port", str(self.server.server_port)]
        for token, expected in ((TOKEN, 0), ("z" * 48, 1)):
            result = subprocess.run(cmd, env=dict(env, RELAY_TOKEN=token), capture_output=True,
                                    text=True, timeout=20)
            self.assertEqual(result.returncode, expected)
            self.assertNotIn(token, result.stdout + result.stderr)
            self.assertEqual(json.loads(result.stdout)["status"],
                             "passed" if expected == 0 else "failed")
