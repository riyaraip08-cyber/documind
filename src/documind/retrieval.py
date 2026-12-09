"""Hybrid retrieval: dense vectors + BM25, fused with Reciprocal Rank Fusion."""

from __future__ import annotations

from dataclasses import dataclass

from .bm25 import BM25
from .embeddings import Embedder
from .ingest import Chunk
from .store.base import VectorStore


@dataclass
class Hit:
    chunk: Chunk
    score: float  # fused score used for ranking
    dense: float = 0.0  # cosine similarity (0 if not in dense top-k)
    sparse: float = 0.0  # raw BM25 score (0 if not in sparse top-k)


def reciprocal_rank_fusion(rankings: list[list[str]], k: int = 60) -> dict[str, float]:
    """score(d) = sum over rankers of 1 / (k + rank). Rank-based, so no score normalisation."""
    fused: dict[str, float] = {}
    for ranking in rankings:
        for rank, cid in enumerate(ranking, start=1):
            fused[cid] = fused.get(cid, 0.0) + 1.0 / (k + rank)
    return fused


class HybridRetriever:
    def __init__(self, store: VectorStore, embedder: Embedder, pool: int = 30, rrf_k: int = 60):
        self.store, self.embedder, self.pool, self.rrf_k = store, embedder, pool, rrf_k
        # (chunks, bm25) swapped as one tuple so a concurrent search never sees a mismatched pair
        self._index: tuple[list[Chunk], BM25 | None] = ([], None)

    def rebuild(self) -> None:
        """Call after the store changes. BM25 is rebuilt from the stored chunk text."""
        chunks = self.store.all_chunks()
        self._index = (chunks, BM25().fit([c.text for c in chunks]))

    def _sparse(self, query: str, k: int) -> list[tuple[Chunk, float]]:
        chunks, bm25 = self._index
        if not bm25 or not chunks:
            return []
        sc = bm25.scores(query)
        order = sorted(range(len(sc)), key=lambda i: -sc[i])[:k]
        return [(chunks[i], sc[i]) for i in order if sc[i] > 0]

    def _dense(self, query: str, k: int) -> list[tuple[Chunk, float]]:
        return self.store.search(self.embedder.embed_query(query), k)

    def search(self, query: str, k: int = 5, mode: str = "hybrid", doc_id: str | None = None) -> list[Hit]:
        pool = self.pool * 3 if doc_id else self.pool
        dense = self._dense(query, pool) if mode in {"hybrid", "dense"} else []
        sparse = self._sparse(query, pool) if mode in {"hybrid", "sparse"} else []
        if doc_id:
            dense = [(c, s) for c, s in dense if c.doc_id == doc_id]
            sparse = [(c, s) for c, s in sparse if c.doc_id == doc_id]

        by_id: dict[str, Hit] = {}
        for c, s in dense:
            by_id.setdefault(c.id, Hit(c, 0.0)).dense = s
        for c, s in sparse:
            by_id.setdefault(c.id, Hit(c, 0.0)).sparse = s

        fused = reciprocal_rank_fusion(
            [[c.id for c, _ in dense], [c.id for c, _ in sparse]], k=self.rrf_k
        )
        for cid, h in by_id.items():
            h.score = fused.get(cid, 0.0)
        return sorted(by_id.values(), key=lambda h: -h.score)[:k]
