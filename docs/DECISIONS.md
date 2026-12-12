# Architecture decision records

Short records of choices that changed after measuring something. Newest last.

## ADR-001: The LLM never produces hadith text
**Decision:** Generation sees retrieved hadith as tagged evidence and may only cite tags (`[[bukhari:1302]]`). The UI shows text and grades loaded from Postgres by ID. A deterministic validator removes any tag that wasn't retrieved this turn, and the eval reports the `fabricated_citation` rate.
**Why:** In this domain a misquoted or invented hadith is the worst possible failure. Prompting alone can't guarantee it won't happen; the data flow has to.

## ADR-002: Map ambiguous grades to the weaker grade
**Decision:** 1,671 raw grade strings are mapped by ordered regex rules onto sahih / hasan / da'if / very da'if / mawdu'. Ambiguous labels go to the lower grade (for example *Hasan Sahih* → hasan). When graders tie, the weaker grade wins. The raw wording is always shown with the grader's name.
**Why:** The canonical grade only drives filters and badge colours. Overstating authenticity is worse than understating it.

## ADR-003: Embed on a Kaggle GPU, embed queries on CPU
**Decision:** The 105,385 units (hadith × language) are embedded once on a free Kaggle T4 with bge-m3 (fp16, about 10 minutes). Queries are embedded on CPU at request time (about 0.5–1 s).
**Why:** The development machine has no GPU. Embedding the corpus on CPU would take hours; a single query is cheap.

## ADR-004: No cross-encoder online; LLM listwise rerank merged with CRAG
**Measured:** bge-reranker-v2-m3 on the 4-core development CPU took **128–241 s** to rerank 20 real hadith (512 tokens).
**Decision:** The online path reranks with one Groq `gpt-oss-20b` call that both filters (the CRAG relevance check) and orders the 15 fused candidates. The cross-encoder remains available as an evaluation option for GPU deployments.
**Why:** A free CPU host can't serve a 568M-parameter cross-encoder. Merging rerank and CRAG saves a network round trip.

## ADR-005: Equal-weight hybrid fusion is not automatically better
**Measured (452 questions, Recall@10):** sparse 0.339, **dense 0.549**, hybrid equal-RRF 0.524.
**Finding:** bge-m3's sparse lexical weights don't help when the query and the hadith are in different languages, so equal-weight fusion lowers recall. Weighted RRF (dense 1.0 / sparse 0.3) recovers recall (0.551) but not MRR (0.335 vs dense 0.359), and DBSF scored 0.522. **Decision:** the agent's first stage uses dense vectors for each query variant. Weighted hybrid stays in the CI gate as a guard on the sparse index.

## ADR-006: The LLM rewrites queries because the embeddings can't read Roman Urdu
**Measured:** dense Recall@10 for raw Roman Urdu questions was **0.11**, against 0.78 for English.
**Decision:** The `understand` node rewrites every question into a standalone English question, English search queries and one Arabic query with classical vocabulary. Retrieval runs on all variants and merges them with RRF. **Result (140-question subset):** multi-query + dense gives MRR@10 0.359 (dense on the raw question: 0.318), and Roman Urdu R@10 rises from 0.20 to 0.66. Adding the LLM listwise rerank, which is also the CRAG filter, raises this to **MRR@10 0.435 / Hit@1 0.357 / R@10 0.650**.

## ADR-007: Low reasoning effort for routing and grading calls
**Decision:** `gpt-oss-20b` runs with `reasoning_effort="low"` for understanding, CRAG and grounding; the answer model uses `medium`.
**Why:** These calls return small structured outputs, and default reasoning tripled their latency.

## ADR-008: The judge is a different model family from the generator
**Decision:** LLM-as-judge metrics (faithfulness, relevance, grade attribution) use Gemini 2.5 Flash, while answers come from gpt-oss.
**Why:** It reduces self-preference bias, and both are on free tiers.

## ADR-009: Voice speaks only the validated final answer
**Decision:** Tokens stream to on-screen captions, but text-to-speech starts only after citation validation and the grounding check.
**Trade-off:** Higher time to first audio, but nothing unverified is ever spoken aloud. Barge-in cancels the turn on the server.
