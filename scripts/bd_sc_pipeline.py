#!/usr/bin/env python3
"""
bd_sc_pipeline.py  -  ONE merged script for the BD Supreme Court LCR thesis.

Replaces crawl_metadata.py + download_pdfs.py + sample_by_category.py and the
extraction / structuring / stats steps from the older guides.

Site facts verified on 11 Oct 2026 (official menu links of supremecourt.gov.bd):
  div_id=1 -> Appellate Division (AD)      div_id=2 -> High Court Division (HCD)
  type_id=5 -> Judgments                   type_id=4 -> Orders
  50 rows per page, offset parameter: start=0,50,100,...
  The "Next"/page links on the site DROP type_id, so this script always sends
  type_id itself and 'probe' checks that the list did not silently switch.

Sub-commands (run in this order):
  probe     quick live check: first rows, total pages, type_id trap test
  crawl     listing pages -> metadata JSONL
  download  metadata JSONL -> PDFs + download manifest (resumable)
  extract   PDFs -> one text JSON per case (pdfplumber, flags needs_ocr)
  build     metadata + text -> corpus_raw.jsonl (structured, citations, dates)
  stats     domain x decade tables (CSV) + warnings for thin strata
  redact    OPTIONAL, policy driven. Default policy = change nothing.

Examples:
  python bd_sc_pipeline.py probe    --div hcd --kind judgments
  python bd_sc_pipeline.py crawl    --div hcd --kind judgments --out raw_metadata/hcd_judgments.jsonl
  python bd_sc_pipeline.py crawl    --div ad  --kind judgments --out raw_metadata/ad_judgments.jsonl
  python bd_sc_pipeline.py download --meta raw_metadata/hcd_judgments.jsonl --out-dir raw_pdfs/hcd
  python bd_sc_pipeline.py extract  --pdf-dir raw_pdfs --out-dir working/text
  python bd_sc_pipeline.py build    --meta raw_metadata/*.jsonl --text-dir working/text --out working/corpus_raw.jsonl
  python bd_sc_pipeline.py stats    --corpus working/corpus_raw.jsonl --out-dir reports
"""
import argparse, csv, glob, hashlib, json, os, re, sys, time, unicodedata
from collections import Counter, defaultdict
from datetime import date, datetime
from pathlib import Path
from urllib.parse import unquote, urlparse

BASE = "https://www.supremecourt.gov.bd/web/index.php"
DIV = {"ad": 1, "hcd": 2}
KIND = {"judgments": 5, "orders": 4}
PAGE_SIZE = 50
UA = "Mozilla/5.0 (academic-research crawler; contact: <your-email>) bd-sc-lcr-thesis"
DELAY = 1.5          # seconds between requests: do NOT lower (government server)

# --------------------------------------------------------------------------
# 1. Case types (dropdown vocabulary seen on the site) and 6-domain mapping
# --------------------------------------------------------------------------
CASE_TYPES = [
 "Letter of Administration Suit","Misc.","Violation Misc","Review Petition","Criminal Rule(Con A)",
 "Suo-Muto Rule (Original)","Criminal Misc (Suo-Muto) Rule","In re : Writ Petition","Death Reference",
 "Election Petition","Execution Case","Company Matter","Contempt Matter","Writ Petition","Customs Appeal",
 "Divorce Suit","Income Tax Reference","Merchant Shipping","Trademark Appeal","Trademark Application",
 "VAT Appeal","First Appeal","First Misc Appeal","Cross Objection","Transfer Appeal","Civil Rule",
 "Civil Revision","Civil Misc","Civil Order","Criminal Appeal(H)","Criminal Revision","Criminal Misc",
 "Jail Appeal(H)","Contempt Petition(H)","Suo-Muto Rule","Transfer Petiion","Admiralty Suit",
 "Arbitration Appeal","Arbitration Application","Cancellation of Design Petition","Second Appeal",
 "Second Misc Appeal","Civil Appeal","Civil Petition","Civil Misc Petition","Civil Review Petition",
 "Criminal Appeal(A)","Criminal Petition","Criminal Misc Petition","Criminal Review Petition",
 "Jail Petition","Jail Appeal(A)","Contempt Petition(A)","Criminal Rule","First Appeal Tender",
 "Jail Appeal Admission","Reference Application","Suo Muto","Govt. Appeal","First Misc Appeal Tender",
 "I.T.R.","Rule","In re","Nil","Contempt","AAT","Contempt Petition","Contempt Rule","Summary Suit",
 "Criminal Rule(Con)","Transferred Misc Case","Arbitration Rule","Suo-Muto Contempt Rule",
 "Bank Company Application","Family Matter","Civil Review","Criminal Revision (Suo-Muto)",
 "Govt. Criminal Appeal","In re : VC Writ Petition","VC Civil Rule","In re : VC F M A",
 "In-re VC Voilation Misc","Violation Case","Criminal Review Rule","Violation Misc. Rule",
 "VC Criminal Misc. Case","VC Contempt Petition (H)","VC Criminal Appeal","V.C.","Copy Right Appeal",
 "VAT Revision","In re : VC","VC Writ Petition","In re : VC F A","In re : VC Civil Revision",
 "VC Civil Revision","VC First Appeal","VC Criminal Revision","Bank Company Matter",
 "Industrial Design Appeal","Title Appeal","Civil Reference Case","Civil Case",
 "Cancellation of Trademark Petition","Departmental Case","Civil Rule (Contempt)",
 "Financial Institution","Tender","Suo-Moto Rule Contempt","Insurance Appeal",
 "Transfer Miscellaneous Case","Bankruptcy Appeal",
]
_norm = lambda s: re.sub(r"\s+", "", s).lower()
_TYPE_INDEX = sorted(((_norm(t), t) for t in CASE_TYPES), key=lambda x: -len(x[0]))

