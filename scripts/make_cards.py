#!/usr/bin/env python3
"""make_cards.py - Phase 8. 'Case card' = what the annotator reads instead of the full judgment (v3 5.2 Idea 3).
Card = case type, year, division, statutes, short_description (only if > 15 words), facts snippet (~150 words), operative order (last ~60 words).
Input : corpus_raw.jsonl, queries.jsonl, candidates.jsonl      Output: candidates_cards.jsonl, query_cards.jsonl
CLI   : python make_cards.py --corpus working/corpus_raw.jsonl --queries working/queries.jsonl --cands working/candidates.jsonl --out-dir working
NOTE  : the candidate card shows the operative order (annotators need the outcome to judge 'directly on point'); the QUERY card never does.
"""
import argparse
from pathlib import Path
from lcr_common import *

def card(rec, facts_words=150, op_words=60, with_operative=True):
    w = body_text(rec["text"]).split()
    sd = rec.get("short_description") or ""
    c = {"doc_id": rec["doc_id"], "case_type": rec["case_type"], "year": rec_year(rec), "division": rec["division"],
         "statutes": sorted({f'{s["unit"]} {s["number"]} {s["act"]}' for s in rec.get("statutes", [])})[:8],
         "short_description": sd if len(sd.split()) > 15 else "", "facts_snippet": " ".join(w[:facts_words])}
    if with_operative: c["operative_order"] = " ".join(rec["text"].split()[-op_words:])
    return c

def main():
    ap = argparse.ArgumentParser()
    for k in ("corpus", "queries", "cands", "out_dir"): ap.add_argument("--" + k.replace("_", "-"), required=True)
    a = ap.parse_args(); by = {r["doc_id"]: r for r in read_jsonl(a.corpus)}; Path(a.out_dir).mkdir(parents=True, exist_ok=True)
    qs = read_jsonl(a.queries); qc = []
    for q in qs:
        c = card(by[q["doc_id"]], with_operative=False); c["query_id"] = q["query_id"]; c["facts_snippet"] = " ".join(q["query_text"].split()[:150]); qc.append(c)
    cs = read_jsonl(a.cands)
    for r in cs: r["card"] = card(by[r["doc_id"]])
    write_jsonl(Path(a.out_dir) / "query_cards.jsonl", qc); write_jsonl(Path(a.out_dir) / "candidates_cards.jsonl", cs)
    print(f"{len(qc)} query cards, {len(cs)} candidate cards -> {a.out_dir}")
if __name__ == "__main__": main()
