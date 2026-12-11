import React from "react";
import { Lang, LangContext } from "../lib/i18n";

export function LangSwitch() {
  const { lang, setLang } = React.useContext(LangContext);
  return (
    <div className="flex rounded-md border border-line bg-white p-0.5 text-sm" role="group" aria-label="Til / Язык / Language">
      {(["uz", "ru", "en"] as Lang[]).map((l) => (
        <button key={l} type="button" onClick={() => setLang(l)} aria-pressed={lang === l}
          className={`rounded px-2.5 py-1 ${lang === l ? "bg-lapis text-white" : "text-ink-soft hover:text-ink"}`}>
          {l === "uz" ? "O‘z" : l === "ru" ? "Ру" : "En"}
        </button>
      ))}
    </div>
  );
}
