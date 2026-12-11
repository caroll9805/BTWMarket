"use client";

import * as React from "react";
import Link from "next/link";
import { AnimatePresence, motion, useScroll, useTransform } from "framer-motion";
import { Menu, X } from "lucide-react";
import { Logo } from "@/components/brand/logo";
import { ThemeToggle } from "@/components/theme-toggle";
import { LangSwitch } from "@/components/site/lang-switch";
import { Button } from "@/components/ui/button";
import { useI18n } from "@/lib/i18n";

export const PROCUREMENT_URL = process.env.NEXT_PUBLIC_PROCUREMENT_URL ?? "http://localhost:8081";

export function SiteHeader() {
  const { m } = useI18n();
  const { scrollY } = useScroll();
  const border = useTransform(scrollY, [0, 40], ["rgb(0 0 0 / 0)", "var(--hairline)"]);
  const [open, setOpen] = React.useState(false);
  const links = [
    { href: "/#how", label: m.nav.how },
    { href: "/#monitor", label: m.nav.monitor },
    { href: "/#pricing", label: m.nav.pricing },
  ];

  return (
    <motion.header
      style={{ borderBottomColor: border }}
      className="sticky top-0 z-40 border-b backdrop-blur-xl [background:color-mix(in_oklab,var(--bg)_72%,transparent)]"
    >
      <div className="mx-auto flex h-16 max-w-7xl items-center gap-4 px-4 sm:px-6">
        <Link href="/" aria-label="BTWMarket">
          <Logo />
        </Link>
        <nav className="ml-6 hidden items-center gap-1 md:flex" aria-label="Main">
          {links.map((l) => (
            <a key={l.href} href={l.href} className="rounded-lg px-3 py-1.5 text-ui text-muted transition-colors hover:bg-sunken hover:text-fg">
              {l.label}
            </a>
          ))}
        </nav>
        <div className="ml-auto flex items-center gap-2">
          <LangSwitch className="hidden sm:block" />
          <ThemeToggle />
          <Button asChild variant="ghost" className="hidden sm:inline-flex">
            <Link href="/login">{m.common.signIn}</Link>
          </Button>
          <Button asChild variant="secondary" className="hidden md:inline-flex">
            <Link href="/register?role=seller">{m.landing.suppliers}</Link>
          </Button>
          <Button
            variant="ghost"
            size="icon"
            className="md:hidden"
            aria-label="Menu"
            aria-expanded={open}
            onClick={() => setOpen((o) => !o)}
          >
            {open ? <X /> : <Menu />}
          </Button>
        </div>
      </div>
      <AnimatePresence>
        {open ? (
          <motion.nav
            initial={{ height: 0, opacity: 0 }}
            animate={{ height: "auto", opacity: 1 }}
            exit={{ height: 0, opacity: 0 }}
            className="overflow-hidden border-t border-hairline md:hidden"
            aria-label="Mobile"
          >
            <div className="flex flex-col gap-1 px-4 py-3">
              {links.map((l) => (
                <a key={l.href} href={l.href} onClick={() => setOpen(false)} className="rounded-lg px-3 py-2.5 text-body text-fg hover:bg-sunken">
                  {l.label}
                </a>
              ))}
              <Link href="/login" className="rounded-lg px-3 py-2.5 text-body text-fg hover:bg-sunken">
                {m.common.signIn}
              </Link>
              <LangSwitch className="mt-2 sm:hidden" />
            </div>
          </motion.nav>
        ) : null}
      </AnimatePresence>
    </motion.header>
  );
}
