"use client";

import * as React from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ArrowDownRight, ArrowRight, ArrowUpRight, Bell, CircleHelp, FileClock, Handshake, PiggyBank, Plus, Sparkles, TrendingDown } from "lucide-react";
import { toast } from "sonner";
import { Card, CardBody, CardHeader, CardTitle } from "@/components/ui/card";
import { Button, MagneticButton } from "@/components/ui/button";
import { Badge, Skeleton } from "@/components/ui/primitives";
import { AnimatedNumber, FadeUp, Stagger } from "@/components/motion";
import { EmptyState } from "@/components/empty-state";
import { ErrorState } from "@/components/monitor/ui";
import { Flag, ReqStatus, RouteStepper, money } from "@/components/buyer/bits";
import { useMe } from "@/lib/api/hooks";
import { useDashboard, useRecommended, useRequestFromProduct, type RequestRow } from "@/lib/api/procurement";
import { fmtDate, fmtNum, fmtPct, pick } from "@/lib/i18n";
import { useAppT } from "@/lib/i18n/app";
import { cn } from "@/lib/utils";

function RequestCard({ r }: { r: RequestRow }) {
  const { a, locale, m } = useAppT();
  const unit = a.units[r.unit] ?? r.unit;
  return (
    <Link
      href={`/app/requests/${r.id}`}
      className="group block rounded-2xl border border-hairline bg-surface-1 p-4 transition-[background,border-color,transform] duration-200 hover:-translate-y-0.5 hover:border-hairline-strong hover:bg-surface-2 sm:p-5"
    >
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <div className="truncate font-medium text-fg sm:text-[15px]">{r.product}</div>
          <div className="num mt-0.5 text-caption text-faint">
            {fmtNum(r.quantity)} {unit}
            {r.city ? ` · ${r.city}` : ""}
            {r.needed_by ? ` · ${fmtDate(r.needed_by, locale)}` : ""}
          </div>
        </div>
        <ReqStatus status={r.status} />
      </div>
      <div className="mt-4">
        <RouteStepper status={r.status} compact />
      </div>
      <div className="mt-4 flex flex-wrap items-end justify-between gap-3">
        {r.best ? (
          <div className="min-w-0">
            <div className="flex items-center gap-2 text-caption text-faint">
              <span className="truncate">{r.best.supplier}</span>
              <Flag country={r.best.country} />
            </div>
            <div className="num mt-0.5 text-ui text-fg">
              {money(r.best.unit_price, r.best.currency, m.common.som)} <span className="text-faint">{a.common.perUnit}</span>
              {r.best.savings_percent ? <span className="ml-2 font-medium text-success">{fmtPct(-r.best.savings_percent)}</span> : null}
            </div>
          </div>
        ) : (
          <span className="text-caption text-faint">{r.offers ? `${r.offers}` : a.common.none}</span>
        )}
        <div className="flex items-center gap-3 text-caption text-faint">
          {r.open_questions ? (
            <span className="inline-flex items-center gap-1 text-warning">
              <CircleHelp className="size-3.5" aria-hidden /> {r.open_questions}
            </span>
          ) : null}
          <span className="inline-flex items-center gap-1">
            <Handshake className="size-3.5" aria-hidden /> {r.offers}/{r.suppliers}
          </span>
          <ArrowUpRight className="size-4 transition-transform group-hover:-translate-y-0.5 group-hover:translate-x-0.5 group-hover:text-fg" aria-hidden />
        </div>
      </div>
    </Link>
  );
}

