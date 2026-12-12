"""Load data/processed/*.json(l) into Postgres. Idempotent: replaces the hadith corpus in one transaction.

Usage: uv run python -m isnad.ingest.load
"""
from __future__ import annotations

import json

from sqlalchemy import delete, insert

from isnad.db.models import Chapter, Collection, Hadith, HadithGrade, IngestRun
from isnad.db.session import get_sessionmaker
from isnad.ingest.build import OUT_DIR

BATCH = 2000


def main() -> None:
    collections = json.loads((OUT_DIR / "collections.json").read_text(encoding="utf-8"))
    report = json.loads((OUT_DIR / "quality_report.json").read_text(encoding="utf-8"))
    records = [json.loads(line) for line in (OUT_DIR / "hadith.jsonl").open(encoding="utf-8")]

    with get_sessionmaker()() as s, s.begin():
        for model in (HadithGrade, Hadith, Chapter, Collection):
            s.execute(delete(model))
        s.execute(
            insert(Collection),
            [{"slug": k, "name": v["name"], "hadith_count": report[k]["total"]} for k, v in collections.items()],
        )
        s.execute(
            insert(Chapter),
            [
                {"book": k, "chapter_id": cid, "title_en": c["en"], "title_ar": c["ar"]}
                for k, v in collections.items()
                for cid, c in v["chapters"].items()
            ],
        )
        for i in range(0, len(records), BATCH):
            chunk = records[i : i + BATCH]
            s.execute(
                insert(Hadith),
                [
                    {
                        "id": r["id"],
                        "book": r["book"],
                        "hadith_number": r["hadith_number"],
                        "arabic_number": r["arabic_number"],
                        "chapter_id": r["chapter_id"],
                        "in_book_ref": r["in_book_ref"],
                        "text_ar": r["text_ar"],
                        "text_ar_plain": r["text_ar_plain"],
                        "text_en": r["text_en"],
                        "text_ur": r["text_ur"],
                        "narrator": (r["companion"] or "")[:128] or None,
                        "grade": r["grade"],
                        "sunnah_url": r["sunnah_url"],
                    }
                    for r in chunk
                ],
            )
            grade_rows = [{"hadith_id": r["id"], **g} for r in chunk for g in r["grades"]]
            if grade_rows:  # an empty executemany would insert one all-default row
                s.execute(insert(HadithGrade), grade_rows)
        s.add(IngestRun(source="fawazahmed0/hadith-api@1", hadith_count=len(records), report=report))
    print(f"loaded {len(records)} hadith into Postgres")


if __name__ == "__main__":
    main()