DOMAINS = ["Criminal", "Constitutional/Writ", "Civil", "Commercial & IP",
           "Tax & Revenue", "Administrative & Misc"]

def map_domain(ct):
    """Rule based. Returns (domain, confidence). Contempt/Review/Tender etc. are
    kept in Administrative & Misc on purpose (their parent domain is unknown from metadata)."""
    if not ct:
        return "Administrative & Misc", "low"
    n = ct.lower()
    if "contempt" in n or n.startswith(("suo", "review petition", "election", "aat", "departmental",
                                         "tender", "first appeal tender", "first misc appeal tender",
                                         "govt. appeal", "transfer", "violation", "in re", "rule",
                                         "misc.", "nil", "v.c.", "reference application")):
        if n in ("in re : writ petition", "in re : vc writ petition"):
            return "Constitutional/Writ", "high"
        if n.startswith("suo") and "criminal" in n:
            return "Criminal", "medium"
        low = n in ("nil", "rule", "misc.", "in re", "v.c.", "reference application", "govt. appeal")
        return "Administrative & Misc", "low" if low else "medium"
    if "writ" in n:
        return "Constitutional/Writ", "high"
    if any(k in n for k in ("criminal", "jail", "death reference")):
        return "Criminal", "high"
    if any(k in n for k in ("income tax", "i.t.r", "vat", "customs")):
        return "Tax & Revenue", "high"
    if any(k in n for k in ("company", "admiralty", "arbitration", "trademark", "design", "copy right",
                            "merchant shipping", "bankruptcy", "insurance", "financial institution")):
        return "Commercial & IP", "high"
    if any(k in n for k in ("civil", "first appeal", "first misc", "second", "cross objection",
                            "execution", "divorce", "family", "letter of administration",
                            "summary suit", "title appeal", "vc first", "in re : vc f")):
        return "Civil", "high"
    return "Administrative & Misc", "low"

# --------------------------------------------------------------------------
# 2. Listing page parsing
# --------------------------------------------------------------------------
def build_url_params(div, kind, start):
    p = {"page": "judgments.php", "menu": "00", "div_id": DIV[div], "type_id": KIND[kind], "start": start}
    return p

def http_get(params, session, tries=4):
    import requests
    for i in range(tries):
        try:
            r = session.get(BASE, params=params, timeout=40, headers={"User-Agent": UA})
            if r.status_code == 200 and r.text:
                return r.text
            print(f"  HTTP {r.status_code} (try {i+1})", file=sys.stderr)
        except Exception as e:                                   # noqa
            print(f"  error {e} (try {i+1})", file=sys.stderr)
        time.sleep(DELAY * (2 ** i))
    return None

def parse_concat_pages(s):
    """'123456789101112' -> 12 (page numbers rendered back to back)."""
    i, n = 0, 1
    while s.startswith(str(n), i):
        i += len(str(n)); n += 1
    return n - 1

def total_pages(soup):
    node = soup.find(string=re.compile(r"Page No", re.I))
    if not node:
        return 1
    holder = node.find_parent(["td", "div", "table"]) or node.parent
    nums = [int(a.get_text(strip=True)) for a in holder.find_all(["a", "span", "b"])
            if a.get_text(strip=True).isdigit()]
    if nums:
        return max(nums)
    txt = holder.get_text(" ", strip=True)
    m = re.search(r"Page No\.?\s*:?\s*([\d\s]+)", txt)
    return parse_concat_pages(re.sub(r"\s+", "", m.group(1))) if m else 1

