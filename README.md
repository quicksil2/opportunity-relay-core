# Opportunity Relay

Turn saved vacancy research into a ranked, offline review page. See which criteria matched, where pay evidence is missing and which records might be duplicates. No account or third-party packages required.

With Python 3.10 or newer, run

    python review.py examples/demo.json review.html
    python relay.py examples/demo.json
    python -m unittest discover -s tests

Open review.html locally. Choose a new output filename for each run. The page uses today's date, while the JSON command uses the input date for reproducible reviews. The fictional demo may therefore show stale listings.

Copy the demo outside the repository and replace its criteria and opportunities. Use ISO dates and record posting_live only after checking the employer page. Omit ote when only base salary is known. Treat all links as untrusted. The report contains private data.

Role, sector, region, work model and sourced on-target earnings contribute 35, 25, 20, 10 and 10 points respectively. A score of 75 with fresh reported evidence can prompt review. Scores measure phrase matches and pay evidence. They cannot assess your experience or hiring odds.

## Contributing

Report unexpected decisions with fictional inputs, expected status and actual output. Include a regression test for scoring changes. Never upload real application data or credentials. For sensitive issues use private vulnerability reporting if enabled.

## Licence

[MIT](LICENSE)
