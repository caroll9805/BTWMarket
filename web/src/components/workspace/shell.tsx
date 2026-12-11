"use client";

import * as React from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { motion } from "framer-motion";
import { useQueryClient } from "@tanstack/react-query";
import { LogOut, ShieldOff } from "lucide-react";
import { Logo } from "@/components/brand/logo";
import { ThemeToggle } from "@/components/theme-toggle";
import { LangSwitch } from "@/components/site/lang-switch";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/primitives";
import { EmptyState } from "@/components/empty-state";
import { ApiError, auth } from "@/lib/api/client";
import { useMe, type Me } from "@/lib/api/hooks";
import { cn } from "@/lib/utils";

export type NavItem = { href: string; label: string; icon: React.ElementType; exact?: boolean; badge?: number; primary?: boolean };

/** Where a signed-in user belongs. */
export function homeFor(me: Me | undefined | null): string {
  if (!me) return "/login";
  if (me.platform_role === "regulator") return "/monitor";
  if (me.platform_role) return "/admin"; // super_admin, finance_admin, logistics_admin, …
  if (me.organization?.kind === "seller") return "/supplier";
  return "/app";
}

/**
 * Authenticated workspace frame: sidebar on desktop, floating tab bar on mobile, page transitions.
 * `allow(me)` decides access; everything is re-checked server-side by the API.
 */
