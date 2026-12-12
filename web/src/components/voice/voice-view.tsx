"use client";

import dynamic from "next/dynamic";
import { AnimatePresence, motion } from "motion/react";
import { Mic, MicOff } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { HadithCard } from "@/components/hadith-card";
import type { OrbState } from "@/components/three/voice-orb";
import type { Hadith } from "@/lib/api";
import { cn } from "@/lib/utils";

const VoiceOrb = dynamic(() => import("@/components/three/voice-orb"), { ssr: false });

const LANGS = [
  { id: "en", label: "English" },
  { id: "ur", label: "اردو" },
  { id: "ar", label: "العربية" },
] as const;
type Lang = (typeof LANGS)[number]["id"];

const WS_URL = process.env.NEXT_PUBLIC_WS_URL ?? "ws://localhost:8000/api/voice";
const ORT_CDN = "https://cdn.jsdelivr.net/npm/onnxruntime-web@1.31.1/dist/";

/** 16 kHz mono Float32 PCM -> 16-bit WAV (what Whisper ingests best). */
function toWav(pcm: Float32Array, rate = 16000): ArrayBuffer {
  const buf = new ArrayBuffer(44 + pcm.length * 2);
  const v = new DataView(buf);
  const w = (o: number, s: string) => [...s].forEach((c, i) => v.setUint8(o + i, c.charCodeAt(0)));
  w(0, "RIFF"); v.setUint32(4, 36 + pcm.length * 2, true); w(8, "WAVE"); w(12, "fmt ");
  v.setUint32(16, 16, true); v.setUint16(20, 1, true); v.setUint16(22, 1, true);
  v.setUint32(24, rate, true); v.setUint32(28, rate * 2, true); v.setUint16(32, 2, true); v.setUint16(34, 16, true);
  w(36, "data"); v.setUint32(40, pcm.length * 2, true);
  pcm.forEach((s, i) => v.setInt16(44 + i * 2, Math.max(-1, Math.min(1, s)) * 0x7fff, true));
  return buf;
}

