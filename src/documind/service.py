"""Facade that wires ingestion, retrieval, RAG and the agent together."""

from __future__ import annotations

import json
import os
from dataclasses import asdict
from pathlib import Path

from .agent import Agent, AgentResult
from .embeddings import Embedder, make_embedder
from .ingest import Document, chunk_document, load_path
from .llm import LLM
from .rag import Answer, ExtractiveGenerator, Generator, LLMGenerator, RAGPipeline
from .retrieval import HybridRetriever
from .store.base import VectorStore
from .store.memory import MemoryStore
from .tools import build_tools


class DocuMind:
    def __init__(
        self,
        embedder: Embedder | None = None,
        store: VectorStore | None = None,
        llm: LLM | None = None,
        data_dir: str | Path | None = None,
    ):
        self.embedder = embedder or make_embedder("hashing")
        self.data_dir = Path(data_dir) if data_dir else None
        self.docs: dict[str, Document] = {}
        if store is not None:
            self.store = store
        elif self.data_dir and (self.data_dir / "chunks.json").exists():
            self.store = MemoryStore.load(self.data_dir, self.embedder.dim)
        else:
            self.store = MemoryStore(self.embedder.dim)
        if self.data_dir and (self.data_dir / "docs.json").exists():
            self.docs = {
                d["id"]: Document(**d) for d in json.loads((self.data_dir / "docs.json").read_text("utf-8"))
            }
        self.llm = llm
        self.retriever = HybridRetriever(self.store, self.embedder)
        self.retriever.rebuild()
        generator: Generator = LLMGenerator(llm) if llm else ExtractiveGenerator()
        self.rag = RAGPipeline(self.retriever, generator)

    @classmethod
    def from_env(cls) -> "DocuMind":
        embedder = make_embedder(os.environ.get("DOCUMIND_EMBEDDER", "hashing"))
        llm: LLM | None = None
        if os.environ.get("ANTHROPIC_API_KEY"):
            from .llm import AnthropicLLM

            llm = AnthropicLLM()
        store: VectorStore | None = None
        if dsn := os.environ.get("DOCUMIND_PG_DSN"):
            from .store.pgvector import PgVectorStore

            store = PgVectorStore(dsn, embedder.dim)
        svc = cls(embedder=embedder, store=store, llm=llm, data_dir=os.environ.get("DOCUMIND_DATA", "./.documind"))
        if os.environ.get("DOCUMIND_PRELOAD_SAMPLES") == "1":  # for the public demo
            for p in sorted(Path(os.environ.get("DOCUMIND_SAMPLES", "data/sample_docs")).glob("*.txt")):
                svc.ingest_path(p)
        return svc

    def fork(self) -> "DocuMind":
        """A private, non-persistent copy that shares the embedder and LLM. Used for per-visitor
        workspaces in the public demo: cheap (no re-embedding) and fully isolated."""
        if not isinstance(self.store, MemoryStore):
            raise RuntimeError("fork() needs the in-memory store")
        child = DocuMind(embedder=self.embedder, store=self.store.copy(), llm=self.llm, data_dir=None)
        child.docs = dict(self.docs)
        child.retriever.rebuild()
        return child

    # ---- ingestion -------------------------------------------------------------------------
    def ingest_document(self, doc: Document) -> int:
        if doc.id in self.docs:
            self.store.delete_document(doc.id)  # idempotent re-ingest
        chunks = chunk_document(doc)
        self.store.add(chunks, self.embedder.embed_documents([c.text for c in chunks]))
        self.docs[doc.id] = doc
        self.retriever.rebuild()
        self._persist()
        return len(chunks)

    def ingest_path(self, path: str | Path) -> tuple[Document, int]:
        doc = load_path(path)
        return doc, self.ingest_document(doc)

    def delete_document(self, doc_id: str) -> bool:
        removed = self.store.delete_document(doc_id)
        existed = self.docs.pop(doc_id, None) is not None
        self.retriever.rebuild()
        self._persist()
        return bool(removed or existed)

    def _persist(self) -> None:
        if not self.data_dir:
            return
        self.data_dir.mkdir(parents=True, exist_ok=True)
        if isinstance(self.store, MemoryStore):  # pgvector persists itself
            self.store.save(self.data_dir)
        (self.data_dir / "docs.json").write_text(json.dumps([asdict(d) for d in self.docs.values()]), "utf-8")

    # ---- querying --------------------------------------------------------------------------
    def ask(self, question: str, k: int = 5, doc_id: str | None = None) -> Answer:
        return self.rag.answer(question, k=k, doc_id=doc_id)

    def run_agent(self, task: str, llm: LLM | None = None, max_steps: int = 6) -> AgentResult:
        llm = llm or self.llm
        if llm is None:
            raise RuntimeError("The agent needs an LLM: set ANTHROPIC_API_KEY or pass llm=...")
        return Agent(llm, build_tools(self), max_steps=max_steps).run(task)