MONTHS = {m: i for i, m in enumerate(["JAN","FEB","MAR","APR","MAY","JUN","JUL","AUG","SEP","OCT","NOV","DEC"], 1)}

def parse_uploaded(txt):
    m = re.search(r"Uploaded on\s*:\s*(\d{1,2})-([A-Z]{3})-(\d{2,4})", txt)
    if not m:
        return None
    d, mon, y = int(m.group(1)), MONTHS.get(m.group(2)), int(m.group(3))
    y += 2000 if y < 100 else 0
    return f"{y:04d}-{mon:02d}-{d:02d}" if mon else None

def _norm_type(raw):
    """Map free text like 'Writ Petition' / 'Criminal Revision' to the dropdown vocabulary."""
    n = _norm(raw or "")
    for key, name in _TYPE_INDEX:
        if n.startswith(key): return name
    return raw

def parse_case_cell(text):
    """'Writ Petition (TN) 3241/2216 (Writ Petition 3241/2216)' -> dict"""
    t = re.sub(r"\s+", " ", text).strip()
    tn = bool(re.search(r"\(\s*TN\s*\)", t[:60]))
    head = re.sub(r"\(\s*TN\s*\)", " ", t, count=1)
    head = re.sub(r"\s+", " ", head).strip()
    ct = None
    hn = _norm(head)
    for key, name in _TYPE_INDEX:
        if hn.startswith(key):
            ct = name
            # remove the consumed type text from head (char-wise walk, ignoring spaces)
            k, j = 0, 0
            while j < len(head) and k < len(key):
                if not head[j].isspace():
                    k += 1
                j += 1
            head = head[j:].strip()
            break
    m = re.match(r"^(\d+)?\s*/\s*(\d{4})\b", head)
    no, yr = (int(m.group(1)) if m and m.group(1) else None), (int(m.group(2)) if m else None)
    note = head[m.end():].strip(" ()") if m else head.strip(" ()")
    return {"case_type": ct, "case_no": no, "case_year": yr, "tn_flag": tn, "case_note": note}

APPEAL_FROM = re.compile(
    r"passed by\s+(?:the\s+)?(?P<court>High Court Division|this Division|Administrative Appellate Tribunal[^,]*?)"
    r"[^()]*?\bin\s+(?P<type>[A-Za-z .()\-]+?)\s*(?:No\.?|Nos\.?)\s*(?P<no>\d+)\s*(?:of|/)\s*(?P<year>\d{4})", re.I)

def parse_listing(html, div, kind, start):
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(html, "lxml")
    rows = []
    for a in soup.find_all("a", href=re.compile(r"/resources/documents/")):
        tr = a.find_parent("tr")
        if not tr:
            continue
        tds = tr.find_all("td")
        cell = a.find_parent("td")
        cell_txt = cell.get_text(" ", strip=True) if cell else a.get_text(" ", strip=True)
        pdf = a["href"].strip()
        if pdf.startswith("http://") or pdf.startswith("https://"):
            pass
        elif pdf.startswith("../"):
            pdf = "https://www.supremecourt.gov.bd/" + pdf.lstrip("./")
        elif pdf.startswith("/"):
            pdf = "https://www.supremecourt.gov.bd" + pdf
        else:
            pdf = "https://www.supremecourt.gov.bd/web/" + pdf
        link_txt = a.get_text(" ", strip=True)
        parties = tds[2].get_text(" ", strip=True) if len(tds) > 2 else ""
        desc = tds[3].get_text(" ", strip=True) if len(tds) > 3 else ""
        fname = unquote(Path(urlparse(pdf).path).name)
        rec = {
            "doc_id": f"{div}-{hashlib.sha1(pdf.encode()).hexdigest()[:10]}",
            "division": div.upper(), "kind": kind,
            "case_number_raw": link_txt,
            "uploaded_on": parse_uploaded(cell_txt),
            "parties_raw": parties,            # CONTAINS PERSONAL DATA - keep private
            "short_description": desc,
            "pdf_url": pdf, "pdf_filename": fname,
            "list_start": start,
        }
        rec.update(parse_case_cell(link_txt))
        m = APPEAL_FROM.search(link_txt)
        rec["appeal_from"] = ({"court": m.group("court").strip(), "case_type": m.group("type").strip(),
                               "no": int(m.group("no")), "year": int(m.group("year"))} if m else None)
        rows.append(rec)
    return rows, total_pages(soup)

