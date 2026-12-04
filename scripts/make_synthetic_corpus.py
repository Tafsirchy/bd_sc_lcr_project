#!/usr/bin/env python3
"""make_synthetic_corpus.py - TEST HELPER. Builds a fake corpus_raw.jsonl shaped like `bd_sc_pipeline.py build` output.
Everything is invented (no real case, no real person). Used only to test the scripts.
  python make_synthetic_corpus.py --n 360 --out test_data/corpus_raw.jsonl
"""
import argparse, random
from lcr_common import write_jsonl, DOMAINS

ISSUES = {  # domain -> list of (case_type, vocabulary)
 "Criminal": [("Criminal Appeal(H)", "murder accused prosecution witness conviction sentence penal homicide"), ("Criminal Misc", "bail custody accused bond arrest remand")],
 "Constitutional/Writ": [("Writ Petition", "writ fundamental rights article respondent authority service promotion"), ("Writ Petition", "writ land acquisition possession compensation authority notice")],
 "Civil": [("Civil Revision", "suit partition plaintiff defendant title possession deed"), ("First Appeal", "money decree contract plaintiff defendant damages agreement")],
 "Commercial & IP": [("Company Matter", "company shareholder director winding liquidation creditor"), ("Trademark Appeal", "trademark mark registration deceptive similarity goodwill")],
 "Tax & Revenue": [("Income Tax Reference", "assessment income tax assessee commissioner deduction return")],
 "Administrative & Misc": [("Contempt Petition", "contempt order disobedience alleged contemnor undertaking")],
}
FILL = "the court considered the submissions of the learned advocates and examined the record and the documents placed before it in detail".split()
def make(n, seed):
    rnd = random.Random(seed); docs = []; hcd = []
    for i in range(n):
        dom = rnd.choice(DOMAINS); ct, vocab = rnd.choice(ISSUES[dom]); vocab = vocab.split()
        year = rnd.choice([1998, 2004, 2008, 2011, 2014, 2017, 2019, 2021, 2023, 2024])
        div = "AD" if rnd.random() < 0.12 and hcd else "HCD"
        short = rnd.random() < 0.06; ocr = rnd.random() < 0.03; lang = "bn" if rnd.random() < 0.03 else "en"
        nwords = 60 if short else rnd.randint(700, 1100)
        body = " ".join(rnd.choice(vocab) if rnd.random() < .35 else rnd.choice(FILL) for _ in range(nwords))
        cite = "42 DLR (AD) (1990) 216"; stat = "section 302 of the Penal Code, 1860"
        hdr = "IN THE SUPREME COURT OF BANGLADESH\nHIGH COURT DIVISION\nPresent: Mr. Justice A B Khan And Mr. Justice C D Rahman\nJudgment on 10.03.%d\n" % year
        pre = "The petitioner states that the dispute began long ago and the matter is pending for hearing before this bench in the present form. "
        text = hdr + pre + body[:len(body)//2] + " relied on " + cite + " and " + stat + ". " + body[len(body)//2:] + " In the result the Rule is made absolute. The appeal is dismissed."
        s = text.index(cite); s2 = text.index(stat)
        no = rnd.randint(1, 900)
        r = {"doc_id": f"{div.lower()}-{i:010d}", "division": div, "kind": "judgments", "case_type": ct, "case_no": no, "case_year": year,
             "case_year_valid": True, "tn_flag": False, "appeal_from": None, "domain": dom, "domain_confidence": "high",
             "judgment_date": f"{year}-03-10", "judgment_date_source": "text", "decade_basis": "judgment_date",
             "bench": ["Justice A B Khan", "Justice C D Rahman"], "language_tag": lang, "needs_ocr": ocr, "n_pages": 8,
             "word_count": len(text.split()), "short_disposal": short,
             "citations": [{"raw": cite, "norm": "42 DLR (AD) [1990] 216", "start": s, "end": s + len(cite)}],
             "statutes": [{"unit": "section", "number": "302", "act": "Penal Code, 1860", "start": s2, "end": s2 + len(stat)}],
             "text": text, "short_description": "Disposed of" if short else "The petitioner challenges the order; held that the authority acted without jurisdiction in the matter.",
             "parties_raw": "A Fake Name Vs. The State", "contains_pii": False}
        if div == "HCD": hcd.append(r)
        else:
            p = rnd.choice(hcd); r["case_type"] = "Civil Appeal"; r["domain"] = "Civil"
            r["appeal_from"] = {"court": "High Court Division", "case_type": p["case_type"], "no": p["case_no"], "year": p["case_year"]}
            r["case_year"] = p["case_year"] + 2; r["judgment_date"] = f'{p["case_year"]+2}-06-01'
            r["text"] = p["text"].replace("Judgment on 10.03.%d" % p["case_year"], "Judgment on 01.06.%d" % r["case_year"]); r["word_count"] = len(r["text"].split())
            r["citations"] = []; r["statutes"] = []
        docs.append(r)
    return docs
if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--n", type=int, default=360); ap.add_argument("--seed", type=int, default=7); ap.add_argument("--out", required=True)
    a = ap.parse_args(); d = make(a.n, a.seed); write_jsonl(a.out, d); print(f"wrote {len(d)} synthetic docs -> {a.out}")
