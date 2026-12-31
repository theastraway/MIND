#!/usr/bin/env python3
"""LongMemEval_S on MIND (local mode), one isolated MIND workspace per question.

usage: run_lme.py <subset_ids.json> <out.jsonl> [--parallel N]

Per question:
  1. a fresh local MIND user/workspace (local throwaway DB, no email)
  2. every haystack session -> one MIND document (session date in title and first line)
  3. wait until MIND reports every document processed (graph built)
  4. MIND retrieval: POST /developer/v1/query {retrieve_only: true}  (what mind_query does for agents)
  5. reader: fixed model, official LongMemEval CoT reader prompt with MIND context in place of history chats
  6. judge: official LongMemEval evaluate_qa.py prompts, gpt-4o-2024-08-06
Results are appended per question, so a restart resumes where it stopped.
"""
import concurrent.futures as cf
import json, os, re, sys, time, urllib.request, urllib.error, urllib.parse

W = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(W, "harness"))
sys.path.insert(0, os.path.join(W, "LongMemEval-src"))
sys.path.insert(0, os.path.join(W, "LongMemEval-src", "src", "evaluation"))  # layout of the official repo
from or_balance import balance  # noqa: E402

MIND_BASE = int(os.environ.get("LME_MIND_PORT", "8790"))  # instance i = port 8790+i
STALL_SEC = int(os.environ.get("LME_STALL_SEC", "1200"))  # no doc finished for this long -> abandon, retry in a new workspace
PROXY = "http://127.0.0.1:8781/api/v1"
DATA = os.path.join(W, "data_untrusted", "longmemeval_s_cleaned.json")
READER = os.environ.get("LME_READER", "openai/gpt-4o-2024-08-06")
JUDGE = "openai/gpt-4o-2024-08-06"   # official metric model in evaluate_qa.py
FLOOR = float(os.environ.get("LME_BALANCE_FLOOR", "40"))
PW = "Lme-bench-Passw0rd!x"
STOP = os.path.join(W, "logs", "STOP")

# Official reader template (LongMemEval src/generation/run_generation.py, CoT, history-only variant).
READER_TMPL = ("I will give you several history chats between you and a user. Please answer the question based on the "
               "relevant chat history. Answer the question step by step: first extract all the relevant information, and "
               "then reason over the information to get the answer.\n\n\nHistory Chats:\n\n{}\n\nCurrent Date: {}\n"
               "Question: {}\nAnswer (step by step):")


def get_anscheck_prompt(task, question, answer, response, abstention=False):
    # imported lazily from the official file (it imports openai/backoff/tqdm at module level)
    from evaluate_qa import get_anscheck_prompt as g
    return g(task, question, answer, response, abstention=abstention)


