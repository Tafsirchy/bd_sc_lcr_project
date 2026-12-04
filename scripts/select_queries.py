#!/usr/bin/env python3
"""select_queries.py - Phase 5. Stratified pick of 'query cases' (old judgments we pretend are new cases).
Input : working/corpus_raw.jsonl        Output: working/queries.jsonl (+ reports/query_selection.csv)
Rules : eligible = not short_disposal, not needs_ocr, English, enough words, year known. One query per litigation group.
        quota per domain (v4 A4), spread over decade bins (pre-2010 / 2010-2019 / 2020-2026) by availability,
        AD minimum, 2 waves (half of each domain in wave 1, half in wave 2), shuffled query ids.
CLI   : python select_queries.py --corpus working/corpus_raw.jsonl --out working/queries.jsonl --ad-min 20 --seed 42
        (quota default = Criminal 40, Civil 40, Constitutional/Writ 50, Commercial & IP 30, Tax & Revenue 20, Administrative & Misc 20)
"""
import argparse, csv, random
from collections import defaultdict, Counter
from pathlib import Path
from lcr_common import *

def largest_remainder(total, weights):
    s = sum(weights.values()) or 1
    raw = {k: total * v / s for k, v in weights.items()}; out = {k: int(v) for k, v in raw.items()}
    for k in sorted(raw, key=lambda k: raw[k] - out[k], reverse=True)[: total - sum(out.values())]: out[k] += 1
    return out

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--corpus", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--quota"); ap.add_argument("--ad-min", type=int, default=20); ap.add_argument("--min-words", type=int, default=900)
    ap.add_argument("--seed", type=int, default=42); ap.add_argument("--report", default="reports/query_selection.csv")
    a = ap.parse_args(); rnd = random.Random(a.seed); quota = parse_quota(a.quota)
    corpus = read_jsonl(a.corpus)
    elig = [r for r in corpus if not r.get("short_disposal") and not r.get("needs_ocr") and r.get("language_tag") == "en"
            and r.get("word_count", 0) >= a.min_words and bin_of_year(rec_year(r)) and query_date(r)]
    print(f"corpus {len(corpus)} | eligible {len(elig)}")
    used_groups, picks, warn = set(), [], []
    ad_avail = {d: sum(1 for r in elig if r["domain"] == d and r["division"] == "AD") for d in quota}
    w_ad = {d: quota[d] for d in quota if ad_avail[d] > 0}
    ad_share = largest_remainder(min(a.ad_min, sum(ad_avail.values())), w_ad) if (a.ad_min and w_ad) else {}
    if sum(ad_avail.values()) < a.ad_min: warn_ad = f"AD minimum {a.ad_min} but only {sum(ad_avail.values())} eligible AD cases"
    else: warn_ad = None
    for dom, q in quota.items():
        pool = [r for r in elig if r["domain"] == dom]; rnd.shuffle(pool)
        ad_pool = [r for r in pool if r["division"] == "AD"]; hcd_pool = [r for r in pool if r["division"] != "AD"]
        chosen = []
        def take(cands, n):
            got = []
            by_bin = defaultdict(list)
            for r in cands: by_bin[bin_of_year(rec_year(r))].append(r)
            alloc = largest_remainder(n, {b: len(v) for b, v in by_bin.items()}) if by_bin else {}
            for b, k in alloc.items():
                for r in by_bin[b]:
                    if len(got) >= n or sum(1 for g in got if bin_of_year(rec_year(g)) == b) >= k: continue
                    lk = litigation_key(r)
                    if lk in used_groups: continue
                    used_groups.add(lk); got.append(r)
            return got
        chosen += take(ad_pool, min(ad_share.get(dom, 0), len(ad_pool)))
        chosen += take(hcd_pool + [r for r in ad_pool if r not in chosen], q - len(chosen))
        if len(chosen) < q: warn.append(f"{dom}: wanted {q}, only {len(chosen)} eligible (thin stratum -> merge bins or lower quota)")
        chosen.sort(key=lambda r: (bin_of_year(rec_year(r)), rnd.random()))
        for i, r in enumerate(chosen): picks.append((dom, r, 1 if i % 2 == 0 else 2))
    rnd.shuffle(picks)
    qs = [{"query_id": f"Q{i:03d}", "doc_id": r["doc_id"], "domain": dom, "division": r["division"], "decade": bin_of_year(rec_year(r)),
           "wave": w, "query_date": query_date(r), "case_type": r["case_type"], "year": rec_year(r)} for i, (dom, r, w) in enumerate(picks, 1)]
    write_jsonl(a.out, qs)
    Path(a.report).parent.mkdir(parents=True, exist_ok=True)
    cnt = Counter((q["domain"], q["decade"], q["wave"], q["division"]) for q in qs)
    with open(a.report, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(["domain", "decade", "wave", "division", "n"]); [w.writerow(list(k) + [v]) for k, v in sorted(cnt.items())]
    print(f"selected {len(qs)} queries | by domain {dict(Counter(q['domain'] for q in qs))}")
    print(f"AD queries {sum(q['division']=='AD' for q in qs)} | wave1 {sum(q['wave']==1 for q in qs)} wave2 {sum(q['wave']==2 for q in qs)} | by decade {dict(Counter(q['decade'] for q in qs))}")
    if warn_ad: warn.append(warn_ad)
    for m in warn: print("WARNING", m)
    print("->", a.out)
if __name__ == "__main__": main()
