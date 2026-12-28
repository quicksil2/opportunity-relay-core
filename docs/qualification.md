# Evidence-based qualification (preview)

The new engine is independent of the existing phrase-matching score. It does
not infer ability, fit, compensation or hiring odds from a title. A person or
a trusted upstream evidence process assesses each criterion; the engine
validates, adds and labels the supplied points. You can inspect every reason in
the result. No AI account is required.

Run the **fictional offline** example:

```sh
python qualification.py examples/qualification.json
```

The example earns 68 of 80 assessable points: 80% coverage and 85% known-data
fit. Compensation is unknown, not zero. Its next action is collect_evidence.
Only a complete assessment can cross the profile's priority threshold.
A supplied zero with evidence is an assessed zero; missing evidence is unknown.

## Input contract

The top-level object contains schema_version ("qualification-1"), as_of
(ISO YYYY-MM-DD), profile and opportunities (maximum 100). The profile has
1–30 uniquely named criteria with positive integer weights totalling 100,
priority_threshold (default 80), and max_verification_age_days (default 7).
Each job requires company, role and location; it may include official_url,
source_identity (provider, board, requisition_id), verification and evidence.
For any assessed criterion provide points (integer 0–weight), observed_on,
reference and reason. Reference can be a local evidence ID; the engine does
not fetch it. Omit unknown criteria or give null. All scores are supplied
assessments, not inferred outcomes. Numeric known-data fit is null when
nothing has been assessed.

Use source identity where possible, because different requisitions may share
the same title. Normalised HTTPS URLs remove known tracking parameters but
retain meaningful query parameters and fragments. Exact duplicates require a
matching scoped source identity. URL overlap and company/title/location
matching are possible duplicates, including when one row lacks a source ID. The engine emits canonical_key, url_key and possible_duplicate_key.
For repeat runs, supply previously reviewed canonical/url keys in
known_canonical_keys and fingerprint keys in known_possible_keys. Nothing is
deleted or automatically promoted.

Verification states: listed, not_listed, source_unavailable, not_checked.
Except for not_checked, supply the checked_on date and HTTPS source_url.
The response marks old evidence stale; it never treats an unavailable source
or absence from a feed as proof of closure. All verification returned by the
qualification engine is **supplied**, not independently verified by this
offline engine. Inspect the actual official employer source yourself before
applying. Invalid opportunity rows are isolated in errors; inspect errors
before any downstream processing.

## Bounded, expressly permitted verification

For a single board and known Greenhouse posting IDs, after checking that your
use is permitted by the provider and employer:

```sh
python verification.py exampleboard 123 456
```

Replace the fictional board and IDs with your authorised selections. The
command fetches the board once, without following redirects, with a timeout
and size limit. A valid feed containing the ID produces listed; an absent ID
produces not_listed, which is not proof of closure. An HTTP error, malformed
response or failed feed produces source_unavailable for every requested ID
and exit code 2. No arbitrary URLs, access-control bypasses or application
submissions are supported. The command's verification object can be copied
into the corresponding qualification input; check the requisition ID and
official URL match first. Do not share confidential input in bug reports.

This does not add wider source aggregation; new provider integrations require
a separate review of permitted use and documentation.
