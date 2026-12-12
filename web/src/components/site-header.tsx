"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { motion } from "motion/react";
import { BookMarked, Compass, LogOut, MessageCircle, Mic } from "lucide-react";
import { useAuth } from "@/components/providers";
import { cn } from "@/lib/utils";

const NAV = [
  { href: "/chat", label: "Ask", icon: MessageCircle },
  { href: "/voice", label: "Voice", icon: Mic },
  { href: "/explore", label: "Explore", icon: Compass },
  { href: "/bookmarks", label: "Saved", icon: BookMarked },
];

export function Logo({ className }: { className?: string }) {
  return (
    <Link href="/" className={cn("flex items-center gap-2.5 group", className)} aria-label="Isnad AI home">
      <svg viewBox="0 0 40 40" className="h-8 w-8 transition-transform duration-700 group-hover:rotate-45" aria-hidden>
        <g fill="none" stroke="url(#lg)" strokeWidth="1.6">
          <rect x="9" y="9" width="22" height="22" />
          <rect x="9" y="9" width="22" height="22" transform="rotate(45 20 20)" />
          <circle cx="20" cy="20" r="4.5" />
        </g>
        <defs>
          <linearGradient id="lg" x1="0" x2="1" y1="0" y2="1">
            <stop offset="0" stopColor="#f6e7b8" />
            <stop offset="1" stopColor="#a67c2e" />
          </linearGradient>
        </defs>
      </svg>
      <span className="font-display text-xl tracking-tight">
        Isnad <span className="text-gold-gradient">AI</span>
      </span>
    </Link>
  );
}

export function SiteHeader() {
  const path = usePathname();
  const { user, logout } = useAuth();
  return (
    <header className="sticky top-0 z-40 border-b border-line/60 bg-night/70 backdrop-blur-xl">
      <div className="mx-auto flex h-16 max-w-7xl items-center justify-between px-4 sm:px-6">
        <Logo />
        <nav className="flex items-center gap-1 rounded-full border border-line/70 bg-white/[0.02] p-1">
          {NAV.map(({ href, label, icon: Icon }) => {
            const active = path.startsWith(href);
            return (
              <Link key={href} href={href} className="relative rounded-full px-3 py-1.5 text-sm sm:px-4">
                {active && (
                  <motion.span layoutId="nav-pill" className="absolute inset-0 rounded-full bg-gold/15 ring-1 ring-gold/30"
                    transition={{ type: "spring", stiffness: 380, damping: 30 }} />
                )}
                <span className={cn("relative flex items-center gap-1.5", active ? "text-gold-soft" : "text-muted hover:text-ivory")}>
                  <Icon className="h-4 w-4" />
                  <span className="hidden sm:inline">{label}</span>
                </span>
              </Link>
            );
          })}
        </nav>
        {user ? (
          <div className="flex items-center gap-3">
            <span className="hidden text-sm text-muted md:inline">{user.name}</span>
            <button onClick={logout} className="rounded-full p-2 text-muted hover:bg-white/5 hover:text-ivory" aria-label="Sign out">
              <LogOut className="h-4 w-4" />
            </button>
          </div>
        ) : (
          <Link href="/login" className="rounded-full bg-gold px-4 py-1.5 text-sm font-medium text-night transition hover:bg-gold-soft">
            Sign in
          </Link>
        )}
      </div>
    </header>
  );
}
