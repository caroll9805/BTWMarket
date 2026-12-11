"use client";

import * as React from "react";
import * as Dialog from "@radix-ui/react-dialog";
import { Bot, CircleHelp, Globe, Lock, Plus, Shield, Store } from "lucide-react";
import { toast } from "sonner";
import { Card, CardBody, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge, Input, Label, Switch } from "@/components/ui/primitives";
import { Select } from "@/components/monitor/ui";
import { Flag } from "@/components/buyer/bits";
import type { ProcRequest, Question, Supplier } from "@/lib/api/procurement";
import { useReqMutations } from "@/lib/api/procurement";
import { useAppT } from "@/lib/i18n/app";

/** Confidential negotiation limits. Never shown to suppliers (enforced by the agent permission layer). */
export function LimitsCard({ req }: { req: ProcRequest }) {
  const { a } = useAppT();
  const mut = useReqMutations(req.id);
  const p = req.agent_policy as Record<string, unknown>;
  const [f, setF] = React.useState({
    mode: String(Math.max(req.agent_mode, 3)),
    target_unit_price: String(p.target_unit_price ?? ""),
    max_unit_price: String(p.max_unit_price ?? ""),
    max_deposit_percent: String(p.max_deposit_percent ?? "30"),
    autopilot: Boolean(p.autopilot ?? false),
  });
  const cur = (p.currency as string) || req.target_currency;

  async function save(e: React.FormEvent) {
    e.preventDefault();
    try {
      await mut.policy.mutateAsync({
        mode: Number(f.mode),
        currency: cur,
        target_unit_price: f.target_unit_price ? Number(f.target_unit_price) : null,
        max_unit_price: f.max_unit_price ? Number(f.max_unit_price) : null,
        max_deposit_percent: Number(f.max_deposit_percent) || 0,
        autopilot: f.autopilot,
        require_approval_for_first_contact: true,
      });
      toast.success(a.req.limitsSaved);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : a.common.error);
    }
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          <Lock className="size-4 text-accent-ink" aria-hidden /> {a.req.limits}
        </CardTitle>
      </CardHeader>
      <CardBody>
        <p className="text-caption text-faint">{a.req.limitsLead}</p>
        <form onSubmit={save} className="mt-4 space-y-3">
          <div className="grid grid-cols-2 gap-3">
            <div>
              <Label htmlFor="tp">
                {a.req.target} · {cur}
              </Label>
              <Input id="tp" inputMode="decimal" className="num" value={f.target_unit_price} onChange={(e) => setF({ ...f, target_unit_price: e.target.value })} />
            </div>
            <div>
              <Label htmlFor="mp">
                {a.req.max} · {cur}
              </Label>
              <Input id="mp" inputMode="decimal" className="num" value={f.max_unit_price} onChange={(e) => setF({ ...f, max_unit_price: e.target.value })} />
            </div>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <Label htmlFor="dep">{a.req.maxDeposit}</Label>
              <Input id="dep" inputMode="decimal" className="num" value={f.max_deposit_percent} onChange={(e) => setF({ ...f, max_deposit_percent: e.target.value })} />
            </div>
            <div>
              <Label htmlFor="mode">{a.req.mode}</Label>
              <Select id="mode" label={a.req.mode} value={f.mode} onChange={(e) => setF({ ...f, mode: e.target.value })} className="w-full">
                {a.req.modes.map((label, i) => (
                  <option key={label} value={i + 1}>
                    {i + 1}. {label}
                  </option>
                ))}
              </Select>
            </div>
          </div>
          <label className="flex items-center justify-between gap-3 rounded-xl border border-hairline bg-sunken px-3 py-2.5 text-ui text-fg">
            <span className="flex items-center gap-2">
              <Bot className="size-4 text-faint" aria-hidden /> {a.req.autopilot}
            </span>
            <Switch checked={f.autopilot} onCheckedChange={(v) => setF({ ...f, autopilot: v })} />
          </label>
          <Button type="submit" className="w-full" loading={mut.policy.isPending}>
            <Shield /> {a.req.save}
          </Button>
        </form>
      </CardBody>
    </Card>
  );
}

export function QuestionsCard({ reqId, questions }: { reqId: string; questions: Question[] | undefined }) {
  const { a } = useAppT();
  const mut = useReqMutations(reqId);
  const [answers, setAnswers] = React.useState<Record<string, string>>({});
  // "recommendation" entries mirror the offers table; only real questions need an answer here
  const open = (questions ?? []).filter((q) => q.status === "open" && (q.kind === "supplier_question" || q.kind === "alternative_offered"));
  if (!open.length) return null;
  return (
    <Card className="ring-1 ring-[color-mix(in_oklab,var(--warning)_40%,transparent)]">
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          <CircleHelp className="size-4 text-warning" aria-hidden /> {a.req.questions}
        </CardTitle>
        <Badge tone="warning">{open.length}</Badge>
      </CardHeader>
      <CardBody className="space-y-3">
        {open.map((q) => (
          <div key={q.id} className="rounded-xl border border-hairline bg-sunken p-3">
            <p className="whitespace-pre-line text-ui text-fg">{q.text}</p>
            <div className="mt-2 flex gap-2">
              <Input
                aria-label={a.req.answer}
                placeholder={a.req.answer}
                value={answers[q.id] ?? ""}
                onChange={(e) => setAnswers({ ...answers, [q.id]: e.target.value })}
              />
              <Button
                size="md"
                disabled={!answers[q.id]?.trim()}
                loading={mut.answer.isPending && mut.answer.variables?.qid === q.id}
                onClick={() => mut.answer.mutate({ qid: q.id, answer: answers[q.id] }, { onError: (e) => toast.error(e.message) })}
              >
                {a.req.answerSend}
              </Button>
            </div>
            <button className="mt-2 text-caption text-faint hover:text-fg" onClick={() => mut.answer.mutate({ qid: q.id, answer: "", dismiss: true })}>
              {a.req.dismiss}
            </button>
          </div>
        ))}
      </CardBody>
    </Card>
  );
}

