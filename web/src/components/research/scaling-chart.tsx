"use client";

import * as React from "react";
import type { BenchmarkScalingPointDto } from "@/lib/api-types";
import { formatDecimalForDisplay } from "@/lib/utils";
import { DataTable, type TableColumn } from "@/components/ui/data-table";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";

const W = 640;
const H = 280;
const PAD = { top: 20, right: 24, bottom: 48, left: 72 };
const PW = W - PAD.left - PAD.right;
const PH = H - PAD.top - PAD.bottom;

export function BenchmarkScalingChart({ points }: { points: BenchmarkScalingPointDto[] }) {
  const parsed = points
    .map((p) => ({
      ...p,
      seq: Number(p.sequential_throughput_per_sec),
      pool: Number(p.process_pool_throughput_per_sec),
    }))
    .filter((p) => Number.isFinite(p.seq) && Number.isFinite(p.pool));

  if (parsed.length === 0) return null;

  const maxY = Math.max(...parsed.flatMap((p) => [p.seq, p.pool]), 1) * 1.12;
  const toX = (idx: number) =>
    parsed.length === 1 ? PAD.left + PW / 2 : PAD.left + (idx / (parsed.length - 1)) * PW;
  const toY = (val: number) => PAD.top + PH - (val / maxY) * PH;

  const seqPath = parsed
    .map((p, i) => `${i === 0 ? "M" : "L"} ${toX(i).toFixed(1)} ${toY(p.seq).toFixed(1)}`)
    .join(" ");
  const poolPath = parsed
    .map((p, i) => `${i === 0 ? "M" : "L"} ${toX(i).toFixed(1)} ${toY(p.pool).toFixed(1)}`)
    .join(" ");

  const yTicks = [0, 0.25, 0.5, 0.75, 1].map((f) => maxY * f);

  const cols: TableColumn<BenchmarkScalingPointDto>[] = [
    { key: "n", header: "Batch Size", align: "right", render: (r) => r.batch_size },
    { key: "workers", header: "Workers", align: "right", render: (r) => r.workers },
    {
      key: "seq_ms",
      header: "Seq Wall",
      unit: "ms",
      align: "right",
      render: (r) => formatDecimalForDisplay(r.sequential_wall_ms, { maxFractionDigits: 2 }),
    },
    {
      key: "seq_tp",
      header: "Seq Throughput",
      unit: "val/s",
      align: "right",
      render: (r) =>
        formatDecimalForDisplay(r.sequential_throughput_per_sec, { maxFractionDigits: 1 }),
    },
    {
      key: "pool_ms",
      header: "Pool Wall",
      unit: "ms",
      align: "right",
      render: (r) => formatDecimalForDisplay(r.process_pool_wall_ms, { maxFractionDigits: 2 }),
    },
    {
      key: "pool_tp",
      header: "Pool Throughput",
      unit: "val/s",
      align: "right",
      render: (r) =>
        formatDecimalForDisplay(r.process_pool_throughput_per_sec, { maxFractionDigits: 1 }),
    },
    {
      key: "speedup",
      header: "Speedup",
      align: "right",
      render: (r) => `${formatDecimalForDisplay(r.speedup_ratio, { maxFractionDigits: 2 })}x`,
    },
    {
      key: "parity",
      header: "INV-11",
      render: (r) => (r.parity_verified ? "PASS" : "FAIL"),
    },
  ];

  return (
    <Tabs defaultValue="chart">
      <div className="flex flex-wrap items-center justify-between gap-2 mb-2">
        <div className="flex items-center gap-4 text-xs text-[var(--text-secondary)]">
          <span className="inline-flex items-center gap-1.5">
            <span className="w-4 border-t-2 border-[var(--accent-primary-graphic)] inline-block" />
            Process Pool Throughput (val/s)
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="w-4 border-t-2 border-dashed border-[var(--text-muted)] inline-block" />
            Sequential Throughput (val/s)
          </span>
        </div>
        <TabsList>
          <TabsTrigger value="chart">Scaling Chart</TabsTrigger>
          <TabsTrigger value="table">Scaling Table</TabsTrigger>
        </TabsList>
      </div>

      <TabsContent value="chart">
        <figure className="rounded-[8px] border border-[var(--border-default)] bg-[var(--bg-surface)] p-4">
          <svg
            viewBox={`0 0 ${W} ${H}`}
            className="w-full h-auto max-h-[300px]"
            role="img"
            aria-label="Sequential versus process-pool batch throughput scaling curve"
          >
            {yTicks.map((yt, idx) => (
              <g key={`yt-${idx}`}>
                <line
                  x1={PAD.left}
                  x2={W - PAD.right}
                  y1={toY(yt)}
                  y2={toY(yt)}
                  stroke="var(--border-default)"
                  strokeWidth={1}
                />
                <text
                  x={PAD.left - 8}
                  y={toY(yt) + 4}
                  textAnchor="end"
                  fontSize="10"
                  fill="var(--text-secondary)"
                  fontFamily="IBM Plex Mono, monospace"
                >
                  {Math.round(yt)}
                </text>
              </g>
            ))}

            <line
              x1={PAD.left}
              x2={W - PAD.right}
              y1={H - PAD.bottom}
              y2={H - PAD.bottom}
              stroke="var(--border-control)"
            />
            <line x1={PAD.left} x2={PAD.left} y1={PAD.top} y2={H - PAD.bottom} stroke="var(--border-control)" />

            <path
              d={seqPath}
              fill="none"
              stroke="var(--text-muted)"
              strokeWidth={2}
              strokeDasharray="5 4"
            />
            <path d={poolPath} fill="none" stroke="var(--accent-primary-graphic)" strokeWidth={2.5} />

            {parsed.map((pt, i) => (
              <g key={pt.batch_size}>
                <circle cx={toX(i)} cy={toY(pt.seq)} r={3.5} fill="var(--text-muted)" />
                <circle cx={toX(i)} cy={toY(pt.pool)} r={4} fill="var(--accent-primary-graphic)" />
                <text
                  x={toX(i)}
                  y={H - PAD.bottom + 16}
                  textAnchor="middle"
                  fontSize="10"
                  fill="var(--text-secondary)"
                  fontFamily="IBM Plex Mono, monospace"
                >
                  N={pt.batch_size}
                </text>
              </g>
            ))}

            <text
              x={PAD.left + PW / 2}
              y={H - 8}
              textAnchor="middle"
              fontSize="11"
              fontWeight="600"
              fill="var(--text-primary)"
            >
              Batch Manifest Item Count (Ordered Scale Sweep)
            </text>
            <text
              x={16}
              y={PAD.top + PH / 2}
              textAnchor="middle"
              fontSize="11"
              fontWeight="600"
              fill="var(--text-primary)"
              transform={`rotate(-90 16 ${PAD.top + PH / 2})`}
            >
              Valuations / sec
            </text>
          </svg>
          <figcaption className="mt-2 text-xs text-[var(--text-muted)]">
            Measured throughput from backend benchmark output; process pool overtakes sequential above
            the startup/IPC break-even threshold.
          </figcaption>
        </figure>
      </TabsContent>

      <TabsContent value="table">
        <DataTable
          caption="Sequential versus process-pool batch scaling measurements"
          columns={cols}
          rows={points}
          rowKey={(r) => String(r.batch_size)}
        />
      </TabsContent>
    </Tabs>
  );
}
