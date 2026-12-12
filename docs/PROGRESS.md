# Progress log

## 2026-12-12 overnight session

### Done and verified
| Phase | What | Verified by |
|---|---|---|
| 0 Setup | Repo, docker-compose (Postgres :5433, Qdrant :6333, Redis :6380; your existing containers keep 5432/6379), CI lint+test workflow, `.env` (git-ignored) | containers healthy |
| 1 Data | 36,068 hadith × AR/EN/UR, 82,247 grades from 10 scholars, grade normaliser, narrator extraction, Postgres via Alembic | 17 unit tests, DB counts |
| 2 Index | 105,385 units embedded with bge-m3 on your Kaggle T4 (10 min), loaded into Qdrant (dense + sparse, int8) | exact count 105,385 |
| 3 Golden set | 528 items: 420 topic (en/ur/roman_ur/ar), 48 reference, 32 grade, 28 adversarial; also in LangSmith as `isnad-golden-v1` | file + LangSmith |
| 4–5 Agent | LangGraph, 13 nodes: guard → understand → route → retrieve → CRAG/LLM rerank → rewrite loop → generate → grounding (Self-RAG) → citation validation → memory | CLI runs: correct hadith, fabricated saying → "not found", injection blocked in 160 ms |
| 6 API | FastAPI: SSE chat, auth (argon2id, JWT, rotating refresh tokens with reuse detection), rate limits, conversations, bookmarks, Roman Urdu on demand | 30 tests incl. auth integration; live HTTP smoke test |
| 7 Web | Next.js 16: 3D girih hero, streaming chat with pipeline steps and citation chips, hadith cards (4 languages, per-scholar grades, animated isnad chain), explore, auth, bookmarks | `npm run build` passes, lint clean |
| 8 Voice | WebSocket: browser VAD → Groq Whisper → agent → edge-tts sentence streaming, barge-in, 3D audio-reactive orb | backend imports and route registered; **not yet tested with a real microphone** |
| 9 Evals | Fusion ablation, multi-query + rerank ablation, end-to-end agent eval in LangSmith (`agent-v1-ce7be01d`), CI gate with `thresholds.json` | results in `backend/evals_data/results/` |

### Measured (full tables in README → Results)
- Retrieval, 452 questions, R@10: sparse 0.339 · **dense 0.549** · equal RRF 0.524 · weighted RRF 0.551 · DBSF 0.522.
- Shipped pipeline (multi-query + dense + LLM rerank), 140-question subset: **MRR@10 0.435 (+37% vs dense), Hit@1 0.357 (+56%), R@10 0.650**. Roman Urdu R@10 rises from 0.20 to 0.69.
- Agent, 90 completed runs: **0% fabricated citations, 100% correct answer/refuse behaviour, 100% language match, faithfulness 0.997, grade attribution 0.966, hadith recall 76.6%**, p50 10.8 s.
- Agent search switched from equal-RRF hybrid to dense per query variant, based on these results.

### Bugs found and fixed during testing
- Registration crashed: refresh token inserted before its user (missing flush). Caught by the integration test.
- Roman Urdu answered in Urdu script: the LLM's language label is now corrected by script detection.
- The agent eval hit Groq's free **daily** token quota (gpt-oss-20b: 200k tokens/day), and 26 of 116 runs failed. The eval now excludes provider errors instead of scoring them as wrong answers.
- Kaggle's multi-GPU worker pool crashed inside the script runner: pinned to one GPU.

### Needs you
1. **Security: rotate the API keys** you pasted in chat (Groq, Gemini, LangSmith, Kaggle), then update `.env`. They're only in your local `.env`, but they also appear in this conversation.
2. Test voice in a browser with a microphone: `/voice` (Chrome; allow microphone access).
3. Google sign-in needs a Google OAuth Client ID (`GOOGLE_CLIENT_ID` in `.env`). Optional.
4. Optional: rerun the agent eval on a day with fresh Groq quota (`uv run python -m isnad.evals.agent_eval --prefix agent-v2`) to get a complete run of all 116 questions.
5. Deployment accounts (Neon, Qdrant Cloud, Upstash, Hugging Face Spaces, Vercel) when you want it live.

### How to run everything
```bash
docker compose -f infra/docker-compose.yml up -d
cd backend && uv run uvicorn isnad.api.main:app --port 8000     # API (first start loads the model, ~1 min)
cd web && npm run dev                                            # http://localhost:3000
```
