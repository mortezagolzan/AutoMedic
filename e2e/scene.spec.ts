import { test, expect as baseExpect, type Page } from "@playwright/test";

async function send(page: Page, text: string) {
  await page.getByRole("textbox", { name: "Message" }).fill(text);
  await page.getByRole("button", { name: /Send/ }).click();
}
// Test machines draw 3D without a graphics card, which is slow.
test.describe.configure({ timeout: 120_000 });
const expect = baseExpect.configure({ timeout: 30_000 });
const canvas = (page: Page) => page.locator(".scene canvas");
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

test("Ignition view lifts the coil, and only one view runs at a time", async ({
  page,
}) => {
  await page.goto("./");
  await send(page, "Where is the caliper?");
  await expect(canvas(page)).toBeVisible();
  await send(page, "Show me where the spark plug is.");
  await expect(canvas(page)).toHaveAttribute("data-lifted", "2.00");
  await expect(canvas(page)).toBeInViewport({ ratio: 0.95 });
  await expect(canvas(page)).toHaveCount(1);
  await page.getByRole("button", { name: /^Open the 3D view/ }).click();
  await expect(
    page.locator('[data-assembly="front_disc_brake"] canvas'),
  ).toBeVisible();
  await expect(canvas(page)).toHaveCount(1);
  await page.getByText("How this was answered").last().click();
  await expect(
    page.getByText("Visualization agent (A2A)").last(),
  ).toBeVisible();
  await page.getByRole("button", { name: "Reset chat" }).click();
  await expect(canvas(page)).toHaveCount(0);
});

test("Reduced motion starts still, at the part", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("./");
  await send(page, "Where is the caliper?");
  await expect(page.getByRole("button", { name: "Play" })).toBeVisible();
  await expect(page.locator(".scene")).toHaveAttribute("data-part", "caliper");
  expect((await read(page)).wheel).toBe("0.000");
});

test("Without 3D support the description is still there", async ({ page }) => {
  await page.addInitScript(() => {
    HTMLCanvasElement.prototype.getContext = () => null;
  });
  await page.goto("./");
  await send(page, "Where is the caliper?");
  await expect(page.getByText(/3D is not available/)).toBeVisible();
  await expect(page.getByText(/caliper stays in place/).first()).toBeVisible();
});
