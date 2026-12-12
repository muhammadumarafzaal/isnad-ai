"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useQueryClient } from "@tanstack/react-query";
import { motion } from "motion/react";
import { Loader2 } from "lucide-react";
import { useState } from "react";
import { Logo } from "@/components/site-header";
import { api, ApiError, type User } from "@/lib/api";
import { GoogleButton } from "@/components/google-button";

export function AuthForm({ mode }: { mode: "login" | "register" }) {
  const router = useRouter();
  const qc = useQueryClient();
  const [form, setForm] = useState({ name: "", email: "", password: "" });
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const body = mode === "login" ? { email: form.email, password: form.password } : form;
      const user = await api<User>(`/api/auth/${mode}`, { method: "POST", body: JSON.stringify(body) });
      qc.setQueryData(["me"], user);
      router.push("/chat");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Something went wrong");
    } finally {
      setLoading(false);
    }
  }

  async function google(credential: string) {
    setError(null);
    try {
      const user = await api<User>("/api/auth/google", { method: "POST", body: JSON.stringify({ credential }) });
      qc.setQueryData(["me"], user);
      router.push("/chat");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Google sign-in failed");
    }
  }

  const field = "w-full rounded-2xl border border-line bg-night/60 px-4 py-3 outline-none transition placeholder:text-muted/60 focus:border-gold/60";
  return (
    <div className="girih-bg flex min-h-screen items-center justify-center px-4">
      <motion.form onSubmit={submit} initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.6 }}
        className="glass w-full max-w-md rounded-3xl p-8 shadow-2xl shadow-black/50">
        <Logo />
        <h1 className="mt-8 font-display text-3xl">{mode === "login" ? "Welcome back" : "Create your account"}</h1>
        <p className="mt-1 text-sm text-muted">
          {mode === "login" ? "Your saved hadith and conversations are waiting." : "Save conversations and hadith, and get more questions per day."}
        </p>
        <div className="mt-8 space-y-3">
          {mode === "register" && (
            <input required maxLength={120} placeholder="Name" autoComplete="name" className={field}
              value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
          )}
          <input required type="email" placeholder="Email" autoComplete="email" className={field}
            value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} />
          <input required type="password" minLength={mode === "register" ? 8 : 1} maxLength={128} placeholder="Password"
            autoComplete={mode === "login" ? "current-password" : "new-password"} className={field}
            value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} />
        </div>
        {error && <p role="alert" className="mt-4 rounded-xl bg-mawdu/10 px-3 py-2 text-sm text-mawdu">{error}</p>}
        <button disabled={loading} className="mt-6 flex w-full items-center justify-center gap-2 rounded-2xl bg-gold py-3 font-medium text-night transition hover:bg-gold-soft disabled:opacity-60">
          {loading && <Loader2 className="h-4 w-4 animate-spin" />} {mode === "login" ? "Sign in" : "Create account"}
        </button>
        <GoogleButton onCredential={google} />
        <p className="mt-6 text-center text-sm text-muted">
          {mode === "login" ? "New here? " : "Already have an account? "}
          <Link href={mode === "login" ? "/register" : "/login"} className="text-gold-soft hover:underline">
            {mode === "login" ? "Create an account" : "Sign in"}
          </Link>
          {" · "}
          <Link href="/chat" className="hover:underline">Continue as guest</Link>
        </p>
      </motion.form>
    </div>
  );
}
