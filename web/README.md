# Isnad AI: web

Next.js 16 (App Router, Turbopack, Cache Components) · Tailwind 4 · Motion · React Three Fiber · TanStack Query.

```bash
npm install        # also copies the Silero VAD model to public/vad (postinstall)
npm run dev        # http://localhost:3000 (expects the API on :8000)
```

| Env var | Default | Purpose |
|---|---|---|
| `API_URL` | `http://localhost:8000` | Server-side rewrite target for `/api/*`, so the API is same-origin and cookies are first-party |
| `NEXT_PUBLIC_WS_URL` | `ws://localhost:8000/api/voice` | Voice WebSocket (rewrites don't proxy WebSockets) |

Main pieces:
- `src/components/three/girih-scene.tsx`: 3D hero with extruded 8- and 12-fold stars, metallic PBR, bloom and pointer parallax
- `src/components/three/voice-orb.tsx`: audio-reactive orb (simplex-noise vertex displacement, Fresnel glow)
- `src/components/chat/chat-view.tsx`: SSE streaming chat with live pipeline steps and citation chips
- `src/components/hadith-card.tsx`: Arabic / English / Urdu / Roman Urdu tabs, per-scholar grades, animated isnad chain
- `src/components/voice/voice-view.tsx`: VAD, 16 kHz WAV, WebSocket, sentence-level audio queue, barge-in