# --------------------------------------------------------------------------
# 3. crawl / probe / download
# --------------------------------------------------------------------------
def cmd_probe(a):
    import requests
    s = requests.Session()
    print(f"PROBE div={a.div} kind={a.kind}")
    seen = {}
    for label, p in [("start=0 +type_id", build_url_params(a.div, a.kind, 0)),
                     ("start=50 +type_id", build_url_params(a.div, a.kind, 50)),
                     ("start=50 NO type_id (site's own Next link)",
                      {k: v for k, v in build_url_params(a.div, a.kind, 50).items() if k != "type_id"})]:
        html = http_get(p, s)
        time.sleep(DELAY)
        if not html:
            print(f"  {label}: FAILED"); continue
        rows, pages = parse_listing(html, a.div, a.kind, p["start"])
        seen[label] = rows
        first = rows[0]["case_number_raw"][:70] if rows else "-"
        print(f"  {label}: rows={len(rows)} total_pages={pages} first='{first}'")
    k1, k2 = list(seen)[1:3] if len(seen) == 3 else (None, None)
    if k1 and seen[k1] and seen[k2]:
        same = seen[k1][0]["pdf_url"] == seen[k2][0]["pdf_url"]
        print("  type_id trap:", "NOT present (same rows)" if same else
              "PRESENT -> link without type_id returns a different list. Always use this script's URLs.")
    print("Open pdf_url of 2 rows in a browser and check the case type (AD: Civil Appeal/Criminal Appeal(A); HCD: Writ/Civil Revision).")

def cmd_crawl(a):
    import requests
    s = requests.Session()
    out = Path(a.out); out.parent.mkdir(parents=True, exist_ok=True)
    seen = set()
    if out.exists() and a.resume:
        for line in out.open(encoding="utf-8"):
            try: seen.add(json.loads(line)["pdf_url"])
            except Exception: pass
    start = (len(seen) // PAGE_SIZE) * PAGE_SIZE if (a.resume and seen) else 0
    max_pages = None if a.max_pages == "auto" else int(a.max_pages)
    n_new, page_no, ts = 0, start // PAGE_SIZE, datetime.utcnow().isoformat(timespec="seconds") + "Z"
    with out.open("a", encoding="utf-8") as f:
        while True:
            if max_pages is not None and page_no >= max_pages:
                break
            html = http_get(build_url_params(a.div, a.kind, start), s)
            if html is None:
                print("stopping: page failed after retries"); break
            rows, pages = parse_listing(html, a.div, a.kind, start)
            if max_pages is None and page_no == 0:
                max_pages = pages
                print(f"auto: site reports {pages} pages (upper bound {pages*PAGE_SIZE} rows)")
            fresh = [r for r in rows if r["pdf_url"] not in seen]
            for r in fresh:
                r["crawl_ts"] = ts
                f.write(json.dumps(r, ensure_ascii=False) + "\n"); seen.add(r["pdf_url"])
            n_new += len(fresh)
            print(f"start={start}: {len(rows)} rows, {len(fresh)} new (total {len(seen)})")
            f.flush()
            if not rows:
                break
            start += PAGE_SIZE; page_no += 1
            time.sleep(DELAY)
    print(f"DONE {a.div}/{a.kind}: {len(seen)} unique records -> {out}")

def cmd_download(a):
    import requests
    out = Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    manifest = out / "download_manifest.jsonl"
    done = set()
    if manifest.exists():
        for line in manifest.open(encoding="utf-8"):
            try:
                rec = json.loads(line)
                if rec.get("ok") is True and rec.get("doc_id"):
                    done.add(rec["doc_id"])
            except Exception:
                pass

    recs = [json.loads(l) for l in Path(a.meta).open(encoding="utf-8") if l.strip()]
    if a.limit:
        recs = recs[: a.limit]

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
        "Accept": "application/pdf,*/*",
    }

    with manifest.open("a", encoding="utf-8") as mf:
        for i, r in enumerate(recs, 1):
            target = out / f"{r['doc_id']}.pdf"
            if r["doc_id"] in done and target.exists() and target.stat().st_size > 0:
                continue

            ok = False
            status_code = None
            content = b""
            last_err = None

            for attempt in range(1, 4):
                try:
                    resp = requests.get(r["pdf_url"], timeout=45, headers=headers, allow_redirects=True)
                    status_code = resp.status_code
                    content = resp.content or b""
                    if status_code == 200 and b"%PDF" in content[:1024] and len(content) > 500:
                        ok = True
                        break
                    last_err = f"status={status_code}, bytes={len(content)}"
                except Exception as e:
                    last_err = str(e)
                if attempt < 3:
                    time.sleep(DELAY * attempt)

            if ok:
                target.write_bytes(content)
                done.add(r["doc_id"])
                mf.write(json.dumps({
                    "doc_id": r["doc_id"],
                    "ok": True,
                    "status": status_code,
                    "bytes": len(content),
                    "sha256": hashlib.sha256(content).hexdigest(),
                }, ensure_ascii=False) + "\n")
                print(f"[{i}/{len(recs)}] saved {target.name} ({len(content)} B)")
            else:
                mf.write(json.dumps({
                    "doc_id": r["doc_id"],
                    "ok": False,
                    "status": status_code,
                    "bytes": len(content),
                    "error": last_err,
                    "sha256": None,
                }, ensure_ascii=False) + "\n")
                print(f"[{i}/{len(recs)}] FAILED {target.name} ({len(content)} B) [{last_err}]")

            mf.flush()
            time.sleep(a.delay)

