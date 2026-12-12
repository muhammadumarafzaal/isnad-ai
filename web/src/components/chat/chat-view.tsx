"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { AnimatePresence, motion } from "motion/react";
import { ArrowUp, Check, Loader2, MessageSquarePlus, Square, Trash2 } from "lucide-react";
import { useRouter, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import { AnswerText, isRtl, rtlFont } from "@/components/answer-text";
import { HadithCard } from "@/components/hadith-card";
import { useAuth } from "@/components/providers";
import { api, ApiError, streamChat, type Hadith } from "@/lib/api";
import { cn } from "@/lib/utils";

interface Msg {
  id: string;
  role: "user" | "assistant";
  text: string;
  hadith?: Hadith[];
  steps?: { node: string; label: string }[];
  pending?: boolean;
  error?: boolean;
  ms?: number;
}

const SUGGESTIONS = [
  "What did the Prophet ﷺ say about patience during hardship?",
  "Namaz mein khushu ke baare mein koi hadees batayein",
  "والدین کے ساتھ حسن سلوک کے بارے میں حدیث",
  "Is the hadith \"seek knowledge even in China\" authentic?",
  "Show me Sahih Bukhari hadith 1",
  "ما فضل الصدقة في السر؟",
];

let uid = 0;
const nextId = () => `m${++uid}`;

export function ChatView() {
  const { user } = useAuth();
  const qc = useQueryClient();
  const router = useRouter();
  const params = useSearchParams();
  const [threadId, setThreadId] = useState<string | null>(params.get("c"));
  const [messages, setMessages] = useState<Msg[]>([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [highlight, setHighlight] = useState<string | null>(null);
  const abortRef = useRef<AbortController | null>(null);
  const bottomRef = useRef<HTMLDivElement>(null);

  const { data: conversations } = useQuery({
    queryKey: ["conversations", user?.id],
    queryFn: () => api<{ id: string; title: string }[]>("/api/conversations"),
    enabled: !!user,
  });

  // load an existing conversation from ?c=
  useEffect(() => {
    const c = params.get("c");
    if (!c || !user || c === threadId && messages.length) return;
    api<{ messages: { role: "user" | "assistant"; text: string; hadith?: Hadith[] }[] }>(`/api/conversations/${c}`)
      .then((d) => {
        setThreadId(c);
        setMessages(d.messages.map((m) => ({ ...m, id: nextId() })));
      })
      .catch(() => router.replace("/chat"));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [params, user]);

  useEffect(() => {
    // block body: scrollIntoView returns a Promise in recent Chromium, which must not be returned as a cleanup
    bottomRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages]);

  const cite = useCallback((id: string) => {
    document.getElementById(`hadith-${id}`)?.scrollIntoView({ behavior: "smooth", block: "center" });
    setHighlight(id);
    setTimeout(() => setHighlight(null), 1800);
  }, []);

  const update = (id: string, fn: (m: Msg) => Msg) => setMessages((ms) => ms.map((m) => (m.id === id ? fn(m) : m)));

  async function send(text: string) {
    const q = text.trim();
    if (!q || busy) return;
    setInput("");
    setBusy(true);
    const aid = nextId();
    setMessages((ms) => [...ms, { id: nextId(), role: "user", text: q }, { id: aid, role: "assistant", text: "", steps: [], pending: true }]);
    const ctrl = new AbortController();
    abortRef.current = ctrl;
    try {
      for await (const ev of streamChat(q, threadId, ctrl.signal)) {
        switch (ev.event) {
          case "meta":
            if (!threadId) {
              setThreadId(ev.data.thread_id);
              if (user) window.history.replaceState(null, "", `/chat?c=${ev.data.thread_id}`);
            }
            break;
          case "status":
            update(aid, (m) => ({ ...m, steps: [...(m.steps ?? []).filter((s) => s.node !== ev.data.node), ev.data] }));
            break;
          case "token":
            update(aid, (m) => ({ ...m, text: m.text + ev.data.text }));
            break;
          case "revise":
            update(aid, (m) => ({ ...m, text: "" }));
            break;
          case "answer":
            update(aid, (m) => ({ ...m, text: ev.data.text, hadith: ev.data.hadith }));
            break;
          case "error":
            update(aid, (m) => ({ ...m, text: ev.data.message, error: true }));
            break;
          case "done":
            update(aid, (m) => ({ ...m, pending: false, ms: ev.data.total_ms }));
            break;
        }
      }
    } catch (e) {
      if (!ctrl.signal.aborted) {
        const msg = e instanceof ApiError ? e.message : "Connection lost. Please try again.";
        update(aid, (m) => ({ ...m, text: msg, error: true }));
      }
    } finally {
      update(aid, (m) => ({ ...m, pending: false }));
      setBusy(false);
      if (user) qc.invalidateQueries({ queryKey: ["conversations"] });
    }
  }

  const newChat = () => {
    abortRef.current?.abort();
    setThreadId(null);
    setMessages([]);
    router.replace("/chat");
  };

  const remove = async (id: string) => {
    await api(`/api/conversations/${id}`, { method: "DELETE" });
    qc.invalidateQueries({ queryKey: ["conversations"] });
    if (id === threadId) newChat();
  };

  return (
    <div className="mx-auto flex w-full max-w-7xl flex-1 gap-6 px-4 py-6 sm:px-6">
      {/* sidebar */}
      <aside className="hidden w-64 shrink-0 lg:block">
        <button onClick={newChat} className="glass flex w-full items-center gap-2 rounded-2xl px-4 py-3 text-sm transition hover:border-gold/40">
          <MessageSquarePlus className="h-4 w-4 text-gold" /> New conversation
        </button>
        <div className="mt-5 space-y-1">
          {!user && <p className="px-2 text-sm text-muted">Sign in to save your conversations.</p>}
          {conversations?.map((c) => (
            <div key={c.id} className={cn("group flex items-center rounded-xl text-sm transition", c.id === threadId ? "bg-gold/10 text-gold-soft" : "text-muted hover:bg-white/5")}>
              <button onClick={() => router.push(`/chat?c=${c.id}`)} className="flex-1 truncate px-3 py-2 text-left">{c.title}</button>
              <button onClick={() => remove(c.id)} aria-label="Delete conversation" className="p-2 opacity-0 transition group-hover:opacity-100 hover:text-mawdu">
                <Trash2 className="h-3.5 w-3.5" />
              </button>
            </div>
          ))}
        </div>
      </aside>

      {/* conversation */}
      <section className="flex min-h-[calc(100vh-7rem)] flex-1 flex-col">
        <div className="flex-1 space-y-8 pb-6">
          {messages.length === 0 && <Empty onPick={send} />}
          {messages.map((m) =>
            m.role === "user" ? (
              <motion.div key={m.id} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} className="flex justify-end">
                <div dir={isRtl(m.text) ? "rtl" : "ltr"} className={cn("max-w-[85%] rounded-3xl rounded-br-md bg-gold/15 px-5 py-3 ring-1 ring-gold/25", isRtl(m.text) && rtlFont(m.text))}>
                  {m.text}
                </div>
              </motion.div>
            ) : (
              <div key={m.id} className="space-y-4">
                {m.pending && <Steps steps={m.steps ?? []} />}
                {m.text && (
                  <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }}
                    className={cn("glass rounded-3xl rounded-tl-md px-5 py-4 sm:px-6", m.error && "border-mawdu/40")}>
                    <AnswerText text={m.text} onCite={cite} dir={isRtl(m.text) ? "rtl" : "ltr"} />
                    {m.pending && <span className="ml-1 inline-block h-4 w-1.5 animate-pulse bg-gold align-middle" />}
                    {!m.pending && m.ms && <p className="mt-3 text-xs text-muted/60">Answered in {(m.ms / 1000).toFixed(1)}s</p>}
                  </motion.div>
                )}
                {m.hadith && m.hadith.length > 0 && (
                  <div className="grid gap-4">
                    {m.hadith.map((h, i) => (
                      <HadithCard key={h.id} h={h} index={i} highlighted={highlight === h.id} defaultTab={isRtl(m.text) ? "ur" : "en"} />
                    ))}
                  </div>
                )}
              </div>
            ),
          )}
          <div ref={bottomRef} />
        </div>

        {/* composer */}
        <form onSubmit={(e) => { e.preventDefault(); send(input); }} className="sticky bottom-4">
          <div className="glass flex items-end gap-2 rounded-3xl p-2 pl-5 shadow-2xl shadow-black/40 focus-within:border-gold/50">
            <textarea
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(input); } }}
              dir="auto"
              rows={1}
              maxLength={2000}
              placeholder="Ask about any hadith… (English, اردو, Roman Urdu, العربية)"
              className="max-h-40 min-h-[2.75rem] flex-1 resize-none bg-transparent py-2.5 outline-none placeholder:text-muted/70"
            />
            {busy ? (
              <button type="button" onClick={() => abortRef.current?.abort()} aria-label="Stop" className="rounded-2xl bg-white/10 p-3 hover:bg-white/15">
                <Square className="h-4 w-4" />
              </button>
            ) : (
              <button type="submit" disabled={!input.trim()} aria-label="Send" className="rounded-2xl bg-gold p-3 text-night transition hover:bg-gold-soft disabled:opacity-40">
                <ArrowUp className="h-4 w-4" />
              </button>
            )}
          </div>
          <p className="mt-2 text-center text-xs text-muted/70">Answers cite only verified collections. Isnad AI does not issue fatwas.</p>
        </form>
      </section>
    </div>
  );
}

