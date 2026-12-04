#!/usr/bin/env python3
"""build_query_text.py - Phase 5. Turns a judgment into a 'new case' query: facts + statutes only.
Removes: citation spans (by offset), operative sentences (allowed/dismissed/absolute...), appeal_from / 'passed by' lines, header lines.
Input : working/queries.jsonl + working/corpus_raw.jsonl     Output: queries.jsonl (adds query_text) + reports/query_text_audit.csv
CLI   : python build_query_text.py --corpus working/corpus_raw.jsonl --queries working/queries.jsonl --out working/queries.jsonl --min-words 400 --max-words 600
The audit CSV lists the first 80 words of 20 queries: give it to the legal advisor (v3 4.4 validation).
"""
import argparse, csv, random, re
from pathlib import Path
from lcr_common import *

OPER = re.compile(r"(?i)\b(allowed|dismissed|discharged|absolute|rejected|decreed|disposed|made absolute|no order as to costs|rule is|appeal is|petition is|set aside|affirmed)\b")
FROMLINE = re.compile(r"(?i)(from the judgment|passed by the high court|arising out of|judgment and order dated)")

def make_query(rec, min_w, max_w):
    t = remove_spans(rec["text"], [(c["start"], c["end"]) for c in rec.get("citations", [])])
    body = body_text(t)
    sents = re.split(r"(?<=[.;])\s+", re.sub(r"\s+", " ", body))
    keep = [s for s in sents if not OPER.search(s) and not FROMLINE.search(s)]
    words = " ".join(keep).split()[:max_w]
    stat = sorted({f'{s["unit"]} {s["number"]} {s["act"]}' for s in rec.get("statutes", [])})
    txt = " ".join(words) + ((" Statutes: " + "; ".join(stat)) if stat else "")
    return txt, len(words), len(sents) - len(keep), len(words) < min_w

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--corpus", required=True); ap.add_argument("--queries", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--min-words", type=int, default=400); ap.add_argument("--max-words", type=int, default=600)
    ap.add_argument("--audit", default="reports/query_text_audit.csv"); ap.add_argument("--audit-n", type=int, default=20)
    a = ap.parse_args(); by = {r["doc_id"]: r for r in read_jsonl(a.corpus)}; out = []
    for q in read_jsonl(a.queries):
        txt, n, dropped, short = make_query(by[q["doc_id"]], a.min_words, a.max_words)
        q.update(query_text=txt, query_words=n, dropped_sentences=dropped, query_text_short=short); out.append(q)
    write_jsonl(a.out, out)
    Path(a.audit).parent.mkdir(parents=True, exist_ok=True)
    with open(a.audit, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(["query_id", "domain", "words", "first_80_words", "advisor_ok (y/n)"])
        for q in random.Random(1).sample(out, min(a.audit_n, len(out))): w.writerow([q["query_id"], q["domain"], q["query_words"], " ".join(q["query_text"].split()[:80]), ""])
    print(f"query_text built for {len(out)} | too short (<{a.min_words} words): {sum(q['query_text_short'] for q in out)} | audit -> {a.audit}")
if __name__ == "__main__": main()
