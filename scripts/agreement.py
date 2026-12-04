#!/usr/bin/env python3
"""agreement.py - Phase 9/10. Inter-annotator agreement on dual-annotated pairs: quadratic-weighted kappa (+ bootstrap 95% CI),
Krippendorff alpha (ordinal), exact agreement %, within-1 %, confusion matrix, and the GO/NO-GO gate.
Gate (v3 5.1, v4 A6): pilot GO if QWK >= 0.6 AND CI lower bound >= 0.5 | production: PAUSE if QWK < 0.55.
Input : qrels.tsv (rows with both annotator_1 and annotator_2)      Output: agreement.json
CLI   : python agreement.py --qrels working/qrels_pilot.tsv --stage pilot --out working/agreement_pilot.json
"""
import argparse, csv, json
import numpy as np

K = 4
def confusion(a, b):
    m = np.zeros((K, K));  [m.__setitem__((x, y), m[x, y] + 1) for x, y in zip(a, b)]; return m
def qwk(a, b):
    O = confusion(a, b); n = O.sum()
    if n == 0: return float("nan")
    E = np.outer(O.sum(1), O.sum(0)) / n; W = np.array([[(i - j) ** 2 for j in range(K)] for i in range(K)]) / (K - 1) ** 2
    den = (W * E).sum(); return 1.0 if den == 0 else 1 - (W * O).sum() / den
def kripp_ordinal(a, b):
    o = np.zeros((K, K))
    for x, y in zip(a, b): o[x, y] += 1; o[y, x] += 1
    nc = o.sum(1); n = nc.sum()
    def d2(c, g): return (nc[c:g + 1].sum() - (nc[c] + nc[g]) / 2) ** 2 if c <= g else (nc[g:c + 1].sum() - (nc[c] + nc[g]) / 2) ** 2
    Do = sum(o[c, g] * d2(c, g) for c in range(K) for g in range(K)) / n
    De = sum(nc[c] * nc[g] * d2(c, g) for c in range(K) for g in range(K)) / (n * (n - 1))
    return 1.0 if De == 0 else 1 - Do / De
def boot_ci(a, b, n=2000, seed=0):
    rng = np.random.default_rng(seed); a, b = np.array(a), np.array(b); ks = []
    for _ in range(n):
        i = rng.integers(0, len(a), len(a)); ks.append(qwk(a[i], b[i]))
    return [float(x) for x in np.nanpercentile(ks, [2.5, 97.5])]

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--qrels", required=True); ap.add_argument("--stage", default="pilot", choices=["pilot", "production"]); ap.add_argument("--out")
    a = ap.parse_args(); A, B = [], []
    with open(a.qrels, encoding="utf-8") as f:
        for r in csv.DictReader(f, delimiter="\t"):
            if r["annotator_2"] != "": A.append(int(r["annotator_1"])); B.append(int(r["annotator_2"]))
    if len(A) < 2: print("not enough dual-annotated pairs"); return
    q = qwk(A, B); lo, hi = boot_ci(A, B); d = np.abs(np.array(A) - np.array(B))
    res = {"n_dual_pairs": len(A), "qwk": round(q, 3), "qwk_ci95": [round(lo, 3), round(hi, 3)], "krippendorff_alpha_ordinal": round(kripp_ordinal(A, B), 3),
           "exact_agreement": round(float((d == 0).mean()), 3), "within_1": round(float((d <= 1).mean()), 3), "confusion_rows_annotator1": confusion(A, B).astype(int).tolist()}
    if a.stage == "pilot": res["gate"] = "GO" if (q >= 0.6 and lo >= 0.5) else "NO-GO (fix rubric, re-pilot)"
    else: res["gate"] = "PAUSE (QWK < 0.55)" if q < 0.55 else "CONTINUE"
    print(json.dumps(res, indent=1))
    if a.out: json.dump(res, open(a.out, "w"), indent=1)
if __name__ == "__main__": main()
