"""Isnad AI agent: agentic + corrective + self-reflective RAG on LangGraph.

    START -> input_guard -> understand -> (route)
        greeting/out_of_scope/blocked ------------------------------> respond_direct -> memory -> END
        reference ------> reference_lookup ---------------------+
        followup -------> reuse_previous -----------------------+--> generate -> grounding --> finalize -> memory -> END
        search/grade ---> retrieve -> grade_docs --(relevant)---+           ^          | (unsupported, 1 retry)
                              ^           |(none, <2 rewrites)              +----------+
                              +-- rewrite-+
                                          |(none, exhausted) --> not_found -> memory -> END

Hadith text shown to users is hydrated from Postgres by id in `finalize`; the LLM only cites tags.
"""
from __future__ import annotations

import re
import time
from typing import Literal

from langchain_core.messages import AIMessage, HumanMessage, RemoveMessage, SystemMessage
from langchain_core.runnables import RunnableConfig
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.store.base import BaseStore
from pydantic import BaseModel, Field

from isnad.rag import prompts as P
from isnad.rag.guardrails import check_input, enforce_citations
from isnad.rag.llm import get_llm, get_structured
from isnad.rag.repository import get_by_reference, get_hadith_many
from isnad.rag.retriever import Hit, SearchFilters, llm_rerank, multi_search

MAX_REWRITES = 2
MAX_REGENERATIONS = 1
TOP_K = 5  # hadith passed to generation
CANDIDATES = 15  # fused candidates passed to the LLM rerank/grade step
SUMMARISE_AFTER = 12  # messages


# ---------------- state ----------------
class AgentState(MessagesState, total=False):
    lang: str
    intent: str
    question: str
    queries: list[str]
    books: list[str]
    authentic_only: bool
    reference: dict | None
    candidate_ids: list[str]
    relevant_ids: list[str]
    rewrites: int
    regenerations: int
    draft: str
    grounding_issue: str | None
    blocked: str | None  # injection | out_of_scope | too_long | empty
    hadith: list[dict]  # hydrated records for the UI (this turn)
    last_hadith_ids: list[str]  # persisted for follow-ups
    removed_citations: list[str]
    summary: str
    timings: dict


class Understanding(BaseModel):
    lang: Literal["en", "ur", "roman_ur", "ar"]
    intent: Literal["hadith_search", "reference", "grade_check", "followup", "greeting", "out_of_scope"]
    standalone_question: str
    search_queries: list[str] = Field(default_factory=list)
    books: list[str] = Field(default_factory=list)
    authentic_only: bool = False
    reference_book: str | None = None
    reference_number: str | None = None


class Grounding(BaseModel):
    grounded: bool
    issue: str = ""


VALID_BOOKS = {"bukhari", "muslim", "abudawud", "tirmidhi", "nasai", "ibnmajah", "malik", "nawawi", "qudsi"}


def _user_id(config: RunnableConfig) -> str:
    return config.get("configurable", {}).get("user_id", "anonymous")


def _last_human(state: AgentState) -> str:
    return next((m.content for m in reversed(state["messages"]) if isinstance(m, HumanMessage)), "")


def _timed(state: AgentState, name: str, t0: float) -> dict:
    return {**(state.get("timings") or {}), name: round((time.perf_counter() - t0) * 1000)}


# ---------------- nodes ----------------
def input_guard(state: AgentState) -> dict:
    t0 = time.perf_counter()
    allowed, reason, _ = check_input(_last_human(state))
    # reset per-turn fields (the checkpointer keeps state across turns)
    return {"blocked": None if allowed else reason, "hadith": [], "rewrites": 0, "regenerations": 0,
            "relevant_ids": [], "candidate_ids": [], "removed_citations": [], "grounding_issue": None,
            "draft": "", "reference": None, "intent": "blocked" if not allowed else "",
            "timings": _timed({"timings": {}}, "guard", t0)}


_ARABIC_SCRIPT = re.compile(r"[\u0600-\u06FF\u0750-\u077F\uFB50-\uFDFF\uFE70-\uFEFF]")
_URDU_ONLY = re.compile(r"[ٹڈڑںےہھکگپچژۓ]")


def reconcile_lang(text: str, llm_lang: str) -> str:
    """Script is a hard signal the LLM sometimes ignores (e.g. Roman Urdu labelled "ur")."""
    letters = [c for c in text if c.isalpha()]
    arabic_share = sum(bool(_ARABIC_SCRIPT.match(c)) for c in letters) / max(len(letters), 1)
    if arabic_share < 0.3:  # Latin script
        return {"ur": "roman_ur", "ar": "en"}.get(llm_lang, llm_lang)
    if _URDU_ONLY.search(text):
        return "ur"
    return llm_lang if llm_lang in ("ar", "ur") else "ar"


