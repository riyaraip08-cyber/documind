from pathlib import Path

import numpy as np
import pytest

from documind import DocuMind
from documind.bm25 import BM25
from documind.embeddings import HashingEmbedder
from documind.ingest import Document, chunk_document, load_path
from documind.retrieval import reciprocal_rank_fusion
from documind.store.memory import MemoryStore

SAMPLES = Path(__file__).parents[1] / "data" / "sample_docs"


@pytest.fixture(scope="module")
def svc():
    s = DocuMind()
    for p in sorted(SAMPLES.glob("*.txt")):
        s.ingest_path(p)
    return s


# ---- chunking ------------------------------------------------------------------------------
def test_chunks_keep_page_and_section():
    doc = Document(id="d", title="t", pages=["1. Rent\n\nThe rent is EUR 5. Pay monthly.", "2. Notice\n\nGive 3 months notice."])
    chunks = chunk_document(doc)
    assert [c.page for c in chunks] == [1, 2]
    assert chunks[0].section == "1. Rent" and chunks[1].section == "2. Notice"


def test_chunk_size_respected_and_no_empty_chunks():
    text = " ".join(f"Sentence number {i} is here." for i in range(200))
    chunks = chunk_document(Document(id="d", title="t", pages=[text]), max_chars=300)
    assert len(chunks) > 5
    assert all(c.text.strip() for c in chunks)
    assert max(len(c.text) for c in chunks) < 300 + 60  # one sentence of slack


def test_load_rejects_unknown_type(tmp_path):
    p = tmp_path / "x.docx"
    p.write_text("hi")
    with pytest.raises(ValueError):
        load_path(p)


# ---- BM25 / RRF / embeddings ---------------------------------------------------------------
def test_bm25_prefers_rare_matching_term():
    bm = BM25().fit(["the cat sat", "the dog barked loudly", "quantum entanglement of cats"])
    s = bm.scores("quantum")
    assert s.index(max(s)) == 2 and s[0] == 0.0


def test_rrf_rewards_agreement():
    fused = reciprocal_rank_fusion([["a", "b", "c"], ["c", "a", "d"]])
    assert fused["a"] > fused["b"] and fused["a"] > fused["d"]


def test_hashing_embedder_is_deterministic_and_normalised():
    e = HashingEmbedder()
    a, b = e.embed_query("monthly rent"), e.embed_query("monthly rent")
    assert np.allclose(a, b) and abs(np.linalg.norm(a) - 1) < 1e-5
    assert e.embed_query("monthly rent") @ e.embed_query("monthly rent payment") > e.embed_query("monthly rent") @ e.embed_query("annual leave days")


def test_memory_store_roundtrip(tmp_path, svc):
    svc.store.save(tmp_path)
    loaded = MemoryStore.load(tmp_path, svc.embedder.dim)
    assert loaded.count() == svc.store.count()
    q = svc.embedder.embed_query("security deposit")
    assert loaded.search(q, 1)[0][0].id == svc.store.search(q, 1)[0][0].id


# ---- RAG -----------------------------------------------------------------------------------
def test_answer_is_cited_and_correct(svc):
    a = svc.ask("What is the annual premium for the household policy?")
    assert not a.abstained and a.grounded and a.citations
    assert "214" in a.text
    assert a.citations[0]["doc_id"].startswith("insurance-letter")
    assert a.citations[0]["page"] == 1


def test_abstains_on_out_of_scope(svc):
    assert svc.ask("What is the capital of France?").abstained


def test_doc_filter_restricts_sources(svc):
    a = svc.ask("What is the notice period?", doc_id=next(d for d in svc.docs if d.startswith("employment")))
    assert a.citations and all(c["doc_id"].startswith("employment") for c in a.citations)


def test_invalid_citation_from_llm_is_stripped(svc):
    class Liar:
        def complete(self, system, messages):
            return "The deductible is EUR 150 [1] and also EUR 9999 [42]."

    s = DocuMind(llm=Liar(), embedder=svc.embedder)
    for p in SAMPLES.glob("insurance*.txt"):
        s.ingest_path(p)
    a = s.ask("What is the deductible?")
    assert "[42]" not in a.text and all(c["ref"] != 42 for c in a.citations) and a.grounded


def test_reingest_is_idempotent():
    s = DocuMind()
    p = next(SAMPLES.glob("rental*.txt"))
    s.ingest_path(p)
    n = s.store.count()
    s.ingest_path(p)
    assert s.store.count() == n and len(s.docs) == 1


def test_persistence(tmp_path):
    s = DocuMind(data_dir=tmp_path)
    s.ingest_path(next(SAMPLES.glob("tax*.txt")))
    s2 = DocuMind(data_dir=tmp_path)
    assert len(s2.docs) == 1 and s2.store.count() == s.store.count()
    assert "15 January 2026" in s2.ask("What is the deadline to submit documents?").text


# ---- stemming and PDF-style text ------------------------------------------------------------
def test_stemmer_unifies_simple_variants():
    from documind.text import tokenize

    assert tokenize("cats") == tokenize("cat")
    assert tokenize("payments") == tokenize("payment")
    assert tokenize("terminated") == tokenize("terminate") == tokenize("terminates")
    assert tokenize("business") == ["business"]  # -ss words are left alone
    assert tokenize("EUR 1,150") == ["eur", "1", "150"]


def test_normalize_page_rebuilds_paragraphs_from_wrapped_pdf_text():
    from documind.ingest import normalize_page

    raw = (
        "Freelance Design Contract\n1. Fees\nThe designer charges a fixed project fee of\n"
        "EUR 4,800. Payment is due within 14 days\nof each invoice.\n2. Ownership\nAll artwork transfers to\nthe client."
    )
    blocks = normalize_page(raw).split("\n\n")
    assert blocks[0] == "Freelance Design Contract" and blocks[1] == "1. Fees"
    assert blocks[2].startswith("The designer charges a fixed project fee of EUR 4,800.")  # wrapped lines rejoined
    assert "of each invoice." in blocks[2]
    assert blocks[3] == "2. Ownership" and blocks[4] == "All artwork transfers to the client."


def test_wrapped_fragments_are_not_headings():
    from documind.ingest import normalize_page

    out = normalize_page("The tenant must pay the rent on the first\nworking day of each month and keep\nthe flat clean.")
    assert "\n" not in out
