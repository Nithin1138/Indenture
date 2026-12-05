"use client";

import * as React from "react";
import { useRouter } from "next/navigation";
import { Download, FileUp, Play, ShieldCheck, Sparkles } from "lucide-react";
import {
  fetchFixtureById,
  IndentureApiError,
  runBatchValuationsRaw,
} from "@/lib/api-client";
import type { BatchExecutionResponse, BatchItemResultDto } from "@/lib/api-types";
import {
  downloadTextFile,
  extractJsonTopLevelPropertyRaw,
  formatDecimalForDisplay,
  truncateDigest,
} from "@/lib/utils";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { DataTable, type TableColumn } from "@/components/ui/data-table";
import { TextInput } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { ErrorBanner, LoadingState } from "@/components/ui/states";
import { StatusBadge } from "@/components/ui/status-badge";
import { TechnicalDisclosure } from "@/components/ui/tooltip";

interface ParsedManifestPreview {
  valid: boolean;
  batchId: string | null;
  manifestVersion: string | null;
  itemCount: number;
  error: string | null;
}

function inspectManifest(raw: string): ParsedManifestPreview {
  if (!raw.trim()) {
    return { valid: false, batchId: null, manifestVersion: null, itemCount: 0, error: "Empty JSON manifest." };
  }
  try {
    const obj = JSON.parse(raw) as Record<string, unknown>;
    if (!obj || typeof obj !== "object" || Array.isArray(obj)) {
      return { valid: false, batchId: null, manifestVersion: null, itemCount: 0, error: "Root must be a JSON object." };
    }
    const items = Array.isArray(obj.items) ? obj.items : null;
    if (!items) {
      return { valid: false, batchId: null, manifestVersion: null, itemCount: 0, error: "Missing 'items' array." };
    }
    return {
      valid: true,
      batchId: typeof obj.batch_id === "string" ? obj.batch_id : null,
      manifestVersion: typeof obj.manifest_version === "string" ? obj.manifest_version : null,
      itemCount: items.length,
      error: null,
    };
  } catch (err) {
    return {
      valid: false,
      batchId: null,
      manifestVersion: null,
      itemCount: 0,
      error: err instanceof Error ? err.message : "Invalid JSON syntax.",
    };
  }
}

