"""Heuristic narrator-chain (isnad) extraction from the diacritic-free Arabic text.

The chain is the run of names linked by transmission formulas (حدثنا، أخبرنا، عن، سمعت …)
before the matn begins. Output is ordered compiler's teacher -> ... -> Companion -> the Prophet ﷺ.
Best-effort and labelled "auto-extracted" in the UI; never used for grading.
"""
from __future__ import annotations

import re

_FORMULA = r"(?:حدثنا|حدثني|حدثناه|وحدثنا|وحدثني|وأخبرنا|واخبرنا|أخبرنا|اخبرنا|أخبرني|اخبرني|أنبأنا|انبانا|نبأنا|سمعت|سمع|عن)"
_SPLIT = re.compile(rf"(?:^|[\s،,]+){_FORMULA}\s+")
# matn begins once the Prophet (or a Companion's direct report about him) is reached
_PROPHET = re.compile(r"(رسول الله|النبي|نبي الله)")
# trailing particles must be whole words (preceded by a space), or punctuation
_TRAILING = re.compile(r"(?:\s+(?:قال|قالت|يقول|أنه|انه|أن|ان|أنها|انها)|\s*[،,])\s*$")
_TARADDI = re.compile(r"\s*رض[يى] الله عن(?:ه|ها|هما|هم)\b.*$")  # "may Allah be pleased with him" + rest
_TAHWIL = re.compile(r"[،,]?\s+ح\s+")  # chain switch marker
_MAX_NAME = 60


_ASIDE = re.compile(r"\s*-\s*[^-]{1,40}\s*-\s*")  # "- وهو ابن زريع -" (clarifying aside)


def _clean(name: str) -> str:
    name = _TARADDI.sub("", _ASIDE.sub(" ", name))
    prev = None
    while prev != name:
        prev, name = name, _TRAILING.sub("", name).strip(" ،,.:")
    # cut at the first verb-like continuation ("... قال سمعت ...")
    return re.split(r"\s(?:قال|قالت|يقول|يحدث|أنه|انه)\s", name)[0].strip(" ،,")


def extract_chain(text_ar_plain: str) -> list[str]:
    if not text_ar_plain:
        return []
    head = text_ar_plain[:900]
    m = _PROPHET.search(head)
    isnad_part = head[: m.start()] if m else head[:400]
    isnad_part = _TAHWIL.split(isnad_part)[-1]  # with multiple chains keep the final, complete one
    parts = [p for p in _SPLIT.split(isnad_part) if p.strip()]
    chain = []
    for p in parts:
        name = _clean(p)
        if 2 < len(name) <= _MAX_NAME and name not in chain:
            chain.append(name)
    if not chain:
        return []
    return [*chain, "النبي ﷺ"] if m else chain
