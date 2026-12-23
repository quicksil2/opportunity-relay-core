"""Check a running local adapter using only the bundled fictional fixture."""
import argparse
import http.client
import json
from pathlib import Path
import secrets
import sys

from adapter import resolve_token
from qualification import review_batch

ROOT = Path(__file__).resolve().parent


def check(port, token):
    payload = json.loads((ROOT / "examples/qualification.json").read_text(encoding="utf-8"))
    results = []

    def request(method, path, body=None, auth=None):
        headers = {"Content-Type": "application/json"}
        if auth is not None:
            headers["Authorization"] = "Bearer " + auth
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=15)
        try:
            conn.request(method, path, body, headers)
            response = conn.getresponse()
            return response.status, json.loads(response.read())
        finally:
            conn.close()

    def record(name, passed):
        results.append({"check": name, "passed": bool(passed)})

    record("health", request("GET", "/healthz") == (200, {"status": "ok"}))
    body = json.dumps(payload)
    record("missing_auth_rejected", request("POST", "/review", body)[0] == 401)
    wrong = secrets.token_hex(32)
    while wrong == token:
        wrong = secrets.token_hex(32)
    record("incorrect_auth_rejected", request("POST", "/review", body, wrong)[0] == 401)
    record("invalid_input_rejected", request("POST", "/review", "{}", token)[0] == 400)
    status, actual = request("POST", "/review", body, token)
    expected = review_batch(payload)
    record("fictional_result_matches_offline_engine", status == 200 and actual == expected)
    record("no_external_writes", isinstance(actual, dict) and actual.get("external_writes") == 0 and actual.get("mode") == "dry_run")
    record("no_submission_endpoint", request("POST", "/submit", "{}", token)[0] == 404)
    return {"status": "passed" if all(r["passed"] for r in results) else "failed", "checks": results}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    try:
        report = check(args.port, resolve_token())
    except (OSError, ValueError, http.client.HTTPException):
        # Do not print request content, credentials, exceptions or response bodies.
        report = {"status": "failed", "error": "Local adapter unavailable or invalid response/secret"}
    print(json.dumps(report, indent=2))
    return 0 if report["status"] == "passed" else 1


if __name__ == "__main__":
    sys.exit(main())
