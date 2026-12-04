"""make_query_text_inline.py - helper: same cleaning as build_query_text.py, for corpus-as-query runs (no file output)."""
from build_query_text import make_query
def quick_query_text(rec, min_w=400, max_w=600): return make_query(rec, min_w, max_w)[0]