# --------------------------------------------------------------------------
# 4. Text extraction
# --------------------------------------------------------------------------
def lang_tag(text):
    letters = [c for c in text if c.isalpha()]
    if not letters: return "unknown"
    bn = sum(1 for c in letters if "\u0980" <= c <= "\u09FF") / len(letters)
    return "bn" if bn > 0.5 else ("mixed" if bn > 0.05 else "en")

def cmd_extract(a):
    import pdfplumber
    out = Path(a.out_dir); out.mkdir(parents=True, exist_ok=True)
    pdfs = sorted(Path(a.pdf_dir).rglob("*.pdf"))
    for i, p in enumerate(pdfs, 1):
        tgt = out / f"{p.stem}.json"
        if tgt.exists() and not a.force: continue
        try:
            with pdfplumber.open(p) as pdf:
                pages = [(pg.extract_text() or "") for pg in pdf.pages]
            text = unicodedata.normalize("NFC", "\n".join(pages))
            rec = {"doc_id": p.stem, "n_pages": len(pages), "text": text,
                   "n_chars": len(text.strip()), "needs_ocr": len(text.strip()) < 200,
                   "language_tag": lang_tag(text)}
        except Exception as e:                                       # noqa
            rec = {"doc_id": p.stem, "error": str(e), "text": "", "needs_ocr": True, "n_chars": 0,
                   "n_pages": 0, "language_tag": "unknown"}
        tgt.write_text(json.dumps(rec, ensure_ascii=False), encoding="utf-8")
        if i % 100 == 0: print(f"extracted {i}/{len(pdfs)}")
    print("extract done")

# --------------------------------------------------------------------------
# 5. Structure: dates, bench, citations, statutes, entities
# --------------------------------------------------------------------------
_DATE_NUM = r"(\d{1,2})\s*[./-]\s*(\d{1,2})\s*[./-]\s*(\d{4})"
_DATE_TXT = r"(\d{1,2})(?:st|nd|rd|th)?\s+(January|February|March|April|May|June|July|August|September|October|November|December)[,\s]+(\d{4})"
_MONTH_FULL = {m: i for i, m in enumerate(["January","February","March","April","May","June","July",
                "August","September","October","November","December"], 1)}

def _mk(y, m, d):
    try: return date(int(y), int(m), int(d)).isoformat()
    except ValueError: return None

def judgment_date(text, filename=""):
    head = text[:6000]
    pats = [r"Judgm?ent\s*(?:on|dated|delivered on|pronounced on)?\s*[:\-]?\s*" ,
            r"Date of (?:Judgm?ent|delivery)\s*[:\-]?\s*", r"Decided on\s*[:\-]?\s*"]
    for p in pats:
        m = re.search(p + _DATE_NUM, head, re.I)
        if m:
            d = _mk(m.group(3), m.group(2), m.group(1))
            if d: return d, "text"
        m = re.search(p + _DATE_TXT, head, re.I)
        if m:
            d = _mk(m.group(3), _MONTH_FULL[m.group(2).capitalize()], m.group(1))
            if d: return d, "text"
    m = re.search(r"(\d{1,2})\.(\d{1,2})\.(\d{2})(?!\d)", filename)          # e.g. absolute23.10.25
    if m:
        d = _mk(2000 + int(m.group(3)), m.group(2), m.group(1))
        if d: return d, "filename"
    return None, None

