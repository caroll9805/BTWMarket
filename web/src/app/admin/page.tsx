"use client";

import * as React from "react";
import { Building2, CheckCircle2, CircleSlash, Coins, Factory } from "lucide-react";
import { Card, CardBody, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/primitives";
import { Kpi, PageHeader } from "@/components/monitor/ui";
import { useAdminStats, useIntegrations } from "@/lib/api/ops";
import { useMe } from "@/lib/api/hooks";
import { fmtNum } from "@/lib/i18n";
import { useOpsT } from "@/lib/i18n/ops";
import { cn } from "@/lib/utils";

export default function AdminOverview() {
  const { o, a } = useOpsT();
  const me = useMe();
  const role = me.data?.platform_role ?? "";
  const stats = useAdminStats(["super_admin", "procurement_ops_admin"].includes(role));
  const integ = useIntegrations(role !== "support_admin" && !!role);
  const s = stats.data;
  const byStatus = Object.entries(s?.requests_by_status ?? {}).sort((x, y) => y[1] - x[1]);
  const max = Math.max(1, ...byStatus.map(([, v]) => v));
  const tr = (t: string) => o.admin.integrationDetails[t] ?? t; // unknown text (e.g. a live error) is shown as-is

  return (
    <>
      <PageHeader eyebrow={o.admin.roles[role] ?? role} title={o.admin.title} />
      <div className="grid grid-cols-2 gap-3 sm:gap-4 xl:grid-cols-3">
        <Kpi label={o.admin.organizations} icon={Building2} value={s ? fmtNum(s.organizations) : "—"} />
        <Kpi label={o.admin.suppliers} icon={Factory} value={s ? fmtNum(s.suppliers) : "—"} />
        <Kpi
          label={o.admin.commission}
          icon={Coins}
          tone="text-success"
          value={s ? Object.entries(s.recognized_commission).map(([cur, v]) => `${fmtNum(Number(v))} ${cur}`).join(" · ") || "0" : "—"}
        />
      </div>
      <div className="mt-4 grid items-start gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>{o.admin.requestsByStatus}</CardTitle>
          </CardHeader>
          <CardBody className="space-y-2">
            {!s ? (
              <Skeleton className="h-48 w-full" />
            ) : (
              byStatus.map(([k, v]) => (
                <div key={k} className="grid grid-cols-[1fr_2fr_auto] items-center gap-3 text-ui">
                  <span className="truncate text-muted">{(a.status as Record<string, string>)[k] ?? k}</span>
                  <div className="h-2 overflow-hidden rounded-full bg-sunken">
                    <div className="h-full rounded-full bg-[var(--chart-1)]" style={{ width: `${(v / max) * 100}%` }} />
                  </div>
                  <span className="num w-8 text-right text-fg">{v}</span>
                </div>
              ))
            )}
          </CardBody>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>{o.admin.integrations}</CardTitle>
          </CardHeader>
          <CardBody className="space-y-2">
            {!integ.data ? (
              <Skeleton className="h-48 w-full" />
            ) : (
              Object.entries(integ.data).map(([k, v]) => {
                const ok = v.configured;
                return (
                  <div key={k} className="flex items-start gap-3 rounded-xl border border-hairline px-3 py-2.5">
                    {ok ? <CheckCircle2 className="mt-0.5 size-4 text-success" aria-hidden /> : <CircleSlash className="mt-0.5 size-4 text-faint" aria-hidden />}
                    <div className="min-w-0 flex-1">
                      <div className="flex items-center justify-between gap-2 text-ui">
                        <span className="font-medium text-fg">{o.admin.integrationNames[k] ?? k.replace(/_/g, " ")}</span>
                        <span className={cn("text-caption", ok ? "text-success" : "text-faint")}>{ok ? o.admin.configured : o.admin.notConfigured}</span>
                      </div>
                      <div className="truncate text-caption text-faint">{tr(v.detail ?? v.provider ?? v.name ?? "")}{v.model ? ` · ${v.model}` : ""}</div>
                    </div>
                  </div>
                );
              })
            )}
          </CardBody>
        </Card>
      </div>
    </>
  );
}