export default function BuyerDashboard() {
  const { a, m, locale } = useAppT();
  const me = useMe();
  const dash = useDashboard();
  const rec = useRecommended();
  const fromProduct = useRequestFromProduct();
  const router = useRouter();
  const d = dash.data;

  if (dash.isError) return <ErrorState onRetry={() => dash.refetch()} />;
  const som = d?.currency === "UZS" ? m.common.som : d?.currency;
  const todo = d ? [
    d.awaiting_selection ? { icon: Handshake, n: d.awaiting_selection, label: a.dash.awaitingSub } : null,
    d.open_questions ? { icon: CircleHelp, n: d.open_questions, label: a.dash.questions } : null,
    d.drafts_to_approve ? { icon: Bell, n: d.drafts_to_approve, label: a.dash.approvals } : null,
    d.drafts ? { icon: FileClock, n: d.drafts, label: a.dash.draftsToFinish } : null,
  ].filter(Boolean) as { icon: React.ElementType; n: number; label: string }[] : [];

  async function quickRequest(pid: string, moq: number) {
    try {
      const r = await fromProduct.mutateAsync({ pid, quantity: Math.max(moq, 1), city: "Tashkent" });
      router.push(`/app/requests/${r.id}`);
    } catch {
      toast.error(a.common.error);
    }
  }

  return (
    <>
      <Stagger className="mb-6 flex flex-col gap-4 sm:mb-8 md:flex-row md:items-end md:justify-between">
        <div>
          <FadeUp>
            <div className="eyebrow">{a.dash.hello}</div>
          </FadeUp>
          <FadeUp>
            <h1 className="mt-2 font-display text-h2 text-fg sm:text-h1">{me.data?.organization?.name ?? "…"}</h1>
          </FadeUp>
        </div>
        <FadeUp>
          <MagneticButton size="lg" asChild>
            <Link href="/app/requests/new">
              <Sparkles /> {a.nav.newRequest}
            </Link>
          </MagneticButton>
        </FadeUp>
      </Stagger>

      <div className="grid gap-4 lg:grid-cols-[1.35fr_1fr]">
        {/* savings hero */}
        <Card interactive strong className="overflow-hidden">
          <div aria-hidden className="pointer-events-none absolute -right-16 -top-16 size-64 rounded-full bg-[radial-gradient(circle,rgb(52_211_153/0.22),transparent_65%)] blur-2xl" />
          <CardBody>
            <div className="flex items-center gap-2 text-ui text-muted">
              <PiggyBank className="size-4 text-success" aria-hidden /> {a.dash.saved}
            </div>
            <div className="mt-3 flex flex-wrap items-baseline gap-x-3">
              <span className="num font-display text-[2.6rem] leading-none tracking-[-0.03em] text-success sm:text-display">
                {d ? <AnimatedNumber value={Number(d.saved_total)} format={(n) => fmtNum(n)} /> : <Skeleton className="inline-block h-12 w-56" />}
              </span>
              <span className="text-body text-muted">{som}</span>
            </div>
            <p className="mt-1 text-caption text-faint">{a.dash.savedSub}</p>
            <div className="mt-6 grid grid-cols-[1.5fr_1fr_1fr] gap-3 border-t border-hairline pt-5">
              <div>
                <div className="text-caption text-faint">{a.dash.inNegotiation}</div>
                <div className="num mt-1 truncate font-display text-[1.05rem] text-fg sm:text-h3">{d ? fmtNum(Number(d.saved_in_negotiation)) : "—"}</div>
              </div>
              <div>
                <div className="text-caption text-faint">{a.dash.active}</div>
                <div className="num mt-1 font-display text-[1.05rem] text-fg sm:text-h3">{d ? <AnimatedNumber value={d.active_requests} /> : "—"}</div>
              </div>
              <div>
                <div className="text-caption text-faint">{a.nav.orders}</div>
                <div className="num mt-1 font-display text-[1.05rem] text-fg sm:text-h3">{d ? <AnimatedNumber value={d.orders_in_progress} /> : "—"}</div>
              </div>
            </div>
          </CardBody>
        </Card>

        {/* to do */}
        <Card>
          <CardHeader>
            <CardTitle>{a.dash.toDo}</CardTitle>
          </CardHeader>
          <CardBody className="space-y-2">
            {!d ? (
              Array.from({ length: 3 }).map((_, i) => <Skeleton key={i} className="h-12 w-full" />)
            ) : todo.length ? (
              todo.map((t) => (
                <Link
                  key={t.label}
                  href="/app/requests"
                  className="flex items-center gap-3 rounded-xl border border-hairline px-3 py-3 transition-colors hover:border-hairline-strong hover:bg-sunken"
                >
                  <span className="grid size-9 place-items-center rounded-xl bg-warning-soft text-warning">
                    <t.icon className="size-4" aria-hidden />
                  </span>
                  <span className="num font-display text-h3 text-fg">{t.n}</span>
                  <span className="text-ui text-muted">{t.label}</span>
                  <ArrowRight className="ml-auto size-4 text-faint" aria-hidden />
                </Link>
              ))
            ) : (
              <p className="rounded-xl bg-success-soft px-3 py-3 text-ui text-success">{a.dash.nothingToDo}</p>
            )}
          </CardBody>
        </Card>
      </div>

      {/* requests */}
      <div className="mt-8 flex items-center justify-between">
        <h2 className="font-display text-h3 text-fg">{a.dash.recent}</h2>
        <Button variant="ghost" size="sm" asChild>
          <Link href="/app/requests">
            {a.nav.requests} <ArrowRight />
          </Link>
        </Button>
      </div>
      <div className="mt-4">
        {!d ? (
          <div className="grid gap-3 md:grid-cols-2">
            {Array.from({ length: 4 }).map((_, i) => (
              <Skeleton key={i} className="h-44 w-full rounded-2xl" />
            ))}
          </div>
        ) : d.requests.length ? (
          <div className="grid gap-3 md:grid-cols-2">
            {d.requests.slice(0, 6).map((r) => (
              <RequestCard key={r.id} r={r} />
            ))}
          </div>
        ) : (
          <Card>
            <EmptyState
              title={a.dash.emptyTitle}
              description={a.dash.emptyLead}
              action={
                <MagneticButton asChild>
                  <Link href="/app/requests/new">
                    <Plus /> {a.nav.newRequest}
                  </Link>
                </MagneticButton>
              }
            />
          </Card>
        )}
      </div>

      <div className="mt-8 grid gap-4 lg:grid-cols-[1fr_1.4fr]">
        {/* market signals from Monitor */}
        <Card>
          <CardHeader>
            <div>
              <CardTitle>{a.dash.market}</CardTitle>
              <p className="mt-1 text-caption text-faint">{a.dash.marketLead}</p>
            </div>
          </CardHeader>
          <CardBody className="space-y-2">
            {d?.price_alerts.length ? (
              d.price_alerts.map((p) => (
                <div key={p.slug} className="flex items-center gap-3 rounded-xl border border-hairline px-3 py-2.5">
                  <span className={cn("grid size-8 place-items-center rounded-lg", p.direction === "down" ? "bg-success-soft text-success" : "bg-critical-soft text-critical")}>
                    {p.direction === "down" ? <ArrowDownRight className="size-4" aria-hidden /> : <ArrowUpRight className="size-4" aria-hidden />}
                  </span>
                  <div className="min-w-0 flex-1">
                    <div className="truncate text-ui text-fg">{pick(p, "name", locale)}</div>
                    <div className="num text-caption text-faint">{money(p.price, "UZS", m.common.som)}</div>
                  </div>
                  <span className={cn("num font-medium", p.direction === "down" ? "text-success" : "text-critical")}>{fmtPct(p.change_7d)}</span>
                </div>
              ))
            ) : (
              <p className="flex items-center gap-2 text-ui text-muted">
                <TrendingDown className="size-4" aria-hidden /> {a.common.none}
              </p>
            )}
          </CardBody>
        </Card>

        {/* manufacturer recommendations */}
        <Card>
          <CardHeader>
            <CardTitle>{a.dash.recommended}</CardTitle>
          </CardHeader>
          <CardBody className="grid gap-3 sm:grid-cols-2">
            {(rec.data ?? []).slice(0, 4).map((p) => (
              <div key={p.id} className="flex flex-col rounded-2xl border border-hairline p-4 transition-colors hover:border-hairline-strong">
                <div className="flex flex-wrap items-center gap-1.5">
                  {p.sponsored ? <Badge tone="warning">{a.dash.sponsored}</Badge> : null}
                  {p.for_you ? <Badge tone="accent">{a.dash.forYou}</Badge> : null}
                  <Flag country={p.ships_from} />
                </div>
                <div className="mt-2 line-clamp-2 text-ui font-medium text-fg">{p.title}</div>
                <div className="mt-0.5 truncate text-caption text-faint">{p.seller?.name}</div>
                <div className="num mt-3 text-ui text-fg">
                  <span className="text-faint">{a.dash.from} </span>
                  {money(p.price_from, p.currency, m.common.som)}
                </div>
                <Button size="sm" className="mt-3" loading={fromProduct.isPending && fromProduct.variables?.pid === p.id} onClick={() => quickRequest(p.id, p.moq)}>
                  {a.dash.requestPrice}
                </Button>
              </div>
            ))}
            {rec.isLoading ? Array.from({ length: 4 }).map((_, i) => <Skeleton key={i} className="h-40 w-full rounded-2xl" />) : null}
          </CardBody>
        </Card>
      </div>
    </>
  );
}
