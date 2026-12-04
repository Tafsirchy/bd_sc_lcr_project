#!/usr/bin/env python3
"""finetune.py - Phase 13 (RQ2 L2/L3). Builds (query, positive, hard-negative) triplets from TRAIN queries only and fine-tunes a bi-encoder
with MultipleNegativesRankingLoss.  --dry-run builds triplets + leakage check only (no model, runs anywhere).
Positive = label >= 2 judged doc | hard negative = label 0 judged doc of the same query | text = query_text / doc lead (first --doc-words words after header)
Leakage guard: no doc that is a dev/test query, or sits in the same litigation as one, is ever used as positive/negative.
CLI   : python finetune.py --corpus working/corpus_raw.jsonl --queries working/queries.jsonl --qrels working/qrels.tsv --splits working/splits.json \
            --out-dir models/bge_bd --base BAAI/bge-base-en-v1.5 --epochs 2 --dry-run
STATUS: triplet building + leakage check TESTED (synthetic). Actual training NOT TESTED (needs sentence-transformers, GPU, model download).
"""
import argparse, json, random
from pathlib import Path
from lcr_common import *
from evaluate import load_qrels

def build(corpus, queries, qrels, splits, doc_words=350, seed=42, max_train_queries=0):
    rnd = random.Random(seed); by = {r["doc_id"]: r for r in corpus}; sp = splits["split"]
    banned_lit = {litigation_key(by[q["doc_id"]]) for q in queries if sp.get(q["query_id"]) in ("dev", "test")}
    banned = {r["doc_id"] for r in corpus if litigation_key(r) in banned_lit}
    lead = lambda r: " ".join(body_text(r["text"]).split()[:doc_words]); trip = []
    train_q = [q for q in queries if sp.get(q["query_id"]) == "train"]
    if max_train_queries: train_q = random.Random(seed).sample(train_q, min(max_train_queries, len(train_q)))      # few-shot learning curve (k = 10, 25, 50, 70 ...)
    for q in train_q:
        rel = qrels.get(q["query_id"], {}); pos = [d for d, l in rel.items() if l >= 2 and d not in banned]; neg = [d for d, l in rel.items() if l == 0 and d not in banned]
        for p in pos:
            n = rnd.choice(neg) if neg else rnd.choice([d for d in by if d not in banned and d not in rel and d != q["doc_id"]])
            trip.append({"query_id": q["query_id"], "query": q["query_text"], "positive": lead(by[p]), "negative": lead(by[n]), "pos_id": p, "neg_id": n})
    return trip, banned

def main():
    ap = argparse.ArgumentParser()
    for k in ("corpus", "queries", "qrels", "splits"): ap.add_argument("--" + k, required=not any(x == "--triplets-file" for x in __import__("sys").argv))
    ap.add_argument("--out-dir", required=True); ap.add_argument("--base", default="BAAI/bge-base-en-v1.5"); ap.add_argument("--epochs", type=int, default=2)
    ap.add_argument("--batch", type=int, default=32); ap.add_argument("--lr", type=float, default=2e-5); ap.add_argument("--dry-run", action="store_true"); ap.add_argument("--max-train-queries", type=int, default=0, help="L3 learning curve: use only k train queries")
    ap.add_argument("--triplets-file", help="L2: train on an external triplets jsonl (query, positive, negative), e.g. converted IL-PCR; skips the BD build")
    a = ap.parse_args()
    if a.triplets_file: trip, banned = read_jsonl(a.triplets_file), set()
    else: trip, banned = build(read_jsonl(a.corpus), read_jsonl(a.queries), load_qrels(a.qrels), json.load(open(a.splits)), max_train_queries=a.max_train_queries)
    leak = [t for t in trip if t.get("pos_id") in banned or t.get("neg_id") in banned]
    Path(a.out_dir).mkdir(parents=True, exist_ok=True); write_jsonl(Path(a.out_dir) / "triplets.jsonl", trip)
    print(f"triplets {len(trip)} from {len({t['query_id'] for t in trip})} train queries | banned docs {len(banned)} | leakage violations {len(leak)} (must be 0)")
    if a.dry_run: return
    from sentence_transformers import SentenceTransformer, InputExample, losses            # NOT TESTED
    from torch.utils.data import DataLoader
    m = SentenceTransformer(a.base); m.max_seq_length = 512
    dl = DataLoader([InputExample(texts=[t["query"], t["positive"], t["negative"]]) for t in trip], shuffle=True, batch_size=a.batch)
    m.fit(train_objectives=[(dl, losses.MultipleNegativesRankingLoss(m))], epochs=a.epochs, warmup_steps=100, optimizer_params={"lr": a.lr}, output_path=str(Path(a.out_dir) / "model"))
if __name__ == "__main__": main()
