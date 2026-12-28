import { test, expect } from "@playwright/test";
import cases from "../tests/cases.json" with { type: "json" };
import registry from "../visualization/component-registry.json" with { type: "json" };
test("Chat, follow-up, source, reset and urgent interruption", async ({
  page,
}, info) => {
  await page.route("**/*", (route) =>
    new URL(route.request().url()).hostname === "127.0.0.1"
      ? route.continue()
      : route.abort(),
  );
  await page.goto("./");
  const input = page.getByRole("textbox", { name: "Message" });
  await page.getByRole("button", { name: /grinding noise/ }).click();
  await expect(input).toHaveValue(/grinding noise/);
  await input.fill(cases[0].turns[0]);
  await input.press("Enter");
  const source = page.getByRole("link", { name: /20-FL-001H/ });
  await expect(source).toHaveAttribute(
    "href",
    "https://static.nhtsa.gov/odi/tsbs/2020/MC-10172218-0001.pdf#page=1",
  );
  await expect(
    page.getByText(/Canadian applicability unverified/),
  ).toBeVisible();
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBe(true);
  await page.screenshot({
    path: "review/" + info.project.name + ".png",
    fullPage: true,
  });
  const reset = page.getByRole("button", { name: "Reset chat" });
  await reset.click();
  await expect(source).toHaveCount(0);
  async function send(text: string) {
    await input.fill(text);
    await page.getByRole("button", { name: /Send/ }).click();
  }
  await send(cases[1].turns[0]);
  await expect(page.getByText(/What engine size/)).toBeVisible();
  await send(cases[1].turns[1]);
  await expect(source).toBeVisible();
  await reset.click();
  await send(cases[3].turns[0]);
  await expect(page.getByText("Immediate safety")).toBeVisible();
  await expect(source).toHaveCount(0);
});

const starting = /The server is starting/;
const chatReady = /The chat is ready/;

// The live page and its server are on different sites. While the server starts, the host
// answers with a page of its own that the browser does not let AutoMedic read.
for (const [name, headers] of [
  ["readable", { "Access-Control-Allow-Origin": "*" }],
  ["unreadable", {}],
] as const)
  test(`Sending waits until the server has started (${name} answers)`, async ({
    page,
  }, info) => {
    let asleep = true;
    const sent: string[] = [];
    page.on("request", (r) => {
      if (r.url().includes("/v1/")) sent.push(r.url());
    });
    await page.route("**/health", (route) =>
      asleep
        ? route.fulfill({
            status: 503,
            contentType: "text/html",
            headers,
            body: "Starting",
          })
        : route.continue(),
    );
    await page.goto("./");
    const input = page.getByRole("textbox", { name: "Message" });
    const button = page.getByRole("button", { name: "Send message" });
    await expect(page.getByText(starting)).toBeVisible();
    // The driver can write, but nothing leaves the box and nothing says "Thinking".
    await input.fill(cases[1].turns[0]);
    await input.press("Enter");
    await expect(button).toBeDisabled();
    await page.waitForTimeout(5000);
    await expect(page.getByText(starting)).toBeVisible();
    await expect(page.getByText("Thinking…")).toHaveCount(0);
    await expect(input).toHaveValue(cases[1].turns[0]);
    expect(sent).toEqual([]);
    await page.screenshot({
      path: "review/starting-" + info.project.name + ".png",
    });
    // Danger can't wait for the server.
    await input.fill(cases[3].turns[0]);
    await expect(page.getByText(/Avoid further driving/)).toBeVisible();
    await input.fill(cases[1].turns[0]);
    asleep = false;
    await expect(page.getByText(chatReady)).toBeVisible({ timeout: 15000 });
    await page.screenshot({
      path: "review/started-" + info.project.name + ".png",
    });
    await button.click();
    await expect(page.getByText(/What engine size/)).toBeVisible();
    await expect(page.getByText(chatReady)).toHaveCount(0, { timeout: 10000 });
  });

