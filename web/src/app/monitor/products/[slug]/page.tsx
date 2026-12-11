"use client";

import * as React from "react";
import Link from "next/link";
import { useParams, useSearchParams } from "next/navigation";
import { ArrowLeft } from "lucide-react";
import { Card, CardBody, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton, Tabs, TabsList, TabsTrigger } from "@/components/ui/primitives";
import { SeriesChart } from "@/components/charts/series-chart";
import { RegionTileMap } from "@/components/charts/region-tile-map";
import { ErrorState, Kpi, PageHeader, Select } from "@/components/monitor/ui";
import { useProduct } from "@/lib/api/hooks";
import { fmtNum, fmtPct, pick, useI18n } from "@/lib/i18n";
import { REGION_CODES, regionName } from "@/lib/regions";

function ProductView() {
  const { slug } = useParams<{ slug: string }>();
  const params = useSearchParams();
  const { m, locale } = useI18n();
  const [region, setRegion] = React.useState(params.get("region") ?? "UZ");
  const [days, setDays] = React.useState(180);
  const q = useProduct(slug, region, days);
  const d = q.data;

  if (q.isError) return <ErrorState onRetry={() => q.refetch()} />;
  const s = d?.series ?? [];
  const last = s.at(-1);
  const ago = (n: number) => s.at(-1 - n);
  const ch = (n: number) => (last && ago(n) ? (last.median / ago(n)!.median - 1) * 100 : null);

  return (
    <>
      <Link href="/monitor" className="mb-4 inline-flex items-center gap-1.5 text-ui text-muted hover:text-fg">
        <ArrowLeft className="size-4" /> {m.nav.overview}
      </Link>
      <PageHeader
        eyebrow={d ? `${d.product.size_value} ${d.product.size_unit} · ${d.product.category}` : " "}
        title={d ? pick(d.product, "name", locale) : m.common.loading}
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
      <div className="grid grid-cols-2 gap-3 sm:gap-4 xl:grid-cols-4">
        <Kpi label={m.monitor.avgPrice} value={last ? fmtNum(last.median) : "—"} sub={m.common.som} />
        <Kpi label={`7 ${m.common.days}`} value={fmtPct(ch(7))} tone={(ch(7) ?? 0) > 10 ? "text-critical" : undefined} />
        <Kpi label={`30 ${m.common.days}`} value={fmtPct(ch(30))} />
        <Kpi label={m.common.sellers} value={last ? fmtNum(last.n) : "—"} sub={regionName(region, locale)} />
      </div>
      <Card className="mt-4">
        <CardHeader>
          <div>
            <CardTitle>
              {m.monitor.avgPrice} · {regionName(region, locale)}
            </CardTitle>
            <div className="mt-1 text-caption text-faint">p25–p75</div>
          </div>
          <Tabs value={String(days)} onValueChange={(v) => setDays(Number(v))}>
            <TabsList aria-label={m.monitor.period}>
              {[30, 90, 180].map((x) => (
                <TabsTrigger key={x} value={String(x)} className="px-2.5 py-1 text-caption">
                  {x} {m.common.days}
                </TabsTrigger>
              ))}
            </TabsList>
          </Tabs>
        </CardHeader>
        <CardBody>
          {d ? (
            <SeriesChart
              data={s.map((p) => ({ day: p.day, median: p.median, p25: p.p25, p75: p.p75 }))}
              series={[{ key: "median", label: m.monitor.avgPrice, color: "var(--chart-1)", area: true }]}
              band={{ low: "p25", high: "p75", color: "var(--chart-1)" }}
              height={300}
            />
          ) : (
            <Skeleton className="h-[300px] w-full" />
          )}
        </CardBody>
      </Card>
      <Card className="mt-4">
        <CardHeader>
          <CardTitle>{m.monitor.regionMap}</CardTitle>
        </CardHeader>
        <CardBody>
          {d ? (
            <RegionTileMap
              regions={d.regions.map((r) => ({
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
            <Skeleton className="aspect-[3/1] w-full" />
          )}
        </CardBody>
      </Card>
    </>
  );
}

export default function ProductPage() {
  return (
    <React.Suspense>
      <ProductView />
    </React.Suspense>
  );
}
