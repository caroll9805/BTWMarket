"use client";

import * as React from "react";
import { AnimatePresence, motion } from "framer-motion";
import { Bot, Check, Factory, Handshake, Inbox as InboxIcon, Package, Send, Sparkles, Trophy, User, X } from "lucide-react";
import { toast } from "sonner";
import { Card, CardBody, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge, Input, Label, Skeleton } from "@/components/ui/primitives";
import { AnimatedNumber } from "@/components/motion";
import { EmptyState } from "@/components/empty-state";
import { ErrorState, Kpi, PageHeader } from "@/components/monitor/ui";
import { money } from "@/components/buyer/bits";
import { useInbox, useInboxItem, useReplyTemplates, useSellerMe, useSellerMutations, useSellerStats, type InboxItem } from "@/lib/api/procurement";
import { fmtDate, fmtNum } from "@/lib/i18n";
import { useAppT } from "@/lib/i18n/app";
import { cn } from "@/lib/utils";

function Respond({ item }: { item: InboxItem }) {
  const { a, m } = useAppT();
  const mut = useSellerMutations();
  const templates = useReplyTemplates();
  const [price, setPrice] = React.useState("");
  const [note, setNote] = React.useState("");
  const [text, setText] = React.useState("");
  const done = item.selected || item.closed || ["declined", "closed"].includes(item.status);
  const act = (action: "accept" | "counter" | "decline") =>
    mut.respond.mutate(
      { cid: item.id, action, price: action === "counter" ? Number(price) : undefined, note },
      { onSuccess: () => toast.success(a.supplier.responded), onError: (e) => toast.error(e.message) },
    );
  const send = (e: React.FormEvent) => {
    e.preventDefault();
    if (!text.trim()) return;
    mut.reply.mutate(
      { cid: item.id, text: text.trim() },
      {
        onSuccess: (r) => {
          const u = r.understood;
          toast.success(`${a.supplier.understood[u.action]}${u.price ? ` · ${money(u.price, item.currency, m.common.som)}` : ""}`);
          setText("");
        },
        onError: (er) => toast.error(er.message),
      },
    );
  };
  const fill = (t: string) => setText(t.replaceAll("{price}", money(item.current_price, item.currency, m.common.som)));
  if (done) return null;
  return (
    <div className="mt-4 space-y-3 rounded-2xl border border-hairline bg-sunken p-3">
      <form onSubmit={send}>
        <Label htmlFor={`fr-${item.id}`}>{a.supplier.freeReply}</Label>
        <p className="mb-2 text-caption text-faint">{a.supplier.freeReplyHint}</p>
        {templates.data?.length ? (
          <div className="mb-2 flex flex-wrap gap-1.5" aria-label={a.supplier.templates}>
            {templates.data.map((t, i) => (
              <button
                key={i}
                type="button"
                onClick={() => fill(t.text)}
                className="rounded-full border border-hairline bg-surface-2 px-2.5 py-1 text-caption text-muted transition-colors hover:border-hairline-strong hover:text-fg"
              >
                {t.title}
              </button>
            ))}
          </div>
        ) : null}
        <div className="flex flex-col gap-2">
          <textarea
            id={`fr-${item.id}`}
            rows={2}
            value={text}
            onChange={(e) => setText(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) send(e);
            }}
            className="min-h-[44px] w-full resize-none rounded-[var(--radius-control)] border border-hairline bg-surface-2 px-3.5 py-2 text-ui text-fg placeholder:text-faint focus-visible:border-accent focus-visible:outline-none focus-visible:ring-4 focus-visible:ring-[var(--accent-soft)]"
          />
          <Button type="submit" variant="primary" size="sm" className="self-end" loading={mut.reply.isPending} disabled={!text.trim()}>
            <Send /> {a.supplier.send}
          </Button>
        </div>
      </form>
      <div className="text-caption text-faint">{a.supplier.orButtons}</div>
      <div className="flex flex-wrap gap-2">
        <Input inputMode="decimal" className="num w-36 shrink-0" placeholder={a.supplier.newPrice} aria-label={a.supplier.newPrice} value={price} onChange={(e) => setPrice(e.target.value)} />
        <Input className="min-w-40 flex-1" placeholder={a.supplier.note} aria-label={a.supplier.note} value={note} onChange={(e) => setNote(e.target.value)} />
      </div>
      <div className="flex flex-wrap gap-2">
        <Button size="sm" loading={mut.respond.isPending} onClick={() => act("accept")}>
          <Check /> {a.supplier.accept}
        </Button>
        <Button size="sm" disabled={!(Number(price) > 0)} onClick={() => act("counter")}>
          <Handshake /> {a.supplier.counter}
        </Button>
        <Button size="sm" variant="ghost" onClick={() => act("decline")}>
          <X /> {a.supplier.decline}
        </Button>
      </div>
    </div>
  );
}

