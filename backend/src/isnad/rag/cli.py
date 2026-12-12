"""Ask the agent from the terminal (in-memory checkpointer/store).

Usage: uv run python -m isnad.rag.cli "What did the Prophet say about patience?" ["follow-up" ...]
"""
from __future__ import annotations

import sys
import uuid

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.store.memory import InMemoryStore

from isnad.rag.agent import build_graph
from isnad.rag.llm import _export_keys


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    _export_keys()
    graph = build_graph(InMemorySaver(), InMemoryStore())
    cfg = {"configurable": {"thread_id": str(uuid.uuid4()), "user_id": "cli"}}
    for q in sys.argv[1:]:
        out = graph.invoke({"messages": [("user", q)]}, cfg)
        print(f"\n>>> {q}\n[intent={out.get('intent')} lang={out.get('lang')} blocked={out.get('blocked')} "
              f"rewrites={out.get('rewrites')} regen={out.get('regenerations')}]")
        print(out["messages"][-1].content)
        for h in out.get("hadith", []):
            print(f"  - {h['id']} [{h['grade']}] {', '.join(g['grader'] + ': ' + g['raw'] for g in h['grades'][:3])}")
        if out.get("removed_citations"):
            print("  ! removed invalid citations:", out["removed_citations"])
        print("  timings ms:", out.get("timings"))


if __name__ == "__main__":
    main()
