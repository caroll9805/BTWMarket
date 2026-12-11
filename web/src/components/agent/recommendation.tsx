"use client";

import * as React from "react";
import { motion, useReducedMotion } from "framer-motion";
import { Check, CircleAlert, ShieldCheck, Sparkles, Star } from "lucide-react";
import { TickingNumber } from "@/components/motion";
import { useAgentT } from "@/lib/i18n/agent";
import { cn, formatUZS } from "@/lib/utils";
import { savings, type DealState } from "./deal-model";

const fmtMoney = (n: number) => formatUZS(n);

/** Best offer large and clear, savings in emerald, two alternatives, risks, and one big Approve. */
export function RecommendationCard({
  deal,
  onApprove,
  onChange,
  busy,
  className,
}: {
  deal: DealState;
  onApprove?: () => void;
  onChange?: () => void;
  busy?: boolean;
  className?: string;
}) {
  const { g, locale } = useAgentT();
  const reduce = useReducedMotion();
  if (!deal.rec) return null;
  const byId = (id: string) => deal.suppliers.find((s) => s.id === id);
  const best = byId(deal.rec.best);
  if (!best || best.unitPrice == null) return null;
  const alternatives = deal.rec.alternatives.map(byId).filter((a): a is NonNullable<typeof a> => !!a && a.unitPrice != null);
  const saved = savings(deal);
  const perUnitLabel = g.live.per[deal.unit] ?? g.panel.perUnit;
  const curLabel = deal.currency === "UZS" ? g.panel.sum : deal.currency;
  const budget = deal.budgetUnit * deal.quantity;
  const pct = new Intl.NumberFormat(locale === "ru" ? "ru-RU" : locale === "en" ? "en-GB" : "uz-UZ", { maximumFractionDigits: 1 }).format(
    budget ? (saved / budget) * 100 : 0,
  );
  const payment = best.payment ? (g.demo.payments[best.payment] ?? best.payment) : best.deposit ? `${best.deposit}%` : "—";

  return (
    <motion.section
      initial={reduce ? false : { opacity: 0, y: 24, scale: 0.98 }}
      animate={{ opacity: 1, y: 0, scale: 1 }}
      transition={{ type: "spring", stiffness: 200, damping: 24 }}
      className={cn("relative overflow-hidden rounded-[var(--radius-card)] p-[1px]", className)}
      aria-label={g.rec.title}
    >
      <span aria-hidden className="absolute inset-0 bg-[linear-gradient(135deg,rgb(99_102_241/0.6),rgb(34_211_238/0.5),rgb(52_211_153/0.7))]" />
      <div className="relative rounded-[calc(var(--radius-card)-1px)] bg-[var(--bg-elevated)] p-5 sm:p-6">
        <div className="eyebrow">{g.rec.title}</div>

        <div className="mt-3 flex flex-wrap items-end justify-between gap-x-6 gap-y-3">
          <div className="min-w-0">
            <div className="text-caption text-faint">{g.rec.best}</div>
            <h3 className="font-display text-h3 text-fg">{best.name}</h3>
            <div className="mt-0.5 text-ui text-muted">
              {best.city} · {best.country}
            </div>
          </div>
          <div className="text-right">
            <div className="font-display text-h1 leading-none text-fg">
              <TickingNumber value={best.unitPrice!} format={fmtMoney} />
            </div>
            <div className="mt-1 text-caption text-faint">
              {curLabel} · {perUnitLabel}
            </div>
          </div>
        </div>

        {deal.rec.reason ? (
          <p className="mt-3 flex items-start gap-2 rounded-xl bg-accent-soft px-3 py-2 text-ui text-fg">
            <Sparkles className="mt-0.5 size-4 shrink-0 text-accent-ink" aria-label={g.why} />
            <span>{deal.rec.reason.replace(/^(Sababi|Почему|Why):\s*/, "")}</span>
          </p>
        ) : null}

        {best.original && best.origCurrency && best.origCurrency !== deal.currency && (
          <p className="num mt-2 text-right text-caption text-faint">
            {new Intl.NumberFormat(locale === "ru" ? "ru-RU" : locale === "en" ? "en-GB" : "uz-UZ", { maximumFractionDigits: 2 }).format(Number(best.original))}{" "}
            {best.origCurrency}
          </p>
        )}

        <div className="mt-5 flex flex-wrap items-center gap-x-4 gap-y-1 rounded-2xl bg-success-soft px-4 py-3">
          <span className="text-ui text-success">{g.rec.save}</span>
          <span className="font-display text-h2 text-success">
            <TickingNumber value={saved} format={fmtMoney} duration={1.6} /> <span className="text-body">{curLabel}</span>
          </span>
          <span className="text-caption text-success sm:ml-auto">{g.rec.vsBudget(pct)}</span>
        </div>

        <dl className="mt-4 grid grid-cols-2 gap-3 text-ui sm:grid-cols-4">
          <Fact k={g.rec.total} v={`${formatUZS(best.unitPrice! * deal.quantity)} ${curLabel}`} />
          <Fact k={g.rec.delivery} v={best.days != null ? g.panel.days(best.days) : "—"} />
          <Fact k={g.rec.payment} v={payment} />
          <Fact
            k={g.rec.reliability}
            v={
              <span className="inline-flex items-center gap-1">
                <Star className="size-3.5 fill-current text-warning" aria-hidden />
                {best.reliability.toFixed(1)}
              </span>
            }
          />
        </dl>

        <div className="mt-5 grid gap-4 sm:grid-cols-2">
          <div>
            <h4 className="text-caption text-faint">{g.rec.alternatives}</h4>
            <ul className="mt-2 space-y-1.5">
              {alternatives.length === 0 && <li className="text-ui text-faint">—</li>}
              {alternatives.map((a) => (
                <li key={a.id} className="flex items-center justify-between gap-3 rounded-lg border border-hairline px-3 py-2 text-ui">
                  <span className="min-w-0 truncate text-fg">{a.name}</span>
                  <span className="num shrink-0 text-muted">
                    {formatUZS(a.unitPrice!)}
                    {a.days != null && ` · ${g.panel.days(a.days)}`}
                  </span>
                </li>
              ))}
            </ul>
          </div>
          <div>
            <h4 className="text-caption text-faint">{g.rec.risks}</h4>
            <ul className="mt-2 space-y-1.5">
              {deal.rec.risks.map((r) => (
                <li key={r} className="flex items-start gap-2 text-ui text-muted">
                  <CircleAlert className="mt-0.5 size-3.5 shrink-0 text-warning" aria-hidden />
                  {r}
                </li>
              ))}
            </ul>
          </div>
        </div>

        <div className="mt-6 flex flex-col gap-3 sm:flex-row sm:items-center">
          <motion.button
            type="button"
            onClick={onApprove}
            disabled={deal.approved || busy}
            aria-busy={busy || undefined}
            whileHover={reduce || deal.approved ? undefined : { scale: 1.02 }}
            whileTap={reduce || deal.approved ? undefined : { scale: 0.98 }}
            className={cn(
              "inline-flex h-14 flex-1 items-center justify-center gap-2 rounded-2xl px-6 font-display text-body font-medium transition-colors sm:flex-none sm:px-10",
              deal.approved ? "bg-success-soft text-success" : "bg-[var(--accent)] text-[var(--accent-fg)] shadow-[0_10px_40px_-10px_var(--accent)]",
            )}
          >
            <Check className="size-5" aria-hidden />
            {deal.approved ? g.rec.approved : g.rec.approve}
          </motion.button>
          {!deal.approved && (
            <button type="button" onClick={onChange} className="h-11 rounded-xl px-4 text-ui text-muted transition-colors hover:bg-sunken hover:text-fg">
              {g.rec.change}
            </button>
          )}
        </div>
        <p className="mt-3 flex items-center gap-1.5 text-caption text-faint">
          <ShieldCheck className="size-3.5" aria-hidden />
          {g.rec.note}
        </p>
      </div>
    </motion.section>
  );
}

function Fact({ k, v }: { k: string; v: React.ReactNode }) {
  return (
    <div className="min-w-0">
      <dt className="text-caption text-faint">{k}</dt>
      <dd className="num mt-0.5 truncate text-fg">{v}</dd>
    </div>
  );
}
