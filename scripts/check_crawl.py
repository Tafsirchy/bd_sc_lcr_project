#!/usr/bin/env python3
"""check_crawl.py - Phase 1 helper. Sanity report on a crawl output (metadata JSONL) BEFORE you download 7,000 PDFs.
CLI   : python check_crawl.py --meta raw_metadata/hcd_judgments.jsonl --pages 134        (--pages = pagination-derived page count from probe)
Checks: rows <= pages*50 | duplicates by pdf_url | case_type recognised | year valid | TN flags | AD appeal_from | uploaded_on range
"""
import argparse
from collections import Counter
from lcr_common import read_jsonl

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--meta", required=True); ap.add_argument("--pages", type=int); a = ap.parse_args(); R = read_jsonl(a.meta)
    urls = Counter(r["pdf_url"] for r in R); yrs = [r.get("case_year") for r in R]
    print(f"rows {len(R)} | unique pdf_url {len(urls)} | duplicate urls {sum(v > 1 for v in urls.values())}")
    if a.pages: print(f"pagination upper bound {a.pages*50} -> rows <= bound: {len(R) <= a.pages*50}  (lower bound {(a.pages-1)*50+1}: rows >= bound: {len(R) >= (a.pages-1)*50+1})")
    print(f"case_type recognised {sum(bool(r.get('case_type')) for r in R)}/{len(R)} | unknown types {Counter(r['case_number_raw'][:25] for r in R if not r.get('case_type')).most_common(3)}")
    print(f"year missing {sum(y is None for y in yrs)} | year outside 1950-2026 {sum(1 for y in yrs if y and not 1950 <= y <= 2026)} | TN {sum(bool(r.get('tn_flag')) for r in R)} | appeal_from {sum(bool(r.get('appeal_from')) for r in R)}")
    up = sorted(r["uploaded_on"] for r in R if r.get("uploaded_on")); print(f"uploaded_on range {up[0] if up else None} .. {up[-1] if up else None}")
    print("top case types:", Counter(r.get("case_type") for r in R).most_common(5))
if __name__ == "__main__": main()
