# MIND on LongMemEval

**Status: draft, not published.**

## Result

| | |
|---|---|
| Benchmark | LongMemEval_S (cleaned release), stratified 100 of the 500 questions |
| Accuracy (headline) | **83.0%** (83/100, 95% Wilson CI 74.5% to 89.1%), counting the 5 questions that never finished ingest as wrong |
| Accuracy on completed questions | 87.4% (83/95, 95% Wilson CI 79.2% to 92.6%) |
| Task-averaged accuracy | 88.2% (mean of the 6 question types, completed questions only) |
| Reader | `openai/gpt-4o-2024-08-06`, temperature 0, official LongMemEval chain-of-thought reader prompt |
| Judge | `openai/gpt-4o-2024-08-06`, official `evaluate_qa.py` prompts, unchanged |
| Run date | December 28 to 31, 2026 |
| Cost | $19.40 for this run, about $0.20 per question (ingest + retrieval + reader + judge, from OpenRouter `usage.cost`, including ingest spent on attempts that were thrown away). A one-question pilot and two aborted earlier runs cost about $0.20 more. |

| Question type | Correct | Scored / in subset | Accuracy | 95% CI |
|---|---:|---:|---:|---|
| single-session-user | 14 | 14 of 14 | 100.0% | 78.5 to 100.0 |
| single-session-assistant | 10 | 10 of 11 | 100.0% | 72.2 to 100.0 |
| single-session-preference | 4 | 5 of 6 | 80.0% | 37.6 to 96.4 |
| multi-session | 22 | 25 of 27 | 88.0% | 70.0 to 95.8 |
| knowledge-update | 13 | 16 of 16 | 81.2% | 57.0 to 93.4 |
| temporal-reasoning | 20 | 25 of 26 | 80.0% | 60.9 to 91.1 |
| abstention (`_abs`, across types) | 6 | 8 | 75.0% | 40.9 to 92.9 |
| **Overall** | **83** | **95 of 100** | **87.4%** | **79.2 to 92.6** |

Five questions were not scored (`3a704032`, `bb7c3b45` multi-session; `e982271f` single-session-assistant; `38146c39` single-session-preference; `gpt4_6ed717ea` temporal-reasoning). Their ingest stalled 6 or 7 times each across runner restarts, plus 3 "connection refused" errors each when the runner once started before the MIND instances were up (`results/errors.jsonl`). None was ever scored on a half-built memory. The early attempts processed most documents (for example 43 of 46) before stalling during network outages and sleep on the host Mac. The later attempts processed none, while the MIND instances were still working through documents left over from earlier abandoned attempts (a harness flaw, fixed after the run: an abandoned attempt now deletes its documents). The published harness includes that fix, shorter network timeouts in the proxy, and a corrected import path; `harness/CHANGES_SINCE_RUN.diff` shows exactly how it differs from the code that produced these results. Those are the causes we found, but we cannot rule out something specific to these five histories, which is why the headline counts them as wrong.

## What was tested

