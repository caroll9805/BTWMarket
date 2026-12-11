"use client";

import * as React from "react";
import * as Dialog from "@radix-ui/react-dialog";
import { motion } from "framer-motion";
import { Check, Copy, CreditCard, Hourglass, Minus, Sparkles } from "lucide-react";
import { toast } from "sonner";
import { Card, CardBody, CardHeader, CardTitle } from "@/components/ui/card";
import { Button, MagneticButton } from "@/components/ui/button";
import { Badge, Skeleton, Tabs, TabsList, TabsTrigger } from "@/components/ui/primitives";
import { ErrorState, PageHeader } from "@/components/monitor/ui";
import type { Schemas } from "@/lib/api/client";
import { useBillingMutations, usePlans, useSubscription } from "@/lib/api/ops";
import { fmtDate, fmtNum } from "@/lib/i18n";
import { useOpsT } from "@/lib/i18n/ops";
import { cn } from "@/lib/utils";

type Plan = Schemas["PlanOut"];

function featureValue(v: unknown, unlimited: string, agentModes: readonly string[]): string | null {
  if (!v || typeof v !== "object") return null;
  const o = v as Record<string, unknown>;
  if ("enabled" in o) return o.enabled ? "✓" : null;
  if ("mode" in o) return `${o.mode} · ${agentModes[Number(o.mode) - 1] ?? ""}`;
  if ("limit" in o) return o.limit === null ? unlimited : fmtNum(Number(o.limit));
  return null;
}

