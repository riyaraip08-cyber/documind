"""Shared tokenisation so BM25, the hashing embedder and the guards agree."""

from __future__ import annotations

import re

_TOKEN = re.compile(r"[a-zA-Z0-9äöüßéèàçñ€%]+(?:[-'][a-zA-Z0-9]+)*")

STOPWORDS = frozenset(
    """a an and are as at be by for from has have how i in is it its of on or that the
    their there this to was were what when where which who will with you your do does can
    may must shall under per if not no any all""".split()
)


def tokenize(text: str, drop_stopwords: bool = True) -> list[str]:
    toks = [t.lower() for t in _TOKEN.findall(text)]
    if drop_stopwords:
        toks = [t for t in toks if t not in STOPWORDS]
    return toks


_SENT_SPLIT = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9(])")


def split_sentences(text: str) -> list[str]:
    parts = [s.strip() for s in _SENT_SPLIT.split(text.replace("\n", " ")) if s.strip()]
    return parts
