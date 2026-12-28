# Opportunity Relay Core

[![Tests](https://github.com/quicksil2/opportunity-relay-core/actions/workflows/test.yml/badge.svg)](https://github.com/quicksil2/opportunity-relay-core/actions/workflows/test.yml) · [MIT licence](LICENSE) · Python 3.10+ · Standard library only

Review vacancies, spot duplicates and keep a private interview history. Start with saved listings or scan public Greenhouse boards. You control the evidence used in every draft.

## Try a fictional search

Two identical vacancies score 90/100. A third also scores 90, but its verification date is old. Which one would you check first?

| Example | Decision | Why |
| --- | --- | --- |
| Example Cyber, first listing | Prioritise review | Recent evidence and matching preferences. Pay is unknown. |
| Example Cyber, second listing | Compare duplicates | The employer, role and location match the first record. |
| Example Finance | Verify | The listing was last checked outside the seven-day window. |

[Download the current source ZIP](https://github.com/quicksil2/opportunity-relay-core/archive/refs/heads/main.zip), extract it and open a terminal in the folder containing demo.py. Run the following command (on Windows try py instead of python).

    python demo.py

Open the printed file URL. Follow **See the interview tracker** and expand **Draft opening and listing**. Can you spot which skill needs evidence? The demo uses fictional data in a new temporary folder. No network requests, real CV or sign-up needed.

[Share first-run feedback](https://github.com/quicksil2/opportunity-relay-core/issues/new?template=first-run.yml) · [Contribute a test](CONTRIBUTING.md)

## Review saved listings

    python review.py examples/demo.json review.html
    python relay.py examples/demo.json
    python -m unittest discover -s tests

Open review.html locally. Choose a new output filename for each run. The page uses today's date, while the JSON command uses the input date for reproducible reviews. The fictional demo may therefore show stale listings.

Copy the demo outside the repository and replace its criteria and opportunities. Use ISO dates and record posting_live only after checking the employer page. Omit ote when only base salary is known. Treat all links as untrusted. The report contains private data.

Role, sector, region, work model and sourced on-target earnings contribute 35, 25, 20, 10 and 10 points respectively. A score of 75 with fresh reported evidence can prompt review. Scores measure phrase matches and pay evidence. They cannot assess your experience or hiring odds.

## Discover vacancies and track applications

Create a folder **outside this checkout**, for example ../my-search. Copy examples/config.json there. Replace examplecompany with a public Greenhouse board slug (the first path segment on job-boards.greenhouse.io). Edit the phrase lists. Add evidence.txt with one verified CV achievement per line, omitting contact details. Use UTF-8.

    python search.py ../my-search --scan
    python search.py ../my-search --record examplecompany-123 saved --due 2030-01-15 --note "Check travel requirements"
    python search.py ../my-search

Open index.html in that folder. Replace the example ID with the ID on a card. Stages are saved, applied, interview, offer, rejected, withdrawn and accepted. Each update appends to tracker.sqlite. Supply the next date on each update or omit it to clear the follow-up. The last command rebuilds the page offline. Schedule the scan command with absolute paths in your OS scheduler for daily updates.

Only the scan contacts Greenhouse, sending board names. It checks membership in the current public feed. A listing can close before you apply. Failed boards appear at the top. Tracked roles missing from a scan remain unconfirmed. Untracked missing roles are hidden after a successful scan; previously seen jobs on an unavailable board remain visible and unconfirmed. Similar titles may represent separate vacancies.

Shared phrases indicate overlap, including possible incidental or negated mentions. Check the full description, compensation, location and all draft claims yourself. No applications or emails are sent. The files are plain text or SQLite and command arguments may appear in shell history. Keep the entire search folder private.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for test and reporting instructions.

## Evidence-based qualification preview

Try the newer, configurable assessment engine with invented data:

    python qualification.py examples/qualification.json

This is separate from the original phrase-matching score. It distinguishes
unknown evidence from an assessed zero, reports earned points, evidence
coverage and known-data fit, and flags possible duplicates without removing
records. It never predicts hiring success or independently verifies supplied
claims. See [qualification and single-board verification](docs/qualification.md).

An optional local HTTP adapter and a fictional manual n8n workflow make the
same offline engine available to private automation. See
[private n8n setup](docs/n8n.md). The template does not send applications,
write to a tracker or create schedules. An isolated Docker Compose preview
and seven-check local smoke test are also available. Never expose the development adapter
to an untrusted network.

### Code maps for review

The optional **Graphify code map** workflow runs when Python files change in a
pull request or on `main`. It can also be run manually from GitHub Actions.
Open the run and download its `graphify-<commit>-<attempt>` artifact. Start
with `GRAPH_REPORT.md`, use `graph.json` to trace callers and tests, and
compare `commit.txt` with the commit under review before relying on the graph.
Artifacts are retained for 30 days.

The workflow analyses tracked Python source and tests from the selected
commit. The existing test workflow remains the correctness check.
