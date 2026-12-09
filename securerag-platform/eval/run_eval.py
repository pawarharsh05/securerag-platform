"""Retrieval quality gate.

Indexes the sample documents into an in-memory Qdrant, runs the golden questions
and fails (exit code 1) when hit-rate@k drops below the threshold.

CI runs this offline with deterministic hash embeddings, so it guards the
chunking, tenant filtering and ranking logic. Run it against real embeddings
locally with:  EMBED_PROVIDER=ollama EMBED_DIM=768 python eval/run_eval.py
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

os.environ.setdefault("EMBED_PROVIDER", "hash")

from qdrant_client import QdrantClient  # noqa: E402

from securerag_common import vectorstore  # noqa: E402
from securerag_common.embeddings import get_embedder  # noqa: E402
from securerag_common.pipeline import index_document  # noqa: E402

ROOT = Path(__file__).parent
TENANT = "eval-tenant"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--k", type=int, default=3)
    parser.add_argument("--min-hit-rate", type=float, default=0.95, help="minimum hit-rate@k")
    parser.add_argument("--min-hit-rate-1", type=float, default=0.80, help="minimum hit-rate@1")
    parser.add_argument("--report", default="eval-report.json")
    args = parser.parse_args()

    embedder = get_embedder()
    client = QdrantClient(":memory:")
    vectorstore.set_client(client)

    for path in sorted((ROOT / "sample_docs").glob("*.md")):
        text = path.read_text()
        title = text.splitlines()[0].lstrip("# ").strip()
        index_document(client, embedder, TENANT, path.stem, title, text)

    rows = [json.loads(line) for line in (ROOT / "golden.jsonl").read_text().splitlines() if line.strip()]
    hits_at_k = hits_at_1 = 0
    details = []
    for row in rows:
        results = vectorstore.search(client, TENANT, embedder.embed_query(row["question"]), limit=args.k)
        docs = [r["doc_id"] for r in results]
        ok_k = row["expected_doc"] in docs
        ok_1 = bool(docs) and docs[0] == row["expected_doc"]
        hits_at_k += ok_k
        hits_at_1 += ok_1
        details.append({"question": row["question"], "expected": row["expected_doc"], "retrieved": docs, "hit": ok_k})
        print(f"{'PASS' if ok_k else 'FAIL'}  {row['question']}  ->  {docs[:3]}")

    total = len(rows)
    rate_k, rate_1 = hits_at_k / total, hits_at_1 / total
    print(f"\nhit@{args.k} = {rate_k:.2f} (min {args.min_hit_rate:.2f})   hit@1 = {rate_1:.2f} (min {args.min_hit_rate_1:.2f})   provider={os.environ['EMBED_PROVIDER']}")
    Path(args.report).write_text(json.dumps({"k": args.k, "hit_rate_at_k": rate_k, "hit_rate_at_1": rate_1,
                                             "min_hit_rate_at_k": args.min_hit_rate, "min_hit_rate_at_1": args.min_hit_rate_1, "details": details}, indent=2))
    return 0 if (rate_k >= args.min_hit_rate and rate_1 >= args.min_hit_rate_1) else 1


if __name__ == "__main__":
    sys.exit(main())
