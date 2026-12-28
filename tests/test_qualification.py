import copy
import json
from pathlib import Path
import unittest

from qualification import canonical_url, review_batch

ROOT = Path(__file__).resolve().parents[1]


class QualificationTests(unittest.TestCase):
    def setUp(self):
        self.p = json.loads((ROOT / "examples/qualification.json").read_text())
        self.job = self.p["opportunities"][0]

    def result(self):
        report = review_batch(self.p)
        self.assertEqual(report["errors"], [])
        return report["results"][0]

    def test_example_and_read_only(self):
        original = copy.deepcopy(self.p)
        r = self.result()
        self.assertEqual((r["earned_points"], r["assessable_points"],
                          r["coverage_percent"], r["known_data_fit_percent"]), (68, 80, 80, 85))
        self.assertEqual(r["next_action"], "collect_evidence")
        self.assertTrue(r["provisional"])
        self.assertTrue(r["human_approval_required"])
        self.assertEqual(review_batch(self.p)["external_writes"], 0)
        self.assertEqual(original, self.p)

    def test_unknown_distinct_from_zero(self):
        self.job["evidence"]["compensation"] = {
            "points": 0, "reference": "fictional", "reason": "Below configured range",
            "observed_on": self.p["as_of"]}
        r = self.result()
        self.assertEqual((r["earned_points"], r["assessable_points"]), (68, 100))
        self.assertEqual(r["next_action"], "review")
        self.assertFalse(r["provisional"])

    def test_no_evidence(self):
        self.job["evidence"] = {}
        r = self.result()
        self.assertIsNone(r["known_data_fit_percent"])
        self.assertEqual(r["assessable_points"], 0)

    def test_complete_priority_requires_fresh_listing(self):
        self.job["evidence"]["compensation"] = {
            "points": 20, "reference": "fictional", "reason": "Meets range",
            "observed_on": self.p["as_of"]}
        self.assertEqual(self.result()["next_action"], "prioritise_review")
        self.job["verification"]["checked_on"] = "2029-12-01"
        r = self.result()
        self.assertEqual(r["next_action"], "verify_listing")
        self.assertEqual(r["verification"]["state"], "stale")

    def test_unavailable_is_not_closed(self):
        for state in ("source_unavailable", "not_listed", "not_checked"):
            self.job["verification"]["state"] = state
            self.assertEqual(self.result()["next_action"], "verify_listing")
            self.assertEqual(self.result()["verification"]["state"], state)

    def test_future_dates_isolate_bad_row(self):
        second = copy.deepcopy(self.job)
        self.job["verification"]["checked_on"] = "2030-01-16"
        self.p["opportunities"].append(second)
        out = review_batch(self.p)
        self.assertEqual(len(out["errors"]), 1)
        self.assertEqual(out["results"][0]["next_action"], "collect_evidence")

    def test_invalid_criterion_and_points(self):
        for value in (True, -1, 36, 1.5):
            self.job["evidence"]["role_scope"]["points"] = value
            self.assertEqual(len(review_batch(self.p)["errors"]), 1)

    def test_invalid_profile(self):
        self.p["profile"]["criteria"][0]["weight"] = 34
        with self.assertRaises(ValueError):
            review_batch(self.p)

    def test_duplicate_exact_source(self):
        second = copy.deepcopy(self.job)
        second["official_url"] = "https://example.org/another-url"
        self.p["opportunities"].append(second)
        self.assertEqual(review_batch(self.p)["results"][1]["next_action"], "duplicate_review")

    def test_distinct_requisitions_with_same_title(self):
        second = copy.deepcopy(self.job)
        second["source_identity"]["requisition_id"] = "456"
        self.p["opportunities"].append(second)
        r = review_batch(self.p)["results"][1]
        self.assertFalse(r["exact_duplicate"])
        self.assertTrue(r["possible_duplicate"])
        self.assertEqual(r["next_action"], "compare_possible_duplicate")

    def test_title_and_location_not_exact_identity(self):
        second = copy.deepcopy(self.job)
        del second["source_identity"]
        del second["official_url"]
        second["verification"] = {"state": "not_checked"}
        first = copy.deepcopy(second)
        self.p["opportunities"] = [first, second]
        r = review_batch(self.p)["results"][1]
        self.assertIsNone(r["canonical_key"])
        self.assertTrue(r["possible_duplicate"])
        self.assertFalse(r["exact_duplicate"])

    def test_different_locations_and_reqs(self):
        second = copy.deepcopy(self.job)
        second["source_identity"]["requisition_id"] = "999"
        second["official_url"] = "https://example.org/jobs/999"
        second["location"] = "Another City"
        self.p["opportunities"].append(second)
        r = review_batch(self.p)["results"][1]
        self.assertFalse(r["exact_duplicate"] or r["possible_duplicate"])

    def test_tracking_query_only_removed(self):
        self.assertEqual(canonical_url("https://Example.ORG/jobs?job=1&utm_source=abc#fragment"),
                         "https://example.org/jobs?job=1#fragment")
        self.assertNotEqual(canonical_url("https://example.org/jobs?job=1"),
                            canonical_url("https://example.org/jobs?job=2"))
        for bad in ("https://user@example.org/jobs", "javascript:alert(1)", "http://example.org/"):
            with self.assertRaises(ValueError):
                canonical_url(bad)

    def test_mixed_source_and_url_matches_are_possible_in_both_orders(self):
        for suffix, possible in (("", True), ("#other-requisition", False)):
            first = copy.deepcopy(self.job)
            second = copy.deepcopy(first)
            del second["source_identity"]
            second["location"] = "A different city"
            second["official_url"] = first["official_url"] + suffix
            for batch in ([first, second], [second, first]):
                with self.subTest(suffix=suffix, first_has_id="source_identity" in batch[0]):
                    self.p["opportunities"] = batch
                    row = review_batch(self.p)["results"][1]
                    self.assertFalse(row["exact_duplicate"])
                    self.assertEqual(row["possible_duplicate"], possible)

    def test_known_url_key_only_triggers_comparison(self):
        del self.job["source_identity"]
        self.p["known_canonical_keys"] = [self.result()["url_key"]]
        row = self.result()
        self.assertFalse(row["exact_duplicate"])
        self.assertTrue(row["possible_duplicate"])

    def test_existing_canonical_keys(self):
        key = self.result()["canonical_key"]
        self.p["known_canonical_keys"] = [key]
        self.assertTrue(self.result()["exact_duplicate"])

    def test_existing_possible_keys(self):
        key = self.result()["possible_duplicate_key"]
        self.p["known_possible_keys"] = [key]
        self.assertTrue(self.result()["possible_duplicate"])
        self.assertFalse(self.result()["exact_duplicate"])

    def test_evidence_requires_reference(self):
        del self.job["evidence"]["role_scope"]["reference"]
        self.assertEqual(len(review_batch(self.p)["errors"]), 1)
