#!/usr/bin/env python3
"""make_splits.py - Phase 11. Query-level, domain-stratified split. Same-litigation queries always land in the same split.
holdout : 70/15/15 train/dev/test (200 queries -> about 140/30/30)       kfold : k folds (default 5), domain-stratified
Input : queries.jsonl + corpus_raw.jsonl        Output: splits.json  {"mode", "seed", "split": {query_id: train|dev|test}} or {"fold": {query_id: 0..k-1}}
CLI   : python make_splits.py --queries working/queries.jsonl --corpus working/corpus_raw.jsonl --mode holdout --out working/splits.json --seed 42
        python make_splits.py ... --mode kfold --k 5 --out working/folds.json
"""
import argparse, json, random
from collections import defaultdict, Counter
from lcr_common import *

def groups(queries, by):
    g = defaultdict(list)
    for q in queries: g[litigation_key(by[q["doc_id"]])].append(q)
    return list(g.values())

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--queries", required=True); ap.add_argument("--corpus", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--mode", default="holdout", choices=["holdout", "kfold"]); ap.add_argument("--k", type=int, default=5); ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--ratios", default="0.7,0.15,0.15")
    a = ap.parse_args(); rnd = random.Random(a.seed); by = {r["doc_id"]: r for r in read_jsonl(a.corpus)}; qs = read_jsonl(a.queries); res = {}
    names = ["train", "dev", "test"]; ratios = [float(x) for x in a.ratios.split(",")]
    by_dom = defaultdict(list)
    for q in qs: by_dom[q["domain"]].append(q)
    for dom, lst in by_dom.items():
        gs = groups(lst, by); rnd.shuffle(gs)
        if a.mode == "holdout":
            n = len(lst); tgt = [round(n * ratios[1]), round(n * ratios[2])]; counts = [0, 0, 0]
            for g in gs:
                s = 1 if counts[1] < tgt[0] else 2 if counts[2] < tgt[1] else 0
                counts[s] += len(g); [res.__setitem__(q["query_id"], names[s]) for q in g]
        else:
            loads = [0] * a.k
            for g in sorted(gs, key=len, reverse=True):
                f = loads.index(min(loads)); loads[f] += len(g); [res.__setitem__(q["query_id"], f) for q in g]
    out = {"mode": a.mode, "seed": a.seed, ("split" if a.mode == "holdout" else "fold"): res}
    json.dump(out, open(a.out, "w"), indent=1)
    dq = {q["query_id"]: q["domain"] for q in qs}
    print(f"{a.mode}: totals {dict(Counter(res.values()))}")
    for d in sorted(by_dom): print(f"  {d:24} {dict(Counter(v for k, v in res.items() if dq[k] == d))}")
    print("->", a.out)
if __name__ == "__main__": main()
