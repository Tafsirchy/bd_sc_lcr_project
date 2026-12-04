#!/usr/bin/env python3
"""index_dense.py - Phase 6. Chunked dense index (330-word window, stride 230) + MaxP search. Exact flat inner-product search.
Embedders:  --embedder bge-m3 (BAAI/bge-m3 via sentence-transformers; needs internet/GPU)   --embedder stub (hashing bag-of-words, TEST ONLY)
Input : working/corpus_raw.jsonl     Output: working/dense/emb.npy, owner.json (+ dense.faiss if faiss installed)
CLI   : python index_dense.py --corpus working/corpus_raw.jsonl --out-dir working/dense --embedder bge-m3 --batch 32
        python index_dense.py --out-dir working/dense --embedder bge-m3 --query "land acquisition compensation" --k 5     (smoke search)
"""
import argparse, hashlib, json
from pathlib import Path
import numpy as np
from lcr_common import read_jsonl, tokenize

def chunks(text, size=330, stride=230):
    w = (text or "").split(); i = 0
    while True:
        yield " ".join(w[i:i + size])
        i += stride
        if i >= len(w): break

class StubEmbedder:                      # deterministic; NOT a semantic model
    dim = 256
    def encode(self, texts, batch_size=32, normalize_embeddings=True, show_progress_bar=False):
        out = np.zeros((len(texts), self.dim), dtype="float32")
        for i, t in enumerate(texts):
            for w in tokenize(t): out[i, int(hashlib.md5(w.encode()).hexdigest(), 16) % self.dim] += 1
        n = np.linalg.norm(out, axis=1, keepdims=True); n[n == 0] = 1; return out / n

def get_embedder(name):
    if name == "stub": return StubEmbedder()
    from sentence_transformers import SentenceTransformer           # NOT TESTED in sandbox (no weights/internet)
    m = SentenceTransformer("BAAI/bge-m3" if name == "bge-m3" else name); m.max_seq_length = 512; return m

class DenseIndex:
    def __init__(self, emb, owner, embedder): self.emb, self.owner, self.embedder = emb, owner, embedder
    @classmethod
    def build(cls, docs, embedder, batch=32, size=330, stride=230):
        texts, owner = [], []
        for d in docs:
            for c in chunks(d["text"], size, stride): texts.append(c); owner.append(d["doc_id"])
        emb = np.asarray(embedder.encode(texts, batch_size=batch, normalize_embeddings=True, show_progress_bar=False), dtype="float32")
        return cls(emb, owner, embedder)
    def save(self, d):
        d = Path(d); d.mkdir(parents=True, exist_ok=True); np.save(d / "emb.npy", self.emb); json.dump(self.owner, open(d / "owner.json", "w"))
        try:
            import faiss; ix = faiss.IndexFlatIP(self.emb.shape[1]); ix.add(self.emb); faiss.write_index(ix, str(d / "dense.faiss")); print("faiss index written")
        except ImportError: print("faiss not installed: numpy exact search used instead (same result)")
    @classmethod
    def load(cls, d, embedder): return cls(np.load(Path(d) / "emb.npy"), json.load(open(Path(d) / "owner.json")), embedder)
    def search(self, text, k_docs=100, k_chunks=400, exclude=()):
        q = np.asarray(self.embedder.encode([text], normalize_embeddings=True), dtype="float32")[0]
        sims = self.emb @ q; top = np.argpartition(-sims, min(k_chunks, len(sims) - 1))[:k_chunks]
        best, ex = {}, set(exclude)
        for i in top[np.argsort(-sims[top])]:
            o = self.owner[i]
            if o not in ex and o not in best: best[o] = float(sims[i])      # first hit = max chunk (MaxP)
        return sorted(best.items(), key=lambda x: -x[1])[:k_docs]

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--corpus"); ap.add_argument("--out-dir", required=True); ap.add_argument("--embedder", default="bge-m3")
    ap.add_argument("--batch", type=int, default=32); ap.add_argument("--query"); ap.add_argument("--k", type=int, default=5)
    a = ap.parse_args(); e = get_embedder(a.embedder)
    if a.corpus:
        ix = DenseIndex.build(read_jsonl(a.corpus), e, a.batch); ix.save(a.out_dir); print(f"{len(ix.owner)} chunks from {len(set(ix.owner))} docs -> {a.out_dir}")
    if a.query:
        for d, s in DenseIndex.load(a.out_dir, e).search(a.query, a.k): print(f"{d}\t{s:.3f}")
if __name__ == "__main__": main()
