#!/usr/bin/env python3
"""import_qrels.py - Phase 9/10/11. Filled sheets -> qrels.tsv (the ground truth).
final_label rule: 1 annotator -> that label | 2 annotators equal -> that | differ by 1 -> --gap1 {lower,upper} (default lower, ASSUMED: confirm with legal faculty)
                  | differ by >1 -> needs adjudication (adjudication_todo.csv); give the adjudicator's labels back with --adjudication file (pair_id,label)
Input : annotation/*/sheet_*.csv (label column filled), pair_key.jsonl        Output: qrels.tsv, adjudication_todo.csv, import_report.json
CLI   : python import_qrels.py --sheets "annotation/pilot/sheet_*.csv" --key annotation/pilot/pair_key.jsonl --out working/qrels_pilot.tsv
Pairs not in qrels = UNJUDGED = treated as non-relevant at evaluation (TREC convention); report judged@10.
"""
import argparse, csv, glob, json, re
from collections import defaultdict
from pathlib import Path
from lcr_common import read_jsonl

def read_sheet(path):
    name = re.search(r"sheet_(.+)\.csv", Path(path).name).group(1); rows = []
    with open(path, encoding="utf-8-sig", newline="") as f:
        r = csv.reader(f); next(r); hdr = next(r); li = [i for i, h in enumerate(hdr) if h.startswith("label")][0]
        for row in r:
            if len(row) > li: rows.append((row[0], name, row[li].strip()))
    return rows

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sheets", required=True); ap.add_argument("--key", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--gap1", default="lower", choices=["lower", "upper"]); ap.add_argument("--adjudication"); ap.add_argument("--basis", default="human")
    a = ap.parse_args(); key = {k["pair_id"]: k for k in read_jsonl(a.key)}; lab = defaultdict(dict); problems = []
    for p in sorted(glob.glob(a.sheets)):
        for pid, who, v in read_sheet(p):
            if pid not in key: problems.append(f"unknown pair {pid} in {p}"); continue
            if v == "": problems.append(f"missing label {pid} ({who})"); continue
            if not re.fullmatch(r"[0-3]", v): problems.append(f"bad label '{v}' {pid} ({who})"); continue
            lab[pid][who] = int(v)
    adj = {}
    if a.adjudication:
        with open(a.adjudication, encoding="utf-8-sig") as f: adj = {r["pair_id"]: int(r["label"]) for r in csv.DictReader(f)}
    rows, todo = [], []
    for pid, d in lab.items():
        who = sorted(d); l1 = d[who[0]]; l2 = d[who[1]] if len(who) > 1 else ""
        if len(who) == 1 or l1 == l2: fin = l1
        elif abs(l1 - l2) == 1: fin = min(l1, l2) if a.gap1 == "lower" else max(l1, l2)
        elif pid in adj: fin = adj[pid]
        else: todo.append([pid, key[pid]["query_id"], key[pid]["doc_id"], l1, l2]); continue
        rows.append([key[pid]["query_id"], key[pid]["doc_id"], fin, l1, l2, fin, a.basis])
    rows.sort()
    with open(a.out, "w", encoding="utf-8", newline="") as f:
        f.write("query_id\tdoc_id\tlabel\tannotator_1\tannotator_2\tfinal_label\tbasis\n"); [f.write("\t".join(map(str, r)) + "\n") for r in rows]
    td = Path(a.out).with_name("adjudication_todo.csv")
    with open(td, "w", newline="", encoding="utf-8") as f: w = csv.writer(f); w.writerow(["pair_id", "query_id", "doc_id", "label_1", "label_2", "label"]); w.writerows(todo)
    rep = {"labelled_pairs": len(lab), "qrels_rows": len(rows), "dual_pairs": sum(len(d) > 1 for d in lab.values()), "need_adjudication": len(todo), "problems": problems[:20], "n_problems": len(problems)}
    json.dump(rep, open(Path(a.out).with_name("import_report.json"), "w"), indent=1); print(rep)
if __name__ == "__main__": main()
