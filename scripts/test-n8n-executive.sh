#!/usr/bin/env bash
set -euo pipefail
# Disposable hosted runner only. No live workflows, credentials or published ports.
prefix="relay-exec-${GITHUB_RUN_ID:?}-${GITHUB_RUN_ATTEMPT:?}"
net="$prefix-net"
adapter="$prefix-adapter"
n8n="$prefix-n8n"
image="$prefix:preview"
dir="$(mktemp -d)"
chmod 700 "$dir"
cleanup() {
  docker rm -f -v "$n8n" "$adapter" >/dev/null 2>&1 || true
  docker network rm "$net" >/dev/null 2>&1 || true
  docker image rm "$image" >/dev/null 2>&1 || true
  rm -f "$dir/token" "$dir/workflow.json" "$dir/out" "$dir/err"
  rmdir "$dir"
}
trap cleanup EXIT
token="$(python3 -c 'import secrets; print(secrets.token_hex(32))')"
echo "::add-mask::$token"
printf '%s' "$token" > "$dir/token"
chmod 0444 "$dir/token"
docker build -t "$image" .
docker pull n8nio/n8n:3.6.6
docker network create --internal "$net" >/dev/null
docker run -d --name "$adapter" --network "$net" --network-alias opportunity-relay --read-only --tmpfs /tmp --mount "type=bind,source=$dir/token,target=/run/relay-token,readonly" -e RELAY_TOKEN_FILE=/run/relay-token "$image" >/dev/null
docker run -d --name "$n8n" --network "$net" --tmpfs /home/node/.n8n:rw,uid=1000,gid=1000,mode=0700 -e N8N_DIAGNOSTICS_ENABLED=false -e N8N_PERSONALIZATION_ENABLED=false -e N8N_VERSION_NOTIFICATIONS_ENABLED=false -e N8N_TEMPLATES_ENABLED=false -e N8N_LOG_LEVEL=info -e N8N_LOG_OUTPUT=console --entrypoint /bin/sh n8nio/n8n:3.6.6 -c 'sleep infinity' >/dev/null
test "$(docker exec "$n8n" n8n --version | tail -n 1)" = 3.6.6
test "$(docker network inspect -f '{{.Internal}}' "$net")" = true
test "$(docker network inspect -f '{{len .Containers}}' "$net")" = 2
test -z "$(docker port "$n8n")"
test -z "$(docker port "$adapter")"
test "$(docker inspect -f '{{.HostConfig.ReadonlyRootfs}}' "$adapter")" = true
test "$(docker inspect -f '{{.Config.User}}' "$adapter")" = 10001:10001
docker exec -d -e N8N_LISTEN_ADDRESS=127.0.0.1 "$n8n" /bin/sh -c 'echo $$ >/tmp/init.pid; exec n8n start >/tmp/init.log 2>&1'
ready=false
for i in $(seq 1 60); do
  if docker exec "$n8n" node -e 'fetch("http://127.0.0.1:5678/healthz/readiness").then(r=>{if(!r.ok)process.exit(1)}).catch(()=>process.exit(1))' >/dev/null 2>&1; then ready=true; break; fi
  sleep 2
done
test "$ready" = true
docker exec "$n8n" /bin/sh -c 'kill -TERM "$(cat /tmp/init.pid)"'
stopped=false
for i in $(seq 1 30); do
  if ! docker exec "$n8n" /bin/sh -c 'kill -0 "$(cat /tmp/init.pid)"' >/dev/null 2>&1; then stopped=true; break; fi
  sleep 1
done
test "$stopped" = true
printf '%s' "$token" | python3 -c 'import sys,json; print(json.dumps([{"id":"execpreviewcred1","name":"Disposable Header Auth","type":"httpHeaderAuth","data":{"name":"Authorization","value":"Bearer "+sys.stdin.read()}}]))' | docker exec -i "$n8n" /bin/sh -c 'umask 077; cat >/tmp/credential.json'
docker exec "$n8n" n8n import:credentials --input=/tmp/credential.json >/dev/null 2>&1
docker exec "$n8n" rm -f /tmp/credential.json
python3 - "$dir/workflow.json" <<'PY'
import json,sys
with open("examples/n8n-executive-preview.json") as stream:
    workflow=json.load(stream)
assert workflow["active"] is False
workflow["id"]="ExecPreviewTest1"
http=[node for node in workflow["nodes"] if node["type"]=="n8n-nodes-base.httpRequest"]
assert len(http)==1 and http[0]["parameters"]["url"]=="http://opportunity-relay:8765/executive-preview"
http[0]["credentials"]={"httpHeaderAuth":{"id":"execpreviewcred1","name":"Disposable Header Auth"}}
with open(sys.argv[1],"w") as stream:
    json.dump(workflow,stream)
PY
docker cp "$dir/workflow.json" "$n8n:/tmp/workflow.json" >/dev/null
docker exec "$n8n" n8n import:workflow --input=/tmp/workflow.json >/dev/null 2>&1
docker exec "$n8n" n8n execute --id=ExecPreviewTest1 --rawOutput >"$dir/out" 2>"$dir/err"
python3 - "$dir/out" <<'PY'
import json,sys
raw=open(sys.argv[1]).read()
expected={"executive_preview_assertion":"passed","earned_points":80,"assessable_points":80,"coverage_percent":80,"known_data_fit_percent":100,"external_writes":0,"promotion_allowed":False}
def find(x):
    if isinstance(x,dict):
        return x == expected or any(find(v) for v in x.values())
    return isinstance(x,list) and any(find(v) for v in x)
decoder=json.JSONDecoder()
for pos,c in enumerate(raw):
    if c not in "{[": continue
    try: obj,_=decoder.raw_decode(raw[pos:])
    except ValueError: continue
    if find(obj):
        print(json.dumps(expected))
        break
else:
    raise SystemExit("No structured execution assertion output found")
PY
cleanup
trap - EXIT
test -z "$(docker ps -a --filter "name=$prefix" -q)"
test -z "$(docker network ls --filter "name=$net" -q)"
echo "PASS: disposable n8n execution and scoped cleanup"
