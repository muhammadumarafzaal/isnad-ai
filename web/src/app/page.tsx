import Link from "next/link";
import { ArrowRight, BookOpenCheck, Languages, Mic, ShieldCheck, Workflow } from "lucide-react";
import { SiteHeader } from "@/components/site-header";
import { Hero3D } from "@/components/hero-3d";
import { Reveal } from "@/components/reveal";
import { Chain3D, DemoOrb } from "@/components/landing-3d";

const STATS = [
  { value: "36,068", label: "hadith indexed" },
  { value: "9", label: "collections" },
  { value: "82,247", label: "scholar gradings" },
  { value: "4", label: "languages" },
];

const PRINCIPLES = [
  {
    icon: ShieldCheck,
    title: "Never invents a hadith",
    body: "The model only selects narrations by ID. Arabic text, translations and grades are loaded from the database. Every citation is verified before you see it.",
  },
  {
    icon: BookOpenCheck,
    title: "Grades with their scholars",
    body: "See al-Albani, Zubair Ali Zai, Shu'ayb al-Arna'ut and others side by side, in their own words. Agreement and disagreement are both shown.",
  },
  {
    icon: Languages,
    title: "Ask the way you speak",
    body: "English, اردو, Roman Urdu or العربية. Every hadith comes with the Arabic text and translations you can switch between.",
  },
  {
    icon: Mic,
    title: "Talk to it",
    body: "A real-time voice agent: ask aloud and hear the answer with its references. Interrupt it any time.",
  },
];

const RESULTS = [
  { value: "0%", label: "fabricated citations" },
  { value: "100%", label: "correct refusals of fake hadith" },
  { value: "0.997", label: "faithfulness (LLM judge)" },
  { value: "+37%", label: "MRR from re-query + rerank" },
];

const PIPELINE = [
  ["Guard", "Prompt-injection classifier and scope checks"],
  ["Understand", "Detects language and intent, rewrites into multiple search queries"],
  ["Retrieve", "Multi-query bge-m3 vector search over 105k passages, fused with RRF"],
  ["Rerank", "LLM listwise reranker keeps the 5 most relevant; none relevant → re-query"],
  ["Answer", "Cites hadith by ID only, in your language"],
  ["Ground", "A self-check rejects any unsupported claim"],
];

