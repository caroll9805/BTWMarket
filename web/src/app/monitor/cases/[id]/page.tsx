"use client";

import * as React from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { ArrowLeft, Bot, Check, FileDown, MessageSquare, RotateCcw, Search, Send, X } from "lucide-react";
import { toast } from "sonner";
import { Card, CardBody, CardHeader, CardTitle } from "@/components/ui/card";
import { Button, MagneticButton } from "@/components/ui/button";
import { Badge, Skeleton } from "@/components/ui/primitives";
import { SeriesChart, type Series } from "@/components/charts/series-chart";
import { ErrorState, SEV_COLOR, SeverityBadge, StatusBadge } from "@/components/monitor/ui";
import { useCase, useMe, useUpdateCase } from "@/lib/api/hooks";
import { download, type Schemas } from "@/lib/api/client";
import { fmtDate, fmtNum, fmtPct, pick, useI18n } from "@/lib/i18n";
import { regionName } from "@/lib/regions";
import { cn } from "@/lib/utils";

const FLAG_COLORS = ["var(--chart-4)", "var(--chart-3)", "var(--chart-2)", "var(--chart-5)", "var(--chart-1)"];

export default function CaseDetailPage() {
  const { id } = useParams<{ id: string }>();
  const { m, locale } = useI18n();
  const q = useCase(id);
  const update = useUpdateCase(id);
  const me = useMe();
  const [note, setNote] = React.useState("");
  const c = q.data;

  if (q.isError) return <ErrorState onRetry={() => q.refetch()} />;
  if (!c) return <DetailSkeleton />;

  const act = (status?: Schemas["CasePatch"]["status"]) =>
    update.mutate(
      { status, note: note.trim() || undefined },
      {
        onSuccess: () => {
          setNote("");
          toast.success(m.cases.saved);
        },
        onError: () => toast.error(m.common.error),
      },
    );

  async function pdf() {
    try {
      await download(`/api/monitor/cases/${id}/report.pdf?lang=${locale}`, `MON-${c!.number}.pdf`);
    } catch {
      toast.error(m.common.error);
    }
  }

  // market vs national
  const byDay = new Map<string, Record<string, number | string>>();
  c.market.forEach((p) => byDay.set(p.day, { day: p.day, market: p.median, p25: p.p25, p75: p.p75 }));
  c.national.forEach((p) => byDay.set(p.day, { ...(byDay.get(p.day) ?? { day: p.day }), national: p.median }));
  const marketData = [...byDay.values()].sort((a, b) => String(a.day).localeCompare(String(b.day))) as { day: string }[];

  // seller lines: flagged in color (labeled), others thin context lines
  const sellerRows = new Map<string, Record<string, number | string>>();
  const series: Series[] = [];
  const flagged = c.sellers.filter((s) => s.flagged);
  const showOld = c.kind === "fake_discount";
  c.sellers.forEach((s, i) => {
    const key = `s${i}`;
    const fi = flagged.indexOf(s);
    series.push(
      s.flagged
        ? { key, label: s.name, color: FLAG_COLORS[fi % FLAG_COLORS.length], width: 2 }
        : { key, label: s.name, color: "var(--fg-faint)", muted: true },
    );
    s.points.forEach((p) => {
      const row = sellerRows.get(p.day) ?? { day: p.day };
      row[key] = p.price;
      if (showOld && s.flagged && p.old_price) row[`${key}_old`] = p.old_price;
      sellerRows.set(p.day, row);
    });
    if (showOld && s.flagged) series.push({ key: `${key}_old`, label: `${s.name} · ${m.cases.claimed}`, color: FLAG_COLORS[fi % FLAG_COLORS.length], dashed: true });
  });
  const sellerData = [...sellerRows.values()].sort((a, b) => String(a.day).localeCompare(String(b.day))) as { day: string }[];

  const metrics = metricList(c, m);
  const canEdit = me.data?.platform_role === "regulator" || me.data?.platform_role === "super_admin";

  return (
    <>
      <Link href="/monitor/cases" className="mb-4 inline-flex items-center gap-1.5 text-ui text-muted hover:text-fg">
        <ArrowLeft className="size-4" /> {m.nav.cases}
      </Link>

      <div className="grid gap-4 xl:grid-cols-[1fr_360px]">
        <div className="min-w-0 space-y-4">
          {/* headline */}
          <Card strong className="overflow-hidden">
            <div aria-hidden className="absolute inset-y-0 left-0 w-1" style={{ background: SEV_COLOR[c.severity] }} />
            <CardBody className="pl-6 sm:pl-8">
              <div className="flex flex-wrap items-center gap-2">
                <SeverityBadge severity={c.severity} />
                <Badge>{m.cases.kind[c.kind]}</Badge>
                <StatusBadge status={c.status} />
                <span className="num ml-auto text-caption text-faint">#MON-{String(c.number).padStart(4, "0")}</span>
              </div>
              <h1 className="mt-4 font-display text-h3 leading-snug text-fg sm:text-h2">{pick(c, "title", locale)}</h1>
              <p className="mt-3 max-w-3xl text-body text-muted">{pick(c, "summary", locale)}</p>
              <div className="mt-4 flex flex-wrap gap-x-5 gap-y-1 text-caption text-faint">
                <span>{pick(c.product, "name", locale)}</span>
                <span>{regionName(c.region_code, locale)}</span>
                <span className="num">
                  {m.cases.window}: {fmtDate(c.window_start, locale)} → {fmtDate(c.window_end, locale, { year: true })}
                </span>
                <span className="inline-flex items-center gap-1">
                  <Bot className="size-3" aria-hidden /> {m.cases.writtenBy}: {c.written_by}
                </span>
              </div>
            </CardBody>
          </Card>

          {/* evidence: market */}
          <Card>
            <CardHeader>
              <CardTitle>{m.cases.evidence}</CardTitle>
              <span className={cn("num font-display text-h3", (c.change_pct ?? 0) > 0 ? "text-critical" : "text-success")}>{fmtPct(c.change_pct)}</span>
            </CardHeader>
            <CardBody>
              <SeriesChart
                data={marketData}
                series={[
                  { key: "market", label: `${m.cases.market} · ${regionName(c.region_code, locale)}`, color: "var(--chart-1)", area: true },
                  { key: "national", label: m.cases.nationalLine, color: "var(--fg-muted)", dashed: true, width: 1.5 },
                ]}
                band={{ low: "p25", high: "p75", color: "var(--chart-1)" }}
                highlight={{ from: c.window_start, to: c.window_end }}
                height={260}
              />
            </CardBody>
          </Card>

          {/* evidence: sellers */}
          {c.sellers.length ? (
            <Card>
              <CardHeader>
                <div>
                  <CardTitle>{m.cases.sellersChart}</CardTitle>
                  <div className="mt-1 text-caption text-faint">
                    {flagged.length} {m.cases.flagged.toLowerCase()} · {c.sellers.length - flagged.length} {m.cases.others.toLowerCase()}
                  </div>
                </div>
              </CardHeader>
              <CardBody>
                <SeriesChart data={sellerData} series={series} highlight={{ from: c.window_start, to: c.window_end }} height={280} />
              </CardBody>
            </Card>
          ) : null}

          {/* metrics */}
          <Card>
            <CardHeader>
              <CardTitle>{m.cases.metrics}</CardTitle>
            </CardHeader>
            <CardBody className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4">
              {metrics.map(([k, v]) => (
                <div key={k} className="rounded-xl border border-hairline bg-sunken px-3 py-2.5">
                  <div className="text-caption text-faint">{k}</div>
                  <div className="num mt-0.5 font-medium text-fg">{v}</div>
                </div>
              ))}
            </CardBody>
          </Card>
          <p className="text-caption text-faint">{m.cases.disclaimer}</p>
        </div>

        {/* actions + timeline */}
        <div className="space-y-4 xl:sticky xl:top-20 xl:self-start">
          <Card strong>
            <CardBody className="space-y-3">
              {canEdit ? (
                <>
                  {c.status === "open" ? (
                    <MagneticButton className="w-full" onClick={() => act("investigating")} loading={update.isPending}>
                      <Search /> {m.cases.startInvestigation}
                    </MagneticButton>
                  ) : null}
                  <textarea
                    value={note}
                    onChange={(e) => setNote(e.target.value)}
                    rows={3}
                    placeholder={m.cases.addNote}
                    aria-label={m.cases.addNote}
                    className="w-full resize-none rounded-[var(--radius-control)] border border-hairline bg-sunken px-3 py-2 text-ui text-fg placeholder:text-faint focus-visible:border-accent focus-visible:outline-none focus-visible:ring-4 focus-visible:ring-[var(--accent-soft)]"
                  />
                  <div className="grid grid-cols-2 gap-2">
                    <Button size="sm" onClick={() => act()} disabled={!note.trim() || update.isPending}>
                      <Send /> {m.cases.save}
                    </Button>
                    {c.status === "closed" || c.status === "false_positive" ? (
                      <Button size="sm" onClick={() => act("open")} disabled={update.isPending}>
                        <RotateCcw /> {m.cases.reopen}
                      </Button>
                    ) : (
                      <Button size="sm" onClick={() => act("closed")} disabled={update.isPending}>
                        <Check /> {m.cases.close}
                      </Button>
                    )}
                  </div>
                  {c.status !== "false_positive" ? (
                    <Button variant="ghost" size="sm" className="w-full" onClick={() => act("false_positive")} disabled={update.isPending}>
                      <X /> {m.cases.markFalse}
                    </Button>
                  ) : null}
                </>
              ) : null}
              <Button variant="secondary" className="w-full" onClick={pdf}>
                <FileDown /> {m.cases.pdf}
              </Button>
              <div className="text-caption text-faint">
                {c.notified_channels.length ? `${m.cases.notified}: ${c.notified_channels.join(", ")}` : m.cases.notNotified}
              </div>
            </CardBody>
          </Card>
          <Card>
            <CardHeader>
              <CardTitle>{m.cases.timeline}</CardTitle>
            </CardHeader>
            <CardBody>
              <ol className="relative space-y-4 border-l border-hairline pl-5">
                <li className="relative">
                  <span className="absolute -left-[25px] top-1 size-2.5 rounded-full ring-4 ring-[var(--bg)]" style={{ background: SEV_COLOR[c.severity] }} />
                  <div className="text-ui text-fg">{m.cases.detected}</div>
                  <div className="num text-caption text-faint">{fmtDate(c.detected_at, locale, { year: true, time: true })}</div>
                </li>
                {[...c.notes].map((n, i) => (
                  <li key={i} className="relative">
                    <span className="absolute -left-[25px] top-1 grid size-2.5 place-items-center rounded-full bg-[var(--accent-ink)] ring-4 ring-[var(--bg)]" />
                    <div className="flex flex-wrap items-center gap-2 text-ui text-fg">
                      {n.user}
                      {n.status ? <StatusBadge status={n.status as Schemas["CaseOut"]["status"]} /> : null}
                    </div>
                    {n.text ? (
                      <p className="mt-1 flex gap-1.5 text-ui text-muted">
                        <MessageSquare className="mt-0.5 size-3.5 shrink-0" aria-hidden /> {n.text}
                      </p>
                    ) : null}
                    <div className="num text-caption text-faint">{fmtDate(n.at, locale, { year: true, time: true })}</div>
                  </li>
                ))}
              </ol>
            </CardBody>
          </Card>
        </div>
      </div>
    </>
  );
}

