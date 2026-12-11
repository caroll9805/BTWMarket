"use client";

import * as React from "react";
import { AnimatePresence, motion, useReducedMotion } from "framer-motion";
import { Bot, Hand, Languages, Pause } from "lucide-react";
import { useAgentT } from "@/lib/i18n/agent";
import { cn } from "@/lib/utils";
import type { DealState } from "./deal-model";

/** Agent ↔ supplier transcript, translated into the buyer's language; the original is one tap away. */
export function NegotiationTimeline({
  deal,
  supplierId,
  onPause,
  onTakeOver,
  className,
}: {
  deal: DealState;
  supplierId: string;
  onPause?: () => void;
  onTakeOver?: () => void;
  className?: string;
}) {
  const { g, locale } = useAgentT();
  const reduce = useReducedMotion();
  const s = deal.suppliers.find((x) => x.id === supplierId);
  const items = deal.timeline.filter((t) => t.supplierId === supplierId);
  const [showOriginal, setShowOriginal] = React.useState(false);
  const translated = items.some((t) => t.lang !== locale);

  return (
    <section className={cn("glass rounded-[var(--radius-card)] p-4 sm:p-5", className)} aria-label={g.timeline.title}>
      <header className="flex flex-wrap items-center justify-between gap-2">
        <div className="min-w-0">
          <h3 className="font-display text-body text-fg">{g.timeline.title}</h3>
          <p className="truncate text-caption text-faint">{s ? `${s.name} · ${g.channels[s.channel] ?? s.channel}` : "—"}</p>
        </div>
        <div className="flex items-center gap-1">
          {translated && (
            <button
              type="button"
              onClick={() => setShowOriginal((v) => !v)}
              aria-pressed={showOriginal}
              className="inline-flex h-8 items-center gap-1.5 rounded-lg px-2.5 text-caption text-muted transition-colors hover:bg-sunken hover:text-fg"
            >
              <Languages className="size-3.5" aria-hidden />
              {showOriginal ? g.timeline.translated : g.timeline.original}
            </button>
          )}
          {onPause && (
            <button
              type="button"
              onClick={onPause}
              className="inline-flex h-8 items-center gap-1.5 rounded-lg px-2.5 text-caption text-muted transition-colors hover:bg-sunken hover:text-fg"
            >
              <Pause className="size-3.5" aria-hidden />
              {g.timeline.pause}
            </button>
          )}
          {onTakeOver && (
            <button
              type="button"
              onClick={onTakeOver}
              className="inline-flex h-8 items-center gap-1.5 rounded-lg px-2.5 text-caption text-muted transition-colors hover:bg-sunken hover:text-fg"
            >
              <Hand className="size-3.5" aria-hidden />
              {g.timeline.takeOver}
            </button>
          )}
        </div>
      </header>

      <ol className="relative mt-4 space-y-3 before:absolute before:bottom-2 before:left-[13px] before:top-2 before:w-px before:bg-hairline">
        <AnimatePresence initial={false}>
          {items.map((t) => {
            const agent = t.from === "agent";
            return (
              <motion.li
                key={t.id}
                initial={reduce ? false : { opacity: 0, y: 8 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.4, ease: [0.16, 1, 0.3, 1] }}
                className="relative flex gap-3"
              >
                <span
                  className={cn(
                    "relative z-10 mt-1 grid size-7 shrink-0 place-items-center rounded-full border text-[10px] font-semibold",
                    agent ? "border-[var(--accent)] bg-accent-soft text-accent-ink" : "border-hairline-strong bg-[var(--bg-elevated)] text-muted",
                  )}
                  aria-hidden
                >
                  {agent ? <Bot className="size-3.5" /> : s?.country}
                </span>
                <div className={cn("min-w-0 flex-1 rounded-xl px-3 py-2", agent ? "bg-accent-soft" : "bg-sunken")}>
                  <div className="flex flex-wrap items-center gap-x-2 gap-y-0.5 text-caption text-faint">
                    <span>{agent ? g.timeline.agentSide : s?.name}</span>
                    {agent && t.tactic && g.p2.tactic[t.tactic] ? (
                      <span className="rounded-full border border-[color-mix(in_oklab,var(--accent)_35%,transparent)] px-1.5 py-px text-[11px] leading-4 text-accent-ink">
                        {g.p2.tactic[t.tactic]}
                      </span>
                    ) : null}
                  </div>
                  <p className="mt-0.5 text-ui text-fg" lang={showOriginal ? t.lang : locale}>
                    {showOriginal && t.original ? t.original : t.text}
                  </p>
                </div>
              </motion.li>
            );
          })}
        </AnimatePresence>
      </ol>
    </section>
  );
}
