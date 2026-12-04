#!/usr/bin/env python3
"""make_runs.py - Phase 12 helper. Ranks the WHOLE corpus for every query with bm25 / dense / hybrid (RRF) and writes run files for evaluate.py.
Same 4 leakage filters as make_pools.py (self, short_disposal, same litigation, later-dated).  --queries can also be the corpus itself
(--all-as-queries) for the label-free exposure analysis (fairness F2/F3).
CLI   : python make_runs.py --corpus working/corpus_raw.jsonl --queries working/queries.jsonl --bm25 working/bm25.pkl --dense working/dense --embedder bge-m3 --out-dir runs --depth 100
Output: runs/bm25.jsonl runs/dense.jsonl runs/hybrid.jsonl
"""
import argparse, pickle
from pathlib import Path
from lcr_common import *
from index_bm25 import LangBM25
from index_dense import DenseIndex, get_embedder
from make_pools import allowed
from make_query_text_inline import quick_query_text

def main():
    ap = argparse.ArgumentParser()
    for k in ("corpus", "bm25", "dense", "out_dir"): ap.add_argument("--" + k.replace("_", "-"), required=True)
    ap.add_argument("--queries"); ap.add_argument("--all-as-queries", action="store_true"); ap.add_argument("--embedder", default="bge-m3"); ap.add_argument("--depth", type=int, default=100)
    a = ap.parse_args(); corpus = read_jsonl(a.corpus); by = {r["doc_id"]: r for r in corpus}
    bm25 = pickle.load(open(a.bm25, "rb")); dense = DenseIndex.load(a.dense, get_embedder(a.embedder))
    if a.all_as_queries:
        qs = [{"query_id": r["doc_id"], "doc_id": r["doc_id"], "query_date": query_date(r), "query_text": quick_query_text(r)} for r in corpus if not r.get("short_disposal") and query_date(r)]
    else: qs = read_jsonl(a.queries)
    runs = {"bm25": [], "dense": [], "hybrid": []}
    for q in qs:
        qr = by[q["doc_id"]]; ok = lambda l: [d for d, _ in l if allowed(q, qr, by[d])][:a.depth]
        b = ok(bm25.search(q["query_text"], qr.get("language_tag", "en"), a.depth * 3, {q["doc_id"]})); d = ok(dense.search(q["query_text"], a.depth * 3, 800, {q["doc_id"]}))
        h, _ = rrf([b, d], 60, a.depth)
        for n, l in (("bm25", b), ("dense", d), ("hybrid", h)): runs[n].append({"query_id": q["query_id"], "ranking": l})
    for n, rows in runs.items(): write_jsonl(Path(a.out_dir) / f"{n}.jsonl", rows)
    print(f"{len(qs)} queries ranked -> {a.out_dir}/(bm25|dense|hybrid).jsonl")
if __name__ == "__main__": main()
