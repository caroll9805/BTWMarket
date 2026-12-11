"use client";

import * as React from "react";
import Link from "next/link";
import { ArrowUpRight, Check, ChevronDown, CircleDot, Info, RotateCcw, Search as SearchIcon, ShieldExclamationPoint, TriangleExclamationPoint, Users } from "lucide-react";
import { Badge } from "@/components/ui/primitives";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { EmptyState } from "@/components/empty-state";
import { FadeUp, Stagger } from "@/components/motion";
import type { Schemas } from "@/lib/api/client";
import { fmtDate, fmtPct, pick, useI18n } from "@/lib/i18n";
import { cn } from "@/lib/utils";
import { regionName } from "@/lib/regions";

type Sev = Schemas["CaseOut"]["severity"];
type St = Schemas["CaseOut"]["status"];

export function PageHeader({ eyebrow, title, lead, actions }: { eyebrow?: React.ReactNode; title: string; lead?: React.ReactNode; actions?: React.ReactNode }) {
  return (
    <Stagger className="mb-6 flex flex-col gap-4 sm:mb-8 md:flex-row md:items-end md:justify-between">
      <div className="min-w-0">
        {eyebrow ? (
          <FadeUp>
            <div className="eyebrow">{eyebrow}</div>
          </FadeUp>
        ) : null}
        <FadeUp>
          <h1 className="mt-2 font-display text-h2 text-fg sm:text-h1">{title}</h1>
        </FadeUp>
        {lead ? (
          <FadeUp>
            <p className="mt-2 max-w-2xl text-ui text-muted sm:text-body">{lead}</p>
          </FadeUp>
        ) : null}
      </div>
      {actions ? (
        <FadeUp>
          <div className="flex flex-wrap items-center gap-2">{actions}</div>
        </FadeUp>
      ) : null}
    </Stagger>
  );
}

export function Select({ label, className, children, ...p }: React.SelectHTMLAttributes<HTMLSelectElement> & { label: string }) {
  return (
    <label className={cn("relative inline-flex items-center", className)}>
      <span className="sr-only">{label}</span>
      <select
        {...p}
        className="h-9 w-full appearance-none rounded-[var(--radius-control)] border border-hairline bg-sunken pl-3 pr-9 text-ui text-fg transition-colors hover:border-hairline-strong focus-visible:border-accent focus-visible:outline-none focus-visible:ring-4 focus-visible:ring-[var(--accent-soft)] [&>option]:bg-[var(--bg-elevated)]"
      >
        {children}
      </select>
      <ChevronDown className="pointer-events-none absolute right-3 size-4 text-faint" aria-hidden />
    </label>
  );
}

export function SearchInput({ value, onChange, placeholder }: { value: string; onChange: (v: string) => void; placeholder: string }) {
  return (
    <label className="relative flex items-center">
      <span className="sr-only">{placeholder}</span>
      <SearchIcon className="pointer-events-none absolute left-3 size-4 text-faint" aria-hidden />
      <input
        type="search"
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder={placeholder}
        className="h-9 w-full rounded-[var(--radius-control)] border border-hairline bg-sunken pl-9 pr-3 text-ui text-fg placeholder:text-faint hover:border-hairline-strong focus-visible:border-accent focus-visible:outline-none focus-visible:ring-4 focus-visible:ring-[var(--accent-soft)]"
      />
    </label>
  );
}

const SEV_ICON = { critical: ShieldExclamationPoint, warning: TriangleExclamationPoint, info: Info } as const;
const SEV_TONE = { critical: "critical", warning: "warning", info: "accent" } as const;

export function SeverityBadge({ severity }: { severity: Sev }) {
  const { m } = useI18n();
  const Icon = SEV_ICON[severity];
  return (
    <Badge tone={SEV_TONE[severity]}>
      <Icon /> {m.cases.severity[severity]}
    </Badge>
  );
}

