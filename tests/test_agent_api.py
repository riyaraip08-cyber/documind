import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from documind import DocuMind
from documind.agent import parse_action
from documind.api import create_app

SAMPLES = Path(__file__).parents[1] / "data" / "sample_docs"


class Scripted:
    """Deterministic fake LLM that replays a list of replies."""

    def __init__(self, replies):
        self.replies, self.calls = list(replies), []

    def complete(self, system, messages):
        self.calls.append(messages[-1]["content"])
        return self.replies.pop(0)


@pytest.fixture()
def svc():
    s = DocuMind()
    for p in sorted(SAMPLES.glob("*.txt")):
        s.ingest_path(p)
    return s


def _doc(svc, prefix):
    return next(d for d in svc.docs if d.startswith(prefix))


def test_parse_action_tolerates_prose_and_fences():
    assert parse_action('Sure!\n```json\n{"tool": "x", "args": {}}\n```')["tool"] == "x"
    assert parse_action("no json here") is None
    assert parse_action('{"unrelated": 1}') is None


def test_agent_extracts_and_answers(svc):
    rent = _doc(svc, "rental")
    llm = Scripted([
        json.dumps({"thought": "classify", "tool": "classify_document", "args": {"doc_id": rent}}),
        json.dumps({"thought": "extract", "tool": "extract_fields", "args": {"doc_id": rent, "fields": ["monthly_rent", "deposit", "notice_period", "salary"]}}),
        json.dumps({"final": f"Rent EUR 1,150 and deposit EUR 3,450 ({rent}, p.1)."}),
    ])
    res = svc.run_agent("Summarise the rental agreement", llm=llm)
    assert res.stopped == "final" and "1,150" in res.final
    obs = [t for t in res.trace if t["type"] == "observation"]
    assert obs[0]["result"]["category"] == "rental_agreement"
    fields = obs[1]["result"]["fields"]
    assert fields["monthly_rent"]["value"] == "1,150"
    assert fields["deposit"]["value"] == "3,450"
    assert fields["notice_period"]["value"] == "3 months"
    assert fields["salary"] is None  # not in a rental agreement: must be None, never guessed


def test_agent_recovers_from_bad_json_and_unknown_tool(svc):
    llm = Scripted(["I think we should look.", json.dumps({"tool": "delete_everything", "args": {}}), json.dumps({"final": "done"})])
    res = svc.run_agent("x task", llm=llm)
    assert res.final == "done"
    assert any(t["type"] == "bad_output" for t in res.trace)
    assert "unknown tool" in json.dumps([t for t in res.trace if t["type"] == "observation"])


def test_agent_stops_after_max_steps(svc):
    loop = json.dumps({"tool": "list_documents", "args": {}})
    res = svc.run_agent("loop forever", llm=Scripted([loop] * 10), max_steps=3)
    assert res.stopped == "max_steps" and res.final is None
    assert sum(t["type"] == "tool_call" for t in res.trace) == 3


def test_agent_gives_up_on_repeated_garbage(svc):
    assert svc.run_agent("x task", llm=Scripted(["nope", "still nope"])).stopped == "bad_output"


def test_tool_exceptions_become_observations(svc):
    llm = Scripted([json.dumps({"tool": "search_documents", "args": {"wrong_arg": 1}}), json.dumps({"final": "ok"})])
    res = svc.run_agent("x task", llm=llm)
    assert res.final == "ok"
    assert "TypeError" in json.dumps(res.trace)


def test_agent_needs_llm(svc):
    with pytest.raises(RuntimeError):
        svc.run_agent("anything")


# ---- API -----------------------------------------------------------------------------------
def test_api_end_to_end():
    client = TestClient(create_app(DocuMind(), demo=False))
    assert client.get("/health").json()["documents"] == 0
    p = next(SAMPLES.glob("insurance*.txt"))
    r = client.post("/documents", files={"file": (p.name, p.read_bytes(), "text/plain")})
    assert r.status_code == 200 and r.json()["chunks"] > 0
    doc_id = r.json()["doc_id"]

    a = client.post("/ask", json={"question": "What is the deductible?"}).json()
    assert "150" in a["answer"] and a["citations"][0]["doc_id"] == doc_id
    assert client.post("/ask", json={"question": "hi"}).status_code == 422  # too short
    assert client.post("/agent", json={"task": "summarise"}).status_code == 503  # no LLM configured
    bad = client.post("/documents", files={"file": ("x.exe", b"MZ", "application/octet-stream")})
    assert bad.status_code == 415
    empty = client.post("/documents", files={"file": ("empty.txt", b"   ", "text/plain")})
    assert empty.status_code == 422
    assert client.delete(f"/documents/{doc_id}").status_code == 200
    assert client.delete(f"/documents/{doc_id}").status_code == 404



