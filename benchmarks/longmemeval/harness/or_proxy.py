#!/usr/bin/env python3
"""Local OpenRouter pass-through for the LongMemEval run.

Every OpenRouter call made by the local MIND server AND by the reader/judge goes
through here, so the shared-balance rules are enforced in one place:
  * at most MAX_INFLIGHT (8) calls in flight at once (memory openrouter-bulk-runs-starve-production)
  * per-call cost is taken from OpenRouter's usage.cost and appended to logs/or_calls.jsonl
  * a STOP file (logs/STOP) makes every new call fail fast with 503 (balance floor kill switch)

usage: or_proxy.py <port>     (reads OPENROUTER_API_KEY from env; never logs it)
"""
import asyncio, json, os, sys, time
from aiohttp import web, ClientSession, ClientTimeout

UP = "https://openrouter.ai/api/v1"
KEY = os.environ["OPENROUTER_API_KEY"]
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOG = os.path.join(ROOT, "logs", "or_calls.jsonl")
STOP = os.path.join(ROOT, "logs", "STOP")
MAX_INFLIGHT = int(os.environ.get("OR_MAX_INFLIGHT", "8"))
SEM = asyncio.Semaphore(MAX_INFLIGHT)
STATE = {"inflight": 0, "calls": 0, "cost": 0.0}


async def handle(request: web.Request):
    if os.path.exists(STOP):
        return web.json_response({"error": {"message": "LME proxy stopped (balance floor)"}}, status=503)
    path = request.match_info["tail"]
    body = await request.read()
    tag = request.headers.get("X-LME-Tag", "mind")
    model = None
    try:
        j = json.loads(body or b"{}")
        model = j.get("model")
        if path.endswith("chat/completions"):
            j["usage"] = {"include": True}
            body = json.dumps(j).encode()
    except Exception:
        pass
    hdrs = {"Authorization": "Bearer " + KEY, "Content-Type": "application/json",
            "HTTP-Referer": "https://m-i-n-d.ai", "X-Title": "MIND LongMemEval run"}
    async with SEM:
        STATE["inflight"] += 1
        t0 = time.time()
        try:
            # A dead upstream socket (Mac slept, network blip) must not hold a slot for 10 min:
            # bound connect and the gap between reads (healthy p99.9: chat 49 s, embeddings 17 s).
            rd = 60 if path.endswith("embeddings") else 180
            async with ClientSession(timeout=ClientTimeout(total=600, connect=20, sock_connect=20, sock_read=rd)) as s:
                async with s.request(request.method, f"{UP}/{path}", data=body, headers=hdrs) as r:
                    data = await r.read()
                    status = r.status
                    ctype = r.headers.get("Content-Type", "application/json")
        except Exception as e:  # upstream failure -> 502 so the caller's retry logic runs
            data, status, ctype = json.dumps({"error": {"message": f"proxy upstream: {type(e).__name__}"}}).encode(), 502, "application/json"
        finally:
            STATE["inflight"] -= 1
    cost, usage = 0.0, {}
    try:
        if "event-stream" in ctype or data[:5] == b"data:" or data.lstrip()[:1] == b":":
            # streamed: usage arrives in the last data: chunk
            for line in data.decode("utf-8", "replace").splitlines():
                if line.startswith("data:") and '"usage"' in line:
                    try:
                        u = json.loads(line[5:].strip()).get("usage")
                        if u:
                            usage = u
                    except Exception:
                        pass
        else:
            usage = json.loads(data).get("usage") or {}
        cost = float(usage.get("cost") or 0.0)
    except Exception:
        pass
    STATE["calls"] += 1
    STATE["cost"] += cost
    with open(LOG, "a") as f:
        f.write(json.dumps({"ts": round(t0, 2), "sec": round(time.time() - t0, 2), "tag": tag, "path": path,
                            "model": model, "status": status, "cost": cost,
                            "pt": usage.get("prompt_tokens"), "ct": usage.get("completion_tokens")}) + "\n")
    return web.Response(body=data, status=status, content_type=ctype.split(";")[0])


async def stats(_):
    return web.json_response(STATE)


def main():
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    app = web.Application(client_max_size=64 * 1024 * 1024)
    app.router.add_get("/_stats", stats)
    app.router.add_route("*", "/api/v1/{tail:.*}", handle)
    # path contains "openrouter.ai" so MIND treats the host exactly like production OpenRouter
    # (ingest_reasoning / keyword_reasoning gate on that substring)
    app.router.add_route("*", "/openrouter.ai/api/v1/{tail:.*}", handle)
    web.run_app(app, host="127.0.0.1", port=int(sys.argv[1]), access_log=None)


if __name__ == "__main__":
    main()