def understand(state: AgentState, config: RunnableConfig, *, store: BaseStore) -> dict:
    t0 = time.perf_counter()
    prof = store.get(("profile", _user_id(config)), "prefs")
    profile = prof.value if prof else {}
    history = list(state["messages"][-6:])
    u: Understanding = get_structured(Understanding, role="fast", temperature=0).invoke(
        [SystemMessage(P.UNDERSTAND.format(profile=profile or "none", summary=state.get("summary") or "none")),
         *history]
    )
    books = [b for b in u.books if b in VALID_BOOKS]
    ref = None
    if u.intent == "reference" and u.reference_book in VALID_BOOKS and u.reference_number:
        ref = {"book": u.reference_book, "number": u.reference_number.strip()}
    return {"lang": reconcile_lang(_last_human(state), u.lang), "intent": u.intent, "question": u.standalone_question,
            "queries": u.search_queries[:4], "books": books, "authentic_only": u.authentic_only,
            "reference": ref, "timings": _timed(state, "understand", t0)}


def route(state: AgentState) -> str:
    if state.get("blocked"):
        return "respond_direct"
    intent = state["intent"]
    if intent in ("greeting", "out_of_scope"):
        return "respond_direct"
    if intent == "reference" and state.get("reference"):
        return "reference_lookup"
    if intent == "followup" and state.get("last_hadith_ids"):
        return "reuse_previous"
    return "retrieve"


def respond_direct(state: AgentState) -> dict:
    lang = state.get("lang") or "en"
    if state.get("blocked") == "injection":
        text = P.REFUSALS["injection"][lang]
    elif state.get("blocked"):
        text = {"too_long": "Your message is too long. Please keep it under 2000 characters.",
                "empty": "Please type a question."}.get(state["blocked"], P.REFUSALS["out_of_scope"][lang])
    elif state.get("intent") == "out_of_scope":
        text = P.REFUSALS["out_of_scope"][lang]
    else:  # greeting / small talk: short, on-brand, no hadith claims
        text = get_llm("fast").invoke(
            [SystemMessage("You are Isnad AI, a hadith search assistant. Reply briefly and warmly in "
                           f"{P.LANG_NAMES[lang]}. Never quote or invent hadith. Offer to find hadith on a topic."),
             HumanMessage(_last_human(state))]
        ).text
    return {"messages": [AIMessage(text)], "hadith": []}


def reference_lookup(state: AgentState) -> dict:
    rec = get_by_reference(state["reference"]["book"], state["reference"]["number"])
    return {"relevant_ids": [rec["id"]] if rec else [], "candidate_ids": [rec["id"]] if rec else []}


def reuse_previous(state: AgentState) -> dict:
    return {"relevant_ids": state["last_hadith_ids"], "candidate_ids": state["last_hadith_ids"]}


def retrieve(state: AgentState) -> dict:
    t0 = time.perf_counter()
    grades = ["sahih", "hasan"] if state.get("authentic_only") else None
    res = multi_search(state["question"], state.get("queries") or [], k=CANDIDATES,
                       filters=SearchFilters(books=state.get("books") or None, grades=grades),
                       variant_mode="dense")  # ablation: mq_dense+LLM rerank = best MRR (see DECISIONS ADR-006)
    return {"candidate_ids": [h.hadith_id for h in res.hits], "timings": _timed(state, "retrieve", t0)}


def _context(ids: list[str], max_chars: int = 1200) -> str:
    blocks = []
    for r in get_hadith_many(ids):
        grades = "; ".join(f"{g['grader']}: {g['raw']}" for g in r["grades"]) or "not graded in dataset"
        blocks.append(
            f'<hadith tag="[[{r["id"]}]]" ref="{r["book_name"]} {r["hadith_number"]}" '
            f'narrator="{r["narrator"] or "-"}">\n{(r["text_en"] or r["text_ar"])[:max_chars]}\n'
            f"Grades: {grades}\n</hadith>"
        )
    return "\n".join(blocks)


def grade_docs(state: AgentState) -> dict:
    """CRAG + listwise rerank in ONE LLM call: keep only candidates that truly address the
    question, ordered by relevance. Empty result triggers query rewriting."""
    t0 = time.perf_counter()
    ids = state.get("candidate_ids") or []
    if not ids:
        return {"relevant_ids": [], "timings": _timed(state, "grade_docs", t0)}
    hits = llm_rerank(state["question"], [Hit(i, 0.0, "en") for i in ids], TOP_K, keep_irrelevant=False)
    return {"relevant_ids": [h.hadith_id for h in hits], "timings": _timed(state, "grade_docs", t0)}


def after_grading(state: AgentState) -> str:
    if state.get("relevant_ids"):
        return "generate"
    return "rewrite" if state.get("rewrites", 0) < MAX_REWRITES else "not_found"


class Rewrite(BaseModel):
    queries: list[str]


def rewrite(state: AgentState) -> dict:
    out: Rewrite = get_structured(Rewrite, role="fast", temperature=0.5).invoke(
        P.REWRITE.format(question=state["question"], queries=state.get("queries"))
    )
    return {"queries": out.queries[:4], "rewrites": state.get("rewrites", 0) + 1}


