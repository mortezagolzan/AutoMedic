#!/bin/bash
set -euo pipefail
export WRANGLER_SEND_METRICS=false
export D1_GATEWAY_KEY="$(openssl rand -hex 32)"
echo "::add-mask::$D1_GATEWAY_KEY"
cd infra/render
printf 'D1_GATEWAY_KEY=%s\n' "$D1_GATEWAY_KEY" > .dev.vars
wrangler d1 execute DB --local --file ../../data/knowledge.sql
wrangler d1 execute DB --local --file ../../data/corpus.sql
# The local emulator fails on large files, so load whole lines in smaller parts.
split -C 700k -d --additional-suffix=.sql ../../data/recalls.sql "$RUNNER_TEMP/recalls-"
for part in "$RUNNER_TEMP"/recalls-*.sql; do
  wrangler d1 execute DB --local --file "$part" > /dev/null
done
wrangler d1 execute DB --local --file dist/migration.sql
wrangler dev --local --ip 127.0.0.1 --port 8787 > "$RUNNER_TEMP/worker.log" 2>&1 &
trap 'kill $! || true' EXIT
curl -sS --retry 30 --retry-delay 1 --retry-connrefused http://127.0.0.1:8787/ -o /dev/null
test "$(curl -sS -X POST -d '{"role":"knowledge","operation":"search","params":[]}' -o /dev/null -w '%{http_code}' http://127.0.0.1:8787/)" = 403
cd ../..
docker run -d --name automedic --network host --memory 512m --memory-swap 512m --cpus 0.1 \
  -e PORT=8080 -e TEST_BUDGET_FACTOR=4 -e RENDER_EXTERNAL_URL=http://127.0.0.1:8080 \
  -e D1_GATEWAY_URL=http://127.0.0.1:8787 -e D1_GATEWAY_KEY automedic-render:ci
python3 infra/render/restart.py
M1_SLOW_CPU=1 npm run e2e
docker stats automedic --no-stream --format '{{.Name}} {{.MemUsage}}'
