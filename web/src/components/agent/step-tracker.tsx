"use client";

import * as React from "react";
import { motion, useReducedMotion } from "framer-motion";
import { Check } from "lucide-react";
import { useAgentT } from "@/lib/i18n/agent";
import { cn } from "@/lib/utils";
import type { DealState } from "./deal-model";

const ORDER = ["understanding", "searching", "contacting", "negotiating", "ready"] as const;

/** Which of the five visible steps the deal is on (5 = all done). */
export function stepIndex(stage: DealState["stage"]): number {
  switch (stage) {
    case "draft":
    case "clarifying":
      return 0;
    case "sourcing":
      return 1;
    case "contacting":
      return 2;
    case "negotiating":
      return 3;
    case "offers_ready":
    case "awaiting_approval":
      return 4;
    default:
      return 5;
  }
}

/** Understanding → Searching N suppliers in C countries → Contacting → Negotiating → Ready. */
export function StepTracker({ deal, className }: { deal: DealState; className?: string }) {
  const { g } = useAgentT();
  const reduce = useReducedMotion();
  const cur = deal.messages.length === 0 ? -1 : stepIndex(deal.stage);
  const contacted = deal.suppliers.length;
  const label = (k: (typeof ORDER)[number], i: number) => {
    if (k === "searching" && deal.searched) return (i < cur ? g.steps.searched : g.steps.searching)(deal.searched.suppliers, deal.searched.countries);
    if (k === "searching") return g.stages.sourcing;
    if (k === "contacting") return contacted ? (i < cur ? g.steps.contacted : g.steps.contacting)(contacted) : g.stages.contacting;
    return g.steps[k];
  };

  return (
    <ol className={cn("relative space-y-0", className)} aria-label={g.panel.title}>
      {ORDER.map((k, i) => {
        const done = i < cur || (i === 4 && cur >= 4);
        const active = i === cur && !done;
        return (
          <li key={k} className="relative flex gap-3 pb-3 last:pb-0" aria-current={active ? "step" : undefined}>
            {i < ORDER.length - 1 && (
              <span aria-hidden className="absolute left-[11px] top-6 h-[calc(100%-1.25rem)] w-px bg-hairline">
                <motion.span
                  className="block w-px origin-top bg-[var(--accent)]"
                  initial={false}
                  animate={{ height: i < cur ? "100%" : "0%" }}
                  transition={{ duration: reduce ? 0 : 0.6, ease: [0.16, 1, 0.3, 1] }}
                />
              </span>
            )}
            <span
              className={cn(
                "relative z-10 grid size-6 shrink-0 place-items-center rounded-full border text-[11px] font-medium transition-colors",
                done && "border-transparent bg-[var(--accent)] text-[var(--accent-fg)]",
                active && "border-[var(--accent)] text-accent-ink",
                !done && !active && "border-hairline-strong text-faint",
              )}
            >
              {done ? <Check className="size-3.5" aria-hidden /> : i + 1}
              {active && !reduce && (
                <motion.span
                  aria-hidden
                  className="absolute inset-0 rounded-full border border-[var(--accent)]"
                  animate={{ scale: [1, 1.7], opacity: [0.7, 0] }}
                  transition={{ duration: 1.4, repeat: Infinity, ease: "easeOut" }}
                />
              )}
            </span>
            <span className={cn("min-w-0 pt-0.5 text-ui", done ? "text-muted" : active ? "font-medium text-fg" : "text-faint")}>
              {active && !reduce ? <span className="shimmer-text">{label(k, i)}</span> : label(k, i)}
            </span>
          </li>
        );
      })}
    </ol>
  );
}
