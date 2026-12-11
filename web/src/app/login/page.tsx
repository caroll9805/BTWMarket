"use client";

import * as React from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useQueryClient } from "@tanstack/react-query";
import { motion } from "framer-motion";
import { ArrowRight, Info, LockKeyhole } from "lucide-react";
import { AuthFrame } from "@/components/auth/auth-frame";
import { Card, CardBody } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input, Label } from "@/components/ui/primitives";
import { homeFor } from "@/components/workspace/shell";
import { api, auth, unwrap } from "@/lib/api/client";
import type { Me } from "@/lib/api/hooks";
import { useAppT } from "@/lib/i18n/app";

function LoginForm() {
  const { a, m } = useAppT();
  const router = useRouter();
  const params = useSearchParams();
  const qc = useQueryClient();
  const [email, setEmail] = React.useState("");
  const [password, setPassword] = React.useState("");
  const [error, setError] = React.useState<string | null>(null);
  const [busy, setBusy] = React.useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const { token } = (await unwrap(api.POST("/api/auth/login", { body: { email, password } }))) as { token: string };
      auth.set(token);
      const me = (await unwrap(api.GET("/api/auth/me"))) as Me;
      qc.setQueryData(["me"], me);
      const home = homeFor(me);
      const next = params.get("next");
      router.replace(next && next.startsWith(home) ? next : home);
    } catch {
      setError(m.auth.invalid);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card strong className="w-full max-w-md">
      <CardBody className="p-6 sm:p-8">
        <span className="grid size-11 place-items-center rounded-2xl bg-accent-soft text-accent-ink">
          <LockKeyhole className="size-5" aria-hidden />
        </span>
        <h1 className="mt-5 font-display text-h2 text-fg">{a.login.title}</h1>
        <p className="mt-2 text-ui text-muted">{a.login.lead}</p>
        <form onSubmit={submit} className="mt-7 space-y-4" noValidate>
          <div>
            <Label htmlFor="email">{m.auth.email}</Label>
            <Input id="email" type="email" autoComplete="username" required value={email} onChange={(e) => setEmail(e.target.value)} />
          </div>
          <div>
            <Label htmlFor="password">{m.auth.password}</Label>
            <Input id="password" type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} />
          </div>
          {error ? (
            <motion.p initial={{ opacity: 0, y: -4 }} animate={{ opacity: 1, y: 0 }} role="alert" className="rounded-xl bg-critical-soft px-3 py-2 text-ui text-critical">
              {error}
            </motion.p>
          ) : null}
          <Button type="submit" variant="primary" size="lg" className="w-full" loading={busy} disabled={!email || !password}>
            {m.auth.submit} <ArrowRight />
          </Button>
        </form>
        <p className="mt-5 flex gap-2 text-caption text-faint">
          <Info className="mt-0.5 size-3.5 shrink-0" aria-hidden /> {a.login.demo}
        </p>
        <div className="mt-6 border-t border-hairline pt-5 text-ui text-muted">
          {a.login.noAccount}{" "}
          <Link href="/register" className="font-medium text-accent-ink hover:underline">
            {a.login.create}
          </Link>
        </div>
      </CardBody>
    </Card>
  );
}

export default function LoginPage() {
  return (
    <AuthFrame>
      <React.Suspense>
        <LoginForm />
      </React.Suspense>
    </AuthFrame>
  );
}
