#!/usr/bin/env python3
"""make_pools.py - Phase 7. Candidate pool per query: BM25 top-30 + dense top-30 + RRF top-20 -> dedupe -> cap P (default 60).
4 leakage filters are applied BEFORE taking the tops (so a filtered doc never shrinks the pool):
  1 not the query itself   2 no short_disposal   3 not the same litigation (AD appeal <-> its HCD judgment)   4 only EARLIER cases than the query
Input : corpus_raw.jsonl, queries.jsonl (with query_text), bm25.pkl, dense/        Output: candidates.jsonl
CLI   : python make_pools.py --corpus working/corpus_raw.jsonl --queries working/queries.jsonl --bm25 working/bm25.pkl \
            --dense working/dense --embedder bge-m3 --out working/candidates.jsonl --pool 60
"""
import argparse, pickle, statistics
from lcr_common import *
from index_bm25 import LangBM25
from index_dense import DenseIndex, get_embedder

def allowed(q, qrec, c):
    if c["doc_id"] == q["doc_id"]: return False                                  # 1 self
    if c.get("short_disposal"): return False                                     # 2 no reasoning
    if litigation_key(c) == litigation_key(qrec): return False                   # 3 same litigation
    cd, qd = cand_date(c), q["query_date"]
    return not (cd is None or qd is None or cd >= qd)                            # 4 earlier cases only

def pool_for(q, qrec, corpus_by, bm25, dense, P=60, kb=30, kd=30, kr=20, depth=100):
    ok = lambda lst: [d for d, _ in lst if allowed(q, qrec, corpus_by[d])]
    b = ok(bm25.search(q["query_text"], qrec.get("language_tag", "en"), depth * 3, {q["doc_id"]}))[:depth]
    d = ok(dense.search(q["query_text"], depth * 3, 600, {q["doc_id"]}))[:depth]
    rr, sc = rrf([b, d], 60)
    pool = []
    for src in (b[:kb], d[:kd], rr[:kr]):
        for x in src:
            if x not in pool: pool.append(x)
    if len(pool) > P: pool = sorted(pool, key=lambda x: -sc[x])[:P]
    else:
        for x in rr:
            if len(pool) >= P: break
            if x not in pool: pool.append(x)
    rb, rd = {x: i for i, x in enumerate(b, 1)}, {x: i for i, x in enumerate(d, 1)}
    rows = [{"query_id": q["query_id"], "doc_id": x, "source": [s for s, ok_ in (("bm25", x in b[:kb]), ("dense", x in d[:kd]), ("rrf", x in rr[:kr])) if ok_],
             "rank_bm25": rb.get(x), "rank_dense": rd.get(x), "rrf_score": round(sc[x], 5)} for x in pool]
    return rows

def main():
    ap = argparse.ArgumentParser()
    for k in ("corpus", "queries", "bm25", "dense", "out"): ap.add_argument("--" + k, required=True)
    ap.add_argument("--embedder", default="bge-m3"); ap.add_argument("--pool", type=int, default=60)
    a = ap.parse_args(); corpus = read_jsonl(a.corpus); by = {r["doc_id"]: r for r in corpus}
    bm25 = pickle.load(open(a.bm25, "rb")); dense = DenseIndex.load(a.dense, get_embedder(a.embedder)); out, sizes = [], []
    for q in read_jsonl(a.queries):
        rows = pool_for(q, by[q["doc_id"]], by, bm25, dense, a.pool); out += rows; sizes.append(len(rows))
    write_jsonl(a.out, out)
    small = sum(1 for x in sizes if x < a.pool)
    print(f"queries with pool < {a.pool}: {small} (usually old queries: few EARLIER cases exist)")
    print(f"{len(sizes)} queries | pairs {len(out)} | pool size min/median/max = {min(sizes)}/{statistics.median(sizes)}/{max(sizes)} -> {a.out}")
if __name__ == "__main__": main()