export function WorkspaceShell({
  section,
  nav,
  allow,
  topAction,
  children,
}: {
  section: string;
  nav: NavItem[];
  allow: (me: Me) => boolean;
  topAction?: React.ReactNode;
  children: React.ReactNode;
}) {
  const router = useRouter();
  const pathname = usePathname();
  const qc = useQueryClient();
  const [hasToken, setHasToken] = React.useState<boolean | null>(null);
  React.useEffect(() => setHasToken(!!auth.token), []);
  const me = useMe(hasToken === true);
  const ok = !!me.data && allow(me.data);

  React.useEffect(() => {
    const unauth = hasToken === false || (me.error instanceof ApiError && me.error.status === 401);
    if (unauth) router.replace(`/login?next=${encodeURIComponent(pathname)}`);
  }, [hasToken, me.error, pathname, router]);

  // The most specific matching item wins, so "/app/requests/new" doesn't also light up "/app/requests".
  const matches = (n: NavItem) => (n.exact ? pathname === n.href : pathname === n.href || pathname.startsWith(n.href + "/"));
  const activeHref = nav.filter(matches).sort((x, y) => y.href.length - x.href.length)[0]?.href;
  const active = (n: NavItem) => n.href === activeHref;
  function signOut() {
    auth.clear();
    qc.clear();
    router.replace("/login");
  }

  if (hasToken === null || (hasToken && me.isLoading)) return <ShellSkeleton />;
  if (me.isError && !(me.error instanceof ApiError && me.error.status === 401)) {
    // API unreachable (e.g. backend restarting): say so instead of an endless skeleton
    return (
      <div className="grid min-h-dvh place-items-center px-4">
        <EmptyState
          title="BTWMarket"
          description="API is not reachable. Check that the backend is running."
          action={
            <Button variant="primary" onClick={() => me.refetch()}>
              Retry
            </Button>
          }
        />
      </div>
    );
  }
  if (me.data && !ok) {
    return (
      <div className="grid min-h-dvh place-items-center px-4">
        <EmptyState
          title={me.data.email}
          description={section}
          action={
            <div className="flex gap-2">
              <Button variant="primary" asChild>
                <Link href={homeFor(me.data)}>{homeFor(me.data)}</Link>
              </Button>
              <Button onClick={signOut}>
                <ShieldOff /> Sign out
              </Button>
            </div>
          }
        />
      </div>
    );
  }
  if (!ok) return <ShellSkeleton />;

  const org = me.data?.organization?.name;

  return (
    <div className="min-h-dvh lg:grid lg:grid-cols-[248px_1fr]">
      <aside className="sticky top-0 hidden h-dvh flex-col border-r border-hairline px-3 py-4 lg:flex">
        <Link href="/" className="px-2" aria-label="BTWMarket">
          <Logo />
        </Link>
        <div className="mt-2 truncate px-2 text-caption text-faint">{section}</div>
        <nav className="mt-6 flex flex-col gap-0.5" aria-label={section}>
          {nav.map((n) => (
            <Link
              key={n.href}
              href={n.href}
              aria-current={active(n) ? "page" : undefined}
              className={cn(
                "group relative flex items-center gap-3 rounded-xl px-3 py-2 text-ui transition-colors",
                active(n) ? "text-fg" : "text-muted hover:bg-sunken hover:text-fg",
              )}
            >
              {active(n) ? (
                <motion.span layoutId="ws-nav-active" className="absolute inset-0 rounded-xl bg-surface-2 ring-1 ring-inset ring-[var(--hairline)]" transition={{ type: "spring", stiffness: 400, damping: 32 }} />
              ) : null}
              <n.icon className={cn("relative size-4", active(n) && "text-accent-ink")} aria-hidden />
              <span className="relative">{n.label}</span>
              {n.badge ? <span className="num relative ml-auto rounded-full bg-accent-soft px-1.5 text-caption font-medium text-accent-ink">{n.badge}</span> : null}
            </Link>
          ))}
        </nav>
        <div className="mt-auto">
          <div className="glass flex items-center gap-3 rounded-2xl p-2.5">
            <span className="grid size-8 shrink-0 place-items-center rounded-full bg-accent-soft font-display text-caption text-accent-ink">
              {(org || me.data?.full_name || me.data?.email || "?").slice(0, 1).toUpperCase()}
            </span>
            <div className="min-w-0 flex-1">
              <div className="truncate text-ui text-fg">{org || me.data?.full_name || "—"}</div>
              <div className="truncate text-caption text-faint">{me.data?.email}</div>
            </div>
            <Button variant="ghost" size="icon" className="size-8" aria-label="Sign out" onClick={signOut}>
              <LogOut />
            </Button>
          </div>
        </div>
      </aside>

      <div className="min-w-0 pb-24 lg:pb-0">
        <header className="sticky top-0 z-30 border-b border-hairline backdrop-blur-xl [background:color-mix(in_oklab,var(--bg)_75%,transparent)]">
          <div className="mx-auto flex h-14 max-w-[1320px] items-center gap-3 px-4 sm:px-6">
            <Link href="/" className="lg:hidden" aria-label="BTWMarket">
              <Logo />
            </Link>
            <div className="ml-auto flex items-center gap-2">
              {topAction}
              <LangSwitch className="hidden sm:block" />
              <ThemeToggle />
              <Button variant="ghost" size="icon" className="lg:hidden" aria-label="Sign out" onClick={signOut}>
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
            className="mx-auto max-w-[1320px] px-4 py-6 sm:px-6 sm:py-8"
          >
            {children}
          </motion.main>
      </div>

      <nav
        className="glass-strong fixed inset-x-3 bottom-3 z-40 flex justify-around rounded-2xl !bg-[color-mix(in_oklab,var(--bg-elevated)_88%,transparent)] px-1 py-1.5 lg:hidden"
        aria-label={section}
      >
        {nav.slice(0, 5).map((n) => (
          <Link
            key={n.href}
            href={n.href}
            aria-current={active(n) ? "page" : undefined}
            className={cn(
              "relative flex min-w-14 flex-col items-center gap-0.5 rounded-xl px-2 py-1 text-[10.5px]",
              n.primary ? "text-accent-ink" : active(n) ? "text-accent-ink" : "text-faint",
            )}
          >
            {n.primary ? (
              <span className="grid size-9 place-items-center rounded-full bg-accent text-accent-fg shadow-[0_6px_20px_-6px_rgb(34_211_238/0.7)]">
                <n.icon className="size-5" aria-hidden />
              </span>
            ) : (
              <n.icon className="size-5" aria-hidden />
            )}
            {n.primary ? <span className="sr-only">{n.label}</span> : n.label}
            {n.badge ? <span className="absolute right-2 top-0 size-2 rounded-full bg-accent" /> : null}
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
      </div>
    </div>
  );
}
