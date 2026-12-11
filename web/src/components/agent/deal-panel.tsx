"use client";

import * as React from "react";
import { AnimatePresence, motion, useReducedMotion } from "framer-motion";
import { Mail, MessageCircle, Send, Star, TriangleAlert } from "lucide-react";
import { AnimatedNumber, TickingNumber } from "@/components/motion";
import { useAgentT } from "@/lib/i18n/agent";
import { cn, formatUZS } from "@/lib/utils";
import { DealGlobe } from "./deal-globe";
import { StepTracker } from "./step-tracker";
import { bestPrice, offerCount, savings, type DealState, type SupplierRow } from "./deal-model";

const fmtInt = (n: number) => String(Math.round(n));
const fmtMoney = (n: number) => formatUZS(n);

const CHANNEL_ICON = { telegram: Send, email: Mail, platform: MessageCircle } as const;

/** The live right-hand panel: steps, counters, globe and supplier cards that fly in as replies arrive. */
export function DealPanel({
  deal,
  selected,
  onSelect,
  className,
}: {
  deal: DealState;
  selected?: string | null;
  onSelect?: (supplierId: string) => void;
  className?: string;
}) {
  const { g } = useAgentT();
  const best = bestPrice(deal);
  const perUnitLabel = g.live.per[deal.unit] ?? g.panel.perUnit;
  const curLabel = deal.currency === "UZS" ? g.panel.sum : deal.currency;
  const saved = savings(deal);
  const routes = React.useMemo(
    () => deal.suppliers.map((s) => ({ id: s.id, from: s.at, pulse: s.pulse, muted: s.status === "declined" || s.status === "outside" })),
    [deal.suppliers],
  );
  const started = deal.messages.length > 0;

  return (
    <section className={cn("glass flex flex-col gap-5 rounded-[var(--radius-card)] p-4 sm:p-5", className)} aria-label={g.panel.title}>
      <header className="flex items-center justify-between gap-3">
        <h2 className="font-display text-h3 text-fg">{g.panel.title}</h2>
        <span
          className={cn(
            "rounded-full px-2.5 py-1 text-caption font-medium",
            deal.stage === "awaiting_approval" ? "bg-success-soft text-success" : "bg-accent-soft text-accent-ink",
          )}
          aria-live="polite"
        >
          {deal.paused ? g.live.paused : g.stages[deal.stage]}
        </span>
      </header>

      <div className="grid grid-cols-[8.5rem_minmax(0,1fr)] items-center gap-3 sm:grid-cols-[10rem_minmax(0,1fr)]">
        <DealGlobe routes={routes} label={g.panel.title} />
        <div className="grid gap-2">
          <div className="grid grid-cols-2 gap-2">
            <Counter label={g.panel.contacted} value={deal.suppliers.length} />
            <Counter label={g.panel.offers} value={offerCount(deal)} />
          </div>
          <Counter label={g.panel.saved} value={saved} money tone="success" sum={curLabel} />
        </div>
      </div>

      <StepTracker deal={deal} />

      {best != null && (
        <div className="flex items-baseline justify-between gap-3 rounded-xl bg-sunken px-3 py-2.5">
          <span className="text-caption text-muted">
            {g.panel.best} · {perUnitLabel}
          </span>
          <span className="shrink-0 whitespace-nowrap font-display text-h3 text-fg">
            <TickingNumber value={best} format={fmtMoney} duration={0.8} /> <span className="text-ui text-faint">{curLabel}</span>
          </span>
        </div>
      )}

      <div className="flex flex-col gap-2">
        {!started && <p className="rounded-xl border border-dashed border-hairline-strong px-3 py-6 text-center text-ui text-faint">{g.panel.empty}</p>}
        <AnimatePresence initial={false}>
          {deal.suppliers.map((s, i) => (
            <SupplierCard key={s.id} s={s} index={i} isBest={deal.rec?.best === s.id} selected={selected === s.id} onSelect={onSelect} />
          ))}
        </AnimatePresence>
      </div>
    </section>
  );
}

function Counter({ label, value, money, tone, sum }: { label: string; value: number; money?: boolean; tone?: "success"; sum?: string }) {
  return (
    <div className="min-w-0 rounded-xl border border-hairline px-2.5 py-2">
      <div className="truncate text-caption text-faint">{label}</div>
      <div className={cn("truncate font-display text-h3", tone === "success" && value > 0 ? "text-success" : "text-fg")}>
        <AnimatedNumber value={value} format={money ? fmtMoney : fmtInt} duration={money ? 1.2 : 0.5} />
        {money && sum ? <span className="ml-1 font-sans text-caption text-faint">{sum}</span> : null}
      </div>
    </div>
  );
}

