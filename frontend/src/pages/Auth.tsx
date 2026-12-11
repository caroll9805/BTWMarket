import { FormEvent, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, setToken } from "../lib/api";
import { useT } from "../lib/i18n";
import { ErrorText, Field, Logo } from "../components/ui";
import { LangSwitch } from "../components/LangSwitch";

export default function AuthPage() {
  const t = useT();
  const nav = useNavigate();
  const [mode, setMode] = useState<"login" | "register">("login");
  const [f, setF] = useState({ email: "", password: "", full_name: "", organization_name: "", account_type: "buyer", country: "UZ" });
  const [err, setErr] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setErr(null);
    try {
      const body = mode === "login" ? { email: f.email, password: f.password } : { ...f, locale: localStorage.getItem("btw_lang") || "uz" };
      const r = await api<{ token: string }>(`/api/auth/${mode}`, { body });
      setToken(r.token);
      const me = await api("/api/auth/me");
      nav(me.organization?.kind === "seller" ? "/seller" : "/");
    } catch (x) {
      setErr(x);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="min-h-screen">
      <div className="mx-auto flex max-w-6xl items-center justify-between px-5 py-5">
        <Logo knockout="#EDF0EE" />
        <LangSwitch />
      </div>
      <div className="mx-auto grid max-w-6xl gap-12 px-5 pb-16 pt-6 md:grid-cols-[1.1fr_0.9fr] md:pt-16">
        <div className="max-w-xl">
          <h1 className="text-[34px] font-bold leading-[1.15] md:text-[44px]">{t("tagline")}</h1>
          <p className="mt-5 text-[17px] leading-relaxed text-ink-soft">{t("authLead")}</p>
          <ol className="mt-10 space-y-5">
            {["how1", "how2", "how3", "how4"].map((k, i) => (
              <li key={k} className="flex gap-4">
                <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full border-2 border-tile text-sm font-semibold text-tile">{i + 1}</span>
                <span className="pt-0.5">{t(k)}</span>
              </li>
            ))}
          </ol>
        </div>
        <form onSubmit={submit} className="sheet h-fit space-y-4 p-6 md:p-8">
          <h2 className="text-[22px] font-semibold">{mode === "login" ? t("signIn") : t("register")}</h2>
          {mode === "register" && (
            <>
              <div className="grid gap-2 sm:grid-cols-2" role="radiogroup">
                {(["buyer", "seller"] as const).map((k) => (
                  <button key={k} type="button" role="radio" aria-checked={f.account_type === k} onClick={() => setF({ ...f, account_type: k })}
                    className={`rounded-lg border-2 p-3 text-left transition-colors ${f.account_type === k ? "border-lapis bg-lapis-soft" : "border-line hover:border-ink-faint"}`}>
                    <div className="font-semibold">{k === "buyer" ? t("iBuy") : t("iSell")}</div>
                    <div className="mt-0.5 text-[13px] leading-snug text-ink-soft">{k === "buyer" ? t("iBuyD") : t("iSellD")}</div>
                  </button>
                ))}
              </div>
              {f.account_type === "seller" && <Field label={t("country")} value={f.country} onChange={(v) => setF({ ...f, country: v.toUpperCase().slice(0, 2) })} />}
              <Field label={t("fullName")} value={f.full_name} onChange={(v) => setF({ ...f, full_name: v })} />
              <Field label={t("company")} value={f.organization_name} onChange={(v) => setF({ ...f, organization_name: v })} />
            </>
          )}
          <Field label={t("email")} type="email" value={f.email} onChange={(v) => setF({ ...f, email: v })} />
          <Field label={t("password")} type="password" value={f.password} onChange={(v) => setF({ ...f, password: v })} hint={mode === "register" ? t("passwordHint") : undefined} />
          <ErrorText error={err} />
          <button className="btn-main w-full" disabled={busy}>{busy ? t("loading") : mode === "login" ? t("signIn") : t("register")}</button>
          <button type="button" className="btn-quiet w-full" onClick={() => setMode(mode === "login" ? "register" : "login")}>
            {mode === "login" ? t("noAccount") : t("haveAccount")}
          </button>
        </form>
      </div>
    </div>
  );
}
