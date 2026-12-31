#!/usr/bin/env python3
"""Stratified 100-question subset of LongMemEval_S (cleaned), proportional to the full 500's question_type mix.
Seed 20261228. Writes subset_100.json (ordered list of question_ids)."""
import json, os, random, sys
from collections import defaultdict

W = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
d = json.load(open(os.path.join(W, "data_untrusted", "longmemeval_s_cleaned.json")))
QUOTA = {"multi-session": 27, "temporal-reasoning": 26, "knowledge-update": 16,
         "single-session-user": 14, "single-session-assistant": 11, "single-session-preference": 6}
by = defaultdict(list)
for x in d:
    by[x["question_type"]].append(x["question_id"])
rng = random.Random(20261228)
ids = []
for t, n in QUOTA.items():
    ids += rng.sample(sorted(by[t]), n)
rng.shuffle(ids)
out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(W, "subset_100.json")
json.dump(ids, open(out, "w"), indent=0)
print(len(ids), "ids;", sum(i.endswith("_abs") for i in ids), "abstention")
