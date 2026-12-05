import { describe, expect, it, vi } from "vitest";
import {
  downloadTextFile,
  escapeCsvCell,
  extractJsonTopLevelPropertyRaw,
  formatDecimalForDisplay,
  sanitizeDownloadFilename,
  truncateDigest,
} from "./utils";

describe("formatDecimalForDisplay", () => {
  it("preserves arbitrary-precision backend decimal strings without JS float rounding", () => {
    const exact50 = "101.969346012345678901234567890123456789";
    expect(formatDecimalForDisplay(exact50)).toBe(exact50);
    expect(formatDecimalForDisplay("1000000.25")).toBe("1,000,000.25");
    expect(formatDecimalForDisplay("-0.0050", { maxFractionDigits: 4 })).toBe("-0.0050");
    expect(formatDecimalForDisplay(null)).toBe("—");
  });

  it("truncates long sha256 digests cleanly while preserving short strings", () => {
    const hash = "sha256:0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef";
    expect(truncateDigest(hash)).toContain("sha256:0123456789ab");
    expect(truncateDigest(hash)).toContain("abcdef");
    expect(truncateDigest("short")).toBe("short");
  });

  it("defers blob URL revocation after triggering download click", () => {
    vi.useFakeTimers();
    const createSpy = vi.spyOn(URL, "createObjectURL").mockReturnValue("blob:test-receipt");
    const revokeSpy = vi.spyOn(URL, "revokeObjectURL").mockImplementation(() => {});
    const clickSpy = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});

    try {
      downloadTextFile("receipt.json", '{"ok":true}');
      expect(clickSpy).toHaveBeenCalledTimes(1);
      expect(revokeSpy).not.toHaveBeenCalled();

      vi.advanceTimersByTime(1000);
      expect(revokeSpy).toHaveBeenCalledWith("blob:test-receipt");
    } finally {
      createSpy.mockRestore();
      revokeSpy.mockRestore();
      clickSpy.mockRestore();
      vi.useRealTimers();
    }
  });

  it("formats scientific decimals, sanitizes filenames, neutralizes CSV formulas, and slices raw JSON properties", () => {
    expect(formatDecimalForDisplay("1.25e-4")).toBe("0.000125");
    expect(formatDecimalForDisplay("-3.5E+3")).toBe("-3,500");
    expect(sanitizeDownloadFilename("../bad/bond:01?.csv")).toBe("bad_bond_01_.csv");
    expect(escapeCsvCell("=CMD()")).toBe("\"'=CMD()\"");
    expect(escapeCsvCell("+1+1")).toBe("\"'+1+1\"");
    expect(escapeCsvCell("-101.2500")).toBe("-101.2500");
    expect(escapeCsvCell("plain, text")).toBe("\"plain, text\"");

    const raw = '{"manifest_version":"1.0","batch_id":"B1","items":[{"face":1000.00}]}';
    expect(extractJsonTopLevelPropertyRaw(raw, "items")).toBe('[{"face":1000.00}]');
    expect(extractJsonTopLevelPropertyRaw(raw, "batch_id")).toBe('"B1"');
  });
});
