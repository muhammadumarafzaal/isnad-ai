"""Build the text units to embed: one per (hadith, language).

Usage: uv run python -m isnad.index.prepare
Output: data/processed/embed/embed_input.jsonl  {pid, hadith_id, lang, text}

Contextual-retrieval style: each unit is prefixed with its collection and chapter, so the vector
carries "where this hadith lives" (e.g. a query about wudu matches the Purification chapter).
Arabic uses the diacritic-free edition (fewer fragmented tokens, better recall).
"""
from __future__ import annotations

import json

from isnad.ingest.build import OUT_DIR

EMBED_DIR = OUT_DIR / "embed"
BOOK_AR = {
    "bukhari": "صحيح البخاري",
    "muslim": "صحيح مسلم",
    "abudawud": "سنن أبي داود",
    "tirmidhi": "جامع الترمذي",
    "nasai": "سنن النسائي",
    "ibnmajah": "سنن ابن ماجه",
    "malik": "موطأ مالك",
    "nawawi": "الأربعون النووية",
    "qudsi": "الأحاديث القدسية",
}


def units(r: dict) -> list[tuple[str, str]]:
    ch_en, ch_ar = r.get("chapter_en") or "", r.get("chapter_ar") or ""
    out = []
    if r["text_en"]:
        out.append(("en", f"{r['book_name']} - {ch_en}: {r['text_en']}"))
    if r["text_ar_plain"] or r["text_ar"]:
        out.append(("ar", f"{BOOK_AR[r['book']]} - {ch_ar}: {r['text_ar_plain'] or r['text_ar']}"))
    if r["text_ur"]:
        out.append(("ur", f"{BOOK_AR[r['book']]} - {ch_ar}: {r['text_ur']}"))
    return out


def main() -> None:
    EMBED_DIR.mkdir(parents=True, exist_ok=True)
    pid = 0
    with (EMBED_DIR / "embed_input.jsonl").open("w", encoding="utf-8") as f:
        for line in (OUT_DIR / "hadith.jsonl").open(encoding="utf-8"):
            r = json.loads(line)
            for lang, text in units(r):
                f.write(json.dumps({"pid": pid, "hadith_id": r["id"], "lang": lang, "text": text},
                                   ensure_ascii=False) + "\n")
                pid += 1
    print(f"{pid} units -> {EMBED_DIR / 'embed_input.jsonl'}")


if __name__ == "__main__":
    main()
