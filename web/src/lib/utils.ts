import { type ClassValue, clsx } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]): string {
  return twMerge(clsx(inputs));
}

/**
 * Format an arbitrary-precision ASCII decimal string for display WITHOUT passing it
 * through IEEE-754 floating-point math. Truncates/pads fractional places purely as strings.
 */
export function formatDecimalForDisplay(
  rawDecimal: string | null | undefined,
  options?: { maxFractionDigits?: number; fallback?: string }
): string {
  const fallback = options?.fallback ?? "—";
  if (rawDecimal === null || rawDecimal === undefined || rawDecimal.trim() === "") {
    return fallback;
  }
  const trimmed = rawDecimal.trim();
  const match = /^([+-]?)(\d+)(?:\.(\d+))?$/.exec(trimmed);
  if (!match) {
    return trimmed;
  }
  const sign = match[1] ?? "";
  const intPart = match[2] ?? "0";
  const fracPart = match[3] ?? "";
  const formattedInt = intPart.replace(/\B(?=(\d{3})+(?!\d))/g, ",");

  if (!fracPart) {
    return `${sign}${formattedInt}`;
  }
  const limit = options?.maxFractionDigits;
  if (limit === undefined || fracPart.length <= limit) {
    return `${sign}${formattedInt}.${fracPart}`;
  }
  const clipped = fracPart.slice(0, limit);
  return `${sign}${formattedInt}.${clipped}`;
}

export function truncateDigest(digest: string | null | undefined, visibleChars = 12): string {
  if (!digest) return "—";
  if (digest.length <= visibleChars * 2 + 3) return digest;
  return `${digest.slice(0, visibleChars + 7)}…${digest.slice(-6)}`;
}

export function downloadTextFile(filename: string, content: string, mimeType = "application/json") {
  const blob = new Blob([content], { type: mimeType });
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

