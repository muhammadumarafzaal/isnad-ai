"""Corpus endpoints: browse, lookup, raw search (no LLM), Roman Urdu on demand, bookmarks."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import Integer, cast, func, select
from sqlalchemy.orm import Session

from isnad.api.deps import get_db, require_user
from isnad.api.security import rate_limit
from isnad.db.models import Bookmark, Chapter, Collection, Hadith, User
from isnad.rag.llm import get_llm
from isnad.rag.repository import get_hadith_many
from isnad.rag.retriever import SearchFilters, search

router = APIRouter(prefix="/api", tags=["hadith"])


@router.get("/collections")
def collections(db: Session = Depends(get_db)):
    rows = db.scalars(select(Collection).order_by(Collection.hadith_count.desc()))
    return [{"slug": c.slug, "name": c.name, "hadith_count": c.hadith_count} for c in rows]


@router.get("/collections/{book}/chapters")
def chapters(book: str, db: Session = Depends(get_db)):
    rows = db.scalars(select(Chapter).where(Chapter.book == book))
    out = [{"id": c.chapter_id, "title_en": c.title_en, "title_ar": c.title_ar} for c in rows]
    if not out:
        raise HTTPException(404, "Collection not found")
    return sorted(out, key=lambda c: float(c["id"]) if c["id"].replace(".", "").isdigit() else 0)


@router.get("/collections/{book}/hadith")
def list_hadith(book: str, chapter: str | None = None, grade: str | None = None,
                page: int = Query(1, ge=1), size: int = Query(20, ge=1, le=50), db: Session = Depends(get_db)):
    q = select(Hadith.id).where(Hadith.book == book)
    if chapter:
        q = q.where(Hadith.chapter_id == chapter)
    if grade:
        q = q.where(Hadith.grade == grade)
    total = db.scalar(select(func.count()).select_from(q.subquery()))
    order = cast(func.split_part(Hadith.hadith_number, ".", 1), Integer)
    ids = list(db.scalars(q.order_by(order, Hadith.hadith_number).offset((page - 1) * size).limit(size)))
    return {"total": total, "page": page, "items": get_hadith_many(ids)}


@router.get("/hadith/{hadith_id}")
def get_hadith(hadith_id: str):
    rec = get_hadith_many([hadith_id])
    if not rec:
        raise HTTPException(404, "Hadith not found")
    return rec[0]


@router.get("/search")
def raw_search(q: str = Query(min_length=2, max_length=300), book: list[str] | None = Query(None),
               grade: list[str] | None = Query(None), k: int = Query(10, ge=1, le=30)):
    """Semantic hadith search without the LLM (explore page). Hybrid dense+sparse."""
    res = search(q, k=k, mode="hybrid", filters=SearchFilters(books=book, grades=grade))
    return {"items": get_hadith_many([h.hadith_id for h in res.hits]), "timings_ms": res.timings_ms}


@router.get("/hadith/{hadith_id}/roman-urdu")
def roman_urdu(hadith_id: str, db: Session = Depends(get_db)):
    """Machine transliteration of the Urdu translation, generated once and cached in Postgres."""
    h = db.get(Hadith, hadith_id)
    if h is None:
        raise HTTPException(404, "Hadith not found")
    if h.text_roman_ur:
        return {"id": h.id, "text": h.text_roman_ur, "machine_generated": True}
    if not h.text_ur:
        raise HTTPException(404, "No Urdu translation available for this hadith")
    ok, _ = rate_limit("roman_ur:global", 300, 3600)  # protects the free LLM quota
    if not ok:
        raise HTTPException(429, "Transliteration is busy, please try again later")
    text = get_llm("fast", temperature=0).invoke(
        "Transliterate this Urdu text into Roman Urdu (Urdu written in Latin letters, the way Pakistanis "
        "type it, e.g. 'Rasool Allah (SAW) ne farmaya'). Transliterate only; do not translate, add or omit "
        f"anything. Output only the transliteration.\n\n{h.text_ur}"
    ).text.strip()
    h.text_roman_ur = text
    db.commit()
    return {"id": h.id, "text": text, "machine_generated": True}


class BookmarkIn(BaseModel):
    hadith_id: str
    note: str | None = None


@router.get("/bookmarks")
def list_bookmarks(user: User = Depends(require_user), db: Session = Depends(get_db)):
    ids = list(db.scalars(select(Bookmark.hadith_id).where(Bookmark.user_id == user.id)
                          .order_by(Bookmark.created_at.desc())))
    return get_hadith_many(ids)


@router.post("/bookmarks", status_code=201)
def add_bookmark(body: BookmarkIn, user: User = Depends(require_user), db: Session = Depends(get_db)):
    if db.get(Hadith, body.hadith_id) is None:
        raise HTTPException(404, "Hadith not found")
    db.merge(Bookmark(user_id=user.id, hadith_id=body.hadith_id, note=body.note))
    db.commit()
    return {"ok": True}


@router.delete("/bookmarks/{hadith_id}", status_code=204)
def delete_bookmark(hadith_id: str, user: User = Depends(require_user), db: Session = Depends(get_db)):
    if bm := db.get(Bookmark, (user.id, hadith_id)):
        db.delete(bm)
        db.commit()