function SupplierCard({
  s,
  index,
  isBest,
  selected,
  onSelect,
}: {
  s: SupplierRow;
  index: number;
  isBest: boolean;
  selected?: boolean;
  onSelect?: (id: string) => void;
}) {
  const { g } = useAgentT();
  const reduce = useReducedMotion();
  const Icon = CHANNEL_ICON[s.channel] ?? MessageCircle;
  const dropped = s.firstPrice != null && s.unitPrice != null && s.unitPrice < s.firstPrice;
  const status =
    s.status === "contacted" ? g.panel.waiting : s.status === "declined" ? g.panel.declined : s.status === "outside" ? g.panel.outside : s.status === "negotiating" ? g.panel.negotiating : g.panel.replied;
  const muted = s.status === "declined" || s.status === "outside";

  return (
    <motion.article
      layout={!reduce}
      initial={reduce ? false : { opacity: 0, x: 40, scale: 0.96, filter: "blur(6px)" }}
      animate={{ opacity: 1, x: 0, scale: 1, filter: "blur(0px)" }}
      transition={{ type: "spring", stiffness: 260, damping: 26, delay: reduce ? 0 : Math.min(index, 3) * 0.04 }}
      className={cn(
        "relative rounded-xl border px-3 py-2.5 transition-colors",
        isBest ? "border-[color-mix(in_oklab,var(--success)_55%,transparent)] bg-success-soft" : "border-hairline bg-[var(--surface-1)]",
        muted && "opacity-70",
        onSelect && "cursor-pointer hover:border-hairline-strong",
        selected && "ring-2 ring-[var(--accent)]",
      )}
      {...(onSelect && {
        role: "button",
        tabIndex: 0,
        "aria-pressed": !!selected,
        onClick: () => onSelect(s.id),
        onKeyDown: (e: React.KeyboardEvent) => {
          if (e.key === "Enter" || e.key === " ") {
            e.preventDefault();
            onSelect(s.id);
          }
        },
      })}
    >
      <div className="flex items-start gap-2.5">
        <span className="mt-0.5 grid size-7 shrink-0 place-items-center rounded-lg bg-sunken text-[10px] font-semibold tracking-wide text-muted" aria-hidden>
          {s.country}
        </span>
        <div className="min-w-0 flex-1">
          <div className="flex items-center justify-between gap-2">
            <h3 className="flex min-w-0 items-center gap-1 text-ui font-medium text-fg">
              <span className="truncate">{s.name}</span>
              {s.preferred ? <Star className="size-3.5 shrink-0 fill-current text-accent-ink" aria-label={g.p2.preferredBadge} /> : null}
            </h3>
            {s.unitPrice != null ? (
              <span className={cn("num shrink-0 text-ui font-semibold", muted ? "text-faint" : dropped ? "text-success" : "text-fg")}>
                <TickingNumber value={s.unitPrice} format={fmtMoney} duration={0.9} />
              </span>
            ) : (
              <span className="flex shrink-0 gap-1" aria-hidden>
                {[0, 1, 2].map((d) => (
                  <motion.span
                    key={d}
                    className="size-1.5 rounded-full bg-faint"
                    animate={reduce ? undefined : { opacity: [0.25, 1, 0.25] }}
                    transition={{ duration: 1.2, repeat: Infinity, delay: d * 0.2 }}
                  />
                ))}
              </span>
            )}
          </div>
          <div className="mt-0.5 flex items-center justify-between gap-2 text-caption text-faint">
            <span className="flex min-w-0 items-center gap-1.5 truncate">
              <Icon className="size-3 shrink-0" aria-label={g.channels[s.channel] ?? s.channel} />
              <span className="truncate">
                {s.city} · {s.days != null ? g.panel.days(s.days) : status}
              </span>
            </span>
            {dropped ? (
              <span className="num shrink-0 line-through decoration-1">{formatUZS(s.firstPrice!)}</span>
            ) : (
              s.unitPrice != null && <span className="shrink-0">{status}</span>
            )}
          </div>
          {s.track && s.track.delivered > 0 ? (
            <p className="num mt-1 text-caption text-faint">{g.p2.track(s.track.orders, Math.round((100 * s.track.on_time) / s.track.delivered))}</p>
          ) : null}
          {s.note && (
            <p className={cn("mt-1.5 flex items-start gap-1.5 text-caption", s.status === "outside" ? "text-warning" : "text-faint")}>
              {s.status === "outside" && <TriangleAlert className="mt-px size-3 shrink-0" aria-hidden />}
              {s.note}
            </p>
          )}
        </div>
      </div>
    </motion.article>
  );
}
