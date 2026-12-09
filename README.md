# DocuMind

A RAG and agent toolkit for messy admin documents (rental agreements, employment contracts, insurance letters, tax-office letters), written from scratch in Python. No LangChain or LlamaIndex: every stage is a small, readable module you can step through.

Ask a question, get an answer with **document, page and section citations**, or a refusal when the documents don't contain the answer. Give the agent a task and it calls tools (classify, search, extract fields) in a bounded loop.

```
PDF/TXT ─► load ─► structure-aware chunking ─► embed ─► vector store (memory | pgvector)
                         │ keeps page + heading                          │
                         ▼                                               ▼
question ─► HybridRetriever: dense cosine  +  BM25 (from scratch)  ─► Reciprocal Rank Fusion
                                                                          │
              abstention guard ◄─ top-k chunks ───────────────────────────┘
                    │
        generator (LLM or extractive) ─► citation verifier ─► Answer{text, citations, grounded}
```

## What is built here, and why

| Piece | Choice |
|---|---|
| Chunking | Greedy sentence packing that never crosses a page, resets at headings, carries one sentence of overlap. Each chunk knows its page and section, so citations are exact. |
| Sparse retrieval | Okapi BM25 implemented in ~40 lines. |
| Dense retrieval | Pluggable embedder interface. Offline `HashingEmbedder` by default (zero downloads, used in tests and CI), `SentenceTransformerEmbedder` for real semantics. |
| Fusion | Reciprocal Rank Fusion, so BM25 and cosine scores never need to be normalised against each other. |
| Stores | Exact numpy search with disk persistence, or Postgres + pgvector (HNSW, cosine). |
| Answering | LLM prompted with numbered sources and told to refuse. Every `[n]` it cites is checked against the sources actually provided, and invented references are stripped. |
| Abstention | A lexical and similarity guard refuses before the LLM is called if nothing retrieved looks relevant. |
| Agent | ~100-line loop with a JSON action protocol, max-step bound, JSON repair, tool errors returned as observations, a full trace, and tool output fenced as data. |
| Extraction | `extract_fields` returns the value **with page and evidence text**, or `null`. It never guesses. |
| Serving | FastAPI: upload, list, delete, `/ask`, `/agent`, `/health`; upload size and type limits. |

## Quick start

```bash
pip install -e ".[dev]"
pytest                                   # 30 tests, no network or model needed

python - <<'EOF'
from documind import DocuMind
from pathlib import Path
svc = DocuMind()
for p in Path("data/sample_docs").glob("*.txt"):
    svc.ingest_path(p)
a = svc.ask("What is the deductible on the household policy?")
print(a.text, a.citations[0]["doc_id"], "p.", a.citations[0]["page"])
EOF

uvicorn documind.api:app --reload        # http://localhost:8000/docs
```

With an LLM (answers are generated, and `/agent` becomes available):

```bash
pip install -e ".[anthropic]"
export ANTHROPIC_API_KEY=...             # optional: DOCUMIND_MODEL=<model id>
uvicorn documind.api:app
```

With real embeddings and Postgres:

```bash
pip install -e ".[st,pgvector]"
docker compose up -d db
export DOCUMIND_EMBEDDER=st DOCUMIND_PG_DSN=postgresql://documind:documind@localhost:5432/documind
```

## Free hosted demo (Render)

`render.yaml` and the `Dockerfile` are set up for a public demo (`DOCUMIND_DEMO=1`). The page at `/` lets visitors upload a PDF, TXT or Markdown file and ask questions about it; answers highlight the exact sentence on the page.

How the demo keeps uploads safe:
- every browser tab gets a **private, in-memory workspace** (an `X-Session` id): a copy of the five sample documents plus its own uploads; nobody else can see them
- nothing is written to disk; sessions expire after an hour, and at most 50 are kept (least recently used is evicted)
- limits: 5 MB, 40 pages, 3 uploads at a time; only PDF, TXT and Markdown; corrupt or encrypted PDFs return a clear error
- the page tells visitors not to upload anything private

Scanned (image-only) PDFs are rejected because OCR is not built in.

1. On render.com choose **New + > Blueprint** (or Web Service > Docker) and select this repo.
2. Deploy. The free plan sleeps when idle, so the first visit takes about 30 seconds.

The Docker image has not been built in CI yet; the same server was run and called over HTTP locally.

## Evaluation

`python -m documind.eval.run` scores retrieval (hit@k, MRR) and abstention on 26 hand-written, deliberately paraphrased questions over 5 synthetic documents (`src/documind/eval/dataset.jsonl`). A hit means a retrieved chunk from the right document contains the gold evidence string.

Result with the default offline hashing embedder:

| Retriever | hit@1 | hit@3 | hit@5 | MRR |
|---|---|---|---|---|
| dense | 0.55 | 0.64 | 0.82 | 0.64 |
| BM25 | 0.68 | 0.73 | 0.82 | 0.73 |
| hybrid (RRF) | 0.55 | 0.73 | 0.82 | 0.65 |

Abstention: refuses 2 of 4 unanswerable questions, wrongly refuses 1 of 22 answerable ones.

### Reading these numbers honestly

- **22 questions over 5 short documents is a smoke test, not a benchmark.** Differences of one question are noise.
- **Hybrid does not beat BM25 here** (top-1 0.55 vs 0.68, MRR 0.65 vs 0.73). The default embedder is lexical (hashed n-grams) and brings no semantics, so fusing it with BM25 adds little. A light stemmer (so "cat" matches "cats") fixed some misses; the rest are true vocabulary gaps: "vacation days" vs *annual leave*, "yearly pay" vs *annual salary*. That is the gap real embeddings are meant to close: run `python -m documind.eval.run --embedder st` and compare. I have not run that comparison yet.
- **The abstention threshold was tuned on this same small set**, so its numbers are optimistic. A lexical guard cannot separate "company car policy" from a genuine question that merely shares words; with an LLM generator, the prompt-level refusal is the second line of defence.

## Limitations and next steps

- Scanned PDFs are not OCR'd (they are rejected with a clear error).
- PDF layout recovery is heuristic: headings and paragraphs are rebuilt from plain extracted text, so tables and multi-column pages will read poorly.
- `extract_fields` uses regex patterns for a fixed field list; an LLM-based extractor with schema validation is the natural next step.
- No cross-encoder reranking yet; the retriever interface is ready for one.
- The pgvector adapter is written to the pgvector-python API but has not been run against a live database in CI yet.
- Answer quality with an LLM generator is not evaluated here; only retrieval and abstention are.
- All sample documents are fictional and synthetic.

## Layout

```
src/documind/  ingest.py  embeddings.py  bm25.py  retrieval.py  rag.py  agent.py  tools.py
               service.py  api.py  llm.py  store/{memory,pgvector}.py  eval/
tests/         core pipeline, agent loop (scripted fake LLM), API
data/sample_docs/  five synthetic documents
```
