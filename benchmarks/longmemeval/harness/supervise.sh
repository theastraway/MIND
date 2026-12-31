#!/bin/bash
# Keeps the LongMemEval run going across balance-floor stops without a human.
# Runs run_lme.py in the foreground. When it exits because the OpenRouter balance fell under the floor
# (logs/STOP present), it waits, re-reads the balance every 10 min, and resumes only once the balance is
# back over FLOOR + 5 (hysteresis). A normal exit (no STOP) ends the supervisor.
# usage: supervise.sh <ids.json> <out.jsonl> <tag> [parallel=3]
set -uo pipefail
W="$(cd "$(dirname "$0")/.." && pwd)"
IDS="$1"; OUT="$2"; TAG="$3"; PAR="${4:-3}"
FLOOR="${LME_BALANCE_FLOOR:-20}"
RESUME_AT=$(python3 -c "print($FLOOR + 5)")
PY="$W/venv-lme/bin/python"
cd "$W/harness"
while true; do
  if [ -f "$W/logs/STOP" ]; then
    b=$("$PY" -I "$W/harness/or_balance.py" | python3 -c 'import json,sys; print(json.load(sys.stdin)["balance_usd"])')
    echo "$(date -u +%FT%TZ) supervisor: STOP present, balance \$$b, resume at \$$RESUME_AT"
    if python3 -c "import sys; sys.exit(0 if float('$b') >= $RESUME_AT else 1)"; then
      rm -f "$W/logs/STOP"
    else
      sleep 600; continue
    fi
  fi
  "$W/harness/start_stack.sh" "$PAR" >/dev/null 2>&1 || true
  echo "$(date -u +%FT%TZ) supervisor: starting runner (floor \$$FLOOR)"
  LME_TAG="$TAG" LME_BALANCE_FLOOR="$FLOOR" "$PY" run_lme.py "$IDS" "$OUT" --parallel "$PAR"
  rc=$?
  echo "$(date -u +%FT%TZ) supervisor: runner exited rc=$rc"
  if [ ! -f "$W/logs/STOP" ]; then
    if [ "$rc" -eq 0 ]; then
      echo "$(date -u +%FT%TZ) supervisor: finished (rc=0)"; exit 0
    fi
    # crash (network/DNS outage etc.): wait and restart; the runner resumes from OUT (Dec 28 19:55 UTC fix)
    CRASHES=$(( ${CRASHES:-0} + 1 ))
    if [ "$CRASHES" -gt 30 ]; then echo "$(date -u +%FT%TZ) supervisor: 30 crashes, giving up"; exit 1; fi
    echo "$(date -u +%FT%TZ) supervisor: crash #$CRASHES, restarting in 5 min"; sleep 300
  fi
done
