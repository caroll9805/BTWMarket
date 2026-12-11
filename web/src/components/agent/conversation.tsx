"use client";

import * as React from "react";
import { AnimatePresence, motion, useReducedMotion } from "framer-motion";
import { ArrowUp, FileSpreadsheet, ImageIcon, Loader2, Mic, Paperclip, Sparkles, Square } from "lucide-react";
import { toast } from "sonner";
import { extract, transcribe } from "@/lib/api/agent";
import { ApiError } from "@/lib/api/client";
import { useAgentT } from "@/lib/i18n/agent";
import { cn } from "@/lib/utils";
import type { ChatMsg } from "./deal-model";

/** **bold** only — agent messages are short and plain. */
function Rich({ text }: { text: string }) {
  return (
    <>
      {text.split(/(\*\*[^*]+\*\*)/g).map((p, i) =>
        p.startsWith("**") ? (
          <strong key={i} className="font-semibold text-fg">
            {p.slice(2, -2)}
          </strong>
        ) : (
          <React.Fragment key={i}>{p}</React.Fragment>
        ),
      )}
    </>
  );
}

/** Reveals text word by word, like a streamed model response. Instant under reduced motion. */
function useStream(text: string, enabled: boolean, wordsPerSec = 38) {
  const reduce = useReducedMotion();
  const words = React.useMemo(() => text.split(/(\s+)/), [text]);
  const [n, setN] = React.useState(enabled && !reduce ? 0 : words.length);
  React.useEffect(() => {
    if (!enabled || reduce) {
      setN(words.length);
      return;
    }
    setN(0);
    const id = window.setInterval(() => setN((k) => (k >= words.length ? (window.clearInterval(id), k) : k + 2)), 1000 / wordsPerSec);
    return () => window.clearInterval(id);
  }, [text, enabled, reduce, words.length, wordsPerSec]);
  const out = words.slice(0, n).join("");
  // Never cut inside a **bold** pair.
  return { text: (out.match(/\*\*/g)?.length ?? 0) % 2 ? out + "**" : out, done: n >= words.length };
}

