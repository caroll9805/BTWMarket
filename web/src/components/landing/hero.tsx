"use client";

import * as React from "react";
import Link from "next/link";
import { AnimatePresence, motion } from "framer-motion";
import { ArrowRight, Radar, Sparkles } from "lucide-react";
import { TradeGlobe, type TradeRoute } from "@/components/globe/trade-globe";
import { Aurora } from "@/components/aurora";
import { Button, MagneticButton } from "@/components/ui/button";
import { AnimatedNumber, FadeUp, Stagger } from "@/components/motion";
import { DealsTicker } from "@/components/deals-ticker";
import { Skeleton } from "@/components/ui/primitives";
import { usePublicStats } from "@/lib/api/hooks";
import { fmtNum, fmtPct, useI18n } from "@/lib/i18n";
import { DEALS } from "@/lib/demo-data";

export function LandingHero() {
  const { m } = useI18n();
  const stats = usePublicStats();
  const [deal, setDeal] = React.useState<{ route: TradeRoute; n: number } | null>(null);
  const onDeal = React.useCallback((route: TradeRoute) => setDeal((d) => ({ route, n: (d?.n ?? 0) + 1 })), []);
  const dealInfo = deal ? (DEALS.find((d) => d.route.startsWith(deal.route.label)) ?? DEALS[0]) : null;
  const s = stats.data;

  return (
    <section id="top" className="relative overflow-hidden">
      <Aurora />
      <div className="relative mx-auto grid max-w-7xl items-center gap-6 px-4 pb-8 pt-10 sm:px-6 lg:grid-cols-[1.05fr_1fr] lg:pb-14 lg:pt-20">
        <Stagger className="relative z-10">
          <FadeUp>
            <Link href="/#monitor" className="glass inline-flex items-center gap-2 rounded-full py-1 pl-1 pr-3 text-caption text-muted transition-colors hover:text-fg">
              <span className="rounded-full bg-accent-soft px-2 py-0.5 font-medium text-accent-ink">
                <Radar className="mr-1 inline size-3" aria-hidden />
                Monitor
              </span>
              {m.landing.badge}
              <ArrowRight className="size-3" aria-hidden />
            </Link>
          </FadeUp>
          <FadeUp>
            <h1 className="mt-6 font-display text-[2.35rem] leading-[1.05] tracking-[-0.03em] text-fg sm:text-display">
              {m.landing.title1}
              <br />
              <span className="text-gradient">{m.landing.title2}</span> {m.landing.title3}
            </h1>
          </FadeUp>
          <FadeUp>
            <p className="mt-5 max-w-xl text-body text-muted sm:text-[17px]">{m.landing.lead}</p>
          </FadeUp>
          <FadeUp className="mt-8 flex flex-wrap items-center gap-3">
            <MagneticButton size="lg" asChild>
              <Link href="/app/requests/new">
                <Sparkles /> {m.landing.cta}
              </Link>
            </MagneticButton>
            <Button variant="ghost" size="lg" asChild>
              <a href="#how">
                {m.landing.how} <ArrowRight />
              </a>
            </Button>
          </FadeUp>
          <FadeUp className="mt-10">
            <div className="grid max-w-lg grid-cols-3 gap-3 sm:gap-5">
              <Stat label={m.landing.statsIndex} loading={stats.isLoading}>
                {s?.index_value != null ? (
                  <>
                    <AnimatedNumber value={s.index_value} format={(n) => n.toFixed(1).replace(".", ",")} />
                    <span className="mt-0.5 block font-sans text-caption text-warning sm:ml-1.5 sm:mt-0 sm:inline">{fmtPct(s.index_change_30d)}</span>
                  </>
                ) : (
                  "—"
                )}
              </Stat>
              <Stat label={m.landing.statsPrices} loading={stats.isLoading}>
                {s ? <AnimatedNumber value={s.observations} format={(n) => fmtNum(n)} /> : "—"}
              </Stat>
              <Stat label={m.landing.statsCases} loading={stats.isLoading}>
                {s ? <AnimatedNumber value={s.open_cases} /> : "—"}
              </Stat>
            </div>
            <p className="mt-3 flex items-center gap-2 text-caption text-faint">
              <span className="relative flex size-1.5">
                <span className="absolute size-1.5 rounded-full bg-success" style={{ animation: "pulse-ring 2s ease-out infinite" }} />
                <span className="size-1.5 rounded-full bg-success" />
              </span>
              {m.landing.liveDemo}
              {s ? ` · ${fmtNum(s.sellers)} ${m.landing.statsSellers}` : ""}
            </p>
          </FadeUp>
        </Stagger>

        <div className="relative mx-auto w-full max-w-[560px]">
          <div aria-hidden className="absolute inset-[12%] rounded-full bg-[radial-gradient(circle,rgb(34_211_238/0.18),transparent_65%)] blur-2xl" />
          <TradeGlobe onDeal={onDeal} />
          <div className="pointer-events-none absolute inset-x-0 bottom-4 flex justify-center" aria-live="polite">
            <AnimatePresence mode="popLayout">
              {deal && dealInfo ? (
                <motion.div
                  key={deal.n}
                  initial={{ opacity: 0, y: 12, scale: 0.96 }}
                  animate={{ opacity: 1, y: 0, scale: 1 }}
                  exit={{ opacity: 0, y: -8, scale: 0.98 }}
                  transition={{ type: "spring", stiffness: 380, damping: 28 }}
                  className="glass-strong flex items-center gap-3 rounded-2xl px-4 py-2.5 text-ui"
                >
                  <span className="size-2 rounded-full bg-success shadow-[0_0_12px_var(--success)]" />
                  <span className="text-muted">{deal.route.label} → Toshkent</span>
                  <span className="num font-medium text-success">−{dealInfo.saved.toFixed(1)}%</span>
                </motion.div>
              ) : null}
            </AnimatePresence>
          </div>
        </div>
      </div>
      <div className="relative mx-auto max-w-7xl px-4 pb-6 sm:px-6">
        <DealsTicker />
      </div>
    </section>
  );
}

function Stat({ label, loading, children }: { label: string; loading: boolean; children: React.ReactNode }) {
  return (
    <div>
      <div className="text-caption leading-tight text-faint">{label}</div>
      <div className="num mt-1.5 font-display text-[1.2rem] text-fg sm:text-h2">{loading ? <Skeleton className="h-7 w-20" /> : children}</div>
    </div>
  );
}
