"use client";

import * as React from "react";
import Link from "next/link";
import { Plus } from "lucide-react";
import { DealCard } from "@/components/agent/live";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/primitives";
import { ErrorState } from "@/components/monitor/ui";
import { useDeals } from "@/lib/api/deals";
import { useAgentT } from "@/lib/i18n/agent";

export default function DealsPage() {
  const { g } = useAgentT();
  const deals = useDeals();
  return (
    <div className="flex flex-col gap-6">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="font-display text-h2 text-fg">{g.live.deals}</h1>
          <p className="mt-1 max-w-2xl text-ui text-muted">{g.live.dealsLead}</p>
        </div>
        <Button variant="primary" asChild>
          <Link href="/app">
            <Plus /> {g.live.newDeal}
          </Link>
        </Button>
      </header>
      {deals.isError && <ErrorState onRetry={() => deals.refetch()} />}
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {deals.isLoading && [0, 1, 2, 3, 4, 5].map((i) => <Skeleton key={i} className="h-32 rounded-2xl" />)}
        {deals.isSuccess && deals.data.length === 0 && (
          <p className="rounded-2xl border border-dashed border-hairline-strong px-4 py-10 text-center text-ui text-faint sm:col-span-2 lg:col-span-3">
            {g.live.noDeals}
          </p>
        )}
        {deals.data?.map((d) => (
          <DealCard key={d.id} d={d} />
        ))}
      </div>
    </div>
  );
}
