from datetime import date
from unittest.mock import patch
import unittest
from urllib.error import HTTPError

from verification import verify_board, board_url, read_board, MAX_FEED_BYTES


class VerificationTests(unittest.TestCase):
    def setUp(self):
        self.row = {"id": 123, "absolute_url": "https://example.org/jobs/123"}
        self.day = date(2030, 1, 15)

    def check(self, reader):
        return verify_board("fictional", [123, 456, 123], read=reader, checked_on=self.day)

    def test_listed_and_not_listed(self):
        r = self.check(lambda _: [self.row])
        self.assertEqual(r["source_status"], "retrieved")
        self.assertEqual([i["verification"]["state"] for i in r["checks"]], ["listed", "not_listed"])
        self.assertEqual(r["checks"][0]["official_url"], self.row["absolute_url"])
        self.assertIsNone(r["checks"][1]["official_url"])

    def test_failed_feed_does_not_infer_missing(self):
        def fail(_):
            raise HTTPError("https://example.org", 403, "Forbidden", {}, None)
        r = self.check(fail)
        self.assertEqual(r["source_status"], "source_unavailable")
        self.assertTrue(all(i["verification"]["state"] == "source_unavailable" for i in r["checks"]))

    def test_partial_invalid_feed_not_trusted(self):
        r = self.check(lambda _: [self.row, {"id": 456, "absolute_url": "javascript:alert(1)"}])
        self.assertEqual(r["source_status"], "source_unavailable")
        self.assertTrue(all(i["official_url"] is None for i in r["checks"]))

    def test_duplicate_ids_invalid_feed(self):
        self.assertEqual(self.check(lambda _: [self.row, self.row])["source_status"],
                         "source_unavailable")

    def test_invalid_board_or_ids(self):
        for bad in ("https://foo.invalid", "../safe", "a/b", "", "x?foo=y"):
            with self.assertRaises(ValueError):
                board_url(bad)
        with self.assertRaises(ValueError):
            verify_board("example", [True], read=lambda _: [])

    @patch("verification.build_opener")
    def test_bounded_fetch(self, opener):
        response = opener.return_value.open.return_value.__enter__.return_value
        response.read.return_value = b'{"jobs":[]}'
        self.assertEqual(read_board("example"), [])
        response.read.assert_called_once_with(MAX_FEED_BYTES + 1)
        call = opener.return_value.open.call_args
        self.assertEqual(call.args[0].full_url, "https://boards-api.greenhouse.io/v1/boards/example/jobs")
        self.assertEqual(call.kwargs["timeout"], 20)
