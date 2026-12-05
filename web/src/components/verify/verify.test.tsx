import * as React from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { TooltipProvider } from "@/components/ui/tooltip";
import VerifyReplayPage from "@/app/workspace/verify/page";

vi.mock("next/navigation", () => ({
  usePathname: () => "/workspace/verify",
}));

const SAMPLE_RECEIPT = {
  receipt_schema_version: "1.0",
  engine_version: "0.1.0",
  calculation_hash: "sha256:0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef",
  algorithm_versions: { pricing: "1.0", arsc: "1.0" },
  calculation_payload: {
    canonical_contract: { instrument_id: "FIXTURE-USD-5Y-REG" },
    stage_hashes: { contract_hash: "sha256:aaa", valuation_hash: "sha256:bbb" },
    verification_result: { status: "VERIFIED" },
  },
};

describe("Phase 6 Verification & Replay", () => {
  afterEach(() => {
    vi.restoreAllMocks();
    window.sessionStorage.clear();
  });

  it("auto-loads pending receipt from sessionStorage and runs Verify Digest Only cleanly", async () => {
    const user = userEvent.setup();
    window.sessionStorage.setItem("indenture.pendingReplayReceipt", JSON.stringify(SAMPLE_RECEIPT));

    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL) => {
        if (String(input).endsWith("/api/v1/receipts/verify")) {
          return new Response(
            JSON.stringify({
              verification_mode: "DIGEST_INTEGRITY_ONLY",
              outcome: "VERIFIED",
              receipt_schema_version: "1.0",
              engine_version: "0.1.0",
              version_compatible: true,
              self_hash_matches: true,
              metadata_hash_matches: true,
              trusted_digest: null,
              trusted_digest_matches: null,
              stored_calculation_hash: SAMPLE_RECEIPT.calculation_hash,
              recomputed_payload_hash: SAMPLE_RECEIPT.calculation_hash,
              stage_comparisons: [
                {
                  stage: "contract_hash",
                  expected_hash: "sha256:aaa",
                  replayed_hash: "sha256:aaa",
                  matches: true,
                  detail: "digest_matched",
                },
              ],
              mismatches: [],
              integrity_notice: "Hash verification does not authenticate the issuer.",
              reason: "Digests verified cleanly.",
            })
          );
        }
        return new Response("{}", { status: 404 });
      })
    );

    render(
      <TooltipProvider>
        <VerifyReplayPage />
      </TooltipProvider>
    );

    expect(screen.getByText("LOADED FROM PRICING")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /Verify Digest Only/i }));

    await waitFor(() => {
      expect(screen.getByText("MODE: DIGEST INTEGRITY ONLY")).toBeInTheDocument();
    });
    expect(screen.getByText("VERIFIED")).toBeInTheDocument();
    expect(screen.getByText("contract_hash")).toBeInTheDocument();
  });

  it("surfaces tampered payload mismatches and UNSUPPORTED_VERSION outcomes honestly", async () => {
    const user = userEvent.setup();
    let callCount = 0;

    vi.stubGlobal(
      "fetch",
      vi.fn(async () => {
        callCount += 1;
        if (callCount === 1) {
          return new Response(
            JSON.stringify({
              verification_mode: "FULL_DETERMINISTIC_REPLAY",
              outcome: "MISMATCH",
              receipt_schema_version: "1.0",
              engine_version: "0.1.0",
              version_compatible: true,
              self_hash_matches: false,
              trusted_digest: null,
              trusted_digest_matches: null,
              stored_calculation_hash: "sha256:aaa",
              recomputed_payload_hash: "sha256:bbb",
              replayed_calculation_hash: "sha256:ccc",
              stage_comparisons: [
                {
                  stage: "valuation_hash",
                  expected_hash: "sha256:old",
                  replayed_hash: "sha256:new",
                  matches: false,
                  detail: "mismatch",
                },
              ],
              mismatches: ["Stage digest mismatch for 'valuation_hash'."],
              integrity_notice: "SHA-256 checks payload integrity only.",
              reason: "Replay detected tampered valuation output.",
              replayed_receipt: SAMPLE_RECEIPT,
            })
          );
        }
        return new Response(
          JSON.stringify({
            verification_mode: "DIGEST_INTEGRITY_ONLY",
            outcome: "UNSUPPORTED_VERSION",
            receipt_schema_version: "0.0",
            engine_version: "0.0.1",
            version_compatible: false,
            self_hash_matches: false,
            trusted_digest: null,
            trusted_digest_matches: null,
            stored_calculation_hash: null,
            recomputed_payload_hash: null,
            stage_comparisons: [],
            mismatches: ["Unsupported version metadata."],
            integrity_notice: "Integrity notice.",
            reason: "Unsupported version metadata (schema=0.0, engine=0.0.1).",
          })
        );
      })
    );

    render(
      <TooltipProvider>
        <VerifyReplayPage />
      </TooltipProvider>
    );

    const textarea = screen.getByRole("textbox", { name: /Receipt JSON/i });
    await user.click(textarea);
    await user.paste(JSON.stringify(SAMPLE_RECEIPT));

    await user.click(screen.getByRole("button", { name: /Run Full Deterministic Replay/i }));
    await waitFor(() => {
      expect(screen.getByText("MODE: FULL PIPELINE REPLAY")).toBeInTheDocument();
    });
    expect(screen.getByText(/Detected Mismatches \(1\)/i)).toBeInTheDocument();
    expect(screen.getByText(/Stage digest mismatch for 'valuation_hash'/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Download Replayed Receipt/i })).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /Verify Digest Only/i }));
    await waitFor(() => {
      expect(screen.getByText("UNSUPPORTED_VERSION")).toBeInTheDocument();
    });

    // Editing trusted digest clears stale verification banner cleanly
    await user.type(screen.getByLabelText(/Optional Independent Trusted Digest Anchor/i), "sha256:abc");
    expect(screen.queryByText("UNSUPPORTED_VERSION")).not.toBeInTheDocument();
  });
});
