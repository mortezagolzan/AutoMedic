#!/bin/sh
# Run from the bundle directory after starting the stack.
set -eu
origin=${1:?Provide the public origin without a trailing slash}
echo "Checking coordinator readiness"
curl --retry 6 --retry-delay 2 --retry-connrefused -fsS "$origin/health" | grep -q '"ready"'
echo "Checking the built React page"
curl -fsS "$origin/AutoMedic/" | grep -q '<title>AutoMedic · Symptom chat</title>'
for path in /mcp /a2a /.well-known/agent-card.json /evidence/knowledge.sqlite; do
  echo "Checking private path $path"
  test "$(curl -sS -o /dev/null -w '%{http_code}' "$origin$path")" = 404
done
for service in knowledge diagnosis coordinator; do
  echo "Checking port bindings for $service"
  id=$(docker compose ps -q "$service")
  test "$(docker inspect -f '{{len .HostConfig.PortBindings}}' "$id")" = 0
done
docker compose exec -T knowledge python -c '
from pathlib import Path
from services.evidence import db, path
assert db.execute("PRAGMA database_list").fetchone()[2] == path == "/evidence/knowledge.sqlite"
print("Verified file-backed evidence:", Path(path).name)
'