function AgentNote({ item }: { item: InboxItem }) {
  const { a } = useAppT();
  if (!item.ai_buyer || item.selected || item.closed || ["declined", "closed"].includes(item.status)) return null;
  const extra = [item.deposit_offer ? a.supplier.depositOffer.replace("{p}", String(Number(item.deposit_offer))) : null, item.fast_payment ? a.supplier.fastPayment : null].filter(Boolean);
  return (
    <div className="mt-3 flex gap-2.5 rounded-xl border border-[color-mix(in_oklab,var(--accent)_30%,transparent)] bg-accent-soft px-3 py-2.5 text-caption text-fg">
      <Sparkles className="mt-0.5 size-3.5 shrink-0 text-accent-ink" aria-hidden />
      <div>
        <div className="font-medium">{a.supplier.aiBuyer}</div>
        {item.tactic ? <div className="text-muted">{a.supplier.tactic[item.tactic]}</div> : null}
        {extra.length ? <div className="num text-muted">{extra.join(" · ")}</div> : null}
      </div>
    </div>
  );
}

function Detail({ cid }: { cid: string }) {
  const { a, m, locale } = useAppT();
  const q = useInboxItem(cid);
  if (!q.data) return <Skeleton className="h-80 w-full rounded-[var(--radius-card)]" />;
  const it = q.data;
  return (
    <Card strong>
      <CardHeader>
        <div className="min-w-0">
          <CardTitle>{it.buyer}</CardTitle>
          <div className="mt-1 truncate font-display text-h3 text-fg">{it.request.product}</div>
          <div className="num mt-1 text-caption text-faint">
            {fmtNum(it.request.quantity)} {a.units[it.request.unit] ?? it.request.unit}
            {it.request.city ? ` · ${it.request.city}` : ""}
            {it.request.needed_by ? ` · ${fmtDate(it.request.needed_by, locale)}` : ""}
          </div>
        </div>
        {it.selected ? (
          <Badge tone="success">
            <Trophy /> {a.supplier.won}
          </Badge>
        ) : null}
      </CardHeader>
      <CardBody>
        <div className="grid grid-cols-2 gap-3">
          <div className="rounded-xl border border-hairline px-3 py-2.5">
            <div className="text-caption text-faint">{a.supplier.yourPrice}</div>
            <div className="num font-display text-h3 text-fg">{money(it.current_price, it.currency, m.common.som)}</div>
          </div>
          <div className="rounded-xl border border-hairline px-3 py-2.5">
            <div className="text-caption text-faint">{a.supplier.buyerOffer}</div>
            <div className="num font-display text-h3 text-fg">{money(it.buyer_offer, it.currency, m.common.som)}</div>
          </div>
        </div>
        {Object.keys(it.request.specs).length ? (
          <div className="mt-3 flex flex-wrap gap-1.5">
            {Object.entries(it.request.specs).map(([k, v]) => (
              <Badge key={k}>
                {k}: <span className="text-fg">{String(v)}</span>
              </Badge>
            ))}
          </div>
        ) : null}
        <AgentNote item={it} />
        <Respond item={it} />
        <ol className="mt-5 max-h-[420px] space-y-3 overflow-y-auto pr-1">
          {(it.messages ?? []).map((x, i) => {
            const mine = x.from !== "buyer";
            return (
              <li key={i} className={cn("flex gap-2.5", mine && "flex-row-reverse")}>
                <span className={cn("grid size-7 shrink-0 place-items-center rounded-full", mine ? "bg-accent-soft text-accent-ink" : "bg-sunken text-muted")}>
                  {x.from === "buyer" ? <User className="size-3.5" /> : x.from === "seller_agent" ? <Bot className="size-3.5" /> : <Factory className="size-3.5" />}
                </span>
                <div className={cn("max-w-[85%] whitespace-pre-line rounded-2xl px-3.5 py-2.5 text-ui", mine ? "rounded-tr-md bg-accent-soft text-fg" : "rounded-tl-md border border-hairline bg-sunken text-fg")}>
                  {x.body}
                  <div className="num mt-1 text-[11px] text-faint">{x.at ? fmtDate(x.at, locale, { time: true }) : ""}</div>
                </div>
              </li>
            );
          })}
        </ol>
      </CardBody>
    </Card>
  );
}

