#!/usr/bin/env python3
"""redaction_check.py - Phase 15 automatic residual check (NOT a substitute for the manual audit of 100 cases).
For every doc: party-name seeds (from the private raw parties_raw) and phone/NID-like numbers must NOT appear in the redacted text.
CLI   : python redaction_check.py --raw working/corpus_raw.jsonl --redacted working/corpus_redacted.jsonl --sample-out reports/redaction_manual_audit.csv --n 100
Output: residual leak count + a CSV of 100 random redacted docs (first 120 words) for the manual read-through by you / advisor.
"""
import argparse, csv, random, re, sys
from pathlib import Path
from lcr_common import read_jsonl
sys.path.insert(0, str(Path(__file__).with_name("bd_sc_pipeline.py").parent))
import importlib.util
spec = importlib.util.spec_from_file_location("pipe", str(Path(__file__).resolve().parent / "bd_sc_pipeline.py")); pipe = importlib.util.module_from_spec(spec); spec.loader.exec_module(pipe)

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--raw", required=True); ap.add_argument("--redacted", required=True); ap.add_argument("--sample-out"); ap.add_argument("--n", type=int, default=100)
    a = ap.parse_args(); raw = {r["doc_id"]: r for r in read_jsonl(a.raw)}; red = read_jsonl(a.redacted); leaks = []
    for r in red:
        o = raw[r["doc_id"]]; t = r["text"]
        for name in pipe.party_seeds(o.get("parties_raw")):
            if re.search(r"(?<!\w)" + re.escape(name) + r"(?!\w)", t, re.I): leaks.append((r["doc_id"], "party_name", name))
        for m in pipe.PHONE.finditer(t): leaks.append((r["doc_id"], "phone_like", m.group(0)))
    print(f"docs checked {len(red)} | residual leaks {len(leaks)} (party names + phone-like numbers) | redacted flag set: {sum(bool(r.get('redacted')) for r in red)}")
    for x in leaks[:10]: print("  LEAK", x)
    if a.sample_out:
        with open(a.sample_out, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f); w.writerow(["doc_id", "first_120_words_redacted", "leak_seen (y/n)"])
            for r in random.Random(1).sample(red, min(a.n, len(red))): w.writerow([r["doc_id"], " ".join(r["text"].split()[:120]), ""])
        print("manual audit sample ->", a.sample_out)
if __name__ == "__main__": main()
