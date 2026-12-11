"use client";

import { Tabs, TabsList, TabsTrigger } from "@/components/ui/primitives";
import { LOCALES, isLocale, useI18n } from "@/lib/i18n";
import { cn } from "@/lib/utils";

export function LangSwitch({ className }: { className?: string }) {
  const { locale, setLocale, m } = useI18n();
  return (
    <Tabs value={locale} onValueChange={(v) => isLocale(v) && setLocale(v)} className={className}>
      <TabsList aria-label={m.common.language}>
        {LOCALES.map((l) => (
          <TabsTrigger key={l} value={l} className={cn("px-2 py-1 text-caption uppercase")} lang={l}>
            {l}
          </TabsTrigger>
        ))}
      </TabsList>
    </Tabs>
  );
}
