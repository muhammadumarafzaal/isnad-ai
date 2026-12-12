"""Hybrid retrieval over Qdrant: bge-m3 dense + sparse, fused with RRF, deduped per hadith,
optionally reranked by a multilingual cross-encoder.

`mode` exists so the evaluation can run the ablation ladder:
    sparse -> dense -> hybrid -> hybrid+rerank
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Literal

from pydantic import BaseModel, Field
from qdrant_client import QdrantClient, models

from isnad.config import get_settings
from isnad.rag.repository import get_texts

COLLECTION = "hadith_units"
# hybrid_rerank = local cross-encoder (GPU only in practice: ~2-4 min per query on a 4-core CPU)
# hybrid_llm    = LLM listwise rerank on Groq (the online default)
# hybrid      = equal-weight RRF in Qdrant; hybrid_dbsf = distribution-based score fusion in Qdrant
# hybrid_w    = client-side weighted RRF (dense-heavy; weights from the eval ablation)
Mode = Literal["sparse", "dense", "hybrid", "hybrid_dbsf", "hybrid_w", "hybrid_llm", "hybrid_rerank"]
DENSE_WEIGHT, SPARSE_WEIGHT = 1.0, 0.3


@dataclass
class Hit:
    hadith_id: str
    score: float
    lang: str  # language of the unit that matched best
    rerank_score: float | None = None


@dataclass
class SearchFilters:
    books: list[str] | None = None
    grades: list[str] | None = None  # canonical grades, e.g. ["sahih", "hasan"]

    def to_qdrant(self) -> models.Filter | None:
        must = []
        if self.books:
            must.append(models.FieldCondition(key="book", match=models.MatchAny(any=self.books)))
        if self.grades:
            must.append(models.FieldCondition(key="grade", match=models.MatchAny(any=self.grades)))
        return models.Filter(must=must) if must else None


@dataclass
class SearchResult:
    hits: list[Hit]
    timings_ms: dict[str, float] = field(default_factory=dict)


@lru_cache
def _encoder():
    from FlagEmbedding import BGEM3FlagModel

    return BGEM3FlagModel(get_settings().embed_model, use_fp16=False, devices="cpu")


@lru_cache
def _reranker():
    from FlagEmbedding import FlagReranker

    return FlagReranker(get_settings().rerank_model, use_fp16=False, devices="cpu")


@lru_cache
def _qdrant() -> QdrantClient:
    s = get_settings()
    return QdrantClient(url=s.qdrant_url, api_key=s.qdrant_api_key, timeout=30)


def encode_queries(queries: list[str]) -> list[tuple[list[float], models.SparseVector]]:
    """Batch-encode queries in ONE forward pass (multi-query retrieval costs ~one encode)."""
    out = _encoder().encode(queries, batch_size=len(queries), max_length=256, return_dense=True, return_sparse=True)
    return [
        (out["dense_vecs"][i].tolist(),
         models.SparseVector(indices=[int(k) for k in w], values=[float(v) for v in w.values()]))
        for i, w in enumerate(out["lexical_weights"])
    ]


def encode_query(query: str) -> tuple[list[float], models.SparseVector]:
    return encode_queries([query])[0]


def _dedupe(points, k: int) -> list[Hit]:
    """Several language units of one hadith may match; keep each hadith's best-ranked unit."""
    seen: dict[str, Hit] = {}
    for p in points:
        hid = p.payload["hadith_id"]
        if hid not in seen:
            seen[hid] = Hit(hid, p.score, p.payload["lang"])
        if len(seen) >= k:
            break
    return list(seen.values())


def search(query: str, k: int = 10, mode: Mode = "hybrid_llm", filters: SearchFilters | None = None,
           candidates: int = 30, rerank_lang: str = "en",
           vectors: tuple[list[float], models.SparseVector] | None = None) -> SearchResult:
    t: dict[str, float] = {}
    t0 = time.perf_counter()
    dense, sparse = vectors or encode_query(query)
    t["encode"] = (time.perf_counter() - t0) * 1000

    qf = (filters or SearchFilters()).to_qdrant()
    pool = candidates * 3  # ~3 language units per hadith before dedupe
    t0 = time.perf_counter()
    if mode == "dense":
        pts = _qdrant().query_points(COLLECTION, query=dense, using="dense", limit=pool, query_filter=qf).points
    elif mode == "sparse":
        pts = _qdrant().query_points(COLLECTION, query=sparse, using="sparse", limit=pool, query_filter=qf).points
    elif mode == "hybrid_w":
        d = _qdrant().query_points(COLLECTION, query=dense, using="dense", limit=pool, query_filter=qf).points
        sp = _qdrant().query_points(COLLECTION, query=sparse, using="sparse", limit=pool, query_filter=qf).points
        fused: dict = {}
        for weight, res in ((DENSE_WEIGHT, d), (SPARSE_WEIGHT, sp)):
            for rank, p in enumerate(res):
                prev = fused.get(p.id)
                score = (prev[0] if prev else 0.0) + weight / (60 + rank)
                fused[p.id] = (score, p)
        pts = [p.model_copy(update={"score": sc}) for sc, p in sorted(fused.values(), key=lambda x: -x[0])]
    else:
        fusion = models.Fusion.DBSF if mode == "hybrid_dbsf" else models.Fusion.RRF
        pts = _qdrant().query_points(
            COLLECTION,
            prefetch=[
                models.Prefetch(query=dense, using="dense", limit=pool, filter=qf),
                models.Prefetch(query=sparse, using="sparse", limit=pool, filter=qf),
            ],
            query=models.FusionQuery(fusion=fusion),
            limit=pool,
        ).points
    t["search"] = (time.perf_counter() - t0) * 1000

    hits = _dedupe(pts, candidates if mode in ("hybrid_rerank", "hybrid_llm") else k)
    if mode in ("hybrid_rerank", "hybrid_llm") and hits:
        # candidate pool for the rerankers comes from the best first-stage fusion

        t0 = time.perf_counter()
        hits = rerank(query, hits, k, rerank_lang) if mode == "hybrid_rerank" else llm_rerank(query, hits, k)
        t["rerank"] = (time.perf_counter() - t0) * 1000
    return SearchResult(hits=hits, timings_ms=t)