BENCH = re.compile(r"((?:Mr\.|Madam|Ms\.|Md\.)?\s*Justice\s+[A-Z][A-Za-z.\- ]{2,60}?)(?=\s+(?:And|and|Mr\.|Madam|Judgm|Heard|Date|Present|Before|,|\n|$))")
def bench_names(text):
    head = text[:2500]
    names = []
    for m in BENCH.finditer(head):
        n = re.sub(r"\s+", " ", m.group(1)).strip(" .,")
        n = re.sub(r"^(Mr\.|Madam|Ms\.)\s*", "", n)
        if n not in names and len(n) < 70: names.append(n)
    return names[:5]

REPS = r"DLR|BLD|BLC|MLR|CLC|SCOB|ADC|LM|BCR|XDLR"
CITE_PATTERNS = [
    re.compile(rf"(?<!\d)(?:\((?P<y1>\d{{4}})\)\s*)?(?P<vol>\d{{1,3}})\s*(?P<rep>{REPS})\s*\(?(?P<div>AD|HCD|HC|Spl|SC)?\)?\s*(?:\((?P<y2>\d{{4}})\)\s*)?,?\s*(?P<page>\d{{1,4}})\b"),
    re.compile(rf"(?P<rep>{REPS})\s*(?P<y1>\d{{4}})\s*\((?P<div>AD|HCD|Spl|SC)\)\s*(?P<page>\d{{1,4}})\b"),
    re.compile(rf"(?P<y1>\d{{4}})\s*(?P<rep>{REPS})\s*\((?P<div>AD|HCD|Spl|SC)\)\s*(?P<page>\d{{1,4}})\b"),
    re.compile(r"(?P<vol>\d{1,2})\s*(?P<rep>SCOB)\s*\[(?P<y1>\d{4})\]\s*(?P<div>AD|HCD)\b(?:\s*(?P<page>\d{1,4}))?"),
]
def find_citations(text):
    out, taken = [], []
    for pat in CITE_PATTERNS:
        for m in pat.finditer(text):
            s, e = m.span()
            if any(s < te and e > ts for ts, te in taken): continue
            g = m.groupdict()
            year = g.get("y1") or g.get("y2")
            norm = " ".join(x for x in [g.get("vol"), g["rep"], f"({g['div']})" if g.get("div") else None,
                                        f"[{year}]" if year else None, g.get("page")] if x)
            out.append({"raw": m.group(0).strip(), "norm": norm, "reporter": g["rep"], "volume": g.get("vol"),
                        "year": int(year) if year else None, "division": g.get("div"),
                        "page": g.get("page"), "start": s, "end": e})
            taken.append((s, e))
    return sorted(out, key=lambda c: c["start"])

STAT = re.compile(r"(?P<unit>[Ss]ections?|[Aa]rticles?)\s+(?P<num>\d+[A-Za-z]?(?:\s*\(\w+\))*(?:\s*(?:,|and|&|to)\s*\d+[A-Za-z]?(?:\s*\(\w+\))*)*)\s+(?:of|under)\s+the\s+(?P<act>(?:[A-Z][\w()\-&']*\s+){0,6}?(?:Act|Ordinance|Ain|Rules|Order|Code(?: of (?:Civil|Criminal) Procedure)?|Constitution)(?:,?\s*\d{4})?)")
def find_statutes(text):
    out = []
    for m in STAT.finditer(text):
        out.append({"unit": m.group("unit").lower().rstrip("s"), "number": re.sub(r"\s+", " ", m.group("num")),
                    "act": re.sub(r"\s+", " ", m.group("act")).strip(), "start": m.start(), "end": m.end()})
    return out

def party_seeds(parties_raw):
    """Names from the listing's Parties column, used as a seed lexicon for later redaction."""
    names = []
    for side in re.split(r"\s+(?:-?[Vv]s\.?-?|-?[Vv]ersus-?)\s+", parties_raw or ""):
        side = re.split(r"\b(?:represented by|and others|and another|and anr|and ors|being dead)\b", side)[0]
        for part in re.split(r",|\sand\s", side):
            part = re.sub(r"[.…\-]{2,}.*$", "", part).strip(" .-")
            if 4 <= len(part) <= 60 and not re.search(r"\b(Bangladesh|State|Government|Secretary|Ministry|Limited|Ltd|Bank|Commissioner)\b", part, re.I):
                names.append(part)
    return sorted(set(names), key=len, reverse=True)

