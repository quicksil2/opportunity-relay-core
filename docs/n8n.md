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

## Isolated Docker Compose preview

The optional compose.relay.yaml is a separate project, not a replacement for
an existing n8n or database stack. It builds a non-root, read-only adapter on
its own internal network, publishes no host port, mounts a Compose secret
and includes a health check. Requires Docker with Linux containers and a
current Docker Compose v2 supporting file-sourced secrets. The
adapter has no dependency on your tracker. See the official
[Compose secrets reference](https://docs.docker.com/reference/compose-file/secrets/)
and [network reference](https://docs.docker.com/reference/compose-file/networks/).
The standalone preview does not require n8n.

In a private PowerShell terminal at the repository root:

```powershell
docker compose version
$privateDir = Join-Path $env:LOCALAPPDATA ("relay-preview-" + [guid]::NewGuid())
New-Item -ItemType Directory -Path $privateDir | Out-Null
# Verify the directory is accessible only to your authorised local account/system.
# Stop if its inherited access controls are not appropriate.
icacls $privateDir
$env:RELAY_TOKEN_PATH = Join-Path $privateDir "token"
$env:RELAY_DOCKER_TOKEN = (python -c "import secrets; print(secrets.token_hex(32))")
Set-Content -LiteralPath $env:RELAY_TOKEN_PATH -Value $env:RELAY_DOCKER_TOKEN -Encoding ascii -NoNewline
docker compose -f compose.relay.yaml up --build -d --wait
docker compose -f compose.relay.yaml ps
docker compose -f compose.relay.yaml exec -T opportunity-relay python smoke.py
docker network inspect opportunity-relay-preview-private
```

The smoke test must return status passed and seven passed checks. Verify the
network is internal with only the preview adapter attached, and that no host
port is published. Stop if any check fails. The secret is stored in the private directory and mounted read-only by
Compose; the token itself is not in the container environment. On Linux,
create the directory using mktemp -d (mode 0700) and allow the unprivileged
container to read its token file (mode 0444 inside the private directory).
On Windows the private directory's ACL must prevent unauthorised access.
If the adapter cannot read the mounted file, stop rather than broadening
host access or running as root. Never print the token, put it in the
repository or commit a .env file. Keep the private terminal open while
operating the preview.

For an optional n8n test, first identify and verify the exact test container
using docker ps. Only after approving the network attachment, run:

```powershell
docker network connect opportunity-relay-preview-private <confirmed-test-n8n-container>
```

Verify the network membership and existing n8n connectivity afterwards.
In the private n8n UI, configure the credential as described below. Use
the current token only; do not record it in an export or chat. Use a test
instance if possible. The shared network is trusted plaintext HTTP, not a
security boundary against the attached peer. Do not attach arbitrary
containers or use real candidate data in this preview.

When finished, disconnect the test n8n container (if attached) and remove
only the preview project. These commands leave the existing n8n project,
database and volumes untouched:

```powershell
docker network disconnect opportunity-relay-preview-private <confirmed-test-n8n-container>
docker compose -f compose.relay.yaml down
Remove-Item -LiteralPath $env:RELAY_TOKEN_PATH
Remove-Item -LiteralPath $privateDir
Remove-Item Env:RELAY_TOKEN_PATH
Remove-Item Env:RELAY_DOCKER_TOKEN
```

Remove the disposable credential and test workflow from the test instance.
If the terminal was lost, identify the exact preview project and its
original private secret path before cleanup. Never guess at directories
or delete unrelated files. A subsequent start must use a new credential.

## Import and run

1. Import examples/n8n-qualification.json into a test n8n instance. The example
   is disabled and manually triggered; never activate a schedule for it.
2. Set the HTTP Request node's URL to the private adapter's reachable URL.
   The file's hostname opportunity-relay is only an example.
3. In the test workflow settings, disable saving manual and successful/error
   executions where available. Create a private Header Auth credential in your n8n instance: header name
   Authorization, value Bearer followed by your token. Select the credential
   on the HTTP Request node. Never include its value in a workflow export.
4. Run the manual workflow using its fictional payload. Inspect results and
   errors. Expected: one result, 68 earned / 80 assessable, 85% known-data
   fit, collect_evidence, external_writes 0. The final assertion node must
   report status passed, otherwise stop.
5. If the source is unavailable, an input is invalid or the service returns
   an error, stop and investigate; don't silently retry an unverified mutation.

The workflow is a template, not a proven deployment on your installation.
Verify container connectivity and authenticate the test run before importing
real data. To add another tracker later, review its schema, use an explicit
approval step, deduplicate, verify read-back, and use least-privilege
credentials. Do not ship real tokens or private records upstream.
