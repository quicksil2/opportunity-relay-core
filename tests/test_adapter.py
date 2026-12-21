import http.client
import json
from pathlib import Path
import threading
import unittest

from adapter import MAX_BODY, make_server

ROOT = Path(__file__).resolve().parents[1]
TOKEN = "x" * 48  # Fictional test credential only.


class AdapterTests(unittest.TestCase):
    def setUp(self):
        self.payload = json.loads((ROOT / "examples/qualification.json").read_text())
        self.server = make_server("127.0.0.1", 0, TOKEN)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.thread.join, 2)
        self.addCleanup(self.server.shutdown)

    def call(self, method, path, data=None, headers=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=5)
        try:
            conn.request(method, path, body=data, headers=headers or {})
            response = conn.getresponse()
            return response.status, json.loads(response.read())
        finally:
            conn.close()

    def headers(self):
        return {"Authorization": "Bearer " + TOKEN, "Content-Type": "application/json"}

    def test_health(self):
        self.assertEqual(self.call("GET", "/healthz"), (200, {"status": "ok"}))

    def test_review_end_to_end(self):
        status, result = self.call("POST", "/review", json.dumps(self.payload), self.headers())
        self.assertEqual(status, 200)
        self.assertEqual(result["external_writes"], 0)
        self.assertEqual(result["results"][0]["known_data_fit_percent"], 85)

    def test_missing_auth(self):
        self.assertEqual(self.call("POST", "/review", "{}")[0], 401)

    def test_invalid_content_and_size(self):
        headers = {"Authorization": "Bearer " + TOKEN, "Content-Type": "text/plain"}
        self.assertEqual(self.call("POST", "/review", "{}", headers)[0], 415)
        headers = dict(self.headers(), **{"Content-Length": str(MAX_BODY + 1)})
        self.assertEqual(self.call("POST", "/review", "", headers)[0], 413)

    def test_invalid_payload_and_other_endpoint(self):
        self.assertEqual(self.call("POST", "/review", "{}", self.headers())[0], 400)
        self.assertEqual(self.call("POST", "/submit", "{}", self.headers())[0], 404)

    def test_workflow_example_is_manual_and_fictional(self):
        workflow = json.loads((ROOT / "examples/n8n-qualification.json").read_text())
        self.assertFalse(workflow["active"])
        self.assertEqual(workflow["nodes"][0]["type"], "n8n-nodes-base.manualTrigger")
        source = workflow["nodes"][1]["parameters"]["jsCode"]
        payload = json.loads(source.removeprefix("return [{ json: ").removesuffix(" }];"))
        self.assertEqual(payload, self.payload)
        self.assertNotIn("credentials", workflow["nodes"][2])
