import type {
  ApiErrorEnvelope,
  CapabilitiesResponse,
  ErrorDetail,
  FixtureDetailResponse,
  FixtureListResponse,
  HealthResponse,
  ValidateTermSheetResponse,
} from "./api-types";

export class IndentureApiError extends Error {
  readonly statusCode: number;
  readonly errorCategory: ApiErrorEnvelope["error_category"] | "NETWORK_ERROR";
  readonly details: ErrorDetail[];

  constructor(
    message: string,
    statusCode: number,
    errorCategory: ApiErrorEnvelope["error_category"] | "NETWORK_ERROR",
    details: ErrorDetail[]
  ) {
    super(message);
    this.name = "IndentureApiError";
    this.statusCode = statusCode;
    this.errorCategory = errorCategory;
    this.details = details;
  }
}

function getApiBaseUrl(): string {
  const configured = process.env.NEXT_PUBLIC_API_BASE_URL;
  if (configured && configured.trim().length > 0) {
    return configured.replace(/\/+$/, "");
  }
  return "";
}

async function requestJson<T>(
  path: string,
  init?: RequestInit & { signal?: AbortSignal }
): Promise<T> {
  const url = `${getApiBaseUrl()}${path}`;
  let response: Response;
  try {
    response = await fetch(url, {
      ...init,
      headers: {
        ...(init?.body ? { "Content-Type": "application/json" } : {}),
        ...(init?.headers ?? {}),
      },
      cache: "no-store",
    });
  } catch (err) {
    throw new IndentureApiError(
      "Unable to reach the Indenture API server. Start FastAPI (`uvicorn indenture.api.app:app`) and retry.",
      0,
      "NETWORK_ERROR",
      [
        {
          code: "NETWORK_UNREACHABLE",
          field_path: "<connection>",
          message: err instanceof Error ? err.message : "Network request failed.",
          remediation:
            "Start backend via `uv run --locked --no-editable uvicorn indenture.api.app:app --port 8000`.",
        },
      ]
    );
  }

  let parsed: unknown;
  try {
    parsed = await response.json();
  } catch {
    throw new IndentureApiError(
      `API returned non-JSON response (${response.status}).`,
      response.status,
      "INPUT_ERROR",
      [
        {
          code: "INVALID_RESPONSE",
          field_path: "<response>",
          message: `HTTP ${response.status} returned invalid JSON.`,
          remediation: "Verify API backend logs and Next.js proxy configuration.",
        },
      ]
    );
  }

  if (!response.ok) {
    const errObj = parsed as Partial<ApiErrorEnvelope>;
    const details = Array.isArray(errObj.errors)
      ? errObj.errors
      : [
          {
            code: `HTTP_${response.status}`,
            field_path: "<request>",
            message: `HTTP request failed with status ${response.status}.`,
            remediation: "Inspect submitted fields and API OpenAPI schema.",
          },
        ];
    throw new IndentureApiError(
      details[0]?.message ?? `HTTP ${response.status}`,
      response.status,
      errObj.error_category ?? "VALIDATION_ERROR",
      details
    );
  }

  return parsed as T;
}

export async function fetchHealth(signal?: AbortSignal): Promise<HealthResponse> {
  return requestJson<HealthResponse>("/api/v1/health", { method: "GET", signal });
}

export async function fetchCapabilities(signal?: AbortSignal): Promise<CapabilitiesResponse> {
  return requestJson<CapabilitiesResponse>("/api/v1/capabilities", { method: "GET", signal });
}

export async function fetchFixtures(signal?: AbortSignal): Promise<FixtureListResponse> {
  return requestJson<FixtureListResponse>("/api/v1/fixtures", { method: "GET", signal });
}

export async function fetchFixtureById(
  fixtureId: string,
  signal?: AbortSignal
): Promise<FixtureDetailResponse> {
  return requestJson<FixtureDetailResponse>(
    `/api/v1/fixtures/${encodeURIComponent(fixtureId)}`,
    { method: "GET", signal }
  );
}

export async function validateTermSheet(
  termsheet: Record<string, unknown>,
  signal?: AbortSignal
): Promise<ValidateTermSheetResponse> {
  return requestJson<ValidateTermSheetResponse>("/api/v1/termsheets/validate", {
    method: "POST",
    body: JSON.stringify({ termsheet }),
    signal,
  });
}
