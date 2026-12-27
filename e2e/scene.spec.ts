import registry from "../visualization/component-registry.json" with { type: "json" };
import { test, expect as baseExpect, type Page } from "@playwright/test";

async function send(page: Page, text: string) {
  await page.getByRole("textbox", { name: "Message" }).fill(text);
  await page.getByRole("button", { name: /Send/ }).click();
}
// Test machines draw 3D without a graphics card, which is slow.
test.describe.configure({ timeout: 120_000 });
const expect = baseExpect.configure({ timeout: 30_000 });
const canvases = (page: Page) => page.locator(".scene canvas");
const canvas = (page: Page) => canvases(page).last();
const read = (page: Page) =>
  canvas(page).evaluate((c) => ({ ...(c as HTMLCanvasElement).dataset }));

test("Brake view: the wheel and disc turn together while the caliper stays", async ({
  page,
}) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("console", (m) => m.type() === "error" && errors.push(m.text()));
  await page.goto("./");
  await send(page, "Where is the caliper?");
  await expect(canvas(page)).toBeVisible();
  // It starts at the wheel, then travels in and shows the brake working.
  await expect(canvas(page)).toHaveAttribute("data-braking", "1.00");
  const near = await read(page);
  expect(Number(near.distance)).toBeLessThan(0.6);
  await expect(canvas(page)).toHaveAttribute("data-braking", "0.00");
  const [a, b] = [
    await read(page),
    (await page.waitForTimeout(400), await read(page)),
  ];
  expect(a.wheel).toBe(a.rotor);
  expect(b.wheel).toBe(b.rotor);
  expect(b.wheel).not.toBe(a.wheel);
  expect(b.caliper).toBe(a.caliper);

  await page.getByRole("button", { name: "Pause", exact: true }).click();
  await page.waitForTimeout(150);
  const still = await read(page);
  await page.waitForTimeout(300);
  expect((await read(page)).wheel).toBe(still.wheel);
  await page.getByRole("button", { name: "Zoom out" }).click();
  await expect
    .poll(async () => Number((await read(page)).distance))
    .toBeGreaterThan(Number(still.distance));
  await page.getByRole("button", { name: "Brake pads" }).click();
  await expect(page.locator(".scene")).toHaveAttribute("data-part", "pads");
  await expect(page.getByText(/^The pads, shown in yellow/)).toBeVisible();
  // The caliper turns see-through so the pads can be seen.
  await expect(canvas(page)).toHaveAttribute("data-ghost", "1.00");
  await expect(page.getByText(/Your car may look different/)).toBeVisible();
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBe(true);
  expect(errors).toEqual([]);
});

test("Ignition view lifts the coil, and the earlier view stays open", async ({
  page,
}) => {
  await page.goto("./");
  await send(page, "Where is the caliper?");
  await expect(canvas(page)).toBeVisible();
  await send(page, "Show me where the spark plug is.");
  await expect(canvas(page)).toHaveAttribute("data-lifted", "2.00");
  await expect(canvas(page)).toBeInViewport({ ratio: 0.95 });
  await expect(canvases(page)).toHaveCount(2);
  const brakes = page.locator('[data-assembly="brakes"]');
  await brakes.scrollIntoViewIfNeeded();
  await expect(brakes.locator("canvas")).toBeVisible();
  await expect(brakes.getByRole("button", { name: "Pause" })).toBeEnabled();
  await expect(canvases(page)).toHaveCount(2);
  await page.getByText("How this was answered").last().click();
  await expect(
    page.getByText("Visualization agent (A2A)").last(),
  ).toBeVisible();
  await page.getByRole("button", { name: "Reset chat" }).click();
  await expect(canvases(page)).toHaveCount(0);
});

test("Reduced motion starts still, at the part", async ({ page }, info) => {
  // Only layout needs testing at both sizes.
  test.skip(info.project.name === "mobile", "Not about layout");
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("./");
  await send(page, "Where is the caliper?");
  await expect(page.getByRole("button", { name: "Play" })).toBeVisible();
  await expect(page.locator(".scene")).toHaveAttribute("data-part", "caliper");
  expect((await read(page)).wheel).toBe("0.000");
});

test("Without 3D support the description is still there", async ({
  page,
}, info) => {
  test.skip(info.project.name === "mobile", "Not about layout");
  await page.addInitScript(() => {
    HTMLCanvasElement.prototype.getContext = () => null;
  });
  await page.goto("./");
  await send(page, "Where is the caliper?");
  await expect(page.getByText(/3D is not available/)).toBeVisible();
  await expect(page.getByText(/caliper stays in place/).first()).toBeVisible();
});

// Two chats, because one with every assembly takes too long on a slow machine.
const assemblies = [...new Set(Object.values(registry).map((p) => p.assembly))];
for (const [half, group] of [
  ["first", assemblies.slice(0, 6)],
  ["second", assemblies.slice(6)],
] as const)
  test(`Each assembly opens, moves and shows its parts, ${half} half`, async ({
    page,
  }, info) => {
    test.skip(info.project.name === "mobile", "Not about layout");
    test.setTimeout(300_000);
    // A small window, because drawing without a graphics card is slow.
    await page.setViewportSize({ width: 480, height: 560 });
    const errors: string[] = [];
    page.on("pageerror", (e) => errors.push(e.message));
    page.on("console", (m) => m.type() === "error" && errors.push(m.text()));
    await page.goto("./");
    const parts = Object.entries(registry);
    for (const assembly of group) {
      const own = parts.filter(([, p]) => p.assembly === assembly);
      await send(page, `Where is the ${own[0][0].replace("_", " ")}?`);
      const view = page.locator(`[data-assembly="${assembly}"]`).last();
      await expect(view.locator("canvas")).toBeVisible();
      for (const [part, { name, text }] of own) {
        await view.getByRole("button", { name, exact: true }).click();
        await expect(view).toHaveAttribute("data-part", part);
        await expect(view.getByText(text)).toBeVisible();
      }
      if (assembly === "ignition") continue;
      const before = (await read(page)).phase;
      await expect
        .poll(async () => (await read(page)).phase, { timeout: 30_000 })
        .not.toBe(before);
    }
    // Only a few run at once. The first one wakes again when it is scrolled to.
    expect(await canvases(page).count()).toBeLessThanOrEqual(4);
    const oldest = page.locator(".scene").first();
    await expect(oldest.locator("canvas")).toHaveCount(0);
    await expect(oldest.locator("img")).toHaveCount(1);
    await oldest.scrollIntoViewIfNeeded();
    await expect(oldest.locator("canvas")).toBeVisible();
    await expect.poll(() => canvases(page).count()).toBeLessThanOrEqual(4);
    expect(errors).toEqual([]);
  });

test("A view keeps moving when a slow page reports leaving and coming back at once", async ({
  page,
}) => {
  // Browsers deliver both changes in one call, oldest first.
  await page.addInitScript(() => {
    const Real = window.IntersectionObserver;
    window.IntersectionObserver = class extends Real {
      constructor(
        tell: IntersectionObserverCallback,
        options?: IntersectionObserverInit,
      ) {
        super((entries, me) => {
          const now = entries.at(-1)!;
          const left = Object.create(now, {
            isIntersecting: { value: !now.isIntersecting },
          });
          tell([left, now], me);
        }, options);
      }
    };
  });
  await page.goto("./");
  await send(page, "Where is the caliper?");
  await expect(canvas(page)).toBeVisible();
  await expect
    .poll(async () => Number((await read(page)).phase))
    .toBeGreaterThan(1);
});
