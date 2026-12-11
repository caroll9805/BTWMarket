"use client";

import * as React from "react";
import { Area, CartesianGrid, ComposedChart, Line, ReferenceArea, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { fmtDate, fmtNum, useI18n } from "@/lib/i18n";

export type Series = {
  key: string;
  label: string;
  color: string;
  width?: number;
  dashed?: boolean;
  muted?: boolean; // context lines: thin, low-contrast, not in the legend
  area?: boolean; // gradient fill under the line
};

type Row = Record<string, number | string | null | undefined> & { day: string };

/**
 * Multi-series time chart: one y-axis, 2px lines, gradient fill for the primary series,
 * optional p25–p75 band and highlighted window. Legend for ≥2 labeled series; crosshair tooltip.
 */
export function SeriesChart({
  data,
  series,
  height = 280,
  band,
  highlight,
  baseline,
  format = (v) => fmtNum(v),
}: {
  data: Row[];
  series: Series[];
  height?: number;
  band?: { low: string; high: string; color: string };
  highlight?: { from: string; to: string };
  baseline?: number;
  format?: (v: number) => string;
}) {
  const { locale } = useI18n();
  const id = React.useId().replace(/:/g, "");
  const legend = series.filter((s) => !s.muted);
  const bandData: Record<string, unknown>[] = band ? data.map((d) => ({ ...d, __band: [d[band.low], d[band.high]] })) : data;

  return (
    <div>
      {legend.length >= 2 ? (
        <ul className="mb-3 flex flex-wrap gap-x-4 gap-y-1 text-caption text-muted">
          {legend.map((s) => (
            <li key={s.key} className="inline-flex items-center gap-1.5">
              <span className="h-0.5 w-4 rounded-full" style={{ background: s.color, opacity: s.dashed ? 0.7 : 1 }} aria-hidden />
              {s.label}
            </li>
          ))}
        </ul>
      ) : null}
      <div style={{ height }} className="w-full">
        <ResponsiveContainer width="100%" height="100%">
          <ComposedChart data={bandData} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
            <defs>
              {series
                .filter((s) => s.area)
                .map((s) => (
                  <linearGradient key={s.key} id={`g-${id}-${s.key}`} x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor={s.color} stopOpacity={0.28} />
                    <stop offset="100%" stopColor={s.color} stopOpacity={0} />
                  </linearGradient>
                ))}
            </defs>
            <CartesianGrid vertical={false} stroke="var(--chart-grid)" />
            <XAxis
              dataKey="day"
              tickFormatter={(d: string) => fmtDate(d, locale)}
              tick={{ fill: "var(--fg-faint)", fontSize: 12 }}
              tickLine={false}
              axisLine={false}
              minTickGap={40}
            />
            <YAxis
              domain={["auto", "auto"]}
              tick={{ fill: "var(--fg-faint)", fontSize: 12 }}
              tickLine={false}
              axisLine={false}
              tickFormatter={(v: number) => format(v)}
              width={64}
            />
            {highlight ? <ReferenceArea x1={highlight.from} x2={highlight.to} fill="var(--critical)" fillOpacity={0.07} stroke="none" ifOverflow="extendDomain" /> : null}
            {baseline !== undefined ? <ReferenceLine y={baseline} stroke="var(--hairline-strong)" strokeDasharray="4 4" /> : null}
            {band ? <Area dataKey="__band" stroke="none" fill={band.color} fillOpacity={0.12} isAnimationActive={false} activeDot={false} /> : null}
            <Tooltip
              cursor={{ stroke: "var(--hairline-strong)", strokeWidth: 1 }}
              content={({ active, payload, label }) => {
                if (!active || !payload?.length) return null;
                const rows = payload.filter((p) => p.dataKey !== "__band" && p.value != null && !series.find((s) => s.key === p.dataKey)?.muted);
                return (
                  <div className="glass-strong min-w-40 rounded-xl !bg-[var(--bg-elevated)] px-3 py-2 text-caption shadow-xl">
                    <div className="text-faint">{fmtDate(String(label), locale, { year: true })}</div>
                    {rows.map((p) => {
                      const s = series.find((x) => x.key === p.dataKey);
                      return (
                        <div key={String(p.dataKey)} className="mt-1 flex items-center gap-2">
                          <span className="size-2 rounded-full" style={{ background: s?.color }} aria-hidden />
                          <span className="text-muted">{s?.label}</span>
                          <span className="num ml-auto pl-3 font-medium text-fg">{format(Number(p.value))}</span>
                        </div>
                      );
                    })}
                  </div>
                );
              }}
            />
            {series.map((s) =>
              s.area ? (
                <Area
                  key={s.key}
                  type="monotone"
                  dataKey={s.key}
                  stroke={s.color}
                  strokeWidth={s.width ?? 2}
                  fill={`url(#g-${id}-${s.key})`}
                  connectNulls
                  dot={false}
                  activeDot={{ r: 4.5, stroke: "var(--bg-elevated)", strokeWidth: 2, fill: s.color }}
                  animationDuration={700}
                />
              ) : (
                <Line
                  key={s.key}
                  type="monotone"
                  dataKey={s.key}
                  stroke={s.color}
                  strokeWidth={s.width ?? (s.muted ? 1 : 2)}
                  strokeOpacity={s.muted ? 0.35 : 1}
                  strokeDasharray={s.dashed ? "5 4" : undefined}
                  connectNulls
                  dot={false}
                  activeDot={s.muted ? false : { r: 4, stroke: "var(--bg-elevated)", strokeWidth: 2, fill: s.color }}
                  isAnimationActive={!s.muted}
                  animationDuration={700}
                />
              ),
            )}
          </ComposedChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}
