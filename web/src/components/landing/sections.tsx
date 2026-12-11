"use client";

import * as React from "react";
import Link from "next/link";
import { motion } from "framer-motion";
import {
  ArrowRight,
  Bot,
  Check,
  Equal,
  Languages,
  LineChart,
  MessageSquareText,
  Radar,
  ScanSearch,
  ShieldExclamationPoint,
  Sparkles,
  Tag,
  TriangleExclamationPoint,
} from "lucide-react";
import { Card, CardBody } from "@/components/ui/card";
import { Badge, Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/primitives";
import { Button, MagneticButton } from "@/components/ui/button";
import { FadeUp, Stagger } from "@/components/motion";
import { Sparkline } from "@/components/charts/sparkline";
import { RegionTileMap } from "@/components/charts/region-tile-map";
import { Logo } from "@/components/brand/logo";
import { REGIONS, sparkSeries } from "@/lib/demo-data";
import { useI18n } from "@/lib/i18n";
import { cn } from "@/lib/utils";

function SectionHead({ eyebrow, title, lead, center }: { eyebrow: string; title: string; lead?: string; center?: boolean }) {
  return (
    <Stagger className={cn(center && "mx-auto max-w-2xl text-center")}>
      <FadeUp>
        <div className="eyebrow">{eyebrow}</div>
      </FadeUp>
      <FadeUp>
        <h2 className="mt-3 font-display text-h2 text-fg sm:text-h1">{title}</h2>
      </FadeUp>
      {lead ? (
        <FadeUp>
          <p className={cn("mt-4 max-w-2xl text-body text-muted", center && "mx-auto")}>{lead}</p>
        </FadeUp>
      ) : null}
    </Stagger>
  );
}

/* ───────── How it works ───────── */
export function HowItWorks() {
  const { m } = useI18n();
  const steps = [
    { icon: MessageSquareText, t: m.landing.step1, d: m.landing.step1d, art: <StepChat /> },
    { icon: ScanSearch, t: m.landing.step2, d: m.landing.step2d, art: <StepCompare /> },
    { icon: Bot, t: m.landing.step3, d: m.landing.step3d, art: <StepNegotiate /> },
  ];
  return (
    <section id="how" className="scroll-mt-20 border-t border-hairline py-20 sm:py-28">
      <div className="mx-auto max-w-7xl px-4 sm:px-6">
        <SectionHead eyebrow={m.landing.howEyebrow} title={m.landing.howTitle} />
        <Stagger className="mt-12 grid gap-4 md:grid-cols-3">
          {steps.map((s, i) => (
            <FadeUp key={s.t}>
              <Card interactive className="h-full">
                <CardBody className="flex h-full flex-col">
                  <div className="flex items-center gap-3">
                    <span className="num grid size-8 place-items-center rounded-full border border-hairline-strong text-caption text-muted">{i + 1}</span>
                    <s.icon className="size-5 text-accent-ink" aria-hidden />
                  </div>
                  <div className="mt-5 h-36 overflow-hidden">{s.art}</div>
                  <h3 className="mt-5 font-display text-h3 text-fg">{s.t}</h3>
                  <p className="mt-2 text-ui text-muted">{s.d}</p>
                </CardBody>
              </Card>
            </FadeUp>
          ))}
        </Stagger>
      </div>
    </section>
  );
}

function StepChat() {
  return (
    <div className="flex h-full flex-col justify-center gap-2" aria-hidden>
      <div className="ml-auto max-w-[85%] rounded-2xl rounded-br-md bg-accent-soft px-3 py-2 text-caption text-fg">Un oliy nav, 200 qop, Samarqandga</div>
      <div className="flex flex-wrap gap-1.5">
        {["Un · oliy nav", "200 × 50 kg", "Samarqand", "7 kun"].map((c, i) => (
          <motion.span
            key={c}
            initial={{ opacity: 0, y: 6 }}
            whileInView={{ opacity: 1, y: 0 }}
            viewport={{ once: true }}
            transition={{ delay: 0.3 + i * 0.12 }}
            className="rounded-full border border-hairline-strong bg-sunken px-2.5 py-1 text-caption text-fg"
          >
            {c}
          </motion.span>
        ))}
      </div>
    </div>
  );
}

function StepCompare() {
  const rows = [
    ["Doni Sharq", "356 000", "3 kun", 92, true],
    ["Zarafshon Agro", "362 500", "2 kun", 88, false],
    ["Almaty Mill", "349 000", "9 kun", 81, false],
  ] as const;
  return (
    <div className="flex h-full flex-col justify-center gap-1.5 text-caption" aria-hidden>
      {rows.map(([n, p, d, s, best]) => (
        <div key={n} className={cn("flex items-center gap-2 rounded-lg px-2.5 py-1.5", best ? "bg-success-soft" : "bg-sunken")}>
          <span className="flex-1 truncate text-fg">{n}</span>
          <span className="num text-fg">{p}</span>
          <span className="num w-12 text-right text-muted">{d}</span>
          <span className="num w-8 text-right font-medium text-fg">{s}</span>
          {best ? <Check className="size-3.5 text-success" /> : <span className="w-3.5" />}
        </div>
      ))}
    </div>
  );
}

function StepNegotiate() {
  const msgs = [
    { who: "AI", text: "352 000 soʻm, 30% oldindan?", mine: true },
    { who: "S", text: "355 000 — oxirgi narx", mine: false },
    { who: "AI", text: "Chegarada ✓ — tasdiqlaysizmi?", mine: true },
  ];
  return (
    <div className="flex h-full flex-col justify-center gap-1.5" aria-hidden>
      {msgs.map((x, i) => (
        <motion.div
          key={i}
          initial={{ opacity: 0, x: x.mine ? 10 : -10 }}
          whileInView={{ opacity: 1, x: 0 }}
          viewport={{ once: true }}
          transition={{ delay: 0.25 + i * 0.25 }}
          className={cn("max-w-[85%] rounded-2xl px-3 py-1.5 text-caption", x.mine ? "ml-auto rounded-br-md bg-accent-soft text-fg" : "rounded-bl-md bg-sunken text-muted")}
        >
          {x.text}
        </motion.div>
      ))}
    </div>
  );
}

/* ───────── Data engine bento ───────── */
export function DataEngine() {
  const { m } = useI18n();
  return (
    <section className="border-t border-hairline py-20 sm:py-28">
      <div className="mx-auto max-w-7xl px-4 sm:px-6">
        <SectionHead eyebrow={m.landing.engineEyebrow} title={m.landing.engineTitle} lead={m.landing.engineLead} />
        <div className="mt-12 grid gap-4 md:grid-cols-6">
          <Card interactive className="md:col-span-4">
            <CardBody>
              <div className="flex items-center gap-2 text-ui text-muted">
                <Languages className="size-4 text-accent-ink" /> {m.landing.f1}
              </div>
              <div className="mt-6 grid items-center gap-3 sm:grid-cols-[1fr_auto_1fr]">
                <div className="space-y-2">
                  {["Un oliy nav 50 kg", "Мука в/с 50кг", "Ун олий нав 50 кг"].map((t) => (
                    <div key={t} className="rounded-xl border border-hairline bg-sunken px-3 py-2 text-ui text-fg">
                      {t}
                    </div>
                  ))}
                </div>
                <Equal className="mx-auto size-5 rotate-90 text-faint sm:rotate-0" aria-hidden />
                <div className="rounded-xl border border-[color-mix(in_oklab,var(--accent)_40%,transparent)] bg-accent-soft px-4 py-3">
                  <div className="font-mono text-ui text-accent-ink">un oliy 50 kg</div>
                  <div className="mt-1 text-caption text-muted">Wheat flour, premium · 50 kg</div>
                  <div className="num mt-2 text-caption text-faint">score 0.94 · rules + ngram + fuzzy</div>
                </div>
              </div>
              <p className="mt-5 text-ui text-muted">{m.landing.f1d}</p>
            </CardBody>
          </Card>
          <Card interactive className="md:col-span-2">
            <CardBody className="flex h-full flex-col">
              <div className="flex items-center gap-2 text-ui text-muted">
                <LineChart className="size-4 text-accent-ink" /> {m.landing.f2}
              </div>
              <div className="mt-auto pt-6">
                <Sparkline data={sparkSeries(7, 40, 0.25)} width={260} height={70} label="Index" />
              </div>
              <p className="mt-4 text-ui text-muted">{m.landing.f2d}</p>
            </CardBody>
          </Card>
          <Card interactive className="md:col-span-3">
            <CardBody>
              <div className="flex items-center gap-2 text-ui text-muted">
                <Radar className="size-4 text-accent-ink" /> {m.landing.f3}
              </div>
              <div className="mt-5 flex items-end gap-1" aria-hidden>
                {sparkSeries(3, 28, 0).map((v, i, a) => {
                  const spike = i >= a.length - 3;
                  const h = spike ? 40 + (i - a.length + 4) * 14 : 18 + (v - 40) * 0.8;
                  return <span key={i} className={cn("w-full rounded-t-sm", spike ? "bg-critical" : "bg-[var(--seq-3)] opacity-60")} style={{ height: Math.max(8, h) }} />;
                })}
              </div>
              <p className="mt-4 text-ui text-muted">{m.landing.f3d}</p>
            </CardBody>
          </Card>
          <Card interactive className="md:col-span-3">
            <CardBody>
              <div className="flex items-center gap-2 text-ui text-muted">
                <Tag className="size-4 text-accent-ink" /> {m.landing.f4}
              </div>
              <div className="mt-5 flex items-center gap-4">
                <div>
                  <div className="num text-caption text-faint line-through">28 600</div>
                  <div className="num font-display text-h2 text-fg">23 000</div>
                </div>
                <Badge tone="warning">−20%?</Badge>
                <div className="num ml-auto text-right text-caption text-muted">
                  <div>14 kun oldin: 22 000</div>
                  <div className="font-medium text-critical">aslida +4,5%</div>
                </div>
              </div>
              <p className="mt-4 text-ui text-muted">{m.landing.f4d}</p>
            </CardBody>
          </Card>
        </div>
      </div>
    </section>
  );
}

/* ───────── Monitor preview ───────── */
export function MonitorPreview() {
  const { m } = useI18n();
  return (
    <section id="monitor" className="relative scroll-mt-20 overflow-hidden border-t border-hairline py-20 sm:py-28">
      <div aria-hidden className="pointer-events-none absolute -right-40 top-10 size-[520px] rounded-full bg-[radial-gradient(circle,var(--aurora-a),transparent_65%)] blur-3xl" />
      <div className="relative mx-auto grid max-w-7xl gap-10 px-4 sm:px-6 lg:grid-cols-[1fr_1.1fr] lg:items-center">
        <div>
          <SectionHead eyebrow={m.landing.monitorEyebrow} title={m.landing.monitorTitle} lead={m.landing.monitorLead} />
          <div className="mt-8 flex flex-wrap gap-3">
            <Button variant="primary" size="lg" asChild>
              <Link href="/monitor">
                <Radar /> {m.landing.ctaMonitor}
              </Link>
            </Button>
          </div>
        </div>
        <div className="grid gap-4">
          <Card strong className="overflow-hidden">
            <div aria-hidden className="absolute inset-y-0 left-0 w-1 bg-critical" />
            <CardBody className="pl-6 sm:pl-7">
              <div className="flex flex-wrap items-center gap-2">
                <Badge tone="critical">
                  <ShieldExclamationPoint /> {m.cases.severity.critical}
                </Badge>
                <Badge>{m.cases.kind.coordinated}</Badge>
                <span className="ml-auto text-caption text-faint">{m.landing.sampleAlert}</span>
              </div>
              <p className="mt-4 font-display text-h3 leading-snug text-fg">
                <AlertText />
              </p>
            </CardBody>
          </Card>
          <Card>
            <CardBody>
              <div className="mb-4 flex items-center justify-between text-ui text-muted">
                <span>{m.monitor.regionMap}</span>
                <TriangleExclamationPoint className="size-4 text-warning" aria-hidden />
              </div>
              <RegionTileMap regions={REGIONS} />
            </CardBody>
          </Card>
        </div>
      </div>
    </section>
  );
}

function AlertText() {
  const { locale } = useI18n();
  return {
    uz: "Samarqandda un (oliy nav, 50 kg) 3 kun ichida 25% qimmatladi. 4 ta sotuvchi narxni bir vaqtda oshirdi.",
    ru: "Мука высшего сорта (50 кг) в Самарканде подорожала на 25% за 3 дня. 4 продавца подняли цену одновременно.",
    en: "Premium flour (50 kg) rose 25% in Samarkand in 3 days. 4 sellers raised prices at the same time.",
  }[locale];
}

/* ───────── Supplier logos (fictional demo brands) ───────── */
const SUPPLIERS = ["Doni Sharq", "Zarafshon Agro", "Anatolia Tekstil", "Yiwu Lumen", "Volga Konditer", "Rhein Pumpen", "Tilla Don", "Milano Ceramica"];

export function Suppliers() {
  const { m } = useI18n();
  return (
    <section className="border-t border-hairline py-14">
      <div className="mx-auto max-w-7xl px-4 sm:px-6">
        <div className="eyebrow text-center">{m.landing.suppliersEyebrow}</div>
        <div className="mt-8 grid grid-cols-2 gap-x-6 gap-y-6 sm:grid-cols-4">
          {SUPPLIERS.map((s, i) => (
            <div key={s} className="flex items-center justify-center gap-2 text-muted opacity-70 grayscale transition hover:opacity-100 hover:grayscale-0">
              <span
                className="grid size-6 place-items-center rounded-md text-[11px] font-bold text-white"
                style={{ background: `var(--chart-${(i % 5) + 1})` }}
                aria-hidden
              >
                {s[0]}
              </span>
              <span className={cn("text-body tracking-tight", i % 2 ? "font-display" : "font-semibold")}>{s}</span>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}

/* ───────── Pricing ───────── */
export function Pricing() {
  const { m } = useI18n();
  const buyer = [
    { name: "Free", price: m.landing.free, items: m.plans.buyerFree },
    { name: "Pro", price: "$49", items: m.plans.buyerPro, popular: true },
    { name: "Business", price: "$199", items: m.plans.buyerBiz },
  ];
  const supplier = [
    { name: "Start", price: m.landing.free, items: m.plans.supStart },
    { name: "Growth", price: "$29", items: m.plans.supGrowth, popular: true },
    { name: "Pro", price: "$99", items: m.plans.supPro },
  ];
  const grid = (plans: typeof buyer, role: "buyer" | "seller") => (
    <div className="mt-8 grid gap-4 md:grid-cols-3">
      {plans.map((p) => (
        <Card key={p.name} interactive strong={p.popular} className={cn(p.popular && "ring-1 ring-[color-mix(in_oklab,var(--accent)_45%,transparent)]")}>
          <CardBody className="flex h-full flex-col">
            <div className="flex items-center justify-between">
              <div className="font-display text-h3 text-fg">{p.name}</div>
              {p.popular ? <Badge tone="accent">{m.landing.popular}</Badge> : null}
            </div>
            <div className="mt-4 flex items-baseline gap-1">
              <span className="num font-display text-h1 text-fg">{p.price}</span>
              {p.price.startsWith("$") ? <span className="text-ui text-faint">{m.landing.perMonth}</span> : null}
            </div>
            <ul className="mt-6 space-y-2.5">
              {p.items.map((it) => (
                <li key={it} className="flex gap-2.5 text-ui text-muted">
                  <Check className="mt-0.5 size-4 shrink-0 text-success" aria-hidden /> {it}
                </li>
              ))}
            </ul>
            {/* TODO(phase-3): subscription checkout */}
            <Button variant={p.popular ? "primary" : "secondary"} className="mt-8 w-full" asChild>
              <Link href={`/register?role=${role}`}>{p.price === m.landing.free ? m.landing.cta : m.landing.contactUs}</Link>
            </Button>
          </CardBody>
        </Card>
      ))}
    </div>
  );
  return (
    <section id="pricing" className="scroll-mt-20 border-t border-hairline py-20 sm:py-28">
      <div className="mx-auto max-w-7xl px-4 sm:px-6">
        <SectionHead eyebrow={m.landing.pricingEyebrow} title={m.landing.pricingTitle} center />
        <Tabs defaultValue="buyers" className="mt-10 flex flex-col items-center">
          <TabsList>
            <TabsTrigger value="buyers" className="px-2.5 text-caption sm:px-3 sm:text-ui">
              {m.landing.buyers}
            </TabsTrigger>
            <TabsTrigger value="suppliers" className="px-2.5 text-caption sm:px-3 sm:text-ui">
              {m.landing.suppliers}
            </TabsTrigger>
          </TabsList>
          <TabsContent value="buyers" className="w-full">
            {grid(buyer, "buyer")}
          </TabsContent>
          <TabsContent value="suppliers" className="w-full">
            {grid(supplier, "seller")}
          </TabsContent>
        </Tabs>
        <p className="mx-auto mt-8 max-w-2xl text-center text-caption text-faint">{m.landing.feeNote}</p>
      </div>
    </section>
  );
}

/* ───────── CTA + footer ───────── */
export function ClosingCta() {
  const { m } = useI18n();
  return (
    <section className="border-t border-hairline py-20 sm:py-28">
      <div className="mx-auto max-w-4xl px-4 text-center sm:px-6">
        <h2 className="font-display text-h2 text-fg sm:text-h1">{m.landing.ctaTitle}</h2>
        <p className="mt-4 text-body text-muted">{m.landing.ctaLead}</p>
        <div className="mt-8 flex justify-center">
          <MagneticButton size="lg" asChild>
            <Link href="/register">
              <Sparkles /> {m.landing.cta} <ArrowRight />
            </Link>
          </MagneticButton>
        </div>
      </div>
    </section>
  );
}

export function SiteFooter() {
  const { m } = useI18n();
  return (
    <footer className="border-t border-hairline">
      <div className="mx-auto flex max-w-7xl flex-col gap-4 px-4 py-10 text-caption text-faint sm:flex-row sm:items-center sm:justify-between sm:px-6">
        <Logo />
        <span>{m.landing.footer}</span>
        <div className="flex gap-4">
          <Link href="/monitor" className="hover:text-fg">
            {m.nav.monitor}
          </Link>
          <Link href="/styleguide" className="hover:text-fg">
            {m.nav.styleguide}
          </Link>
        </div>
      </div>
    </footer>
  );
}