export function VoiceView() {
  const [lang, setLang] = useState<Lang>("en");
  const [state, setState] = useState<OrbState>("idle");
  const [active, setActive] = useState(false);
  const [transcript, setTranscript] = useState("");
  const [caption, setCaption] = useState("");
  const [hadith, setHadith] = useState<Hadith[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [latency, setLatency] = useState<number | null>(null);

  const level = useRef(0);
  const ws = useRef<WebSocket | null>(null);
  const vad = useRef<{ start: () => void; pause: () => void; destroy: () => void } | null>(null);
  const ctx = useRef<AudioContext | null>(null);
  const analyser = useRef<AnalyserNode | null>(null);
  const queue = useRef<Promise<void>>(Promise.resolve());
  const sources = useRef<Set<AudioBufferSourceNode>>(new Set());
  const raf = useRef<number>(0);

  const stopPlayback = useCallback(() => {
    sources.current.forEach((s) => { try { s.stop(); } catch {} });
    sources.current.clear();
    queue.current = Promise.resolve();
  }, []);

  /** queue MP3 sentences so they play back-to-back, in order */
  const enqueueAudio = useCallback((data: ArrayBuffer) => {
    const ac = ctx.current!;
    queue.current = queue.current.then(async () => {
      const buf = await ac.decodeAudioData(data.slice(0));
      await new Promise<void>((resolve) => {
        const src = ac.createBufferSource();
        src.buffer = buf;
        src.connect(analyser.current!);
        src.onended = () => { sources.current.delete(src); resolve(); };
        sources.current.add(src);
        setState("speaking");
        src.start();
      });
    });
  }, []);

  const connect = useCallback(() => {
    const sock = new WebSocket(WS_URL);
    sock.binaryType = "arraybuffer";
    sock.onopen = () => sock.send(JSON.stringify({ type: "config", lang }));
    sock.onmessage = (ev) => {
      if (ev.data instanceof ArrayBuffer) return enqueueAudio(ev.data);
      const m = JSON.parse(ev.data);
      if (m.type === "transcript") { setTranscript(m.text); setCaption(""); setHadith([]); setState("thinking"); }
      else if (m.type === "token") setCaption((c) => c + m.text);
      else if (m.type === "answer") { setCaption(m.text); setHadith(m.hadith ?? []); }
      else if (m.type === "done") {
        setLatency(m.first_audio_ms ?? null);
        queue.current.then(() => setState((s) => (s === "speaking" || s === "thinking" ? "listening" : s)));
      } else if (m.type === "error") { setError(m.message); setState("listening"); }
    };
    sock.onclose = () => { if (ws.current === sock) ws.current = null; };
    ws.current = sock;
  }, [lang, enqueueAudio]);

  async function start() {
    setError(null);
    try {
      ctx.current ??= new AudioContext();
      await ctx.current.resume();
      analyser.current ??= Object.assign(ctx.current.createAnalyser(), { fftSize: 256 });
      analyser.current.connect(ctx.current.destination);
      connect();
      const { MicVAD } = await import("@ricky0123/vad-web");
      vad.current = await MicVAD.new({
        model: "v5",
        baseAssetPath: "/vad/",
        onnxWASMBasePath: ORT_CDN,
        positiveSpeechThreshold: 0.6,
        redemptionMs: 600,
        onSpeechStart: () => {
          // barge-in: user talks over the agent -> stop audio and cancel the turn server-side
          if (sources.current.size) {
            stopPlayback();
            if (ws.current?.readyState === WebSocket.OPEN) ws.current.send(JSON.stringify({ type: "interrupt" }));
          }
          setState("listening");
        },
        onFrameProcessed: (_p, frame) => {
          let sum = 0;
          for (let i = 0; i < frame.length; i++) sum += frame[i] * frame[i];
          if (!sources.current.size) level.current = Math.min(1, Math.sqrt(sum / frame.length) * 8);
        },
        onSpeechEnd: (audio) => {
          // The socket may be (re)connecting: queue the clip until it opens (config is sent first in onopen).
          const cur = ws.current;
          if (!cur || cur.readyState === WebSocket.CLOSING || cur.readyState === WebSocket.CLOSED) connect();
          const sock = ws.current as WebSocket | null;
          const wav = toWav(audio);
          if (sock?.readyState === WebSocket.OPEN) sock.send(wav);
          else if (sock) sock.addEventListener("open", () => sock.send(wav), { once: true });
          setState("thinking");
        },
      });
      vad.current.start();
      setActive(true);
      setState("listening");
      // speaking level from the playback analyser
      const bins = new Uint8Array(analyser.current.frequencyBinCount);
      const tick = () => {
        if (sources.current.size && analyser.current) {
          analyser.current.getByteFrequencyData(bins);
          level.current = bins.reduce((a, b) => a + b, 0) / bins.length / 110;
        }
        raf.current = requestAnimationFrame(tick);
      };
      tick();
    } catch (e) {
      setError(e instanceof DOMException && e.name === "NotAllowedError" ? "Microphone permission was denied." : "Could not start the microphone.");
      stop();
    }
  }

  function stop() {
    vad.current?.destroy();
    vad.current = null;
    stopPlayback();
    ws.current?.close();
    cancelAnimationFrame(raf.current);
    level.current = 0;
    setActive(false);
    setState("idle");
  }

  useEffect(() => () => stop(), []); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    if (ws.current?.readyState === WebSocket.OPEN) ws.current.send(JSON.stringify({ type: "config", lang }));
  }, [lang]);

  const label = { idle: "Tap to start", listening: "Listening…", thinking: "Searching the collections…", speaking: "Speaking (talk to interrupt)" }[state];

  return (
    <div className="mx-auto flex w-full max-w-5xl flex-1 flex-col items-center px-4 py-8">
      <div className="glass flex gap-1 rounded-full p-1">
        {LANGS.map((l) => (
          <button key={l.id} onClick={() => setLang(l.id)}
            className={cn("rounded-full px-4 py-1.5 text-sm transition", lang === l.id ? "bg-gold-soft text-night" : "text-muted hover:text-ivory")}>
            {l.label}
          </button>
        ))}
      </div>

      <div className="relative mt-4 h-[46vh] w-full max-w-xl">
        <VoiceOrb state={state} level={level} />
      </div>

      <AnimatePresence mode="wait">
        <motion.p key={label} initial={{ opacity: 0, y: 4 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }} className="text-sm tracking-wide text-gold-soft">
          {label}
        </motion.p>
      </AnimatePresence>

      <button onClick={active ? stop : start} aria-label={active ? "Stop voice" : "Start voice"}
        className={cn("mt-5 rounded-full p-5 transition", active ? "bg-mawdu/20 text-mawdu ring-1 ring-mawdu/40" : "bg-gold text-night shadow-[0_0_50px_-6px] shadow-gold/70 hover:bg-gold-soft")}>
        {active ? <MicOff className="h-6 w-6" /> : <Mic className="h-6 w-6" />}
      </button>
      {error && <p role="alert" className="mt-4 text-sm text-mawdu">{error}</p>}

      {(transcript || caption) && (
        <div className="mt-10 w-full space-y-4">
          {transcript && <p dir="auto" className="text-center text-muted">“{transcript}”</p>}
          {caption && <div dir="auto" className="glass rounded-3xl px-6 py-4 leading-relaxed">{caption.replace(/\[\[([a-z]+):([0-9.]+)\]\]/g, "($1 $2)")}</div>}
          {latency && <p className="text-center text-xs text-muted/60">First audio in {(latency / 1000).toFixed(1)}s</p>}
          <div className="grid gap-4">{hadith.map((h, i) => <HadithCard key={h.id} h={h} index={i} defaultTab={lang === "en" ? "en" : lang} />)}</div>
        </div>
      )}
    </div>
  );
}
