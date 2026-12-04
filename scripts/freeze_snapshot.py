#!/usr/bin/env python3
"""freeze_snapshot.py - Phase 3. Writes snapshot.json: counts, crawl_ts range, sha256 of the corpus file, script version hash. Do this once the corpus is final;
later site uploads must NOT change your corpus - cite this snapshot in the thesis.
CLI   : python freeze_snapshot.py --corpus working/corpus_raw.jsonl --script bd_sc_pipeline.py --out snapshot/snapshot.json
"""
import argparse, hashlib, json
from collections import Counter
from pathlib import Path
from lcr_common import read_jsonl

def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--corpus", required=True); ap.add_argument("--script"); ap.add_argument("--out", required=True)
    a = ap.parse_args(); C = read_jsonl(a.corpus); ts = sorted(r.get("crawl_ts") or "" for r in C)
    snap = {"n_docs": len(C), "by_division": dict(Counter(r["division"] for r in C)), "crawl_ts_first": ts[0], "crawl_ts_last": ts[-1], "corpus_sha256": sha(a.corpus),
            "script_sha256": sha(a.script) if a.script else None}
    Path(a.out).parent.mkdir(parents=True, exist_ok=True); json.dump(snap, open(a.out, "w"), indent=1); print(json.dumps(snap, indent=1))
if __name__ == "__main__": main()
