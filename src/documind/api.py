"""FastAPI service. Run: uvicorn documind.api:app --reload

Two modes:
- local (default): one shared workspace, uploads up to 20 MB.
- demo (DOCUMIND_DEMO=1): every visitor gets a private, in-memory copy of the sample documents
  (identified by an X-Session header) and can add a few small files of their own. Sessions expire
  after an hour and are capped in number, so nothing is persisted and nobody sees anyone else's files.
"""

from __future__ import annotations

import os
import re
import tempfile
import threading
import time
from collections import OrderedDict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from fastapi import Depends, FastAPI, File, Header, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

from .demo_page import PAGE
from .ingest import load_path
from .service import DocuMind

MAX_UPLOAD_BYTES = 20 * 1024 * 1024
DEMO_MAX_UPLOAD_BYTES = 5 * 1024 * 1024
DEMO_MAX_UPLOADS = 3
DEMO_MAX_PAGES = 40
DEMO_MAX_CHARS = 300_000
SESSION_RE = re.compile(r"^[A-Za-z0-9-]{16,64}$")


class AskRequest(BaseModel):
    question: str = Field(min_length=3, max_length=1000)
    k: int = Field(5, ge=1, le=20)
    doc_id: str | None = None


class AgentRequest(BaseModel):
    task: str = Field(min_length=3, max_length=2000)
    max_steps: int = Field(6, ge=1, le=12)


@dataclass
class Session:
    svc: DocuMind
    lock: threading.RLock = field(default_factory=threading.RLock)
    seen: float = 0.0


class SessionManager:
    """Bounded, expiring map of visitor id -> private workspace."""

    def __init__(self, factory: Callable[[], DocuMind], max_sessions: int = 50, ttl: float = 3600.0):
        self._factory, self._max, self._ttl = factory, max_sessions, ttl
        self._items: OrderedDict[str, Session] = OrderedDict()
        self._lock = threading.Lock()

    def get(self, sid: str) -> Session:
        now = time.monotonic()
        with self._lock:
            for k in [k for k, v in self._items.items() if now - v.seen > self._ttl]:
                del self._items[k]
            s = self._items.get(sid)
            if s is None:
                while len(self._items) >= self._max:
                    self._items.popitem(last=False)  # evict the least recently used
                s = self._items[sid] = Session(self._factory())
            s.seen = now
            self._items.move_to_end(sid)
            return s

    def __len__(self) -> int:
        return len(self._items)


def create_app(svc: DocuMind | None = None, demo: bool | None = None) -> FastAPI:
    app = FastAPI(title="DocuMind", version="0.1.0")
    demo = (os.environ.get("DOCUMIND_DEMO") == "1") if demo is None else demo
    state: dict = {"svc": svc, "manager": None, "single": None}

    def base() -> DocuMind:
        if state["svc"] is None:
            state["svc"] = DocuMind.from_env()
        return state["svc"]

    def get_session(x_session: str | None = Header(default=None)) -> Session:
        if demo:
            if not x_session or not SESSION_RE.match(x_session):
                raise HTTPException(400, "missing or invalid X-Session header")
            if state["manager"] is None:
                state["manager"] = SessionManager(base().fork)
            return state["manager"].get(x_session)
        if state["single"] is None:
            state["single"] = Session(base())
        return state["single"]

    @app.get("/", response_class=HTMLResponse, include_in_schema=False)
    def home():
        return PAGE

    @app.get("/health")
    def health():
        b = base()
        out = {"status": "ok", "mode": "demo" if demo else "local", "embedder": b.embedder.name,
               "llm": type(b.llm).__name__ if b.llm else None}
        if demo:
            m = state["manager"]
            out.update(sample_documents=len(b.docs), active_sessions=len(m) if m else 0)
        else:
            out.update(documents=len(b.docs), chunks=b.store.count())
        return out

    @app.get("/documents")
    def documents(sess: Session = Depends(get_session)):
        with sess.lock:
            return [{"doc_id": d.id, "title": d.title, "pages": len(d.pages), "sample": d.source != "upload"}
                    for d in sess.svc.docs.values()]

    @app.get("/documents/{doc_id}")
    def get_document(doc_id: str, sess: Session = Depends(get_session)):
        d = sess.svc.docs.get(doc_id)
        if not d:
            raise HTTPException(404, "unknown doc_id")
        return {"doc_id": d.id, "title": d.title, "pages": d.pages, "sample": d.source != "upload"}

    @app.post("/documents")
    async def upload(file: UploadFile = File(...), sess: Session = Depends(get_session)):
        name = Path(file.filename or "").name
        if Path(name).suffix.lower() not in {".pdf", ".txt", ".md"}:
            raise HTTPException(415, "Only PDF, TXT and Markdown files are supported.")
        limit = DEMO_MAX_UPLOAD_BYTES if demo else MAX_UPLOAD_BYTES
        data = await file.read(limit + 1)
        if len(data) > limit:
            raise HTTPException(413, f"That file is over {limit // (1024 * 1024)} MB.")
        if demo and sum(d.source == "upload" for d in sess.svc.docs.values()) >= DEMO_MAX_UPLOADS:
            raise HTTPException(429, f"The demo allows {DEMO_MAX_UPLOADS} uploads at a time. Remove one first.")

        def work():
            with tempfile.TemporaryDirectory() as tmp:
                p = Path(tmp) / name
                p.write_bytes(data)
                try:
                    doc = load_path(p)
                except ValueError:
                    raise
                except Exception as e:  # corrupt or encrypted PDF, odd encodings...
                    raise ValueError("That file could not be read. Is it a valid, unencrypted PDF?") from e
            if demo and (len(doc.pages) > DEMO_MAX_PAGES or len(doc.text) > DEMO_MAX_CHARS):
                raise ValueError(f"The demo accepts documents up to {DEMO_MAX_PAGES} pages.")
            doc.source = "upload"
            with sess.lock:
                return doc, sess.svc.ingest_document(doc)

        try:
            doc, n = await run_in_threadpool(work)
        except ValueError as e:
            raise HTTPException(422, str(e)) from e
        return {"doc_id": doc.id, "title": doc.title, "pages": len(doc.pages), "chunks": n, "sample": False}

    @app.delete("/documents/{doc_id}")
    def delete(doc_id: str, sess: Session = Depends(get_session)):
        with sess.lock:
            if not sess.svc.delete_document(doc_id):
                raise HTTPException(404, "unknown doc_id")
        return {"deleted": doc_id}

    @app.post("/ask")
    def ask(req: AskRequest, sess: Session = Depends(get_session)):
        if req.doc_id and req.doc_id not in sess.svc.docs:
            raise HTTPException(404, "That document is no longer here. Demo files expire after about an hour.")
        with sess.lock:
            return sess.svc.ask(req.question, k=req.k, doc_id=req.doc_id).to_dict()

    @app.post("/agent")
    def agent(req: AgentRequest, sess: Session = Depends(get_session)):
        try:
            with sess.lock:
                return sess.svc.run_agent(req.task, max_steps=req.max_steps).to_dict()
        except RuntimeError as e:
            raise HTTPException(503, str(e)) from e

    return app


app = create_app()
