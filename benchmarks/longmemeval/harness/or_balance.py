#!/usr/bin/env python3
"""Print the OpenRouter account balance. Never prints any key.

Needs a management (provisioning) key in OPENROUTER_MGMT_KEY, since /credits is a management endpoint.
Without it, balance() returns +inf and the runner's balance floor is effectively off."""
import json, os, urllib.request


def balance():
    k = os.environ.get("OPENROUTER_MGMT_KEY")
    if not k:
        return float("inf"), {"total_credits": None, "total_usage": None}
    req = urllib.request.Request("https://openrouter.ai/api/v1/credits", headers={"Authorization": "Bearer " + k})
    with urllib.request.urlopen(req, timeout=60) as r:
        d = json.load(r)["data"]
    return round(d["total_credits"] - d["total_usage"], 2), d


if __name__ == "__main__":
    b, d = balance()
    print(json.dumps({"balance_usd": b, "total_credits": d["total_credits"], "total_usage": d["total_usage"]}))
