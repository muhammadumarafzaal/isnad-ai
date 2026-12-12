"""Merge raw editions into one canonical record per hadith.

Usage: uv run python -m isnad.ingest.build
Outputs:
  data/processed/hadith.jsonl          one JSON record per hadith
  data/processed/collections.json      book + chapter metadata
  data/processed/quality_report.json   coverage stats (used in README / data card)
"""
from __future__ import annotations

import json
import re
from collections import Counter

from isnad.config import DATA_DIR
from isnad.ingest.download import BOOKS, RAW_DIR, edition_name
from isnad.ingest.grades import normalise

OUT_DIR = DATA_DIR / "processed"
_NARRATED = [
    re.compile(r"^\s*(?:And )?(?:It was )?narrated (?:from |that |by )?(.{3,70}?)(?::|\bthat\b|\()", re.IGNORECASE),
    re.compile(r"^\s*(?:On the authority of )(.{3,70}?)(?:,|:|\bwho\b)", re.IGNORECASE),
    re.compile(r"^\s*([A-Z][\w'. -]{2,60}?) (?:reported|narrated|said)\b"),
]
_SPACES = re.compile(r"\s+")


def load(edition: str) -> dict | None:
    path = RAW_DIR / f"{edition}.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def num_key(n: float) -> str:
    """7 -> '7', 402.2 -> '402.2'. Stable string ids for decimal sub-numbers."""
    f = float(n)
    return str(int(f)) if f.is_integer() else str(f)


def clean(text: str) -> str:
    return _SPACES.sub(" ", text or "").strip()


def companion_from_english(text: str) -> str | None:
    """Best-effort first named narrator from the English translation (heuristic, display only)."""
    for pattern in _NARRATED:
        if m := pattern.match(text):
            return m.group(1).strip(" ,")
    return None


def build_book(book: str) -> tuple[list[dict], dict, dict]:
    eds = {p: load(edition_name(book, p)) for p in ("ara", "ara1", "eng", "urd")}
    by_num = {
        p: {num_key(h["hadithnumber"]): h for h in d["hadiths"]} if d else {} for p, d in eds.items()
    }
    eng_meta = eds["eng"]["metadata"]
    ara_meta = eds["ara"]["metadata"]
    chapters = {
        sid: {"en": name, "ar": ara_meta["sections"].get(sid, "")}
        for sid, name in eng_meta["sections"].items()
        if name
    }

    records, stats = [], Counter()
    for key, base in by_num["ara"].items():
        ar = clean(base["text"])
        en = clean(by_num["eng"].get(key, {}).get("text", ""))
        ur = clean(by_num["urd"].get(key, {}).get("text", ""))
        if not ar and not en:
            stats["dropped_empty"] += 1
            continue
        # Grades: English edition is the reference copy; fall back to Arabic.
        raw_grades = by_num["eng"].get(key, base).get("grades") or base.get("grades") or []
        grades, overall = normalise(book, raw_grades)
        section = str(base.get("reference", {}).get("book", "")) or None
        records.append(
            {
                "id": f"{book}:{key}",
                "book": book,
                "book_name": BOOKS[book],
                "hadith_number": key,
                "arabic_number": num_key(base["arabicnumber"]) if base.get("arabicnumber") else None,
                "chapter_id": section,
                "chapter_en": chapters.get(section, {}).get("en"),
                "chapter_ar": chapters.get(section, {}).get("ar"),
                "in_book_ref": base.get("reference"),
                "text_ar": ar,
                "text_ar_plain": clean(by_num["ara1"].get(key, {}).get("text", "")),
                "text_en": en,
                "text_ur": ur,
                "companion": companion_from_english(en),
                "grades": grades,
                "grade": overall.value,
                "sunnah_url": f"https://sunnah.com/{book}:{key.replace('.', '')}",
            }
        )
        stats["total"] += 1
        stats["has_en"] += bool(en)
        stats["has_ur"] += bool(ur)
        stats["has_ar"] += bool(ar)
        stats["has_companion"] += bool(records[-1]["companion"])
        stats[f"grade_{overall.value}"] += 1
    return records, {"name": BOOKS[book], "chapters": chapters}, dict(stats)


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    collections, report, total = {}, {}, 0
    with (OUT_DIR / "hadith.jsonl").open("w", encoding="utf-8") as f:
        for book in BOOKS:
            records, meta, stats = build_book(book)
            for r in records:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
            collections[book] = meta
            report[book] = stats
            total += len(records)
            print(f"{book:10} {len(records):6} hadith  {stats}")
    (OUT_DIR / "collections.json").write_text(
        json.dumps(collections, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    (OUT_DIR / "quality_report.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    print(f"TOTAL {total} hadith -> {OUT_DIR / 'hadith.jsonl'}")


if __name__ == "__main__":
    main()
