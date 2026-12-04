#!/usr/bin/env python3
"""evaluate.py - Phase 12. nDCG@k, Recall@k, MAP, MRR, P@k, judged@10 + per-domain table + paired bootstrap between two runs.
run file (JSONL): {"query_id": "Q017", "ranking": ["doc_a", "doc_b", ...]}   (best first)
qrels.tsv from import_qrels.py. Unjudged docs count as non-relevant (label 0). Relevant = label >= --rel-threshold (default 2, ASSUMED).
nDCG gain: --gain linear (default, label as gain) or exp (2^label-1). Ideal DCG uses ALL judged docs of that query.
CLI   : python evaluate.py --qrels working/qrels.tsv --run runs/bm25.jsonl --queries working/queries.jsonl --splits working/splits.json --split test --out reports/bm25.json
        python evaluate.py --qrels ... --run runs/bge.jsonl --compare runs/bm25.jsonl --metric ndcg@10      (paired bootstrap)
"""
import argparse, csv, json, math
from collections import defaultdict
import numpy as np
from lcr_common import read_jsonl

def load_qrels(p):
    q = defaultdict(dict)
    with open(p, encoding="utf-8") as f:
        for r in csv.DictReader(f, delimiter="\t"): q[r["query_id"]][r["doc_id"]] = int(r["final_label"])
    return q

def per_query(ranking, rel, thr=2, gain="linear", ks=(5, 10, 20, 50)):
    g = (lambda l: l) if gain == "linear" else (lambda l: 2 ** l - 1); m = {}
    labs = [rel.get(d, 0) for d in ranking]; R = sum(1 for l in rel.values() if l >= thr)
    ideal = sorted(rel.values(), reverse=True)
    for k in ks:
        dcg = sum(g(l) / math.log2(i + 2) for i, l in enumerate(labs[:k])); idcg = sum(g(l) / math.log2(i + 2) for i, l in enumerate(ideal[:k]))
        m[f"ndcg@{k}"] = dcg / idcg if idcg > 0 else 0.0
        m[f"recall@{k}"] = (sum(1 for l in labs[:k] if l >= thr) / R) if R else float("nan")
        m[f"p@{k}"] = sum(1 for l in labs[:k] if l >= thr) / k
    hits = [i for i, l in enumerate(labs, 1) if l >= thr]
    m["mrr"] = 1 / hits[0] if hits else 0.0
    m["map"] = (sum((j + 1) / h for j, h in enumerate(hits)) / R) if R else float("nan")
    m["judged@10"] = sum(1 for d in ranking[:10] if d in rel) / 10
    return m

def evaluate(qrels, run, qids, thr=2, gain="linear"):
    return {q: per_query(run[q], qrels[q], thr, gain) for q in qids if q in run and q in qrels}

def mean(pq, metric):
    v = [m[metric] for m in pq.values() if not math.isnan(m[metric])]; return float(np.mean(v)) if v else float("nan")

def paired_bootstrap(a, b, metric, n=10000, seed=0):
    ids = [q for q in a if q in b]; d = np.array([a[q][metric] - b[q][metric] for q in ids]); rng = np.random.default_rng(seed)
    bs = np.array([d[rng.integers(0, len(d), len(d))].mean() for _ in range(n)])
    return {"n_queries": len(ids), "mean_diff": float(d.mean()), "ci95": [float(x) for x in np.percentile(bs, [2.5, 97.5])],
            "p_two_sided": float(min(1.0, 2 * min((bs <= 0).mean(), (bs >= 0).mean())))}

def load_run(p): return {r["query_id"]: r["ranking"] for r in read_jsonl(p)}

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--qrels", required=True); ap.add_argument("--run", required=True); ap.add_argument("--queries"); ap.add_argument("--splits"); ap.add_argument("--split", default="test")
    ap.add_argument("--rel-threshold", type=int, default=2); ap.add_argument("--gain", default="linear"); ap.add_argument("--compare"); ap.add_argument("--metric", default="ndcg@10"); ap.add_argument("--out")
    a = ap.parse_args(); qr = load_qrels(a.qrels); run = load_run(a.run); qids = list(qr)
    qs = {q["query_id"]: q for q in read_jsonl(a.queries)} if a.queries else {}
    if a.splits:
        sp = json.load(open(a.splits))["split"]; qids = [q for q in qids if sp.get(q) == a.split]
    pq = evaluate(qr, run, qids, a.rel_threshold, a.gain); res = {"n_queries": len(pq), "split": a.split if a.splits else "all",
        "metrics": {m: round(mean(pq, m), 4) for m in next(iter(pq.values()))}} if pq else {"n_queries": 0}
    if qs and pq:
        res["per_domain"] = {}
        for d in sorted({qs[q]["domain"] for q in pq}):
            sub = {q: m for q, m in pq.items() if qs[q]["domain"] == d}
            res["per_domain"][d] = {"n": len(sub), "ndcg@10": round(mean(sub, "ndcg@10"), 4), "recall@20": round(mean(sub, "recall@20"), 4)}
    if a.compare:
        other = evaluate(qr, load_run(a.compare), qids, a.rel_threshold, a.gain); res["paired_bootstrap_vs_" + a.compare] = {a.metric: paired_bootstrap(pq, other, a.metric)}
    print(json.dumps(res, indent=1))
    if a.out: json.dump(res, open(a.out, "w"), indent=1)
if __name__ == "__main__": main()
