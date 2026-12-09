"""Loading documents and structure-aware chunking.

Chunking keeps page numbers and the nearest heading so every retrieved chunk can be
cited as (document, page, section) rather than an anonymous blob of text.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from pathlib import Path

from .text import split_sentences


@dataclass
class Document:
    id: str
    title: str
    pages: list[str]
    source: str = ""

    @property
    def text(self) -> str:
        return "\n\n".join(self.pages)


@dataclass
class Chunk:
    id: str
    doc_id: str
    text: str
    page: int | None
    section: str | None
    index: int
    metadata: dict = field(default_factory=dict)

    def citation(self) -> str:
        bits = [self.doc_id]
        if self.page is not None:
            bits.append(f"p.{self.page}")
        if self.section:
            bits.append(self.section)
        return ", ".join(bits)


def _doc_id(path_or_name: str, text: str) -> str:
    stem = re.sub(r"[^a-zA-Z0-9]+", "-", Path(path_or_name).stem).strip("-").lower() or "doc"
    digest = hashlib.sha1(text.encode("utf-8")).hexdigest()[:6]
    return f"{stem}-{digest}"


def load_path(path: str | Path) -> Document:
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        from pypdf import PdfReader

        reader = PdfReader(str(path))
        pages = [(p.extract_text() or "").strip() for p in reader.pages]
    elif suffix in {".txt", ".md"}:
        # Form feed characters mark page breaks in plain-text exports.
        pages = [p.strip() for p in path.read_text(encoding="utf-8").split("\f")]
    else:
        raise ValueError(f"unsupported file type: {suffix}")
    pages = [normalize_page(p) for p in pages]
    pages = [p for p in pages if p]
    if not pages:
        raise ValueError(f"no extractable text in {path.name} (scanned PDF? OCR is not built in)")
    title = pages[0].splitlines()[0].strip()[:120]
    return Document(id=_doc_id(path.name, "\n".join(pages)), title=title, pages=pages, source=str(path))


_HEADING = re.compile(
    r"^(?:(?:article|section|clause|§)\s*\d+[.:)]?\s+.+|\d+(?:\.\d+)*[.)]\s+[A-Z].{2,80}|[A-Z][A-Z0-9 ,&/\-]{4,80})$",
    re.IGNORECASE,
)


def _is_heading(line: str) -> bool:
    line = line.strip()
    if not line or len(line) > 90 or line.endswith((".", ",", ";", ":")):
        return False
    return bool(_HEADING.match(line))


_NUMBERED = re.compile(r"^(?:(?:article|section|clause|§)\s*\d+[.:)]?|\d+(?:\.\d+)*[.)])\s+\S", re.IGNORECASE)


def _heading_line(line: str, prev: str | None) -> bool:
    """Stricter than _is_heading, for raw extracted text where hard-wrapped lines are everywhere:
    a wrapped fragment must never be mistaken for a heading."""
    if len(line) > 80 or line.endswith((".", ",", ";", ":")):
        return False
    if _NUMBERED.match(line):
        return True
    letters = [c for c in line if c.isalpha()]
    if len(letters) >= 4 and all(c.isupper() for c in letters):
        return True
    starts_block = prev is None or prev.endswith((".", "!", "?"))
    return starts_block and line[:1].isupper() and len(line.split()) <= 6


def normalize_page(text: str) -> str:
    """Recover paragraphs from extracted text: join hard-wrapped lines, keep blank-line
    paragraph breaks, and put detected headings on their own line."""
    blocks: list[str] = []
    para: list[str] = []

    def flush() -> None:
        if para:
            blocks.append(" ".join(para))
            para.clear()

    prev: str | None = None
    for raw in text.splitlines():
        line = " ".join(raw.split())
        if not line:
            flush()
            prev = None
            continue
        if _heading_line(line, para[-1] if para else prev):
            flush()
            blocks.append(line)
            prev = line
            continue
        para.append(line)
        prev = line
    flush()
    return "\n\n".join(blocks)


def chunk_document(doc: Document, max_chars: int = 800, overlap_sentences: int = 1) -> list[Chunk]:
    """Greedy paragraph packing with sentence overlap.

    - never crosses a page boundary (keeps citations exact)
    - resets the packing buffer at headings so clauses are not blended together
    - an over-long paragraph is split on sentence boundaries
    """
    chunks: list[Chunk] = []
    section: str | None = None

    for page_no, page in enumerate(doc.pages, start=1):
        buf: list[str] = []
        buf_len = 0
        buf_section = section

        def flush() -> None:
            nonlocal buf, buf_len, buf_section
            if not buf:
                return
            text = " ".join(buf).strip()
            if text:
                idx = len(chunks)
                chunks.append(
                    Chunk(
                        id=f"{doc.id}::{idx}",
                        doc_id=doc.id,
                        text=text,
                        page=page_no,
                        section=buf_section,
                        index=idx,
                        metadata={"title": doc.title},
                    )
                )
            tail = buf[-overlap_sentences:] if overlap_sentences else []
            buf = list(tail)
            buf_len = sum(len(s) + 1 for s in buf)
            buf_section = section

        for para in re.split(r"\n\s*\n", page):
            lines = [l for l in para.splitlines() if l.strip()]
            if not lines:
                continue
            if len(lines) == 1 and _is_heading(lines[0]):
                flush()
                buf, buf_len = [], 0
                section = lines[0].strip()
                buf_section = section
                continue
            for sent in split_sentences(para):
                if buf_len + len(sent) > max_chars and buf:
                    flush()
                buf.append(sent)
                buf_len += len(sent) + 1
        flush()
        buf, buf_len = [], 0
    return chunks
