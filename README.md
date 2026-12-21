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

## Discover vacancies and track applications

Create a folder **outside this checkout**, for example ../my-search. Copy examples/config.json there. Replace examplecompany with a public Greenhouse board slug (the first path segment on job-boards.greenhouse.io). Edit the phrase lists. Add evidence.txt with one verified CV achievement per line, omitting contact details. Use UTF-8.

    python search.py ../my-search --scan
    python search.py ../my-search --record examplecompany-123 saved --due 2030-01-15 --note "Check travel requirements"
    python search.py ../my-search

Open index.html in that folder. Replace the example ID with the ID on a card. Stages are saved, applied, interview, offer, rejected, withdrawn and accepted. Each update appends to tracker.sqlite. Supply the next date on each update or omit it to clear the follow-up. The last command rebuilds the page offline. Schedule the scan command with absolute paths in your OS scheduler for daily updates.

Only the scan contacts Greenhouse, sending board names. It checks membership in the current public feed. A listing can close before you apply. Failed boards appear at the top. Tracked roles missing from a scan remain unconfirmed. Untracked missing roles are hidden. Similar titles may represent separate vacancies.

Shared phrases indicate overlap, including possible incidental or negated mentions. Check the full description, compensation, location and all draft claims yourself. No applications or emails are sent. The files are plain text or SQLite and command arguments may appear in shell history. Keep the entire search folder private.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for test and reporting instructions.
