"""Exact (brute-force) cosine search over a numpy matrix, with on-disk persistence."""

from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path

import numpy as np

from ..ingest import Chunk


class MemoryStore:
    def __init__(self, dim: int):
        self.dim = dim
        self._chunks: list[Chunk] = []
        self._mat = np.zeros((0, dim), dtype=np.float32)

    def add(self, chunks: list[Chunk], vectors: np.ndarray) -> None:
        if len(chunks) != len(vectors):
            raise ValueError("chunks and vectors differ in length")
        if len(chunks) == 0:
            return
        self._chunks.extend(chunks)
        self._mat = np.vstack([self._mat, vectors.astype(np.float32)])

    def search(self, vector: np.ndarray, k: int) -> list[tuple[Chunk, float]]:
        if not self._chunks:
            return []
        sims = self._mat @ vector.astype(np.float32)
        k = min(k, len(sims))
        top = np.argpartition(-sims, k - 1)[:k]
        top = top[np.argsort(-sims[top])]
        return [(self._chunks[i], float(sims[i])) for i in top]

    def copy(self) -> "MemoryStore":
        """Independent store with the same contents (chunks are never mutated, so they are shared)."""
        twin = MemoryStore(self.dim)
        twin._chunks = list(self._chunks)
        twin._mat = self._mat.copy()
        return twin

    def all_chunks(self) -> list[Chunk]:
        return list(self._chunks)

    def delete_document(self, doc_id: str) -> int:
        keep = [i for i, c in enumerate(self._chunks) if c.doc_id != doc_id]
        removed = len(self._chunks) - len(keep)
        self._chunks = [self._chunks[i] for i in keep]
        self._mat = self._mat[keep] if keep else np.zeros((0, self.dim), dtype=np.float32)
        return removed

    def count(self) -> int:
        return len(self._chunks)

    def save(self, directory: str | Path) -> None:
        d = Path(directory)
        d.mkdir(parents=True, exist_ok=True)
        np.save(d / "vectors.npy", self._mat)
        (d / "chunks.json").write_text(json.dumps([asdict(c) for c in self._chunks]), encoding="utf-8")

    @classmethod
    def load(cls, directory: str | Path, dim: int) -> "MemoryStore":
        d = Path(directory)
        store = cls(dim)
        if (d / "chunks.json").exists():
            store._chunks = [Chunk(**c) for c in json.loads((d / "chunks.json").read_text(encoding="utf-8"))]
            store._mat = np.load(d / "vectors.npy")
        return store
