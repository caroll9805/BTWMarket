"use client";

import * as React from "react";
import Link from "next/link";
import * as Dialog from "@radix-ui/react-dialog";
import { ArrowUpRight, Pause, X } from "lucide-react";
import { Input, Label } from "@/components/ui/primitives";
import { Button } from "@/components/ui/button";
import type { DealSummary, LimitsIn } from "@/lib/api/deals";
import { useAgentT } from "@/lib/i18n/agent";
import { cn, formatUZS } from "@/lib/utils";
import type { DealLimitsView, DealStage } from "./deal-model";

export function StageBadge({ stage, paused, className }: { stage: string; paused?: boolean; className?: string }) {
  const { g } = useAgentT();
  const tone =
    paused || stage === "cancelled"
      ? "bg-sunken text-muted"
      : stage === "awaiting_approval"
        ? "bg-success-soft text-success"
        : stage === "ordered" || stage === "delivering" || stage === "done"
          ? "bg-success-soft text-success"
          : "bg-accent-soft text-accent-ink";
  return (
    <span className={cn("inline-flex shrink-0 items-center gap-1 rounded-full px-2.5 py-1 text-caption font-medium", tone, className)}>
      {paused && <Pause className="size-3" aria-hidden />}
      {paused ? g.live.paused : (g.stages[stage as DealStage] ?? stage)}
    </span>
  );
}

/** One deal in a list: what, where it stands, how many offers, the best price so far. */
export function DealCard({ d }: { d: DealSummary }) {
  const { g } = useAgentT();
  const per = g.live.per[d.unit] ?? g.panel.perUnit;
  const cur = d.currency === "UZS" ? g.panel.sum : d.currency;
  return (
    <Link
      href={`/app/deals/${d.id}`}
      className="group flex flex-col gap-3 rounded-2xl border border-hairline bg-surface-1 p-4 transition-[background,border-color,transform] duration-200 hover:-translate-y-0.5 hover:border-hairline-strong hover:bg-surface-2"
    >
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="truncate font-medium text-fg">{d.product || d.title}</div>
          <div className="mt-0.5 line-clamp-1 text-caption text-faint">{d.title}</div>
        </div>
        <StageBadge stage={d.stage} paused={d.paused} />
      </div>
      <div className="h-1 overflow-hidden rounded-full bg-sunken" aria-hidden>
        <div
          className={cn("h-full rounded-full transition-[width] duration-700", d.stage === "cancelled" ? "bg-faint" : "bg-[var(--accent)]")}
          style={{ width: `${Math.max(4, Math.round(d.progress * 100))}%` }}
        />
      </div>
      <div className="flex items-end justify-between gap-3 text-caption text-faint">
        <span>{g.live.offers(d.offers)}</span>
        {d.best_unit_price != null ? (
          <span className="num text-ui text-fg">
            {formatUZS(d.best_unit_price)} {cur} <span className="text-caption text-faint">{per}</span>
          </span>
        ) : (
          <ArrowUpRight className="size-4 opacity-0 transition-opacity group-hover:opacity-100" aria-hidden />
        )}
      </div>
    </Link>
  );
}

const num = (v: unknown) => (v === null || v === undefined || v === "" ? "" : String(v));

/** Hard limits for one deal. The agent never goes outside them; changing them re-runs the analysis. */
export function LimitsDialog({
  open,
  onOpenChange,
  limits,
  onSave,
  saving,
}: {
  open: boolean;
  onOpenChange: (v: boolean) => void;
  limits: DealLimitsView | null;
  onSave: (l: LimitsIn) => void;
  saving?: boolean;
}) {
  const { g } = useAgentT();
  const [f, setF] = React.useState({ max: "", currency: "UZS", latest: "", countries: "", deposit: "" });

  React.useEffect(() => {
    if (!open) return;
    setF({
      max: num(limits?.max_unit_price),
      currency: limits?.currency ?? "UZS",
      latest: limits?.latest_delivery ?? "",
      countries: (limits?.allowed_countries ?? []).join(", "),
      deposit: num(limits?.max_deposit_percent),
    });
  }, [open, limits]);

  const submit = (e: React.FormEvent) => {
    e.preventDefault();
    onSave({
      max_unit_price: f.max ? f.max.replace(/\s/g, "").replace(",", ".") : null,
      currency: f.currency.trim().toUpperCase() || "UZS",
      latest_delivery: f.latest || null,
      allowed_countries: f.countries
        .split(/[\s,;]+/)
        .map((c) => c.trim().toUpperCase())
        .filter((c) => /^[A-Z]{2}$/.test(c)),
      max_deposit_percent: f.deposit ? f.deposit.replace(",", ".") : null,
    });
  };

  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-50 bg-black/50 backdrop-blur-sm" />
        <Dialog.Content className="glass-strong fixed left-1/2 top-1/2 z-50 max-h-[90dvh] w-[calc(100%-32px)] max-w-md -translate-x-1/2 -translate-y-1/2 overflow-y-auto rounded-2xl !bg-[var(--bg-elevated)] p-6">
          <div className="flex items-start justify-between gap-3">
            <Dialog.Title className="font-display text-h3 text-fg">{g.live.editLimits}</Dialog.Title>
            <Dialog.Close className="grid size-8 place-items-center rounded-lg text-muted hover:bg-sunken hover:text-fg" aria-label={g.live.close}>
              <X className="size-4" />
            </Dialog.Close>
          </div>
          <Dialog.Description className="mt-1 text-ui text-muted">{g.arch.rules[0]}</Dialog.Description>
          <form onSubmit={submit} className="mt-5 grid gap-4">
            <div className="grid grid-cols-[minmax(0,1fr)_6rem] gap-3">
              <div className="grid gap-1.5">
                <Label htmlFor="lim-max">{g.live.maxPrice}</Label>
                <Input id="lim-max" inputMode="decimal" value={f.max} placeholder={g.live.noLimit} onChange={(e) => setF({ ...f, max: e.target.value })} />
              </div>
              <div className="grid gap-1.5">
                <Label htmlFor="lim-cur">{g.live.currency}</Label>
                <Input id="lim-cur" maxLength={3} value={f.currency} onChange={(e) => setF({ ...f, currency: e.target.value.toUpperCase() })} />
              </div>
            </div>
            <div className="grid gap-1.5">
              <Label htmlFor="lim-date">{g.live.latest}</Label>
              <Input id="lim-date" type="date" value={f.latest} onChange={(e) => setF({ ...f, latest: e.target.value })} />
            </div>
            <div className="grid gap-1.5">
              <Label htmlFor="lim-cc">{g.live.countries}</Label>
              <Input id="lim-cc" value={f.countries} placeholder={g.live.countriesHint} onChange={(e) => setF({ ...f, countries: e.target.value })} />
            </div>
            <div className="grid gap-1.5">
              <Label htmlFor="lim-dep">{g.live.deposit}</Label>
              <Input id="lim-dep" inputMode="decimal" value={f.deposit} placeholder={g.live.noLimit} onChange={(e) => setF({ ...f, deposit: e.target.value })} />
            </div>
            <div className="mt-2 flex justify-end gap-2">
              <Dialog.Close asChild>
                <Button type="button" variant="ghost">
                  {g.live.close}
                </Button>
              </Dialog.Close>
              <Button type="submit" variant="primary" disabled={saving}>
                {g.live.save}
              </Button>
            </div>
          </form>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
