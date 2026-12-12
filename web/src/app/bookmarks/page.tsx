"use client";

import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { SiteHeader } from "@/components/site-header";
import { HadithCard } from "@/components/hadith-card";
import { useAuth } from "@/components/providers";
import { api, type Hadith } from "@/lib/api";

export default function BookmarksPage() {
  const { user, loading } = useAuth();
  const { data } = useQuery({ queryKey: ["bookmarks"], queryFn: () => api<Hadith[]>("/api/bookmarks"), enabled: !!user });
  return (
    <>
      <SiteHeader />
      <main className="mx-auto w-full max-w-4xl px-4 py-8 sm:px-6">
        <h1 className="font-display text-4xl tracking-tight">Saved hadith</h1>
        {!loading && !user && (
          <p className="mt-4 text-muted"><Link href="/login" className="text-gold-soft hover:underline">Sign in</Link> to save hadith and read them later.</p>
        )}
        {user && data?.length === 0 && <p className="mt-4 text-muted">Nothing saved yet. Use the Save button on any hadith.</p>}
        <div className="mt-8 space-y-4">{data?.map((h, i) => <HadithCard key={h.id} h={h} index={i} />)}</div>
      </main>
    </>
  );
}