test("Check the server again when the driver comes back to an old tab", async ({
  page,
}) => {
  await page.clock.install();
  let asleep = false;
  await page.route("**/health", (route) =>
    asleep ? route.fulfill({ status: 503, body: "" }) : route.continue(),
  );
  await page.goto("./");
  const input = page.getByRole("textbox", { name: "Message" });
  await input.fill(cases[1].turns[0]);
  await input.press("Enter");
  await expect(page.getByText(/What engine size/)).toBeVisible();
  asleep = true;
  await page.clock.fastForward("20:00");
  await page.evaluate(() => window.dispatchEvent(new Event("focus")));
  await expect(page.getByText(starting)).toBeVisible();
  asleep = false;
  await expect(page.getByText(chatReady)).toBeVisible({ timeout: 15000 });
  await input.fill(cases[1].turns[1]);
  await input.press("Enter");
  await expect(page.getByRole("link", { name: /20-FL-001H/ })).toBeVisible();
});

test("Offer another try when the server does not start", async ({ page }) => {
  await page.clock.install();
  let asleep = true;
  await page.route("**/health", (route) =>
    asleep ? route.fulfill({ status: 503, body: "" }) : route.continue(),
  );
  await page.goto("./");
  await expect(page.getByText(starting)).toBeVisible();
  // The driver sees how long it usually takes. The countdown never sticks at zero.
  const timer = page.getByRole("timer");
  const left = async () => Number((await timer.innerText()).match(/\d+/)?.[0]);
  const first = await left();
  expect(first).toBeGreaterThan(30);
  await page.clock.fastForward("00:20");
  await expect.poll(left).toBeLessThanOrEqual(first - 20);
  await page.clock.fastForward("01:20");
  await expect(timer).toContainText("longer than usual");
  await page.clock.fastForward("04:00");
  const again = page.getByRole("button", { name: "Try again" });
  await expect(again).toBeVisible({ timeout: 15000 });
  asleep = false;
  await again.click();
  await expect(again).toHaveCount(0);
  await page.getByRole("textbox", { name: "Message" }).fill("Hello");
  await expect(
    page.getByRole("button", { name: "Send message" }),
  ).toBeEnabled();
});

test("Recover when a readiness request stalls", async ({ page }) => {
  let calls = 0;
  await page.route("**/health", async (route) => {
    // Never answer the first request.
    if (++calls > 1) await route.continue();
  });
  await page.goto("./");
  const input = page.getByRole("textbox", { name: "Message" });
  await input.fill(cases[1].turns[0]);
  await expect(page.getByText(starting)).toBeVisible();
  await expect(page.getByText(chatReady)).toBeVisible({ timeout: 20000 });
  await input.press("Enter");
  await expect(page.getByText(/What engine size/)).toBeVisible();
});

test("Chat when an extension blocks the readiness check", async ({ page }) => {
  await page.route("**/health", (route) => route.abort("blockedbyclient"));
  await page.goto("./");
  const input = page.getByRole("textbox", { name: "Message" });
  await input.fill(cases[1].turns[0]);
  await input.press("Enter");
  await expect(page.getByText(/What engine size/)).toBeVisible({
    timeout: 10000,
  });
  await input.fill(cases[1].turns[1]);
  await input.press("Enter");
  await expect(page.getByRole("link", { name: /20-FL-001H/ })).toBeVisible();
  await page.getByRole("button", { name: "Reset chat" }).click();
  await expect(page.getByText(/What engine size/)).toHaveCount(0);
});

test("Show a Canadian recall with an external VIN check", async ({ page }) => {
  await page.goto("./");
  const input = page.getByRole("textbox", { name: "Message" });
  await input.fill("Any recalls for my 2017 Hyundai Elantra?");
  await input.press("Enter");
  await expect(
    page.getByRole("link", { name: /Transport Canada recall 2017-055/ }),
  ).toHaveAttribute("href", /rn=2017055$/);
  await expect(
    page.getByText(/model and year match only/).first(),
  ).toBeVisible();
  await expect(page.getByText(/Open Government Licence/)).toBeVisible();
  await expect(
    page.getByRole("link", { name: /Check your VIN/ }),
  ).toHaveAttribute(
    "href",
    "https://www.hyundaicanada.com/en/owners-section/recalls",
  );
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBe(true);
  await page.screenshot({
    path: "review/recall-" + test.info().project.name + ".png",
    fullPage: true,
  });
});

