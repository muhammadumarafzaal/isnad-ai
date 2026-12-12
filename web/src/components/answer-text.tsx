"use client";

import { Fragment, type ReactNode } from "react";

const TAG = /\[\[([a-z]+:[0-9.]+)\]\]/g;
const BOOK: Record<string, string> = {
  bukhari: "Bukhari", muslim: "Muslim", abudawud: "Abu Dawud", tirmidhi: "Tirmidhi", nasai: "Nasa'i",
  ibnmajah: "Ibn Majah", malik: "Muwatta", nawawi: "Nawawi 40", qudsi: "Qudsi",
};

function inline(text: string, onCite: (id: string) => void, key: string): ReactNode[] {
  // **bold** + [[tag]] chips; everything else is plain text (never dangerouslySetInnerHTML).
  const out: ReactNode[] = [];
  text.split(/(\*\*[^*]+\*\*)/g).forEach((part, i) => {
    if (part.startsWith("**") && part.endsWith("**")) {
      out.push(<strong key={`${key}b${i}`} className="font-semibold text-ivory">{part.slice(2, -2)}</strong>);
      return;
    }
    let last = 0;
    for (const m of part.matchAll(TAG)) {
      out.push(part.slice(last, m.index));
      const [book, num] = m[1].split(":");
      out.push(
        <button key={`${key}t${i}${m.index}`} onClick={() => onCite(m[1])}
          className="mx-0.5 inline-flex translate-y-[-1px] items-center rounded-md border border-gold/30 bg-gold/10 px-1.5 py-0 text-[0.8em] font-medium text-gold-soft transition hover:bg-gold/20">
          {BOOK[book] ?? book} {num}
        </button>,
      );
      last = (m.index ?? 0) + m[0].length;
    }
    out.push(part.slice(last));
  });
  return out;
}

/** Minimal, safe renderer for the assistant's answer: paragraphs, bullet lists, bold, citation chips. */
export function AnswerText({ text, onCite, dir }: { text: string; onCite: (id: string) => void; dir?: "rtl" | "ltr" }) {
  const blocks = text.trim().split(/\n{2,}/);
  return (
    <div dir={dir} className="space-y-3 leading-relaxed text-ivory/90">
      {blocks.map((b, i) => {
        const lines = b.split("\n");
        if (lines.every((l) => /^\s*([-*•]|\d+\.)\s+/.test(l))) {
          return (
            <ul key={i} className="space-y-1.5 ps-5">
              {lines.map((l, j) => (
                <li key={j} className="list-disc marker:text-gold/60">{inline(l.replace(/^\s*([-*•]|\d+\.)\s+/, ""), onCite, `${i}-${j}`)}</li>
              ))}
            </ul>
          );
        }
        return (
          <p key={i}>
            {lines.map((l, j) => (
              <Fragment key={j}>{j > 0 && <br />}{inline(l.replace(/^#+\s*/, ""), onCite, `${i}-${j}`)}</Fragment>
            ))}
          </p>
        );
      })}
    </div>
  );
}

export const isRtl = (s: string) => /[؀-ۿ]/.test(s.slice(0, 80));
/** Urdu-only letters -> Nastaliq; other Arabic script -> Naskh (Amiri). */
export const rtlFont = (s: string) =>
  /[ٹڈڑںےہھکگپچژ]/.test(s) ? "font-urdu leading-loose" : "font-arabic text-lg leading-loose";
