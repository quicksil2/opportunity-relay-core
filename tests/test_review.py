import json
import unittest
from pathlib import Path
from review import render, run


class ReviewTests(unittest.TestCase):
    def test_safe_review(self):
        data = json.loads((Path(__file__).parents[1] / "examples/demo.json").read_text())
        data["opportunities"][2].update(company="<script>", official_url="javascript:alert(1)")
        html = render(run(data))
        self.assertIn("&lt;script&gt;", html)
        self.assertNotIn("javascript:", html)
        self.assertEqual(html.count("<article>"), 3)
        self.assertLess(html.index("PRIORITISE REVIEW"), html.index("DUPLICATE REVIEW"))
