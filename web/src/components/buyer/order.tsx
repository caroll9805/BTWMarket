"use client";

import * as React from "react";
import { motion } from "framer-motion";
import { BadgeCheck, Banknote, Building2, Check, ChevronDown, Clock, FileSignature, FileText, Globe, Hourglass, Lock, Mail, MapPin, Package, Phone, Plus, ShieldCheck, Truck, Upload } from "lucide-react";
import { toast } from "sonner";
import { Card, CardBody, CardHeader, CardTitle } from "@/components/ui/card";
import { Button, MagneticButton } from "@/components/ui/button";
import { Badge, Input, Label, Skeleton } from "@/components/ui/primitives";
import { Markdown } from "@/components/ui/markdown";
import { Select } from "@/components/monitor/ui";
import { Flag, money } from "@/components/buyer/bits";
import type { ProcRequest } from "@/lib/api/procurement";
import { useOrder, useOrderMutations } from "@/lib/api/ops";
import { fmtDate } from "@/lib/i18n";
import { useOpsT } from "@/lib/i18n/ops";
import { cn } from "@/lib/utils";

const STEP_OF: Record<string, number> = {
  contract_preparation: 0, awaiting_signature: 1, awaiting_payment: 2, payment_confirmed: 3, production: 3, ready_for_shipment: 4,
  in_transit: 4, customs_processing: 4, out_for_delivery: 4, delivered: 4, inspection: 4, completed: 5, disputed: 4,
};

function FilePick({ label, onFile, busy, disabled }: { label: string; onFile: (f: File) => void; busy?: boolean; disabled?: boolean }) {
  const ref = React.useRef<HTMLInputElement>(null);
  return (
    <>
      <input ref={ref} type="file" accept="application/pdf,image/png,image/jpeg" className="sr-only" onChange={(e) => e.target.files?.[0] && onFile(e.target.files[0])} />
      <Button size="sm" loading={busy} disabled={disabled} onClick={() => ref.current?.click()}>
        <Upload /> {label}
      </Button>
    </>
  );
}

function Step({ n, title, icon: Icon, state, children }: { n: number; title: string; icon: React.ElementType; state: "done" | "current" | "todo"; children?: React.ReactNode }) {
  return (
    <li className="relative pl-12">
      <span
        className={cn(
          "absolute left-0 top-0 grid size-9 place-items-center rounded-xl",
          state === "done" ? "bg-success text-[var(--bg)]" : state === "current" ? "bg-accent text-accent-fg shadow-[0_6px_20px_-6px_rgb(34_211_238/0.6)]" : "bg-sunken text-faint",
        )}
      >
        {state === "done" ? <Check className="size-4" /> : <Icon className="size-4" />}
      </span>
      <div className="flex items-center gap-2">
        <span className="num text-caption text-faint">{n}</span>
        <h3 className={cn("font-medium", state === "todo" ? "text-faint" : "text-fg")}>{title}</h3>
      </div>
      {children && state !== "todo" ? <div className="mt-3">{children}</div> : null}
    </li>
  );
}

