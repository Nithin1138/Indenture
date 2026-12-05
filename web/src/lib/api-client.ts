import type {
  ApiErrorEnvelope,
  BatchExecutionResponse,
  BenchmarkResultsResponse,
  CapabilitiesResponse,
  ErrorDetail,
  FixtureDetailResponse,
  FixtureListResponse,
  HealthResponse,
  ObservedDemandResponse,
  OrderBookDemandResponse,
  PriceValuationRequestPayload,
  PriceValuationResponse,
  ReceiptVerificationResponse,
  ResearchSuiteResponse,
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

export async function requestRawJson<T>(
  path: string,
  rawBody: string,
  signal?: AbortSignal
): Promise<T> {
  return requestJson<T>(path, {
    method: "POST",
    body: rawBody,
    signal,
  });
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
    if (init?.signal?.aborted || (err instanceof DOMException && err.name === "AbortError")) {
      throw err;
    }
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

export async function priceValuation(
  payload: PriceValuationRequestPayload,
  signal?: AbortSignal
): Promise<PriceValuationResponse> {
  return requestJson<PriceValuationResponse>("/api/v1/valuations/price", {
    method: "POST",
    body: JSON.stringify(payload),
    signal,
  });
}

export async function estimateObservedDemand(
  payload: {
    demand: Record<string, unknown>;
    aggregation_mode?: string;
    exclude_non_positive?: boolean;
    allow_mixed_observation_types?: boolean;
  },
  signal?: AbortSignal
): Promise<ObservedDemandResponse> {
  return requestJson<ObservedDemandResponse>("/api/v1/demand/observed", {
    method: "POST",
    body: JSON.stringify(payload),
    signal,
  });
}

export async function analyzeOrderbookDemand(
  payload: {
    termsheet: Record<string, unknown>;
    orderbook: Record<string, unknown>;
    as_of?: string | null;
  },
  signal?: AbortSignal
): Promise<OrderBookDemandResponse> {
  return requestJson<OrderBookDemandResponse>("/api/v1/demand/orderbook", {
    method: "POST",
    body: JSON.stringify(payload),
    signal,
  });
}

export async function verifyReceiptDigest(
  payload: { receipt: Record<string, unknown>; trusted_digest?: string | null },
  signal?: AbortSignal
): Promise<ReceiptVerificationResponse> {
  return requestJson<ReceiptVerificationResponse>("/api/v1/receipts/verify", {
    method: "POST",
    body: JSON.stringify(payload),
    signal,
  });
}

export async function replayReceiptFull(
  payload: { receipt: Record<string, unknown>; trusted_digest?: string | null },
  signal?: AbortSignal
): Promise<ReceiptVerificationResponse> {
  return requestJson<ReceiptVerificationResponse>("/api/v1/receipts/replay", {
    method: "POST",
    body: JSON.stringify(payload),
    signal,
  });
}

export async function runBatchValuations(
  payload: {
    manifest_version: string;
    batch_id: string;
    items: unknown[];
    execution_mode: string;
    workers: number;
    parallel_threshold: number;
  },
  signal?: AbortSignal
): Promise<BatchExecutionResponse> {
  return requestJson<BatchExecutionResponse>("/api/v1/valuations/batch", {
    method: "POST",
    body: JSON.stringify(payload),
    signal,
  });
}

export async function verifyReceiptDigestRaw(
  rawBody: string,
  signal?: AbortSignal
): Promise<ReceiptVerificationResponse> {
  return requestRawJson<ReceiptVerificationResponse>("/api/v1/receipts/verify", rawBody, signal);
}

export async function replayReceiptFullRaw(
  rawBody: string,
  signal?: AbortSignal
): Promise<ReceiptVerificationResponse> {
  return requestRawJson<ReceiptVerificationResponse>("/api/v1/receipts/replay", rawBody, signal);
}

export async function estimateObservedDemandRaw(
  rawBody: string,
  signal?: AbortSignal
): Promise<ObservedDemandResponse> {
  return requestRawJson<ObservedDemandResponse>("/api/v1/demand/observed", rawBody, signal);
}

export async function analyzeOrderbookDemandRaw(
  rawBody: string,
  signal?: AbortSignal
): Promise<OrderBookDemandResponse> {
  return requestRawJson<OrderBookDemandResponse>("/api/v1/demand/orderbook", rawBody, signal);
}

export async function runBatchValuationsRaw(
  rawBody: string,
  signal?: AbortSignal
): Promise<BatchExecutionResponse> {
  return requestRawJson<BatchExecutionResponse>("/api/v1/valuations/batch", rawBody, signal);
}

export async function runResearchSuite(
  forceRefresh = false,
  signal?: AbortSignal
): Promise<ResearchSuiteResponse> {
  return requestJson<ResearchSuiteResponse>("/api/v1/research/run", {
    method: "POST",
    body: JSON.stringify({ force_refresh: forceRefresh }),
    signal,
  });
}

export async function fetchBenchmarkResults(
  signal?: AbortSignal
): Promise<BenchmarkResultsResponse> {
  return requestJson<BenchmarkResultsResponse>("/api/v1/research/benchmarks", {
    method: "GET",
    signal,
  });
}