export function BatchWorkspace() {
  const router = useRouter();
  const [manifestJson, setManifestJson] = React.useState("");
  const [executionMode, setExecutionMode] = React.useState("AUTO");
  const [workers, setWorkers] = React.useState("4");
  const [parallelThreshold, setParallelThreshold] = React.useState("250");
  const [loadingSample, setLoadingSample] = React.useState(false);
  const [running, setRunning] = React.useState(false);
  const [elapsedMs, setElapsedMs] = React.useState(0);
  const [error, setError] = React.useState<IndentureApiError | null>(null);
  const [result, setResult] = React.useState<BatchExecutionResponse | null>(null);

  React.useEffect(() => {
    if (!running) return;
    const started = performance.now();
    const id = window.setInterval(() => {
      setElapsedMs(Math.round(performance.now() - started));
    }, 100);
    return () => window.clearInterval(id);
  }, [running]);

  const sampleReqSeqRef = React.useRef(0);
  const runReqSeqRef = React.useRef(0);
  const sampleAbortRef = React.useRef<AbortController | null>(null);
  const runAbortRef = React.useRef<AbortController | null>(null);

  const invalidateSampleRequests = React.useCallback(() => {
    sampleReqSeqRef.current += 1;
    sampleAbortRef.current?.abort();
    sampleAbortRef.current = null;
    setLoadingSample(false);
  }, []);

  const invalidateRunRequests = React.useCallback(() => {
    runReqSeqRef.current += 1;
    runAbortRef.current?.abort();
    runAbortRef.current = null;
    setRunning(false);
  }, []);

  React.useEffect(() => {
    return () => {
      sampleAbortRef.current?.abort();
      runAbortRef.current?.abort();
    };
  }, []);

  const preview = React.useMemo(() => inspectManifest(manifestJson), [manifestJson]);

  async function handleLoadSample() {
    invalidateSampleRequests();
    invalidateRunRequests();
    const reqId = ++sampleReqSeqRef.current;
    const controller = new AbortController();
    sampleAbortRef.current = controller;

    setLoadingSample(true);
    setError(null);
    setResult(null);
    try {
      const fix = await fetchFixtureById("batch_sample_manifest", controller.signal);
      if (reqId !== sampleReqSeqRef.current || controller.signal.aborted) {
        return;
      }
      setManifestJson(JSON.stringify(fix.payload, null, 2));
    } catch (err) {
      if (reqId !== sampleReqSeqRef.current || controller.signal.aborted) {
        return;
      }
      if (err instanceof IndentureApiError) setError(err);
    } finally {
      if (reqId === sampleReqSeqRef.current) {
        setLoadingSample(false);
      }
    }
  }

  async function handleFileUpload(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    invalidateSampleRequests();
    invalidateRunRequests();
    setError(null);
    setResult(null);
    try {
      setManifestJson(await file.text());
    } catch {
      setError(
        new IndentureApiError("Unable to read batch manifest file.", 400, "INPUT_ERROR", [
          {
            code: "INPUT_FILE_ERROR",
            field_path: "manifest_file",
            message: "Could not read batch manifest as UTF-8 text.",
            remediation: "Upload a UTF-8 JSON batch manifest.",
          },
        ])
      );
    }
  }

  async function handleRunBatch() {
    invalidateRunRequests();
    const reqId = ++runReqSeqRef.current;
    const controller = new AbortController();
    runAbortRef.current = controller;

    setRunning(true);
    setElapsedMs(0);
    setError(null);
    setResult(null);
    try {
      const obj = JSON.parse(manifestJson) as Record<string, unknown>;
      if (!obj || typeof obj !== "object" || Array.isArray(obj)) {
        throw new Error("Root must be a JSON object.");
      }
      const manifestVersionRaw =
        extractJsonTopLevelPropertyRaw(manifestJson, "manifest_version") ??
        JSON.stringify(String(obj.manifest_version ?? ""));
      const batchIdRaw =
        extractJsonTopLevelPropertyRaw(manifestJson, "batch_id") ??
        JSON.stringify(String(obj.batch_id ?? ""));
      const itemsRaw =
        extractJsonTopLevelPropertyRaw(manifestJson, "items") ??
        JSON.stringify(Array.isArray(obj.items) ? obj.items : []);
      const workersTrimmed = workers.trim();
      const thresholdTrimmed = parallelThreshold.trim();
      const workersRaw = /^-?\d+$/.test(workersTrimmed)
        ? workersTrimmed
        : JSON.stringify(workersTrimmed);
      const thresholdRaw = /^-?\d+$/.test(thresholdTrimmed)
        ? thresholdTrimmed
        : JSON.stringify(thresholdTrimmed);
      const rawBody = `{"manifest_version":${manifestVersionRaw},"batch_id":${batchIdRaw},"items":${itemsRaw},"execution_mode":${JSON.stringify(
        executionMode
      )},"workers":${workersRaw},"parallel_threshold":${thresholdRaw}}`;
      const res = await runBatchValuationsRaw(rawBody, controller.signal);
      if (reqId !== runReqSeqRef.current || controller.signal.aborted) {
        return;
      }
      setResult(res);
    } catch (err) {
      if (reqId !== runReqSeqRef.current || controller.signal.aborted) {
        return;
      }
      if (err instanceof IndentureApiError) {
        setError(err);
      } else {
        setError(
          new IndentureApiError("Invalid batch manifest JSON.", 400, "INPUT_ERROR", [
            {
              code: "INPUT_FILE_ERROR",
              field_path: "manifest",
              message: err instanceof Error ? err.message : "Could not parse batch manifest.",
              remediation: "Check JSON syntax before submitting.",
            },
          ])
        );
      }
    } finally {
      if (reqId === runReqSeqRef.current) {
        setRunning(false);
      }
    }
  }

  function sendItemReceiptToReplay(item: BatchItemResultDto) {
    if (!item.receipt) return;
    try {
      window.sessionStorage.setItem(
        "indenture.pendingReplayReceipt",
        JSON.stringify(item.receipt, null, 2)
      );
    } catch {
      /* noop */
    }
    router.push("/workspace/verify");
  }

  const columns: TableColumn<BatchItemResultDto>[] = [
    {
      key: "index",
      header: "#",
      align: "right",
      sortable: true,
      sortValue: (r) => r.input_index,
      render: (r) => <span className="tabular-nums-mono">{r.input_index}</span>,
    },
    {
      key: "item_id",
      header: "Item ID",
      sortable: true,
      sortValue: (r) => r.item_id,
      render: (r) => <span className="font-mono font-medium">{r.item_id}</span>,
    },
    {
      key: "instrument",
      header: "Instrument",
      sortable: true,
      sortValue: (r) => r.instrument_id ?? "",
      render: (r) => <span className="font-mono text-xs">{r.instrument_id ?? "—"}</span>,
    },
    {
      key: "status",
      header: "Status",
      sortable: true,
      sortValue: (r) => r.status,
      render: (r) => <StatusBadge value={r.status} />,
    },
    {
      key: "dirty",
      header: "Dirty Price",
      unit: "per 100",
      align: "right",
      render: (r) => formatDecimalForDisplay(r.dirty_price_per_100, { maxFractionDigits: 6 }),
    },
    {
      key: "clean",
      header: "Clean Price",
      unit: "per 100",
      align: "right",
      render: (r) => formatDecimalForDisplay(r.clean_price_per_100, { maxFractionDigits: 6 }),
    },
    {
      key: "hash",
      header: "Calculation Hash / Error",
      render: (r) =>
        r.status === "SUCCEEDED" ? (
          <div className="flex items-center gap-2">
            <code className="tabular-nums-mono text-xs" title={r.receipt_calculation_hash ?? undefined}>
              {truncateDigest(r.receipt_calculation_hash)}
            </code>
            {r.receipt && (
              <Button variant="ghost" size="sm" onClick={() => sendItemReceiptToReplay(r)}>
                <ShieldCheck className="h-3.5 w-3.5" aria-hidden="true" />
                Replay
              </Button>
            )}
          </div>
        ) : (
          <span className="text-xs text-[var(--status-error-ink)] whitespace-normal block max-w-md">
            {r.errors.map((e) => `[${e.code}] ${e.field_path}: ${e.message}`).join("; ")}
          </span>
        ),
    },
  ];

  return (
    <div className="space-y-6">
      <Card>
        <CardHeader>
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <CardTitle>Batch Manifest &amp; Execution Policy</CardTitle>
              {preview.valid && (
                <StatusBadge value="VALID" label={`MANIFEST: ${preview.itemCount} ITEMS`} />
              )}
            </div>
            <CardDescription>
              Per-item error isolation preserves ordering (INV-11). Synchronous HTTP supports up to
              1,000 items; run larger 10k–100k manifests via CLI (<code>indenture batch</code>).
            </CardDescription>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <label className="inline-flex h-8 items-center gap-1.5 rounded-[6px] border border-[var(--border-control)] bg-[var(--bg-surface)] px-3 text-xs font-medium text-[var(--text-primary)] hover:bg-[var(--bg-hover)] focus-within:outline-2 focus-within:outline-[var(--border-focus)] focus-within:outline-offset-2 cursor-pointer">
              <FileUp className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Upload Manifest</span>
              <input
                type="file"
                accept=".json,application/json"
                onChange={handleFileUpload}
                className="sr-only"
              />
            </label>
            <Button variant="secondary" size="sm" loading={loadingSample} onClick={handleLoadSample}>
              <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
              Load Sample Batch
            </Button>
          </div>
        </CardHeader>

        <CardContent className="space-y-4">
          <div className="rounded-[6px] border border-[var(--border-default)] bg-[var(--bg-canvas)] px-3.5 py-2.5 text-xs text-[var(--text-secondary)]">
            <strong>Sequential vs. Process-Pool Trade-Off:</strong> Spawn-isolated worker pools pay
            sub-second startup + IPC pickling overhead and break even empirically around{" "}
            <strong className="text-[var(--text-primary)]">N &ge; 250</strong> items. Under{" "}
            <code>AUTO</code>, smaller manifests run directly in-process sequentially.
          </div>

          <div>
            <label
              htmlFor="batch-manifest-json"
              className="block text-xs font-medium text-[var(--text-primary)] mb-1.5"
            >
              Batch Manifest JSON (Edit items or load sample batch)
            </label>
            <textarea
              id="batch-manifest-json"
              rows={9}
              spellCheck={false}
              placeholder='Paste a batch manifest JSON object or click "Load Sample Batch".'
              value={manifestJson}
              onChange={(e) => {
                invalidateSampleRequests();
                invalidateRunRequests();
                setManifestJson(e.target.value);
                setResult(null);
                setError(null);
              }}
              className="w-full rounded-[6px] border border-[var(--border-control)] bg-[var(--bg-surface)] p-3 text-xs leading-5 tabular-nums-mono text-[var(--text-primary)]"
            />
            {manifestJson.trim() && !preview.valid && preview.error && (
              <p className="mt-1.5 text-xs font-medium text-[var(--status-error-ink)]">
                Manifest JSON syntax check: {preview.error}
              </p>
            )}
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-4 gap-4 items-end">
            <Select
              id="batch-execution-mode"
              label="Execution Mode"
              options={[
                { value: "AUTO", label: "AUTO (Threshold-Calibrated)" },
                { value: "SEQUENTIAL", label: "SEQUENTIAL (Single Process)" },
                { value: "PROCESS_POOL", label: "PROCESS_POOL (Spawn Workers)" },
              ]}
              value={executionMode}
              onChange={(e) => {
                invalidateRunRequests();
                setExecutionMode(e.target.value);
                setResult(null);
                setError(null);
              }}
            />
            <TextInput
              id="batch-workers"
              label="Pool Workers (1–16)"
              value={workers}
              onChange={(e) => {
                invalidateRunRequests();
                setWorkers(e.target.value);
                setResult(null);
                setError(null);
              }}
              monospace
            />
            <TextInput
              id="batch-threshold"
              label="Parallel Threshold"
              value={parallelThreshold}
              onChange={(e) => {
                invalidateRunRequests();
                setParallelThreshold(e.target.value);
                setResult(null);
                setError(null);
              }}
              monospace
            />
            <div className="flex justify-end">
              <Button disabled={!preview.valid} loading={running} onClick={handleRunBatch}>
                <Play className="h-4 w-4" aria-hidden="true" />
                Execute Batch
              </Button>
            </div>
          </div>
        </CardContent>
      </Card>

      {running && (
        <LoadingState
          label={`Executing synchronous batch (${preview.itemCount} items) — elapsed ${(elapsedMs / 1000).toFixed(1)}s (exact % progress unavailable over synchronous HTTP)...`}
        />
      )}

      {error && !running && (
        <ErrorBanner
          title="Batch Manifest Rejected"
          errorCategory={error.errorCategory}
          errors={error.details}
        />
      )}

      {result && !running && (
        <div className="space-y-4">
          <Card>
            <CardHeader>
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <CardTitle>Batch Results · {result.batch_id}</CardTitle>
                  <StatusBadge
                    value={result.failed_count === 0 ? "SUCCEEDED" : "WARN"}
                    label={`${result.succeeded_count}/${result.total_items} SUCCEEDED`}
                  />
                  {result.failed_count > 0 && (
                    <StatusBadge value="FAILED" label={`${result.failed_count} FAILED`} />
                  )}
                </div>
                <CardDescription>
                  Mode used: {result.execution_mode_used} (requested {result.execution_mode_requested},
                  workers={result.workers}, threshold={result.parallel_threshold})
                </CardDescription>
              </div>
              <Button
                variant="secondary"
                size="sm"
                onClick={() =>
                  downloadTextFile(
                    `${result.batch_id}_results.json`,
                    JSON.stringify(result, null, 2)
                  )
                }
              >
                <Download className="h-3.5 w-3.5" aria-hidden="true" />
                Download Batch JSON
              </Button>
            </CardHeader>
            <CardContent className="space-y-4">
              <DataTable
                caption="Ordered per-item batch valuation outcomes"
                columns={columns}
                rows={result.items}
                rowKey={(r) => `${r.input_index}-${r.item_id}`}
                pageSize={20}
              />

              {result.failed_count > 0 && (
                <TechnicalDisclosure title={`Inspect Structured Error Details (${result.failed_count} failed items)`}>
                  <ul className="space-y-2 text-xs">
                    {result.items
                      .filter((it) => it.status === "FAILED")
                      .map((it) => (
                        <li
                          key={it.item_id}
                          className="rounded-[6px] border border-[var(--status-error-border)] bg-[var(--status-error-bg)] p-3"
                        >
                          <p className="font-mono font-semibold text-[var(--status-error-ink)]">
                            {it.item_id} (index {it.input_index})
                          </p>
                          {it.errors.map((err, i) => (
                            <p key={i} className="mt-1 text-[var(--text-primary)]">
                              <code>{err.code}</code> at <code>{err.field_path}</code>:{" "}
                              {err.message}
                            </p>
                          ))}
                        </li>
                      ))}
                  </ul>
                </TechnicalDisclosure>
              )}
            </CardContent>
          </Card>
        </div>
      )}
    </div>
  );
}
