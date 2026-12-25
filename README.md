# AutoMedic

AutoMedic is a Canadian English symptom chat demo. Milestone 1 checks a single US manufacturer bulletin and suggests a question to take to a technician.

> I’m parked. My 2017 Hyundai Elantra shakes at idle. Steady light, P0302.

Reply **2.0 L** when asked about the engine. The answer should link [Hyundai 20-FL-001H, page 1](https://static.nhtsa.gov/odi/tsbs/2020/MC-10172218-0001.pdf#page=1) and flag Canadian applicability as unverified. A **1.6 L** reply should produce an evidence gap. Use **Reset chat** before discussing a different vehicle.

The [seed](data/bulletin.json) contains an original summary and a link. It covers certain US 2017 Elantra AD/ADA 2.0 L vehicles with P0300–P0304. A technician must confirm applicability and check for revisions. A code alone cannot establish a failed component or roadworthiness.

## How the request travels

```text
React + TypeScript → POST /v1/chat → Python coordinator (FastAPI + LangGraph)
                                        ↓ A2A 1.0 JSON-RPC
                                    Diagnosis service
                                        ↓ Streamable HTTP MCP
                                    Knowledge service → SQLite FTS5 or Cloudflare D1
```

- The coordinator checks safety before delegation on every turn. An urgent braking report interrupts routine requests. The English rules have limited coverage and require professional review before wider use.
- The [A2A client](services/a2a.py) validates a pinned Agent Card and calls SendMessage, GetTask or CancelTask over HTTP. An engine clarification resumes the same task and context. A terminal finding carries source IDs.
- [Diagnosis](services/diagnosis.py) uses the Python MCP SDK 1.30.0 with revision 2025-11-25. It initializes a session, discovers tools and calls only `search_technical_bulletins` on the private [Knowledge server](services/knowledge.py) at `/mcp`. A missing binding or rejected source returns an unavailable response.
- Three separate Python processes communicate over loopback with per-run service credentials. Session and task state live in separate in-memory databases with a 30-minute expiry. The browser holds the session bearer in memory. Reset clears the coordinator session.
- The Python services use ordinary HTTP. Cloudflare Worker deployment, Worker binding isolation and CPU limits remain unverified. No production deployment, model inference, parts pricing, 3D scenes, bookings or external outreach is enabled.

## Review in GitHub Actions

Open [M1 runs](https://github.com/mortezagolzan/AutoMedic/actions/workflows/m1.yml). Pull requests and pushes to main run the workflow. Once the workflow is on the default branch, **Run workflow** also starts a manual check. The standard Linux runner installs pinned Python dependencies and uses `npm ci`, then checks formatting, types, web build, Python tests and desktop/mobile Playwright flows. No Cloudflare or model credentials are needed.

Download **m1-review** within three days for two screenshots and redacted traces. A01 records discovery, MCP initialization, tool discovery, the tool result and the completed A2A response. A04 should contain only the safety event. A05 should show a failed task. The checks use the [SQLite migration](data/knowledge.sql) and the same parameterized query as the optional D1 connection.

| Case | Required outcome                                             |
| ---- | ------------------------------------------------------------ |
| A01  | Conditional US citation, exact page and Canadian uncertainty |
| A02  | One engine question, same task, preserved code and year      |
| A03  | No matching evidence for the wrong engine                    |
| A04  | Immediate braking warning, no delegation                     |
| A05  | Missing Knowledge binding, no fabricated answer              |
| A06  | Deny cross-session task access through both APIs             |

[Case definitions](tests/cases.json) · [Executable tests](tests/test_acceptance.py) · [Browser scenarios](e2e/chat.spec.ts)

## Optional local demo

Use Python 3.11 with SQLite FTS5 and the Node version in `.node-version`. On macOS or Linux, run these commands in the repository root.

```sh
python3.11 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
npm ci
npm start
```

Open [the local chat](http://127.0.0.1:4173/AutoMedic/). The web server uses port 4173 and the APIs use 8790–8792. Stop with Ctrl+C. To check everything with the fixture, stop the demo first, install Chromium with `npx playwright install chromium --only-shell` and run `npm run check`.

The default demo uses the fixture. To use an existing D1 database seeded once with `data/knowledge.sql`, set `CLOUDFLARE_ACCOUNT_ID`, `CLOUDFLARE_D1_DATABASE_ID` and a short-lived, account-scoped D1 Read token in `CLOUDFLARE_API_TOKEN` in an ignored root `.env` file. Restart the demo and check that it reports `Evidence source: d1`. Only Knowledge uses these credentials. D1 receives normalized vehicle fields and the code. Failed D1 requests do not fall back to the fixture. Keep all credentials out of the browser bundle and Git.

## Optional staging D1 read check

The manual **M1 staging D1 read check** workflow runs only on main. Configure the three Cloudflare values above as secrets in a protected `staging` environment with required review before dispatching it. It runs the Python services on the runner, checks A01 and A03 against the configured D1 database and verifies the D1 success events. Missing credentials block this check. No database writes or deployments are performed. This check cannot measure a deployed Worker's CPU or prove private Worker binding isolation.

For the same two read-only checks from a configured local environment, run `M1_D1_SMOKE=1 .venv/bin/python -m pytest tests/test_acceptance.py -k 'A01 or A03'`.
