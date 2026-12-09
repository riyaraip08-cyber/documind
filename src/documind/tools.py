"""Tools the agent can call. Each takes/returns plain JSON-serialisable data."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, Callable

if TYPE_CHECKING:
    from .service import DocuMind

CATEGORIES: dict[str, list[str]] = {
    "rental_agreement": ["tenant", "landlord", "rent", "deposit", "lease", "tenancy"],
    "employment_contract": ["employee", "employer", "salary", "probation", "working hours", "annual leave"],
    "insurance": ["insurer", "policyholder", "premium", "deductible", "coverage", "claim"],
    "official_letter": ["authority", "tax office", "assessment", "appeal", "deadline", "reference number"],
}

_MONEY = r"(?:EUR|€)\s?([\d][\d.,]*)"

FIELD_PATTERNS: dict[str, list[str]] = {
    "monthly_rent": [r"(?:monthly\s+(?:base\s+)?rent|base rent)[^.\d€]{0,60}" + _MONEY],
    "deposit": [r"(?:security\s+deposit|deposit)[^.\d€]{0,60}" + _MONEY],
    "notice_period": [r"(?:notice period|period of notice|notice)[^.\d]{0,50}(\d+\s+(?:days|weeks|months))"],
    "start_date": [r"(?:start(?:s|ing)?(?: date)?|commenc\w+|effective)[^.\d]{0,40}(\d{1,2}\s+[A-Z][a-z]+\s+\d{4})"],
    "salary": [r"(?:gross\s+(?:annual\s+)?salary|annual salary|salary)[^.\d€]{0,60}" + _MONEY],
    "probation": [r"(?:probation(?:ary)?\s+period)[^.\d]{0,40}(\d+\s+(?:days|weeks|months))"],
    "annual_leave": [r"(\d+)\s+(?:working\s+)?days\s+of\s+(?:paid\s+)?(?:annual\s+)?(?:leave|holiday)"],
    "premium": [r"(?:annual\s+|monthly\s+)?premium[^.\d€]{0,60}" + _MONEY],
    "deductible": [r"(?:deductible|excess)[^.\d€]{0,60}" + _MONEY],
    "deadline": [r"(?:deadline|no later than|by)[^.\d]{0,30}(\d{1,2}\s+[A-Z][a-z]+\s+\d{4})"],
    "reference_number": [r"(?:reference(?: number)?|ref\.?|file no\.?)[:\s#]+([A-Z0-9][A-Z0-9/\-]{4,})"],
}


def build_tools(svc: "DocuMind") -> dict[str, tuple[str, Callable[..., object]]]:
    def list_documents() -> list[dict]:
        return [{"doc_id": d.id, "title": d.title, "pages": len(d.pages)} for d in svc.docs.values()]

    def classify_document(doc_id: str) -> dict:
        doc = svc.docs.get(doc_id)
        if not doc:
            return {"error": f"unknown doc_id {doc_id}"}
        low = doc.text.lower()
        scores = {cat: sum(low.count(w) for w in words) for cat, words in CATEGORIES.items()}
        best = max(scores, key=scores.get)
        total = sum(scores.values()) or 1
        return {"doc_id": doc_id, "category": best if scores[best] else "unknown", "confidence": round(scores[best] / total, 2), "scores": scores}

    def search_documents(query: str, doc_id: str | None = None, k: int = 4) -> list[dict]:
        hits = svc.retriever.search(query, k=int(k), doc_id=doc_id)
        return [
            {"doc_id": h.chunk.doc_id, "page": h.chunk.page, "section": h.chunk.section, "text": h.chunk.text[:400]}
            for h in hits
        ]

    def extract_fields(doc_id: str, fields: list[str]) -> dict:
        doc = svc.docs.get(doc_id)
        if not doc:
            return {"error": f"unknown doc_id {doc_id}"}
        out: dict[str, object] = {}
        for f in fields:
            pats = FIELD_PATTERNS.get(f)
            if not pats:
                out[f] = {"error": f"unsupported field; supported: {sorted(FIELD_PATTERNS)}"}
                continue
            found = None
            for page_no, page in enumerate(doc.pages, start=1):
                for p in pats:
                    m = re.search(p, page, flags=re.IGNORECASE if f not in {"start_date", "deadline"} else 0)
                    if m:
                        s = max(0, m.start() - 40)
                        found = {"value": m.group(1).rstrip(".,"), "page": page_no, "evidence": " ".join(page[s : m.end() + 40].split())}
                        break
                if found:
                    break
            out[f] = found  # None means "not found" - never guessed
        return {"doc_id": doc_id, "fields": out}

    return {
        "list_documents": ("list_documents() - list ingested documents", list_documents),
        "classify_document": ("classify_document(doc_id) - rule-based document type with confidence", classify_document),
        "search_documents": ("search_documents(query, doc_id?, k?) - hybrid search, returns passages with page numbers", search_documents),
        "extract_fields": (
            "extract_fields(doc_id, fields[]) - pull exact values with page evidence; fields: " + ", ".join(sorted(FIELD_PATTERNS)),
            extract_fields,
        ),
    }