export default function Home() {
  return (
    <>
      <SiteHeader />
      <main className="flex-1">
        {/* Hero */}
        <section className="relative isolate overflow-hidden">
          <div className="absolute inset-0 -z-10 opacity-90">
            <Hero3D />
          </div>
          <div className="pointer-events-none absolute inset-0 -z-10 bg-gradient-to-b from-transparent via-night/30 to-night" />
          <div className="mx-auto flex min-h-[86vh] max-w-7xl flex-col justify-center px-6 py-24">
            <Reveal>
              <p className="mb-5 inline-flex items-center gap-2 rounded-full border border-line bg-night/50 px-3 py-1 text-xs tracking-widest text-gold-soft uppercase backdrop-blur">
                <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-sahih" /> Agentic RAG · 4 languages · Voice
              </p>
            </Reveal>
            <Reveal delay={0.08}>
              <h1 className="max-w-3xl font-display text-5xl leading-[1.05] tracking-tight sm:text-7xl">
                Every answer,
                <br />
                <span className="text-gold-gradient">with its chain.</span>
              </h1>
            </Reveal>
            <Reveal delay={0.16}>
              <p className="mt-4"><span className="arabic inline-block text-3xl text-gold-soft/80" lang="ar">إسناد</span></p>
              <p className="mt-4 max-w-xl text-lg text-muted">
                Ask about the Sunnah in English, Urdu, Roman Urdu or Arabic. Answers come only from Bukhari, Muslim, the
                Sunan and the Muwatta, with exact references and grades from named scholars.
              </p>
            </Reveal>
            <Reveal delay={0.24}>
              <div className="mt-9 flex flex-wrap gap-3">
                <Link href="/chat" className="group inline-flex items-center gap-2 rounded-full bg-gold px-6 py-3 font-medium text-night shadow-[0_0_40px_-8px] shadow-gold/60 transition hover:bg-gold-soft">
                  Ask a question <ArrowRight className="h-4 w-4 transition group-hover:translate-x-0.5" />
                </Link>
                <Link href="/voice" className="glass inline-flex items-center gap-2 rounded-full px-6 py-3 font-medium transition hover:border-gold/40">
                  <Mic className="h-4 w-4 text-gold" /> Talk to Isnad
                </Link>
              </div>
            </Reveal>
          </div>
        </section>

        {/* Stats */}
        <section className="mx-auto -mt-10 max-w-7xl px-6">
          <div className="glass grid grid-cols-2 divide-line rounded-3xl sm:grid-cols-4 sm:divide-x">
            {STATS.map((s, i) => (
              <Reveal key={s.label} delay={i * 0.06} className="p-6 text-center">
                <div className="font-display text-3xl text-gold-soft sm:text-4xl">{s.value}</div>
                <div className="mt-1 text-sm text-muted">{s.label}</div>
              </Reveal>
            ))}
          </div>
        </section>

        {/* Principles */}
        <section className="mx-auto max-w-7xl px-6 py-28">
          <Reveal>
            <h2 className="font-display text-4xl tracking-tight sm:text-5xl">Built on trust, not guesswork.</h2>
            <p className="mt-3 max-w-2xl text-muted">
              A hadith assistant has to be right. These rules are built into the system and checked on every answer.
            </p>
          </Reveal>
          <div className="mt-12 grid gap-5 sm:grid-cols-2">
            {PRINCIPLES.map(({ icon: Icon, title, body }, i) => (
              <Reveal key={title} delay={i * 0.07}>
                <div className="glass girih-bg group h-full rounded-3xl p-7 transition duration-500 hover:-translate-y-1 hover:border-gold/40">
                  <div className="mb-5 inline-flex rounded-2xl bg-gold/10 p-3 ring-1 ring-gold/25">
                    <Icon className="h-6 w-6 text-gold" />
                  </div>
                  <h3 className="text-xl font-medium">{title}</h3>
                  <p className="mt-2 leading-relaxed text-muted">{body}</p>
                </div>
              </Reveal>
            ))}
          </div>
        </section>

        {/* 3D isnad chain */}
        <section className="relative mx-auto grid max-w-7xl items-center gap-10 px-6 pb-28 lg:grid-cols-[1fr_1.2fr]">
          <Reveal>
            <span className="text-sm tracking-widest text-gold-soft uppercase">The isnad, visualised</span>
            <h2 className="mt-3 font-display text-4xl tracking-tight sm:text-5xl">Every hadith carries its chain.</h2>
            <p className="mt-4 max-w-md leading-relaxed text-muted">
              Isnad AI extracts the chain of narrators from the Arabic text and shows it with every answer. This is the
              chain of the first hadith in Sahih al-Bukhari. Drag to turn it; hover over a narrator.
            </p>
            <div className="mt-8 grid max-w-md grid-cols-2 gap-3">
              {RESULTS.map((r) => (
                <div key={r.label} className="glass rounded-2xl p-4">
                  <div className="font-display text-2xl text-gold-soft">{r.value}</div>
                  <div className="mt-0.5 text-xs text-muted">{r.label}</div>
                </div>
              ))}
            </div>
          </Reveal>
          <div className="relative h-[560px] overflow-hidden rounded-[2rem] border border-line/60 bg-[radial-gradient(ellipse_at_center,rgba(217,180,90,0.08),transparent_70%)]">
            <Chain3D />
          </div>
        </section>

        {/* Pipeline */}
        <section className="mx-auto max-w-7xl px-6 pb-32">
          <Reveal>
            <div className="flex items-center gap-3 text-gold-soft">
              <Workflow className="h-5 w-5" />
              <span className="text-sm tracking-widest uppercase">Under the hood</span>
            </div>
            <h2 className="mt-3 font-display text-4xl tracking-tight">What happens to each question</h2>
          </Reveal>
          <ol className="relative mt-12 grid gap-4 md:grid-cols-3 lg:grid-cols-6">
            {PIPELINE.map(([name, desc], i) => (
              <Reveal key={name} delay={i * 0.06}>
                <li className="glass relative h-full rounded-2xl p-5">
                  <span className="font-display text-sm text-gold/70">0{i + 1}</span>
                  <div className="mt-1 font-medium">{name}</div>
                  <p className="mt-1.5 text-sm leading-relaxed text-muted">{desc}</p>
                </li>
              </Reveal>
            ))}
          </ol>
        </section>
        {/* Voice CTA */}
        <section className="mx-auto max-w-7xl px-6 pb-32">
          <div className="glass girih-bg relative grid items-center gap-8 overflow-hidden rounded-[2rem] p-8 md:grid-cols-2 md:p-12">
            <Reveal>
              <span className="text-sm tracking-widest text-gold-soft uppercase">Voice agent</span>
              <h2 className="mt-3 font-display text-4xl tracking-tight sm:text-5xl">Just ask aloud.</h2>
              <p className="mt-4 max-w-md leading-relaxed text-muted">
                Speak in English, Urdu or Arabic. Isnad listens, finds the narrations and answers in your language,
                references included. Interrupt it any time; it stops and listens.
              </p>
              <div className="mt-8 flex flex-wrap gap-3">
                <Link href="/voice" className="group inline-flex items-center gap-2 rounded-full bg-gold px-6 py-3 font-medium text-night transition hover:bg-gold-soft">
                  <Mic className="h-4 w-4" /> Start talking
                </Link>
                <Link href="/explore" className="glass inline-flex items-center gap-2 rounded-full px-6 py-3 font-medium transition hover:border-gold/40">
                  Browse the collections <ArrowRight className="h-4 w-4" />
                </Link>
              </div>
            </Reveal>
            <div className="h-[340px] md:h-[400px]"><DemoOrb /></div>
          </div>
        </section>
      </main>
      <footer className="border-t border-line/60 py-8 text-center text-sm text-muted">
        Isnad AI does not issue fatwas. For religious rulings, please consult a qualified scholar.
      </footer>
    </>
  );
}