export function StatusBadge({ status }: { status: St }) {
  const { m } = useI18n();
  const icon = { open: CircleDot, investigating: SearchIcon, closed: Check, false_positive: RotateCcw }[status];
  const Icon = icon;
  return (
    <Badge tone={status === "investigating" ? "accent" : "neutral"}>
      <Icon /> {m.cases.status[status]}
    </Badge>
  );
}

export const SEV_COLOR: Record<Sev, string> = { critical: "var(--critical)", warning: "var(--warning)", info: "var(--accent-ink)" };

export function CaseRow({ c, compact = false }: { c: Schemas["CaseOut"]; compact?: boolean }) {
  const { m, locale } = useI18n();
  const region = regionName(c.region_code, locale);
  return (
    <Link
      href={`/monitor/cases/${c.id}`}
      className="group relative flex gap-4 overflow-hidden rounded-2xl border border-hairline bg-surface-1 p-4 transition-[background,border-color,transform] duration-200 hover:-translate-y-0.5 hover:border-hairline-strong hover:bg-surface-2 sm:p-5"
    >
      <span aria-hidden className="absolute inset-y-0 left-0 w-1" style={{ background: SEV_COLOR[c.severity] }} />
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center gap-2">
          <SeverityBadge severity={c.severity} />
          <Badge>{m.cases.kind[c.kind]}</Badge>
          {!compact ? <StatusBadge status={c.status} /> : null}
          <span className="num ml-auto text-caption text-faint">
            #MON-{String(c.number).padStart(4, "0")} · {fmtDate(c.detected_at, locale)}
          </span>
        </div>
        <div className="mt-2.5 font-medium leading-snug text-fg sm:text-[15px]">{pick(c, "title", locale)}</div>
        {!compact ? <p className="mt-1 line-clamp-2 text-ui text-muted">{pick(c, "summary", locale)}</p> : null}
        <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-caption text-faint">
          <span>{pick(c.product, "name", locale)}</span>
          {region ? <span>{region}</span> : null}
          {c.seller_count ? (
            <span className="inline-flex items-center gap-1">
              <Users className="size-3" aria-hidden /> {c.seller_count} {m.cases.sellersInvolved}
            </span>
          ) : null}
        </div>
      </div>
      <div className="flex flex-col items-end justify-between">
        <span className={cn("num font-display text-h3", (c.change_pct ?? 0) > 0 ? "text-critical" : "text-success")}>{fmtPct(c.change_pct, (Math.abs(c.change_pct ?? 0) < 10 ? 1 : 0))}</span>
        <ArrowUpRight className="size-4 text-faint transition-transform group-hover:-translate-y-0.5 group-hover:translate-x-0.5 group-hover:text-fg" aria-hidden />
      </div>
    </Link>
  );
}

export function ErrorState({ onRetry }: { onRetry?: () => void }) {
  const { m } = useI18n();
  return (
    <Card>
      <EmptyState
        title={m.common.error}
        description={m.common.apiDown}
        action={
          onRetry ? (
            <Button onClick={onRetry}>
              <RotateCcw /> {m.common.retry}
            </Button>
          ) : null
        }
      />
    </Card>
  );
}

export function Kpi({ label, value, sub, tone, icon: Icon }: { label: string; value: React.ReactNode; sub?: React.ReactNode; tone?: string; icon?: React.ElementType }) {
  return (
    <Card interactive className="h-full">
      <div className="p-4 sm:p-5">
        <div className="flex items-start justify-between gap-2 text-caption text-muted sm:text-ui">
          {label}
          {Icon ? <Icon className="size-4 text-faint" aria-hidden /> : null}
        </div>
        <div className={cn("num mt-3 truncate font-display text-[1.5rem] leading-none tracking-[-0.03em] text-fg sm:text-[2rem]", tone)}>{value}</div>
        {sub ? <div className="mt-2 text-caption text-faint">{sub}</div> : null}
      </div>
    </Card>
  );
}
