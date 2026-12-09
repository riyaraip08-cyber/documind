"""Postgres + pgvector store (cosine distance, HNSW index).

Needs `pip install documind[pgvector]` and a Postgres with the `vector` extension, e.g. the
docker-compose.yml in this repo. NOTE: this adapter has not been exercised against a live
database in the author's CI yet; run `pytest -m pg` with DOCUMIND_PG_DSN set to check it.
"""

from __future__ import annotations

import json

import numpy as np

from ..ingest import Chunk


class PgVectorStore:
    def __init__(self, dsn: str, dim: int, table: str = "chunks"):
        import psycopg
        from pgvector.psycopg import register_vector

        self.dim, self.table = dim, table
        self._conn = psycopg.connect(dsn, autocommit=True)
        self._conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
        register_vector(self._conn)
        self._conn.execute(
            f"""CREATE TABLE IF NOT EXISTS {table} (
                id TEXT PRIMARY KEY, doc_id TEXT NOT NULL, text TEXT NOT NULL,
                page INT, section TEXT, idx INT NOT NULL, metadata JSONB NOT NULL DEFAULT '{{}}',
                embedding vector({dim}) NOT NULL)"""
        )
        self._conn.execute(
            f"CREATE INDEX IF NOT EXISTS {table}_emb_idx ON {table} USING hnsw (embedding vector_cosine_ops)"
        )
        self._conn.execute(f"CREATE INDEX IF NOT EXISTS {table}_doc_idx ON {table} (doc_id)")

    @staticmethod
    def _row_to_chunk(r) -> Chunk:
        return Chunk(id=r[0], doc_id=r[1], text=r[2], page=r[3], section=r[4], index=r[5], metadata=r[6] or {})

    def add(self, chunks: list[Chunk], vectors: np.ndarray) -> None:
        with self._conn.cursor() as cur:
            cur.executemany(
                f"""INSERT INTO {self.table} (id, doc_id, text, page, section, idx, metadata, embedding)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT (id) DO NOTHING""",
                [
                    (c.id, c.doc_id, c.text, c.page, c.section, c.index, json.dumps(c.metadata), v)
                    for c, v in zip(chunks, vectors.astype(np.float32))
                ],
            )

    def search(self, vector: np.ndarray, k: int) -> list[tuple[Chunk, float]]:
        rows = self._conn.execute(
            f"""SELECT id, doc_id, text, page, section, idx, metadata, 1 - (embedding <=> %s) AS sim
                FROM {self.table} ORDER BY embedding <=> %s LIMIT %s""",
            (vector.astype(np.float32), vector.astype(np.float32), k),
        ).fetchall()
        return [(self._row_to_chunk(r), float(r[7])) for r in rows]

    def all_chunks(self) -> list[Chunk]:
        rows = self._conn.execute(
            f"SELECT id, doc_id, text, page, section, idx, metadata FROM {self.table} ORDER BY doc_id, idx"
        ).fetchall()
        return [self._row_to_chunk(r) for r in rows]

    def delete_document(self, doc_id: str) -> int:
        cur = self._conn.execute(f"DELETE FROM {self.table} WHERE doc_id = %s", (doc_id,))
        return cur.rowcount

    def count(self) -> int:
        return int(self._conn.execute(f"SELECT count(*) FROM {self.table}").fetchone()[0])
