"use client";

import * as React from "react";
import { Banknote, CreditCard, FileSignature, Truck } from "lucide-react";
import { toast } from "sonner";
import { Card, CardBody, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge, Input, Skeleton } from "@/components/ui/primitives";
import { PageHeader, Select } from "@/components/monitor/ui";
import { useMe } from "@/lib/api/hooks";
import { useAdminMutations, useAdminPayments, useAdminShipments, usePendingSignatures, usePendingSubscriptions } from "@/lib/api/ops";
import { fmtNum } from "@/lib/i18n";
import { useOpsT } from "@/lib/i18n/ops";

const PERMS: Record<string, string[]> = {
  signatures: ["super_admin", "procurement_ops_admin"],
  payments: ["super_admin", "finance_admin"],
  shipments: ["super_admin", "logistics_admin"],
};
const SHIP_NEXT: Record<string, string[]> = {
  created: ["pickup_confirmed"],
  pickup_confirmed: ["export_departed", "in_transit"],
  export_departed: ["in_transit"],
  in_transit: ["customs_processing", "arrived", "in_transit"],
  customs_processing: ["arrived"],
  arrived: ["out_for_delivery", "delivered"],
  out_for_delivery: ["delivered"],
  exception: ["in_transit", "arrived", "delivered"],
};

function Empty() {
  const { o } = useOpsT();
  return <p className="rounded-xl bg-sunken px-3 py-3 text-ui text-faint">{o.admin.empty}</p>;
}

