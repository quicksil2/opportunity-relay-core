# Executive read-only integration preview

This offline bridge is a staging capability, not a production connector. It
uses the existing deterministic qualification engine, with an eight-component
executive policy. Its input is a fictional batch with `fictional: true`;
that marker is a workflow convention, not a security boundary. Do not use
real records or candidate information at this stage.

Run the supplied tests with the Python standard library:

```shell
python -m unittest discover -s tests -p test_executive_preview.py
```

To inspect an invented batch, run `python executive_preview.py <fictional.json>`.
The input follows qualification-1; use the criteria in WEIGHTS, and include
a numerical confidence from 0 to 1 in each assessed observation. Unknown
components remain unscored. The output is a local JSON preview with no
record IDs, network client, API calls, credentials, or record mutations.

Score values are earned points, not percentages scaled to 100. The
text evidence preserves earned/assessable points, coverage, known-data fit,
component source references, dates and confidence, and provisional status.
The four score tiers apply only to complete assessments. An unknown
compensation component is unscored, not an exclusion.

The optional known key collections (canonical, possible, intake, and
excluded canonical/possible) contain hashes only and are supplied by the
caller. Message and digest keys include the scoped provider, board and requisition
identity, or the canonical URL and normalised role as a fallback. Without
either posting identity, there is no exact intake key. Rebuild previously
computed intake keys and fragment-bearing URL keys from their source values.
No promotion is permitted even if a listing is reported as current:
independent official evidence and human approval are still required.

The preview names only Executive Score (number), Executive Score Evidence
(multiline text) and Next Action (single-line text). These are a contract
to validate against an existing tracker schema, not a writable API request.
Duplicate/exclusion and invalid-input cases have no preview fields. Never
write legacy fit, vacancy status/live flags, pipeline status, historical
notes, contact/application flags or intake links from this module.

This does not connect to a live tracker or n8n, install a workflow, create
credentials, modify schedules, send messages, submit applications, or
persist candidate data. A later separately authorised integration must
verify inputs, pagination, excluded and existing records, evidence
append/never overwrite, promotion/deduplication, readback and an audit
record before a separate explicitly authorised write pilot.
