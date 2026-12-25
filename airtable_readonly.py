"""Explicit local, GET-only Airtable connectivity check; no record values retained or printed."""
import argparse
import getpass
import json
import re
import sys
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, build_opener, HTTPRedirectHandler
from executive_preview import FIELD_TYPES

SCOPES = {"data.records:read", "schema.bases:read"}
TABLES = ("Research Inbox", "Execution Log", "Opportunities")
ORIGIN = "https://api.airtable.com"
MAX_RESPONSE = 8 * 1024 * 1024


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def valid_id(value, prefix):
    return isinstance(value, str) and re.fullmatch(prefix + r"[A-Za-z0-9]{14}", value) is not None


class GateError(Exception):
    pass


class Client:
    def __init__(self, token):
        if not token or not token.isascii() or any(not 33 <= ord(c) <= 126 for c in token):
            raise GateError("Invalid token format")
        self._token = token
        self._opener = build_opener(NoRedirect())

    def matches_pat_id(self, confirmed_pat_id):
        token_id, separator, secret = self._token.partition(".")
        return (valid_id(confirmed_pat_id, "pat") and separator == "."
                and bool(secret) and token_id == confirmed_pat_id)

    def get(self, path, query=()):
        url = ORIGIN + path + ("?" + urlencode(query) if query else "")
        request = Request(url, headers={"Authorization": "Bearer " + self._token},
                          method="GET")
        try:
            with self._opener.open(request, timeout=20) as response:
                data = response.read(MAX_RESPONSE + 1)
                if len(data) > MAX_RESPONSE:
                    raise GateError("Response exceeds maximum size")
                result = json.loads(data)
                if not isinstance(result, dict):
                    raise GateError("Unexpected response shape")
                return result
        except HTTPError as error:
            raise GateError("Airtable returned HTTP " + str(error.code)) from None
        except (URLError, OSError, ValueError):
            raise GateError("Airtable connection or response failed") from None


def check(client, base, confirmed_pat_id=None):
    if not valid_id(base, "app"):
        raise GateError("Invalid base ID")
    identity = client.get("/v0/meta/whoami")
    if confirmed_pat_id is not None and not client.matches_pat_id(confirmed_pat_id):
        raise GateError("Saved token does not match the independently confirmed PAT ID")
    if "scopes" in identity:
        scopes = identity["scopes"]
        if not isinstance(scopes, list) or set(scopes) != SCOPES:
            raise GateError("Exact read-only scopes could not be established")
        scope_source = "whoami_api"
    elif (confirmed_pat_id is not None and valid_id(identity.get("id"), "usr")):
        # PAT whoami can omit scopes. The ID must match a token whose exact
        # scopes and single-base resource were independently reviewed in Builder Hub.
        scope_source = "builder_hub_confirmed_pat_id"
    else:
        raise GateError("API omitted scopes; independently confirmed PAT ID required")
    # Fail closed if any other accessible base is visible. This does not prove
    # a workspace grant excludes future bases; confirm token resources in Airtable.
    bases, cursor = [], None
    for _ in range(100):
        page = client.get("/v0/meta/bases", [("offset", cursor)] if cursor else [])
        bases.extend(b["id"] for b in page["bases"])
        cursor = page.get("offset")
        if not cursor:
            break
    else:
        raise GateError("Base pagination limit exceeded")
    if bases != [base]:
        raise GateError("Exactly the selected base must be visible")
    schema = client.get("/v0/meta/bases/" + base + "/tables")
    tables = {t["name"]: t for t in schema["tables"] if t["name"] in TABLES}
    if set(tables) != set(TABLES):
        raise GateError("Required table missing")
    expected = {f["name"]: f["type"] for f in tables["Opportunities"]["fields"]
                if f["name"] in FIELD_TYPES}
    if expected != FIELD_TYPES:
        raise GateError("Executive field contract does not match")
    counts = {}
    # Connectivity probe only: request at most one record per table. Values are
    # not used, persisted or printed. Not an operational tracker reconciliation.
    for name in TABLES:
        table = tables[name]
        tid = table["id"]
        if not valid_id(tid, "tbl"):
            raise GateError("Invalid table ID")
        primary = next(f["name"] for f in table["fields"] if f["id"] == table["primaryFieldId"])
        page = client.get("/v0/" + base + "/" + tid,
                          [("maxRecords", "1"), ("fields[]", primary)])
        records = page.get("records")
        if not isinstance(records, list) or len(records) > 1:
            raise GateError("Unexpected record probe shape")
        counts[name] = len(records)
    return {"status": "passed", "read_only_scopes": True, "scope_verification_source": scope_source,
            "only_selected_base_visible": True,
            "schema_contract_matches": True, "table_probe_counts": counts,
            "external_writes": 0, "operational_reconciliation": False,
            "resource_configuration_requires_manual_confirmation": True}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", required=True)
    parser.add_argument("--resources-confirmed", action="store_true",
                        help="Confirm in Airtable that the token resource is one base, not a workspace")
    parser.add_argument("--confirmed-pat-id", help="Public token ID whose exact read-only scopes and base were independently confirmed in Builder Hub (never the full secret)")
    args = parser.parse_args()
    if not args.resources_confirmed or not sys.stdin.isatty():
        parser.error("Confirm token resources and run interactively in a local terminal")
    try:
        report = check(Client(getpass.getpass("Airtable read-only token (hidden): ")), args.base, args.confirmed_pat_id)
    except (GateError, KeyError, TypeError, ValueError, StopIteration) as error:
        print(json.dumps({"status": "unverified", "reason": str(error) if isinstance(error, GateError)
                          else "Unexpected API response", "external_writes": 0}))
        raise SystemExit(1)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
