#!/bin/bash
# Start the OpenRouter proxy (port 8781) and N isolated MIND local-mode instances (ports 8790..8790+N-1, own KG + DB dirs).
# usage: start_stack.sh [N=3]   (idempotent; an instance already answering is left alone)
# Models match production m-i-n-d.ai: ingest LLM deepseek/deepseek-v4-flash, embeddings qwen/qwen3-embedding-8b @2048,
# rerank cohere rerank-v3.5 (via OpenRouter). Storage is MIND local mode's file-backed KG + embedded Postgres.
set -euo pipefail
W="$(cd "$(dirname "$0")/.." && pwd)"
N="${1:-3}"
mkdir -p "$W/logs"
: "${OPENROUTER_API_KEY:?set OPENROUTER_API_KEY (used only by the local proxy)}"
MINDAPP_DIR="${MINDAPP_DIR:-$W/mindapp-lme}"   # checkout of theastraway/MINDapp at the commit in BENCHMARKS.md
export OPENROUTER_API_KEY

if ! curl -s -m 3 http://127.0.0.1:8781/_stats >/dev/null; then
  nohup "$W/venv-lme/bin/python" -I "$W/harness/or_proxy.py" 8781 >>"$W/logs/proxy.log" 2>&1 &
  echo $! > "$W/logs/proxy.pid"
fi

P=http://127.0.0.1:8781/openrouter.ai/api/v1
export MIND_RUNTIME_MODE=local
export LLM_BINDING=openai LLM_BINDING_HOST=$P LLM_BINDING_API_KEY=lme-proxy
export LLM_MODEL=deepseek/deepseek-v4-flash KEYWORD_EXTRACTION_MODEL=deepseek/deepseek-v4-flash
export EMBEDDING_BINDING=openai EMBEDDING_BINDING_HOST=$P EMBEDDING_BINDING_API_KEY=lme-proxy
export EMBEDDING_MODEL=qwen/qwen3-embedding-8b EMBEDDING_DIM=2048 EMBEDDING_REQUEST_DIMS=2048
# Cohere rerank-v3.5 through OpenRouter's Cohere-compatible /rerank endpoint (local mode blocks direct egress to api.cohere.com)
export RERANK_BINDING=cohere COHERE_API_KEY=unused-local RERANK_MODEL=cohere/rerank-v3.5 RERANK_BINDING_HOST=$P/rerank
# OpenRouter-routed services (ZDR rerank, misc) also go through the proxy
export OPENROUTER_API_KEY=lme-proxy OPENROUTER_BASE_URL=$P OPENROUTER_API_BASE=$P
export LLM_MODEL_MAX_ASYNC=8 MAX_PARALLEL_INSERT_ENGINE=4
export ONBOARDING_SEED_DELAY_SEC=999999999
# no outbound email from local signups
unset RESEND_API_KEY SENDGRID_API_KEY SMTP_HOST || true

cd "$MINDAPP_DIR/backend"
for i in $(seq 0 $((N-1))); do
  port=$((8790+i))
  if curl -s -m 3 "http://127.0.0.1:$port/developer/v1/health" >/dev/null; then echo "mind$i already up :$port"; continue; fi
  mkdir -p "$W/run/i$i/kg" "$W/run/i$i/appdb"
  MIND_WORKING_DIR="$W/run/i$i/kg" MIND_LOCAL_APPDB_DIR="$W/run/i$i/appdb" MIND_LOCAL_HOST=127.0.0.1 MIND_LOCAL_PORT=$port \
    nohup "$W/venv-lme/bin/python" -m mind_local.launcher --no-preflight --port $port >>"$W/logs/mind_local_i$i.log" 2>&1 &
  echo $! > "$W/logs/mind_local_i$i.pid"
  echo "started mind$i pid=$! port=$port"
done
