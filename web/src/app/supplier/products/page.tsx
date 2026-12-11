"use client";

import * as React from "react";
import * as Dialog from "@radix-ui/react-dialog";
import { EyeOff, Lock, Megaphone, Pencil, Plus, Trash2 } from "lucide-react";
import { toast } from "sonner";
import { Card } from "@/components/ui/card";
import { Button, MagneticButton } from "@/components/ui/button";
import { Badge, Input, Label, Skeleton } from "@/components/ui/primitives";
import { EmptyState } from "@/components/empty-state";
import { ErrorState, PageHeader, Select } from "@/components/monitor/ui";
import { Flag, money } from "@/components/buyer/bits";
import { useMyProducts, useSellerMutations, type CatalogProduct } from "@/lib/api/procurement";
import { useOpsT } from "@/lib/i18n/ops";
import { usePromote } from "@/lib/api/ops";

type Form = {
  title: string;
  category: string;
  keywords: string;
  currency: string;
  list_price: string;
  floor_price: string;
  moq: string;
  lead_days: string;
  incoterm: string;
  ships_from: string;
  tiers: { min_qty: string; price: string }[];
};
const EMPTY: Form = { title: "", category: "", keywords: "", currency: "UZS", list_price: "", floor_price: "", moq: "1", lead_days: "3", incoterm: "DAP", ships_from: "UZ", tiers: [] };

function toForm(p: CatalogProduct): Form {
  return {
    title: p.title, category: p.category, keywords: p.keywords ?? "", currency: p.currency, list_price: String(Number(p.list_price)),
    floor_price: p.floor_price ? String(Number(p.floor_price)) : "", moq: String(p.moq), lead_days: String(p.lead_days ?? ""), incoterm: p.incoterm,
    ships_from: p.ships_from ?? "UZ", tiers: p.tiers.map((t) => ({ min_qty: String(t.min_qty), price: String(Number(t.price)) })),
  };
}

