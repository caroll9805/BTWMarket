"use client";

import * as React from "react";
import { useRouter } from "next/navigation";
import { Command } from "cmdk";
import * as Dialog from "@radix-ui/react-dialog";
import { useTheme } from "next-themes";
import { FolderSearch, Gauge, Languages, Map as MapIcon, Package, Search, SunMoon } from "lucide-react";
import { Kbd } from "@/components/ui/primitives";
import { useCases, useProducts } from "@/lib/api/hooks";
import { LOCALES, pick, useI18n } from "@/lib/i18n";

/** Ctrl/⌘+K: jump to any page, product or open case; switch theme or language. */
export function CommandPalette() {
  const { m, locale, setLocale } = useI18n();
  const router = useRouter();
  const { resolvedTheme, setTheme } = useTheme();
  const [open, setOpen] = React.useState(false);
  const products = useProducts();
  const cases = useCases({ status: ["open", "investigating"] });

  React.useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key.toLowerCase() === "k" && (e.metaKey || e.ctrlKey)) {
        e.preventDefault();
        setOpen((o) => !o);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const go = (href: string) => {
    setOpen(false);
    router.push(href);
  };
  const item =
    "flex cursor-pointer items-center gap-3 rounded-xl px-3 py-2.5 text-ui text-muted data-[selected=true]:bg-accent-soft data-[selected=true]:text-fg [&_svg]:size-4 [&_svg]:shrink-0 [&_svg]:text-faint";
  const group = "[&_[cmdk-group-heading]]:eyebrow [&_[cmdk-group-heading]]:px-3 [&_[cmdk-group-heading]]:py-2";

  return (
    <>
      <button
        onClick={() => setOpen(true)}
        className="glass inline-flex h-9 min-w-0 flex-1 items-center gap-2 rounded-[var(--radius-control)] pl-3 pr-2 text-ui text-faint transition-colors hover:text-muted sm:max-w-xs lg:flex-none"
      >
        <Search className="size-4 shrink-0" />
        <span className="truncate pr-4">{m.common.search}</span>
        <span className="ml-auto hidden gap-1 sm:flex">
          <Kbd>Ctrl</Kbd>
          <Kbd>K</Kbd>
        </span>
      </button>
      <Dialog.Root open={open} onOpenChange={setOpen}>
        <Dialog.Portal>
          <Dialog.Overlay className="fixed inset-0 z-50 bg-black/50 backdrop-blur-sm" />
          <Dialog.Content className="glass-strong fixed left-1/2 top-[12vh] z-50 w-[calc(100%-32px)] max-w-xl -translate-x-1/2 overflow-hidden rounded-2xl !bg-[var(--bg-elevated)]">
            <Dialog.Title className="sr-only">Command palette</Dialog.Title>
            <Command loop>
              <div className="flex items-center gap-3 border-b border-hairline px-4">
                <Search className="size-4 text-faint" />
                <Command.Input autoFocus placeholder={m.common.search} className="h-14 flex-1 bg-transparent text-body text-fg outline-none placeholder:text-faint" />
                <Kbd>Esc</Kbd>
              </div>
              <Command.List className="max-h-[56vh] overflow-y-auto p-2">
                <Command.Empty className="px-3 py-8 text-center text-ui text-faint">—</Command.Empty>
                <Command.Group heading={m.nav.monitor} className={group}>
                  <Command.Item className={item} onSelect={() => go("/monitor")} value={`${m.nav.overview} overview`}>
                    <Gauge /> {m.nav.overview}
                  </Command.Item>
                  <Command.Item className={item} onSelect={() => go("/monitor/cases")} value={`${m.nav.cases} cases`}>
                    <FolderSearch /> {m.nav.cases}
                  </Command.Item>
                  <Command.Item className={item} onSelect={() => go("/monitor/regions")} value={`${m.nav.regions} regions`}>
                    <MapIcon /> {m.nav.regions}
                  </Command.Item>
                </Command.Group>
                {cases.data?.length ? (
                  <Command.Group heading={m.nav.cases} className={group}>
                    {cases.data.slice(0, 12).map((c) => (
                      <Command.Item key={c.id} className={item} value={`MON-${c.number} ${c.title_uz} ${c.title_ru} ${c.title_en}`} onSelect={() => go(`/monitor/cases/${c.id}`)}>
                        <FolderSearch />
                        <span className="num shrink-0 text-faint">#{String(c.number).padStart(4, "0")}</span>
                        <span className="truncate">{pick(c, "title", locale)}</span>
                      </Command.Item>
                    ))}
                  </Command.Group>
                ) : null}
                {products.data?.length ? (
                  <Command.Group heading={m.nav.products} className={group}>
                    {products.data.map((p) => (
                      <Command.Item key={p.slug} className={item} value={`${p.name_uz} ${p.name_ru} ${p.name_en}`} onSelect={() => go(`/monitor/products/${p.slug}`)}>
                        <Package /> {pick(p, "name", locale)}
                      </Command.Item>
                    ))}
                  </Command.Group>
                ) : null}
                <Command.Group heading="⌘" className={group}>
                  <Command.Item className={item} value="theme mavzu тема" onSelect={() => { setTheme(resolvedTheme === "light" ? "dark" : "light"); setOpen(false); }}>
                    <SunMoon /> {m.common.theme}
                  </Command.Item>
                  {LOCALES.filter((l) => l !== locale).map((l) => (
                    <Command.Item key={l} className={item} value={`language til язык ${l}`} onSelect={() => { setLocale(l); setOpen(false); }}>
                      <Languages /> {m.common.language}: {l.toUpperCase()}
                    </Command.Item>
                  ))}
                </Command.Group>
              </Command.List>
            </Command>
          </Dialog.Content>
        </Dialog.Portal>
      </Dialog.Root>
    </>
  );
}
