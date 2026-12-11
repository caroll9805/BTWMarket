"use client";

import * as React from "react";
import { AnimatePresence, motion } from "framer-motion";
import { Check, CircleSlash, Shapes, X } from "lucide-react";
import { Card, CardBody, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge, Input, Skeleton, Tabs, TabsList, TabsTrigger } from "@/components/ui/primitives";
import { PageHeader } from "@/components/monitor/ui";
import { useListings, useMatch, useProducts } from "@/lib/api/hooks";
import { pick, useI18n } from "@/lib/i18n";
import { regionName } from "@/lib/regions";
import { cn } from "@/lib/utils";

const EXAMPLES = ["Мука в/с 50кг", "Un oliy nav 25 kg", "Ун олий нав 50 кг", "Цемент ПЦ 400 Д20, 50кг", "Sement M500 50 kg", "Paracetamol 500 mg N10", "Qoʻy goʻshti 1 kg"];

export default function MatchingPage() {
  const { m, locale } = useI18n();
  const [title, setTitle] = React.useState("Мука в/с 50кг");
  const [queue, setQueue] = React.useState<"rejected" | "unmatched">("rejected");
  const match = useMatch();
  const products = useProducts();
  const listings = useListings(queue);
  const name = (slug: string | null | undefined) => {
    const p = products.data?.find((x) => x.slug === slug);
    return p ? pick(p, "name", locale) : (slug ?? "—");
  };
  const r = match.data;
  React.useEffect(() => {
    match.mutate("Мука в/с 50кг");
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return (
    <>
      <PageHeader title={m.matching.title} lead={m.matching.lead} />
      <div className="grid gap-4 xl:grid-cols-[1.2fr_1fr]">
        <Card strong>
          <CardBody>
            <form
              className="flex flex-col gap-2 sm:flex-row"
              onSubmit={(e) => {
                e.preventDefault();
                if (title.trim().length > 1) match.mutate(title.trim());
              }}
            >
              <Input value={title} onChange={(e) => setTitle(e.target.value)} placeholder={m.matching.placeholder} aria-label={m.matching.placeholder} className="h-11 text-body" />
              <Button type="submit" variant="primary" size="lg" loading={match.isPending}>
                <Shapes /> {m.matching.try}
              </Button>
            </form>
            <div className="mt-3 flex flex-wrap gap-1.5">
              {EXAMPLES.map((ex) => (
                <button
                  key={ex}
                  type="button"
                  onClick={() => {
                    setTitle(ex);
                    match.mutate(ex);
                  }}
                  className="rounded-full border border-hairline px-3 py-1 text-caption text-muted transition-colors hover:border-hairline-strong hover:text-fg"
                >
                  {ex}
                </button>
              ))}
            </div>
            <AnimatePresence mode="wait">
              {r ? (
                <motion.div key={r.normalized + r.status} initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }} className="mt-6 space-y-4">
                  <div className="grid gap-3 sm:grid-cols-2">
                    <div className="rounded-xl border border-hairline bg-sunken p-3">
                      <div className="text-caption text-faint">{m.matching.normalized}</div>
                      <div className="mt-1 font-mono text-ui text-accent-ink">{r.normalized}</div>
                    </div>
                    <div className={cn("rounded-xl border p-3", r.status === "matched" ? "border-[color-mix(in_oklab,var(--success)_35%,transparent)] bg-success-soft" : "border-[color-mix(in_oklab,var(--warning)_35%,transparent)] bg-warning-soft")}>
                      <div className="text-caption text-faint">{m.matching.result}</div>
                      <div className={cn("mt-1 flex items-center gap-1.5 font-medium", r.status === "matched" ? "text-success" : "text-warning")}>
                        {r.status === "matched" ? <Check className="size-4" /> : r.status === "rejected" ? <X className="size-4" /> : <CircleSlash className="size-4" />}
                        {r.status === "matched" ? `${m.matching.matched}: ${name(r.product_slug)}` : r.status === "rejected" ? m.matching.rejected : m.matching.unmatched}
                      </div>
                      {r.status !== "matched" ? <div className="mt-1 text-caption text-muted">{r.reason}</div> : null}
                    </div>
                  </div>
                  <div className="flex flex-wrap gap-1.5 text-caption">
                    {Object.entries(r.attrs)
                      .filter(([, v]) => v !== null && v !== undefined)
                      .map(([k, v]) => (
                        <Badge key={k}>
                          {k}: <span className="num text-fg">{String(v)}</span>
                        </Badge>
                      ))}
                  </div>
                  <div>
                    <div className="eyebrow mb-2">{m.matching.candidates}</div>
                    <div className="space-y-2">
                      {r.candidates.map((c) => (
                        <div key={c.slug} className="rounded-xl border border-hairline p-3">
                          <div className="flex items-center justify-between gap-3 text-ui">
                            <span className="text-fg">{name(c.slug)}</span>
                            <span className={cn("num font-medium", c.reject ? "text-faint line-through" : "text-fg")}>{c.score.toFixed(2)}</span>
                          </div>
                          <div className="mt-2 grid grid-cols-3 gap-2">
                            {(
                              [
                                [m.matching.cosine, c.cosine],
                                [m.matching.fuzzy, c.fuzzy],
                                [m.matching.attr, c.attr],
                              ] as const
                            ).map(([k, v]) => (
                              <div key={k}>
                                <div className="flex justify-between text-caption text-faint">
                                  <span>{k}</span>
                                  <span className="num">{v.toFixed(2)}</span>
                                </div>
                                <div className="mt-1 h-1 overflow-hidden rounded-full bg-sunken">
                                  <motion.div className="h-full rounded-full bg-[var(--chart-1)]" initial={{ width: 0 }} animate={{ width: `${Math.max(0, Math.min(1, v)) * 100}%` }} />
                                </div>
                              </div>
                            ))}
                          </div>
                          {c.reject ? <div className="mt-2 text-caption text-warning">{c.reject}</div> : null}
                        </div>
                      ))}
                    </div>
                    <div className="mt-2 text-caption text-faint">{r.method}</div>
                  </div>
                </motion.div>
              ) : null}
            </AnimatePresence>
          </CardBody>
        </Card>

        <Card>
          <CardHeader>
            <div>
              <CardTitle>{m.matching.queue}</CardTitle>
              <p className="mt-1 text-caption text-faint">{m.matching.queueLead}</p>
            </div>
            <Tabs value={queue} onValueChange={(v) => setQueue(v as "rejected" | "unmatched")}>
              <TabsList>
                <TabsTrigger value="rejected" className="px-2.5 py-1 text-caption">
                  {m.matching.rejected}
                </TabsTrigger>
                <TabsTrigger value="unmatched" className="px-2.5 py-1 text-caption">
                  {m.matching.unmatched}
                </TabsTrigger>
              </TabsList>
            </Tabs>
          </CardHeader>
          <CardBody className="max-h-[640px] space-y-2 overflow-y-auto">
            {listings.isLoading
              ? Array.from({ length: 6 }).map((_, i) => <Skeleton key={i} className="h-14 w-full" />)
              : (listings.data ?? []).map((l) => (
                  <button
                    key={l.id}
                    type="button"
                    onClick={() => {
                      setTitle(l.raw_title);
                      match.mutate(l.raw_title);
                      window.scrollTo({ top: 0, behavior: "smooth" });
                    }}
                    className="w-full rounded-xl border border-hairline p-3 text-left transition-colors hover:border-hairline-strong hover:bg-sunken"
                  >
                    <div className="text-ui text-fg">{l.raw_title}</div>
                    <div className="mt-0.5 flex flex-wrap gap-x-3 text-caption text-faint">
                      <span>{l.seller}</span>
                      <span>{regionName(l.region_code, locale)}</span>
                    </div>
                    {l.reason ? (
                      <div className="mt-1 text-caption text-warning">
                        {m.matching.reason}: {l.reason}
                      </div>
                    ) : null}
                  </button>
                ))}
          </CardBody>
        </Card>
      </div>
    </>
  );
}
