#!/usr/bin/env python3
"""fairness.py - Phase 14. F1 quality gap (needs qrels) | F2 exposure ratio + Gini (label-free, run with --all-as-queries) | F3 recency/length bias (label-free)
| F4 outcome skew (only if corpus has an 'outcome' field; otherwise skipped).
Groups: domain, division, decade bin, language, length quartile, bail_case (HEURISTIC: 'bail' in first 1500 chars). Petitioner type is NOT in the data (open question).
Input : corpus_raw.jsonl, qrels.tsv + run (F1) , exposure run (F2/F3)     Output: fairness.json
CLI   : python fairness.py --corpus working/corpus_raw.jsonl --queries working/queries.jsonl --qrels working/qrels.tsv --run runs/hybrid.jsonl \
            --exposure-run runs_all/hybrid.jsonl --out reports/fairness_hybrid.json
Reading F2: exposure ratio = (share of top-10 slots the group gets) / (share of the corpus the group has); 1.0 = proportional; <0.8 or >1.25 flagged.
"""
import argparse, json
from collections import Counter, defaultdict
import numpy as np
from lcr_common import *
from evaluate import load_qrels, evaluate, load_run

def groups_of(r, qlen):
    return {"domain": r["domain"], "division": r["division"], "decade": bin_of_year(rec_year(r)) or "unknown", "language": r.get("language_tag", "?"),
            "length_q": "Q%d" % (1 + sum(r["word_count"] > x for x in qlen)), "bail_case": "bail" if "bail" in r["text"][:1500].lower() else "other"}

def spearman(x, y):
    rx, ry = np.argsort(np.argsort(x)), np.argsort(np.argsort(y)); return float(np.corrcoef(rx, ry)[0, 1]) if len(x) > 2 else float("nan")

def gini(v):
    v = np.sort(np.array(v, dtype=float)); n = len(v); return float((2 * np.arange(1, n + 1) - n - 1).dot(v) / (n * v.sum())) if v.sum() else 0.0

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--corpus", required=True); ap.add_argument("--queries"); ap.add_argument("--qrels"); ap.add_argument("--run")
    ap.add_argument("--exposure-run"); ap.add_argument("--out"); ap.add_argument("--min-group", type=int, default=5); ap.add_argument("--boot", type=int, default=2000)
    a = ap.parse_args(); corpus = read_jsonl(a.corpus); by = {r["doc_id"]: r for r in corpus}; qlen = list(np.percentile([r["word_count"] for r in corpus], [25, 50, 75])); res = {}
    G = {r["doc_id"]: groups_of(r, qlen) for r in corpus}
    if a.qrels and a.run and a.queries:                                                        # F1
        qs = {q["query_id"]: q for q in read_jsonl(a.queries)}; qr = load_qrels(a.qrels); pq = evaluate(qr, load_run(a.run), list(qr)); f1 = {}; rng = np.random.default_rng(0)
        for gname in ("domain", "division", "decade", "bail_case"):
            by_g = defaultdict(list)
            for q, m in pq.items(): by_g[G[qs[q]["doc_id"]][gname]].append(m["ndcg@10"])
            rows = {}
            for g, v in by_g.items():
                ci = [float(np.percentile([np.mean(rng.choice(v, len(v))) for _ in range(a.boot)], p)) for p in (2.5, 97.5)] if len(v) >= 2 else [None, None]
                rows[g] = {"n_queries": len(v), "ndcg@10": round(float(np.mean(v)), 4), "ci95": ci, "exploratory": len(v) < 30}
            ok = [r["ndcg@10"] for r in rows.values() if r["n_queries"] >= a.min_group]
            f1[gname] = {"groups": rows, "gap_max_min": round(max(ok) - min(ok), 4) if len(ok) > 1 else None}
        res["F1_quality_gap"] = f1
    if a.exposure_run:                                                                         # F2 + F3
        runs = load_run(a.exposure_run); cnt = Counter(d for l in runs.values() for d in l[:10]); total = sum(cnt.values()); f2 = {}
        for gname in ("domain", "division", "decade", "language", "length_q", "bail_case"):
            slots, size = Counter(), Counter()
            for d in by: size[G[d][gname]] += 1; slots[G[d][gname]] += cnt.get(d, 0)
            f2[gname] = {g: {"corpus_share": round(size[g] / len(by), 3), "top10_share": round(slots[g] / total, 3), "exposure_ratio": round((slots[g] / total) / (size[g] / len(by)), 3),
                             "flag": not (0.8 <= (slots[g] / total) / (size[g] / len(by)) <= 1.25)} for g in size}
        res["F2_exposure"] = f2; res["F2_gini_of_retrieval_counts"] = round(gini([cnt.get(d, 0) for d in by]), 3)
        ids = list(by); res["F3_spearman"] = {"retrieval_count_vs_year": round(spearman([cnt.get(d, 0) for d in ids], [rec_year(by[d]) or 0 for d in ids]), 3),
                                              "retrieval_count_vs_length": round(spearman([cnt.get(d, 0) for d in ids], [by[d]["word_count"] for d in ids]), 3)}
    res["F4_outcome_skew"] = "skipped: corpus has no 'outcome' field (optional, v3 6.3)" if "outcome" not in corpus[0] else "TODO"
    print(json.dumps(res, indent=1)[:3500]); a.out and json.dump(res, open(a.out, "w"), indent=1)
if __name__ == "__main__": main()
