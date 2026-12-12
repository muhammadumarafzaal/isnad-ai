"""Read access to the hadith corpus. Everything users see as hadith text comes through here."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from isnad.db.models import Collection, Hadith
from isnad.db.session import get_sessionmaker
from isnad.ingest.isnad_chain import extract_chain

_LANG_COL = {"en": Hadith.text_en, "ar": Hadith.text_ar_plain, "ur": Hadith.text_ur}


def get_texts(ids: list[str], lang: str = "en") -> dict[str, str]:
    """id -> text in `lang`, falling back to English when that translation is missing."""
    if not ids:
        return {}
    col = _LANG_COL.get(lang, Hadith.text_en)
    with get_sessionmaker()() as s:
        rows = s.execute(select(Hadith.id, col, Hadith.text_en).where(Hadith.id.in_(ids))).all()
    return {i: (t or en) for i, t, en in rows}


def get_hadith_many(ids: list[str]) -> list[dict]:
    """Full hydrated records in the order of `ids` (unknown ids are dropped)."""
    if not ids:
        return []
    with get_sessionmaker()() as s:
        rows = s.scalars(select(Hadith).where(Hadith.id.in_(ids)).options(selectinload(Hadith.grades))).all()
        names = dict(s.execute(select(Collection.slug, Collection.name)).all())
    by_id = {h.id: h for h in rows}
    return [_to_dict(by_id[i], names) for i in ids if i in by_id]


def get_by_reference(book: str, number: str) -> dict | None:
    with get_sessionmaker()() as s:
        hid = s.scalar(select(Hadith.id).where(Hadith.book == book, Hadith.hadith_number == number))
    return (get_hadith_many([hid]) or [None])[0] if hid else None


def _to_dict(h: Hadith, names: dict[str, str]) -> dict:
    return {
        "id": h.id,
        "book": h.book,
        "book_name": names.get(h.book, h.book),
        "hadith_number": h.hadith_number,
        "chapter_id": h.chapter_id,
        "narrator": h.narrator,
        "text_ar": h.text_ar,
        "text_en": h.text_en,
        "text_ur": h.text_ur,
        "text_roman_ur": h.text_roman_ur,
        "grade": h.grade,
        "grades": [{"grader": g.grader, "raw": g.raw, "grade": g.grade, "flags": g.flags} for g in h.grades],
        "sunnah_url": h.sunnah_url,
        "isnad": extract_chain(h.text_ar_plain),  # heuristic, labelled "auto-extracted" in the UI
    }
