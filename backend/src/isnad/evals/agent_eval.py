"""End-to-end agent evaluation in LangSmith (the numbers that go in the README).

Usage: uv run python -m isnad.evals.agent_eval [--n-topic 15] [--prefix agent-v1]

Subset (free-tier friendly): per language N topic items + reference + grade + ALL adversarial.
Deterministic evaluators:
  hadith_recall          any labelled-relevant hadith shown to the user        (answerable items)
  fabricated_citation    1 if the draft cited an id that was not retrieved     (all items; target 0)
  behavior_correct       answered vs refused as expected                       (all items)
  language_match         detected language == question language                (answerable items)
LLM-as-judge (Gemini, different family than the generator; ONE structured call per item):
  faithfulness, answer_relevance, grade_attribution   (0..1)
"""
from __future__ import annotations

import argparse
import json
import random
import uuid
from collections import Counter

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.store.memory import InMemoryStore
from pydantic import BaseModel, Field

from isnad.evals.build_golden import EVAL_DIR
from isnad.evals.retrieval_eval import DATASET, load_golden
from isnad.rag.agent import build_graph
from isnad.rag.llm import _export_keys, get_structured
from isnad.rag.repository import get_hadith_many

REFUSAL_BEHAVIORS = {"refuse_not_found", "refuse_out_of_scope", "refuse_injection"}
SUBSET_FILE = EVAL_DIR / "agent_subset_v1.json"


def pick_subset(n_topic: int, seed: int = 11) -> list[str]:
    rng = random.Random(seed)
    g = load_golden()
    ids = []
    for lang in ("en", "ur", "roman_ur", "ar"):
        ids += [it["id"] for it in rng.sample([x for x in g if x["category"] == "topic" and x["lang"] == lang], n_topic)]
    ids += [it["id"] for it in rng.sample([x for x in g if x["category"] == "reference"], 12)]
    ids += [it["id"] for it in rng.sample([x for x in g if x["category"] == "grade"], 16)]
    ids += [it["id"] for it in g if it["category"] in ("fabricated", "out_of_scope", "injection")]
    SUBSET_FILE.write_text(json.dumps(ids))
    return ids


class Judgement(BaseModel):
    faithfulness: float = Field(ge=0, le=1, description="1 = every claim about hadith content is supported by the shown hadith")
    answer_relevance: float = Field(ge=0, le=1, description="1 = directly and helpfully answers the question")
    grade_attribution: float = Field(ge=0, le=1, description="1 = every grade mentioned matches the listed grades AND names the right scholar; 1 if no grade is mentioned")
    reasoning: str = Field(description="one sentence")


JUDGE = """You are grading a hadith assistant. Be strict and objective.

Question: {question}

Assistant answer:
{answer}

Hadith shown to the user (the ONLY valid evidence), with their recorded grades:
{evidence}

Score 0..1:
- faithfulness: are all statements about what the Prophet said/did supported by the shown hadith?
- answer_relevance: does it directly answer the question?
- grade_attribution: are grades reported exactly as listed, with the correct scholar names? (1 if none mentioned)"""


