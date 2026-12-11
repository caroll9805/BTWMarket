import Link from "next/link";
import { Aurora } from "@/components/aurora";
import { Logo } from "@/components/brand/logo";
import { ThemeToggle } from "@/components/theme-toggle";
import { LangSwitch } from "@/components/site/lang-switch";

export function AuthFrame({ children }: { children: React.ReactNode }) {
  return (
    <div className="relative flex min-h-dvh flex-col overflow-hidden">
      <Aurora />
      <header className="relative flex h-16 items-center justify-between px-4 sm:px-6">
        <Link href="/" aria-label="BTWMarket">
          <Logo />
        </Link>
        <div className="flex items-center gap-2">
          <LangSwitch />
          <ThemeToggle />
        </div>
      </header>
      <main className="relative flex flex-1 items-center justify-center px-4 py-10">{children}</main>
    </div>
  );
}
