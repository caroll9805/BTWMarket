"use client";

import * as React from "react";
import { Lock, Plus, Trash2 } from "lucide-react";
import { toast } from "sonner";
import { Card, CardBody, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input, Label, Skeleton, Switch } from "@/components/ui/primitives";
import { PageHeader, Select } from "@/components/monitor/ui";
import { useReplyTemplates, useSellerMe, useSellerMutations, type ReplyTemplate } from "@/lib/api/procurement";
import { useAppT } from "@/lib/i18n/app";

function Templates() {
  const { a } = useAppT();
  const q = useReplyTemplates();
  const mut = useSellerMutations();
  const [rows, setRows] = React.useState<ReplyTemplate[]>([]);
  React.useEffect(() => {
    if (q.data) setRows(q.data);
  }, [q.data]);
  const set = (i: number, k: keyof ReplyTemplate, v: string) => setRows(rows.map((r, j) => (j === i ? { ...r, [k]: v } : r)));
  const save = (e: React.FormEvent) => {
    e.preventDefault();
    mut.templates.mutate(
      rows.filter((r) => r.title.trim() && r.text.trim()),
      { onSuccess: () => toast.success(a.supplier.saved), onError: (er) => toast.error(er.message) },
    );
  };
  return (
    <Card className="lg:col-span-2">
      <CardHeader>
        <CardTitle>{a.supplier.templates}</CardTitle>
      </CardHeader>
      <CardBody>
        <p className="text-caption text-faint">{a.supplier.templatesLead}</p>
        <form onSubmit={save} className="mt-4 space-y-3">
          {rows.map((r, i) => (
            <div key={i} className="grid gap-2 sm:grid-cols-[200px_1fr_auto]">
              <Input aria-label={a.supplier.templateTitle} placeholder={a.supplier.templateTitle} maxLength={60} value={r.title} onChange={(e) => set(i, "title", e.target.value)} />
              <Input aria-label={a.supplier.templateText} placeholder={a.supplier.templateText} maxLength={1000} value={r.text} onChange={(e) => set(i, "text", e.target.value)} />
              <Button type="button" variant="ghost" size="sm" aria-label={a.supplier.remove} onClick={() => setRows(rows.filter((_, j) => j !== i))}>
                <Trash2 />
              </Button>
            </div>
          ))}
          <div className="flex flex-wrap gap-2">
            <Button type="button" size="sm" disabled={rows.length >= 20} onClick={() => setRows([...rows, { title: "", text: "" }])}>
              <Plus /> {a.supplier.addTemplate}
            </Button>
            <Button type="submit" size="sm" variant="primary" loading={mut.templates.isPending}>
              {a.common.save}
            </Button>
          </div>
        </form>
      </CardBody>
    </Card>
  );
}

