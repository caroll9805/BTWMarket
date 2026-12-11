"use client";

import * as React from "react";
import * as Tooltip from "@radix-ui/react-tooltip";
import { motion } from "framer-motion";
import { fmtPct, useI18n } from "@/lib/i18n";
import { cn } from "@/lib/utils";

export type MapRegion = { id: string; name: string; short: string; col: number; row: number; gap: number | null; status?: string; extra?: string };

/**
 * Uzbekistan's 14 regions as a tile cartogram: every region gets equal visual weight, so the small,
 * populous Fergana Valley stays readable. Diverging scale around 0: cheaper (cyan) ← grey → pricier (pink).
 * Regions with an open case get a severity ring.
 * TODO(phase-2): add a geographic choropleth view from ADM1 GeoJSON alongside this one.
 */
function fill(v: number | null) {
  if (v === null) return "var(--surface-sunken)";
  if (v <= -3) return "var(--div-neg-2)";
  if (v < -1) return "var(--div-neg-1)";
  if (v <= 1) return "var(--div-mid)";
  if (v < 3) return "var(--div-pos-1)";
  if (v < 6) return "var(--div-pos-2)";
  return "var(--div-pos-3)";
}
const inkOn = (v: number | null) => (v !== null && (v >= 6 || v <= -3) ? "#ffffff" : "var(--fg)");
const RING: Record<string, string> = { critical: "var(--critical)", warning: "var(--warning)", info: "var(--accent-ink)" };

export function RegionTileMap({
  regions,
  selected,
  onSelect,
  metricLabel,
}: {
  regions: MapRegion[];
  selected?: string | null;
  onSelect?: (id: string) => void;
  metricLabel?: string;
}) {
  const { m } = useI18n();
  const cols = Math.max(...regions.map((r) => r.col)) + 1;
  const rows = Math.max(...regions.map((r) => r.row)) + 1;

  return (
    <div>
      <div
        className="grid gap-1.5 sm:gap-2"
        style={{ gridTemplateColumns: `repeat(${cols}, minmax(0, 1fr))`, gridTemplateRows: `repeat(${rows}, auto)` }}
        role="group"
        aria-label={metricLabel ?? m.monitor.regionMap}
      >
        {regions.map((r, i) => {
          const ring = r.status && r.status !== "ok" ? RING[r.status] : undefined;
          return (
            <Tooltip.Root key={r.id}>
              <Tooltip.Trigger asChild>
                <motion.button
                  type="button"
                  initial={{ opacity: 0, scale: 0.85 }}
                  whileInView={{ opacity: 1, scale: 1 }}
                  viewport={{ once: true }}
                  transition={{ delay: i * 0.025, type: "spring", stiffness: 300, damping: 22 }}
                  whileHover={{ scale: 1.06 }}
                  onClick={() => onSelect?.(r.id)}
                  aria-pressed={onSelect ? selected === r.id : undefined}
                  className={cn(
                    "relative flex aspect-square flex-col items-center justify-center rounded-lg ring-1 ring-inset ring-[var(--hairline)] sm:rounded-xl",
                    onSelect ? "cursor-pointer" : "cursor-default",
                    selected === r.id && "outline-2 outline-offset-2 outline-[var(--accent)] [outline-style:solid]",
                  )}
                  style={{ gridColumn: r.col + 1, gridRow: r.row + 1, background: fill(r.gap), color: inkOn(r.gap), boxShadow: ring ? `inset 0 0 0 2px ${ring}` : undefined }}
                  aria-label={`${r.name}: ${r.gap === null ? "—" : fmtPct(r.gap)}`}
                >
                  <span className="text-[9px] font-semibold tracking-wide sm:text-caption">{r.short}</span>
                  <span className="num hidden text-[11px] opacity-90 sm:block">{r.gap === null ? "—" : fmtPct(r.gap, Math.abs(r.gap) >= 10 ? 0 : 1)}</span>
                  {ring ? <span className="absolute right-1 top-1 size-1.5 rounded-full" style={{ background: ring }} aria-hidden /> : null}
                </motion.button>
              </Tooltip.Trigger>
              <Tooltip.Portal>
                <Tooltip.Content sideOffset={6} className="glass-strong z-50 rounded-xl !bg-[var(--bg-elevated)] px-3 py-2 text-caption shadow-xl">
                  <div className="font-medium text-fg">{r.name}</div>
                  <div className="num text-muted">
                    {r.gap === null ? m.monitor.noData : `${fmtPct(r.gap)} ${metricLabel ?? m.monitor.vsNational}`}
                  </div>
                  {r.extra ? <div className="num text-faint">{r.extra}</div> : null}
                </Tooltip.Content>
              </Tooltip.Portal>
            </Tooltip.Root>
          );
        })}
      </div>
      <div className="mt-4 flex flex-wrap items-center gap-x-3 gap-y-1 text-caption text-faint">
        <span>
          {m.monitor.cheaper} <span className="num">≤ −3%</span>
        </span>
        <div className="flex overflow-hidden rounded-full ring-1 ring-inset ring-[var(--hairline)]">
          {[-4, -2, 0, 2, 4, 7].map((g) => (
            <span key={g} className="h-2 w-6 sm:w-8" style={{ background: fill(g) }} />
          ))}
        </div>
        <span>
          <span className="num">≥ +6%</span> {m.monitor.pricier}
        </span>
      </div>
    </div>
  );
}
