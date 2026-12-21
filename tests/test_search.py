import tempfile
import unittest
from pathlib import Path
from search import connect, discover, log, match, refresh, render


class SearchTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.db = connect(Path(folder.name))
        self.addCleanup(self.db.close)
        self.row = dict(id=1, title="Sales Director", location={"name": "UK"},
                        absolute_url="https://example.org/job", content="&lt;p&gt;Enterprise&lt;/p&gt;")
        self.config = dict(boards=["test"], titles=["director"], locations=["UK"])
        self.jobs, _ = discover(self.config, lambda _: [self.row])
        refresh(self.db, self.jobs)

    def test_filters(self):
        self.assertEqual(len(self.jobs), 1)
        self.config["exclude_titles"] = ["sales"]
        self.assertFalse(discover(self.config, lambda _: [self.row])[0])

    def test_unsafe_and_failed(self):
        self.row["absolute_url"] = "javascript:alert(1)"
        jobs, errors = discover(self.config, lambda _: [self.row])
        self.assertTrue(errors)
        self.assertFalse(jobs)

    def test_history(self):
        log(self.db, "test-1", "saved")
        log(self.db, "test-1", "interview", "2030-01-02", "<script>")
        refresh(self.db, {})
        page = render(self.db, [], [], [])
        for token in ("Unconfirmed", "2030-01-02", "&lt;script&gt;", "saved"):
            self.assertIn(token, page)
        with self.assertRaises(ValueError):
            log(self.db, "test-1", "invalid")

    def test_duplicate(self):
        self.jobs["test-2"] = self.jobs["test-1"]
        refresh(self.db, self.jobs)
        self.assertEqual(render(self.db, [], [], []).count("Possible duplicate"), 2)

    def test_evidence(self):
        self.assertEqual(match("SaaS and cloud", ["saas", "cloud", "ai"], ["Led SaaS sales"]),
                         (["saas"], ["cloud"], ["Led SaaS sales"]))

    def test_failed_feed_keeps_previous_untracked_listing_visible(self):
        refresh(self.db, {})
        page = render(self.db, [], [], ["test (TimeoutError)"])
        self.assertIn("Feed unavailable", page)
        self.assertIn("Sales Director", page)

    def test_partial_feed_does_not_publish_partial_snapshot(self):
        bad = dict(self.row, id=2, absolute_url="javascript:alert(1)")
        jobs, failures = discover(self.config, lambda _: [self.row, bad])
        self.assertEqual(jobs, {})
        self.assertTrue(failures)
