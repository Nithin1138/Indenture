"use client";

import * as React from "react";
import { formatDecimalForDisplay } from "@/lib/utils";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { DataTable, type TableColumn } from "@/components/ui/data-table";

export interface DemandPlotPoint {
  id: string;
  price: string;
  quantity: string;
  label?: string;
}

export interface DemandStepPlotPoint {
  priceThreshold: string;
  cumulativeQuantity: string;
  marginalQuantity: string;
}

interface AxisBounds {
  minX: number;
  maxX: number;
  minY: number;
  maxY: number;
}

function computeBounds(xs: number[], ys: number[], includeZeroY = true): AxisBounds {
  const rawMinX = Math.min(...xs);
  const rawMaxX = Math.max(...xs);
  const spanX = rawMaxX - rawMinX || Math.max(Math.abs(rawMinX) * 0.1, 1);
  const minX = rawMinX - spanX * 0.08;
  const maxX = rawMaxX + spanX * 0.08;

  const rawMinY = includeZeroY ? 0 : Math.min(...ys);
  const rawMaxY = Math.max(...ys);
  const spanY = rawMaxY - rawMinY || 1;
  const minY = includeZeroY ? 0 : Math.max(0, rawMinY - spanY * 0.1);
  const maxY = rawMaxY + spanY * 0.12;
  return { minX, maxX, minY, maxY };
}

function makeTicks(minVal: number, maxVal: number, count = 5): number[] {
  if (count <= 1 || !Number.isFinite(minVal) || !Number.isFinite(maxVal)) return [0];
  const step = (maxVal - minVal) / (count - 1);
  return Array.from({ length: count }, (_, i) => minVal + i * step);
}

const SVG_W = 640;
const SVG_H = 300;
const PAD = { top: 20, right: 24, bottom: 48, left: 68 };
const PLOT_W = SVG_W - PAD.left - PAD.right;
const PLOT_H = SVG_H - PAD.top - PAD.bottom;

