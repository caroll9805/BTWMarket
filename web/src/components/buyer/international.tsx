"use client";

import * as React from "react";
import { Bot, Gavel, Mail, Send, Sparkles } from "lucide-react";
import { toast } from "sonner";
import { Card, CardBody, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge, Input, Label, Switch } from "@/components/ui/primitives";
import { Flag } from "@/components/buyer/bits";
import type { ConvSummary, Supplier } from "@/lib/api/procurement";
import { useRfq, useRfqMutations } from "@/lib/api/ops";
import { useOpsT } from "@/lib/i18n/ops";

/** Email RFQ to companies outside the platform. The buyer edits and approves the text and recipients; nothing is sent before. */
export function RfqCard({ reqId, status, suppliers }: { reqId: string; status: string; suppliers: Supplier[] | undefined }) {
  const { o } = useOpsT();
  const can = ["sourcing", "supplier_contacted", "negotiation", "quotations_received", "awaiting_buyer_selection"].includes(status);
  const rfq = useRfq(reqId, can);
  const mut = useRfqMutations(reqId);
  const external = (suppliers ?? []).filter((s) => s.sources.length > 0 || !s.conversation_id);
  const [subject, setSubject] = React.useState("");
  const [body, setBody] = React.useState("");
  const [pick, setPick] = React.useState<Set<string>>(new Set());
  const data = rfq.data;
  React.useEffect(() => {
    if (data) {
      setSubject(data.subject);
      setBody(data.body);
    }
  }, [data]);
  if (!can) return null;
  const sentTo = new Set((data?.recipients ?? []).filter((r) => r.status === "sent").map((r) => r.supplier_id));

  async function send() {
    if (!data) return;
    try {
      const r = await mut.send.mutateAsync({ rfqId: data.rfq_id, supplier_ids: [...pick], subject, body });
      const ok = r.results.filter((x) => x.status === "sent").length;
      const failed = r.results.filter((x) => x.status !== "sent");
      toast.success(`${o.rfq.sent}: ${ok}`, { description: failed.map((f) => f.reason).filter(Boolean).join("; ") || undefined });
      setPick(new Set());
    } catch (e) {
      toast.error(e instanceof Error ? e.message : String(e));
    }
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          <Mail className="size-4 text-accent-ink" aria-hidden /> {o.rfq.title}
        </CardTitle>
      </CardHeader>
      <CardBody>
        <p className="text-caption text-faint">{o.rfq.lead}</p>
        {!data ? (
          <Button className="mt-3 w-full" loading={mut.create.isPending} onClick={() => mut.create.mutate(undefined, { onError: (e) => toast.error(e.message) })}>
            <Sparkles /> {o.rfq.create}
          </Button>
        ) : (
          <div className="mt-3 space-y-3">
            <div>
              <Label htmlFor="rs">{o.rfq.subject}</Label>
              <Input id="rs" value={subject} onChange={(e) => setSubject(e.target.value)} />
            </div>
            <div>
              <Label htmlFor="rb">{o.rfq.body}</Label>
              <textarea
                id="rb"
                rows={7}
                value={body}
                onChange={(e) => setBody(e.target.value)}
                className="w-full resize-y rounded-[var(--radius-control)] border border-hairline bg-sunken px-3 py-2 font-mono text-caption leading-relaxed text-fg focus-visible:border-accent focus-visible:outline-none focus-visible:ring-4 focus-visible:ring-[var(--accent-soft)]"
              />
            </div>
            <fieldset>
              <legend className="mb-1.5 text-caption font-medium text-muted">{o.rfq.recipients}</legend>
              <div className="space-y-1.5">
                {external.length ? (
                  external.map((s) => (
                    <label key={s.supplier_id} className="flex items-center gap-2 rounded-lg px-2 py-1.5 text-ui hover:bg-sunken">
                      <input
                        type="checkbox"
                        className="size-4 accent-[var(--accent)]"
                        checked={pick.has(s.supplier_id)}
                        disabled={!s.has_email || sentTo.has(s.supplier_id)}
                        onChange={(e) => {
                          const n = new Set(pick);
                          if (e.target.checked) n.add(s.supplier_id);
                          else n.delete(s.supplier_id);
                          setPick(n);
                        }}
                      />
                      <span className="flex-1 truncate text-fg">{s.name}</span>
                      <Flag country={s.country} />
                      {sentTo.has(s.supplier_id) ? <Badge tone="success">{o.rfq.sent}</Badge> : !s.has_email ? <span className="text-caption text-faint">{o.rfq.noEmail}</span> : null}
                    </label>
                  ))
                ) : (
                  <p className="text-caption text-faint">—</p>
                )}
              </div>
            </fieldset>
            <Button variant="primary" className="w-full" disabled={!pick.size} loading={mut.send.isPending} onClick={send}>
              <Send /> {o.rfq.send}
            </Button>
          </div>
        )}
      </CardBody>
    </Card>
  );
}

