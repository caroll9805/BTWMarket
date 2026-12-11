"use client";

import * as React from "react";
import { BadgeCheck, ChevronDown, FileSignature, Hourglass, Mail, Trophy, Upload } from "lucide-react";
import { toast } from "sonner";
import { Card, CardBody } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge, Skeleton } from "@/components/ui/primitives";
import { Markdown } from "@/components/ui/markdown";
import { EmptyState } from "@/components/empty-state";
import { ErrorState, PageHeader } from "@/components/monitor/ui";
import { ReqStatus, money } from "@/components/buyer/bits";
import { useSellerContracts, useSellerSign } from "@/lib/api/ops";
import { fmtNum } from "@/lib/i18n";
import { useOpsT } from "@/lib/i18n/ops";
import { cn } from "@/lib/utils";

/** Won orders: the contract the buyer drafted, the buyer's contacts (unlocked by the order) and the supplier's signature upload. */
export default function SupplierOrders() {
  const { o, a, m } = useOpsT();
  const q = useSellerContracts();
  const sign = useSellerSign();
  const [open, setOpen] = React.useState<string | null>(null);
  const fileRef = React.useRef<HTMLInputElement>(null);
  const [target, setTarget] = React.useState<string | null>(null);

  if (q.isError) return <ErrorState onRetry={() => q.refetch()} />;
  return (
    <>
      <PageHeader title={a.nav.orders} lead={o.order.lead} />
      <input
        ref={fileRef}
        type="file"
        accept="application/pdf,image/png,image/jpeg"
        className="sr-only"
        onChange={(e) => {
          const f = e.target.files?.[0];
          if (f && target) sign.mutate({ cid: target, file: f }, { onSuccess: () => toast.success(o.order.uploaded), onError: (er) => toast.error(er.message) });
          e.target.value = "";
        }}
      />
      {q.isLoading ? (
        <Skeleton className="h-48 w-full rounded-[var(--radius-card)]" />
      ) : q.data?.length ? (
        <div className="space-y-3">
          {q.data.map((k) => (
            <Card key={k.contract_id}>
              <CardBody>
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <Trophy className="size-4 text-success" aria-hidden />
                      <span className="font-medium text-fg">{k.product}</span>
                      <ReqStatus status={k.order_status} />
                    </div>
                    <div className="num mt-1 text-caption text-faint">
                      {k.buyer} · {fmtNum(k.quantity)} {a.units[k.unit] ?? k.unit} × {money(k.unit_price, k.currency, m.common.som)}
                    </div>
                    {k.buyer_contacts?.email ? (
                      <a href={`mailto:${k.buyer_contacts.email}`} className="mt-2 inline-flex items-center gap-1.5 text-ui text-accent-ink hover:underline">
                        <Mail className="size-4" aria-hidden /> {k.buyer_contacts.email}
                      </a>
                    ) : null}
                  </div>
                  <div className="flex items-center gap-2">
                    {k.my_signature === "verified" ? (
                      <Badge tone="success">
                        <BadgeCheck /> {o.order.verified}
                      </Badge>
                    ) : k.my_signature ? (
                      <Badge tone="warning">
                        <Hourglass /> {o.order.uploaded}
                      </Badge>
                    ) : k.status === "buyer_approved" ? (
                      <Button
                        variant="primary"
                        size="sm"
                        loading={sign.isPending && target === k.contract_id}
                        onClick={() => {
                          setTarget(k.contract_id);
                          fileRef.current?.click();
                        }}
                      >
                        <Upload /> {o.order.supplierSig}
                      </Button>
                    ) : (
                      <Badge>
                        <FileSignature /> {k.status === "draft" ? a.status.draft : k.status}
                      </Badge>
                    )}
                  </div>
                </div>
                {k.content_md ? (
                  <>
                    <button type="button" onClick={() => setOpen(open === k.contract_id ? null : k.contract_id)} className="mt-3 inline-flex items-center gap-1 text-ui text-accent-ink hover:underline">
                      <ChevronDown className={cn("size-4 transition-transform", open === k.contract_id && "rotate-180")} /> {o.order.contract} v{k.version}
                    </button>
                    {open === k.contract_id ? (
                      <div className="mt-3 max-h-[480px] overflow-y-auto rounded-2xl border border-hairline bg-sunken p-5">
                        <Markdown source={k.content_md} />
                        <p className="num mt-4 font-mono text-caption text-faint">SHA-256 {k.sha256}</p>
                      </div>
                    ) : null}
                  </>
                ) : null}
              </CardBody>
            </Card>
          ))}
        </div>
      ) : (
        <Card>
          <EmptyState title={a.orders.empty} description={a.supplier.emptyInboxLead} />
        </Card>
      )}
    </>
  );
}
