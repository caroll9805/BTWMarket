"use client";

import * as React from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { ArrowLeft, MessageSquareWarning, Pause, Play, PiggyBank, XCircle } from "lucide-react";
import { toast } from "sonner";
import { Card, CardBody } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge, Skeleton } from "@/components/ui/primitives";
import { ErrorState } from "@/components/monitor/ui";
import { ReqStatus, RouteStepper } from "@/components/buyer/bits";
import { SpecEditor } from "@/components/buyer/spec-editor";
import { OffersTable } from "@/components/buyer/offers";
import { Negotiation } from "@/components/buyer/negotiation";
import { LimitsCard, QuestionsCard, SuppliersCard } from "@/components/buyer/side";
import { OrderPanel } from "@/components/buyer/order";
import { RfqCard } from "@/components/buyer/international";
import { useComparison, useConversations, useQuestions, useReqMutations, useRequest, useSuppliers } from "@/lib/api/procurement";
import { fmtDate, fmtNum } from "@/lib/i18n";
import { useAppT } from "@/lib/i18n/app";

const ORDER = new Set(["contract_preparation", "awaiting_signature", "awaiting_payment", "payment_confirmed", "production", "ready_for_shipment", "in_transit", "customs_processing", "out_for_delivery", "delivered", "inspection", "completed"]);

export default function RequestPage() {
  const { id } = useParams<{ id: string }>();
  const { a, locale } = useAppT();
  const req = useRequest(id);
  const r = req.data;
  const live = !!r && r.status !== "draft";
  const convs = useConversations(id, live);
  const comp = useComparison(id, live);
  const suppliers = useSuppliers(id, live);
  const questions = useQuestions(id, live);
  const mut = useReqMutations(id);
  const ranked = comp.data?.ranking.ranked.length ?? 0;
  const status = r?.status;
  const refetchReq = req.refetch;
  React.useEffect(() => {
    if (ranked && (status === "negotiation" || status === "quotations_received")) refetchReq();
  }, [ranked, status, refetchReq]);

  if (req.isError) return <ErrorState onRetry={() => req.refetch()} />;
  if (!r) return <PageSkeleton />;
  const b = r.brief.data;
  const unit = a.units[b.quantity_unit] ?? b.quantity_unit;
  const isOrder = ORDER.has(r.status);
  const savings = (convs.data ?? []).reduce((best, c) => Math.max(best, Number(c.savings_percent ?? 0)), 0);

  async function lifecycle(action: "pause" | "resume" | "cancel") {
    try {
      await mut.lifecycle.mutateAsync(action);
    } catch (e) {
      toast.error(e instanceof Error ? e.message : a.common.error);
    }
  }

  return (
    <>
      <Link href="/app/requests" className="mb-4 inline-flex items-center gap-1.5 text-ui text-muted hover:text-fg">
        <ArrowLeft className="size-4" /> {a.req.back}
      </Link>

      {/* header */}
      <Card strong className="mb-4">
        <CardBody>
          <div className="flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
            <div className="min-w-0">
              <div className="flex flex-wrap items-center gap-2">
                <ReqStatus status={r.status} />
                {r.paused ? (
                  <Badge tone="warning">
                    <Pause /> {a.req.pause}
                  </Badge>
                ) : null}
                <span className="num text-caption text-faint">{r.created_at ? fmtDate(r.created_at, locale, { year: true }) : ""}</span>
              </div>
              <h1 className="mt-3 truncate font-display text-h2 text-fg sm:text-h1">{b.product}</h1>
              <div className="num mt-2 flex flex-wrap gap-x-5 gap-y-1 text-ui text-muted">
                <span>
                  {fmtNum(b.quantity)} {unit}
                </span>
                {b.destination_city ? <span>→ {b.destination_city}</span> : null}
                {b.required_arrival ? (
                  <span>
                    {a.req.neededBy}: {fmtDate(b.required_arrival, locale, { year: true })}
                  </span>
                ) : null}
              </div>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              {savings > 0 ? (
                <span className="inline-flex items-center gap-1.5 rounded-full bg-success-soft px-3 py-1.5 text-ui font-medium text-success">
                  <PiggyBank className="size-4" aria-hidden /> −{savings.toFixed(1).replace(".", ",")}% {a.req.saving}
                </span>
              ) : null}
              {live && !isOrder && r.status !== "cancelled" ? (
                <>
                  <Button variant="ghost" size="sm" onClick={() => lifecycle(r.paused ? "resume" : "pause")}>
                    {r.paused ? <Play /> : <Pause />} {r.paused ? a.req.resume : a.req.pause}
                  </Button>
                  <Button variant="ghost" size="sm" onClick={() => lifecycle("cancel")}>
                    <XCircle /> {a.req.cancel}
                  </Button>
                </>
              ) : null}
            </div>
          </div>
          <div className="mt-6">
            <RouteStepper status={r.status} />
          </div>
        </CardBody>
      </Card>

      {r.status === "draft" ? (
        <SpecEditor req={r} />
      ) : (
        <div className="grid items-start gap-4 xl:grid-cols-[1fr_360px]">
          <div className="min-w-0 space-y-4">
            {isOrder ? <OrderPanel req={r} /> : null}
            <OffersTable req={r} comp={comp.data} loading={comp.isLoading} />
            <Negotiation reqId={id} convs={convs.data} loading={convs.isLoading} status={r.status} />
            {!convs.isLoading && !(convs.data ?? []).length ? (
              <Card>
                <CardBody className="flex flex-col gap-3 sm:flex-row sm:items-center">
                  <MessageSquareWarning className="size-5 shrink-0 text-faint" aria-hidden />
                  <span className="flex-1 text-ui text-muted">{a.req.noSellers}</span>
                  <Button loading={mut.marketplace.isPending} onClick={() => mut.marketplace.mutate(undefined, { onError: (e) => toast.error(e.message) })}>
                    {a.req.rerun}
                  </Button>
                </CardBody>
              </Card>
            ) : null}
          </div>
          <div className="space-y-4 xl:sticky xl:top-20">
            <QuestionsCard reqId={id} questions={questions.data} />
            {!isOrder ? <LimitsCard req={r} /> : null}
            <SuppliersCard reqId={id} suppliers={suppliers.data} />
            {!isOrder ? <RfqCard reqId={id} status={r.status} suppliers={suppliers.data} /> : null}
          </div>
        </div>
      )}
    </>
  );
}

function PageSkeleton() {
  return (
    <div className="space-y-4">
      <Skeleton className="h-6 w-28" />
      <Skeleton className="h-44 w-full rounded-[var(--radius-card)]" />
      <div className="grid gap-4 xl:grid-cols-[1fr_360px]">
        <Skeleton className="h-96 w-full rounded-[var(--radius-card)]" />
        <Skeleton className="h-72 w-full rounded-[var(--radius-card)]" />
      </div>
    </div>
  );
}