/** Plans for the signed-in organization's audience (buyer or supplier). Paid changes create an invoice; nothing is charged here. */
export function BillingPage() {
  const { o, a, m, locale } = useOpsT();
  const plans = usePlans();
  const sub = useSubscription();
  const mut = useBillingMutations();
  const [period, setPeriod] = React.useState<"monthly" | "yearly">("monthly");
  const [confirm, setConfirm] = React.useState<Plan | null>(null);
  const s = sub.data;

  if (plans.isError || sub.isError) return <ErrorState onRetry={() => (plans.refetch(), sub.refetch())} />;

  async function change() {
    if (!confirm) return;
    try {
      const r = await mut.change.mutateAsync({ plan_code: confirm.code, period });
      toast.success(r.pending ? o.billing.requested : o.billing.switched);
      setConfirm(null);
    } catch (e) {
      toast.error(e instanceof Error ? e.message : a.common.error);
    }
  }
  const price = (p: Plan) => Number(period === "yearly" ? p.price_yearly : p.price_monthly);

  return (
    <>
      <PageHeader title={o.billing.title} lead={o.billing.lead} />
      <div className="grid gap-4 lg:grid-cols-[1fr_1.2fr]">
        <Card strong>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <CreditCard className="size-4 text-accent-ink" aria-hidden /> {o.billing.current}
            </CardTitle>
          </CardHeader>
          <CardBody>
            {s ? (
              <>
                <div className="font-display text-h1 text-fg">{s.plan_name}</div>
                <div className="mt-1 text-caption text-faint">
                  {s.period === "yearly" ? o.billing.yearly : o.billing.monthly}
                  {s.current_period_end ? ` · ${o.billing.until} ${fmtDate(s.current_period_end, locale, { year: true })}` : ""}
                </div>
                <div className="mt-5 grid grid-cols-2 gap-3">
                  {s.usage.active_requests != null ? (
                    <div className="rounded-xl border border-hairline px-3 py-2.5">
                      <div className="text-caption text-faint">{o.billing.activeRequests}</div>
                      <div className="num font-display text-h3 text-fg">
                        {s.usage.active_requests}
                        <span className="text-ui text-faint"> / {featureValue((s.features as Record<string, unknown>).max_active_requests, "∞", []) ?? "∞"}</span>
                      </div>
                    </div>
                  ) : null}
                  {s.usage.products != null ? (
                    <div className="rounded-xl border border-hairline px-3 py-2.5">
                      <div className="text-caption text-faint">{o.billing.products}</div>
                      <div className="num font-display text-h3 text-fg">
                        {s.usage.products}
                        <span className="text-ui text-faint"> / {featureValue((s.features as Record<string, unknown>).catalog_limit, "∞", []) ?? "50"}</span>
                      </div>
                    </div>
                  ) : null}
                  <div className="rounded-xl border border-hairline px-3 py-2.5">
                    <div className="text-caption text-faint">{o.billing.aiMessages}</div>
                    <div className="num font-display text-h3 text-fg">
                      {s.usage.ai_messages_this_month ?? 0}
                      <span className="text-ui text-faint"> / {featureValue((s.features as Record<string, unknown>).ai_messages_per_month, "∞", []) ?? "∞"}</span>
                    </div>
                  </div>
                </div>
              </>
            ) : (
              <Skeleton className="h-40 w-full" />
            )}
          </CardBody>
        </Card>
        {s?.pending ? (
          <Card className="ring-1 ring-[color-mix(in_oklab,var(--warning)_45%,transparent)]">
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <Hourglass className="size-4 text-warning" aria-hidden /> {o.billing.pending}
              </CardTitle>
              <Badge tone="warning">{s.pending.plan_name}</Badge>
            </CardHeader>
            <CardBody className="space-y-3">
              <div className="num font-display text-h1 text-fg">
                {s.pending.amount} <span className="text-body text-muted">{s.pending.currency}</span>
              </div>
              <div className="flex items-center justify-between gap-3 rounded-xl border border-hairline bg-sunken px-3 py-2.5">
                <div>
                  <div className="text-caption text-faint">{o.billing.reference}</div>
                  <div className="num font-mono text-body text-fg">{s.pending.reference}</div>
                </div>
                <Button variant="ghost" size="icon" aria-label="Copy" onClick={() => navigator.clipboard?.writeText(s.pending!.reference).then(() => toast.success(s.pending!.reference))}>
                  <Copy />
                </Button>
              </div>
              <p className="text-ui text-muted">{o.billing.invoiceInstructions}</p>
              <Button variant="ghost" size="sm" loading={mut.cancel.isPending} onClick={() => mut.cancel.mutate()}>
                {o.billing.cancelPending}
              </Button>
            </CardBody>
          </Card>
        ) : (
          <Card>
            <CardBody className="flex h-full flex-col justify-center gap-2">
              <Sparkles className="size-5 text-accent-ink" aria-hidden />
              <p className="text-ui text-muted">{o.billing.lead}</p>
            </CardBody>
          </Card>
        )}
      </div>

      <div className="mt-8 flex justify-center">
        <Tabs value={period} onValueChange={(v) => setPeriod(v as "monthly" | "yearly")}>
          <TabsList>
            <TabsTrigger value="monthly">{o.billing.monthly}</TabsTrigger>
            <TabsTrigger value="yearly">{o.billing.yearly} −17%</TabsTrigger>
          </TabsList>
        </Tabs>
      </div>
      <div className="mt-5 grid gap-4 md:grid-cols-3">
        {plans.isLoading
          ? Array.from({ length: 3 }).map((_, i) => <Skeleton key={i} className="h-96 rounded-[var(--radius-card)]" />)
          : (plans.data ?? []).map((p, i) => {
              const feats = Object.entries(p.features);
              const popular = i === 1;
              return (
                <motion.div key={p.code} initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: i * 0.06 }}>
                  <Card interactive strong={popular} className={cn("h-full", p.current && "ring-1 ring-[color-mix(in_oklab,var(--success)_50%,transparent)]", popular && !p.current && "ring-1 ring-[color-mix(in_oklab,var(--accent)_45%,transparent)]")}>
                    <CardBody className="flex h-full flex-col">
                      <div className="flex items-center justify-between">
                        <span className="font-display text-h3 text-fg">{p.name}</span>
                        {p.current ? <Badge tone="success">{o.billing.currentBadge}</Badge> : s?.pending?.plan_code === p.code ? <Badge tone="warning">{o.billing.pending}</Badge> : null}
                      </div>
                      <div className="mt-4 flex items-baseline gap-1">
                        <span className="num font-display text-h1 text-fg">{price(p) ? `$${fmtNum(price(p))}` : m.landing.free}</span>
                        {price(p) ? <span className="text-ui text-faint">{period === "yearly" ? o.billing.perYear : o.billing.perMonth}</span> : null}
                      </div>
                      <ul className="mt-6 space-y-2.5">
                        {feats.map(([k, v]) => {
                          const val = featureValue(v, o.billing.unlimited, a.req.modes);
                          return (
                            <li key={k} className="flex items-start gap-2.5 text-ui">
                              {val ? <Check className="mt-0.5 size-4 shrink-0 text-success" aria-hidden /> : <Minus className="mt-0.5 size-4 shrink-0 text-faint" aria-hidden />}
                              <span className={val ? "text-muted" : "text-faint"}>
                                {o.billing.features[k] ?? k}
                                {val && val !== "✓" ? <span className="num ml-1 text-fg">{val}</span> : null}
                              </span>
                            </li>
                          );
                        })}
                      </ul>
                      <div className="mt-auto pt-8">
                        {p.current ? null : popular ? (
                          <MagneticButton className="w-full" onClick={() => setConfirm(p)}>
                            {o.billing.choose}
                          </MagneticButton>
                        ) : (
                          <Button className="w-full" onClick={() => setConfirm(p)}>
                            {o.billing.choose}
                          </Button>
                        )}
                      </div>
                    </CardBody>
                  </Card>
                </motion.div>
              );
            })}
      </div>

      <Dialog.Root open={!!confirm} onOpenChange={(v) => !v && setConfirm(null)}>
        <Dialog.Portal>
          <Dialog.Overlay className="fixed inset-0 z-50 bg-black/50 backdrop-blur-sm" />
          <Dialog.Content className="glass-strong fixed left-1/2 top-1/2 z-50 w-[calc(100%-32px)] max-w-md -translate-x-1/2 -translate-y-1/2 rounded-2xl !bg-[var(--bg-elevated)] p-6">
            <Dialog.Title className="font-display text-h3 text-fg">{confirm?.name}</Dialog.Title>
            <Dialog.Description className="mt-2 text-ui text-muted">
              {confirm && price(confirm) ? o.billing.requested : o.billing.switched}
            </Dialog.Description>
            {confirm && price(confirm) ? (
              <div className="num mt-4 rounded-xl border border-hairline bg-sunken px-4 py-3 font-display text-h3 text-fg">
                ${fmtNum(price(confirm))} {period === "yearly" ? o.billing.perYear : o.billing.perMonth}
              </div>
            ) : null}
            <div className="mt-6 flex justify-end gap-2">
              <Dialog.Close asChild>
                <Button variant="ghost">{a.common.cancel}</Button>
              </Dialog.Close>
              <Button variant="primary" loading={mut.change.isPending} onClick={change}>
                {o.billing.choose}
              </Button>
            </div>
          </Dialog.Content>
        </Dialog.Portal>
      </Dialog.Root>
    </>
  );
}
