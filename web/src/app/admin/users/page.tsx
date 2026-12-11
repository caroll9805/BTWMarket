"use client";

import * as React from "react";
import { toast } from "sonner";
import { Card } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/primitives";
import { ErrorState, PageHeader, SearchInput, Select } from "@/components/monitor/ui";
import { useAdminMutations, useAdminUsers } from "@/lib/api/ops";
import { useMe } from "@/lib/api/hooks";
import { useOpsT } from "@/lib/i18n/ops";

const ROLES = ["regulator", "super_admin", "finance_admin", "supplier_verification_admin", "procurement_ops_admin", "logistics_admin", "support_admin"];

/** Platform roles. Only super admins may change them; the API enforces it again. */
export default function AdminUsers() {
  const { o } = useOpsT();
  const me = useMe();
  const users = useAdminUsers(!!me.data);
  const mut = useAdminMutations();
  const [q, setQ] = React.useState("");
  const canEdit = me.data?.platform_role === "super_admin";
  const rows = (users.data ?? []).filter((u) => !q || u.email.toLowerCase().includes(q.toLowerCase()) || u.full_name.toLowerCase().includes(q.toLowerCase()));

  if (users.isError) return <ErrorState onRetry={() => users.refetch()} />;
  return (
    <>
      <PageHeader title={o.admin.users} actions={<div className="w-64"><SearchInput value={q} onChange={setQ} placeholder="Email…" /></div>} />
      {users.isLoading ? (
        <Skeleton className="h-64 w-full rounded-[var(--radius-card)]" />
      ) : (
        <Card>
          <div className="overflow-x-auto">
            <table className="w-full min-w-[560px] text-ui">
              <thead>
                <tr className="text-left text-caption text-faint">
                  <th className="px-5 py-3 font-medium">Email</th>
                  <th className="px-3 py-3 font-medium">{o.admin.role}</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((u) => (
                  <tr key={u.id} className="border-t border-hairline">
                    <td className="px-5 py-2.5">
                      <div className="text-fg">{u.email}</div>
                      <div className="text-caption text-faint">{u.full_name}</div>
                    </td>
                    <td className="px-3 py-2.5">
                      <Select
                        label={o.admin.role}
                        value={u.platform_role ?? ""}
                        disabled={!canEdit || u.id === me.data?.id}
                        onChange={(e) =>
                          mut.role.mutate({ uid: u.id, role: e.target.value || null }, { onSuccess: () => toast.success(o.admin.roleSaved), onError: (er) => toast.error(er.message) })
                        }
                        className="w-60"
                      >
                        <option value="">{o.admin.noRole}</option>
                        {ROLES.map((r) => (
                          <option key={r} value={r}>
                            {o.admin.roles[r] ?? r}
                          </option>
                        ))}
                      </Select>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}
    </>
  );
}