/** Everything after "Select": contract → signatures → payment → logistics → delivery, one step active at a time. */
export function OrderPanel({ req }: { req: ProcRequest }) {
  const { o, m, locale, a } = useOpsT();
  const ord = useOrder(req.id, req.status);
  const mut = useOrderMutations(req.id);
  const [showContract, setShowContract] = React.useState(false);
  const [lq, setLq] = React.useState({ mode: "road", transit_days: "", amount: "", currency: "USD" });
  const [recv, setRecv] = React.useState({ qty: String(req.brief.data.quantity), note: "" });
  const step = STEP_OF[req.status] ?? 0;
  const st = (i: number): "done" | "current" | "todo" => (i < step ? "done" : i === step ? "current" : "todo");
  const k = ord.contract.data;
  const v = k?.versions.at(-1);
  const sig = (p: "buyer" | "supplier") => k?.signatures.find((s) => s.party === p)?.status;
  const pay = ord.payments.data?.[0];
  const err = (e: Error) => toast.error(e.message);
  const ct = ord.contacts.data;

  return (
    <div className="space-y-4">
      {ct?.revealed ? (
        <Card className="overflow-hidden">
          <CardBody className="flex flex-wrap items-center gap-x-6 gap-y-2">
            <div className="flex items-center gap-2">
              <span className="grid size-9 place-items-center rounded-xl bg-success-soft text-success">
                <Building2 className="size-4" aria-hidden />
              </span>
              <div>
                <div className="font-medium text-fg">{ct.name}</div>
                <div className="text-caption text-faint">{o.order.contactsLead}</div>
              </div>
              <Flag country={ct.country} />
            </div>
            {ct.email ? (
              <a href={`mailto:${ct.email}`} className="inline-flex items-center gap-1.5 text-ui text-accent-ink hover:underline">
                <Mail className="size-4" aria-hidden /> {ct.email}
              </a>
            ) : null}
            {ct.phone ? (
              <span className="inline-flex items-center gap-1.5 text-ui text-muted">
                <Phone className="size-4" aria-hidden /> {ct.phone}
              </span>
            ) : null}
            {ct.website ? (
              <a href={ct.website} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1.5 text-ui text-accent-ink hover:underline">
                <Globe className="size-4" aria-hidden /> {ct.website.replace(/^https?:\/\//, "")}
              </a>
            ) : null}
            {ct.address ? (
              <span className="inline-flex items-center gap-1.5 text-ui text-muted">
                <MapPin className="size-4" aria-hidden /> {ct.address}
              </span>
            ) : null}
          </CardBody>
        </Card>
      ) : null}

      <Card strong>
        <CardHeader>
          <div>
            <CardTitle>{o.order.title}</CardTitle>
            <p className="mt-1 text-caption text-faint">{o.order.lead}</p>
          </div>
          {req.status === "completed" ? (
            <Badge tone="success">
              <BadgeCheck /> {o.order.completed}
            </Badge>
          ) : null}
        </CardHeader>
        <CardBody>
          <ol className="relative space-y-7 before:absolute before:bottom-2 before:left-[17px] before:top-10 before:w-px before:bg-hairline">
            {/* 1 · contract */}
            <Step n={1} title={o.order.contract} icon={FileText} state={st(0)}>
              {ord.contract.isLoading ? (
                <Skeleton className="h-16 w-full" />
              ) : !k ? (
                <div className="space-y-3">
                  <p className="text-ui text-muted">{o.order.contractLead}</p>
                  <MagneticButton loading={mut.draft.isPending} onClick={() => mut.draft.mutate(undefined, { onError: err })}>
                    <FileText /> {o.order.draft}
                  </MagneticButton>
                </div>
              ) : (
                <div className="space-y-3">
                  <div className="flex flex-wrap items-center gap-2 text-caption text-faint">
                    <Badge tone={k.status === "draft" ? "warning" : "success"}>{k.status === "draft" ? a.status.draft : o.order.approved}</Badge>
                    <span className="num">
                      {o.order.version} {v?.version}
                    </span>
                    <span className="num truncate font-mono" title={v?.sha256}>
                      {o.order.hash} {v?.sha256.slice(0, 16)}…
                    </span>
                  </div>
                  <button type="button" onClick={() => setShowContract((x) => !x)} className="inline-flex items-center gap-1 text-ui text-accent-ink hover:underline" aria-expanded={showContract}>
                    <ChevronDown className={cn("size-4 transition-transform", showContract && "rotate-180")} /> {o.order.contract}
                  </button>
                  {showContract && v ? (
                    <motion.div initial={{ opacity: 0, height: 0 }} animate={{ opacity: 1, height: "auto" }} className="max-h-[480px] overflow-y-auto rounded-2xl border border-hairline bg-sunken p-5">
                      <Markdown source={v.content_md} />
                    </motion.div>
                  ) : null}
                  {k.status === "draft" ? (
                    <div className="flex flex-wrap gap-2">
                      <MagneticButton loading={mut.approve.isPending} onClick={() => mut.approve.mutate(k.contract_id, { onError: err })}>
                        <ShieldCheck /> {o.order.approve}
                      </MagneticButton>
                      <Button variant="ghost" loading={mut.draft.isPending} onClick={() => mut.draft.mutate(undefined, { onError: err })}>
                        {o.order.redraft}
                      </Button>
                    </div>
                  ) : null}
                </div>
              )}
            </Step>

            {/* 2 · signatures */}
            <Step n={2} title={o.order.signatures} icon={FileSignature} state={st(1)}>
              <p className="text-ui text-muted">{o.order.signaturesLead}</p>
              <div className="mt-3 grid gap-2 sm:grid-cols-2">
                {(["buyer", "supplier"] as const).map((p) => {
                  const s = sig(p);
                  return (
                    <div key={p} className="flex items-center justify-between gap-3 rounded-xl border border-hairline bg-sunken px-3 py-2.5">
                      <div>
                        <div className="text-ui text-fg">{p === "buyer" ? o.order.buyerSig : o.order.supplierSig}</div>
                        <div className={cn("text-caption", s === "verified" ? "text-success" : s ? "text-warning" : "text-faint")}>
                          {s === "verified" ? o.order.verified : s ? o.order.uploaded : "—"}
                        </div>
                      </div>
                      {k && !s && req.status === "awaiting_signature" ? (
                        <FilePick label={o.order.upload} busy={mut.sign.isPending && mut.sign.variables?.party === p} onFile={(file) => mut.sign.mutate({ cid: k.contract_id, party: p, file }, { onError: err })} />
                      ) : s === "verified" ? (
                        <BadgeCheck className="size-5 text-success" aria-hidden />
                      ) : s ? (
                        <Hourglass className="size-4 text-warning" aria-hidden />
                      ) : null}
                    </div>
                  );
                })}
              </div>
              {sig("buyer") && sig("supplier") && req.status === "awaiting_signature" ? (
                <p className="mt-2 flex items-center gap-1.5 text-caption text-warning">
                  <Hourglass className="size-3.5" aria-hidden /> {o.order.waitingAdmin}
                </p>
              ) : null}
            </Step>

            {/* 3 · payment */}
            <Step n={3} title={o.order.payment} icon={Banknote} state={st(2)}>
              <p className="text-ui text-muted">{o.order.paymentLead}</p>
              <div className="mt-3 grid gap-2 sm:grid-cols-2">
                {(ord.options.data ?? []).map((op) => (
                  <div key={op.code} className={cn("rounded-xl border p-3", op.status === "available" ? "border-[color-mix(in_oklab,var(--accent)_40%,transparent)] bg-accent-soft" : "border-hairline opacity-70")}>
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-ui font-medium text-fg">{o.order.methods[op.code] ?? op.code}</span>
                      <Badge tone={op.status === "available" ? "success" : "neutral"}>{op.status === "available" ? o.order.available : o.order.soon}</Badge>
                    </div>
                    <p className="mt-1 text-caption text-faint">{o.order.optionNotes[op.code] ?? op.note}</p>
                    {op.fee_percent ? <p className="num mt-1 text-caption text-muted">{op.fee_percent}% {o.order.fee}</p> : null}
                  </div>
                ))}
              </div>
              {ord.breakdown.data ? (
                <div className="mt-4 rounded-xl border border-hairline">
                  <div className="px-3 py-2 text-caption font-medium text-faint">{o.order.breakdown}</div>
                  {ord.breakdown.data.rows
                    .filter((r) => r.amount !== null)
                    .map((r) => (
                      <div key={r.item} className="flex justify-between border-t border-hairline px-3 py-2 text-ui">
                        <span className="text-muted">{r.item.replace(/_/g, " ")}</span>
                        <span className="num text-fg">{money(r.amount, ord.breakdown.data!.currency, m.common.som)}</span>
                      </div>
                    ))}
                  <div className="flex justify-between border-t border-hairline-strong px-3 py-2.5">
                    <span className="font-medium text-fg">{o.order.payable}</span>
                    <span className="num font-display text-h3 text-fg">{money(ord.breakdown.data.estimated_payable, ord.breakdown.data.currency, m.common.som)}</span>
                  </div>
                </div>
              ) : null}
              {req.status === "awaiting_payment" ? (
                <div className="mt-3 space-y-3">
                  {!pay ? (
                    <MagneticButton loading={mut.pay.isPending} onClick={() => mut.pay.mutate(undefined, { onError: err })}>
                      <Banknote /> {o.order.createPayment}
                    </MagneticButton>
                  ) : (
                    <>
                      {pay.instructions ? (
                        <p className="rounded-xl bg-sunken px-3 py-2 text-ui text-muted">
                          <span className="font-medium text-fg">{o.order.instructions}: </span>
                          {o.order.bankInstructions}
                        </p>
                      ) : null}
                      {pay.proof_uploaded || pay.status === "proof_uploaded" ? (
                        <p className="flex items-center gap-1.5 text-ui text-warning">
                          <Hourglass className="size-4" aria-hidden /> {o.order.proofUploaded}
                        </p>
                      ) : (
                        <FilePick label={o.order.proof} busy={mut.proof.isPending} onFile={(file) => mut.proof.mutate({ pid: pay.payment_id, file }, { onError: err })} />
                      )}
                    </>
                  )}
                </div>
              ) : pay?.status === "confirmed" ? (
                <p className="mt-3 flex items-center gap-1.5 text-ui text-success">
                  <BadgeCheck className="size-4" aria-hidden /> {o.order.paid}
                </p>
              ) : null}
            </Step>

            {/* 4 · logistics */}
            <Step n={4} title={o.order.logistics} icon={Truck} state={st(3)}>
              <p className="text-ui text-muted">{o.order.logisticsLead}</p>
              <div className="mt-3 space-y-2">
                {(ord.logistics.data ?? []).map((q) => (
                  <div key={q.id} className={cn("flex flex-wrap items-center gap-3 rounded-xl border px-3 py-2.5", q.selected ? "border-[color-mix(in_oklab,var(--success)_45%,transparent)] bg-success-soft" : "border-hairline")}>
                    <Truck className="size-4 text-faint" aria-hidden />
                    <span className="text-ui text-fg">{o.order.modes[q.mode] ?? q.mode}</span>
                    <span className="num inline-flex items-center gap-1 text-caption text-faint">
                      <Clock className="size-3.5" aria-hidden /> {q.transit_days ?? "—"} {a.common.days}
                    </span>
                    <span className="num text-ui text-fg">{Object.entries(q.totals_by_currency).map(([cur, v]) => money(v, cur, m.common.som)).join(" + ")}</span>
                    <span className="text-caption text-faint">
                      {o.order.insurance}: {q.insurance} · {o.order.customs}: {q.customs}
                    </span>
                    <span className="ml-auto">
                      {q.selected ? (
                        <Badge tone="success">
                          <Check /> {o.order.selected}
                        </Badge>
                      ) : (
                        <Button size="sm" onClick={() => mut.selectQuote.mutate(q.id, { onError: err })}>
                          {o.order.select}
                        </Button>
                      )}
                    </span>
                  </div>
                ))}
              </div>
              {req.status !== "completed" ? (
                <form
                  className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-[1fr_0.8fr_1fr_0.7fr_auto] sm:items-end"
                  onSubmit={(e) => {
                    e.preventDefault();
                    mut.addQuote.mutate(
                      {
                        option: "supplier", mode: lq.mode, transit_days: lq.transit_days ? Number(lq.transit_days) : null,
                        components: [{ component: "international_freight", amount: lq.amount, currency: lq.currency, status: "confirmed" }],
                      },
                      { onSuccess: () => setLq({ ...lq, amount: "", transit_days: "" }), onError: err },
                    );
                  }}
                >
                  <div>
                    <Label htmlFor="lmode">{o.order.mode}</Label>
                    <Select id="lmode" label={o.order.mode} value={lq.mode} onChange={(e) => setLq({ ...lq, mode: e.target.value })} className="w-full">
                      {Object.entries(o.order.modes).map(([k2, v2]) => (
                        <option key={k2} value={k2}>
                          {v2}
                        </option>
                      ))}
                    </Select>
                  </div>
                  <div>
                    <Label htmlFor="ltd">{o.order.transit}</Label>
                    <Input id="ltd" inputMode="numeric" className="num" value={lq.transit_days} onChange={(e) => setLq({ ...lq, transit_days: e.target.value })} />
                  </div>
                  <div>
                    <Label htmlFor="lam">{o.order.confirmed}</Label>
                    <Input id="lam" inputMode="decimal" className="num" required value={lq.amount} onChange={(e) => setLq({ ...lq, amount: e.target.value })} />
                  </div>
                  <div>
                    <Label htmlFor="lcur">€/$</Label>
                    <Select id="lcur" label="currency" value={lq.currency} onChange={(e) => setLq({ ...lq, currency: e.target.value })} className="w-full">
                      {["USD", "UZS", "EUR", "CNY"].map((c) => (
                        <option key={c}>{c}</option>
                      ))}
                    </Select>
                  </div>
                  <Button type="submit" className="col-span-2 sm:col-span-1" loading={mut.addQuote.isPending} disabled={!(Number(lq.amount) > 0)}>
                    <Plus /> {o.order.addQuote}
                  </Button>
                </form>
              ) : null}
            </Step>

            {/* 5 · delivery */}
            <Step n={5} title={o.order.tracking} icon={Package} state={st(4)}>
              {ord.shipment.data?.events.length ? (
                <ol className="space-y-2">
                  {ord.shipment.data.events.map((e, i) => (
                    <li key={i} className="flex flex-wrap items-center gap-x-3 gap-y-0.5 text-ui">
                      <span className="size-2 rounded-full bg-accent" aria-hidden />
                      <span className="font-medium text-fg">{(a.status as Record<string, string>)[e.status] ?? e.status.replace(/_/g, " ")}</span>
                      {e.location ? <span className="text-muted">{e.location}</span> : null}
                      <span className="num text-caption text-faint">{fmtDate(e.at, locale, { time: true })}</span>
                    </li>
                  ))}
                </ol>
              ) : (
                <p className="text-ui text-faint">{o.order.noEvents}</p>
              )}
              {req.status === "delivered" || req.status === "inspection" ? (
                <div className="mt-4 rounded-2xl border border-hairline bg-sunken p-4">
                  <p className="text-ui text-muted">{o.order.acceptLead}</p>
                  <div className="mt-3 grid gap-2 sm:grid-cols-[160px_1fr]">
                    <div>
                      <Label htmlFor="qr">{o.order.qtyReceived}</Label>
                      <Input id="qr" inputMode="numeric" className="num" value={recv.qty} onChange={(e) => setRecv({ ...recv, qty: e.target.value })} />
                    </div>
                    <div>
                      <Label htmlFor="nt">{o.order.note}</Label>
                      <Input id="nt" value={recv.note} onChange={(e) => setRecv({ ...recv, note: e.target.value })} />
                    </div>
                  </div>
                  <div className="mt-3 flex flex-wrap gap-2">
                    <MagneticButton loading={mut.deliver.isPending} onClick={() => mut.deliver.mutate({ accepted: true, quantity_received: Number(recv.qty) || undefined, note: recv.note }, { onError: err })}>
                      <BadgeCheck /> {o.order.accept}
                    </MagneticButton>
                    <Button variant="danger" onClick={() => mut.deliver.mutate({ accepted: false, quantity_received: Number(recv.qty) || undefined, note: recv.note || "Delivery not accepted" }, { onError: err })}>
                      {o.order.reject}
                    </Button>
                  </div>
                </div>
              ) : null}
            </Step>
          </ol>
          <p className="mt-6 flex items-center gap-1.5 text-caption text-faint">
            <Lock className="size-3" aria-hidden /> {o.order.lead}
          </p>
        </CardBody>
      </Card>
    </div>
  );
}
