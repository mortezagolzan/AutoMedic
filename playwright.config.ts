import { defineConfig } from "@playwright/test";
const baseURL = "http://127.0.0.1:4173/AutoMedic/";
export default defineConfig({
  testDir: "./e2e",
  use: { baseURL },
  reporter: "list",
  webServer: {
    command: ".venv/bin/python -m services.launch --preview",
    url: baseURL,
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
