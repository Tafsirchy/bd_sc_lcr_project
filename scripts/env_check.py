#!/usr/bin/env python3
"""env_check.py - Phase 0. Prints what is installed. 'MISSING (optional)' is fine for faiss / sentence-transformers if you only test the logic."""
import importlib, shutil, sys
print("python", sys.version.split()[0])
for m, need in [("requests", "crawl"), ("bs4", "crawl"), ("lxml", "crawl"), ("pdfplumber", "extract"), ("pytesseract", "OCR"), ("pdf2image", "OCR"), ("numpy", "all"), ("pandas", "stats"),
                ("openpyxl", "xlsx sheets (optional)"), ("faiss", "optional"), ("sentence_transformers", "bge-m3 / finetune"), ("faker", "redact (optional)")]:
    try: importlib.import_module(m); print(f"  OK       {m:22} ({need})")
    except ImportError: print(f"  MISSING  {m:22} ({need})")
for b in ("tesseract", "pdftoppm", "git"): print(f"  {'OK     ' if shutil.which(b) else 'MISSING'}  {b}")
try:
    import pytesseract; print("  tesseract languages:", pytesseract.get_languages())
except Exception as e: print("  tesseract languages: n/a", type(e).__name__)
try:
    import torch; print("  GPU available:", torch.cuda.is_available())
except ImportError: print("  torch not installed (GPU check skipped)")