def not_found(state: AgentState) -> dict:
    return {"messages": [AIMessage(P.REFUSALS["not_found"][state.get("lang") or "en"])], "hadith": [],
            "last_hadith_ids": []}


def generate(state: AgentState, config: RunnableConfig) -> dict:
    t0 = time.perf_counter()
    lang = state.get("lang") or "en"
    prompt = P.GENERATE.format(question=state["question"], intent=state["intent"],
                               context=_context(state["relevant_ids"]))
    if config.get("configurable", {}).get("voice"):
        prompt += ("\n\nVOICE MODE: this answer will be spoken aloud. Use at most 70 words, plain sentences, "
                   "no markdown, no lists. Cite at most 2 hadith tags.")
    if state.get("grounding_issue"):
        prompt += f"\n\nYour previous draft had an unsupported claim: {state['grounding_issue']}. Fix it."
    msg = get_llm("main").invoke([SystemMessage(P.SYSTEM.format(lang_name=P.LANG_NAMES[lang])),
                                  *([SystemMessage(f"Conversation so far (summary): {state['summary']}")]
                                    if state.get("summary") else []),
                                  HumanMessage(prompt)])
    return {"draft": msg.text, "timings": _timed(state, "generate", t0)}


def grounding(state: AgentState) -> dict:
    """Self-RAG reflection: verify the draft against the evidence."""
    t0 = time.perf_counter()
    out: Grounding = get_structured(Grounding, role="verify", temperature=0).invoke(
        P.GROUNDING.format(context=_context(state["relevant_ids"], 800), answer=state["draft"])
    )
    issue = None if out.grounded else (out.issue or "unsupported claim")
    return {"grounding_issue": issue, "regenerations": state.get("regenerations", 0) + (0 if out.grounded else 1),
            "timings": _timed(state, "grounding", t0)}


def after_grounding(state: AgentState) -> str:
    if state.get("grounding_issue") and state.get("regenerations", 0) <= MAX_REGENERATIONS:
        return "generate"
    return "finalize"


def finalize(state: AgentState) -> dict:
    answer, valid, removed = enforce_citations(state["draft"], set(state["relevant_ids"]))
    shown = valid or state["relevant_ids"][:3]
    return {"messages": [AIMessage(answer, additional_kwargs={"hadith_ids": shown})],
            "hadith": get_hadith_many(shown), "last_hadith_ids": shown,
            "removed_citations": removed}


def memory(state: AgentState, config: RunnableConfig, *, store: BaseStore) -> dict:
    """Long-term: user language + recent topics. Short-term: summarise old turns."""
    ns, uid = ("profile", _user_id(config)), _user_id(config)
    if uid != "anonymous" and not state.get("blocked") and state.get("question"):
        prev = store.get(ns, "prefs")
        prefs = prev.value if prev else {"topics": []}
        prefs["lang"] = state.get("lang", prefs.get("lang"))
        prefs["topics"] = ([state["question"]] + [t for t in prefs.get("topics", []) if t != state["question"]])[:10]
        store.put(ns, "prefs", prefs)

    msgs = state["messages"]
    if len(msgs) <= SUMMARISE_AFTER:
        return {}
    old = msgs[:-4]
    text = "\n".join(f"{m.type}: {m.content[:400]}" for m in old)
    summary = get_llm("fast").invoke(
        f"Previous summary: {state.get('summary') or 'none'}\n\nSummarise this hadith-assistant conversation "
        f"in <=120 words (topics asked, hadith tags shown, user preferences):\n{text}"
    ).text
    return {"summary": summary, "messages": [RemoveMessage(id=m.id) for m in old]}


# ---------------- graph ----------------
def build_graph(checkpointer=None, store=None):
    g = StateGraph(AgentState)
    for name, fn in [("input_guard", input_guard), ("understand", understand), ("respond_direct", respond_direct),
                     ("reference_lookup", reference_lookup), ("reuse_previous", reuse_previous),
                     ("retrieve", retrieve), ("grade_docs", grade_docs), ("rewrite", rewrite),
                     ("not_found", not_found), ("generate", generate), ("grounding", grounding),
                     ("finalize", finalize), ("memory", memory)]:
        g.add_node(name, fn)
    g.add_edge(START, "input_guard")
    g.add_conditional_edges("input_guard", lambda s: "respond_direct" if s.get("blocked") else "understand")
    g.add_conditional_edges("understand", route)
    g.add_conditional_edges("reference_lookup", lambda s: "generate" if s.get("relevant_ids") else "not_found")
    g.add_edge("reuse_previous", "generate")
    g.add_edge("retrieve", "grade_docs")
    g.add_conditional_edges("grade_docs", after_grading)
    g.add_edge("rewrite", "retrieve")
    g.add_edge("generate", "grounding")
    g.add_conditional_edges("grounding", after_grounding)
    for n in ("finalize", "not_found", "respond_direct"):
        g.add_edge(n, "memory")
    g.add_edge("memory", END)
    return g.compile(checkpointer=checkpointer, store=store)
