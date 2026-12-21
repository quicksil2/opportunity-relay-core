"""Check specified requisition IDs against one user-selected Greenhouse board.

No aggregation, job submission, tracker writes, or arbitrary URL requests.
Review source-provider terms and obtain any required permission before use.
"""
import argparse
from datetime import date
import json
import re
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, build_opener, Request

from relay import evidence_url

SLUG = re.compile(r"[A-Za-z0-9_-]{1,128}")
MAX_FEED_BYTES = 8 * 1024 * 1024


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def board_url(board):
    if not isinstance(board, str) or not SLUG.fullmatch(board):
        raise ValueError("Invalid board slug")
    return f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs"


def read_board(board):
    opener = build_opener(NoRedirect())
    req = Request(board_url(board), headers={"Accept": "application/json",
                                             "User-Agent": "OpportunityRelayCore/qualification-1"})
    with opener.open(req, timeout=20) as response:
        body = response.read(MAX_FEED_BYTES + 1)
        if len(body) > MAX_FEED_BYTES:
            raise ValueError("Feed exceeds size limit")
        content = json.loads(body)
        if not isinstance(content, dict) or not isinstance(content.get("jobs"), list):
            raise ValueError("Invalid feed shape")
        return content["jobs"]


def verify_board(board, ids, read=read_board, checked_on=None):
    source = board_url(board)
    if (not isinstance(ids, list) or not 1 <= len(ids) <= 100 or
            any(type(i) is not int or i <= 0 for i in ids)):
        raise ValueError("Provide 1–100 positive integer requisition IDs")
    if checked_on is None:
        checked_on = date.today()
    if type(checked_on) is not date:
        raise ValueError("checked_on must be a date")
    ids = list(dict.fromkeys(ids))
    try:
        rows = read(board)
        if not isinstance(rows, list):
            raise ValueError("Invalid job list")
        by_id = {}
        for row in rows:
            if (not isinstance(row, dict) or type(row.get("id")) is not int or
                    row["id"] <= 0 or not evidence_url(row.get("absolute_url")) or row["id"] in by_id):
                raise ValueError("Malformed or duplicate job record in feed")
            by_id[row["id"]] = row["absolute_url"]
    except (OSError, HTTPError, URLError, TypeError, ValueError) as exc:
        return {"board": board, "source_status": "source_unavailable",
                "error_type": type(exc).__name__, "checks": [
                    {"requisition_id": str(i), "official_url": None, "verification": {
                        "state": "source_unavailable", "checked_on": checked_on.isoformat(),
                        "source_url": source}} for i in ids]}
    return {"board": board, "source_status": "retrieved", "checks": [
        {"requisition_id": str(i), "official_url": by_id.get(i), "verification": {
            "state": "listed" if i in by_id else "not_listed",
            "checked_on": checked_on.isoformat(), "source_url": source}} for i in ids]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("board", help="One explicit permitted Greenhouse board slug")
    parser.add_argument("ids", nargs="+", type=int, help="Requisition/job posting IDs")
    args = parser.parse_args()
    try:
        result = verify_board(args.board, args.ids)
    except ValueError as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2))
    if result["source_status"] != "retrieved":
        raise SystemExit(2)


if __name__ == "__main__":
    main()
