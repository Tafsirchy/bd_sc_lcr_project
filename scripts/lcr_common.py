"""lcr_common.py - tiny shared helpers for the LCR scripts (not a pipeline step)."""
import json, re, hashlib
from pathlib import Path

DOMAINS = ["Criminal", "Constitutional/Writ", "Civil", "Commercial & IP", "Tax & Revenue", "Administrative & Misc"]
DEFAULT_QUOTA = {"Criminal": 40, "Civil": 40, "Constitutional/Writ": 50, "Commercial & IP": 30,
                 "Tax & Revenue": 20, "Administrative & Misc": 20}          # v4 A4 (provisional)
BINS = ["pre-2010", "2010-2019", "2020-2026"]

def read_jsonl(p):
    with open(p, encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]

def write_jsonl(p, rows):
    Path(p).parent.mkdir(parents=True, exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        for r in rows: f.write(json.dumps(r, ensure_ascii=False) + "\n")

def parse_quota(s):
    if not s: return dict(DEFAULT_QUOTA)
    return {k.strip(): int(v) for k, v in (x.split("=") for x in s.split(","))}

def rec_year(r):
    if r.get("judgment_date"): return int(r["judgment_date"][:4])
    if r.get("case_year_valid") and r.get("case_year"): return int(r["case_year"])
    return None

def bin_of_year(y):
    return None if y is None else ("pre-2010" if y < 2010 else "2010-2019" if y < 2020 else "2020-2026")

def query_date(r):      # query: latest plausible date -> candidates must be earlier
    return r.get("judgment_date") or (f'{r["case_year"]}-12-31' if r.get("case_year") else None)

def cand_date(r):       # candidate: earliest plausible date
    return r.get("judgment_date") or (f'{r["case_year"]}-01-01' if r.get("case_year") else None)

_n = lambda s: re.sub(r"[^a-z0-9]", "", (s or "").lower())
def litigation_key(r):
    """Same dispute = HCD judgment + the AD appeal that arose from it."""
    af = r.get("appeal_from")
    if af and str(af.get("court", "")).lower().startswith("high court"):
        return ("HCD", _n(af.get("case_type")), af.get("no"), af.get("year"))
    return (r.get("division"), _n(r.get("case_type")), r.get("case_no"), r.get("case_year"))

TOKEN = re.compile(r"[\w\u0980-\u09FF]+", re.U)
STOP = set("the of and to in a is that for was be by on with as are this it at which from or an has have had not but his her their its been were would shall may under any such".split())
def tokenize(t): return [w for w in TOKEN.findall((t or "").lower()) if w not in STOP and len(w) > 1]

def rrf(rank_lists, k=60, top=None):
    sc = {}
    for lst in rank_lists:
        for r, d in enumerate(lst, 1): sc[d] = sc.get(d, 0.0) + 1.0 / (k + r)
    order = sorted(sc, key=sc.get, reverse=True)
    return (order if top is None else order[:top]), sc

HEAD = re.compile(r"(?i)^(in the supreme court|high court division|appellate division|present\s*:|before\s*:|mr\.?\s+justice|madam justice|heard on|judgm?ent on|date of judg|civil|criminal|writ|first appeal|second appeal|\(.*jurisdiction\)|\.\.\.|-?versus-?|vs\.?)")
def body_text(text, min_words=10):
    """Heuristic: drop leading header lines until the first prose-like line."""
    lines = (text or "").split("\n")
    for i, l in enumerate(lines):
        if len(l.split()) >= min_words and not HEAD.match(l.strip()):
            return "\n".join(lines[i:]).strip()
    return (text or "").strip()

def remove_spans(text, spans):
    for s, e in sorted(spans, reverse=True): text = text[:s] + " " + text[e:]
    return text
