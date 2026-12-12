export type Grade = "sahih" | "hasan" | "daif" | "very_daif" | "mawdu" | "unknown";

export interface GradeEntry {
  grader: string;
  raw: string;
  grade: Grade;
  flags: string[];
}

export interface Hadith {
  id: string;
  book: string;
  book_name: string;
  hadith_number: string;
  chapter_id: string | null;
  narrator: string | null;
  text_ar: string;
  text_en: string;
  text_ur: string;
  text_roman_ur: string | null;
  grade: Grade;
  grades: GradeEntry[];
  sunnah_url: string;
  isnad: string[];
}

export interface User {
  id: string;
  email: string;
  name: string;
  role: string;
  provider: string;
}

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

let refreshing: Promise<boolean> | null = null;

async function refreshSession(): Promise<boolean> {
  refreshing ??= fetch("/api/auth/refresh", { method: "POST", credentials: "include" })
    .then((r) => r.ok)
    .finally(() => setTimeout(() => (refreshing = null), 0));
  return refreshing;
}

/** fetch wrapper: JSON, cookies, one transparent refresh on 401. */
export async function api<T>(path: string, init: RequestInit = {}, retry = true): Promise<T> {
  const res = await fetch(path, {
    ...init,
    credentials: "include",
    headers: { "Content-Type": "application/json", ...(init.headers ?? {}) },
  });
  if (res.status === 401 && retry && !path.startsWith("/api/auth/")) {
    if (await refreshSession()) return api<T>(path, init, false);
  }
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    const detail = typeof body.detail === "string" ? body.detail : Array.isArray(body.detail) ? body.detail[0]?.msg : null;
    throw new ApiError(res.status, detail ?? `Request failed (${res.status})`);
  }
  return (res.status === 204 ? undefined : await res.json()) as T;
}

export type ChatEvent =
  | { event: "meta"; data: { thread_id: string } }
  | { event: "status"; data: { node: string; label: string } }
  | { event: "token"; data: { text: string } }
  | { event: "revise"; data: { reason: string } }
  | { event: "answer"; data: { text: string; hadith: Hadith[] } }
  | { event: "error"; data: { message: string } }
  | { event: "done"; data: { thread_id: string; total_ms: number; first_token_ms: number | null } };

/** POST + Server-Sent Events reader (EventSource only supports GET). */
export async function* streamChat(
  message: string,
  threadId: string | null,
  signal?: AbortSignal,
): AsyncGenerator<ChatEvent> {
  const res = await fetch("/api/chat/stream", {
    method: "POST",
    credentials: "include",
    headers: { "Content-Type": "application/json", Accept: "text/event-stream" },
    body: JSON.stringify({ message, thread_id: threadId }),
    signal,
  });
  if (!res.ok || !res.body) {
    const body = await res.json().catch(() => ({}));
    throw new ApiError(res.status, body.detail ?? "Could not reach Isnad AI");
  }
  const reader = res.body.pipeThrough(new TextDecoderStream()).getReader();
  let buf = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buf += value.replace(/\r\n/g, "\n");
    let idx: number;
    while ((idx = buf.indexOf("\n\n")) >= 0) {
      const raw = buf.slice(0, idx);
      buf = buf.slice(idx + 2);
      let event = "message";
      const data: string[] = [];
      for (const line of raw.split("\n")) {
        if (line.startsWith("event:")) event = line.slice(6).trim();
        else if (line.startsWith("data:")) data.push(line.slice(5).trimStart());
      }
      if (data.length) yield { event, data: JSON.parse(data.join("\n")) } as ChatEvent;
    }
  }
}

export const GRADE_META: Record<Grade, { label: string; className: string }> = {
  sahih: { label: "Sahih", className: "text-sahih border-sahih/40 bg-sahih/10" },
  hasan: { label: "Hasan", className: "text-hasan border-hasan/40 bg-hasan/10" },
  daif: { label: "Da'if", className: "text-daif border-daif/40 bg-daif/10" },
  very_daif: { label: "Very Da'if", className: "text-very-daif border-very-daif/40 bg-very-daif/10" },
  mawdu: { label: "Mawdu'", className: "text-mawdu border-mawdu/40 bg-mawdu/10" },
  unknown: { label: "Ungraded", className: "text-muted border-muted/30 bg-white/5" },
};