test("Show recalls for another make and ask when the make is unclear", async ({
  page,
}) => {
  await page.goto("./");
  const input = page.getByRole("textbox", { name: "Message" });
  await input.fill("Any recalls for my 2022 Ford F-150?");
  await input.press("Enter");
  await expect(
    page.getByText(/2022 Ford F-150 · model and year/).first(),
  ).toBeVisible();
  await expect(
    page.getByRole("link", { name: /Check your VIN/ }).first(),
  ).toHaveAttribute("href", "https://www.ford.ca/support/recalls/");
  await page.getByRole("button", { name: "Reset chat" }).click();
  await input.fill("Any recalls for my Grand Caravan?");
  await input.press("Enter");
  await expect(page.getByText(/Chrysler or Dodge/)).toBeVisible();
});

test("Give general help for an everyday problem", async ({ page }) => {
  await page.goto("./");
  const input = page.getByRole("textbox", { name: "Message" });
  await input.fill("My AC blows warm air");
  await input.press("Enter");
  await expect(page.getByText("Air conditioning not cooling")).toBeVisible();
  await expect(page.getByText(/not a diagnosis/)).toBeVisible();
  await input.fill("2022 Ford Maverick, any recalls?");
  await input.press("Enter");
  await expect(
    page.getByRole("link", { name: /Transport Canada recall/ }),
  ).toHaveCount(30);
  await expect(page.getByRole("link", { name: /Check your VIN/ })).toHaveCount(
    1,
  );
  await page.getByText("What the recall says").first().click();
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBe(true);
  await page.screenshot({
    path: "review/help-" + test.info().project.name + ".png",
  });
});

test("Name the model only in the details", async ({ page }) => {
  await page.route("**/v1/chat", async (route) => {
    const { turnId } = route.request().postDataJSON();
    await route.fulfill({
      json: {
        turnId,
        traceId: crypto.randomUUID(),
        status: "completed",
        urgency: "unknown",
        model: "gpt-oss-120b",
        blocks: [
          { type: "text", text: "It could be low refrigerant." },
          { type: "question", text: "When does it happen?" },
        ],
      },
      headers: { "Access-Control-Allow-Origin": "*" },
    });
  });
  await page.goto("./");
  const input = page.getByRole("textbox", { name: "Message" });
  await input.fill("My AC blows warm air");
  await input.press("Enter");
  await expect(page.getByText("When does it happen?")).toBeVisible();
  await expect(page.getByText(/gpt-oss-120b/)).toHaveCount(0);
  await expect(page.getByText(/written by AI through Groq/)).toBeVisible();
});

test("Drop a half-written reply when the stream breaks", async ({ page }) => {
  const text = "Low refrigerant is a common cause of warm air from the vents.";
  await page.route("**/v1/chat", (route) =>
    route.fulfill({
      status: 200,
      contentType: "text/event-stream",
      headers: { "Access-Control-Allow-Origin": "*" },
      body: `event: draft\ndata: ${JSON.stringify({ text })}\n\n`,
    }),
  );
  await page.goto("./");
  const input = page.getByRole("textbox", { name: "Message" });
  await input.fill("My AC blows warm air");
  await input.press("Enter");
  await expect(page.getByRole("status")).toContainText(
    "Connection interrupted",
  );
  await expect(page.getByText(text)).toHaveCount(0);
  await expect(input).toHaveValue("My AC blows warm air");
});

test("Show the reply while it is still being written", async ({ page }) => {
  // The page's own fetch is replaced, so the test controls when each part arrives.
  await page.addInitScript(() => {
    const real = window.fetch;
    window.fetch = async (input, init) => {
      if (!String(input).endsWith("/v1/chat")) return real(input, init);
      const turnId = JSON.parse(String(init?.body)).turnId;
      const encode = (event: string, data: object) =>
        new TextEncoder().encode(
          `event: ${event}\ndata: ${JSON.stringify(data)}\n\n`,
        );
      const body = new ReadableStream({
        start(controller) {
          controller.enqueue(encode("draft", { text: "First sentence." }));
          Object.assign(window, {
            finish: () => {
              const text = "First sentence. Second sentence.";
              controller.enqueue(
                encode("answer", {
                  turnId,
                  traceId: turnId,
                  status: "completed",
                  urgency: "unknown",
                  model: "gpt-oss-120b",
                  blocks: [{ type: "text", text }],
                }),
              );
              controller.close();
            },
          });
        },
      });
      return new Response(body, {
        headers: { "Content-Type": "text/event-stream" },
      });
    };
  });
  await page.goto("./");
  const input = page.getByRole("textbox", { name: "Message" });
  await input.fill("My AC blows warm air");
  await input.press("Enter");
  await expect(
    page.getByText("First sentence.", { exact: true }),
  ).toBeVisible();
  await expect(page.locator('section[aria-busy="true"]')).toHaveCount(1);
  await page.evaluate(() => (window as unknown as { finish(): void }).finish());
  await expect(
    page.getByText("First sentence. Second sentence."),
  ).toBeVisible();
  await expect(page.locator('section[aria-busy="true"]')).toHaveCount(0);
  await expect(page.getByText("First sentence.", { exact: true })).toHaveCount(
    0,
  );
});

