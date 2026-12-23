import { defineConfig } from "@playwright/test";

const executablePath = process.env.CHROMIUM_EXECUTABLE_PATH || "/usr/bin/chromium";

export default defineConfig({
  testDir: "./tests",
  testMatch: "**/*.e2e.ts",
  timeout: 60_000,
  expect: { timeout: 10_000 },
  workers: 1,
  retries: 0,
  use: {
    baseURL: process.env.E2E_BASE_URL || "http://127.0.0.1:3002",
    headless: true,
    launchOptions: {
      executablePath,
    },
    viewport: { width: 1440, height: 960 },
  },
});