def test_get_document_returns_pages_for_the_viewer():
    s = DocuMind()
    doc, _ = s.ingest_path(next(SAMPLES.glob("tax*.txt")))
    client = TestClient(create_app(s, demo=False))
    r = client.get(f"/documents/{doc.id}")
    assert r.status_code == 200 and r.json()["pages"][0].startswith("LETTER FROM THE REVENUE OFFICE")
    assert client.get("/documents/nope").status_code == 404
    ask = client.post("/ask", json={"question": "What is the deadline to submit documents?"}).json()
    assert "15 January 2026" in ask["citations"][0]["text"]  # full chunk text is exposed for highlighting


# ---- demo mode: per-visitor sessions ----------------------------------------------------------
def _demo_client():
    base = DocuMind()
    for p in sorted(SAMPLES.glob("*.txt")):
        base.ingest_path(p)
    return TestClient(create_app(base, demo=True))


A = {"X-Session": "visitor-a-0000000000000001"}
B = {"X-Session": "visitor-b-0000000000000002"}


def test_demo_requires_a_session_header():
    c = _demo_client()
    assert c.get("/documents").status_code == 400
    assert c.get("/documents", headers={"X-Session": "x"}).status_code == 400
    assert c.get("/health").status_code == 200  # health needs no session
    assert "DocuMind" in c.get("/").text


def test_demo_uploads_are_private_to_each_visitor():
    c = _demo_client()
    note = b"SERVICE AGREEMENT\n\n1. Fees\n\nThe monthly retainer is EUR 777 and is invoiced on the first day of each month."
    up = c.post("/documents", files={"file": ("service-agreement.txt", note, "text/plain")}, headers=A)
    assert up.status_code == 200 and up.json()["sample"] is False
    doc_id = up.json()["doc_id"]

    mine = c.get("/documents", headers=A).json()
    theirs = c.get("/documents", headers=B).json()
    assert len(mine) == 6 and len(theirs) == 5
    assert doc_id in [d["doc_id"] for d in mine] and doc_id not in [d["doc_id"] for d in theirs]
    assert c.get(f"/documents/{doc_id}", headers=B).status_code == 404

    a = c.post("/ask", json={"question": "What is the monthly retainer?", "doc_id": doc_id}, headers=A).json()
    assert "777" in a["answer"] and a["citations"][0]["doc_id"] == doc_id
    # B cannot scope a question to A's document
    assert c.post("/ask", json={"question": "What is the monthly retainer?", "doc_id": doc_id}, headers=B).status_code == 404
    # and A's file never leaks into B's unscoped answers
    b = c.post("/ask", json={"question": "What is the monthly retainer?"}, headers=B).json()
    assert "777" not in b["answer"]


def test_demo_limits():
    c = _demo_client()
    ok = lambda i: c.post("/documents", files={"file": (f"doc{i}.txt", f"Doc {i}\n\nSome text number {i} here.".encode(), "text/plain")}, headers=A)
    assert [ok(i).status_code for i in range(3)] == [200, 200, 200]
    assert ok(3).status_code == 429  # only 3 uploads at a time
    big = c.post("/documents", files={"file": ("big.txt", b"x" * (5 * 1024 * 1024 + 1), "text/plain")}, headers=B)
    assert big.status_code == 413
    assert c.post("/documents", files={"file": ("a.exe", b"MZ", "application/octet-stream")}, headers=B).status_code == 415
    # removing one frees a slot
    first = [d for d in c.get("/documents", headers=A).json() if not d["sample"]][0]["doc_id"]
    assert c.delete(f"/documents/{first}", headers=A).status_code == 200
    assert ok(9).status_code == 200


def test_demo_corrupt_pdf_is_a_clean_error():
    r = _demo_client().post("/documents", files={"file": ("bad.pdf", b"%PDF-1.4 not really", "application/pdf")}, headers=A)
    assert r.status_code == 422
    assert "could not be read" in r.json()["detail"] or "no extractable text" in r.json()["detail"]


def test_session_manager_expires_and_evicts():
    from documind.api import SessionManager

    made = []
    m = SessionManager(lambda: made.append(1) or DocuMind(), max_sessions=2, ttl=0.05)
    m.get("a"); m.get("b"); m.get("c")
    assert len(m) == 2  # oldest evicted
    import time as _t

    _t.sleep(0.08)
    m.get("d")
    assert len(m) == 1  # the others expired
