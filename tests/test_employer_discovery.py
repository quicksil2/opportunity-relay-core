"""Fictional provider payloads only; all requests use an in-memory fake."""
import copy
from datetime import date
import json
from pathlib import Path
import unittest
from unittest.mock import patch
from employer_discovery import scan, board_spec, endpoint, read_json, PAGE, MAX_PAGES
from qualification import review_batch

ROOT = Path(__file__).resolve().parents[1]
DATE = date(2026, 12, 27)


class DiscoveryTests(unittest.TestCase):
    def setUp(self):
        self.config = json.loads((ROOT / "examples/employer-discovery-config.json").read_text())
        self.responses = json.loads((ROOT / "examples/employer-discovery-fixtures.json").read_text())["responses"]
        self.g, self.l, self.a = [endpoint(board_spec(b)) for b in self.config["boards"]]

    def run_scan(self):
        return scan(self.config, self.responses.__getitem__, DATE)

    def test_three_providers_and_exclusions(self):
        out = self.run_scan()
        self.assertEqual([x["provider"] for x in out["matches"]], ["greenhouse", "lever", "ashby"])
        self.assertTrue(all(s["snapshot_complete"] for s in out["sources"]))
        self.assertFalse(out["promotion_allowed"])
        self.assertFalse(out["vacancy_closure_inferred"])
        self.assertEqual(out["external_writes"], 0)
        self.assertEqual(out["matches"][1]["duplicate_review"], "possible_duplicate")
        self.assertEqual(out["matches"][2]["locations"], ["New York", "London"])

    def test_salary_not_ote(self):
        gh, le, ash = self.run_scan()["matches"]
        self.assertIsNone(gh["compensation_evidence"])
        self.assertEqual(le["compensation_evidence"]["source_reported_components"][0]["min"], 180000)
        self.assertIsNone(le["compensation_evidence"]["ote"])
        self.assertIsNone(ash["compensation_evidence"]["ote"])
        self.assertIsNone(ash["compensation_evidence"]["source_reported_components"][1]["max"])
        self.assertEqual(ash["opportunity"]["evidence"], {})

    def test_ashby_id_is_url_not_invented(self):
        ash = self.run_scan()["matches"][2]
        self.assertNotIn("source_identity", ash["opportunity"])
        self.assertTrue(ash["canonical_key"].startswith("url:"))

    def test_qualification_contract(self):
        out = self.run_scan()
        payload = {"schema_version": "qualification-1", "as_of": DATE.isoformat(),
                   "profile": {"criteria": [{"id": "compensation", "weight": 100}]},
                   "opportunities": [x["opportunity"] for x in out["matches"]]}
        q = review_batch(payload)
        self.assertEqual(q["errors"], [])
        self.assertEqual(len(q["results"]), 3)
        self.assertTrue(all(r["provisional"] and r["assessable_points"] == 0 for r in q["results"]))

    def test_ashby_no_visibility_is_unavailable(self):
        del self.responses[self.a]["jobs"][0]["isListed"]
        out = self.run_scan()
        self.assertEqual(out["sources"][2]["status"], "source_unavailable")
        self.assertEqual(len(out["matches"]), 2)

    def test_ashby_invalid_compensation_does_not_score(self):
        self.responses[self.a]["jobs"][0]["compensation"]["summaryComponents"][0]["minValue"] = True
        self.assertEqual(self.run_scan()["sources"][2]["status"], "source_unavailable")

    def test_greenhouse_incomplete_feed(self):
        self.responses[self.g]["meta"]["total"] = 5
        out = self.run_scan()
        self.assertEqual(out["sources"][0]["status"], "source_unavailable")
        self.assertFalse(out["vacancy_closure_inferred"])

    def test_source_failure_is_not_empty(self):
        del self.responses[self.l]
        out = self.run_scan()
        self.assertIsNone(out["sources"][1]["matched"])
        self.assertEqual(len(out["matches"]), 2)

    def test_successful_empty_feed(self):
        self.responses[self.l] = []
        out = self.run_scan()
        self.assertEqual(out["sources"][1]["status"], "retrieved")
        self.assertEqual(out["sources"][1]["matched"], 0)

    def test_duplicate_config_rejected(self):
        self.config["boards"].append(self.config["boards"][0])
        with self.assertRaises(ValueError):
            self.run_scan()

    def test_duplicate_ids_fail_closed(self):
        self.responses[self.l] *= 2
        out = self.run_scan()
        self.assertEqual(out["sources"][1]["status"], "source_unavailable")

    def test_lever_pagination(self):
        template = self.responses[self.l][0]
        page = []
        for i in range(PAGE):
            row = copy.deepcopy(template)
            row["id"] = str(i)
            row["hostedUrl"] = f"https://jobs.eu.lever.co/fictional-cyber/{i}"
            page.append(row)
        self.responses[self.l] = page
        next_url = endpoint(board_spec(self.config["boards"][1]), PAGE)
        self.responses[next_url] = [template]
        out = self.run_scan()
        self.assertEqual(out["sources"][1]["pages"], 2)
        self.assertEqual(out["sources"][1]["matched"], PAGE + 1)
        self.assertEqual(out["matches"][-2]["opportunity"]["verification"]["source_url"], next_url)
        del self.responses[next_url]
        out = self.run_scan()
        self.assertEqual(out["sources"][1]["status"], "source_unavailable")
        self.assertEqual(len(out["matches"]), 2)

    def test_pagination_cap(self):
        template = self.responses[self.l][0]
        self.config["boards"] = [self.config["boards"][1]]
        def fake(url):
            page = int(url.split("skip=")[1].split("&")[0]) // PAGE
            rows = []
            for i in range(PAGE):
                row = copy.deepcopy(template)
                row["id"] = f"{page}-{i}"
                row["hostedUrl"] = f"https://jobs.eu.lever.co/fictional-cyber/{row['id']}"
                rows.append(row)
            return rows
        out = scan(self.config, fake, DATE)
        self.assertEqual(out["sources"][0]["status"], "source_unavailable")
        self.assertEqual(out["matches"], [])

    def test_live_permission_gate(self):
        with self.assertRaises(ValueError):
            scan(self.config, lambda _: self.fail("network called"), DATE, live=True)

    def test_slug_injection_rejected(self):
        self.config["boards"][0]["board"] = "../evil?x=y"
        with self.assertRaises(ValueError):
            self.run_scan()

    def test_lever_wrong_host_rejected(self):
        self.responses[self.l][0]["hostedUrl"] = "https://evil.example/fictional-cyber/posting-1"
        self.assertEqual(self.run_scan()["sources"][1]["status"], "source_unavailable")

    def test_ashby_wrong_board_rejected(self):
        self.responses[self.a]["jobs"][0]["jobUrl"] = "https://jobs.ashbyhq.com/other/posting-1"
        self.assertEqual(self.run_scan()["sources"][2]["status"], "source_unavailable")

    def test_legacy_greenhouse_identity(self):
        gh = self.run_scan()["matches"][0]
        self.assertEqual(gh["opportunity"]["source_identity"], {"provider": "greenhouse", "board": "fictional-cyber", "requisition_id": "1"})

    def test_excluded_title(self):
        self.responses[self.l][0]["text"] = "Assistant VP Sales EMEA"
        self.assertEqual(self.run_scan()["sources"][1]["matched"], 0)


    def test_lever_missing_primary_uses_reported_secondary(self):
        self.responses[self.l][0]["categories"]["location"] = None
        out = self.run_scan()
        row = out["matches"][1]
        self.assertEqual(row["location_status"], "secondary_only")
        self.assertEqual(row["opportunity"]["location"], "London")
        self.assertEqual(out["sources"][1]["secondary_only_postings"], 1)

    def test_lever_missing_location_does_not_discard_board(self):
        template = self.responses[self.l][0]
        unknown = copy.deepcopy(template)
        unknown["id"] = "no-location"
        unknown["hostedUrl"] = "https://jobs.eu.lever.co/fictional-cyber/no-location"
        unknown["categories"] = {"location": "", "allLocations": None}
        self.responses[self.l].append(unknown)
        out = self.run_scan()
        self.assertEqual(out["sources"][1]["status"], "retrieved")
        self.assertEqual(out["sources"][1]["public_postings"], 2)
        self.assertEqual(out["sources"][1]["matched"], 1)
        self.assertEqual(out["sources"][1]["unlocated_postings"], 1)
        self.assertEqual(out["sources"][1]["unlocated_title_candidates"], 1)
        self.assertEqual(len(out["matches"]), 3)

    def test_lever_whitespace_location(self):
        self.responses[self.l][0]["categories"]["location"] = "  London   UK  "
        out = self.run_scan()
        self.assertEqual(out["matches"][1]["opportunity"]["location"], "London UK")

    def test_lever_wrong_location_type_fails_closed(self):
        self.responses[self.l][0]["categories"]["location"] = {"city": "London"}
        self.assertEqual(self.run_scan()["sources"][1]["status"], "source_unavailable")

    def test_ashby_dotted_board(self):
        self.config["boards"][2]["board"] = "fictional.fintech"
        new_url = endpoint(board_spec(self.config["boards"][2]))
        self.assertIn("/fictional.fintech?", new_url)
        self.responses[new_url] = self.responses.pop(self.a)
        for job in self.responses[new_url]["jobs"]:
            job["jobUrl"] = job["jobUrl"].replace("/fictional-fintech/", "/fictional.fintech/")
        out = self.run_scan()
        self.assertEqual(out["sources"][2]["status"], "retrieved")
        self.assertEqual(out["matches"][2]["board"], "fictional.fintech")

    def test_ashby_path_injection_rejected(self):
        for slug in ("..", ".fictional", "fictional.", "a..b", "a/b", "a%2fb", "a?b", "a#b", "a" * 129):
            with self.subTest(slug=slug), self.assertRaises(ValueError):
                board_spec({"provider": "ashby", "board": slug, "company": "Fictional"})

    def test_non_ashby_dotted_slug_rejected(self):
        for provider in ("lever", "greenhouse"):
            with self.subTest(provider=provider), self.assertRaises(ValueError):
                board_spec({"provider": provider, "board": "fictional.invalid", "company": "Fictional"})


if __name__ == "__main__":
    unittest.main()
