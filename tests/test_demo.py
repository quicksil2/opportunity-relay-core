from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from demo import build


class DemoTests(unittest.TestCase):
    @patch("search.urlopen", side_effect=AssertionError("Demo must stay offline"))
    def test_walkthrough(self, network):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            page = build(folder).read_text(encoding="utf-8")
            for text in ("PRIORITISE REVIEW", "DUPLICATE REVIEW", "VERIFY", "tracker.html"):
                self.assertIn(text, page)
            tracker = (folder / "tracker.html").read_text(encoding="utf-8")
            for text in ("interview", "applied", "security", "index.html", "Fictional demo"):
                self.assertIn(text, tracker)
            network.assert_not_called()
