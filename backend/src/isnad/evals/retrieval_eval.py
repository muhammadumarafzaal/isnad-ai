"""Retrieval evaluation + ablation ladder, logged to LangSmith as experiments.

Usage:
  uv run python -m isnad.evals.retrieval_eval expand          # duplicate-aware relevance labels
  uv run python -m isnad.evals.retrieval_eval upload          # push golden set to LangSmith
  uv run python -m isnad.evals.retrieval_eval run --modes sparse dense hybrid hybrid_rerank [--local]

Relevance is duplicate-aware: the same hadith often appears in several books (e.g. Bukhari and
Muslim) with near-identical wording. Retrieving the Muslim copy of a Bukhari source is correct,
so near-duplicates (cosine >= DUP_THRESHOLD on the English bge-m3 vectors) count as relevant.
"""
from __future__ import annotations

import argparse
import json
import math
import time
from collections import defaultdict

import numpy as np

from isnad.evals.build_golden import EVAL_DIR, GOLDEN
from isnad.index.prepare import EMBED_DIR
from isnad.index.qdrant_load import JOB_OUT
from isnad.ingest.build import OUT_DIR
from isnad.rag.llm import _export_keys

DATASET = "isnad-golden-v1"
DUP_THRESHOLD = 0.92
RESULTS = EVAL_DIR / "results"
K = 10


def load_golden() -> list[dict]:
    return [json.loads(line) for line in GOLDEN.open(encoding="utf-8")]


def expand() -> None:
    units = [json.loads(line) for line in (EMBED_DIR / "embed_input.jsonl").open(encoding="utf-8")]
    en = [(u["pid"], u["hadith_id"]) for u in units if u["lang"] == "en"]
    dense = np.load(JOB_OUT / "dense.npy")
    mat = dense[[p for p, _ in en]].astype(np.float32)
    ids = np.array([h for _, h in en])
    row = {h: i for i, h in enumerate(ids)}
    golden = load_golden()
    for it in golden:
        src = it.get("source_id")
        if not src or src not in row:
            continue
        sims = mat @ mat[row[src]]
        dup = ids[sims >= DUP_THRESHOLD].tolist()
        it["relevant_ids"] = sorted({src, *dup})
    with GOLDEN.open("w", encoding="utf-8") as f:
        for it in golden:
            f.write(json.dumps(it, ensure_ascii=False) + "\n")
    n = [len(it["relevant_ids"]) for it in golden if it.get("source_id")]
    print(f"expanded: mean {np.mean(n):.2f} relevant/item, max {max(n)}")


# ---------- metrics ----------
def metrics(ranked: list[str], relevant: set[str]) -> dict[str, float]:
    if not relevant:
        return {}
    hits = [1 if h in relevant else 0 for h in ranked[:K]]
    first = next((i for i, x in enumerate(hits) if x), None)
    dcg = sum(x / math.log2(i + 2) for i, x in enumerate(hits))
    idcg = sum(1 / math.log2(i + 2) for i in range(min(len(relevant), K)))
    return {
        "hit@1": float(bool(hits[:1] and hits[0])),
        "recall@5": float(any(hits[:5])),  # any relevant copy found (relevant set = duplicates of one hadith)
        "recall@10": float(any(hits)),
        "mrr@10": 1 / (first + 1) if first is not None else 0.0,
        "ndcg@10": dcg / idcg if idcg else 0.0,
    }


def _items(golden: list[dict]) -> list[dict]:
    return [it for it in golden if it["relevant_ids"] and it["category"] in ("topic", "grade")]


_VEC_CACHE: dict[str, tuple] = {}


VEC_CACHE_FILE = OUT_DIR / "eval_query_vectors.pkl"


def _warm_vectors(questions: list[str], batch: int = 32) -> None:
    """Encode every eval question once (cached on disk); all modes reuse the same vectors."""
    import pickle

    from isnad.rag.retriever import encode_queries

    if not _VEC_CACHE and VEC_CACHE_FILE.exists():
        _VEC_CACHE.update(pickle.loads(VEC_CACHE_FILE.read_bytes()))
    todo = [q for q in dict.fromkeys(questions) if q not in _VEC_CACHE]
    for i in range(0, len(todo), batch):
        for q, v in zip(todo[i : i + batch], encode_queries(todo[i : i + batch]), strict=True):
            _VEC_CACHE[q] = v
    if todo:
        VEC_CACHE_FILE.write_bytes(pickle.dumps(_VEC_CACHE))


