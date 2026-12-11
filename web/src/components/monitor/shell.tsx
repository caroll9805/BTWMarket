"use client";

import * as React from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { motion } from "framer-motion";
import { useQueryClient } from "@tanstack/react-query";
import { FileDown, FolderSearch, Gauge, LogOut, Map as MapIcon, Palette, Server, Shapes, ShieldOff } from "lucide-react";
import { Logo } from "@/components/brand/logo";
import { ThemeToggle } from "@/components/theme-toggle";
import { LangSwitch } from "@/components/site/lang-switch";
import { CommandPalette } from "@/components/monitor/command";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/primitives";
import { EmptyState } from "@/components/empty-state";
import { ApiError, auth } from "@/lib/api/client";
import { ADMIN_ROLES, MONITOR_ROLES, useMe, useOverview } from "@/lib/api/hooks";
import { useI18n } from "@/lib/i18n";
import { cn } from "@/lib/utils";

export function MonitorShell({ children }: { children: React.ReactNode }) {
  const { m } = useI18n();
  const router = useRouter();
  const pathname = usePathname();
  const qc = useQueryClient();
  const [hasToken, setHasToken] = React.useState<boolean | null>(null);
  React.useEffect(() => setHasToken(!!auth.token), []);
  const me = useMe(hasToken === true);
  const allowed = !!me.data && MONITOR_ROLES.has(me.data.platform_role ?? "");
  const overview = useOverview(allowed);
  const isAdmin = ADMIN_ROLES.has(me.data?.platform_role ?? "");

  React.useEffect(() => {
    const unauth = hasToken === false || (me.error instanceof ApiError && me.error.status === 401);
    if (unauth) router.replace(`/login?next=${encodeURIComponent(pathname)}`);
  }, [hasToken, me.error, pathname, router]);

  const nav = [
    { href: "/monitor", label: m.nav.overview, icon: Gauge, exact: true },
    { href: "/monitor/cases", label: m.nav.cases, icon: FolderSearch, badge: overview.data?.counts.open },
    { href: "/monitor/regions", label: m.nav.regions, icon: MapIcon },
    { href: "/monitor/reports", label: m.nav.reports, icon: FileDown },
    { href: "/monitor/matching", label: m.nav.matching, icon: Shapes },
    ...(isAdmin ? [{ href: "/monitor/sources", label: m.nav.sources, icon: Server }] : []),
  ];
  const active = (href: string, exact?: boolean) => (exact ? pathname === href : pathname.startsWith(href));

  function signOut() {
    auth.clear();
    qc.clear();
    router.replace("/login");
  }

  if (hasToken === null || (hasToken && me.isLoading)) return <ShellSkeleton />;
  if (me.data && !allowed) {
    return (
      <div className="grid min-h-dvh place-items-center px-4">
        <EmptyState
          title={m.auth.noAccess}
          description={me.data.email}
          action={
            <Button onClick={signOut}>
              <ShieldOff /> {m.common.signOut}
            </Button>
          }
        />
      </div>
    );
  }
  if (!allowed) return <ShellSkeleton />;

  return (
    <div className="min-h-dvh lg:grid lg:grid-cols-[248px_1fr]">
      {/* sidebar (desktop) */}
      <aside className="sticky top-0 hidden h-dvh flex-col border-r border-hairline px-3 py-4 lg:flex">
        <Link href="/" className="px-2" aria-label="BTWMarket">
          <Logo />
        </Link>
        <div className="mt-2 px-2 text-caption text-faint">Monitor</div>
        <nav className="mt-6 flex flex-col gap-0.5" aria-label="Monitor">
          {nav.map((n) => (
            <Link
              key={n.href}
              href={n.href}
              aria-current={active(n.href, n.exact) ? "page" : undefined}
              className={cn(
                "group relative flex items-center gap-3 rounded-xl px-3 py-2 text-ui transition-colors",
                active(n.href, n.exact) ? "text-fg" : "text-muted hover:bg-sunken hover:text-fg",
              )}
            >
              {active(n.href, n.exact) ? (
                <motion.span layoutId="nav-active" className="absolute inset-0 rounded-xl bg-surface-2 ring-1 ring-inset ring-[var(--hairline)]" transition={{ type: "spring", stiffness: 400, damping: 32 }} />
              ) : null}
              <n.icon className={cn("relative size-4", active(n.href, n.exact) && "text-accent-ink")} aria-hidden />
              <span className="relative">{n.label}</span>
              {n.badge ? <span className="num relative ml-auto rounded-full bg-critical-soft px-1.5 text-caption font-medium text-critical">{n.badge}</span> : null}
            </Link>
          ))}
        </nav>
        <div className="mt-auto space-y-3">
          <Link href="/styleguide" className="flex items-center gap-3 rounded-xl px-3 py-2 text-ui text-faint hover:text-fg">
            <Palette className="size-4" aria-hidden /> {m.nav.styleguide}
          </Link>
          <div className="glass flex items-center gap-3 rounded-2xl p-2.5">
            <span className="grid size-8 shrink-0 place-items-center rounded-full bg-accent-soft font-display text-caption text-accent-ink">
              {(me.data?.full_name || me.data?.email || "?").slice(0, 1).toUpperCase()}
            </span>
            <div className="min-w-0 flex-1">
              <div className="truncate text-ui text-fg">{me.data?.full_name || "—"}</div>
              <div className="truncate text-caption text-faint">{me.data?.email}</div>
            </div>
            <Button variant="ghost" size="icon" className="size-8" aria-label={m.common.signOut} onClick={signOut}>
              <LogOut />
            </Button>
          </div>
        </div>
      </aside>

      <div className="min-w-0 pb-20 lg:pb-0">
        {/* top bar */}
        <header className="sticky top-0 z-30 border-b border-hairline backdrop-blur-xl [background:color-mix(in_oklab,var(--bg)_75%,transparent)]">
          <div className="mx-auto flex h-14 max-w-[1400px] items-center gap-3 px-4 sm:px-6">
            <Link href="/monitor" className="lg:hidden" aria-label="BTWMarket Monitor">
              <Logo />
            </Link>
            <CommandPalette />
            <div className="ml-auto flex items-center gap-2">
              <LangSwitch className="hidden sm:block" />
              <ThemeToggle />
              <Button variant="ghost" size="icon" className="lg:hidden" aria-label={m.common.signOut} onClick={signOut}>
                <LogOut />
              </Button>
            </div>
          </div>
        </header>
        <motion.main
            key={pathname}
            initial={{ opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.22, ease: [0.16, 1, 0.3, 1] }}
            className="mx-auto max-w-[1400px] px-4 py-6 sm:px-6 sm:py-8"
          >
            {children}
          </motion.main>
      </div>

      {/* bottom tab bar (mobile) */}
      <nav className="glass-strong fixed inset-x-3 bottom-3 z-40 flex justify-around rounded-2xl !bg-[color-mix(in_oklab,var(--bg-elevated)_88%,transparent)] px-1 py-1.5 lg:hidden" aria-label="Monitor">
        {nav.slice(0, 5).map((n) => (
          <Link
            key={n.href}
            href={n.href}
            aria-current={active(n.href, n.exact) ? "page" : undefined}
            className={cn("relative flex min-w-14 flex-col items-center gap-0.5 rounded-xl px-2 py-1 text-[10.5px]", active(n.href, n.exact) ? "text-accent-ink" : "text-faint")}
          >
            <n.icon className="size-5" aria-hidden />
            {n.label}
            {n.badge ? <span className="absolute right-2 top-0 size-2 rounded-full bg-critical" /> : null}
          </Link>
        ))}
      </nav>
    </div>
  );
}

function ShellSkeleton() {
  return (
    <div className="min-h-dvh lg:grid lg:grid-cols-[248px_1fr]" aria-busy>
      <div className="hidden border-r border-hairline p-4 lg:block">
        <Skeleton className="h-8 w-36" />
        <div className="mt-8 space-y-2">
          {Array.from({ length: 5 }).map((_, i) => (
            <Skeleton key={i} className="h-9 w-full" />
          ))}
        </div>
      </div>
      <div className="p-6">
        <Skeleton className="h-8 w-64" />
        <div className="mt-6 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          {Array.from({ length: 4 }).map((_, i) => (
            <Skeleton key={i} className="h-28 w-full rounded-[var(--radius-card)]" />
          ))}
        </div>
        <Skeleton className="mt-4 h-80 w-full rounded-[var(--radius-card)]" />
      </div>
    </div>
  );
}
