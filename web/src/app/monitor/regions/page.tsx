"use client";

import * as React from "react";
import Link from "next/link";
import { Card, CardBody, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge, Skeleton, Tabs, TabsList, TabsTrigger } from "@/components/ui/primitives";
import { RegionTileMap } from "@/components/charts/region-tile-map";
import { ErrorState, PageHeader, Select } from "@/components/monitor/ui";
import { useProducts, useRegionIndex, useRegions } from "@/lib/api/hooks";
import { fmtNum, fmtPct, pick, useI18n } from "@/lib/i18n";
import { cn } from "@/lib/utils";

export default function RegionsPage() {
  const { m, locale } = useI18n();
  const [product, setProduct] = React.useState("flour-premium-50kg");
  const [mode, setMode] = React.useState<"gap" | "change">("gap");
  const [selected, setSelected] = React.useState<string | null>(null);
  const products = useProducts();
  const regions = useRegions(product);
  const idx = useRegionIndex();
  const idxBy = new Map((idx.data ?? []).map((r) => [r.code, r]));
  const rows = [...(regions.data ?? [])].sort((a, b) => (b.gap_pct ?? -999) - (a.gap_pct ?? -999));

  if (regions.isError) return <ErrorState onRetry={() => regions.refetch()} />;

  return (
    <>
      <PageHeader
        title={m.regions.title}
        lead={m.regions.lead}
        actions={
          <Select label={m.common.product} value={product} onChange={(e) => setProduct(e.target.value)} className="w-64">
            {(products.data ?? []).map((p) => (
              <option key={p.slug} value={p.slug}>
                {pick(p, "name", locale)}
              </option>
            ))}
          </Select>
        }
      />
      <div className="grid items-start gap-4 xl:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>{m.monitor.regionMap}</CardTitle>
            <Tabs value={mode} onValueChange={(v) => setMode(v as "gap" | "change")}>
              <TabsList aria-label={m.monitor.mapMode}>
                <TabsTrigger value="gap" className="px-2.5 py-1 text-caption">
                  {m.monitor.mapGap}
                </TabsTrigger>
                <TabsTrigger value="change" className="px-2.5 py-1 text-caption">
                  {m.monitor.mapChange}
                </TabsTrigger>
              </TabsList>
            </Tabs>
          </CardHeader>
          <CardBody>
            {regions.data ? (
              <RegionTileMap
                metricLabel={mode === "gap" ? m.monitor.vsNational : m.monitor.mapChange}
                regions={regions.data.map((r) => ({
                  id: r.code,
                  name: pick(r, "name", locale),
                  short: r.short,
                  col: r.col,
                  row: r.row,
                  gap: mode === "gap" ? r.gap_pct : r.change_30d,
                  status: r.status,
                  extra: r.price ? `${fmtNum(r.price)} ${m.common.som}` : undefined,
                }))}
                selected={selected}
                onSelect={(id) => setSelected((s) => (s === id ? null : id))}
              />
            ) : (
              <Skeleton className="aspect-[3/1] w-full" />
            )}
          </CardBody>
        </Card>
        <Card>
          <CardBody className="overflow-x-auto px-0 sm:px-0">
            <table className="w-full min-w-[520px] text-ui">
              <thead>
                <tr className="text-left text-caption text-faint">
                  <th className="px-5 py-2 font-medium">{m.common.region}</th>
                  <th className="px-3 py-2 text-right font-medium">{m.monitor.avgPrice}</th>
                  <th className="px-3 py-2 text-right font-medium">{m.monitor.mapGap}</th>
                  <th className="px-3 py-2 text-right font-medium">30 {m.common.days}</th>
                  <th className="px-5 py-2 text-right font-medium">{m.regions.indexCol}</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((r) => {
                  const ri = idxBy.get(r.code);
                  return (
                    <tr
                      key={r.code}
                      className={cn("border-t border-hairline transition-colors hover:bg-sunken", selected === r.code && "bg-accent-soft")}
                      onMouseEnter={() => setSelected(r.code)}
                    >
                      <td className="px-5 py-2.5">
                        <Link href={`/monitor/products/${product}?region=${r.code}`} className="text-fg hover:text-accent-ink">
                          {pick(r, "name", locale)}
                        </Link>
                        {r.status !== "ok" ? (
                          <Badge tone={r.status === "info" ? "accent" : r.status} className="ml-2">
                            {m.cases.severity[r.status]}
                          </Badge>
                        ) : null}
                      </td>
                      <td className="num px-3 py-2.5 text-right text-fg">{r.price ? fmtNum(r.price) : "—"}</td>
                      <td className={cn("num px-3 py-2.5 text-right font-medium", (r.gap_pct ?? 0) >= 10 ? "text-critical" : (r.gap_pct ?? 0) >= 4 ? "text-warning" : (r.gap_pct ?? 0) <= -4 ? "text-success" : "text-muted")}>
                        {fmtPct(r.gap_pct)}
                      </td>
                      <td className="num px-3 py-2.5 text-right text-muted">{fmtPct(r.change_30d)}</td>
                      <td className="num px-5 py-2.5 text-right text-muted">
                        {ri ? (
                          <>
                            {ri.value.toFixed(1).replace(".", ",")} <span className="text-caption text-faint">({fmtPct(ri.change_30d)})</span>
                          </>
                        ) : (
                          "—"
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </CardBody>
        </Card>
      </div>
    </>
  );
}
