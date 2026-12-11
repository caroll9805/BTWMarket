"use client";

import * as React from "react";
import Link from "next/link";
import { ArrowRight, Database, FolderSearch, Gauge, TrendingUp } from "lucide-react";
import { Card, CardBody, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge, Skeleton, Tabs, TabsList, TabsTrigger } from "@/components/ui/primitives";
import { AnimatedNumber } from "@/components/motion";
import { SeriesChart } from "@/components/charts/series-chart";
import { Sparkline } from "@/components/charts/sparkline";
import { RegionTileMap } from "@/components/charts/region-tile-map";
import { CaseRow, ErrorState, Kpi, PageHeader, Select } from "@/components/monitor/ui";
import { useIndex, useOverview, useProducts, useRegions } from "@/lib/api/hooks";
import { fmtDate, fmtNum, fmtPct, pick, useI18n } from "@/lib/i18n";
import { REGION_CODES, regionName } from "@/lib/regions";
import { cn } from "@/lib/utils";

const STATUS_TONE = { ok: "success", info: "accent", warning: "warning", critical: "critical" } as const;

export default function MonitorOverview() {
  const { m, locale } = useI18n();
  const [region, setRegion] = React.useState("UZ");
  const [days, setDays] = React.useState(90);
  const [mapProduct, setMapProduct] = React.useState("flour-premium-50kg");
  const overview = useOverview();
  const index = useIndex(region, days);
  const products = useProducts(region);
  const regions = useRegions(mapProduct);
  const o = overview.data;

  if (overview.isError) return <ErrorState onRetry={() => overview.refetch()} />;

  return (
    <>
      <PageHeader
        eyebrow={o?.last_update ? `${m.common.updated} · ${fmtDate(o.last_update, locale, { year: true })}` : m.common.loading}
        title={m.monitor.title}
        actions={
          <Select label={m.common.region} value={region} onChange={(e) => setRegion(e.target.value)} className="w-56">
            <option value="UZ">{m.common.national}</option>
            {REGION_CODES.map((c) => (
              <option key={c} value={c}>
                {regionName(c, locale)}
              </option>
            ))}
          </Select>
        }
      />

      {/* KPIs */}
      <div className="grid grid-cols-2 gap-3 sm:gap-4 xl:grid-cols-4">
        <Kpi
          label={m.monitor.indexTitle}
          icon={Gauge}
          value={index.data ? <AnimatedNumber value={index.data.value} format={(n) => n.toFixed(1).replace(".", ",")} /> : <Skeleton className="h-8 w-24" />}
          sub={index.data ? `${m.monitor.indexBase} · ${fmtDate(index.data.base_day, locale)}` : null}
        />
        <Kpi
          label={m.monitor.change30}
          icon={TrendingUp}
          tone={(index.data?.change_30d ?? 0) > 2 ? "text-warning" : undefined}
          value={index.data ? fmtPct(index.data.change_30d) : <Skeleton className="h-8 w-20" />}
          sub={index.data ? `7d: ${fmtPct(index.data.change_7d)}` : null}
        />
        <Kpi
          label={m.monitor.openCases}
          icon={FolderSearch}
          tone={o?.counts.critical ? "text-critical" : undefined}
          value={o ? <AnimatedNumber value={o.counts.open} /> : <Skeleton className="h-8 w-12" />}
          sub={
            o ? (
              <span className="flex flex-wrap gap-x-3">
                <span className="text-critical">● {o.counts.critical} {m.cases.severity.critical.toLowerCase()}</span>
                <span className="text-warning">● {o.counts.warning}</span>
                <span>+{o.counts.new_7d} {m.monitor.newThisWeek}</span>
              </span>
            ) : null
          }
        />
        <Kpi
          label={m.monitor.tracked}
          icon={Database}
          value={o ? <AnimatedNumber value={o.observations} format={(n) => fmtNum(n)} /> : <Skeleton className="h-8 w-28" />}
          sub={o ? `${m.monitor.observations} · ${fmtNum(o.sellers)} ${m.common.sellers}` : null}
        />
      </div>

      {/* index chart + basket */}
      <div className="mt-4 grid gap-4 xl:grid-cols-[1fr_340px]">
        <Card>
          <CardHeader>
            <div>
              <CardTitle>
                {m.monitor.indexTitle} · {regionName(region, locale)}
              </CardTitle>
              <div className="mt-1 text-caption text-faint">Laspeyres · {m.monitor.indexBase}</div>
            </div>
            <Tabs value={String(days)} onValueChange={(v) => setDays(Number(v))}>
              <TabsList aria-label={m.monitor.period}>
                {[30, 90, 180].map((d) => (
                  <TabsTrigger key={d} value={String(d)} className="px-2.5 py-1 text-caption">
                    {d} {m.common.days}
                  </TabsTrigger>
                ))}
              </TabsList>
            </Tabs>
          </CardHeader>
          <CardBody>
            {index.data ? (
              <SeriesChart
                data={index.data.series.map((p) => ({ day: p.day, value: p.value }))}
                series={[{ key: "value", label: m.monitor.indexTitle, color: "var(--chart-1)", area: true }]}
                baseline={100}
                format={(v) => v.toFixed(1).replace(".", ",")}
                height={280}
              />
            ) : (
              <Skeleton className="h-[280px] w-full" />
            )}
          </CardBody>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>{m.monitor.basket}</CardTitle>
          </CardHeader>
          <CardBody className="space-y-3">
            {index.data
              ? index.data.weights.map((w) => {
                  const p = products.data?.find((x) => x.slug === w.slug);
                  const rel = (w.relative ?? 100) - 100;
                  return (
                    <div key={w.slug}>
                      <div className="flex items-baseline justify-between gap-2 text-ui">
                        <span className="truncate text-fg">{p ? pick(p, "name", locale) : w.slug}</span>
                        <span className={cn("num shrink-0 text-caption", rel > 10 ? "text-critical" : rel > 3 ? "text-warning" : rel < 0 ? "text-success" : "text-muted")}>
                          {fmtPct(rel)}
                        </span>
                      </div>
                      <div className="mt-1.5 h-1.5 overflow-hidden rounded-full bg-sunken" title={`${m.monitor.weight}: ${(w.weight * 100).toFixed(1)}%`}>
                        <div className="h-full rounded-full bg-[var(--chart-1)]" style={{ width: `${Math.max(2, w.weight * 100 * 2.2)}%` }} />
                      </div>
                    </div>
                  );
                })
              : Array.from({ length: 8 }).map((_, i) => <Skeleton key={i} className="h-7 w-full" />)}
            <p className="pt-1 text-caption text-faint">
              {m.monitor.weight} · {m.monitor.vsBase}
            </p>
          </CardBody>
        </Card>
      </div>

      {/* latest cases + map */}
      <div className="mt-4 grid items-start gap-4 xl:grid-cols-[1.25fr_1fr]">
        <Card>
          <CardHeader>
            <CardTitle>{m.monitor.latest}</CardTitle>
            <Button variant="ghost" size="sm" asChild>
              <Link href="/monitor/cases">
                {m.monitor.viewAll} <ArrowRight />
              </Link>
            </Button>
          </CardHeader>
          <CardBody className="space-y-3">
            {o ? o.latest_cases.map((c) => <CaseRow key={c.id} c={c} compact />) : Array.from({ length: 4 }).map((_, i) => <Skeleton key={i} className="h-24 w-full rounded-2xl" />)}
          </CardBody>
        </Card>
        <Card>
          <CardHeader className="flex-wrap">
            <CardTitle>{m.monitor.regionMap}</CardTitle>
            <Select label={m.common.product} value={mapProduct} onChange={(e) => setMapProduct(e.target.value)} className="w-52">
              {(products.data ?? []).map((p) => (
                <option key={p.slug} value={p.slug}>
                  {pick(p, "name", locale)}
                </option>
              ))}
            </Select>
          </CardHeader>
          <CardBody>
            {regions.data ? (
              <RegionTileMap
                regions={regions.data.map((r) => ({
                  id: r.code,
                  name: pick(r, "name", locale),
                  short: r.short,
                  col: r.col,
                  row: r.row,
                  gap: r.gap_pct,
                  status: r.status,
                  extra: r.price ? `${fmtNum(r.price)} ${m.common.som}` : undefined,
                }))}
                selected={region === "UZ" ? null : region}
                onSelect={(id) => setRegion((cur) => (cur === id ? "UZ" : id))}
              />
            ) : (
              <Skeleton className="aspect-[9/3] w-full" />
            )}
          </CardBody>
        </Card>
      </div>

      {/* products table */}
      <Card className="mt-4">
        <CardHeader>
          <CardTitle>
            {m.monitor.productsTitle} · {regionName(region, locale)}
          </CardTitle>
        </CardHeader>
        <CardBody className="overflow-x-auto px-0 sm:px-0">
          <table className="w-full min-w-[680px] text-ui">
            <thead>
              <tr className="text-left text-caption text-faint">
                <th className="px-5 py-2 font-medium sm:px-6">{m.common.product}</th>
                <th className="px-3 py-2 text-right font-medium">{m.monitor.avgPrice}</th>
                <th className="px-3 py-2 text-right font-medium">7 {m.common.days}</th>
                <th className="px-3 py-2 text-right font-medium">30 {m.common.days}</th>
                <th className="px-3 py-2 font-medium">{m.monitor.trend}</th>
                <th className="px-5 py-2 font-medium sm:px-6">{m.monitor.status}</th>
              </tr>
            </thead>
            <tbody>
              {(products.data ?? []).map((p) => {
                const tone = STATUS_TONE[p.status];
                const color = p.status === "ok" ? "var(--chart-1)" : p.status === "info" ? "var(--accent-ink)" : `var(--${tone})`;
                return (
                  <tr key={p.slug} className="group border-t border-hairline transition-colors hover:bg-sunken">
                    <td className="px-5 py-3 sm:px-6">
                      <Link href={`/monitor/products/${p.slug}${region !== "UZ" ? `?region=${region}` : ""}`} className="font-medium text-fg group-hover:text-accent-ink">
                        {pick(p, "name", locale)}
                      </Link>
                      <div className="text-caption text-faint">
                        {p.size_value} {p.size_unit} · {p.sellers} {m.common.sellers}
                      </div>
                    </td>
                    <td className="num px-3 py-3 text-right text-fg">{fmtNum(p.price)}</td>
                    <td className={cn("num px-3 py-3 text-right font-medium", (p.change_7d ?? 0) > 10 ? "text-critical" : (p.change_7d ?? 0) > 3 ? "text-warning" : (p.change_7d ?? 0) < 0 ? "text-success" : "text-muted")}>
                      {fmtPct(p.change_7d)}
                    </td>
                    <td className="num px-3 py-3 text-right text-muted">{fmtPct(p.change_30d)}</td>
                    <td className="px-3 py-3">
                      <Sparkline data={p.spark} tone={color} label={pick(p, "name", locale)} />
                    </td>
                    <td className="px-5 py-3 sm:px-6">
                      <Badge tone={tone}>{p.status === "ok" ? m.monitor.statusOk : m.cases.severity[p.status]}</Badge>
                    </td>
                  </tr>
                );
              })}
              {products.isLoading
                ? Array.from({ length: 6 }).map((_, i) => (
                    <tr key={i}>
                      <td colSpan={6} className="px-5 py-2 sm:px-6">
                        <Skeleton className="h-10 w-full" />
                      </td>
                    </tr>
                  ))
                : null}
            </tbody>
          </table>
        </CardBody>
      </Card>
    </>
  );
}