REWRITE_CACHE_FILE = OUT_DIR / "eval_rewrites.json"
_REWRITES: dict[str, list[str]] = {}


def _rewrite(question: str) -> list[str]:
    """The agent's own query-understanding step (same prompt + model), cached to disk."""
    if not _REWRITES and REWRITE_CACHE_FILE.exists():
        _REWRITES.update(json.loads(REWRITE_CACHE_FILE.read_text(encoding="utf-8")))
    if question not in _REWRITES:
        from langchain_core.messages import HumanMessage, SystemMessage

        from isnad.rag import prompts as P
        from isnad.rag.agent import Understanding
        from isnad.rag.llm import get_structured

        for attempt in range(4):
            try:
                u = get_structured(Understanding, role="fast", temperature=0).invoke(
                    [SystemMessage(P.UNDERSTAND.format(profile="none", summary="none")), HumanMessage(question)])
                break
            except Exception:  # noqa: BLE001  rate limit: back off
                time.sleep(15 * (attempt + 1))
        else:
            return []
        _REWRITES[question] = [u.standalone_question, *u.search_queries[:4]]
        REWRITE_CACHE_FILE.write_text(json.dumps(_REWRITES, ensure_ascii=False), encoding="utf-8")
    return _REWRITES[question]


def _ranked(question: str, mode: str) -> tuple[list[str], dict]:
    """Modes: any retriever Mode, or multi-query variants:
    mq_<first-stage>       LLM query rewriting + per-variant <first-stage> search, RRF-merged
    mq_<first-stage>_llm   ... + LLM listwise rerank (= the agent's full retrieval path)"""
    from isnad.rag.retriever import encode_queries, llm_rerank, multi_search, search

    if not mode.startswith("mq_"):
        res = search(question, k=K, mode=mode, vectors=_VEC_CACHE.get(question))
        return [h.hadith_id for h in res.hits], res.timings_ms
    rerank = mode.endswith("_llm")
    first = mode.removeprefix("mq_").removesuffix("_llm")
    variants = _rewrite(question)
    all_q = list(dict.fromkeys([question, *variants]))
    vecs = [_VEC_CACHE.get(q) for q in all_q]
    if any(v is None for v in vecs):
        vecs = encode_queries(all_q)
    res = multi_search(question, variants, k=15 if rerank else K, variant_mode=first, vectors=vecs)
    hits = res.hits
    if rerank:
        hits = llm_rerank(all_q[1] if len(all_q) > 1 else question, hits, K)  # rerank vs English standalone q
    return [h.hadith_id for h in hits], res.timings_ms


def _subset(golden: list[dict], per_lang: int = 35, seed: int = 3) -> list[dict]:
    import random

    rng = random.Random(seed)
    out = []
    for lang in ("en", "ur", "roman_ur", "ar"):
        pool = [it for it in golden if it["lang"] == lang and it["category"] == "topic"]
        out += rng.sample(pool, min(per_lang, len(pool)))
    return out


def run_local(modes: list[str], limit: int | None = None) -> dict:
    golden = _items(load_golden())
    if limit:  # deterministic, language-balanced slice for CI
        golden = sorted(golden, key=lambda it: (it["id"][-1], it["id"]))[:limit]
    if any(m.startswith("mq_") for m in modes):  # LLM modes: stratified topic subset (free-tier quota)
        golden = _subset(golden)
    _warm_vectors([it["question"] for it in golden])
    summary = {}
    for mode in modes:
        agg, by_lang, by_cat, lat = defaultdict(list), defaultdict(list), defaultdict(list), []
        for it in golden:
            t0 = time.perf_counter()
            ranked, _ = _ranked(it["question"], mode)
            lat.append((time.perf_counter() - t0) * 1000)
            m = metrics(ranked, set(it["relevant_ids"]))
            for k, v in m.items():
                agg[k].append(v)
            by_lang[it["lang"]].append(m["recall@10"])
            by_cat[it["category"]].append(m["recall@10"])
        summary[mode] = {
            **{k: round(float(np.mean(v)), 4) for k, v in agg.items()},
            "search_p50_ms": round(float(np.percentile(lat, 50))),
            "search_p95_ms": round(float(np.percentile(lat, 95))),
            "recall@10_by_lang": {lg: round(float(np.mean(v)), 4) for lg, v in by_lang.items()},
            "recall@10_by_category": {c: round(float(np.mean(v)), 4) for c, v in by_cat.items()},
            "n": len(golden),
        }
        print(mode, json.dumps(summary[mode]), flush=True)
    RESULTS.mkdir(parents=True, exist_ok=True)
    out = RESULTS / f"retrieval_{time.strftime('%Y%m%d_%H%M')}.json"
    out.write_text(json.dumps(summary, indent=1))
    print("->", out)
    return summary


