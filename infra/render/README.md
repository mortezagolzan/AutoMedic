# Milestone 1 on Render and Cloudflare D1

The [live demo](https://automedic.onrender.com) uses a free Render web service, a free Cloudflare Worker and a D1 database.

```text
Browser → Render container → Cloudflare Worker → D1
          coordinator (public)   fixed operations   bulletin, sessions, tasks
          diagnosis, knowledge, visualization, parts, shops (loopback only)
```

The Worker accepts only the operations in [queries.py](../../services/queries.py). Each service signs in with a key derived from one shared secret and its own role, so Knowledge cannot read sessions and Diagnosis cannot read the coordinator's records. A scheduled job deletes expired sessions and tasks every 10 minutes.

## Set up Cloudflare

Run these from the repository root with Wrangler 4 signed in to the target account.

1. Create a D1 database and load the bulletin from `data/knowledge.sql`. Then load `data/corpus.sql` and `data/recalls.sql`. The last two are safe to repeat.
2. Run `.venv/bin/python -m infra.render.build`. It writes `worker.js` and `migration.sql` to `infra/render/dist/`.
3. Apply the migration with `wrangler d1 execute <database> --remote --file infra/render/dist/migration.sql`. It only adds tables, indexes and triggers, and is safe to repeat.
4. In a copy of `wrangler.json` outside Git, set the real database name and ID. Keep `dist/worker.js` beside it and run `wrangler deploy`.
5. Generate a secret with `openssl rand -hex 32` and store it with `wrangler secret put D1_GATEWAY_KEY`. The Worker refuses every request until this is set.

## Set up Render

Create a **Web Service** from an **Existing Image** on the **Free** instance type.

| Setting           | Value                                                                                                  |
| ----------------- | ------------------------------------------------------------------------------------------------------ |
| Image             | `ghcr.io/mortezagolzan/automedic:<commit>`                                                             |
| Health check path | `/health`                                                                                              |
| `D1_GATEWAY_URL`  | The Worker's `https://….workers.dev` address                                                           |
| `D1_GATEWAY_KEY`  | The same secret as the Worker, entered in Render                                                       |
| `GROQ_API_KEY`    | A Groq key from a free account with no card, entered in Render. Without it the chat uses fixed answers |

`GROQ_MODELS`, `SESSION_MINUTES` and `CHAT_HISTORY` are optional. [.env.example](../../.env.example) explains them.

Render supplies `PORT` and `RENDER_EXTERNAL_URL`. Leave the Docker command empty.

## Update and roll back

Take the commit from a successful [M1 run](https://github.com/mortezagolzan/AutoMedic/actions/workflows/m1.yml) with a **publish** job and set that tag as the image in Render. To roll back, set the previous tag. The GitHub Pages copy of the page updates on every merge to main, so deploy the matching image to Render before merging. If `queries.py` or the SQL files changed, load the new SQL, apply the migration and deploy the Worker first.

To replace the secret, update it in the Worker and in Render. Chat is unavailable until both match.

## Missing 3D views

The chat counts parts that drivers asked about and the 3D library does not have. List them with:

```sh
wrangler d1 execute <database> --remote --command "SELECT part,times,datetime(last,'unixepoch') AS last FROM view_wishes ORDER BY times DESC"
```

## Limits

- Render stops a free service after 15 idle minutes. The page shows a startup message while it wakes. If a message sent during that time mentions failing brakes, the page shows the warning without waiting.
- Rate limits are kept in memory and reset when the service restarts.
- If D1 or the Worker is unavailable, the chat reports an error and does not invent an answer.
- The package must stay public, or Render needs registry credentials to pull it.
