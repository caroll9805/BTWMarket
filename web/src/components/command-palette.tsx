"use client";

import * as React from "react";
import { Command } from "cmdk";
import * as Dialog from "@radix-ui/react-dialog";
import { useTheme } from "next-themes";
import { Search, SunMoon, Hash, Package } from "lucide-react";
import { toast } from "sonner";
import { Kbd } from "@/components/ui/primitives";

export type PaletteSection = { id: string; label: string };

const PRODUCTS = [
  "Un oliy nav 50 kg · Мука в/с 50 кг",
  "Kungaboqar yogʻi 5 l · Масло подсолнечное 5 л",
  "Mol goʻshti 1 kg · Говядина 1 кг",
  "Shakar 50 kg · Сахар 50 кг",
  "Sement M400 50 kg · Цемент М400",
];

/** Ctrl/⌘+K command palette. */
export function CommandPalette({ sections }: { sections: PaletteSection[] }) {
  const [open, setOpen] = React.useState(false);
  const { resolvedTheme, setTheme } = useTheme();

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

  const run = (fn: () => void) => {
    setOpen(false);
    fn();
  };

  const item =
    "flex cursor-pointer items-center gap-3 rounded-xl px-3 py-2.5 text-ui text-muted data-[selected=true]:bg-accent-soft data-[selected=true]:text-fg [&_svg]:size-4 [&_svg]:text-faint";

  return (
    <>
      <button
        onClick={() => setOpen(true)}
        className="glass hidden h-9 items-center gap-2 rounded-[var(--radius-control)] pl-3 pr-2 text-ui text-faint transition-colors hover:text-muted md:inline-flex"
      >
        <Search className="size-4" />
        <span className="pr-6">Qidirish…</span>
        <Kbd>Ctrl</Kbd>
        <Kbd>K</Kbd>
      </button>
      <Dialog.Root open={open} onOpenChange={setOpen}>
        <Dialog.Portal>
          <Dialog.Overlay className="fixed inset-0 z-50 bg-black/50 backdrop-blur-sm data-[state=open]:animate-in" />
          <Dialog.Content className="glass-strong fixed left-1/2 top-[14vh] z-50 w-[calc(100%-32px)] max-w-xl -translate-x-1/2 overflow-hidden rounded-2xl !bg-[var(--bg-elevated)]">
            <Dialog.Title className="sr-only">Command palette</Dialog.Title>
            <Command loop className="flex flex-col">
              <div className="flex items-center gap-3 border-b border-hairline px-4">
                <Search className="size-4 text-faint" />
                <Command.Input
                  autoFocus
                  placeholder="Mahsulot, boʻlim yoki buyruq…"
                  className="h-14 flex-1 bg-transparent text-body text-fg outline-none placeholder:text-faint"
                />
                <Kbd>Esc</Kbd>
              </div>
              <Command.List className="max-h-[50vh] overflow-y-auto p-2">
                <Command.Empty className="px-3 py-8 text-center text-ui text-faint">Hech narsa topilmadi</Command.Empty>
                <Command.Group heading="Boʻlimlar" className="[&_[cmdk-group-heading]]:eyebrow [&_[cmdk-group-heading]]:px-3 [&_[cmdk-group-heading]]:py-2">
                  {sections.map((s) => (
                    <Command.Item
                      key={s.id}
                      value={s.label}
                      className={item}
                      onSelect={() => run(() => document.getElementById(s.id)?.scrollIntoView({ behavior: "smooth" }))}
                    >
                      <Hash /> {s.label}
                    </Command.Item>
                  ))}
                </Command.Group>
                <Command.Group heading="Mahsulotlar" className="[&_[cmdk-group-heading]]:eyebrow [&_[cmdk-group-heading]]:px-3 [&_[cmdk-group-heading]]:py-2">
                  {PRODUCTS.map((p) => (
                    <Command.Item key={p} value={p} className={item} onSelect={() => run(() => toast(p, { description: "Narx tarixi Monitor’da ochiladi (Phase 1)" }))}>
                      <Package /> {p}
                    </Command.Item>
                  ))}
                </Command.Group>
                <Command.Group heading="Buyruqlar" className="[&_[cmdk-group-heading]]:eyebrow [&_[cmdk-group-heading]]:px-3 [&_[cmdk-group-heading]]:py-2">
                  <Command.Item
                    value="theme toggle mavzu"
                    className={item}
                    onSelect={() => run(() => setTheme(resolvedTheme === "light" ? "dark" : "light"))}
                  >
                    <SunMoon /> Mavzuni almashtirish
                  </Command.Item>
                </Command.Group>
              </Command.List>
            </Command>
          </Dialog.Content>
        </Dialog.Portal>
      </Dialog.Root>
    </>
  );
}
