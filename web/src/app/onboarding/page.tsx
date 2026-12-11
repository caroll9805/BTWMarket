"use client";

import * as React from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { AnimatePresence, motion } from "framer-motion";
import { ArrowRight, Check, PartyPopper, Send } from "lucide-react";
import { toast } from "sonner";
import { AuthFrame } from "@/components/auth/auth-frame";
import { Card, CardBody } from "@/components/ui/card";
import { Button, MagneticButton } from "@/components/ui/button";
import { Input, Label, Skeleton, Switch } from "@/components/ui/primitives";
import { Select } from "@/components/monitor/ui";
import { auth } from "@/lib/api/client";
import { useMe } from "@/lib/api/hooks";
import { useSaveOrg, useSellerMutations, useTelegramLink } from "@/lib/api/procurement";
import { useAppT } from "@/lib/i18n/app";

const COUNTRIES = ["UZ", "KZ", "CN", "TR", "RU", "DE", "IT", "PL", "IN", "AE"];

function Stepper({ step, total }: { step: number; total: number }) {
  return (
    <div className="flex gap-1.5" aria-hidden>
      {Array.from({ length: total }).map((_, i) => (
        <span key={i} className="h-1 flex-1 overflow-hidden rounded-full bg-sunken">
          <motion.span className="block h-full bg-accent" initial={false} animate={{ width: i <= step ? "100%" : "0%" }} transition={{ duration: 0.4 }} />
        </span>
      ))}
    </div>
  );
}

