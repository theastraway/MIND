#!/usr/bin/env python3
"""Score a LongMemEval run: overall + per question_type accuracy (official judge labels),
abstention split, 95% Wilson intervals, and OpenRouter cost from the proxy call log.

usage: score.py <results.jsonl> [<or_calls.jsonl>] [--since <unix_ts>] [--md]
"""
import json, math, sys
from collections import defaultdict

TYPES = ["single-session-user", "single-session-assistant", "single-session-preference",
         "multi-session", "knowledge-update", "temporal-reasoning"]


def wilson(k, n, z=1.96):
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    r = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return ((c - r) / d, (c + r) / d)


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    md = "--md" in sys.argv
    since = float(sys.argv[sys.argv.index("--since") + 1]) if "--since" in sys.argv else 0
    rows = [json.loads(l) for l in open(args[0]) if l.strip()]
    by = defaultdict(lambda: [0, 0])
    for r in rows:
        by[r["question_type"]][0] += r["correct"]
        by[r["question_type"]][1] += 1
        if r["abstention"]:
            by["abstention (_abs, all types)"][0] += r["correct"]
            by["abstention (_abs, all types)"][1] += 1
    k = sum(r["correct"] for r in rows)
    n = len(rows)
    out = []
    lo, hi = wilson(k, n)
    out.append(("Overall", k, n, k / n * 100 if n else 0, lo * 100, hi * 100))
    for t in TYPES + ["abstention (_abs, all types)"]:
        kk, nn = by.get(t, [0, 0])
        lo, hi = wilson(kk, nn)
        out.append((t, kk, nn, kk / nn * 100 if nn else 0, lo * 100, hi * 100))
    task_avg = sum(by[t][0] / by[t][1] for t in TYPES if by[t][1]) / max(1, sum(1 for t in TYPES if by[t][1]))
    if md:
        print("| Category | Correct | Questions | Accuracy | 95% CI |\n|---|---:|---:|---:|---|")
        for name, kk, nn, acc, lo, hi in out:
            print(f"| {name} | {kk} | {nn} | {acc:.1f}% | {lo:.1f} to {hi:.1f} |")
        print(f"\nTask-averaged accuracy (mean of the 6 types): {task_avg * 100:.1f}%")
    else:
        for o in out:
            print("%-32s %3d/%-3d %5.1f%%  CI %.1f-%.1f" % o)
        print(f"task-averaged {task_avg * 100:.1f}%")
    ing = [r["ingest_sec"] for r in rows]
    print(f"\nmean ingest {sum(ing) / max(1, len(ing)) / 60:.1f} min/question; failed docs {sum(r['failed_docs'] for r in rows)}; "
          f"unfinished docs {sum(r['unfinished_docs'] for r in rows)}; docs {sum(r['n_docs'] for r in rows)}")
    if len(args) > 1:
        cost = defaultdict(float)
        calls = defaultdict(int)
        for l in open(args[1]):
            c = json.loads(l)
            if c["ts"] < since:
                continue
            key = c["tag"] + ":" + (c.get("model") or "?")
            cost[key] += c["cost"] or 0
            calls[key] += 1
        tot = sum(cost.values())
        print(f"\nOpenRouter cost (from usage.cost): ${tot:.2f} total, ${tot / max(1, n):.3f}/question")
        for key in sorted(cost, key=lambda x: -cost[x]):
            print(f"  {key}: ${cost[key]:.2f} over {calls[key]} calls")


if __name__ == "__main__":
    main()
