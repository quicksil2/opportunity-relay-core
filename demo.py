"""Explore a fictional job search without network access or a CV."""
import json
from pathlib import Path
import tempfile

from relay import run
from review import render as review_page
from search import connect, discover, log, refresh, render as tracker_page


def build(folder):
    payload = json.loads((Path(__file__).parent / "examples/demo.json").read_text(encoding="utf-8"))
    report = run(payload)
    preview = review_page(report).replace("<main>", '<main><p>Fictional demo · <a href="tracker.html">See the interview tracker</a></p>')
    config = dict(boards=["example"], titles=["sales"], locations=["London"])
    row = dict(id=1, title="VP Sales EMEA", location={"name": "London, UK"},
               absolute_url="https://example.org/careers/1",
               content="Coach teams on enterprise sales, forecasting and security.")
    jobs, failures = discover(config, lambda _: [row])
    db = connect(folder)
    try:
        with db:
            refresh(db, jobs)
            log(db, "example-1", "applied", note="Fictional application")
            log(db, "example-1", "interview", note="Ask about regional targets and team size.")
            tracker = tracker_page(db, ["enterprise sales", "forecasting", "security"],
                                   ["I led enterprise sales and improved forecasting."], failures)
    finally:
        db.close()
    tracker = tracker.replace("<main>", '<main><p>Fictional demo · <a href="index.html">Back to review</a></p>')
    for name, html in [("index.html", preview), ("tracker.html", tracker)]:
        with (folder / name).open("x", encoding="utf-8") as output:
            output.write(html)
    return folder / "index.html"


if __name__ == "__main__":
    print("Open this local file in your browser:")
    print(build(Path(tempfile.mkdtemp(prefix="relay-demo-"))).resolve().as_uri())
