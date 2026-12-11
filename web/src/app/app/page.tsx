"use client";

import * as React from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ArrowRight, ShieldCheck, Sparkles } from "lucide-react";
import { toast } from "sonner";
import { Aurora } from "@/components/aurora";
import { Composer } from "@/components/agent/conversation";
import { DealCard } from "@/components/agent/live";
import { ListPreview, MemoryStrip } from "@/components/agent/memory";
import { Skeleton } from "@/components/ui/primitives";
import { useCreateDeal, useDeals } from "@/lib/api/deals";
import { useAgentT } from "@/lib/i18n/agent";

/** The buyer's home: one box to tell the agent what to buy, and the deals it is already running. */
export default function AgentHome() {
  const { g } = useAgentT();
  const router = useRouter();
  const deals = useDeals();
  const create = useCreateDeal();
  const [list, setList] = React.useState<string[] | null>(null);

  const start = (text: string) => {
    if (create.isPending) return;
    create.mutate(text, {
      onSuccess: (d) => router.push(`/app/deals/${d.id}`),
      onError: (e) => toast.error(e.message || g.live.error),
    });
  };

  const recent = (deals.data ?? []).slice(0, 6);

  return (
    <div className="flex flex-col gap-10">
      <section className="relative -mx-4 overflow-hidden px-4 pb-4 pt-6 sm:-mx-6 sm:px-6 sm:pt-10">
        <Aurora />
        <div className="relative mx-auto flex max-w-3xl flex-col items-center text-center">
          <div className="eyebrow inline-flex items-center gap-1.5">
            <Sparkles className="size-3.5" aria-hidden />
            {g.live.homeEyebrow}
          </div>
          <h1 className="mt-3 font-display text-h1 text-fg sm:text-display">{g.live.homeTitle}</h1>
          <p className="mt-3 max-w-2xl text-body text-muted">{g.live.homeLead}</p>

          <div className="mt-8 w-full text-left">
            <Composer onSend={start} onList={setList} autoFocus disabled={create.isPending} />
            {create.isPending && (
              <p className="mt-3 text-center text-caption text-faint" role="status">
                <span className="shimmer-text">{g.live.starting}</span>
              </p>
            )}
          </div>

          <ul className="mt-5 flex w-full flex-wrap justify-center gap-2" aria-label={g.live.tryExample}>
            {g.live.examples.map((ex) => (
              <li key={ex} className="max-w-full">
                <button
                  type="button"
                  onClick={() => start(ex)}
                  disabled={create.isPending}
                  className="max-w-full truncate rounded-full border border-hairline bg-surface-1 px-3.5 py-1.5 text-caption text-muted transition-colors hover:border-hairline-strong hover:text-fg disabled:opacity-50"
                  title={ex}
                >
                  {ex}
                </button>
              </li>
            ))}
          </ul>

          <p className="mt-6 flex items-center gap-1.5 text-caption text-faint">
            <ShieldCheck className="size-3.5 shrink-0 text-success" aria-hidden />
            {g.rec.note}
          </p>
        </div>
      </section>

      <MemoryStrip />

      <section aria-labelledby="recent-deals">
        <div className="flex items-end justify-between gap-3">
          <h2 id="recent-deals" className="font-display text-h3 text-fg">
            {g.live.recent}
          </h2>
          {(deals.data?.length ?? 0) > 0 && (
            <Link href="/app/deals" className="inline-flex items-center gap-1 text-ui text-muted transition-colors hover:text-fg">
              {g.live.all}
              <ArrowRight className="size-4" aria-hidden />
            </Link>
          )}
        </div>
        <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {deals.isLoading && [0, 1, 2].map((i) => <Skeleton key={i} className="h-32 rounded-2xl" />)}
          {deals.isSuccess && recent.length === 0 && (
            <p className="rounded-2xl border border-dashed border-hairline-strong px-4 py-8 text-center text-ui text-faint sm:col-span-2 lg:col-span-3">
              {g.live.noDeals}
            </p>
          )}
          {recent.map((d) => (
            <DealCard key={d.id} d={d} />
          ))}
        </div>
      </section>
      <ListPreview items={list} onClose={() => setList(null)} />
    </div>
  );
}
