# AutoMedic

AutoMedic is a Canadian English car help chat. An AI model on Groq writes the replies, and official data supplies the facts. It gives general guidance for common car problems, shows eleven car systems in an interactive 3D view, lists Canadian recalls for most passenger makes and checks one US manufacturer bulletin for the Hyundai Elantra, then suggests a question to take to a technician.

**[Open the live demo](https://mortezagolzan.github.io/AutoMedic/)**. The page is on GitHub Pages and talks to a free Render service that sleeps when idle, so the first reply can take a minute or more. The [Render address](https://automedic.onrender.com) shows the same chat. Try this message:

> I’m parked. My 2017 Hyundai Elantra shakes at idle. Steady light, P0302.

Reply **2.0 L** when asked about the engine. The answer should link [Hyundai 20-FL-001H, page 1](https://static.nhtsa.gov/odi/tsbs/2020/MC-10172218-0001.pdf#page=1) and flag Canadian applicability as unverified. A **1.6 L** reply should produce an evidence gap. Use **Reset chat** before discussing a different vehicle.

The [seed](data/bulletin.json) contains an original summary and a link. It covers certain US 2017 Elantra AD/ADA 2.0 L vehicles with P0300–P0304. A technician must confirm applicability and check for revisions. A code alone cannot establish a failed component or roadworthiness.

Ask **Any recalls for my 2017 Hyundai Elantra?** to see its recalls from Transport Canada, from model year 2008. A match is for the model and year only, so the answer links to the manufacturer’s own Canadian VIN check where one could be confirmed. AutoMedic never needs a VIN. Other makes work too, such as **2022 Ford F-150 recalls?** When a name could mean two vehicles, the chat asks instead of guessing. [How recalls are imported](ingest/README.md)

Say **I hear a grinding noise when I brake** or ask **What is a caliper?** to open a 3D view in the chat. Ask **How much are brake pads for a 2017 Elantra?** to compare demo prices.

## The 3D view

The AI does not draw anything. It names parts from a [fixed library](visualization/component-registry.json), and our code ignores any other name. The view starts with the whole assembly, travels to the part and shows it working. Covers turn see-through, and other parts worth a look glow. A view that is already open is not repeated unless the driver asks to see it. Drivers can turn the model, zoom, pause or pick another part.

| Assembly         | Parts                                        | What moves                                   |
| ---------------- | -------------------------------------------- | -------------------------------------------- |
| Brakes           | Wheel, rotor, pads, caliper, piston          | Press the brake to stop the disc             |
| Brake hydraulics | Pedal, booster, master cylinder, lines       | The pedal pushes fluid. Show a fluid leak    |
| Ignition         | Engine top, coil, spark plug                 | The coil lifts off the plug                  |
| Suspension       | Shock absorber, spring, control arm          | Hit a bump                                   |
| Cooling          | Radiator, thermostat, water pump             | Coolant cools down. Start from cold          |
| Charging         | Battery, alternator, serpentine belt         | The belt drives the alternator               |
| Engine internals | Pistons, crankshaft, valves                  | Four strokes in firing order, in slow motion |
| Fuel             | Injectors, fuel pump, fuel rail              | Fuel flows and sprays in turn                |
| Steering         | Tie rods, steering rack                      | The rack turns the wheels                    |
| Exhaust          | Catalytic converter, muffler, oxygen sensors | Gas passes through and changes               |
| Wheel assembly   | Tire, hub, bearing                           | The parts slide apart                        |

All of them are generic illustrations made from simple shapes, not the driver's car, and the page says so.

```text
visualization/
  component-registry.json   every part: its assembly, name and description
  viewer.tsx                the card in the chat
  stage.js                  draws one assembly and handles looking around
  shapes.js                 shared shapes
  assemblies/<name>/        one model each, loaded only when needed
  animations/ camera/ materials/
```

If a part has no 3D view yet, the reply says so and the part's name is counted in the `view_wishes` table. Nothing else from the chat is stored there.

When Groq is unavailable, each background note names the parts to show for its problem instead.

To add a part, add it to the registry and to its assembly's `parts`. The AI, both agents and the page read the registry. A new assembly also needs a line in `stage.js`.

The views use Three.js ([MIT licence](apps/web/public/three-LICENSE.txt)), which loads only when a view opens. Without WebGL the page shows a description, and with reduced motion the view starts still.

## Part prices

**Every shop, price and stock level is made up for this demo.** They are the same for every car, and the page says so above each table. The links under the table are real: they open the driver's car or a search at RockAuto, PartSource and Amazon.ca. AutoMedic reads nothing from those stores and does not check fit.

1. The AI works out which parts the driver means, up to three. If the car's make, model or year is missing, the chat asks once.
2. The [Parts agent](services/parts.py) gets the offers from its [demo catalogue](data/parts.json). It keeps only new, in-stock parts that fit and come in the same amount, then sorts them by price.
3. Our code builds the table and the links. The AI never sees the prices, and a sentence in which it states an amount is removed.

Unknown shipping is shown as unknown, and there is no installed total. A part that is not in the catalogue gets store links only. The first time a message describes danger, only the warning and advice are shown. A driver who was warned and still asks gets the prices under them.

## Repair shops

Ask **Can you find me a mechanic?** The chat asks for the city, or uses the one already mentioned, and lists up to six shops. They are sorted from the driver if they shared their location, or else from the city centre.

- **The shops are real.** They come from [OpenStreetMap](https://www.openstreetmap.org/copyright) (© OpenStreetMap contributors, [ODbL](https://opendatacommons.org/licenses/odbl/1-0/)) and are stored in [data/shops.json](data/shops.json), which stays under that licence. AutoMedic does not rate or check them, and the card shows the date of the data.
- **17 cities are covered** ([list](data/cities.json)). Any other place gets a map search link. `python -m ingest.shops data/shops.json` refreshes the list. It keeps shops with a phone number or website and leaves out glass, body and detailing businesses.
- **Location is optional.** When the city is missing, the browser asks to share the location. The page rounds it to about 100 m and sends it only to our own server, which uses it once to sort the shops. It is not stored, written to a log or given to the AI. A driver who says no types the city.
- The AI names only the city. The [Shops agent](services/shops.py) and our code build the list, and the AI never sees it. The first time a message describes danger, no list is shown.

A listing does not mean that a shop is open.

## Practice bookings

Ask **Can you book me at a shop in Toronto on Tuesday?** A calendar opens in the chat with the closest shops, or the one the driver named. The driver picks a time, checks the details and confirms.

- **Nothing here is a real appointment.** The shop names are real, but the times are invented and no shop is ever contacted. The card says so at every step.
- **Only a click books.** The AI can open the calendar and suggest the service that fits the problem. It cannot see times, book or cancel. Each change first gets a signed review that fits one chat and one action, lasts 10 minutes and works once.
- **A time can be taken only once.** The database decides if two drivers want the same one. A chat can hold two bookings, and the demo accepts 60 a day.
- **No contact details are asked for.** A booking holds the shop, time, service and a hash of the chat. It is deleted a day after the time has passed.

## How replies are written

1. **We look up the facts:** the vehicle, the reviewed bulletin, its Canadian recalls if the driver asked about them and a short [background note](data/notes.json).
2. **[Groq](services/writer.py) writes the reply** from those facts and the last few messages. The reply streams to the page sentence by sentence.
3. **The model decides first if the message describes danger,** from its meaning and not from set words. If it does, a fixed warning comes first, followed by the model's explanation and the matching 3D view. Sentences that suggest driving on are removed. A [word list](services/policy.py) decides only when the model gives no answer.
4. **Every sentence is checked before it is shown.** One that brings up recalls nobody asked about, names an unknown recall, denies a listed one, gives a price or link, or says a car is safe to drive is removed. Recall cards and links always come from our own data.

If Groq is down, over its free limit or too little of a reply is left, the chat shows a fixed answer from the same facts. `gpt-oss-120b` is tried first and `gpt-oss-20b` when its limit is reached. The model that wrote a reply is named under “How this was answered”. Groq cannot stream its strict JSON output, so the model writes labelled text that our code reads and checks.

VINs, email addresses, phone numbers and postal codes are removed before a message is stored or sent to Groq. Other text the driver types is sent, so the page asks them to leave out personal details. Set `GROQ_API_KEY` in Render, or in a private `.env` file for the local demo. Only the Diagnosis service receives it.

## How the request travels

```text
React + TypeScript → POST /v1/chat → Python coordinator (FastAPI + LangGraph)
                                        ├─ A2A 1.0 JSON-RPC → Diagnosis agent
                                        │                         ↓ Streamable HTTP MCP
                                        │                     Knowledge service → bulletins and recalls
                                        │                         (Cloudflare D1 or SQLite FTS5)
                                        ├─ A2A 1.0 JSON-RPC → Visualization agent
                                        │                         ↓ Streamable HTTP MCP
                                        │                     Scene registry → 3D part library
                                        ├─ A2A 1.0 JSON-RPC → Parts agent
                                        │                         ↓ Streamable HTTP MCP
                                        │                     Demo catalogue → made-up offers
                                        └─ A2A 1.0 JSON-RPC → Shops agent
                                                                  ↓ Streamable HTTP MCP
                                                              Map listings → real repair shops
                                                              Demo calendar → practice bookings
```

- The coordinator puts safety first in every answer. If the model reports danger, the warning comes before everything else. This judgement has limited testing and requires professional review before wider use.
- The [A2A client](services/a2a.py) validates a pinned Agent Card and calls SendMessage, SendStreamingMessage, GetTask or CancelTask over HTTP. An engine clarification resumes the same task and context. A terminal finding carries source IDs.
- [Diagnosis](services/diagnosis.py) uses the Python MCP SDK 1.30.0 with revision 2025-11-25. It initializes a session, discovers tools and calls only `search_technical_bulletins` and `check_vehicle_recalls` on the private [Knowledge server](services/knowledge.py) at `/mcp`. A missing binding or rejected source returns an unavailable response.
- [Visualization](services/visualization.py) turns the part names chosen in the reply into one view, using `get_component_location` on its scene registry. It never sees the driver's words. [Parts](services/parts.py) works the same way with `find_part_offers`, and [Shops](services/shops.py) with `find_nearby_mechanics`. All three run at the same time, and if one is down the rest of the answer still arrives. To save memory, each agent shares [one process](services/helper.py) with its registry but keeps separate credentials.
- **How this was answered** under each reply lists the agents and tools that ran, their result and time. It never repeats what the driver wrote.
- Six Python services talk over loopback. Each pair uses its own credential. The browser holds the session bearer in memory, so reloading the page starts a new chat.
- Sessions and tasks expire after 30 minutes without a completed turn. On Render they live in Cloudflare D1, so a chat continues after the service restarts, and **Reset chat** deletes them. Elsewhere they live in memory and a restart clears them.
- The [Render deployment](infra/render/README.md) serves the React build and all six services from one container. Only the coordinator is public. A small Cloudflare Worker accepts a fixed list of database operations, so Render holds no Cloudflare account token.
- Real prices, real appointments and external outreach are not included.

## Review in GitHub Actions

Open [M1 runs](https://github.com/mortezagolzan/AutoMedic/actions/workflows/m1.yml). Pull requests and pushes to main run the workflow. Once the workflow is on the default branch, **Run workflow** also starts a manual check. The standard Linux runner installs pinned Python dependencies and uses `npm ci`, then checks formatting, types, web build, Python tests and desktop/mobile Playwright flows. The Render job runs the container at 0.1 CPU and 512 MB with a local D1 emulator, restarts it in the middle of a chat and repeats the browser tests. No job needs cloud credentials. If the main and Render jobs pass, the tested image is published to `ghcr.io/mortezagolzan/automedic`, tagged with the commit.

Download **m1-review** within three days for two screenshots and redacted traces. A01 records discovery, MCP initialization, tool discovery, the tool result and the completed A2A response. A04 should contain an urgent safety event. A05 should show a failed task. Each acceptance case runs against both an in-memory fixture and a read-only database built from the [SQLite migration](data/knowledge.sql).

| Case    | Required outcome                                                             |
| ------- | ---------------------------------------------------------------------------- |
| A01     | Conditional US citation, exact page and Canadian uncertainty                 |
| A02     | One engine question, same task, preserved code and year                      |
| A03     | No matching evidence for the wrong engine                                    |
| A04     | Braking warning in place of any other answer                                 |
| A05     | Missing Knowledge binding, no fabricated answer                              |
| A06     | Deny cross-session task access through both APIs                             |
| A07     | Repeatable recall import, model-level scope, external VIN check              |
| A11     | One helper fails, the rest of the answer still arrives                       |
| A12     | Caliper view, caliper stays still while wheel and disc turn                  |
| A13     | Spark plug view under the coil, generic parts only                           |
| A14     | Comparable offers ranked by price, unknown shipping stays so                 |
| A16     | Real, dated and credited shops, city never guessed                           |
| A17-A20 | Local times, one booking per click, one winner per time, reviewed cancelling |

[Case definitions](tests/cases.json) · [Executable tests](tests/test_acceptance.py) · [3D view tests](tests/test_visualization.py) · [Price tests](tests/test_parts.py) · [Shop tests](tests/test_shops.py) · [Booking tests](tests/test_bookings.py) · [Browser scenarios](e2e)

## Optional local demo

Use Python 3.11 with SQLite FTS5 and the Node version in `.node-version`. On macOS or Linux, run these commands in the repository root.

```sh
python3.11 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
npm ci
npm start
```

Settings are read from a private `.env` file with [python-dotenv](https://pypi.org/project/python-dotenv/). Run `cp .env.example .env` and edit it. [.env.example](.env.example) explains each setting. The keys that the services use between themselves are not there, because every start makes new ones.

Open [the local chat](http://127.0.0.1:4173/AutoMedic/). The web server uses port 4173 and the APIs use 8790–8795. Stop with Ctrl+C. To check everything with the fixture, stop the demo first, install Chromium with `npx playwright install chromium --only-shell` and run `npm run check`.

The default demo uses the in-memory fixture. To open a verified file instead, run the following once with a new filename, then use the second command for later starts.

```sh
.venv/bin/python -m services.storage knowledge.sqlite
EVIDENCE_DB=knowledge.sqlite npm start
```

The local demo does not use Cloudflare. Keep any development tokens outside Git and out of the container images.
