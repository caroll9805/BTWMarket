"use client";

import * as React from "react";
import { motion, useScroll, useTransform } from "framer-motion";
import { Logo } from "@/components/brand/logo";
import { ThemeToggle } from "@/components/theme-toggle";
import { CommandPalette, type PaletteSection } from "@/components/command-palette";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/primitives";

export const SECTIONS: PaletteSection[] = [
  { id: "structure", label: "Tuzilma" },
  { id: "color", label: "Ranglar" },
  { id: "type", label: "Tipografiya" },
  { id: "surfaces", label: "Sirtlar" },
  { id: "components", label: "Komponentlar" },
  { id: "data", label: "Maʼlumotlar" },
  { id: "feedback", label: "Xabarlar" },
  { id: "motion", label: "Harakat" },
];

export function StyleHeader() {
  const { scrollY } = useScroll();
  const border = useTransform(scrollY, [0, 40], ["rgb(0 0 0 / 0)", "var(--hairline)"]);
  // TODO(phase-1): wire to next-intl (uz default, ru, en). Visual only for now.
  const [lang, setLang] = React.useState("uz");

  return (
    <motion.header
      style={{ borderBottomColor: border }}
      className="sticky top-0 z-40 border-b backdrop-blur-xl [background:color-mix(in_oklab,var(--bg)_72%,transparent)]"
    >
      <div className="mx-auto flex h-16 max-w-7xl items-center gap-4 px-4 sm:px-6 2xl:max-w-screen-2xl">
        <a href="#top" aria-label="BTWMarket home">
          <Logo />
        </a>
        <span className="hidden whitespace-nowrap rounded-full border border-hairline px-2 py-0.5 text-caption text-faint sm:inline">
          Design system v1
        </span>
        <nav className="ml-2 hidden min-w-0 items-center gap-0.5 2xl:flex" aria-label="Sections">
          {SECTIONS.map((s) => (
            <a key={s.id} href={`#${s.id}`} className="rounded-lg px-2.5 py-1.5 text-ui text-muted transition-colors hover:bg-sunken hover:text-fg">
              {s.label}
            </a>
          ))}
        </nav>
        <div className="ml-auto flex items-center gap-2">
          <a href="/styleguide/agent" className="hidden rounded-lg px-2.5 py-1.5 text-ui text-accent-ink transition-colors hover:bg-sunken sm:inline">
            Agent →
          </a>
          <CommandPalette sections={SECTIONS} />
          <Tabs value={lang} onValueChange={setLang} className="hidden sm:block">
            <TabsList aria-label="Language">
              {["uz", "ru", "en"].map((l) => (
                <TabsTrigger key={l} value={l} className="px-2 py-1 text-caption uppercase">
                  {l}
                </TabsTrigger>
              ))}
            </TabsList>
          </Tabs>
          <ThemeToggle />
        </div>
      </div>
    </motion.header>
  );
}
