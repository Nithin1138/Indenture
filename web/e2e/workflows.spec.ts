import { expect, test } from "@playwright/test";

test.describe("Indenture End-to-End Institutional Workflows", () => {
  test("1-2. Landing page -> theme toggle -> API sample compile -> Overview workspace", async ({
    page,
  }) => {
    const errors: string[] = [];
    page.on("pageerror", (err) => errors.push(err.message));

    await page.goto("/");
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();

    // Verify real backend compilation from Landing preview inspector
    await page.getByRole("button", { name: "Compile via API" }).click();
    await expect(page.getByText(/sha256:/i).first()).toBeVisible();

    // Toggle dark theme and verify persistence into /workspace
    await page.getByRole("button", { name: "Switch to dark theme" }).click();
    await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");

    await page.getByRole("link", { name: "Open Valuation Workspace" }).first().click();
    await expect(page).toHaveURL(/\/workspace$/);
    await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
    await expect(page.getByText("v0.1.0").first()).toBeVisible();
    await expect(page.getByText(/Regular 5Y USD Semi-Annual Bullet Bond/i)).toBeVisible();

    // Toggle cleanly back to light theme
    await page.getByRole("button", { name: "Switch to light theme" }).first().click();
    await expect(page.locator("html")).toHaveAttribute("data-theme", "light");
    expect(errors).toEqual([]);
  });

  test("3-7. Bond validation, error handling, pricing, stale invalidation, download, digest check, and full replay + tamper detection", async ({
    page,
  }) => {
    const errors: string[] = [];
    page.on("pageerror", (err) => errors.push(err.message));

    await page.goto("/workspace/pricing");

    // Step 3: Load sample bond and validate via live Python compiler API
    await page.getByRole("button", { name: "Load Sample Bond" }).click();
    await expect(page.getByLabel("Instrument Identifier")).toHaveValue("FIXTURE-USD-5Y-REG");
    await page.getByRole("button", { name: "Validate Contract via API" }).click();
    await expect(page.getByText("Compiled Canonical Contract: FIXTURE-USD-5Y-REG")).toBeVisible();

    // Step 4: Load sample quote & policy and calculate real Decimal valuation + Risk + ARSC
    await page.getByRole("button", { name: "Load Sample Quote & Policy" }).click();
    await expect(page.getByLabel("Quote Value")).toHaveValue("0.0525");
    await page.getByRole("button", { name: "Calculate Valuation" }).click();

    await expect(page.getByText("Step 5A · Valuation Summary (FIXTURE-USD-5Y-REG)")).toBeVisible();
    await expect(page.getByText("Step 5D · Cash-Flow Explorer")).toBeVisible();
    await expect(page.getByText("ENGINE CONSISTENCY: VERIFIED")).toBeVisible();
    await expect(page.getByText("STABLE").first()).toBeVisible();

    // Phase A1 check: modifying yield invalidates prior valuation and downloadable receipt cleanly
    const quoteInput = page.getByLabel("Quote Value");
    await quoteInput.fill("0.0600");
    await expect(page.getByText("Step 5A · Valuation Summary (FIXTURE-USD-5Y-REG)")).toHaveCount(0);
    await expect(page.getByRole("button", { name: "Download Receipt JSON" })).toHaveCount(0);

    // Verify API error surface cleanly on bad decimal input
    await quoteInput.fill("not-a-decimal");
    await page.getByRole("button", { name: "Calculate Valuation" }).click();
    await expect(page.getByText("Valuation Request Rejected")).toBeVisible();
    await expect(page.getByText("Step 5A · Valuation Summary (FIXTURE-USD-5Y-REG)")).toHaveCount(0);

    // Recalculate cleanly on valid quote before receipt download & replay
    await quoteInput.fill("0.0525");
    await page.getByRole("button", { name: "Calculate Valuation" }).click();
    await expect(page.getByText("Step 5A · Valuation Summary (FIXTURE-USD-5Y-REG)")).toBeVisible();

    // Step 5: Real browser receipt JSON download verification
    const downloadPromise = page.waitForEvent("download");
    await page.getByRole("button", { name: "Download Receipt JSON" }).click();
    const download = await downloadPromise;
    expect(download.suggestedFilename()).toBe("FIXTURE-USD-5Y-REG_receipt.json");

    // Step 6 & 7: Handoff to Verification & Replay -> Digest-only -> Full replay -> Tamper MISMATCH
    await page.getByRole("button", { name: "Verify & Replay Receipt" }).click();
    await expect(page).toHaveURL(/\/workspace\/verify$/);
    await expect(page.getByText("LOADED FROM PRICING")).toBeVisible();

    await page.getByRole("button", { name: "Verify Digest Only" }).click();
    await expect(page.getByText("MODE: DIGEST INTEGRITY ONLY")).toBeVisible();
    await expect(page.getByText("VERIFIED").first()).toBeVisible();

    await page.getByRole("button", { name: "Run Full Deterministic Replay" }).click();
    await expect(page.getByText("MODE: FULL PIPELINE REPLAY")).toBeVisible();
    await expect(page.getByText(/Stage-by-Stage Hash Comparison/i)).toBeVisible();

    // Tamper yield value inside receipt JSON to prove deterministic mismatch blocking
    const receiptTextarea = page.locator("#receipt-json-input");
    const rawReceipt = await receiptTextarea.inputValue();
    await receiptTextarea.fill(rawReceipt.replace('"0.0525"', '"0.0999"'));
    await page.getByRole("button", { name: "Run Full Deterministic Replay" }).click();
    await expect(page.getByText("MISMATCH").first()).toBeVisible();
    expect(errors).toEqual([]);
  });

  test("8-11. Observed demand, order-book demand, batch valuation, research, and live canonical docs", async ({
    page,
  }) => {
    const errors: string[] = [];
    page.on("pageerror", (err) => errors.push(err.message));

    // Step 8 & 9: Demand Mode A & Mode B
    await page.goto("/workspace/demand");
    await page.getByRole("button", { name: "Load Observed Sample" }).click();
    await expect(page.locator("#observed-manifest-json")).toHaveValue(/observations/);
    await page.getByRole("button", { name: "Estimate Observed Elasticity" }).click();
    await expect(page.getByText(/Estimation Output/i)).toBeVisible();

    await page.getByRole("tab", { name: "Mode B: Order-Book-Implied & Auction" }).click();
    await page.getByRole("button", { name: "Build Demand Curve & Clear Auction" }).click();
    await expect(page.getByText(/Stepwise Demand Curve/i).first()).toBeVisible();

    // Step 10: Batch Valuation with INV-11 ordering & item error isolation
    await page.goto("/workspace/batch");
    await page.getByRole("button", { name: "Load Sample Batch" }).click();
    await expect(page.locator("#batch-manifest-json")).toHaveValue(/items/);
    await page.getByRole("button", { name: "Execute Batch" }).click();
    await expect(page.getByText(/Batch Results/i)).toBeVisible();

    // Step 11: Research Lab & Benchmarks + Clickable Canonical Docs
    await page.goto("/workspace/research");
    await expect(page.getByText("Reproducible Experiment Suite Provenance")).toBeVisible();
    await page.getByRole("tab", { name: /5\. Benchmarks & RSS/i }).click();
    await expect(page.getByText(/Performance, Break-Even & Memory Telemetry/i)).toBeVisible();
    await expect(page.getByText(/indenture benchmark --profile/i)).toBeVisible();

    await page.goto("/workspace/docs");
    const scopeLink = page.getByRole("link", { name: /Read Canonical Document/i }).first();
    await scopeLink.click();
    await expect(page).toHaveURL(/\/workspace\/docs\/scope$/);
    await expect(page.getByText(/Canonical Repository Document/i)).toBeVisible();
    expect(errors).toEqual([]);
  });

  test("12. Mobile 375px layout has zero horizontal overflow and keyboard Escape closes nav drawer", async ({
    page,
  }) => {
    await page.setViewportSize({ width: 375, height: 812 });
    const routes = [
      "/",
      "/workspace",
      "/workspace/pricing",
      "/workspace/demand",
      "/workspace/verify",
      "/workspace/batch",
      "/workspace/research",
      "/workspace/docs",
      "/workspace/docs/conventions",
    ];
    for (const route of routes) {
      await page.goto(route);
      const hasOverflow = await page.evaluate(
        () => document.documentElement.scrollWidth > window.innerWidth
      );
      expect(hasOverflow, `Horizontal overflow at ${route}`).toBe(false);
    }

    await page.goto("/workspace");
    const trigger = page.getByRole("button", { name: "Open workspace navigation" });
    await trigger.click();
    const dialog = page.getByRole("dialog", { name: "Workspace navigation menu" });
    await expect(dialog).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(dialog).toBeHidden();
    await expect(trigger).toBeFocused();
  });
});
