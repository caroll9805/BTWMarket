"use client";

import * as React from "react";
import { Gauge, ListTodo, Radar, Users } from "lucide-react";
import { WorkspaceShell } from "@/components/workspace/shell";
import { ADMIN_ROLE_SET } from "@/lib/api/ops";
import { useOpsT } from "@/lib/i18n/ops";

export default function AdminLayout({ children }: { children: React.ReactNode }) {
  const { o, m } = useOpsT();
  return (
    <WorkspaceShell
      section={o.admin.title}
      allow={(me) => ADMIN_ROLE_SET.has(me.platform_role ?? "")}
      nav={[
        { href: "/admin", label: o.admin.overview, icon: Gauge, exact: true },
        { href: "/admin/queues", label: o.admin.queues, icon: ListTodo },
        { href: "/admin/users", label: o.admin.users, icon: Users },
        { href: "/monitor", label: m.nav.monitor, icon: Radar },
      ]}
    >
      {children}
    </WorkspaceShell>
  );
}
