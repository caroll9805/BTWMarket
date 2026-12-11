import React, { useState } from "react";
import ReactDOM from "react-dom/client";
import { QueryClient, QueryClientProvider, useQuery } from "@tanstack/react-query";
import { BrowserRouter, Link, Navigate, NavLink, Route, Routes, useNavigate } from "react-router-dom";
import "./index.css";
import { api, getToken, setToken } from "./lib/api";
import { Lang, LangContext, useT } from "./lib/i18n";
import { Logo } from "./components/ui";
import { LangSwitch } from "./components/LangSwitch";
import AuthPage from "./pages/Auth";
import Seller from "./pages/Seller";
import { Notifications, TelegramConnect } from "./components/market";
import Home from "./pages/Home";
import Workspace from "./pages/Workspace";
import Admin from "./pages/Admin";

const qc = new QueryClient({ defaultOptions: { queries: { retry: 2, refetchOnWindowFocus: true, staleTime: 5_000 } } });

function Shell({ children }: { children: React.ReactNode }) {
  const t = useT();
  const nav = useNavigate();
  const me = useQuery({ queryKey: ["me"], queryFn: () => api("/api/auth/me") });
  const link = ({ isActive }: { isActive: boolean }) => `px-1 py-1 text-[15px] ${isActive ? "font-semibold text-ink" : "text-ink-soft hover:text-ink"}`;
  return (
    <div className="min-h-screen">
      <header className="border-b border-line bg-white">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-x-8 gap-y-2 px-5 py-3.5">
          <Link to="/" aria-label="BTWMarket"><Logo /></Link>
          <nav className="flex gap-5">
            {me.data?.organization?.kind === "buyer" && <NavLink to="/" end className={link}>{t("myOrders")}</NavLink>}
            {me.data?.organization?.kind === "seller" && <NavLink to="/seller" className={link}>{t("sellerCabinet")}</NavLink>}
            {me.data?.platform_role && <NavLink to="/admin" className={link}>{t("admin")}</NavLink>}
          </nav>
          <div className="ml-auto flex items-center gap-3">
            {me.data?.organization && <TelegramMenu linked={!!me.data?.telegram_linked} />}
            {me.data?.organization && <Notifications />}
            <LangSwitch />
            <span className="hidden text-sm text-ink-soft md:inline">{me.data?.organization?.name || me.data?.email}</span>
            <button className="btn-quiet" onClick={() => { setToken(null); qc.clear(); nav("/login"); }}>{t("signOut")}</button>
          </div>
        </div>
      </header>
      <main className="mx-auto max-w-6xl px-5 py-8">{children}</main>
    </div>
  );
}

function TelegramMenu({ linked }: { linked: boolean }) {
  const t = useT();
  const [open, setOpen] = useState(false);
  return (
    <div className="relative">
      <button type="button" className="btn-quiet" onClick={() => setOpen(!open)} aria-expanded={open}>
        <span className={`mr-1 inline-block h-2 w-2 rounded-full ${linked ? "bg-tile" : "bg-line"}`} />{t("telegram")}
      </button>
      {open && <div className="absolute right-0 z-30 mt-2 w-80 rounded-panel border border-line bg-white p-4 shadow-[0_16px_40px_-18px_rgba(19,42,79,0.45)]"><TelegramConnect linked={linked} /></div>}
    </div>
  );
}

function HomeRoute() {
  const me = useQuery({ queryKey: ["me"], queryFn: () => api("/api/auth/me") });
  if (me.data?.organization?.kind === "seller") return <Navigate to="/seller" replace />;
  return <Home />;
}

function Protected({ children }: { children: React.ReactNode }) {
  if (!getToken()) return <Navigate to="/login" replace />;
  return <Shell>{children}</Shell>;
}

function App() {
  const [lang, setLangState] = useState<Lang>(() => {
    try { return (localStorage.getItem("btw_lang") as Lang) || "uz"; } catch { return "uz"; }
  });
  const setLang = (l: Lang) => {
    setLangState(l);
    document.documentElement.lang = l;
    try { localStorage.setItem("btw_lang", l); } catch { /* ignore */ }
  };
  return (
    <LangContext.Provider value={{ lang, setLang }}>
      <QueryClientProvider client={qc}>
        <BrowserRouter>
          <Routes>
            <Route path="/login" element={<AuthPage />} />
            <Route path="/" element={<Protected><HomeRoute /></Protected>} />
            <Route path="/seller" element={<Protected><Seller /></Protected>} />
            <Route path="/p/:id" element={<Protected><Workspace /></Protected>} />
            <Route path="/admin" element={<Protected><Admin /></Protected>} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </BrowserRouter>
      </QueryClientProvider>
    </LangContext.Provider>
  );
}

ReactDOM.createRoot(document.getElementById("root")!).render(<React.StrictMode><App /></React.StrictMode>);
