import { describe, expect, it, vi } from "vitest";
import { downloadTextFile, formatDecimalForDisplay, truncateDigest } from "./utils";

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
});
