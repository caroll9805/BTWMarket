"use client";

import * as React from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useQueryClient } from "@tanstack/react-query";
import { motion } from "framer-motion";
import { ArrowRight, Check, Factory, ShoppingBag } from "lucide-react";
import { AuthFrame } from "@/components/auth/auth-frame";
import { Card, CardBody } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input, Label } from "@/components/ui/primitives";
import { ApiError, auth } from "@/lib/api/client";
import { register } from "@/lib/api/procurement";
import { useAppT } from "@/lib/i18n/app";
import { cn } from "@/lib/utils";

type Role = "buyer" | "seller";

function RegisterForm() {
  const { a, locale } = useAppT();
  const router = useRouter();
  const params = useSearchParams();
  const qc = useQueryClient();
  const [role, setRole] = React.useState<Role>(params.get("role") === "seller" ? "seller" : "buyer");
  const [form, setForm] = React.useState({ full_name: "", organization_name: "", email: "", password: "" });
  const [error, setError] = React.useState<string | null>(null);
  const [busy, setBusy] = React.useState(false);
  const set = (k: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement>) => setForm((f) => ({ ...f, [k]: e.target.value }));
  const valid = form.organization_name.trim().length >= 2 && /.+@.+\..+/.test(form.email) && form.password.length >= 10;

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!valid) return;
    setBusy(true);
    setError(null);
    try {
      const { token } = await register({ ...form, account_type: role, locale });
      auth.set(token);
      qc.clear();
      router.replace(`/onboarding?role=${role}`);
    } catch (err) {
      setError(err instanceof ApiError && err.status === 409 ? a.register.exists : a.register.failed);
    } finally {
      setBusy(false);
    }
  }

  const roles: { id: Role; icon: React.ElementType; title: string; desc: string }[] = [
    { id: "buyer", icon: ShoppingBag, title: a.roles.buyer, desc: a.roles.buyerD },
    { id: "seller", icon: Factory, title: a.roles.supplier, desc: a.roles.supplierD },
  ];

  return (
    <Card strong className="w-full max-w-lg">
      <CardBody className="p-6 sm:p-8">
        <h1 className="font-display text-h2 text-fg">{a.register.title}</h1>
        <p className="mt-2 text-ui text-muted">{a.register.lead}</p>
        <form onSubmit={submit} className="mt-7 space-y-5" noValidate>
          <fieldset>
            <legend className="mb-2 text-caption font-medium text-muted">{a.register.who}</legend>
            <div className="grid gap-2 sm:grid-cols-2" role="radiogroup">
              {roles.map((r) => {
                const on = role === r.id;
                return (
                  <button
                    key={r.id}
                    type="button"
                    role="radio"
                    aria-checked={on}
                    onClick={() => setRole(r.id)}
                    className={cn(
                      "relative rounded-2xl border p-4 text-left transition-[border-color,background] duration-200",
                      on ? "border-[color-mix(in_oklab,var(--accent)_60%,transparent)] bg-accent-soft" : "border-hairline hover:border-hairline-strong hover:bg-sunken",
                    )}
                  >
                    <r.icon className={cn("size-5", on ? "text-accent-ink" : "text-faint")} aria-hidden />
                    <div className="mt-3 font-medium text-fg">{r.title}</div>
                    <div className="mt-0.5 text-caption text-muted">{r.desc}</div>
                    {on ? (
                      <motion.span layoutId="role-check" className="absolute right-3 top-3 grid size-5 place-items-center rounded-full bg-accent text-accent-fg">
                        <Check className="size-3" />
                      </motion.span>
                    ) : null}
                  </button>
                );
              })}
            </div>
            <p className="mt-2 text-caption text-faint">{a.roles.regulatorD}</p>
          </fieldset>
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <Label htmlFor="full_name">{a.register.name}</Label>
              <Input id="full_name" autoComplete="name" value={form.full_name} onChange={set("full_name")} />
            </div>
            <div>
              <Label htmlFor="organization_name">{a.register.company}</Label>
              <Input id="organization_name" autoComplete="organization" required value={form.organization_name} onChange={set("organization_name")} />
            </div>
          </div>
          <div>
            <Label htmlFor="email">{a.register.email}</Label>
            <Input id="email" type="email" autoComplete="email" required value={form.email} onChange={set("email")} />
          </div>
          <div>
            <Label htmlFor="password">{a.register.password}</Label>
            <Input id="password" type="password" autoComplete="new-password" minLength={10} required value={form.password} onChange={set("password")} />
          </div>
          {error ? (
            <p role="alert" className="rounded-xl bg-critical-soft px-3 py-2 text-ui text-critical">
              {error}
            </p>
          ) : null}
          <Button type="submit" variant="primary" size="lg" className="w-full" loading={busy} disabled={!valid}>
            {a.register.submit} <ArrowRight />
          </Button>
        </form>
        <div className="mt-6 border-t border-hairline pt-5 text-ui text-muted">
          {a.register.have}{" "}
          <Link href="/login" className="font-medium text-accent-ink hover:underline">
            {a.login.title}
          </Link>
        </div>
      </CardBody>
    </Card>
  );
}

export default function RegisterPage() {
  return (
    <AuthFrame>
      <React.Suspense>
        <RegisterForm />
      </React.Suspense>
    </AuthFrame>
  );
}