def http(method, url, body=None, headers=None, form=None, timeout=300):
    h = dict(headers or {})
    data = None
    if form is not None:
        data = urllib.parse.urlencode(form).encode()
        h["Content-Type"] = "application/x-www-form-urlencoded"
    elif body is not None:
        data = json.dumps(body).encode()
        h["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=h, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read() or b"{}")
        except Exception:
            return e.code, {}


def chat(model, prompt, max_tokens, tag):
    for attempt in range(6):
        st, d = http("POST", PROXY + "/chat/completions",
                     {"model": model, "messages": [{"role": "user", "content": prompt}],
                      "temperature": 0, "max_tokens": max_tokens},
                     headers={"X-LME-Tag": tag, "Authorization": "Bearer lme-proxy"}, timeout=600)
        if st == 200 and d.get("choices"):
            return (d["choices"][0]["message"].get("content") or "").strip()
        if st == 503 and os.path.exists(STOP):
            raise SystemExit("STOP file present")
        time.sleep(5 * (attempt + 1))
    raise RuntimeError(f"{tag} failed: {st} {str(d)[:200]}")


def session_doc(date, turns):
    lines = [f"Conversation between the user and the AI assistant on {date}.", ""]
    for t in turns:
        lines.append(f"{t['role']}: {t['content']}")
        lines.append("")
    return "\n".join(lines)


def new_tenant(MIND, idx):
    # A restarted run never reuses a half-ingested workspace: each attempt gets a new suffix.
    base = f"lme{os.environ.get('LME_TAG', '')}_q{idx:03d}"
    for suffix in ["", "b", "c", "d", "e", "f"]:
        u = base + suffix
        st, d = http("POST", MIND + "/register", {"username": u, "email": f"{u}@example.com", "password": PW})
        if st in (200, 201):
            break
        if st != 400 and "exist" not in json.dumps(d).lower():  # duplicate username -> 400 "could not be created"
            raise RuntimeError(f"register {u}: {st} {d}")
    else:
        raise RuntimeError(f"register {base}: no free suffix")
    st, d = http("POST", MIND + "/login", form={"username": u, "password": PW})
    tok = d["access_token"]
    st, d = http("POST", MIND + "/developer/keys", {"name": "lme"}, headers={"Authorization": "Bearer " + tok})
    return u, d["key"]


def list_docs(MIND, key):
    out, page = [], 1
    while True:
        st, d = http("GET", f"{MIND}/developer/v1/documents?page={page}&page_size=20", headers={"X-API-Key": key})
        docs = d.get("documents") or d.get("items") or []
        out += docs
        if len(docs) < 20:
            return out
        page += 1


def ingest(MIND, key, q, log):
    ids = []
    for sid, date, turns in zip(q["haystack_session_ids"], q["haystack_dates"], q["haystack_sessions"]):
        body = {"title": f"Chat session {date}", "content": session_doc(date, turns),
                "source": "LongMemEval session", "tags": ["longmemeval"]}
        for attempt in range(5):
            st, d = http("POST", MIND + "/developer/v1/documents", body, headers={"X-API-Key": key})
            if st in (200, 201) and d.get("id"):
                ids.append(d["id"])
                break
            time.sleep(5)
        else:
            raise RuntimeError(f"insert failed {st} {str(d)[:200]}")
    # wait for processing
    t0 = time.time()
    pending = set(ids)
    failed = []
    last_progress = time.time()
    while pending and time.time() - t0 < 4 * 3600:
        time.sleep(20)
        before = len(pending)
        for i in list(pending):
            st, d = http("GET", f"{MIND}/developer/v1/documents/{i}", headers={"X-API-Key": key})
            s = (d.get("status") or "").lower()
            if s in ("processed", "completed", "done", "indexed"):
                pending.discard(i)
            elif s in ("failed", "error"):
                pending.discard(i)
                failed.append(i)
        if os.path.exists(STOP):
            raise SystemExit("STOP file present")
        if len(pending) < before:
            last_progress = time.time()
        elif time.time() - last_progress > STALL_SEC:
            # e.g. the Mac slept mid-ingest: open upstream calls die and the engine can wedge.
            # Never score a half-built store: abandon this attempt; the question is retried in a fresh workspace.
            # Delete this attempt's docs so the instance does not keep ingesting them and starve the retry.
            for i in ids:
                try:
                    http("DELETE", f"{MIND}/developer/v1/documents/{i}", headers={"X-API-Key": key}, timeout=30)
                except Exception:
                    pass
            raise RuntimeError(f"ingest stalled: {len(pending)}/{len(ids)} docs unfinished, no progress for {STALL_SEC}s")
    if pending:
        raise RuntimeError(f"ingest timeout: {len(pending)} docs unfinished")
    # drop anything MIND auto-added (e.g. onboarding guide) in this throwaway workspace
    extra = [x for x in list_docs(MIND, key) if x.get("id") not in set(ids)]
    for x in extra:
        http("DELETE", f"{MIND}/developer/v1/documents/{x['id']}", headers={"X-API-Key": key})
    log.update({"n_docs": len(ids), "ingest_sec": round(time.time() - t0), "failed_docs": len(failed),
                "unfinished_docs": len(pending), "auto_docs_removed": [x.get("title") for x in extra]})


def run_one(slot, idx, q):
    MIND = f"http://127.0.0.1:{MIND_BASE + slot}"
    rec = {"idx": idx, "question_id": q["question_id"], "question_type": q["question_type"],
           "abstention": q["question_id"].endswith("_abs"), "question": q["question"],
           "answer": q["answer"], "question_date": q["question_date"]}
    t0 = time.time()
    user, key = new_tenant(MIND, idx)
    rec["tenant"] = user
    rec["mind_instance"] = slot
    ingest(MIND, key, q, rec)
    t1 = time.time()
    st, d = http("POST", MIND + "/developer/v1/query",
                 {"query": q["question"], "mode": "mix", "retrieve_only": True},
                 headers={"X-API-Key": key}, timeout=900)
    ctx = d.get("response") or ""
    rec.update({"query_status": st, "query_sec": round(time.time() - t1, 1), "context_chars": len(ctx)})
    hyp = chat(READER, READER_TMPL.format(ctx, q["question_date"], q["question"]), 1000, "reader")
    rec["hypothesis"] = hyp
    jp = get_anscheck_prompt(q["question_type"], q["question"], q["answer"], hyp, abstention=rec["abstention"])
    verdict = chat(JUDGE, jp, 10, "judge")
    rec.update({"judge_raw": verdict, "correct": "yes" in verdict.lower(), "total_sec": round(time.time() - t0)})
    with open(os.path.join(W, "logs", "contexts", f"{q['question_id']}.txt"), "w") as f:
        f.write(ctx)
    return rec


def main():
    ids = json.load(open(sys.argv[1]))
    out = sys.argv[2]
    par = int(sys.argv[sys.argv.index("--parallel") + 1]) if "--parallel" in sys.argv else 2
    os.makedirs(os.path.join(W, "logs", "contexts"), exist_ok=True)
    data = {x["question_id"]: x for x in json.load(open(DATA))}
    done = set()
    if os.path.exists(out):
        done = {json.loads(l)["question_id"] for l in open(out) if l.strip()}
    todo = [(i, qid) for i, qid in enumerate(ids) if qid not in done]
    print(f"{len(done)} done, {len(todo)} to go", flush=True)
    b, _ = balance()
    print(f"balance ${b}", flush=True)
    if b < FLOOR:
        open(STOP, "w").write(f"balance {b} < floor {FLOOR}\n")
        raise SystemExit("under floor")
    n = 0
    max_attempts = int(os.environ.get("LME_MAX_ATTEMPTS", "3"))
    attempts = {}
    queue = list(todo)
    free_slots = list(range(par))          # slot i -> MIND instance on port 8790+i, one question at a time
    with cf.ThreadPoolExecutor(par) as ex:
        futs = {}

        def submit_next():
            if not queue or not free_slots or os.path.exists(STOP):
                return False
            i, qid = queue.pop(0)
            slot = free_slots.pop(0)
            attempts[qid] = attempts.get(qid, 0) + 1
            futs[ex.submit(run_one, slot, i, data[qid])] = (i, qid, slot)
            return True

        while submit_next():
            pass
        while futs:
            fut = next(cf.as_completed(list(futs)))
            i, qid, slot = futs.pop(fut)
            free_slots.append(slot)
            try:
                rec = fut.result()
                rec["attempt"] = attempts[qid]
                with open(out, "a") as f:
                    f.write(json.dumps(rec) + "\n")
                print(f"{time.strftime('%H:%M:%S')} {qid} {rec['question_type']} correct={rec['correct']} "
                      f"ingest={rec['ingest_sec']}s ctx={rec['context_chars']} mind{slot}", flush=True)
            except SystemExit as e:
                print("STOP", e, flush=True)
                return
            except Exception as e:
                print(f"{time.strftime('%H:%M:%S')} {qid} ERROR attempt {attempts[qid]} {type(e).__name__}: {e}", flush=True)
                with open(os.path.join(W, "logs", "errors.jsonl"), "a") as f:
                    f.write(json.dumps({"question_id": qid, "attempt": attempts[qid], "slot": slot,
                                        "error": f"{type(e).__name__}: {e}", "ts": time.time()}) + "\n")
                if attempts[qid] < max_attempts:
                    queue.append((i, qid))   # retried later in a fresh workspace (new tenant suffix)
            n += 1
            if n % 5 == 0:
                try:
                    b, _ = balance()
                except (Exception, SystemExit) as e:  # network blip: skip this check, never kill the run (Dec 28 19:55 UTC)
                    print(f"balance check failed: {e}", flush=True)
                    b = FLOOR + 1
                print(f"balance ${b}", flush=True)
                if b < FLOOR:
                    open(STOP, "w").write(f"balance {b} < floor {FLOOR}\n")
                    print("STOP: under floor", flush=True)
                    return
            while submit_next():
                pass

if __name__ == "__main__":
    main()