export function ObservedDemandChart({
  points,
  priceLabel,
  quantityLabel,
  interceptLnScale,
  signedElasticity,
  caption,
}: {
  points: DemandPlotPoint[];
  priceLabel: string;
  quantityLabel: string;
  interceptLnScale?: string;
  signedElasticity?: string;
  caption: string;
}) {
  const [hoveredId, setHoveredId] = React.useState<string | null>(null);

  const numericPoints = points
    .map((pt) => ({ ...pt, x: Number(pt.price), y: Number(pt.quantity) }))
    .filter((pt) => Number.isFinite(pt.x) && Number.isFinite(pt.y));

  if (numericPoints.length === 0) return null;

  const bounds = computeBounds(
    numericPoints.map((p) => p.x),
    numericPoints.map((p) => p.y),
    false
  );
  const toX = (x: number) => PAD.left + ((x - bounds.minX) / (bounds.maxX - bounds.minX || 1)) * PLOT_W;
  const toY = (y: number) =>
    PAD.top + PLOT_H - ((y - bounds.minY) / (bounds.maxY - bounds.minY || 1)) * PLOT_H;

  // Render OLS curve solely for visual inspection from backend parameters (never stored/resubmitted)
  let fittedPath = "";
  if (interceptLnScale !== undefined && signedElasticity !== undefined) {
    const a = Number(interceptLnScale);
    const b = Number(signedElasticity);
    if (Number.isFinite(a) && Number.isFinite(b) && bounds.minX > 0) {
      const startX = Math.max(bounds.minX, Math.min(...numericPoints.map((p) => p.x)) * 0.96);
      const endX = Math.max(...numericPoints.map((p) => p.x)) * 1.03;
      const samples = 24;
      const cmds: string[] = [];
      for (let i = 0; i <= samples; i++) {
        const px = startX + ((endX - startX) * i) / samples;
        const py = Math.exp(a + b * Math.log(px));
        if (Number.isFinite(py) && py >= bounds.minY * 0.5 && py <= bounds.maxY * 1.2) {
          cmds.push(`${cmds.length === 0 ? "M" : "L"} ${toX(px).toFixed(1)} ${toY(py).toFixed(1)}`);
        }
      }
      fittedPath = cmds.join(" ");
    }
  }

  const xTicks = makeTicks(bounds.minX, bounds.maxX, 5);
  const yTicks = makeTicks(bounds.minY, bounds.maxY, 5);
  const hovered = numericPoints.find((p) => p.id === hoveredId) ?? null;

  const tableCols: TableColumn<DemandPlotPoint>[] = [
    { key: "id", header: "ID", render: (r) => <span className="font-mono text-xs">{r.id}</span> },
    {
      key: "price",
      header: priceLabel,
      align: "right",
      render: (r) => formatDecimalForDisplay(r.price, { maxFractionDigits: 4 }),
    },
    {
      key: "quantity",
      header: quantityLabel,
      align: "right",
      render: (r) => formatDecimalForDisplay(r.quantity, { maxFractionDigits: 4 }),
    },
    { key: "label", header: "Type", render: (r) => <span className="font-mono text-xs">{r.label ?? "—"}</span> },
  ];

  return (
    <Tabs defaultValue="chart">
      <div className="flex flex-wrap items-center justify-between gap-2 mb-2">
        <div className="flex items-center gap-4 text-xs text-[var(--text-secondary)]">
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-full bg-[var(--accent-primary-graphic)] inline-block" />
            Observations
          </span>
          {fittedPath && (
            <span className="inline-flex items-center gap-1.5">
              <span className="w-4 border-t-2 border-dashed border-[var(--accent-secondary-graphic)] inline-block" />
              OLS Fit (server params)
            </span>
          )}
        </div>
        <TabsList>
          <TabsTrigger value="chart">Chart View</TabsTrigger>
          <TabsTrigger value="table">Data Table View</TabsTrigger>
        </TabsList>
      </div>

      <TabsContent value="chart">
        <figure className="rounded-[8px] border border-[var(--border-default)] bg-[var(--bg-surface)] p-4">
          <div className="mb-2 min-h-[20px] text-xs tabular-nums-mono text-[var(--text-secondary)]">
            {hovered
              ? `${hovered.id}: Price ${hovered.price} | Quantity ${hovered.quantity}`
              : "Hover or tab to any observation point to inspect exact backend values."}
          </div>
          <svg
            viewBox={`0 0 ${SVG_W} ${SVG_H}`}
            className="w-full h-auto max-h-[320px]"
            role="graphics-document"
            aria-label={caption}
          >
            {yTicks.map((yt, i) => (
              <g key={`y-${i}`}>
                <line
                  x1={PAD.left}
                  x2={SVG_W - PAD.right}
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
                  {yt >= 1000 ? Math.round(yt).toString() : yt.toFixed(1)}
                </text>
              </g>
            ))}

            {xTicks.map((xt, i) => (
              <g key={`x-${i}`}>
                <line
                  x1={toX(xt)}
                  x2={toX(xt)}
                  y1={PAD.top}
                  y2={SVG_H - PAD.bottom}
                  stroke="var(--bg-subtle)"
                  strokeWidth={1}
                />
                <text
                  x={toX(xt)}
                  y={SVG_H - PAD.bottom + 16}
                  textAnchor="middle"
                  fontSize="10"
                  fill="var(--text-secondary)"
                  fontFamily="IBM Plex Mono, monospace"
                >
                  {xt.toFixed(2)}
                </text>
              </g>
            ))}

            <line
              x1={PAD.left}
              x2={SVG_W - PAD.right}
              y1={SVG_H - PAD.bottom}
              y2={SVG_H - PAD.bottom}
              stroke="var(--border-control)"
              strokeWidth={1}
            />
            <line
              x1={PAD.left}
              x2={PAD.left}
              y1={PAD.top}
              y2={SVG_H - PAD.bottom}
              stroke="var(--border-control)"
              strokeWidth={1}
            />

            <text
              x={PAD.left + PLOT_W / 2}
              y={SVG_H - 8}
              textAnchor="middle"
              fontSize="11"
              fontWeight="600"
              fill="var(--text-primary)"
            >
              {priceLabel}
            </text>
            <text
              x={16}
              y={PAD.top + PLOT_H / 2}
              textAnchor="middle"
              fontSize="11"
              fontWeight="600"
              fill="var(--text-primary)"
              transform={`rotate(-90 16 ${PAD.top + PLOT_H / 2})`}
            >
              {quantityLabel}
            </text>

            {fittedPath && (
              <path
                d={fittedPath}
                fill="none"
                stroke="var(--accent-secondary-graphic)"
                strokeWidth={2}
                strokeDasharray="5 4"
              />
            )}

            {numericPoints.map((pt) => {
              const active = pt.id === hoveredId;
              return (
                <circle
                  key={pt.id}
                  cx={toX(pt.x)}
                  cy={toY(pt.y)}
                  r={active ? 6 : 4.5}
                  fill="var(--accent-primary-graphic)"
                  stroke="var(--bg-surface)"
                  strokeWidth={1.5}
                  role="button"
                  tabIndex={0}
                  onMouseEnter={() => setHoveredId(pt.id)}
                  onMouseLeave={() => setHoveredId(null)}
                  onFocus={() => setHoveredId(pt.id)}
                  onBlur={() => setHoveredId(null)}
                  aria-label={`${pt.id}: price ${pt.price}, quantity ${pt.quantity}`}
                />
              );
            })}
          </svg>
          <figcaption className="mt-2 text-xs text-[var(--text-muted)]">{caption}</figcaption>
        </figure>
      </TabsContent>

      <TabsContent value="table">
        <DataTable caption={caption} columns={tableCols} rows={points} rowKey={(r) => r.id} />
      </TabsContent>
    </Tabs>
  );
}

