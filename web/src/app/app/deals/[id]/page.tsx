"use client";

import * as React from "react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { ArrowLeft, ArrowRight, Ban, Pause, Play, RotateCcw, SlidersHorizontal, WifiOff } from "lucide-react";
import { toast } from "sonner";
import { Composer, Conversation } from "@/components/agent/conversation";
import { DealPanel } from "@/components/agent/deal-panel";
import { LimitsDialog, StageBadge } from "@/components/agent/live";
import { ListPreview } from "@/components/agent/memory";
import { useStartFromMemory } from "@/lib/api/agent";
import { NegotiationTimeline } from "@/components/agent/negotiation-timeline";
import { RecommendationCard } from "@/components/agent/recommendation";
import { WebLeads } from "@/components/agent/web-leads";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/primitives";
import { useDealActions, useLiveDeal } from "@/lib/api/deals";
import { useAgentT } from "@/lib/i18n/agent";

const CLOSED = ["ordered", "delivering", "done", "cancelled"];

export default function DealPage() {
  const { id } = useParams<{ id: string }>();
  const { g } = useAgentT();
  const { deal, meta, error, reconnecting, absorb, loaded } = useLiveDeal(id);
  const act = useDealActions(id, absorb);
  const [limitsOpen, setLimitsOpen] = React.useState(false);
  const [picked, setPicked] = React.useState<string | null>(null);
  const [list, setList] = React.useState<string[] | null>(null);
  const router = useRouter();
  const { repeat } = useStartFromMemory();
  const again = () =>
    repeat.mutate(id, {
      onSuccess: (d) => {
        toast.success(g.p2.repeated);
        router.push(`/app/deals/${d.id}`);
      },
      onError: fail,
    });

  const fail = (e: Error) => toast.error(e.message || g.live.error);
  const closed = CLOSED.includes(deal.stage);
  const last = deal.messages[deal.messages.length - 1];
  const typing = act.message.isPending || (!!last && last.role === "user" && !deal.paused && !closed);

  // The timeline shows the supplier the buyer picked, else the recommended one, else whoever the agent talked to last.
  const timelineFor = picked ?? deal.rec?.best ?? deal.timeline[deal.timeline.length - 1]?.supplierId ?? null;

  if (error) {
    return (
      <div className="mx-auto max-w-md py-20 text-center">
        <h1 className="font-display text-h3 text-fg">{error.status === 404 ? g.live.notFound : g.live.error}</h1>
        <Button variant="secondary" asChild className="mt-6">
          <Link href="/app/deals">
            <ArrowLeft /> {g.live.back}
          </Link>
        </Button>
      </div>
    );
  }

  if (!loaded) {
    return (
      <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_400px]">
        <div className="flex flex-col gap-4">
          <Skeleton className="h-10 w-2/3 rounded-xl" />
          <Skeleton className="h-24 rounded-2xl" />
          <Skeleton className="h-40 rounded-2xl" />
        </div>
        <Skeleton className="h-[28rem] rounded-[var(--radius-card)]" />
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-6">
      <header className="flex flex-wrap items-center gap-x-4 gap-y-3">
        <Link
          href="/app/deals"
          className="inline-flex h-9 items-center gap-1.5 rounded-lg px-2 text-ui text-muted transition-colors hover:bg-sunken hover:text-fg"
        >
          <ArrowLeft className="size-4" aria-hidden />
          <span className="sr-only sm:not-sr-only">{g.live.back}</span>
        </Link>
        <div className="flex min-w-[min(100%,24rem)] flex-1 items-center gap-3">
          <h1 className="truncate font-display text-h3 text-fg">{meta?.product || meta?.title || g.live.dealTitle}</h1>
          <StageBadge stage={deal.stage} paused={deal.paused} />
          {reconnecting && (
            <span className="inline-flex items-center gap-1 text-caption text-warning" role="status">
              <WifiOff className="size-3.5" aria-hidden />
              <span className="hidden sm:inline">{g.live.reconnecting}</span>
            </span>
          )}
        </div>
        {closed && deal.stage !== "cancelled" && (
          <Button variant="secondary" size="sm" onClick={again} loading={repeat.isPending}>
            <RotateCcw /> {g.p2.repeatOrder}
          </Button>
        )}
        {!closed && (
          <div className="flex w-full flex-wrap items-center justify-end gap-1.5 sm:w-auto">
            <Button variant="ghost" size="sm" onClick={() => setLimitsOpen(true)} disabled={deal.stage === "clarifying"}>
              <SlidersHorizontal /> {g.live.limits}
            </Button>
            <Button
              variant="secondary"
              size="sm"
              onClick={() => act.pause.mutate(!deal.paused, { onError: fail })}
              disabled={act.pause.isPending}
            >
              {deal.paused ? <Play /> : <Pause />} {deal.paused ? g.live.resume : g.live.pause}
            </Button>
            <Button
              variant="danger"
              size="sm"
              onClick={() => window.confirm(g.live.cancelConfirm) && act.cancel.mutate(undefined, { onError: fail })}
              disabled={act.cancel.isPending}
            >
              <Ban /> {g.live.cancel}
            </Button>
          </div>
        )}
      </header>

      <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,1fr)_400px]">
        <div className="flex min-w-0 flex-col gap-6">
          <Conversation messages={deal.messages} typing={typing} onChip={closed ? undefined : (c) => act.message.mutate(c, { onError: fail })} />

          {deal.rec && (
            <RecommendationCard
              deal={deal}
              busy={act.approve.isPending}
              onApprove={() => deal.rec && act.approve.mutate(deal.rec.best, { onError: (e) => toast.error(`${g.live.approveError}: ${e.message}`) })}
              onChange={() => setLimitsOpen(true)}
            />
          )}

          {deal.approved && (
            <div className="flex flex-col gap-3 rounded-2xl border border-hairline bg-surface-1 p-4 sm:flex-row sm:items-center sm:justify-between">
              <p className="text-ui text-muted">{g.live.orderHint}</p>
              <Button variant="primary" asChild>
                <Link href={`/app/requests/${id}`}>
                  {g.live.openOrder} <ArrowRight />
                </Link>
              </Button>
            </div>
          )}

          {timelineFor && deal.timeline.some((t) => t.supplierId === timelineFor) ? (
            <NegotiationTimeline
              deal={deal}
              supplierId={timelineFor}
              onPause={closed || deal.paused ? undefined : () => act.pause.mutate(true, { onError: fail })}
              onTakeOver={
                closed
                  ? undefined
                  : () => {
                      if (!deal.paused) act.pause.mutate(true, { onError: fail });
                      toast.info(g.live.takeOverHint);
                    }
              }
            />
          ) : (
            deal.suppliers.length > 0 && <p className="text-center text-caption text-faint">{g.live.pickSupplier}</p>
          )}

          {deal.stage !== "cancelled" && deal.stage !== "done" && (
            <>
              <Composer className="sticky bottom-[5.5rem] z-20 lg:bottom-4" onSend={(t) => act.message.mutate(t, { onError: fail })} onList={setList} disabled={act.message.isPending} />
              <p className="-mt-3 text-center text-caption text-faint">{g.rec.note}</p>
            </>
          )}
        </div>

        <div className="flex min-w-0 flex-col gap-4 lg:sticky lg:top-20 lg:max-h-[calc(100dvh-6rem)] lg:overflow-y-auto lg:pb-2">
          <DealPanel deal={deal} selected={timelineFor} onSelect={setPicked} />
          <WebLeads
            leads={deal.leads}
            disabled={closed}
            busyId={act.contactLead.isPending ? (act.contactLead.variables ?? null) : null}
            onAsk={(l) => act.contactLead.mutate(l.supplier_id, { onSuccess: () => toast.success(g.leads.sent(l.name)), onError: fail })}
          />
        </div>
      </div>

      <LimitsDialog
        open={limitsOpen}
        onOpenChange={setLimitsOpen}
        limits={deal.limits}
        saving={act.limits.isPending}
        onSave={(l) =>
          act.limits.mutate(l, {
            onSuccess: () => {
              setLimitsOpen(false);
              toast.success(g.live.saved);
            },
            onError: fail,
          })
        }
      />
      <ListPreview items={list} onClose={() => setList(null)} />
    </div>
  );
}
