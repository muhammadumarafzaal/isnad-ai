"""Download raw hadith editions from fawazahmed0/hadith-api.

Usage: uv run python -m isnad.ingest.download
Files land in data/raw/fawaz/<edition>.json. Existing files are skipped (idempotent).
"""
from __future__ import annotations

import json
import time

import httpx
from rich.progress import track

from isnad.config import DATA_DIR

RAW_DIR = DATA_DIR / "raw" / "fawaz"
MIRRORS = [
    "https://cdn.jsdelivr.net/gh/fawazahmed0/hadith-api@1/editions/{e}.min.json",
    "https://raw.githubusercontent.com/fawazahmed0/hadith-api/1/editions/{e}.min.json",
]

# book slug -> display name. Kutub al-Sittah first, then supplementary collections.
BOOKS: dict[str, str] = {
    "bukhari": "Sahih al-Bukhari",
    "muslim": "Sahih Muslim",
    "abudawud": "Sunan Abi Dawud",
    "tirmidhi": "Jami' at-Tirmidhi",
    "nasai": "Sunan an-Nasa'i",
    "ibnmajah": "Sunan Ibn Majah",
    "malik": "Muwatta Malik",
    "nawawi": "Forty Hadith of an-Nawawi",
    "qudsi": "Forty Hadith Qudsi",
}
# edition prefix -> our field. "ara" carries diacritics; "ara...1" is the plain-letter variant.
LANGS = {"ara": "ar", "ara1": "ar_plain", "eng": "en", "urd": "ur"}


def edition_name(book: str, prefix: str) -> str:
    return f"ara-{book}1" if prefix == "ara1" else f"{prefix}-{book}"


def fetch(client: httpx.Client, edition: str) -> dict | None:
    for url in MIRRORS:
        for attempt in range(3):
            try:
                r = client.get(url.format(e=edition))
                if r.status_code == 404:
                    break  # try next mirror
                r.raise_for_status()
                return r.json()
            except (httpx.HTTPError, json.JSONDecodeError):
                time.sleep(2**attempt)
    return None


def main() -> None:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    jobs = [(b, p) for b in BOOKS for p in LANGS]
    missing = []
    with httpx.Client(timeout=120, follow_redirects=True) as client:
        for book, prefix in track(jobs, description="Downloading editions"):
            ed = edition_name(book, prefix)
            out = RAW_DIR / f"{ed}.json"
            if out.exists():
                continue
            data = fetch(client, ed)
            if data is None:
                missing.append(ed)
                continue
            out.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    print(f"done. missing editions (expected for books without Urdu): {missing}")


if __name__ == "__main__":
    main()