for (const motion of ["no-preference", "reduce"] as const)
  test(`Type a finished reply word by word, motion ${motion}`, async ({
    page,
  }) => {
    await page.emulateMedia({ reducedMotion: motion });
    const text = Array.from({ length: 40 }, (_, i) => `word${i}`).join(" ");
    await page.route("**/v1/chat", (route) => {
      const turnId = route.request().postDataJSON().turnId;
      return route.fulfill({
        contentType: "text/event-stream",
        headers: { "Access-Control-Allow-Origin": "*" },
        body: `event: answer\ndata: ${JSON.stringify({
          turnId,
          traceId: turnId,
          status: "completed",
          urgency: "unknown",
          model: "gpt-oss-120b",
          blocks: [{ type: "text", text }],
        })}\n\n`,
      });
    });
    await page.goto("./");
    await page.evaluate(() => {
      const seen = new Set<string>();
      Object.assign(window, { seen });
      new MutationObserver(() => {
        const text = document.querySelector("article section p")?.textContent;
        if (text) seen.add(text);
      }).observe(document.body, {
        childList: true,
        subtree: true,
        characterData: true,
      });
    });
    const input = page.getByRole("textbox", { name: "Message" });
    await input.fill("My AC blows warm air");
    await input.press("Enter");
    await expect(page.getByText(text)).toBeVisible();
    const steps = await page.evaluate(
      () => (window as unknown as { seen: Set<string> }).seen.size,
    );
    if (motion === "reduce") expect(steps).toBe(1);
    else expect(steps).toBeGreaterThan(20);
  });

test("The page stays where the driver is reading while a reply arrives", async ({
  page,
}) => {
  const text = Array.from({ length: 60 }, (_, i) => `word${i}`).join(" ");
  const { assembly, name, text: about } = registry.thermostat;
  await page.route("**/v1/chat", (route) => {
    const turnId = route.request().postDataJSON().turnId;
    return route.fulfill({
      headers: { "Access-Control-Allow-Origin": "*" },
      json: {
        turnId,
        traceId: turnId,
        status: "completed",
        urgency: "unknown",
        blocks: [
          { type: "text", text },
          {
            type: "scene",
            scene: {
              assembly,
              focus: "thermostat",
              name,
              text: about,
              highlight: [],
              illustrative: true,
            },
          },
          { type: "question", text: "When does it happen?" },
        ],
      },
    });
  });
  test.setTimeout(90_000);
  await page.emulateMedia({ reducedMotion: "no-preference" });
  await page.goto("./");
  const input = page.getByRole("textbox", { name: "Message" });
  for (const turn of [1, 2]) {
    await input.fill(`Question ${turn}`);
    await input.press("Enter");
    const reply = page.locator("article").last();
    // A slow test machine may still be drawing the earlier view.
    await expect(reply.getByText(/word5 /)).toBeVisible({ timeout: 30_000 });
    // Let the question finish moving to the top. Nothing may move after that.
    let at = -1;
    await expect
      .poll(
        async () => {
          const before = at;
          at = await page.evaluate(() => scrollY);
          return at === before;
        },
        { intervals: [400] },
      )
      .toBe(true);
    await expect(reply.getByText("When does it happen?")).toBeAttached();
    await expect(reply.locator("canvas")).toBeAttached({ timeout: 30_000 });
    await page.waitForTimeout(500);
    expect(await page.evaluate(() => scrollY)).toBe(at);
    await expect(reply.getByText(`Question ${turn}`)).toBeInViewport();
  }
});

