"use client";

import { motion } from "motion/react";

/** Animated narrator chain: compiler's teacher -> ... -> Companion -> the Prophet ﷺ (right-to-left). */
export function IsnadChain({ chain }: { chain: string[] }) {
  if (!chain.length) return <p className="text-sm text-muted">No chain could be extracted for this narration.</p>;
  return (
    <div dir="rtl" className="relative flex flex-wrap items-center gap-y-3">
      {chain.map((name, i) => {
        const prophet = i === chain.length - 1 && name.includes("ﷺ");
        return (
          <motion.div key={`${name}-${i}`} className="flex items-center"
            initial={{ opacity: 0, x: 14 }} animate={{ opacity: 1, x: 0 }} transition={{ delay: i * 0.12, duration: 0.45, ease: [0.22, 1, 0.36, 1] }}>
            <span className={prophet
              ? "rounded-2xl bg-gold/20 px-3 py-1.5 font-arabic text-lg text-gold-soft ring-1 ring-gold/50 shadow-[0_0_24px_-6px] shadow-gold/60"
              : "rounded-2xl border border-line bg-white/[0.03] px-3 py-1.5 font-arabic text-base text-ivory/90"}>
              {name}
            </span>
            {i < chain.length - 1 && (
              <motion.svg width="34" height="12" viewBox="0 0 34 12" className="mx-1 text-gold/60" aria-hidden
                initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ delay: i * 0.12 + 0.2 }}>
                <motion.path d="M32 6 H4 M9 1 L3 6 L9 11" fill="none" stroke="currentColor" strokeWidth="1.4"
                  initial={{ pathLength: 0 }} animate={{ pathLength: 1 }} transition={{ delay: i * 0.12 + 0.2, duration: 0.4 }} />
              </motion.svg>
            )}
          </motion.div>
        );
      })}
    </div>
  );
}