function metricList(c: Schemas["CaseDetail"], m: ReturnType<typeof useI18n>["m"]): [string, string][] {
  const x = c.metrics as Record<string, unknown>;
  const out: [string, string][] = [];
  const num = (v: unknown, d = 1) => (typeof v === "number" ? v.toFixed(d).replace(".", ",") : String(v));
  if (x.robust_z !== undefined) out.push([m.cases.robustZ, `${num(x.robust_z)}σ`]);
  if (x.excess_pct !== undefined) out.push([m.cases.excess, fmtPct(x.excess_pct as number)]);
  if (x.median_change_pct !== undefined) out.push([m.cases.change, fmtPct(x.median_change_pct as number)]);
  if (x.mean_return_corr !== undefined) out.push([m.cases.corr, num(x.mean_return_corr, 2)]);
  if (x.sync_spread_days !== undefined) out.push([m.cases.spread, `${x.sync_spread_days} ${m.common.days}`]);
  if (x.active_sellers !== undefined) out.push([m.common.sellers, `${c.seller_count} / ${x.active_sellers}`]);
  if (x.claimed_pct !== undefined) out.push([m.cases.claimed, `−${num(x.claimed_pct)}%`]);
  if (x.real_pct !== undefined) out.push([m.cases.real, fmtPct(-(x.real_pct as number))]);
  if (x.reference_price !== undefined) out.push([m.cases.reference, fmtNum(x.reference_price as number)]);
  if (x.raised_pct !== undefined) out.push([m.cases.raised, fmtPct(x.raised_pct as number)]);
  if (x.gap_vs_market_pct !== undefined) out.push([m.cases.gap, fmtPct(x.gap_vs_market_pct as number)]);
  if (x.gap_vs_national_pct !== undefined) out.push([m.monitor.vsNational, fmtPct(x.gap_vs_national_pct as number)]);
  if (x.iso_score !== undefined) out.push(["Isolation Forest", num(x.iso_score, 3)]);
  if (x.baseline !== undefined) out.push(["Baseline", String(x.baseline)]);
  return out;
}

function DetailSkeleton() {
  return (
    <div className="grid gap-4 xl:grid-cols-[1fr_360px]">
      <div className="space-y-4">
        <Skeleton className="h-48 w-full rounded-[var(--radius-card)]" />
        <Skeleton className="h-80 w-full rounded-[var(--radius-card)]" />
      </div>
      <Skeleton className="h-72 w-full rounded-[var(--radius-card)]" />
    </div>
  );
}