PHONE = re.compile(r"(?<!\d)(?:\+?88)?01[3-9]\d{8}(?!\d)")
NIDLIKE = re.compile(r"(?<!\d)(?:\d{10}|\d{13}|\d{17})(?!\d)")
def detect_entities(text, seeds, protect_spans):
    ents = []
    for m in PHONE.finditer(text): ents.append({"type": "PHONE", "start": m.start(), "end": m.end(), "text": m.group(0)})
    for m in NIDLIKE.finditer(text):
        if not any(e["start"] <= m.start() < e["end"] for e in ents):
            ents.append({"type": "NID_LIKE", "start": m.start(), "end": m.end(), "text": m.group(0)})
    for name in seeds:
        for m in re.finditer(r"(?<!\w)" + re.escape(name) + r"(?!\w)", text, re.I):
            if not any(s < m.end() and m.start() < e for s, e in protect_spans):
                ents.append({"type": "PARTY_NAME", "start": m.start(), "end": m.end(), "text": m.group(0)})
    return sorted(ents, key=lambda e: e["start"])

def cmd_build(a):
    metas = {}
    for pat in a.meta:
        for fn in glob.glob(pat):
            for line in open(fn, encoding="utf-8"):
                r = json.loads(line); metas[r["doc_id"]] = r
    tdir, n, miss = Path(a.text_dir), 0, 0
    with open(a.out, "w", encoding="utf-8") as out:
        for doc_id, m in metas.items():
            tp = tdir / f"{doc_id}.json"
            if not tp.exists(): miss += 1; continue
            t = json.loads(tp.read_text(encoding="utf-8")); text = t.get("text", "")
            jd, jsrc = judgment_date(text, m.get("pdf_filename", ""))
            dom, conf = map_domain(m.get("case_type"))
            cites, stats_ = find_citations(text), find_statutes(text)
            bench = bench_names(text)
            year_ok = m.get("case_year") and 1950 <= m["case_year"] <= date.today().year
            words = len(text.split())
            rec = {**{k: m.get(k) for k in ("doc_id","division","kind","case_number_raw","case_type","case_no",
                      "case_year","tn_flag","appeal_from","uploaded_on","pdf_url","short_description","crawl_ts")},
                   "case_year_valid": bool(year_ok),
                   "domain": dom, "domain_confidence": conf, "domain_basis": "case_type",
                   "domain_origin": (map_domain(_norm_type(m["appeal_from"]["case_type"]))[0] if m.get("appeal_from") else None),
                   "judgment_date": jd, "judgment_date_source": jsrc,
                   "decade_basis": ("judgment_date" if jd else ("case_year" if year_ok else None)),
                   "bench": bench, "language_tag": t.get("language_tag"), "needs_ocr": t.get("needs_ocr"),
                   "n_pages": t.get("n_pages"), "word_count": words, "short_disposal": words < 300,
                   "citations": cites, "statutes": stats_, "text": text,
                   "parties_raw": m.get("parties_raw"), "contains_pii": True}
            if a.pii:
                prot = [(c["start"], c["end"]) for c in cites]
                rec["entities"] = detect_entities(text, party_seeds(m.get("parties_raw")), prot)
            out.write(json.dumps(rec, ensure_ascii=False) + "\n"); n += 1
    print(f"built {n} records ({miss} metadata rows had no extracted text) -> {a.out}")

