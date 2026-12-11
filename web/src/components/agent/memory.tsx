"use client";

import * as React from "react";
import * as Dialog from "@radix-ui/react-dialog";
import { useRouter } from "next/navigation";
import { CalendarClock, FileSpreadsheet, RotateCcw, X } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/primitives";
import { useMemory, useStartFromMemory, type UsualProduct } from "@/lib/api/agent";
import { useAgentT } from "@/lib/i18n/agent";
import { useAppT } from "@/lib/i18n/app";
import { cn, formatUZS } from "@/lib/utils";

const price = (v: string | null | undefined, cur: string | null | undefined, som: string) => {
  if (!v) return null;
  const n = Number(v);
  return (cur ?? "UZS") === "UZS" ? `${formatUZS(n)} ${som}` : `${n.toFixed(2)} ${cur}`;
};

/** Excel/CSV rows → a checklist; each kept row becomes its own deal (POST /api/deals/bulk). */
export function ListPreview({ items, onClose }: { items: string[] | null; onClose: () => void }) {
  const { g } = useAgentT();
  const router = useRouter();
  const { bulk } = useStartFromMemory();
  const [rows, setRows] = React.useState<string[]>([]);
  React.useEffect(() => setRows(items ?? []), [items]);

  const start = () =>
    bulk.mutate(rows, {
      onSuccess: (r) => {
        if (r.created.length) toast.success(g.p2.started(r.created.length));
        if (r.failed.length) toast.error(`${g.p2.failed(r.failed.length)}: ${r.failed[0].error}`);
        onClose();
        if (r.created.length === 1) router.push(`/app/deals/${r.created[0].id}`);
        else if (r.created.length) router.push("/app/deals");
      },
      onError: (e) => toast.error(e.message),
    });

  return (
    <Dialog.Root open={items !== null} onOpenChange={(o) => !o && onClose()}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-50 bg-black/50 backdrop-blur-sm" />
        <Dialog.Content className="glass-strong fixed left-1/2 top-1/2 z-50 flex max-h-[90dvh] w-[calc(100%-32px)] max-w-lg -translate-x-1/2 -translate-y-1/2 flex-col rounded-2xl !bg-[var(--bg-elevated)] p-6">
          <div className="flex items-start justify-between gap-3">
            <Dialog.Title className="flex items-center gap-2 font-display text-h3 text-fg">
              <FileSpreadsheet className="size-5 text-accent-ink" aria-hidden />
              {g.p2.listTitle(rows.length)}
            </Dialog.Title>
            <Dialog.Close className="grid size-8 place-items-center rounded-lg text-muted hover:bg-sunken hover:text-fg" aria-label={g.live.close}>
              <X className="size-4" aria-hidden />
            </Dialog.Close>
          </div>
          <Dialog.Description className="mt-1 text-ui text-muted">{g.p2.listLead}</Dialog.Description>
          <ol className="mt-4 min-h-0 flex-1 space-y-1.5 overflow-y-auto pr-1">
            {rows.map((r, i) => (
              <li key={`${i}-${r}`} className="flex items-center gap-2 rounded-xl border border-hairline bg-sunken py-2 pl-3 pr-1.5 text-ui text-fg">
                <span className="num w-5 shrink-0 text-caption text-faint">{i + 1}</span>
                <span className="min-w-0 flex-1">{r}</span>
                <button
                  type="button"
                  onClick={() => setRows(rows.filter((_, j) => j !== i))}
                  aria-label={`${g.p2.cancel}: ${r}`}
                  className="grid size-7 shrink-0 place-items-center rounded-lg text-muted hover:bg-[var(--hairline)] hover:text-fg"
                >
                  <X className="size-3.5" aria-hidden />
                </button>
              </li>
            ))}
          </ol>
          <div className="mt-5 flex flex-wrap justify-end gap-2">
            <Dialog.Close asChild>
              <Button variant="ghost">{g.p2.cancel}</Button>
            </Dialog.Close>
            <Button variant="primary" disabled={!rows.length} loading={bulk.isPending} onClick={start}>
              {g.p2.startAll(rows.length)}
            </Button>
          </div>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}

function UsualCard({ u, due }: { u: UsualProduct; due?: boolean }) {
  const { g } = useAgentT();
  const { a } = useAppT();
  const router = useRouter();
  const { reorder } = useStartFromMemory();
  const last = price(u.last_price, u.price_currency, g.panel.sum);
  return (
    <div className={cn("flex flex-col gap-3 rounded-2xl border bg-surface-1 p-4", due ? "border-[color-mix(in_oklab,var(--accent)_45%,transparent)]" : "border-hairline")}>
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <div className="truncate text-ui font-medium text-fg first-letter:uppercase">{u.product}</div>
          <div className="num mt-0.5 text-caption text-faint">
            {u.last_quantity} {a.units[u.unit] ?? u.unit}
            {u.city ? ` · ${u.city}` : ""}
          </div>
        </div>
        {due ? (
          <span className="inline-flex shrink-0 items-center gap-1 rounded-full bg-accent-soft px-2 py-0.5 text-caption text-accent-ink">
            <CalendarClock className="size-3" aria-hidden />
            {g.p2.due}
          </span>
        ) : null}
      </div>
      {last || u.interval_days ? (
        <div className="num text-caption text-muted">
          {last ? (
            <>
              {g.p2.lastTime}: <span className="text-fg">{last}</span>
              {u.last_supplier ? ` · ${u.last_supplier}` : ""}
            </>
          ) : null}
          {u.interval_days ? `${last ? " · " : ""}${g.p2.every(u.interval_days)}` : ""}
        </div>
      ) : null}
      <Button
        size="sm"
        variant={due ? "primary" : "secondary"}
        className="mt-auto self-start"
        loading={reorder.isPending && reorder.variables === u.key}
        disabled={!u.repeat_text}
        onClick={() =>
          reorder.mutate(u.key, {
            onSuccess: (d) => {
              toast.success(g.p2.repeated);
              router.push(`/app/deals/${d.id}`);
            },
            onError: (e) => toast.error(e.message),
          })
        }
      >
        <RotateCcw /> {g.p2.repeat}
      </Button>
    </div>
  );
}

/** Reorders that are due first, then the other usual products. Hidden until there is something to remember. */
export function MemoryStrip() {
  const { g } = useAgentT();
  const mem = useMemory();
  if (mem.isLoading) return <Skeleton className="h-40 rounded-2xl" />;
  const due = mem.data?.reorders ?? [];
  const rest = (mem.data?.usual ?? []).filter((u) => !u.due).slice(0, 6 - Math.min(due.length, 3));
  if (!due.length && !rest.length) return null;
  return (
    <section aria-labelledby="usual-title">
      <h2 id="usual-title" className="font-display text-h3 text-fg">
        {due.length ? g.p2.reorders : g.p2.usual}
      </h2>
      {due.length ? <p className="mt-1 text-ui text-muted">{g.p2.reordersLead}</p> : null}
      <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {due.slice(0, 3).map((u) => (
          <UsualCard key={u.key} u={u} due />
        ))}
        {rest.map((u) => (
          <UsualCard key={u.key} u={u} />
        ))}
      </div>
    </section>
  );
}
