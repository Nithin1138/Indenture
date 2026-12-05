import { afterEach, describe, expect, it, vi } from "vitest";
import { fetchCapabilities, IndentureApiError, validateTermSheet } from "./api-client";

describe("api-client", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("posts JSON term sheets to /api/v1/termsheets/validate cleanly", async () => {
    const mockFetch = vi.fn().mockResolvedValue(
      new Response(
        JSON.stringify({
          status: "VALID",
          instrument_id: "FIXTURE-USD-5Y-REG",
          convention_fingerprint: "sha256:abc",
          canonical_contract: { instrument_id: "FIXTURE-USD-5Y-REG" },
          provenance: {},
          errors: [],
        }),
        { status: 200, headers: { "Content-Type": "application/json" } }
      )
    );
    vi.stubGlobal("fetch", mockFetch);

    const res = await validateTermSheet({ instrument_id: "FIXTURE-USD-5Y-REG" });
    expect(res.status).toBe("VALID");
    expect(mockFetch).toHaveBeenCalledWith(
      "/api/v1/termsheets/validate",
      expect.objectContaining({
        method: "POST",
        cache: "no-store",
      })
    );
  });

  it("translates structured HTTP 422 errors into IndentureApiError", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({
            status: "ERROR",
            error_category: "VALIDATION_ERROR",
            errors: [
              {
                code: "MISSING_REQUIRED_TERM",
                field_path: "accrual_day_count",
                message: "Day count is required.",
                remediation: "Select an explicit day-count convention.",
              },
            ],
          }),
          { status: 422, headers: { "Content-Type": "application/json" } }
        )
      )
    );

    await expect(fetchCapabilities()).rejects.toBeInstanceOf(IndentureApiError);
  });
});
