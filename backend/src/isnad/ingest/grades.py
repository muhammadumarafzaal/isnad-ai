"""Normalise free-text scholar grades into a small canonical scale.

The raw grade string is ALWAYS kept and shown to users; the canonical value only drives
filters and badge colours. When a label is ambiguous we choose the more conservative
(weaker) category, e.g. Tirmidhi's "Hasan Sahih" maps to HASAN, not SAHIH.
"""
from __future__ import annotations

import re
from collections import Counter
from enum import StrEnum


class Grade(StrEnum):
    SAHIH = "sahih"
    HASAN = "hasan"
    DAIF = "daif"
    VERY_DAIF = "very_daif"  # includes munkar, shadh, matruk
    MAWDU = "mawdu"  # fabricated; includes batil
    UNKNOWN = "unknown"


# Weakest first: used both for rule priority and for conservative tie-breaking.
SEVERITY = [Grade.MAWDU, Grade.VERY_DAIF, Grade.DAIF, Grade.HASAN, Grade.SAHIH, Grade.UNKNOWN]

_RULES: list[tuple[re.Pattern[str], Grade]] = [
    (re.compile(r"mawdu|maudu|batil|fabricat"), Grade.MAWDU),
    (re.compile(r"very\s*da.?if|munkar|shadh|matruk|da.?if\s*jiddan"), Grade.VERY_DAIF),
    (re.compile(r"da.?if|weak"), Grade.DAIF),
    (re.compile(r"hasan"), Grade.HASAN),
    (re.compile(r"sahih|agreed upon|bukhari|muslim|mutawatir"), Grade.SAHIH),
]

# Not a strength grade, but important context (whose words these are / chain gaps).
_FLAGS = {
    "mauquf": re.compile(r"mauquf|mawquf|muquf"),  # words of a Companion
    "maqtu": re.compile(r"maqtu"),  # words of a Successor
    "mursal": re.compile(r"mursal"),
    "isnad_only": re.compile(r"isnaa?d|sanad"),  # verdict on the chain, not the hadith overall
}

SAHIHAYN = {"bukhari", "muslim"}
CONSENSUS_GRADER = "Ijma' (scholarly consensus on the Sahihayn)"


def canonical(raw: str) -> Grade:
    s = raw.strip().lower()
    for pattern, grade in _RULES:
        if pattern.search(s):
            return grade
    return Grade.UNKNOWN


def flags(raw: str) -> list[str]:
    s = raw.strip().lower()
    return [name for name, p in _FLAGS.items() if p.search(s)]


def normalise(book: str, raw_grades: list[dict]) -> tuple[list[dict], Grade]:
    """Return (graded entries, overall consensus grade) for one hadith."""
    if not raw_grades and book in SAHIHAYN:
        return [
            {"grader": CONSENSUS_GRADER, "raw": "Sahih", "grade": Grade.SAHIH.value, "flags": []}
        ], Grade.SAHIH

    entries = [
        {
            "grader": g["name"].strip(),
            "raw": g["grade"].strip(),
            "grade": canonical(g["grade"]).value,
            "flags": flags(g["grade"]),
        }
        for g in raw_grades
        if g.get("grade", "").strip() not in ("", "-")
    ]
    return entries, consensus([Grade(e["grade"]) for e in entries])


def consensus(grades: list[Grade]) -> Grade:
    """Majority vote among graders; ties resolve to the weaker grade."""
    known = [g for g in grades if g is not Grade.UNKNOWN]
    if not known:
        return Grade.UNKNOWN
    counts = Counter(known)
    top = max(counts.values())
    tied = [g for g, c in counts.items() if c == top]
    return min(tied, key=SEVERITY.index)
