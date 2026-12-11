"use client";

import * as React from "react";
import Link from "next/link";
import { CreditCard, Handshake, History, LayoutDashboard, ListChecks, Plus, Settings, Sparkles } from "lucide-react";
import { WorkspaceShell } from "@/components/workspace/shell";
import { Button } from "@/components/ui/button";
import { useDashboard } from "@/lib/api/procurement";
import { useOpsT } from "@/lib/i18n/ops";
import { useAgentT } from "@/lib/i18n/agent";

function BuyerFrame({ children }: { children: React.ReactNode }) {
  const { a, o } = useOpsT();
  const { g } = useAgentT();
  const dash = useDashboard();
  const pending = dash.data ? dash.data.awaiting_selection + dash.data.open_questions + dash.data.drafts_to_approve : 0;
  return (
    <WorkspaceShell
      section={a.roles.buyer}
      allow={(me) => !!me.organization && me.organization.kind !== "seller"}
      nav={[
        { href: "/app", label: g.live.homeEyebrow, icon: Sparkles, exact: true, primary: true },
        { href: "/app/deals", label: g.live.deals, icon: Handshake },
        { href: "/app/overview", label: a.nav.dashboard, icon: LayoutDashboard },
        { href: "/app/requests", label: a.nav.requests, icon: ListChecks, badge: pending || undefined },
        { href: "/app/orders", label: a.nav.orders, icon: History },
        { href: "/app/settings", label: a.nav.settings, icon: Settings },
        { href: "/app/billing", label: o.billing.title, icon: CreditCard },
      ]}
      topAction={
        <Button variant="primary" size="sm" asChild className="hidden sm:inline-flex">
          <Link href="/app">
            <Plus /> {g.live.newDeal}
          </Link>
        </Button>
      }
    >
      {children}
    </WorkspaceShell>
  );
}

export default function BuyerLayout({ children }: { children: React.ReactNode }) {
  return <BuyerFrame>{children}</BuyerFrame>;
}