export function SuppliersCard({ reqId, suppliers }: { reqId: string; suppliers: Supplier[] | undefined }) {
  const { a } = useAppT();
  const mut = useReqMutations(reqId);
  const [open, setOpen] = React.useState(false);
  const [f, setF] = React.useState({ name: "", email: "", website: "", country: "", source_url: "" });

  async function discover() {
    try {
      const r = await mut.discover.mutateAsync();
      if (r.status === "unavailable") toast.info(a.req.searchUnavailable);
    } catch (e) {
      toast.error(e instanceof Error ? e.message : a.common.error);
    }
  }
  async function add(e: React.FormEvent) {
    e.preventDefault();
    try {
      await mut.addSupplier.mutateAsync({ ...f, country: f.country || null, email: f.email || null, website: f.website || null });
      setOpen(false);
      setF({ name: "", email: "", website: "", country: "", source_url: "" });
    } catch (err) {
      toast.error(err instanceof Error ? err.message : a.common.error);
    }
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>{a.req.suppliers}</CardTitle>
        <Badge>{suppliers?.length ?? 0}</Badge>
      </CardHeader>
      <CardBody>
        <p className="text-caption text-faint">{a.req.suppliersLead}</p>
        <ul className="mt-3 space-y-2">
          {(suppliers ?? []).map((s) => {
            const platform = s.conversation_id && s.sources.length === 0;
            return (
              <li key={s.supplier_id} className="flex items-center gap-3 rounded-xl border border-hairline px-3 py-2">
                <span className="grid size-8 place-items-center rounded-lg bg-sunken text-faint">{platform ? <Store className="size-4" /> : <Globe className="size-4" />}</span>
                <div className="min-w-0 flex-1">
                  <div className="truncate text-ui text-fg">{s.name}</div>
                  <div className="flex items-center gap-2 text-caption text-faint">
                    <Flag country={s.country} /> <span className="truncate">{s.type.replace("_", " ")}</span>
                  </div>
                </div>
              </li>
            );
          })}
        </ul>
        <p className="mt-3 flex items-center gap-1.5 text-caption text-faint">
          <Lock className="size-3" aria-hidden /> {a.req.contactsHidden}
        </p>
        <div className="mt-4 grid grid-cols-2 gap-2">
          <Button size="sm" onClick={discover} loading={mut.discover.isPending}>
            <Globe /> {a.req.searchWorld}
          </Button>
          <Button size="sm" variant="ghost" onClick={() => setOpen(true)}>
            <Plus /> {a.req.addManual}
          </Button>
        </div>
      </CardBody>
      <Dialog.Root open={open} onOpenChange={setOpen}>
        <Dialog.Portal>
          <Dialog.Overlay className="fixed inset-0 z-50 bg-black/50 backdrop-blur-sm" />
          <Dialog.Content className="glass-strong fixed left-1/2 top-1/2 z-50 w-[calc(100%-32px)] max-w-md -translate-x-1/2 -translate-y-1/2 rounded-2xl !bg-[var(--bg-elevated)] p-6">
            <Dialog.Title className="font-display text-h3 text-fg">{a.req.addManual}</Dialog.Title>
            <form onSubmit={add} className="mt-4 space-y-3">
              <div>
                <Label htmlFor="sn">{a.req.supName}</Label>
                <Input id="sn" required value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} />
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <Label htmlFor="se">{a.req.supEmail}</Label>
                  <Input id="se" type="email" value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} />
                </div>
                <div>
                  <Label htmlFor="sc">ISO</Label>
                  <Input id="sc" maxLength={2} placeholder="CN" value={f.country} onChange={(e) => setF({ ...f, country: e.target.value.toUpperCase() })} />
                </div>
              </div>
              <div>
                <Label htmlFor="sw">{a.req.supWebsite}</Label>
                <Input id="sw" type="url" placeholder="https://" value={f.website} onChange={(e) => setF({ ...f, website: e.target.value })} />
              </div>
              <div>
                <Label htmlFor="ss">{a.req.supSource}</Label>
                <Input id="ss" required placeholder="https://" value={f.source_url} onChange={(e) => setF({ ...f, source_url: e.target.value })} />
              </div>
              <div className="flex justify-end gap-2 pt-2">
                <Dialog.Close asChild>
                  <Button variant="ghost" type="button">
                    {a.common.cancel}
                  </Button>
                </Dialog.Close>
                <Button type="submit" variant="primary" loading={mut.addSupplier.isPending} disabled={f.name.length < 2 || f.source_url.length < 4}>
                  {a.req.add}
                </Button>
              </div>
            </form>
          </Dialog.Content>
        </Dialog.Portal>
      </Dialog.Root>
    </Card>
  );
}
