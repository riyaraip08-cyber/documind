"""Retrieval + abstention evaluation.

    python -m documind.eval.run [--embedder hashing|st] [--docs data/sample_docs] [--json out.json]

Metrics (answerable questions): hit@1/3/5 and MRR, where a hit means a retrieved chunk from the
right document contains the gold evidence string. Compares dense-only, BM25-only and hybrid (RRF).
Abstention: share of unanswerable questions correctly refused, and share of answerable questions
wrongly refused by the guard.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from ..embeddings import make_embedder
from ..service import DocuMind

DATASET = Path(__file__).with_name("dataset.jsonl")


def load_dataset(path: Path = DATASET) -> list[dict]:
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]


def first_hit_rank(hits, item: dict) -> int | None:
    gold = item["gold"].lower()
    for rank, h in enumerate(hits, start=1):
        if h.chunk.doc_id.startswith(item["doc"].replace("_", "-")) and gold in h.chunk.text.lower():
            return rank
    return None


def evaluate(svc: DocuMind, dataset: list[dict], k: int = 5) -> dict:
    answerable = [d for d in dataset if d.get("answerable", True)]
    unanswerable = [d for d in dataset if not d.get("answerable", True)]
    report: dict = {"n_answerable": len(answerable), "n_unanswerable": len(unanswerable), "retrieval": {}}

    for mode in ("dense", "sparse", "hybrid"):
        ranks = [first_hit_rank(svc.retriever.search(d["q"], k=k, mode=mode), d) for d in answerable]
        report["retrieval"][mode] = {
            "hit@1": sum(r == 1 for r in ranks) / len(ranks),
            "hit@3": sum(r is not None and r <= 3 for r in ranks) / len(ranks),
            "hit@5": sum(r is not None and r <= 5 for r in ranks) / len(ranks),
            "mrr": sum(1 / r for r in ranks if r) / len(ranks),
            "misses": [d["q"] for d, r in zip(answerable, ranks) if r is None],
        }

    refused_ok = [svc.ask(d["q"]).abstained for d in unanswerable]
    refused_wrong = [svc.ask(d["q"]).abstained for d in answerable]
    report["abstention"] = {
        "correctly_refused": sum(refused_ok) / max(1, len(refused_ok)),
        "wrongly_refused": sum(refused_wrong) / max(1, len(refused_wrong)),
        "answered_but_should_not_have": [d["q"] for d, r in zip(unanswerable, refused_ok) if not r],
    }
    return report


def to_markdown(report: dict, embedder_name: str) -> str:
    lines = [
        f"Embedder: `{embedder_name}` | {report['n_answerable']} answerable, {report['n_unanswerable']} unanswerable questions",
        "",
        "| Retriever | hit@1 | hit@3 | hit@5 | MRR |",
        "|---|---|---|---|---|",
    ]
    for mode, m in report["retrieval"].items():
        lines.append(f"| {mode} | {m['hit@1']:.2f} | {m['hit@3']:.2f} | {m['hit@5']:.2f} | {m['mrr']:.2f} |")
    a = report["abstention"]
    lines += [
        "",
        f"Abstention guard: refuses {a['correctly_refused']:.0%} of unanswerable questions; wrongly refuses {a['wrongly_refused']:.0%} of answerable ones.",
    ]
    return "\n".join(lines)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--embedder", default="hashing")
    ap.add_argument("--docs", default=str(Path(__file__).parents[3] / "data" / "sample_docs"))
    ap.add_argument("--json", default=None)
    args = ap.parse_args()

    svc = DocuMind(embedder=make_embedder(args.embedder))
    for p in sorted(Path(args.docs).glob("*")):
        if p.suffix.lower() in {".txt", ".md", ".pdf"}:
            svc.ingest_path(p)
    report = evaluate(svc, load_dataset())
    print(to_markdown(report, svc.embedder.name))
    for mode, m in report["retrieval"].items():
        if m["misses"]:
            print(f"\n{mode} misses:", *m["misses"], sep="\n  - ")
    if report["abstention"]["answered_but_should_not_have"]:
        print("\nAnswered but should have abstained:", *report["abstention"]["answered_but_should_not_have"], sep="\n  - ")
    if args.json:
        Path(args.json).write_text(json.dumps(report, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
