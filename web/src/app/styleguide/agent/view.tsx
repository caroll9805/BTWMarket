"use client";

import * as React from "react";
import Link from "next/link";
import { FastForward, RotateCcw, ShieldCheck } from "lucide-react";
import { Logo } from "@/components/brand/logo";
import { Aurora } from "@/components/aurora";
import { ThemeToggle } from "@/components/theme-toggle";
import { LangSwitch } from "@/components/site/lang-switch";
import { AgentArchitecture, DealStateMachine } from "@/components/agent/architecture";
import { Composer, Conversation } from "@/components/agent/conversation";
import { DealPanel } from "@/components/agent/deal-panel";
import { NegotiationTimeline } from "@/components/agent/negotiation-timeline";
import { RecommendationCard } from "@/components/agent/recommendation";
import { useDemoDeal } from "@/components/agent/use-demo-deal";
import { useAgentT } from "@/lib/i18n/agent";

export function AgentStyleView() {
  const { g } = useAgentT();
  const demo = useDemoDeal();
  const { deal } = demo;

  return (
    <>
      <header className="sticky top-0 z-40 border-b border-hairline backdrop-blur-xl [background:color-mix(in_oklab,var(--bg)_72%,transparent)]">
        <div className="mx-auto flex h-16 max-w-7xl items-center gap-3 px-4 sm:px-6">
          <Link href="/" aria-label="BTWMarket">
            <Logo />
          </Link>
          <Link href="/styleguide" className="hidden rounded-full border border-hairline px-2 py-0.5 text-caption text-faint transition-colors hover:text-fg sm:inline">
            Design system
          </Link>
          <div className="ml-auto flex items-center gap-2">
            <LangSwitch />
            <ThemeToggle />
          </div>
        </div>
      </header>

      <main>
        {/* intro + architecture */}
        <section className="relative overflow-hidden">
          <Aurora />
          <div className="relative mx-auto max-w-5xl px-4 pb-12 pt-14 sm:px-6 sm:pt-20">
            <div className="eyebrow">{g.arch.eyebrow}</div>
            <h1 className="mt-3 max-w-3xl font-display text-h1 text-fg sm:text-display">{g.arch.title}</h1>
            <p className="mt-4 max-w-2xl text-body text-muted">{g.arch.lead}</p>
            <div className="mt-10">
              <AgentArchitecture />
            </div>
          </div>
        </section>

        <section className="mx-auto max-w-5xl px-4 py-12 sm:px-6">
          <h2 className="font-display text-h2 text-fg">{g.arch.states}</h2>
          <p className="mt-2 max-w-2xl text-ui text-muted">{g.arch.statesLead}</p>
          <div className="mt-6">
            <DealStateMachine current={deal.messages.length ? deal.stage : undefined} />
          </div>

          <h2 className="mt-14 font-display text-h2 text-fg">{g.arch.guardrails}</h2>
          <ul className="mt-5 grid gap-3 sm:grid-cols-2">
            {g.arch.rules.map((r) => (
              <li key={r} className="flex items-start gap-3 rounded-2xl border border-hairline px-4 py-3 text-ui text-muted">
                <ShieldCheck className="mt-0.5 size-4 shrink-0 text-success" aria-hidden />
                {r}
              </li>
            ))}
          </ul>
        </section>

        {/* live agent screen */}
        <section id="live" className="border-t border-hairline">
          <div className="mx-auto max-w-7xl px-4 py-12 sm:px-6">
            <div className="flex flex-wrap items-end justify-between gap-4">
              <div>
                <h2 className="font-display text-h2 text-fg">{g.arch.live}</h2>
                <p className="mt-2 max-w-2xl text-ui text-muted">{g.arch.liveLead}</p>
              </div>
              <div className="flex items-center gap-2">
                <button type="button" onClick={demo.replay} className="inline-flex h-10 items-center gap-2 rounded-xl border border-hairline px-3.5 text-ui text-fg transition-colors hover:bg-sunken">
                  <RotateCcw className="size-4" aria-hidden />
                  {g.arch.replay}
                </button>
                <button
                  type="button"
                  onClick={demo.skip}
                  disabled={demo.finished}
                  className="inline-flex h-10 items-center gap-2 rounded-xl border border-hairline px-3.5 text-ui text-fg transition-colors hover:bg-sunken disabled:opacity-40"
                >
                  <FastForward className="size-4" aria-hidden />
                  {g.arch.skip}
                </button>
              </div>
            </div>

            <div className="mt-8 grid items-start gap-6 lg:grid-cols-[minmax(0,1fr)_400px]">
              <div className="flex min-w-0 flex-col gap-6">
                <Conversation messages={deal.messages} typing={demo.typing} />
                {deal.rec && <RecommendationCard deal={deal} onApprove={demo.approve} />}
                {deal.timeline.length > 0 && <NegotiationTimeline deal={deal} supplierId="kst" onPause={() => {}} onTakeOver={() => {}} />}
                <Composer className="sticky bottom-4 z-20" />
                <p className="text-center text-caption text-faint">{g.chat.hint}</p>
              </div>
              <DealPanel deal={deal} className="lg:sticky lg:top-20" />
            </div>
            <p className="mt-8 text-center text-caption text-faint">{g.arch.demoLabel}</p>
          </div>
        </section>
      </main>
    </>
  );
}
