# Isnad AI

**Every answer, with its chain.** A multilingual agentic RAG assistant over **36,068 hadith** from nine collections. You can ask in **English, Urdu, Roman Urdu or Arabic**, by text or **voice**. Every answer cites exact references and shows each hadith's grade **as given by named scholars**. The model never writes hadith text: it only cites narrations by ID, and the text is loaded from the database.

> Status: active development. Roadmap and design: [PLAN.md](PLAN.md).

## Contents
- [Why this project](#why-this-project)
- [Architecture](#architecture)
- [Results](#results)
- [Corpus](#corpus)
- [Run it locally](#run-it-locally)
- [Repository layout](#repository-layout)

## Why this project

General chatbots often misquote hadith, invent references, or call weak narrations authentic. Isnad AI is designed so that this can't happen:

1. **The model cannot fabricate a hadith.** The LLM sees retrieved hadith as tagged evidence (`[[bukhari:1302]]`) and may only cite those tags. The Arabic text, translations and grades shown to the user are loaded from Postgres **by ID**. A deterministic validator removes any tag that wasn't retrieved for that turn, and the evaluation tracks how often that happens.
2. **Grades are attributed, not invented.** Each hadith carries a separate grade from each scholar (al-Albani, Zubair Ali Zai, Shu'ayb al-Arna'ut, Ahmad Shakir, …), in their own wording. Disagreements stay visible.
3. **It says "not found" instead of guessing.** Corrective RAG rewrites the query up to twice. If nothing relevant turns up, the assistant says the narration isn't in the indexed collections.

## Architecture

### System overview

```mermaid
%%{init: {"theme": "base", "themeVariables": {"fontFamily": "Inter, sans-serif", "fontSize": "14px", "primaryColor": "#13261f", "primaryTextColor": "#f5efe0", "primaryBorderColor": "#d9b45a", "lineColor": "#b8913f", "clusterBkg": "#0b1612", "clusterBorder": "#2b3d35"}}}%%
flowchart LR
    subgraph CLIENT["🖥️ Client · Next.js 16 · React 19"]
        direction TB
        UI["Chat UI<br/><small>SSE token stream · citation chips</small>"]
        VOICE["Voice agent<br/><small>Silero VAD · barge-in · 3D orb</small>"]
        EXP["Explore & bookmarks<br/><small>hadith cards · isnad chain</small>"]
    end

    subgraph API["⚡ FastAPI backend"]
        direction TB
        AUTH["Auth & security<br/><small>argon2id · JWT + rotating refresh<br/>Google OAuth · rate limits</small>"]
        SSE["/api/chat/stream<br/><small>Server-Sent Events</small>"]
        WS["/api/voice<br/><small>WebSocket</small>"]
        AGENT{{"LangGraph agent<br/><small>13 nodes · CRAG + Self-RAG loops</small>"}}
    end

    subgraph MODELS["🧠 Models (free tier)"]
        direction TB
        GROQ["Groq<br/><small>gpt-oss-120b · gpt-oss-20b<br/>qwen3 verifier · Whisper v3 turbo<br/>Llama Prompt Guard 2</small>"]
        GEM["Gemini 2.5 Flash<br/><small>fallback · eval judge</small>"]
        EMB["BAAI/bge-m3<br/><small>dense + sparse, local CPU</small>"]
        TTS["edge-tts<br/><small>en · ur · ar voices</small>"]
    end

    subgraph DATA["🗄️ Data layer"]
        direction TB
        QD[("Qdrant<br/><small>105k vectors · int8</small>")]
        PG[("PostgreSQL 17<br/><small>36k hadith · 82k grades<br/>users · checkpoints · memory</small>")]
        RD[("Redis<br/><small>rate limits</small>")]
    end

    OBS["📈 LangSmith<br/><small>tracing · datasets · experiments</small>"]

    UI --> SSE
    VOICE <--> WS
    EXP --> AUTH
    SSE --> AGENT
    WS --> AGENT
    WS --> GROQ
    WS --> TTS
    AUTH --> PG
    AUTH --> RD
    AGENT --> GROQ
    AGENT -.fallback.-> GEM
    AGENT --> EMB
    AGENT --> QD
    AGENT --> PG
    AGENT -.traces.-> OBS

    classDef store fill:#0f2a22,stroke:#34d399,color:#e8fff5;
    classDef core fill:#2a2410,stroke:#f0d99a,color:#fff6dc,stroke-width:2px;
    classDef obs fill:#1a1530,stroke:#a78bfa,color:#efeaff;
    class QD,PG,RD store;
    class AGENT core;
    class OBS obs;
```

### Agent graph (LangGraph)

```mermaid
%%{init: {"theme": "base", "themeVariables": {"fontFamily": "Inter, sans-serif", "primaryColor": "#13261f", "primaryTextColor": "#f5efe0", "primaryBorderColor": "#d9b45a", "lineColor": "#b8913f"}}}%%
flowchart TD
    Q([User question · text or voice]) --> G[🛡️ Input guard<br/><small>Prompt Guard 2 · length · scope</small>]
    G -->|injection| R1([Refuse])
    G --> UQ[🧭 Understand<br/><small>language · intent · filters<br/>multi-query rewrite en + ar</small>]
    UQ -->|greeting / off-topic| R2([Direct reply])
    UQ -->|"Bukhari 1"| REF[📖 Reference lookup]
    UQ -->|follow-up| PREV[↩️ Reuse previous hadith]
    UQ -->|topic / grade| RET[🔎 Retrieve<br/><small>bge-m3 dense per query variant<br/>RRF fusion · 15 candidates</small>]
    RET --> CRAG[⚖️ Rerank + CRAG<br/><small>LLM listwise rerank<br/>keep top-5 relevant</small>]
    CRAG -->|none relevant| RW[✏️ Re-query<br/><small>rewrite ≤ 2×</small>]
    RW --> RET
    CRAG -->|rewrites exhausted| NF([Not found · no fabrication])
    CRAG --> GEN[✍️ Generate<br/><small>gpt-oss-120b · cites IDs only</small>]
    REF --> GEN
    PREV --> GEN
    GEN --> GR[🔬 Grounding check<br/><small>Self-RAG verifier</small>]
    GR -->|unsupported claim| GEN
    GR --> FIN[✅ Finalize<br/><small>citation validator<br/>hydrate Arabic · EN · UR · grades</small>]
    FIN --> MEM[💾 Memory<br/><small>rolling summary · user profile</small>]
    MEM --> A([Streamed answer + hadith cards])

    classDef loop fill:#2a2410,stroke:#f0d99a,color:#fff6dc,stroke-width:2px;
    classDef stop fill:#2a1016,stroke:#fb7185,color:#ffe4e6;
    classDef done fill:#0f2a22,stroke:#34d399,color:#e8fff5;
    class RET,CRAG,RW,GR loop;
    class R1,NF stop;
    class A done;
```

### Offline data pipeline

```mermaid
%%{init: {"theme": "base", "themeVariables": {"fontFamily": "Inter, sans-serif", "primaryColor": "#13261f", "primaryTextColor": "#f5efe0", "primaryBorderColor": "#d9b45a", "lineColor": "#b8913f"}}}%%
flowchart LR
    SRC[hadith-api editions<br/><small>ara · eng · urd</small>] --> BUILD[Merge + normalise<br/><small>grades → 6 canonical<br/>narrator & isnad extraction</small>]
    BUILD --> PG[(PostgreSQL)]
    BUILD --> UNITS[105k text units<br/><small>book + chapter context</small>]
    UNITS --> KAG[Kaggle T4 GPU<br/><small>bge-m3 embed · 10 min</small>]
    KAG --> QD[(Qdrant)]
    PG --> GOLD[Golden set · 528 Qs<br/><small>4 languages · 6 categories</small>]
    GOLD --> LS[LangSmith experiments<br/><small>+ CI regression gate</small>]
```

| Layer | Choice | Why |
|---|---|---|
| Orchestration | **LangGraph**: 13 nodes, conditional routing, two correction loops | Explicit and testable control flow; every step appears in LangSmith |
| Embeddings | **BAAI/bge-m3**, dense and sparse from one model | Handles Arabic, Urdu and English in one vector space; sparse vectors capture exact Arabic terms |
| Vector DB | **Qdrant**, named dense + sparse vectors, int8 quantization | Dense, sparse and hybrid modes from one index (ablated); about 4× less RAM |
| Query rewriting + reranking | **Multi-query rewrite** (en + classical Arabic) and an **LLM listwise rerank** merged with the CRAG relevance step | A CPU cross-encoder measured 128–241 s per query on 4 cores; this adds no extra round trip |
| LLMs | Groq `gpt-oss-120b` (answers), `gpt-oss-20b` (routing, grading); Gemini 2.5 Flash fallback and judge | Free tier, fast; the judge is a different model family from the generator |
| Guardrails | Llama Prompt Guard 2 (injection), scope routing, citation validator, no-fatwa policy | Layered: classifier, then policy, then deterministic check |
| Memory | Short-term: LangGraph `PostgresSaver` plus rolling summary. Long-term: `PostgresStore` user profile | Conversations survive restarts; preferred language and recent topics are remembered |
| API | FastAPI, SSE token streaming, WebSocket voice | |
| Auth | argon2id, 15-minute JWT access tokens, rotating refresh tokens with reuse detection, httpOnly cookies, Google OAuth | |
| Abuse limits | Redis rate limits (per IP for guests, per user), auth brute-force limiter, security headers | |
| Voice | Silero VAD in the browser, Groq Whisper large-v3-turbo, the same agent, edge-tts sentence streaming, barge-in | Only the final, citation-checked answer is spoken |
| Frontend | Next.js 16, Tailwind 4, Motion, React Three Fiber (3D geometric hero, audio-reactive shader orb) | |
| Evaluation | LangSmith datasets and experiments, retrieval ablations, LLM-as-judge, CI regression gate | |

## Results

> Measured on `backend/evals_data/golden_v1.jsonl` (528 items, 4 languages). Reproduce with the commands below.

### Retrieval ablation (452 labelled topic and grade questions, k = 10)

**Single-query fusion (all 452 questions):**

| Retriever | Hit@1 | Recall@10 | MRR@10 | p50 search |
|---|---|---|---|---|
| bge-m3 sparse | 0.168 | 0.339 | 0.218 | 10 ms |
| bge-m3 dense | 0.281 | 0.549 | 0.359 | 12 ms |
| hybrid, equal RRF | 0.232 | 0.524 | 0.323 | 20 ms |
| hybrid, DBSF | 0.230 | 0.522 | 0.317 | 10 ms |
| hybrid, weighted RRF (dense 1.0 / sparse 0.3) | 0.241 | 0.551 | 0.335 | 19 ms |

Sparse vectors add little to bge-m3 dense here. Equal-weight fusion hurts; weighting sparse down recovers recall but not ranking.

**Query understanding and reranking (140-question stratified subset, 35 per language):**

| Pipeline | Hit@1 | Recall@10 | MRR@10 | Roman Urdu R@10 |
|---|---|---|---|---|
| dense, raw question | 0.229 | 0.536 | 0.318 | 0.20 |
| multi-query (LLM rewrites) + dense | 0.257 | 0.600 | 0.359 | 0.66 |
| multi-query + weighted hybrid | 0.243 | 0.607 | 0.349 | 0.63 |
| **multi-query + dense + LLM listwise rerank (shipped)** | **0.357** | **0.650** | **0.435** | **0.69** |

The shipped pipeline lifts MRR@10 by **37%** and Hit@1 by **56%** over dense retrieval. Rewriting fixes Roman Urdu, which embedding models barely understand (R@10 0.20 → 0.69). The `bge-reranker-v2-m3` cross-encoder took 2–4 minutes per query on CPU, so the LLM reranker replaced it and doubles as the CRAG relevance filter.

### End-to-end agent (LangSmith experiment `agent-v1`)

| Metric | Score |
|---|---|
| Fabricated citations reaching the user | **0 %** |
| Correct behaviour (answer vs refuse: fabricated sayings, off-topic, injections) | **100 %** |
| Hadith recall (a relevant hadith shown) | **76.6 %** |
| Language match (answers in the question's language, incl. Roman Urdu) | **100 %** |
| Faithfulness to retrieved hadith (Gemini 2.5 Flash judge) | **0.997** |
| Answer relevance (judge) | **1.00** |
| Grade attribution correct (judge) | **0.966** |
| Pipeline latency p50 / p95 (CPU, free-tier APIs) | 10.8 s / 15.9 s |

116 questions across all six categories. 90 runs completed; 26 failed when the Groq free-tier daily token quota ran out mid-run. Failed runs are excluded rather than scored as wrong.

**Evaluation design**
- **Golden set:** 420 topic questions generated from 105 stratified source hadith, each asked in en/ur/roman_ur/ar without quoting the hadith; 48 reference lookups; 32 grade checks balanced across grades; 12 well-known fabricated sayings; 8 off-topic questions; 8 prompt injections.
- **Duplicate-aware relevance:** the same hadith often appears in several books. A copy with cosine ≥ 0.92 to the source also counts as relevant, so retrieving Muslim's copy of a Bukhari hadith isn't marked wrong.
- **Metrics:** Recall@5/10, MRR@10, nDCG@10, Hit@1; hadith recall, fabricated-citation rate, behaviour correctness (answer vs refuse) and language match. A Gemini judge scores faithfulness, answer relevance and grade attribution.

```bash
cd backend
uv run python -m isnad.evals.retrieval_eval run --local      # ablation -> evals_data/results/
uv run python -m isnad.evals.retrieval_eval run              # same, as LangSmith experiments
uv run python -m isnad.evals.agent_eval --prefix agent-v1    # end-to-end, LangSmith
```

## Corpus

| Collection | Hadith | Urdu coverage | Grading source |
|---|---:|---:|---|
| Sahih al-Bukhari | 7,580 | 93% | Ijma' (Sahihayn) |
| Sahih Muslim | 7,360 | 99% | Ijma' (Sahihayn) |
| Sunan an-Nasa'i | 5,679 | 68% | Al-Albani, Zubair Ali Zai, Abu Ghuddah |
| Sunan Abi Dawud | 5,272 | 100% | Al-Albani, Shu'ayb al-Arna'ut, Zubair Ali Zai, Muhyi al-Din Abd al-Hamid |
| Sunan Ibn Majah | 4,340 | 100% | Al-Albani, Zubair Ali Zai, Bashar Awad Maarouf |
| Jami' at-Tirmidhi | 3,926 | 99% | Al-Albani, Ahmad Shakir, Zubair Ali Zai, Bashar Awad Maarouf |
| Muwatta Malik | 1,829 | 86% | Salim al-Hilali |
| Nawawi 40 / Hadith Qudsi | 82 | none | none |

- 82,247 grade records from 10 scholars. The raw wording is kept verbatim and also mapped to a canonical scale: sahih, hasan, da'if, very da'if, mawdu'. **Ambiguous labels map to the weaker grade**; for example Tirmidhi's *Hasan Sahih* maps to hasan.
- Roman Urdu is a machine transliteration of the Urdu translation, generated on demand, cached, and labelled as machine-made in the UI.
- Source: [fawazahmed0/hadith-api](https://github.com/fawazahmed0/hadith-api).

## Run it locally

Requirements: Docker, Python 3.11 with [uv](https://docs.astral.sh/uv/), Node 22, and free API keys for Groq, Google AI Studio and LangSmith.

```bash
cp .env.example .env                                   # add your keys
docker compose -f infra/docker-compose.yml up -d       # Postgres :5433, Qdrant :6333, Redis :6380

cd backend && uv sync
uv run python -m isnad.ingest.download                 # raw editions
uv run python -m isnad.ingest.build                    # merge and normalise grades
uv run alembic upgrade head && uv run python -m isnad.ingest.load
uv run python -m isnad.index.prepare                   # 105,385 text units (hadith × language)
bash kaggle/run_job.sh                                 # bge-m3 on a free Kaggle T4 (~10 min)
#   then: kaggle kernels output <user>/isnad-bge-m3-embed -p ../data/processed/kaggle_job/output
uv run python -m isnad.index.qdrant_load --recreate
uv run uvicorn isnad.api.main:app --port 8000          # API

cd ../web && npm install && npm run dev                # http://localhost:3000
```

Try it from the terminal: `uv run python -m isnad.rag.cli "What did the Prophet say about patience?"`

## Repository layout

```
backend/
  src/isnad/ingest/   download → build (grade normalisation) → load (Postgres)
  src/isnad/index/    embedding units, Qdrant hybrid collection
  src/isnad/rag/      LangGraph agent, retriever, guardrails, prompts, LLM factory
  src/isnad/api/      FastAPI: auth, SSE chat, voice WebSocket, corpus, bookmarks
  src/isnad/evals/    golden set builder, retrieval ablation, agent eval (LangSmith)
  kaggle/             GPU embedding job
  migrations/         Alembic
web/                  Next.js 16 frontend (3D hero, chat, voice orb, explore)
infra/                docker-compose
```

Isnad AI does not issue fatwas. For rulings, consult a qualified scholar.