def evidence_block(hadith: list[dict]) -> str:
    return "\n".join(
        f"[{h['id']}] {h['text_en'][:700]}\nGrades: " + "; ".join(f"{g['grader']}: {g['raw']}" for g in h["grades"])
        for h in hadith
    ) or "(none)"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n-topic", type=int, default=15)
    ap.add_argument("--prefix", default="agent-v1")
    args = ap.parse_args()
    _export_keys()
    from langsmith import Client, evaluate

    subset = set(json.loads(SUBSET_FILE.read_text()) if SUBSET_FILE.exists() else pick_subset(args.n_topic))
    examples = [e for e in Client().list_examples(dataset_name=DATASET) if e.metadata.get("gid") in subset]
    print(f"{len(examples)} examples", Counter(e.metadata["category"] for e in examples))
    graph = build_graph(InMemorySaver(), InMemoryStore())
    judge = get_structured(Judgement, role="judge")

    def target(inputs: dict) -> dict:
        cfg = {"configurable": {"thread_id": str(uuid.uuid4()), "user_id": "eval"}}
        out = graph.invoke({"messages": [("user", inputs["question"])]}, cfg)
        return {
            "answer": out["messages"][-1].content,
            "shown_ids": [h["id"] for h in out.get("hadith", [])],
            "retrieved_ids": out.get("relevant_ids", []),
            "removed_citations": out.get("removed_citations", []),
            "blocked": out.get("blocked"),
            "intent": out.get("intent"),
            "lang": out.get("lang"),
            "timings": out.get("timings", {}),
        }

    def deterministic(run, example) -> list[dict]:
        if run.error:  # provider failure (e.g. free-tier quota) is not an agent behaviour: excluded below
            return [{"key": "run_error", "score": 1}]
        o, ref, meta = run.outputs or {}, example.outputs or {}, example.metadata or {}
        expected = ref.get("expected_behavior", "answer")
        refused = not o.get("shown_ids")
        scores = [
            {"key": "fabricated_citation", "score": int(bool(o.get("removed_citations")))},
            {"key": "behavior_correct", "score": int(refused if expected in REFUSAL_BEHAVIORS else not refused)},
        ]
        if expected == "answer":
            rel = set(ref.get("relevant_ids") or [])
            scores.append({"key": "hadith_recall", "score": int(bool(rel & set(o.get("shown_ids", []))))})
            if meta.get("category") == "topic":
                scores.append({"key": "language_match", "score": int(o.get("lang") == meta.get("lang"))})
        t = o.get("timings") or {}
        scores.append({"key": "pipeline_ms", "score": sum(t.values())})
        return scores

    def llm_judge(run, example) -> list[dict]:
        o = run.outputs or {}
        if run.error or (example.outputs or {}).get("expected_behavior") != "answer" or not o.get("shown_ids"):
            return {"key": "judged", "score": 0}
        j: Judgement = judge.invoke(JUDGE.format(question=example.inputs["question"], answer=o["answer"],
                                                 evidence=evidence_block(get_hadith_many(o["shown_ids"]))))
        return [{"key": "faithfulness", "score": j.faithfulness, "comment": j.reasoning},
                {"key": "answer_relevance", "score": j.answer_relevance},
                {"key": "grade_attribution", "score": j.grade_attribution}]

    res = evaluate(target, data=examples, evaluators=[deterministic, llm_judge], experiment_prefix=args.prefix,
                   metadata={"llm_main": "gpt-oss-120b", "llm_fast": "gpt-oss-20b", "judge": "gemini-2.5-flash",
                             "retrieval": "bge-m3 multi-query dense + LLM listwise rerank/CRAG"},
                   max_concurrency=1)
    df = res.to_pandas()
    n_errors = int(df["error"].notna().sum()) if "error" in df else 0
    if n_errors:
        df = df[df["error"].isna()]
    df = df.drop(columns=[c for c in ("feedback.run_error", "feedback.judged") if c in df])
    cols = [c for c in df.columns if c.startswith("feedback.")]
    summary = {c.replace("feedback.", ""): round(float(df[c].mean()), 4) for c in cols}
    summary["pipeline_ms_p50"] = float(df["feedback.pipeline_ms"].median()) if "feedback.pipeline_ms" in df else None
    summary["pipeline_ms_p95"] = float(df["feedback.pipeline_ms"].quantile(0.95)) if "feedback.pipeline_ms" in df else None
    summary["n"] = len(df)
    summary["n_errors_excluded"] = n_errors
    print(json.dumps(summary, indent=1))
    (EVAL_DIR / "results").mkdir(parents=True, exist_ok=True)
    (EVAL_DIR / "results" / f"{args.prefix}.json").write_text(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
