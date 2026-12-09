"""Okapi BM25 implemented from scratch (no rank_bm25 dependency)."""

from __future__ import annotations

import math
from collections import Counter

from .text import tokenize


class BM25:
    def __init__(self, k1: float = 1.5, b: float = 0.75):
        self.k1, self.b = k1, b
        self.docs: list[Counter] = []
        self.lens: list[int] = []
        self.df: Counter = Counter()
        self.avgdl = 0.0

    def fit(self, texts: list[str]) -> "BM25":
        self.docs = [Counter(tokenize(t)) for t in texts]
        self.lens = [sum(c.values()) for c in self.docs]
        self.df = Counter()
        for c in self.docs:
            self.df.update(c.keys())
        self.avgdl = (sum(self.lens) / len(self.lens)) if self.lens else 0.0
        return self

    def idf(self, term: str) -> float:
        n = len(self.docs)
        df = self.df.get(term, 0)
        return math.log(1.0 + (n - df + 0.5) / (df + 0.5))

    def scores(self, query: str) -> list[float]:
        q = tokenize(query)
        out = [0.0] * len(self.docs)
        for term in set(q):
            idf = self.idf(term)
            if idf <= 0:
                continue
            for i, tf in enumerate(self.docs):
                f = tf.get(term, 0)
                if not f:
                    continue
                denom = f + self.k1 * (1 - self.b + self.b * self.lens[i] / (self.avgdl or 1.0))
                out[i] += idf * f * (self.k1 + 1) / denom
        return out
