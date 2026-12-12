"use client";

import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { motion } from "motion/react";
import { ChevronLeft, ChevronRight, Loader2, Search } from "lucide-react";
import { useState } from "react";
import { HadithCard } from "@/components/hadith-card";
import { api, GRADE_META, type Grade, type Hadith } from "@/lib/api";
import { cn } from "@/lib/utils";

interface Collection { slug: string; name: string; hadith_count: number }
interface Chapter { id: string; title_en: string | null; title_ar: string | null }
const GRADES: Grade[] = ["sahih", "hasan", "daif", "very_daif", "mawdu"];

export function ExploreView() {
  const [book, setBook] = useState("bukhari");
  const [chapter, setChapter] = useState<string | null>(null);
  const [grade, setGrade] = useState<Grade | null>(null);
  const [page, setPage] = useState(1);
  const [q, setQ] = useState("");
  const [submitted, setSubmitted] = useState("");

  const { data: collections } = useQuery({ queryKey: ["collections"], queryFn: () => api<Collection[]>("/api/collections") });
  const { data: chapters } = useQuery({ queryKey: ["chapters", book], queryFn: () => api<Chapter[]>(`/api/collections/${book}/chapters`) });
  const list = useQuery({
    queryKey: ["list", book, chapter, grade, page],
    queryFn: () => {
      const p = new URLSearchParams({ page: String(page), size: "10" });
      if (chapter) p.set("chapter", chapter);
      if (grade) p.set("grade", grade);
      return api<{ total: number; items: Hadith[] }>(`/api/collections/${book}/hadith?${p}`);
    },
    enabled: !submitted,
    placeholderData: keepPreviousData,
  });
  const search = useQuery({
    queryKey: ["search", submitted, book, grade],
    queryFn: () => {
      const p = new URLSearchParams({ q: submitted, k: "12" });
      if (grade) p.append("grade", grade);
      return api<{ items: Hadith[] }>(`/api/search?${p}`);
    },
    enabled: !!submitted,
  });
  const items = submitted ? search.data?.items : list.data?.items;
  const loading = submitted ? search.isFetching : list.isFetching;
  const pages = Math.max(1, Math.ceil((list.data?.total ?? 0) / 10));

  return (
    <div className="mx-auto w-full max-w-7xl px-4 py-8 sm:px-6">
      <h1 className="font-display text-4xl tracking-tight">Explore the collections</h1>
      <p className="mt-1 text-muted">Browse by book and chapter, or search by meaning in any language.</p>

      <form onSubmit={(e) => { e.preventDefault(); setSubmitted(q.trim()); }} className="glass mt-6 flex items-center gap-3 rounded-2xl px-4 py-2 focus-within:border-gold/50">
        <Search className="h-4 w-4 text-muted" />
        <input value={q} onChange={(e) => { setQ(e.target.value); if (!e.target.value) setSubmitted(""); }} dir="auto"
          placeholder="Search by meaning: e.g. kindness to neighbours, صلة الرحم, sabr…" className="flex-1 bg-transparent py-2 outline-none placeholder:text-muted/60" />
        {loading && <Loader2 className="h-4 w-4 animate-spin text-gold" />}
      </form>

      <div className="mt-6 flex gap-2 overflow-x-auto pb-2">
        {collections?.map((c) => (
          <button key={c.slug} onClick={() => { setBook(c.slug); setChapter(null); setPage(1); setSubmitted(""); }}
            className={cn("relative shrink-0 rounded-full px-4 py-2 text-sm transition", book === c.slug && !submitted ? "text-night" : "glass text-muted hover:text-ivory")}>
            {book === c.slug && !submitted && <motion.span layoutId="book-pill" className="absolute inset-0 rounded-full bg-gold-soft" />}
            <span className="relative">{c.name} <span className="opacity-60">· {c.hadith_count.toLocaleString()}</span></span>
          </button>
        ))}
      </div>

      <div className="mt-2 flex flex-wrap gap-2">
        {GRADES.map((g) => (
          <button key={g} onClick={() => { setGrade(grade === g ? null : g); setPage(1); }}
            className={cn("rounded-full border px-3 py-1 text-xs transition", grade === g ? GRADE_META[g].className : "border-line text-muted hover:text-ivory")}>
            {GRADE_META[g].label}
          </button>
        ))}
      </div>

      <div className="mt-8 grid gap-6 lg:grid-cols-[18rem_1fr]">
        {!submitted && (
          <aside className="glass max-h-[70vh] overflow-y-auto rounded-3xl p-2 lg:sticky lg:top-24">
            <button onClick={() => { setChapter(null); setPage(1); }} className={cn("w-full rounded-xl px-3 py-2 text-left text-sm", !chapter ? "bg-gold/10 text-gold-soft" : "text-muted hover:bg-white/5")}>
              All chapters
            </button>
            {chapters?.map((c) => (
              <button key={c.id} onClick={() => { setChapter(c.id); setPage(1); }}
                className={cn("w-full rounded-xl px-3 py-2 text-left text-sm", chapter === c.id ? "bg-gold/10 text-gold-soft" : "text-muted hover:bg-white/5")}>
                <span className="mr-2 font-mono text-xs opacity-50">{c.id}</span>{c.title_en}
              </button>
            ))}
          </aside>
        )}
        <div className={cn("space-y-4", submitted && "lg:col-span-2")}>
          {items?.length === 0 && <p className="text-muted">No hadith match these filters.</p>}
          {items?.map((h, i) => <HadithCard key={h.id} h={h} index={i} />)}
          {!submitted && pages > 1 && (
            <div className="flex items-center justify-center gap-4 pt-4">
              <button disabled={page <= 1} onClick={() => setPage(page - 1)} aria-label="Previous page" className="glass rounded-full p-2 disabled:opacity-30"><ChevronLeft className="h-4 w-4" /></button>
              <span className="text-sm text-muted">Page {page} of {pages}</span>
              <button disabled={page >= pages} onClick={() => setPage(page + 1)} aria-label="Next page" className="glass rounded-full p-2 disabled:opacity-30"><ChevronRight className="h-4 w-4" /></button>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
