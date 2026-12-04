#!/usr/bin/env python3
"""index_bm25.py - Phase 6. Language-wise BM25 (own small implementation, same formula as rank_bm25 BM25Okapi variant with idf floor).
Index key: 'bn' for Bengali/mixed judgments, 'en' for the rest. A query is searched in its own language index.
Input : working/corpus_raw.jsonl        Output: working/bm25.pkl
CLI   : python index_bm25.py --corpus working/corpus_raw.jsonl --out working/bm25.pkl
        python index_bm25.py --index working/bm25.pkl --query "writ petition land acquisition compensation" --k 5   (smoke search)
"""
import argparse, math, pickle
from collections import Counter, defaultdict
from lcr_common import read_jsonl, tokenize

class BM25:
    def __init__(self, k1=1.5, b=0.75): self.k1, self.b = k1, b
    def fit(self, ids, texts):
        self.ids, self.post, self.len = ids, defaultdict(list), []
        for i, t in enumerate(texts):
            tf = Counter(tokenize(t)); self.len.append(sum(tf.values()))
            for w, c in tf.items(): self.post[w].append((i, c))
        self.avg = sum(self.len) / max(len(self.len), 1); N = len(ids)
        self.idf = {w: max(math.log(1 + (N - len(p) + .5) / (len(p) + .5)), 1e-6) for w, p in self.post.items()}
        self.post = dict(self.post); return self
    def search(self, text, k=100, exclude=()):
        sc = defaultdict(float)
        for w in set(tokenize(text)):
            for i, c in self.post.get(w, ()):
                sc[i] += self.idf[w] * c * (self.k1 + 1) / (c + self.k1 * (1 - self.b + self.b * self.len[i] / self.avg))
        ex = set(exclude); out = [(self.ids[i], s) for i, s in sc.items() if self.ids[i] not in ex]
        return sorted(out, key=lambda x: -x[1])[:k]

class LangBM25:
    def __init__(self): self.idx = {}
    @staticmethod
    def lang_key(tag): return "bn" if tag in ("bn", "mixed") else "en"
    def fit(self, docs):
        g = {"en": ([], []), "bn": ([], [])}
        for d in docs: k = self.lang_key(d.get("language_tag")); g[k][0].append(d["doc_id"]); g[k][1].append(d["text"])
        self.idx = {k: BM25().fit(*v) for k, v in g.items() if v[0]}; return self
    def search(self, text, lang="en", k=100, exclude=()):
        return self.idx[self.lang_key(lang)].search(text, k, exclude) if self.lang_key(lang) in self.idx else []

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--corpus"); ap.add_argument("--out"); ap.add_argument("--index"); ap.add_argument("--query"); ap.add_argument("--k", type=int, default=5)
    a = ap.parse_args()
    if a.corpus:
        import index_bm25 as me                      # so the pickle refers to 'index_bm25.LangBM25', not '__main__'
        m = me.LangBM25().fit(read_jsonl(a.corpus)); pickle.dump(m, open(a.out, "wb"))
        print({k: len(v.ids) for k, v in m.idx.items()}, "docs indexed ->", a.out)
    if a.index and a.query:
        for d, s in pickle.load(open(a.index, "rb")).search(a.query, "en", a.k): print(f"{d}\t{s:.3f}")
if __name__ == "__main__": main()
