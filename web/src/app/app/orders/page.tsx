"use client";

import * as React from "react";
import Link from "next/link";
import { ArrowUpRight, PiggyBank } from "lucide-react";
import { Card, CardBody } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/primitives";
import { AnimatedNumber } from "@/components/motion";
import { EmptyState } from "@/components/empty-state";
import { ErrorState, PageHeader } from "@/components/monitor/ui";
import { Flag, ReqStatus, RouteStepper, money } from "@/components/buyer/bits";
import { useDashboard, useOrders } from "@/lib/api/procurement";
import { fmtDate, fmtNum, fmtPct } from "@/lib/i18n";
import { useAppT } from "@/lib/i18n/app";

export default function OrdersPage() {
  const { a, m, locale } = useAppT();
  const orders = useOrders();
  const dash = useDashboard();
  if (orders.isError) return <ErrorState onRetry={() => orders.refetch()} />;
  const som = dash.data?.currency === "UZS" ? m.common.som : dash.data?.currency;

  return (
    <>
      <PageHeader title={a.orders.title} lead={a.orders.lead} />
      <Card interactive strong className="mb-4 overflow-hidden">
        <div aria-hidden className="pointer-events-none absolute -right-10 -top-20 size-56 rounded-full bg-[radial-gradient(circle,rgb(52_211_153/0.2),transparent_65%)] blur-2xl" />
        <CardBody className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <div className="flex items-center gap-2 text-ui text-muted">
              <PiggyBank className="size-4 text-success" aria-hidden /> {a.orders.totalSaved}
            </div>
            <div className="num mt-2 font-display text-[2.4rem] leading-none tracking-[-0.03em] text-success sm:text-[3rem]">
              {dash.data ? <AnimatedNumber value={Number(dash.data.saved_total)} format={(n) => fmtNum(n)} /> : <Skeleton className="h-12 w-48" />}
              <span className="ml-2 text-body text-muted">{som}</span>
            </div>
          </div>
          <div className="flex h-16 items-end gap-1.5" aria-label="saved per month">
            {(dash.data?.saved_series ?? []).map((p) => {
              const max = Math.max(1, ...(dash.data?.saved_series ?? []).map((x) => Number(x.amount)));
              return (
                <div key={p.month} className="flex flex-col items-center gap-1" title={`${p.month}: ${fmtNum(Number(p.amount))}`}>
                  <div className="w-6 rounded-t-md bg-success/70" style={{ height: `${Math.max(4, (Number(p.amount) / max) * 52)}px` }} />
                  <span className="num text-[10px] text-faint">{p.month.slice(5)}</span>
                </div>
              );
            })}
          </div>
        </CardBody>
      </Card>

      {orders.isLoading ? (
        <div className="space-y-3">
          {Array.from({ length: 3 }).map((_, i) => (
            <Skeleton key={i} className="h-32 w-full rounded-2xl" />
          ))}
        </div>
      ) : orders.data?.length ? (
        <div className="space-y-3">
          {orders.data.map((o) => (
            <Link
              key={o.id}
              href={`/app/requests/${o.id}`}
              className="group grid gap-4 rounded-2xl border border-hairline bg-surface-1 p-4 transition-colors hover:border-hairline-strong hover:bg-surface-2 sm:p-5 lg:grid-cols-[1.3fr_1fr_1fr_auto] lg:items-center"
            >
              <div className="min-w-0">
                <div className="flex items-center gap-2">
                  <span className="truncate font-medium text-fg">{o.product}</span>
                  <ReqStatus status={o.status} />
                </div>
                <div className="mt-1 flex items-center gap-2 text-caption text-faint">
                  {o.supplier} <Flag country={o.country} />
                </div>
                <div className="mt-3 max-w-sm">
                  <RouteStepper status={o.status} compact />
                </div>
              </div>
              <div>
                <div className="text-caption text-faint">
                  {fmtNum(o.quantity)} {a.units[o.unit] ?? o.unit} × {money(o.unit_price, o.currency, m.common.som)}
                </div>
                <div className="num font-display text-h3 text-fg">{money(o.total, o.currency, m.common.som)}</div>
              </div>
              <div>
                <div className="text-caption text-faint">{a.req.saving}</div>
                <div className="num text-ui font-medium text-success">
                  {o.saved ? money(o.saved, "UZS", m.common.som) : a.common.none} {o.saved_percent ? `(${fmtPct(-o.saved_percent)})` : ""}
                </div>
                {o.eta ? (
                  <div className="num mt-1 text-caption text-faint">
                    {a.orders.eta}: {fmtDate(o.eta, locale, { year: true })}
                  </div>
                ) : null}
              </div>
              <ArrowUpRight className="hidden size-4 text-faint transition-transform group-hover:-translate-y-0.5 group-hover:translate-x-0.5 group-hover:text-fg lg:block" aria-hidden />
            </Link>
          ))}
        </div>
      ) : (
        <Card>
          <EmptyState title={a.orders.empty} description={a.orders.emptyLead} />
        </Card>
      )}
    </>
  );
}
