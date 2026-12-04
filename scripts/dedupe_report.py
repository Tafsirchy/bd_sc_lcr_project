#!/usr/bin/env python3
"""dedupe_report.py - Phase 3 helper. Finds duplicates: same pdf_url, same (division, case_type, case_no, case_year), same sha256 (download manifest).
Does NOT delete anything: writes reports/duplicates.csv; you decide (usually keep the one with more words).
CLI   : python dedupe_report.py --corpus working/corpus_raw.jsonl [--manifest raw_pdfs/hcd/download_manifest.jsonl] --out reports/duplicates.csv
"""
import argparse, csv
from collections import defaultdict
from lcr_common import read_jsonl

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--corpus", required=True); ap.add_argument("--manifest", nargs="*", default=[]); ap.add_argument("--out", required=True)
    a = ap.parse_args(); C = read_jsonl(a.corpus); g = defaultdict(list)
    for r in C:
        if r.get("pdf_url"): g[("url", r["pdf_url"])].append(r["doc_id"])
        if r.get("case_no") and r.get("case_year"): g[("case", r["division"], r["case_type"], r["case_no"], r["case_year"])].append(r["doc_id"])
    for m in a.manifest:
        for x in read_jsonl(m):
            if x.get("sha256"): g[("sha256", x["sha256"])].append(x["doc_id"])
    rows = [(k[0], "|".join(map(str, k[1:])), ";".join(sorted(set(v)))) for k, v in g.items() if len(set(v)) > 1]
    with open(a.out, "w", newline="", encoding="utf-8") as f: w = csv.writer(f); w.writerow(["kind", "key", "doc_ids"]); w.writerows(rows)
    print(f"{len(rows)} duplicate groups ({sum(len(r[2].split(';')) for r in rows)} docs involved) -> {a.out}")
if __name__ == "__main__": main()
