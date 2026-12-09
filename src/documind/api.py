"""FastAPI service. Run: uvicorn documind.api:app --reload"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

from .demo_page import PAGE
from .service import DocuMind

MAX_UPLOAD_BYTES = 20 * 1024 * 1024


class AskRequest(BaseModel):
    question: str = Field(min_length=3, max_length=1000)
    k: int = Field(5, ge=1, le=20)
    doc_id: str | None = None


class AgentRequest(BaseModel):
    task: str = Field(min_length=3, max_length=2000)
    max_steps: int = Field(6, ge=1, le=12)


def create_app(svc: DocuMind | None = None) -> FastAPI:
    app = FastAPI(title="DocuMind", version="0.1.0")
    state = {"svc": svc}

    def service() -> DocuMind:
        if state["svc"] is None:
            state["svc"] = DocuMind.from_env()
        return state["svc"]

    demo = os.environ.get("DOCUMIND_DEMO") == "1"  # read-only public demo: no uploads or deletes

    @app.get("/", response_class=HTMLResponse, include_in_schema=False)
    def home():
        return PAGE

    @app.get("/health")
    def health():
        s = service()
        return {"status": "ok", "documents": len(s.docs), "chunks": s.store.count(), "embedder": s.embedder.name,
                "llm": type(s.llm).__name__ if s.llm else None}

    @app.get("/documents")
    def documents():
        return [{"doc_id": d.id, "title": d.title, "pages": len(d.pages)} for d in service().docs.values()]

    @app.get("/documents/{doc_id}")
    def get_document(doc_id: str):
        d = service().docs.get(doc_id)
        if not d:
            raise HTTPException(404, "unknown doc_id")
        return {"doc_id": d.id, "title": d.title, "pages": d.pages}

    @app.post("/documents")
    async def upload(file: UploadFile = File(...)):
        if demo:
            raise HTTPException(403, "uploads are disabled on the public demo; run it locally to use your own files")
        suffix = Path(file.filename or "").suffix.lower()
        if suffix not in {".pdf", ".txt", ".md"}:
            raise HTTPException(415, "only .pdf, .txt and .md are supported")
        data = await file.read()
        if len(data) > MAX_UPLOAD_BYTES:
            raise HTTPException(413, "file too large")
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / Path(file.filename).name
            p.write_bytes(data)
            try:
                doc, n = service().ingest_path(p)
            except ValueError as e:
                raise HTTPException(422, str(e)) from e
        return {"doc_id": doc.id, "title": doc.title, "pages": len(doc.pages), "chunks": n}

    @app.delete("/documents/{doc_id}")
    def delete(doc_id: str):
        if demo:
            raise HTTPException(403, "deletes are disabled on the public demo")
        if not service().delete_document(doc_id):
            raise HTTPException(404, "unknown doc_id")
        return {"deleted": doc_id}

    @app.post("/ask")
    def ask(req: AskRequest):
        return service().ask(req.question, k=req.k, doc_id=req.doc_id).to_dict()

    @app.post("/agent")
    def agent(req: AgentRequest):
        try:
            return service().run_agent(req.task, max_steps=req.max_steps).to_dict()
        except RuntimeError as e:
            raise HTTPException(503, str(e)) from e

    return app


app = create_app()