export default function SupplierHome() {
  const { a, m, locale } = useAppT();
  const me = useSellerMe();
  const stats = useSellerStats();
  const inbox = useInbox();
  const [sel, setSel] = React.useState<string | null>(null);
  React.useEffect(() => {
    if (!sel && inbox.data?.length && window.innerWidth >= 1024) setSel(inbox.data[0].id);
  }, [inbox.data, sel]);

  if (inbox.isError) return <ErrorState onRetry={() => inbox.refetch()} />;
  const s = stats.data;

  return (
    <>
      <PageHeader eyebrow={a.supplier.title} title={me.data?.name ?? "…"} lead={a.supplier.inboxLead} />
      <div className="grid grid-cols-2 gap-3 sm:gap-4 xl:grid-cols-4">
        <Kpi label={a.supplier.stats.requests} icon={InboxIcon} value={s ? <AnimatedNumber value={s.requests} /> : "—"} />
        <Kpi label={a.supplier.stats.active} icon={Handshake} value={s ? <AnimatedNumber value={s.active} /> : "—"} />
        <Kpi label={a.supplier.stats.won} icon={Trophy} tone="text-success" value={s ? <AnimatedNumber value={s.won} /> : "—"} />
        <Kpi label={a.supplier.stats.products} icon={Package} value={s ? <AnimatedNumber value={s.products} /> : "—"} />
      </div>
      <div className="mt-4 grid items-start gap-4 lg:grid-cols-[380px_1fr]">
        <Card>
          <CardBody className="space-y-2 p-3 sm:p-3">
            {inbox.isLoading ? (
              Array.from({ length: 4 }).map((_, i) => <Skeleton key={i} className="h-20 w-full rounded-xl" />)
            ) : inbox.data?.length ? (
              inbox.data.map((it) => (
                <button
                  key={it.id}
                  type="button"
                  onClick={() => setSel(it.id)}
                  aria-pressed={sel === it.id}
                  className={cn(
                    "w-full rounded-xl border px-3 py-3 text-left transition-colors",
                    sel === it.id ? "border-[color-mix(in_oklab,var(--accent)_45%,transparent)] bg-accent-soft" : "border-hairline hover:border-hairline-strong hover:bg-sunken",
                  )}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="truncate text-ui font-medium text-fg">{it.request.product}</span>
                    {it.selected ? (
                      <Badge tone="success">
                        <Trophy />
                      </Badge>
                    ) : it.closed ? (
                      <Badge>{a.supplier.closed}</Badge>
                    ) : (
                      <span className="flex shrink-0 items-center gap-1">
                        {it.ai_buyer && it.status === "awaiting_supplier" ? <Sparkles className="size-3.5 text-accent-ink" aria-label={a.supplier.aiBuyer} /> : null}
                        <Badge className="num">{it.round} {a.req.round}</Badge>
                      </span>
                    )}
                  </div>
                  <div className="num mt-1 flex justify-between text-caption text-faint">
                    <span>
                      {it.buyer} · {fmtNum(it.request.quantity)} {a.units[it.request.unit] ?? it.request.unit}
                    </span>
                    <span className="text-fg">{money(it.current_price, it.currency, m.common.som)}</span>
                  </div>
                  {it.updated ? <div className="num mt-0.5 text-[11px] text-faint">{fmtDate(it.updated, locale, { time: true })}</div> : null}
                </button>
              ))
            ) : (
              <EmptyState title={a.supplier.emptyInbox} description={a.supplier.emptyInboxLead} />
            )}
          </CardBody>
        </Card>
        <AnimatePresence mode="wait">
          {sel ? (
            <motion.div key={sel} initial={{ opacity: 0, x: 12 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0 }} transition={{ duration: 0.2 }}>
              <Detail cid={sel} />
            </motion.div>
          ) : null}
        </AnimatePresence>
      </div>
    </>
  );
}
