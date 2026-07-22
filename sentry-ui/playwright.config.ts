import { defineConfig, devices } from "@playwright/test";

/**
 * Plan #5 integration gate. Boots a faithful stub scan-service AND `next dev` pointed at
 * it (SERVICE_URL), then drives the real UI. Deterministic and infra-free — the real
 * end-to-end (Joern) is proven by the manual browser-verify drive, not this gate.
 */
const NEXT_PORT = Number(process.env.NEXT_PORT ?? 3100);
const STUB_PORT = Number(process.env.STUB_PORT ?? 8811);

// Use the installed Google Chrome (channel) when PW_CHROME_CHANNEL=chrome, so the gate
// runs without downloading the bundled Chromium in restricted environments.
const channel = process.env.PW_CHROME_CHANNEL || undefined;

export default defineConfig({
  testDir: "./e2e",
  testMatch: "**/*.spec.ts",
  timeout: 60_000,
  fullyParallel: false,
  workers: 1,
  reporter: [["list"]],
  use: {
    // Match Next dev's own origin (localhost); loading from 127.0.0.1 makes Next dev
    // block the /_next/* client chunks as cross-origin, so the page never hydrates.
    baseURL: `http://localhost:${NEXT_PORT}`,
    trace: "retain-on-failure",
  },
  projects: [
    {
      name: "chromium",
      use: { ...devices["Desktop Chrome"], ...(channel ? { channel } : {}) },
    },
  ],
  webServer: [
    {
      command: "node e2e/stub-service.mjs",
      env: { STUB_PORT: String(STUB_PORT) },
      url: `http://127.0.0.1:${STUB_PORT}/health`,
      reuseExistingServer: !process.env.CI,
      stdout: "pipe",
      stderr: "pipe",
    },
    {
      command: `next dev -p ${NEXT_PORT}`,
      env: { SERVICE_URL: `http://127.0.0.1:${STUB_PORT}` },
      url: `http://localhost:${NEXT_PORT}`,
      reuseExistingServer: !process.env.CI,
      timeout: 120_000,
      stdout: "pipe",
      stderr: "pipe",
    },
  ],
});