export default function ProductsPage() {
  const { a, m, o } = useOpsT();
  const promote = usePromote();
  const products = useMyProducts();
  const mut = useSellerMutations();
  const [editing, setEditing] = React.useState<{ id?: string; f: Form } | null>(null);
  const f = editing?.f;
  const set = (patch: Partial<Form>) => setEditing((e) => (e ? { ...e, f: { ...e.f, ...patch } } : e));

  async function save(e: React.FormEvent) {
    e.preventDefault();
    if (!editing) return;
    const x = editing.f;
    try {
      await mut.saveProduct.mutateAsync({
        id: editing.id,
        body: {
          title: x.title, category: x.category, keywords: x.keywords, currency: x.currency, list_price: Number(x.list_price),
          floor_price: x.floor_price ? Number(x.floor_price) : null, moq: Number(x.moq) || 1, lead_days: x.lead_days ? Number(x.lead_days) : null,
          incoterm: x.incoterm, ships_from: x.ships_from || null, attributes: {}, is_active: true,
          tiers: x.tiers.filter((t) => Number(t.min_qty) > 0 && Number(t.price) > 0).map((t) => ({ min_qty: Number(t.min_qty), price: Number(t.price) })),
        },
      });
      toast.success(a.supplier.saved);
      setEditing(null);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : a.common.error);
    }
  }

  if (products.isError) return <ErrorState onRetry={() => products.refetch()} />;

  return (
    <>
      <PageHeader
        title={a.supplier.products}
        lead={a.supplier.productsLead}
        actions={
          <MagneticButton onClick={() => setEditing({ f: EMPTY })}>
            <Plus /> {a.supplier.add}
          </MagneticButton>
        }
      />
      {products.isLoading ? (
        <Skeleton className="h-64 w-full rounded-[var(--radius-card)]" />
      ) : products.data?.length ? (
        <Card>
          <div className="overflow-x-auto">
            <table className="w-full min-w-[720px] text-ui">
              <thead>
                <tr className="text-left text-caption text-faint">
                  <th className="px-5 py-3 font-medium">{a.supplier.titleF}</th>
                  <th className="px-3 py-3 text-right font-medium">{a.supplier.listPrice}</th>
                  <th className="px-3 py-3 text-right font-medium">
                    <span className="inline-flex items-center gap-1">
                      <Lock className="size-3" aria-hidden /> {a.supplier.floorPrice}
                    </span>
                  </th>
                  <th className="px-3 py-3 text-right font-medium">{a.supplier.moq}</th>
                  <th className="px-3 py-3 font-medium">{a.supplier.tiers}</th>
                  <th className="px-5 py-3" />
                </tr>
              </thead>
              <tbody>
                {products.data.map((p) => (
                  <tr key={p.id} className="border-t border-hairline transition-colors hover:bg-sunken">
                    <td className="px-5 py-3">
                      <div className="flex items-center gap-2 font-medium text-fg">
                        {p.title}
                        {!p.is_active ? (
                          <Badge>
                            <EyeOff /> {a.supplier.hidden}
                          </Badge>
                        ) : null}
                        {p.sponsored ? <Badge tone="warning">{a.dash.sponsored}</Badge> : null}
                      </div>
                      <div className="mt-0.5 flex items-center gap-2 text-caption text-faint">
                        {p.category} <Flag country={p.ships_from} /> {p.incoterm} · {p.lead_days ?? "—"} {a.common.days}
                      </div>
                    </td>
                    <td className="num px-3 py-3 text-right text-fg">{money(p.list_price, p.currency, m.common.som)}</td>
                    <td className="num px-3 py-3 text-right text-muted">{money(p.floor_price, p.currency, m.common.som)}</td>
                    <td className="num px-3 py-3 text-right text-muted">{p.moq}</td>
                    <td className="num px-3 py-3 text-caption text-muted">
                      {p.tiers.length ? p.tiers.map((t) => `${t.min_qty}+ → ${money(t.price, p.currency, m.common.som)}`).join(" · ") : "—"}
                    </td>
                    <td className="px-5 py-3">
                      <div className="flex justify-end gap-1">
                        <Button
                          variant="ghost"
                          size="icon"
                          aria-label={o.billing.promote}
                          aria-pressed={p.sponsored}
                          title={o.billing.promote}
                          className={p.sponsored ? "text-warning" : undefined}
                          onClick={() =>
                            promote.mutate(
                              { pid: p.id, promoted: !p.sponsored },
                              { onSuccess: () => toast.success(`${o.billing.promote}: ${p.sponsored ? "—" : "✓"}`), onError: (e) => toast.error(e.message.includes("Pro") ? o.billing.promoteLocked : e.message, { action: { label: o.billing.title, onClick: () => (window.location.href = "/supplier/billing") } }) },
                            )
                          }
                        >
                          <Megaphone />
                        </Button>
                        <Button variant="ghost" size="icon" aria-label={a.supplier.edit} onClick={() => setEditing({ id: p.id, f: toForm(p) })}>
                          <Pencil />
                        </Button>
                        {p.is_active ? (
                          <Button variant="ghost" size="icon" aria-label={a.supplier.hide} onClick={() => mut.hideProduct.mutate(p.id)}>
                            <EyeOff />
                          </Button>
                        ) : null}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      ) : (
        <Card>
          <EmptyState
            title={a.supplier.emptyInbox}
            description={a.supplier.emptyInboxLead}
            action={
              <MagneticButton onClick={() => setEditing({ f: EMPTY })}>
                <Plus /> {a.supplier.add}
              </MagneticButton>
            }
          />
        </Card>
      )}

      <Dialog.Root open={!!editing} onOpenChange={(o) => !o && setEditing(null)}>
        <Dialog.Portal>
          <Dialog.Overlay className="fixed inset-0 z-50 bg-black/50 backdrop-blur-sm" />
          <Dialog.Content className="glass-strong fixed left-1/2 top-1/2 z-50 max-h-[90dvh] w-[calc(100%-32px)] max-w-2xl -translate-x-1/2 -translate-y-1/2 overflow-y-auto rounded-2xl !bg-[var(--bg-elevated)] p-6">
            <Dialog.Title className="font-display text-h3 text-fg">{editing?.id ? a.supplier.edit : a.supplier.add}</Dialog.Title>
            {f ? (
              <form onSubmit={save} className="mt-5 grid gap-4 sm:grid-cols-2">
                <div className="sm:col-span-2">
                  <Label htmlFor="t">{a.supplier.titleF}</Label>
                  <Input id="t" required value={f.title} onChange={(e) => set({ title: e.target.value })} />
                </div>
                <div>
                  <Label htmlFor="c">{a.supplier.category}</Label>
                  <Input id="c" value={f.category} onChange={(e) => set({ category: e.target.value })} />
                </div>
                <div>
                  <Label htmlFor="k">{a.supplier.keywords}</Label>
                  <Input id="k" placeholder="un, мука, flour" value={f.keywords} onChange={(e) => set({ keywords: e.target.value })} />
                </div>
                <div>
                  <Label htmlFor="p">{a.supplier.listPrice}</Label>
                  <div className="flex gap-2">
                    <Input id="p" required inputMode="decimal" className="num" value={f.list_price} onChange={(e) => set({ list_price: e.target.value })} />
                    <Select label={a.supplier.currencyF} value={f.currency} onChange={(e) => set({ currency: e.target.value })} className="w-24 shrink-0">
                      {["UZS", "USD", "EUR", "CNY", "TRY", "RUB"].map((c) => (
                        <option key={c}>{c}</option>
                      ))}
                    </Select>
                  </div>
                </div>
                <div>
                  <Label htmlFor="fp">
                    <Lock className="mr-1 inline size-3" aria-hidden />
                    {a.supplier.floorPrice}
                  </Label>
                  <Input id="fp" inputMode="decimal" className="num" value={f.floor_price} onChange={(e) => set({ floor_price: e.target.value })} />
                </div>
                <div>
                  <Label htmlFor="moq">{a.supplier.moq}</Label>
                  <Input id="moq" inputMode="numeric" className="num" value={f.moq} onChange={(e) => set({ moq: e.target.value })} />
                </div>
                <div>
                  <Label htmlFor="ld">{a.supplier.leadDays}</Label>
                  <Input id="ld" inputMode="numeric" className="num" value={f.lead_days} onChange={(e) => set({ lead_days: e.target.value })} />
                </div>
                <div>
                  <Label htmlFor="inc">{a.supplier.incoterm}</Label>
                  <Select id="inc" label={a.supplier.incoterm} value={f.incoterm} onChange={(e) => set({ incoterm: e.target.value })} className="w-full">
                    {["EXW", "FCA", "FOB", "CFR", "CIF", "CPT", "CIP", "DAP", "DPU", "DDP"].map((c) => (
                      <option key={c}>{c}</option>
                    ))}
                  </Select>
                </div>
                <div>
                  <Label htmlFor="sf">{a.supplier.shipsFrom}</Label>
                  <Input id="sf" maxLength={2} value={f.ships_from} onChange={(e) => set({ ships_from: e.target.value.toUpperCase() })} />
                </div>
                <div className="sm:col-span-2">
                  <div className="mb-2 flex items-center justify-between">
                    <span className="text-caption font-medium text-muted">{a.supplier.tiers}</span>
                    <Button type="button" variant="ghost" size="sm" onClick={() => set({ tiers: [...f.tiers, { min_qty: "", price: "" }] })}>
                      <Plus /> {a.supplier.tiers}
                    </Button>
                  </div>
                  <div className="space-y-2">
                    {f.tiers.map((t, i) => (
                      <div key={i} className="grid grid-cols-[1fr_1fr_auto] items-center gap-2">
                        <Input
                          inputMode="numeric"
                          className="num"
                          placeholder={a.supplier.tierQty}
                          aria-label={a.supplier.tierQty}
                          value={t.min_qty}
                          onChange={(e) => set({ tiers: f.tiers.map((x, j) => (j === i ? { ...x, min_qty: e.target.value } : x)) })}
                        />
                        <Input
                          inputMode="decimal"
                          className="num"
                          placeholder={a.supplier.listPrice}
                          aria-label={a.supplier.listPrice}
                          value={t.price}
                          onChange={(e) => set({ tiers: f.tiers.map((x, j) => (j === i ? { ...x, price: e.target.value } : x)) })}
                        />
                        <Button type="button" variant="ghost" size="icon" aria-label="Remove" onClick={() => set({ tiers: f.tiers.filter((_, j) => j !== i) })}>
                          <Trash2 />
                        </Button>
                      </div>
                    ))}
                  </div>
                </div>
                <div className="flex justify-end gap-2 sm:col-span-2">
                  <Dialog.Close asChild>
                    <Button type="button" variant="ghost">
                      {a.common.cancel}
                    </Button>
                  </Dialog.Close>
                  <Button type="submit" variant="primary" loading={mut.saveProduct.isPending} disabled={!f.title || !(Number(f.list_price) > 0)}>
                    {a.common.save}
                  </Button>
                </div>
              </form>
            ) : null}
          </Dialog.Content>
        </Dialog.Portal>
      </Dialog.Root>
    </>
  );
}
