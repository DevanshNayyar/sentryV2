import { test, expect } from "@playwright/test";

/**
 * Plan #5 gate — the UI↔service integration, BOTH polarities. Drives the REAL UI (real
 * ScanRunner -> real /api/scan proxy -> real /scans/[id] view -> real live narrator),
 * with the scan service replaced by a faithful stub returning the exact thin ScanResult
 * shape. Positive: a real scan renders live findings end-to-end (asserting on fields only
 * a real scan produces — the live scan_id + real evidence). Negative: a no-findings scan
 * renders the honest empty state and fabricates nothing.
 */

test.describe("UI ↔ service integration", () => {
  test("positive: a real scan renders live findings end-to-end", async ({
    page,
  }) => {
    await page.goto("/scans");

    await page.getByLabel("Scan target").fill("https://github.com/acme/vulnerable-app");
    await page.getByRole("button", { name: /run scan/i }).click();

    // Routes to the live view keyed by the scan_id the real scan produced.
    await page.waitForURL(/\/scans\/live0000feedface/, { timeout: 30_000 });

    // A field only a real scan produces: the live scan_id, rendered as the title.
    await expect(
      page.getByText("live0000feedface", { exact: false }).first(),
    ).toBeVisible();

    // The real findings render (from the live ScanResult, not the sample).
    await expect(page.getByTestId("live-finding")).toHaveCount(2);
    await expect(page.getByText("reachable_tainted_sink").first()).toBeVisible();

    // A real evidence value carried only by this live scan.
    await expect(page.getByText("this.jdbc.query", { exact: false })).toBeVisible();

    // Honesty: a findings scan shows no empty state.
    await expect(page.getByTestId("live-empty")).toHaveCount(0);

    // AskChat narrates over THIS live scan (narrate-only): the server action reads the
    // stored live ScanResult and answers from its real fields.
    await page
      .getByLabel("Ask Sentry a question")
      .fill("what did the queries decide on this scan?");
    await page.getByRole("button", { name: /send/i }).click();
    await expect(page.getByText(/the deterministic queries wrote/i)).toBeVisible({
      timeout: 15_000,
    });
  });

  test("negative: a no-findings scan renders the honest empty state", async ({
    page,
  }) => {
    await page.goto("/scans");

    await page
      .getByLabel("Scan target")
      .fill("https://github.com/acme/empty-clean-repo");
    await page.getByRole("button", { name: /run scan/i }).click();

    await page.waitForURL(/\/scans\/live0000cleanbeef/, { timeout: 30_000 });

    // The honest empty state — a clean result is a verdict too.
    await expect(page.getByTestId("live-empty")).toBeVisible();
    await expect(page.getByText(/no findings/i).first()).toBeVisible();

    // Nothing fabricated: no finding rows invented for a scan that produced none.
    await expect(page.getByTestId("live-finding")).toHaveCount(0);
  });
});
