"""Build a standalone review page from an Opportunity Relay input file."""
import argparse
from datetime import date
from html import escape
import json
from pathlib import Path
from relay import run, evidence_url

ACTIONS = {
    "prioritise_review": "Check experience against the requirements and tailor your CV",
    "verify": "Check the employer listing and missing evidence",
    "review": "Compare gaps with your requirements",
    "duplicate_review": "Compare with earlier records before proceeding",
}


def render(report):
    parts = ['''<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Opportunity Relay | Review</title><style>
body{margin:4em auto;padding:0 5%;max-width:46rem;background:#f4f6f3;color:#183636;font:17px/1.5 system-ui}
article{background:white;padding:1.4em;margin:1em 0;border-left:5px solid #097668}
a,strong{color:#096659}h2{font-size:1.24em;margin:.4em 0}small{letter-spacing:.06em}
</style><main><small>OPPORTUNITY RELAY</small><h1>Sales &amp; career opportunities</h1>''',
             f"Reviewed as of {escape(report['as_of'])} · {report['counts']['excluded']} excluded · {len(report['errors'])} invalid"]
    for status, action in ACTIONS.items():
        rows = (r for r in report["results"] if r["status"] == status)
        for row in sorted(rows, key=lambda r: -r["score"]):
            url = row["official_url"]
            link = (f'<a href="{escape(url)}" rel="noreferrer">Check listing</a>'
                    if url.startswith("https://") and evidence_url(url) else "Find the official listing")
            parts.append(f"""<article><strong>{status.replace('_',' ').upper()} · {row['score']}/100</strong>
<h2>{escape(row['company'])} — {escape(row['role'])}</h2>{escape(row['location'])}
<p>{escape(', '.join(row['reasons']))}</p>
<p>{escape(' · '.join(row['risks']))}</p>{action}. {link}</article>""")
    return "".join(parts) + "</main></html>"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    data = json.loads(args.input.read_text(encoding="utf-8-sig"))
    data["as_of"] = date.today().isoformat()
    report = run(data)
    with args.output.open("x", encoding="utf-8") as out:
        out.write(render(report))
    if report["errors"]:
        raise SystemExit("Skipped invalid rows: " + str(report["errors"]))