export function OrderBookStepChart({
  steps,
  priceLabel,
  quantityLabel,
  clearingPrice,
  caption,
}: {
  steps: DemandStepPlotPoint[];
  priceLabel: string;
  quantityLabel: string;
  clearingPrice?: string | null;
  caption: string;
}) {
  const [hoveredIdx, setHoveredIdx] = React.useState<number | null>(null);

  const parsed = steps
    .map((s, idx) => ({
      idx,
      ...s,
      p: Number(s.priceThreshold),
      q: Number(s.cumulativeQuantity),
    }))
    .filter((s) => Number.isFinite(s.p) && Number.isFinite(s.q))
    .sort((a, b) => a.p - b.p);

  if (parsed.length === 0) return null;

  const clearingNum = clearingPrice ? Number(clearingPrice) : null;
  const allX = parsed.map((s) => s.p);
  if (clearingNum !== null && Number.isFinite(clearingNum)) {
    allX.push(clearingNum);
  }
  const bounds = computeBounds(
    allX,
    parsed.map((s) => s.q),
    true
  );
  const toX = (x: number) => PAD.left + ((x - bounds.minX) / (bounds.maxX - bounds.minX || 1)) * PLOT_W;
  const toY = (y: number) =>
    PAD.top + PLOT_H - ((y - bounds.minY) / (bounds.maxY - bounds.minY || 1)) * PLOT_H;

  // Build strict right-continuous/stepwise polyline (never smooth interpolation):
  // As price P rises past each threshold p_i (where bidders drop out above p_i),
  // cumulative demand steps DOWN cleanly using horizontal -> vertical segments.
  const pathParts: string[] = [];
  const leftEdgeX = toX(bounds.minX);
  const firstQ = parsed[0]!.q;
  pathParts.push(`M ${leftEdgeX.toFixed(1)} ${toY(firstQ).toFixed(1)}`);
  for (let i = 0; i < parsed.length; i++) {
    const curr = parsed[i]!;
    const px = toX(curr.p);
    const py = toY(curr.q);
    pathParts.push(`L ${px.toFixed(1)} ${py.toFixed(1)}`);
    const nextQ = i + 1 < parsed.length ? parsed[i + 1]!.q : 0;
    pathParts.push(`L ${px.toFixed(1)} ${toY(nextQ).toFixed(1)}`);
  }
  pathParts.push(`L ${toX(bounds.maxX).toFixed(1)} ${toY(0).toFixed(1)}`);

  const xTicks = makeTicks(bounds.minX, bounds.maxX, 5);
  const yTicks = makeTicks(bounds.minY, bounds.maxY, 5);
  const hovered = hoveredIdx !== null ? parsed.find((s) => s.idx === hoveredIdx) ?? null : null;

  const tableCols: TableColumn<DemandStepPlotPoint>[] = [
    {
      key: "price",
      header: priceLabel,
      align: "right",
      render: (r) => formatDecimalForDisplay(r.priceThreshold, { maxFractionDigits: 6 }),
    },
    {
      key: "cumQ",
      header: `Cumulative ${quantityLabel}`,
      align: "right",
      render: (r) => formatDecimalForDisplay(r.cumulativeQuantity, { maxFractionDigits: 4 }),
    },
    {
      key: "margQ",
      header: "Marginal Quantity at Step",
      align: "right",
      render: (r) => formatDecimalForDisplay(r.marginalQuantity, { maxFractionDigits: 4 }),
    },
  ];

  return (
    <Tabs defaultValue="chart">
      <div className="flex flex-wrap items-center justify-between gap-2 mb-2">
        <div className="flex items-center gap-4 text-xs text-[var(--text-secondary)]">
          <span className="inline-flex items-center gap-1.5">
            <span className="w-4 border-t-2 border-[var(--accent-primary-graphic)] inline-block" />
            Stepwise Cumulative Q(P) (non-differentiable)
          </span>
          {clearingNum !== null && Number.isFinite(clearingNum) && (
            <span className="inline-flex items-center gap-1.5">
              <span className="w-4 border-t-2 border-dashed border-[var(--status-success-graphic)] inline-block" />
              Clearing Price
            </span>
          )}
        </div>
        <TabsList>
          <TabsTrigger value="chart">Step Chart View</TabsTrigger>
          <TabsTrigger value="table">Step Table View</TabsTrigger>
        </TabsList>
      </div>

      <TabsContent value="chart">
        <figure className="rounded-[8px] border border-[var(--border-default)] bg-[var(--bg-surface)] p-4">
          <div className="mb-2 min-h-[20px] text-xs tabular-nums-mono text-[var(--text-secondary)]">
            {hovered
              ? `Threshold Price ${hovered.priceThreshold} | Cumulative Demand ${hovered.cumulativeQuantity} (Marginal +${hovered.marginalQuantity})`
              : "Hover or tab to any threshold vertex to inspect exact step coordinates."}
          </div>
          <svg
            viewBox={`0 0 ${SVG_W} ${SVG_H}`}
            className="w-full h-auto max-h-[320px]"
            role="graphics-document"
            aria-label={caption}
          >
            {yTicks.map((yt, i) => (
              <g key={`y-${i}`}>
                <line
                  x1={PAD.left}
                  x2={SVG_W - PAD.right}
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
                  {Math.round(yt).toString()}
                </text>
              </g>
            ))}
            {xTicks.map((xt, i) => (
              <g key={`x-${i}`}>
                <line
                  x1={toX(xt)}
                  x2={toX(xt)}
                  y1={PAD.top}
                  y2={SVG_H - PAD.bottom}
                  stroke="var(--bg-subtle)"
                  strokeWidth={1}
                />
                <text
                  x={toX(xt)}
                  y={SVG_H - PAD.bottom + 16}
                  textAnchor="middle"
                  fontSize="10"
                  fill="var(--text-secondary)"
                  fontFamily="IBM Plex Mono, monospace"
                >
                  {xt.toFixed(2)}
                </text>
              </g>
            ))}

            <line
              x1={PAD.left}
              x2={SVG_W - PAD.right}
              y1={SVG_H - PAD.bottom}
              y2={SVG_H - PAD.bottom}
              stroke="var(--border-control)"
              strokeWidth={1}
            />
            <line
              x1={PAD.left}
              x2={PAD.left}
              y1={PAD.top}
              y2={SVG_H - PAD.bottom}
              stroke="var(--border-control)"
              strokeWidth={1}
            />

            <text
              x={PAD.left + PLOT_W / 2}
              y={SVG_H - 8}
              textAnchor="middle"
              fontSize="11"
              fontWeight="600"
              fill="var(--text-primary)"
            >
              {priceLabel}
            </text>
            <text
              x={16}
              y={PAD.top + PLOT_H / 2}
              textAnchor="middle"
              fontSize="11"
              fontWeight="600"
              fill="var(--text-primary)"
              transform={`rotate(-90 16 ${PAD.top + PLOT_H / 2})`}
            >
              {quantityLabel}
            </text>

            <path d={pathParts.join(" ")} fill="none" stroke="var(--accent-primary-graphic)" strokeWidth={2.25} />

            {clearingNum !== null && Number.isFinite(clearingNum) && (
              <line
                x1={toX(clearingNum)}
                x2={toX(clearingNum)}
                y1={PAD.top}
                y2={SVG_H - PAD.bottom}
                stroke="var(--status-success-graphic)"
                strokeWidth={2}
                strokeDasharray="4 4"
              />
            )}

            {parsed.map((st) => (
              <circle
                key={st.idx}
                cx={toX(st.p)}
                cy={toY(st.q)}
                r={hoveredIdx === st.idx ? 5.5 : 4}
                fill="var(--accent-primary-graphic)"
                stroke="var(--bg-surface)"
                strokeWidth={1.5}
                role="button"
                tabIndex={0}
                onMouseEnter={() => setHoveredIdx(st.idx)}
                onMouseLeave={() => setHoveredIdx(null)}
                onFocus={() => setHoveredIdx(st.idx)}
                onBlur={() => setHoveredIdx(null)}
                aria-label={`Price threshold ${st.priceThreshold}, cumulative quantity ${st.cumulativeQuantity}`}
              />
            ))}
          </svg>
          <figcaption className="mt-2 text-xs text-[var(--text-muted)]">{caption}</figcaption>
        </figure>
      </TabsContent>

      <TabsContent value="table">
        <DataTable
          caption={caption}
          columns={tableCols}
          rows={steps}
          rowKey={(r, i) => `${r.priceThreshold}-${i}`}
        />
      </TabsContent>
    </Tabs>
  );
}
