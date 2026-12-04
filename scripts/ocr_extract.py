#!/usr/bin/env python3
"""ocr_extract.py - Phase 2. OCR for PDFs flagged needs_ocr (scanned judgments). pdf2image (poppler) + pytesseract (Tesseract).
Languages: 'eng' always; 'ben' only if the Tesseract Bengali pack is installed (tesseract --list-langs). Writes a text JSON in the SAME schema as
`bd_sc_pipeline.py extract` (plus "ocr": true), into --text-dir, so `build` works unchanged.
Input : working/text/*.json (needs_ocr true) + PDFs in --pdf-dir        Output: same JSON files rewritten with OCR text
CLI   : python ocr_extract.py --pdf-dir raw_pdfs --text-dir working/text --dpi 200 --limit 50
Quality: OCR is imperfect. Keep 'ocr': true in the record and say so in the datasheet. Spot-check 20 OCR files by eye.
"""
import argparse, json, unicodedata
from pathlib import Path
from lcr_common import TOKEN

def lang_tag(t):
    L = [c for c in t if c.isalpha()]
    if not L: return "unknown"
    bn = sum("\u0980" <= c <= "\u09FF" for c in L) / len(L); return "bn" if bn > .5 else "mixed" if bn > .05 else "en"

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--pdf-dir", required=True); ap.add_argument("--text-dir", required=True); ap.add_argument("--dpi", type=int, default=200); ap.add_argument("--limit", type=int, default=0)
    a = ap.parse_args()
    import pytesseract; from pdf2image import convert_from_path
    have = pytesseract.get_languages(); lang = "eng+ben" if "ben" in have else "eng"
    if "ben" not in have: print("WARNING: Tesseract 'ben' language pack not installed -> Bengali pages will be poor. Install tesseract-ocr-ben.")
    pdfs = {p.stem: p for p in Path(a.pdf_dir).rglob("*.pdf")}; todo = []
    for jf in sorted(Path(a.text_dir).glob("*.json")):
        d = json.loads(jf.read_text(encoding="utf-8"))
        if d.get("needs_ocr") and d["doc_id"] in pdfs: todo.append((jf, d))
    if a.limit: todo = todo[: a.limit]
    print(f"{len(todo)} files need OCR (lang={lang})")
    for jf, d in todo:
        pages = convert_from_path(str(pdfs[d["doc_id"]]), dpi=a.dpi)
        text = unicodedata.normalize("NFC", "\n".join(pytesseract.image_to_string(p, lang=lang) for p in pages))
        d.update(text=text, n_chars=len(text.strip()), needs_ocr=len(text.strip()) < 200, ocr=True, language_tag=lang_tag(text), n_pages=len(pages))
        jf.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8"); print(f"OCR {d['doc_id']}: {d['n_chars']} chars, still_needs_ocr={d['needs_ocr']}")
if __name__ == "__main__": main()
