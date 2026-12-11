"use client";

import * as React from "react";
import { Area, AreaChart, CartesianGrid, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { IndexPoint } from "@/lib/demo-data";

// Intl's uz-UZ short months render as "M09"; spell them out instead.
const UZ_MONTHS = ["yan", "fev", "mar", "apr", "may", "iyn", "iyl", "avg", "sen", "okt", "noy", "dek"];
const fmtDate = (iso: string) => {
  const d = new Date(iso);
  return `${d.getUTCDate()} ${UZ_MONTHS[d.getUTCMonth()]}`;
};

function ChartTooltip({ active, payload }: { active?: boolean; payload?: { payload: IndexPoint }[] }) {
  if (!active || !payload?.length) return null;
  const p = payload[0].payload;
  const delta = p.value - 100;
  return (
    <div className="glass-strong rounded-xl !bg-[var(--bg-elevated)] px-3 py-2 text-caption shadow-xl">
      <div className="text-faint">{fmtDate(p.date)}</div>
      <div className="num mt-0.5 text-ui font-semibold text-fg">{p.value.toFixed(2)}</div>
      <div className="num text-muted">{delta >= 0 ? "+" : "−"}{Math.abs(delta).toFixed(2)} pts vs base</div>
    </div>
  );
}

/** Single-series index chart: 2px line, gradient fill, crosshair tooltip, base=100 reference. */
export function IndexAreaChart({ data, height = 240 }: { data: IndexPoint[]; height?: number }) {
  const id = React.useId().replace(/:/g, "");
  return (
    <div style={{ height }} className="w-full">
      <ResponsiveContainer width="100%" height="100%">
        <AreaChart data={data} margin={{ top: 8, right: 4, bottom: 0, left: -18 }}>
          <defs>
            <linearGradient id={`fill-${id}`} x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="var(--chart-1)" stopOpacity={0.35} />
              <stop offset="100%" stopColor="var(--chart-1)" stopOpacity={0} />
            </linearGradient>
          </defs>
          <CartesianGrid vertical={false} stroke="var(--chart-grid)" />
          <XAxis
            dataKey="date"
            tickFormatter={fmtDate}
            tick={{ fill: "var(--fg-faint)", fontSize: 12 }}
            tickLine={false}
            axisLine={false}
            minTickGap={48}
          />
          <YAxis
            domain={["dataMin - 1", "dataMax + 1"]}
            tick={{ fill: "var(--fg-faint)", fontSize: 12 }}
            tickLine={false}
            axisLine={false}
            tickFormatter={(v: number) => v.toFixed(0)}
            width={48}
          />
          <ReferenceLine y={100} stroke="var(--hairline-strong)" strokeDasharray="4 4" />
          <Tooltip
            content={<ChartTooltip />}
            cursor={{ stroke: "var(--hairline-strong)", strokeWidth: 1 }}
          />
          <Area
            type="monotone"
            dataKey="value"
            stroke="var(--chart-1)"
            strokeWidth={2}
            fill={`url(#fill-${id})`}
            activeDot={{ r: 5, stroke: "var(--bg-elevated)", strokeWidth: 2, fill: "var(--chart-1)" }}
            animationDuration={900}
          />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  );
}