/** The human gates that move orders and plans forward: signature verification, payment and subscription confirmation, shipment updates. */
export default function AdminQueues() {
  const { o } = useOpsT();
  const me = useMe();
  const role = me.data?.platform_role ?? "";
  const can = (k: keyof typeof PERMS) => PERMS[k].includes(role);
  const sigs = usePendingSignatures(can("signatures"));
  const pays = useAdminPayments(can("payments"));
  const subs = usePendingSubscriptions(can("payments"));
  const ships = useAdminShipments(can("shipments"));
  const mut = useAdminMutations();
  const [payForm, setPayForm] = React.useState<Record<string, { ref: string; amount: string }>>({});
  const [ship, setShip] = React.useState<Record<string, { status: string; location: string; carrier: string; tracking: string }>>({});
  const err = (e: Error) => toast.error(e.message);
  const openPays = (pays.data ?? []).filter((p) => p.status !== "confirmed" && p.status !== "failed");
  const openShips = (ships.data ?? []).filter((s) => s.status !== "delivered");

  return (
    <>
      <PageHeader title={o.admin.queues} />
      <div className="grid items-start gap-4 xl:grid-cols-2">
        {can("signatures") ? (
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <FileSignature className="size-4 text-accent-ink" aria-hidden /> {o.admin.signatures}
              </CardTitle>
              <Badge>{sigs.data?.length ?? 0}</Badge>
            </CardHeader>
            <CardBody className="space-y-2">
              {sigs.isLoading ? <Skeleton className="h-20 w-full" /> : sigs.data?.length ? sigs.data.map((x) => (
                <div key={x.contract_id} className="flex flex-wrap items-center gap-3 rounded-xl border border-hairline px-3 py-2.5">
                  <div className="min-w-0 flex-1">
                    <div className="truncate text-ui text-fg">{x.product}</div>
                    <div className="text-caption text-faint">{x.organization} · {x.parties_uploaded.join(" + ") || "—"}</div>
                  </div>
                  <Button size="sm" variant="primary" disabled={x.parties_uploaded.length < 2} loading={mut.verify.isPending && mut.verify.variables === x.contract_id} onClick={() => mut.verify.mutate(x.contract_id, { onError: err })}>
                    {o.admin.verify}
                  </Button>
                </div>
              )) : <Empty />}
            </CardBody>
          </Card>
        ) : null}

        {can("payments") ? (
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <Banknote className="size-4 text-accent-ink" aria-hidden /> {o.admin.payments}
              </CardTitle>
              <Badge>{openPays.length}</Badge>
            </CardHeader>
            <CardBody className="space-y-2">
              {pays.isLoading ? <Skeleton className="h-20 w-full" /> : openPays.length ? openPays.map((p) => {
                const f = payForm[p.id] ?? { ref: "", amount: String(Number(p.amount)) };
                return (
                  <div key={p.id} className="rounded-xl border border-hairline px-3 py-2.5">
                    <div className="flex items-center justify-between gap-2 text-ui">
                      <span className="num font-medium text-fg">{fmtNum(Number(p.amount), 2)} {p.currency}</span>
                      <Badge tone={p.status === "proof_uploaded" ? "warning" : "neutral"}>{p.status.replace(/_/g, " ")}</Badge>
                    </div>
                    <div className="mt-2 grid grid-cols-[1fr_1fr_auto] gap-2">
                      <Input aria-label={o.admin.bankRef} placeholder={o.admin.bankRef} value={f.ref} onChange={(e) => setPayForm({ ...payForm, [p.id]: { ...f, ref: e.target.value } })} />
                      <Input aria-label={o.admin.amount} className="num" value={f.amount} onChange={(e) => setPayForm({ ...payForm, [p.id]: { ...f, amount: e.target.value } })} />
                      <Button size="md" variant="primary" disabled={f.ref.length < 3} onClick={() => mut.confirmPayment.mutate({ pid: p.id, bank_reference: f.ref, amount_received: f.amount }, { onError: err })}>
                        {o.admin.confirm}
                      </Button>
                    </div>
                  </div>
                );
              }) : <Empty />}
            </CardBody>
          </Card>
        ) : null}

        {can("payments") ? (
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <CreditCard className="size-4 text-accent-ink" aria-hidden /> {o.admin.subscriptions}
              </CardTitle>
              <Badge>{subs.data?.length ?? 0}</Badge>
            </CardHeader>
            <CardBody className="space-y-2">
              {subs.isLoading ? <Skeleton className="h-20 w-full" /> : subs.data?.length ? subs.data.map((x) => (
                <div key={x.id} className="flex flex-wrap items-center gap-3 rounded-xl border border-hairline px-3 py-2.5">
                  <div className="min-w-0 flex-1">
                    <div className="truncate text-ui text-fg">{x.organization} → {x.plan_code}</div>
                    <div className="num text-caption text-faint">{x.reference} · {x.amount} {x.currency} · {x.period}</div>
                  </div>
                  <Button size="sm" variant="primary" onClick={() => mut.confirmSub.mutate(x.id, { onError: err })}>
                    {o.admin.confirm}
                  </Button>
                </div>
              )) : <Empty />}
            </CardBody>
          </Card>
        ) : null}

        {can("shipments") ? (
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <Truck className="size-4 text-accent-ink" aria-hidden /> {o.admin.shipments}
              </CardTitle>
              <Badge>{openShips.length}</Badge>
            </CardHeader>
            <CardBody className="space-y-2">
              {ships.isLoading ? <Skeleton className="h-20 w-full" /> : openShips.length ? openShips.map((x) => {
                const next = SHIP_NEXT[x.status] ?? [];
                const f = ship[x.id] ?? { status: next[0] ?? "", location: "", carrier: x.carrier ?? "", tracking: x.tracking ?? "" };
                return (
                  <div key={x.id} className="rounded-xl border border-hairline px-3 py-2.5">
                    <div className="flex items-center justify-between text-ui">
                      <span className="font-mono text-caption text-faint">{x.request_id.slice(0, 8)}</span>
                      <Badge>{x.status.replace(/_/g, " ")}</Badge>
                    </div>
                    <div className="mt-2 grid grid-cols-2 gap-2 sm:grid-cols-[1fr_1fr_1fr_auto]">
                      <Select label={o.admin.event} value={f.status} onChange={(e) => setShip({ ...ship, [x.id]: { ...f, status: e.target.value } })} className="w-full">
                        {next.map((s) => (
                          <option key={s} value={s}>{s.replace(/_/g, " ")}</option>
                        ))}
                      </Select>
                      <Input aria-label={o.admin.location} placeholder={o.admin.location} value={f.location} onChange={(e) => setShip({ ...ship, [x.id]: { ...f, location: e.target.value } })} />
                      <Input aria-label={o.admin.trackingNo} placeholder={o.admin.trackingNo} value={f.tracking} onChange={(e) => setShip({ ...ship, [x.id]: { ...f, tracking: e.target.value } })} />
                      <Button
                        variant="primary"
                        disabled={!f.status}
                        onClick={() => mut.shipmentEvent.mutate({ sid: x.id, status: f.status, location: f.location || undefined, tracking_number: f.tracking || undefined, carrier: f.carrier || undefined }, { onSuccess: () => setShip((cur) => Object.fromEntries(Object.entries(cur).filter(([k]) => k !== x.id))), onError: err })}
                      >
                        {o.admin.post}
                      </Button>
                    </div>
                  </div>
                );
              }) : <Empty />}
            </CardBody>
          </Card>
        ) : null}
      </div>
    </>
  );
}
