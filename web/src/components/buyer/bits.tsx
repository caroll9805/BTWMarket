"use client";

import * as React from "react";
import { motion } from "framer-motion";
import { Check } from "lucide-react";
import { Badge } from "@/components/ui/primitives";
import { fmtNum } from "@/lib/i18n";
import { useAppT } from "@/lib/i18n/app";
import { cn } from "@/lib/utils";

/** Which of the six route stops a workflow status belongs to. */
export function stopIndex(status: string): number {
  if (status === "draft") return 0;
  if (["requirements_approved", "sourcing", "supplier_contacted"].includes(status)) return 1;
  if (["negotiation", "quotations_received", "awaiting_buyer_selection"].includes(status)) return 2;
  if (["contract_preparation", "awaiting_signature"].includes(status)) return 3;
  if (["awaiting_payment", "payment_confirmed"].includes(status)) return 4;
  return 5;
}

const NEEDS_BUYER = new Set(["draft", "awaiting_buyer_selection", "awaiting_signature", "awaiting_payment", "delivered"]);

export function ReqStatus({ status }: { status: string }) {
  const { a } = useAppT();
  const label = (a.status as Record<string, string>)[status] ?? status;
  const tone = status === "cancelled" || status === "disputed" ? "critical" : status === "completed" ? "success" : NEEDS_BUYER.has(status) ? "warning" : "accent";
  return (
    <Badge tone={tone}>
      <span className="size-1.5 rounded-full bg-current" aria-hidden /> {label}
    </Badge>
  );
}

/**
 * The order as a route with six stops (the brand's signature element): finished legs solid,
 * the rest dashed; a saffron-like amber stop means it's the buyer's turn.
 */
export function RouteStepper({ status, compact = false }: { status: string; compact?: boolean }) {
  const { a } = useAppT();
  const cur = stopIndex(status);
  const buyerTurn = NEEDS_BUYER.has(status);
  const cancelled = status === "cancelled";
  return (
    <ol className="flex items-start" aria-label="progress">
      {a.stops.map((label, i) => {
        const done = i < cur || status === "completed";
        const here = i === cur && status !== "completed";
        return (
          <li key={label} className="relative flex flex-1 flex-col items-center last:flex-none" aria-current={here ? "step" : undefined}>
            <div className="flex w-full items-center">
              <motion.span
                initial={{ scale: 0.6, opacity: 0 }}
                animate={{ scale: 1, opacity: 1 }}
                transition={{ delay: i * 0.05, type: "spring", stiffness: 380, damping: 24 }}
                className={cn(
                  "relative z-10 grid size-6 shrink-0 place-items-center rounded-full border text-[10px] font-semibold",
                  cancelled ? "border-hairline-strong text-faint" : done ? "border-transparent bg-success text-[var(--bg)]" : here ? (buyerTurn ? "border-transparent bg-warning text-[var(--bg)]" : "border-transparent bg-accent text-accent-fg") : "border-hairline-strong bg-[var(--bg)] text-faint",
                )}
              >
                {done ? <Check className="size-3.5" /> : i + 1}
                {here && !cancelled ? <span className="absolute inset-0 rounded-full" style={{ animation: "pulse-ring 2s ease-out infinite", background: buyerTurn ? "var(--warning)" : "var(--accent)" }} /> : null}
              </motion.span>
              {i < a.stops.length - 1 ? (
                <span className={cn("mx-1 h-0.5 flex-1 rounded-full", done ? "bg-success" : "bg-[repeating-linear-gradient(90deg,var(--hairline-strong)_0_6px,transparent_6px_10px)]")} aria-hidden />
              ) : null}
            </div>
            {!compact ? (
              <span className={cn("mt-2 hidden w-24 -translate-x-[calc(50%-12px)] self-start text-center text-caption sm:block", here ? "font-medium text-fg" : "text-faint")}>{label}</span>
            ) : null}
          </li>
        );
      })}
    </ol>
  );
}

/** "318 000 so'm" / "23.90 USD": tabular, grouped, decimals only when needed. */
export function money(v: string | number | null | undefined, currency?: string | null, som = "soʻm") {
  if (v === null || v === undefined || v === "") return "—";
  const n = typeof v === "number" ? v : Number(v);
  if (Number.isNaN(n)) return String(v);
  const digits = currency === "UZS" || Math.abs(n) >= 1000 ? 0 : 2;
  const cur = currency === "UZS" ? som : (currency ?? "");
  return `${fmtNum(n, digits)}${cur ? ` ${cur}` : ""}`;
}

export function Flag({ country }: { country: string | null | undefined }) {
  if (!country || country.length !== 2) return null;
  const flag = String.fromCodePoint(...country.toUpperCase().split("").map((c) => 0x1f1e6 + c.charCodeAt(0) - 65));
  return (
    <span className="inline-flex items-center gap-1 text-caption text-faint" title={country}>
      <span aria-hidden>{flag}</span>
      {country}
    </span>
  );
}

export function ScoreBar({ value, className }: { value: number; className?: string }) {
  return (
    <div className={cn("h-1.5 w-full overflow-hidden rounded-full bg-sunken", className)} role="meter" aria-valuenow={Math.round(value * 100)} aria-valuemin={0} aria-valuemax={100}>
      <motion.div className="h-full rounded-full bg-[var(--chart-1)]" initial={{ width: 0 }} whileInView={{ width: `${Math.max(3, value * 100)}%` }} viewport={{ once: true }} transition={{ duration: 0.8, ease: [0.16, 1, 0.3, 1] }} />
    </div>
  );
}
