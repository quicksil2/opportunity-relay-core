"""Fictional-only integration contract tests."""
import copy
import json
import unittest

from executive_preview import preview_batch, WEIGHTS, FIELD_TYPES, intake_key
from qualification import identity


def item():
    return {
        "company": "Fictional Example Co", "role": "Example Sales Lead", "location": "Example Region",
        "official_url": "https://example.org/jobs/100",
        "source_identity": {"provider": "example", "board": "fictional", "requisition_id": "100"},
        "verification": {"state": "listed", "checked_on": "2030-01-14", "source_url": "https://example.org/jobs"},
        "evidence": {k: {"points": w, "observed_on": "2030-01-14",
                         "reference": "fictional-" + k, "reason": "Invented evidence", "confidence": 0.9}
                     for k, w in WEIGHTS.items() if k != "compensation"},
    }


def batch(*items):
    return {"fictional": True, "schema_version": "qualification-1", "as_of": "2030-01-15",
            "profile": {"criteria": [{"id": k, "weight": w} for k,w in WEIGHTS.items()]},
            "opportunities": list(items)}


def report(payload):
    result = preview_batch(payload)
    assert result["external_writes"] == 0
    assert all(r["human_approval_required"] and not r["promotion_allowed"] for r in result["results"])
    return result["results"]


class PreviewTests(unittest.TestCase):
    def test_partial_points_and_contract(self):
        result = report(batch(item()))[0]
        fields = result["preview_fields"]
        ev = json.loads(fields["Executive Score Evidence"])
        self.assertEqual(set(fields), set(FIELD_TYPES))
        self.assertEqual(fields["Executive Score"], 80)
        self.assertEqual((ev["assessable_points"], ev["coverage_percent"], ev["known_data_fit_percent"]), (80,80,100))
        self.assertTrue(ev["provisional"])
        self.assertIsNone(ev["complete_score_tier"])
        self.assertEqual(result["action"], "collect_evidence")
        self.assertNotIn("Fit Score", fields)
        self.assertNotIn("Status", fields)
        self.assertNotIn("Posting Live?", fields)
        self.assertEqual(len(ev["criteria"]), 8)
        self.assertEqual(ev["verification_provenance"], "supplied_only")
        self.assertEqual(ev["criteria"][0]["confidence"], 0.9)

    def test_complete_tiers_still_require_human_verification(self):
        for score, tier in [(100,"90+"),(85,"80–89"),(75,"70–79"),(65,"<70")]:
            with self.subTest(score=score):
                obj = item()
                obj["evidence"]["compensation"] = {"points":20,"observed_on":"2030-01-14",
                    "reference":"fictional","reason":"Invented evidence","confidence":0.8}
                remaining = 100-score
                for e in obj["evidence"].values():
                    cut = min(e["points"], remaining)
                    e["points"] -= cut
                    remaining -= cut
                row = report(batch(obj))[0]
                ev = json.loads(row["preview_fields"]["Executive Score Evidence"])
                self.assertEqual(ev["earned_points"], score)
                self.assertEqual(ev["complete_score_tier"], tier)
                self.assertEqual(row["action"], "human_review_supplied_evidence")

    def test_unverified_stale_or_blocked_no_promotion(self):
        for state, date in [("not_checked",None),("source_unavailable","2030-01-14"),
                            ("not_listed","2030-01-14"),("listed","2029-01-14")]:
            obj = item()
            obj["verification"] = {"state":state,"checked_on":date,"source_url":"https://example.org/jobs"}
            row = report(batch(obj))[0]
            self.assertEqual(row["action"],"verify_official_evidence")
            self.assertNotIn("Posting Live?",row["preview_fields"])

    def test_duplicate_and_exclusion_hold(self):
        obj = item()
        same = copy.deepcopy(obj)
        rows = report(batch(obj,same))
        self.assertIsNone(rows[1]["preview_fields"])
        payload = batch(obj)
        payload["excluded_possible_keys"] = [identity(obj)[2]]
        self.assertIsNone(report(payload)[0]["preview_fields"])
        payload = batch(obj)
        payload["known_canonical_keys"] = [identity(obj)[0]]
        self.assertIsNone(report(payload)[0]["preview_fields"])
        payload = batch(obj)
        payload["excluded_canonical_keys"] = [identity(obj)[0]]
        self.assertIsNone(report(payload)[0]["preview_fields"])

    def test_digest_shared_id_distinct_requisitions(self):
        first = item()
        first["source_digest_id"] = "invented-digest"
        second = copy.deepcopy(first)
        second["role"] = "Example Regional Director"
        second["source_identity"]["requisition_id"] = "200"
        second["official_url"] = "https://example.org/jobs/200"
        self.assertNotEqual(intake_key(first),intake_key(second))
        rows = report(batch(first, second, copy.deepcopy(first)))
        self.assertIsNotNone(rows[0]["preview_fields"])
        self.assertIsNotNone(rows[1]["preview_fields"])
        self.assertIsNone(rows[2]["preview_fields"])

    def test_confidential_message_duplicate(self):
        obj = item()
        obj["source_message_id"] = "invented-message"
        payload = batch(obj)
        payload["known_intake_keys"] = [intake_key(obj)]
        self.assertIsNone(report(payload)[0]["preview_fields"])

    def test_shared_message_keeps_distinct_postings(self):
        a, b = item(), item()
        a["source_message_id"] = b["source_message_id"] = "invented-message"
        b["source_identity"]["requisition_id"] = "200"
        b["official_url"] = "https://example.org/jobs/200"
        b["role"] = "Another role"
        self.assertNotEqual(intake_key(a), intake_key(b))
        self.assertIsNotNone(report(batch(a, b))[1]["preview_fields"])

    def test_shared_digest_keeps_same_local_id_on_different_boards(self):
        a, b = item(), item()
        a["source_digest_id"] = b["source_digest_id"] = "invented-digest"
        b["source_identity"]["board"] = "another-board"
        b["official_url"] = "https://example.org/jobs/200"
        b["company"] = "Another company"
        self.assertNotEqual(intake_key(a), intake_key(b))
        self.assertIsNotNone(report(batch(a, b))[1]["preview_fields"])

    def test_message_without_posting_identity_has_no_exact_intake_key(self):
        obj = item()
        obj["source_message_id"] = "invented-message"
        del obj["source_identity"]
        del obj["official_url"]
        self.assertIsNone(intake_key(obj))

    def test_invalid_evidence_held_no_duplicate_poisoning(self):
        good = item()
        bad = copy.deepcopy(good)
        bad["evidence"]["experience"].pop("confidence")
        rows = report(batch(bad,good))
        self.assertIsNone(rows[0]["preview_fields"])
        self.assertEqual(rows[0]["action"],"hold_invalid_input")
        self.assertIsNotNone(rows[1]["preview_fields"])

    def test_invalid_policy_and_nonfictional_fail_closed(self):
        payload = batch(item())
        payload["profile"]["criteria"][0]["weight"] = 19
        with self.assertRaises(ValueError):
            preview_batch(payload)
        payload = batch(item())
        payload["fictional"] = False
        with self.assertRaises(ValueError):
            preview_batch(payload)

    def test_zero_assessable(self):
        obj = item()
        obj["evidence"] = {}
        row = report(batch(obj))[0]
        ev = json.loads(row["preview_fields"]["Executive Score Evidence"])
        self.assertEqual((ev["earned_points"], ev["assessable_points"]), (0,0))
        self.assertIsNone(ev["known_data_fit_percent"])
        self.assertIsNone(ev["complete_score_tier"])


if __name__ == "__main__":
    unittest.main()
