"use client";

import * as React from "react";
import { AnimatePresence, motion } from "framer-motion";
import { ArrowRight, Sparkles } from "lucide-react";
import { TradeGlobe, type TradeRoute } from "@/components/globe/trade-globe";
import { Aurora } from "@/components/aurora";
import { MagneticButton, Button } from "@/components/ui/button";
import { AnimatedNumber, FadeUp, Stagger } from "@/components/motion";
import { DealsTicker } from "@/components/deals-ticker";
import { DEALS } from "@/lib/demo-data";

export function Hero() {
  const [deal, setDeal] = React.useState<{ route: TradeRoute; n: number } | null>(null);
  const [saved, setSaved] = React.useState(4_812_640_000);

  const onDeal = React.useCallback((route: TradeRoute) => {
    setDeal((d) => ({ route, n: (d?.n ?? 0) + 1 }));
    setSaved((s) => s + 2_000_000 + Math.round(Math.random() * 9_000_000));
  }, []);

  const dealInfo = deal ? DEALS.find((d) => d.route.startsWith(deal.route.label)) ?? DEALS[0] : null;

  return (
    <section id="top" className="relative overflow-hidden">
      <Aurora />
      <div className="relative mx-auto grid max-w-7xl items-center gap-6 px-4 pb-10 pt-12 sm:px-6 lg:grid-cols-[1.05fr_1fr] lg:pb-16 lg:pt-20">
        <Stagger className="relative z-10">
          <FadeUp>
            <span className="glass inline-flex items-center gap-2 rounded-full py-1 pl-1 pr-3 text-caption text-muted">
              <span className="rounded-full bg-accent-soft px-2 py-0.5 font-medium text-accent-ink">Yangi</span>
              BTWMarket Monitor — narxlar nazorati
            </span>
          </FadeUp>
          <FadeUp>
            <h1 className="mt-6 font-display text-[2.5rem] leading-[1.05] tracking-[-0.03em] text-fg sm:text-display">
              Butun dunyo bozori,
              <br />
              <span className="text-gradient">bitta osoyishta</span> boshqaruv xonasida.
            </h1>
          </FadeUp>
          <FadeUp>
            <p className="mt-5 max-w-xl text-body text-muted sm:text-[17px]">
              Xitoy, Turkiya, Yevropa va Rossiyadagi yetkazib beruvchilarni toping, takliflarni solishtiring va AI agentga
              siz belgilagan chegarada savdolashishni topshiring. Har bir yakuniy bitimni siz tasdiqlaysiz.
            </p>
          </FadeUp>
          <FadeUp className="mt-8 flex flex-wrap items-center gap-3">
            <MagneticButton size="lg">
              <Sparkles /> Soʻrov yaratish
            </MagneticButton>
            <Button variant="ghost" size="lg">
              Qanday ishlaydi <ArrowRight />
            </Button>
          </FadeUp>
          <FadeUp className="mt-10 grid max-w-md grid-cols-2 gap-6">
            <div>
              <div className="eyebrow">Tejalgan mablagʻ</div>
              <div className="mt-1 font-display text-h2 text-success">
                <AnimatedNumber value={saved} format={(n) => (n / 1e9).toFixed(3).replace(".", ",") + " mlrd"} />
              </div>
              <div className="text-caption text-faint">soʻm, platforma orqali</div>
            </div>
            <div>
              <div className="eyebrow">Kuzatilayotgan narxlar</div>
              <div className="mt-1 font-display text-h2 text-fg">
                <AnimatedNumber value={128_406} />
              </div>
              <div className="text-caption text-faint">14 viloyat, 3 400+ sotuvchi</div>
            </div>
          </FadeUp>
        </Stagger>

        <div className="relative mx-auto w-full max-w-[560px]">
          <div aria-hidden className="absolute inset-[12%] rounded-full bg-[radial-gradient(circle,rgb(34_211_238/0.18),transparent_65%)] blur-2xl" />
          <TradeGlobe onDeal={onDeal} />
          {/* live deal chip, announced politely to screen readers */}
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