# ---------- LangSmith ----------
def upload() -> None:
    _export_keys()
    from langsmith import Client

    c = Client()
    if c.has_dataset(dataset_name=DATASET):
        c.delete_dataset(dataset_name=DATASET)
    ds = c.create_dataset(DATASET, description="Isnad AI golden set v1: topic/reference/grade/adversarial, 4 languages")
    golden = load_golden()
    c.create_examples(
        dataset_id=ds.id,
        inputs=[{"question": it["question"]} for it in golden],
        outputs=[{k: it.get(k) for k in ("relevant_ids", "expected_grade", "expected_behavior")} for it in golden],
        metadata=[{"category": it["category"], "lang": it["lang"], "gid": it["id"]} for it in golden],
    )
    print(f"uploaded {len(golden)} examples to LangSmith dataset {DATASET}")


def run_langsmith(modes: list[str]) -> None:
    _export_keys()
    from langsmith import Client, evaluate

    c = Client()  # only examples with labelled relevant hadith are retrieval-scored
    examples = [e for e in c.list_examples(dataset_name=DATASET) if e.metadata.get("category") in ("topic", "grade")]
    _warm_vectors([e.inputs["question"] for e in examples])

    def retrieval_metrics(outputs: dict, reference_outputs: dict) -> list[dict]:
        m = metrics(outputs["ranked"], set(reference_outputs["relevant_ids"] or []))
        return [{"key": k, "score": v} for k, v in m.items()]

    for mode in modes:
        def target(inputs: dict, mode: str = mode) -> dict:
            ranked, timings = _ranked(inputs["question"], mode)
            return {"ranked": ranked, "timings_ms": timings}

        evaluate(target, data=examples, evaluators=[retrieval_metrics], experiment_prefix=f"retrieval-{mode}",
                 metadata={"mode": mode, "embed": "bge-m3", "k": K}, max_concurrency=2 if mode != "hybrid_llm" else 1)


def gate(summary: dict) -> None:
    """CI regression gate: fail the build if any tracked metric drops below its threshold."""
    import sys

    thresholds = json.loads((EVAL_DIR / "thresholds.json").read_text())
    failures = [f"{mode}.{metric}: {summary[mode][metric]} < {minimum}"
                for mode, metrics_ in thresholds.items() if mode in summary
                for metric, minimum in metrics_.items() if summary[mode].get(metric, 0) < minimum]
    if failures:
        print("EVAL GATE FAILED:\n  " + "\n  ".join(failures))
        sys.exit(1)
    print("eval gate passed")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["expand", "upload", "run"])
    ap.add_argument("--modes", nargs="+", default=["sparse", "dense", "hybrid", "hybrid_llm"])
    ap.add_argument("--local", action="store_true", help="skip LangSmith, write local JSON only")
    ap.add_argument("--limit", type=int, help="evaluate only the first N items (CI smoke test)")
    ap.add_argument("--gate", action="store_true", help="exit 1 if metrics fall below evals_data/thresholds.json")
    a = ap.parse_args()
    if a.cmd == "expand":
        expand()
    elif a.cmd == "upload":
        upload()
    elif a.local or a.gate:
        summary = run_local(a.modes, a.limit)
        if a.gate:
            gate(summary)
    else:
        run_langsmith(a.modes)


if __name__ == "__main__":
    main()
