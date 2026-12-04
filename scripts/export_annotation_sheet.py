#!/usr/bin/env python3
"""export_annotation_sheet.py - Phase 8/9/10. Turns candidates_cards.jsonl into CSV (and XLSX) sheets for annotators.
- candidate order is SHUFFLED per query (annotator must not see BM25/dense rank)
- ~20% of pairs (--dual-share) also go to a second annotator (for agreement)
- pair_key.jsonl keeps the hidden info (source, ranks). PRIVATE: do not give it to annotators.
Scopes: --scope pilot (first --pilot-n queries by id) | wave1 | wave2 | all
CLI   : python export_annotation_sheet.py --queries working/queries.jsonl --cands working/candidates_cards.jsonl --qcards working/query_cards.jsonl \
            --annotators A,B --scope pilot --pilot-n 20 --out-dir annotation/pilot
Label guide printed in every sheet header row: 0 not relevant | 1 topically related | 2 same legal issue | 3 directly on point (DRAFT rubric)
"""
import argparse, csv, random
from collections import defaultdict
from pathlib import Path
from lcr_common import *

COLS = ["pair_id", "query_id", "query_case_type", "query_year", "query_statutes", "query_facts", "cand_case_type", "cand_year", "cand_division",
        "cand_statutes", "cand_description", "cand_facts", "cand_operative_order", "label (0-3)", "notes"]

def main():
    ap = argparse.ArgumentParser()
    for k in ("queries", "cands", "qcards", "out_dir"): ap.add_argument("--" + k.replace("_", "-"), required=True)
    ap.add_argument("--annotators", default="A,B"); ap.add_argument("--scope", default="all"); ap.add_argument("--pilot-n", type=int, default=20)
    ap.add_argument("--dual-share", type=float, default=0.2); ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--max-pairs", type=int, default=0, help="keep only N pairs per query (calibration batch: 30-50)"); ap.add_argument("--dual-first", type=int, default=0, help="first N queries are 100%% dual (pilot: ~500 dual pairs = 9 queries x P=60)"); ap.add_argument("--exclude-from", nargs="+", default=[], help="earlier export dir(s): their (query, doc) pairs are skipped, so nothing is labelled twice")
    a = ap.parse_args(); rnd = random.Random(a.seed); ann = a.annotators.split(","); out = Path(a.out_dir); out.mkdir(parents=True, exist_ok=True)
    qs = read_jsonl(a.queries)
    done = {(k["query_id"], k["doc_id"]) for d in a.exclude_from for k in read_jsonl(Path(d) / "pair_key.jsonl")}
    cand_all = defaultdict(list)
    for c in read_jsonl(a.cands):
        if (c["query_id"], c["doc_id"]) not in done: cand_all[c["query_id"]].append(c)
    qs = [q for q in qs if cand_all.get(q["query_id"])]                                  # queries that still have unlabelled pairs
    if a.scope == "pilot": qs = [q for q in qs if q["wave"] == 1][: a.pilot_n]          # pilot = first N queries of wave 1
    elif a.scope in ("wave1", "wave2"): qs = [q for q in qs if q["wave"] == int(a.scope[-1])]
    qc = {c["query_id"]: c for c in read_jsonl(a.qcards)}; by_q = cand_all
    sheets, key, n = defaultdict(list), [], 0
    for i, q in enumerate(qs):
        rows = by_q[q["query_id"]][:]; rnd.shuffle(rows); rows = rows[: a.max_pairs] if a.max_pairs else rows; primary = ann[i % len(ann)]
        dual_ids = (set(range(len(rows))) if i < a.dual_first else set(rnd.sample(range(len(rows)), int(round(len(rows) * a.dual_share))))) if len(ann) > 1 else set()
        for j, r in enumerate(rows):
            n += 1; pid = f"{out.name}-P{n:05d}"; c, k = r["card"], qc[q["query_id"]]
            row = [pid, q["query_id"], k["case_type"], k["year"], "; ".join(k["statutes"]), k["facts_snippet"], c["case_type"], c["year"], c["division"],
                   "; ".join(c["statutes"]), c["short_description"], c["facts_snippet"], c["operative_order"], "", ""]
            who = [primary] + ([ann[(i + 1) % len(ann)]] if j in dual_ids else [])
            for w in who: sheets[w].append(row)
            key.append({"pair_id": pid, "query_id": q["query_id"], "doc_id": r["doc_id"], "source": r["source"], "rank_bm25": r["rank_bm25"], "rank_dense": r["rank_dense"], "annotators": who})
    for w, rows in sheets.items():
        with open(out / f"sheet_{w}.csv", "w", newline="", encoding="utf-8-sig") as f:
            cw = csv.writer(f); cw.writerow(["LABEL GUIDE: 0 not relevant | 1 topically related | 2 same legal issue | 3 directly on point (DRAFT)"] + [""] * (len(COLS) - 1)); cw.writerow(COLS); cw.writerows(rows)
        try:
            import openpyxl; wb = openpyxl.Workbook(); ws = wb.active; ws.append(COLS); [ws.append(r) for r in rows]; wb.save(out / f"sheet_{w}.xlsx")
        except ImportError: pass
    write_jsonl(out / "pair_key.jsonl", key)
    print(f"{len(qs)} queries | {n} pairs | rows per annotator {({w: len(r) for w, r in sheets.items()})} | dual rows {sum(len(k['annotators']) > 1 for k in key)} -> {out}")
if __name__ == "__main__": main()
