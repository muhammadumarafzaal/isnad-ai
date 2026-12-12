# Git: create the repo, commit the history, push

Run these in **Git Bash** from the repository root (`HadithRAG/`). Each block is safe to paste in one go.

## 0. One-time setup

```bash
cd ~/projects/HadithRAG
git config --global user.name  "Your Name"          # skip if already set
git config --global user.email "you@example.com"    # use your GitHub email
git init                                   # harmless if .git already exists
git symbolic-ref HEAD refs/heads/main      # use "main" as the branch name
```

Sanity check before the first commit. **Neither `.env` nor `web/.env.local` may appear**:

```bash
git status --short --ignored | grep -E "\.env|\.local" || true   # both must show as "!!" (ignored)
```

## 1. Commit history (47 commits)

```bash
# ── Foundation ─────────────────────────────────────────────────────────────
git add .gitignore .gitattributes .env.example
git commit -m "chore: initialise repository with ignore rules and env template"

git add PLAN.md
git commit -m "docs: add project plan and phased roadmap"

git add infra/docker-compose.yml
git commit -m "chore(infra): add docker compose for Postgres 17, Qdrant and Redis"

git add backend/pyproject.toml backend/uv.lock backend/src/isnad/__init__.py
git commit -m "build(backend): set up uv project with CPU-only torch and lint config"

git add backend/src/isnad/config.py
git commit -m "feat(config): add typed settings with weak-secret guard"

git add backend/src/isnad/db
git commit -m "feat(db): add SQLAlchemy models for corpus, users, tokens and bookmarks"

git add backend/alembic.ini backend/migrations/env.py backend/migrations/script.py.mako backend/migrations/README backend/migrations/versions
git commit -m "feat(db): add Alembic migrations for corpus and auth schema"

# ── Data ingestion ─────────────────────────────────────────────────────────
git add backend/src/isnad/ingest/__init__.py backend/src/isnad/ingest/download.py
git commit -m "feat(ingest): download Arabic, English and Urdu editions of 9 collections"

git add backend/src/isnad/ingest/grades.py backend/tests/test_grades.py
git commit -m "feat(ingest): normalise 82k scholar gradings into canonical grades"

git add backend/src/isnad/ingest/build.py
git commit -m "feat(ingest): merge editions into a unified 36k-hadith corpus"

git add backend/src/isnad/ingest/load.py
git commit -m "feat(ingest): bulk-load corpus and gradings into Postgres"

git add backend/src/isnad/ingest/isnad_chain.py backend/tests/test_isnad_chain.py
git commit -m "feat(ingest): extract narrator chains (isnad) from Arabic text"

# ── Indexing ───────────────────────────────────────────────────────────────
git add backend/src/isnad/index/__init__.py backend/src/isnad/index/prepare.py
git commit -m "feat(index): build 105k multilingual retrieval units with chapter context"

git add backend/kaggle
git commit -m "feat(index): add Kaggle T4 job for bge-m3 dense and sparse embeddings"

git add backend/src/isnad/index/qdrant_load.py
git commit -m "feat(index): load hybrid vectors into Qdrant with int8 quantization"

# ── RAG agent ──────────────────────────────────────────────────────────────
git add backend/src/isnad/rag/__init__.py backend/src/isnad/rag/llm.py
git commit -m "feat(rag): add LLM factory with Groq models and Gemini fallback"

git add backend/src/isnad/rag/retriever.py
git commit -m "feat(rag): add hybrid retriever with multi-query fusion and reranking"

git add backend/src/isnad/rag/repository.py
git commit -m "feat(rag): hydrate hadith, translations, grades and isnad from Postgres"

git add backend/src/isnad/rag/guardrails.py
git commit -m "feat(rag): add prompt-injection guard and citation validator"

git add backend/src/isnad/rag/prompts.py
git commit -m "feat(rag): add multilingual prompts and refusal templates"

git add backend/src/isnad/rag/agent.py
git commit -m "feat(rag): build LangGraph agent with CRAG re-query and Self-RAG grounding"

git add backend/src/isnad/rag/cli.py
git commit -m "feat(rag): add interactive CLI for the agent"

# ── API ────────────────────────────────────────────────────────────────────
git add backend/src/isnad/api/__init__.py backend/src/isnad/api/security.py backend/src/isnad/api/deps.py
git commit -m "feat(api): add argon2 hashing, JWT, rotating refresh tokens and rate limits"

git add backend/src/isnad/api/runtime.py
git commit -m "feat(api): run agent with Postgres checkpointer and long-term store"

git add backend/src/isnad/api/routes/__init__.py backend/src/isnad/api/routes/auth.py backend/tests/test_auth_integration.py
git commit -m "feat(api): add register, login, Google OAuth, refresh and logout"

git add backend/src/isnad/api/routes/chat.py
git commit -m "feat(api): stream agent answers over Server-Sent Events"

git add backend/src/isnad/api/routes/hadith.py
git commit -m "feat(api): add collection browsing, search, Roman Urdu and bookmarks"

git add backend/src/isnad/api/routes/voice.py
git commit -m "feat(voice): add WebSocket voice pipeline with Whisper STT and streaming TTS"

git add backend/src/isnad/api/main.py backend/tests/test_security_and_guardrails.py
git commit -m "feat(api): wire FastAPI app with CORS, security headers and warm-up"

git add backend/Dockerfile backend/.dockerignore
git commit -m "build(backend): add production Dockerfile with baked-in embedding model"

git add .github/workflows/ci.yml
git commit -m "ci: run ruff and pytest on every push"

# ── Web app ────────────────────────────────────────────────────────────────
git add web/package.json web/package-lock.json web/tsconfig.json web/next.config.ts web/eslint.config.mjs \
        web/.gitignore web/.env.example web/README.md web/AGENTS.md web/public web/scripts web/src/app/favicon.ico
git commit -m "chore(web): scaffold Next.js 16 app with API proxy and VAD assets"

git add web/src/app/globals.css web/src/app/layout.tsx web/src/lib web/src/components/providers.tsx \
        web/src/components/reveal.tsx web/src/components/site-header.tsx
git commit -m "feat(web): add design system, typed API client and auth context"

git add web/src/components/hero-3d.tsx web/src/components/three/girih-scene.tsx web/src/components/three/chain-scene.tsx \
        web/src/components/landing-3d.tsx web/src/app/page.tsx
git commit -m "feat(web): build 3D landing page with girih hero and interactive isnad chain"

git add web/src/components/hadith-card.tsx web/src/components/isnad-chain.tsx web/src/components/answer-text.tsx
git commit -m "feat(web): add hadith cards with 4 languages, scholar grades and isnad"

git add web/src/components/chat web/src/app/chat
git commit -m "feat(web): add streaming chat with live pipeline status and citations"

git add web/src/components/explore web/src/app/explore web/src/app/bookmarks
git commit -m "feat(web): add collection explorer and bookmarks"

git add web/src/components/auth-form.tsx web/src/components/google-button.tsx web/src/app/login web/src/app/register
git commit -m "feat(web): add sign-in and registration with Google Identity Services"

git add web/src/components/voice web/src/components/three/voice-orb.tsx web/src/app/voice
git commit -m "feat(web): add real-time voice agent with audio-reactive 3D orb and barge-in"

# ── Evaluation ─────────────────────────────────────────────────────────────
git add backend/src/isnad/evals/__init__.py backend/src/isnad/evals/build_golden.py backend/evals_data/golden_v1.jsonl
git commit -m "feat(evals): build 528-question golden set across 4 languages"

git add backend/src/isnad/evals/retrieval_eval.py backend/evals_data/results/retrieval_*.json
git commit -m "feat(evals): add retrieval ablation (sparse, dense, fusion, multi-query, rerank)"

git add backend/src/isnad/evals/agent_eval.py backend/evals_data/agent_subset_v1.json backend/evals_data/results/agent-v1.json
git commit -m "feat(evals): add end-to-end LangSmith eval with LLM-as-judge"

git add backend/evals_data/thresholds.json .github/workflows/eval-gate.yml
git commit -m "ci(evals): add retrieval regression gate with metric thresholds"

# ── Docs ───────────────────────────────────────────────────────────────────
git add docs/DECISIONS.md
git commit -m "docs: record architecture decisions with measured evidence"

git add docs/PROGRESS.md
git commit -m "docs: add progress log and run instructions"

git add README.md
git commit -m "docs: add README with architecture diagrams and evaluation results"

git add docs/GIT_COMMANDS.md
git commit -m "docs: add repository setup and commit guide"
```

Check that everything is committed and count the commits:

```bash
git status --short          # should print nothing
git log --oneline | wc -l   # 47
```

## 2. Create the GitHub repo from the terminal and push

**With the GitHub CLI** (install from https://cli.github.com, then run `gh auth login` once):

```bash
gh repo create isnad-ai --public --source=. --remote=origin \
  --description "Agentic hadith RAG: LangGraph CRAG + Self-RAG, bge-m3 + Qdrant, 4 languages, voice agent, LangSmith evals" \
  --push
```

**Without the CLI:** create an empty repo named `isnad-ai` at https://github.com/new (no README or license), then:

```bash
git remote add origin https://github.com/<your-username>/isnad-ai.git
git push -u origin main
```

Optional repo topics (CLI):

```bash
gh repo edit --add-topic rag,langgraph,langchain,hadith,qdrant,fastapi,nextjs,threejs,voice-agent,langsmith
```

## Later changes

```bash
git add -A
git status            # review; .env must never appear
git commit -m "type(scope): short description"   # feat, fix, docs, perf, refactor, test, ci, chore
git push
```
