"""Chat endpoints: SSE streaming answers + conversation history."""
from __future__ import annotations

import json
import logging
import time
import uuid

from fastapi import APIRouter, Depends, HTTPException
from langchain_core.messages import AIMessage, AIMessageChunk, HumanMessage
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session
from sse_starlette.sse import EventSourceResponse

from isnad.api.deps import Principal, chat_quota, get_db, require_user
from isnad.api.runtime import astream_graph, get_graph
from isnad.db.models import Conversation, User
from isnad.rag.repository import get_hadith_many

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api", tags=["chat"])

STATUS = {
    "input_guard": "Checking your question",
    "understand": "Understanding the question",
    "retrieve": "Searching 36,000+ hadith",
    "grade_docs": "Verifying relevance",
    "rewrite": "Refining the search",
    "reference_lookup": "Looking up the reference",
    "generate": "Writing the answer",
    "grounding": "Checking every citation",
    "finalize": "Attaching sources",
}
STREAM_NODES = {"generate", "respond_direct"}
FINAL_NODES = {"finalize", "not_found", "respond_direct"}


class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    thread_id: str | None = Field(default=None, max_length=36)
    voice: bool = False  # shorter, speakable answers (used by the voice agent)


def _own_thread(db: Session, p: Principal, thread_id: str | None) -> tuple[str, bool]:
    """Return (thread_id, is_new). A thread belonging to another user is treated as not found."""
    if not thread_id:
        return str(uuid.uuid4()), True
    conv = db.get(Conversation, thread_id)
    if conv is None:
        return thread_id, p.user_id is not None  # guest threads are not listed
    if conv.user_id != p.user_id:
        raise HTTPException(404, "Conversation not found")
    return thread_id, False


def _sse(event: str, data: dict) -> dict:
    return {"event": event, "data": json.dumps(data, ensure_ascii=False, default=str)}


@router.post("/chat/stream")
async def chat_stream(body: ChatIn, p: Principal = Depends(chat_quota), db: Session = Depends(get_db)):
    thread_id, is_new = _own_thread(db, p, body.thread_id)
    if is_new and p.user_id:
        db.add(Conversation(id=thread_id, user_id=p.user_id, title=body.message.strip()[:80]))
        db.commit()
    config = {"configurable": {"thread_id": thread_id, "user_id": p.user_id or "anonymous", "voice": body.voice},
              "run_name": "isnad-chat", "metadata": {"guest": p.is_guest, "voice": body.voice},
              "tags": ["api"]}

    async def events():
        t0 = time.perf_counter()
        first_token_ms = None
        yield _sse("meta", {"thread_id": thread_id})
        async for mode, chunk in astream_graph({"messages": [HumanMessage(body.message)]}, config):
            if mode == "error":
                log.exception("graph failed", exc_info=chunk)
                yield _sse("error", {"message": "Something went wrong. Please try again."})
                return
            if mode == "messages":
                msg, meta = chunk
                if isinstance(msg, AIMessageChunk) and meta.get("langgraph_node") in STREAM_NODES and msg.text:
                    first_token_ms = first_token_ms or round((time.perf_counter() - t0) * 1000)
                    yield _sse("token", {"text": msg.text})
                continue
            for node, update in chunk.items():
                if node in STATUS:
                    yield _sse("status", {"node": node, "label": STATUS[node]})
                if node == "grounding" and (update or {}).get("grounding_issue"):
                    yield _sse("revise", {"reason": "Re-checking an unsupported statement"})
                if node in FINAL_NODES and update:
                    final = next((m for m in update.get("messages", []) if isinstance(m, AIMessage)), None)
                    yield _sse("answer", {"text": final.content if final else "",
                                          "hadith": update.get("hadith", [])})
        yield _sse("done", {"thread_id": thread_id, "total_ms": round((time.perf_counter() - t0) * 1000),
                            "first_token_ms": first_token_ms})

    # no-transform: stops compression middleware/proxies (incl. the Next.js rewrite) from buffering
    # the whole stream to brotli/zstd-compress it; X-Accel-Buffering: same for nginx.
    return EventSourceResponse(events(), ping=15,
                               headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"})


class ConversationOut(BaseModel):
    id: str
    title: str
    updated_at: str


@router.get("/conversations", response_model=list[ConversationOut])
def list_conversations(user: User = Depends(require_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(Conversation).where(Conversation.user_id == user.id)
                      .order_by(Conversation.updated_at.desc()).limit(100))
    return [ConversationOut(id=c.id, title=c.title, updated_at=c.updated_at.isoformat()) for c in rows]


@router.get("/conversations/{thread_id}")
def get_conversation(thread_id: str, user: User = Depends(require_user), db: Session = Depends(get_db)):
    conv = db.get(Conversation, thread_id)
    if conv is None or conv.user_id != user.id:
        raise HTTPException(404, "Conversation not found")
    state = get_graph().get_state({"configurable": {"thread_id": thread_id}})
    out = []
    for m in state.values.get("messages", []):
        if isinstance(m, HumanMessage):
            out.append({"role": "user", "text": m.content})
        elif isinstance(m, AIMessage):
            out.append({"role": "assistant", "text": m.content,
                        "hadith": get_hadith_many(m.additional_kwargs.get("hadith_ids", []))})
    return {"id": conv.id, "title": conv.title, "messages": out}


@router.delete("/conversations/{thread_id}", status_code=204)
def delete_conversation(thread_id: str, user: User = Depends(require_user), db: Session = Depends(get_db)):
    conv = db.get(Conversation, thread_id)
    if conv is None or conv.user_id != user.id:
        raise HTTPException(404, "Conversation not found")
    db.delete(conv)
    db.commit()
    get_graph().checkpointer.delete_thread(thread_id)