function AgentBubble({ msg, live, onChip }: { msg: ChatMsg; live: boolean; onChip?: (c: string) => void }) {
  const { g } = useAgentT();
  const s = useStream(msg.text, live);
  return (
    <div className="flex gap-3">
      <span className="mt-0.5 grid size-8 shrink-0 place-items-center rounded-full bg-[conic-gradient(from_180deg,#6366f1,#22d3ee,#34d399,#6366f1)] p-px" aria-hidden>
        <span className="grid size-full place-items-center rounded-full bg-[var(--bg-elevated)]">
          <Sparkles className="size-3.5 text-accent-ink" />
        </span>
      </span>
      <div className="min-w-0 flex-1 space-y-3">
        <div className="sr-only">{g.chat.agent}</div>
        <p className="text-body text-muted">
          <Rich text={s.text} />
          {!s.done && <span className="ml-0.5 inline-block h-4 w-[2px] translate-y-0.5 animate-pulse bg-[var(--accent)]" aria-hidden />}
        </p>
        {s.done && msg.spec && (
          <motion.dl
            initial={{ opacity: 0, y: 6 }}
            animate={{ opacity: 1, y: 0 }}
            className="grid grid-cols-1 gap-px overflow-hidden rounded-xl border border-hairline bg-[var(--hairline)] sm:grid-cols-2"
          >
            {msg.spec.map(([k, v]) => (
              <div key={k} className="bg-[var(--bg-elevated)] px-3 py-2">
                <dt className="text-caption text-faint">{k}</dt>
                <dd className="text-ui text-fg">{v}</dd>
              </div>
            ))}
          </motion.dl>
        )}
        {s.done && msg.chips && (
          <div className="flex flex-wrap gap-2">
            {msg.chips.map((c) => (
              <button
                key={c}
                type="button"
                onClick={() => onChip?.(c)}
                className="rounded-full border border-hairline-strong px-3 py-1.5 text-ui text-fg transition-colors hover:border-[var(--accent)] hover:bg-accent-soft"
              >
                {c}
              </button>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

/** The calm centre column: user asks, agent answers and narrates its work. */
export function Conversation({ messages, typing, onChip, className }: { messages: ChatMsg[]; typing?: boolean; onChip?: (c: string) => void; className?: string }) {
  const { g } = useAgentT();
  const reduce = useReducedMotion();
  const lastAgent = [...messages].reverse().find((m) => m.role === "agent")?.id;
  return (
    <div className={cn("flex flex-col gap-6", className)} aria-live="polite">
      <AnimatePresence initial={false}>
        {messages.map((m) => (
          <motion.div
            key={m.id}
            initial={reduce ? false : { opacity: 0, y: 12, filter: "blur(4px)" }}
            animate={{ opacity: 1, y: 0, filter: "blur(0px)" }}
            transition={{ duration: 0.45, ease: [0.16, 1, 0.3, 1] }}
          >
            {m.role === "user" ? (
              <div className="ml-auto w-fit max-w-[85%] rounded-2xl rounded-br-md bg-[var(--surface-2)] px-4 py-2.5 text-body text-fg shadow-[inset_0_0_0_1px_var(--hairline)]">
                <span className="sr-only">{g.chat.you}: </span>
                {m.text}
              </div>
            ) : (
              <AgentBubble msg={m} live={m.id === lastAgent} onChip={onChip} />
            )}
          </motion.div>
        ))}
      </AnimatePresence>
      {typing && (
        <div className="flex items-center gap-2 pl-11 text-caption text-faint" role="status">
          <span className="flex gap-1" aria-hidden>
            {[0, 1, 2].map((d) => (
              <motion.span key={d} className="size-1.5 rounded-full bg-[var(--accent)]" animate={reduce ? undefined : { y: [0, -3, 0] }} transition={{ duration: 0.8, repeat: Infinity, delay: d * 0.12 }} />
            ))}
          </span>
          {g.chat.typing}
        </div>
      )}
    </div>
  );
}

const SPEECH_LANG: Record<string, string> = { uz: "uz-UZ", ru: "ru-RU", en: "en-US" };
const isSheet = (f: File) => /\.(xlsx|xlsm|csv|tsv)$/i.test(f.name);

type Recognition = {
  lang: string;
  interimResults: boolean;
  continuous: boolean;
  start: () => void;
  stop: () => void;
  onresult: ((e: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void) | null;
  onerror: ((e: { error: string }) => void) | null;
  onend: (() => void) | null;
};

/**
 * Composer: one text box, a big mic button and an attach button.
 * - Voice: the browser's own speech recognition when it supports the language; otherwise the recording goes to
 *   /api/agent/transcribe (Whisper). Either way the words land in the text box for the buyer to check and send.
 * - Photo of a product or an old invoice → /api/agent/extract → a request sentence in the text box.
 * - Excel/CSV list → one request per row → `onList` (the page shows a preview and opens the deals).
 * Nothing is guessed: if a provider isn't configured the buyer is told and asked to type.
 */
export function Composer({
  onSend,
  onList,
  className,
  autoFocus,
  disabled,
}: {
  onSend?: (text: string) => void;
  onList?: (items: string[]) => void;
  className?: string;
  autoFocus?: boolean;
  disabled?: boolean;
}) {
  const { g, locale } = useAgentT();
  const reduce = useReducedMotion();
  const [text, setText] = React.useState("");
  const [listening, setListening] = React.useState(false);
  const [drag, setDrag] = React.useState(false);
  const [busy, setBusy] = React.useState<{ label: string; sheet: boolean } | null>(null);
  const inputRef = React.useRef<HTMLInputElement>(null);
  const taRef = React.useRef<HTMLTextAreaElement>(null);
  const stopRef = React.useRef<(() => void) | null>(null);

  const send = () => {
    const t = text.trim();
    if (!t || disabled) return;
    onSend?.(t);
    setText("");
  };
  const append = (t: string) => setText((prev) => (prev.trim() ? `${prev.trim()} ${t}` : t));
  const fail = (e: unknown, off: string) => toast.error(e instanceof ApiError && e.status === 503 ? off : e instanceof Error ? e.message : off);

  const record = async () => {
    // Fallback: record and send to the server's speech-to-text.
    let stream: MediaStream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    } catch {
      toast.error(g.p2.micDenied);
      return;
    }
    const mr = new MediaRecorder(stream);
    const chunks: Blob[] = [];
    mr.ondataavailable = (e) => e.data.size && chunks.push(e.data);
    mr.onstop = async () => {
      stream.getTracks().forEach((t) => t.stop());
      setListening(false);
      if (!chunks.length) return;
      setBusy({ label: g.p2.transcribing, sheet: false });
      try {
        append((await transcribe(new Blob(chunks, { type: mr.mimeType || "audio/webm" }), locale)).text);
        taRef.current?.focus();
      } catch (e) {
        fail(e, g.p2.voiceOff);
      } finally {
        setBusy(null);
      }
    };
    mr.start();
    stopRef.current = () => mr.stop();
    setListening(true);
  };

  const toggleMic = () => {
    if (listening) {
      stopRef.current?.();
      return;
    }
    const w = window as unknown as { SpeechRecognition?: new () => Recognition; webkitSpeechRecognition?: new () => Recognition };
    const SR = w.SpeechRecognition ?? w.webkitSpeechRecognition;
    if (!SR) {
      void record();
      return;
    }
    const base = text.trim();
    const r = new SR();
    r.lang = SPEECH_LANG[locale] ?? "uz-UZ";
    r.interimResults = true;
    r.continuous = true;
    r.onresult = (e) => {
      let heard = "";
      for (let i = 0; i < e.results.length; i++) heard += e.results[i][0].transcript;
      setText(base ? `${base} ${heard.trim()}` : heard.trim());
    };
    r.onerror = (e) => {
      setListening(false);
      if (e.error === "not-allowed" || e.error === "service-not-allowed") toast.error(g.p2.micDenied);
      else if (e.error === "language-not-supported" || e.error === "network") void record(); // the browser can't: use Whisper
    };
    r.onend = () => setListening(false);
    try {
      r.start();
      stopRef.current = () => r.stop();
      setListening(true);
    } catch {
      void record();
    }
  };
  React.useEffect(() => () => stopRef.current?.(), []);

  const add = async (list: FileList | null) => {
    const f = list?.[0];
    if (!f || busy) return;
    const sheet = isSheet(f);
    if (!sheet && !f.type.startsWith("image/")) {
      toast.error(g.p2.fileType);
      return;
    }
    setBusy({ label: `${f.name} · ${g.p2.reading}`, sheet });
    try {
      const r = await extract(f, locale);
      if (r.kind === "list") {
        if (onList) onList(r.items ?? []);
        else append((r.items ?? []).join("; "));
      } else if (r.text) {
        append(r.text);
        toast.success(g.p2.fromPhoto);
        taRef.current?.focus();
      }
    } catch (e) {
      fail(e, sheet ? g.p2.fileType : g.p2.photoOff);
    } finally {
      setBusy(null);
      if (inputRef.current) inputRef.current.value = "";
    }
  };
  React.useEffect(() => {
    const ta = taRef.current;
    if (!ta) return;
    ta.style.height = "0px";
    ta.style.height = `${Math.min(ta.scrollHeight, 180)}px`;
  }, [text]);

  return (
    <div
      className={cn("glass-strong relative rounded-[1.5rem] p-2 transition-shadow focus-within:shadow-[0_0_0_1px_var(--accent),0_0_32px_-8px_var(--accent)]", className)}
      onDragOver={(e) => {
        e.preventDefault();
        setDrag(true);
      }}
      onDragLeave={() => setDrag(false)}
      onDrop={(e) => {
        e.preventDefault();
        setDrag(false);
        void add(e.dataTransfer.files);
      }}
    >
      <AnimatePresence>
        {drag && (
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            className="pointer-events-none absolute inset-0 z-10 grid place-items-center rounded-[inherit] border-2 border-dashed border-[var(--accent)] bg-[color-mix(in_oklab,var(--bg)_85%,transparent)] px-4 text-center text-ui text-fg"
          >
            {g.chat.drop}
          </motion.div>
        )}
      </AnimatePresence>

      {busy && (
        <div className="flex items-center gap-1.5 px-3 pt-1 text-caption text-muted" role="status">
          {busy.sheet ? <FileSpreadsheet className="size-3.5" aria-hidden /> : <ImageIcon className="size-3.5" aria-hidden />}
          <span className="truncate">{busy.label}</span>
          <Loader2 className="size-3.5 animate-spin" aria-hidden />
        </div>
      )}

      <div className="flex items-end gap-2">
        <button type="button" onClick={() => inputRef.current?.click()} aria-label={g.chat.attach} className="grid size-11 shrink-0 place-items-center rounded-full text-muted transition-colors hover:bg-sunken hover:text-fg">
          <Paperclip className="size-5" aria-hidden />
        </button>
        <input ref={inputRef} type="file" hidden accept="image/*,.xlsx,.xlsm,.csv,.tsv" onChange={(e) => void add(e.target.files)} />

        {listening ? (
          <div className="flex h-11 min-w-0 flex-1 items-center gap-3 px-1" role="status">
            <span className="flex h-6 items-center gap-[3px]" aria-hidden>
              {Array.from({ length: 18 }).map((_, i) => (
                <motion.span
                  key={i}
                  className="w-[3px] rounded-full bg-[var(--accent)]"
                  animate={reduce ? { height: 8 } : { height: [6, 8 + ((i * 7) % 16), 6] }}
                  transition={{ duration: 0.7 + (i % 5) * 0.12, repeat: Infinity, ease: "easeInOut" }}
                />
              ))}
            </span>
            <span className="truncate text-ui text-muted">{g.chat.listening}</span>
          </div>
        ) : (
          <textarea
            ref={taRef}
            rows={1}
            value={text}
            autoFocus={autoFocus}
            onChange={(e) => setText(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                send();
              }
            }}
            placeholder={g.chat.placeholder}
            aria-label={g.chat.placeholder}
            className="min-h-11 min-w-0 flex-1 resize-none bg-transparent py-2.5 text-body text-fg outline-none placeholder:text-faint focus-visible:outline-none"
          />
        )}

        {text.trim() && !listening ? (
          <button type="button" onClick={send} aria-label={g.chat.send} className="grid size-11 shrink-0 place-items-center rounded-full bg-[var(--accent)] text-[var(--accent-fg)] transition-transform hover:scale-105 active:scale-95">
            <ArrowUp className="size-5" aria-hidden />
          </button>
        ) : (
          <button
            type="button"
            onClick={toggleMic}
            disabled={!!busy}
            aria-label={listening ? g.chat.stop : g.chat.mic}
            aria-pressed={listening}
            className={cn(
              "relative grid size-11 shrink-0 place-items-center rounded-full transition-colors",
              listening ? "bg-critical text-white" : "bg-[var(--accent)] text-[var(--accent-fg)] hover:brightness-110",
            )}
          >
            {listening && !reduce && <span aria-hidden className="absolute inset-0 animate-[pulse-ring_1.6s_ease-out_infinite] rounded-full bg-critical" />}
            {listening ? <Square className="relative size-4 fill-current" aria-hidden /> : <Mic className="size-5" aria-hidden />}
          </button>
        )}
      </div>
    </div>
  );
}
