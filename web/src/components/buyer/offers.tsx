"use client";

import * as React from "react";
import * as Dialog from "@radix-ui/react-dialog";
import { motion } from "framer-motion";
import { Award, BadgeCheck, Ban, CircleAlert, Clock, Crown, Gauge, Zap } from "lucide-react";
import { toast } from "sonner";
import { Card, CardBody, CardHeader, CardTitle } from "@/components/ui/card";
import { Button, MagneticButton } from "@/components/ui/button";
import { Badge, Skeleton } from "@/components/ui/primitives";
import { Flag, ScoreBar, money } from "@/components/buyer/bits";
import type { Comparison, ProcRequest, Ranked } from "@/lib/api/procurement";
import { useReqMutations } from "@/lib/api/procurement";
import { fmtDate } from "@/lib/i18n";
import { useAppT } from "@/lib/i18n/app";
import { cn } from "@/lib/utils";

const LABEL_ICON: Record<string, React.ElementType> = { cheapest_eligible: Crown, best_overall: Award, fastest_eligible: Zap, highest_verified: BadgeCheck, best_value: Gauge };
const LABEL_TONE: Record<string, "success" | "accent" | "warning" | "neutral"> = { cheapest_eligible: "success", best_overall: "accent", fastest_eligible: "neutral", highest_verified: "neutral", best_value: "neutral" };

function Labels({ r }: { r: Ranked }) {
  const { a } = useAppT();
  return (
    <div className="flex flex-wrap gap-1">
      {r.labels.map((l) => {
        const Icon = LABEL_ICON[l] ?? Award;
        return (
          <Badge key={l} tone={LABEL_TONE[l] ?? "neutral"}>
            <Icon /> {a.req.labels[l] ?? l}
          </Badge>
        );
      })}
    </div>
  );
}

