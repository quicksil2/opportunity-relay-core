# Discovery-to-review integration

`discovery_review.py PRIVATE_INPUT.json` compares a same-day `discovery-1` output against an explicitly complete same-day snapshot of the existing Opportunities and Research Inbox. This is read-only: no credentials, Airtable client, application action, deployment or scheduler. Never commit real inputs, output, candidate details or tracker IDs. Use only approved employer source configurations. Incomplete source coverage must be reported; absence never indicates closure.

Input (`discovery-review-1`):

* `as_of`: ISO date. `discovery`: exact report from the approved isolated discovery run, including source snapshot states and keys.
* `tracker`: `as_of` and `opportunities`, `inbox`, each with `complete`, `total`, `records`. Records have `record_id`, `company`, `role`, `location`, `urls`; include independently identified `source_message_id` for confidential leads or `source_digest_id` and role/requisition for shared digest when present. Read every page, including excluded/closed history. Do not guess the message type. ATS discovery does not infer connection to an email digest. No private snapshot becomes a second tracker.
* `excluded_companies`: optional hold list. A distinct mandate at an excluded employer needs independent human confirmation; do not discard history.
* `evidence_by_url`: optional explicitly reviewed criterion evidence keyed by the exact official URL. Each assessed component includes integer `points`, `observed_on`, `reference`, `reason`, and confidence from 0 to 1. Unknown is not zero; no automated points from title or location filters. Source data is supplied, not independently verified by this module.

Known ATS posting URL aliases are compared conservatively for exact existing IDs; RVP/AVP/VP shorthand and company/role matches are possible duplicates, never automatically merged. Different official IDs remain distinct review candidates. Same-day incomplete snapshots fail closed. The result carries eight approved weights, earned and assessable points, coverage, known-data fit, provisional flag and complete-only tier. Every candidate requires human review; promotion is always false. The existing fictional-only executive preview remains unchanged.

## Controlled implementation and deployment gates

1. Run `python -m unittest discover -s tests` using the repository checkout; CI must pass.
2. Run isolated authorised live read-only discovery, then compare a complete private tracker snapshot; retain only evidence/decision in the authoritative tracker. Use public manual employer-page fallback for sources that cannot be verified for automated use. Do not mark access failures as closed.
3. For an explicitly approved controlled write, use an existing authorised Airtable connector, not the read-only PAT. Append only a real, deduplicated intake record with evidence; read back all written fields, re-read tracker and replay review to prove duplicate hold. Do not create fictional or test vacancies or promote automatically. Log one unique actual audit row with coverage and limitations; read back audit. No new permissions or schema changes.
4. Existing scheduled job-search coordination can consume the verified intake and use public official source fallback. Do not change the user's schedule or activate a second job search; no outreach or application. Local n8n integration requires a separately verified host deployment and least privilege; no credential changes. Do not claim that scheduled tasks invoke local code without actual execution evidence. Verify three consecutive scheduled runs through actual audit rows before production reliability is declared.

The software is safe to run as a stand-alone review tool, not a production write adapter. Source permission, employer coverage, deployment and scheduled execution are independent gates.
