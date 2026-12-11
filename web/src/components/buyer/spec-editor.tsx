"use client";

import * as React from "react";
import { AnimatePresence, motion } from "framer-motion";
import { Bot, Check, Plus, Send, Trash2, User } from "lucide-react";
import { toast } from "sonner";
import { Card, CardBody, CardHeader, CardTitle } from "@/components/ui/card";
import { Button, MagneticButton } from "@/components/ui/button";
import { Badge, Input, Label } from "@/components/ui/primitives";
import { Select } from "@/components/monitor/ui";
import type { BriefData, ProcRequest, SpecAttr } from "@/lib/api/procurement";
import { useReqMutations } from "@/lib/api/procurement";
import { useAppT } from "@/lib/i18n/app";
import { cn } from "@/lib/utils";

const UNITS = ["pcs", "bag", "box", "t", "kg", "m", "m2", "l", "pair"];
const CITIES = ["Tashkent", "Samarkand", "Bukhara", "Andijan", "Namangan", "Fergana", "Navoiy", "Qarshi", "Termez", "Nukus", "Urgench", "Jizzakh", "Gulistan", "Kokand"];

/** Draft stage: the AI conversation on the left, the structured spec on the right; one primary action. */
export function SpecEditor({ req }: { req: ProcRequest }) {
  const { a } = useAppT();
  const mut = useReqMutations(req.id);
  const [b, setB] = React.useState<BriefData>(req.brief.data);
  const [dirty, setDirty] = React.useState(false);
  const [reply, setReply] = React.useState("");
  React.useEffect(() => {
    setB(req.brief.data);
    setDirty(false);
  }, [req.brief.version, req.brief.data]);
  const unconfirmed = b.additional_conditions?.includes("QUANTITY NOT YET CONFIRMED");
  const update = (patch: Partial<BriefData>) => {
    setB((x) => ({ ...x, ...patch }));
    setDirty(true);
  };
  const setAttr = (i: number, patch: Partial<SpecAttr>) => update({ attributes: b.attributes.map((x, j) => (j === i ? { ...x, ...patch } : x)) });

  async function save() {
    const clean = {
      ...b,
      quantity: Number(b.quantity) || 0,
      attributes: b.attributes
        .filter((x) => x.key && String(x.value ?? "").trim())
        .map((x) => ({ ...x, key: x.key.toLowerCase().trim().replace(/[^a-z0-9_]+/g, "_").replace(/^_|_$/g, "") || "spec", type: x.type === "number" && Number.isNaN(Number(x.value)) ? "text" : x.type })),
    };
    await mut.editBrief.mutateAsync(clean);
    setDirty(false);
  }

  async function approve() {
    try {
      if (dirty) await save();
      await mut.approve.mutateAsync();
      toast.success(a.req.approvedToast);
    } catch (e) {
      toast.error(e instanceof Error ? e.message : a.common.error);
    }
  }

  async function sendReply(e: React.FormEvent) {
    e.preventDefault();
    if (!reply.trim()) return;
    try {
      await mut.chat.mutateAsync(reply.trim());
      setReply("");
    } catch {
      toast.error(a.common.error);
    }
  }

  const canApprove = Number(b.quantity) > 0 && !unconfirmed && b.product?.trim().length > 1;

  return (
    <div className="grid gap-4 xl:grid-cols-[1fr_1.15fr]">
      {/* conversation */}
      <Card className="flex flex-col">
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Bot className="size-4 text-accent-ink" aria-hidden /> {a.req.chat}
          </CardTitle>
          <Badge>
            {a.req.extractor}: {req.brief.extractor}
          </Badge>
        </CardHeader>
        <CardBody className="flex flex-1 flex-col">
          <ol className="flex-1 space-y-3">
            <AnimatePresence initial={false}>
              {req.messages.map((msg, i) => (
                <motion.li
                  key={i}
                  initial={{ opacity: 0, y: 8 }}
                  animate={{ opacity: 1, y: 0 }}
                  className={cn("flex gap-2.5", msg.role === "user" && "flex-row-reverse")}
                >
                  <span className={cn("grid size-7 shrink-0 place-items-center rounded-full", msg.role === "user" ? "bg-sunken text-muted" : "bg-accent-soft text-accent-ink")}>
                    {msg.role === "user" ? <User className="size-3.5" /> : <Bot className="size-3.5" />}
                  </span>
                  <div
                    className={cn(
                      "max-w-[85%] whitespace-pre-line rounded-2xl px-3.5 py-2.5 text-ui",
                      msg.role === "user" ? "rounded-tr-md bg-accent-soft text-fg" : "rounded-tl-md border border-hairline bg-sunken text-fg",
                    )}
                  >
                    {msg.content}
                  </div>
                </motion.li>
              ))}
            </AnimatePresence>
          </ol>
          <form onSubmit={sendReply} className="mt-4 flex gap-2">
            <Input value={reply} onChange={(e) => setReply(e.target.value)} placeholder={a.req.reply} aria-label={a.req.reply} />
            <Button type="submit" size="icon" aria-label={a.req.reply} loading={mut.chat.isPending} disabled={!reply.trim()}>
              {mut.chat.isPending ? null : <Send />}
            </Button>
          </form>
        </CardBody>
      </Card>

      {/* structured spec */}
      <Card strong>
        <CardHeader>
          <div>
            <CardTitle>{a.req.spec}</CardTitle>
            <p className="mt-1 text-caption text-faint">{a.req.specLead}</p>
          </div>
          <Badge tone="accent">v{req.brief.version}</Badge>
        </CardHeader>
        <CardBody className="space-y-4">
          <div>
            <Label htmlFor="product">{a.req.product}</Label>
            <Input id="product" value={b.product} onChange={(e) => update({ product: e.target.value })} className="h-11 text-body" />
          </div>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-[0.9fr_1fr_1.2fr_1.4fr]">
            <div className="col-span-1">
              <Label htmlFor="qty">{a.req.quantity}</Label>
              <Input
                id="qty"
                inputMode="numeric"
                className={cn("num", unconfirmed && "border-warning")}
                value={unconfirmed ? "" : String(b.quantity ?? "")}
                placeholder="0"
                onChange={(e) => update({ quantity: Number(e.target.value.replace(/\D/g, "")) || 0, additional_conditions: (b.additional_conditions ?? []).filter((x) => x !== "QUANTITY NOT YET CONFIRMED") })}
              />
            </div>
            <div>
              <Label htmlFor="unit">{a.req.unit}</Label>
              <Select id="unit" label={a.req.unit} value={b.quantity_unit} onChange={(e) => update({ quantity_unit: e.target.value })} className="w-full">
                {UNITS.map((u) => (
                  <option key={u} value={u}>
                    {a.units[u] ?? u}
                  </option>
                ))}
              </Select>
            </div>
            <div>
              <Label htmlFor="city">{a.req.city}</Label>
              <Select id="city" label={a.req.city} value={b.destination_city ?? ""} onChange={(e) => update({ destination_city: e.target.value || null })} className="w-full">
                <option value="">—</option>
                {CITIES.map((c) => (
                  <option key={c}>{c}</option>
                ))}
              </Select>
            </div>
            <div>
              <Label htmlFor="by">{a.req.neededBy}</Label>
              <Input id="by" type="date" className="num" value={b.required_arrival ?? ""} onChange={(e) => update({ required_arrival: e.target.value || null })} />
            </div>
          </div>
          {unconfirmed ? <p className="text-caption text-warning">{a.req.missingQty}</p> : null}

          <div>
            <div className="mb-2 flex items-center justify-between">
              <span className="text-caption font-medium text-muted">{a.req.attributes}</span>
              <Button
                type="button"
                variant="ghost"
                size="sm"
                onClick={() => update({ attributes: [...b.attributes, { key: "", value: "", type: "text", unit: null, mandatory: true, match_kind: "equals", source: "buyer" }] })}
              >
                <Plus /> {a.req.addAttr}
              </Button>
            </div>
            <div className="space-y-2">
              {b.attributes.map((x, i) => (
                <motion.div key={i} layout className="grid grid-cols-[1fr_1fr_auto] gap-2">
                  <Input aria-label={a.req.key} placeholder={a.req.key} value={x.key} onChange={(e) => setAttr(i, { key: e.target.value })} className="font-mono text-caption" />
                  <Input aria-label={a.req.value} placeholder={a.req.value} value={String(x.value ?? "")} onChange={(e) => setAttr(i, { value: e.target.value })} />
                  <Button type="button" variant="ghost" size="icon" aria-label="Remove" onClick={() => update({ attributes: b.attributes.filter((_, j) => j !== i) })}>
                    <Trash2 />
                  </Button>
                </motion.div>
              ))}
            </div>
          </div>

          <div className="flex flex-col-reverse gap-2 border-t border-hairline pt-4 sm:flex-row sm:items-center sm:justify-between">
            <Button variant="ghost" disabled={!dirty} loading={mut.editBrief.isPending} onClick={() => save().then(() => toast.success(a.req.saved)).catch(() => toast.error(a.common.error))}>
              <Check /> {a.req.save}
            </Button>
            <MagneticButton size="lg" disabled={!canApprove} loading={mut.approve.isPending} onClick={approve}>
              {mut.approve.isPending ? a.req.approving : a.req.approve}
            </MagneticButton>
          </div>
        </CardBody>
      </Card>
    </div>
  );
}