function Steps({ steps }: { steps: { node: string; label: string }[] }) {
  return (
    <div className="flex flex-wrap gap-2">
      <AnimatePresence>
        {steps.map((s, i) => {
          const last = i === steps.length - 1;
          return (
            <motion.span key={s.node} initial={{ opacity: 0, scale: 0.9 }} animate={{ opacity: 1, scale: 1 }}
              className={cn("inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs",
                last ? "border-gold/40 bg-gold/10 text-gold-soft" : "border-line text-muted")}>
              {last ? <Loader2 className="h-3 w-3 animate-spin" /> : <Check className="h-3 w-3 text-sahih" />} {s.label}
            </motion.span>
          );
        })}
      </AnimatePresence>
    </div>
  );
}

function Empty({ onPick }: { onPick: (q: string) => void }) {
  return (
    <div className="flex flex-col items-center pt-[8vh] text-center">
      <motion.div initial={{ rotate: -45, opacity: 0 }} animate={{ rotate: 0, opacity: 1 }} transition={{ duration: 1.2, ease: [0.22, 1, 0.36, 1] }}>
        <svg viewBox="0 0 40 40" className="h-16 w-16" aria-hidden>
          <g fill="none" stroke="#d9b45a" strokeWidth="1.2">
            <rect x="9" y="9" width="22" height="22" />
            <rect x="9" y="9" width="22" height="22" transform="rotate(45 20 20)" />
            <circle cx="20" cy="20" r="4.5" />
          </g>
        </svg>
      </motion.div>
      <h1 className="mt-6 font-display text-4xl tracking-tight">What would you like to know?</h1>
      <p className="mt-2 text-muted">Every hadith comes with its reference and grading.</p>
      <div className="mt-10 grid w-full max-w-3xl gap-3 sm:grid-cols-2">
        {SUGGESTIONS.map((s, i) => (
          <motion.button key={s} onClick={() => onPick(s)} dir="auto"
            initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.15 + i * 0.05 }}
            className={cn("glass rounded-2xl px-4 py-3 text-left text-sm text-ivory/85 transition hover:-translate-y-0.5 hover:border-gold/40", isRtl(s) && `${rtlFont(s)} text-right`)}>
            {s}
          </motion.button>
        ))}
      </div>
    </div>
  );
}
