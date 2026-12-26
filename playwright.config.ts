import { defineConfig } from "@playwright/test";
const compose = process.env.M1_COMPOSE === "1";
const baseURL = compose
  ? "http://127.0.0.1:8080/AutoMedic/"
  : "http://127.0.0.1:4173/AutoMedic/";
export default defineConfig({
  testDir: "./e2e",
  // The Render job runs the real image at 0.1 CPU.
  ...(process.env.M1_SLOW_CPU === "1"
    ? { timeout: 120_000, expect: { timeout: 30_000 } }
    : {}),
  use: { baseURL },
  reporter: "list",
  webServer: compose
    ? undefined
    : {
        command: ".venv/bin/python -m services.launch --preview",
        url: baseURL,
        env: { TEST_BUDGET_FACTOR: "4" },
      },
  projects: [
    { name: "desktop", use: { viewport: { width: 1440, height: 960 } } },
    {
      name: "mobile",
      use: {
        viewport: { width: 390, height: 844 },
        isMobile: true,
        hasTouch: true,
      },
    },
  ],
});
