# Optional private n8n workflow (preview)

The workflow in examples/n8n-qualification.json is a **manual, fictional dry
run**. It does not create schedules, contact an employer, write to any database,
or request external job boards. It exercises the same qualification engine
as the offline CLI. No live Airtable, CV, credential, or private record appears
in the example.

## Local adapter

Python 3.10+ is sufficient. Generate a fresh token in a private terminal and
store it in your local secret environment, not this repository. On PowerShell:

```powershell
$env:RELAY_TOKEN = (python -c "import secrets; print(secrets.token_hex(32))")
python adapter.py
```

The server listens only on 127.0.0.1:8765 by default. GET /healthz reports health.
POST /review takes qualification-1 JSON and requires an Authorization header
with Bearer followed by the token. It returns JSON, requires application/json,
limits request bodies to 512 KiB, and performs no external requests or writes.
It is a small development adapter, not a production API. Never expose it to
the internet: it has no TLS, rate limiting, or robust protection against a
malicious peer. Do not place private data in n8n execution history unless your
instance's access, retention and logging have been reviewed.

For containerised n8n, loopback addresses refer to the container itself.
Use an isolated private Docker network that only the authorised workflow and
adapter can access; do not publish the adapter port. On that **isolated
network only**, the adapter may be started with
python adapter.py --host 0.0.0.0 --allow-private-network. Select a reachable
internal hostname. Do not use this option on a public or shared network.

## Import and run

1. Import examples/n8n-qualification.json into a test n8n instance. The example
   is disabled and manually triggered; never activate a schedule for it.
2. Set the HTTP Request node's URL to the private adapter's reachable URL.
   The file's hostname opportunity-relay is only an example.
3. Create a private Header Auth credential in your n8n instance: header name
   Authorization, value Bearer followed by your token. Select the credential
   on the HTTP Request node. Never include its value in a workflow export.
4. Run the manual workflow using its fictional payload. Inspect results and
   errors. Expected: one result, 68 earned / 80 assessable, 85% known-data
   fit, collect_evidence, external_writes 0.
5. If the source is unavailable, an input is invalid or the service returns
   an error, stop and investigate; don't silently retry an unverified mutation.

The workflow is a template, not a proven deployment on your installation.
Verify container connectivity and authenticate the test run before importing
real data. To add another tracker later, review its schema, use an explicit
approval step, deduplicate, verify read-back, and use least-privilege
credentials. Do not ship real tokens or private records upstream.