test("Dark by default, and a switch to light is remembered", async ({
  page,
}) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  const shade = () =>
    page.evaluate(() => getComputedStyle(document.body).backgroundColor);
  await page.goto("./");
  expect(await shade()).toBe("rgb(33, 33, 33)");
  await page.getByRole("button", { name: "Switch to light mode" }).click();
  expect(await shade()).toBe("rgb(255, 255, 255)");
  await page.reload();
  expect(await shade()).toBe("rgb(255, 255, 255)");
  await page.getByRole("button", { name: "Switch to dark mode" }).click();
  expect(await shade()).toBe("rgb(33, 33, 33)");
  expect(errors).toEqual([]);
});

test("An emergency shows the warning, then the explanation and the view", async ({
  page,
}) => {
  const { assembly, name, text } = registry.brake_pedal;
  await page.route("**/v1/chat", (route) => {
    const turnId = route.request().postDataJSON().turnId;
    return route.fulfill({
      headers: { "Access-Control-Allow-Origin": "*" },
      json: {
        turnId,
        traceId: turnId,
        status: "completed",
        urgency: "urgent",
        blocks: [
          { type: "text", text: "Avoid further driving." },
          { type: "text", text: "Fluid is probably leaking out." },
          {
            type: "scene",
            scene: {
              assembly,
              focus: "brake_pedal",
              name,
              text,
              highlight: ["brake_line"],
              illustrative: true,
            },
          },
        ],
      },
    });
  });
  await page.goto("./");
  const input = page.getByRole("textbox", { name: "Message" });
  await input.fill("now when i press the break it goes all the way down!");
  // The model judges the message, so typing alone warns about nothing.
  await expect(page.getByText("Avoid further driving")).toHaveCount(0);
  await input.press("Enter");
  await expect(page.locator(".urgent")).toContainText("Immediate safety");
  await expect(page.locator(".urgent")).toContainText("Avoid further driving");
  await expect(page.locator(".urgent")).not.toContainText("leaking");
  await expect(page.getByText("Fluid is probably leaking out.")).toBeVisible();
  await expect(page.locator(".urgent .scene")).toHaveCount(0);
  await expect(page.locator(".scene canvas")).toBeVisible({ timeout: 30_000 });
});