export default function SupplierSettings() {
  const { a } = useAppT();
  const me = useSellerMe();
  const mut = useSellerMutations();
  const [p, setP] = React.useState({ name: "", country: "UZ", website: "", supplier_type: "manufacturer", about: "" });
  const [r, setR] = React.useState({ auto_negotiate: true, max_discount_percent: "10", min_deposit_percent: "30", payment_terms: "", quote_valid_days: "7", prepay_discount_percent: "2", prepay_min_deposit_percent: "50" });
  React.useEffect(() => {
    if (!me.data) return;
    const d = me.data;
    setP({ name: d.name, country: d.country ?? "UZ", website: d.website ?? "", supplier_type: d.supplier_type, about: d.about });
    const x = d.rules as Record<string, unknown>;
    setR({
      auto_negotiate: Boolean(x.auto_negotiate ?? true),
      max_discount_percent: String(x.max_discount_percent ?? "10"),
      min_deposit_percent: String(x.min_deposit_percent ?? "30"),
      payment_terms: String(x.payment_terms ?? ""),
      quote_valid_days: String(x.quote_valid_days ?? "7"),
      prepay_discount_percent: String(Number(x.prepay_discount_percent ?? 2)),
      prepay_min_deposit_percent: String(Number(x.prepay_min_deposit_percent ?? 50)),
    });
  }, [me.data]);

  const saveP = (e: React.FormEvent) => {
    e.preventDefault();
    mut.profile.mutate({ ...p, website: p.website || null, address: null }, { onSuccess: () => toast.success(a.supplier.saved), onError: (er) => toast.error(er.message) });
  };
  const saveR = (e: React.FormEvent) => {
    e.preventDefault();
    mut.rules.mutate(
      { ...r, max_discount_percent: Number(r.max_discount_percent), min_deposit_percent: Number(r.min_deposit_percent), quote_valid_days: Number(r.quote_valid_days),
        prepay_discount_percent: Number(r.prepay_discount_percent),
        prepay_min_deposit_percent: Number(r.prepay_min_deposit_percent),
      },
      { onSuccess: () => toast.success(a.supplier.saved), onError: (er) => toast.error(er.message) },
    );
  };

  if (!me.data) return <Skeleton className="h-96 w-full rounded-[var(--radius-card)]" />;

  return (
    <>
      <PageHeader title={a.settings.title} />
      <div className="grid items-start gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>{a.supplier.profile}</CardTitle>
          </CardHeader>
          <CardBody>
            <form onSubmit={saveP} className="space-y-4">
              <div>
                <Label htmlFor="n">{a.register.company}</Label>
                <Input id="n" value={p.name} onChange={(e) => setP({ ...p, name: e.target.value })} />
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <Label htmlFor="c">{a.onboarding.country}</Label>
                  <Input id="c" maxLength={2} value={p.country} onChange={(e) => setP({ ...p, country: e.target.value.toUpperCase() })} />
                </div>
                <div>
                  <Label htmlFor="t">{a.onboarding.type}</Label>
                  <Select id="t" label={a.onboarding.type} value={p.supplier_type} onChange={(e) => setP({ ...p, supplier_type: e.target.value })} className="w-full">
                    {["manufacturer", "authorized_distributor", "distributor", "wholesaler", "trading_company"].map((x) => (
                      <option key={x} value={x}>
                        {x.replace("_", " ")}
                      </option>
                    ))}
                  </Select>
                </div>
              </div>
              <div>
                <Label htmlFor="w">{a.onboarding.website}</Label>
                <Input id="w" type="url" value={p.website} onChange={(e) => setP({ ...p, website: e.target.value })} />
              </div>
              <div>
                <Label htmlFor="ab">{a.onboarding.about}</Label>
                <textarea
                  id="ab"
                  rows={3}
                  value={p.about}
                  onChange={(e) => setP({ ...p, about: e.target.value })}
                  className="w-full resize-none rounded-[var(--radius-control)] border border-hairline bg-sunken px-3.5 py-2 text-ui text-fg focus-visible:border-accent focus-visible:outline-none focus-visible:ring-4 focus-visible:ring-[var(--accent-soft)]"
                />
              </div>
              <p className="flex items-center gap-1.5 text-caption text-faint">
                <Lock className="size-3" aria-hidden /> {a.req.contactsHidden}
              </p>
              <Button type="submit" variant="primary" loading={mut.profile.isPending}>
                {a.common.save}
              </Button>
            </form>
          </CardBody>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>{a.supplier.rules}</CardTitle>
          </CardHeader>
          <CardBody>
            <p className="text-caption text-faint">{a.onboarding.rulesLead}</p>
            <form onSubmit={saveR} className="mt-4 space-y-4">
              <label className="flex items-center justify-between gap-4 rounded-xl border border-hairline bg-sunken px-3.5 py-3 text-ui text-fg">
                {a.onboarding.autoNegotiate}
                <Switch checked={r.auto_negotiate} onCheckedChange={(v) => setR({ ...r, auto_negotiate: v })} />
              </label>
              <div className="grid grid-cols-3 gap-3">
                <div>
                  <Label htmlFor="d">{a.onboarding.maxDiscount}</Label>
                  <Input id="d" className="num" value={r.max_discount_percent} onChange={(e) => setR({ ...r, max_discount_percent: e.target.value })} />
                </div>
                <div>
                  <Label htmlFor="dp">{a.onboarding.minDeposit}</Label>
                  <Input id="dp" className="num" value={r.min_deposit_percent} onChange={(e) => setR({ ...r, min_deposit_percent: e.target.value })} />
                </div>
                <div>
                  <Label htmlFor="v">{a.onboarding.validDays}</Label>
                  <Input id="v" className="num" value={r.quote_valid_days} onChange={(e) => setR({ ...r, quote_valid_days: e.target.value })} />
                </div>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <Label htmlFor="pd">{a.supplier.prepayDiscount}</Label>
                  <Input id="pd" className="num" inputMode="decimal" value={r.prepay_discount_percent} onChange={(e) => setR({ ...r, prepay_discount_percent: e.target.value })} />
                </div>
                <div>
                  <Label htmlFor="pm">{a.supplier.prepayMinDeposit}</Label>
                  <Input id="pm" className="num" inputMode="decimal" value={r.prepay_min_deposit_percent} onChange={(e) => setR({ ...r, prepay_min_deposit_percent: e.target.value })} />
                </div>
              </div>
              <div>
                <Label htmlFor="pt">{a.onboarding.paymentTerms}</Label>
                <Input id="pt" value={r.payment_terms} onChange={(e) => setR({ ...r, payment_terms: e.target.value })} />
              </div>
              <Button type="submit" variant="primary" loading={mut.rules.isPending}>
                {a.common.save}
              </Button>
            </form>
          </CardBody>
        </Card>
        <Templates />
      </div>
    </>
  );
}
