"""simulate_annotators.py - TEST HELPER: fills annotation sheets with FAKE labels from a rule (same case_type -> 2/3, same domain -> 1) + noise."""
import sys, random, csv, glob
from lcr_common import *
d, corpus, queries, key, seed = sys.argv[1:6]
C = {r['doc_id']: r for r in read_jsonl(corpus)}; Q = {q['query_id']: C[q['doc_id']] for q in read_jsonl(queries)}
K = {k['pair_id']: k for k in read_jsonl(key)}; rnd = random.Random(int(seed)); cache = {}
for f in glob.glob(f'{d}/sheet_*.csv'):
    rows = list(csv.reader(open(f, encoding='utf-8-sig'))); out = []
    for r in rows[2:]:
        k = K[r[0]]; qr, c = Q[k['query_id']], C[k['doc_id']]
        t = cache.setdefault(r[0], 3 if c['case_type'] == qr['case_type'] and rnd.random() < .5 else 2 if c['case_type'] == qr['case_type'] else 1 if c['domain'] == qr['domain'] else 0)
        r[13] = str(max(0, min(3, t + rnd.choice([0, 0, 0, 0, 1, -1])))); out.append(r)
    csv.writer(open(f, 'w', newline='', encoding='utf-8-sig')).writerows(rows[:2] + out)
print('simulated labels filled in', d)
