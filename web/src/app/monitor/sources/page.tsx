"use client";

import * as React from "react";
import { RefreshCw } from "lucide-react";
import { toast } from "sonner";
import { Card, CardBody, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge, Skeleton, Switch } from "@/components/ui/primitives";
import { MagneticButton } from "@/components/ui/button";
import { ErrorState, PageHeader } from "@/components/monitor/ui";
import { ADMIN_ROLES, useMe, useRuns, useSourceToggle, useSources, useStartRun } from "@/lib/api/hooks";
import { fmtDate, fmtNum, useI18n } from "@/lib/i18n";

const STATUS_TONE: Record<string, "success" | "warning" | "critical" | "neutral" | "accent"> = {
  ok: "success",
  running: "accent",
  error: "critical",
  blocked: "warning",
  idle: "neutral",
};

export default function SourcesPage() {
  const { m, locale } = useI18n();
  const me = useMe();
  const isAdmin = ADMIN_ROLES.has(me.data?.platform_role ?? "");
  const sources = useSources(isAdmin);
  const runs = useRuns(isAdmin);
  const toggle = useSourceToggle();
  const start = useStartRun();

  if (me.data && !isAdmin) return <ErrorState />;
  if (sources.isError) return <ErrorState onRetry={() => sources.refetch()} />;

  return (
    <>
      <PageHeader
        title={m.sources.title}
        lead={m.sources.lead}
        actions={
          <MagneticButton
            loading={start.isPending}
            onClick={() =>
              start.mutate(undefined, {
                onSuccess: () => toast.success(m.sources.queued),
                onError: () => toast.error(m.common.error),
              })
            }
          >
            <RefreshCw /> {m.sources.runNow}
          </MagneticButton>
        }
      />
      <div className="grid gap-4 lg:grid-cols-3">
        {sources.isLoading
          ? Array.from({ length: 3 }).map((_, i) => <Skeleton key={i} className="h-48 rounded-[var(--radius-card)]" />)
          : (sources.data ?? []).map((s) => (
              <Card key={s.id} interactive>
                <CardBody>
                  <div className="flex items-start justify-between gap-3">
                    <div>
                      <div className="font-medium text-fg">{s.name}</div>
                      <div className="mt-0.5 font-mono text-caption text-faint">
                        {s.id} · {s.kind}
                      </div>
                    </div>
                    <Switch
                      checked={s.enabled}
                      aria-label={m.sources.enabled}
                      onCheckedChange={(v) => toggle.mutate({ id: s.id, enabled: v }, { onError: () => toast.error(m.common.error) })}
                    />
                  </div>
                  <div className="mt-4 flex flex-wrap items-center gap-2">
                    <Badge tone={STATUS_TONE[s.status] ?? "neutral"}>{s.status}</Badge>
                    <span className="text-caption text-faint">
                      {m.sources.lastRun}: {s.last_run_at ? fmtDate(s.last_run_at, locale, { time: true }) : m.sources.never}
                    </span>
                  </div>
                  <div className="num mt-2 text-caption text-muted">
                    {fmtNum(s.last_items)} {m.sources.items} · {s.min_interval_s}s
                  </div>
                  {s.last_error ? <p className="mt-2 line-clamp-3 text-caption text-critical">{s.last_error}</p> : null}
                </CardBody>
              </Card>
            ))}
      </div>
      <Card className="mt-4">
        <CardHeader>
          <CardTitle>{m.sources.runs}</CardTitle>
        </CardHeader>
        <CardBody className="space-y-2">
          {(runs.data ?? []).map((r) => {
            const stats = r.stats as { sources?: Record<string, { observations?: number }>; cases?: { new?: number; updated?: number } };
            const obs = Object.values(stats.sources ?? {}).reduce((a, b) => a + (b.observations ?? 0), 0);
            return (
              <div key={r.id} className="flex flex-wrap items-center gap-x-4 gap-y-1 rounded-xl border border-hairline px-3 py-2 text-ui">
                <Badge tone={STATUS_TONE[r.status] ?? "neutral"}>{r.status}</Badge>
                <span className="num text-muted">{fmtDate(r.started_at, locale, { year: true, time: true })}</span>
                <span className="num text-faint">
                  {fmtNum(obs)} obs · +{stats.cases?.new ?? 0} / ~{stats.cases?.updated ?? 0}
                </span>
                {r.error ? <span className="truncate text-caption text-critical">{r.error}</span> : null}
              </div>
            );
          })}
        </CardBody>
      </Card>
    </>
  );
}
