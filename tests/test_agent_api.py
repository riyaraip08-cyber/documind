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
    client = TestClient(create_app(DocuMind()))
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
    assert client.delete(f"/documents/{doc_id}").status_code == 200
    assert client.delete(f"/documents/{doc_id}").status_code == 404


def test_demo_mode_blocks_writes(monkeypatch):
    monkeypatch.setenv("DOCUMIND_DEMO", "1")
    client = TestClient(create_app(DocuMind()))
    assert client.get("/").status_code == 200 and "DocuMind" in client.get("/").text
    r = client.post("/documents", files={"file": ("a.txt", b"hello", "text/plain")})
    assert r.status_code == 403
    assert client.delete("/documents/x").status_code == 403


def test_get_document_returns_pages_for_the_viewer():
    s = DocuMind()
    doc, _ = s.ingest_path(next(SAMPLES.glob("tax*.txt")))
    client = TestClient(create_app(s))
    r = client.get(f"/documents/{doc.id}")
    assert r.status_code == 200 and r.json()["pages"][0].startswith("LETTER FROM THE REVENUE OFFICE")
    assert client.get("/documents/nope").status_code == 404
    ask = client.post("/ask", json={"question": "What is the deadline to submit documents?"}).json()
    assert "15 January 2026" in ask["citations"][0]["text"]  # full chunk text is exposed for highlighting
