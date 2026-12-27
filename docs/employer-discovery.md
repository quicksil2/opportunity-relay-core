# Employer-source discovery preview (Phase 2)

This opt-in module is separate from the existing Greenhouse CLI, private demo tracker, executive scoring, Airtable, n8n and schedules. No existing workflow changes. It yields review candidates, not confirmed hiring mandates, applicant status, or approved tracker writes.

## Offline fixture test

```sh
python -m unittest discover -s tests -p test_employer_discovery.py
python employer_discovery.py examples/employer-discovery-config.json --fixtures examples/employer-discovery-fixtures.json
```

The fixture companies and postings are invented. The three source snapshots are retrieved from memory, not the internet; three records qualify for review, one is a possible duplicate, and an unlisted Ashby posting is omitted. No CV claims or compensation score are generated.

## Source contract and permission gate

* [Greenhouse Job Board API](https://docs.greenhouse.io/job-board): public published posting ID and official job URL; use the documented content parameter and verify reported feed total when supplied.
* [Lever Postings API](https://github.com/lever/postings-api): explicit global or EU site; GET published postings with skip/limit pagination, stop on short page. Use the published posting ID (not assumed to be an employer's internal requisition number).
* [Ashby public job posting API](https://developers.ashbyhq.com/docs/public-job-posting-api): explicit board, only publicly listed jobs, source job URL and compensation where returned. The public schema does not guarantee a requisition ID. Use canonical job URL as its identity, not an inferred ID. Board/region is preserved separately. Dotted Ashby board names are allowed only as bounded alphanumeric/underscore/hyphen segments separated by single dots; path traversal and other URL syntax are rejected.

Provider documentation is not blanket permission to collect a particular employer's data. Review current provider terms and employer restrictions before configuring each board, and obtain required permission. Only after a separate approved live pilot, make a private config outside the repo using verified company/board mappings, each with `"permitted": true`. Then use `--live-read-only`. Never use real board names or private data in public fixtures. No authentication, application endpoints, browser scraping, redirects or arbitrary URLs. Requests are GET only, capped at 20 boards, 20 pages per Lever board, 100 per Lever page, 8 MiB per response and 20-second timeout. No automatic retries or schedules. If any board is unavailable, exit 2 and report partial coverage; no missing listing is marked closed. A 20-page full result is incomplete and discarded.

The role/region phrases are configurable review filters, not evidence of scope, team size or eligibility. Secondary locations are preserved. A Lever posting with an absent primary location uses an explicitly supplied secondary location if available (marked secondary_only); a posting with no location is counted as unknown and excluded from geography matches rather than discarding the board. The report counts unknown-location postings and title matches held for location evidence; malformed location types still fail closed. Title/geography overlaps are review flags only; do not merge distinct requisitions. URL and provider identity use the existing qualification key functions. Existing Greenhouse discovery and verification are unchanged. For qualification, take the `opportunity` objects in batches of at most 100; use the existing canonical/possible keys from the authoritative Airtable intake and score evidence independently. No automatic promotions. Raw compensation components preserve source currency, period and tiers; no currency conversion, guessed OTE, base/variable conversion or points. The evidence field intentionally remains empty.

An official listed state means the source feed contains the posting on the check date; for fictional runs it is simulated evidence only. Validate official sources and candidate relevance before promotion. The report records source coverage and failures, not an operational reconciliation. Never use the legacy local SQLite tracker as a live system of record for the executive search. No emails, applications, permission changes, tracker writes, or public profile changes.

## Deployment gate

GitHub CI and local fixture checks must pass; then seek separately authorised live read-only pilot on a small, agreed set of boards with source-use review and secret-free logs. Keep existing n8n schedules/credentials untouched. No Airtable write pilot is authorised by this preview.
