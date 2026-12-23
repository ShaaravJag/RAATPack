import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: "tests",
  reporter: "list",
  timeout: 30_000,
  workers: 4,
  use: {
    channel: "chrome",            // the Chrome already on the computer; nothing else is downloaded
    actionTimeout: 5_000,         // a click that cannot happen fails quickly
    viewport: { width: 1360, height: 860 },
    screenshot: "only-on-failure",
  },
});
