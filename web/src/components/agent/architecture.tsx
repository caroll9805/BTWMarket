"use client";

import * as React from "react";
import { motion, useReducedMotion } from "framer-motion";
import {
  BarChart3,
  Bell,
  Calculator,
  Database,
  FileSpreadsheet,
  Globe2,
  Handshake,
  History,
  Image as ImageIcon,
  Inbox,
  Mail,
  MessageCircle,
  Mic,
  PackageCheck,
  Radar,
  Scale,
  Send,
  ShieldCheck,
  ShoppingCart,
  Sparkles,
  Truck,
  Type,
} from "lucide-react";
import { useAgentT } from "@/lib/i18n/agent";
import { cn } from "@/lib/utils";
import { DEAL_STAGES, type DealStage } from "./deal-model";

const AGENTS = [
  ["intake", Type],
  ["sourcing", Radar],
  ["outreach", Send],
  ["negotiation", Handshake],
  ["analyst", Scale],
  ["followup", Truck],
] as const;

const TOOLS = [
  ["search_suppliers", Database],
  ["web_search", Globe2],
  ["send_message", Send],
  ["read_inbox", Inbox],
  ["convert_currency", Calculator],
  ["estimate_logistics", Truck],
  ["get_price_history", History],
  ["create_order", ShoppingCart],
  ["notify_buyer", Bell],
] as const;

/** Entry points → orchestrator → specialised agents → guard → tools → channels. */
export function AgentArchitecture() {
  const { g } = useAgentT();
  const reduce = useReducedMotion();
  return (
    <div className="space-y-4">
      {/* inputs */}
      <div className="flex flex-wrap items-center justify-center gap-2">
        {([Type, Mic, ImageIcon, FileSpreadsheet] as const).map((Icon, i) => [Icon, g.arch.inputs[i]] as const).map(([Icon, l]) => {
          const I = Icon as typeof Type;
          return (
            <span key={l as string} className="inline-flex items-center gap-1.5 rounded-full border border-hairline px-3 py-1.5 text-caption text-muted">
              <I className="size-3.5" aria-hidden />
              {l as string}
            </span>
          );
        })}
        <span className="mx-1 text-faint" aria-hidden>
          →
        </span>
        {[
          [MessageCircle, "Web"],
          [Send, "Telegram"],
          [Mail, "Email"],
        ].map(([Icon, l]) => {
          const I = Icon as typeof Type;
          return (
            <span key={l as string} className="inline-flex items-center gap-1.5 rounded-full bg-sunken px-3 py-1.5 text-caption text-fg">
              <I className="size-3.5" aria-hidden />
              {l as string}
            </span>
          );
        })}
      </div>

      <Flow />

      {/* orchestrator */}
      <div className="relative mx-auto max-w-xl overflow-hidden rounded-[var(--radius-card)] p-px">
        <motion.span
          aria-hidden
          className="absolute inset-[-50%] bg-[conic-gradient(from_0deg,transparent_0deg,#6366f1_60deg,#22d3ee_120deg,#34d399_180deg,transparent_240deg)]"
          animate={reduce ? undefined : { rotate: 360 }}
          transition={{ duration: 8, repeat: Infinity, ease: "linear" }}
        />
        <div className="relative flex items-center gap-4 rounded-[calc(var(--radius-card)-1px)] bg-[var(--bg-elevated)] px-5 py-4">
          <span className="grid size-11 shrink-0 place-items-center rounded-2xl bg-accent-soft">
            <Sparkles className="size-5 text-accent-ink" aria-hidden />
          </span>
          <div className="min-w-0">
            <div className="font-display text-body text-fg">{g.arch.orchestrator}</div>
            <p className="text-ui text-muted">{g.arch.orchestratorNote}</p>
          </div>
        </div>
      </div>

      <Flow />

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {AGENTS.map(([k, Icon], i) => {
          const [name, note] = g.arch.agents[k];
          return (
            <motion.div
              key={k}
              initial={reduce ? false : { opacity: 0, y: 12 }}
              whileInView={{ opacity: 1, y: 0 }}
              viewport={{ once: true }}
              transition={{ delay: i * 0.05, duration: 0.5, ease: [0.16, 1, 0.3, 1] }}
              className="glass rounded-2xl p-4"
            >
              <div className="flex items-center gap-2.5">
                <Icon className="size-4 text-accent-ink" aria-hidden />
                <span className="font-display text-ui text-fg">{name}</span>
              </div>
              <p className="mt-1.5 text-ui text-muted">{note}</p>
            </motion.div>
          );
        })}
      </div>

      <Flow />

      {/* guard */}
      <div className="flex items-center gap-3 rounded-2xl border border-[color-mix(in_oklab,var(--success)_40%,transparent)] bg-success-soft px-4 py-3">
        <ShieldCheck className="size-5 shrink-0 text-success" aria-hidden />
        <div className="min-w-0 text-ui">
          <span className="font-medium text-success">{g.arch.guard}</span>
          <span className="text-muted"> · {g.arch.guardNote}</span>
        </div>
      </div>

      <Flow />

      <div>
        <div className="eyebrow mb-2">{g.arch.tools}</div>
        <div className="flex flex-wrap gap-2">
          {TOOLS.map(([k, Icon]) => (
            <code
              key={k}
              className={cn(
                "inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1.5 font-mono text-caption",
                k === "create_order" || k === "send_message" ? "border-[color-mix(in_oklab,var(--warning)_45%,transparent)] text-fg" : "border-hairline text-muted",
              )}
            >
              <Icon className="size-3.5" aria-hidden />
              {k}
            </code>
          ))}
        </div>
      </div>
    </div>
  );
}

