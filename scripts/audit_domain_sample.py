#!/usr/bin/env python3
"""audit_domain_sample.py - Phase 4 helper. Random sample (default 100) for the MANUAL domain-mapping audit (v3 2.3). Legal advisor fills 'correct_domain'.
CLI   : python audit_domain_sample.py --corpus working/corpus_raw.jsonl --n 100 --out reports/domain_audit.csv
Then  : python audit_domain_sample.py --score reports/domain_audit.csv       (prints accuracy per domain once correct_domain is filled)
"""
import argparse, csv, random
from collections import defaultdict
from lcr_common import read_jsonl

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--corpus"); ap.add_argument("--n", type=int, default=100); ap.add_argument("--out"); ap.add_argument("--score"); ap.add_argument("--seed", type=int, default=42)
    a = ap.parse_args()
    if a.score:
        t, ok = defaultdict(int), defaultdict(int)
        for r in csv.DictReader(open(a.score, encoding="utf-8-sig")):
            if r["correct_domain"].strip(): t[r["domain"]] += 1; ok[r["domain"]] += r["correct_domain"].strip() == r["domain"]
        for d in sorted(t): print(f"{d:24} {ok[d]}/{t[d]} = {ok[d]/t[d]:.0%}")
        print(f"overall {sum(ok.values())}/{sum(t.values())}"); return
    C = read_jsonl(a.corpus); S = random.Random(a.seed).sample(C, min(a.n, len(C)))
    with open(a.out, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f); w.writerow(["doc_id", "case_number_raw", "case_type", "domain", "domain_confidence", "domain_origin", "first_60_words", "correct_domain"])
        for r in S: w.writerow([r["doc_id"], r.get("case_number_raw", ""), r["case_type"], r["domain"], r.get("domain_confidence"), r.get("domain_origin"), " ".join(r["text"].split()[:60]), ""])
    print(f"{len(S)} cases -> {a.out} (fill correct_domain, then run with --score)")
if __name__ == "__main__": main()
