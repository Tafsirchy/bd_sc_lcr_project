#!/usr/bin/env python3
"""make_random_run.py - Phase 12 sanity baseline. Random ranking of the allowed corpus (same 4 filters). Any real system must beat it clearly.
CLI   : python make_random_run.py --corpus working/corpus_raw.jsonl --queries working/queries.jsonl --out runs/random.jsonl --depth 100 --seed 42
"""
import argparse, random
from lcr_common import *
from make_pools import allowed

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--corpus", required=True); ap.add_argument("--queries", required=True); ap.add_argument("--out", required=True); ap.add_argument("--depth", type=int, default=100); ap.add_argument("--seed", type=int, default=42)
    a = ap.parse_args(); C = read_jsonl(a.corpus); by = {r["doc_id"]: r for r in C}; rnd = random.Random(a.seed); rows = []
    for q in read_jsonl(a.queries):
        qr = by[q["doc_id"]]; pool = [r["doc_id"] for r in C if allowed(q, qr, r)]; rnd.shuffle(pool); rows.append({"query_id": q["query_id"], "ranking": pool[: a.depth]})
    write_jsonl(a.out, rows); print(f"random run for {len(rows)} queries -> {a.out}")
if __name__ == "__main__": main()
