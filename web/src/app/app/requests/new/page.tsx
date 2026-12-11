"use client";

import * as React from "react";
import { useRouter } from "next/navigation";
import { AnimatePresence, motion } from "framer-motion";
import { Lightbulb, Mic, Send, Sparkles, Timer } from "lucide-react";
import { toast } from "sonner";
import { Card, CardBody } from "@/components/ui/card";
import { Button, MagneticButton } from "@/components/ui/button";
import { Kbd } from "@/components/ui/primitives";
import { Aurora } from "@/components/aurora";
import { useCreateRequest } from "@/lib/api/procurement";
import { useAppT } from "@/lib/i18n/app";

const EXAMPLES = {
  uz: ["Un oliy nav 50 kg, 300 qop, Samarqandga, 10 kun ichida", "LED panel 60x60 40W, 3000 dona, Toshkentga, 30 kun ichida", "Sement M400 50 kg, 600 qop, Toshkent, 5 kun ichida"],
  ru: ["Мука в/с 50 кг, 300 мешков, в Самарканд, за 10 дней", "LED панель 60x60 40W, 3000 шт, Ташкент, за 30 дней", "Хлопковая ткань 220 г/м², 4000 метров, доставка в Ташкент"],
  en: ["Premium flour 50 kg, 300 bags, to Samarkand within 10 days", "LED panel 60x60 40W, 3000 pcs, to Tashkent within 30 days", "Cement M400 50 kg, 600 bags, Tashkent, within 5 days"],
};

/** The 60-second flow: one sentence in any language → AI spec → review → approve. */
export default function NewRequestPage() {
  const { a, locale } = useAppT();
  const router = useRouter();
  const create = useCreateRequest();
  const [text, setText] = React.useState("");
  const ref = React.useRef<HTMLTextAreaElement>(null);
  React.useEffect(() => ref.current?.focus(), []);

  async function submit(e?: React.FormEvent) {
    e?.preventDefault();
    if (text.trim().length < 3 || create.isPending) return;
    try {
      const r = await create.mutateAsync(text.trim());
      router.push(`/app/requests/${r.id}`);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : a.common.error);
    }
  }

  return (
    <div className="relative -mx-4 -my-6 flex min-h-[calc(100dvh-3.5rem)] items-center overflow-hidden px-4 py-10 sm:-mx-6 sm:-my-8 sm:px-6">
      <Aurora className="opacity-70" />
      <div className="relative mx-auto w-full max-w-2xl">
        <motion.div initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.5, ease: [0.16, 1, 0.3, 1] }}>
          <span className="glass inline-flex items-center gap-2 rounded-full px-3 py-1 text-caption text-muted">
            <Timer className="size-3.5 text-accent-ink" aria-hidden /> {a.newReq.timer}
          </span>
          <h1 className="mt-5 font-display text-h2 text-fg sm:text-h1">{a.newReq.title}</h1>
          <p className="mt-3 text-body text-muted">{a.newReq.lead}</p>
        </motion.div>

        <motion.form onSubmit={submit} initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.08, duration: 0.5, ease: [0.16, 1, 0.3, 1] }} className="mt-8">
          <Card strong>
            <CardBody className="p-2 sm:p-2">
              <div className="rounded-2xl transition-shadow focus-within:ring-4 focus-within:ring-[var(--accent-soft)]">
                <textarea
                  ref={ref}
                  value={text}
                  onChange={(e) => setText(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" && !e.shiftKey) {
                      e.preventDefault();
                      submit();
                    }
                  }}
                  rows={4}
                  placeholder={a.newReq.placeholder}
                  aria-label={a.newReq.title}
                  disabled={create.isPending}
                  className="w-full resize-none bg-transparent px-4 py-3 text-[17px] leading-relaxed text-fg outline-none placeholder:text-faint"
                />
                <div className="flex items-center gap-2 px-2 pb-2">
                  <Button type="button" variant="ghost" size="icon" aria-label="Voice" disabled title="TODO(phase-3): voice input">
                    <Mic />
                  </Button>
                  <span className="ml-auto hidden items-center gap-1 text-caption text-faint sm:flex">
                    <Kbd>Enter</Kbd>
                  </span>
                  <MagneticButton type="submit" disabled={text.trim().length < 3} loading={create.isPending}>
                    {create.isPending ? null : <Send />} {a.newReq.send}
                  </MagneticButton>
                </div>
              </div>
            </CardBody>
          </Card>
        </motion.form>

        <AnimatePresence>
          {create.isPending ? (
            <motion.div initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }} className="mt-4 flex items-center gap-2 text-ui text-accent-ink" role="status">
              <Sparkles className="size-4 animate-pulse" aria-hidden /> {a.newReq.analyzing}
            </motion.div>
          ) : null}
        </AnimatePresence>

        <div className="mt-6">
          <div className="eyebrow mb-2">{a.newReq.examples}</div>
          <div className="flex flex-wrap gap-2">
            {EXAMPLES[locale].map((ex) => (
              <button
                key={ex}
                type="button"
                onClick={() => {
                  setText(ex);
                  ref.current?.focus();
                }}
                className="rounded-full border border-hairline bg-surface-1 px-3 py-1.5 text-left text-caption text-muted transition-colors hover:border-hairline-strong hover:text-fg"
              >
                {ex}
              </button>
            ))}
          </div>
        </div>
        <p className="mt-6 flex gap-2 text-caption text-faint">
          <Lightbulb className="mt-0.5 size-3.5 shrink-0" aria-hidden /> {a.newReq.tip}
        </p>
      </div>
    </div>
  );
}