function TelegramStep() {
  const { a } = useAppT();
  const link = useTelegramLink();
  React.useEffect(() => {
    link.mutate();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  const d = link.data;
  return (
    <div>
      <h2 className="font-display text-h3 text-fg">{a.onboarding.telegramTitle}</h2>
      <p className="mt-1.5 text-ui text-muted">{a.onboarding.telegramLead}</p>
      <div className="mt-5 rounded-2xl border border-hairline bg-sunken p-4">
        {!d ? (
          <Skeleton className="h-10 w-full" />
        ) : d.configured && d.url ? (
          <div className="space-y-3">
            <Button asChild variant="secondary">
              <a href={d.url} target="_blank" rel="noreferrer">
                <Send /> {a.onboarding.telegramButton}
              </a>
            </Button>
            <div className="text-caption text-faint">
              {a.onboarding.telegramCode} <code className="num rounded bg-[var(--bg-elevated)] px-1.5 py-0.5 text-fg">/start {d.code}</code>
            </div>
          </div>
        ) : (
          <p className="text-ui text-muted">{a.onboarding.telegramOff}</p>
        )}
      </div>
    </div>
  );
}

export default function OnboardingPage() {
  const { a } = useAppT();
  const router = useRouter();
  const [hasToken, setHasToken] = React.useState<boolean | null>(null);
  React.useEffect(() => {
    const t = !!auth.token;
    setHasToken(t);
    if (!t) router.replace("/register");
  }, [router]);
  const me = useMe(hasToken === true);
  const isSeller = me.data?.organization?.kind === "seller";
  const [step, setStep] = React.useState(0);

  const saveOrg = useSaveOrg();
  const seller = useSellerMutations();
  const [org, setOrg] = React.useState({ tax_id: "", default_currency: "UZS" });
  const [profile, setProfile] = React.useState({ country: "UZ", website: "", supplier_type: "manufacturer", about: "" });
  const [rules, setRules] = React.useState({ auto_negotiate: true, max_discount_percent: "8", min_deposit_percent: "30", payment_terms: "30% oldindan, qolgani joʻnatishdan oldin", quote_valid_days: "7" });
  const [product, setProduct] = React.useState({ title: "", category: "", currency: "UZS", list_price: "", floor_price: "", moq: "1", lead_days: "3" });

  if (!me.data) {
    return (
      <AuthFrame>
        <Skeleton className="h-96 w-full max-w-lg rounded-[var(--radius-card)]" />
      </AuthFrame>
    );
  }
  const total = isSeller ? 4 : 3;
  const last = step === total - 1;
  const next = () => setStep((s) => Math.min(total - 1, s + 1));

  async function submitStep() {
    try {
      if (!isSeller && step === 0) {
        await saveOrg.mutateAsync({ name: me.data!.organization?.name ?? "", tax_id: org.tax_id || null, default_currency: org.default_currency as "UZS", country: "UZ" });
      }
      if (isSeller && step === 0) {
        await seller.profile.mutateAsync({ name: me.data!.organization?.name ?? "", ...profile, website: profile.website || null, address: null });
      }
      if (isSeller && step === 1) {
        await seller.rules.mutateAsync({ ...rules, max_discount_percent: Number(rules.max_discount_percent), min_deposit_percent: Number(rules.min_deposit_percent), quote_valid_days: Number(rules.quote_valid_days) });
      }
      if (isSeller && step === 2 && product.title && Number(product.list_price) > 0) {
        await seller.saveProduct.mutateAsync({
          body: {
            title: product.title, category: product.category, currency: product.currency, list_price: Number(product.list_price),
            floor_price: product.floor_price ? Number(product.floor_price) : null, moq: Number(product.moq) || 1, lead_days: Number(product.lead_days) || null,
            incoterm: "DAP", ships_from: profile.country, keywords: product.title,
          },
        });
      }
      next();
    } catch {
      toast.error(a.common.error);
    }
  }
  const busy = saveOrg.isPending || seller.profile.isPending || seller.rules.isPending || seller.saveProduct.isPending;

  return (
    <AuthFrame>
      <Card strong className="w-full max-w-lg">
        <CardBody className="p-6 sm:p-8">
          <div className="mb-6 flex items-center justify-between gap-4">
            <span className="num text-caption text-faint">
              {a.onboarding.step} {step + 1}
              {a.onboarding.of}
              {total}
            </span>
            <div className="w-40">
              <Stepper step={step} total={total} />
            </div>
          </div>
          <AnimatePresence mode="wait">
            <motion.div key={step} initial={{ opacity: 0, x: 16 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0, x: -16 }} transition={{ duration: 0.22 }}>
              {/* ── buyer ── */}
              {!isSeller && step === 0 ? (
                <div>
                  <h2 className="font-display text-h3 text-fg">{a.onboarding.buyerTitle}</h2>
                  <p className="mt-1.5 text-ui text-muted">{a.onboarding.buyerLead}</p>
                  <div className="mt-5 space-y-4">
                    <div>
                      <Label>{a.register.company}</Label>
                      <Input value={me.data.organization?.name ?? ""} disabled />
                    </div>
                    <div className="grid gap-4 sm:grid-cols-2">
                      <div>
                        <Label htmlFor="tax">{a.onboarding.taxId}</Label>
                        <Input id="tax" inputMode="numeric" value={org.tax_id} onChange={(e) => setOrg({ ...org, tax_id: e.target.value })} />
                      </div>
                      <div>
                        <Label htmlFor="cur">{a.onboarding.currency}</Label>
                        <Select id="cur" label={a.onboarding.currency} value={org.default_currency} onChange={(e) => setOrg({ ...org, default_currency: e.target.value })} className="w-full">
                          {["UZS", "USD", "EUR"].map((c) => (
                            <option key={c}>{c}</option>
                          ))}
                        </Select>
                      </div>
                    </div>
                  </div>
                </div>
              ) : null}
              {!isSeller && step === 1 ? <TelegramStep /> : null}

              {/* ── seller ── */}
              {isSeller && step === 0 ? (
                <div>
                  <h2 className="font-display text-h3 text-fg">{a.onboarding.supplierTitle}</h2>
                  <p className="mt-1.5 text-ui text-muted">{a.onboarding.supplierLead}</p>
                  <div className="mt-5 grid gap-4 sm:grid-cols-2">
                    <div>
                      <Label htmlFor="country">{a.onboarding.country}</Label>
                      <Select id="country" label={a.onboarding.country} value={profile.country} onChange={(e) => setProfile({ ...profile, country: e.target.value })} className="w-full">
                        {COUNTRIES.map((c) => (
                          <option key={c}>{c}</option>
                        ))}
                      </Select>
                    </div>
                    <div>
                      <Label htmlFor="type">{a.onboarding.type}</Label>
                      <Select id="type" label={a.onboarding.type} value={profile.supplier_type} onChange={(e) => setProfile({ ...profile, supplier_type: e.target.value })} className="w-full">
                        {["manufacturer", "authorized_distributor", "distributor", "wholesaler", "trading_company"].map((c) => (
                          <option key={c} value={c}>
                            {c.replace("_", " ")}
                          </option>
                        ))}
                      </Select>
                    </div>
                    <div className="sm:col-span-2">
                      <Label htmlFor="web">{a.onboarding.website}</Label>
                      <Input id="web" type="url" placeholder="https://" value={profile.website} onChange={(e) => setProfile({ ...profile, website: e.target.value })} />
                    </div>
                    <div className="sm:col-span-2">
                      <Label htmlFor="about">{a.onboarding.about}</Label>
                      <textarea
                        id="about"
                        rows={3}
                        value={profile.about}
                        onChange={(e) => setProfile({ ...profile, about: e.target.value })}
                        className="w-full resize-none rounded-[var(--radius-control)] border border-hairline bg-sunken px-3.5 py-2 text-ui text-fg focus-visible:border-accent focus-visible:outline-none focus-visible:ring-4 focus-visible:ring-[var(--accent-soft)]"
                      />
                    </div>
                  </div>
                </div>
              ) : null}
              {isSeller && step === 1 ? (
                <div>
                  <h2 className="font-display text-h3 text-fg">{a.onboarding.rulesTitle}</h2>
                  <p className="mt-1.5 text-ui text-muted">{a.onboarding.rulesLead}</p>
                  <div className="mt-5 space-y-4">
                    <label className="flex items-center justify-between gap-4 rounded-xl border border-hairline bg-sunken px-3.5 py-3 text-ui text-fg">
                      {a.onboarding.autoNegotiate}
                      <Switch checked={rules.auto_negotiate} onCheckedChange={(v) => setRules({ ...rules, auto_negotiate: v })} />
                    </label>
                    <div className="grid gap-4 sm:grid-cols-3">
                      <div>
                        <Label htmlFor="disc">{a.onboarding.maxDiscount}</Label>
                        <Input id="disc" inputMode="decimal" className="num" value={rules.max_discount_percent} onChange={(e) => setRules({ ...rules, max_discount_percent: e.target.value })} />
                      </div>
                      <div>
                        <Label htmlFor="dep">{a.onboarding.minDeposit}</Label>
                        <Input id="dep" inputMode="decimal" className="num" value={rules.min_deposit_percent} onChange={(e) => setRules({ ...rules, min_deposit_percent: e.target.value })} />
                      </div>
                      <div>
                        <Label htmlFor="valid">{a.onboarding.validDays}</Label>
                        <Input id="valid" inputMode="numeric" className="num" value={rules.quote_valid_days} onChange={(e) => setRules({ ...rules, quote_valid_days: e.target.value })} />
                      </div>
                    </div>
                    <div>
                      <Label htmlFor="terms">{a.onboarding.paymentTerms}</Label>
                      <Input id="terms" value={rules.payment_terms} onChange={(e) => setRules({ ...rules, payment_terms: e.target.value })} />
                    </div>
                  </div>
                </div>
              ) : null}
              {isSeller && step === 2 ? (
                <div>
                  <h2 className="font-display text-h3 text-fg">{a.onboarding.productTitle}</h2>
                  <p className="mt-1.5 text-ui text-muted">{a.onboarding.productLead}</p>
                  <div className="mt-5 grid gap-4 sm:grid-cols-2">
                    <div className="sm:col-span-2">
                      <Label htmlFor="pt">{a.supplier.titleF}</Label>
                      <Input id="pt" placeholder="Un oliy nav 50 kg" value={product.title} onChange={(e) => setProduct({ ...product, title: e.target.value })} />
                    </div>
                    <div>
                      <Label htmlFor="lp">{a.supplier.listPrice}</Label>
                      <div className="flex gap-2">
                        <Input id="lp" inputMode="decimal" className="num" value={product.list_price} onChange={(e) => setProduct({ ...product, list_price: e.target.value })} />
                        <Select label={a.supplier.currencyF} value={product.currency} onChange={(e) => setProduct({ ...product, currency: e.target.value })} className="w-24 shrink-0">
                          {["UZS", "USD", "EUR", "CNY"].map((c) => (
                            <option key={c}>{c}</option>
                          ))}
                        </Select>
                      </div>
                    </div>
                    <div>
                      <Label htmlFor="fp">{a.supplier.floorPrice}</Label>
                      <Input id="fp" inputMode="decimal" className="num" value={product.floor_price} onChange={(e) => setProduct({ ...product, floor_price: e.target.value })} />
                    </div>
                    <div>
                      <Label htmlFor="moq">{a.supplier.moq}</Label>
                      <Input id="moq" inputMode="numeric" className="num" value={product.moq} onChange={(e) => setProduct({ ...product, moq: e.target.value })} />
                    </div>
                    <div>
                      <Label htmlFor="ld">{a.supplier.leadDays}</Label>
                      <Input id="ld" inputMode="numeric" className="num" value={product.lead_days} onChange={(e) => setProduct({ ...product, lead_days: e.target.value })} />
                    </div>
                  </div>
                </div>
              ) : null}
              {isSeller && step === 3 ? null : null}

              {last ? (
                <div className="py-4 text-center">
                  <span className="mx-auto grid size-14 place-items-center rounded-2xl bg-success-soft text-success">
                    <PartyPopper className="size-6" aria-hidden />
                  </span>
                  <h2 className="mt-5 font-display text-h2 text-fg">{a.onboarding.readyTitle}</h2>
                  <p className="mx-auto mt-2 max-w-sm text-ui text-muted">{isSeller ? a.onboarding.readySupplier : a.onboarding.readyBuyer}</p>
                </div>
              ) : null}
            </motion.div>
          </AnimatePresence>

          <div className="mt-8 flex items-center justify-between gap-3">
            {!last ? (
              <Button variant="ghost" onClick={next}>
                {a.onboarding.skip}
              </Button>
            ) : (
              <span />
            )}
            {!last ? (
              <Button variant="primary" onClick={submitStep} loading={busy}>
                {a.onboarding.next} <ArrowRight />
              </Button>
            ) : (
              <MagneticButton asChild>
                <Link href={isSeller ? "/supplier" : "/app/requests/new"}>
                  <Check /> {isSeller ? a.onboarding.finish : a.nav.newRequest}
                </Link>
              </MagneticButton>
            )}
          </div>
        </CardBody>
      </Card>
    </AuthFrame>
  );
}
