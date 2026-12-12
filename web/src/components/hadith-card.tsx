"use client";

import { AnimatePresence, motion } from "motion/react";
import { Bookmark, BookmarkCheck, Check, ChevronDown, Copy, ExternalLink, GitCommitHorizontal, Info, Loader2 } from "lucide-react";
import { IsnadChain } from "@/components/isnad-chain";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { useAuth } from "@/components/providers";
import { api, GRADE_META, type Grade, type Hadith } from "@/lib/api";
import { cn } from "@/lib/utils";

type Tab = "ar" | "en" | "ur" | "roman";
const TABS: { id: Tab; label: string }[] = [
  { id: "ar", label: "العربية" },
  { id: "en", label: "English" },
  { id: "ur", label: "اردو" },
  { id: "roman", label: "Roman Urdu" },
];

const FLAG_LABEL: Record<string, string> = {
  mauquf: "Mawquf: words of a Companion",
  maqtu: "Maqtu': words of a Successor",
  mursal: "Mursal: chain missing the Companion",
  isnad_only: "Verdict on the chain only",
};

export function GradeBadge({ grade, className }: { grade: Grade; className?: string }) {
  const m = GRADE_META[grade];
  return (
    <span className={cn("inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-medium", m.className, className)}>
      {m.label}
    </span>
  );
}