function Flow() {
  return (
    <div className="flex justify-center" aria-hidden>
      <span className="h-6 w-px bg-[linear-gradient(var(--hairline-strong),var(--accent))]" />
    </div>
  );
}

const INTERNAL: Record<DealStage, [string[], "agent" | "buyer" | "partners" | "any"]> = {
  draft: [["draft"], "agent"],
  clarifying: [["draft + open questions"], "buyer"],
  sourcing: [["requirements_approved", "sourcing"], "agent"],
  contacting: [["supplier_contacted"], "agent"],
  negotiating: [["negotiation"], "agent"],
  offers_ready: [["quotations_received"], "agent"],
  awaiting_approval: [["awaiting_buyer_selection"], "buyer"],
  ordered: [["contract_preparation", "awaiting_signature", "awaiting_payment", "payment_confirmed", "production", "ready_for_shipment"], "partners"],
  delivering: [["in_transit", "customs_processing", "out_for_delivery", "delivered", "inspection"], "partners"],
  done: [["completed"], "buyer"],
  cancelled: [["cancelled", "refunded"], "any"],
};

/** The ten buyer-facing stages; the current one glows. Tap a stage to see the internal statuses behind it. */
export function DealStateMachine({ current }: { current?: DealStage }) {
  const { g } = useAgentT();
  const [picked, setSel] = React.useState<DealStage | null>(null);
  const sel = picked ?? current ?? "awaiting_approval";
  const curIdx = current ? DEAL_STAGES.indexOf(current as (typeof DEAL_STAGES)[number]) : -1;
  const [internal, mover] = INTERNAL[sel];
  const rail = React.useRef<HTMLDivElement>(null);
  // Keep the live stage visible on narrow screens (horizontal scroll only — never moves the page).
  React.useEffect(() => {
    const el = rail.current?.querySelector<HTMLElement>(`[data-stage="${current}"]`);
    const box = rail.current;
    if (!el || !box) return;
    const delta = el.getBoundingClientRect().left - box.getBoundingClientRect().left - (box.clientWidth - el.offsetWidth) / 2;
    box.scrollBy({ left: delta, behavior: "smooth" });
  }, [current]);
  return (
    <div>
      <div ref={rail} className="-mx-4 overflow-x-auto px-4 pb-2 [scrollbar-width:thin] sm:mx-0 sm:px-0">
        <ol className="relative flex min-w-max items-center gap-1.5">
          {[...DEAL_STAGES, "cancelled" as const].map((s, i) => {
            const isCur = s === current;
            const past = curIdx >= 0 && i < curIdx;
            return (
              <li key={s} className="flex items-center gap-1.5">
                {s === "cancelled" && <span className="mx-1 h-5 w-px bg-hairline-strong" aria-hidden />}
                <button
                  type="button"
                  data-stage={s}
                  onClick={() => setSel(s)}
                  aria-pressed={sel === s}
                  className={cn(
                    "relative whitespace-nowrap rounded-full border px-3 py-1.5 text-caption transition-colors",
                    isCur ? "border-[var(--accent)] bg-[var(--accent)] font-medium text-[var(--accent-fg)]" : past ? "border-transparent bg-accent-soft text-accent-ink" : "border-hairline text-muted hover:text-fg",
                    sel === s && !isCur && "border-hairline-strong text-fg",
                    s === "cancelled" && !isCur && "text-critical",
                  )}
                >
                  {g.stages[s]}
                </button>
                {i < DEAL_STAGES.length - 1 && <span className="text-faint" aria-hidden>›</span>}
              </li>
            );
          })}
        </ol>
      </div>
      <div className="mt-3 grid gap-3 rounded-2xl border border-hairline p-4 sm:grid-cols-[1fr_auto]">
        <div className="min-w-0">
          <div className="text-caption text-faint">{g.arch.internal}</div>
          <div className="mt-1.5 flex flex-wrap gap-1.5">
            {internal.map((x) => (
              <code key={x} className="rounded-md bg-sunken px-2 py-0.5 font-mono text-caption text-fg">
                {x}
              </code>
            ))}
          </div>
        </div>
        <div>
          <div className="text-caption text-faint">{g.arch.mover}</div>
          <div className="mt-1.5 inline-flex items-center gap-1.5 text-ui text-fg">
            {mover === "buyer" ? <PackageCheck className="size-4 text-success" aria-hidden /> : mover === "agent" ? <Sparkles className="size-4 text-accent-ink" aria-hidden /> : <BarChart3 className="size-4 text-muted" aria-hidden />}
            {g.arch.movers[mover]}
          </div>
        </div>
      </div>
    </div>
  );
}
