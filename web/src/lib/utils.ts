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
  const match = /^([+-]?)(\d+)(?:\.(\d+))?(?:[eE]([+-]?\d+))?$/.exec(trimmed);
  if (!match) {
    return trimmed;
  }
  const sign = match[1] ?? "";
  let intPart = match[2] ?? "0";
  let fracPart = match[3] ?? "";
  const expStr = match[4];

  if (expStr !== undefined) {
    const exp = Number.parseInt(expStr, 10);
    if (!Number.isFinite(exp) || Math.abs(exp) > 24) {
      return trimmed;
    }
    const digits = `${intPart}${fracPart}`;
    const pointIdx = intPart.length + exp;
    if (pointIdx <= 0) {
      intPart = "0";
      fracPart = `${"0".repeat(-pointIdx)}${digits}`;
    } else if (pointIdx >= digits.length) {
      intPart = `${digits}${"0".repeat(pointIdx - digits.length)}`;
      fracPart = "";
    } else {
      intPart = digits.slice(0, pointIdx);
      fracPart = digits.slice(pointIdx);
    }
    intPart = intPart.replace(/^0+(?=\d)/, "");
  }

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

export function sanitizeDownloadFilename(filename: string): string {
  const cleaned = filename.trim().replace(/[^A-Za-z0-9._-]+/g, "_").replace(/^[._-]+/, "");
  return cleaned.length > 0 ? cleaned : "indenture-export.txt";
}

/**
 * Extract the verbatim JSON text of a top-level property from a serialized JSON object
 * without parsing/re-stringifying inner decimal numbers through IEEE-754 floats.
 */
export function extractJsonTopLevelPropertyRaw(jsonText: string, propName: string): string | null {
  let i = 0;
  const n = jsonText.length;
  while (i < n && /\s/.test(jsonText[i]!)) i++;
  if (jsonText[i] !== "{") return null;

  let depth = 0;
  let inString = false;
  let escaped = false;

  const scanStringEnd = (startIdx: number): { end: number; value: string } | null => {
    let idx = startIdx + 1;
    let esc = false;
    while (idx < n) {
      const ch = jsonText[idx]!;
      if (esc) {
        esc = false;
      } else if (ch === "\\") {
        esc = true;
      } else if (ch === '"') {
        try {
          return {
            end: idx,
            value: JSON.parse(jsonText.slice(startIdx, idx + 1)) as string,
          };
        } catch {
          return null;
        }
      }
      idx++;
    }
    return null;
  };

  while (i < n) {
    const ch = jsonText[i]!;
    if (inString) {
      if (escaped) {
        escaped = false;
      } else if (ch === "\\") {
        escaped = true;
      } else if (ch === '"') {
        inString = false;
      }
      i++;
      continue;
    }
    if (ch === "{") {
      if (depth === 0) {
        depth = 1;
        i++;
        continue;
      }
      depth++;
    } else if (ch === "[") {
      depth++;
    } else if (ch === "}" || ch === "]") {
      depth--;
      if (depth <= 0) break;
    } else if (ch === '"') {
      if (depth === 1) {
        const keyToken = scanStringEnd(i);
        if (!keyToken) return null;
        let k = keyToken.end + 1;
        while (k < n && /\s/.test(jsonText[k]!)) k++;
        if (jsonText[k] === ":") {
          k++;
          while (k < n && /\s/.test(jsonText[k]!)) k++;
          const valStart = k;
          let valDepth = 0;
          let valInStr = false;
          let valEsc = false;
          while (k < n) {
            const vc = jsonText[k]!;
            if (valInStr) {
              if (valEsc) {
                valEsc = false;
              } else if (vc === "\\") {
                valEsc = true;
              } else if (vc === '"') {
                valInStr = false;
              }
            } else if (vc === '"') {
              valInStr = true;
            } else if (vc === "{" || vc === "[") {
              valDepth++;
            } else if (vc === "}" || vc === "]") {
              if (valDepth === 0) {
                break;
              }
              valDepth--;
            } else if (vc === "," && valDepth === 0) {
              break;
            }
            k++;
          }
          const rawValue = jsonText.slice(valStart, k).trim();
          if (keyToken.value === propName) {
            return rawValue;
          }
          i = k;
          continue;
        }
        i = keyToken.end + 1;
        continue;
      }
      inString = true;
    }
    i++;
  }
  return null;
}

export function escapeCsvCell(value: string | number | boolean | null | undefined): string {
  if (value === null || value === undefined) return "";
  const str = String(value);
  const isStrictNumber = /^[+-]?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?$/.test(str.trim());
  const neutralized =
    !isStrictNumber && /^[=+\-@\t\r]/.test(str) ? `'${str}` : str;
  if (/[",\n\r]/.test(neutralized) || neutralized !== str) {
    return `"${neutralized.replace(/"/g, '""')}"`;
  }
  return neutralized;
}

export function downloadTextFile(filename: string, content: string, mimeType = "application/json") {
  const blob = new Blob([content], { type: mimeType });
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = sanitizeDownloadFilename(filename);
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