# --------------------------------------------------------------------------
# 6. Stats (domain x decade) and optional redaction
# --------------------------------------------------------------------------
def decade_of(rec):
    y = None
    if rec.get("judgment_date"): y = int(rec["judgment_date"][:4])
    elif rec.get("case_year_valid"): y = rec["case_year"]
    if y is None: return "unknown"
    if y < 1990: return "pre-1990"
    d = (y // 10) * 10
    return f"{d}-{min(d + 9, date.today().year)}"

def cmd_stats(a):
    recs = [json.loads(l) for l in open(a.corpus, encoding="utf-8")]
    out = Path(a.out_dir); out.mkdir(parents=True, exist_ok=True)
    def table(rows, name, keys):
        with open(out / name, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f); w.writerow(keys + ["count"])
            for k, v in sorted(rows.items()): w.writerow(list(k) + [v])
    by = lambda fn: Counter(fn(r) for r in recs)
    table({(k,): v for k, v in by(lambda r: (r["division"], r["kind"])).items()}, "division_kind.csv", ["division_kind"])
    table({(k,): v for k, v in by(lambda r: r["domain"]).items()}, "domain.csv", ["domain"])
    dec = Counter((r["division"], decade_of(r)) for r in recs)
    table(dec, "division_decade.csv", ["division", "decade"])
    cross = Counter((r["domain"], decade_of(r)) for r in recs)
    table(cross, "domain_decade.csv", ["domain", "decade"])
    print(f"records: {len(recs)}")
    print("by domain:", dict(by(lambda r: r["domain"])))
    print("by decade (judgment_date, else case_year):", dict(by(decade_of)))
    print("decade basis:", dict(by(lambda r: r["decade_basis"])))
    print("date source:", dict(by(lambda r: r["judgment_date_source"])))
    print("short disposals (<300 words):", sum(r["short_disposal"] for r in recs),
          "| needs_ocr:", sum(bool(r["needs_ocr"]) for r in recs),
          "| language:", dict(by(lambda r: r["language_tag"])))
    thin = [(k, v) for k, v in cross.items() if v < a.min_stratum]
    if thin:
        print(f"WARNING {len(thin)} domain x decade strata have < {a.min_stratum} cases -> merge decades/domains:")
        for k, v in sorted(thin): print("   ", k, v)
    print(f"CSV tables written to {out}/")

def cmd_redact(a):
    pol = json.loads(Path(a.policy).read_text(encoding="utf-8")) if a.policy else {"mode": "none"}
    if pol.get("mode", "none") == "none":
        print("policy mode = none -> text is copied unchanged (default).")
    fake = None
    if pol.get("mode") == "replace":
        from faker import Faker
        fake = Faker(pol.get("locale", "en_US"))
    types = set(pol.get("types", ["PHONE", "NID_LIKE", "PARTY_NAME"]))
    with open(a.out, "w", encoding="utf-8") as out:
        for line in open(a.inp, encoding="utf-8"):
            r = json.loads(line)
            if fake:
                Faker_seed = int(hashlib.sha1(r["doc_id"].encode()).hexdigest()[:8], 16)
                fake.seed_instance(Faker_seed); mapping, text = {}, r["text"]
                for e in sorted(r.get("entities", []), key=lambda e: -e["start"]):
                    if e["type"] not in types: continue
                    key = e["text"].lower()
                    if key not in mapping:
                        mapping[key] = (fake.phone_number() if e["type"] == "PHONE" else
                                        fake.numerify("#" * len(e["text"])) if e["type"] == "NID_LIKE" else fake.name())
                    text = text[: e["start"]] + mapping[key] + text[e["end"]:]
                r["text"] = text; r["redacted"] = True
                r["parties_raw"] = None; r["contains_pii"] = False
                # mapping is never written to the released file
            out.write(json.dumps(r, ensure_ascii=False) + "\n")
    print("redact done ->", a.out)

# --------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    p = sp.add_parser("probe");    p.add_argument("--div", choices=DIV, required=True); p.add_argument("--kind", choices=KIND, default="judgments"); p.set_defaults(f=cmd_probe)
    p = sp.add_parser("crawl");    p.add_argument("--div", choices=DIV, required=True); p.add_argument("--kind", choices=KIND, default="judgments")
    p.add_argument("--out", required=True); p.add_argument("--max-pages", default="auto"); p.add_argument("--resume", action="store_true"); p.set_defaults(f=cmd_crawl)
    p = sp.add_parser("download"); p.add_argument("--meta", required=True); p.add_argument("--out-dir", required=True); p.add_argument("--limit", type=int, default=0); p.add_argument("--delay", type=float, default=1.0); p.set_defaults(f=cmd_download)
    p = sp.add_parser("extract");  p.add_argument("--pdf-dir", required=True); p.add_argument("--out-dir", required=True); p.add_argument("--force", action="store_true"); p.set_defaults(f=cmd_extract)
    p = sp.add_parser("build");    p.add_argument("--meta", nargs="+", required=True); p.add_argument("--text-dir", required=True); p.add_argument("--out", required=True); p.add_argument("--pii", action="store_true", help="add entity offsets (no text is changed)"); p.set_defaults(f=cmd_build)
    p = sp.add_parser("stats");    p.add_argument("--corpus", required=True); p.add_argument("--out-dir", default="reports"); p.add_argument("--min-stratum", type=int, default=30); p.set_defaults(f=cmd_stats)
    p = sp.add_parser("redact");   p.add_argument("--in", dest="inp", required=True); p.add_argument("--out", required=True); p.add_argument("--policy"); p.set_defaults(f=cmd_redact)
    a = ap.parse_args(); a.f(a)

if __name__ == "__main__":
    main()