LongMemEval ([Wu et al., ICLR 2025](https://arxiv.org/abs/2410.10813)) gives each question its own chat history of about 50 sessions (~115k tokens) and asks one question about it. The answer may sit in one session, span several, depend on dates, or have been updated later in the history. Some questions have no answer in the history (abstention).

For each question:

1. A new, empty MIND workspace is created. Nothing is shared between questions.
2. Each history session is saved to MIND as one document (`POST /developer/v1/documents`), with the session date in the title and first line.
3. The run waits until MIND reports every document processed (graph extraction, embeddings). A question whose ingest stalls for 20 minutes is thrown away and redone in a fresh workspace; a half-built memory is never scored.
4. MIND retrieval: `POST /developer/v1/query {"query": <question>, "mode": "mix", "retrieve_only": true}`. This is the same call agents make through the `mind_query` MCP tool. MIND returns graph context and document passages (about 127k characters, roughly 32k tokens, per question on average: a bit over a quarter of the full history).
5. The reader answers from MIND's context only, never from the raw history.
6. The official judge grades the answer.

## Setup

- MIND code: theastraway/MINDapp at commit `a804827484ec4a4955dca997e6f092935088b69a`, run in MIND local mode (same `server.py` and `/developer/v1/query` as m-i-n-d.ai, file-backed graph and embedded Postgres instead of the hosted database).
- Models inside MIND are production's: ingest `deepseek/deepseek-v4-flash`, embeddings `qwen/qwen3-embedding-8b` at 2048 dimensions, rerank `cohere/rerank-v3.5`, all through OpenRouter.
- No MIND setting was tuned for this benchmark. No prompt was tuned on these questions. One pilot question (`0db4c65d`, also in the subset) was run first to test the harness; nothing was changed based on its answer.
- Subset: 100 questions, proportional to the 500's type mix (multi-session 27, temporal 26, knowledge-update 16, single-session-user 14, single-session-assistant 11, single-session-preference 6), drawn with seed 20261228 (`harness/make_subset.py`). Multi-session and temporal-reasoning both have 133 questions in the full set; the 27/26 split between them was a hand tie-break.
- Data: `longmemeval_s_cleaned.json` from [xiaowu0162/longmemeval-cleaned](https://huggingface.co/datasets/xiaowu0162/longmemeval-cleaned), sha256 `d6f21ea9d60a0d56f34a05b609c79c88a451d2ae03597821ea3d5a9678c3a442`.

## Reproduce

Everything below is in [`benchmarks/longmemeval/`](./benchmarks/longmemeval/). The MIND server itself (theastraway/MINDapp) is not open source, so step 3 needs a MIND checkout; every other step, and every graded output, is public.

```bash
cd benchmarks/longmemeval
# 1. data + official LongMemEval prompts (the judge prompt is imported from the official evaluate_qa.py)
huggingface-cli download xiaowu0162/longmemeval-cleaned longmemeval_s_cleaned.json --repo-type dataset --local-dir data_untrusted
git clone https://github.com/xiaowu0162/LongMemEval LongMemEval-src
git -C LongMemEval-src checkout 9e0b455f4ef0e2ab8f2e582289761153549043fc
# 2. the 100-question subset (same ids as subset_100.json)
python3 harness/make_subset.py subset_100.json
# 3. Python env with MIND's backend deps, OpenRouter proxy (cost log, max 8 calls in flight) + 3 MIND local instances
python3.12 -m venv venv-lme && venv-lme/bin/pip install -r $MINDAPP_DIR/backend/requirements.txt openai backoff tqdm
OPENROUTER_API_KEY=... MINDAPP_DIR=/path/to/MINDapp harness/start_stack.sh 3
# 4. run (resumable; optional OPENROUTER_MGMT_KEY enables the balance floor)
OPENROUTER_API_KEY=... MINDAPP_DIR=/path/to/MINDapp harness/supervise.sh ../subset_100.json ../results/run.jsonl r1 3
# 5. score
python3 harness/score.py results/run.jsonl logs/or_calls.jsonl --md
# (the $19.40 above is `--since 1798470540`, the start of this run; without it the cost line also counts earlier aborted runs in the same log)
```

Per-question records (question id, type, gold answer, MIND context size, reader answer, judge verdict, timings) are in [`results/run3_subset100.jsonl`](./benchmarks/longmemeval/results/run3_subset100.jsonl). Every context MIND returned is in `results/contexts.tar.gz`, so anyone can re-grade the answers or re-read what MIND retrieved without running MIND. Every failed ingest attempt is in `results/errors.jsonl`. (The `attempt` field in the results file resets when the runner restarts, so it reads 1 on every row; `errors.jsonl` is the true record of retries.)

## Published numbers from other systems

Each row is that team's own number, from their own page. Readers, judges, and question sets differ, so only rows with a GPT-4o reader are close to a like-for-like comparison with this run, and even there only the reader is matched: the model each system uses to build its memory differs (MIND uses deepseek-v4-flash, Mastra uses gemini-2.5-flash). We did not re-run anyone else's system.

| System | LongMemEval score | Reader | Questions | Source |
|---|---|---|---|---|
| **MIND (this run)** | **83.0%** (87.4% on the 95 completed) | gpt-4o-2024-08-06 | stratified 100 from S (cleaned) | this file |
| GPT-4o, full history in context (paper) | 60.6% (64.0% with Chain-of-Note) | GPT-4o | 500, original S | [arXiv 2410.10813](https://arxiv.org/abs/2410.10813) |
| Zep (paper) | 71.2% | gpt-4o | not stated | [arXiv 2501.13956](https://arxiv.org/abs/2501.13956) |
| Emergence AI (RAG, "Simple") | 82.4% | gpt-4o-2024-08-06 | 500 | [blog](https://www.emergence.ai/blog/sota-on-longmemeval-with-rag) |
| Mastra Observational Memory | 84.23% | gpt-4o | 500 | [research](https://mastra.ai/research/observational-memory) |
| GPT-4o, oracle (only the evidence sessions) | 87.0% (92.4% with Chain-of-Note) | GPT-4o | 500, original oracle set | [arXiv 2410.10813](https://arxiv.org/abs/2410.10813) |
| Zep (2026) | 90.2% | gpt-5.4 | 500 | [research](https://www.getzep.com/research/memory-benchmarks/) |
| Supermemory | 94.0% (prompts tuned on 31 of the 500) | Claude Sonnet 5.5 | 500 | [run](https://supermemory.ai/research/runs/longmemeval) |
| Hindsight (paper) | 91.4% (GPT-OSS-120B judge) | Gemini-3 | 500 | [arXiv 2512.12818](https://arxiv.org/abs/2512.12818) |
| Mem0 | 94.4% | not stated | 500 | [research](https://mem0.ai/research) |
| Graphon | 96.2% | not stated | 500 | [blog](https://graphon.ai/blog/ai-memory-benchmarks-2027) |

MemPalace reports 96.6% retrieval recall@5 ([GitHub](https://github.com/MemPalace/mempalace)); that measures retrieval, not answer accuracy, so it is not in the table.

## Limits

- **100 questions, not 500.** At the measured $0.20 per question the full set would cost about $100; we capped this run at about $40. The headline's 95% interval runs from 74.5% to 89.1%, so the gap to the 82 to 84% GPT-4o rows above is inside the noise. Per-type numbers rest on 6 to 27 questions each and are rough.
- **One run.** No repeats, so run-to-run variance is not measured.
- **Local mode, not the hosted service.** Same retrieval code and models as m-i-n-d.ai, but storage is MIND's local file-backed graph rather than the hosted database.
- **Stronger models elsewhere score higher.** Systems reporting 90%+ use newer readers (gpt-5.4, Claude Sonnet 5.5). We used GPT-4o so the number lines up with the paper and the GPT-4o rows above.
- **MIND server code is closed.** The harness, prompts, subset ids, every retrieved context and every graded answer are public; re-running MIND itself needs MIND access (or the hosted API with one account per question).
- **Retries and the 5 missing questions.** 27 of the 95 scored questions had an earlier ingest attempt stall (network outages and sleep on the host Mac) and were redone from scratch in a new, empty workspace. The other 5 never completed and were not scored (see above); the headline counts them as wrong. The retry rule looks only at ingest progress, never at answers, and no question was scored on a half-built memory.
- **Context size.** MIND returned about 127k characters (~32k tokens; range 111k to 137k characters) per question to the reader, against ~115k tokens of raw history. That is retrieval, not the whole history, but it is a generous context.
- **Ingest takes time.** MIND builds a knowledge graph from every session: about 23 minutes per 50-session history on this setup (3 instances sharing a cap of 8 API calls in flight). Retrieval itself is fast once the graph exists.
