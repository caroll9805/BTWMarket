"use client";

import * as React from "react";
import { CreditCard, Handshake, Inbox, Package, Settings } from "lucide-react";
import { WorkspaceShell } from "@/components/workspace/shell";
import { useOpsT } from "@/lib/i18n/ops";

export default function SupplierLayout({ children }: { children: React.ReactNode }) {
  const { a, o } = useOpsT();
  return (
    <WorkspaceShell
      section={a.supplier.title}
      allow={(me) => me.organization?.kind === "seller"}
      nav={[
        { href: "/supplier", label: a.nav.inbox, icon: Inbox, exact: true },
        { href: "/supplier/orders", label: a.nav.orders, icon: Handshake },
        { href: "/supplier/products", label: a.nav.products, icon: Package },
        { href: "/supplier/billing", label: o.billing.title, icon: CreditCard },
        { href: "/supplier/settings", label: a.nav.settings, icon: Settings },
      ]}
    >
      {children}
    </WorkspaceShell>
  );
}
