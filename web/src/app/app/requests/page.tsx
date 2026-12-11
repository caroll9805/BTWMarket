"use client";

import * as React from "react";
import Link from "next/link";
import { ArrowUpRight, Plus } from "lucide-react";
import { Card } from "@/components/ui/card";
import { MagneticButton } from "@/components/ui/button";
import { Skeleton, Tabs, TabsList, TabsTrigger } from "@/components/ui/primitives";
import { EmptyState } from "@/components/empty-state";
import { ErrorState, PageHeader } from "@/components/monitor/ui";
import { Flag, ReqStatus, RouteStepper, money } from "@/components/buyer/bits";
import { useRequests } from "@/lib/api/procurement";
import { fmtDate, fmtNum, fmtPct } from "@/lib/i18n";
import { useAppT } from "@/lib/i18n/app";

const GROUPS: Record<string, (s: string) => boolean> = {
  active: (s) => !["draft", "cancelled", "completed", "refunded"].includes(s),
  draft: (s) => s === "draft",
  done: (s) => ["completed", "cancelled", "refunded"].includes(s),
  all: () => true,
};

export default function RequestsPage() {
  const { a, m, locale } = useAppT();
  const q = useRequests();
  const [tab, setTab] = React.useState("active");
  const rows = (q.data ?? []).filter((r) => GROUPS[tab](r.status));
  const labels: Record<string, string> = { active: a.dash.active, draft: a.status.draft, done: a.status.completed, all: m.common.all };

  return (
    <>
      <PageHeader
        title={a.nav.requests}
        actions={
          <MagneticButton asChild>
            <Link href="/app/requests/new">
              <Plus /> {a.nav.newRequest}
            </Link>
          </MagneticButton>
        }
      />
      <Tabs value={tab} onValueChange={setTab} className="mb-5">
        <TabsList className="max-w-full overflow-x-auto [scrollbar-width:none]">
          {Object.keys(GROUPS).map((k) => (
            <TabsTrigger key={k} value={k}>
              {labels[k]}
              <span className="num ml-1.5 text-caption text-faint">{(q.data ?? []).filter((r) => GROUPS[k](r.status)).length}</span>
            </TabsTrigger>
          ))}
        </TabsList>
      </Tabs>
      {q.isError ? (
        <ErrorState onRetry={() => q.refetch()} />
      ) : q.isLoading ? (
        <div className="space-y-3">
          {Array.from({ length: 4 }).map((_, i) => (
            <Skeleton key={i} className="h-24 w-full rounded-2xl" />
          ))}
        </div>
      ) : rows.length ? (
        <div className="overflow-hidden rounded-[var(--radius-card)] border border-hairline">
          {rows.map((r, i) => (
            <Link
              key={r.id}
              href={`/app/requests/${r.id}`}
              className={`group grid items-center gap-3 bg-surface-1 px-4 py-4 transition-colors hover:bg-surface-2 sm:px-5 md:grid-cols-[1.4fr_1fr_1fr_auto] ${i ? "border-t border-hairline" : ""}`}
            >
              <div className="min-w-0">
                <div className="truncate font-medium text-fg">{r.product}</div>
                <div className="num mt-0.5 text-caption text-faint">
                  {fmtNum(r.quantity)} {a.units[r.unit] ?? r.unit}
                  {r.city ? ` · ${r.city}` : ""}
                  {r.created_at ? ` · ${fmtDate(r.created_at, locale)}` : ""}
                </div>
              </div>
              <div className="hidden md:block">
                <RouteStepper status={r.status} compact />
              </div>
              <div className="min-w-0">
                {r.best ? (
                  <>
                    <div className="flex items-center gap-2 truncate text-caption text-faint">
                      {r.best.supplier} <Flag country={r.best.country} />
                    </div>
                    <div className="num text-ui text-fg">
                      {money(r.best.unit_price, r.best.currency, m.common.som)}
                      {r.best.savings_percent ? <span className="ml-2 text-success">{fmtPct(-r.best.savings_percent)}</span> : null}
                    </div>
                  </>
                ) : (
                  <span className="text-caption text-faint">{a.common.none}</span>
                )}
              </div>
              <div className="flex items-center justify-between gap-3 md:justify-end">
                <ReqStatus status={r.status} />
                <ArrowUpRight className="size-4 text-faint transition-transform group-hover:-translate-y-0.5 group-hover:translate-x-0.5 group-hover:text-fg" aria-hidden />
              </div>
            </Link>
          ))}
        </div>
      ) : (
        <Card>
          <EmptyState title={a.dash.emptyTitle} description={a.dash.emptyLead} />
        </Card>
      )}
    </>
  );
}
