#!/usr/bin/env python3
"""verify_pools.py - Phase 7 quality check. Re-checks every (query, candidate) pair against the 4 leakage filters and reports pool sizes.
Must print 0 violations everywhere. Also shows how many candidates share the query's domain (sanity: a pool should not be random).
CLI   : python verify_pools.py --corpus working/corpus_raw.jsonl --queries working/queries.jsonl --cands working/candidates.jsonl
"""
import argparse, statistics
from collections import Counter
from lcr_common import *

def main():
    ap = argparse.ArgumentParser()
    for k in ("corpus", "queries", "cands"): ap.add_argument("--" + k, required=True)
    a = ap.parse_args(); C = {r["doc_id"]: r for r in read_jsonl(a.corpus)}; Q = {q["query_id"]: q for q in read_jsonl(a.queries)}; P = read_jsonl(a.cands)
    bad = Counter(); same_dom = 0; sizes = Counter(p["query_id"] for p in P)
    for p in P:
        q = Q[p["query_id"]]; c, qr = C[p["doc_id"]], C[q["doc_id"]]
        bad["self"] += c["doc_id"] == q["doc_id"]; bad["short_disposal"] += bool(c.get("short_disposal")); bad["same_litigation"] += litigation_key(c) == litigation_key(qr)
        bad["not_earlier"] += (cand_date(c) or "9999") >= q["query_date"]; same_dom += c["domain"] == q["domain"]
    v = list(sizes.values())
    print(f"pairs {len(P)} | queries with pools {len(sizes)}/{len(Q)} | pool size min/median/max = {min(v)}/{statistics.median(v)}/{max(v)}")
    print("violations (must all be 0):", {k: bad[k] for k in ("self", "short_disposal", "same_litigation", "not_earlier")}, "| same-domain candidates: %.0f%%" % (100 * same_dom / len(P)))
    print("queries with EMPTY pool:", [q for q in Q if q not in sizes][:10])
if __name__ == "__main__": main()