/** Negotiation controls: one more round with everyone, best-and-final, and (per supplier) next move / autopilot / pasted email replies. */
export function NegotiationControls({ reqId, status }: { reqId: string; status: string }) {
  const { o } = useOpsT();
  const mut = useRfqMutations(reqId);
  if (!["supplier_contacted", "negotiation", "quotations_received", "awaiting_buyer_selection"].includes(status)) return null;
  return (
    <div className="flex flex-wrap gap-2">
      <Button
        size="sm"
        loading={mut.negotiateAll.isPending}
        onClick={() =>
          mut.negotiateAll.mutate(false, {
            onSuccess: (r) => toast.success(o.neg.drafted, { description: `${r.results.length}` }),
            onError: (e) => toast.error(e.message),
          })
        }
      >
        <Bot /> {o.neg.negotiateAll}
      </Button>
      <Button
        size="sm"
        variant="ghost"
        loading={mut.bafo.isPending}
        onClick={() =>
          mut.bafo.mutate(undefined, {
            onSuccess: (r) => toast.success(`${r.results.filter((x) => x.sent).length} ${o.neg.sentN}`),
            onError: (e) => toast.error(e.message),
          })
        }
      >
        <Gavel /> {o.neg.bafo}
      </Button>
    </div>
  );
}

export function ConversationTools({ reqId, conv }: { reqId: string; conv: ConvSummary }) {
  const { o } = useOpsT();
  const mut = useRfqMutations(reqId);
  const [reply, setReply] = React.useState("");
  return (
    <div className="space-y-3 border-t border-hairline bg-surface-1 px-4 py-3">
      <div className="flex flex-wrap items-center gap-3">
        <Button size="sm" loading={mut.nextMove.isPending} onClick={() => mut.nextMove.mutate(conv.id, { onSuccess: () => toast.success(o.neg.drafted), onError: (e) => toast.error(e.message) })}>
          <Bot /> {o.neg.nextMove}
        </Button>
        <label className="flex items-center gap-2 text-ui text-muted">
          <Switch checked={conv.autopilot} onCheckedChange={(v) => mut.autopilot.mutate({ cid: conv.id, enabled: v }, { onError: (e) => toast.error(e.message) })} />
          {o.neg.autopilot}
        </label>
      </div>
      {conv.channel !== "platform" ? (
        <div>
          <Label htmlFor={`r-${conv.id}`}>{o.rfq.pasteReply}</Label>
          <p className="mb-1.5 text-caption text-faint">{o.rfq.pasteLead}</p>
          <textarea
            id={`r-${conv.id}`}
            rows={3}
            value={reply}
            onChange={(e) => setReply(e.target.value)}
            placeholder={o.rfq.replyPlaceholder}
            className="w-full resize-y rounded-[var(--radius-control)] border border-hairline bg-sunken px-3 py-2 text-ui text-fg focus-visible:border-accent focus-visible:outline-none focus-visible:ring-4 focus-visible:ring-[var(--accent-soft)]"
          />
          <Button size="sm" className="mt-2" disabled={!reply.trim()} loading={mut.inbound.isPending} onClick={() => mut.inbound.mutate({ cid: conv.id, body: reply }, { onSuccess: () => setReply(""), onError: (e) => toast.error(e.message) })}>
            <Sparkles /> {o.rfq.ingest}
          </Button>
        </div>
      ) : null}
    </div>
  );
}