/** Weighted offer comparison with one primary action: select. Selection opens a confirm dialog — nothing is signed. */
export function OffersTable({ req, comp, loading }: { req: ProcRequest; comp: Comparison | undefined; loading: boolean }) {
  const { a, m, locale } = useAppT();
  const mut = useReqMutations(req.id);
  const [confirm, setConfirm] = React.useState<Ranked | null>(null);
  const selectedId = req.selected_quotation_id;
  const canSelect = req.status === "awaiting_buyer_selection";
  const best = comp?.ranking.highlights.best_overall;

  async function doSelect() {
    if (!confirm) return;
    try {
      await mut.select.mutateAsync(confirm.quotation_id);
      toast.success(a.req.selected);
      setConfirm(null);
    } catch (e) {
      toast.error(e instanceof Error ? e.message : a.common.error);
    }
  }

  if (loading && !comp) return <Skeleton className="h-72 w-full rounded-[var(--radius-card)]" />;
  if (!comp || (!comp.ranking.ranked.length && !comp.ranking.excluded.length)) return null;
  const ranked = comp.ranking.ranked;

  return (
    <Card>
      <CardHeader>
        <div>
          <CardTitle>{a.req.offers}</CardTitle>
          <p className="mt-1 max-w-3xl text-caption text-faint">{a.req.offersLead}</p>
        </div>
      </CardHeader>
      <CardBody className="space-y-3">
        {ranked.map((r, i) => {
          const d = comp.details[r.quotation_id];
          const q = d?.quotation;
          const isSelected = selectedId === r.quotation_id;
          const isBest = best === r.quotation_id;
          return (
            <motion.div
              key={r.quotation_id}
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ delay: i * 0.06, duration: 0.4, ease: [0.16, 1, 0.3, 1] }}
              className={cn(
                "relative rounded-2xl border p-4 sm:p-5",
                isSelected ? "border-[color-mix(in_oklab,var(--success)_50%,transparent)] bg-success-soft" : isBest ? "border-[color-mix(in_oklab,var(--accent)_40%,transparent)] bg-accent-soft" : "border-hairline bg-surface-1",
              )}
            >
              {/* row 1: who + verdict + the one action */}
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div className="min-w-0">
                  <div className="flex items-center gap-2">
                    <span className="num grid size-6 shrink-0 place-items-center rounded-full bg-sunken text-caption text-muted">{r.position}</span>
                    <span className="truncate font-medium text-fg sm:text-[15px]">{r.supplier}</span>
                    <Flag country={d?.supplier.country} />
                  </div>
                  <div className="mt-2">
                    <Labels r={r} />
                  </div>
                </div>
                <div className="shrink-0">
                  {isSelected ? (
                    <Badge tone="success">
                      <BadgeCheck /> {a.req.selected}
                    </Badge>
                  ) : canSelect ? (
                    isBest ? (
                      <MagneticButton onClick={() => setConfirm(r)}>{a.req.select}</MagneticButton>
                    ) : (
                      <Button onClick={() => setConfirm(r)}>{a.req.select}</Button>
                    )
                  ) : null}
                </div>
              </div>
              {/* row 2: the numbers that decide */}
              <div className="mt-4 grid grid-cols-2 gap-x-4 gap-y-3 border-t border-hairline pt-4 md:grid-cols-[1.6fr_1fr_1fr_1fr]">
                <div className="min-w-0">
                  <div className="text-caption text-faint">{a.req.total}</div>
                  <div className="num font-display text-[1.15rem] leading-tight text-fg sm:text-h3">{money(r.landed_total, comp.target_currency, m.common.som)}</div>
                  {d?.landed_cost && !d.landed_cost.is_complete ? (
                    <div className="mt-0.5 flex items-center gap-1 text-caption text-warning" title={d.landed_cost.missing_components.join(", ")}>
                      <CircleAlert className="size-3 shrink-0" aria-hidden /> <span className="truncate">{a.req.incomplete}</span>
                    </div>
                  ) : null}
                </div>
                <div className="min-w-0">
                  <div className="text-caption text-faint">{a.req.unitPrice}</div>
                  <div className="num text-ui text-fg">{money(q?.unit_price, q?.currency, m.common.som)}</div>
                  <div className="text-caption text-faint">
                    {q?.incoterm ?? ""} {q?.moq ? `· MOQ ${q.moq}` : ""}
                  </div>
                </div>
                <div className="min-w-0">
                  <div className="text-caption text-faint">{a.req.delivery}</div>
                  <div className="num inline-flex items-center gap-1 text-ui text-fg">
                    <Clock className="size-3.5 text-faint" aria-hidden />
                    {r.arrival ? fmtDate(r.arrival, locale) : a.req.missing}
                  </div>
                  <div className="line-clamp-1 text-caption text-faint" title={q?.payment_terms ?? ""}>
                    {q?.payment_terms ?? a.common.none}
                  </div>
                </div>
                <div className="min-w-0">
                  <div className="flex items-center justify-between text-caption text-faint">
                    <span>{a.req.score}</span>
                    <span className="num font-medium text-fg">{Math.round(r.score * 100)}</span>
                  </div>
                  <ScoreBar value={r.score} className="mt-1.5" />
                  <div className="mt-1.5 text-caption text-faint">
                    {a.req.rating}: <span className="num text-muted">{Math.round((d?.risk.reliability ?? 0) * 100)}</span>
                  </div>
                </div>
              </div>
              {r.warnings.length ? (
                <ul className="mt-3 flex flex-wrap gap-x-4 gap-y-1 text-caption text-faint">
                  {r.warnings
                    .filter((w) => !(w.startsWith("Landed cost incomplete") && d?.landed_cost && !d.landed_cost.is_complete)) // already shown under the total
                    .map((w) => (
                      <li key={w} className="inline-flex items-center gap-1">
                        <CircleAlert className="size-3" aria-hidden /> {a.req.warnings[w] ?? w}
                      </li>
                    ))}
                </ul>
              ) : null}
            </motion.div>
          );
        })}
        {comp.ranking.excluded.length ? (
          <div className="rounded-2xl border border-dashed border-hairline-strong p-4">
            <div className="eyebrow mb-2">{a.req.excluded}</div>
            <ul className="space-y-1 text-ui text-muted">
              {comp.ranking.excluded.map((x) => (
                <li key={x.quotation_id} className="flex items-center gap-2">
                  <Ban className="size-3.5 text-faint" aria-hidden /> {x.supplier} — <span className="text-faint">{x.reason}</span>
                </li>
              ))}
            </ul>
          </div>
        ) : null}
      </CardBody>

      <Dialog.Root open={!!confirm} onOpenChange={(o) => !o && setConfirm(null)}>
        <Dialog.Portal>
          <Dialog.Overlay className="fixed inset-0 z-50 bg-black/50 backdrop-blur-sm" />
          <Dialog.Content className="glass-strong fixed left-1/2 top-1/2 z-50 w-[calc(100%-32px)] max-w-md -translate-x-1/2 -translate-y-1/2 rounded-2xl !bg-[var(--bg-elevated)] p-6">
            <Dialog.Title className="font-display text-h3 text-fg">{confirm?.supplier}</Dialog.Title>
            <Dialog.Description className="mt-2 text-ui text-muted">{a.req.selectConfirm}</Dialog.Description>
            {confirm ? (
              <div className="num mt-4 rounded-xl border border-hairline bg-sunken px-4 py-3 font-display text-h3 text-fg">
                {money(confirm.landed_total, comp.target_currency, m.common.som)}
              </div>
            ) : null}
            <div className="mt-6 flex justify-end gap-2">
              <Dialog.Close asChild>
                <Button variant="ghost">{a.common.cancel}</Button>
              </Dialog.Close>
              <Button variant="primary" loading={mut.select.isPending} onClick={doSelect}>
                {a.req.select}
              </Button>
            </div>
          </Dialog.Content>
        </Dialog.Portal>
      </Dialog.Root>
    </Card>
  );
}