class _Ranking(BaseModel):
    ranked_tags: list[str] = Field(description="relevant candidate tags, most relevant first; omit irrelevant ones")


LLM_RERANK_PROMPT = """Rank hadith candidates for a user's question.
Question: {question}

Return the tags of candidates that genuinely address the question, ordered from most to least
relevant. Omit candidates that only share keywords. Return an empty list if none are relevant.

Candidates:
{candidates}"""


def llm_rerank(question: str, hits: list[Hit], k: int, keep_irrelevant: bool = True) -> list[Hit]:
    """Listwise LLM reranking (Groq). One call for all candidates.
    keep_irrelevant=True appends unranked candidates after the ranked ones (retrieval-metric mode);
    the agent uses keep_irrelevant=False so the same call doubles as the CRAG relevance filter."""
    from isnad.rag.llm import get_structured

    if not hits:
        return []
    texts = get_texts([h.hadith_id for h in hits], "en")
    block = "\n".join(f'[{h.hadith_id}] {texts.get(h.hadith_id, "")[:450]}' for h in hits)
    out: _Ranking = get_structured(_Ranking, role="fast", temperature=0).invoke(
        LLM_RERANK_PROMPT.format(question=question, candidates=block)
    )
    by_id = {h.hadith_id: h for h in hits}
    ranked = [by_id[t.strip("[] ")] for t in dict.fromkeys(out.ranked_tags) if t.strip("[] ") in by_id]
    for i, h in enumerate(ranked):
        h.rerank_score = 1.0 - i / max(len(ranked), 1)
    if keep_irrelevant:
        ranked += [h for h in hits if h not in ranked]
    return ranked[:k]


def rerank(query: str, hits: list[Hit], k: int, lang: str = "en") -> list[Hit]:
    """Cross-encoder rerank of hadith candidates against the user's question."""
    if not hits:
        return []
    texts = get_texts([h.hadith_id for h in hits], lang)
    scores = _reranker().compute_score(
        [[query, texts.get(h.hadith_id, "")[:2000]] for h in hits], max_length=512, normalize=True
    )
    scores = [scores] if isinstance(scores, float) else scores
    for h, sc in zip(hits, scores, strict=True):
        h.rerank_score = float(sc)
    return sorted(hits, key=lambda h: h.rerank_score, reverse=True)[:k]


def multi_search(question: str, queries: list[str], k: int = 8, filters: SearchFilters | None = None,
                 candidates_per_query: int = 20, rerank_lang: str = "en",
                 cross_encoder: bool = False, variant_mode: Mode = "hybrid",
                 vectors: list | None = None) -> SearchResult:
    """Multi-query retrieval: hybrid search per query variant, RRF-merged at hadith level.
    Optional cross-encoder pass (GPU deployments); otherwise the agent's CRAG step reranks with the LLM."""
    t: dict[str, float] = {}
    fused: dict[str, float] = {}
    best: dict[str, Hit] = {}
    t0 = time.perf_counter()
    variants = list(dict.fromkeys(q for q in [question, *queries] if q.strip()))
    for q, vec in zip(variants, vectors or encode_queries(variants), strict=True):
        for rank, h in enumerate(search(q, k=candidates_per_query, mode=variant_mode, filters=filters, vectors=vec).hits):
            fused[h.hadith_id] = fused.get(h.hadith_id, 0.0) + 1 / (60 + rank)
            best.setdefault(h.hadith_id, h)
    t["retrieve"] = (time.perf_counter() - t0) * 1000
    pool = sorted(best.values(), key=lambda h: fused[h.hadith_id], reverse=True)
    if not cross_encoder:
        return SearchResult(hits=pool[:k], timings_ms=t)
    t0 = time.perf_counter()
    hits = rerank(question, pool[:30], k, rerank_lang)
    t["rerank"] = (time.perf_counter() - t0) * 1000
    return SearchResult(hits=hits, timings_ms=t)