export function HadithCard({ h, index, defaultTab = "en", highlighted }: {
  h: Hadith; index?: number; defaultTab?: Tab; highlighted?: boolean;
}) {
  const { user } = useAuth();
  const router = useRouter();
  const [tab, setTab] = useState<Tab>(defaultTab);
  const [expanded, setExpanded] = useState(false);
  const [roman, setRoman] = useState<string | null>(h.text_roman_ur);
  const [romanState, setRomanState] = useState<"idle" | "loading" | "error">("idle");
  const [copied, setCopied] = useState(false);
  const [saved, setSaved] = useState(false);
  const [showChain, setShowChain] = useState(false);

  const selectTab = async (t: Tab) => {
    setTab(t);
    if (t === "roman" && !roman && romanState !== "loading" && h.text_ur) {
      setRomanState("loading");
      try {
        const r = await api<{ text: string }>(`/api/hadith/${encodeURIComponent(h.id)}/roman-urdu`);
        setRoman(r.text);
        setRomanState("idle");
      } catch {
        setRomanState("error");
      }
    }
  };

  const text = { ar: h.text_ar, en: h.text_en, ur: h.text_ur, roman: roman ?? "" }[tab];
  const missing = !text && !(tab === "roman" && romanState === "loading");
  const long = (text?.length ?? 0) > 520;
  const ref = `${h.book_name} ${h.hadith_number}`;

  const copy = async () => {
    await navigator.clipboard.writeText(`${h.text_ar}\n\n${h.text_en}\n\n${ref} · ${GRADE_META[h.grade].label}\n${h.sunnah_url}`);
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  };
  const bookmark = async () => {
    if (!user) return router.push("/login");
    await api("/api/bookmarks", { method: "POST", body: JSON.stringify({ hadith_id: h.id }) });
    setSaved(true);
  };

  return (
    <motion.article
      id={`hadith-${h.id}`}
      layout
      initial={{ opacity: 0, y: 16, scale: 0.98 }}
      animate={{ opacity: 1, y: 0, scale: 1 }}
      transition={{ duration: 0.5, delay: (index ?? 0) * 0.08, ease: [0.22, 1, 0.36, 1] }}
      className={cn(
        "glass group relative overflow-hidden rounded-3xl transition-shadow duration-500",
        highlighted && "ring-2 ring-gold/60 shadow-[0_0_50px_-12px] shadow-gold/50",
      )}
    >
      <div className="pointer-events-none absolute inset-x-0 top-0 h-px bg-gradient-to-r from-transparent via-gold/60 to-transparent" />
      {/* header */}
      <div className="flex flex-wrap items-start justify-between gap-3 px-5 pt-5 sm:px-6">
        <div>
          <a href={h.sunnah_url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1.5 font-display text-lg hover:text-gold-soft">
            {ref} <ExternalLink className="h-3.5 w-3.5 opacity-50" />
          </a>
          {h.narrator && <p className="mt-0.5 text-sm text-muted">Narrated by {h.narrator}</p>}
        </div>
        <GradeBadge grade={h.grade} className="text-sm" />
      </div>

      {/* tabs */}
      <div className="mt-4 flex gap-1 overflow-x-auto px-4 sm:px-5" role="tablist">
        {TABS.map((t) => (
          <button key={t.id} role="tab" aria-selected={tab === t.id} onClick={() => selectTab(t.id)}
            className={cn("relative shrink-0 rounded-full px-3 py-1 text-sm transition", tab === t.id ? "text-night" : "text-muted hover:text-ivory")}>
            {tab === t.id && <motion.span layoutId={`tab-${h.id}`} className="absolute inset-0 rounded-full bg-gold-soft" transition={{ type: "spring", stiffness: 420, damping: 34 }} />}
            <span className={cn("relative", t.id === "ar" && "font-arabic", t.id === "ur" && "font-urdu")}>{t.label}</span>
          </button>
        ))}
      </div>

      {/* body */}
      <div className="relative px-5 pb-2 pt-4 sm:px-6">
        <AnimatePresence mode="wait">
          <motion.div key={tab} initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -6 }} transition={{ duration: 0.22 }}>
            {tab === "roman" && romanState === "loading" ? (
              <p className="flex items-center gap-2 text-muted"><Loader2 className="h-4 w-4 animate-spin" /> Transliterating…</p>
            ) : missing ? (
              <p className="text-muted">
                {tab === "roman" && romanState === "error" ? "Transliteration failed, please try again." : "This translation isn't available for this hadith."}
              </p>
            ) : (
              <div className={cn("relative", !expanded && long && "max-h-56 overflow-hidden")}>
                <p
                  lang={tab === "ar" ? "ar" : tab === "ur" ? "ur" : "en"}
                  className={cn(tab === "ar" ? "arabic text-ivory" : tab === "ur" ? "urdu text-ivory/95" : "leading-relaxed text-ivory/90")}
                >
                  {text}
                </p>
                {!expanded && long && <div className="absolute inset-x-0 bottom-0 h-16 bg-gradient-to-t from-[#0b241b] to-transparent" />}
              </div>
            )}
            {tab === "roman" && roman && (
              <p className="mt-2 flex items-center gap-1 text-xs text-muted"><Info className="h-3 w-3" /> Machine transliteration of the Urdu translation</p>
            )}
          </motion.div>
        </AnimatePresence>
        {long && !missing && (
          <button onClick={() => setExpanded((e) => !e)} className="mt-2 inline-flex items-center gap-1 text-sm text-gold-soft hover:underline">
            {expanded ? "Show less" : "Read full hadith"} <ChevronDown className={cn("h-4 w-4 transition", expanded && "rotate-180")} />
          </button>
        )}
      </div>

      {/* isnad chain */}
      <AnimatePresence>
        {showChain && (
          <motion.div initial={{ height: 0, opacity: 0 }} animate={{ height: "auto", opacity: 1 }} exit={{ height: 0, opacity: 0 }}
            className="mx-5 overflow-hidden border-t border-line/70 sm:mx-6">
            <div className="py-4">
              <p className="mb-3 text-xs tracking-widest text-muted uppercase">Chain of narration · auto-extracted</p>
              <IsnadChain chain={h.isnad ?? []} />
            </div>
          </motion.div>
        )}
      </AnimatePresence>

      {/* grades */}
      <div className="mx-5 mt-3 border-t border-line/70 py-4 sm:mx-6">
        <p className="mb-2 text-xs tracking-widest text-muted uppercase">Grading</p>
        <ul className="flex flex-wrap gap-2">
          {h.grades.length === 0 && <li className="text-sm text-muted">No grading recorded in the dataset.</li>}
          {h.grades.map((g) => (
            <li key={g.grader} className="rounded-2xl border border-line/80 bg-white/[0.02] px-3 py-1.5 text-sm" title={g.flags.map((f) => FLAG_LABEL[f]).join(" · ")}>
              <span className="text-muted">{g.grader}: </span>
              <span className={GRADE_META[g.grade].className.split(" ")[0]}>{g.raw}</span>
              {g.flags.length > 0 && <Info className="ml-1 inline h-3 w-3 text-muted" />}
            </li>
          ))}
        </ul>
      </div>

      {/* actions */}
      <div className="flex items-center gap-1 border-t border-line/50 px-4 py-2">
        <button onClick={copy} className="inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 text-sm text-muted hover:bg-white/5 hover:text-ivory">
          {copied ? <Check className="h-4 w-4 text-sahih" /> : <Copy className="h-4 w-4" />} {copied ? "Copied" : "Copy"}
        </button>
        <button onClick={bookmark} className="inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 text-sm text-muted hover:bg-white/5 hover:text-ivory">
          {saved ? <BookmarkCheck className="h-4 w-4 text-gold" /> : <Bookmark className="h-4 w-4" />} {saved ? "Saved" : "Save"}
        </button>
        {h.isnad?.length > 0 && (
          <button onClick={() => setShowChain((v) => !v)} aria-expanded={showChain}
            className="inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 text-sm text-muted hover:bg-white/5 hover:text-ivory">
            <GitCommitHorizontal className="h-4 w-4" /> {showChain ? "Hide isnad" : "Isnad"}
          </button>
        )}
        <span className="ml-auto pr-2 font-mono text-xs text-muted/60">{h.id}</span>
      </div>
    </motion.article>
  );
}
