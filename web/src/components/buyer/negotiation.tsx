"use client";

import * as React from "react";
import { AnimatePresence, motion } from "framer-motion";
import { Bot, ChevronDown, Factory, Send, X } from "lucide-react";
import { toast } from "sonner";
import { Card, CardBody, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge, Skeleton } from "@/components/ui/primitives";
import { Sparkline } from "@/components/charts/sparkline";
import { Flag, money } from "@/components/buyer/bits";
import { ConversationTools, NegotiationControls } from "@/components/buyer/international";
import type { ConvSummary } from "@/lib/api/procurement";
import { useConversation, useReqMutations } from "@/lib/api/procurement";
import { fmtDate, fmtPct } from "@/lib/i18n";
import { useAppT } from "@/lib/i18n/app";
import { cn } from "@/lib/utils";

function Thread({ cid }: { cid: string }) {
  const { a, locale } = useAppT();
  const q = useConversation(cid);
  if (!q.data) return <Skeleton className="h-40 w-full" />;
  const msgs = q.data.messages.filter((x) => !["discarded"].includes(x.status));
  return (
    <ol className="relative space-y-3 border-l border-hairline pl-5">
      {msgs.map((x) => {
        const mine = x.direction === "outbound";
        const who = mine ? a.req.agent : x.sent_by === "seller_agent" ? a.req.sellerAgent : a.req.seller;
        return (
          <li key={x.id} className="relative">
            <span className={cn("absolute -left-[27px] top-1 grid size-4 place-items-center rounded-full ring-4 ring-[var(--bg-elevated)]", mine ? "bg-accent text-accent-fg" : "bg-sunken text-muted")}>
              {mine ? <Bot className="size-2.5" /> : <Factory className="size-2.5" />}
            </span>
            <div className="flex flex-wrap items-center gap-2 text-caption text-faint">
              <span className={cn("font-medium", mine ? "text-accent-ink" : "text-muted")}>{who}</span>
              <span className="num">{fmtDate(x.at, locale, { time: true })}</span>
              {x.status !== "sent" && x.status !== "received" ? <Badge tone="warning">{x.status}</Badge> : null}
            </div>
            <p className="mt-1 whitespace-pre-line text-ui text-fg">{x.body}</p>
          </li>
        );
      })}
    </ol>
  );
}

/** Per-supplier negotiation: opening → current price, price path sparkline, full logged thread, drafts awaiting approval. */
export function Negotiation({ reqId, convs, loading, status }: { reqId: string; convs: ConvSummary[] | undefined; loading: boolean; status: string }) {
  const { a, m } = useAppT();
  const mut = useReqMutations(reqId);
  const [open, setOpen] = React.useState<string | null>(null);

  if (loading && !convs) return <Skeleton className="h-60 w-full rounded-[var(--radius-card)]" />;
  if (!convs?.length) return null;

  return (
    <Card>
      <CardHeader>
        <div>
          <CardTitle>{a.req.negotiation}</CardTitle>
          <p className="mt-1 text-caption text-faint">{a.req.negotiationLead}</p>
        </div>
        <NegotiationControls reqId={reqId} status={status} />
      </CardHeader>
      <CardBody className="space-y-2">
        {convs.map((c) => {
          const series = c.price_history.map((p) => Number(p.unit_price));
          const isOpen = open === c.id;
          return (
            <div key={c.id} className="overflow-hidden rounded-2xl border border-hairline">
              <button
                type="button"
                onClick={() => setOpen(isOpen ? null : c.id)}
                aria-expanded={isOpen}
                className="grid w-full items-center gap-3 px-4 py-3 text-left transition-colors hover:bg-sunken sm:grid-cols-[1.2fr_1fr_auto_auto]"
              >
                <div className="min-w-0">
                  <div className="flex items-center gap-2">
                    <span className="truncate font-medium text-fg">{c.supplier}</span>
                    <Flag country={c.country} />
                  </div>
                  <div className="mt-0.5 flex flex-wrap gap-2 text-caption text-faint">
                    <span>{c.channel === "platform" ? a.req.platform : a.req.external}</span>
                    <span className="num">
                      {c.round} {a.req.round}
                    </span>
                  </div>
                </div>
                <div className="num text-ui">
                  {c.first_price ? (
                    <span className="text-faint line-through">{money(c.first_price, c.currency, m.common.som)}</span>
                  ) : null}{" "}
                  <span className="font-medium text-fg">{money(c.current_price, c.currency, m.common.som)}</span>
                  {c.savings_percent && Number(c.savings_percent) > 0 ? <span className="ml-2 text-success">{fmtPct(-Number(c.savings_percent))}</span> : null}
                </div>
                <div className="hidden sm:block">{series.length > 1 ? <Sparkline data={series} tone="var(--success)" width={110} label={c.supplier} /> : null}</div>
                <ChevronDown className={cn("size-4 justify-self-end text-faint transition-transform", isOpen && "rotate-180")} aria-hidden />
              </button>
              {c.draft ? (
                <div className="border-t border-hairline bg-warning-soft px-4 py-3">
                  <div className="eyebrow !text-warning">{a.req.draftWaiting}</div>
                  <p className="mt-1.5 line-clamp-4 whitespace-pre-line text-ui text-fg">{c.draft.body}</p>
                  <div className="mt-3 flex gap-2">
                    <Button
                      size="sm"
                      variant="primary"
                      loading={mut.sendDraft.isPending}
                      onClick={() => mut.sendDraft.mutate({ cid: c.id, mid: c.draft!.id }, { onError: (e) => toast.error(e.message) })}
                    >
                      <Send /> {a.req.sendDraft}
                    </Button>
                    <Button size="sm" variant="ghost" onClick={() => mut.discardDraft.mutate({ cid: c.id, mid: c.draft!.id })}>
                      <X /> {a.req.discard}
                    </Button>
                  </div>
                </div>
              ) : null}
              <AnimatePresence initial={false}>
                {isOpen ? (
                  <motion.div initial={{ height: 0, opacity: 0 }} animate={{ height: "auto", opacity: 1 }} exit={{ height: 0, opacity: 0 }} className="overflow-hidden border-t border-hairline">
                    <div className="max-h-[420px] overflow-y-auto px-6 py-4">
                      <Thread cid={c.id} />
                    </div>
                    <ConversationTools reqId={reqId} conv={c} />
                  </motion.div>
                ) : null}
              </AnimatePresence>
            </div>
          );
        })}
      </CardBody>
    </Card>
  );
}
