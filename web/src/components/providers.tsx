"use client";

import * as React from "react";
import { ThemeProvider } from "next-themes";
import { MotionConfig } from "framer-motion";
import { Toaster } from "sonner";
import { TooltipProvider } from "@radix-ui/react-tooltip";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { I18nProvider, type Locale } from "@/lib/i18n";
import { ApiError } from "@/lib/api/client";

export function Providers({ children, locale }: { children: React.ReactNode; locale: Locale }) {
  const [qc] = React.useState(
    () =>
      new QueryClient({
        defaultOptions: {
          queries: {
            staleTime: 30_000,
            refetchOnWindowFocus: false,
            retry: (n, e) => !(e instanceof ApiError && e.status >= 400 && e.status < 500) && n < 2,
          },
        },
      }),
  );
  return (
    <QueryClientProvider client={qc}>
      <I18nProvider initial={locale}>
        <ThemeProvider attribute="class" defaultTheme="dark" enableSystem={false} disableTransitionOnChange>
          {/* "user" = honour prefers-reduced-motion for every Framer Motion animation */}
          <MotionConfig reducedMotion="user">
            <TooltipProvider delayDuration={200}>
              {children}
              <Toaster
                position="bottom-right"
                toastOptions={{
                  classNames: {
                    toast: "!glass-strong !rounded-2xl !text-fg !font-sans !text-ui !border-hairline-strong !bg-[var(--bg-elevated)]",
                    description: "!text-muted",
                  },
                }}
              />
            </TooltipProvider>
          </MotionConfig>
        </ThemeProvider>
      </I18nProvider>
    </QueryClientProvider>
  );
}
