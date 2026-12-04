#!/usr/bin/env python3
"""make_datasheet.py - Phase 15. Fills DATASHEET.md (Datasheets-for-Datasets style) from the real files. License/redaction/ethics lines stay as
'<DECISION PENDING>' unless you pass them - they need supervisor/legal-advisor confirmation, this script never decides them.
CLI   : python make_datasheet.py --corpus working/corpus_raw.jsonl --queries working/queries.jsonl --qrels working/qrels.tsv --agreement working/agreement_pilot.json \
            --out dataset/DATASHEET.md [--license "CC BY-SA 4.0"] [--redaction "policy_v1 (advisor approved <date>)"]
"""
import argparse, json
from collections import Counter
from lcr_common import *

def main():
    ap = argparse.ArgumentParser()
    for k in ("corpus", "queries", "qrels", "out"): ap.add_argument("--" + k, required=True)
    ap.add_argument("--agreement"); ap.add_argument("--license", default="<DECISION PENDING: advisor + site terms>"); ap.add_argument("--redaction", default="<DECISION PENDING: legal advisor matrix>")
    a = ap.parse_args(); C = read_jsonl(a.corpus); Q = read_jsonl(a.queries); n = 0; lab = Counter()
    with open(a.qrels, encoding="utf-8") as f:
        next(f)
        for l in f: n += 1; lab[l.split("\t")[5]] += 1
    ag = json.load(open(a.agreement)) if a.agreement else {}; ts = sorted(r.get("crawl_ts") or "" for r in C)
    c = lambda fn, rows: ", ".join(f"{k}: {v}" for k, v in sorted(Counter(fn(r) for r in rows).items(), key=lambda x: str(x[0])))
    md = f"""# DATASHEET - BD Supreme Court Legal Case Retrieval (LCR) dataset

## Motivation
Benchmark for precedent retrieval over Bangladesh Supreme Court judgments (AD + HCD). Thesis26. No verdict prediction.

## Composition
- Corpus: {len(C)} judgments. Division: {c(lambda r: r['division'], C)}
- Domain (rule-based from case type): {c(lambda r: r['domain'], C)}
- Decade bin (judgment_date > filename date > case_year): {c(lambda r: bin_of_year(rec_year(r)) or 'unknown', C)}
- Language tag: {c(lambda r: r.get('language_tag'), C)} | needs_ocr: {sum(bool(r.get('needs_ocr')) for r in C)} | short_disposal flagged: {sum(bool(r.get('short_disposal')) for r in C)}
- Queries: {len(Q)} ({c(lambda q: q['domain'], Q)}); waves: {c(lambda q: q['wave'], Q)}
- Relevance labels (qrels): {n} rows. Final-label distribution: {dict(sorted(lab.items()))}. Unjudged pairs are treated as non-relevant.

## Collection process
Source: supremecourt.gov.bd official judgment lists (type_id=5), crawled with bd_sc_pipeline.py. Crawl timestamps: {ts[0] or 'n/a'} .. {ts[-1] or 'n/a'}. Frozen snapshot; sha256 in download manifest.

## Annotation process
0-3 scale (0 not relevant, 1 topically related, 2 same legal issue, 3 directly on point; DRAFT rubric, final after legal-faculty calibration).
Agreement (dual-annotated pairs): {json.dumps({k: ag[k] for k in ('n_dual_pairs', 'qwk', 'qwk_ci95', 'krippendorff_alpha_ordinal', 'exact_agreement', 'within_1') if k in ag}) if ag else 'not yet measured'}.
Annotators/LLM-triage: <FILL: number of annotators; LLM triage only if supervisor approved>.

## Redaction / personal data
Policy: {a.redaction}. Listing 'Parties' column and judgment text contain personal data; raw files are private until a policy is applied.

## Known limitations
Pool built from BM25 + dense (+RRF) so labels favour these systems (pooling bias); unjudged = non-relevant; judged@10 reported. Domain = case type (procedural), not legal subject.
Dates: judgment date parsed from text by heuristics; some fall back to case-number year. OCR/Bengali coverage limited. Site changes weekly.

## License / terms of use
{a.license}
"""
    open(a.out, "w", encoding="utf-8").write(md); print("datasheet ->", a.out)
if __name__ == "__main__": main()