test("Prices come in a table marked as a demo, with real store links", async ({
  page,
}, info) => {
  await page.goto("./");
  await page.getByRole("button", { name: /How much are brake pads/ }).click();
  await page.getByRole("textbox", { name: "Message" }).press("Enter");
  const card = page.getByRole("region", { name: "Part prices" });
  await expect(card.getByText("Demo prices, not real offers")).toBeVisible();
  const rows = card.getByRole("table").getByRole("row");
  await expect(rows.first()).toContainText("Price (CAD)");
  const prices = await rows.getByRole("cell").filter({ hasText: "$" }).all();
  expect(prices.length).toBeGreaterThan(2);
  const money = await card
    .locator("tbody td:nth-child(3)")
    .evaluateAll((cells) => cells.map((c) => Number(c.textContent!.slice(1))));
  expect(money).toEqual([...money].sort((a, b) => a - b));
  await expect(card.getByText("Unknown").first()).toBeVisible();
  for (const [name, url] of [
    [
      "RockAuto",
      /^https:\/\/www\.rockauto\.com\/en\/catalog\/hyundai,2017,elantra$/,
    ],
    ["PartSource", /^https:\/\/www\.partsource\.ca\/search\?q=2017/],
    ["Amazon.ca", /^https:\/\/www\.amazon\.ca\/s\?k=2017/],
  ] as const) {
    const link = card.getByRole("link", { name });
    await expect(link).toHaveAttribute("href", url);
    await expect(link).toHaveAttribute("rel", "noreferrer");
  }
  // It unrolls from top to bottom, unless the driver prefers less motion.
  const motion = () => card.evaluate((e) => getComputedStyle(e).animationName);
  expect(await motion()).toBe("unroll");
  await page.emulateMedia({ reducedMotion: "reduce" });
  expect(await motion()).toBe("none");
  // The table fits a phone without scrolling sideways.
  expect(
    await card.evaluate(
      (e) =>
        e.scrollWidth <= e.clientWidth &&
        document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBe(true);
  await card.scrollIntoViewIfNeeded();
  await page.screenshot({ path: `review/prices-${info.project.name}.png` });
});

test("Repair shops are listed only after the driver names a city", async ({
  page,
}, info) => {
  await page.goto("./");
  const input = page.getByRole("textbox", { name: "Message" });
  await input.fill("Can you find me a good mechanic?");
  await input.press("Enter");
  await expect(page.getByText("Which city are you in?")).toBeVisible();
  const card = page.getByRole("region", { name: "Repair shops" });
  await expect(card).toHaveCount(0);
  await input.fill("Toronto");
  await input.press("Enter");
  await expect(card.getByText("Not rated or checked by us")).toBeVisible();
  await expect(card.locator("tbody tr")).toHaveCount(6);
  for (const link of await card.locator('a[href^="tel:"]').all())
    await expect(link).toHaveAttribute("href", /^tel:\+1\d{10}$/);
  await expect(
    card.getByRole("link", { name: "© OpenStreetMap contributors" }),
  ).toHaveAttribute("href", "https://www.openstreetmap.org/copyright");
  await expect(
    card.getByRole("link", { name: "Search the map" }),
  ).toHaveAttribute("href", /google\.com\/maps\/search\/\?api=1&query=car/);
  // The table fits a phone without scrolling sideways.
  expect(
    await card.evaluate(
      (e) =>
        e.scrollWidth <= e.clientWidth &&
        document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBe(true);
  await page.waitForTimeout(1300);
  await page.screenshot({ path: `review/shops-${info.project.name}.png` });
});

test("The browser tab shows the AutoMedic logo", async ({ page }) => {
  await page.goto("./");
  const icons = page.locator('link[rel*="icon"]');
  await expect(icons).toHaveCount(3);
  for (const icon of await icons.all()) {
    const url = await icon.evaluate((l) => (l as HTMLLinkElement).href);
    const reply = await page.request.get(url);
    expect(reply.headers()["content-type"]).toMatch(/^image\//);
  }
});

// Mississauga, a village far from every listed city, and a driver who says no.
for (const [name, where, expected] of [
  ["allowed", { latitude: 43.60123, longitude: -79.65087 }, "Mississauga"],
  ["far away", { latitude: 55.1, longitude: -105.3 }, "outside our cities"],
  ["blocked", undefined, "Please type your city"],
] as const)
  test(`The driver's location finds the city: ${name}`, async ({
    page,
    context,
  }) => {
    const sent: string[] = [];
    page.on("request", (r) => sent.push(r.url() + (r.postData() ?? "")));
    if (where) {
      await context.grantPermissions(["geolocation"]);
      await context.setGeolocation(where);
    }
    await page.goto("./");
    const input = page.getByRole("textbox", { name: "Message" });
    await input.fill("Can you find me a mechanic?");
    await input.press("Enter");
    const card = page.getByRole("region", { name: "Repair shops" });
    if (name === "allowed") {
      // Nothing to type: the city is sent for the driver, in plain sight.
      await expect(page.getByText(`I’m in ${expected}`)).toBeVisible();
      await expect(card).toContainText("Repair shops near you");
      await expect(card).toContainText("From you");
      const km = await card
        .locator("tbody td:last-child")
        .evaluateAll((cells) => cells.map((c) => parseFloat(c.textContent!)));
      expect(km.length).toBeGreaterThan(0);
      expect(km).toEqual([...km].sort((a, b) => a - b));
    } else {
      await expect(page.getByText(expected)).toBeVisible();
      await input.fill("Toronto");
      await input.press("Enter");
      await expect(card).toContainText("Toronto");
    }
    await expect(page.getByRole("button", { name: /my location/ })).toHaveCount(
      0,
    );
    // Only our own chat gets the position, rounded, and only if there is a city to use.
    const told = sent.filter((text) => /43\.6|79\.65|55\.1/.test(text));
    expect(told).toHaveLength(name === "allowed" ? 1 : 0);
    for (const text of told) {
      expect(new URL(text.split("{")[0]).pathname).toBe("/v1/chat");
      expect(text).toContain('"near":{"lat":43.601,"lon":-79.651}');
    }
  });

test("A practice booking needs a review and a click, and can be cancelled", async ({
  page,
}, info) => {
  const sent: string[] = [];
  page.on("request", (r) => sent.push(r.url()));
  await page.goto("./");
  const input = page.getByRole("textbox", { name: "Message" });
  await input.fill("I want to book an appointment");
  await input.press("Enter");
  const card = page.getByRole("region", { name: "Practice booking" });
  await expect(page.getByText("Which city are you in?")).toBeVisible();
  await expect(card).toHaveCount(0);
  await input.fill("Toronto");
  await input.press("Enter");
  await expect(card.getByText("not a real appointment")).toBeVisible();
  // Each project uses its own shop, so they never want the same time.
  await card
    .getByRole("button", { name: /\d km$/ })
    .nth(info.project.name === "mobile" ? 1 : 0)
    .click();
  await card.locator(".days button").nth(2).click();
  await expect(
    card.getByRole("button", { name: "Choose a time" }),
  ).toBeDisabled();
  const slot = card.locator(".times button").first();
  const time = (await slot.textContent())!;
  const day = await card.locator('.days [aria-pressed="true"]').textContent();
  await slot.click();
  await expect(
    card.getByRole("button", { name: "Choose a service" }),
  ).toBeDisabled();
  await card.getByLabel("Service").selectOption("Brake problem");
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBe(true);
  await page.waitForTimeout(1300);
  await card.screenshot({ path: `review/booking-${info.project.name}.png` });
  await card.getByRole("button", { name: "Book", exact: true }).click();
  await expect(card.getByRole("heading")).toHaveText(
    "Check your practice booking",
  );
  await expect(card).toContainText("Brake problem");
  expect(sent.some((s) => s.includes("/confirm"))).toBe(false);
  await card.screenshot({
    path: `review/booking-review-${info.project.name}.png`,
  });
  await card.getByRole("button", { name: "Confirm practice booking" }).click();
  await expect(card.getByRole("heading")).toHaveText(
    "✓ Practice booking confirmed",
  );
  await expect(card).toContainText("please do not go there");
  await card.screenshot({
    path: `review/booking-done-${info.project.name}.png`,
  });

  await card.getByRole("button", { name: "See other times" }).click();
  await expect(card.getByText("Your practice bookings")).toBeVisible();
  const same = card
    .locator(".times button")
    .filter({ hasText: new RegExp(`^${time}$`) });
  await expect(card.locator('.days [aria-pressed="true"]')).toHaveText(day!);
  await expect(same).toHaveCount(0);
  await card.getByRole("button", { name: "Cancel booking" }).click();
  await expect(card.getByRole("heading")).toHaveText(
    "Cancel this practice booking?",
  );
  await card.getByRole("button", { name: "Yes, cancel it" }).click();
  await expect(card.getByRole("heading")).toHaveText(
    "Practice booking cancelled",
  );
  await card.getByRole("button", { name: "See other times" }).click();
  await expect(same).toHaveCount(1);
});

test("The demo notice stays in sight above a long chat", async ({
  page,
}, info) => {
  await page.goto("./");
  const notice = page.getByRole("note").filter({ hasText: "Demo website" });
  await expect(notice).toBeVisible();
  await page.screenshot({ path: `review/notice-${info.project.name}.png` });
  const input = page.getByRole("textbox", { name: "Message" });
  for (const text of ["Hello", "Find me a mechanic in Toronto"]) {
    await input.fill(text);
    await input.press("Enter");
    await expect(
      page.locator("article").last().locator("> section"),
    ).toBeVisible();
  }
  await page.waitForTimeout(800);
  await expect(notice).toBeInViewport({ ratio: 1 });
  // The text fits, and the newest question is not hidden behind the top of the page.
  expect(await notice.evaluate((n) => n.scrollHeight <= n.clientHeight)).toBe(
    true,
  );
  const top = await page.locator(".driver").last().boundingBox();
  const bar = await page.locator("header").boundingBox();
  expect(top!.y).toBeGreaterThanOrEqual(bar!.y + bar!.height - 1);
  await page.screenshot({
    path: `review/notice-chat-${info.project.name}.png`,
  });
});
