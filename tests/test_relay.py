import copy
import json
import unittest
from pathlib import Path
from relay import run

class RelayTests(unittest.TestCase):
    def setUp(self):
        self.p=json.loads((Path(__file__).resolve().parents[1]/"examples/demo.json").read_text())
    def test_demo(self):
        r=run(self.p)
        self.assertEqual([x["status"] for x in r["results"]],["prioritise_review","duplicate_review","verify","excluded"])
        self.assertEqual(r["external_writes"],0)
        self.assertTrue(all(x["human_approval_required"] for x in r["results"]))
    def test_unknown_pay_not_imputed(self):
        x=run(self.p)["results"][0]
        self.assertEqual(x["score"],90)
        self.assertTrue(any("compensation unknown" in risk for risk in x["risks"]))
    def test_reported_pay_requires_source(self):
        self.p["opportunities"][0]["ote"]={"amount":300000,"currency":"GBP"}
        self.assertEqual(run(self.p)["results"][0]["score"],90)
        self.p["opportunities"][0]["ote"]["source_url"]="https://example.org/offer"
        self.assertEqual(run(self.p)["results"][0]["score"],100)
    def test_invalid_or_future_verification(self):
        for date in ("2026-12-21","invalid","2026-11-01"):
            self.p["opportunities"][0]["verified_on"]=date
            self.assertEqual(run(self.p)["results"][0]["status"],"verify")
    def test_missing_official_url(self):
        self.p["opportunities"][0]["official_url"]="http://example.org"
        self.assertEqual(run(self.p)["results"][0]["status"],"verify")
    def test_existing_record(self):
        self.p["known_keys"]=[run(self.p)["results"][0]["deduplication_key"]]
        self.assertEqual(run(self.p)["results"][0]["status"],"duplicate_review")
    def test_bad_item_isolated(self):
        self.p["opportunities"].insert(0,{"company":"Invalid"})
        out=run(self.p)
        self.assertEqual(len(out["errors"]),1)
        self.assertEqual(len(out["results"]),4)
    def test_invalid_item_does_not_mark_duplicate(self):
        bad=copy.deepcopy(self.p["opportunities"][0])
        bad["ote"]={"amount":True}
        self.p["opportunities"].insert(0,bad)
        self.assertEqual(run(self.p)["results"][0]["status"],"prioritise_review")
    def test_exclusion_case_insensitive(self):
        self.p["opportunities"][-1]["company"]="EXAMPLE EXCLUDED LTD"
        self.assertEqual(run(self.p)["results"][-1]["status"],"excluded")
    def test_different_currency_not_compared(self):
        self.p["opportunities"][0]["ote"]={"amount":300000,"currency":"USD","source_url":"https://example.org/offer"}
        self.assertEqual(run(self.p)["results"][0]["score"],90)
    def test_deterministic(self):
        self.assertEqual(run(self.p),run(copy.deepcopy(self.p)))

if __name__=="__main__":
    unittest.main()
